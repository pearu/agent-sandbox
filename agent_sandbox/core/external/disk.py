"""What asb asks of the host's own file tools: how much a directory takes, and that it goes, however deep a sandbox has made it and
whatever modes it gave."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping

from .. import ENC, ERRS
from . import process


def size(path: str, env: Mapping[str, str]) -> str:
    """What PATH takes on the disk, as `du -h` says it; "?" where that says nothing."""
    p = process.run(["du", "-sh", "--", path], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).split("\t")[0] or "?"


def open_up(path: str, env: Mapping[str, str]) -> None:
    """Each directory of the tree PATH is made its owner's to read and write; what cannot be is remove's to say."""
    process.run(["chmod", "-R", "u+rwX", "--", path], env, stderr=subprocess.DEVNULL)


def remove(path: str, env: Mapping[str, str]) -> str:
    """The tree PATH is removed; "", or why some of it stays, in rm's first word on it."""
    p = process.run(["rm", "-rf", "--", path], {**env, "LC_ALL": "C"}, stderr=subprocess.PIPE)
    if p.returncode == 0 and not os.path.lexists(path):
        return ""
    return p.stderr.decode(ENC, ERRS).split("\n")[0].rpartition(": ")[2] or "rm failed"
