"""Offline provisioning regressions. No SSH or paid deployment."""
import json,subprocess,sys,tempfile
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
    secret=vault/"ny"/"client.key"
    secret.chmod(0o644)
    run("preflight",False)
    secret.unlink()
    secret.symlink_to(vault/"la"/"client.key")
    run("preflight",False)
    for bad in ["127.0.0.1:42","169.254.169.254:80","168.63.129.16:80","8.8.8.8:443;"]:
        inv.write_text(json.dumps({**config,"target":bad}))
        run("check",False)
    print("private enrollment, file allowlist and invalid inventory checks passed")
