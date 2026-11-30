"""Load components/allowlist_addon.py with its config redirected, run one
scenario named on the command line, print results as key=value lines.

usage: addon_driver.py ADDON CONFIG_DIR SCENARIO [args...]
The mitmproxy stub must be importable as `mitmproxy.http`: its directory is
ADDON_STUB_DIR, put on sys.path here, since PYTHONPATH is ignored under -I (the coverage
stage's interpreter words, #504)."""
import base64
import importlib.util
import os
import sys
from pathlib import Path

if os.environ.get("ADDON_STUB_DIR"):
    sys.path.insert(0, os.environ["ADDON_STUB_DIR"])
addon_path, config_dir, scenario, *args = sys.argv[1:]
spec = importlib.util.spec_from_file_location("addon", addon_path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.CONFIG_DIR = Path(config_dir)
m.ALLOWLIST_PATH = m.CONFIG_DIR / "allowlist.txt"
m.BLOCKED_LOG_PATH = m.CONFIG_DIR / "blocked.log"


class Conn:
    def __init__(self, cid):
        self.id = cid


class Req:
    def __init__(self, host, method="GET", path="/", headers=None, pretty_host=None, content=b""):
        # host is the request-line authority (where the connection goes);
        # pretty_host is what mitmproxy derives from the Host header. They differ
        # only when a client spoofs the Host header, which is the case the
        # destination gate must survive; default them equal for every other test.
        self.host = host
        self.pretty_host = pretty_host if pretty_host is not None else host
        self.method = method
        self.path = path
        self.headers = headers if headers is not None else {}
        self.content = content


class Flow:
    def __init__(self, host, method="GET", path="/", headers=None, cid="c1", pretty_host=None, content=b""):
        self.request = Req(host, method, path, headers, pretty_host, content)
        self.response = None
        self.client_conn = Conn(cid)


class Srv:
    def __init__(self, address):
        self.address = address
        self.error = None


class ConnData:
    def __init__(self, address, cid=None):
        self.server = Srv(address)
        if cid is not None:
            self.client = Conn(cid)


def _session():
    """The live session the plain scenarios speak for (DRIVE_TOKEN), since the proxy
    serves sessions only; empty when the test wants an anonymous client."""
    return _auth(os.environ.get("DRIVE_TOKEN", ""))


def _auth(token):
    if not token or token == "none":
        return {}
    return {"Proxy-Authorization": "Basic " + base64.b64encode(f"{token}:".encode()).decode()}


def show(**kv):
    for k, v in kv.items():
        print(f"{k}={v}")


if scenario == "parse":
    exact, suffix = m._load_allowlist()
    show(exact=",".join(sorted(exact)), suffix=",".join(suffix))
elif scenario == "allowed":
    exact, suffix = m._load_allowlist()
    for h in args:
        show(**{h: m._is_allowed(h, exact, suffix)})
elif scenario == "owner_alive":
    show(alive=m._owner_alive(Path(args[0])))
elif scenario == "session_allow":
    show(lines="|".join(m._session_allow(args[0] if args else None)))
elif scenario == "allowed_tok":
    exact, suffix = m._load_allowlist(args[0])
    for h in args[1:]:
        show(**{h: m._is_allowed(h, exact, suffix)})
elif scenario == "connect_tok":
    f = Flow(args[1], "CONNECT", "-", _auth(args[0]))
    m.http_connect(f)
    show(blocked=f.response is not None, status=getattr(f.response, "status_code", None))
elif scenario == "request_tok":
    f = Flow(args[1], "GET", "/", _auth(args[0]))
    m.request(f)
    show(blocked=f.response is not None,
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "request_body":
    # token host method path body
    f = Flow(args[1], args[2], args[3], _auth(args[0]), content=args[4].encode() if len(args) > 4 else b"")
    m.request(f)
    show(blocked=f.response is not None,
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "request_ua":
    # token host method path user-agent
    h = _auth(args[0])
    if len(args) > 4 and args[4]:
        h["User-Agent"] = args[4]
    f = Flow(args[1], args[2], args[3], h)
    m.request(f)
    show(blocked=f.response is not None,
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "tunnel_tok":
    # CONNECT carries the token; the inner request does not, and must inherit it.
    c = Flow(args[1], "CONNECT", "-", _auth(args[0]), cid="tc")
    m.http_connect(c)
    r = Flow(args[2], "GET", "/", {}, cid="tc")
    m.request(r)
    show(connect_blocked=c.response is not None, request_blocked=r.response is not None)
elif scenario == "disconnect_tok":
    # CONNECT stashes the token for the tunnel; after the client disconnects the
    # stash is dropped, so a later request on that conn id is untagged (blocked).
    c = Flow(args[1], "CONNECT", "-", _auth(args[0]), cid="dc")
    m.http_connect(c)
    m.client_disconnected(Conn("dc"))
    r = Flow(args[1], "GET", "/", {}, cid="dc")
    m.request(r)
    show(after_disconnect_blocked=r.response is not None)
elif scenario == "connect_badauth":
    # A malformed Proxy-Authorization is ignored (treated as no token).
    f = Flow(args[0], "CONNECT", "-", {"Proxy-Authorization": "garbage not-base64"})
    m.http_connect(f)
    show(blocked=f.response is not None)
elif scenario == "request":
    f = Flow(args[0], args[1] if len(args) > 1 else "GET", args[2] if len(args) > 2 else "/", _session())
    m.request(f)
    show(blocked=f.response is not None,
         status=getattr(f.response, "status_code", None),
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "connect":
    f = Flow(args[0], "CONNECT", "-", _session())
    m.http_connect(f)
    show(blocked=f.response is not None, status=getattr(f.response, "status_code", None),
         challenge=(f.response.headers.get("Proxy-Authenticate", "") if f.response else ""))
elif scenario == "responseheaders":
    f = Flow("x")
    f.response = m.http.Response.make(200, b"", {"content-type": args[0] if args else "text/plain"})
    m.responseheaders(f)
    show(stream=f.response.stream)
elif scenario == "request_spoof":
    # request-line host = args[0] (real dest), Host header = args[1] (spoof).
    f = Flow(args[0], "GET", "/SECRET", _session(), pretty_host=args[1])
    m.request(f)
    show(blocked=f.response is not None,
         gated_host=args[0], header_host=args[1])
elif scenario == "public":
    for ip in args:
        show(**{ip: m._addr_is_public(ip)})
elif scenario == "forbidden":
    # literal IPs only (no DNS); prints the reason or "OK"
    for h in args:
        show(**{h: (m._forbidden_destination(h) or "OK")})
elif scenario == "server_connect":
    # args[0] host, args[1] port; literal or (with resolve) a name
    d = ConnData((args[0], int(args[1]) if len(args) > 1 else 443))
    m.server_connect(d)
    show(aborted=d.server.error is not None, error=(d.server.error or ""))
elif scenario == "server_connect_resolve":
    # NAME IP1 [IP2...] : monkeypatch getaddrinfo so a name resolves to given IPs
    name, ips = args[0], args[1:]
    m.socket.getaddrinfo = lambda host, *a, **k: [(2, 1, 6, "", (ip, 0)) for ip in ips]
    d = ConnData((name, 443))
    m.server_connect(d)
    show(aborted=d.server.error is not None)
elif scenario == "tunnel_dest":
    # token host: a CONNECT that passes, then the upstream dial of that tunnel to a
    # non-public address -- the refusal is attributed through the CONNECT's token.
    c = Flow(args[1], "CONNECT", "-", _auth(args[0]), cid="td")
    m.http_connect(c)
    d = ConnData((args[1], 443), cid="td")
    m.server_connect(d)
    show(connect_blocked=c.response is not None, aborted=d.server.error is not None)
else:
    sys.exit(f"unknown scenario {scenario}")
