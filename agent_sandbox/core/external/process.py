"""The one runner of an external program, and where it is looked for.

One that is named by a word is looked for in the entries of PATH that are absolute, as core/which.py looks for an agent; where none has it, there is no such program."""

from __future__ import annotations

import errno
import os
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from typing import Any


def places(word: str, path: str) -> Iterator[str]:
    """Each executable file WORD in the absolute entries of PATH, in their order."""
    for d in path.split(":"):
        f = os.path.join(d, word)
        if os.path.isabs(d) and os.path.isfile(f) and os.access(f, os.X_OK):
            yield f


def run(argv: Sequence[str], env: Mapping[str, str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
    """ARGV run in the environment ENV (subprocess.run's KW: stdout, stderr, ...), its
    CompletedProcess. What was said before it is flushed first, so that the program's own
    output comes after it, as in the engine. OSError: there is no such program."""
    program = argv[0] if "/" in argv[0] else next(places(argv[0], env.get("PATH", os.defpath)), "")
    if not program:
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), argv[0])
    sys.stdout.flush()
    sys.stderr.flush()
    return subprocess.run(argv, executable=program, env=env, **kw)


def status(p: subprocess.CompletedProcess[bytes]) -> int:
    """P's exit status as a shell says it: 128 and the signal's number for one that a signal ended."""
    return p.returncode if p.returncode >= 0 else 128 - p.returncode
