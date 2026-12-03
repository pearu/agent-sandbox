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
