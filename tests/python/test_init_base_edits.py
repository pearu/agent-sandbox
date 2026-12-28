"""The base recorded beside the environment's prefix (T57) as an edit of the one document
(T83 part (c)): the engine's `apply` query is gone, and with it the file's re-read after
it; by the user's rule on replacing a feature (365), the query's tests went with it
(test_init_writes.py's `apply` case, test_init_after_writes.py's "a head twice is applied
once"), and the new feature has its own here:
  - each of the model's existing [conda...] sections with a prefix and no base line gets
    `base = X` right after its prefix, as --apply's beside placed it -- after the last
    prefix of the sections of that name -- said "added to [S]: base = X";
  - one already there is said "already in [S]: base = X", and nothing written for it;
  - a head twice (a template writing one section twice) gets one base line;
  - the run writes the file once, asks no `apply`, and runs the review once after it."""

from agent_sandbox import core, trust
from agent_sandbox.core.document import Document
from dotfile_view import items
from init_harness import Harness

import pytest


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _conda(hs):
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}


def _asked(monkeypatch):
    """The engine's queries, and each `review`."""
    asked = []
    real, review = core.Engine.ask, trust.written
    monkeypatch.setattr(core.Engine, "ask", lambda self, name, *a, **k: (asked.append(name), real(self, name, *a, **k))[1])
    monkeypatch.setattr(trust, "written", lambda *a, **k: (asked.append("review"), review(*a, **k))[1])
    return asked


def test_the_base_goes_right_after_the_prefix_said_and_reviewed_once_with_no_apply_query(hs, monkeypatch):
    env = _conda(hs)
    assert hs.init("roles --env %s" % (hs.h / "conda/envs/dev"), env)[0] == 0  # a path: no base recorded
    df = hs.p(".agent-sandbox")
    # an item of the user's after the prefix: the base goes between them
    text = df.read_text()
    at = text.index("[conda:planner-*]")
    end = text.index("\n", text.index("prefix = ", at)) + 1
    df.write_text(text[:end] + "\tname-hint = mine\n" + text[end:])
    asked = _asked(monkeypatch)
    st, out = hs.init("roles --env dev", env)
    assert st == 0, out
    assert "apply" not in asked and asked.count("review") == 1
    assert "added to [conda:planner-*]: base = host\n" in out
    got = items(df.read_text(), "conda:planner-*")
    assert got[0].startswith("prefix = ") and got[1:] == ["base = host", "name-hint = mine"]


@pytest.mark.parametrize("more, status", [("", 0), ("\n[agent:planner-*]\neffort = none-such\n", 1)], ids=["a no", "a file that cannot be approved"])
def test_the_lines_that_the_review_leaves_unapproved_are_said_to_stay(hs, more, status):
    env = _conda(hs)
    assert hs.init("roles --env %s" % (hs.h / "conda/envs/dev"), env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text() + more)
    st, out = hs.init("roles --env dev", env)
    stays = "agent-sandbox: the change stays in .agent-sandbox, unapproved, for you to look at: agent-sandbox --trust reviews it again.\n"
    assert (st, out.count(stays)) == (status, 1) and "base = host" in df.read_text()
    assert ("agent-sandbox --trust            the review, then the approval" in out) == (status == 0)  # the report's; a refusal ends the run


def test_a_base_already_there_is_said_and_nothing_is_written_for_it(hs, monkeypatch):
    env = _conda(hs)
    assert hs.init("roles --env dev", env)[0] == 0  # the base recorded
    df = hs.p(".agent-sandbox")
    before = df.read_bytes()
    asked = _asked(monkeypatch)
    st, out = hs.init("roles --env dev", env)
    assert st == 0, out
    assert df.read_bytes() == before and "review" not in asked
    assert "added to [conda:" not in out


def test_a_head_twice_gets_one_base_line_after_its_last_prefix(hs):
    env = _conda(hs)
    m = hs.h / "m/twice"
    m.mkdir(parents=True)
    (m / "agent-sandbox").write_text("[connect:x-*]\ny = 1\n[conda:x-*]\nprefix = {envpath}\n[conda:x-*]\nprefix = {envpath}\n")
    assert hs.init("%s --env %s" % (m, hs.h / "conda/envs/dev"), env)[0] == 0
    st, out = hs.init("%s --env dev" % m, env)
    assert st == 0, out
    doc = Document.parse(hs.p(".agent-sandbox").read_text())
    secs = [s for s in doc.sections if s.name == "conda:x-*"]
    assert [[x.key for x in s.items()] for s in secs] == [["prefix"], ["prefix", "base"]]
    assert out.count("added to [conda:x-*]: base = host") == 1
