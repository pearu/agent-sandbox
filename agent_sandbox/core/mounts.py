"""What a sandbox has at each path: its mounts, each a value, and the one answer to what shows (#504, Stage 5a).

WHAT SHOWS AT A PATH, IN THE END, is the last of the mounts that are at it or above it. The links that lead out are judged by that, for the review and for a launch's gate.

THE VIEW ON RECORD. Each launch leaves what its role was given, for the review that comes after it: a line for each mount, and one for each PLACE, a path that was declared, of four fields between tabs. The engine
writes it (_as_links_view_write), until the binds are the package's (Stage 5a)."""

from __future__ import annotations

import contextlib
import dataclasses
import enum
import os
from typing import NamedTuple

from . import read_lines
from .values import under

_PLACE = "connect"  # the second field of a place's line


class How(enum.Enum):
    """How a mount shows what it shows, by its word on record: the host's own, read-only, or read-write, a directory or a FILE; or nothing of the host's, whatever the word is."""

    READ_ONLY = "ro"
    READ_WRITE = "rw"
    FILE = "rwfile"
    NOTHING = "other"

    @classmethod
    def _missing_(cls, value: object) -> How:
        return cls.NOTHING


class Mount(NamedTuple):
    """AT a path, HOW it shows what, and the SOURCE, the host's path, "" for none. The MODE in which a directory was bound plainly, as it is on the host, whose links are looked for; "-" for any other."""

    at: str
    how: How
    source: str
    mode: str = "-"


class Place(NamedTuple):
    """A path that was declared: AT which, its SOURCE as declared, and its MODE: `hide` for a blank, `-` for another role's store."""

    at: str
    source: str
    mode: str = ""


type Moved = tuple[tuple[str, str], ...]


def moved(*tops: str) -> Moved:
    """Those of TOPS, a home and a project, that lie elsewhere, by a link at them or above: (where, as it is written)."""
    return tuple((real, top) for top in tops if (real := os.path.realpath(top)) != top)


def placed(path: str, by: Moved) -> str:
    """The host's PATH as the role has it: below a top that lies elsewhere, at that top."""
    return next((top + path[len(real):] for real, top in by if under(path, real)), path)


@dataclasses.dataclass(frozen=True, slots=True)
class Shown:
    """What a role is given: the MOUNTS, in their order, and the PLACES declared. STATE is asb's state directory, whose stores are the roles' own; MOVED, the tops that lie elsewhere."""

    mounts: tuple[Mount, ...]
    places: tuple[Place, ...]
    state: str
    moved: Moved = ()

    @classmethod
    def read(cls, path: str, state: str, moved: Moved = ()) -> Shown:
        """The view on record at PATH; one that is not there, or cannot be read, has nothing."""
        rows: list[list[str]] = []
        with contextlib.suppress(OSError):
            rows = [x for x in (y.split("\t") for y in read_lines(path)) if len(x) == 4]
        return cls(tuple(Mount(at, How(word), source, mode) for at, word, source, mode in rows if word != _PLACE), tuple(Place(at, source, mode) for at, word, source, mode in rows if word == _PLACE), state, moved)

    def at(self, path: str) -> Mount | None:
        """The mount that shows at PATH."""
        return next((m for m in reversed(self.mounts) if under(path, m.at)), None)

    def hosted(self, path: str) -> str:
        """The host's path that shows at PATH, as the role has that one; "" where nothing of the host's does."""
        m = self.at(path)
        if m is None or m.how is How.NOTHING or not m.source:
            return ""
        return placed(m.source.rstrip("/") + path[len(m.at.rstrip("/")):], self.moved)  # a mount has its source by the real path

    def sees(self, path: str) -> bool:
        """Does the role see the host's PATH at PATH, in whatever mode? What leads there gives it nothing."""
        there = self.hosted(path)
        return there == placed(path, self.moved) and not under(there, placed(self.state, self.moved))

    def its_own(self, m: Mount) -> bool:
        """Is M the host's own at its place?"""
        return m.how is not How.NOTHING and placed(m.source, self.moved) == placed(m.at, self.moved)
