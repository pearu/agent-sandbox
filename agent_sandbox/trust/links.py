"""The links of a project that lead out of what its launches were given (#401, #409; #504, Stage 5a). What one stands for, and when it is approved: core/links.py.

WHERE THEY ARE LOOKED FOR. Each launch leaves the VIEW that it had, one for each profile and role: what shows at each path, and what each path of [connect] was declared as. A link waits that is on the way of a
declared path's source, or that lies in a directory which a launch bound plainly from the host; that leads to something; that the view does not show at its own place; and that is neither approved nor covered. One to what
no declaration may name is never asked about: it is said so. So is one whose name the record cannot hold.

It asks nothing yet: the review does, until its links are asked about here (Stage 5a)."""

from __future__ import annotations

import contextlib
import dataclasses
import os
from collections.abc import Collection, Iterable, Iterator
from typing import NamedTuple

from ..core import ENC, ERRS, read_lines, sha256_text, tilde
from ..core.connect import Of
from ..core.links import Link, Record, followed, kind
from ..core.protected import Guard
from ..core.values import under

PLAIN = ("read-only", "read-write")
_SHOWN = ("ro", "rw", "rwfile")
_DECLARED = "connect"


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

    @classmethod
    def read(cls, path: str, state: str) -> View:
        """The one at PATH; one that is not there, or cannot be read, shows and declares nothing."""
        ms: list[Mount] = []
        with contextlib.suppress(OSError):
            ms = [Mount(*x) for x in (y.split("\t") for y in read_lines(path)) if len(x) == 4]
        return cls(tuple(m for m in ms if m.kind != _DECLARED), tuple(m for m in ms if m.kind == _DECLARED), state)

    def at(self, path: str) -> Mount | None:
        """What shows at PATH: the last mount that is there or above it."""
        return next((m for m in reversed(self.mounts) if under(path, m.at)), None)

    def shows(self, path: str) -> bool:
        """Does the role see the host's PATH at PATH, in whatever mode? What leads there gives it nothing."""
        m = self.at(path)
        return m is not None and m.kind in _SHOWN and m.source != "" and not under(m.source, self.state) and m.source.rstrip("/") + path[len(m.at.rstrip("/")):] == path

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
    def record(self) -> Record:
        return Record(self.project, self.home)

    def view(self, profile: str, role: str) -> str:
        return self.record.path + ".view." + sha256_text("%s/%s" % (profile, role))

    def waiting(self) -> Waiting:
        directory, name = os.path.split(self.record.path + ".view.")
        try:
            views = sorted(x for x in os.listdir(directory) if x.startswith(name) and not x.endswith(".tmp"))
        except OSError:  # there is none, or nothing to be read
            views = []
        return self._waiting(View.read(os.path.join(directory, x), self.state) for x in views)

    def needed(self, profile: str, role: str) -> Waiting:
        """Those of the paths that the last launch of ROLE under PROFILE declared."""
        v = View.read(self.view(profile, role), self.state)
        return self._waiting([dataclasses.replace(v, mounts=tuple(m._replace(mode="-") for m in v.mounts))])

    def _waiting(self, views: Iterable[View]) -> Waiting:
        approved, links, said = self.record.lines(), set(), set()
        for v in views:
            for x in self.leading_out(v, approved):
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
        """Every link of V that gives what V does not show. V has what the links themselves brought, each target at its own place; a declared path's is judged by what is there without them, unless it is declared too."""
        met = [x for m in v.declared if m.mode not in ("own", "hide", "", "-") and (x := self.declared(m))]
        brought = ({x.target for x in met} | {y.split("\t")[2] for y in approved if y.count("\t") == 4}) - {m.at for m in v.declared}
        without = dataclasses.replace(v, mounts=tuple(m for m in v.mounts if m.at not in brought))
        yield from (x for x in met if not without.shows(x.target))
        for path, mode in v.inside():
            if (to := followed(path)) and (what := kind(to[1])) and not v.shows(to[1]):
                yield Link(path, to[0], to[1], what, mode)

    def declared(self, m: Mount) -> Link | None:
        """The one on the way of M's source. A link that is the home, or the project, or above one of them, places what is there, and stands for nothing."""
        to = followed(m.source)
        way = tuple(s for s in to[0] if not under(self.home, s.link) and not under(self.project, s.link)) if to else ()
        if not to or not way:
            return None
        target = to[1]
        for top in (self.home, self.project):
            real = os.path.realpath(top)
            if real != top and under(target, real):
                target = top + target[len(real):]
                break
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
