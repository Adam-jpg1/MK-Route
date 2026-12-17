"""Private fleet status. Only the authenticated health client talks to a relay."""
import json
import math
import os
import tempfile
from pathlib import Path

TTL = 120
COUNTERS = ("active", "bytes", "errors", "rejected", "udp", "units")


def health(data, target):
    """Retain only known scalar fields. A failed check must withdraw a node."""
    if not isinstance(data, dict) or data.get("target") != target:
        return {"available": False, "reason": "target"}
    if any(type(data.get(k)) is not int or not 0 <= data[k] < 2**64 for k in COUNTERS):
        return {"available": False, "reason": "counters"}
    ms = data.get("setup_ms")
    if type(ms) not in (int, float) or not 0 <= ms <= 13000 or not math.isfinite(ms):
        return {"available": False, "reason": "timing"}
    used = data.get("data_slots_used", data["active"])
    limit = data.get("data_slots_limit", 30)
    if type(used) is not int or type(limit) is not int or not 0 <= used <= limit <= 30:
        return {"available": False, "reason": "capacity"}
    ok = used < min(24,limit) and data.get("available") is True and data["active"] < 24
    return {**{k: data[k] for k in COUNTERS}, "setup_ms": round(ms, 2),
            "slots": used, "available": ok, "reason": "ready" if ok else "withdrawn"}


def snapshot(nodes, reports, now, previous=None):
    live = {}
    old = previous or {}
    elapsed = now - old.get("timestamp", 0)
    for name, node in nodes.items():
        row = reports[name]
        upstream = node.get("via")
        if row["available"] and upstream and not reports[upstream]["available"]:
            row["available"] = False
            row["reason"] = "upstream"
        if row["available"]:
            live[name] = node["address"]
        before = old.get("regional", {}).get(name, {}).get("bytes")
        if before is not None and 0 < elapsed <= TTL and row.get("bytes", -1) >= before:
            row["payload_bps"] = round((row["bytes"]-before)*8/elapsed)
    return {"timestamp": now, "healthy": live, "regional": reports}


def publish(vault, data):
    with tempfile.NamedTemporaryFile(dir=vault, mode="w", delete=False) as tmp:
        json.dump(data, tmp, allow_nan=False)
        tmp.flush()
        os.fsync(tmp.fileno())
    Path(tmp.name).replace(vault/"registry.json")


def discover(nodes, pair, report, now):
    """Only return complete ready ingress pairs from the approved inventory."""
    stamp = report["timestamp"]
    if type(stamp) not in (float, int) or not 0 <= now - stamp <= TTL:
        return []
    result = []
    for name in pair:
        for key in (name, nodes[name]["via"]):
            if (report["healthy"].get(key) != nodes[key]["address"]
                    or report["regional"][key]["available"] is not True):
                return []
        result.append(nodes[name]["address"])
    return result


def dashboard(nodes, pair, report, now):
    ready = discover(nodes, pair, report, now)
    print("Active/standby pair", "READY" if ready else "UNAVAILABLE")
    if not 0 <= now - report["timestamp"] <= TTL:
        print("Stale registry. Check the operator polling process and clock.")
        return False
    print(f"{'Node':12} {'State':12} {'Slots':>7} {'CPU%':>7} {'RAM%':>7} {'Payload B':>14} {'Payload b/s':>13} "
          f"{'Errors':>8} {'Rejected':>9} {'Setup ms':>10}")
    for name in nodes:
        data = report["regional"][name]
        print(f"{name:12} {data['reason']:12} {data.get('slots','-'):>7} {data.get('cpu_pct','-'):>7} {data.get('memory_pct','-'):>7} "
              f"{data.get('bytes','-'):>14} {data.get('payload_bps','-'):>13} "
              f"{data.get('errors','-'):>8} {data.get('rejected','-'):>9} "
              f"{data.get('setup_ms','-'):>10}")
    return bool(ready)


def pressure(data, sample):
    """Read one Docker stats sample for the 1 CPU / 256 MiB private relay."""
    def percent(field):
        raw = sample[field]
        if not isinstance(raw, str) or not raw.endswith("%"):
            raise ValueError("missing percentage")
        value = float(raw[:-1])
        if not 0 <= value <= 10000:
            raise ValueError("invalid percentage")
        return value

    cpu = percent("CPUPerc")
    memory = percent("MemPerc")
    data.update(cpu_pct=cpu, memory_pct=memory)
    if cpu >= 85 or memory >= 80:
        data.update(available=False, reason="pressure")
    return data
