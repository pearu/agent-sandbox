"""Safe I/O on a path a sandbox can write (#389): no symbolic link followed, what is
there checked through the descriptor. asb runs on the host, in a project a role may have
read-write, where a role can replace a path with a link (to a secret, to a directory
outside) between a check and a write. So:

- first_link(ROOT, REL): the first component of ROOT/REL that is a link, checked again
  before each write;
- not_own(ROOT, REL): what is wrong with the first level of ROOT/REL that is a link, or no directory;
- listed(D): the names in a directory, but dot-names, by code point (none for one that
  cannot be listed);
- globbed(PARTS): the paths that a path of globs matches; a directory that cannot be listed raises;
  name_glob(NAME): a name's own glob;
- put(PATH, DATA): written to a temporary file beside PATH and renamed into place, which
  replaces a link planted since, never follows it; the same text renames nothing (a
  running sandbox's single-file mount on PATH holds);
- read_regular(PATH): its text, through one descriptor that is never a link's and is
  shown to be a regular file (--init's one read, T75); read_if_regular(PATH): its
  bytes, or the first of them, and none for one that is no such file; read_dotfile(PATH, VERB): that of
  .agent-sandbox, its failures as the refusals --init and --apply say;
- no_controls(NAME, TEXT, STATUS): refuses a text that could hide a line of itself on a terminal;
- append(PATH, LINE): a last line more, in a regular file or a new one, never through a link;
- write_checked(F, TEXT): one open decides -- nothing there or a link, a new file beside
  F renamed into place; a regular file, written in place through that descriptor, same
  inode, so a bind of it holds. The engine's _as_dotfile_write, its bash twin for
  the script --setup-remote sends (3b), is another mechanism (T86).

A failure raises its OSError, for the one handler (T85)."""

from __future__ import annotations

import contextlib
import errno
import itertools
import os
import pathlib
import re
import secrets
import stat
import string
import tempfile
from collections.abc import Callable, Iterable, Mapping

from . import ERRS, ENC, Refused, StrPath, msg
from .text import fnmatch, quote

_CHARS = string.ascii_letters + string.digits


def _temp(d: str, prefix: str) -> tuple[int, str]:
    """A new file in D named PREFIX and 6 random characters, created 0o666, which the
    umask narrows: a file renamed into place gets the umask's mode, as a new file the
    shell writes does."""
    for _ in range(100):
        p = os.path.join(d, f"{prefix}{''.join(secrets.choice(_CHARS) for _ in range(6))}")
        try:
            return os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666), p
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


def not_own(root: str, rel: str) -> str | None:
    """What is wrong with the first level of ROOT/REL, below ROOT, that is not a directory of its own: `PATH
    is a symlink`, or `PATH is not a directory`; None when each is one, or is not there yet."""
    for sub in itertools.accumulate(rel.split("/"), os.path.join):
        path = os.path.join(root, sub)
        if os.path.islink(path):
            return path + " is a symlink"
        if os.path.lexists(path) and not os.path.isdir(path):
            return path + " is not a directory"
    return None


def listed(d: str) -> list[str]:
    """The names in the directory D, dot-names not among them, by code point (T88: the
    shell's glob of D/* was in the locale's order). D is listed as it is, never read as a
    pattern. A D that is missing or cannot be listed has none, as the glob had none: the
    one failure here that raises nothing."""
    try:
        return sorted(n for n in os.listdir(d) if not n.startswith("."))
    except OSError:
        return []


def name_glob(name: str) -> str:
    """The glob that NAME alone matches."""
    return re.sub(r"([*?[\\])", r"\\\1", name)


def globbed(parts: Iterable[str]) -> list[str]:
    """The paths from the root that PARTS match, one below the other, each a glob of names
    (name_glob: of one); a dot-name is matched by a part that begins with a dot alone. A part with
    none of `*?[` is the one name it matches, there or not. A directory to look in that is there and
    cannot be listed raises its OSError."""
    found = [""]
    for part in parts:
        if set(part) & set("*?["):
            found = [d + "/" + n for d in found if os.path.isdir(d + "/")
                     for n in sorted(os.listdir(d + "/")) if fnmatch(n, part) and (n[0] != "." or part[0] == ".")]
        else:
            found = [d + "/" + re.sub(r"\\(.)", r"\1", part) for d in found]
    return found


class NotRegular(OSError):
    """What read_regular or write_checked found at a path is no regular file: WHAT it is
    instead; PATH, when given, the file the error names."""

    def __init__(self, what: str, path: str | None = None) -> None:
        super().__init__(errno.EINVAL, "not a regular file (%s)" % what, path)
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
            raise NotRegular(_what(m))
        chunks = []
        while b := os.read(fd, 1 << 16):
            chunks.append(b)
        return b"".join(chunks).decode(ENC, ERRS)
    finally:
        os.close(fd)


def read_if_regular(path: StrPath, most: int = -1) -> bytes:
    """PATH, which a sandbox may write, or its first MOST bytes, where one that is not as expected is as none: b"" for one that is not
    there, that is a link or no regular file (a FIFO is not waited on), or that cannot be read."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return b""
            with os.fdopen(fd, "rb", closefd=False) as fh:
                return fh.read(most)
        finally:
            os.close(fd)  # here for each: fdopen closes no directory
    except OSError:
        return b""


def no_controls(name: str, text: str, status: int) -> None:
    """Refused, STATUS, for a TEXT, NAME's, with a control character that is not a tab, a newline or a CR
    directly before one: a terminal could hide a line with it as the review shows the text (#534)."""
    if re.search("[\0-\x08\x0b-\x1f\x7f]", text.replace("\r\n", "\n")):
        raise Refused(status, "%s contains control characters (a terminal could hide lines when showing it); refusing it. Remove them: 'cat -v' shows each as ^X. "
                              "A carriage return is allowed only at a line's end, directly before the newline: one ^M there." % name)


def read_dotfile(path: StrPath, verb: str) -> str | None:
    """The text of the .agent-sandbox at PATH, as --VERB reads it before it writes there
    (read_regular); None when there is none. Refused (2): a link -- a sandbox with the
    project read-write can leave one, to ~/.bashrc say, and asb never writes the policy
    through it --, what is no regular file, and one that cannot be read."""
    try:
        return read_regular(path)
    except FileNotFoundError:
        return None
    except NotRegular as e:
        raise Refused(2, "--%s: .agent-sandbox is not a regular file (it is %s): replace it with one, or remove it, and run --%s again; nothing was written" % (verb, e.what, verb)) from e
    except OSError as e:
        if e.errno == errno.ELOOP:
            raise Refused(2, "--%s: .agent-sandbox is a symbolic link, and asb does not write through one: replace it with a regular file and run --%s again" % (verb, verb)) from e
        raise Refused(2, "--%s: .agent-sandbox could not be read: %s; nothing was written" % (verb, e.strerror or e)) from e


def put(path: str, data: str) -> bool:
    """PATH with DATA (str), through a temporary file beside it renamed into place; the
    same text writes nothing. Its directory is made. Whether it renamed (T85: the run's
    record of a change that stays). A failure raises its OSError, the temporary file
    removed on the way out (T85: the one handler says it)."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, t = _temp(d, ".asb-init.")
    raw = data.encode(ENC, ERRS)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        if os.path.isfile(path) and not os.path.islink(path):
            # an existing file that cannot be read is replaced, as before (not compared)
            with contextlib.suppress(OSError), open(path, "rb") as cur:
                if cur.read() == raw:
                    os.unlink(t)
                    return False
        os.rename(t, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(t)
        raise
    return True


def own(path: str, data: bytes) -> None:
    """PATH, a new file of a session's, the user's alone, with DATA. OSError: something is there."""
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as fh:
        fh.write(data)


def append(path: str, line: str) -> None:
    """LINE as the last of PATH, a regular file or one that is not there; the line before it is ended if
    it was not. A link there is not followed (OSError ELOOP), a FIFO does not hang the open."""
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o666)
    try:
        m = os.fstat(fd)
        if not stat.S_ISREG(m.st_mode):
            raise NotRegular(_what(m.st_mode))
        ended = not m.st_size or os.pread(fd, 1, m.st_size - 1) == b"\n"
        _write_all(fd, (("" if ended else "\n") + line + "\n").encode(ENC, ERRS))
    finally:
        os.close(fd)


def _what(m: int) -> str:
    """What a file of mode M is, that is no regular file."""
    return "a directory" if stat.S_ISDIR(m) else "a FIFO" if stat.S_ISFIFO(m) else "a device or a socket"


def _write_all(fd: int, raw: bytes) -> None:
    """Every byte of RAW to FD: a write may take fewer bytes than given and say no error (a
    full disk, the first time), as the engine's dd did not let pass; one that takes none
    is ENOSPC."""
    view = memoryview(raw)
    while view:
        n = os.write(fd, view)
        if not n:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        view = view[n:]


def _named(e: OSError, name: str) -> OSError:
    """E with NAME as its file (a descriptor's write names none), for the one handler."""
    return OSError(e.errno, e.strerror, name) if e.filename is None else e


def write_checked(f: str, text: str, environ: Mapping[str, str] = os.environ,
                  begun: Callable[[], object] = lambda: None) -> None:
    """F's new TEXT (#389), where one open decides, O_NOFOLLOW (a link at F is never
    followed) and O_NONBLOCK (a FIFO does not hang it). Nothing there, or a link (ENOENT,
    ELOOP): a new file beside F, written whole and renamed into place, which replaces the
    link. A regular file: written in place through that descriptor, so its inode and mode
    stay and a bind of it holds (a reader at that moment may see the new text with a tail
    of the old), after a private copy of TEXT (the user's D4); a hard link is noted.
    Anything else there: NotRegular, naming F. O_NOFOLLOW covers F itself: its directories
    are its caller's (--init's: the project, where it runs).

    BEGUN is called once F may have changed: as the first byte goes to it, or once the new
    file is renamed into place (T86). A failure raises its OSError, F named where a
    descriptor's error names nothing (T85: the one handler says it); one after BEGUN in
    place first says that F may be half-written and where its text is kept."""
    raw = text.encode(ENC, ERRS)
    try:
        fd = os.open(f, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as e:
        if e.errno not in (errno.ENOENT, errno.ELOOP):
            raise
        return _beside(f, raw, begun)
    try:
        m = os.fstat(fd).st_mode
        if not stat.S_ISREG(m):
            raise NotRegular(_what(m), f)
        _in_place(f, fd, raw, environ, begun)
    finally:
        os.close(fd)


def _beside(f: str, raw: bytes, begun: Callable[[], object]) -> None:
    """F anew: a file beside it (the umask's mode, as a new file the shell writes) with RAW,
    renamed into place; the file removed on a failure."""
    fd, t = _temp(os.path.dirname(f), ".agent-sandbox.")
    try:
        try:
            _write_all(fd, raw)
        except OSError as e:
            raise _named(e, t) from e
        finally:
            os.close(fd)
        os.rename(t, f)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(t)
        raise
    begun()


def _in_place(f: str, fd: int, raw: bytes, environ: Mapping[str, str], begun: Callable[[], object]) -> None:
    """F, a regular file open at FD for writing, with RAW: a private copy of RAW first, in
    $TMPDIR (mktemp's), kept if the write fails once begun and removed after it."""
    cfd, copy = tempfile.mkstemp(prefix="tmp.", dir=environ.get("TMPDIR") or "/tmp")
    try:
        try:
            _write_all(cfd, raw)
        except OSError as e:
            raise _named(e, copy) from e
        finally:
            os.close(cfd)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(copy)
        raise
    begun()
    try:
        _write_all(fd, raw)
        os.ftruncate(fd, len(raw))
    except OSError as e:
        msg("%s could not be written in full, and may be half-written now. The text it was to have is kept in %s: put it in place with  cat %s >%s  (or restore the file), then review it with --trust" % (
            f, copy, quote(copy), quote(f)))
        raise _named(e, f) from e
    links = os.fstat(fd).st_nlink
    os.unlink(copy)
    if links > 1:
        msg(_link_note(f, links))


def _link_note(f: str, n: int) -> str:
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
        return out + "; this lists them: find %s -xdev -samefile %s 2>/dev/null" % (quote(m), quote(f))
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


def rm(path: str) -> None:
    """`rm -f PATH`: nothing there is no failure; any other raises its OSError (T85: the
    one handler says it, or the caller suppresses it)."""
    pathlib.Path(path).unlink(missing_ok=True)
