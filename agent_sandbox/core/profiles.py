"""The installed profiles: which there are, which one a word names, and what one's own files say. A
profile is a directory with a readable profile.sh; its name is a word of a to z, digits, `_` and
`-`, and not `agent`, which is a section of every project's file (#355)."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

from . import contract, files, read_text
from .contract import Contract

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
    return contract.read(name, own, text("agent-sandbox"), text("versions"), environ["HOME"], environ)
