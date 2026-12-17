"""Track Linux fd counts and RSS after repeated authenticated stream creation."""
import contextlib,json,os,socket,subprocess,tempfile,threading,time
from pathlib import Path
exe=Path('target/release/mk-route').resolve()
def measure(p):
    root=Path('/proc')/str(p.pid)
    return [len(list((root/'fd').iterdir())),int((root/'statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')//1024]
def serve():
    while True:
        conn,_=dst.accept()
        with conn:
            data=conn.makefile('rb').read()
            conn.sendall(data[::-1])
with tempfile.TemporaryDirectory() as root,contextlib.ExitStack() as group:
    env={**os.environ,'MK_CREDENTIALS':root}
    subprocess.run([exe,'init'],cwd=root,check=True)
    dst=socket.socket()
    dst.bind(('127.0.0.1',42700))
    dst.listen()
    threading.Thread(target=serve,daemon=True).start()
    relay='127.0.0.1:42701'
    def run(*args):
        p=subprocess.Popen([exe,*args],env=env)
        group.callback(p.wait)
        group.callback(p.kill)
        return p
    server=run('forward',relay,'127.0.0.1:42700')
    adapter=run('adapter','127.0.0.1:42702',relay,'local-test-only')
    time.sleep(.4)
    initial=None
    for i in range(int(os.getenv('MK_STREAMS','400'))):
        with socket.create_connection(('127.0.0.1',42702),timeout=5) as client:
            payload=os.urandom(2048)
            client.sendall(payload)
            client.shutdown(socket.SHUT_WR)
            assert client.makefile('rb').read()==payload[::-1]
        time.sleep(.025)
        if (i+1)%100==0:
            time.sleep(.35)
            report=json.loads(subprocess.check_output([exe,'health',relay],env=env))
            assert report["active"]==0 and report["bytes"]==4096*(i+1),report
            current=[measure(adapter),measure(server)]
            initial=initial or current
            for (fd,rss),(prev,base) in zip(current,initial):
                assert fd<=prev+4 and rss<=base+16384,current
            print(i+1,"streams, client/relay [fds,RSS KiB]",current,"active",report["active"],flush=True)
