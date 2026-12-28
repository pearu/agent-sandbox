"""Text helpers for every module of the package, and what is left there of the shell's
ways. T88 (#504) replaced the rest with the standard library's: a quoted word is
shlex.quote's, or $'...' with its control characters shown (quote); a path's name and
parent are pathlib's; a template's words split as str.split splits them; a list is sorted
by code point; a directory is listed (files.listed); "the first" of several is the
file's, the template's or the instance number's.

What stays, and why:
- BLANKS: the blanks of a line of .agent-sandbox, at its edges and inside a name, in every
  locale; S and SPACE: the ASCII ones, on which --init squeezes a line (envs._squeezed), not
  on str.split's: a no-break space or U+3000 stays inside a word, as in a path the file names;
- IFS and awk_fields: the fields of .asb/init.sums, whose lines the engine's awk wrote and
  read (purpose.py), until #504's last stage;
- fnmatch and _glob_re: bash's [[ == ]] patterns, which a launch matches the file's role
  globs with, until Stage 5a (D3);
- collated: `sort`'s order for the list of the shipped models (init._models) alone, since the
  engine says that list too (D2);
- realpath_s: a leading `//` read as `/`, as the engine's `realpath -m -s` reads it, where
  os.path.normpath keeps it;
- and_list, indented and quote: a message's small pieces, not the shell's."""

from __future__ import annotations

import functools
import locale
import os
import re
import shlex
import string
from collections.abc import Callable, Iterable, Sequence

from . import ENC, ERRS
from .terminal import shown

SPACE = " \t\n\v\f\r"  # [[:space:]] in the C locale

# The blanks of a line of .agent-sandbox, in every locale (#504, the user's word of 561): SPACE,
# and the blanks a UTF-8 locale's [[:space:]] has besides, the ideographic space U+3000 among
# them; not the no-break ones (U+00A0, U+2007, U+202F), which are text there too.
BLANKS = SPACE + "\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2008\u2009\u200a\u2028\u2029\u205f\u3000"


S = "[ \t\n\v\f\r]"


IFS = " \t\n"  # the shell's default IFS: what awk's default FS splits on


def awk_fields(line: str) -> list[str]:
    """LINE's fields as awk's default FS has them: runs of space, tab and newline."""
    return re.findall("[^%s]+" % IFS, line)


def fnmatch(name: str, pattern: str) -> bool:
    """bash's [[ NAME == PATTERN ]] with PATTERN a glob: *, ?, [...]. Not its extended
    patterns, @(a|b) and the like, which bash matches there and this reads as characters."""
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


def collated(words: Iterable[str]) -> list[str]:
    """WORDS in `sort`'s order (the locale's collation, as the shell's sort and globs have
    it): init._models' alone, the list the engine says too (D2; every other list is by code
    point, T88)."""
    return sorted(words, key=_collate_key())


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
    """LINES as a block that a message introduces, each on a line of its own, indented, and shown: it may have what a file or a directory of the host's has."""
    return "".join("    %s\n" % shown(x) for x in lines)
