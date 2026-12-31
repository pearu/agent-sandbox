"""pasta, of passt, which gives a command a network namespace of its own and forwards that to the host."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence

from . import process


def command(program: str, reached: Sequence[str], published: Mapping[str, Sequence[str]], env: Mapping[str, str]) -> list[str]:
    """PROGRAM's words, before those of what it is to start. TCP ports alone are forwarded, and those alone that are named: from inside, the host's that are REACHED; from the host, those that are PUBLISHED at each address. What it would do by
    itself is to forward every port that is listened at, both ways.

    The namespace keeps the host's name: a passt of 2026 calls it `pasta-NAME` unless it is told, and one of 2024 has no option for that, and leaves the name alone."""
    named = b"--hostname" in process.run([program, "--help"], env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
    at = ["%s/%s" % (address, ",".join(ports)) for address, ports in published.items()] or ["none"]
    return [program, "--config-net", "--quiet", "-T", ",".join(reached) or "none", "-U", "none", *(w for x in at for w in ("-t", x)), "-u", "none", *(["--hostname", os.uname().nodename] if named else []), "--"]
