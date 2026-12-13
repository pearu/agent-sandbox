"""A path's name and parent, pathlib's (T88; they were coreutils' basename and dirname, in
core/text.py): what --init reads by them, and each behaviour change against main 053689e1,
pinned here:
  a model typed `x/.`     recorded as `x` (was `.`, the name of no model);
  a clone path `x/.`      cloned (the history's directory was made as its own parent, and
                          the clone failed);
  a project at `/`        its directory's name is "" (was `/`): the default environment's
                          refusal names ''.
Unchanged: a model typed `x/` or `x//`, and `./` (recorded `.`, as before; pathlib gives
no name for it)."""

import os
import pathlib
import shutil

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.document import Document
from agent_sandbox.init import envs
from agent_sandbox.init.handover import Handover
from agent_sandbox.init.record import name_of
from conftest import ROOT
from init_harness import Harness


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _record(hs):
    return [x for x in hs.p(".asb/init.models").read_text().split("\n") if x and not x.startswith("#")]


@pytest.mark.parametrize("model, name", [("roles", "roles"), ("m/roles", "roles"), ("m/roles/", "roles"),
                                         ("m/roles//", "roles"), ("m/roles/.", "roles"), ("/abs/m/roles", "roles"),
                                         ("./", "."), (".", "."), ("..", "..")])
def test_a_models_name_is_its_paths_last_component(model, name):
    assert name_of(model) == name


@pytest.mark.parametrize("ending", ["/", "//", "/."])
def test_a_model_typed_with_a_trailing_slash_or_dot_is_recorded_by_its_name(hs, ending):
    m = hs.h / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    st, out = hs.init("%s%s --no-env" % (m, ending))
    assert st == 0, out
    assert _record(hs)[0].split()[0] == "roles"  # `/.`: was `.`
    st, out = hs.init("%s --no-env" % m)  # the same model, typed plainly: its own sections
    assert st == 0, out


def test_init_dot_slash_in_a_project_that_is_a_model_records_dot_and_runs_again(hs, monkeypatch):
    # --init ./ from inside a model's own directory: pathlib names no last component, so the
    # record keeps `.`, as before, and a re-run is the same model's (an empty name was an
    # overlap with itself)
    src = os.path.join(ROOT, "models/roles")
    for x in os.listdir(src):
        (shutil.copytree if os.path.isdir(os.path.join(src, x)) else shutil.copy)(os.path.join(src, x), hs.proj / x)
    monkeypatch.chdir(hs.proj)
    for _ in (1, 2):
        st, out = hs.init("./ --no-env")
        assert st == 0, out
    assert _record(hs)[0].split()[0] == "."


def test_a_clone_path_ending_in_slash_dot_is_cloned(hs):
    # T88: the history's directory's parent, pathlib's, is .asb/git (dirname gave .asb/git/1,
    # made before the clone, which then failed: "the clone for implementer-1 ... failed")
    m = hs.h / "model"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    assert "#@ clone = .asb/impl/{n}/ .asb/git/{n}/ " in t
    (m / "agent-sandbox").write_text(t.replace("#@ clone = .asb/impl/{n}/ .asb/git/{n}/ ", "#@ clone = .asb/impl/{n}/. .asb/git/{n}/. "))
    for _ in (1, 2):
        st, out = hs.init("%s --no-env" % m)
        assert st == 0, out
    assert (hs.p(".asb/impl/1/.git").read_text() == "gitdir: %s\n" % hs.p(".asb/git/1"))
    assert hs.p(".asb/git/1/HEAD").is_file()


def test_a_project_at_the_root_has_no_directory_name_for_its_default_environment():
    # T88: the project's directory's name is pathlib's, "" at the root (basename gave `/`);
    # either has nothing an environment's name keeps, so the default is refused, naming it
    with pytest.raises(Refused) as e:
        envs._default(Handover(model="roles"), {}, Document.parse(""), os.path.join(ROOT, "models/roles/agent-sandbox"),
                      pathlib.Path("/"))
    assert e.value.status == 2
    assert "the project's directory name, '', has nothing an environment's name keeps" in e.value.messages[0]


def test_a_purpose_file_names_the_project_by_its_directorys_name(hs):
    # {project}, rendered from the project directory's name (Run.proj.name)
    st, out = hs.init("roles --no-env")
    assert st == 0, out
    assert hs.p(".asb/roles/reviewer-1.md").read_text().startswith("# You are `reviewer-1`, called R1: a Reviewer of proj\n")


def test_no_envs_removal_renders_project_by_the_directorys_name(hs):
    # {project} in a user's own template (models/README.md: anywhere), in a [conda]
    # section --no-env removes: noenv renders it with the directory's name (proj.name), so
    # the line is --init's own, removed with the section, and none is said to be the user's
    m = hs.h / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    old = "prefix = {envpath}"
    assert t.count(old) == 1
    (m / "agent-sandbox").write_text(t.replace(old, "# {project}'s own\n" + old))
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
    st, out = hs.init("%s --env dev" % m, env)
    assert st == 0, out
    assert "# proj's own\n" in hs.p(".agent-sandbox").read_text()
    st, out = hs.init("%s --no-env" % m, env)
    assert st == 0, out
    assert "proj's own" not in hs.p(".agent-sandbox").read_text()
    assert "--init did not write there, yours" not in out, out
