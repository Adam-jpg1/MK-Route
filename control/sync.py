"""Linux companion for a single relay. Never writes to the usage directory."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

from transport import MAX_BYTES, post


def require(valid):
    if not valid:
        raise ValueError("invalid control record")


def integer(value, low, high):
    require(type(value) is int and low <= value <= high)


def digest(value):
    require(isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value))


def records(rows, grants=False):
    require(type(rows) is list and len(rows) <= 256)
    users, tickets = set(), set()
    for row in rows:
        require(type(row) is dict)
        digest(row["user"])
        require(row["user"] not in users)
        users.add(row["user"])
        if grants:
            require(row.keys() == {"user", "hash", "limit", "expires"})
            digest(row["hash"])
            require(row["hash"] not in tickets)
            tickets.add(row["hash"])
            integer(row["limit"], 1, 24)
            integer(row["expires"], 1, 2**53-1)
        else:
            require(row.keys() == {"user", "active", "bytes"})
            integer(row["active"], 0, 32)
            integer(row["bytes"], 0, 2**53-1)
    return rows


def usage(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return []
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_size <= MAX_BYTES and st.st_nlink == 1)
        require(-5 <= time.time() - st.st_mtime <= 30)
        raw = stream.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES)
    return records(json.loads(raw)["users"])


def cycle(target, source, relay, request=post, clock=time.time):
    require(re.fullmatch("[A-Za-z0-9_-]{1,64}", relay))
    report = {"relay": relay, "users": usage(source)}
    data = request("/route/grants", report)
    now = int(clock())
    require(type(data) is dict and data.keys() == {"generated", "grants"})
    integer(data["generated"], now - 30, now + 5)
    if target.exists():
        previous = json.loads(target.read_bytes())
        require(data["generated"] >= previous["generated"])
    grants = records(data["grants"], grants=True)
    require(all(row["expires"] <= data["generated"] + 330 for row in grants))
    # Discard a grant that expired in transit without delaying other revocations.
    grants = data["grants"] = [row for row in grants if row["expires"] > now]
    temp = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    try:
        with temp:
            temp.write(json.dumps(data, separators=(",", ":")).encode())
            temp.flush()
            os.fsync(temp.fileno())
            os.fchmod(temp.fileno(), 0o640)
        os.replace(temp.name, target)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return len(grants)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        start = time.monotonic()
        try:
            n = cycle(Path(os.environ["MK_GRANTS"]), Path(os.environ["MK_USAGE"]),
                      os.environ["MK_RELAY_ID"])
            if args.once:
                print(f"Published {n} grants")
                return 0
        except Exception as error:
            print(f"Grant refresh failed ({type(error).__name__})", file=sys.stderr)
            if args.once:
                return 1
        time.sleep(max(1, 10 - (time.monotonic() - start)))


if __name__ == "__main__":
    sys.exit(main())
