"""What runs in the network namespace of a launch under `strict`, and becomes bwrap (#504, Stage 5a): it finds the gateway, by which pasta has the host there, loads the firewall, and says to bwrap where the proxy is.

    strict.py NFT PORT BWRAP WORDS HOME -- COMMAND...

The firewall stands before bwrap is started, so nothing of the role's ever runs without it; and a namespace with no gateway, or a firewall that does not load, is no sandbox. The rules and the session's token at the proxy are files beside WORDS:
no word of a command line has the token, as the host shows those to anybody.

It is started by its path, as start.py is, and has nothing of the package's but that."""

from __future__ import annotations

import os
import socket
import struct
import subprocess
import sys

ROUTES = "/proc/net/route"  # the kernel's own table, of the namespace that reads it
FIREWALL, GATEWAY = "firewall", "gateway"  # the session's file with the rules, and the gateway's name in them
ADDRESS = ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")
_UP, _BY_GATEWAY = 1, 2


def gateway(table: str) -> str:
    """Of TABLE, the text of ROUTES, the gateway of the default route with the least metric, the first of equals; "" for none."""
    rows = [line.split() for line in table.splitlines()[1:]]
    ways = [(int(metric), to) for _, at, to, flags, _, _, metric, mask, *_ in rows if int(at, 16) == int(mask, 16) == 0 and int(flags, 16) & (_UP | _BY_GATEWAY) == _UP | _BY_GATEWAY]
    return socket.inet_ntoa(struct.pack("=L", int(min(ways, key=lambda x: x[0])[1], 16))) if ways else ""


def address(token: str, host: str, port: str) -> dict[str, str]:
    """The variables that name the proxy, at HOST and PORT, for the session of TOKEN."""
    return dict.fromkeys(ADDRESS, "http://%s:x@%s:%s" % (token, host, port))  # `x`: Node's client waits for ever on an empty password


def main(argv: list[str]) -> None:
    nft, port, bwrap, words, *more = argv
    session = os.path.dirname(words)
    with open(ROUTES, encoding="ascii") as fh:
        host = gateway(fh.read())
    if not host:
        sys.exit("agent-sandbox: strict mode found no IPv4 gateway inside the network namespace, so there is no route to the proxy; refusing to launch.")
    with open(os.path.join(session, FIREWALL), encoding="ascii") as fh:
        rules = "define %s = %s\n%s" % (GATEWAY, host, fh.read())
    if subprocess.run([nft, "-f", "-"], input=rules, encoding="ascii").returncode:
        sys.exit("agent-sandbox: strict-mode egress firewall failed to load; refusing to launch")
    with open(os.path.join(session, "proxy.token"), encoding="ascii") as fh:
        token = fh.read().strip()
    sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
    import start  # type: ignore[import-not-found]  # launch/start.py, by its path

    start.main([bwrap, words, *more], tuple(w for name, value in address(token, host, port).items() for w in ("--setenv", name, value)))


if __name__ == "__main__":
    main(sys.argv[1:])
