"""Real Linux QUIC soak, active path recovery and bounded resource checks.
Two unprivileged UDP queues inject delay, drops, reordering and duplicate frames.
No system interface configuration is changed.
"""
import contextlib,heapq,json,os,random,shutil,socket,subprocess,threading,time
from pathlib import Path
from tempfile import TemporaryDirectory
BIN=Path(os.getenv("MK_BINARY","target/release/mk-route")).resolve()
BASE=int(os.getenv("MK_PORT_BASE","42600"))
SEED=int(os.getenv("MK_SEED","0"))
assert 1024<=BASE<=65520
rng=random.Random(SEED)
# Seed zero preserves the original injection schedule.
drop=rng.randint(175,580) if SEED else 347
reorder=rng.randint(22,85) if SEED else 41
duplicate=rng.randint(43,140) if SEED else 71
lag=rng.uniform(.001,.014) if SEED else .002
HOST="127.0.0.1"
def addr(n):return f"{HOST}:{n}"
def udp(n):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    s.bind((HOST,n))
    return s
class Queue:
    def __init__(self,port):
        self.socket=udp(port+10)
        self.socket.settimeout(.001)
        self.port=port
        self.blocked=False
        self.drops=self.copies=self.frames=self.wire=0
        threading.Thread(target=self.work,daemon=True).start()
    def work(self):
        q=[];peer=None;r=random.Random(SEED*100+42600+self.port-BASE)
        while True:
            now=time.monotonic()
            while q and q[0][0]<=now:
                _,data,dst=heapq.heappop(q)
                if not self.blocked:self.socket.sendto(data,dst)
            try:data,src=self.socket.recvfrom(65536)
            except TimeoutError:continue
            if src[1]==self.port:dst=peer
            else:peer=src;dst=(HOST,self.port)
            self.frames+=1;self.wire+=len(data)
            if self.blocked or self.frames%drop==0:
                self.drops+=1
                continue
            if dst and len(q)<512:
                delay=lag*(1.5 if SEED and src[1]==self.port else 1)+r.random()*.003+(.007 if self.frames%reorder==0 else 0)
                heapq.heappush(q,(time.monotonic()+delay,data,dst))
                if self.frames%duplicate==0:
                    self.copies+=1
                    heapq.heappush(q,(time.monotonic()+delay+.002,data,dst))

def sample(p):
    d=Path(f"/proc/{p.pid}")
    stats=(d/"stat").read_text().split()
    return [int(stats[23])*os.sysconf("SC_PAGE_SIZE")//1024,len(list((d/"fd").iterdir())),int(stats[13])+int(stats[14])]

with TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
    def enroll(name):
        d=Path(tmp)/name;d.mkdir()
        subprocess.run([BIN,"init"],cwd=d,check=True)
        return d
    def trust(src,d):
        d.mkdir()
        for f in ["relay.der","client.key"]:shutil.copy(src/f,d/f)
    def launch(d,*args,**env):
        p=subprocess.Popen([BIN,*args],env={**os.environ,"MK_CREDENTIALS":str(d),**env},stderr=log)
        stack.callback(p.wait);stack.callback(p.kill)
        return p
    def relay(i):
        return launch(keys[i],"forward",addr(BASE+1+i),addr(BASE+0),MK_NEXT=addr(BASE+3))
    trace=Path(tmp)/"trace"
    log=stack.enter_context(trace.open("w"))
    keys=[enroll(x) for x in "abc"]
    for k in keys[:2]:trust(keys[2],k/"upstream")
    trust(keys[1],keys[0]/"alternate")
    dest=udp(BASE+0)
    seen=set();sources=set();dupes=[]
    def server():
        while True:
            data,src=dest.recvfrom(2048)
            if data in seen:dupes.append(data)
            seen.add(data);sources.add(src)
            dest.sendto(data,src)
    threading.Thread(target=server,daemon=True).start()
    edge=launch(keys[2],"forward",addr(BASE+3),addr(BASE+0))
    ingress=[relay(i) for i in range(2)]
    queues=[Queue(BASE+1),Queue(BASE+2)]
    app=launch(keys[0],"adapter",addr(BASE+4),addr(BASE+11),"local-test-only",MK_ALTERNATE=addr(BASE+12),MK_MODE="competitive",MK_LOG_COUNTERS="1")
    time.sleep(.5)
    client=udp(0);client.connect((HOST,BASE+4));client.settimeout(.1)
    received=[];bad=[];faults=[];recovery=[];times={}
    def reader():
        while True:
            try:data=client.recv(2048)
            except TimeoutError:continue
            n=int.from_bytes(data[:4],"big")
            if received and n<=received[-1]:bad.append(n)
            if faults and len(recovery)<len(faults) and n>=faults[-1][0]:
                recovery.append(round(1000*(time.monotonic()-faults[-1][1]),2))
            times[n]=time.monotonic()-times[n] if n in times else 0
            received.append(n)
    threading.Thread(target=reader,daemon=True).start()
    start=time.monotonic();n=0
    def send_for(seconds):
        global n
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            times[n]=time.monotonic()
            client.send(n.to_bytes(4,"big")+bytes(124));n+=1
            time.sleep(.01)
    def active():
        return int([x for x in trace.read_text().splitlines() if x.startswith("udp-path=")][-1][-1])
    send_for(3)
    healthy=(n,len(received))
    for cycle in range(int(os.getenv("MK_CYCLES","4"))):
        i=active();before=len(received)
        faults.append((n,time.monotonic()))
        if cycle%2:
            queues[i].blocked=True
        else:
            ingress[i].kill();ingress[i].wait()
        send_for(4)
        assert len(received)>before+25 and active()!=i,("failover",cycle,len(received)-before)
        assert len(recovery)==cycle+1
        if cycle%2:queues[i].blocked=False
        else:ingress[i]=relay(i)
        send_for(9)
        print("cycle",cycle+1,"sent",n,"received",len(received),"client/egress KiB, fds, CPU ticks",sample(app),sample(edge),flush=True)
    snapshot=[json.loads(x) for x in trace.read_text().splitlines() if x.startswith("{") and '"paths":{' in x][-1]
    print("live counters",{k:snapshot[k] for k in ["copies","rejoins","switches","errors","rejected"]})
    assert snapshot["rejoins"] and snapshot["switches"] and snapshot["copies"]
    assert len(sources)==1 and not dupes and not bad,(sources,len(dupes),len(bad))
    assert len(received)>.60*n
    print("seconds",round(time.monotonic()-start,1),"one source",len(sources),"duplicates",len(dupes),"out of order",len(bad),"wire drops/duplicates",[(q.drops,q.copies) for q in queues])
    lat=sorted(times[i]*1000 for i in received)
    result=dict(seed=SEED,sent=n,received=len(received),loss_pct=round(100*(n-len(received))/n,3),
        recovery_ms=recovery,wire_bytes=sum(q.wire for q in queues),healthy_start=healthy,
        rtt_ms=[round(lat[int(p*(len(lat)-1))],3) for p in (.5,.95,.99)],
        copies=snapshot['copies'],switches=snapshot['switches'],rejoins=snapshot['rejoins'],
        client=sample(app),egress=sample(edge),duplicates=len(dupes),order_errors=len(bad),sources=len(sources))
    # An egress restart must never silently change the destination-visible socket.
    edge.kill();edge.wait()
    edge=launch(keys[2],"forward",addr(BASE+3),addr(BASE+0))
    send_for(7)
    assert len(sources)==1
    print("restart proof guard passed")
    print(json.dumps(result))
