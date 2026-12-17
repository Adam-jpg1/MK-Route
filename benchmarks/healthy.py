"""Alternating software versions on healthy, paced loopback with no injected loss."""
import json,os,subprocess,sys
from pathlib import Path
if len(sys.argv)!=3:
    sys.exit("usage: python3 benchmarks/healthy.py previous_binary integrated_binary")
versions=list(zip(("previous","integrated"),sys.argv[1:]))
for trial in range(4):
    for label,exe in versions[::(-1 if trial%2 else 1)]:
        rows=subprocess.check_output([sys.executable,Path(__file__).with_name("hops.py")],
            env=dict(os.environ,MK_BINARY=exe),text=True,timeout=120)
        for row in rows.splitlines():
            print(json.dumps(dict(trial=trial+1,build=label,**json.loads(row))),flush=True)
