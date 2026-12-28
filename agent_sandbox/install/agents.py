"""What install.sh reports of the agents (#6; T108): for each installed profile what `asb NAME` runs, by the rules of core/which.py and
core/runnable.py, and which agent is the default. install.sh asks once, prints the lines and has the question to the user.

THE ANSWER, `agents PROFILES ENGINE`: records of two fields on stdout, each field ended by a NUL. `ok`, `warn` and `info`, a line of the report with its
mark, in their order; `ask`, a name that the default may be, where one is to be chosen; `named`, a profile whose command is a name: its NAME, `asb` where asb
installs its agent, else `-`, and the command, with tabs between; and last `end`, without which there is no answer."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator, Mapping

from ..core import ENC, ERRS, profiles
from ..core.contract import Contract
from ..core.runnable import Runnable, broken, default_file, runnable
from ..core.terminal import shown
from ..core.which import OLDER, UNTESTED, NotInstalled, installed, on_path, there, version_said

type Record = tuple[str, str]


def of_profile(c: Contract, engine: str, environ: Mapping[str, str]) -> Iterator[Record]:
    """The profile C's. ENGINE, asb's own file, which is no agent."""
    name, command = c.name, c.command
    if found := broken(c, environ):
        yield "warn", "%s: its %s" % (name, found)
    elif "/" in command:
        if not there(c, engine, environ):
            yield "warn", "%s: its agent, %s, is not there as an executable file" % (name, command)
        elif command.startswith(c.directory + "/"):
            yield "ok", "%s: its agent ships with the profile (%s)" % (name, os.path.basename(command))
        else:
            yield "ok", "%s: its agent is %s" % (name, command)
    elif c.recipe.kind:
        yield _installed(c, environ)
        yield "named", "%s\tasb\t%s" % (name, command)
    elif not command:
        yield "info", "%s: names no command; asb runs it by path only (asb --profile %s /path/to/it)" % (name, name)
    else:
        path = on_path(command, environ.get("PATH", ""), engine)[0]
        if path:
            yield "ok", "%s: `%s` is %s" % (name, command, path)
        else:
            yield "warn", "%s: `%s` is not on PATH" % (name, command)
            yield "info", "Install it, then re-run. asb runs it once `%s` is on PATH (or: asb --profile %s /path/to/it)." % (command, name)
        yield "named", "%s\t-\t%s" % (name, command)


def _installed(c: Contract, environ: Mapping[str, str]) -> Record:
    """The version that a launch runs, against the pin. An install that is there and damaged is refused by a launch, not offered."""
    try:
        version = os.path.basename(installed(c, "asb", environ).directory)
    except NotInstalled as e:
        return "warn", "%s: not installed; asb --install %s%s" % (c.name, c.name, ", or it is offered at the first launch" if e.absent else "")
    if version == c.versions.pin:
        return "ok", "%s %s, the pin" % (c.name, version)
    said, why = version_said(c, version)
    if why == OLDER:
        return "warn", "%s %s, pinned %s: asb --install %s moves to the pin" % (c.name, version, c.versions.pin, c.name)
    if why == UNTESTED and c.versions.known:
        return "warn", "%s: once the live tests pass with it, it goes into profiles/%s/versions (tests/live/README.md)" % (said, c.name)
    return "ok", said if c.versions.known else "%s %s" % (c.name, version)


def of_default(r: Runnable, file: str) -> Iterator[Record]:
    """The default agent, which FILE sets."""
    another = "asb --set-default-agent AGENT"
    if r.unread:
        yield "warn", "the default agent cannot be read (%s: %s); set it again: %s" % (file, r.unread, another)
    elif r.set and r.set in r.can:
        yield "ok", "the default agent is %s (%s); change it: %s" % (r.set, file, another)
    elif r.set:
        yield "warn", "the default agent '%s' (%s) is not one asb can run here (%s); set another: %s" % (r.set, file, " ".join(r.can) or "none", another)
    elif r.default:
        yield "ok", "the default agent is %s, the only one asb can run here" % r.default
    else:
        yield from (("ask", name) for name in r.can)


def report(directory: str, engine: str, environ: Mapping[str, str]) -> Iterator[Record]:
    """Of the profiles in DIRECTORY, by name."""
    for name in profiles.names(directory):
        yield from of_profile(profiles.contract_of(directory, name, environ), engine, environ)
    yield from of_default(runnable(directory, engine, environ), default_file(environ))


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    directory, engine = argv
    out = [(kind, shown(text) if kind in ("ok", "warn", "info") else text) for kind, text in report(directory, engine, environ)] + [("end", "")]  # whole, or none of it
    sys.stdout.buffer.write("".join(kind + "\0" + text + "\0" for kind, text in out).encode(ENC, ERRS))
    return 0
