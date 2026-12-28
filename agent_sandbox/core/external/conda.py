"""conda, run: where its base is, and an environment cloned."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping

from .. import ENC, ERRS
from . import process


def base(program: str, env: Mapping[str, str]) -> str:
    """The base that PROGRAM, a conda or a mamba, says is its own; "" where it says none, or is not there."""
    try:
        p = process.run([program, "info", "--base"], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return ""
    return "" if p.returncode else p.stdout.decode(ENC, ERRS).rstrip("\n")


def clone(program: str, src: str, prefix: str, env: Mapping[str, str], root: str = "") -> bool:
    """The environment SRC (a name or a prefix) cloned at PREFIX by PROGRAM, a conda, or a micromamba
    whose ROOT is given; True when made. The program's output goes nowhere, its errors to stderr."""
    argv = [program, "create", "-q", "-y", *(["-r", root] if root else []), "--clone", src, "-p", prefix]
    return process.run(argv, env, stdout=subprocess.DEVNULL).returncode == 0
