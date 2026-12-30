"""What a session reads from a source on the host into a role's store (#504, Stage 5a): from one opening of what was judged, and through no link.

A source was judged as a path with no link on its way, or as the place to which its approved links lead. It is opened part by part, and a part that is a link by then is a refusal: it changed while the launch looked at it. All
that is read is read below that opening. A link that is the user's home, or the project, or above one of them, places what is there, and is followed. And WHAT IS READ IS OPENED BEFORE ANYTHING IS MADE, all of it (`opens`): so a source that cannot be read refuses the launch while the host is as it was. A STORE is asb's: a directory or a file, never a link; the way to it is the user's, as no role can write there. Under `--preset
native` nothing is judged, and a source is read where it leads. What a session that joins has of its own is made in the STAGE, which the role can write in: all of it new, and below openings too.

A launch does its reads in the process that judged them (launch/made.py). A session that joins has its stores made by a question of the engine's, `main`."""

from __future__ import annotations

import contextlib
import errno
import importlib.util
import os
import shutil
import stat
from collections.abc import Iterable, Iterator, Mapping
from typing import Any, NamedTuple

from ..core import Refused, msg, tilde
from ..core.links import DIR, FILE
from ..core.opened import BELOW, IsLink, asbs, opened
from ..core.stores import LINKED

REFUSED = 3
LAYER = "layer"
STAGES = ("@join-stage", "@join")  # where the stores of the sessions that join are: made in the first, and moved to the second
_TRIES = 3  # to take a name away, where another is put there meanwhile
IN_THE_WAY = {  # what stands in a store where the sync was to write or remove, by the component's word for it
    "link": "a symlink", "special": "neither a regular file nor a directory (a FIFO, a socket or a device)", "file": "a file where your copy has a directory", "dir": "a directory where your copy has a file"}

_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
_IN = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _way(directory: str, make: bool = True) -> int | None:
    """The DIRECTORY of a store, or the stage, open as it is named: no role can write on its way, so a link there is the user's own. MADE where it is missing, or None."""
    if make:
        os.makedirs(directory, exist_ok=True)
    try:
        return os.open(directory, os.O_PATH | os.O_DIRECTORY)
    except (FileNotFoundError, NotADirectoryError):
        return None


@contextlib.contextmanager
def _held(fd: int | None) -> Iterator[int | None]:
    """FD, closed in the end."""
    try:
        yield fd
    finally:
        if fd is not None:
            os.close(fd)


class Notices(NamedTuple):
    """What is said of the files of a store that do not follow the user's, a sentence for each: warnings, at every launch until it is settled, as the role runs with its own version of something that the user has changed since.
    Of the KEY, a channel's name or a path as it was written; RESET is the command that takes the user's version. Not of the VENDOR's files, by what their names begin with: the agent itself rewrites those on both sides."""

    key: str
    reset: str
    vendor: tuple[str, ...] = ()

    def synced(self, kept: Iterable[str], in_the_way: Iterable[tuple[str, str]]) -> Iterator[str]:
        """KEPT: the role has changed the file, and so has the user. IN THE WAY: what is there, and where; the sync neither follows, opens nor replaces it, as the store is the role's to change."""
        for name in self._users(kept):
            yield "connect: %s: kept this sandbox's '%s'; your own copy of it has changed since. To take yours instead: %s" % (self.key, name, self.reset)
        for what, at in dict.fromkeys(in_the_way):  # once, however many of the user's files it is in the way of
            yield "connect: %s: '%s' in this sandbox's copy is %s; the sync left it as it is, so the sandbox's copy there does not follow yours. Remove it, or take yours: %s" % (self.key, at, IN_THE_WAY[what], self.reset)

    def shadowed(self, names: Iterable[str]) -> Iterator[str]:
        for name in self._users(names):
            yield "connect: %s: this sandbox has its own '%s' and your copy of it has changed since. The sandbox goes on using its own. To take yours: %s" % (self.key, name, self.reset)

    def _users(self, names: Iterable[str]) -> Iterator[str]:
        return (x for x in names if not x.startswith(self.vendor))


class Reads:
    """Those of a session in PROJECT, by the user's ENVIRONment; is it NATIVE?"""

    def __init__(self, project: str, native: bool, environ: Mapping[str, str]) -> None:
        self.home, self.native = environ["HOME"], native
        self.tops = (self.home, project)
        self.ahead: dict[tuple[str, str], list[int | None]] = {}

    def _no(self, why: str) -> Refused:
        return Refused(REFUSED, "connect: %s. Refusing to launch" % why)

    def opens(self, path: str, wanted: str = "") -> None:
        """PATH, for one read of it that is to come."""
        self.ahead.setdefault((path, wanted), []).append(self._opened(path, wanted))

    def close(self) -> None:
        """What was opened ahead and is read no more, as the launch is refused."""
        for fd in (fd for ahead in self.ahead.values() for fd in ahead if fd is not None):
            os.close(fd)
        self.ahead.clear()

    def source(self, path: str, wanted: str = "") -> int | None:
        """PATH's, open to be read, as it was opened ahead if it was."""
        ahead = self.ahead.get((path, wanted))
        return ahead.pop() if ahead else self._opened(path, wanted)

    def _opened(self, path: str, wanted: str) -> int | None:
        """PATH's, open to be read, or None where nothing is there. Refused: a part of it is a link; it cannot be read; it is no directory and no file; or it is a directory, and a FILE is WANTED."""
        name = tilde(path, self.home)
        try:
            place = (os.open(path, os.O_PATH) if os.path.exists(path) else None) if self.native else opened(path, (*self.tops, *([asbs(path)] if BELOW in path else [])))
        except IsLink as e:
            raise self._no("%s became a symbolic link while this launch looked at it%s" % (tilde(e.at, self.home), "" if e.at == path else ", on the way of " + name)) from None
        except OSError as e:
            raise self._no("%s could not be read: %s" % (name, e.strerror)) from e
        if place is None:
            return None
        try:
            mode = os.fstat(place).st_mode
            if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise self._no("%s is neither a file nor a directory, so it is not copied" % name)
            if stat.S_ISDIR(mode) and wanted == FILE:
                raise self._no("%s is a directory, where a file is wanted" % name)
            return os.open("/proc/self/fd/%d" % place, os.O_RDONLY)  # the same one, by no name of it
        except OSError as e:
            raise self._no("%s could not be read: %s" % (name, e.strerror)) from e
        finally:
            os.close(place)

    def there(self, store: str) -> bool:
        """Is STORE there? Refused: it is a link."""
        if self.native:
            return os.path.exists(store)
        if os.path.islink(store):
            raise Refused(REFUSED, LINKED % tilde(store, self.home))
        return os.path.lexists(store)

    def seed(self, path: str, store: str, kind: str) -> None:
        """STORE, made once: a copy of the source PATH, or an empty one of KIND where nothing is there. It has its name once it is whole."""
        if self.there(store):
            return
        fd = self.source(path, kind)
        try:
            with _held(_way(os.path.dirname(store))) as into:
                if into is None:
                    raise NotADirectoryError(20, "a directory on its way is none")
                self._made(fd, into, os.path.basename(store), kind)
        except (OSError, RecursionError) as e:
            raise self._no("%s could not be copied to %s: %s" % (tilde(path, self.home), tilde(store, self.home), getattr(e, "strerror", "") or "it is too deep")) from e

    @staticmethod
    def _made(fd: int | None, into: int, name: str, kind: str) -> None:
        new = "%s.seeding.%d" % (name, os.getpid())
        _gone(new, into)
        try:
            _new(fd, kind, new, into)
            os.rename(new, name, src_dir_fd=into, dst_dir_fd=into)
        except BaseException:
            _gone(new, into)
            raise

    def staged(self, stage: str, session: str, *words: str) -> None:
        """What the SESSION that joins has of its own, in its new directory of the STAGE: for each three of WORDS, a KIND, a name and a source, "" for none, a store, or a LAYER's two directories. Refused: a name is there."""
        at = stage + "/" + session
        try:
            with _held(_way(stage)) as top:
                if top is None:
                    raise NotADirectoryError(20, "a directory on its way is none")
                os.mkdir(session, dir_fd=top)
                here = os.open(session, _IN, dir_fd=top)
            with _held(here):
                for kind, name, path in zip(*[iter(words)] * 3, strict=True):
                    at = "%s/%s/%s" % (stage, session, name)
                    if kind == LAYER:
                        os.mkdir(name, dir_fd=here)
                        with _held(os.open(name, _IN, dir_fd=here)) as layer:
                            for part in ("upper", "work"):
                                os.mkdir(part, dir_fd=layer)
                    else:
                        _new(self.source(path, kind) if path else None, kind, name, here)
        except FileExistsError:
            raise self._no("%s is there already, which asb did not make: it is a session's own, and is made new. Launch again" % tilde(at, self.home)) from None
        except (OSError, RecursionError) as e:
            raise self._no("%s could not be made: %s" % (tilde(at, self.home), getattr(e, "strerror", "") or "it is too deep")) from e

    def cleared(self, store: str, session: str) -> None:
        """What the SESSION that joined had of its own in the role's STORE is taken away; with "", what every one had. What cannot be is said once the other place is cleared too."""
        no = None
        for stage in STAGES:
            at = "%s/%s" % (store, stage)
            try:
                with _held(_way(at if session else store, make=False)) as into:
                    if into is not None:
                        _gone(session or stage, into)
            except OSError as e:
                no = Refused(REFUSED, "connect: %s could not be cleared: %s" % (tilde(at, self.home), e.strerror))
        if no is not None:
            raise no

    def taken(self, path: str, to: str) -> None:
        """TO, a new file of the session's own, is a copy of the file PATH; none where nothing is there. For a profile's filter, which wants a name to read."""
        fd = self.source(path, FILE)
        if fd is not None:
            try:
                os.makedirs(os.path.dirname(to), exist_ok=True)
                with _held(os.open(os.path.dirname(to), os.O_PATH)) as into:
                    assert into is not None
                    _file(fd, os.path.basename(to), into)
            except OSError as e:
                raise self._no("%s could not be read: %s" % (tilde(path, self.home), e.strerror)) from e

    def synced(self, path: str, component: str, kind: str, store: str, manifest: str, of: Notices) -> list[str]:
        """The three-way sync of the source PATH into STORE, by the COMPONENT; and what is to be said OF it."""
        if not os.access(component, os.R_OK):
            raise Refused(REFUSED, "connect: cannot find the sync helper at %s (re-run install.sh, or set AGENT_SANDBOX_CONNECT_SYNC)" % component)
        self.there(store)
        try:
            with _held(self.source(path, kind)) as fd:
                kept, in_the_way = _module(component).sync(kind, fd, store, manifest)
            return list(of.synced((x or os.path.basename(path) for x in kept), in_the_way))
        except OSError as e:
            raise self._no("%s could not be brought into %s: %s" % (tilde(path, self.home), tilde(store, self.home), e.strerror)) from e

    def shadowed(self, path: str, component: str, upper: str, seen: str, of: Notices) -> list[str]:
        """What is to be said OF the files of the layer UPPER that hide one of the source PATH's which has changed. A look that fails is said, and stops no launch, which the mount itself can serve."""
        try:
            with _held(self.source(path)) as fd:
                return list(of.shadowed(_module(component).shadows(fd, upper, seen)))
        except OSError as e:
            return ["connect: could not check '%s' for shadowed files: %s%s" % (of.key, tilde(e.filename, self.home) + ": " if isinstance(e.filename, str) else "", e.strerror)]


def removed(path: str) -> bool:
    """What is at PATH, in a directory of asb's, is taken away as what it is: a link as a link, and nothing that it leads to is touched. False: nothing was there. OSError: it cannot be, or not all of it."""
    into = _way(os.path.dirname(path), make=False)
    if into is None:
        return False
    try:
        name = os.path.basename(path)
        os.stat(name, dir_fd=into, follow_symlinks=False)
        _gone(name, into)
        return True
    except FileNotFoundError:
        return False
    finally:
        os.close(into)


def empty(kind: str, name: str, into: int) -> None:
    """NAME in the directory INTO, which has none of that name: an empty one of KIND."""
    os.mkdir(name, dir_fd=into) if kind == DIR else os.close(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666, dir_fd=into))


def _new(fd: int | None, kind: str, name: str, into: int) -> None:
    """NAME in the directory INTO, which has none of that name: a copy of what is open at FD, or an empty one of KIND."""
    if fd is None:
        empty(kind, name, into)
    elif stat.S_ISDIR(os.fstat(fd).st_mode):
        _directory(fd, name, into)
    else:
        _file(fd, name, into)


def _entered(name: str, at: int) -> int | None:
    """The directory NAME in the directory AT, open; None: it is none by now. One with no permission for its owner is given it through its opening, and nothing by a name."""
    try:
        place = os.open(name, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=at)
    except (FileNotFoundError, NotADirectoryError):
        return None
    try:
        itself = "/proc/self/fd/%d" % place
        if (mode := stat.S_IMODE(os.fstat(place).st_mode)) & stat.S_IRWXU != stat.S_IRWXU:
            os.chmod(itself, mode | stat.S_IRWXU)
        return os.open(itself, os.O_RDONLY | os.O_DIRECTORY)
    finally:
        os.close(place)


def _gone(name: str, at: int) -> None:
    """NAME in the directory AT is taken away as what it is: a link as a link; a directory with all that is below it, each opened from the one above."""
    last = OSError(errno.EBUSY, os.strerror(errno.EBUSY))
    for _ in range(_TRIES):
        try:
            os.unlink(name, dir_fd=at)
            return
        except FileNotFoundError:
            return
        except IsADirectoryError:
            pass
        fd = _entered(name, at)
        if fd is None:  # another is there by now
            continue
        try:
            _emptied(fd)
        finally:
            os.close(fd)
        try:
            os.rmdir(name, dir_fd=at)
            return
        except FileNotFoundError:
            return
        except OSError as e:  # something was put in it, or in its place
            last = e
    raise last


def _emptied(top: int) -> None:
    """All that is in the directory open at TOP is taken away. A directory below it hands its own directories up to TOP before it goes, so none is too deep. What cannot be taken away is passed over: TOP is not empty then."""
    left, moved = os.listdir(top), 0
    while left:
        name = left.pop()
        with contextlib.suppress(OSError):
            try:
                os.unlink(name, dir_fd=top)
                continue
            except IsADirectoryError:
                pass
            fd = _entered(name, top)
            if fd is None:
                continue
            try:
                for entry in os.listdir(fd):
                    try:
                        os.unlink(entry, dir_fd=fd)
                    except IsADirectoryError:
                        if (below := _entered(entry, fd)) is not None:  # one that cannot be written in cannot be moved
                            os.close(below)
                            moved += 1
                            up = ".%d.%d" % (os.getpid(), moved)
                            os.rename(entry, up, src_dir_fd=fd, dst_dir_fd=top)
                            left.append(up)
            finally:
                os.close(fd)
            os.rmdir(name, dir_fd=top)


def _as(fd: int, to: int) -> None:
    """The times and the mode of what is open at FD."""
    s = os.fstat(fd)
    os.utime(to, ns=(s.st_atime_ns, s.st_mtime_ns))
    os.fchmod(to, stat.S_IMODE(s.st_mode))


def _file(fd: int, name: str, into: int) -> None:
    with open(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=into), "wb") as out, open(fd, "rb") as fh:
        shutil.copyfileobj(fh, out)
        out.flush()
        _as(fd, out.fileno())


def _directory(fd: int, name: str, into: int) -> None:
    """What is below FD, each entry opened from the directory that it is in; a link is made again with its text; what is neither that, nor a directory, nor a file is left out."""
    os.mkdir(name, 0o700, dir_fd=into)
    here = os.open(name, _IN, dir_fd=into)
    try:
        with os.scandir(fd) as entries:
            for e in entries:
                if e.is_symlink():
                    s = e.stat(follow_symlinks=False)
                    os.symlink(os.readlink(e.name, dir_fd=fd), e.name, dir_fd=here)
                    os.utime(e.name, ns=(s.st_atime_ns, s.st_mtime_ns), dir_fd=here, follow_symlinks=False)
                elif e.is_dir(follow_symlinks=False):
                    _directory(os.open(e.name, _IN, dir_fd=fd), e.name, here)
                elif e.is_file(follow_symlinks=False):
                    _file(os.open(e.name, _READ, dir_fd=fd), e.name, here)
        _as(fd, here)
    finally:
        os.close(here)
        os.close(fd)


def _module(path: str) -> Any:
    """The component at PATH, components/connect-sync.py or what stands in for it."""
    spec = importlib.util.spec_from_file_location("connect_sync", path)
    assert spec is not None and spec.loader is not None  # a file of Python, by its name
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`stage PROJECT NATIVE STAGE SESSION WORD...`, what a session that joins has of its own, three words for each; and `clear PROJECT NATIVE STORE SESSION`: the engine's question (_as_read), until the keeper is the package's (Stage 6).
    NATIVE is a word, or empty."""
    what, project, native, *words = argv
    r = Reads(project, native != "", environ)
    try:
        r.staged(*words) if what == "stage" else r.cleared(*words)
    except Refused as e:
        for m in e.messages:
            msg(m)
        return e.status
    return 0
