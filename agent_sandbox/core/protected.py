"""What no sandbox is given, whoever asks for it (#504, Stage 5a): a secret store of the user's, asb's own control plane, and the agent's own state and login.

A blocklist cannot be complete: what is bound and is not listed here is the user's to judge. bash has these rules too, each place by its name alone, for its callers that stay, each until its Task: the profile's base and
the working directory (Stage 5a, the build), a link's implied source (the links), the binds. tests/python/test_protected.py holds it to them."""

from __future__ import annotations

import os
from collections.abc import Iterable
from typing import NamedTuple

from .values import under

# keys, tokens and credentials of services that the sandbox is meant to keep the agent away from: to read one is as bad as to write it. Each under the home.
SECRET = (".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".password-store", ".config/gcloud", ".config/sops", ".config/gh", ".local/share/keyrings", ".netrc", ".git-credentials", ".npmrc", ".pypirc")
COMMANDS = ".local/bin"
# asb's own machinery on the host, with its state directory: the approvals and the allowlist, the proxy's CA key, the proxy and its addon, the launcher, the units that run at login
CONTROL = (".config/agent-sandbox", ".mitmproxy", ".local/share/agent-sandbox", COMMANDS, ".config/systemd")
STORE, PLANE = "the secret store", "the sandbox's own control plane"


class Place(NamedTuple):
    """WHAT is protected, and where, PATH; and HOW the one that was asked for lies to it: it `is` it, `is inside` it, or `contains` it."""

    what: str
    path: str
    how: str

    def __str__(self) -> str:
        return "%s %s '%s'" % (self.how, self.what, self.path)


class Guard(NamedTuple):
    """The user's HOME; asb's STATE directory, and its conda ROOT; the agent's state directory, its BASE, "" for none, and the files of it that are an account's, the LOGINS. And the directory of the user's SESSIONS, "" where that is
    not known: what the proxy goes by for each, and an ssh agent's socket."""

    home: str
    state: str
    root: str
    base: str = ""
    logins: tuple[str, ...] = ()
    sessions: str = ""

    def protected(self, path: str, mode: str = "", declared: bool = False) -> Place | None:
        """The place that PATH, as it stands, would give away in MODE, "" for the working directory; each place by its name and by where it leads. Two are none. `~/.local/bin`, and what is in it, `read-only`: its harm is a write, and so it puts
        the user's commands on the PATH. And, for a path that is DECLARED, an environment of a project's under asb's conda root, ROOT/envs/PROJECT/NAME (core/conda.py), and what is in it."""
        commands = os.path.join(self.home, COMMANDS)
        control = [*(os.path.join(self.home, x) for x in CONTROL), self.state, *([self.sessions] if self.sessions else [])]
        environment = declared and self._environment(path)
        for what, places in ((STORE, [os.path.join(self.home, x) for x in SECRET]), (PLANE, control)):
            for p in places:
                for q in _both(p):
                    how = "is" if path == q else "is inside" if under(path, q) else "contains" if under(q, path) else ""
                    if how == "is inside" and what == PLANE and environment:
                        continue
                    if how and not (mode == "read-only" and p == commands):  # what holds it holds a store too
                        return Place(what, p, how)
        return None

    def _environment(self, path: str) -> bool:
        return any(path.startswith(r + "/envs/") and path.count("/", len(r + "/envs/")) for r in _both(self.root))

    def whole(self, path: str) -> bool:
        """Is PATH the root, the home, or above it?"""
        return any(under(h, path) for h in _both(self.home))

    def users_alone(self, directory: str) -> bool:
        """Is DIRECTORY one that no policy gives a sandbox to write in, so that a link in it is the user's own: one that HOLDS a protected place, as the home does and all that is above it? Not one that is such a place, or in it: asb's
        state has the roles' stores, and its conda root the environments that they write. Nor one that holds the sessions alone: that may be /tmp, where any account of the host makes a link. Each place is taken by its own
        name, and not by where it leads; the home by its name and by where it is."""
        state = self.state.removeprefix(self.home.rstrip("/") + "/")  # as it is where it is not under the home
        places = [os.path.join(h, x) for h in _both(self.home) for x in (*SECRET, *CONTROL, state)]
        return any(under(p, directory) for p in places) and not any(under(directory, p) for p in places)

    def alone(self, directory: str) -> bool:
        """Is DIRECTORY, a real path, one in which no sandbox can be given to write, so that what stands in it is as the user left it: it holds a protected place, or `stays`? Each place is taken by its own name, and
        not by where it leads."""
        home = os.path.realpath(self.home)
        return self.stays(directory) or any(under(os.path.join(home, x), directory) for x in (*SECRET, *CONTROL))

    def stays(self, path: str) -> bool:
        """Is PATH, a real one, a file or a directory that no line can give a sandbox to write: a secret store of the user's, or in one; or the system's? A file that only lies beside a protected place can be given by its own name."""
        home = os.path.realpath(self.home)
        return any(under(path, os.path.join(home, x)) for x in SECRET) or _systems(path)

    def users_own(self, link: str) -> bool:
        """Is LINK, a symbolic link on a path's way, the user's own or the system's: can no sandbox be given to write in its directory?"""
        directory = os.path.dirname(link)
        return self.users_alone(directory) or self.stays(directory)

    def shown(self, path: str, mode: str, declared: bool = False) -> str:
        """Why PATH is shown to no sandbox in MODE, whoever asks: it gives the home whole or a protected place, by its name or by where it leads. In the form of `source`."""
        for c in _both(path):
            if self.whole(c):
                return " (it would show all of '%s': / , $HOME or a parent of it)." % c
            if place := self.protected(c, mode, declared):
                return " ('%s' %s)." % (c, place)
        return ""

    def source(self, path: str, mode: str, declared: bool = True) -> str:
        """Why PATH may be no source of a path that is DECLARED, or of a channel, in MODE, by its name and by where it leads: what follows the source in the sentence; "" where it may."""
        if why := self.shown(path, mode, declared):
            return why
        why = agents_own(path, self.base, self.logins)
        return why and ": %s." % why


def _systems(path: str) -> bool:
    """Can the user write neither PATH, a real one, nor any directory above it, whatever their modes are now? Whoever owns one can change its mode, but where it is mounted read-only."""
    while path != "/":
        try:
            if os.access(path, os.W_OK) or os.stat(path).st_uid == os.getuid() and not os.statvfs(path).f_flag & os.ST_RDONLY:
                return False
        except OSError:
            return False
        path = os.path.dirname(path)
    return True


def _both(path: str) -> tuple[str, ...]:
    """PATH, by its name and by where it leads."""
    return tuple(dict.fromkeys((path, os.path.realpath(path))))


def agents_own(path: str, base: str, logins: Iterable[str]) -> str:
    """Why PATH is none of [connect]'s, by an agent's state directory, BASE, "" for none, and the LOGINS in it; "" where it may be one. Each path is taken by its name and by where it leads."""
    logins = [x.rstrip("/") for x in logins]
    for c in (path, os.path.realpath(path)) if base else ():
        for b in (base, os.path.realpath(base)):
            if under(b, c):
                return ("'%s' %s the agent's state directory '%s': what a role sees of it is the profile's channels and hide list, "
                        "and its login is the account's (--account); not a [connect] path" % (c, "is" if c == b else "contains", b))
            for x in logins:
                if under(c, b + "/" + x):
                    return "'%s' is the agent's login ('%s' in its state directory): the account's, never a [connect] path" % (c, x)
    return ""
