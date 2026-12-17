"""Owner-only terminal for the MK Route Cloudflare extension. No secret arguments."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from sync import digest, integer, records, require
from transport import post


def parser():
    cmd = argparse.ArgumentParser(description=__doc__)
    ops = cmd.add_subparsers(dest="op", required=True)
    for name in ("generate", "assign", "revoke", "reset", "limit"):
        sub = ops.add_parser(name)
        if name == "generate":
            sub.add_argument("product", choices=["route", "bundle", "mk"])
            sub.add_argument("--output", type=Path, required=True)
        else:
            sub.add_argument("id", help="SHA-256 license ID from list --ids")
        if name in ("generate", "assign"):
            sub.add_argument("--days", type=int, required=True, help="0 means no Route expiration")
            sub.add_argument("--category", choices=["beta", "customer", "promo"], required=True)
        if name in ("generate", "assign", "limit"):
            sub.add_argument("--limit", type=int, required=True, help="1 to 24 flows per ingress")
    listing = ops.add_parser("list")
    listing.add_argument("--offset", type=int, default=0)
    listing.add_argument("--ids", action="store_true", help="show sensitive full license hashes")
    ops.add_parser("dashboard")
    return cmd


def dashboard(body, now):
    relays = body["relays"]
    require(isinstance(relays, list))
    print("Ingress              Updated (s ago)  Active flows    Bytes reported")
    for item in relays:
        relay = item["relay"]
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", relay))
        integer(item["updated"], 0, 2**53-1)
        age = now - item["updated"]
        users = records(item["users"])
        state = str(sum(r["active"] for r in users)) if 0 <= age <= 45 else "stale"
        print(f"{relay:20} {age:15} {state:13} {sum(r['bytes'] for r in users):16}")
        for row in users:
            active = row["active"] if state != "stale" else "-"
            print(f"  {row['user'][:12]:34}  {active:>12} {row['bytes']:16}")
    print("Failure minute (Unix UTC)  Reason         Count")
    for row in body["failures"]:
        integer(row["minute"], 0, 2**53-1)
        integer(row["total"], 0, 2**53-1)
        require(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", row["error"]))
        print(f"{row['minute']:24}  {row['error']:15} {row['total']}")


def admin(argv, request=post):
    params = vars(parser().parse_args(argv))
    op = params["op"]
    output = params.pop("output", None)
    full = params.pop("ids", False)
    if op == "assign":
        params["product"] = "bundle"
    if "id" in params:
        digest(params["id"])
    if "limit" in params:
        integer(params["limit"], 1, 24)
    if "days" in params:
        integer(params["days"], 0, 0 if params["product"] == "mk" else 3650)
    if op == "list":
        integer(params["offset"], 0, 2**31-1)
    if output is not None:
        # Reserve an exclusive file before issuance. Never echo the code to a log.
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            body = request("/route/admin", params)
            digest(body["id"])
            require(re.fullmatch(r"MK(?:-[A-Z0-9]{4}){4}", body["key"]))
            require(body["id"] == hashlib.sha256(body["key"].encode()).hexdigest())
            json.dump({"id": body["id"], "key": body["key"]}, f)
            f.flush()
            os.fsync(f.fileno())
        print("New key written to the designated private file.")
        return
    body = request("/route/admin", params)
    if op == "dashboard":
        dashboard(body, int(time.time()))
    elif op == "list":
        print("License ID | User prefix | Product | Category | Expires (Unix UTC) | Revoked | Bound | Flow limit")
        for row in body["licenses"]:
            digest(row["id"])
            user = row.get("user")
            if user is not None:
                digest(user)
            print(" | ".join([row["id"] if full else row["id"][:12], (user or "-")[:12]]
                             + [json.dumps(row.get(k)) for k in
                                ("product", "category", "expires", "revoked", "bound", "limit")]))
    else:
        require(body["ok"] is True)
        print("Accepted")


if __name__ == "__main__":
    try:
        admin(sys.argv[1:])
    except Exception as error:
        # Never print upstream bodies, unsanitized exceptions, or credentials.
        print(f"Administrative action failed ({type(error).__name__}). Verify status before retrying.", file=sys.stderr)
        sys.exit(1)
