"""--apply (#504, Stage 4a): lines added to a section of the project's .agent-sandbox, every
other byte of it kept -- so it is an edit of the file's text, at a place that core.document
finds, and never Document.text(), which lays the file out anew. The review is the gate, not
this: the lines are not checked beyond being there, and the engine (_as_apply) goes on to
the review, and to what follows it, until Stage 4c."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence

from .. import core
from ..core import Refused, files
from ..core.document import Document, Line, Section, squash
from ..core.policy import REMOTE, ROLE_SECTIONS, SECTIONS, Suffix
from ..core.syntax import extglob
from ..core.text import and_list

_HEADER = re.compile(r"\[([a-z][a-z0-9_-]*)(?::([^\[\]]+))?\]")


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`apply PROFILES PROJECT HEADER LINE...`: PROFILES, the profiles' directory. 0, with
    `nothing` on stdout when the section had every line; 2, refused; 1, not written."""
    profiles, project, head, *lines = argv
    try:
        if not add(project, head, lines, _installed(profiles), environ):
            print("nothing")
        return 0
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        return e.status


def _refused(why: str) -> Refused:
    return Refused(2, "--apply: " + why)


def _installed(d: str) -> list[str]:
    return [n for n in files.listed(d) if os.access(os.path.join(d, n, "profile.sh"), os.R_OK)]


def add(project: str, head: str, lines: Sequence[str], profiles: Sequence[str], environ: Mapping[str, str]) -> bool:
    """LINES added to the section HEAD of PROJECT's file, those it has not: was there
    any? Refused: 2, by the header, a line or the file as it is; 1, it could not be written."""
    path = os.path.join(project, ".agent-sandbox")
    text = files.read_dotfile(path, "apply")
    name = _section(head, profiles)
    doc = Document.parse(text or "")
    there = [s for s in doc.sections if s.header is not None and "[%s]" % s.name == head]
    new = _new(head, lines, [x.norm for s in there for x in s.items()])
    if not new:
        core.msg("nothing to add: %s has every line already." % head)
        return False
    if name in ROLE_SECTIONS and ":" in head and not any(_names_roles(s) for s in doc.sections):
        core.msg("warning — %s is this file's first role section: once there is one, a role name that matches no role section is refused, the default role's included (docs/config.md, Roles); [connect:*] keeps every name admitted." % head)
    begun: list[bool] = []
    try:
        files.write_checked(path, core.one_line_end(_spliced(text or "", there, head, [x.text for x in new])), environ,
                            lambda: begun.append(True))
    except OSError as e:
        if begun:  # write_checked has said what the file may be
            raise Refused(1) from e
        why = e.strerror or str(e)
        if e.filename and os.path.dirname(e.filename) != project:  # the private copy, in $TMPDIR
            why = "%s: %s" % (e.filename, why)
        raise Refused(1, "%s could not be written: %s; nothing was written" % (path, why)) from e
    if text is None:
        core.msg("created " + path)
    for x in new:  # once the file has them, never before a write that fails
        core.msg("added to %s: %s" % (head, x.norm))
    return True


def _section(head: str, profiles: Sequence[str]) -> str:
    """The name of the section HEAD, a header as a file has it; Refused (2) for none that a
    project's file takes."""
    m = _HEADER.fullmatch(head)
    if m is None or squash(head) != head:
        raise _refused("'%s' is not a section header -- [NAME] or [NAME:ROLE-GLOB], brackets included, quoted: --apply '[allow]' example.com" % head)
    name, suffix = m[1], m[2] or ""
    known = [n for n, g in SECTIONS.items() if not g.profiles_own]
    known += [p for p in profiles if p not in SECTIONS]
    if name not in known:
        raise _refused("[%s] is not a section of .agent-sandbox (sections: %s)" % (name, " ".join("[%s]" % n for n in known)))
    if name in SECTIONS and SECTIONS[name].suffix is Suffix.NAME:
        if not REMOTE.fullmatch(suffix):
            raise _refused("[remote] takes the remote's name, letters, digits, '-', '_' and '.': --apply '[remote:ALIAS]' 'allow = HOST ...'")
    elif suffix and name not in ROLE_SECTIONS:
        raise _refused("[%s] does not take a role suffix (%s do)" % (name, and_list(ROLE_SECTIONS)))
    elif why := extglob(suffix, head, "asb"):
        raise _refused(why)
    return name


def _names_roles(s: Section) -> bool:
    return s.base in ROLE_SECTIONS and s.name != s.base + ":" and ":" in s.name


def _new(head: str, lines: Sequence[str], have: list[str]) -> list[Line]:
    """Those of LINES that are not in HAVE, the section's own as they are read."""
    new = []
    for x in map(Line.read, lines):
        if not x.norm:
            raise _refused("an empty line; give each line as it would appear in the file")
        if x.is_owner:
            raise _refused("'%s' is a directive, which speaks about a section and is none of its lines; --apply adds lines only" % x.norm)
        if x.norm in have:
            core.msg("already in %s: %s" % (head, x.norm))
        else:
            new.append(x)
            have.append(x.norm)
    return new


def _spliced(text: str, there: Sequence[Section], head: str, new: Sequence[str]) -> str:
    """TEXT with the lines NEW after the last line of the last of the sections THERE that is
    not blank or a comment (a comment above the next header is that header's); with none
    there, a section HEAD at the end, an empty line before it. A last line with no newline
    gets one."""
    old = core.lines(text)
    if there:
        s = there[-1]
        at = max(x.number for x in (s.header, *s.owner, *s.items()) if x is not None)
        return "".join(x + "\n" for x in (*old[:at], *new, *old[at:]))
    gap = "\n" if old and squash(old[-1]) else ""
    return text + gap + "".join(x + "\n" for x in (head, *new))
