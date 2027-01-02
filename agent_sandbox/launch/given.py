"""WHAT EACH CHANNEL AND PATH IS GIVEN, for a line of asb (#504, Stage 5a), and which files its role is briefed from.

ONE ORDER, `_said`: the preset gives every channel of the profile's its mode; then what is said of a channel, of the project or of a path, one after the other: [share-memory]; the file's lines of [connect]
for the role; AGENT_SANDBOX_CONNECT; --connect. The last word for a key holds, and takes the whole of the earlier one's place. A line that is not understood refuses the launch: it is never passed over.

THE ROLE'S OWN POLICY, the project's .agent-sandbox and the files that the role is briefed from, is `read-only` where nobody has said anything of it, and never `read-write`, by whatever way what is
given leads to it, a channel's own place too.

It is for a line that may start or join a sandbox, and for --check (reach.needed). What a sandbox is built from these is the engine's later phases' (Stage 5a, the build)."""

from __future__ import annotations

import collections
import contextlib
import dataclasses
import json
import os
import re
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from ..core import Refused, stores, tilde
from ..core.agent import Level, Levels
from ..core.approval import DOTFILE, ROLES_FILE
from ..core.connect import OWN_FILE, OWN_PURPOSE, PROJECT, Bad, Declared, Of, Outside, Store, at_home, declared, filled, judged, kept, of_another, place, preset_fault, writes
from ..core.contract import Channel, Path
from ..core.files import globbed
from ..core.line import Line
from ..core.logins import Login
from ..core.policy import SECTIONS, Entry, Header, Policy, View
from ..core.questions import Told
from ..core.text import BLANKS, and_list, realpath_s
from .reach import Reach, Word

LADDER = {"isolated": "own", "inherit": "copy-on-write", "shared": "read-write", "native": "read-write"}  # each preset's mode, for a channel of which the profile says no other
SHARES = ".agent-sandbox [share-memory]"  # where a share is said
_NAME = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*?)(-\*)?")  # what a [briefing:...] names: a role, or NAME-*, every role of that name


class Given(NamedTuple):
    """What a key is given: a line's words, and WHERE they were said. The PROJECT's own `read-write` is nobody's word: ""."""

    mode: str
    source: Outside | Store | None = None
    scope: str = ""
    where: str = ""
    written: str = ""
    directory: bool = False


class Briefed(NamedTuple):
    """The FILE that a role is briefed from, as WRITTEN too, and its project's ADDENDA, each its path and the same as written, in the order in which they are read. The TEXT is the role's purpose as every
    reader gets it (#353): the file's, then each addendum's after a line that says where it is from, and that it wins."""

    file: str
    written: str
    addenda: tuple[tuple[str, str], ...] = ()
    text: str = ""


class Host(NamedTuple):
    """What a line is judged beside: what a line of [connect] is read beside, OF, whose role is the one that is meant; the user's ENVIRONment; the name asb was INVOKED by; is the project's file THERE; and
    the text of each PURPOSE file that is there, by its path, None for a line that starts no session."""

    of: Of
    environ: Mapping[str, str]
    invoked: str = "asb"
    there: bool = False
    purpose: Mapping[str, str] | None = None


@dataclasses.dataclass(frozen=True, slots=True)
class Channels:
    """The PRESET, and how copy-on-write is made, the OVERLAY; what EACH channel, by its name, the PROJECT, and each path, by its place, is given; what the role is BRIEFED from; and what is SAID, each
    sentence, and is it said without --verbose? The LACKING: the profile's sentence for each login that a channel's source has not. And, for a session that joins the role, that a part of what the line says
    is not COMPARED with what runs, "" for none (until Stage 6). The SHARES: each line of [share-memory] that names a project, and the place that it gives the memory of one, where nothing that was said later does."""

    preset: Word
    overlay: Word
    each: Mapping[str, Given]
    briefed: Briefed | None
    said: tuple[tuple[bool, str], ...]
    lacking: tuple[str, ...]
    compared: str
    shares: tuple[tuple[str, str], ...] = ()


class Starts(NamedTuple):
    """What a session of the role's agent is started with, as far as the line settles it: what the role is TOLD to keep or to watch; its LEVELS; the text of its first turn, START, "" for none; is it a turn that --serve or --summarize SERVED; and is the project's file
    that it goes by APPROVED?"""

    told: Told = Told()
    levels: Levels = Levels(Level(), Level(), Level(), Level())
    start: str = ""
    served: bool = False
    approved: bool = False


class Handed(NamedTuple):
    """What the launch itself needs of the line's answer (launch/mounted.py): the CHANNELS; what the sandbox may REACH; the paths that are hidden, HIDE, with what is SAID of the names; the KEY that the line names for ssh and its TIMEOUT; the PORT
    of the host's proxy; and the TOOLS' environment in use. For what the role is told (launch/briefs.py): its LOGIN, None where its end is not known; has the project's file SECTIONS for roles; and is the
    SESSION the role's own, one of its agent's or --serve's, and no command's nor --summarize's? For the profile's module: the SECTION of the file that has its name, its keys and values; and what a session STARTS with. bash holds it as ONE WORD, of ASCII and on one line, and hands it on unread: the project's file is not read again, as it may have changed since. The seam's, until a launch is one process
    (Stage 6)."""

    channels: Channels
    reach: Reach
    hide: tuple[str, ...] = ()
    said: tuple[str, ...] = ()
    key: str = ""
    timeout: str = ""
    port: str = ""
    tools: str = ""
    login: Login | None = None
    sections: bool = False
    session: bool = False
    section: tuple[tuple[str, str], ...] = ()
    starts: Starts = Starts()

    @property
    def word(self) -> str:
        c = self.channels
        each = {k: [g.mode, None if g.source is None else list(g.source), g.scope, g.where, g.written, g.directory] for k, g in c.each.items()}
        return json.dumps([c.preset, c.overlay, each, c.briefed, c.lacking, c.shares, self.reach.fields, *self[2:]])

    @classmethod
    def read(cls, word: str) -> Handed:
        preset_, overlay_, each, briefed_, lacking, shares, reach_, hide, said, key, timeout, port, tools, login, sections, session, section, (told, levels, *starts) = json.loads(word)

        def one(mode: str, source: list[str] | None, scope: str, where: str, written: str, directory: bool) -> Given:
            return Given(mode, None if source is None else Outside(*source) if len(source) == 1 else Store(*source), scope, where, written, directory)
        b = None if briefed_ is None else Briefed(briefed_[0], briefed_[1], tuple((path, written) for path, written in briefed_[2]), briefed_[3])
        c = Channels(Word(*preset_), Word(*overlay_), {k: one(*g) for k, g in each.items()}, b, (), tuple(lacking), "", tuple((line, at) for line, at in shares))
        return cls(c, Reach.read(reach_), tuple(hide), tuple(said), key, timeout, port, tools, login and Login(*login), sections, session, tuple((key, value) for key, value in section),
                   Starts(Told(*told), Levels(*(Level(*x) for x in levels)), *starts))


def given(x: Line, view: View | None, h: Host) -> Channels:
    """For the line X, by VIEW, the file in force for the role. Refused: why the launch is."""
    r = _Reader(x, view, h)
    over, at = overlay(x, view, h.environ), preset(x, view, h.environ)
    if at.value == "native":
        r.say("preset native: state isolation is OFF -- every channel read-write, the config file whole, memory unscoped, and the per-session scratch not applied. This exists so that a difference from "
              "`--preset none` is a bug in agent-sandbox; it is not a way to run day to day. The network mode, the syscall filter, the profile's environment pins and the CWD bind still apply.")
    each = {c.name: Given(rung(c, at.value), where="preset " + at.value, written=c.name) for c in h.of.contract.channels if c.paths} | {PROJECT: Given("read-write", written=PROJECT)}
    for where, d in r.lines():
        each[d.key] = Given(d.mode, d.source, d.scope, where, d.written, d.directory)
    b = briefed(view, h.of, h.purpose, h.invoked) if view and h.purpose is not None else None
    r.own_policy(each, b, at.value == "native")
    r.differs(each, at.value)
    shares = tuple((line, key) for line, key in r.shared if each[key].where == SHARES)
    return Channels(at, over, each, b, tuple(r.said), tuple(_lacking(each, h.of)) if at.value != "native" else (), _not_compared(each, h.of), shares)


# ---- one word of a few ----

def _word(x: Line, view: View | None, environ: Mapping[str, str], flag: str, variable: str, section: str, key: str) -> Word:
    """The line's FLAG, else the VARIABLE, else the file's KEY; an empty one is none."""
    e = view.one(section, key) if view else None
    return next((w for w in (Word(x.last(flag), flag), Word(environ.get(variable, ""), variable), Word(e.value, ".agent-sandbox %s %s" % (_at(e), key)) if e else Word("")) if w.value), Word(""))


def preset(x: Line, view: View | None, environ: Mapping[str, str]) -> Word:
    """The preset that holds, `inherit` where nothing names one. Refused: it is none, or one that only the line may name."""
    word = _word(x, view, environ, "--preset", "AGENT_SANDBOX_PRESET", "sandbox", "preset")
    fault = "" if word == Word("native", "--preset") else preset_fault(word.value)
    if fault:
        raise Refused(1 if word.where.startswith(".") else 2, "preset (%s): %s" % (word.where, fault))
    return word if word.value else Word("inherit")


def overlay(x: Line, view: View | None, environ: Mapping[str, str]) -> Word:
    """How copy-on-write is made: `auto`, the default, or `off`. Refused: another word; one of the file's is no line."""
    word, words = _word(x, view, environ, "--overlay", "AGENT_SANDBOX_OVERLAY", "overlay", "mode"), SECTIONS["overlay"].keys["mode"].words
    if word.value and word.value not in words:
        raise Refused(2, "overlay (%s): unknown mode '%s' (%s)" % (word.where, word.value, "|".join(words)))
    return word if word.value else Word("auto")


def rung(c: Channel, preset: str) -> str:
    """The mode of the channel C under PRESET, which no line has moved."""
    return dict(c.modes).get(preset, LADDER[preset])


# ---- what is said of a key ----

class _Reader:
    def __init__(self, x: Line, view: View | None, h: Host) -> None:
        self.x, self.view, self.h, self.of, self.home = x, view, h, h.of, h.of.guard.home
        self.said: list[tuple[bool, str]] = []
        self.shared: list[tuple[str, str]] = []  # a line of [share-memory], and the place of a memory that it names

    def say(self, text: str, always: bool = True) -> None:
        self.said.append((always, text))

    def lines(self) -> Iterator[tuple[str, Declared]]:
        """What each line declares, and where it stands, in the one order. Refused: a launch does not take it."""
        where = SHARES
        try:
            for d in self.shares():
                yield where, d
            for where, text in self._written():
                yield where, declared(text, self.of)
        except Bad as e:
            raise Refused(1, "connect (%s): %s" % (where, e)) from e

    def _written(self) -> Iterator[tuple[str, str]]:
        yield from ((".agent-sandbox " + _at(e), e.value) for e in (self.view.many("connect") if self.view else ()))
        variable = "AGENT_SANDBOX_CONNECT"
        for name, texts in (variable, self.h.environ.get(variable, "").split(";")), ("--connect", self.x.each("--connect")):
            yield from ((name, t) for t in texts if t.strip(BLANKS))

    def shares(self) -> Iterator[Declared]:
        """What [share-memory] declares: of `all`, the channel `projects`; of a project, its memory, as its role `default` has it. A pattern is each directory that it matches whose memory is there."""
        values = [e.value for e in (self.view.many("share-memory") if self.view else ())]
        channels = {c.name: c for c in self.of.contract.channels if c.paths}
        memory = channels["memory"].paths[0] if "memory" in channels else None
        if values == ["all"]:
            if "projects" in channels:
                yield Declared("projects", "read-write", written="projects")
            else:
                self.say("share-memory: profile '%s' has no 'projects' channel; 'all' is ignored" % self.of.contract.name)
        elif values and (memory is None or "{slug}" not in memory.path):
            self.say("share-memory: profile '%s' has no per-project 'memory' channel; the shares are ignored" % self.of.contract.name)
        elif values and memory:
            this = self._name(self.of.project)
            for value, project in ((v, p) for v in values for p in self._projects(v, memory)):
                real = os.path.realpath(project)
                name = self._name(real)
                if name != this:  # its own memory is there, at its own mode
                    written = memory.written.replace("{slug}", "{slug:%s}" % project) + "/"
                    at = judged(memory.path.replace("{slug}", name), written, "read-only", self.of)
                    d = kept(Declared(at, "read-only", Store(real, "default", "sandbox:" + project), "", written, True))
                    self.shared.append((at_home(value, self.home), d.key))
                    yield d

    def _projects(self, value: str, memory: Path) -> Iterator[str]:
        """The projects that VALUE, a line of [share-memory], names."""
        if value == "all":
            raise Bad("'all' is every project's memory, so it stands alone")
        if of_another(value):
            raise Bad("'%s': only '~' and '~/' are expanded, not another user's home" % value)
        path = place(value, self.of.project, self.home)
        if not set(value) & set("*?["):
            yield path
            return
        found: list[str] = []
        with contextlib.suppress(OSError):  # a directory that cannot be listed has none to share
            found = [os.path.realpath(p) for p in globbed(path.split("/")[1:]) if os.path.isdir(p)]
        shared = [p for p in found if self._has_memory(p, memory)]
        if not shared:
            self.say("share-memory: pattern '%s' matched no project with memory" % value)
        yield from shared

    def _has_memory(self, project: str, memory: Path) -> bool:
        at = memory.path.replace("{slug}", self._name(project))
        there = _store(self.of, project, "default").has(at, at)
        return there != "" and os.path.isdir(there)

    def _name(self, project: str) -> str:
        name = self.of.slug(project)
        if not name or "/" in name:
            raise Bad("profile '%s' gave no usable slug for %s" % (self.of.contract.name, project))
        return name

    def own_policy(self, each: dict[str, Given], b: Briefed | None, native: bool) -> None:
        """The files of the role's own policy, in EACH. Under NATIVE nothing is said for them. Refused: one is `read-write`; or, but under NATIVE, what is given `read-write`, by a line or by the preset,
        shows one at another place than its own, where it is `read-only`."""
        files = [(realpath_s(self.of.project, DOTFILE), "./" + DOTFILE, "built in, #143", OWN_FILE)]
        files += [(f, f, "built in, #222", OWN_PURPOSE) for f in ((b.file, *(path for path, _ in b.addenda)) if b else ())]
        for path, written, where, never in files:
            there = self.h.there or "#143" not in where
            for key, g in each.items():
                if (key == path or there and not native) and (why := writes(path, key, g.mode, g.source, self.of, never)):
                    raise Refused(1, "connect (%s): '%s = %s' is refused: %s." % (g.where, g.written, " ".join(filter(None, (g.mode, source_of(g, self.home)))), why))
            if path not in each and there and not native:
                try:
                    d = kept(Declared(judged(path, written, "read-only", self.of), "read-only", written=written))
                    each[d.key] = Given(d.mode, where=where, written=written)
                except Bad as e:
                    raise Refused(1, "connect (%s): %s" % (where, e)) from e

    def differs(self, each: Mapping[str, Given], preset: str) -> None:
        """What is given otherwise than by PRESET, a line each, with --verbose."""
        self.say("connect: preset %s (%s, for a channel of which the profile says no other)" % (preset, LADDER[preset]), always=False)
        for g in each.values():
            if g.where and not g.where.startswith(("preset ", "built in")):
                self.say("connect: %s = %s (%s)" % (g.written, " ".join(filter(None, (g.mode, source_of(g, self.home), g.scope))), g.where), always=False)


def source_of(g: Given, home: str) -> str:
    """G's, as a line has it."""
    return g.source.written if isinstance(g.source, Store) else "outside:" + tilde(g.source.path, home) if g.source else ""


def _not_compared(each: Mapping[str, Given], of: Of) -> str:
    """The keeper has no record of the project's mode, nor of a source that is `outside:`."""
    own = ["'%s = %s' (%s)" % (g.written, " ".join(filter(None, (g.mode, source_of(g, of.guard.home)))), g.where)
           for key, g in each.items() if g.where in ("--connect", "AGENT_SANDBOX_CONNECT") and (key == PROJECT or isinstance(g.source, Outside))]
    return own and "this session has what the role '%s' was started with: %s %s not compared with it" % (of.role, and_list(own), "are" if own[1:] else "is") or ""


def _store(of: Of, project: str, role: str) -> stores.Store:
    return stores.Store.of(of.guard.state, of.contract.name, stores.slug(project), role)


def kept_at(c: Channels, of: Of) -> Iterator[tuple[str, str]]:
    """Of each channel's path of which the role has one store: the path, and where that store is."""
    store = _store(of, of.project, of.role)
    for ch in of.contract.channels:
        if not ch.paths or (g := c.each[ch.name]).scope == "join-scoped":
            continue
        for p in ch.paths:
            mode = stores.COPY if g.mode == "copy-on-write" and (p.kind == "file" or c.overlay.value == "off") else g.mode
            if mode in (stores.OWN, stores.SEEDED, stores.COPY):
                at = filled(p.path, of)
                yield at, store.slot(ch.name, mode, at, g.scope)


def _lacking(each: Mapping[str, Given], of: Of) -> Iterator[str]:
    """The profile's sentence for each login that is not where its channel's source has it. A channel at `own` has none."""
    for c in of.contract.channels:
        if not (c.logins and c.paths) or (g := each[c.name]).mode == "own":
            continue
        path, native = c.paths[0].path, dict(c.paths[0].says).get("outside", c.paths[0].path)
        at = g.source.path if isinstance(g.source, Outside) else _store(of, g.source.project, g.source.role).has(filled(path, of), filled(native, of)) if g.source else filled(native, of)
        yield from ("%s: %s" % (c.name, note) for name, note in c.logins if at and not os.path.exists(at + "/" + name))


# ---- what the role is briefed from ----

def briefed(view: View, of: Of, purpose: Mapping[str, str], invoked: str) -> Briefed | None:
    """By VIEW, the file for the role that OF has: one that no line of [briefing] names is briefed from nothing. PURPOSE has the text of each file that is there. Refused: the file is not."""
    globs = [x.glob for x in view.lines if (x.name == "briefing" and x.says if isinstance(x, Header) else (x.section, x.key) == ("briefing", "file"))]
    if not globs:
        return None
    named = view.one("briefing", "file")
    written = (named.value if named and named.value else ROLES_FILE).replace("{role}", of.role)
    file = realpath_s(of.project, at_home(written, of.guard.home))
    if file not in purpose:
        raise Refused(1, "role '%s' is briefed from '%s' ([briefing]), which does not exist. Refusing rather than running the role without its purpose: create it, or drop the role's [briefing] section, "
                         "then %s --trust." % (of.role, written, invoked))
    names = [m[1] for g in globs if (m := _NAME.fullmatch(g))][-1:]  # the last that is a name, and then the role's own
    beside = [tuple(os.path.join(os.path.dirname(f), n + ".addendum.md") for f in (file, written)) for n in dict.fromkeys([*names, of.role])]
    addenda = tuple((path, as_written) for path, as_written in beside if path in purpose)
    text = "".join("\nagent-sandbox: this project's addendum, from %s; it extends the text above and overrides it where they differ:\n\n%s" % (as_written, purpose[path]) for path, as_written in addenda)
    return Briefed(file, written, addenda, purpose[file] + text)


# ---- the lines that change nothing ----

def idle(p: Policy, of: Of, preset: str) -> Iterator[str]:
    """The lines of [connect] in the file P that change nothing: one that a later line of its section replaces, for whichever role; and, for the role that OF has, the only one of a channel, where it
    says what PRESET gives that channel."""
    def read(e: Entry) -> Declared | None:
        try:
            return declared(e.value, of)
        except Bad:
            return None
    lines = [(e, d) for e in p.everyone().many("connect") if (d := read(e))]
    before: dict[tuple[str, str], str] = {}
    for e, d in lines:
        said = "%s = %s" % (d.written, e.value.partition("=")[2].strip())
        if at := before.get((e.glob, d.key)):
            yield "%s %s: set twice; the earlier '%s' never applies" % (_at(e), d.written, at)
        before[e.glob, d.key] = said
    view = p.for_role(of.role)
    holds = view.many("connect")
    times = collections.Counter(d.key for e, d in lines if e in holds)
    shared = [e.value for e in view.many("share-memory")] == ["all"]  # which moves `projects`
    for e, d in lines:
        c = next((c for c in of.contract.channels if c.name == d.key and c.paths), None)
        if c and e in holds and times[d.key] == 1 and not (d.source or d.scope) and d.mode == rung(c, preset) and not (shared and c.name == "projects"):
            yield "%s %s = %s: already preset %s's rung for %s; the line does nothing" % (_at(e), d.key, d.mode, preset, d.key)


def unshared(each: Mapping[str, Given], of: Of) -> Iterator[str]:
    """Each project of [share-memory] that has nothing to share: its role `default` keeps no memory, and it has none natively."""
    for at, g in each.items():
        if g.where == SHARES and isinstance(g.source, Store) and not ((there := _store(of, g.source.project, g.source.role).has(at, at)) and os.path.exists(there)):
            yield "[share-memory] %s: nothing to share yet -- no memory, in its role or natively" % tilde(g.source.project, of.guard.home)


def _at(e: Entry) -> str:
    """The section that E is written in."""
    return "[%s]" % e.section if e.glob == "*" else "[%s:%s]" % (e.section, e.glob)
