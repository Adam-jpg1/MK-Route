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
dest,relay,bind = [(host,n) for n in (24701,24702,24703)]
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
    for command,extra in [("licensed-forward",{}),("forward",{"MK_USAGE":str(usage)})]:
        check=subprocess.run([exe,command,spec(relay),spec(dest)],env=dict(admin_env,**extra),
                             capture_output=True,timeout=5)
        assert check.returncode and b"MK_GRANTS required" in check.stderr
    launch(dict(admin_env,MK_GRANTS=str(grants),MK_USAGE=str(usage)),"licensed-forward",spec(relay),spec(dest))
    def ready(expected):
        result=subprocess.run([exe,"licensed-ready",spec(relay)],env=admin_env,
                              capture_output=True,timeout=10)
        assert (result.returncode==0)==expected
    ready(True)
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
    peer=launch(user_env,"adapter",spec((host,24704)),spec(relay),"local-test-only")
    bind=(host,24704)
    # Use the same session for a real TCP stream before occupying its only slot with UDP.
    listener=stack.enter_context(socket.socket())
    listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    listener.bind(dest)
    listener.listen()
    listener.settimeout(5)
    payload=os.urandom(4096)
    with socket.create_connection(bind,timeout=5) as tcp:
        tcp.sendall(payload)
        tcp.shutdown(socket.SHUT_WR)
        stream,_=listener.accept()
        with stream:
            stream.settimeout(5)
            assert stream.makefile("rb").read()==payload
            stream.sendall(payload[::-1])
        assert tcp.makefile("rb").read()==payload[::-1]
    time.sleep(1)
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
    grants.write_text("{")
    time.sleep(2)
    ready(False)
    health(admin_env,True)
    print("Worker to QUIC TCP and UDP passed. Wrong ticket, legacy forwarding, over-limit and revoked traffic denied.")
