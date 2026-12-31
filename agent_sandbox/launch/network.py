"""THE NETWORK'S MODE, CARRIED OUT (#504, Stage 5a): what a launch starts for its sandbox, every word of it, for the keeper, which starts it unread.

Under `none`, `open` and `proxy` that is the program that becomes bwrap (start.py). UNDER `strict` it is pasta, which owns a network namespace and forwards it to the host; in there strict.py loads the firewall and becomes the same. bwrap makes a
user namespace of its own in that, so the role has no say over the firewall. Without one there is no sandbox.

The firewall's text is written here, whole, of addresses, numbers and its own words; the one thing that only the namespace knows, the address of its gateway, at which the host's proxy is, it has as a name of nft's."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from types import ModuleType

from ..core import Refused, files
from ..core.external import bwrap, pasta, process
from ..core.line import Line
from ..core.policy import View
from ..core.values import published
from . import start, strict
from .reach import PORTS, Reach

LOOPBACK = "127.0.0.1"
_SYSTEMS = "/usr/sbin:/sbin"  # where nft is, and a user's PATH often is not


def unheard(x: Line, view: View | None, r: Reach, environ: Mapping[str, str]) -> list[str]:
    """A sentence for each port that somebody asked for, on the line X, by a variable or by VIEW, the file in force, where the sandbox has the host's own network, or none; each as it was said."""
    if r.net.value == "strict":
        return []
    asked = [(what, was) for flag, variable, key in PORTS for what, was in ((flag, x.each(flag)), (variable, environ.get(variable)), ("[net] " + key, view and any(e.value for e in view.many("net", key))))]
    return ["%s is ignored with %s: only strict separates the sandbox's network from the host's" % (what, r.net.said("[net] mode")) for what, was in asked if was]


class Network:
    """What R asks for, in SESSION, the session's directory. SAY says a sentence: always, or with --verbose alone. Refused, with nothing made and no program run: a program that the mode needs is not on this host."""

    def __init__(self, r: Reach, session: str, port: str, environ: Mapping[str, str], say: Callable[[bool, str], None]) -> None:
        self.r, self.session, self.port, self.environ = r, session, port, environ
        self.strict = r.net.value == "strict"
        self.bwrap = bwrap.found(environ)
        if not self.strict:
            return
        path = environ.get("PATH", os.defpath)
        self.pasta, self.nft = (next(process.places(name, where), "") for name, where in (("pasta", path), ("nft", path + ":" + _SYSTEMS)))
        if not self.pasta:
            raise Refused(1, "strict mode needs pasta (the 'passt' package): 'sudo apt install passt', then re-run install.sh so it adds pasta's AppArmor profile.")
        if not self.nft:
            raise Refused(1, "strict mode needs nft ('sudo apt install nftables'); not on PATH or in /usr/sbin, /sbin.")
        self.published: dict[str, list[str]] = {}
        for p in r.agent_ports.each:
            address, _, number = p.rpartition(":")
            self.published.setdefault(address or LOOPBACK, []).append(number)
        self._says(say)

    def _says(self, say: Callable[[bool, str], None]) -> None:
        host, agent = self.r.host_ports, self.r.agent_ports
        if host.each:
            say(True, "strict: host ports the sandbox may reach at 127.0.0.1: " + " ".join(host.each))
        elif host.closed:
            say(True, "strict: host ports: none this session")
        for p in agent.each:
            if ":" in p:
                say(True, "strict: agent port %s published at %s" % (p.rpartition(":")[2], published(p)))
        if LOOPBACK in self.published:
            say(True, "strict: agent ports published at the host's 127.0.0.1: " + " ".join(self.published[LOOPBACK]))
        elif agent.closed:
            say(True, "strict: agent ports: none this session")

    def makes(self, hosts: Iterable[tuple[str, int]]) -> None:
        """The firewall's text, in the session's directory: each of HOSTS, an address and a port, is reached beside the proxy."""
        if self.strict:
            files.own(self.session + "/" + strict.FIREWALL, firewall(int(self.port), hosts, [int(p.rpartition(":")[2]) for p in self.r.agent_ports.each if ":" in p]).encode())

    def command(self, home: str) -> list[str]:
        """What the keeper starts, but for `--` and what the sandbox runs. /bin/sh is there as pasta's profile (AppArmor) lets it start a program of the system's alone; it becomes the one that it is given."""
        def program(of: ModuleType) -> list[str]:
            return [sys.executable, "-I", "-S", os.path.abspath(str(of.__file__))]
        becomes = [self.bwrap, self.session + "/bwrap.args", home]
        if not self.strict:
            return [*program(start), *becomes]
        return [*pasta.command(self.pasta, self.r.host_ports.each, self.published, self.environ), "/bin/sh", "-c", 'exec "$@"', "sh", *program(strict), self.nft, self.port, *becomes]


def firewall(port: int, hosts: Iterable[tuple[str, int]], replies: Sequence[int]) -> str:
    """nft's rules for all that leaves the namespace: to its own loopback; to PORT at the gateway, the host's proxy; to each of HOSTS; and what answers at one of the ports REPLIES, which are published at an address of the host's, where the
    connection stands: a client there is not at the loopback. By the port alone the role could open one from there to anywhere."""
    out = ['oifname "lo" accept', "ip daddr $%s tcp dport %d accept" % (strict.GATEWAY, port), *("ip daddr %s tcp dport %d accept" % x for x in hosts)]
    if replies:
        out.append("tcp sport { %s } ct state established accept" % ", ".join(map(str, replies)))
    return "table inet agent_sandbox {\n chain output {\n  type filter hook output priority 0; policy drop\n%s }\n}\n" % "".join("  %s\n" % x for x in out)
