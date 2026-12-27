"""A role's keeper, as its store has it on record: the process that holds the role's sandbox, and what is joined into it.
Each is named by its PID and the time it started, so that another process with that PID is not taken for it.

The keeper is bash's, and so is this rule (_as_keeper_live, _as_proc_is), until Stage 6: tests/python/test_stores.py holds the two to the
same records."""

from __future__ import annotations

import os
from collections.abc import Sequence

from . import files


def runs(pid: str, start: str) -> bool:
    """Is PID still the process that started at START, in the kernel's ticks?"""
    try:
        with open("/proc/%s/stat" % pid, "rb") as fh:  # the name in it may have spaces and `)`: what follows the last one
            return fh.read().rpartition(b")")[2].split()[19:20] == [start.encode()]
    except (OSError, ValueError):  # no such process; no name of a file
        return False


def _record(path: str) -> Sequence[str]:
    """The words of the one line at PATH; none of a line that does not end."""
    line, end, _ = files.read_if_regular(path, 4096).decode("ascii", "replace").partition("\n")
    return line.split() if end else ()


def live(store: str) -> Sequence[str] | None:
    """The PIDs of the supervisor, of the payload and of the sandbox's init, where that is on record, of the keeper of STORE; None: none runs."""
    f = _record(store + "/keeper/id")
    return f[:6:2] if len(f) >= 4 and runs(*f[:2]) and runs(*f[2:4]) else None


def joined(store: str) -> int:
    """How many are joined into it."""
    d = store + "/keeper/joined"
    return sum(len(f) >= 2 and runs(*f[:2]) for f in (_record(os.path.join(d, n)) for n in files.listed(d)))
