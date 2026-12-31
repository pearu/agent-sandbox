"""What every module of the package calls (the engine's `core` section): the message, the
paths, the state directory, a file's hash, and the call into the engine for what a bash
module still owns.

Text is bytes on the way out: a path may hold any byte, so it is read with
surrogateescape and written back as the same bytes, never as an escape."""

from __future__ import annotations

import contextlib
import fcntl
import os
import re
import signal
import sys
from collections.abc import Iterator, Mapping
from types import FrameType

from .opened import plain


# a path, as text or as a pathlib.Path: what open() and os's functions take
type StrPath = str | os.PathLike[str]

ENC = "utf-8"
ERRS = "surrogateescape"


class Refused(Exception):
    """A refusal, its messages said by whoever catches it, then its BODY (text said as it
    is: the lines a message introduces), and the status the verb exits with: nothing past
    it is done. Of a launch, the PLACE that it is refused for, "" for none."""

    def __init__(self, status: int, *messages: str, body: str = "", place: str = "") -> None:
        super().__init__(status)
        self.status, self.messages, self.body, self.place = status, messages, body, place


def streams() -> None:
    """The process's standard streams, set up once by the entry point (__main__.main)
    before any verb runs. Each of fd 0, 1 and 2 that the caller left closed, or 1 and 2
    left open for reading only (bash 5.3 runs a script with `2>&-` with its own script on
    fd 2, read-only), is opened on /dev/null, inheritable: what is said there goes nowhere,
    the verb keeps its status, and no file the run opens takes that fd, for a child to
    inherit as its output. Then sys.stdout and sys.stderr are made on fds 1 and 2 where
    Python left them None (a closed fd), and set to utf-8 with surrogateescape, so that a
    path's bytes are said as they were read."""
    for fd in (0, 1, 2):
        mode: int | None
        try:
            mode = fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE
        except OSError:
            mode = None  # closed
        if mode is None or (fd and mode == os.O_RDONLY):
            null = os.open(os.devnull, os.O_RDWR)
            if null != fd:
                os.dup2(null, fd)
                os.close(null)
            os.set_inheritable(fd, True)
    for name, fd in (("stdout", 1), ("stderr", 2)):
        stream = getattr(sys, name)
        if stream is None:
            setattr(sys, name, open(fd, "w", encoding=ENC, errors=ERRS, closefd=False))
        else:
            stream.reconfigure(encoding=ENC, errors=ERRS)


class _Ended(KeyboardInterrupt):
    """A signal, args[0], that ends the process once what it unwinds is tidied up. Python lets a program that
    it runs end first, as at a Ctrl-C."""


@contextlib.contextmanager
def tidied() -> Iterator[None]:
    """A Ctrl-C, a TERM or a HUP in here unwinds the code, so that what is half made is removed on the way,
    with no second one heeded; then the process ends by it, with nothing said. One that was ignored as
    asb started stays so."""
    def end(n: int, _: FrameType | None) -> None:
        for x in was:
            signal.signal(x, signal.SIG_IGN)
        raise _Ended(n)
    was = {n: h for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if (h := signal.getsignal(n)) != signal.SIG_IGN}
    for n in was:
        signal.signal(n, end)
    try:
        yield
    except _Ended as e:
        sys.stderr.flush()
        signal.signal(e.args[0], signal.SIG_DFL)
        signal.raise_signal(e.args[0])
    finally:
        for n, h in was.items():
            signal.signal(n, h)


def say(text: str) -> None:
    """TEXT, a block of lines, to stderr, so that nothing in it acts on a terminal; its line breaks and tabs are its own. Flushed: a child the caller starts next writes after it, as in the engine."""
    from .terminal import visible

    print(visible(text), end="", file=sys.stderr, flush=True)


def msg(text: str, own: bool = False) -> None:
    """`agent-sandbox: TEXT` on stderr: one line, and what does not print in it is shown, whoever gave it. OWN: TEXT has been shown, and what does not print in it is asb's, a colour: the review's line."""
    from .terminal import shown

    print("agent-sandbox: %s" % (text if own else shown(text)), file=sys.stderr, flush=True)


def read_text(path: StrPath) -> str:
    """PATH's text exactly as its bytes are: no newline translation (a lone CR stays a
    character, as the shell's tools read it), a byte not UTF-8 kept as a surrogate."""
    with open(path, "rb") as fh:
        return fh.read().decode(ENC, ERRS)


def lines(text: str, sep: str = "\n") -> list[str]:
    """TEXT's lines as a shell loop reads them from a pipe or a file: a last line with no
    SEP is one, and a SEP at the end starts none."""
    return text.removesuffix(sep).split(sep) if text else []


def line_end(text: str) -> str:
    """TEXT's kind of line end (#534): "\r\n" when a line of it ends in CR LF, anywhere,
    else "\n". One file, one kind: what asb saves takes it (one_line_end)."""
    return "\r\n" if "\r\n" in text else "\n"


def one_line_end(text: str) -> str:
    """TEXT with every line ending in its kind of line end (line_end): a text with a CRLF
    line end anywhere has every LF made CRLF; any other is as it is. A last line with no
    newline stays so. What the dot-file's writers save (_as_dotfile_write's rule)."""
    return re.sub(r"(?<!\r)\n", "\r\n", text) if line_end(text) == "\r\n" else text


def read_lines(path: StrPath, sep: str = "\n") -> list[str]:
    """PATH's lines (lines() of read_text()), each as its bytes are."""
    return lines(read_text(path), sep)


def tilde(path: str, home: str) -> str:
    """PATH with HOME written `~`, for a reader (_as_tilde)."""
    if path == home:
        return "~"
    if path.startswith(home + "/"):
        return "~" + path[len(home):]
    return path


def sha256_file(path: StrPath) -> str:
    """The SHA-256 of the file at PATH, in hex. A file that cannot be read raises its
    OSError: the caller decides what that means (T85)."""
    import hashlib  # here and below: the engine's first question, at every launch, needs none

    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def sha256_text(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode(ENC, ERRS)).hexdigest()


def state_dir(env: Mapping[str, str]) -> str:
    """The engine's per-user state directory (_as_state_dir)."""
    at = (env.get("XDG_STATE_HOME") or env.get("HOME", "") + "/.local/state") + "/agent-sandbox"
    return plain(at) if at.startswith("/") else at


def session_base(env: Mapping[str, str]) -> str:
    """The directory in which a launch keeps its session, beside the others that have the same environment, as the proxy finds it too: the variable's, else the one of this login's, else /tmp's (_as_session_base)."""
    if at := env.get("AGENT_SANDBOX_SESSION_BASE", ""):
        return plain(os.path.join(os.getcwd(), at))
    top = env.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    return "%s/agent-sandbox.%d" % (plain(top) if os.path.isdir(top) and os.access(top, os.W_OK) else "/tmp", os.getuid())


def utf8_locale(env: Mapping[str, str]) -> bool:
    for k in ("LC_ALL", "LC_CTYPE", "LANG"):
        v = env.get(k)
        if v:
            return v.lower().replace("-", "").endswith("utf8")
    return False


class Engine:
    """The call back into the engine (D1, #504): a question a bash module still owns,
    asked of the engine by its internal verb, `ENGINE __query INVOKED NAME ARG...`. The
    engine answers with fields on stdout, each ended by a NUL, and says its module's own
    messages on stderr, as when bash called the function; the status is the function's."""

    def __init__(self, path: str, invoked: str, env: Mapping[str, str]) -> None:
        self.path, self.invoked, self.env = path, invoked, env
        self.asked: list[str] = []

    def ask(self, name: str, *args: str, env: Mapping[str, str] | None = None, quiet: bool = False) -> tuple[int, list[str]]:
        """(status, fields) of the query NAME with ARGS; ENV adds to the environment; QUIET:
        its messages not said (the engine's `2>/dev/null`)."""
        import subprocess

        from .external import process

        full = dict(self.env)
        full.update(env or {})
        self.asked.append(name)
        p = process.run([self.path, "__query", self.invoked, name, *args], full, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL if quiet else None)
        fields = p.stdout.decode(ENC, ERRS).split("\0")
        return p.returncode, fields[:-1] if fields[-1] == "" else fields
