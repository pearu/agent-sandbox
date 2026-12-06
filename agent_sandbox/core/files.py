"""Safe I/O on a path a sandbox can write (#389): no symbolic link followed, the inode
checked. asb runs on the host, in a project a role may have read-write, where a role can
replace a path with a link (to a secret, to a directory outside) between a check and a
write. So:

- first_link(ROOT, REL): the first component of ROOT/REL that is a link, checked again
  before each write;
- put(PATH, DATA): written to a temporary file beside PATH and renamed into place, which
  replaces a link planted since, never follows it; the same text renames nothing (a
  running sandbox's single-file mount on PATH holds);
- deprecated_read_checked(F) and deprecated_write_checked(F, TEXT): a file read and
  written through a descriptor shown to be F itself (the engine's _as_dotfile_read and
  _as_dotfile_write); an existing file is written in place, same inode, so a bind of it
  holds.

A failure is said as the engine says it (its own words, or the tool's: mkdir, mv,
mktemp, in the C locale's quoting) and raised as core.Refused(1)."""

from __future__ import annotations

import contextlib
import errno
import itertools
import os
import secrets
import stat
import string
from collections.abc import Mapping

from . import ERRS, ENC, Refused, StrPath, deprecated_shell_quote, msg, say

_CHARS = string.ascii_letters + string.digits


def _temp(d: str, prefix: str, n: int = 6, mode: int = 0o666) -> tuple[int, str]:
    """A new file in D named PREFIX and N random characters, created with MODE, which the
    umask narrows: a file renamed into place gets the umask's mode, as a new file the
    shell writes does; a private temporary asks 0o600 (mktemp's)."""
    for _ in range(100):
        p = os.path.join(d, f"{prefix}{''.join(secrets.choice(_CHARS) for _ in range(n))}")
        try:
            return os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), p
        except FileExistsError:
            pass
    raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), d)


def first_link(root: str, rel: str) -> str | None:
    """The first component of ROOT/REL, as REL's prefix, that is a symbolic link; None."""
    parts = (rel.rstrip("/") or rel).split("/")
    for sub in itertools.accumulate(parts, os.path.join):
        if os.path.islink(os.path.join(root, sub)):
            return sub
    return None


class NotRegular(OSError):
    """What read_regular found at a path is no regular file: WHAT it is instead."""

    def __init__(self, what: str) -> None:
        super().__init__(errno.EINVAL, "not a regular file (%s)" % what)
        self.what = what


def read_regular(path: StrPath) -> str:
    """PATH's text, read whole through one descriptor (#523 part 3): opened O_NOFOLLOW, so
    a symbolic link there is never followed (OSError ELOOP), and O_NONBLOCK, so a FIFO does
    not hang the open; shown to be a regular file by fstat on that descriptor (NotRegular,
    saying what it is: a directory, a FIFO, ...). No file: FileNotFoundError. Any other
    failure: its OSError, as the OS gives it."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        m = os.fstat(fd).st_mode
        if not stat.S_ISREG(m):
            raise NotRegular("a directory" if stat.S_ISDIR(m) else "a FIFO" if stat.S_ISFIFO(m) else "a device or a socket")
        chunks = []
        while b := os.read(fd, 1 << 16):
            chunks.append(b)
        return b"".join(chunks).decode(ENC, ERRS)
    finally:
        os.close(fd)


# DEPRECATED (the user's ruling, T65): the restructuring of init replaces each use of this
# with `os.makedirs(path, exist_ok=True)` and lets the standard exception (OSError)
# propagate to one handler at the entry point, not a coreutils-style message per call;
# its tests then expect that exception, and no `mkdir:` line. Until then it says mkdir's
# message, as the engine's `mkdir -p` did, and the output stays the engine's.
def deprecated_mkdir_p(path: str) -> None:
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as e:
        where = getattr(e, "filename", None) or path
        if e.errno == errno.ENOTDIR:  # GNU mkdir names the component that is not a directory
            parts = path.split("/")
            where = next((q for q in ("/".join(parts[:i]) for i in range(1, len(parts) + 1))
                          if q and os.path.lexists(q) and not os.path.isdir(q)), where)
        say("mkdir: cannot create directory '%s': %s\n" % (where, os.strerror(e.errno)))  # type: ignore[arg-type]  # OSError.errno may be None
        raise Refused(1)


def put(path: str, data: str) -> None:
    """PATH with DATA (str), through a temporary file beside it renamed into place; the
    same text writes nothing. Its directory is made."""
    d = os.path.dirname(path)
    deprecated_mkdir_p(d)
    try:
        fd, t = _temp(d, ".asb-init.")
    except OSError as e:
        say("mktemp: failed to create file via template '%s/.asb-init.XXXXXX': %s\n" % (d, os.strerror(e.errno)))  # type: ignore[arg-type]  # OSError.errno may be None
        raise Refused(1)
    raw = data.encode(ENC, ERRS)
    if not _fill(fd, t, raw):
        raise Refused(1)
    if os.path.isfile(path) and not os.path.islink(path):
        try:
            with open(path, "rb") as fh:
                if fh.read() == raw:
                    os.unlink(t)
                    return
        except OSError:
            pass
    try:
        os.rename(t, path)
    except OSError as e:
        _mv_says(t, path, e)
        os.unlink(t)
        raise Refused(1)


def _fill(fd: int, t: str, raw: bytes) -> bool:
    """The temporary file T (open at FD) with RAW, as the engine's `cat >"$t"` wrote it:
    False on a failed write, cat's message said and the file removed (rm -f)."""
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        return True
    except OSError as e:
        say("cat: write error: %s\n" % os.strerror(e.errno))  # type: ignore[arg-type]  # OSError.errno may be None
        if os.path.lexists(t):
            os.unlink(t)
        return False


def _mv_says(t: str, path: str, e: OSError) -> None:
    """What GNU `mv -f -T T PATH` says when the rename fails with E."""
    if e.errno == errno.EISDIR or (os.path.isdir(path) and not os.path.islink(path)):
        say("mv: cannot overwrite directory '%s' with non-directory '%s'\n" % (path, t))
    else:
        say("mv: cannot move '%s' to '%s': %s\n" % (t, path, os.strerror(e.errno)))  # type: ignore[arg-type]  # OSError.errno may be None


# DEPRECATED (the user's ruling, T65): read_regular above is the one open that replaces it
# (T75: --init's one read); the re-reads at and after --init's writes still use it until
# A.4, and for them None stands for every failure, as the engine's _as_dotfile_read
# returned 1.
def deprecated_read_checked(f: StrPath) -> str | None:
    """F's text, read through a descriptor shown to be F itself; None when F is a link
    or became one between the check and the open (its target is never read)."""
    if os.path.islink(f):
        return None
    try:
        fd = os.open(f, os.O_RDONLY)
    except OSError:
        return None
    try:
        a, b = os.fstat(fd), os.lstat(f)
        if (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino) or os.path.islink(f):
            return None
        with os.fdopen(os.dup(fd), "rb") as fh:
            return fh.read().decode(ENC, ERRS)
    except OSError:
        return None
    finally:
        os.close(fd)


# DEPRECATED (the user's ruling, T65): the restructuring of init lets one
# open(F, O_WRONLY | O_NOFOLLOW | O_NONBLOCK) decide: ENOENT or ELOOP, a new file beside F
# renamed into place; else F written in place after S_ISREG on that descriptor -- with no
# os.access, no reopen through /proc, no lstat to compare, and _in_place's own checks gone
# with it. A failure raises the standard exception to the one handler at the entry point,
# in place of the mktemp:, mv: and cat: lines; the messages and their tests change with it.
# Until then it says what the engine's _as_dotfile_write said.
def deprecated_write_checked(f: str, text: str, environ: Mapping[str, str] = os.environ) -> None:
    """F's new text; on failure said, Refused(1). An existing regular file is written in
    place through a descriptor shown to be F (a reader at that moment may see the new
    text with a tail of the old); its mode stays. A new file is written beside it and
    renamed into place."""
    raw = text.encode(ENC, ERRS)
    if os.path.isfile(f) and not os.path.islink(f):
        return _in_place(f, raw, environ)
    d = os.path.dirname(f)
    try:
        fd, t = _temp(d, ".agent-sandbox.")
    except OSError as e:
        say("mktemp: failed to create file via template '%s/.agent-sandbox.XXXXXX': %s\n" % (d, os.strerror(e.errno)))  # type: ignore[arg-type]  # OSError.errno may be None
        msg("%s could not be written: no temporary file beside it; nothing was written" % f)
        raise Refused(1)
    # the engine: `if cat >"$t"; then ... mv -f -T -- "$t" "$f" && return 0; fi; rm -f -- "$t"`
    if _fill(fd, t, raw):
        try:
            os.rename(t, f)
            return
        except OSError as e:
            _mv_says(t, f, e)
            os.unlink(t)
    msg("%s could not be written; nothing was written" % f)
    raise Refused(1)


def _in_place(f: str, raw: bytes, environ: Mapping[str, str]) -> None:
    if not os.access(f, os.W_OK):
        msg("%s could not be written: it is not writable (mode %o); nothing was written" % (f, os.stat(f).st_mode & 0o7777))
        raise Refused(1)
    try:
        tfd, t = _temp(environ.get("TMPDIR") or "/tmp", "tmp.", 10, 0o600)
    except OSError:
        msg("%s could not be written: no temporary file for its new text; nothing was written" % f)
        raise Refused(1)
    # the engine: `if ! cat >"$t" || ! exec {fd}<"$f"; then rm -f -- "$t"; ...`
    if not _fill(tfd, t, raw):
        msg("%s could not be written; nothing was written" % f)
        raise Refused(1)
    try:
        fd = os.open(f, os.O_RDONLY)
    except OSError:
        os.unlink(t)
        msg("%s could not be written; nothing was written" % f)
        raise Refused(1)
    try:
        a = os.fstat(fd)
        try:
            b = os.lstat(f)
            same = (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino) and not os.path.islink(f)
        except OSError:
            same = False
        if not same:
            os.unlink(t)
            msg("%s became a symbolic link or another file while it was written; nothing was written" % f)
            raise Refused(1)
        try:
            # the same file, opened for writing through its descriptor's /proc name: never
            # through F's path, which may lead elsewhere by now
            wfd = os.open("/proc/self/fd/%d" % fd, os.O_WRONLY)
            try:
                # all of it: a write may take fewer bytes than given and say no error (a
                # full disk, the first time), as the engine's dd did not let pass
                view = memoryview(raw)
                while view:
                    n = os.write(wfd, view)
                    if not n:
                        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
                    view = view[n:]
                os.ftruncate(wfd, len(raw))
            finally:
                os.close(wfd)
        except OSError:
            msg("%s could not be written in full, and may be half-written now. The text it was to have is kept in %s: put it in place with  cat %s >%s  (or restore the file), then review it with --trust" % (
                f, t, deprecated_shell_quote(t, environ), deprecated_shell_quote(f, environ)))
            raise Refused(1)
        links = os.fstat(fd).st_nlink
        os.unlink(t)
        if links > 1:
            msg(_link_note(f, links, environ))
    finally:
        os.close(fd)


def _link_note(f: str, n: int, environ: Mapping[str, str]) -> str:
    """The warning for a file written in place that has other names (a hard link): they
    show the new text too, and whoever can write one can change it (#389)."""
    out = ("warning — %s has %d other name(s) (a hard link): written in place, each shows the new text too, and "
           "anyone who can write one of them can change this file. asb cannot tell where they are") % (f, n - 1)
    try:
        os.lstat(f)  # as `stat -c %m -- F` failed for an F gone since the write: none
        m = _mount_point(f)
    except OSError:
        m = ""
    if m:
        return out + "; this lists them: find %s -xdev -samefile %s 2>/dev/null" % (deprecated_shell_quote(m, environ), deprecated_shell_quote(f, environ))
    return out + " (the mount point of its filesystem, where a search for them would start, could not be read)"


def _mount_point(f: str) -> str:
    """The mount point of F's filesystem, as GNU's `stat -c %m -- F` says it: F's
    directory resolved, F itself not followed."""
    p = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(f))), os.path.basename(f))
    while not os.path.ismount(p):
        p = os.path.dirname(p)
    return p


def absent(path: StrPath) -> bool:
    """Is there nothing at PATH, or a link (what --init writes anew there)?"""
    return os.path.islink(path) or not os.path.exists(path)


# CHANGE PLANNED (the restructuring of init): os.rename, its OSError caught once by
# writes._stale_clone to put things back and raised on to the one handler at the entry
# point; no `mv:` line said here.
def mv(src: str, dst: str) -> bool:
    """`mv -T SRC DST`: a rename, said as mv says a failure."""
    try:
        os.rename(src, dst)
        return True
    except OSError as e:
        say("mv: cannot move '%s' to '%s': %s\n" % (src, dst, os.strerror(e.errno)))  # type: ignore[arg-type]  # OSError.errno may be None
        return False


def rmdir_quiet(path: str) -> None:
    with contextlib.suppress(OSError):
        os.rmdir(path)


def kind(path: str) -> str:
    """A few words for what is at PATH, never following a link (_init_kind)."""
    try:
        m = os.lstat(path).st_mode
    except OSError:
        return "neither a file nor a directory"
    if stat.S_ISLNK(m):
        return "a symbolic link (moved as it is; what it points to is untouched)"
    if stat.S_ISFIFO(m):
        return "a FIFO"
    if stat.S_ISDIR(m):
        return "a directory"
    if stat.S_ISREG(m):
        return "a file"
    return "neither a file nor a directory"


# CHANGE PLANNED (the restructuring of init): `pathlib.Path(path).unlink(missing_ok=True)`,
# any other OSError to the one handler at the entry point; no `rm:` line said here.
def rm(path: str, fatal: bool = True) -> None:
    """`rm -f PATH`, said as rm says a failure; FATAL: the run stops there (the engine's
    `rm -f ... || return 1`), else it goes on (a migration copy's, whose `rm -f` the engine
    did not check)."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        say("rm: cannot remove '%s': %s\n" % (path, os.strerror(e.errno)))  # type: ignore[arg-type]  # OSError.errno may be None
        if fatal:
            raise Refused(1)
