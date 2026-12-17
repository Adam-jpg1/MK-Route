"""Operator-side enrollment, deployment and authenticated inventory polling.

Run on a trusted Linux control host with pinned SSH hosts. Never accepts shell text
from the network. All relay secrets live outside the source tree.
"""
from pathlib import Path
import io, tarfile
import argparse, json, os, re, subprocess as sp, shutil, time, ipaddress, concurrent.futures

parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["init", "install", "preflight", "check", "watch"])
parser.add_argument("inventory", type=Path)
parser.add_argument("vault", type=Path)
parser.add_argument("--binary", type=Path, default=Path("target/release/mk-route"))
args = parser.parse_args()
binary = args.binary.resolve()
vault = args.vault.resolve()
os.umask(0o077)
config = json.loads(args.inventory.read_text())
nodes = config["nodes"]
target = config["target"]
def endpoint(value):
    ip, port = value.rsplit(":", 1)
    if ip=="168.63.129.16" or not (ipaddress.IPv4Address(ip).is_global and not ipaddress.IPv4Address(ip).is_multicast and 1 <= int(port) <= 65535 and re.fullmatch("[1-9][0-9]{0,4}",port)):
        raise ValueError("Supply a global IPv4 address and port")
    return ip
endpoint(target)
for name,node in nodes.items():
    if not re.fullmatch("[a-z]{2,12}",name) or not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9.-]*",node["ssh"]):
        raise ValueError("Invalid node or SSH alias")
    endpoint(node["address"])
    if node.get("via") and nodes[node["via"]].get("via"):
        raise ValueError("Only one intermediate hop supported")
a,b=config["pair"]
if a==b or not nodes[a].get("via") or nodes[a]["via"]!=nodes[b].get("via"):
    raise ValueError("Pair must use distinct ingress nodes sharing one egress")
if any(n["address"]==target for n in nodes.values()):raise ValueError("Destination must not be a tunnel listener")
if len(set(n["address"] for n in nodes.values()))!=len(nodes):
    raise ValueError("Duplicate relay")

def trust(src,dst):
    dst.mkdir()
    for f in ("client.key","relay.der"):shutil.copyfile(src/f,dst/f)

def bundle(name,node):
    # Construct a fresh archive in memory. Never recursively send a vault.
    path=vault/name
    files=["server.key","relay.der","client.key"]
    if node.get("via"):files+=["upstream/client.key","upstream/relay.der"]
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode="w") as tar:
        for rel in files:
            f=path/rel
            if f.resolve()!=f or not f.is_file():raise ValueError(f"Unsafe key path {rel}")
            st=f.stat()
            if st.st_mode&0o077 or st.st_nlink!=1 or st.st_size>16384 or st.st_uid!=os.getuid():
                raise ValueError(f"Unsafe credential {rel}")
            value=f.read_bytes()
            if rel.endswith("client.key") and len(value)!=32:raise ValueError("Invalid client credential")
            info=tarfile.TarInfo(rel)
            info.mode=0o400
            info.size=len(value)
            tar.addfile(info,io.BytesIO(value))
    return buf.getvalue()

def install(name,node,archive):
    ssh=["ssh","-o","BatchMode=yes","-o","ConnectTimeout=15","-o","StrictHostKeyChecking=yes",node["ssh"]]
    folder="/opt/mk-route-"+name
    port=node["address"].split(":")[1]
    upstream=" -e MK_NEXT="+nodes[node["via"]]["address"] if node.get("via") else ""
    sp.run([*ssh, "test ! -e "+folder+" && docker info >/dev/null && command -v tar"],check=True)
    with sp.Popen(["docker","save","mk-route:dev"],stdout=sp.PIPE) as stream:
        sp.run([*ssh,"docker load"],stdin=stream.stdout,check=True)
        if stream.wait():raise RuntimeError("image transfer")
    cmd=("set -eu; umask 077; mkdir -m700 "+folder+
         "; tar -C "+folder+" -xf -; chown -R 65532:65532 "+folder+
         "; docker run -d --name mk-route-"+name+" --restart unless-stopped --cap-drop ALL"
         " --read-only --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 64"
         " --log-opt max-size=5m --log-opt max-file=2 -p "+port+":41403/udp"
         " -v "+folder+":/keys:ro -e MK_CREDENTIALS=/keys"+upstream+
         " mk-route:dev forward 0.0.0.0:41403 "+target+
         "; sleep 2; docker exec mk-route-"+name+" mk-route health 127.0.0.1:41403")
    sp.run([*ssh,cmd],input=archive,check=True,timeout=60)

def poll(name):
    node=nodes[name]
    try:
        raw=sp.check_output([binary,"health",node["address"]],timeout=13,
             env={**os.environ,"MK_CREDENTIALS":str(vault/name)},stderr=sp.DEVNULL)
        data=json.loads(raw)
        data["available"]=bool(data["available"] and data["target"]==target)
        return name,data
    except (OSError,sp.SubprocessError,ValueError,KeyError):
        return name,{"available":False}

if args.action=="init":
    vault.mkdir(mode=0o700)
    for name in nodes:
        (vault/name).mkdir()
        sp.run([binary,"init"],cwd=vault/name,check=True)
    for name,node in nodes.items():
        if node.get("via"):trust(vault/node["via"],vault/name/"upstream")
    trust(vault/a,vault/"client")
    trust(vault/b,vault/"client"/"alternate")
elif args.action=="preflight":
    for name,node in nodes.items():
        payload=bundle(name,node)
        with tarfile.open(fileobj=io.BytesIO(payload)) as tar:print(name,tar.getnames())
elif args.action=="install":
    archives={name:bundle(name,node) for name,node in nodes.items()}
    for name,node in sorted(nodes.items(),key=lambda x:bool(x[1].get("via"))):install(name,node,archives[name])
else:
    while True:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            reports=dict(pool.map(poll,nodes))
        live={name:n["address"] for name,n in nodes.items() if reports[name]["available"] and
              reports[n.get("via",name)]["available"]}
        message=json.dumps(dict(timestamp=time.time(),healthy=live,regional=reports))
        (vault/"registry.tmp").write_text(message)
        (vault/"registry.tmp").replace(vault/"registry.json")
        print(message,flush=True)
        if args.action=="check":break
        time.sleep(30 if len(live)<len(nodes) else 90)
