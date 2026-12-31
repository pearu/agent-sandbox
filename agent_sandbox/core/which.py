"""Which file is the agent that a word names (#6, #151), for whoever runs one or asks if it could: a path is
what it names. A name, for a profile whose agent asb installs, is the version that asb made current,

    <state>/PROFILE/install/current -> VERSION, a directory beside it

and PATH is not read for it. For any other profile a name is looked up on PATH, as a shell would, but for what
is the project's: an entry that is not an absolute path is searched from the project's directory, whose
files are no place to take the agent from. And how a version is said."""

from __future__ import annotations

import dataclasses
import os
import re
from collections.abc import Mapping

from . import Refused, msg, state_dir, tilde
from .contract import VERSION, Contract
from .external import process
from .values import under

EVERY_ROLE = "*"  # WHOSE a word is, where no role is named: the launch's one


@dataclasses.dataclass(frozen=True, slots=True)
class Agent:
    """An agent's binary, PATH, with every link followed; and the DIRECTORY of its version, where asb installed it."""

    path: str
    directory: str = ""


class NotInstalled(Refused):
    """asb installs the agent of PROFILE and has not: ABSENT, there is no `current` at all; or WHY its install
    is none."""

    def __init__(self, profile: str, invoked: str, why: str = "") -> None:
        super().__init__(1, "%s is not installed for agent-sandbox%s: install it, %s --install %s" % (profile, why and " (%s)" % why, invoked, profile))
        self.absent = not why


def binary(word: str, c: Contract, whose: str, engine: str, invoked: str, environ: Mapping[str, str]) -> Agent:
    """The agent that WORD names under the profile C. WHOSE, for the refusal to say how it is named: "", the line's own word;
    a role, whose agent it is; or EVERY_ROLE. ENGINE, asb's own file; INVOKED, the name it was called by."""
    if "/" in word:
        if not _executable(word):
            raise Refused(1, "'%s' is not an executable file" % word)
        return Agent(os.path.realpath(word))
    if c.recipe.kind:
        if word not in (c.name, c.program):
            raise Refused(1, "'%s' is not profile %s's command, and %s runs the agent asb installs (%s --install %s), never one from PATH; "
                             "run another binary by its path: %s --profile %s /path/to/%s" % (word, c.name, c.name, invoked, c.name, invoked, c.name, word))
        return installed(c, invoked, environ)
    if not word:
        raise Refused(1, "profile '%s' names no command to run ([agent] command in %s/agent-sandbox); name its agent's binary: %s --profile %s /path/to/AGENT" % (
            c.name, c.directory, invoked, c.name))
    found, passed = on_path(word, environ.get("PATH", ""), engine)
    if passed:
        msg("note: %s is agent-sandbox itself, not the agent; passing over it" % passed)
    if not found:
        how = "binary: %s --profile %s /path/to/%s" % (invoked, c.name, word)
        if whose == EVERY_ROLE:
            how = "binary: --agent /path/to/%s, or in .agent-sandbox, [agent] command = /path/to/%s" % (word, word)
        elif whose:
            how = "binary for role '%s': --agent %s=/path/to/%s, or in .agent-sandbox, [agent:%s] command = /path/to/%s" % (whose, whose, word, whose, word)
        raise Refused(1, "no '%s' on PATH to run. Install the agent, or name its %s" % (word, how))
    return Agent(found)


def there(c: Contract, engine: str, environ: Mapping[str, str]) -> bool:
    """Is the agent of C's own command one that asb can run here: it is there as binary() finds it, or asb installs it,
    installed or not?"""
    if c.recipe.kind:
        return True
    return _executable(c.command) if "/" in c.command else on_path(c.command, environ.get("PATH", ""), engine)[0] != ""


def on_path(word: str, path: str, engine: str) -> tuple[str, str]:
    """The first executable file WORD in PATH's directories, resolved, or ""; and the last one that was
    passed over, as it is asb itself, or ""."""
    passed = ""
    for f in process.places(word, path):
        if not _is_asb(os.path.realpath(f), engine):
            return os.path.realpath(f), passed
        passed = f
    return "", passed


def _is_asb(path: str, engine: str) -> bool:
    """Is PATH this ENGINE, or another copy of it: one of its name that defines its function?"""
    if path == engine:
        return True
    try:
        with open(path, "rb") as fh:
            return os.path.basename(path) == "agent-sandbox" and any(x.startswith(b"agent_sandbox()") for x in fh)
    except OSError:
        return False


def _executable(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def installed(c: Contract, invoked: str, environ: Mapping[str, str]) -> Agent:
    """The version of C's agent that is current. What `current` leads to is bound where the agent runs, so it is a
    version's own directory beside it, or it is refused."""
    home, current = environ["HOME"], "%s/%s/install/current" % (state_dir(environ), c.name)
    if not os.path.lexists(current):
        raise NotInstalled(c.name, invoked)
    shown = tilde(current, home)
    if not os.path.islink(current):
        raise NotInstalled(c.name, invoked, shown + " is not a symlink")
    version = os.readlink(current)
    if not VERSION.fullmatch(version):
        raise NotInstalled(c.name, invoked, "%s points at '%s', which is not a version beside it" % (shown, version))
    directory = os.path.join(os.path.dirname(current), version)
    if os.path.islink(directory) or not os.path.isdir(directory):
        raise NotInstalled(c.name, invoked, "%s points at %s, which is not there as a directory" % (shown, version))
    directory = os.path.realpath(directory)
    if not runs(directory, place(c)):
        raise NotInstalled(c.name, invoked, "%s has no executable %s" % (tilde(directory, home), place(c)))
    return Agent(os.path.join(directory, place(c)), directory)


def in_an_install(path: str, state: str) -> bool:
    """Is PATH, a real one, in what asb installed for some profile, below its STATE directory? No line gives a sandbox to write there."""
    top = os.path.realpath(state)
    return under(path, top) and path[len(top):].split("/")[2:3] == ["install"]


def place(c: Contract) -> str:
    """Where the binary of the agent that C's recipe installs is in a version's directory: a tarball's PATH;
    a file is named after the profile's command."""
    return c.recipe.path or c.program


def runs(directory: str, where: str) -> bool:
    """Is WHERE in DIRECTORY an executable file, and inside it once every link is followed?"""
    f = os.path.realpath(os.path.join(directory, where))
    return f.startswith(os.path.realpath(directory) + "/") and _executable(f)


UNTESTED, OLDER = "untested", "older"


def version_said(c: Contract, version: str) -> tuple[str, str]:
    """How VERSION of C's agent is said, and why it is said always: it is OLDER than the pin, which asb installs; or UNTESTED with asb, as the profile's table lacks it. "", where it is neither: the pin, and one
    that the table has and that is not older, with which nothing is wrong."""
    pin, untested = c.versions.pin, version not in c.versions.known
    if pin and _numbers(version) < _numbers(pin):
        return "%s, running %s%s, pinned %s" % (c.name, version, " (untested with asb)" if untested else "", pin), OLDER
    if untested:
        return "%s %s (untested with asb%s)" % (c.name, version, "; the pin is " + pin if pin else ""), UNTESTED
    return "%s %s%s" % (c.name, version, ", tested with asb (the pin is %s)" % pin if pin and version != pin else ""), ""


def _numbers(version: str) -> list[int]:
    """Those of VERSION, as the table's form has them, without what follows a `-` or a `+`."""
    return [int(n) for n in re.split("[-+]", version)[0].split(".")]
