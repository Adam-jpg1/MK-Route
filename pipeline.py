"""Loopback destinations transform bytes so a local echo cannot satisfy assertions."""
import os,sys,socket as so,subprocess as sp,threading as th,tempfile,time,statistics,contextlib
from pathlib import Path
win=os.name=="nt"
binary=Path("target/release/mk-route"+(".exe" if win else "")).resolve()
host="127.0.0.1"
target=(host,41401)
adapter=(host,41402)
relay=(host,41403)
def spec(a):return "%s:%s"%a
def sock(t=so.SOCK_DGRAM):
    s=so.socket(so.AF_INET,t)
    s.settimeout(3)
    return s
def tcp_echo(s):
    with s:
        while data:=s.recv(16384):s.sendall(data.upper())
def echo(s,udp):
    while True:
        if udp:
            data,src=s.recvfrom(2000)
            s.sendto(data.upper(),src)
        else:th.Thread(target=tcp_echo,args=(s.accept()[0],),daemon=True).start()
def missed(s):
    s.settimeout(.4)
    try:s.recv(2048)
    except (TimeoutError,ConnectionResetError):return
    raise AssertionError("unexpected reply")
def probe(s,dest,n):
    values=[]
    for i in range(n):
        data=b"mk"+i.to_bytes(4,"big")+b"x"*122
        start=time.perf_counter_ns()
        s.sendto(data,dest)
        assert s.recv(2048)==data.upper()
        values.append((time.perf_counter_ns()-start)/1e6)
    print(dest,"n",n,"median ms",statistics.median(values),"p95 ms",sorted(values)[int(.95*n)-1],flush=True)
with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
    stack.callback(os.chdir,os.getcwd())
    os.chdir(tmp)
    os.environ["MK_CREDENTIALS"]=tmp
    sp.run([binary,"init"],check=True)
    def run(*args):
        p=sp.Popen([binary,*args])
        stack.callback(p.wait)
        stack.callback(p.kill)
        time.sleep(.45)
        assert p.poll() is None
        return p
    for udp in [True,False]:
        s=sock(so.SOCK_DGRAM if udp else so.SOCK_STREAM)
        s.bind(target)
        s.settimeout(None)
        if not udp:s.listen()
        th.Thread(target=echo,args=(s,udp),daemon=True).start()
    server=run("forward",spec(relay),spec(target))
    app=sys.executable if win else "local-test-only"
    def start(profile):return run("adapter",spec(adapter),spec(relay),profile)
    def stop(p):p.kill();p.wait()
    bad=start("unselected.exe")
    with sock() as s:
        s.sendto(b"x",adapter)
        missed(s)
    stop(bad)
    key=Path("client.key")
    secret=key.read_bytes()
    key.write_bytes(os.urandom(32))
    bad=start(app)
    with sock() as s:
        s.sendto(b"wrong",adapter)
        missed(s)
    stop(bad)
    key.write_bytes(secret)
    client=start(app)
    with sock() as s,sock() as other:
        s.sendto(b"malformed",relay)
        probe(s,target,100)
        probe(s,adapter,300)
        probe(other,adapter,10)
        for x in [b"a"*1100,b"b",b"a",b"a"]:
            s.sendto(x,adapter)
            assert s.recv(2048)==x.upper()
        s.sendto(b"x"*1101,adapter)
        missed(s)
        with so.create_connection(adapter,timeout=5) as tcp:
            data=b"test"*16384
            tcp.sendall(data)
            tcp.shutdown(so.SHUT_WR)
            assert tcp.makefile("rb").read()==data.upper()
        stop(server)
        s.sendto(b"fail",adapter)
        missed(s)
        probe(other,target,10)
    stop(client)
    server=run("forward",spec(relay),spec(target))
    client=start(app)
    with sock() as s:probe(s,adapter,20)
    print("pipeline passed")
