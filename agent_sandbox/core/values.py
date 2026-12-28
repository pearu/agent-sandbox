"""What a value of a .agent-sandbox may be, where more than one feature asks (#504). The bash that
remains has these too, until Stage 5a: tests/python/test_values.py holds it to them."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable

HOST = re.compile(r"\.?([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\.)*[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?")  # a hostname, or .domain
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")  # a variable's name
_SSH = re.compile(r"([A-Za-z0-9._-]+@)?[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?")
_IPV4 = re.compile(r"[0-9]{1,3}(\.[0-9]{1,3}){3}")
_RULE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*(\(.+\))?", re.S)


def ssh_host(v: str) -> bool:
    """Is V a destination ssh takes: a hostname, user@host, or an alias of ~/.ssh/config?"""
    return _SSH.fullmatch(v) is not None


def not_a_node(v: str) -> tuple[str, str] | None:
    """Why V is no device node, one under /dev/ by its name: the verb, and what it is or has. None: it is one."""
    if not v.startswith("/dev/") or v == "/dev/":
        return "is", "not a node under /dev/"
    return ("has", "a '..' component") if ".." in v.split("/") else None


def agent_port(v: str) -> str | None:
    """V, a port that is published, PORT or ADDR:PORT, in one spelling: plain numbers, and PORT alone
    at 127.0.0.1. None: it is not one."""
    addr, sep, port = v.rpartition(":")
    octets = [int(x) for x in addr.split(".")] if _IPV4.fullmatch(addr) else []
    if not re.fullmatch("[0-9]{1,5}", port) or not 1024 <= int(port) <= 65535 or sep and (not octets or max(octets) > 255):
        return None
    at = ".".join(map(str, octets))
    return str(int(port)) if at in ("", "127.0.0.1") else "%s:%d" % (at, int(port))


def host_port_fault(v: str) -> str:
    """Why V, a port of the host's that is reached, is neither one nor `none`; "" where it is."""
    if v == "none":
        return ""
    if not re.fullmatch("[0-9]{1,5}", v) or int(v) > 65535:
        return "bad port '%s' (expected a port 1024-65535, or none)" % v
    return "" if int(v) >= 1024 else "port %s refused (below 1024: pasta cannot bind system ports unprivileged)" % v


def agent_port_fault(v: str) -> str:
    """The same of V, a port that is published, PORT or ADDR:PORT: `: WHY`, or ` V: WHY` of the port where it has an address."""
    addr, sep, port = v.rpartition(":")
    if v == "none" or agent_port(v) is not None:
        return ""
    if not re.fullmatch("[0-9]+", port) or sep and (not _IPV4.fullmatch(addr) or max(map(int, addr.split("."))) > 255):
        return (": bad port '%s' (expected PORT, or ADDR:PORT with ADDR an IPv4 address of this host or 0.0.0.0 for every one"
                " -- not a hostname, a CIDR or IPv6, which is not taken yet; or none)" % v)
    return (" %s: " % v if sep else ": ") + host_port_fault(port)


def permission_rule(v: str) -> bool:
    """Is V a permission rule of an agent's settings: Tool, or Tool(specifier)?"""
    return _RULE.fullmatch(v) is not None


def project_path(v: str) -> bool:
    """Is V a path in the project: relative to it, and with no `..`?"""
    return v[:1] not in ("", "/", "~") and ".." not in v.split("/")


def denies(d: str, h: str) -> bool:
    """Does the [deny] host D take the allowed host H, or a part of what H allows? `.X` is X and
    every host below it."""
    d, h = d.lower(), h.lower()
    dn, hn = d.removeprefix("."), h.removeprefix(".")
    return hn == dn or d != dn and hn.endswith("." + dn) or h != hn and dn.endswith("." + hn)


def under(p: str, d: str) -> bool:
    """Is the path P the directory D, or in it?"""
    return p == d or p.startswith(d.rstrip("/") + "/")


def not_connected(p: str, base: str, logins: Iterable[str]) -> str:
    """Why the path P is none of [connect]'s, by an agent's state directory, BASE, and the LOGINS in it;
    "" where it may be one. Each path is taken by its name and by where it leads."""
    logins = [x.rstrip("/") for x in logins]
    for c in (p, os.path.realpath(p)):
        for b in (base, os.path.realpath(base)):
            if under(b, c):
                return ("'%s' %s the agent's state directory '%s': what a role sees of it is the profile's channels and hide list, "
                        "and its login is the account's (--account); not a [connect] path" % (c, "is" if c == b else "contains", b))
            for x in logins:
                if under(c, b + "/" + x):
                    return "'%s' is the agent's login ('%s' in its state directory): the account's, never a [connect] path" % (c, x)
    return ""
