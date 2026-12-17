"""Run 3 release binaries on independent ports with matched fault schedules."""
import concurrent.futures, json, os, subprocess, sys
from pathlib import Path
assert len(sys.argv)==4,"supply previous, timing-only and integrated binary paths"
def test(arg):
    index,binary=arg
    env=dict(os.environ,MK_SEED=str(seed),MK_CYCLES=str(cycles),
             MK_BINARY=binary,MK_PORT_BASE=str(42600+index*20))
    data=subprocess.check_output([sys.executable,Path(__file__).with_name("soak.py")],
                                  env=env,timeout=cycles*16+45,text=True)
    row=json.loads(data.splitlines()[-1])
    row["build"]=["previous","timing","integrated"][index]
    return row
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    for seed,cycles in [(90137,4),(712067,4),(33017,4),(0,30)]:
        for result in pool.map(test,enumerate(sys.argv[1:])):
            print(json.dumps(result),flush=True)
