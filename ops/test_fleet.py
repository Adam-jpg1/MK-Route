"""Offline provisioning regressions. No SSH or paid deployment."""
import json,subprocess,sys,tempfile,time
from monitor import discover, health, publish, snapshot
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    inv=root/"inventory.json"
    vault=root/"private"
    config=json.loads(Path("ops/regions.example.json").read_text().replace("192.0.2.","8.8.8."))
    inv.write_text(json.dumps(config))
    def run(action,ok=True):
        p=subprocess.run([sys.executable,"ops/fleet.py",action,inv,vault],capture_output=True,text=True)
        assert (p.returncode==0)==ok,(action,p.stderr)
        return p.stdout
    run("init")
    assert not list((vault/"client").rglob("server.key"))
    (vault/"la"/"extra-secret").write_text("unrelated")
    listing=run("preflight")
    assert "extra-secret" not in listing and listing.count("upstream/relay.der")==2
    run("adopt", False)
    (vault/"enrollment.json").unlink()
    run("preflight", False)
    run("adopt")
    assert "upstream" in run("preflight")
    inv.write_text(json.dumps(config).replace("mk-la","new-host"))
    run("preflight", False)
    inv.write_text(json.dumps(config))
    client=vault/"client"/"client.key"
    original=client.read_bytes()
    client.write_bytes(b"x"*32)
    run("preflight",False)
    client.write_bytes(original)

    # Synthetic telemetry exercises validation, publication and expiry offline.
    nodes,pair,target=config["nodes"],config["pair"],config["target"]
    sample=dict(available=True,target=target,active=1,bytes=100,errors=0,rejected=0,
                udp=1,units=1,setup_ms=2.31,arbitrary="not for publication")
    def rows():
        return {key:health(sample,target) for key in nodes}
    now=time.time()
    first=snapshot(nodes,rows(),now)
    publish(vault,first)
    assert "arbitrary" not in (vault/"registry.json").read_text()
    assert json.loads(run("discover"))["pair"]==[nodes[k]["address"] for k in pair]
    assert "READY" in run("dashboard")
    assert not discover(nodes,pair,first,now+121)
    assert not discover(nodes,pair,first,now-1)
    updates=rows()
    updates["la"]["bytes"]+=200
    updates["ny"]["bytes"]=0
    rates=snapshot(nodes,updates,now+10,first)["regional"]
    assert rates["la"]["payload_bps"]==160 and "payload_bps" not in rates["ny"]
    for fields in [dict(active=24),dict(errors=-1),dict(bytes=True),dict(available="true"),
                   dict(target="other"),dict(setup_ms=float("nan")),dict(units=None)]:
        reports=rows()
        reports["dal"]=health({**sample,**fields},target)
        bad=snapshot(nodes,reports,now)
        assert not bad["healthy"] and bad["regional"]["ny"]["reason"]=="upstream"
        publish(vault,bad)
        assert not json.loads(run("discover",False))["pair"]
    publish(vault,snapshot(nodes,rows(),now-130))
    assert "Stale" in run("dashboard",False)
    print("Enrollment lock, client trust, capacity, upstream withdrawal, payload rate and TTL passed")
    secret=vault/"ny"/"client.key"
    secret.chmod(0o644)
    run("preflight",False)
    secret.unlink()
    secret.symlink_to(vault/"la"/"client.key")
    run("preflight",False)
    for bad in ["127.0.0.1:42","169.254.169.254:80","168.63.129.16:80","8.8.8.8:443;"]:
        inv.write_text(json.dumps({**config,"target":bad}))
        run("preflight",False)
    print("private enrollment, file allowlist and invalid inventory checks passed")

from monitor import pressure
from cost import estimate
for cpu, ram, expected in [(30,40,True),(85,20,False),(10,80,False)]:
    assert pressure(health(sample,target),dict(CPUPerc=f"{cpu}%",MemPerc=f"{ram}%"))["available"] is expected
for bad in ("nan%", "inf%", "absent"):
    try:
        pressure(health(sample,target),dict(CPUPerc=bad,MemPerc="40%"))
    except ValueError:
        continue
    raise AssertionError(bad)
assert not health(dict(sample,data_slots_used=24),target)["available"]
assert estimate(10,"typical")["total_GB"]==1036.8
assert estimate(10,"typical",included=0)["excess_USD"]==10.37
assert estimate(10,"high")["vps"]==12
assert estimate(10,"low",duty=.5)["total_GB"]==243
print("Resource limits and cost arithmetic passed")
assert estimate(10,"typical")["monthly_active"]==240
assert estimate(10,"typical")["USD_per_MAU"]==.1
assert estimate(50,"typical")["ram_limit_MiB"]==3840

typical=estimate(100, "typical", duty=.25)
assert typical["monthly_active"]==600
assert typical["billed_GB_hour"]==.144 and typical["billed_GB_session"]==.288
assert typical["billed_GB_MAU"]==4.32 and typical["USD_per_MAU"]==.4
assert estimate(100, "high", duty=.25)["USD_per_MAU"]==1.36
assert estimate(100, "high", duty=.25,session_hours=1)["billed_GB_session"]==.45
# Four high-load users require two complete three-node groups, one partially filled.
assert estimate(4,"high",included=250)["excess_USD"]==4.72
