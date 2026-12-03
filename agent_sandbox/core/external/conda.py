"""What --init needs of conda: an environment cloned. The tool is chosen here: under the
sandbox base, agent-sandbox's micromamba under its conda root; else the host's conda."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping

from . import process


def tool(sandbox: tuple[str, str] | None) -> str:
    """The program clone() runs, by name, for a message."""
    return "micromamba" if sandbox else "conda"


def clone(src: str, prefix: str, env: Mapping[str, str], sandbox: tuple[str, str] | None = None) -> bool:
    """The environment SRC (a name or a prefix) cloned at PREFIX; True when made. SANDBOX,
    the sandbox base's (ROOT, MICROMAMBA'S BIN DIRECTORY): micromamba under that root;
    else conda ($CONDA_EXE, else conda on PATH). The tool's output goes nowhere, its
    errors to stderr."""
    if sandbox:
        root, mmbin = sandbox
        argv = [mmbin + "/micromamba", "create", "-q", "-y", "-r", root, "--clone", src, "-p", prefix]
    else:
        argv = [env.get("CONDA_EXE") or "conda", "create", "-q", "-y", "--clone", src, "-p", prefix]
    return process.run(argv, env, stdout=subprocess.DEVNULL).returncode == 0
