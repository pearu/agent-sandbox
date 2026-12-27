"""The one runner of an external program."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Mapping, Sequence
from typing import Any


def run(argv: Sequence[str], env: Mapping[str, str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
    """ARGV run in the environment ENV (subprocess.run's KW: stdout, stderr, ...), its
    CompletedProcess. What was said before it is flushed first, so that the program's own
    output comes after it, as in the engine."""
    sys.stdout.flush()
    sys.stderr.flush()
    return subprocess.run(argv, env=env, **kw)


def status(p: subprocess.CompletedProcess[bytes]) -> int:
    """P's exit status as a shell says it: 128 and the signal's number for one that a signal ended."""
    return p.returncode if p.returncode >= 0 else 128 - p.returncode
