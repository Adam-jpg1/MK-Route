// x64 WinDivert NETWORK helper. Receives one numeric destination, never a raw filter.
// The relay adapter is a separate process and accepts only this executable.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <iphlpapi.h>
#include <windivert.h>
#include <array>
#include <map>
#include <thread>
#include <mutex>
#include <atomic>
#include <string>
#include <vector>
#include <algorithm>
#include <cstdio>
#include <cwctype>
#pragma comment(lib,"ws2_32")
#pragma comment(lib,"iphlpapi")
#pragma comment(lib,"WinDivert")

using namespace std;
struct Identity {
    DWORD pid=0;
    ULONGLONG born=0;
    bool operator==(const Identity& b) const {return pid==b.pid && born==b.born;}
};
wstring selected;
SOCKADDR_INET dest{}, localIP{};
USHORT service, proxy;
HANDLE divert, readable;
sockaddr_in adapter{};
atomic<unsigned> packets{}, returned{}, bypass{}, rejected{};
bool loopback;
bool ipv6;
int addressLength;
void* ip(SOCKADDR_INET& a) {return ipv6?(void*)&a.Ipv6.sin6_addr:(void*)&a.Ipv4.sin_addr;}
Identity identify(DWORD pid) {
    if(!pid || pid==GetCurrentProcessId())return {};
    HANDLE p=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|SYNCHRONIZE,FALSE,pid);
    if(!p)return {};
    wchar_t name[32768];DWORD n=32768;
    FILETIME start{},end,k,u;
    bool ok=QueryFullProcessImageNameW(p,0,name,&n) && !_wcsicmp(name,selected.c_str())
        && GetProcessTimes(p,&start,&end,&k,&u) && WaitForSingleObject(p,0)==WAIT_TIMEOUT;
    CloseHandle(p);
    return ok?Identity{pid,(ULONGLONG(start.dwHighDateTime)<<32)|start.dwLowDateTime}:Identity{};
}
// Require unique ownership. Never guess from a process name or port alone.
Identity owner(USHORT port,bool tcp) {
    thread_local vector<DWORD> table(8192);
    DWORD size=DWORD(table.size()*4);
    for(int i=0;i<2;i++){
        DWORD rc=tcp?GetExtendedTcpTable(table.data(),&size,FALSE,dest.si_family,TCP_TABLE_OWNER_PID_CONNECTIONS,0)
                    :GetExtendedUdpTable(table.data(),&size,FALSE,dest.si_family,UDP_TABLE_OWNER_PID,0);
        if(rc==ERROR_INSUFFICIENT_BUFFER && size<=4194304){table.resize((size+3)/4);continue;}
        if(rc!=NO_ERROR)return {};
        DWORD pid=0;
        for(DWORD j=0;j<table[0];j++){
            DWORD candidate=0;
            if(ipv6 && tcp){
                auto& r=((MIB_TCP6TABLE_OWNER_PID*)table.data())->table[j];
                if(r.dwLocalPort==port && r.dwRemotePort==service && !memcmp(r.ucRemoteAddr,ip(dest),16)
                   && !memcmp(r.ucLocalAddr,ip(localIP),16))candidate=r.dwOwningPid;
            }else if(tcp){
                auto& r=((MIB_TCPTABLE_OWNER_PID*)table.data())->table[j];
                if(r.dwLocalPort==port && r.dwRemotePort==service && r.dwRemoteAddr==dest.Ipv4.sin_addr.s_addr
                   && r.dwLocalAddr==localIP.Ipv4.sin_addr.s_addr)candidate=r.dwOwningPid;
            }else if(ipv6){
                auto& r=((MIB_UDP6TABLE_OWNER_PID*)table.data())->table[j];
                if(r.dwLocalPort==port)candidate=r.dwOwningPid;
            }else{
                auto& r=((MIB_UDPTABLE_OWNER_PID*)table.data())->table[j];
                if(r.dwLocalPort==port)candidate=r.dwOwningPid;
            }
            if(candidate){if(pid)return {};pid=candidate;}
        }
        return identify(pid);
    }
    return {};
}
struct Packet {
    array<unsigned char,65535> data;
    UINT len;
    WINDIVERT_ADDRESS addr;
    void send(bool changed){
        if(changed){
            addr.Outbound=loopback?1:0;
            if(!WinDivertHelperCalcChecksums(data.data(),len,&addr,0)){rejected++;return;}
        }
        if(!WinDivertSend(divert,data.data(),len,nullptr,&addr))rejected++;
    }
};
void flip(void* a,void* b){auto p=(BYTE*)a;swap_ranges(p,p+addressLength,(BYTE*)b);}
struct Datagram {
    Identity id;
    SOCKET sock;
    vector<BYTE> header;
    WINDIVERT_ADDRESS addr;
    ULONGLONG last;
};
mutex guard;
map<USHORT,Datagram> flows;
map<USHORT,Identity> streams;
void replies(){
    Packet packet;
    while(true){
        // A shared event coalesces notifications. Drain ready sockets in bounded bursts.
        WaitForSingleObject(readable,500);
        lock_guard<mutex> lock(guard);
        for(auto it=flows.begin();it!=flows.end();){
            auto& f=it->second;
            if(GetTickCount64()-f.last>30000){closesocket(f.sock);it=flows.erase(it);continue;}
            auto n=f.header.size();
            for(int burst=0;burst<16;burst++){
            int k=recv(f.sock,(char*)packet.data.data()+n,1101,0);
            if(k<0)break;
            if(burst==15)SetEvent(readable);
            if(k<=1100 && owner(it->first,false)==f.id){
                memcpy(packet.data.data(),f.header.data(),n);
                packet.len=UINT(n+k);packet.addr=f.addr;
                if(ipv6){
                    auto h=(WINDIVERT_IPV6HDR*)packet.data.data();
                    flip(h->SrcAddr,h->DstAddr);h->Length=htons(USHORT(8+k));
                }else{
                    auto h=(WINDIVERT_IPHDR*)packet.data.data();
                    flip(&h->SrcAddr,&h->DstAddr);h->Length=htons(USHORT(packet.len));
                }
                auto u=(WINDIVERT_UDPHDR*)(packet.data.data()+n-8);
                swap(u->SrcPort,u->DstPort);u->Length=htons(USHORT(8+k));
                packet.send(true);returned++;
            }
            }
            ++it;
        }
    }
}
void udp(USHORT port,Identity id,Packet& p,void* payload,UINT size){
    if(size>1100 || p.len-size!=(ipv6?48u:28u)){rejected++;return;}
    lock_guard<mutex> lock(guard);
    auto it=flows.find(port);
    if(it!=flows.end() && !(it->second.id==id)){closesocket(it->second.sock);flows.erase(it);it=flows.end();}
    if(it==flows.end()){
        if(flows.size()>=32){rejected++;return;}
        SOCKET s=socket(AF_INET,SOCK_DGRAM,0);
        if(connect(s,(sockaddr*)&adapter,sizeof(adapter)) || WSAEventSelect(s,readable,FD_READ)){closesocket(s);rejected++;return;}
        it=flows.emplace(port,Datagram{id,s,{p.data.begin(),p.data.begin()+p.len-size},p.addr,0}).first;
    }
    it->second.last=GetTickCount64();
    if(send(it->second.sock,(char*)payload,size,0)==int(size))packets++;else rejected++;
}
atomic<int> connections{};
void bridge(SOCKET a){
    SOCKET b=socket(AF_INET,SOCK_STREAM,0);
    DWORD timeout=30000;
    for(auto sock:{a,b}){
        setsockopt(sock,SOL_SOCKET,SO_RCVTIMEO,(char*)&timeout,sizeof(timeout));
        setsockopt(sock,SOL_SOCKET,SO_SNDTIMEO,(char*)&timeout,sizeof(timeout));
    }
    if(!connect(b,(sockaddr*)&adapter,sizeof(adapter))){
        auto pump=[](SOCKET x,SOCKET y){
            char buf[16384];int n;
            while((n=recv(x,buf,sizeof(buf),0))>0){
                for(int i=0;i<n;){int k=send(y,buf+i,n-i,0);if(k<=0){shutdown(x,SD_BOTH);shutdown(y,SD_BOTH);return;}i+=k;}
            }
            shutdown(y,SD_SEND);
        };
        thread t(pump,a,b);pump(b,a);t.join();
    }
    closesocket(a);closesocket(b);connections--;
}
void acceptLoop(SOCKET listener){
    while(true){
        SOCKADDR_INET peer{};int n=sizeof(peer);
        SOCKET s=accept(listener,(sockaddr*)&peer,&n);
        if(s==INVALID_SOCKET)return;
        USHORT port=peer.Ipv4.sin_port;
        bool ok=false;
        {
            lock_guard<mutex> lock(guard);
            auto it=streams.find(port);
            ok=it!=streams.end() && !memcmp(ip(peer),ip(dest),addressLength) && owner(port,true)==it->second;
        }
        if(!ok || connections>=32){closesocket(s);continue;}
        connections++;

        thread(bridge,s).detach();
    }
}
void capture(){
    Packet p;
    while(WinDivertRecv(divert,p.data.data(),UINT(p.data.size()),&p.len,&p.addr)){
        WINDIVERT_IPHDR* v4=nullptr;WINDIVERT_IPV6HDR* v6=nullptr;
        WINDIVERT_TCPHDR* t=nullptr;WINDIVERT_UDPHDR* u=nullptr;
        void* data=nullptr;UINT len=0;
        if(!WinDivertHelperParsePacket(p.data.data(),p.len,&v4,&v6,nullptr,nullptr,nullptr,&t,&u,&data,&len,nullptr,nullptr)
            || (!t&&!u) || (ipv6?!v6:!v4)){p.send(false);continue;}
        void* src=ipv6?(void*)v6->SrcAddr:(void*)&v4->SrcAddr;
        void* dst=ipv6?(void*)v6->DstAddr:(void*)&v4->DstAddr;
        if(memcmp(src,ip(localIP),addressLength)||memcmp(dst,ip(dest),addressLength)){p.send(false);continue;}
        if(t && t->SrcPort==proxy){
            lock_guard<mutex> lock(guard);
            if(!streams.count(t->DstPort)){rejected++;continue;}
            flip(src,dst);t->SrcPort=service;p.send(true);returned++;continue;
        }
        USHORT port=t?t->SrcPort:u->SrcPort;
        auto id=owner(port,t!=nullptr);
        if(!id.pid){
            // Never pass formerly translated TCP payload directly to the server
            // if its owner disappears during close or a table lookup fails.
            if(t){
                lock_guard<mutex> lock(guard);
                if(t->Syn&&!t->Ack) streams.erase(port);
                else if(streams.count(port)){rejected++;continue;}
            }
            p.send(false);bypass++;continue;
        }
        if(u){udp(port,id,p,data,len);continue;}
        lock_guard<mutex> lock(guard);
        if(t->Syn && !t->Ack){
            if(streams.size()>=128){
                for(auto it=streams.begin();it!=streams.end();)
                    if(!(owner(it->first,true)==it->second))it=streams.erase(it);else ++it;
            }
            if(streams.size()>=128){rejected++;continue;}
            streams[port]=id;
        }
        auto it=streams.find(port);
        if(it==streams.end()||!(it->second==id)){bypass++;p.send(false);continue;}
        flip(src,dst);t->DstPort=proxy;p.send(true);packets++;
    }
    ExitProcess(7);
}
// Even a direct launch cannot turn this elevated process into a signaler
// for arbitrary named kernel objects or silently accept a malformed port.
bool validSignal(const wstring& value) {
    const wstring prefix=L"Local\\MKRoute-";
    if(value.size()!=prefix.size()+36 || value.compare(0,prefix.size(),prefix))return false;
    for(size_t i=0;i<36;++i){
        auto c=value[prefix.size()+i];
        if(i==8||i==13||i==18||i==23){if(c!=L'-')return false;}
        else if(!iswxdigit(c))return false;
    }
    return true;
}
bool decimal(const wchar_t* value,size_t limit){
    size_t n=0;
    while(*value){
        if(++n>limit||*value<L'0'||*value>L'9')return false;
        ++value;
    }
    return n>0;
}
int wmain(int argc,wchar_t** argv){
    if(argc!=6 || !decimal(argv[3],5) || !decimal(argv[4],10) || !validSignal(argv[5]))return 2;
    const auto parentId=_wcstoui64(argv[4],nullptr,10);
    if(!parentId || parentId>MAXDWORD)return 2;
    WSADATA w;if(WSAStartup(MAKEWORD(2,2),&w))return 2;
    selected=argv[1];ipv6=wcschr(argv[2],L':')!=nullptr;
    addressLength=ipv6?16:4;
    dest.si_family=ipv6?AF_INET6:AF_INET;
    wstring lower=selected;
    transform(lower.begin(),lower.end(),lower.begin(),[](wchar_t c){return wchar_t(towlower(c));});
    auto filename=lower.substr(lower.find_last_of(L"\\/")+1);
    if(lower.size()<7 || lower[1]!=L':' || lower[2]!=L'\\' || lower.find(L':',2)!=wstring::npos
        || lower.compare(lower.size()-4,4,L".exe") || lower.find(L"valorant")!=wstring::npos
        || filename==L"mk-route.exe" || filename==L"mkroute.exe" || filename==L"mk-route-desktop.exe" || filename==L"mkcapture.exe")return 2;
    int port=_wtoi(argv[3]);
    if(selected.empty() || selected.find_first_of(L"\n\r\"")!=wstring::npos)return 2;
    if(port<=0||port>65535||port==41402||InetPtonW(dest.si_family,argv[2],ip(dest))!=1)return 2;
    service=dest.Ipv4.sin_port=htons(USHORT(port));
    adapter.sin_family=AF_INET;adapter.sin_addr.s_addr=htonl(INADDR_LOOPBACK);adapter.sin_port=htons(41402);
    HANDLE parent=OpenProcess(SYNCHRONIZE,FALSE,static_cast<DWORD>(parentId));
    HANDLE stop=OpenEventW(SYNCHRONIZE,FALSE,argv[5]);
    if(!parent||!stop||WaitForSingleObject(parent,0)!=WAIT_TIMEOUT||WaitForSingleObject(stop,0)!=WAIT_TIMEOUT)return 3;
    SOCKET route=socket(dest.si_family,SOCK_DGRAM,0);int size=sizeof(localIP);
    if(connect(route,(sockaddr*)&dest,ipv6?sizeof(sockaddr_in6):sizeof(sockaddr_in)) ||
        getsockname(route,(sockaddr*)&localIP,&size))return 4;
    closesocket(route);
    loopback=ipv6?IN6_IS_ADDR_LOOPBACK(&dest.Ipv6.sin6_addr):((ntohl(dest.Ipv4.sin_addr.s_addr)>>24)==127);
    if(loopback&&memcmp(ip(localIP),ip(dest),addressLength))return 4;
    SOCKET listener=socket(dest.si_family,SOCK_STREAM,0);
    BOOL exclusive=TRUE;
    if(setsockopt(listener,SOL_SOCKET,SO_EXCLUSIVEADDRUSE,(const char*)&exclusive,sizeof(exclusive)))return 4;
    localIP.Ipv4.sin_port=0;
    if(bind(listener,(sockaddr*)&localIP,size)||listen(listener,32)||getsockname(listener,(sockaddr*)&localIP,&size))return 4;
    proxy=localIP.Ipv4.sin_port;
    if(proxy==service||proxy==adapter.sin_port)return 4;
    char addr[80],filter[512];
    if(!InetNtopA(dest.si_family,ip(dest),addr,sizeof(addr)))return 4;
    sprintf_s(filter,"outbound and %s.DstAddr == %s and (udp.DstPort == %d or tcp.DstPort == %d or tcp.SrcPort == %d)",ipv6?"ipv6":"ip",addr,port,port,ntohs(proxy));
    divert=WinDivertOpen(filter,WINDIVERT_LAYER_NETWORK,0,0);
    if(divert==INVALID_HANDLE_VALUE){fprintf(stderr,"WinDivert open failed %lu\n",GetLastError());return 5;}
    UINT64 major=0,minor=0;
    if(!WinDivertGetParam(divert,WINDIVERT_PARAM_VERSION_MAJOR,&major) ||
       !WinDivertGetParam(divert,WINDIVERT_PARAM_VERSION_MINOR,&minor) ||
       major!=2 || minor!=2)return 6;
    printf("Live WinDivert NETWORK handle %llu.%llu\n",major,minor);
    readable=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    if(!readable)return 8;
    thread(replies).detach();thread(acceptLoop,listener).detach();thread(capture).detach();
    wstring readyName=wstring(argv[5])+L"-ready";
    HANDLE ready=OpenEventW(EVENT_MODIFY_STATE,FALSE,readyName.c_str());
    if(ready){SetEvent(ready);CloseHandle(ready);}
    puts("capture-ready");fflush(stdout);
    HANDLE handles[]={parent,stop};
    while(WaitForMultipleObjects(2,handles,FALSE,1000)==WAIT_TIMEOUT){
        printf("forwarded=%u returned=%u direct=%u rejected=%u\n",packets.load(),returned.load(),bypass.load(),rejected.load());fflush(stdout);
    }
    ExitProcess(0);
}
