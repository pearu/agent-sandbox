"""The one runner of an external program."""

import subprocess
import sys


def run(argv, env, **kw):
    """ARGV run in the environment ENV (subprocess.run's KW: stdout, stderr, ...), its
    CompletedProcess. What was said before it is flushed first, so that the program's own
    output comes after it, as in the engine."""
    sys.stdout.flush()
    sys.stderr.flush()
    return subprocess.run(argv, env=env, **kw)
