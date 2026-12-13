"""A template's words split as str.split splits them (T88; they were bash's `read`'s, in
core/text.py: space, tab and newline only): each behaviour change against main 053689e1,
pinned here.
  `#@ clone` words      split on any blank: a line whose words a `\\v` separates clones
                        (it was one word, and the clone failed);
  a role suffix         its first word, on any blank (test_init_port_defects.py's
                        test_role_of_splits_on_any_blank).
The words of the file and the template (`.agent-sandbox`'s own reading, the parser's) are
untouched: S and SPACE stay, the launch's blank."""

import os
import shutil

import pytest

from conftest import ROOT
from init_harness import Harness


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _model(hs, old, new):
    m = hs.h / "model"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    assert old in t, old
    (m / "agent-sandbox").write_text(t.replace(old, new))
    return m


def test_a_clone_line_whose_words_a_vertical_tab_separates_is_cloned(hs):
    # one reading for writes, plan, checks and noenv (noenv read the tree with str.split
    # already; the others as `read` did: one word ".asb/impl/1/\v.asb/git/1/", the clone
    # failed: "the clone for implementer-1 (.asb/impl/1/.asb/git/1/impl-1) failed")
    m = _model(hs, "#@ clone = .asb/impl/{n}/ .asb/git/{n}/ ", "#@ clone = .asb/impl/{n}/\v.asb/git/{n}/\v")
    for _ in (1, 2):
        st, out = hs.init("%s --no-env" % m)
        assert st == 0, out
    assert hs.p(".asb/impl/1/.git").read_text() == "gitdir: %s\n" % hs.p(".asb/git/1")
