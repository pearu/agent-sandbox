"""The pins of a launch: what it has given at a path, the role cannot move (#389, #401; #504, Stage 5a).

A path in a sandbox is fixed where something is mounted on it: the kernel renames and removes no mount point. But a directory above it, which the role has read-write from the host, can be renamed, and the path with it; and so
can one above the source, wherever the role has that one too: the next launch would then bind there what the role has put in its place. So each such directory is a PIN: bound onto itself, which changes nothing of what shows."""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from typing import NamedTuple

from ..core import Refused
from ..core.links import FILE
from ..core.mounts import HOSTS, How, Mount, Shown
from ..core.values import under
from ..core.ways import Ways
from .links import Told, above, put_in, settled
from .words import Row


class Make(NamedTuple):
    """A DIRECTORY of the host's that is not there, on the way of a mount, and the MODE in which bwrap would make it."""

    directory: str
    mode: int


class Pinned(NamedTuple):
    """The ROWS with the pins among them; the directories that are PINNED; is any place of the final list FIXED for the role, though it has the directory above it; what is to be MADE; and
    the links to COVER before that, each by the kind of what takes its place. And the WAYS, once they are."""

    rows: list[Row]
    pinned: list[str]
    fixed: bool
    made: list[Make]
    cover: dict[str, str]
    ways: Ways


def pinned(rows: Sequence[Row], told: Told, ways: Ways) -> Pinned:
    """ROWS with their pins, once no place has a link on its way. Refused: one has; or, as an error of asb's, a pin would change what shows."""
    cover = settled(rows, told, ways)
    ways = ways.cover(cover)
    v = told.shown(rows)
    pins: dict[str, Row] = {}
    made: dict[str, Make] = {}
    fixed = False
    for r in rows:
        m = r.mount
        if m is None or r.at == "/" or v.at(r.at) is not m:
            continue
        over = v.at(os.path.dirname(r.at))
        fixed = fixed or over is not None and over.how is How.READ_WRITE
        for at, itself in _fixed(r, told, v, ways):
            for p, source, there in _above(at, itself, v, ways):
                on = v.at(p)
                assert on is not None  # a pin is in a mount
                pins.setdefault(p, _pin(p, source, there, next(x for x in rows if x.mount is on)))
                if not there:
                    for d in [*_lacks(p, on, ways), source]:
                        made.setdefault(d, Make(d, 0o755 if m.how is How.NOTHING and not m.source else 0o700))
    new = put_in(rows, sorted(pins.values(), key=lambda x: (x.at.count("/"), x.at)))
    after = told.shown(new)
    if any(after.at(m.at) is not m for m in v.mounts if v.at(m.at) is m):
        raise Refused(1, "pins: a pinned directory would hide a mount: this is a bug in agent-sandbox, and the launch is refused")
    return Pinned(new, [r.at for r in new if r.mount and pins.get(r.at) is r], fixed, list(made.values()), cover, ways)


def _fixed(r: Row, told: Told, v: Shown, ways: Ways) -> Iterator[tuple[str, bool]]:
    """Each path at which the role could move what R's mount gives, or have another in its place; and is it to be fixed ITSELF, or only what is above it? Its own place; and each at which the role has, read-write from the host, a
    link on the way of its source or of the host's path at its place, or what they lead to."""
    yield r.at, False
    for path, itself in (told.source(r), True), (told.spot(v, r.at), False):
        way = ways(path) if path else None
        if way is None or itself and not way.kind:
            continue
        yield from ((p, False) for s in way.links for p in v.writable(s.link) if p != r.at)
        yield from ((p, itself) for p in v.writable(way.target) if p != r.at)


def _above(at: str, itself: bool, v: Shown, ways: Ways) -> Iterator[tuple[str, str, str]]:
    """Each directory above AT, and AT where that is to be fixed ITSELF, that the role can move: no mount's place, and read-write from the host, or in a layer the layer's alone; its source, and what is there. None below a link."""
    for p in (*above(at), at) if itself else above(at):
        m = v.at(p)
        if m is None or m.at == p:
            continue
        below = p[len(m.at.rstrip("/")):]
        if m.how is How.READ_WRITE:
            source = m.source.rstrip("/") + below
        elif m.how is How.LAYER and ways.text(m.source + below) is None and not ways(m.source + below).kind:
            source = m.upper + below
        else:
            continue
        if ways.text(source) is not None:
            return
        yield p, source, ways(source).kind


def _lacks(p: str, on: Mount, ways: Ways) -> Iterator[str]:
    """In the role's own directory of the layer ON, each directory above P that it has not, as what the layer lies over has that one: P is made below them. None for another mount, where each is a pin of its own."""
    for d in above(p) if on.how is How.LAYER else ():
        if under(d, on.at) and d != on.at and not ways(up := on.upper + d[len(on.at):]).kind:
            yield up


def _pin(p: str, source: str, there: str, on: Row) -> Row:
    device = on.words[0].startswith("--dev-bind")
    return Row(("--dev-bind" if device else "--bind", source, p), p, Mount(p, How.FILE if there == FILE else How.READ_WRITE, source, directory=there != FILE))


def names_of_one(v: Shown) -> Iterator[str]:
    """A warning for each file that shows read-only and has another name, a hard link, that shows read-write: to write the one changes the other, and no mount can help it."""
    files = {m: at for m in v.mounts if m.how in HOSTS and not m.directory and v.at(m.at) is m and (at := _inode(m.source))}
    for m in files:
        for other in files:
            if m.how is How.READ_ONLY and other.how is How.FILE and other.source != m.source and files[m] == files[other]:
                yield "connect: warning: %s (read-only at %s) is another name (a hard link) of %s, which this launch shows read-write at %s: writing one changes the other" % (m.source, m.at, other.source, other.at)


def _inode(path: str) -> tuple[int, int] | None:
    try:
        s = os.stat(path)
    except OSError:
        return None
    return s.st_dev, s.st_ino
