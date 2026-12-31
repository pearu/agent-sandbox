"""`asb --role R --status` (#123, #126): is the role's sandbox running, since when and on what; what runs in it, as the host sees it; and
where its stores are. What only the engine can ask, the sessions of a daemon inside, it says after this (_as_role_status, until Stage 5a)."""

from __future__ import annotations

import os
import re
import time
from collections.abc import Iterator, Mapping, Sequence
from typing import BinaryIO

from .. import core
from ..core import Refused, accounts, files, keeper, logins, profiles, proxy
from ..core.contract import Contract
from ..core.external import disk
from ..core.stores import On, Store
from ..core.terminal import printed
from ..core.which import version_said

SHOWN = 120  # characters of a process's command line
_SESSION = re.compile(r"[0-9a-f-]{36}")


def agent(s: Store) -> Iterator[str]:
    """The agent of S's last launch, and where it was named."""
    if s.agent:
        where, command = s.agent
        yield "agent: %s -- %s" % (command, "named on the line" if where == "line" else where.replace("dotfile:", ".agent-sandbox ", 1))


def runs_on(on: On, c: Contract, state: str, home: str, invoked: str) -> Iterator[str]:
    """Its version, where asb installed it; and its account, with its directory and the end of its login, always (#355, D13)."""
    if on.version:
        yield "version: " + version_said(c, on.version)[0]
    if on.account is None:
        return
    directory = accounts.place(c.name, on.account) if on.account else ""
    where = core.tilde(os.path.join(state, directory) if directory else c.base.path, home)
    out = "account: %s (%s)" % (on.account, where) if on.account else "account: none, the base" + (where and " (%s)" % where)
    login = logins.of(c, on.account, state)
    if login:
        out += {"valid": ", login valid until %s" % login.day, "expired": ", login expired %s" % login.day,
                "due": ", login due %s (in %d day%s)" % (login.day, login.left, "" if login.left == 1 else "s")}[login.state]
        renew = logins.renewal(c, on.account, invoked) if login.state != "valid" else ""
        out += renew and ": " + renew
    yield out


def approved_since(s: Store, now: str, unapproved: str, invoked: str) -> str:
    """Which .agent-sandbox the keeper of S started under; and that the one there now is UNAPPROVED, where it is, or whether the one in force NOW, by
    its digest or `-`, is another. "" and "": that is not known, and nothing is said of it."""
    then = files.read_if_regular(s.path + "/keeper/dotfile", 4096).decode("ascii", "replace").strip()
    later = "; %s: review it with %s --trust" % (unapproved, invoked) if unapproved else "" if now in ("", then) else ", changed since"
    return "dot-file: %s%s" % ("none approved when it started" if then == "-" else "the approved one of then (%s)" % then[:12], later)


def served(s: Store, project: str) -> Iterator[str]:
    """The loop that serves S (#277), and the session that it runs."""
    loop, watch, file = [*files.read_if_regular(s.path + "/serve", 1 << 16).decode(core.ENC, core.ERRS).split("\n"), "", ""][:3]
    pid, _, start = loop.partition(" ")
    if keeper.runs(pid, start):
        said = files.read_if_regular(os.path.join(project, file), 4096).decode(core.ENC, "replace").split("\n")[0].strip() if file else ""
        yield "serving: pid %s, a turn of session %s per change to %s" % (pid, said if _SESSION.fullmatch(said) else "(none yet: the first turn makes it)", watch)


def processes(payload: str, *init: str) -> Iterator[str]:
    """Those of the sandbox whose payload has the PID PAYLOAD, but that and its INIT, the sandbox's own two: the PID here, and the command line."""
    try:
        inside = os.readlink("/proc/%s/ns/pid" % payload)
    except OSError:  # it has ended since
        return
    for pid in sorted(filter(str.isdecimal, os.listdir("/proc")), key=int):
        try:
            if pid in (payload, *init) or os.readlink("/proc/%s/ns/pid" % pid) != inside:
                continue
            with open("/proc/%s/cmdline" % pid, "rb") as fh:
                command = " ".join(fh.read().decode(core.ENC, "replace").replace("\0", " ").split())
        except OSError:  # gone, or another user's
            continue
        yield "  %8s  %s" % (pid, command[:SHOWN])


def _since(s: Store) -> str:
    """When the keeper of S, if it has one, was ready."""
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.stat(s.path + "/keeper/id").st_mtime))
    except OSError:
        return ""


def main(argv: Sequence[str], environ: Mapping[str, str]) -> int:
    """`status PROFILES INVOKED PROJECT SLUG PROFILE ROLE NOTE DIGEST UNAPPROVED`: SLUG, the project's, by the engine that made the stores; NOTE, what is to be said of the proxy's CA in the sandbox, or ""; DIGEST, of the project's file that is in force, `-` for none, and
    UNAPPROVED, that it is not, by the engine's first question (launch/file.py); both "" where that had no answer."""
    directory, invoked, project, slug, name, role, note, digest, unapproved = argv
    home, state = environ["HOME"], core.state_dir(environ)
    c = profiles.contract_of(directory, name, environ)
    s = Store.of(state, name, slug, role)
    lead = "role '%s' of %s: " % (role, printed(project))
    k, since = keeper.live(s.path), _since(s)
    if not k or not since:
        if not os.path.isdir(s.path):
            print(lead + "not running, and nothing stored")
            return 0
        print(lead + "not running; its stores (%s) are at %s" % (disk.size(s.path, environ), printed(s.path)))
        _say(*agent(s), *runs_on(s.on(False), c, state, home, invoked))
        return 0
    own = files.read_if_regular(s.path + "/keeper/own-proxy", 4096).decode("ascii", "replace").strip()
    print(lead + "running since %s (supervisor pid %s)" % (since, k[0]))
    _say(*agent(s), *runs_on(s.on(True), c, state, home, invoked), approved_since(s, digest, unapproved, invoked))
    if note:
        print("  " + note)  # asb's own words, whole in every locale
    try:
        port = proxy.port(environ).number  # that a launch now would use
    except Refused:
        port = "(%s is not a port)" % proxy.KNOB
    _say(*(["proxy: its own, at 127.0.0.1:" + own] if own else ["proxy: 127.0.0.1:" + port] if port != "8888" else []),
         *served(s, project), "processes:", *processes(*k[1:]))
    return 0


def _say(*lines: str) -> None:
    """LINES, each as text, whoever wrote what is in it."""
    for x in lines:
        print("  " + printed(x))


def joined(said: BinaryIO) -> int:
    """`printed`: what a command joined into a sandbox SAID, line by line, as text."""
    for line in iter(lambda: said.readline(1 << 16), b""):
        print("    " + printed(line.decode(core.ENC, "replace").replace("\t", " ")), flush=True)
    return 0
