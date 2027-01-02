"""WHAT THE AGENT IS STARTED WITH (#504, Stage 5a): the words of a session, and its files, by its profile's module; and a sentence for each thing that the project's file asks of the session and the agent is not given.

Asked by all that start one: a launch (mounted.py), a session that joins (joined.py), and --preset none (entry.py). It is a function of values: it makes nothing, and reads only what the module asks for of the user's. Its files are `laid` once nothing is left that could refuse."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence

from ..core import Refused, files
from ..core.agent import BASE, DEFAULT, ROLE, Level, Levels
from ..core.connect import Of
from ..core.contract import Contract
from ..core.module import module
from ..core.questions import Session, Words
from . import prepared
from .given import Handed

# why a session is given no briefing
NO_SANDBOX, OFF, NONE_TO_JOIN = "--preset none gives its agent no briefing", "the briefing is off", "the running role has no briefing to join"


def words(c: Contract, asked: Session, levels: Levels, why: str = "") -> Words:
    """For the session that is ASKED of under the profile C, whose LEVELS are as they were said, and not yet in ASKED. WHY it has no briefing, where it has none. Refused: it is not to start."""
    m, said = module(c), []

    def given(name: str, what: str, x: Level) -> str:
        if x.value in ("", BASE):
            return ""
        lacks = "role '%s': its %s %s (%s) is not applied: profile '%s' " % (asked.role, what, x.value, x.whence, c.name)
        if name not in m.levels:
            if x.where not in (ROLE, DEFAULT):  # a default that nobody wrote is no news of a profile that takes none
                said.append(lacks + "has no way to give its agent one")
            return ""
        if name == "auto-compact" and not asked.briefing:  # where it travels
            said.append(lacks + "gives it in the briefing's settings, and " + why)
        return x.value
    asked = asked._replace(effort=given("effort", "effort level", levels.effort), auto_compact=given("auto-compact", "auto-compact value", levels.auto_compact))
    if asked.rules and not asked.briefing and why != NO_SANDBOX:  # which goes by no file of the project's but for its levels
        said.append(".agent-sandbox [permissions]: not passed to the agent -- they travel with the briefing, which is off")
    x = m.session(asked)
    return x._replace(said=(*said, *x.said))


def session(of: Of, role: str, h: Handed, arguments: Sequence[str], native: bool, briefing: str = "", directory: str = "") -> Session:
    """That of ROLE, by what is handed of its line, H, with the agent's own ARGUMENTS. The BRIEFING and the DIRECTORY of its own files, each as the sandbox has it, "" where it is given none."""
    x = h.starts
    return Session(role, of.project, of.guard.home, tuple(arguments), lambda path: prepared.content(path, of.guard), briefing, directory, x.told, x.levels.context_plan.value.removesuffix("%"), x.levels.context_rescue.value,
                   start=x.start, section=h.section, rules=tuple(r.value for r in h.reach.rules), native=native, served=x.served, approved=x.approved)


def given(c: Contract, asked: Session, levels: Levels, why: str, say: Callable[[bool, str], None]) -> Words:
    """`words`, and what there is to SAY of them is said: always, or with --verbose alone."""
    x = words(c, asked, levels, why)
    if levels.auto_compact.value not in ("", BASE) and "auto-compact" in module(c).levels:
        say(False, "auto-compact: %s (%s)" % (levels.auto_compact.value, levels.auto_compact.whence))
    for text in x.said:
        say(True, text)
    return x


def laid(x: Words, c: Contract, directory: str) -> None:
    """The files of X, and its copies of the profile's own, are in DIRECTORY, the session's, each new and the user's alone. Refused: one cannot be."""
    at = directory
    try:
        new = dict(x.files)
        for name in x.copies:
            at = c.directory + "/" + name
            with open(at, "rb") as fh:
                new[name] = fh.read()
        for name, data in new.items():
            at = directory + "/" + name
            os.makedirs(os.path.dirname(at), 0o700, exist_ok=True)
            files.own(at, data)
    except OSError as e:
        raise Refused(1, "briefing: %s could not be %s: %s. Refusing to launch" % (at, "written" if at.startswith(directory + "/") else "read", e.strerror)) from e
