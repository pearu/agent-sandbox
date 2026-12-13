"""The shell's ways with text, as the engine's bash and its tools have them, for every
module of the package: `read`'s and awk's fields, bash's [[ == ]] patterns and globs,
`sort`'s order, coreutils' basename, dirname and `realpath -m -s`, `tr -s`, the order of
an associative array's keys; and a message's small pieces (a list said in words, a quoted
word, an indented body). Moved from init/text.py (T65), with no change."""

from __future__ import annotations

import functools
import glob as _glob
import itertools
import locale
import os
import re
import shlex
import string
from collections.abc import Callable, Iterable, Sequence

from . import ENC, ERRS

SPACE = " \t\n\v\f\r"  # [[:space:]] in the C locale


S = "[ \t\n\v\f\r]"


IFS = " \t\n"  # the shell's default IFS: what `read` and awk's default FS split on


def read_fields(text: str, n: int) -> list[str]:
    """`read -r V1 ... VN <<<"TEXT"` with the default IFS: TEXT split on runs of space,
    tab and newline, nothing else, into N fields, the last one the rest of the line ("" for
    a field the text lacks)."""
    parts = re.split("[%s]+" % IFS, text.strip(IFS), maxsplit=n - 1)
    return parts + [""] * (n - len(parts))


def awk_fields(line: str) -> list[str]:
    """LINE's fields as awk's default FS has them: runs of space, tab and newline."""
    return re.findall("[^%s]+" % IFS, line)


def fnmatch(name: str, pattern: str) -> bool:
    """bash's [[ NAME == PATTERN ]] with PATTERN a glob: *, ?, [...]."""
    return re.fullmatch(_glob_re(pattern), name, re.S) is not None


# bash's [:class:]es, by name, in the C locale (ASCII)
_CLASSES = {
    "alnum": string.ascii_letters + string.digits, "alpha": string.ascii_letters,
    "blank": " \t", "cntrl": "".join(map(chr, range(32))) + "\x7f", "digit": string.digits,
    "graph": "".join(map(chr, range(33, 127))), "lower": string.ascii_lowercase,
    "print": "".join(map(chr, range(32, 127))), "punct": string.punctuation,
    "space": SPACE, "upper": string.ascii_uppercase, "xdigit": string.hexdigits,
    "word": string.ascii_letters + string.digits + "_", "ascii": "".join(map(chr, range(128))),
}


# A bracket's character: [.c.] (a ] may open its name), \c, or any but ]. The name in
# [:name:] and [=name=] has no ], so [[:] is the characters [ and :.
_CHAR = r"\[\. \]?+ [^]]*? \.\] | \\. | [^]]"


_GLOB = re.compile(rf"""
    (?P<star> \* [*?]*+ ) (?P<dead> \\ \Z )? | (?P<one> \? ) | \\ (?P<esc> . )
  | \[ (?P<neg> [!^]?+ ) (?P<body> \]?+ (?:
        \[: [^]]*? :\] | \[= [^]]*? =\] | (?:{_CHAR}) (?: - (?!\]) (?:{_CHAR}) )? )*+ ) \]
  | (?P<lit> . )
""", re.X | re.S)


_ITEM = re.compile(rf"""
    \[: (?P<cls> [^]]*? ) :\] | \[= (?P<eq> [^]]*? ) =\]
  | (?P<lo> \A\] | {_CHAR} ) (?: - (?!\]) (?P<hi> {_CHAR} ) )?
""", re.X | re.S)


def _char(t: str) -> str:
    """The character a bracket's [.c.], \\c or c names ("" for a name that is not one
    character)."""
    if t.startswith("[."):
        t = t[2:-2]
        return t if len(t) == 1 else ""
    return t[-1]


def _bracket(body: str) -> str:
    """A bracket's BODY as the inside of a regular expression's [...]: its characters,
    [=c=]s, ranges and [:class:]es. An unknown class, a range that runs backwards, and a
    named [.symbol.] add none."""
    out = []
    for m in _ITEM.finditer(body):
        if m["cls"] is not None:
            out.append(re.escape(_CLASSES.get(m["cls"], "")))
        elif m["eq"] is not None:
            out.append(re.escape(m["eq"]) if len(m["eq"]) == 1 else "")
        elif m["hi"] is None:
            out.append(re.escape(_char(m["lo"])))
        else:
            lo, hi = _char(m["lo"]), _char(m["hi"])
            if lo and hi and lo <= hi:
                out.append("%s-%s" % (re.escape(lo), re.escape(hi)))
    return "".join(out)


def _repl(m: re.Match[str]) -> str:
    if m["star"]:
        # bash's quirk: a pattern ending in * (and ?s) then a lone \ matches nothing
        return "(?!)" if m["dead"] else "".join(".*" if c == "*" else "." for c in m["star"])
    if m["one"]:
        return "."
    if m["body"] is not None:
        chars = _bracket(m["body"])
        if not chars:
            return "." if m["neg"] else "(?!)"
        return "[%s%s]" % ("^" if m["neg"] else "", chars)
    return re.escape(m["esc"] or m["lit"])


def _glob_re(p: str) -> str:
    """PATTERN, bash's glob, as a regular expression: * ? \\c and [...] with bash's
    bracket rules (! or ^, a leading ], ranges, [:class:], [=c=], [.c.]); a [ with no
    closing ] is a [. Not as bash, on patterns no role name or glob of one has: a class
    holds ASCII only (a UTF-8 locale's [:alpha:] has é); a named [.symbol.] is none; and a
    range ending in [ before :x:], =x=] or .x.], or in \\[ before .x.], where bash's two
    scans of a bracket disagree."""
    return _GLOB.sub(_repl, p)


# CHANGE PLANNED (the restructuring of init): a C.* locale (C.UTF-8) collates as bytes, as
# glibc's sort does there; strxfrm on a surrogate-escaped name orders by code point, so a
# non-UTF-8 byte sorts apart from `sort`'s place for it. Until then only C and POSIX are
# bytes, as the port had it.
@functools.cache
def _collate_key() -> Callable[[str], str | bytes]:
    """The key `sort` orders by in this locale (LC_COLLATE, read once)."""
    try:
        locale.setlocale(locale.LC_COLLATE, "")
        key = locale.strxfrm
    except locale.Error:
        key = str
    if locale.setlocale(locale.LC_COLLATE) in ("C", "POSIX"):
        return lambda s: s.encode(ENC, ERRS)
    return key


def collated(words: Iterable[str], unique: bool = False) -> list[str]:
    """WORDS in `sort`'s order (the locale's collation, as the shell's sort and globs have
    it), `sort -u` with UNIQUE."""
    key = _collate_key()
    out = sorted(words, key=key)
    return [next(g) for _, g in itertools.groupby(out, key)] if unique else out


def glob(pattern: str) -> list[str]:
    """bash's glob of PATTERN, a literal directory part and a last part of `*` or `-*`:
    the matches, dot-names not among them, in the locale's order; none when nothing
    matches."""
    d, base = os.path.split(pattern)
    # D is listed as it is, never read as a pattern (an escaped [ is one again, and its
    # parent would have to be listed); its slashes as given
    return collated([os.path.join(d, n) for n in _glob.glob(base, root_dir=d or ".")])


def basename(path: str) -> str:
    """`basename -- PATH`: its last component, trailing slashes ignored."""
    return os.path.basename(path.rstrip("/")) or path[:1]


def dirname(path: str) -> str:
    """`dirname -- PATH`: `.` for a name without a slash."""
    p = path.rstrip("/")
    if "/" not in p:
        return "/" if path.startswith("/") else "."
    return os.path.dirname(p).rstrip("/") or "/"


def squeeze(text: str) -> str:
    """`tr -s '[:space:]' ' '`: every run of blanks one space."""
    return re.sub(S + "+", " ", text)


def _fnv1(s: str) -> int:
    h = 2166136261
    for b in s.encode(ENC, ERRS):
        h = ((h * 16777619) & 0xFFFFFFFF) ^ b
    return h


def bash_order(keys: Sequence[str]) -> list[str]:
    """KEYS (in the order they were added) in the order bash lists an associative array's
    keys, `${!a[@]}`: its 1,024 buckets by FNV-1 hash, the newest first within one (bash
    5.2 and 5.3 alike). The engine's --init said the first of them where several applied;
    its port says the same one."""
    return sorted(reversed(keys), key=lambda k: _fnv1(k) & 1023)


def realpath_s(cwd: str, path: str) -> str:
    """`realpath -m -s -- PATH` in CWD: lexical (no link followed, a missing part fine), and
    a leading `//` read as `/`, as GNU realpath reads it (os.path.normpath keeps it)."""
    return "/" + os.path.normpath(os.path.join(cwd, path)).lstrip("/")


def and_list(xs: Sequence[str]) -> str:
    """XS said as a list: `a`, `a and b`, `a, b and c`."""
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


# a control character: C0, DEL and C1, and a byte 0x80-0x9f that is no UTF-8 (read with
# surrogateescape, it is written back as that byte, which a terminal reads as C1)
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\udc80-\udc9f]")
_NAMED = {"\a": "\\a", "\b": "\\b", "\t": "\\t", "\n": "\\n", "\v": "\\v", "\f": "\\f", "\r": "\\r",
          "\x1b": "\\E", "\\": "\\\\", "'": "\\'"}


def quote(word: str) -> str:
    """WORD quoted for a shell, as a message or a command to type shows it: shlex.quote's
    form; a word with a control character in it (_CONTROL) as $'...', each of those
    characters made visible (\\n, \\E, \\xHH for each of its bytes), so the terminal shows
    them instead of acting on them, and the command still gives the word."""
    if not _CONTROL.search(word):
        return shlex.quote(word)

    def visible(m: re.Match[str]) -> str:
        c = m[0]
        return _NAMED.get(c) or "".join("\\x%02x" % b for b in c.encode(ENC, ERRS))

    return "$'" + re.sub("[\\\\']|" + _CONTROL.pattern, visible, word) + "'"


def indented(lines: Iterable[str]) -> str:
    """LINES as a refusal's body: each on its own line, indented."""
    return "".join("    %s\n" % x for x in lines)
