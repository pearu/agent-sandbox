"""agent-sandbox's own Python package (#504).

It runs from asb's own Python environment (install.sh builds it, under
~/.local/share/agent-sandbox/python-env), never from the host's python3, and it is not
installed into that environment: the engine runs it by its path, from beside the engine
(the install's copy, or the checkout of a --dev install). It imports the standard library
only (tests/unit/python-env.bats reads every import).

Stage 1 of the readable-engine program has only this skeleton: the version and the
self-check that install.sh's deep check of the environment runs.
"""

from __future__ import annotations

import os
import sys
from typing import TextIO

# The oldest Python this package and the engine's Python run on. install.sh.in's
# PYENV_NEED and the engine's _AS_PY_NEED say the same (a test checks that they agree).
PYTHON_NEED = (3, 13)


def _version() -> str:
    """The release, from the VERSION file beside the package (the checkout's root, or the
    install's app directory); "unknown" without one."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "VERSION")
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip() or "unknown"
    except OSError:
        return "unknown"


__version__ = _version()


def self_check(out: TextIO | None = None, err: TextIO | None = None) -> int:
    """install.sh's deep check, from inside the environment: this Python is new enough,
    and runs isolated. Prints `python X.Y.Z` (install.sh records it) and the package's
    version; 0 when it holds, 1 with the reason on `err` when not. OUT and ERR default to
    sys.stdout and sys.stderr as they are when it runs: core.streams may have made them
    after this module was imported."""
    out, err = out or sys.stdout, err or sys.stderr
    have = sys.version_info[:3]
    shown = "%d.%d.%d" % have
    if have[:2] < PYTHON_NEED:
        print("agent_sandbox: python %s is older than %d.%d" % ((shown,) + PYTHON_NEED), file=err)
        return 1
    if not sys.flags.isolated:
        print("agent_sandbox: not run isolated (python -I)", file=err)
        return 1
    print("python %s\nagent_sandbox %s" % (shown, __version__), file=out)
    return 0
