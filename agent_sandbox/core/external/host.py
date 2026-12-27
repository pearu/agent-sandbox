"""What asb asks of the host it runs on."""

from __future__ import annotations

import os
import pathlib
import subprocess
from collections.abc import Mapping

from . import process


def platform(env: Mapping[str, str]) -> str:
    """This host's ARCH-LIBC (docs/profiles.md): the machine, then `musl` where the C library is that, else
    `gnu`; by a vendor's own test (claude.ai/install.sh): /lib/libc.musl-*, or ldd naming musl."""
    libc = "musl" if any(pathlib.Path("/lib").glob("libc.musl-*")) or b"musl" in _ldd(env) else "gnu"
    return "%s-%s" % (os.uname().machine, libc)


def _ldd(env: Mapping[str, str]) -> bytes:
    try:
        return process.run(["ldd", "/bin/ls"], env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
    except OSError:
        return b""
