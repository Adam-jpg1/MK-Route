"""Two real QUIC ingress processes and a single egress on loopback."""
from pathlib import Path
import socket,contextlib,os,tempfile,threading,subprocess,time,shutil
binary=Path("target/release/mk-route").resolve()
host="127.0.0.1"
def address(port):return f"{host}:{port}"
with tempfile.TemporaryDirectory() as root,contextlib.ExitStack() as stack:
    def init(name):
        d=Path(root)/name
        d.mkdir()
        subprocess.run([binary,"init"],cwd=d,check=True)
        return d
    def start(d,args,log=None,**env):
        p=subprocess.Popen([binary,*args],stderr=log,env={**os.environ,"MK_CREDENTIALS":str(d),**env})
        stack.callback(p.wait)
        stack.callback(p.kill)
        return p
    def trust(src,d):
        d.mkdir()
        for key in ["relay.der","client.key"]:shutil.copy(src/key,d)
    edge=init("egress")
    def forward(d,port,**kw):
        return start(d,["forward",address(port),address(42500)],**kw)
    dest=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    dest.bind((host,42500))
    observed=[]
    def server():
        while True:
            v,src=dest.recvfrom(2000)
            observed.append(src)
            dest.sendto(v,src)
    threading.Thread(target=server,daemon=True).start()
    gateway=forward(edge,42501)
    a,b=init("a"),init("b")
    for x in [a,b]:trust(edge,x/"upstream")
    trust(b,a/"alternate")
    first=forward(a,42502,MK_NEXT=address(42501))
    second=forward(b,42503,MK_NEXT=address(42501))
    time.sleep(.3)
    for port,keys in [(42502,a),(42503,b),(42501,edge)]:
        subprocess.run([binary,"health",address(port)],env={**os.environ,"MK_CREDENTIALS":str(keys)},check=True)
    trace=stack.enter_context(open(Path(root)/"trace","w"))
    client=start(a,["adapter",address(42504),address(42502),"local-test-only"],log=trace,MK_CAPTURE_ALLOW=address(42509)+","+address(42500),MK_ALTERNATE=address(42503))
    time.sleep(.5)
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    s.settimeout(.2)
    s.connect((host,42504))
    sent=success=0
    for i in range(90):
        if i==35:
            records=(Path(root)/"trace").read_text().splitlines()
            active=int([x for x in records if x.startswith("udp-path=")][-1][-1])
            failed,remaining=(first,second) if active==0 else (second,first)
            failed.kill();failed.wait();began=time.monotonic()
        value=i.to_bytes(4,"big")
        sent+=1
        s.send(value)
        try:
            result=s.recv(2000)
            assert result==value
            if i>=35 and began:
                print("first successful response after primary termination",round(time.monotonic()-began,3),"seconds")
                began=None
            success+=1
        except TimeoutError:pass
        time.sleep(.06)
    print("delivered",success,"of",sent,"destination peers",set(observed))
    assert len(set(observed))==1 and success>=75 and not began
    remaining.kill();remaining.wait()
    s.send(b"both paths down")
    try:s.recv(100)
    except TimeoutError:pass
    else:raise AssertionError("unexpected direct fallback")
