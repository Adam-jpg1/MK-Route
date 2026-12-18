"""Plan or start a gated ingress on an already enrolled, firewall-restricted host."""
import argparse
import ipaddress
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
from sync import records, require, integer


def endpoint(text):
    host, port = text.split(":")
    ip = ipaddress.IPv4Address(host)
    require(ip.is_global and not ip.is_multicast and host != "168.63.129.16")
    require(re.fullmatch("[1-9][0-9]{0,4}", port) and int(port) <= 65535)
    return port


def plan(inventory, ingress, image):
    require(re.fullmatch("sha256:[0-9a-f]{64}", image))
    require(re.fullmatch("[a-z]{2,12}", ingress) and ingress in inventory["pair"])
    nodes = inventory["nodes"]
    node = nodes[ingress]
    up = nodes[node["via"]]
    require("via" not in up)
    target = inventory["target"]
    port = endpoint(node["address"])
    endpoint(up["address"])
    require(endpoint(target) != "41402")
    require(len({a.split(":")[0] for a in (node["address"], up["address"], target)}) == 3)
    state = "/var/lib/mk-route/" + ingress
    return [
        "docker", "run", "--detach", "--name", "mk-route-" + ingress,
        "--restart", "unless-stopped", "--cap-drop", "ALL", "--read-only",
        "--security-opt", "no-new-privileges", "--memory", "256m", "--cpus", "1",
        "--pids-limit", "64", "--user", "65532:65532",
        "--health-cmd", "mk-route licensed-ready 127.0.0.1:41403 >/dev/null",
        "--health-interval", "60s", "--health-timeout", "15s", "--health-retries", "3",
        "--log-opt", "max-size=5m", "--log-opt", "max-file=2",
        "-p", port + ":41403/udp",
        "--mount", f"type=bind,src=/opt/mk-route-{ingress},dst=/keys,readonly",
        "--mount", f"type=bind,src={state}/authorization,dst=/authorization,readonly",
        "--mount", f"type=bind,src={state}/metrics,dst=/metrics",
        "-e", "MK_CREDENTIALS=/keys", "-e", "MK_NEXT="+up["address"],
        "-e", "MK_GRANTS=/authorization/grants.json", "-e", "MK_USAGE=/metrics/usage.json",
        image, "licensed-forward", "0.0.0.0:41403", target,
    ]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("inventory", type=Path)
    cli.add_argument("ingress")
    cli.add_argument("image", help="immutable Docker image ID for a grant-capable build")
    cli.add_argument("--start", action="store_true", help="start the container on this host")
    args = cli.parse_args()
    cmd = plan(json.loads(args.inventory.read_text()), args.ingress, args.image)
    if not args.start:
        print(shlex.join(cmd))
        return
    path = Path("/var/lib/mk-route") / args.ingress / "authorization/grants.json"
    data = json.loads(path.read_text())
    now = int(time.time())
    integer(data["generated"], now - 30, now + 5)
    records(data["grants"], grants=True)
    subprocess.run(cmd, check=True, timeout=60)


if __name__ == "__main__":
    main()
