"""Control requests are HTTPS only with no proxy or redirect following."""
import http.client
import json
import os
import re
import ssl
import stat
from urllib.parse import urlsplit

MAX_BYTES = 256 * 1024


def credential(name):
    fd = os.open(os.environ[name + "_FILE"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077
                or st.st_nlink != 1 or st.st_uid != os.geteuid() or st.st_size > 1024):
            raise ValueError("unsafe token file")
        token = stream.read(1025).decode("ascii").rstrip("\r\n")
    if not re.fullmatch(r"[!-~]{32,1024}", token):
        raise ValueError("invalid token")
    return token


def post(path, body):
    token = credential({"/route/admin": "ADMIN_TOKEN", "/route/grants": "RELAY_TOKEN"}[path])
    origin = os.environ["MK_CONTROL_URL"]
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[1-9][0-9]{0,4})?/?", origin):
        raise ValueError("expected HTTPS origin")
    url = urlsplit(origin)
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.query or url.fragment or url.path not in ("", "/")):
        raise ValueError("expected HTTPS origin")
    conn = http.client.HTTPSConnection(url.hostname, url.port or 443, timeout=6,
                                      context=ssl.create_default_context())
    try:
        conn.request("POST", path, json.dumps(body).encode(), {
            "Authorization": "Bearer " + token, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        bound = 2 * 1024 * 1024 if path == "/route/admin" else MAX_BYTES
        raw = response.read(bound + 1)
        if len(raw) > bound:
            raise ValueError("oversize response")
        return json.loads(raw)
    finally:
        conn.close()
