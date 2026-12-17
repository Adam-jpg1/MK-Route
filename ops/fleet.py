"""Operator-side enrollment, deployment and authenticated inventory polling.

Run on a trusted Linux control host with pinned SSH hosts. Never accepts shell text
from the network. All relay secrets live outside the source tree.
"""
from pathlib import Path
import io, tarfile, stat
from monitor import dashboard, discover, health, publish, snapshot, pressure
import argparse, json, os, re, subprocess as sp, shutil, time, ipaddress, concurrent.futures

parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["init", "install", "preflight", "check", "watch", "dashboard", "discover", "adopt"])
parser.add_argument("inventory", type=Path)
parser.add_argument("vault", type=Path)
parser.add_argument("--binary", type=Path, default=Path("target/release/mk-route"))
parser.add_argument("--resource-check",action="store_true",help="Check pinned SSH Docker stats during polling")
args = parser.parse_args()
if args.resource_check and args.action not in ("watch","check"):
    parser.error("Use --resource-check only with watch or check")
binary = args.binary.resolve()
vault = args.vault.resolve()
os.umask(0o077)
def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate configuration key")
    return obj

config = json.loads(args.inventory.read_text(), object_pairs_hook=unique)
nodes = config["nodes"]
target = config["target"]
def endpoint(value):
    ip, port = value.rsplit(":", 1)
    if ip=="168.63.129.16" or not (ipaddress.IPv4Address(ip).is_global and not ipaddress.IPv4Address(ip).is_multicast and 1 <= int(port) <= 65535 and re.fullmatch("[1-9][0-9]{0,4}",port)):
        raise ValueError("Supply a global IPv4 address and port")
    return ip
endpoint(target)
if target.endswith(":41402"):
    raise ValueError("Reserved adapter port")
if not 3 <= len(nodes) <= 8 or "client" in nodes:
    raise ValueError("Use 3 to 8 nodes per private group, avoiding reserved name client")
for name,node in nodes.items():
    if not re.fullmatch("[a-z]{2,12}",name) or not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9.-]*",node["ssh"]):
        raise ValueError("Invalid node or SSH alias")
    endpoint(node["address"])
    if "via" in node and (node["via"] not in nodes or nodes[node["via"]].get("via")):
        raise ValueError("Only one intermediate hop supported")
a,b=config["pair"]
if a==b or not nodes[a].get("via") or nodes[a]["via"]!=nodes[b].get("via"):
    raise ValueError("Pair must use distinct ingress nodes sharing one egress")
if any(n["address"]==target for n in nodes.values()):raise ValueError("Destination must not be a tunnel listener")
if len(set(n["address"] for n in nodes.values()))!=len(nodes):
    raise ValueError("Duplicate relay")

if len({node["ssh"].lower() for node in nodes.values()}) != len(nodes):
    raise ValueError("Each node requires a distinct SSH alias")

def secure(path, directory=False):
    st=path.lstat()
    valid=stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode) and st.st_nlink==1
    if not valid or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError(f"Untrusted vault object {path.name}")

# The enrollment record binds credentials to exact aliases, upstream and target.
# An edited inventory cannot redirect an existing server key to another SSH host.
enrollment = vault/"enrollment.json"
if args.action!="init":
    secure(vault,True)
    if args.action != "adopt":
        secure(enrollment)
        if json.loads(enrollment.read_text(), object_pairs_hook=unique)!=config:
            raise ValueError("Inventory changed since enrollment")
    for name in nodes:
        secure(vault/name,True)
        for key in ("relay.der","client.key"):
            secure(vault/name/key)
    for link,name in [(vault/"client",a),(vault/"client"/"alternate",b)]+[
            (vault/key/"upstream",n["via"]) for key,n in nodes.items() if "via" in n]:
        secure(link,True)
        for key in ("relay.der","client.key"):
            secure(link/key)
            if (link/key).read_bytes()!=(vault/name/key).read_bytes():
                raise ValueError("Client trust materials differ from enrollment")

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
            if st.st_mode&0o077 or st.st_nlink!=1 or not 1<=st.st_size<=16384 or st.st_uid!=os.getuid():
                raise ValueError(f"Unsafe credential {rel}")
            value=f.read_bytes()
            if rel.endswith("client.key") and len(value)!=32:raise ValueError("Invalid client credential")
            info=tarfile.TarInfo(rel)
            info.mode=0o400
            info.size=len(value)
            tar.addfile(info,io.BytesIO(value))
    return buf.getvalue()

def pinned(node):
    return ["ssh","-a","-x","-o","ClearAllForwardings=yes","-o","BatchMode=yes","-o","ConnectTimeout=15","-o","StrictHostKeyChecking=yes",node["ssh"]]


def install(name,node,archive,image):
    ssh=pinned(node)
    folder="/opt/mk-route-"+name
    port=node["address"].split(":")[1]
    upstream=" -e MK_NEXT="+nodes[node["via"]]["address"] if node.get("via") else ""
    sp.run([*ssh, "test ! -e "+folder+" && docker info >/dev/null && command -v tar"],check=True,timeout=45)
    with sp.Popen(["docker","save",image],stdout=sp.PIPE) as stream:
        try:
            sp.run([*ssh,"docker load"],stdin=stream.stdout,check=True,timeout=300)
        finally:
            stream.stdout.close()
        if stream.wait():raise RuntimeError("image transfer")
    cmd=("set -eu; umask 077; mkdir -m700 "+folder+
         "; tar -C "+folder+" -xf -; chown -R 65532:65532 "+folder+
         "; docker run -d --name mk-route-"+name+" --restart unless-stopped --cap-drop ALL"
         " --read-only --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 64"
         " --health-cmd 'mk-route health 127.0.0.1:41403 >/dev/null' --health-interval 60s"
         " --health-timeout 15s --health-retries 3"
         " --log-opt max-size=5m --log-opt max-file=2 -p "+port+":41403/udp"
         " -v "+folder+":/keys:ro -e MK_CREDENTIALS=/keys"+upstream+
         " "+image+" forward 0.0.0.0:41403 "+target+
         "; sleep 2; docker exec mk-route-"+name+" mk-route health 127.0.0.1:41403")
    sp.run([*ssh,cmd],input=archive,check=True,timeout=60)

def poll(name):
    node=nodes[name]
    try:
        raw=sp.check_output([binary,"health",node["address"]],timeout=13,
             env={**os.environ,"MK_CREDENTIALS":str(vault/name)},stderr=sp.DEVNULL)
        row=health(json.loads(raw, object_pairs_hook=unique),target)
        if args.resource_check and row["available"]:
            command="docker stats --no-stream --format '{{json .}}' mk-route-"+name
            sample=sp.check_output([*pinned(node),command],timeout=15,stderr=sp.DEVNULL)
            pressure(row,json.loads(sample,object_pairs_hook=unique))
        return name,row
    except (OSError,sp.SubprocessError,ValueError,KeyError,TypeError):
        return name,{"available":False,"reason":"unreachable"}

if args.action=="init":
    vault.mkdir(mode=0o700)
    for name in nodes:
        (vault/name).mkdir()
        sp.run([binary,"init"],cwd=vault/name,check=True)
    for name,node in nodes.items():
        if node.get("via"):trust(vault/node["via"],vault/name/"upstream")
    trust(vault/a,vault/"client")
    trust(vault/b,vault/"client"/"alternate")
    enrollment.write_text(json.dumps(config, sort_keys=True))
elif args.action in ("dashboard","discover"):
    secure(vault/"registry.json")
    status=json.loads((vault/"registry.json").read_text(), object_pairs_hook=unique)
    if args.action=="dashboard":
        ready=dashboard(nodes, config["pair"], status, time.time())
    else:
        ready=discover(nodes, config["pair"], status, time.time())
        print(json.dumps({"pair":ready,"timestamp":status["timestamp"]},allow_nan=False))
    raise SystemExit(0 if ready else 2)
elif args.action in ("preflight","adopt"):
    for name,node in nodes.items():
        payload=bundle(name,node)
        with tarfile.open(fileobj=io.BytesIO(payload)) as tar:print(name,tar.getnames())
    if args.action == "adopt":
        with enrollment.open("x") as out:
            json.dump(config, out, sort_keys=True)
elif args.action=="install":
    archives={name:bundle(name,node) for name,node in nodes.items()}
    image=sp.check_output(["docker","image","inspect","--format","{{.Id}}","mk-route:dev"],
                          text=True, timeout=30).strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",image):
        raise ValueError("Expected an immutable local image ID")
    for name,node in sorted(nodes.items(),key=lambda x:bool(x[1].get("via"))):
        install(name,node,archives[name],image)
else:
    previous=None
    while True:
        started=time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            reports=dict(pool.map(poll,nodes))
        previous=snapshot(nodes,reports,started,previous)
        publish(vault, previous)
        print(json.dumps(previous,allow_nan=False),flush=True)
        if args.action=="check":
            raise SystemExit(0 if discover(nodes,config["pair"],previous,time.time()) else 2)
        time.sleep(30 if len(previous["healthy"])<len(nodes) else 90)
