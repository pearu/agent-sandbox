"""proxy_tunnels.py MITMDUMP ADDON [MITMDUMP-OPTION...] -- what reaches an allowed host from
inside a tunnel through the real mitmproxy with ADDON (tests/e2e/install.bats).

The host is a listener here, on the loopback, plain and TLS. The addon refuses to dial a
loopback address, so ADDON is copied with one line more, by which every address counts as
public; nothing else of it is changed, and nothing leaves this machine. Two sessions: `ro`
is retrieve-only, `git` has [net] git = refuse. mitmproxy takes port 5353 for DNS, so the
host listens there too.

Prints a line per case: NAME, a tab, `arrives` or `nothing`, a tab, the client's answer. Each
request is sent as one piece, after a CRLF, or with its first byte by itself. TLS is without
ALPN, which a client need not offer. Time, memory and files are capped."""

import base64
import hashlib
import os
import resource
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

GET = b"GET /x HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"
POST = b"POST /issues HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 2\r\n\r\n{}"
PUSH = POST.replace(b"/issues", b"/x.git/git-receive-pack")
UPGRADE = b"GET /x HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: Upgrade\r\nUpgrade: raw\r\n\r\n"
DNS = b"\0\x1d\0\x07\x01\0\0\x01\0\0\0\0\0\0\x07example\x03com\0\0\x10\0\x01"  # a query, by its length
WS_KEY = b"dGhlIHNhbXBsZSBub25jZQ=="
WS = (
    b"GET /ws HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    b"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: " + WS_KEY + b"\r\n\r\n"
)
WS_HI = b"\x81\x82\x01\x02\x03\x04" + bytes([ord("h") ^ 1, ord("i") ^ 2])  # "hi", masked
WS_ACCEPT = base64.b64encode(
    hashlib.sha1(WS_KEY + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest()
)

got: list[bytes] = []


def until_head(sock):
    data = b""
    while b"\r\n\r\n" not in data.lstrip() and data != DNS:
        more = sock.recv(65536)
        if not more:
            break
        data += more
    return data


def answer(conn, tls):
    """One connection to the host: what it was sent goes to `got`."""
    try:
        conn.settimeout(5)
        if tls:
            conn = tls.wrap_socket(conn, server_side=True)
        head = until_head(conn)
        if head:
            got.append(head)
        if b"Upgrade: websocket" in head:
            conn.sendall(
                b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                b"Connection: Upgrade\r\nSec-WebSocket-Accept: " + WS_ACCEPT + b"\r\n\r\n"
            )
            frame = conn.recv(100)
            text = bytes(b ^ frame[2 + i % 4] for i, b in enumerate(frame[6:8]))
            conn.sendall(b"\x81\x02" + text)
        elif b"Upgrade: raw" in head:
            got.clear()  # what counts is what comes after the 101
            conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: raw\r\n\r\n")
            if raw := conn.recv(100):
                got.append(raw)
        elif head:
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
    except (OSError, IndexError):
        pass
    finally:
        conn.close()


def host(tls=None, port=0):
    """The allowed host: its port."""
    srv = socket.create_server(("127.0.0.1", port))

    def loop():
        while True:
            threading.Thread(target=answer, args=(srv.accept()[0], tls), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return srv.getsockname()[1]


def through(proxy, port, token, parts, tls):
    """PARTS sent one by one in a tunnel to PORT; what the client gets back, in a few words."""
    try:
        sock = socket.create_connection(("127.0.0.1", proxy), 5)
        sock.settimeout(3)
        auth = base64.b64encode(token + b":x")
        to = b"127.0.0.1:%d" % port
        sock.sendall(b"CONNECT %b HTTP/1.1\r\nHost: %b\r\nProxy-Authorization: Basic %b\r\n\r\n" % (to, to, auth))
        opened = until_head(sock)
        if b" 200 " not in opened.split(b"\r\n")[0]:
            return "no tunnel: " + opened.split(b"\r\n")[0].decode("latin1")
        if tls:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
            sock = ctx.wrap_socket(sock)  # no server name: the host is an address
        for i, part in enumerate(parts):
            time.sleep(0.3 if i else 0)  # wait-ok: the proxy is to read the first piece alone
            sock.sendall(part)
        back = until_head(sock)
        if b"Upgrade: raw" in back:
            sock.sendall(b"raw bytes")
            time.sleep(0.3)  # wait-ok: the host is to read them, if they pass
            return "101"
        if b" 101 " in back.split(b"\r\n")[0]:
            sock.sendall(WS_HI)
            return "101, echo " + sock.recv(100)[2:].decode("latin1")
        return back.split(b"\r\n")[0].decode("latin1") or "closed"
    except OSError as e:
        return type(e).__name__


def limits():
    resource.setrlimit(resource.RLIMIT_AS, (6 << 30,) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (20 << 20,) * 2)


def main():
    mitmdump, addon, *options = sys.argv[1:]
    signal.alarm(120)
    top = Path(tempfile.mkdtemp(prefix="proxy-tunnels."))
    proxy = None
    try:
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
            + ["-subj", "/CN=127.0.0.1", "-keyout", top / "key", "-out", top / "cert"],
            check=True,
            capture_output=True,
        )
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(top / "cert", top / "key")
        ports = {"plain": host(), "tls": host(server)}

        conf = top / "home/.config/agent-sandbox"
        conf.mkdir(parents=True)
        (conf / "allowlist.txt").write_text("127.0.0.1\n")
        code = Path(addon).read_text(encoding="utf-8")
        (top / "addon.py").write_text(code + "\n_addr_is_public = lambda ip: True\n", encoding="utf-8")
        start = Path(f"/proc/{os.getpid()}/stat").read_text().rsplit(")", 1)[1].split()[19]
        for token, rule in (("ro", "retrieve-only.txt"), ("git", "git-refuse.txt")):
            session = top / f"base/session.{token}"
            session.mkdir(parents=True)
            (session / "proxy.token").write_text(token + "\n")
            (session / "owner.id").write_text(f"{os.getpid()} {start}\n")
            (session / rule).write_text("")
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        with open(top / "log", "wb") as log:
            proxy = subprocess.Popen(
                [mitmdump, "--listen-host", "127.0.0.1", "--listen-port", str(port)]
                + ["--set", f"confdir={top}/ca", "--set", "http2=false", "--set", "flow_detail=0"]
                + ["--set", "ssl_insecure=true", *options, "-s", str(top / "addon.py")],
                env={"PATH": "/usr/bin:/bin", "HOME": str(top / "home"), "LANG": "C.UTF-8"}
                | {"AGENT_SANDBOX_SESSION_BASE": str(top / "base")},
                stdout=log,
                stderr=log,
                preexec_fn=limits,
            )
        for _ in range(300):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                if proxy.poll() is not None:
                    sys.exit("the proxy ended: " + (top / "log").read_text()[-2000:])
                time.sleep(0.1)  # wait-ok: between two looks at the port
        for kind in ("plain", "tls"):
            for name, token, parts in (
                ("GET", b"ro", [GET]),
                ("WebSocket", b"ro", [WS]),
                ("POST", b"ro", [POST]),
                ("POST after a CRLF", b"ro", [b"\r\n" + POST]),
                ("POST, its first byte alone", b"ro", [POST[:1], POST[1:]]),
                ("push", b"git", [PUSH]),
                ("push after a CRLF", b"git", [b"\r\n" + PUSH]),
                ("push, its first byte alone", b"git", [PUSH[:1], PUSH[1:]]),
            ):
                got.clear()
                back = through(port, ports[kind], token, parts, kind == "tls")
                print(f"{kind} {name}\t{'arrives' if got else 'nothing'}\t{back}", flush=True)
        for name, port_, part in (("raw bytes after an Upgrade", ports["plain"], UPGRADE), ("DNS", host(port=5353), DNS)):
            got.clear()
            back = through(port, port_, b"ro", [part], False)
            print(f"plain {name}\t{'arrives' if got else 'nothing'}\t{back.encode('ascii', 'replace').decode()}", flush=True)
    finally:
        if proxy:
            proxy.terminate()
            proxy.wait(20)
        shutil.rmtree(top, ignore_errors=True)


main()
