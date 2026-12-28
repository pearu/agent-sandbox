"""WHAT EACH CHANNEL AND PATH IS GIVEN, for a line of asb (#504, Stage 5a). So far what --check says of it: the lines of [connect] that change nothing. The engine still finds the rest."""

from __future__ import annotations

import collections
from collections.abc import Iterator, Mapping

from ..core.connect import Bad, Declared, Of, declared
from ..core.contract import Channel
from ..core.line import Line
from ..core.policy import Entry, Policy, View

LADDER = {"isolated": "own", "inherit": "copy-on-write", "shared": "read-write", "native": "read-write"}  # each preset's mode, for a channel of which the profile says no other


def preset(x: Line, view: View | None, environ: Mapping[str, str]) -> str:
    """The word that holds: the line X's, else the environment's, else that of the file, else `inherit`."""
    e = view.one("sandbox", "preset") if view else None
    return x.last("--preset") or environ.get("AGENT_SANDBOX_PRESET", "") or (e.value if e else "") or "inherit"


def rung(c: Channel, preset: str) -> str:
    """The mode of the channel C under PRESET, which no line has moved."""
    return dict(c.modes).get(preset, LADDER[preset])


def idle(p: Policy, of: Of, preset: str) -> Iterator[str]:
    """The lines of [connect] in the file P that change nothing: one that a later line of its section replaces, for whichever role; and, for the role that OF has, the only one of a channel, where it
    says what PRESET gives that channel."""
    def read(e: Entry) -> Declared | None:
        try:
            return declared(e.value, of)
        except Bad:
            return None
    lines = [(e, d) for e in p.everyone().many("connect") if (d := read(e))]
    before: dict[tuple[str, str], str] = {}
    for e, d in lines:
        said = "%s = %s" % (d.written, e.value.partition("=")[2].strip())
        if at := before.get((e.glob, d.key)):
            yield "%s %s: set twice; the earlier '%s' never applies" % (_at(e), d.written, at)
        before[e.glob, d.key] = said
    view = p.for_role(of.role)
    holds = view.many("connect")
    times = collections.Counter(d.key for e, d in lines if e in holds)
    shared = [e.value for e in view.many("share-memory")] == ["all"]  # which moves `projects`
    for e, d in lines:
        c = next((c for c in of.contract.channels if c.name == d.key and c.paths), None)
        if c and e in holds and times[d.key] == 1 and not (d.source or d.scope) and d.mode == rung(c, preset) and not (shared and c.name == "projects"):
            yield "%s %s = %s: already preset %s's rung for %s; the line does nothing" % (_at(e), d.key, d.mode, preset, d.key)


def _at(e: Entry) -> str:
    return "[connect]" if e.glob == "*" else "[connect:%s]" % e.glob
