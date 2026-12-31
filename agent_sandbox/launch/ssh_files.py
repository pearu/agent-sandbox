"""THE FILES THAT A LAUNCH TAKES SSH'S WORD FROM, judged before any program of ssh's runs (#504, Stage 5a): ssh's configuration, with every file that it includes, the hosts' keys on record, and the key that is named.

ssh reads them on this host, with the user's rights. So each lies where no sandbox can be given to write (core/protected.py), and every link on its way stands there too; else the launch is refused, and nobody is asked, as a yes would be
to a file that may be another by the time ssh reads it. As nothing on the way of one can change in between, ssh may read it by its name.
What is judged is where a file lies, and not who wrote it: one that the user has filled from another place is heard. No command that it names is run on this host (core/external/ssh.py).

A KEY may lie in the project, or in another directory that a sandbox writes in: of its way the links alone are judged, and what is loaded, and shown of it, is what was judged, by its opening (launch/broker.py)."""

from __future__ import annotations

import contextlib
import os
import pwd
import re
from collections.abc import Iterator
from typing import NamedTuple

from ..core import ENC, ERRS, Refused, files, tilde
from ..core.links import FILE, followed
from ..core.protected import Guard
from ..core.text import fnmatch, realpath_s
from ..core.values import under
from ..core.ways import Ways

SYSTEMS = "/etc/ssh"


class Asked(NamedTuple):
    """The HOSTS that a launch may reach over ssh; is its key UNRESTRICTED, for every host? The KEY that the line names, "" for ssh's own choice, how long it is held, the TIMEOUT, "" for as long as the session lasts; and the network's MODE."""

    hosts: tuple[str, ...]
    unrestricted: bool
    key: str
    timeout: str
    mode: str


class Key(NamedTuple):
    """A private key, as it was NAMED, and where it really is, its PATH; is that where no sandbox can be given to write, ALONE? AT which place its public half shows, and where that really is, PUBLIC, "" for none that can be read."""

    named: str
    path: str
    alone: bool
    at: str
    public: str


class Files(NamedTuple):
    """Where each really is, by the home that asb goes by, "" for none that can be read: the HOSTS' keys on record, and the user's CONFIGuration; and the KEY that the line names. And where the configuration has a COMMAND that decides whether a
    block applies, a `Match exec`: each file and line."""

    hosts: str
    config: str
    key: Key | None
    commands: tuple[str, ...] = ()


class Judge:
    """Of ssh's files, by the GUARD and where paths lead, WAYS. ssh takes the home of the ACCOUNT, and asb goes by $HOME: where they are two, the files of both count."""

    def __init__(self, guard: Guard, project: str, ways: Ways, account: str = "") -> None:
        self.home, self.project, self.ways = guard.home, project, ways
        self.guards = tuple(dict.fromkeys(guard._replace(home=h) for h in (guard.home, account or account_home(guard.home))))
        self.commands: list[str] = []
        self._heard: set[tuple[str, tuple[str, ...]]] = set()

    def configuration(self) -> None:
        """Every file of it that ssh may read. Refused: one is not the user's alone, or asb cannot tell which file is included."""
        users = tuple(g.home + "/.ssh" for g in self.guards)
        for d in users:
            self._hears(d + "/config", users, "")
        self._hears(SYSTEMS + "/ssh_config", (SYSTEMS,), "")

    def place(self, path: str, by: str = "") -> str:
        """Where the file PATH really is, "" for nothing there; included BY which line, "" for none. Refused: it is not the user's alone; or, with nothing there, whoever can be given to write in its directory might put it there."""
        linked = any(under(path, x) and self.ways.text(x) is not None for x in (g.home + "/.ssh" for g in self.guards))
        instead = "~/.ssh has to be a directory of its own, and not a link" if linked else "Keep it in ~/.ssh"
        target = self._way(path, "%s%s is read through" % (tilde(path, self.home), by), instead)
        there = target != "" and self.ways(target).kind != ""
        d = target or "/"
        while not self.ways(d).kind:
            d = os.path.dirname(d)
        if not any(g.stays(target) if there else g.alone(d) for g in self.guards):
            raise self._no("%s%s is read from" % (tilde(path, self.home), by), target if there else d, instead)
        return target if there else ""

    def key(self, named: str) -> Key:
        """The one that is NAMED, by the line or by ssh; a relative one is the project's."""
        path = os.path.join(self.project, named)
        says = "Name the key by the place where it really is"
        target, public = (self._way(x, "the key %s is read through" % tilde(x, self.home), says) for x in (path, path + ".pub"))
        shows = self.ways(public).kind == FILE and os.access(public, os.R_OK)
        return Key(named, target, any(g.alone(os.path.dirname(target)) for g in self.guards), realpath_s("/", path + ".pub"), public if shows else "")

    def _way(self, path: str, what: str, instead: str) -> str:
        """Where PATH leads, "" for a loop. Refused: a part of its way that is not above that place, a link or a directory that is left again by `..`, stands where a sandbox can be given to write."""
        met: list[str] = []

        def text(at: str) -> str | None:
            met.append(at)
            return self.ways.text(at)
        to = followed(path, text)
        target = to[1] if to else ""
        for at in met:
            if not (target and under(target, at)) and not any(g.alone(os.path.dirname(at)) for g in self.guards):
                raise self._no(what, at, instead)
        return target

    def _no(self, what: str, where: str, instead: str) -> Refused:
        return Refused(1, "ssh: %s %s, which a sandbox can be given to write, and a launch with an ssh host goes by no such file. %s. Refusing to launch" % (what, tilde(where, self.home), instead))

    def _hears(self, path: str, beside: tuple[str, ...], by: str) -> None:
        """The file PATH and all that it includes, a name without a directory from each of BESIDE."""
        where = self.place(path, by)
        if not where or (where, beside) in self._heard:
            return
        self._heard.add((where, beside))
        for n, line in enumerate(files.read_if_regular(where).decode(ENC, ERRS).split("\n"), 1):  # what the user cannot read ssh cannot either
            if has_command(line):
                self.commands.append("%s, line %d" % (tilde(path, self.home), n))
            for word in included(line):
                if word is None or "%" in word or "${" in word or word[:1] == "~" and word[1:2] not in ("", "/"):
                    raise Refused(1, "ssh: %s, line %d: asb cannot tell which file this Include names (%s). Name the file by its path, or under ~/. Refusing to launch" % (tilde(path, self.home), n, line.strip()))
                for at in [g.home + word[1:] for g in self.guards] if word[:1] == "~" else [word] if word[:1] == "/" else [d + "/" + word for d in beside]:
                    for one in _matches("", at.split("/")[1:]):
                        self._hears(one, beside, " (included by %s, line %d)" % (tilde(path, self.home), n))


_BLANK = " \t\r"
_PATTERN = re.compile(r"[*?[\\]")


def included(line: str) -> list[str | None]:
    """The words of LINE, one of ssh's configuration, if it is an Include; None for what is no word, as a quote is open."""
    keyword, words = _read(line)
    return words if keyword == "include" else []


def has_command(line: str) -> bool:
    """Is LINE a Match with an `exec` among what it asks? Each but the first three words here has a value behind it."""
    keyword, words = _read(line)
    asked = iter(words if keyword == "match" else [])
    for x in asked:
        name, given, _ = (x or "").lower().removeprefix("!").partition("=")
        if name == "exec":
            return True
        if name not in ("all", "canonical", "final") and not given:
            next(asked, None)
    return False


def _read(line: str) -> tuple[str, list[str | None]]:
    """LINE's keyword, in small letters, and the words behind it. ssh takes the first in a way of its own, and what follows as a shell would."""
    word, rest = _first(line.partition("\0")[0].rstrip(_BLANK + "\f"))
    if not word:  # what is blank before it
        word, rest = _first(rest)
    return word.lower(), _words(rest.lstrip(_BLANK))


def _first(text: str) -> tuple[str, str]:
    """TEXT's first word, and what is behind it: it ends at a blank, at a `=`, one of which may stand among the blanks, or where a quote that is open in it is closed, with nothing between."""
    m = re.search(r'[ \t\r"=]', text)
    if m is None:
        return text, ""
    word, rest = text[:m.start()], text[m.end():]
    if m[0] == '"':
        quoted, closed, rest = rest.partition('"')
        return (word + quoted, rest.lstrip(_BLANK)) if closed else ("", "")
    rest = rest.lstrip(_BLANK)
    return word, rest[1:].lstrip(_BLANK) if m[0] != "=" and rest[:1] == "=" else rest


def _words(text: str) -> list[str | None]:
    out: list[str | None] = []
    word, quote, n = None, "", 0
    while n < len(text):
        c, after = text[n], text[n + 1:n + 2]
        n += 1
        if word is None:
            if c in " \t":
                continue
            if c == "#":
                break
            word = ""
        if c == "\\" and after and (after in "'\"\\" or after == " " and not quote):
            word += after
            n += 1
        elif not quote and c in " \t":
            out.append(word)
            word = None
        elif c == quote:
            quote = ""
        elif not quote and c in "'\"":
            quote = c
        else:
            word += c
    if word is not None:
        out.append(None if quote else word)
    return out


def _matches(at: str, parts: list[str]) -> Iterator[str]:
    """AT and PARTS as one path; where one of them is a pattern, that path up to it, as something may be there later, then each that it matches now. One with a bracket or a backslash is taken for more than ssh takes it for."""
    for n, part in enumerate(parts):
        if _PATTERN.search(part):
            yield at + "/" + part
            names: list[str] = []
            with contextlib.suppress(OSError):
                names = sorted(os.listdir(at or "/"))
            if part[0] in ".\\" and parts[n + 1:]:  # as a pattern takes them; neither is a file by itself
                names += [".", ".."]
            more = "[" in part or "\\" in part
            for name in names:
                if name.startswith(_PATTERN.split(part)[0]) if more else fnmatch(name, part) and (name[0] != "." or part[0] == "."):
                    yield from _matches(at + "/" + name, parts[n + 1:])
            return
        at += "/" + part
    yield at


def judged(asked: Asked, judge: Judge) -> Files:
    """What a launch goes by for what is ASKED, as JUDGE has it, with nothing run and nothing made. Refused: why it does not start."""
    if asked.mode == "strict" and asked.unrestricted:
        raise Refused(2, "--ssh-unrestricted is not supported in strict mode (the egress firewall pins named hosts); use --ssh HOST.")
    judge.configuration()
    hosts, config = (x if x and os.access(x, os.R_OK) else "" for x in (judge.place(judge.home + "/.ssh/" + name) for name in ("known_hosts", "config")))
    return Files(hosts, config, judge.key(asked.key) if asked.key else None, tuple(judge.commands))


def not_run(files_: Files) -> str:
    """The sentence for FILES_' commands; "" where there is none."""
    return "ssh: a Match exec (%s): asb does not run its command on this host, and takes each host as if it had failed" % "; ".join(files_.commands) if files_.commands else ""


def account_home(other: str) -> str:
    """The user's by the system's record, which ssh goes by; the OTHER where that has none."""
    try:
        return pwd.getpwuid(os.getuid()).pw_dir
    except KeyError:
        return other
