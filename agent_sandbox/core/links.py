"""A symbolic link that leads out of what a sandbox is given, and which of them the user approved (#401, #409; #504, Stage 5a).

A link P that leads to T stands for the declaration `P = MODE outside:T`, MODE being what P would have without it, and is approved by itself. AN APPROVAL IS OF A LINK AS IT IS READ NOW: it is read from the host each
time, whole, and is approved where the record has just that: the same path, the same links on its way, each with the same text, the same target of the same kind, and the same mode. Nothing is ever read back from the
record into a link, so an approval outlives no change of one.

AN APPROVED PARENT COVERS ITS CHILD: a link whose way begins with the parent's whole way, at a path in the parent's and to a target in the parent's, in a mode that the parent's grants, asks nothing more.

THE RECORD, in the user's own configuration, beside the file's approval (core/approval.py): a line for each link, its five fields between tabs. bash has these rules too, for a launch's binds, until they are the package's (Stage 5a): tests/python/test_links.py holds it to them."""

from __future__ import annotations

import contextlib
import fcntl
import os
from collections.abc import Callable, Iterable
from typing import NamedTuple

from . import ENC, ERRS, files, lines, read_text, sha256_text
from .values import under

DIR, FILE = "dir", "file"
_MOST = 40  # links on a way: the kernel follows no more


class Step(NamedTuple):
    """A LINK on the way, and its TEXT."""

    link: str
    text: str

    def __str__(self) -> str:
        return "%s -> %s" % self


def text_of(path: str) -> str | None:
    """The text of the link at PATH; None: it is none."""
    try:
        return os.readlink(path)
    except OSError:
        return None


def followed(path: str, read: Callable[[str], str | None] = text_of) -> tuple[tuple[Step, ...], str] | None:
    """Every link that is met on PATH's way, and the place it leads to, there or not; None where it leads to none, by a loop. READ gives the text of the link at a path, None for no link."""
    met: list[Step] = []
    at, left = "", path.split("/")[::-1]
    while left:
        part = left.pop()
        if part in ("", "."):
            continue
        if part == "..":
            at = at.rpartition("/")[0]
            continue
        text = read(at + "/" + part)
        if text is None:
            at += "/" + part
            continue
        met.append(Step(at + "/" + part, text))
        if len(met) > _MOST:
            return None
        if text.startswith("/"):
            at = ""
        left += text.split("/")[::-1]
    return tuple(met), at or "/"


def kind(path: str) -> str:
    """What is at PATH; "" for nothing."""
    return DIR if os.path.isdir(path) else FILE if os.path.exists(path) else ""


class Link(NamedTuple):
    """At PATH, over the links of its WAY, to the TARGET, which is of a KIND, in a MODE."""

    path: str
    way: tuple[Step, ...]
    target: str
    kind: str
    mode: str

    @property
    def line(self) -> str:
        return "\t".join((self.path, _said(self.way), self.target, self.kind, self.mode))

    @property
    def recordable(self) -> bool:
        """Does its line read back as this link? A name may have in it what ends a field, or a step."""
        return self.line.count("\t") == 4 and "\n" not in self.line and _read_back(_said(self.way)) == self.way

    def on(self, approved: Iterable[str]) -> bool:
        """Has one of those APPROVED, the record's lines, this way and this target, whatever it was approved for?"""
        return self.recordable and any(p.split("\t")[1:3] == [_said(self.way), self.target] for p in approved)

    def is_met(self, line: str) -> bool:
        """Is LINE this link, as the pass over a launch's binds met it? That pass goes on from where a parent leads, so its way is this one's, whole or from a later link on."""
        return any(self._replace(way=self.way[n:]).line == line for n in range(len(self.way)))

    def covered(self, approved: Iterable[str]) -> str:
        """The path of the link that covers this one, of those APPROVED, the record's lines; "" for none."""
        return next((p.split("\t")[0] for p in approved if self.within(p)), "")

    def within(self, parent: str) -> bool:
        """Does the link of the record's line PARENT cover this one?"""
        p = parent.split("\t")
        if len(p) != 5:
            return False
        path, way, target, kind_, mode = p
        whole = _read_back(way)
        return (kind_ == DIR and self.path != path and under(self.path, path) and self.target != target and under(self.target, target)
                and (mode == "read-write" or mode == "read-only" and self.mode != "read-write")
                and self.way[:len(whole)] == whole)


def _said(way: tuple[Step, ...]) -> str:
    return " ; ".join(map(str, way))


def _read_back(said: str) -> tuple[Step, ...]:
    return tuple(Step(*s.partition(" -> ")[::2]) for s in said.split(" ; "))


class NotRecorded(Exception):
    """A link is not recorded, as PATH cannot be written."""

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self.path = path


class Record:
    """The links of PROJECT that are approved."""

    def __init__(self, project: str, home: str) -> None:
        self.path = os.path.join(home, ".config/agent-sandbox/trust", sha256_text(project) + ".links")

    def view(self, profile: str, role: str) -> str:
        """The view that the last launch of ROLE under PROFILE left, beside it: what showed at each of its paths (trust/links.py)."""
        return "%s.view.%s" % (self.path, sha256_text("%s/%s" % (profile, role)))

    def lines(self) -> list[str]:
        with contextlib.suppress(OSError):
            return self._read()
        return []

    def _read(self) -> list[str]:
        return lines(read_text(self.path)) if os.path.isfile(self.path) else []

    def add(self, x: Link) -> None:
        """X is approved. Several may add at once: none loses another's."""
        at = os.path.dirname(self.path)
        try:
            os.makedirs(at, exist_ok=True)
            at = self.path + ".lock"
            with open(at, "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                at = self.path
                files.put(at, "".join(y + "\n" for y in sorted({*self._read(), x.line}, key=lambda y: y.encode(ENC, ERRS))))
        except OSError as e:
            raise NotRecorded(at) from e
