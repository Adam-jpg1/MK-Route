"""Exercise Worker-issued temporary tickets with an actual local QUIC ingress."""
import contextlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path("control").resolve()))
from sync import cycle
fixture = json.load(sys.stdin)
exe = Path("target/release/mk-route").resolve()
host = "127.0.0.1"
dest,relay,bind = [(host,n) for n in (44701,44702,44703)]
def spec(a):
    return "%s:%s"%a

with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
    root = Path(tmp)
    admin = root/"admin"
    client = root/"client"
    admin.mkdir()
    client.mkdir()
    grants,usage = root/"grants.json",root/"usage.json"
    def publish(snapshot):
        cycle(grants,usage,"la",request=lambda path,body:snapshot)
    publish(fixture["active"])
    subprocess.run([exe,"init"],cwd=admin,check=True)
    shutil.copyfile(admin/"relay.der",client/"relay.der")
    ticket = client/"client.key"
    ticket.write_bytes(os.urandom(32))
    admin_env=dict(os.environ,MK_CREDENTIALS=str(admin))
    user_env=dict(os.environ,MK_CREDENTIALS=str(client),MK_TICKET_MODE="1",
                  MK_CAPTURE_TARGET=spec(dest),MK_MODE="manual",MK_ALTERNATE="disabled-by-manual")
    def launch(env,*args):
        p=subprocess.Popen([exe,*args],env=env,stderr=subprocess.DEVNULL)
        stack.callback(p.wait)
        stack.callback(p.kill)
        time.sleep(.5)
        assert p.poll() is None
        return p
    def sock():
        s=stack.enter_context(socket.socket(socket.AF_INET,socket.SOCK_DGRAM))
        s.settimeout(.6)
        return s
    server=sock()
    server.bind(dest)
    server.settimeout(None)
    seen=[]
    def echo():
        while True:
            try:
                packet,peer=server.recvfrom(1200)
                seen.append(packet)
                server.sendto(packet[::-1],peer)
            except OSError:
                return
    threading.Thread(target=echo,daemon=True).start()
    launch(dict(admin_env,MK_GRANTS=str(grants),MK_USAGE=str(usage)),"forward",spec(relay),spec(dest))
    def health(env,ok):
        p=subprocess.run([exe,"health",spec(relay)],env=env,capture_output=True,timeout=10)
        assert (p.returncode==0)==ok
    def probe(s,allow):
        data=os.urandom(64)
        s.sendto(data,bind)
        try:
            got=s.recv(1200)
        except TimeoutError:
            assert not allow
            assert data not in seen
        else:
            assert allow and got==data[::-1]
    health(admin_env,True)
    health(user_env,False)
    launch(admin_env,"adapter",spec(bind),spec(relay),"local-test-only")
    probe(sock(),False)
    # Keep operator health permission while denying its legacy forwarding key.
    ticket.write_bytes(bytes.fromhex(fixture["ticket"]))
    health(user_env,True)
    peer=launch(user_env,"adapter",spec((host,44704)),spec(relay),"local-test-only")
    bind=(host,44704)
    primary=sock()
    probe(primary,True)
    probe(sock(),False)
    time.sleep(1.2)
    report=json.loads(usage.read_text())["users"]
    assert len(report)==1 and report[0]["active"]==1 and report[0]["bytes"]>0
    assert report[0]["user"]==fixture["active"]["grants"][0]["user"]
    publish(fixture["revoked"])
    time.sleep(2)
    probe(primary,False)
    health(user_env,False)
    assert len(seen)==1
    print("Worker to QUIC passed. Wrong ticket, legacy forwarding, over-limit and revoked traffic denied.")
