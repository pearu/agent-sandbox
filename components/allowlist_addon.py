"""
mitmproxy addon for agent-sandbox — host allowlist enforcement.

Reads ~/.config/agent-sandbox/allowlist.txt on every request and lets
through only hosts that match. Lines are exact hostnames; a leading dot
(".github.com") makes the line match the host AND its subdomains.

Per-session additions (`agent-sandbox --allow HOST`) are read from
<session base>/session.*/allow.txt, where <session base> is
$AGENT_SANDBOX_SESSION_BASE, else $XDG_RUNTIME_DIR/agent-sandbox.<uid>,
else /tmp/agent-sandbox.<uid> -- the same rule the engine uses. A session's
allow.txt is honoured only while the process stamped in its owner.id
("<pid> <start-time>") is alive, so a session that dies without cleaning up
cannot leave a host open, and a recycled PID is never mistaken for the
owner. Note the proxy is shared: while a session lives, its --allow hosts
are reachable from every concurrent session.

Blocked requests return HTTP 403 and are logged to
~/.config/agent-sandbox/blocked.log (one line per attempt) so you can
review what the agent tried to reach and decide whether to add it.
A refusal that belongs to a live session is ALSO appended to that session's own
<session dir>/refused.log, when the engine created one ("<ts>\t<host>\t<method>\t<why>",
why one of allowlist, [deny], retrieve-only, git refuse, git push, non-public): the
engine binds that one file read-only into the sandbox, so the session learns at
once what it was refused (the claude profile's PostToolUse hook reports it).
blocked.log itself records every session of every project and is never bound in.

Per-session --allow is scoped to its own session, not shared: the engine gives
each session that uses --allow a random token, points that sandbox's proxy URL
at http://<token>@127.0.0.1:8888, and stores the token in the session dir. A
request carries the token in its Proxy-Authorization header (on CONNECT for
HTTPS, on each request for plain HTTP); the addon maps it back to the one live
session and applies the global allowlist plus ONLY that session's --allow. So
one session's --allow is never reachable from another. The global
allowlist.txt still applies to everyone.

A REQUEST BELONGS TO A LIVE SESSION, OR IT IS REFUSED. The token is also what a
session's subtractions hang on -- its [deny], retrieve-only and git refusal -- and
for a subtraction an anonymous client is the widest one: a request without a token
used to get the global allowlist, so a client that did not send it (git, whose
libcurl waits for a challenge) or an agent that dropped it from HTTPS_PROXY was out
of reach of all three (measured on mitmproxy 12.2.2). A request with no token, or
with the token of a session that is not alive, gets 407 Proxy Authentication
Required with a Basic challenge, on CONNECT and on a plain request alike: a client
holding the credentials in its proxy URL then sends them (measured: git retries the
CONNECT with them), and one without has nothing to send. The engine mints a token
for every proxied launch.

A session whose dir holds hosts-public.txt ([net] hosts = public) is not gated by
the allowlist: every host passes it. Its [deny], retrieve-only and git refusals
still apply, and so does the non-public refusal in `server_connect`, so it reaches
every PUBLIC host and nothing on this machine or its LAN.

No restart needed when editing the allowlist; the file is re-read on
each request.

WHAT THE PROXY CANNOT JUDGE, IT REFUSES. mitmproxy logs an exception that an addon's
hook raises and goes on with the request, so a hook that decides carries a guard
(`_refuses_with`) that turns any exception into a refusal, "not judged" in blocked.log.
A refusal is set before it is logged, and a log that cannot be written changes nothing.
A list that is there but cannot be read refuses, whichever list it is: read as empty, a
[deny] or a git refusal would be lost in silence. So does a name that cannot be looked up.

THE PROXY PASSES HTTP ONLY, WebSocket with it. mitmproxy relays bytes in a tunnel that it
does not take for HTTP as they are, and calls no hook here that judges a request; so its
options for that are set off (`configure`), whatever the command line or its config.yaml
says, and until they are, every request is refused. What it takes for DNS, by the port, is
refused too (`dns_request`).

The allowlist decides on the destination the proxy actually dials, not on a
client-supplied Host header: `GET http://<dest>/` with `Host: <allowlisted>`
is judged on <dest>. And because the proxy runs on the host, a destination that
resolves to a non-public address -- loopback, a private LAN, link-local (cloud
metadata) -- is refused before the socket opens, even if its NAME is on the
allowlist (an allowlisted name that resolves to loopback, or a public name under
DNS rebinding, would otherwise reach a host-local service). See `server_connect`.

HTTPS is refused at the CONNECT stage for hosts not in the allowlist, so a
blocked host never sees a connection from this machine (mitmproxy would
otherwise open a TCP+TLS connection to it, to mirror its certificate, before
the inner request could be checked). The client sees "CONNECT tunnel
failed, response 403"; blocked.log records the host with method CONNECT.
Requests inside an allowed tunnel are still checked per request, so paths
are logged and a Host header naming another host is refused.

Response bodies are streamed to the client as they arrive instead of being
buffered to completion (mitmproxy's default), and the systemd unit runs
mitmdump with http2=false. Together these take downloads and streaming LLM
replies from ~1 MB/s with the first byte at the very end to near-native
speed. Nothing here inspects response bodies, so streaming costs nothing;
every allowlist decision is made before a body flows.
"""

from __future__ import annotations

import base64
import datetime
import functools
import ipaddress
import logging
import os
import re
import socket
from collections.abc import Callable
from pathlib import Path

from mitmproxy import ctx, http


CONFIG_DIR = Path.home() / ".config" / "agent-sandbox"
ALLOWLIST_PATH = CONFIG_DIR / "allowlist.txt"
BLOCKED_LOG_PATH = CONFIG_DIR / "blocked.log"

logger = logging.getLogger(__name__)


def _session_base() -> Path:
    override = os.environ.get("AGENT_SANDBOX_SESSION_BASE")
    if override:
        return Path(override)
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    # Match the engine's _as_session_base: it falls back to /tmp when the runtime
    # dir is not a writable directory, so require writability here too, or the
    # addon would look in a different base and silently ignore --allow.
    if not (runtime.is_dir() and os.access(runtime, os.W_OK)):
        runtime = Path("/tmp")
    return runtime / f"agent-sandbox.{os.getuid()}"


SESSION_BASE = _session_base()


class _Unreadable(Exception):
    """What the addon needs and cannot have: a list that is there and cannot be read, a
    name's address, a proxy that passes HTTP only. Its text is for the client too: the file's or the host's name and the
    reason, no path."""


def _read_lines(path: Path) -> list[str] | None:
    """The lines of `path`, or None when there is no such file. A byte that is not UTF-8
    stays in its own line (as a surrogate), so it spoils that line and no other."""
    try:
        text = path.read_text(encoding="utf-8", errors="surrogateescape")
    except FileNotFoundError:
        return None
    except OSError as e:
        raise _Unreadable(f"{path.name} cannot be read ({e.strerror})") from e
    return text.splitlines()


def _shown(text: str) -> str:
    """`text` as it can be written anywhere: a byte that was not UTF-8, which mitmproxy
    and `_read_lines` keep as a surrogate, is shown as \\xNN."""
    text = re.sub(r"[\udc80-\udcff]", lambda m: f"\\x{ord(m[0]) - 0xDC00:02x}", text)
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def _owner_alive(owner_file: Path) -> bool:
    """True iff the process stamped in owner.id ("<pid> <start-time>") still runs.

    The start-time (field 22 of /proc/<pid>/stat) is compared too, so a
    recycled PID is never mistaken for the original owner.
    """
    try:
        pid, start = owner_file.read_text().split()[:2]
        stat = Path(f"/proc/{int(pid)}/stat").read_text()
    except (OSError, ValueError):
        return False
    fields = stat.rsplit(")", 1)[1].split()  # fields after "(comm)"; [0] is field 3
    return len(fields) > 19 and fields[19] == start


# CONNECT establishes an HTTPS tunnel; the token rides its Proxy-Authorization
# header, but the requests inside the tunnel do not resend it. Remember, per
# client connection, the token seen at CONNECT so those inner requests inherit
# it. Bounded by concurrent client connections; entries are dropped on disconnect.
_conn_token: dict[str, str] = {}


def _token_from(flow: http.HTTPFlow) -> str | None:
    """The session token in a request's Proxy-Authorization (Basic <b64 token:>),
    or None. The username field is the token; the password is unused."""
    try:
        auth = flow.request.headers.get("Proxy-Authorization")
    except Exception:
        return None
    if not auth or not auth.lower().startswith("basic "):
        return None
    try:
        user = base64.b64decode(auth.split(" ", 1)[1]).decode().split(":", 1)[0]
    except Exception:
        return None
    return user or None


def _strip_proxy_auth(flow: http.HTTPFlow) -> None:
    """Never forward the session token upstream."""
    if "Proxy-Authorization" in flow.request.headers:
        del flow.request.headers["Proxy-Authorization"]


def _session_dir(token: str | None) -> Path | None:
    """The directory of the live session whose proxy.token matches `token`, or None. The
    one identity the proxy has. A hook asks once and reads the session's lists from the
    answer: a second search that failed would lose them."""
    if not token or not SESSION_BASE.is_dir():
        return None
    for session in sorted(SESSION_BASE.glob("session.*")):
        tok, owner = session / "proxy.token", session / "owner.id"
        try:
            if (
                tok.is_file()
                and owner.is_file()
                and tok.read_text(encoding="utf-8", errors="surrogateescape").strip() == token
                and _owner_alive(owner)
            ):
                return session
        except OSError:
            continue
    return None


def _session_lines(session: Path | None, name: str) -> list[str] | None:
    """The lines of the session's file `name`; None without the file, or a session."""
    return None if session is None else _read_lines(session / name)


def _session_has(session: Path | None, name: str) -> bool:
    """Does the session have the file `name`? One whose presence is what counts is read
    all the same, so that one that is there and unreadable refuses."""
    return _session_lines(session, name) is not None


def _session_allow(session: Path | None) -> list[str]:
    """--allow lines of the session. No session means no per-session grants (global list
    only), so one session's --allow is never visible to another."""
    return _session_lines(session, "allow.txt") or []


def _session_deny(session: Path | None) -> list[str]:
    """[deny] lines of the session (#221): hosts taken out of what the global allowlist
    and the session's own grant, for that session only. The engine has already left out
    any that would take a host the agent's profile needs."""
    return _session_lines(session, "deny.txt") or []


def _session_retrieve_only(session: Path | None) -> list[str] | None:
    """The session's retrieve-only exemptions (#223), or None when it is not
    retrieve-only. The file's presence turns it on; its lines are the hosts it does
    not apply to -- the agent profile's own (its API), which the agent cannot work
    without."""
    return _session_lines(session, "retrieve-only.txt")


# GraphQL, for `gh` (#223): it reads issues and pull requests by POSTing a query to
# api.github.com/graphql, and writes them by POSTing a mutation to the same place.
GRAPHQL_HOSTS = {"api.github.com"}
GRAPHQL_PATHS = {"/graphql", "/api/graphql"}


def _graphql_strip(doc: str) -> str:
    """A GraphQL document with its strings and comments removed, so a keyword can
    only be matched where it is syntax."""
    out, i, n = [], 0, len(doc)
    while i < n:
        if doc.startswith('"""', i):
            j = doc.find('"""', i + 3)
            i = n if j < 0 else j + 3
        elif doc[i] == '"':
            j = i + 1
            while j < n and doc[j] != '"':
                j += 2 if doc[j] == "\\" else 1
            i = j + 1
        elif doc[i] == "#":
            j = doc.find("\n", i)
            i = n if j < 0 else j
        else:
            out.append(doc[i])
            i += 1
    return "".join(out)


def _graphql_reads_only(body: bytes) -> bool:
    """True when every operation in a GraphQL request body is a query. A mutation
    or a subscription anywhere in a document refuses it, whichever operation the
    request names: conservative, since a document is cheap to resend as a query.
    A body that is not a GraphQL request refuses too."""
    import json

    try:
        payload = json.loads(body or b"null")
    except ValueError:
        return False
    items = payload if isinstance(payload, list) else [payload]
    if not items:
        return False
    for item in items:
        doc = item.get("query") if isinstance(item, dict) else None
        if not isinstance(doc, str):
            return False
        if re.search(r"\b(mutation|subscription)\b", _graphql_strip(doc)):
            return False
    return True


def _retrieve_refusal(flow: http.HTTPFlow, session: Path) -> str | None:
    """Why a retrieve-only session's request is refused, or None to let it pass."""
    exempt = _session_retrieve_only(session)
    if exempt is None:
        return None
    host, method = flow.request.host, flow.request.method.upper()
    ex_exact: set[str] = set()
    ex_suffix: list[str] = []
    _parse(exempt, ex_exact, ex_suffix)
    if _is_allowed(host, ex_exact, ex_suffix):
        return None
    if _is_git_push(flow):  # whatever [net] git says: a retrieve-only session never pushes
        return "a git push (this session is retrieve-only: it reads, it does not publish)"
    # A fetch reads, as a query does (#280); the request handler refused it already
    # where [net] git = refuse.
    if method in ("GET", "HEAD") or _is_git_fetch(flow):
        return None
    if method == "POST" and host in GRAPHQL_HOSTS and flow.request.path.split("?", 1)[0] in GRAPHQL_PATHS:
        if _graphql_reads_only(getattr(flow.request, "content", b"")):
            return None
        return "a GraphQL mutation (this session is retrieve-only: it reads, it does not publish)"
    return f"{method} (this session is retrieve-only: GET and HEAD only)"


GIT_SERVICES = ("git-upload-pack", "git-receive-pack")


def _is_git_transport(flow: http.HTTPFlow) -> bool:
    """Git's smart-HTTP transport (#224): the ref advertisement
    (`/info/refs?service=git-upload-pack|git-receive-pack`), the pack endpoints
    (`.../git-upload-pack`, `.../git-receive-pack`), or anything git itself sends
    (`User-Agent: git/...`), whichever host it goes to."""
    path, _, query = flow.request.path.partition("?")
    if path.endswith("/info/refs") and any(f"service={svc}" in query for svc in GIT_SERVICES):
        return True
    if path.endswith(tuple("/" + svc for svc in GIT_SERVICES)):
        return True
    ua = flow.request.headers.get("User-Agent", "") or ""
    return ua.lower().startswith("git/")


def _is_git_push(flow: http.HTTPFlow) -> bool:
    """Git's smart-HTTP PUSH: the receive-pack advertisement or endpoint. A fetch
    (upload-pack) is not one."""
    path, _, query = flow.request.path.partition("?")
    if path.endswith("/info/refs") and "service=git-receive-pack" in query:
        return True
    return path.endswith("/git-receive-pack")


def _is_git_fetch(flow: http.HTTPFlow) -> bool:
    """Git's smart-HTTP FETCH (#280): the upload-pack advertisement or endpoint, by its
    path, not by git's user agent -- a user agent says nothing about what a POST does."""
    if _is_git_push(flow):
        return False
    path, _, query = flow.request.path.partition("?")
    if path.endswith("/info/refs") and "service=git-upload-pack" in query:
        return True
    return path.endswith("/git-upload-pack")


def _parse(lines: list[str], exact: set[str], suffix: list[str]) -> None:
    """Add allowlist lines to (exact_hosts, suffix_patterns).

    A line "github.com" matches only "github.com".
    A line ".github.com" matches "github.com" and "*.github.com".
    """
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("."):
            exact.add(line[1:])
            suffix.append(line)
        else:
            exact.add(line)


def _is_denied(host: str, session: Path) -> bool:
    exact: set[str] = set()
    suffix: list[str] = []
    _parse(_session_deny(session), exact, suffix)
    return _is_allowed(host, exact, suffix)


def _load_allowlist(session: Path | None = None) -> tuple[set[str], list[str]]:
    exact: set[str] = set()
    suffix: list[str] = []
    _parse(_read_lines(ALLOWLIST_PATH) or [], exact, suffix)
    _parse(_session_allow(session), exact, suffix)
    return exact, suffix


def _is_allowed(host: str, exact: set[str], suffix: list[str]) -> bool:
    if host in exact:
        return True
    return any(host.endswith(s) for s in suffix)


def _addr_is_public(ip: str) -> bool:
    """True iff `ip` is a globally routable address. Loopback, private, link-local,
    unique-local, unspecified, multicast and reserved ranges are all non-public."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return addr.is_global


def _forbidden_destination(host: str) -> str | None:
    """A reason string if connecting to `host` would reach a non-public address,
    else None.

    The proxy runs on the host, so a destination that resolves to loopback,
    a private LAN, link-local (cloud metadata at 169.254.169.254) or the like is
    never a legitimate allowlist target -- yet the allowlist gates the NAME, so an
    allowlisted name that resolves to such an address (localhost, or a public name
    under DNS rebinding) would otherwise reach a host-local service. This is the
    destination-IP check the name gate cannot do.

    A lookup that fails raises, and the hook's guard refuses: mitmproxy looks the name up
    again to connect, so an address nobody has judged is not dialed.
    """
    try:
        ipaddress.ip_address(host)  # already a literal IP?
        candidates = [host]
    except ValueError:
        try:
            candidates = [ai[4][0] for ai in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)]
        except OSError as e:
            raise _Unreadable(f"{host} cannot be looked up ({e.strerror})") from e
    for ip in candidates:
        if not _addr_is_public(ip):
            return f"{ip} (from {host})" if ip != host else ip
    return None


def _say(text: str, exc: Exception | None = None) -> None:
    """A line in the proxy's own log. Never raises."""
    try:
        logger.warning("agent-sandbox: %s", _shown(text), exc_info=exc)
    except Exception:
        pass


def _append(log: Path, fields: list[str]) -> None:
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    with log.open("a", encoding="utf-8") as fh:
        fh.write(_shown("\t".join([ts, *fields])) + "\n")


def _log_blocked(host: str, method: str, path: str, why: str = "") -> None:
    """A refusal's line in blocked.log. Never raises: the refusal stands without it, and
    the proxy's own log has it instead."""
    fields = [host, method, path] + ([why] if why else [])
    try:
        BLOCKED_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        _append(BLOCKED_LOG_PATH, fields)
    except Exception as e:
        _say(f"{BLOCKED_LOG_PATH.name} cannot be written ({e}); refused: {' '.join(fields)}")


def _log_refused(session: Path | None, host: str, method: str, why: str) -> None:
    """Append a refusal to its session's own refused.log, which the engine binds
    read-only into that sandbox. Only when the engine created the file (the
    session's briefing is on), and best-effort: a failure to write never changes
    the response."""
    if session is None:
        return
    try:
        log = session / "refused.log"
        if log.is_file():
            _append(log, [host, method, why])
    except Exception as e:
        _say(f"a session's refused.log cannot be written ({e})")


def _answer(flow: http.HTTPFlow, status: int, text: str, headers: dict[str, str] | None = None) -> None:
    """Refuse the request: a response set here is the client's, and nothing goes upstream.
    Always before the refusal is logged."""
    flow.response = http.Response.make(
        status, _shown(text).encode(), {"Content-Type": "text/plain; charset=utf-8", **(headers or {})}
    )


def _refuse_anonymous(flow: http.HTTPFlow, host: str, method: str, path: str) -> None:
    """407 with a Basic challenge, for a request that belongs to no live session."""
    _answer(
        flow,
        407,
        f"agent-sandbox: a request to {host!r} with no live session's token. The proxy serves\n"
        "agent-sandbox sessions only, which carry theirs in the proxy URL.\n",
        {"Proxy-Authenticate": 'Basic realm="agent-sandbox"'},
    )
    _log_blocked(host, method, path, "no session")


# mitmproxy's options by which bytes pass unjudged, and what each is held to: what it does
# not take for HTTP; hosts named by the user, whose every byte passes; and a request's body
# over a size, which it sends on, the headers with it, before it calls `request`.
_RAW_OPTIONS = {
    "rawtcp": False,
    "tcp_hosts": [],
    "ignore_hosts": [],
    "allow_hosts": [],
    "stream_large_bodies": None,
}

# Is the proxy held to HTTP? Set by `configure`, which mitmproxy calls as it loads this
# file, before any request.
_http_only = False


def configure(updated) -> None:
    """Hold the proxy to HTTP: _RAW_OPTIONS, at the start and whenever an option changes. An
    exception here (a mitmproxy that has no such option) ends a proxy that is starting; one
    that runs, and loads this file again, goes on, and each hook below refuses."""
    global _http_only
    _http_only = False
    for name, held in _RAW_OPTIONS.items():
        if getattr(ctx.options, name):
            setattr(ctx.options, name, held)
    _http_only = not any(getattr(ctx.options, name) for name in _RAW_OPTIONS)


def dns_request(flow) -> None:
    """Refuse a DNS message: mitmproxy takes a tunnel to port 53 or 5353 for DNS, whatever
    rawtcp says, and no other hook here is asked."""
    flow.kill()  # first: nothing goes upstream
    _log_blocked(str(flow.server_conn.address[0]), "DNS", "-", "not HTTP")


def _refuses_with(refusal: Callable) -> Callable:
    """The guard of a hook that decides: whatever the hook raises, `refusal` refuses, and
    everything while the proxy is not held to HTTP. A new hook that decides needs it too
    (tests/unit/addon.bats asks for it)."""

    def guard(hook: Callable) -> Callable:
        @functools.wraps(hook)
        def guarded(event) -> None:
            try:
                if not _http_only:
                    raise _Unreadable("the proxy could not be held to HTTP")
                hook(event)
            except Exception as e:
                refusal(event, e)

        return guarded

    return guard


def _not_judged(what: str, e: Exception) -> str:
    """What the client is told; an exception of our own code is only in the proxy's log."""
    reason = str(e) if isinstance(e, _Unreadable) else "the proxy's log says why"
    return f"agent-sandbox: the proxy could not judge this {what}, so it is refused: {reason}."


def _refuse_flow(flow: http.HTTPFlow, e: Exception) -> None:
    flow.response = http.Response.make(403, b"agent-sandbox: refused.\n")  # first, and nothing in it can fail
    _answer(flow, 403, _not_judged("request", e) + "\n")
    host, method = flow.request.host, flow.request.method
    _say(f"could not judge {method} to {host}, refused: {e}", None if isinstance(e, _Unreadable) else e)
    _log_blocked(host, method, flow.request.path or "-", "not judged")


def _refuse_dial(data, e: Exception) -> None:
    data.server.error = "agent-sandbox: refused."  # first, and nothing in it can fail
    data.server.error = _not_judged("connection", e)
    host = str(data.server.address[0])
    _say(f"could not judge the connection to {host}, refused: {e}", None if isinstance(e, _Unreadable) else e)
    _log_blocked(host, "DEST", "-", "not judged")


@_refuses_with(_refuse_flow)
def request(flow: http.HTTPFlow) -> None:
    # flow.request.host is the request-line authority -- where mitmproxy actually
    # opens the connection. pretty_host would return the Host HEADER instead, and
    # a client can send any Host header it likes: `GET http://dest/` with
    # `Host: <allowlisted>` made pretty_host allowlisted while the connection went
    # to dest, bypassing egress entirely for plain HTTP. Gate the connect target.
    host, method, path = flow.request.host, flow.request.method, flow.request.path
    token = _token_from(flow)
    if token is None:  # inner request of an HTTPS tunnel: inherit the CONNECT's token
        cid = getattr(getattr(flow, "client_conn", None), "id", None)
        token = _conn_token.get(cid) if cid is not None else None
    _strip_proxy_auth(flow)
    session = _session_dir(token)
    if session is None:
        _refuse_anonymous(flow, host, method, path)
        return
    if _is_denied(host, session):
        _answer(flow, 403, f"agent-sandbox: host {host!r} is denied for this session ([deny] in .agent-sandbox).\n")
        _log_blocked(host, method, path)
        _log_refused(session, host, method, "[deny]")
        return
    exact, suffix = _load_allowlist(session)
    if _is_allowed(host, exact, suffix) or _session_has(session, "hosts-public.txt"):
        # The git lines first: retrieve-only passes git's fetch (#280), so [net] git = refuse
        # must have refused it already, and a push under git = fetch is named as one.
        if _is_git_transport(flow) and _session_has(session, "git-refuse.txt"):
            why, reason = "git's transport (this session's [net] git = refuse)", "git refuse"
        elif _is_git_push(flow) and _session_has(session, "git-push-refuse.txt"):
            why, reason = "a git push (this session's [net] git = fetch: it fetches, it does not push)", "git push"
        else:
            why, reason = _retrieve_refusal(flow, session), "retrieve-only"
        if why is None:
            return
        _answer(flow, 403, f"agent-sandbox: {why} to {host!r} refused.\n")
        _log_blocked(host, method, path)
        _log_refused(session, host, method, reason)
        return
    _answer(
        flow,
        403,
        f"agent-sandbox: host {host!r} is not in the allowlist.\n"
        f"To allow it, add a line to {ALLOWLIST_PATH}:\n"
        f"    {host}        (exact)\n"
        f"    .{host}       (and all subdomains)\n"
        f"or relaunch with:  --allow {host}   (this session only)\n",
    )
    _log_blocked(host, method, path)
    _log_refused(session, host, method, "allowlist")


def client_disconnected(client) -> None:
    _conn_token.pop(getattr(client, "id", None), None)


@_refuses_with(_refuse_flow)
def http_connect(flow: http.HTTPFlow) -> None:
    """Refuse CONNECT to a non-allowed host before any upstream connection."""
    host = flow.request.host
    token = _token_from(flow)
    cid = getattr(getattr(flow, "client_conn", None), "id", None)
    if cid is not None and token:
        _conn_token[cid] = token  # inner tunnel requests inherit this
    _strip_proxy_auth(flow)
    session = _session_dir(token)
    if session is None:
        _refuse_anonymous(flow, host, "CONNECT", "-")
        return
    denied = _is_denied(host, session)
    exact, suffix = _load_allowlist(session)
    if not denied and (_is_allowed(host, exact, suffix) or _session_has(session, "hosts-public.txt")):
        return
    why = "denied for this session ([deny] in .agent-sandbox)" if denied else "not in the allowlist"
    _answer(flow, 403, f"agent-sandbox: host {host!r} is {why}.\n")
    _log_blocked(host, "CONNECT", "-")
    _log_refused(session, host, "CONNECT", "[deny]" if denied else "allowlist")


@_refuses_with(_refuse_dial)
def server_connect(data) -> None:
    """Refuse to dial any destination that resolves to a non-public address,
    whatever the allowlist says about its name. Fires once per upstream
    connection, before the socket is opened; setting data.server.error aborts it
    (mitmproxy checks .error immediately after this hook). This is the backstop
    the per-request name check cannot be: it sees the address actually dialed."""
    server = getattr(data, "server", None)
    address = getattr(server, "address", None)
    if not address:
        return
    host = address[0]
    reason = _forbidden_destination(host)
    if reason:
        server.error = (
            f"agent-sandbox: refused connection to a non-public address ({reason}). "
            f"The proxy only reaches public hosts on the allowlist."
        )
        _log_blocked(host, "DEST", reason)
        # Attributed through the tunnel's CONNECT token, when there was one (HTTPS);
        # a plain-HTTP request's token is not kept per connection, so its non-public
        # refusal is in blocked.log only.
        cid = getattr(getattr(data, "client", None), "id", None)
        _log_refused(_session_dir(_conn_token.get(cid)) if cid is not None else None, host, "DEST", "non-public")


def responseheaders(flow: http.HTTPFlow) -> None:
    flow.response.stream = True
