"""What asb needs of OpenSSH's programs, and of the names that the host resolves: each is called by its command line, and what it says comes back as a value."""

from __future__ import annotations

import contextlib
import os
import re
import signal
import subprocess
from collections.abc import Iterable, Mapping
from typing import NamedTuple

from .. import ENC, ERRS
from . import process


class Host(NamedTuple):
    """What a name on a line stands for by ssh's configuration: the host's NAME, the USER at it, its PORT; and each private key's file that ssh would try there, in its order, as ssh writes it."""

    name: str
    user: str
    port: str
    keys: tuple[str, ...]


def lacking(env: Mapping[str, str]) -> bool:
    """Does the host lack one of the programs that hold a key for a session?"""
    return any(next(process.places(p, env.get("PATH", os.defpath)), None) is None for p in ("ssh-agent", "ssh-add", "ssh-keygen"))


def resolved(name: str, env: Mapping[str, str]) -> Host | None:
    """NAME, by `ssh -G`; None where ssh does not say, or is not there. The one thing that ssh would start for it is the command of a `Match exec`, by the shell that SHELL names. Here that is a program that only fails, the
    system's own: so no command of the configuration runs, whoever wrote it, and ssh goes on as if each had failed."""
    fails = next(process.places("false", "%s:%s" % (os.defpath, env.get("PATH", ""))), "/bin/false")
    try:
        p = process.run(["ssh", "-G", name], {**env, "SHELL": fails}, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    says = [line.partition(" ")[::2] for line in p.stdout.decode(ENC, ERRS).split("\n")]
    one = dict(says)  # of the keys' files there are several
    if p.returncode or not all(one.get(x) for x in ("hostname", "user", "port")):
        return None
    return Host(one["hostname"], one["user"], one["port"], tuple(value for word, value in says if word == "identityfile"))


def on_record(name: str, known_hosts: str, env: Mapping[str, str]) -> bool:
    """Has the file KNOWN_HOSTS a key of the host NAME (`ssh-keygen -F`)?"""
    return process.run(["ssh-keygen", "-F", name, "-f", known_hosts], env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def agent(socket: str, env: Mapping[str, str]) -> int:
    """An agent that listens at SOCKET is started; its pid, by what it says of itself, 0 for none. It outlives this process, and has no file of it open."""
    p = process.run(["ssh-agent", "-s", "-a", socket], env, stdout=subprocess.PIPE)
    said = re.search(r"SSH_AGENT_PID=([0-9]+);", p.stdout.decode(ENC, ERRS))
    return int(said[1]) if said and p.returncode == 0 else 0


def ends(pid: int) -> None:
    """The agent PID is told to end; nothing is, where that is another program by now."""
    with contextlib.suppress(OSError):
        with open("/proc/%d/comm" % pid, encoding=ENC, errors=ERRS) as fh:
            if fh.read() == "ssh-agent\n":
                os.kill(pid, signal.SIGTERM)


def add(key: str, opening: int | None, limits: Iterable[str], known_hosts: str, lifetime: str, socket: str, env: Mapping[str, str]) -> bool:
    """The agent at SOCKET holds the private key at the path KEY, or by its OPENING, a descriptor: for a LIFETIME, "" for its own, and for the hosts of LIMITS alone, whose keys KNOWN_HOSTS has; for every host where there is none. A
    passphrase is asked for at the terminal."""
    hosts = [word for x in limits for word in ("-h", x)]
    return process.run(["ssh-add", *(["-t", lifetime] if lifetime else []), *hosts, *(["-H", known_hosts] if hosts else []), key if opening is None else "/proc/self/fd/%d" % opening],
                       {**env, "SSH_AUTH_SOCK": socket}, pass_fds=() if opening is None else (opening,)).returncode == 0


def addresses(name: str, env: Mapping[str, str]) -> list[str] | None:
    """The IPv4 addresses of the host NAME, each once (`getent ahostsv4`); None where the host has no such program."""
    try:
        p = process.run(["getent", "ahostsv4", name], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    return sorted(set(re.findall(r"^([0-9]+(?:\.[0-9]+){3})\s", p.stdout.decode(ENC, ERRS), re.M)))
