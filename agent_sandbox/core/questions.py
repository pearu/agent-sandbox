"""WHAT A PROFILE'S MODULE IS ASKED WITH (#504, Stage 5a), and how it refuses: the one module of the package that a profile's `profile.py` may import. Values, and nothing that acts.

The functions that it may have are core/module.py's, and docs/profiles.md says each."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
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
    """A line that runs something in a sandbox: is it --exec's, a command of the caller's own; the COMMAND by which it or the project's file named the agent, "" for none; the agent's ARGUMENTS, or all the words of the caller's command. JOINS: the role that runs already, by
    its name, where a session of the agent's joins one; that is known later than the rest, and asked by itself."""

    exec: bool = False
    command: str = ""
    arguments: tuple[str, ...] = ()
    joins: str = ""


class Linked(Exception):
    """A file is reached through a LINK, whose text is TO, that asb does not take for the user's: a sandbox can be given to write in its directory, or that is asb's own."""

    def __init__(self, link: str, to: str) -> None:
        super().__init__(link, to)
        self.link, self.to = link, to


class Asked(NamedTuple):
    """A launch of ROLE that starts a sandbox: the PROJECT and the HOME, real paths; the role's own DIRECTORY on the host, for what the profile makes; the NETWORK's mode, and the agent's PORTS, each `[ADDR:]PORT`; the SECTION of the project's file that has the
    profile's name, its keys and values; and the ACCOUNT's entry of the system's, its seven fields, none where it has none.

    Two things of the host are asked for. PROGRAM: where the program of a name is, every link followed, "" for nowhere, in the directories of PATH, or not by a second word that is false, and then in those that are named. CONTENT: that of a file of
    the user's or the system's, read by one opening, through no link that is not the user's: that is Linked; OSError: it is no file that can be read."""

    role: str
    project: str
    home: str
    directory: str
    network: str
    ports: tuple[str, ...]
    section: tuple[tuple[str, str], ...]
    account: tuple[str, ...]
    program: Callable[[str, Sequence[str], bool], str]
    content: Callable[[str], bytes]


class Runs(NamedTuple):
    """A program that a launch runs on the host, by its path and its words, ARGV: to MAKE a file, where that is not there, or each time, for "". What it REFUSES with where it fails, by what it said."""

    argv: tuple[str, ...]
    refuses: Callable[[str], str]
    makes: str = ""


class Launch(NamedTuple):
    """What a profile adds to a launch: FILES in the role's own directory, each by its path, made anew; then what RUNS there, in order; what is SHOWN inside, read-only, each path of the host's by the one that it has there; VARIABLES; and what is SAID."""

    files: Mapping[str, bytes] = {}
    runs: tuple[Runs, ...] = ()
    shown: Mapping[str, str] = {}
    variables: Mapping[str, str] = {}
    said: tuple[str, ...] = ()


class Change(NamedTuple):
    """What becomes of a FILE of the agent's own, by its path under the base, where the role has one of its own: TO gives its content after, by what it is, or None to leave it; ValueError: why it cannot. What is said where it cannot be changed: it LACKS
    that, by where the file is, and why. What is said once it is DONE, "" for nothing."""

    file: str = ""
    to: Callable[[bytes], bytes | None] = lambda text: None
    lacks: Callable[[str, str], str] = lambda at, why: why
    done: str = ""


class Session(NamedTuple):
    """A session of the agent's that starts, or joins the ROLE that runs, in the PROJECT, of the user's whose HOME it is, both real paths; the agent's own ARGUMENTS; and what is in a file of the user's, CONTENT, as Asked has it.

    The BRIEFING is where the sandbox has it inside, "" for a session that is given none; and the DIRECTORY where it has the files that are this session's own, which is the same but for one that joins.

    What the role is TOLD to keep or to watch, each a path or "", and the levels of its context file, PLAN and RESCUE, `-` or "" for never; its level of EFFORT and its AUTO_COMPACT, "" for none; the text that its first turn STARTs with; the SECTION of the
    project's file that has the profile's name, its keys and values; and the permission RULES of that file, in the agent's own words. Is the preset NATIVE, is this a turn that --serve has SERVED, and is the project's file APPROVED?"""

    role: str
    project: str
    home: str
    arguments: tuple[str, ...]
    content: Callable[[str], bytes]
    briefing: str = ""
    directory: str = ""
    told: Told = Told()
    plan: str = ""
    rescue: str = ""
    effort: str = ""
    auto_compact: str = ""
    start: str = ""
    section: tuple[tuple[str, str], ...] = ()
    rules: tuple[str, ...] = ()
    native: bool = False
    served: bool = False
    approved: bool = False


class Words(NamedTuple):
    """What the agent is started with for a Session: the words BEFORE its OWN, those, and the ones BEHIND them; the FILES of the session's directory, each by its path there; the profile's own files of which it has COPIES, each by its path beside the module,
    which is its path there; what is SAID; and the CHANGES of the role's own files before it starts, in their order."""

    before: tuple[str, ...] = ()
    own: tuple[str, ...] = ()
    behind: tuple[str, ...] = ()
    files: Mapping[str, bytes] = {}
    copies: tuple[str, ...] = ()
    said: tuple[str, ...] = ()
    changes: tuple[Change, ...] = ()
