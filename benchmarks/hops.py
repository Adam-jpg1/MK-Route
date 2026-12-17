"""Linux release loopback microbenchmark. Only relay and adapter resource usage is counted."""
import contextlib,os,shutil,socket,statistics,subprocess,tempfile,threading,time,json
from pathlib import Path
exe=Path(os.getenv("MK_BINARY","target/release/mk-route")).resolve()
host="127.0.0.1"
def addr(n):return f"{host}:{n}"
def metrics(p):
    fields=Path(f"/proc/{p.pid}/stat").read_text().split()
    return (int(fields[13])+int(fields[14]))/os.sysconf("SC_CLK_TCK"),int(fields[23])*os.sysconf("SC_PAGE_SIZE")/1048576
with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as outer:
    def keys(label):
        d=Path(tmp)/label
        d.mkdir()
        subprocess.run([exe,"init"],check=True,cwd=d)
        return d
    a,b,c=keys("a"),keys("b"),keys("c")
    for src,dst in [(c,a/"upstream"),(c,b/"upstream"),(b,a/"alternate")]:
        dst.mkdir()
        for f in ["client.key","relay.der"]:shutil.copy(src/f,dst/f)
    server=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    server.bind((host,43100))
    def echo():
        while True:
            data,peer=server.recvfrom(2048)
            server.sendto(data,peer)
    threading.Thread(target=echo,daemon=True).start()
    for mode in ("direct","one","two_active_standby"):
        with contextlib.ExitStack() as group:
            procs=[]
            def launch(d,args,**env):
                p=subprocess.Popen([exe,*args],env={**os.environ,"MK_CREDENTIALS":str(d),**env})
                procs.append(p)
                group.callback(p.wait)
                group.callback(p.kill)
            if mode!="direct":
                launch(c,["forward",addr(43101),addr(43100)])
                if mode=="one":
                    launch(c,["adapter",addr(43104),addr(43101),"local-test-only"])
                else:
                    for d,port in [(a,43102),(b,43103)]:
                        launch(d,["forward",addr(port),addr(43100)],MK_NEXT=addr(43101))
                    launch(a,["adapter",addr(43104),addr(43102),"local-test-only"],MK_ALTERNATE=addr(43103))
                time.sleep(.4)
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
                client.connect((host,43100 if mode=="direct" else 43104))
                client.settimeout(.5)
                samples=[]
                for i in range(1010):
                    if i==10:
                        start=time.perf_counter()
                        baseline=sum(metrics(p)[0] for p in procs)
                    payload=i.to_bytes(4,"big")+bytes(124)
                    before=time.perf_counter()
                    client.send(payload)
                    assert client.recv(2048)==payload
                    if i>=10:
                        samples.append((time.perf_counter()-before)*1000)
                        time.sleep(max(0,start+(i-9)*.01-time.perf_counter()))
                cpu=sum(metrics(p)[0] for p in procs)-baseline
                elapsed=time.perf_counter()-start
                print(json.dumps(dict(mode=mode,packets=len(samples),median_ms=statistics.median(samples),
                    p95_ms=sorted(samples)[949],p99_ms=sorted(samples)[989],cpu_one_core_pct=100*cpu/elapsed,
                    final_sum_rss_mib=sum(metrics(p)[1] for p in procs))),flush=True)
