"""A role's own layers, mounted before anything of the role's runs (#504, Stage 5a).

    layers.py SESSION LAUNCH SUPERVISOR HOME PROJECT

What a layer lies over, and the role's own directories of it, are paths that were judged, and bwrap would follow them again by their names. So bwrap mounts a blank at a layer's place, with what lies below it, and waits
(--block-fd) before it starts the command. This program, on the host beside it, opens each path part by part, through no link (core/opened.py), makes the layer of the openings, puts it over the blank, moves what was mounted
there onto it, and lets bwrap go on. With no word from here bwrap waits for ever: a launch whose layers cannot be mounted does not start.

A LAYER IS MADE OUTSIDE AND GIVEN WHOLE. It takes the rights that bwrap has in its own user namespace, which this program enters, and there a copy of the host's mounts of its own, in which the layer is made and never
mounted; then it enters the sandbox and puts the layer in its place. So the sandbox has neither what the layer lies over nor the role's directories, at no moment and at no path.

WHERE IT DOES NOT COME TO THAT, the sandbox that waits is ended, as nothing else would end it: bwrap ties it to its parent once the wait is over. It is in the process group of LAUNCH. The supervisor does the same, for a
program that is killed; and this one, told by the kernel, where the supervisor is.

SESSION/layers has a layer in five items, a NUL behind each: its PLACE, whether what it lies over is asb's own (start.py's words), that path, the role's directory, and the one that the kernel works in. SESSION/layers.go is
the pipe that bwrap waits at. LAUNCH is the process that became bwrap, or runs it; SUPERVISOR, the one that started both.

It is started by its path, and has nothing of the package's but two files that stand alone. After the first setns nothing can be imported."""

from __future__ import annotations

import contextlib
import ctypes
import fcntl
import os
import signal
import stat
import sys
import time
from collections.abc import Callable
from types import FrameType
from typing import NamedTuple, NoReturn

MARK = "/run/agent-sandbox-layers"  # a directory that bwrap makes last: where a process has it at its root, its mounts are made
USERNS, PARENT = 0xB701, 0xB702  # ioctls of a namespace: the user namespace that it is of, and that one's parent
NEWNS, PRIVATE = 0x00020000, 1 << 18 | 16384  # unshare: mounts of its own; mount: with nothing shared, all of them
MOVE_MOUNT, FSOPEN, FSCONFIG, FSMOUNT = 429, 430, 431, 432  # calls that a C library may not have yet, by their numbers, the same on nearly every machine, since Linux 5.2
FLAG, STRING, CREATE = 0, 1, 6  # fsconfig's
PDEATHSIG = 1  # prctl: a signal for when the parent ends
OPENINGS = 0x04 | 0x40  # move_mount: both ends are what is open
NOSUID, NODEV = 0x02, 0x04  # fsmount: as bwrap mounts one
WAIT = 10.0  # seconds, as long as a launch waits for its sandbox

libc = ctypes.CDLL(None, use_errno=True)


class Layer(NamedTuple):
    place: str
    own: bool
    lower: str
    upper: str
    work: str


def fail(text: str) -> NoReturn:
    sys.exit("agent-sandbox: connect: %s. Refusing to launch" % text)


def ended(launch: int) -> None:
    """LAUNCH and what waits in its group are ended."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(launch, signal.SIGKILL)


def shown(path: str) -> str:
    """PATH with nothing that acts on a terminal."""
    return "".join(c if c.isprintable() else "?" for c in path)


def did(what: str, got: int) -> int:
    """GOT, what a call gave. OSError: it failed."""
    if got < 0:
        n = ctypes.get_errno()
        raise OSError(n, "%s: %s" % (what, os.strerror(n)))
    return got


def call(what: str, number: int, *args: int | bytes | None) -> int:
    return did(what, libc.syscall(ctypes.c_long(number), *(ctypes.c_long(a) if isinstance(a, int) else ctypes.c_char_p(a) for a in args)))


def last(pid: int) -> int:
    """The end of the one chain of children below PID."""
    while True:
        try:
            children = [c for t in os.listdir("/proc/%d/task" % pid) for c in _read("/proc/%d/task/%s/children" % (pid, t)).split()]
        except OSError:
            return pid
        if not children:
            return pid
        pid = int(children[0])


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="surrogateescape") as fh:
        return fh.read()


def lives(pid: int) -> bool:
    """Is PID there, and has it not ended, waited for or not?"""
    try:
        return _read("/proc/%d/stat" % pid).rpartition(")")[2].split()[0] not in ("Z", "X")
    except OSError:
        return False


def ready(pid: int) -> bool:
    """Has PID the sandbox's mounts, all of them, and is bwrap done with its own?"""
    try:
        return os.path.isdir("/proc/%d/root%s" % (pid, MARK)) and [x.split()[4] for x in _read("/proc/%d/mountinfo" % pid).splitlines()].count("/") == 1
    except OSError:
        return False


def sandbox(launch: int) -> int:
    """The process of LAUNCH's that has the sandbox's mounts."""
    until = time.monotonic() + WAIT
    while time.monotonic() < until:
        pid = last(launch)
        if ready(pid):
            return pid
        if not lives(launch):
            break
        time.sleep(0.001)
    fail("the sandbox did not come up, so its copy-on-write layers were not mounted")


def enter(mounts: int) -> None:
    """The user namespace that MOUNTS, a mount namespace, is of, entered from the outermost down, with the rights over it."""
    ours, chain = os.stat("/proc/self/ns/user").st_ino, [fcntl.ioctl(mounts, USERNS)]
    while True:
        try:
            above = fcntl.ioctl(chain[-1], PARENT)
        except OSError:
            break
        if os.fstat(above).st_ino == ours:
            break
        chain.append(above)
    for fd in reversed(chain):
        did("setns user", libc.setns(fd, 0))


def made(lower: int, upper: int, work: int) -> int:
    """A layer of the three openings, mounted nowhere. Its options, and the mount's, are bwrap's."""
    fs = call("fsopen", FSOPEN, b"overlay", 1)
    try:
        call("source", FSCONFIG, fs, STRING, b"source", b"overlay", 0)
        for key, fd in ((b"lowerdir", lower), (b"upperdir", upper), (b"workdir", work)):
            call(key.decode(), FSCONFIG, fs, STRING, key, b"/proc/self/fd/%d" % fd, 0)
        call("userxattr", FSCONFIG, fs, FLAG, b"userxattr", None, 0)
        call("create", FSCONFIG, fs, CREATE, None, None, 0)
        return call("fsmount", FSMOUNT, fs, 1, NOSUID | NODEV)
    finally:
        os.close(fs)


class There(NamedTuple):
    """What bwrap made on a blank, by its path from there: a mount, OPEN, or a link with its TEXT, or a directory, with its MODE."""

    path: tuple[str, ...]
    directory: bool
    mode: int
    text: str = ""
    open: int = -1


def there(blank: int, path: tuple[str, ...] = ()) -> list[There]:
    """All of it, each directory before what is in it."""
    out, device = [], os.fstat(blank).st_dev
    for name in sorted(os.listdir(blank)):
        s, at = os.stat(name, dir_fd=blank, follow_symlinks=False), (*path, name)
        if s.st_dev != device:  # the modes that bwrap gives a mount's place
            directory = stat.S_ISDIR(s.st_mode)
            out.append(There(at, directory, 0o755 if directory else 0o444, open=os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=blank)))
        elif stat.S_ISLNK(s.st_mode):
            out.append(There(at, False, 0, os.readlink(name, dir_fd=blank)))
        elif stat.S_ISDIR(s.st_mode):
            out.append(There(at, True, stat.S_IMODE(s.st_mode)))
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=blank)
            out += there(fd, at)
            os.close(fd)
        else:
            raise OSError(0, "%s is no mount, link or directory" % name)
    return out


def put(place: str, layer: int) -> None:
    """LAYER at PLACE, over the blank there, with all that is on that."""
    blank = os.open(place, os.O_RDONLY | os.O_DIRECTORY)
    on_it = there(blank)
    call("move_mount", MOVE_MOUNT, layer, b"", blank, b"", OPENINGS)
    os.close(blank)
    for x in on_it:
        at = os.open(place, os.O_PATH | os.O_DIRECTORY)
        for part in x.path[:-1]:
            at, up = os.open(part, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=at), at
            os.close(up)
        name = x.path[-1]
        try:
            if x.text:
                os.symlink(x.text, name, dir_fd=at)
            elif x.directory:
                os.mkdir(name, x.mode, dir_fd=at)
            else:
                os.close(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, x.mode, dir_fd=at))
        except FileExistsError:
            if x.text and os.readlink(name, dir_fd=at) != x.text:
                raise
        if x.open >= 0:
            to = os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=at)
            if stat.S_ISLNK(os.fstat(to).st_mode):
                raise OSError(0, "%s is a symbolic link" % "/".join(x.path))
            call("move_mount", MOVE_MOUNT, x.open, b"", to, b"", OPENINGS)
            os.close(to)
            os.close(x.open)
        os.close(at)


def main(argv: list[str]) -> None:
    """The layers are there, and bwrap goes on; or its launch is ended."""
    session, launch, supervisor, home, project = argv

    def orphaned(_signal: int, _frame: FrameType | None) -> None:
        ended(int(launch))
        os._exit(1)

    def tied() -> None:
        libc.prctl(PDEATHSIG, signal.SIGTERM)
        if not lives(int(supervisor)):  # it ended before that was asked for, or before this program began
            orphaned(0, None)

    signal.signal(signal.SIGTERM, orphaned)
    try:
        tied()
        mounted(session, launch, home, project, tied)
    except BaseException:
        ended(int(launch))
        raise


def mounted(session: str, launch: str, home: str, project: str, tied: Callable[[], None]) -> None:
    """TIED is asked again behind each step that may take the tie to the supervisor away: the kernel does so where a process's rights change."""
    sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core")]
    from opened import IsLink, opened  # type: ignore[import-not-found]  # core/opened.py, alone

    with open(session + "/layers", "rb") as fh:
        items = [os.fsdecode(x) for x in fh.read().split(b"\0")[:-1]]
    layers = [Layer(items[n], items[n + 1] == "own", *items[n + 2:n + 5]) for n in range(0, len(items), 5)]
    os.umask(0)
    mounts = os.open("/proc/%d/ns/mnt" % sandbox(int(launch)), os.O_RDONLY)
    go = os.open(session + "/layers.go", os.O_RDWR)

    def there_is(path: str, own: bool) -> int:
        try:
            fd = opened(path, (home, project, *([os.path.dirname(path)] if own else [])))
        except IsLink as e:
            fail("%s became a symbolic link while this launch looked at it%s" % (shown(e.at), "" if e.at == path else ", on the way of " + shown(path)))
        if fd is None:
            fail("%s is gone since this launch looked at it" % shown(path))
        return int(fd)

    what = layers[0].place
    try:
        enter(mounts)
        tied()
        did("unshare", libc.unshare(NEWNS))
        did("mount", libc.mount(None, b"/", None, ctypes.c_ulong(PRIVATE), None))
        whole = []
        for x in layers:
            what = x.place
            fds = there_is(x.lower, x.own), there_is(x.upper, True), there_is(x.work, True)
            whole.append(made(*fds))
            for fd in fds:
                os.close(fd)
        did("setns mnt", libc.setns(mounts, 0))
        for x, layer in zip(layers, whole):
            what = x.place
            put(x.place, layer)
        os.rmdir(MARK)
    except OSError as e:
        fail("the copy-on-write layer of %s could not be mounted: %s" % (shown(what), shown(str(e.strerror))))
    os.write(go, b"1")


if __name__ == "__main__":
    main(sys.argv[1:])
