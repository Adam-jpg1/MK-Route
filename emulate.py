"""Unprivileged application-layer impairment on Linux. No host qdisc changes."""
import json,os,random,socket,subprocess,tempfile,threading,time
from pathlib import Path
exe=Path("target/release/mk-route").resolve()
dst="127.0.0.1:42401"
via="127.0.0.2:42402"
rng=random.Random(15)
def echo():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1",42401))
        while True:
            data,src=s.recvfrom(2000)
            if rng.random()<float(os.getenv("LOSS","0")):continue
            delay=slow if src[0]=="127.0.0.1" else 0
            delay+=rng.uniform(0,float(os.getenv("JITTER_MS","0")))
            delay+=len(data)*8/float(os.getenv("KBPS","100000"))
            threading.Timer(delay/1000,s.sendto,args=(data,src)).start()
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    os.environ.update(MK_CREDENTIALS=d,MK_AUTO_ECHO=dst)
    subprocess.run([exe,"init"],check=True)
    threading.Thread(target=echo,daemon=True).start()
    relay=subprocess.Popen([exe,"forward",via,dst])
    try:
        time.sleep(.4)
        for slow in (0,float(os.getenv("DELAY_MS","18"))):
            client=subprocess.Popen([exe,"adapter","127.0.0.1:42403",via,"local-test-only"],stderr=subprocess.PIPE,text=True)
            try:
                line=client.stderr.readline()
                print(line,flush=True)
                report=json.loads(line)
                assert report["relay_selected"]==bool(slow)
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                    s.settimeout(3)
                    s.sendto(b"after selection",("127.0.0.1",42403))
                    assert s.recv(2000)==b"after selection"
            finally:client.kill();client.wait()
    finally:relay.kill();relay.wait()
