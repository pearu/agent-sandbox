"""The bubblewrap of this host: where it is, and whether asb can make a sandbox with it.

0.12.0 is the floor, as asb has one way to start a sandbox, for that one: it fixes CVE-2026-87766, whose shape is the mount points that a sandbox makes in the agent's own directories."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Mapping

from .. import ENC, ERRS, Refused
from . import process

_NEEDED = [0, 12]


def found(env: Mapping[str, str]) -> str:
    """Its path. Refused: this host has none."""
    path = next(process.places("bwrap", env.get("PATH", os.defpath)), "")
    if not path:
        raise Refused(127, "bwrap not found on PATH")
    return path


def checked(env: Mapping[str, str]) -> str:
    """The same. Refused too: it is an older one, or says no version, as nothing vouches for that. The version is the last word of its first line."""
    path = found(env)
    said = process.run([path, "--version"], env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode(ENC, ERRS)
    version = said.split("\n")[0].rpartition(" ")[2]
    if re.fullmatch(r"[0-9]+(\.[0-9]+)*", version) and [int(n) for n in version.split(".")] >= _NEEDED:
        return path
    raise Refused(1, "bubblewrap %s (%s) is below 0.12.0, which agent-sandbox needs (it fixes CVE-2026-87766); refusing to launch." % (version, path) if version else
                  "bwrap --version (%s) names no version; agent-sandbox needs bubblewrap 0.12.0 or newer (it fixes CVE-2026-87766); refusing to launch." % path,
                  "  On Ubuntu: ./install.sh --rebuild-bwrap (Ubuntu's own 0.12.0-1 source, rebuilt locally); elsewhere see docs/troubleshooting.md, 'bubblewrap older than 0.12.0'.")
