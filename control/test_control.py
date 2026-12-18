"""Local protocol and deployment checks. No real credentials or network required."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import patch

from admin import admin
from ingress import plan
from sync import cycle, records
from transport import post, credential, MAX_BYTES


class ControlTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.grants = self.root / "grants.json"
        self.source = self.root / "usage.json"
        self.user = secrets.token_hex(32)
        self.row = {"user": self.user, "hash": secrets.token_hex(32), "expires": 1100, "limit": 4}
        self.data = {"generated": 1000, "grants": [self.row]}
        self.usage = {"user": self.user, "active": 3, "bytes": 234}

    def refresh(self):
        def server(path, body):
            self.assertEqual(path, "/route/grants")
            self.assertEqual(body["relay"], "la")
            self.assertEqual(body["users"], [self.usage] if self.source.exists() else [])
            return self.data
        return cycle(self.grants, self.source, "la", server, lambda: 1000)

    def test_initial_publication_usage_and_revoke(self):
        self.assertEqual(self.refresh(), 1)
        self.assertEqual(self.grants.stat().st_mode & 0o777, 0o640)
        self.assertEqual(json.loads(self.grants.read_bytes()), self.data)
        self.source.write_text(json.dumps({"users": [self.usage]}))
        self.data = {"generated": 1001, "grants": []}
        self.assertEqual(self.refresh(), 0)
        self.assertEqual(json.loads(self.grants.read_bytes()), self.data)
        self.data["generated"] = 1000
        with self.assertRaises(ValueError):
            self.refresh()

    def test_bad_policy_never_replaces_last_snapshot(self):
        self.refresh()
        prior = self.grants.read_bytes()
        for delta in [dict(limit=0), dict(limit=25), dict(limit=True), dict(hash="x"),
                      dict(user=None), dict(expires=1331), dict(payload="deny")]:
            self.data["grants"] = [{**self.row, **delta}]
            with self.assertRaises(ValueError):
                self.refresh()
            self.assertEqual(self.grants.read_bytes(), prior)
        for stamp in (1006, 969, True):
            self.data = dict(generated=stamp, grants=[])
            with self.assertRaises(ValueError):
                self.refresh()
        self.data = dict(generated=1001, grants=[dict(self.row, expires=999)])
        self.assertEqual(self.refresh(), 0)

    def test_invalid_usage_and_limit(self):
        for rows in [[self.usage]*2, [dict(self.usage, bytes=-1)], [dict(self.usage, active=33)],
                     [dict(self.usage, active=True)], [dict(self.usage, secret="unknown")]]:
            with self.assertRaises(ValueError):
                records(rows)
        with self.assertRaises(ValueError):
            records([dict(self.usage, user="%064x" % i) for i in range(257)])
        with self.assertRaises(ValueError):
            records([self.row, dict(self.row, user=secrets.token_hex(32))], grants=True)
        self.source.write_bytes(b"0" * (MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            self.refresh()
        self.source.write_text('{"users":[]}')
        os.utime(self.source, (1, 1))
        with self.assertRaises(ValueError):
            self.refresh()

    def test_token_permissions_and_transport(self):
        path = self.root/"token"
        key = secrets.token_hex(32)
        path.write_text(key)
        path.chmod(0o600)
        with patch.dict(os.environ, RELAY_TOKEN_FILE=str(path)):
            self.assertEqual(credential("RELAY_TOKEN"),key)
            for url in ["http://example.org", "https://example.org/key", "https://test@example.org"]:
                with patch.dict(os.environ, MK_CONTROL_URL=url):
                    with self.assertRaises(ValueError):
                        post("/route/grants", {})
            with patch.dict(os.environ, MK_CONTROL_URL="https://example.org"), patch("transport.http.client.HTTPSConnection") as http:
                http.return_value.getresponse.return_value.status = 302
                with self.assertRaises(RuntimeError):
                    post("/route/grants", {})
                self.assertEqual(http.call_count, 1)
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                credential("RELAY_TOKEN")

    def test_admin(self):
        key = "MK-" + "-".join(secrets.token_hex(2).upper() for _ in range(4))
        key_id = hashlib.sha256(key.encode()).hexdigest()
        path = self.root/"private"
        called = []
        def server(url, data):
            self.assertEqual(url, "/route/admin")
            called.append(data)
            if data["op"] == "generate":
                return {"id":key_id, "key":key}
            if data["op"] == "list":
                return {"licenses":[{"id":key_id,"user":self.user}]}
            if data["op"] == "dashboard":
                return {"relays":[{"relay":"la","updated":int(time.time()),"users":[self.usage]}],
                        "failures":[{"minute":1000,"error":"invalid","total":2}]}
            return {"ok":True}
        out = io.StringIO()
        opts = ["--category","beta","--days","30","--limit","5"]
        args = ["generate","route","--output",str(path),*opts]
        with redirect_stdout(out):
            admin(args,server)
            self.assertEqual(json.loads(path.read_text())["key"],key)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):
                admin(args,server)
            self.assertEqual(len(called),1)
            admin(["assign",key_id,*opts],server)
            self.assertEqual(called[-1]["product"],"bundle")
            for cmd in [["list"],["dashboard"],["limit",key_id,"--limit","4"],
                        ["revoke",key_id],["reset",key_id]]:
                admin(cmd,server)
        for sensitive in (key,key_id,self.user):
            self.assertNotIn(sensitive,out.getvalue())
        self.assertIn("invalid",out.getvalue())

    def test_deployment(self):
        nodes = {"la":{"address":"1.1.1.1:41403","via":"dal"},"dal":{"address":"8.8.8.8:41403"}}
        inv = {"nodes":nodes,"pair":["la","ny"],"target":"8.8.4.4:41601"}
        image = "sha256:" + "a"*64
        cmd = plan(inv,"la",image)
        self.assertIn("licensed-forward",cmd)
        self.assertIn("licensed-ready",cmd[cmd.index("--health-cmd")+1])
        self.assertIn("MK_GRANTS=/authorization/grants.json",cmd)
        self.assertIn("MK_USAGE=/metrics/usage.json",cmd)
        self.assertTrue(any("dst=/authorization,readonly" in x for x in cmd))
        with self.assertRaises(ValueError):
            plan(inv,"dal",image)
        for target in ["169.254.169.254:80", "10.0.0.1:1", "1.1.1.1:443", "8.8.8.8:22", "8.8.8.8:41403", "1.1.1.1:41403"]:
            with self.assertRaises(ValueError):
                plan(dict(inv,target=target),"la",image)


if __name__=="__main__":
    unittest.main()
