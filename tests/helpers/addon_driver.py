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


# mitmproxy configures an addon as it loads it. RAWTCP is how its options for raw bytes stand
# then: on, or `off`, or `stuck`, on and not to be set off, or `none`, no such option.
RAW = {"rawtcp": True, "tcp_hosts": ["a"], "ignore_hosts": ["b"], "allow_hosts": ["c"], "stream_large_bodies": "1", "validate_inbound_headers": False}


class Options:
    def __init__(self, how):
        if how != "none":
            self.__dict__.update({n: v if how != "off" else n == "validate_inbound_headers" or type(v)() for n, v in RAW.items()})
        self.__dict__["how"] = how

    def __setattr__(self, name, value):
        if self.how != "stuck":
            self.__dict__[name] = value


def configure():
    if not hasattr(m, "configure"):
        return
    try:
        m.configure(set())
    except Exception as e:
        print(f"Addon error: {type(e).__name__}", file=sys.stderr)


if hasattr(m, "ctx"):
    m.ctx.options = Options(os.environ.get("RAWTCP", "on"))
configure()


def fire(hook, event):
    """Run a hook as mitmproxy does (addonmanager.safecall): an exception is logged, and
    the request goes on as if the hook had said nothing."""
    try:
        getattr(m, hook)(event)
    except Exception as e:
        print(f"Addon error: {type(e).__name__}", file=sys.stderr)


class Conn:
    def __init__(self, cid, sni=None):
        self.id = cid
        self.sni = sni  # the TLS server name the client gave, inside a tunnel


class Headers(dict):
    def items(self, multi=False):  # mitmproxy's: MULTI gives a header that comes twice, twice
        return super().items()


class Req:
    def __init__(self, host, method="GET", path="/", headers=None, pretty_host=None, content=b""):
        # host is the request-line authority (where the connection goes);
        # pretty_host is what mitmproxy derives from the Host header. They differ
        # only when a client spoofs the Host header, which is the case the
        # destination gate must survive; default them equal for every other test.
        self.host = host
        self.pretty_host = pretty_host if pretty_host is not None else host
        self.authority = ""  # a target written as a whole URL inside a tunnel keeps its own
        self.method = method
        self.path = path
        self.headers = Headers(headers or {})
        self.content = self.raw_content = content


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
    show(lines="|".join(m._session_allow(m._session_dir(args[0] if args else None))))
elif scenario == "allowed_tok":
    exact, suffix = m._load_allowlist(m._session_dir(args[0]))
    for h in args[1:]:
        show(**{h: m._is_allowed(h, exact, suffix)})
elif scenario == "connect_tok":
    f = Flow(args[1], "CONNECT", "-", _auth(args[0]))
    fire("http_connect", f)
    show(blocked=f.response is not None, status=getattr(f.response, "status_code", None))
elif scenario == "request_tok":
    f = Flow(args[1], "GET", "/", _auth(args[0]))
    fire("request", f)
    show(blocked=f.response is not None,
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "request_body":
    # token host method path body [NAME VALUE]: a header beside the token's, `\0` in VALUE a NUL
    extra = {args[5]: args[6].replace("\\0", "\0")} if len(args) > 6 else {}
    f = Flow(args[1], args[2], args[3], {**_auth(args[0]), **extra}, content=args[4].encode() if len(args) > 4 else b"")
    fire("request", f)
    show(blocked=f.response is not None,
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "request_ua":
    # token host method path user-agent
    h = _auth(args[0])
    if len(args) > 4 and args[4]:
        h["User-Agent"] = args[4]
        if args[4].startswith("git/") and args[2] == "POST":  # as git's own has it (git 2.56)
            h["Content-Type"] = f"application/x-{args[3].rsplit('/', 1)[-1]}-request"
    f = Flow(args[1], args[2], args[3], h)
    fire("request", f)
    show(blocked=f.response is not None,
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "tunnel_tok":
    # CONNECT carries the token; the inner request does not, and must inherit it.
    c = Flow(args[1], "CONNECT", "-", _auth(args[0]), cid="tc")
    fire("http_connect", c)
    r = Flow(args[2], "GET", "/", {}, cid="tc")
    fire("request", r)
    show(connect_blocked=c.response is not None, request_blocked=r.response is not None)
elif scenario == "disconnect_tok":
    # CONNECT stashes the token for the tunnel; after the client disconnects the
    # stash is dropped, so a later request on that conn id is untagged (blocked).
    c = Flow(args[1], "CONNECT", "-", _auth(args[0]), cid="dc")
    fire("http_connect", c)
    m.client_disconnected(Conn("dc"))
    r = Flow(args[1], "GET", "/", {}, cid="dc")
    fire("request", r)
    show(after_disconnect_blocked=r.response is not None)
elif scenario == "connect_badauth":
    # A malformed Proxy-Authorization is ignored (treated as no token).
    f = Flow(args[0], "CONNECT", "-", {"Proxy-Authorization": "garbage not-base64"})
    fire("http_connect", f)
    show(blocked=f.response is not None)
elif scenario == "request":
    f = Flow(args[0], args[1] if len(args) > 1 else "GET", args[2] if len(args) > 2 else "/", _session())
    fire("request", f)
    show(blocked=f.response is not None,
         status=getattr(f.response, "status_code", None),
         body=(f.response.content.decode() if f.response else "").splitlines()[0] if f.response else "")
elif scenario == "connect":
    f = Flow(args[0], "CONNECT", "-", _session())
    fire("http_connect", f)
    show(blocked=f.response is not None, status=getattr(f.response, "status_code", None),
         challenge=(f.response.headers.get("Proxy-Authenticate", "") if f.response else ""))
elif scenario == "responseheaders":
    f = Flow("x")
    f.response = m.http.Response.make(200, b"", {"content-type": args[0] if args else "text/plain"})
    m.responseheaders(f)
    show(stream=f.response.stream)
elif scenario == "request_spoof":
    # request-line host = args[0] (real dest), Host header = args[1] (spoof).
    f = Flow(args[0], "GET", "/SECRET", {**_session(), "Host": args[1]}, pretty_host=args[1])
    fire("request", f)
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
    fire("server_connect", d)
    show(aborted=d.server.error is not None, error=(d.server.error or ""))
elif scenario == "server_connect_resolve":
    # NAME [IP...] : monkeypatch getaddrinfo so a name resolves to given IPs; with none,
    # its lookup fails
    name, ips = args[0], args[1:]

    def lookup(host, *a, **k):
        if not ips:
            raise m.socket.gaierror(m.socket.EAI_AGAIN, "Temporary failure in name resolution")
        return [(2, 1, 6, "", (ip, 0)) for ip in ips]

    m.socket.getaddrinfo = lookup
    d = ConnData((name, 443))
    fire("server_connect", d)
    show(aborted=d.server.error is not None, error=(d.server.error or ""))
elif scenario == "tunnel_dest":
    # token host: a CONNECT that passes, then the upstream dial of that tunnel to a
    # non-public address -- the refusal is attributed through the CONNECT's token.
    c = Flow(args[1], "CONNECT", "-", _auth(args[0]), cid="td")
    fire("http_connect", c)
    d = ConnData((args[1], 443), cid="td")
    fire("server_connect", d)
    show(connect_blocked=c.response is not None, aborted=d.server.error is not None)
elif scenario == "names_host":
    # HOST [Host-header [AUTHORITY [TLS-NAME]]]: a request connected to HOST, `-` for no header; two
    # Host headers are one to the addon, as mitmproxy gives them: `a, b`
    f = Flow(args[0], "GET", "/", {**_session(), **({} if args[1] == "-" else {"Host": args[1]})})
    f.request.authority = args[2] if len(args) > 2 else ""
    f.client_conn.sni = args[3] if len(args) > 3 else None
    fire("request", f)
    show(status=getattr(f.response, "status_code", None), body=f.response.content.decode().splitlines()[0] if f.response else "")
elif scenario == "folding":
    # HOST: a request and a CONNECT to HOST, with N soft hyphens put in after its first letter
    n, h = int(args[1]), args[0]
    h = h[0] + "\u00ad" * n + h[1:]
    for hook in ("request", "http_connect"):
        f = Flow(h, "GET", "/", _session())
        fire(hook, f)
        show(**{hook: getattr(f.response, "status_code", None), "why": f.response.content.decode().splitlines()[0][-60:] if f.response else ""})
    f = Flow("api.github.com", "GET", "/", {**_session(), "Host": h})
    fire("request", f)
    show(named=getattr(f.response, "status_code", None))
elif scenario == "graphql_bytes":
    # one query, with an accent in it, in several encodings
    for enc in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-32-be", "latin-1"):
        show(**{enc: m._graphql_reads_only('{"query":"{ a(x: \\"é\\") }"}'.encode(enc))})
    show(empty=m._graphql_reads_only(b""))
elif scenario == "reads_only":
    # each document on stdin, one to a line as a JSON string: does its body read only?
    import json

    for line in sys.stdin:
        print(m._graphql_reads_only(json.dumps({"query": json.loads(line)}).encode()))
elif scenario == "request_undecodable":
    # token host method path: a body whose Content-Encoding mitmproxy cannot decode, where
    # reading `content` raises ValueError.
    class Undecodable(Req):
        content = property(lambda self: (_ for _ in ()).throw(ValueError("unknown encoding")), lambda self, v: None)

    f = Flow(args[1])
    f.request = Undecodable(args[1], args[2], args[3], _auth(args[0]))
    fire("request", f)
    show(blocked=f.response is not None, status=getattr(f.response, "status_code", None))
elif scenario == "request_with":
    # token host method path body [NAME: VALUE]...
    f = Flow(args[1], args[2], args[3], {**_auth(args[0]), **dict(a.split(": ", 1) for a in args[5:])}, content=args[4].encode())
    fire("request", f)
    show(status=getattr(f.response, "status_code", None), body=f.response.content.decode().splitlines()[0] if f.response else "")
elif scenario == "upstream_headers":
    # token host: what is left of the client's headers when the hooks have let it pass
    c = Flow(args[1], "CONNECT", "-", _auth(args[0]), cid="uh")
    fire("http_connect", c)
    r = Flow(args[1], "GET", "/", {**_auth(args[0]), "Accept": "*/*"}, cid="uh")
    fire("request", r)
    show(blocked=c.response is not None or r.response is not None,
         connect=",".join(c.request.headers), request=",".join(r.request.headers))
elif scenario == "http_only":
    # the options after mitmproxy has configured the addon, and each after someone sets it again
    show(**{n: getattr(m.ctx.options, n) for n in RAW})
    for n, v in RAW.items():
        setattr(m.ctx.options, n, v)
        configure()
        show(**{f"{n}_again": getattr(m.ctx.options, n)})
elif scenario == "dns":
    class Dns:
        server_conn, killed = Srv(("api.github.com", 53)), False

        def kill(self):
            self.killed = True

    f = Dns()
    fire("dns_request", f)
    show(killed=f.killed)
elif scenario == "hooks":
    # every hook the addon has, and whether it carries the guard
    fns = {n: f for n, f in vars(m).items() if callable(f) and getattr(f, "__module__", "") == "addon" and n[0] != "_"}
    show(**{n: hasattr(f, "__wrapped__") for n, f in sorted(fns.items())})
elif scenario == "faults":
    # HOOK HOST [METHOD PATH]: each of the addon's own functions in turn raises. `reached`
    # names those the hook called, `open` those after which nothing was refused, `early`
    # the logs written before the refusal was set.
    hook, host, *rest = args
    reached, opened, early = [], [], []

    def refused():
        return (ev.server.error if hook == "server_connect" else ev.response) is not None

    names = [n for n, f in vars(m).items() if callable(f) and getattr(f, "__module__", "") == "addon" and n[0] == "_" and not isinstance(f, type)]
    for name in names:
        # alone, then with the guard's own words failing beside it
        for also in (name, "_not_judged"):
            real, calls = {n: getattr(m, n) for n in (name, also)}, []

            def broken(*a, _calls=calls, **k):
                _calls.append(refused())
                raise RuntimeError("put in by the test")

            for n in real:
                setattr(m, n, broken)
            if hook == "server_connect":
                ev = ConnData((host, 443), cid="fc")
            else:
                ev = Flow(host, *(rest or ["GET", "/"]), headers=_session(), content=b'{"query":"mutation { a }"}')
            fire(hook, ev)
            for n, f in real.items():
                setattr(m, n, f)
            if calls and also == name:
                reached.append(name)
            if calls and not refused():
                opened.append(name)
            if calls and name.startswith("_log_") and not calls[0]:
                early.append(name)
    show(reached=",".join(reached), open=",".join(opened), early=",".join(early))
else:
    sys.exit(f"unknown scenario {scenario}")
