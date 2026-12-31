"""SYSTEM, the PATH that a test has for the system's where asb looks for a conda: a directory of the tests' own, with a link to each of the host's programs that asb and its tests start there, and nothing else
but a bwrap that says the version that asb needs, and starts nothing.
A host may have a conda in /usr/bin, as GitHub's runners do, or a mamba; a test finds none that it has not put on the PATH itself, before SYSTEM."""

import os
import tempfile

PROGRAMS = """awk basename bash cat chmod cut dd dirname du git grep head ln mkdir mktemp mv od paste printenv readlink realpath rm sed sh sha256sum sleep sort stat tail tr truncate""".split()

_made = tempfile.TemporaryDirectory(prefix="asb-tests-system-")  # and gone with the process
SYSTEM = _made.name
for _name in PROGRAMS:
    os.symlink("/usr/bin/" + _name, "%s/%s" % (SYSTEM, _name))


def a_bwrap(directory, says="bubblewrap 0.12.0"):
    """In DIRECTORY, one whose --version SAYS that."""
    path = os.path.join(directory, "bwrap")
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o755), "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\n[ \"$*\" = --version ] || exit 3\nprintf '%%s\\n' '%s'\n" % says)
    return path


a_bwrap(SYSTEM)
