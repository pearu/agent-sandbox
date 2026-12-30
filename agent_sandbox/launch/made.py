"""WHAT A LAUNCH DOES ON THE HOST, once all of it is decided, judged and approved, and before bwrap is started (#504, Stage 5a): the one place that makes anything for its mounts.

IN ORDER. Each source that is to be read is opened; then links are taken away for what is mounted in their place; then what is to be there is made; then the sources are read into their stores; then the directories of the pins, which
what was copied may have; then what the role has is on record. So what refuses for a path's sake does so while the host is as it was.

EACH THING IS MADE IN A DIRECTORY THAT WAS OPENED part by part, through no link but the user's own (core/opened.py): whoever turns a part of its way meanwhile has the launch refused, and nothing is made elsewhere. No mode and no
owner of a place is known here: what to make, of which kind, and what to read is handed in (launch/plan.py)."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import NamedTuple

from ..core import ENC, ERRS, Refused, files, msg, tilde
from ..core.links import DIR, FILE
from ..core.opened import IsLink, opened
from ..core.ways import Ways
from . import reads
from .pins import Make as PinMake
from .plan import Does, Make, Reading


class Of(NamedTuple):
    """What a launch reads and writes by: the HOME; the TOPS, the directories to which a link is the user's own; is it NATIVE; its SESSION's directory; the sync's COMPONENT; the command that RESETs a key; and what makes a FILTER's view
    of a source: the function's name, the source by a name to read, and where the view goes; is it made?"""

    home: str
    tops: tuple[str, ...]
    native: bool
    session: str
    component: str
    reset: Callable[[str], str]
    filter: Callable[[str, str, str], bool]


@contextlib.contextmanager
def _said(path: str, home: str) -> Iterator[None]:
    """What goes wrong on the way of PATH, said."""
    try:
        yield
    except IsLink as e:
        raise Refused(1, "connect: %s became a symbolic link while this launch looked at it. Refusing to launch" % tilde(e.at, home)) from None
    except OSError as e:
        raise Refused(1, "connect: %s could not be made: %s. Refusing to launch" % (tilde(path, home), e.strerror)) from e


class Maker:
    def __init__(self, of: Of) -> None:
        self.of = of

    @contextlib.contextmanager
    def below(self, path: str) -> Iterator[int]:
        """The directory of PATH, open. Refused: it is gone."""
        above = os.path.dirname(path)
        with _said(path, self.of.home):
            fd = opened(above, self.of.tops)
            if fd is None:
                raise Refused(1, "connect: %s is gone since this launch looked at it. Refusing to launch" % tilde(above, self.of.home))
            try:
                yield fd
            finally:
                os.close(fd)

    def directory(self, path: str) -> int:
        """The directory PATH, open: made where it is missing, with each above it."""
        fd = opened(path, self.of.tops)
        if fd is None:
            up = self.directory(os.path.dirname(path))
            try:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(os.path.basename(path), dir_fd=up)
                fd = os.open(os.path.basename(path), os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=up)
            finally:
                os.close(up)
        return fd

    def make(self, m: Make, mode: int = 0o777) -> bool:
        """M is there; is it this launch's? Another may have made it by now."""
        with _said(m.path, self.of.home):
            up, name = self.directory(os.path.dirname(m.path)), os.path.basename(m.path)
            try:
                with contextlib.suppress(FileExistsError):
                    if m.kind == DIR:
                        os.mkdir(name, mode, dir_fd=up)
                    else:
                        with open(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666, dir_fd=up), "wb") as fh:
                            fh.write(m.text.encode(ENC, ERRS) or _content(m.starts))
                    return True
            finally:
                os.close(up)
        return False

    @contextlib.contextmanager
    def places(self, makes: Iterable[Make]) -> Iterator[None]:
        """MAKES are there, for what is mounted at them, in directories of the user's. Where one cannot be, or the launch ends before the engine knows of them, each file that was made goes again: a later launch would take it for the user's."""
        mine: list[str] = []
        try:
            for m in makes:
                if self.make(m) and m.kind == FILE:
                    mine.append(m.path)
            yield
        except BaseException:
            for path in mine:
                with contextlib.suppress(OSError, Refused), self.below(path) as at:
                    os.unlink(os.path.basename(path), dir_fd=at)
            raise

    def cover(self, links: Mapping[str, str], ways: Ways) -> None:
        """Each of LINKS is taken away for an empty one of its kind, if it is the link that WAYS read."""
        for link, kind in links.items():
            with self.below(link) as at:
                name = os.path.basename(link)
                if _text(name, at) != ways.text(link):
                    raise Refused(1, "connect: %s is not the symbolic link that this launch looked at. Refusing to launch" % tilde(link, self.of.home))
                os.unlink(name, dir_fd=at)
                reads.empty(kind, name, at)

    def again(self, stale: Iterable[str], links: Mapping[str, str]) -> None:
        """In an account's directory: what an earlier launch left at each of STALE, a link or an empty directory, goes, and each of LINKS is made, by its text. Another launch on the account may do the same at the same moment."""
        for path in stale:
            with self.below(path) as at, contextlib.suppress(FileNotFoundError):
                try:
                    os.unlink(os.path.basename(path), dir_fd=at)
                except IsADirectoryError:
                    os.rmdir(os.path.basename(path), dir_fd=at)
        for path, text in links.items():
            with self.below(path) as at:
                name = os.path.basename(path)
                try:
                    os.symlink(text, name, dir_fd=at)
                except FileExistsError:
                    if _text(name, at) != text:
                        raise

    def pins(self, lacking: Iterable[PinMake]) -> None:
        for d, mode in lacking:
            with self.below(d) as at, contextlib.suppress(FileExistsError):
                os.mkdir(os.path.basename(d), mode, dir_fd=at)


def _text(name: str, at: int) -> str | None:
    try:
        return os.readlink(name, dir_fd=at)
    except OSError:
        return None


def _content(path: str) -> bytes:
    """That of the profile's file at PATH, "" for none; one that cannot be read has none."""
    with contextlib.suppress(OSError):
        if path:
            with open(path, "rb") as fh:
                return fh.read()
    return b""


class Runs(NamedTuple):
    """A reading, and WHERE its source led."""

    q: Reading
    where: str


def opens(r: reads.Reads, runs: Sequence[Runs]) -> None:
    """Every source of RUNS that is there to be read is open. Refused: one cannot be; or it is a directory, where a file is wanted."""
    for q, where in runs:
        if q.how is not Does.MADE and not (q.how is Does.ONCE and r.there(q.read.store)):
            r.opens(where, "" if q.how is Does.LOOKED else FILE if q.asked.filter else q.kind)


def read(r: reads.Reads, runs: Sequence[Runs], maker: Maker) -> None:
    """Each of RUNS, in their order, but what is made for the user last, once nothing is left to be read that could refuse; and what it says is said."""
    of = maker.of
    for q, where in sorted(runs, key=lambda x: x.q.how is Does.MADE):
        a, store = q.asked, q.read.store
        said = reads.Notices(a.whose or a.key, of.reset(a.whose or a.key), a.vendor)
        if q.how is Does.MADE:
            maker.make(Make(where, DIR), 0o700 if q.alone else 0o777)
        elif q.how is Does.LOOKED:
            for text in r.shadowed(where, of.component, q.upper, q.beside, said):
                msg(text)
        elif q.how is Does.ONCE and r.there(store):
            pass  # it was seeded
        else:
            seen = _view(r, q, where, of) if a.filter else where
            with _said(store, of.home):
                os.close(maker.directory(os.path.dirname(store)))
            if q.how is Does.SYNCED:
                for text in r.synced(seen, of.component, q.kind, store, q.beside, said):
                    msg(text)
                maker.make(Make(store, q.kind))  # with nothing at the source it is a place for the mount
            else:
                r.seed(seen, store, q.kind)
                if a.starts and q.kind == FILE and not os.path.getsize(store) and not os.path.exists(seen):
                    with open(store, "wb") as fh:
                        fh.write(_content(a.starts))


def _view(r: reads.Reads, q: Reading, where: str, of: Of) -> str:
    """The profile's view of the source, in the launch's own directory. Refused: the filter made none; and it has said why."""
    to = "%s/connect/%s/view-%s" % (os.path.realpath(of.session), q.asked.whose, os.path.basename(q.read.store))
    copy = "%s.of/%s" % (to, os.path.basename(where))
    os.makedirs(os.path.dirname(to), exist_ok=True)
    r.taken(where, copy)
    if not of.filter(q.asked.filter, copy, to):
        raise Refused(1)
    return to


def recorded(directory: str, rows: Iterable[tuple[str, str, str, str]]) -> None:
    """What the role has at each channel's path is on record in its DIRECTORY, by one rename. That it cannot be is said, and refuses nothing."""
    path = directory + "/record.tsv"
    try:
        files.put(path, "".join("\t".join(r) + "\n" for r in rows))
    except OSError:
        msg("connect: could not write this role's record (%s); another role's 'sandbox:' source will read its native paths instead" % path)
