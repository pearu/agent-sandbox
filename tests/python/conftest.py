"""The agent_sandbox package's tests (#504), run by pytest from the checkout's root:

    python3 -m pytest -p no:cacheprovider tests/python

scripts/check.sh runs them so; scripts/coverage.sh package runs them under coverage.py.
The package is imported from the checkout, the directory above tests/, whatever the
working directory.
"""

import os
import re
import sys

import pytest
from odd_names import prints

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


os.environ["LC_ALL"] = "C.UTF-8"  # what asb says goes by it: no test leans on the host's own; one of another locale sets it


@pytest.fixture(scope="session")
def corpus(tmp_path_factory):
    """T67's dot-file corpus (dotfile_corpus): each file's bytes, by BASE.MUTATION; made
    once for the session, by the document's tests and the writer's."""
    import dotfile_corpus
    return dotfile_corpus.corpus(tmp_path_factory.mktemp("corpus"))


@pytest.hookimpl(wrapper=True, trylast=True)
def pytest_runtest_call(item):
    """Each test runs with the streams as the entry point sets them (core.streams, T85):
    utf-8 with surrogateescape, so a path's bytes are said as read. A hook, not a
    fixture: capsys and capfd make their streams anew when the test's call starts, after
    every fixture has run; this wrapper, the innermost (trylast), runs inside pytest's
    capture wrapper and sets the streams the test writes to."""
    from agent_sandbox import core
    core.streams()
    odd = []

    def looked_at(line, **kw):
        """Every message is one line, but for the review's colours, and nothing in it, or in a block, acts on a terminal or is hidden."""
        rest = re.sub(r"\x1b\[\d+m", "", line)
        if not prints(rest) if rest.startswith("agent-sandbox: ") and kw.get("end") is None else not prints(re.sub("[\n\t]", "", rest)):
            odd.append(line)
        print(line, **kw)
    core.print = looked_at  # which core.msg and core.say write by
    try:
        result = yield
    finally:
        del core.print
    assert not odd, "said as it is: %r" % odd[:3]
    return result
