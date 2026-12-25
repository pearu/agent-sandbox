"""The syntax of the dot-file and of a model's template, read as the launch's parser
reads it (#504, T65: moved from init, with no change, for every module that reads them).

A header is read with the comment and the blanks around it gone, `[...]` with no
whitespace inside; one written commented out (`# [conda:...]`) is none (T83(b), Q3).
A role-suffixed header names a role (role_of), and a model's region is marked by its
`# ---- written/added by asb --init MODEL ----` lines (mark_model). A template's `#@ KEY =
VALUE` and `KEY = VALUE` lines are read as the engine's sed and grep read them."""

from __future__ import annotations

import re
from collections.abc import Iterable

from . import Refused
from .text import S, SPACE


def header(line: str) -> str:
    """The section header LINE is, read as the parser reads it ("" if none): _init_hdrv."""
    x = norm(line)
    return re.sub(S, "", x) if x[:1] == "[" and x[-1:] == "]" else ""


def headers(lns: Iterable[str], active: bool = False) -> list[str]:
    """The headers among the lines LNS, in order (active: none commented out): _init_hdrs."""
    if active:
        lns = [x for x in lns if not x.startswith("#")]
    return [h for h in map(header, lns) if h]


def norm(line: str) -> str:
    """LINE as the parser reads it: no comment, no blanks around it (_init_norm)."""
    return line.split("#", 1)[0].strip(SPACE)


def key(line: str) -> str:
    """LINE's key, or "" for a comment, a blank or a list line (_init_key): the text before
    its first `=`, blanks around it gone, when there is one and it begins with no `#`."""
    k, sep, _ = line.partition("=")
    k = k.strip(SPACE)
    return k if sep and k[:1] not in ("", "#") else ""


def role_of(head: str) -> tuple[str, str] | tuple[None, None]:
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
    name, kind = (out.split(maxsplit=1) + [""])[:2]  # the suffix's first word, then the rest
    return name, kind


_EXTGLOB = re.compile(r"[?*+@!]\(")


def extglob(glob: str, where: str, who: str) -> str:
    """Why GLOB, the role glob of the header WHERE, is refused, when it has one of bash's
    extended patterns; "" for one that has none. WHO refuses it."""
    if not _EXTGLOB.search(glob):
        return ""
    return "%s: the role glob '%s' uses an extended pattern (@( ), !( ), +( ), ?( ) or *( )), which %s does not support: write it with *, ? and [...]" % (where, glob, who)


def no_extglob(glob: str, where: str) -> None:
    """Refused (1) when GLOB, a section header's role glob, has one of bash's extended
    patterns -- @( ), !( ), +( ), ?( ), *( ) -- which the engine's [[ == ]] matched and
    fnmatch does not: a deliberate difference from the bash (#504, T65), said where the
    header is read. WHERE names the header for the message."""
    if why := extglob(glob, where, "--init"):
        raise Refused(1, "--init: " + why)


MARK = re.compile(r"^# ---- (written|added) by asb --init (.*) ----$")


# a template's line that puts the environment's prefix in a [conda...] section
ENVPATH_PREFIX = re.compile(r"^[ \t]*prefix[ \t]*=[ \t]*[{]envpath[}]")


def mark_model(line: str) -> str | None:
    """The model a `# ---- written/added by asb --init MODEL ----` line names, or None; a
    CR at its end, a CRLF line's, is read as none (#534), as rerun's _line_kinds reads it."""
    m = MARK.match(line.removesuffix("\r"))
    return m.group(2) if m else None


def value_pattern(text: str) -> str:
    """A value the template writes before {envdir}, as a pattern: {n} the instance's
    number, captured; {role} a role's name."""
    return re.escape(text).replace(re.escape("{n}"), "([0-9]+)").replace(re.escape("{role}"), "[a-z0-9-]+")


_HS = "[ \t\v\f\r]"  # [[:space:]] within one line


# CHANGE PLANNED (the restructuring of init): hash_value, key_value and first_value become
# one line-bound reader, value(body, name, hashed=False): no reader crosses a line (today
# `#@ inbox =` then a newline reads the next line), a value may be indented and ends at a
# blank, and an empty `NAME =` is absent in every one. No shipped model reads otherwise.
def hash_value(body: str, name: str) -> str | None:
    """BODY's first `#@ NAME = VALUE` line's VALUE, or None."""
    m = re.search(r"^#@%s*%s%s*=%s*(.*)" % (S, name, S, S), body, re.M)
    return m.group(1) if m else None


def key_value(body: str, name: str) -> str | None:
    """BODY's first `NAME = VALUE` line's VALUE (a word, at the line's start), or None."""
    m = re.search(r"^%s%s*=%s*([^%s#]+)" % (name, S, S, SPACE), body, re.M)
    return m.group(1) if m else None


def first_value(body: str, name: str) -> str:
    """`sed -n 's/^[[:space:]]*NAME[[:space:]]*=[[:space:]]*\\([^ #]*\\).*/\\1/p' | head -1`."""
    m = re.search(r"^%s*%s%s*=%s*([^ #\n]*)" % (_HS, name, _HS, _HS), body, re.M)
    return m.group(1) if m else ""


def clone_words(words: str) -> tuple[str, str, str]:
    """`#@ clone = TREE GITDIR BRANCH`'s words, split on blanks as str.split splits: the
    last the rest of the line, "" for a word the line lacks."""
    tree, gitdir, branch = (words.strip().split(maxsplit=2) + ["", "", ""])[:3]
    return tree, gitdir, branch
