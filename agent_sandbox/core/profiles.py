"""The installed profiles: which there are, which one a word names, and what one's own files say. A
profile is a directory with a readable profile.sh; its name is a word of a to z, digits, `_` and
`-`, and not `agent`, which is a section of every project's file (#355).

THE BASE that a profile's file names is judged here, for every line that reads the file: what becomes a read-write bind is no place that a sandbox is never given."""

from __future__ import annotations

import dataclasses
import os
import re
from collections.abc import Mapping

from . import conda, contract, files, read_text, session_base, state_dir
from .contract import Contract
from .protected import Guard

_NAME = re.compile(r"(?!agent\Z)[a-z][a-z0-9_-]*")


def names(directory: str) -> list[str]:
    """Those in DIRECTORY, by code point."""
    return [n for n in files.listed(directory) if named(directory, n)]


def named(directory: str, word: str) -> str | None:
    """The one that WORD names, a command's word: its last component; None: none that is in DIRECTORY."""
    name = os.path.basename(word.rstrip("/"))
    return name if _NAME.fullmatch(name) and os.access(os.path.join(directory, name, "profile.sh"), os.R_OK) else None


def contract_of(directory: str, name: str, environ: Mapping[str, str]) -> Contract:
    """What the files of the profile NAME say; one that cannot be read says nothing."""
    own = os.path.join(directory, name)

    def text(file: str) -> str:
        try:
            return read_text(os.path.join(own, file))
        except OSError:
            return ""
    return judged(contract.read(name, own, text("agent-sandbox"), text("versions"), environ["HOME"], environ), environ)


def judged(c: Contract, environ: Mapping[str, str]) -> Contract:
    """C; refused where its base, by its name or by where it leads, is the root, the home, above it, or a protected place, in one or around one."""
    base = c.base
    guard = Guard(environ["HOME"], state_dir(environ), conda.placed(environ)[0], sessions=session_base(environ))
    why = guard.shown(base.path, "read-write") if base.path else ""
    if not why:
        return c
    return dataclasses.replace(c, refused=c.refused or "profile '%s': %s/agent-sandbox: refusing [agent] base '%s'%s%s" % (c.name, c.directory, base.path, " (from %s)" % base.variable if base.moved else "", why))
