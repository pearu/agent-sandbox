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
    """A line that runs something in a sandbox: is it --exec's, a command of the caller's own; the COMMAND by which it or the project's file named the agent, "" for none; and the agent's ARGUMENTS, or all the words of the caller's command."""

    exec: bool = False
    command: str = ""
    arguments: tuple[str, ...] = ()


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
    that, by where the file is, and why."""

    file: str = ""
    to: Callable[[bytes], bytes | None] = lambda text: None
    lacks: Callable[[str, str], str] = lambda at, why: why
