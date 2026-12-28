"""--apply (#504, Stage 4a): lines added to a section of the project's .agent-sandbox, every
other byte of it kept -- so it is an edit of the file's text, at a place that core.document
finds, and never Document.text(), which lays the file out anew. The review is the gate, not
this, so that nobody retypes into a section by hand a line that a blocked role's briefing proposes: the
lines are not checked beyond being there, the review that --trust runs follows, and then
what comes next of an approved change (Stage 4c)."""

from __future__ import annotations

import dataclasses
import glob
import os
import re
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from .. import core
from ..core import Engine, Refused, approval, files
from ..core.approval import Content, Record
from ..core.document import Document, Line, Section, squash
from ..core.policy import REMOTE, ROLE_SECTIONS, SECTIONS, Suffix
from ..core.profiles import names
from ..core.syntax import extglob
from ..core.terminal import shown
from ..core.text import and_list, fnmatch

_HEADER = re.compile(r"\[([a-z][a-z0-9_-]*)(?::([^\[\]]+))?\]")


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`apply ENGINE INVOKED PROFILE WHOLE YES PROFILES SLUG PROJECT HEADER LINE...`: the lines added, then the review. PROFILE,
    the one that the line chose, or empty; WHOLE, `all` or empty; YES, `yes`, --yes's, or empty; PROFILES, the profiles' directory; SLUG, the project's name in the
    state directory, by the engine, which makes the stores. The review's
    status; 2, refused; 1, not written. `add PROFILES PROJECT HEADER LINE...`, for --setup-remote
    (until Stage 3b), which has its own words for what follows: added, 0, and no more."""
    verb, *words = argv
    try:
        if verb == "add":
            profiles, project, head, *lines = words
            add(project, head, lines, names(profiles), environ)
            return 0
        engine, invoked, profile, whole, yes, profiles, slug, project, head, *lines = words
        added = add(project, head, lines, names(profiles), environ)
        return _reviewed(Engine(engine, invoked, environ), slug, project, head, lines, added, profile, bool(whole), bool(yes), environ)
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        return e.status


def _reviewed(engine: Engine, slug: str, project: str, head: str, lines: Sequence[str], added: Edit | None, profile: str, whole: bool, yes: bool, environ: Mapping[str, str]) -> int:
    """The review of the file as it is now, and what follows it; its status. YES, --yes's, is for one content (_covered)."""
    home = environ["HOME"]
    if added is None and approval.approved(project, home):
        core.msg("this exact content is already approved.")
        return 0
    status = approval.review_written(engine, project, home, profile, whole, _covered(lines, added, project, home) if yes else "")
    if approval.approved(project, home):
        _follows(engine, slug, head, environ)
    return status


def _covered(lines: Sequence[str], added: Edit | None, project: str, home: str) -> str:
    """The digest of the one content that --yes answers for: the approved one, whole, with what was ADDED to its text; or, where there was no file and no approval, those lines alone. `-`: there is none, as
    where one of the LINES is not what the user read on the line: it has what does not print, a line break too, or begins another section."""
    if added is None or any(shown(x) != x or x.lstrip()[:1] == "[" for x in lines):
        return "-"
    record = Record(project, home)
    was = record.content() if added.before is not None else None if record.exists else Content("", {})
    return dataclasses.replace(was, text=added.now).digest if was and was.text == (added.before or "") else "-"


def _follows(engine: Engine, slug: str, head: str, environ: Mapping[str, str]) -> None:
    """What comes next of an approved change to the section HEAD: a remote's applies where it is set up, any
    other at a launch, and a role that runs keeps the policy it has."""
    suffix = head.strip("[]").partition(":")[2]
    if head.startswith("[remote:"):
        core.msg("then: %s --setup-remote %s" % (engine.invoked, suffix))
        return
    core.msg("the change applies at the next launch of %s." % ("the roles matching '%s'" % suffix if suffix else "every role"))
    keepers = glob.glob("%s/*/%s/*/keeper/id" % (glob.escape(core.state_dir(environ)), slug))
    stores = [x.removesuffix("/keeper/id") for x in sorted(keepers)]
    for x in engine.ask("keeper-live", *(x for x in stores if not suffix or fnmatch(os.path.basename(x), suffix)))[1]:
        profile, _, role = x.split("/")[-3:]
        core.msg("role '%s' is running: the change applies at the next keeper, once nothing is joined; end it first with: %s --role %s --shutdown %s" % (role, engine.invoked, role, profile))


def _refused(why: str) -> Refused:
    return Refused(2, "--apply: " + why)


class Edit(NamedTuple):
    """The file's text BEFORE, None where there was none, and NOW."""

    before: str | None
    now: str


def add(project: str, head: str, lines: Sequence[str], profiles: Sequence[str], environ: Mapping[str, str]) -> Edit | None:
    """LINES added to the section HEAD of PROJECT's file, those it has not; None: there was not
    any. Refused: 2, by the header, a line or the file as it is; 1, it could not be written."""
    path = os.path.join(project, ".agent-sandbox")
    text = files.read_dotfile(path, "apply")
    name = _section(head, profiles)
    doc = Document.parse(text or "")
    there = [s for s in doc.sections if s.header is not None and "[%s]" % s.name == head]
    new = _new(head, lines, [x.norm for s in there for x in s.items()])
    if not new:
        core.msg("nothing to add: %s has every line already." % head)
        return None
    if name in ROLE_SECTIONS and ":" in head and not any(_names_roles(s) for s in doc.sections):
        core.msg("warning — %s is this file's first role section: once there is one, a role name that matches no role section is refused, the default role's included (docs/config.md, Roles); [connect:*] keeps every name admitted." % head)
    begun: list[bool] = []
    now = core.one_line_end(_spliced(text or "", there, head, [x.text for x in new]))
    try:
        files.write_checked(path, now, environ, lambda: begun.append(True))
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
    return Edit(text, now)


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
        if x.norm in ("--yes", "--all"):
            raise _refused("'%s' is no line of the file; it stands before the section: asb --apply %s '[SECTION]' LINE..." % (x.norm, x.norm))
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
