"""Run as administrator on an isolated Windows test PC. No route or firewall changes."""
import json,os,sys,ctypes as ct,socket,subprocess as sp,threading,time,contextlib,tempfile,uuid
from pathlib import Path
here=Path(__file__).resolve().parent
binary=here/'mk-route.exe'
supervisor="--supervisor" in sys.argv
helper=Path(r"C:\Program Files\MK Route Capture\MKCapture.exe") if supervisor else here/'MKCapture.exe'
powershell=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
kernel=ct.WinDLL("kernel32",use_last_error=True)
kernel.CreateEventW.restype=ct.c_void_p
name="Local\\MKRoute-"+str(uuid.uuid4())
stop=ct.c_void_p(kernel.CreateEventW(None,1,0,name))
assert stop.value and ct.windll.shell32.IsUserAnAdmin()
ipv6="--ipv6" in sys.argv
ip="::1" if ipv6 else "127.0.0.1"
family=socket.AF_INET6 if ipv6 else socket.AF_INET
service="[::1]:41601" if ipv6 else "127.0.0.1:41601"
print("Testing",service,flush=True)
dest=(ip,41601)
via="127.0.0.1:41603"
def serve(s,tcp):
    while True:
        if tcp:
            conn,addr=s.accept()
            with conn:
                body=bytearray()
                conn.settimeout(5)
                while len(body)<32:
                    chunk=conn.recv(32-len(body))
                    if not chunk:break
                    body.extend(chunk)
                conn.sendall(str(addr[1]).encode()+b":"+body)
        else:
            data,addr=s.recvfrom(2000)
            s.sendto(data if len(data)>=1100 else str(addr[1]).encode()+b":"+data,addr)
def request(tcp,redirect):
    with socket.socket(family,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as s:
        s.settimeout(6)
        s.connect(dest)
        port=s.getsockname()[1]
        nonce=os.urandom(32)
        s.sendall(nonce)
        data=s.recv(2000)
        if tcp:
            while len(data)<len(nonce)+len(data.split(b":",1)[0])+1:
                more=s.recv(2000)
                assert more
                data+=more
        received,body=data.split(b":",1)
        print("TCP" if tcp else "UDP","client port",port,"destination observed",int(received),flush=True)
        assert body==nonce and (port!=int(received))==redirect
with tempfile.TemporaryDirectory() as d,contextlib.ExitStack() as stack:
    os.environ.update(MK_CREDENTIALS=d)
    os.environ["MK_CAPTURE_TARGET"]=service
    os.environ.pop("MK_CAPTURE_ALLOW",None)
    for key in ["MK_NEXT","MK_ALTERNATE"]:os.environ.pop(key,None)
    os.environ.pop("MK_AUTO_ECHO",None)
    sp.run([binary,"init"],cwd=d,check=True)
    for tcp in (False,True):
        s=socket.socket(family,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM)
        s.bind(dest)
        if tcp:s.listen()
        threading.Thread(target=serve,args=(s,tcp),daemon=True).start()
    def launch(*args):
        p=sp.Popen(args,cwd=d)
        stack.callback(p.wait)
        stack.callback(p.kill)
        time.sleep(1)
        assert p.poll() is None,(args[0],p.poll())
        return p
    for profile,port,event in [(sys.executable,"41601suffix",name),
                               (sys.executable,"41601","Local\\Unrelated"),
                               (str(helper),"41601",name)]:
        result=sp.run([helper,profile,ip,port,str(os.getpid()),event],cwd=d,timeout=5)
        assert result.returncode==2,"helper accepted invalid parameters"
    print("Malformed port, unrelated event and recursive profile rejected",flush=True)
    relay=launch(binary,"forward",via,service)
    def counters():
        value=json.loads(sp.check_output([binary,"health",via],cwd=d))
        print("authenticated relay",value,flush=True)
        return value
    baseline=counters()
    engine=launch(binary,"adapter","127.0.0.1:41402",via,helper)
    request(False,False)
    request(True,False)
    if supervisor:
        # Exercise the same PowerShell supervisor and protected helper as the UI.
        script=(here.parent/"src-tauri"/"src"/"watch.ps1").read_text()
        env=dict(os.environ,MK_GAME=sys.executable,MK_HELPER=str(helper),MK_ADDRESS=ip,MK_PORT="41601",MK_UI_PID=str(os.getpid()))
        watch=sp.Popen([powershell,"-NoProfile","-NonInteractive","-Command",script],env=env,stdout=sp.PIPE,text=True)
        stack.callback(watch.wait)
        stack.callback(watch.kill)
        watchdog=threading.Timer(25,watch.kill)
        watchdog.start()
        try:
            assert watch.stdout.readline().strip()=="ready"
            request(False,True)
            request(True,True)
            watch.kill();watch.wait();time.sleep(1)
            request(False,False)
            print("supervisor activation and parent exit passed")
        finally:watchdog.cancel()
        request(True,False)
        sys.exit(0)
    cap=launch(helper,sys.executable,ip,"41601",str(os.getpid()),name)
    for tcp in (False,True):request(tcp,True)
    if not ipv6:sp.run([powershell,"-NoProfile","-Command", """
    $u=[Net.Sockets.UdpClient]::new()
    $u.Connect('127.0.0.1',41601)
    $u.Client.ReceiveTimeout=3000
    $n=$u.Send([byte[]](65,66),2)
    $e=[Net.IPEndPoint]::new([Net.IPAddress]::Any,0)
    $r=[Text.Encoding]::ASCII.GetString($u.Receive([ref]$e))
    if($r -ne "$($u.Client.LocalEndPoint.Port):AB"){exit 1}
    Write-Output "unselected direct $r"
    """],check=True)
    time.sleep(2)
    with socket.socket(family,socket.SOCK_DGRAM) as test:
        test.settimeout(.6)
        test.sendto(b"x"*1100,dest)
        assert test.recv(2000).endswith(b"x"*1100)
        test.sendto(b"x"*1101,dest)
        try:test.recv(2000)
        except TimeoutError:pass
        else:raise AssertionError("MTU limit")
    time.sleep(4)
    after=counters()
    assert after["udp"]-baseline["udp"]==4 and after["units"]-after["udp"]>=2
    assert after["bytes"]-baseline["bytes"]>=2328 and after["errors"]==0
    # Closing only the relay must not block an independent direct socket.
    relay.kill();relay.wait()
    with socket.socket(family,socket.SOCK_DGRAM) as orphan:
        orphan.settimeout(.4)
        orphan.sendto(b"down",dest)
        try:orphan.recv(2000)
        except TimeoutError:pass
        else:raise AssertionError("unexpected bypass on relay outage")
    relay=launch(binary,"forward",via,service)
    request(False,True)
    kernel.SetEvent(stop)
    assert cap.wait(timeout=5)==0
    request(False,False)
    request(True,False)
    kernel.ResetEvent(stop)
    cap=launch(helper,sys.executable,ip,"41601",str(os.getpid()),name)
    request(False,True)
    cap.kill();cap.wait();time.sleep(.5)
    request(False,False)
    for cycle in range(5):
        print("clean activation cycle",cycle+1,flush=True)
        kernel.ResetEvent(stop)
        cap=launch(helper,sys.executable,ip,"41601",str(os.getpid()),name)
        request(False,True)
        request(True,True)
        kernel.SetEvent(stop)
        assert cap.wait(timeout=5)==0
        request(False,False)
        request(True,False)
    # After an adapter crash the helper must still shut down and release both protocols.
    kernel.ResetEvent(stop)
    cap=launch(helper,sys.executable,ip,"41601",str(os.getpid()),name)
    request(False,True)
    engine.kill();engine.wait(timeout=5)
    kernel.SetEvent(stop)
    assert cap.wait(timeout=5)==0
    request(False,False)
    request(True,False)
    print("adapter crash followed by disable restored direct traffic")
    print("transparent test passed")
