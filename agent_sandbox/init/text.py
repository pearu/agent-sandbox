"""How --init reads a line of a dot-file or a template, and the shell's ways with text
that its output keeps (a command substitution drops the newlines that end its text).

A header is read as the launch's parser reads it: the comment and the blanks around it
gone, `[...]` with no whitespace inside; and, written commented out (`# [conda:...]`), the
same after the `# `."""

import locale
import os
import re
import string

from .. import core

SPACE = " \t\n\v\f\r"  # [[:space:]] in the C locale
S = "[ \t\n\v\f\r]"

_KEY = re.compile(r"^%s*([^#%s=][^=]*[^=%s]|[^#%s=])%s*=" % (S, SPACE, SPACE, SPACE, S))


def lines(text):
    """TEXT's lines as a shell loop reads them from a pipe or a file: a last line with no
    newline is one, and a newline at the end starts none."""
    if text == "":
        return []
    if text.endswith("\n"):
        text = text[:-1]
    return text.split("\n")


def herestring(text):
    """TEXT's lines as `while read ... <<<"$TEXT"` reads them: the here-string's newline
    makes a last line even of an empty text."""
    return text.split("\n")


def subst(text):
    """$(...) of a command that printed TEXT: its newlines at the end dropped."""
    return text.rstrip("\n")


def piped(text, fn):
    """`"$(printf '%s' "$TEXT" | FILTER)"$'\\n'`: FN maps TEXT's lines to the filter's
    output lines; the result is as the render keeps it, with one newline at its end."""
    return subst("".join(x + "\n" for x in fn(lines(text)))) + "\n"


def header(line):
    """The section header LINE is, read as the parser reads it ("" if none): _init_hdrv."""
    x = line[2:] if line.startswith("# ") else line
    x = x.split("#", 1)[0].strip(SPACE)
    if x.startswith("[") and x.endswith("]") and len(x) >= 2:
        return re.sub(S, "", x)
    return ""


def headers(lns, active=False):
    """The headers among the lines LNS, in order (active: none commented out): _init_hdrs."""
    out = []
    for x in lns:
        if active and x.startswith("#"):
            continue
        h = header(x)
        if h:
            out.append(h)
    return out


def norm(line):
    """LINE as the parser reads it: no comment, no blanks around it (_init_norm)."""
    return line.split("#", 1)[0].strip(SPACE)


def key(line):
    """LINE's key, or "" for a comment, a blank or a list line (_init_key)."""
    m = _KEY.match(line)
    return m.group(1) if m else ""


def role_of(head):
    """(NAME, KIND) of a template's section header, KIND multi ({n}), group (-*) or single;
    (None, None) for a common section (_init_role_of)."""
    h = head.split("]", 1)[0]
    if h.startswith("["):
        h = h[1:]
    if ":" not in h:
        return None, None
    suf = h.split(":", 1)[1]
    if suf.endswith("-{n}"):
        out = "%s multi" % suf[:-4]
    elif suf.endswith("-*"):
        out = "%s group" % suf[:-2]
    else:
        out = "%s single" % suf
    return tuple(read_fields(out, 2))


_EXTGLOB = re.compile(r"[?*+@!]\(")


def no_extglob(glob, where):
    """Refused (1) when GLOB, a section header's role glob, has one of bash's extended
    patterns -- @( ), !( ), +( ), ?( ), *( ) -- which the engine's [[ == ]] matched and
    fnmatch does not: a deliberate difference from the bash (#504, T65), said where the
    header is read. WHERE names the header for the message."""
    if _EXTGLOB.search(glob):
        raise core.Refused(1, "--init: %s: the role glob '%s' uses an extended pattern (@( ), !( ), +( ), ?( ) or *( )), which --init does not support: write it with *, ? and [...]" % (where, glob))


IFS = " \t\n"  # the shell's default IFS: what `read` and awk's default FS split on


def read_fields(text, n):
    """`read -r V1 ... VN <<<"TEXT"` with the default IFS: TEXT split on runs of space,
    tab and newline, nothing else, into N fields, the last one the rest of the line ("" for
    a field the text lacks)."""
    parts = re.split("[%s]+" % IFS, text.strip(IFS), maxsplit=n - 1)
    return parts + [""] * (n - len(parts))


def awk_fields(line):
    """LINE's fields as awk's default FS has them: runs of space, tab and newline."""
    return re.findall("[^%s]+" % IFS, line)


def fnmatch(name, pattern):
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


def _char(t):
    """The character a bracket's [.c.], \\c or c names ("" for a name that is not one
    character)."""
    if t.startswith("[."):
        t = t[2:-2]
        return t if len(t) == 1 else ""
    return t[-1]


def _bracket(body):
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
        elif (lo := _char(m["lo"])) and (hi := _char(m["hi"])) and lo <= hi:
            out.append("%s-%s" % (re.escape(lo), re.escape(hi)))
    return "".join(out)


def _repl(m):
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


def _glob_re(p):
    """PATTERN, bash's glob, as a regular expression: * ? \\c and [...] with bash's
    bracket rules (! or ^, a leading ], ranges, [:class:], [=c=], [.c.]); a [ with no
    closing ] is a [. Not as bash, on patterns no role name or glob of one has: a class
    holds ASCII only (a UTF-8 locale's [:alpha:] has é); a named [.symbol.] is none; and a
    range ending in [ before :x:], =x=] or .x.], or in \\[ before .x.], where bash's two
    scans of a bracket disagree."""
    return _GLOB.sub(_repl, p)


_collate = None


def collated(words, unique=False):
    """WORDS in `sort`'s order (the locale's collation, as the shell's sort and globs have
    it), `sort -u` with UNIQUE."""
    global _collate
    if _collate is None:
        try:
            locale.setlocale(locale.LC_COLLATE, "")
            _collate = locale.strxfrm
        except locale.Error:
            _collate = str
        if locale.setlocale(locale.LC_COLLATE) in ("C", "POSIX"):
            _collate = lambda s: s.encode("utf-8", "surrogateescape")  # noqa: E731
    out = sorted(words, key=_collate)
    if unique:
        seen, kept = set(), []
        for w in out:
            k = _collate(w)
            if k not in seen:
                seen.add(k)
                kept.append(w)
        out = kept
    return out


def glob(pattern):
    """bash's glob of PATTERN (a directory part and a last part with * in it): the
    matches in the locale's order, none when nothing matches."""
    d, base = os.path.split(pattern)
    try:
        names = os.listdir(d or ".")
    except OSError:
        return []
    hits = [os.path.join(d, n) for n in names if not n.startswith(".") and fnmatch(n, base)]
    return collated(hits)


def basename(path):
    """`basename -- PATH`: its last component, trailing slashes ignored."""
    p = path.rstrip("/")
    if not p:
        return "/" if path else ""
    return p.rsplit("/", 1)[-1]


def dirname(path):
    """`dirname -- PATH`: `.` for a name without a slash."""
    p = path.rstrip("/")
    if "/" not in p:
        return "/" if path.startswith("/") else "."
    d = p.rsplit("/", 1)[0].rstrip("/")
    return d or "/"


MARK = re.compile(r"^# ---- (written|added) by asb --init (.*) ----$")


def mark_model(line):
    """The model a `# ---- written/added by asb --init MODEL ----` line names, or None."""
    m = MARK.match(line)
    return m.group(2) if m else None


def squeeze(text):
    """`tr -s '[:space:]' ' '`: every run of blanks one space."""
    return re.sub(S + "+", " ", text)




def bash_order(keys):
    """KEYS (in the order they were added) in the order bash lists an associative array's
    keys, `${!a[@]}`: its 1,024 buckets by FNV-1 hash, the newest first within one (bash
    5.2 and 5.3 alike). The engine's --init said the first of them where several applied;
    its port says the same one."""
    def fnv1(s):
        h = 2166136261
        for b in s.encode(core.ENC, core.ERRS):
            h = ((h * 16777619) & 0xFFFFFFFF) ^ b
        return h
    pos = {k: i for i, k in enumerate(keys)}
    return sorted(keys, key=lambda k: (fnv1(k) & 1023, -pos[k]))


def realpath_s(cwd, path):
    """`realpath -m -s -- PATH` in CWD: lexical (no link followed, a missing part fine), and
    a leading `//` read as `/`, as GNU realpath reads it (os.path.normpath keeps it)."""
    return "/" + os.path.normpath(os.path.join(cwd, path)).lstrip("/")
