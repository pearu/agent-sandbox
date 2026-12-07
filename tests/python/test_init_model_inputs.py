"""A model's own paths, refused before anything is written (#522, T76 part 1; plan.outputs):
one that leaves the project (absolute, or with a `..`: test_init_project_path.py) and two
targets that render to one path. Every shipped model passes, at every count."""

import os
import shutil

import pytest

from conftest import ROOT
from dotfile_view import has_item
from init_harness import Harness


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _model(hs, *edits):
    """A copy of the shipped roles model with each (OLD, NEW) of EDITS made once."""
    m = hs.h / "model"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    for old, new in edits:
        assert old in t, old
        t = t.replace(old, new, 1)
    (m / "agent-sandbox").write_text(t)
    return m


def _nothing_written(hs):
    assert not hs.p(".asb").exists() and not hs.p(".agent-sandbox").exists()


def test_522_a_per_instance_file_without_role_or_n_is_refused_at_the_first_run(hs):
    # #522's comment: the implementer's prompt written without {role}; the bash and the
    # port wrote it once and said "kept ... changed since" twice at a re-run
    m = _model(hs, ("prompt = .asb/serve/{role}.md\n[briefing:implementer-*]", "prompt = .asb/serve/implementer.md\n[briefing:implementer-*]"))
    st, said = hs.init("%s implementer=2 --no-env" % m)
    assert st == 1
    assert said == ("agent-sandbox: --init: model '%s' gives two targets one path, .asb/serve/implementer.md: "
                    "implementer-1's per-turn prompt ([serve:...] prompt) and implementer-2's per-turn prompt ([serve:...] prompt); "
                    "a numbered role's per-instance file needs {role} or {n} in its path; nothing was written\n" % m)
    _nothing_written(hs)


def test_two_roles_targets_on_one_path_are_refused_without_the_per_instance_hint(hs):
    m = _model(hs, ("start = .asb/start/planner.md", "start = .asb/start/implementer.md"))
    st, said = hs.init("%s --no-env" % m)
    assert st == 1
    assert said == ("agent-sandbox: --init: model '%s' gives two targets one path, .asb/start/implementer.md: "
                    "planner's first turn ([briefing:...] start) and implementer's first turn ([briefing:...] start); nothing was written\n" % m)
    _nothing_written(hs)


def test_one_instance_of_a_role_is_not_two_targets(hs):
    # the per-instance file without {role} is one target while the role has one instance
    m = _model(hs, ("prompt = .asb/serve/{role}.md\n[briefing:implementer-*]", "prompt = .asb/serve/implementer.md\n[briefing:implementer-*]"))
    st, said = hs.init("%s implementer=1" % m)
    assert st == 0, said


def test_a_clones_environment_prefix_out_of_the_project_is_refused(hs):
    # where --init makes the environment (a role with #@ clone), the prefix is the model's path
    m = _model(hs, ("#@own prefix = .asb/impl/{n}/{envdir}", "#@own prefix = /var/tmp/env-{n}"))
    st, said = hs.init("%s implementer=1 --no-env" % m)
    assert st == 1
    assert said == ("agent-sandbox: --init: model '%s' writes outside the project: implementer-1's environment in its clone "
                    "([conda:...] prefix) is /var/tmp/env-1, an absolute path; a model's paths are the project's, relative and with no '..'; "
                    "nothing was written\n" % m)
    _nothing_written(hs)


def test_a_prefix_outside_a_clone_is_the_environments_own_and_not_refused(hs):
    # a numbered role with no #@ clone: its prefix is no path --init writes
    m = _model(hs, ("[serve:reviewer-{n}]", "[conda:reviewer-{n}]\nprefix = /opt/shared-env\n[serve:reviewer-{n}]"))
    st, said = hs.init("%s reviewer=2" % m)
    assert st == 0, said
    assert has_item(hs.p(".agent-sandbox").read_text().replace("# ", ""), "conda:reviewer-2", "prefix = /opt/shared-env")  # T83: the layout


@pytest.mark.parametrize("runs", [
    ["roles"], ["roles planner=2 implementer=3 reviewer=2"], ["roles implementer=0 reviewer=0"], ["roles --enable-gpu"],
    ["roles implementer=3", "roles implementer=1"], ["roles", "roles planner=0"], ["roles", "github", "market"],
    ["github"], ["github --enable-gpu"], ["market"], ["market --enable-gpu"],
])
def test_every_shipped_model_at_every_count_is_not_refused(hs, runs):
    for words in runs:
        st, said = hs.init(words)
        assert st == 0, (words, said)
        assert "gives two targets one path" not in said and "writes outside the project" not in said


def test_one_path_spelled_two_ways_is_one_path(hs):
    m = _model(hs, ("start = .asb/start/planner.md", "start = ./.asb//start/implementer.md"))
    st, said = hs.init(str(m))
    assert st == 1
    assert "gives two targets one path, .asb/start/implementer.md: planner's first turn" in said
    _nothing_written(hs)


@pytest.mark.parametrize("path, other", [
    (".asb/roles/implementer-1.md", "implementer-1's purpose file"),
    (".asb/bin/inbox-wait", "the model's bin/inbox-wait"),
])
def test_a_target_on_a_file_the_model_writes_anyway_is_refused(hs, path, other):
    m = _model(hs, ("start = .asb/start/planner.md", "start = " + path))
    st, said = hs.init(str(m))
    assert st == 1
    assert "gives two targets one path, %s: " % path in said and other in said and "planner's first turn" in said
    _nothing_written(hs)


def test_a_target_on_a_removed_instances_file_is_refused_before_the_removal(hs):
    # a re-run's count removes implementer-2, whose prompt the model now gives the planner too
    m = _model(hs)
    st, said = hs.init("%s implementer=2" % m)
    assert st == 0, said
    t = (m / "agent-sandbox").read_text()
    (m / "agent-sandbox").write_text(t.replace("start = .asb/start/planner.md", "start = .asb/serve/implementer-2.md", 1))
    before = hs.p(".agent-sandbox").read_bytes()
    st, said = hs.init("%s implementer=1" % m)
    assert st == 1
    assert ("gives two targets one path, .asb/serve/implementer-2.md: planner's first turn ([briefing:...] start) and "
            "implementer-2's file from the model's serve/implementer.md, removed") in said
    assert hs.p(".agent-sandbox").read_bytes() == before and hs.p(".asb/serve/implementer-2.md").exists()


@pytest.mark.parametrize("name", ["..", ".", ".git"])
def test_a_clones_environment_directory_the_file_gives_as_no_name_is_the_files_to_correct(hs, name):
    # {envdir} is read from the file's lines (envs.env_dirs): a `..` or `.` there is the
    # file's, not the model's, and is held to --env-dir's rule (`.git` too, which
    # plan.outputs would not see)
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"  # `conda create -p P` makes P/conda-meta
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
    st, said = hs.init("roles --env dev", env)
    assert st == 0, said
    df = hs.p(".agent-sandbox")
    text = df.read_text().replace("prefix = .asb/impl/1/.env", "prefix = .asb/impl/1/" + name, 1)
    df.write_text(text)
    st, said = hs.init("roles --env dev", env)
    assert st == 2
    assert said == ("agent-sandbox: --init: .agent-sandbox gives implementer-1's environment directory as '%s' (.asb/impl/1/%s): "
                    "a directory name, not '.', '..' or '.git'; nothing was written -- correct its lines, or run --init with "
                    "--env-dir NAME, which renames them\n" % (name, name))
    assert df.read_text() == text
    st, said = hs.init("roles --env dev --env-dir .env", env)
    assert st == 0, said
    assert "prefix = .asb/impl/1/.env" in df.read_text()
