"""[remote:NAME], a sandboxed login on another host (#344), as a .agent-sandbox describes it: its
values, whether it can be used, and what there is to say of each line. The review and
--setup-remote need it, so it is core's."""

from __future__ import annotations

import dataclasses
import re

from .contract import HOST
from .document import Line
from .policy import Policy
from .text import BLANKS, awk_fields
from .values import agent_port, ssh_host

ONE = ("host", "account", "port", "scratch", "gpu")  # the keys that have one line
_ACCOUNT = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclasses.dataclass(slots=True)
class Remote:
    """The remote NAME; a value the file does not say, or says wrong, is as its default."""

    name: str
    twice: bool = False  # it has more than one header: nothing else of it is read
    host: str = ""  # the ssh destination
    ssh_port: str = ""  # of that host's own sshd; "": ssh's to say
    account: str = ""  # "": the ssh user
    port: str = ""  # where the login listens, as values.agent_port spells it
    scratch: str = ""
    gpu: tuple[str, ...] | None = None  # the only device nodes passed in; None: every one of the host
    allow: tuple[str, ...] = ()
    env: tuple[tuple[str, str], ...] = ()
    usable: bool = True
    said: tuple[tuple[str, str], ...] = ()  # (`info` or `warning`, the text) of each line, in order


class _Bad(Exception):
    """A value that is not taken, and why."""


def read(p: Policy) -> list[Remote]:
    """The remotes of the file P, in the order of their first headers."""
    v = p.everyone()
    headers = [h.glob for h in v.headers if h.name == "remote"]
    lines = v.many("remote")
    return [_read(name, [e.line for e in lines if e.glob == name]) if headers.count(name) == 1
            else Remote(name, twice=True, usable=False) for name in dict.fromkeys(headers)]


def _read(name: str, lines: list[Line]) -> Remote:
    r = Remote(name)
    said: list[tuple[str, str]] = []
    seen: set[str] = set()

    def ignored(text: str) -> None:
        said.append(("warning", text + "; ignoring"))

    def fault(text: str) -> None:
        said.append(("warning", text + "; unusable as written"))
        r.usable = False

    for x in lines:
        if "=" not in x.norm:
            said.append(("warning", "expects 'key = value', ignoring: " + x.norm))
        elif x.key not in _KEYS:
            ignored("key '%s' is not one a remote takes (host, account, port, scratch, gpu, allow, env)" % x.key)
        elif x.key in ONE and x.key in seen:
            fault("%s = %s: a second %s line, where the section takes one" % (x.key, x.value, x.key))
        elif x.key == "allow" and not awk_fields(x.value):
            ignored("allow = : names no host")
        else:
            seen.add(x.key)
            try:
                said.append(("info", "%s = %s: %s" % (x.key, x.value, _KEYS[x.key](r, x.value))))
            except _Bad as e:
                fault("%s = %s: %s" % (x.key, x.value, e))
    if "host" not in seen:
        fault("has no host line (an ssh destination)")
    if "port" not in seen:
        fault("has no port line (where the login listens there, as --agent-port takes it)")
    r.said = tuple(said)
    return r


# Each takes its key's value into the remote and gives what it means; _Bad for one it does not take.

def _host(r: Remote, v: str) -> str:
    m = re.fullmatch(r"(.*):([0-9]{1,5})", v, re.S)
    host, port = (m[1], m[2]) if m else (v, "")
    if port and not 1 <= int(port) <= 65535:
        raise _Bad("%s is not a port (1-65535)" % port)
    if not ssh_host(host):
        raise _Bad("not an ssh destination (a hostname, user@host, or a ~/.ssh/config alias, then :SSHPORT when its sshd's port is to be named)")
    r.host = host
    alias = host.rpartition("@")[2]
    if alias == r.name:
        raise _Bad("the remote's own name, which --setup-remote makes an alias in your ~/.ssh/config for the login, so it would "
                   "shadow your alias %s; name the section otherwise" % alias)
    r.ssh_port = str(int(port)) if port else ""
    return "the host the login runs on, reached over ssh as you reach it from here" + (", its sshd at port " + r.ssh_port if port else "")


def _account(r: Remote, v: str) -> str:
    if not _ACCOUNT.fullmatch(v):
        raise _Bad("not an account name adduser takes (lowercase letters, digits, '-' and '_', starting with a letter or '_', at most 32)")
    r.account = v
    return "the account that runs the login there"


def _port(r: Remote, v: str) -> str:
    port = agent_port(v)
    if port is None:
        raise _Bad("not a port --agent-port takes (PORT, or ADDR:PORT with ADDR an IPv4 address of that host or 0.0.0.0 for every one; the port 1024-65535)")
    r.port = port
    addr, _, n = port.rpartition(":")
    if not addr:
        return "the login listens at 127.0.0.1:%s of that host only: for roles that run on that host" % n
    if addr == "0.0.0.0":
        return "the login listens at every address of that host, port %s: reachable from the network (that host's firewall is its own)" % n
    return "the login listens at the address %s of that host, port %s: reachable from wherever that address is (that host's firewall is its own)" % (addr, n)


def _scratch(r: Remote, v: str) -> str:
    if not (v == "~" or v.startswith(("/", "~/"))):
        raise _Bad("relative; it is absolute or under '~' (the account's home there)")
    r.scratch = v
    return "the project directory there, the login's one writable place ('~' is the account's home there)"


def _gpu(r: Remote, v: str) -> str:
    nodes = [] if v == "none" else awk_fields(v)
    for x in nodes:
        if not x.startswith("/dev/") or x == "/dev/":
            raise _Bad("'%s' is not a node under /dev/" % x)
        if ".." in x.split("/"):
            raise _Bad("'%s' has a '..' component" % x)
    r.gpu = tuple(nodes)
    if not nodes:
        return "no GPU device node of that host is passed into the login's sandbox"
    return "only these GPU device nodes of that host are passed into the login's sandbox"


def _allow(r: Remote, v: str) -> str:
    hosts = awk_fields(v)
    for x in hosts:
        if not HOST.fullmatch(x):
            raise _Bad("bad host '%s' (a hostname, or .domain)" % x)
    r.allow += tuple(hosts)
    return "the login's sandbox reaches these hosts through its allowlist proxy there"


def _env(r: Remote, v: str) -> str:
    name, sep, value = v.partition("=")
    name, value = name.rstrip(BLANKS), value.lstrip(BLANKS)
    if not sep:
        raise _Bad("not NAME=VALUE")
    if not _VARIABLE.fullmatch(name):
        raise _Bad("'%s' is not a variable name" % name)
    r.env += ((name, value),)
    return "sets %s to '%s' inside the login's sandbox" % (name, value)


_KEYS = {"host": _host, "account": _account, "port": _port, "scratch": _scratch, "gpu": _gpu, "allow": _allow, "env": _env}
