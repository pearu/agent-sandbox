"""Which profiles have an agent that asb can run here, and which of them is the default: the agent of a role
verb, or of --login, that names none (#6). A profile that asb installs the agent of counts,
installed or not; one chosen by --profile alone does not, nor one that is broken."""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Mapping

from . import module, profiles, read_text, tilde
from .contract import Contract
from .external import profile
from .which import there


@dataclasses.dataclass(frozen=True, slots=True)
class Runnable:
    """The profiles that asb CAN run the agent of; the OTHERS that a command picks, whose agent is not there; and the
    BROKEN, each with what was found of it. By name, in order. SET is the default agent that the user set, as FILE has
    it, or empty; and UNREAD, why that file cannot be read. REFUSED: those of the broken that would be in CAN, but for their file."""

    can: tuple[str, ...]
    others: tuple[str, ...]
    broken: tuple[tuple[str, str], ...]
    file: str
    set: str = ""
    unread: str = ""
    refused: tuple[str, ...] = ()

    @property
    def default(self) -> str:
        """The only one; of several, the one that is set; or ""."""
        return self.can[0] if len(self.can) == 1 else self.set if self.set in self.can else ""

    @property
    def looked_at(self) -> str:
        """The default for a line that looks at what runs, or stops it, which goes on by a file that is refused: of all, or else of those that can run."""
        return dataclasses.replace(self, can=(*self.can, *self.refused), refused=()).default or self.default

    @property
    def found_broken(self) -> str:
        """The broken ones, each with what was found."""
        return "; ".join("%s, whose %s" % x for x in self.broken)

    def none_because(self, lead: str, named: str = "") -> str:
        """Why there is no default, and how to name an agent instead: with NAMED, or after LEAD, the
        command line so far."""
        broken = "; broken: " + self.found_broken if self.broken else ""
        how = named or "%s AGENT or --profile NAME" % lead
        set_it = lead.split(" ")[0] + " --set-default-agent AGENT"
        if len(self.can) > 1:
            can = " ".join(self.can) + broken
            if self.unread:
                return "the default agent cannot be read (%s: %s), of those asb can run (%s): set it again, %s, or name one, %s" % (self.file, self.unread, can, set_it, how)
            if self.set:
                return "the default agent '%s' (%s) is not one asb can run here (%s): set another, %s, or name one, %s" % (self.set, self.file, can, set_it, how)
            return "there are several agents asb can run (%s) and no default is set: set it, %s, or name one, %s" % (can, set_it, how)
        if named:
            return "there is no agent asb can run here (installed: %s%s): install one, or name one, %s" % (" ".join(self.others) or "none", broken, named)
        if self.others:
            return ("none installed has an agent asb installs or its command on PATH (installed: %s%s): install the agent, or name its binary by path: "
                    "%s /path/to/AGENT (with --profile NAME before a path whose name is not a profile's)" % (" ".join(self.others), broken, lead))
        return "none installed is picked by its command (only ones chosen by --profile alone, if any%s): name one, %s --profile NAME" % (broken, lead)


def runnable(directory: str, engine: str, environ: Mapping[str, str]) -> Runnable:
    """Those of the profiles in DIRECTORY. ENGINE, asb's own file, which is never an agent."""
    can: list[str] = []
    others: list[str] = []
    bad: list[tuple[str, str]] = []
    refused: list[str] = []
    for name in profiles.names(directory):
        c = profiles.contract_of(directory, name, environ)
        if found := broken(c, environ):
            bad.append((name, found))
            if c.refused and not c.by_name_only and there(c, engine, environ):
                refused.append(name)
        elif not c.by_name_only:
            (can if there(c, engine, environ) else others).append(name)
    file = default_file(environ)
    chosen, unread = "", ""
    if os.path.lexists(file) and not os.path.isfile(file):
        unread = "it is not a file"
    else:
        try:
            chosen = _first_word(read_text(file))
        except FileNotFoundError:
            pass
        except OSError as e:
            unread = e.strerror or str(e)
    return Runnable(tuple(can), tuple(others), tuple(bad), tilde(file, environ["HOME"]), chosen, unread, tuple(refused))


def default_file(environ: Mapping[str, str]) -> str:
    """Where the default agent is set: a line, the profile's name."""
    return environ["HOME"] + "/.config/agent-sandbox/default-agent"


def _first_word(text: str) -> str:
    return (text.split("\n")[0].split() or [""])[0]


def broken(c: Contract, environ: Mapping[str, str]) -> str:
    """What is wrong with a profile that no launch can use; "" where nothing is. Its script and its module are read, and not run."""
    if c.refused:
        return "file is refused: " + c.refused.removeprefix("profile '%s': " % c.name).removesuffix(".")  # a part of a sentence
    try:
        module.compiled(c.directory)
    except Exception:
        return module.FILE + " is not Python"
    return "" if profile.is_bash(environ, c.directory) else "profile.sh is not bash"
