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
    os.environ.pop("MK_CAPTURE_TARGET",None)
    os.environ.pop("MK_CAPTURE_ALLOW",None)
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
    os.environ["MK_CAPTURE_ALLOW"]=spec((host,41405))
    blocked=sp.run([binary,"adapter",spec(adapter),spec(relay),app],timeout=8,capture_output=True)
    assert blocked.returncode and b"relay target mismatch" in blocked.stderr,blocked
    os.environ["MK_CAPTURE_ALLOW"]+=","+spec(target)
    client=start(app)
    with sock() as s,sock() as other:
        s.sendto(b"malformed",relay)
        probe(s,target,100)
        if win:
            # A different executable must not be able to use the selected adapter.
            second=sp.Popen(["node","-e","""
            const s=require('dgram').createSocket('udp4');
            s.on('message',()=>process.exit(1));
            s.send('unselected',41402,'127.0.0.1');
            setTimeout(()=>s.close(),700);
            """])
        probe(s,adapter,300)
        if win:assert second.wait(timeout=5)==0
        # Out-of-order sequence numbers and repeated user bytes are legitimate.
        packets=[b"id"+bytes([i]) for i in reversed(range(32))]*2
        for i in range(0,len(packets),16):
            batch=packets[i:i+16]
            for data in batch:s.sendto(data,adapter)
            assert sorted(s.recv(2048) for _ in batch)==sorted(x.upper() for x in batch)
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
    # A legitimate relay restarted with a different live endpoint must receive no payload there.
    with sock() as forbidden, sock() as fresh:
        forbidden.bind((host,0))
        wrong=run("forward",spec(relay),spec(forbidden.getsockname()))
        fresh.sendto(b"bound",adapter)
        forbidden.settimeout(1.5)
        try: forbidden.recvfrom(2048)
        except TimeoutError: pass
        else: raise AssertionError("relay target changed after authorization")
        stop(wrong)
    # A fresh local source port must recover without restarting the adapter.
    server=run("forward",spec(relay),spec(target))
    with sock() as fresh:probe(fresh,adapter,10)
    stop(client)
    stop(server)
    server=run("forward",spec(relay),spec(target))
    del os.environ["MK_CAPTURE_ALLOW"]
    os.environ["MK_CAPTURE_TARGET"]=spec(target)
    client=start(app)
    with sock() as s:probe(s,adapter,20)
    print("pipeline passed")
