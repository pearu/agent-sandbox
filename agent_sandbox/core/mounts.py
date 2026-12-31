"""What a sandbox has at each path: its mounts, each a value, and the one answer to what shows (#504, Stage 5a).

WHAT SHOWS AT A PATH, IN THE END, is the last of the mounts that are at it or above it. The links that lead out are judged by that, for the review and for a launch's gate.

THE VIEW ON RECORD. Each launch leaves what its role was given, for the review that comes after it: a line for each mount, and one for each PLACE, a path that was declared, of four fields between tabs. What a link brought
says so. And there is one of three fields, which a reader from before passes over, for each link on the way of a declared path: where it leads, and does it give the role something, by the launch's own list. So the review asks
about the very ones for which a launch is refused."""

from __future__ import annotations

import contextlib
import dataclasses
import enum
import os
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from . import read_lines
from .values import under

_PLACE, _LINK = "connect", "link"  # the second field of a place's line, and of a mount's that a link brought
_GIVES = {"gives": True, "leads": False}  # of a link's


class How(enum.Enum):
    """How a mount shows what it shows, by its word on record: the host's own, read-only, or read-write, a directory or a FILE; or nothing of the host's, whatever the word is. A LAYER of the role's over a directory of the
    host's is known to the launch alone, and stands on record as one that shows nothing."""

    READ_ONLY = "ro"
    READ_WRITE = "rw"
    FILE = "rwfile"
    NOTHING = "other"
    LAYER = "layer"

    @classmethod
    def _missing_(cls, value: object) -> How:
        return cls.NOTHING


HOSTS = (How.READ_ONLY, How.READ_WRITE, How.FILE)  # the host's own


class Mount(NamedTuple):
    """AT a path, HOW it shows what, and the SOURCE, the host's path, "" for none. The MODE in which a directory was bound plainly, as it is on the host, whose links are looked for; "-" for any other.
    Known to a launch: is it a DIRECTORY; the option of bwrap's BY which it is made, where HOW does not say that, as the kernel's own /proc, or a device; of a LAYER, whose SOURCE is what it lies over, the role's own directory, its UPPER, and the one that the kernel WORKs in; and was it BROUGHT by a link, to a place where the role has not that without it?"""

    at: str
    how: How
    source: str
    mode: str = "-"
    directory: bool = True
    upper: str = ""
    brought: bool = False
    work: str = ""
    by: str = ""


class Place(NamedTuple):
    """A path that was declared: AT which, its SOURCE as declared, and its MODE: `hide` for a blank, `-` for another role's store. And the CHANNEL whose path it is, "" for one of the user's own lines. Or one of CONDA's, its
    environment or its package cache, which no line declares, and which is judged as if one did."""

    at: str
    source: str
    mode: str = ""
    channel: str = ""
    conda: bool = False


type Moved = tuple[tuple[str, str], ...]


def moved(*tops: str) -> Moved:
    """Those of TOPS, a home and a project, that lie elsewhere, by a link at them or above: (where, as it is written)."""
    return tuple((real, top) for top in tops if (real := os.path.realpath(top)) != top)


def placed(path: str, by: Moved) -> str:
    """The host's PATH as the role has it: below a top that lies elsewhere, at that top."""
    return next((top + path[len(real):] for real, top in by if under(path, real)), path)


@dataclasses.dataclass(frozen=True, slots=True)
class Shown:
    """What a role is given: the MOUNTS, in their order, and the PLACES declared. STATE is asb's state directory, whose stores are the roles' own; MOVED, the tops that lie elsewhere. And of a view on record, of each path with a link
    on its way and what that led to, FOUND: does it give the role something?"""

    mounts: tuple[Mount, ...]
    places: tuple[Place, ...]
    state: str
    moved: Moved = ()
    found: Mapping[tuple[str, str], bool] = dataclasses.field(default_factory=dict)

    @classmethod
    def read(cls, path: str, state: str, moved: Moved = ()) -> Shown:
        """The view on record at PATH; one that is not there, or cannot be read, has nothing."""
        rows: list[list[str]] = []
        links: list[list[str]] = []
        with contextlib.suppress(OSError):
            read = [y.split("\t") for y in read_lines(path)]
            rows, links = [x for x in read if len(x) == 4], [x for x in read if len(x) == 3]
        # what a link brought shows its source, in whatever way
        return cls(tuple(Mount(at, How.READ_ONLY if word == _LINK and source else How(word), source, mode, brought=word == _LINK) for at, word, source, mode in rows if word != _PLACE),
                   tuple(Place(at, source, mode) for at, word, source, mode in rows if word == _PLACE), state, moved, {(at, to): _GIVES[word] for at, word, to in links if word in _GIVES})

    def lines(self, sources: Mapping[str, str]) -> str:
        """As it stands on record, but for what a line cannot hold. SOURCES: what is written for a mount's source in its stead."""
        rows: list[tuple[str, ...]] = [(m.at, _LINK if m.brought else How.NOTHING.value if m.how is How.LAYER else m.how.value, sources.get(m.source, m.source), m.mode) for m in self.mounts]
        rows += [(p.at, _PLACE, p.source or p.at, p.mode) for p in self.places]
        rows += [(at, next(w for w, x in _GIVES.items() if x == gives), to) for (at, to), gives in sorted(self.found.items())]
        return "".join("\t".join(r) + "\n" for r in rows if not any("\t" in x or "\n" in x for x in r))

    def bare(self) -> Shown:
        """The same without what links brought."""
        return dataclasses.replace(self, mounts=tuple(m for m in self.mounts if not m.brought))

    def at(self, path: str) -> Mount | None:
        """The mount that shows at PATH."""
        return next((m for m in reversed(self.mounts) if under(path, m.at)), None)

    def hosted(self, path: str) -> str:
        """The host's path that shows at PATH, as the role has that one, or that a layer there lies over; "" where nothing of the host's does."""
        m = self.at(path)
        if m is None or m.how is How.NOTHING or not m.source:
            return ""
        return placed((m.source.rstrip("/") + "/" + path[len(m.at.rstrip("/")) + 1:]).rstrip("/") or "/", self.moved)  # a mount has its source by the real path

    def sees(self, path: str) -> bool:
        """Does the role see the host's PATH at PATH, in whatever mode? What leads there gives it nothing."""
        m, there = self.at(path), self.hosted(path)
        return m is not None and m.how in HOSTS and there == placed(path, self.moved) and not under(there, placed(self.state, self.moved))

    def gives(self, path: str, writes: bool) -> bool:
        """Does it so in a mode that is enough, where what is wanted WRITES to the host, or only reads it?"""
        m = self.at(path)
        return m is not None and self.sees(path) and not (writes and m.how is How.READ_ONLY)

    def stands(self, path: str) -> bool:
        """Does a mount at PATH itself show there?"""
        m = self.at(path)
        return m is not None and m.at == path

    def its_own(self, m: Mount) -> bool:
        """Is M the host's own at its place?"""
        return m.how in HOSTS and placed(m.source, self.moved) == placed(m.at, self.moved)

    def writable(self, path: str) -> Iterator[str]:
        """Each place at which the role has the host's PATH, a real one, read-write from the host."""
        for m in self.mounts:
            if m.how in (How.READ_WRITE, How.FILE) and m.source and under(path, m.source):
                at = m.at.rstrip("/") + path[len(m.source.rstrip("/")):] or "/"
                if self.at(at) is m:
                    yield at
