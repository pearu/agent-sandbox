"""WHAT A PROFILE'S MODULE IS ASKED WITH (#504, Stage 5a), and how it refuses: the one module of the package that a profile's `profile.py` may import. Values, and nothing that acts.

The functions that it may have are core/module.py's, and docs/profiles.md says each."""

from __future__ import annotations

from typing import NamedTuple

from . import Refused as Refused

INFO, WARNING, REFUSED = "info", "warning", "refused"  # of a note of the review: a launch refuses what the last is said of


class Told(NamedTuple):
    """What the session of a role is watched by, each a path or "": its INBOX, the line of its SUMMARY, the file of its CONTEXT, and that of its ASKING."""

    inbox: str = ""
    summary: str = ""
    context: str = ""
    asking: str = ""


class Line(NamedTuple):
    """A line that runs something in a sandbox: is it --exec's, a command of the caller's own; the COMMAND by which it or the project's file named the agent, "" for none; and the agent's ARGUMENTS, or all the words of the caller's command."""

    exec: bool = False
    command: str = ""
    arguments: tuple[str, ...] = ()
