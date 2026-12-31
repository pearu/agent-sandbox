"""THE LIST OF A LAUNCH, what bwrap makes in its order, and the words that say it to bwrap (#504, Stage 5a)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from ..core.links import DIR
from ..core.mounts import How, Mount
from ..core.text import realpath_s
from ..core.ways import Ways


class Row(NamedTuple):
    """AT a path: a MOUNT, and its SOURCE as it is opened, which the mount itself has by where it leads; or, with no mount, a link that is made inside, by its TEXT. DECLARED: the path whose mount this is, where a link moved it. And the
    place as it was WRITTEN, by which the role may have it in a variable, and bwrap has it."""

    at: str
    mount: Mount | None = None
    source: str = ""
    text: str = ""
    declared: str = ""
    written: str = ""

    @property
    def line(self) -> str:
        """The path for which it was mounted, wherever it is now."""
        return self.declared or self.at

    @property
    def words(self) -> tuple[str, ...]:
        m, at = self.mount, self.written or self.at
        if m is None:
            return "--symlink", self.text, at
        if m.how is How.LAYER:
            return "--overlay-src", self.source, "--overlay", m.upper, m.work, at
        if m.how is How.NOTHING:
            return m.by or "--tmpfs", at
        return m.by or ("--ro-bind" if m.how is How.READ_ONLY else "--bind"), self.source, at

    def put(self, at: str = "", source: str = "") -> Row:
        """The same AT another path, or from another SOURCE."""
        m = self.mount
        return self._replace(at=at or self.at, mount=m and m._replace(at=at or m.at, source=source or m.source), source=source or self.source, declared=self.line, written="" if at else self.written)


def row(m: Mount, ways: Ways) -> Row:
    """That of M, a mount as it was decided, with what its source is and where it leads by WAYS."""
    at = realpath_s("/", m.at)
    if m.how is How.NOTHING:
        return Row(at, m._replace(at=at), written=m.at)
    way = ways(m.source)
    if m.how is How.LAYER:
        return Row(at, m._replace(at=at, source=way.target, upper=realpath_s("/", m.upper)), m.source, written=m.at)
    directory = way.kind == DIR
    return Row(at, m._replace(at=at, how=How.READ_ONLY if m.how is How.READ_ONLY else How.READ_WRITE if directory else How.FILE, source=way.target, directory=directory), m.source, written=m.at)


def said(rows: Iterable[Row]) -> list[str]:
    return [w for r in rows for w in r.words]
