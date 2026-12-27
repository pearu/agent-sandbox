"""Which file is the agent's binary. For now, of a version that asb installed: where it is in the
version's directory, and whether it is there (Stage 3c)."""

from __future__ import annotations

import os

from .contract import Contract


def place(c: Contract) -> str:
    """Where the binary of the agent that C's recipe installs is in a version's directory: a tarball's PATH;
    a file is named after the profile's command."""
    return c.install[1] if c.install[0] == "tar" else os.path.basename(c.command or c.name)


def runs(directory: str, where: str) -> bool:
    """Is WHERE in DIRECTORY an executable file, and inside it once every link is followed?"""
    top, f = os.path.realpath(directory), os.path.realpath(os.path.join(directory, where))
    return f.startswith(top + "/") and os.path.isfile(f) and os.access(f, os.X_OK)
