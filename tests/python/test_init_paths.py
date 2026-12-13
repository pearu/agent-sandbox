"""A path's name and parent, pathlib's (T88; they were coreutils' basename and dirname, in
core/text.py): what --init reads by them, and each behaviour change against main 053689e1,
pinned here:
  a model typed `x/.`     recorded as `x` (was `.`, the name of no model);
  a model typed `./`      recorded by its directory's name (was `.`): a model is named by
                          its path made absolute against the run's directory, as the
                          shell names it ($PWD, through a link), and normalised lexically
                          (record.name_of; P1's rulings 525, 526); `x/..` likewise (was
                          `..`), and a path that normalises to the root is `/`;
  a record from before    a `.` or `..` line main wrote is the model's whose typed path
                          ends so, and is rewritten with its name at the run's record write;
  a clone path `x/.`      cloned (the history's directory was made as its own parent, and
                          the clone failed);
  a project at `/`        its directory's name is "" (was `/`): the default environment's
                          refusal names ''.
Unchanged: a model typed `x/` or `x//`."""

import os
import pathlib
import shutil

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.document import Document
from agent_sandbox.init import envs
from agent_sandbox.init.handover import Handover
from agent_sandbox.init.record import Record, name_of, run_dir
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
                                         ("./", "proj"), (".", "proj"), ("..", "w"), ("m/..", "proj"), ("../..", "/"),
                                         ("/", "/"), ("//", "/")])
def test_a_models_name_is_its_path_made_absolute_against_the_runs_directory(model, name):
    # renamed from test_a_models_name_is_its_paths_last_component: the run's directory,
    # /w/proj here, names `./`, `.` and `..` (they were `.`, `.` and `..`)
    assert name_of(model, "/w/proj") == name


def test_the_runs_directory_is_the_shells_through_a_link(tmp_path):
    # $PWD, where it names the process's directory (os.getcwd(), physical), so a directory
    # reached through a link is named by the link: `./` inside it, and `linkdir/.` from its
    # parent, are one name; a $PWD that names another directory is not taken
    (tmp_path / "real/roles").mkdir(parents=True)
    (tmp_path / "linkdir").symlink_to(tmp_path / "real/roles")
    (tmp_path / "other").mkdir()
    cwd = str(tmp_path / "real/roles")
    here = run_dir({"PWD": str(tmp_path / "linkdir")}, cwd)
    assert here == str(tmp_path / "linkdir")
    assert name_of("./", here) == name_of("linkdir/.", str(tmp_path)) == "linkdir"
    assert name_of("..", here) == tmp_path.name  # the shell's parent, not real/
    for pwd in (str(tmp_path / "other"), "", "linkdir", str(tmp_path / "none")):
        assert run_dir({"PWD": pwd}, cwd) == cwd
    assert run_dir({}, cwd) == cwd
    assert name_of("./", cwd) == "roles"


@pytest.mark.parametrize("ending", ["/", "//", "/."])
def test_a_model_typed_with_a_trailing_slash_or_dot_is_recorded_by_its_name(hs, ending):
    m = hs.h / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    st, out = hs.init("%s%s --no-env" % (m, ending))
    assert st == 0, out
    assert _record(hs)[0].split()[0] == "roles"  # `/.`: was `.`
    st, out = hs.init("%s --no-env" % m)  # the same model, typed plainly: its own sections
    assert st == 0, out


def _model_in_project(hs, monkeypatch):
    """The project is itself a model (the roles model's files in it), the run inside it."""
    src = os.path.join(ROOT, "models/roles")
    for x in os.listdir(src):
        (shutil.copytree if os.path.isdir(os.path.join(src, x)) else shutil.copy)(os.path.join(src, x), hs.proj / x)
    monkeypatch.chdir(hs.proj)


def test_init_dot_slash_in_a_project_that_is_a_model_records_its_name_and_runs_again(hs, monkeypatch):
    # --init ./ from inside a model's own directory: named by the directory, `proj` (main
    # recorded `.`), and a re-run is the same model's
    _model_in_project(hs, monkeypatch)
    for _ in (1, 2):
        st, out = hs.init("./ --no-env")
        assert st == 0, out
    assert _record(hs)[0].split()[0] == "proj"


def test_init_dot_slash_through_a_link_records_the_links_name(hs, monkeypatch):
    # P1's ruling 526: --init reads the run's directory as the shell names it, $PWD, so a
    # project reached through a link is named by the link (Run.here, not the project's
    # physical path)
    _model_in_project(hs, monkeypatch)
    link = hs.h / "linked"
    link.symlink_to(hs.proj)
    st, out = hs.init("./ --no-env", {"PWD": str(link)})
    assert st == 0, out
    assert _record(hs)[0].split()[0] == "linked"


def _as_main_recorded(hs, name, dot):
    """.asb/init.models with NAME's line written DOT, as main (053689e1) recorded a model
    typed with a path ending in DOT."""
    rec = hs.p(".asb/init.models")
    text = rec.read_text()
    assert "\n%s " % name in text
    rec.write_text(text.replace("\n%s " % name, "\n%s " % dot))


@pytest.mark.parametrize("ending, dot", [("/.", "."), ("/./", "."), ("/sub/..", "..")])
def test_a_record_from_before_t88_is_the_models_whose_path_ends_so_and_is_rewritten(hs, ending, dot):
    # R1's probe (F1 on revision 0): main recorded `M/roles/.` as `.` (and `M/roles/sub/..`
    # as `..`); the same --init goes ahead. One that writes nothing leaves the record, read
    # so again; one that writes (a count) names the model at its record write
    m = hs.h / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    (m / "sub").mkdir()
    assert hs.init("%s --no-env" % m)[0] == 0
    _as_main_recorded(hs, "roles", dot)
    st, out = hs.init("%s%s --no-env" % (m, ending))
    assert st == 0, out
    assert _record(hs)[0].split()[0] == dot
    st, out = hs.init("%s%s --no-env implementer=2" % (m, ending))
    assert st == 0, out
    assert _record(hs)[0].split()[0] == "roles"


def test_main_s_record_of_dot_slash_inside_the_model_is_rewritten(hs, monkeypatch):
    _model_in_project(hs, monkeypatch)
    assert hs.init("./ --no-env")[0] == 0
    _as_main_recorded(hs, "proj", ".")
    st, out = hs.init("./ --no-env")
    assert st == 0, out
    assert _record(hs)[0].split()[0] == "."  # nothing written: read so again next time
    st, out = hs.init("./ --no-env implementer=2")
    assert st == 0, out
    assert _record(hs)[0].split()[0] == "proj"


def test_a_record_of_dot_is_another_model_to_one_typed_otherwise(hs):
    # the legacy match is the dotted path's alone: a model typed plainly does not take a `.`
    # line, which stays another model's, refused as before
    m = hs.h / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    assert hs.init("%s --no-env" % m)[0] == 0
    _as_main_recorded(hs, "roles", ".")
    st, out = hs.init("%s --no-env" % m)
    assert st == 1, out
    # the file's first colliding section (T88's "the first"), where the sorted first, gate, was
    assert "uses role pattern planner-*, and this .agent-sandbox already has sections for planner-*" in out
    assert _record(hs)[0].split()[0] == "."


def test_the_roots_name_is_a_record_line():
    # a model whose path normalises to `/` is named `/`, never "", and the record reads it
    assert Record.parse("/ gate setup\n").names() == ["/"]
    with pytest.raises(Refused):
        Record.parse("a/b gate\n")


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


def test_a_mark_of_dot_slash_names_the_model_by_the_runs_directory(hs, monkeypatch):
    # a legacy mark (`# ---- written by asb --init ./ ----`, a file from before the record)
    # names its model against the run's directory too: with no record, the mark makes the
    # run the model's own, and fills the record with `proj`, one line
    _model_in_project(hs, monkeypatch)
    assert hs.init("./ --no-env")[0] == 0
    hs.p(".asb/init.models").unlink()
    df = hs.p(".agent-sandbox")
    df.write_text("# ---- written by asb --init ./ ----\n" + df.read_text())
    st, out = hs.init("./ --no-env implementer=2")
    assert st == 0, out
    assert [x.split()[0] for x in _record(hs)] == ["proj"]


def test_a_record_with_the_models_name_keeps_a_dot_line_another_models(hs):
    # resolving renames a `.` line only where the record has no line of the model's name:
    # with both, the `.` is another model's (two lines of one name are no record), refused
    m = hs.h / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    assert hs.init("%s --no-env" % m)[0] == 0
    rec = hs.p(".asb/init.models")
    rec.write_text(rec.read_text() + ". gate\n")
    st, out = hs.init("%s/. --no-env implementer=2" % m)
    assert st == 1, out
    assert "uses role pattern gate, and this .agent-sandbox already has sections for gate" in out
    assert [x.split()[0] for x in _record(hs)] == ["roles", "."]
