"""What a value of a .agent-sandbox may be, where more than one feature asks (#504). The bash that
remains has these too, until Stage 5a: tests/python/test_values.py holds it to them."""

from __future__ import annotations

import re

VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")  # a variable's name
_SSH = re.compile(r"([A-Za-z0-9._-]+@)?[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?")
_IPV4 = re.compile(r"[0-9]{1,3}(\.[0-9]{1,3}){3}")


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
