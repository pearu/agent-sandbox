"""A template's words split and squeezed as str.split splits them (T88; they were bash's
`read`'s and `tr -s`'s, in core/text.py: space, tab and newline only, or the C locale's
[[:space:]]): each behaviour change against main 053689e1, pinned here.
  `#@ clone` words      split on any blank: a line whose words a `\\v` separates clones
                        (it was one word, and the clone failed);
  a role suffix         its first word, on any blank (test_init_port_defects.py's
                        test_role_of_splits_on_any_blank);
  a line squeezed       on the launch's blank, its edges gone: a template line with a
                        blank at its end names the file's environment by its {env}.
The parser's reading of a line (syntax.norm, Line.read: its key, value and edges) is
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


def _model(hs, *edits):
    """A copy of the shipped roles model with each (OLD, NEW) of EDITS made."""
    m = hs.h / "model"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    for old, new in edits:
        assert old in t, old
        t = t.replace(old, new)
    (m / "agent-sandbox").write_text(t)
    return m


def test_a_clone_line_whose_words_a_vertical_tab_separates_is_cloned(hs):
    # one reading for writes, plan, checks and noenv (noenv read the tree with str.split
    # already; the others as `read` did: one word ".asb/impl/1/\v.asb/git/1/", the clone
    # failed: "the clone for implementer-1 (.asb/impl/1/.asb/git/1/impl-1) failed")
    m = _model(hs, ("#@ clone = .asb/impl/{n}/ .asb/git/{n}/ ", "#@ clone = .asb/impl/{n}/\v.asb/git/{n}/\v"))
    for _ in (1, 2):
        st, out = hs.init("%s --no-env" % m)
        assert st == 0, out
    assert hs.p(".asb/impl/1/.git").read_text() == "gitdir: %s\n" % hs.p(".asb/git/1")


def _built(hs, name="dev"):
    """A built environment NAME in a host base at $H/conda, and a conda that clones it
    (test_init_envlines.py's _conda)."""
    (hs.h / "conda/envs" / name / "conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}


@pytest.mark.parametrize("edge", ["", " ", "\t"])
def test_a_template_line_with_a_blank_at_its_end_still_names_the_files_environment(hs, edge):
    # T88: a template line is squeezed as " ".join(line.split()), its edges gone, as the
    # file's lines are: its {env} reads the name --env was given from the file's line (the
    # path, as typed). `tr -s` kept one blank at the edge, so such a line matched none, and
    # the name was the prefix's last component's (`dev`)
    # both lines that write {env}: the prefix's comment, and the Supervisor's header's
    lines = ["# the development environment, {env}: main's build, the user's to activate on the host",
             "# main's build lands in {env}, which lives in the conda tree"]
    m = _model(hs, *((x, x + edge) for x in lines))
    env = _built(hs)
    st, out = hs.init("%s --env ../conda/envs/dev" % m, env)
    assert st == 0, out
    st, out = hs.init("%s" % m, env)
    assert st == 0, out
    assert ("agent-sandbox: --init: the environment from .agent-sandbox's model 'model' lines: --env ../conda/envs/dev (%s)\n"
            % (hs.h / "conda/envs/dev")) in out


@pytest.mark.parametrize("line, want", [("  prefix =\t{envpath}  # c", "prefix = {envpath}"), ("a\v\fb", "a b"),
                                        ("a\xa0b", "a\xa0b"), ("a　 b", "a　 b"), ("a\x1cb", "a\x1cb")])
def test_a_template_line_is_squeezed_on_the_launchs_blank(line, want):
    # T88: squeezed on the launch's blank (S), as the parser reads the file, its edges gone;
    # a \xa0, U+3000 or \x1c stays inside a word, as `tr -s` left it
    from agent_sandbox.init import envs
    assert envs._norm(line) == want


@pytest.mark.parametrize("name", ["d\xa0ev", "d　ev"])
def test_an_environment_path_with_a_no_break_space_is_named_as_given_at_a_rerun(hs, name):
    # the file's line keeps the no-break space (or U+3000) of the path --env was given, as
    # the launch reads it: a re-run reads the name from the line, and the Supervisor's
    # purpose file, which says {env}, is left as it is
    m = _model(hs)
    env = _built(hs, name)
    st, out = hs.init("%s --env '../conda/envs/%s'" % (m, name), env)
    assert st == 0, out
    sup = hs.p(".asb/roles/supervisor.md").read_bytes()
    st, out = hs.init("%s" % m, env)
    assert st == 0, out
    assert ("agent-sandbox: --init: the environment from .agent-sandbox's model 'model' lines: --env ../conda/envs/%s (%s)\n"
            % ((shown := "d%sev" % {"\xa0": "M-BM- ", "\u3000": "M-cM-^@M-^@"}[name[1]]), hs.h / "conda/envs" / shown)) in out
    assert hs.p(".asb/roles/supervisor.md").read_bytes() == sup
