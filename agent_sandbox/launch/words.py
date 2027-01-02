"""WHAT THE AGENT IS STARTED WITH (#504, Stage 5a): the words of a session, and its files, by its profile's module; and a sentence for each thing that the project's file asks of the session and the agent is not given.

A function of values: it makes nothing, and reads only what the module asks for of the user's. NO LINE ASKS IT YET: the engine's bash composes the words, by the profile's script, until a launch and a join take them from here."""

from __future__ import annotations

from ..core.agent import BASE, DEFAULT, ROLE, Level, Levels
from ..core.contract import Contract
from ..core.module import module
from ..core.questions import Session, Words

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
