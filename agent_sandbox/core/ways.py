"""Where paths of the host lead, each part of each read once (#504, Stage 5a).

A launch judges a path, binds it, reads from it and puts it on record. Where it asks the host again for one of these, a link that was changed in between makes them of two paths. So all of it goes by one table."""

from __future__ import annotations

from collections.abc import Mapping
from typing import NamedTuple

from .links import Step, followed, kind, text_of
from .values import under


class Way(NamedTuple):
    """The LINKS on a path's way, the TARGET, by its real path, "" for a loop, and what is there, a KIND, "" for nothing."""

    links: tuple[Step, ...]
    target: str
    kind: str


class Ways:
    """Of every path that is asked for. COVERED: the links that asb takes away for an empty file or directory, each by its kind, before anything is bound."""

    def __init__(self, covered: Mapping[str, str] | None = None, texts: Mapping[str, str | None] | None = None) -> None:
        self.covered = dict(covered or {})
        self._texts = {**(texts or {}), **dict.fromkeys(self.covered)}
        self._ways: dict[str, Way] = {}

    def __call__(self, path: str) -> Way:
        if path not in self._ways:
            to = followed(path, self.text)
            self._ways[path] = Way(to[0], to[1], self._kind(to[1])) if to else Way((), "", "")
        return self._ways[path]

    def text(self, path: str) -> str | None:
        """Of the link at PATH; None: it is none."""
        if path not in self._texts:
            self._texts[path] = text_of(path)
        return self._texts[path]

    def _kind(self, path: str) -> str:
        if path in self.covered:
            return self.covered[path]
        return "" if any(under(path, x) for x in self.covered) else kind(path)

    def cover(self, links: Mapping[str, str]) -> Ways:
        """The same reading, once each of LINKS is an empty one of its kind."""
        return Ways({**self.covered, **links}, self._texts)
