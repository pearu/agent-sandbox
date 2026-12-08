"""What every module of the package calls (the engine's `core` section): the message, the
paths, the state directory, a file's hash, and the call into the engine for what a bash
module still owns.

Text is bytes on the way out: a path may hold any byte, so it is read with
surrogateescape and written back as the same bytes, never as an escape."""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from typing import TextIO

from .external import process

# a path, as text or as a pathlib.Path: what open() and os's functions take
type StrPath = str | os.PathLike[str]

ENC = "utf-8"
ERRS = "surrogateescape"


class Refused(Exception):
    """A refusal, its messages said by whoever catches it, then its BODY (text said as it
    is: the lines a message introduces), and the status the verb exits with: nothing past
    it is done."""

    def __init__(self, status: int, *messages: str, body: str = "") -> None:
        super().__init__(status)
        self.status, self.messages, self.body = status, messages, body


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


# CHANGE PLANNED (the restructuring of init; the user's note 4): say and msg become
# print(..., file=sys.stderr, flush=True), with stdout and stderr reconfigured once at
# the entry point (encoding utf-8, errors surrogateescape) so that a path's bytes round-
# trip. That changes behaviour where a stream is closed (fd 1 closed: None has no
# reconfigure) or not set up first (a surrogate printed as an escape), and the
# self-check and usage writes with it; it waits for the restructuring's entry point.
def _write(stream: TextIO, text: str) -> None:
    """TEXT, as the bytes it was read from, to STREAM (sys.stderr or sys.stdout), flushed:
    a child the caller starts next writes after it, as in the engine."""
    stream.flush()
    stream.buffer.write(text.encode(ENC, ERRS))
    stream.buffer.flush()


def say(text: str) -> None:
    """TEXT to stderr as it is: the lines --init prints beside its messages."""
    _write(sys.stderr, text)


def msg(text: str) -> None:
    """`agent-sandbox: TEXT` on stderr, as the engine's _as_msg prints it outside the
    review's capture."""
    say("agent-sandbox: %s\n" % text)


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


# DEPRECATED (the user's ruling, T65): the restructuring of init resolves an
# unexpected path -- unreadable, a directory, a link -- where the path is first met, so
# that this is `hashlib.file_digest` on a file known to be readable, with no "" for a
# failure; a purpose file that cannot be read then no longer passes as unchanged (the
# prior state). Until then "" stands for "cannot be read", as the engine's
# _as_sha256_file printed nothing.
def deprecated_sha256_file(path: StrPath) -> str:
    """The SHA-256 of the file at PATH, in hex; "" when it cannot be read."""
    try:
        with open(path, "rb") as fh:
            return hashlib.file_digest(fh, "sha256").hexdigest()
    except OSError:
        return ""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode(ENC, ERRS)).hexdigest()


def state_dir(env: Mapping[str, str]) -> str:
    """The engine's per-user state directory (_as_state_dir)."""
    return (env.get("XDG_STATE_HOME") or env.get("HOME", "") + "/.local/state") + "/agent-sandbox"


def path_slug(path: str, env: Mapping[str, str] = os.environ) -> str:
    """A directory name for PATH in the state directory (_as_path_slug): each character but
    a letter, a digit or `-` made a `-` -- each byte of one, in a locale that is not UTF-8,
    as the shell's pattern has it -- and a long one cut, with its hash."""
    units = path if _utf8_locale(env) else path.encode(ENC, ERRS).decode("latin-1")
    conv = re.sub(r"[^A-Za-z0-9-]", "-", units)
    if len(conv) <= 200:
        return conv
    return "%s-%s" % (conv[:200], sha256_text(path)[:16])


_BACKSLASHED = set(" \t\n'\"\\|&;()<>!{}*[]?^$`,")


def _utf8_locale(env: Mapping[str, str]) -> bool:
    for k in ("LC_ALL", "LC_CTYPE", "LANG"):
        v = env.get(k)
        if v:
            return v.lower().replace("-", "").endswith("utf8")
    return False


# DEPRECATED (the user's ruling, T65): the restructuring of init replaces this with
# `shlex.quote`, whose quoting differs from bash's `printf %q`: the messages that show a
# quoted word change, and their tests with them; run.invoked and the basename fallback in
# checks.running's message are then quoted as the rest. Until then it quotes as the
# engine's printf %q did (its callers are messages only).
def deprecated_shell_quote(word: str, env: Mapping[str, str] = os.environ) -> str:
    """WORD quoted as bash's `printf %q` quotes it: '' when empty; $'...' with escapes when
    it holds a character the locale cannot print; else a backslash before each character
    special to the shell (and before a leading `~` or `#`)."""
    if word == "":
        return "''"
    utf8 = _utf8_locale(env)

    def printable(c: str) -> bool:
        if utf8 and not ("\udc80" <= c <= "\udcff"):
            return c.isprintable() or c == " "
        return " " <= c <= "~"

    if not all(printable(c) for c in word):
        out: list[str] = []
        named = {"\a": "\\a", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t",
                 "\v": "\\v", "\\": "\\\\", "'": "\\'", "\x1b": "\\E"}
        for c in word:
            if c in named:
                out.append(named[c])
            elif printable(c):
                out.append(c)
            else:
                for b in c.encode(ENC, ERRS):
                    out.append("\\%03o" % b)
        return "$'" + "".join(out) + "'"
    out = []
    for i, c in enumerate(word):
        if c in _BACKSLASHED or (i == 0 and c in "~#"):
            out.append("\\" + c)
        else:
            out.append(c)
    return "".join(out)


class Engine:
    """The call back into the engine (D1, #504): a question a bash module still owns,
    asked of the engine by its internal verb, `ENGINE __query INVOKED NAME ARG...`. The
    engine answers with fields on stdout, each ended by a NUL, and says its module's own
    messages on stderr, as when bash called the function; the status is the function's.
    stdin is inherited, so a question that asks the user (the review) asks on this
    terminal, unless the query is given a text to read there (STDIN)."""

    def __init__(self, path: str, invoked: str, env: Mapping[str, str]) -> None:
        self.path, self.invoked, self.env = path, invoked, env
        self.asked: list[str] = []

    def ask(self, name: str, *args: str, env: Mapping[str, str] | None = None, quiet: bool = False,
            stdin: str | None = None) -> tuple[int, list[str]]:
        """(status, fields) of the query NAME with ARGS; ENV adds to the environment; QUIET:
        its messages not said (the engine's `2>/dev/null`); STDIN: a text the query reads on
        its standard input, as its bytes were read (None: this process's own)."""
        full = dict(self.env)
        full.update(env or {})
        self.asked.append(name)
        feed = {} if stdin is None else {"input": stdin.encode(ENC, ERRS)}
        p = process.run([self.path, "__query", self.invoked, name, *args], full, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL if quiet else None, **feed)
        fields = p.stdout.decode(ENC, ERRS).split("\0")
        return p.returncode, fields[:-1] if fields[-1] == "" else fields
