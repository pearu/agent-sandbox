"""WHAT A ROLE IS STARTED AND WATCHED WITH, for a line of asb (#504, Stage 5a): its first turn, the files that it keeps of its context and of its asking, its inbox, and its session's summary line.

ONE LINE OF A KEY HOLDS for the role, the last that is said for it; an empty one is none. In [briefing], `{role}` is the role's name. Each names A PATH IN THE PROJECT: relative to it, and with no `..`.

A FILE THAT THE ROLE KEEPS is one that it writes through to the project, by what launch/given.py gives the file's own place, and that of the file beside it."""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from typing import NamedTuple

from ..core import ENC, ERRS, Refused
from ..core.connect import PROJECT, Of
from ..core.policy import View
from ..core.text import BLANKS, realpath_s
from ..core.values import project_path, under
from .given import Given, source_of

MOST = 65536  # bytes of a text that a turn is told
INSIDE = "/run/agent-sandbox"  # where the role has its briefing, and the directory of its summary line
SUMMARY = INSIDE + "/summary/line"
NO_PATH, MISSING = "is not a path in the project", "is not there"


class Start(NamedTuple):
    """The first turn's file as WRITTEN, and its TEXT; or WHY a launch is refused for it: NO_PATH, MISSING, or what it says of the file. With neither, it is not read: it goes with the briefing, which is off."""

    written: str
    text: str = ""
    why: str = ""


class Kept(NamedTuple):
    """A file that the role keeps, as WRITTEN, "" for none, and its PATH; or WHY it is not kept."""

    written: str = ""
    path: str = ""
    why: str = ""


class Told(NamedTuple):
    start: Start | None = None
    context: Kept = Kept()
    asking: Kept = Kept()
    inbox: str = ""
    summary: str = ""


def told(view: View | None, of: Of, each: Mapping[str, Given], briefing: bool, turn: str = "", starts: bool = True) -> Told:
    """For the role that OF has, by VIEW, the file in force for it, and what EACH place is given. BRIEFING: is it on? TURN: for one of --serve's or --summarize's own, AGENT_SANDBOX_SERVE_TURN. The first turn's file
    is read where the line STARTS a session, or is --check."""
    def said(section: str, key: str) -> str:
        e = view.one(section, key) if view else None
        return e.value if e else ""
    start, context, asking = (said("briefing", key).replace("{role}", of.role) for key in ("start", "context", "asking"))
    inbox = said("serve", "watch")
    return Told(
        None if not start or not starts or turn else first_turn(of.project, start) if briefing else Start(start),
        kept("context", context, of, each, ".level") if turn != "summarize" else Kept(),  # whose session is not the role's
        kept("asking", asking, of, each),
        inbox if project_path(inbox) and not turn else "",  # there, the loop is what watches
        SUMMARY if briefing else "")


def first_turn(project: str, written: str) -> Start:
    """The text of the file WRITTEN in PROJECT: all of one regular file that is in it, by one opening."""
    if not project_path(written):
        return Start(written, why=NO_PATH)
    path = project + "/" + written
    try:
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)  # which reads nothing, and waits for nobody
        try:
            real, mode = os.readlink("/proc/self/fd/%d" % fd), os.fstat(fd).st_mode
            if not under(real, os.path.realpath(project)):
                return Start(written, why="the file %s is %s, not a file in the project; not reading it" % (path, real))
            if not stat.S_ISREG(mode):
                return Start(written, why="%s is not a regular file; not reading it" % path)
            with open("/proc/self/fd/%d" % fd, "rb") as fh:
                raw = fh.read(MOST + 1)
        finally:
            os.close(fd)
    except (FileNotFoundError, NotADirectoryError):
        return Start(written, why=MISSING)
    except OSError as e:
        return Start(written, why="the file %s could not be read: %s" % (path, e.strerror))
    if len(raw) > MOST:
        return Start(written, why="the file %s is over 64 KiB; not sending it" % path)
    if any(b < 32 and b not in b"\t\n" or b == 127 for b in raw):
        return Start(written, why="the file %s has control characters; not sending it" % path)
    text = raw.decode(ENC, ERRS).rstrip("\n")
    return Start(written, text) if text.strip(BLANKS) else Start(written, why="the file %s is empty" % path)


def refusal(s: Start, role: str, invoked: str) -> Refused:
    """Of a launch that starts a session, for S, which has no text."""
    if s.why == MISSING:
        return Refused(1, "role '%s' starts with the text of '%s' ([briefing] start), which does not exist. Refusing rather than starting the role without its first turn: create it, or drop the line, then %s --trust." % (role, s.written, invoked))
    if s.why == NO_PATH:
        return Refused(1, "role '%s': [briefing] start '%s' is not a path in the project (relative to it, no '..'). Refusing: fix the line, then %s --trust." % (role, s.written, invoked))
    return Refused(1, "[briefing] start: " + s.why)


def kept(key: str, written: str, of: Of, each: Mapping[str, Given], beside: str = "") -> Kept:
    """The file of KEY in [briefing], and the one that is made BESIDE it, by the end of its name. Each is written by a rename: so what counts is where its directory leads, and not a link of its own name; and one that a line gives by itself is none, as it is bound by itself."""
    if not written:
        return Kept()
    what = "[briefing] %s '%s'" % (key, written)
    if not project_path(written):
        return Kept(written, why=what + " is not a path in the project (relative to it, no '..')")
    path, project = realpath_s(of.project, written), os.path.realpath(of.project)
    real = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
    if not under(os.path.dirname(real), project):
        return Kept(written, why="%s leads to %s, which is not in the project" % (what, real))
    for end in dict.fromkeys(("", beside)):
        for file in dict.fromkeys((path + end, real + end)):
            place, g = _place(file, each)
            if g.mode == "read-write" and not g.source and place != file:
                continue
            has = "which has a line of its own, and nothing is renamed over such a file" if g.mode == "read-write" and not g.source else "which this role has %s, not read-write" % g.mode if not g.source else "which shows this role '%s', not the project's own" % source_of(g, of.guard.home)
            return Kept(written, why="%s%s, %s" % (what, " is in %s/" % os.path.relpath(os.path.dirname(file), project) if place != file else ": '%s%s'" % (written, end) if end else "", has))
    return Kept(written, path)


def _place(file: str, each: Mapping[str, Given]) -> tuple[str, Given]:
    """The innermost place that FILE is at or in, and what is given there: a path that is declared, or the project."""
    return max(((k, g) for k, g in each.items() if "/" in k and under(file, k)), key=lambda x: len(x[0]), default=(PROJECT, each[PROJECT]))
