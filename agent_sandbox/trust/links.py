"""The links of a project that lead out of what its launches were given (#401, #409; #504, Stage 5a). What one stands for, and when it is approved: core/links.py.

WHERE THEY ARE LOOKED FOR. Each launch leaves the VIEW that it had, one for each profile and role: what shows at each path, and what each path of [connect] was declared as. A link waits that is on the way of a
declared path's source, or that lies in a directory which a launch bound plainly from the host; that leads to something; that the view does not show at its own place; and that is neither approved nor covered. One to what
no declaration may name is never asked about: it is said so. So is one whose name the record cannot hold.

WHO ANSWERS. A person at a terminal, for one link at a time. With none, or with --yes, which is the file's alone, what waits is named, and nothing is approved."""

from __future__ import annotations

import contextlib
import dataclasses
import os
from collections.abc import Collection, Iterable, Iterator
from typing import NamedTuple

from .. import core
from ..core import ENC, ERRS, Refused, policy, read_lines, tilde
from ..core.connect import Bad, Declared, Of, Outside, declared
from ..core.links import Link, NotRecorded, Record, Step, followed, kind
from ..core.protected import Guard
from ..core.terminal import confirmed, visible
from ..core.values import under

PLAIN = ("read-only", "read-write")
_SHOWN = ("ro", "rw", "rwfile")
_DECLARED = "connect"


type Moved = tuple[tuple[str, str], ...]


def moved(*tops: str) -> Moved:
    """Those of TOPS, a home and a project, that lie elsewhere, by a link at them or above: (where, as it is written)."""
    return tuple((real, top) for top in tops if (real := os.path.realpath(top)) != top)


def placed(path: str, by: Moved) -> str:
    """The host's PATH as the role has it: below a top that lies elsewhere, at that top."""
    return next((top + path[len(real):] for real, top in by if under(path, real)), path)


class Mount(NamedTuple):
    """A line of a view: what is AT a path, of a KIND, from a SOURCE on the host, in a MODE; or, of the kind `connect`, that path as it was declared."""

    at: str
    kind: str
    source: str
    mode: str


@dataclasses.dataclass(frozen=True, slots=True)
class View:
    mounts: tuple[Mount, ...]
    declared: tuple[Mount, ...]
    state: str  # asb's state directory, whose stores are the roles' own
    moved: Moved = ()

    @classmethod
    def read(cls, path: str, state: str, moved: Moved = ()) -> View:
        """The one at PATH; one that is not there, or cannot be read, shows and declares nothing."""
        ms: list[Mount] = []
        with contextlib.suppress(OSError):
            ms = [Mount(*x) for x in (y.split("\t") for y in read_lines(path)) if len(x) == 4]
        return cls(tuple(m for m in ms if m.kind != _DECLARED), tuple(m for m in ms if m.kind == _DECLARED), state, moved)

    def at(self, path: str) -> Mount | None:
        """What shows at PATH: the last mount that is there or above it."""
        return next((m for m in reversed(self.mounts) if under(path, m.at)), None)

    def shows(self, path: str) -> bool:
        """Does the role see the host's PATH at PATH, in whatever mode? What leads there gives it nothing."""
        m = self.at(path)
        if m is None or m.kind not in _SHOWN or m.source == "":
            return False
        there = placed(m.source.rstrip("/") + path[len(m.at.rstrip("/")):], self.moved)  # a view has a source by its real path
        return there == placed(path, self.moved) and not under(there, placed(self.state, self.moved))

    def hosts(self, m: Mount) -> bool:
        """Is M the host's own at its place?"""
        return m.kind in _SHOWN and placed(m.source, self.moved) == placed(m.at, self.moved)

    def inside(self) -> Iterator[tuple[str, str]]:
        """Each link in a directory that is bound plainly, but one that is a declared path itself, and the mode it has there."""
        own = {m.at for m in self.declared}
        for m in self.mounts:
            if m.mode in PLAIN and not os.path.islink(m.at):
                nested = {x.at for x in self.mounts if x.at != m.at and under(x.at, m.at)} | {self.state}
                yield from ((x, m.mode) for x in _links(m.at, nested) if x not in own)


def _links(directory: str, without: Collection[str]) -> Iterator[str]:
    left = [directory]
    while left:
        with contextlib.suppress(OSError), os.scandir(left.pop()) as entries:  # one that cannot be read has none
            for e in entries:
                if e.path not in without:
                    if e.is_symlink():
                        yield e.path
                    elif e.is_dir(follow_symlinks=False):
                        left.append(e.path)


class Waiting(NamedTuple):
    """The LINKS that wait, a parent before its children; and what is SAID of those that none may ask about."""

    links: list[Link]
    said: list[str]


@dataclasses.dataclass(frozen=True, slots=True)
class Links:
    """PROJECT's, under the profiles that are meant: what a line of [connect] is read beside under each, OF. STATE, asb's state directory, and ROOT, its conda root."""

    project: str
    home: str
    state: str
    root: str
    of: tuple[Of, ...]

    @property
    def guards(self) -> tuple[Guard, ...]:
        """What no declaration may name, under any of them."""
        return tuple(o.guard for o in self.of) or (Guard(self.home, self.state, self.root),)

    @property
    def moved(self) -> Moved:
        return moved(self.home, self.project)

    @property
    def record(self) -> Record:
        return Record(self.project, self.home)

    def waiting(self) -> Waiting:
        directory, name = os.path.split(self.record.path + ".view.")
        try:
            views = sorted(x for x in os.listdir(directory) if x.startswith(name) and not x.endswith(".tmp"))
        except OSError:  # there is none, or nothing to be read
            views = []
        by = self.moved
        return self.waiting_in(*(View.read(os.path.join(directory, x), self.state, by) for x in views))

    def launched(self, profile: str, role: str) -> View:
        """The view of the last launch of ROLE under PROFILE, for the paths that it declared, and not for what lies in its directories; one of nothing where it could not be written."""
        v = View.read(self.record.view(profile, role), self.state, self.moved)
        return dataclasses.replace(v, mounts=tuple(m._replace(mode="-") for m in v.mounts))

    def waiting_in(self, *views: View) -> Waiting:
        approved = self.record.lines()
        return self.judged((x for v in views for x in self.leading_out(v, approved)), approved)

    def judged(self, xs: Iterable[Link], approved: Iterable[str]) -> Waiting:
        """Those of XS, as they were read, that nothing APPROVED answers."""
        links, said = set(), set()
        for x in xs:
            if why := next(filter(None, (g.source(x.target, x.mode) for g in self.guards)), ""):
                said.add(self._refused(x, why))
            elif x.covered(approved):
                continue
            elif not x.recordable:
                said.add("connect: %s: a symbolic link on its way has in its name or its text a tab, a line break, or what stands between two links on record (' ; ', ' -> '), so it cannot be approved, and it leads nowhere in the sandbox" % self._short(x.path))
            elif x.line not in approved:
                links.add(x)
        return Waiting(sorted(links, key=lambda x: x.line.encode(ENC, ERRS)), sorted(said))

    def leading_out(self, v: View, approved: Iterable[str]) -> Iterator[Link]:
        """Every link of V that gives what V does not show."""
        yield from self.unseen(v, self.on_the_way(v), approved)
        for path, mode in v.inside():
            if (to := followed(path)) and (what := kind(to[1])) and not v.shows(to[1]):
                yield Link(path, to[0], to[1], what, mode)

    def on_the_way(self, v: View) -> list[Link]:
        """The one of each path that V declares, but a hidden one, read now."""
        return [x for m in v.declared if m.mode not in ("hide", "", "-") and (x := self.declared(m, followed(m.source)))]

    def unseen(self, v: View, xs: Iterable[Link], approved: Iterable[str]) -> list[Link]:
        """Those of XS, the declared paths' of V, that take something from what V does not show without them. V has what the links brought, each target at its own place: the host's own there is no reason, unless a line declares that place plainly;
        and a store there is one's own, unless another link or line has one at that place."""
        xs = list(xs)
        brought = {x.target for x in xs} | {y.split("\t")[2] for y in approved if y.count("\t") == 4}
        plain = {m.at for m in v.declared if m.mode in PLAIN and m.source == m.at}
        stores = [x.target for x in xs if x.mode not in PLAIN] + [m.at for m in v.declared if m.mode not in PLAIN]

        def there(m: Mount, x: Link) -> bool:
            if m.at not in brought:
                return True
            if v.hosts(m):
                return m.at in plain
            return m.at != x.target or x.mode in PLAIN or stores.count(m.at) > 1
        return [x for x in xs if x.mode != "own" and not dataclasses.replace(v, mounts=tuple(m for m in v.mounts if there(m, x))).shows(x.target)]

    def declared(self, m: Mount, to: tuple[tuple[Step, ...], str] | None) -> Link | None:
        """The one on the way of M's source, which was followed TO a place. A link that is the home, or the project, or above one of them, places what is there, and stands for nothing."""
        way = tuple(s for s in to[0] if not under(self.home, s.link) and not under(self.project, s.link)) if to else ()
        if not to or not way:
            return None
        target = placed(to[1], self.moved)
        what = kind(target)
        return Link(m.at, way, target, what, m.mode) if what and target != m.at else None

    # --- what is said ---

    def _short(self, path: str) -> str:
        return tilde(path, self.home)

    def stands_for(self, x: Link) -> str:
        return "%s = %s outside:%s" % (self._short(x.path), x.mode, self._short(x.target))

    def _refused(self, x: Link, why: str) -> str:
        return "connect: %s is reached through a symbolic link (%s) to %s, which stands for '%s'; as written that is refused, so the link is: refusing 'outside:%s'%s" % (
            self._short(x.path), ", ".join(map(str, x.way)), self._short(x.target), self.stands_for(x), self._short(x.target), why)

    def unmet(self, x: Link) -> str:
        return "connect: %s is reached through a symbolic link (%s) to %s, which is outside the role's view: it stands for '%s', new or changed since you approved this project's links." % (
            self._short(x.path), ", ".join(map(str, x.way)), self._short(x.target), self.stands_for(x))

    def show(self, xs: Iterable[Link]) -> None:
        core.say("\nimplied by symbolic links (each a declaration you did not write; the mode is what the path had without the link at the launch that found it):\n" + "".join(
            "  %s\n%s" % (self.stands_for(x), "".join("      %s -> %s\n" % (self._short(s.link), s.text) for s in x.way)) for x in xs))

    def written(self, x: Link) -> str:
        """The line of [connect] that is X; "" where a name in it has the file's reader take it for another, or shows as another."""
        line = self.stands_for(x)
        if visible(line) != line:
            return ""
        try:
            read = [declared(e.value, o) for e in policy.read("[connect]\n%s\n" % line).everyone().many("connect") for o in self.of[:1]]
        except (Refused, Bad):
            return ""
        return line if [d._replace(written="", directory=False) for d in read] == [Declared(x.path, x.mode, Outside(x.target))] else ""

    # --- the questions ---

    def ask(self, xs: Iterable[Link], approved: str = "") -> list[Link]:
        """Each of XS is asked about; those that are declined. A yes is recorded, and covers the children that come after. APPROVED: what is said of the file beside a record that cannot be written, which raises NotRecorded."""
        no = []
        for x in xs:
            if by := x.covered(self.record.lines()):
                core.msg("%s: within %s, approved; not asked." % (self.stands_for(x), self._short(by)))
                continue
            self.show([x])
            if line := self.written(x):
                core.say("to be asked no more, declare it yourself in .agent-sandbox under [connect]: %s\n" % line)
            if not confirmed("approve this link for %s?" % self.project):
                no.append(x)
                continue
            try:
                self.record.add(x)
            except NotRecorded as e:
                core.msg("the link's record could not be written to %s; %sthe link stays unapproved (asked again at the next review)." % (e.path, approved))
                raise
            core.msg("approved.")
        return no


def at_a_terminal() -> bool:
    """Is there a person to ask: one who sees the question, and can answer it?"""
    return os.isatty(0) and os.isatty(2)
