"""The record of the models --init has run in a project (T81, T66's A.3(b); T68's rulings,
P1's of 456): .asb/init.models, a line per model, its basename and its role patterns. With
it, and rerun's readers by section name, the refusal of two models with one role pattern
is kept, and checked before the environment is asked for. In-process (init_harness)."""

import os
import re
import types

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.document import Document
from agent_sandbox.init import record, rerun
from agent_sandbox.init.render import Renderer
from agent_sandbox.init.template import Template
from conftest import ROOT
from init_harness import Harness

REC = ".asb/init.models"
HEAD = "# asb --init's record of the models run in this project (.asb/init.models): each model, then its role patterns\n"
ROLES = "roles planner-* implementer-* reviewer-* supervisor gate setup\n"
GITHUB = "github gh-* gh-fix-* gh-review-* gh-triage-* gh-setup\n"


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _model(hs, name, text):
    d = hs.h / "m" / name
    d.mkdir(parents=True)
    (d / "agent-sandbox").write_text(text)
    return str(d)


def _rec(hs):
    return hs.p(REC).read_text()


# ---- the record: written, read, filled from the marks ------------------------------------

def test_the_shipped_models_patterns_are_as_recorded():
    # the lines below are each shipped template's role patterns, its setup role included
    from agent_sandbox.init import plan
    for name, line in (("roles", ROLES), ("github", GITHUB)):
        t = Template(name, os.path.join(ROOT, "models", name, "agent-sandbox"), False)
        t.parse()
        assert " ".join([name] + plan.role_patterns(t)) + "\n" == line


def test_a_first_init_writes_the_record_and_says_so(hs):
    st, out = hs.init("roles --no-env")
    assert st == 0, out
    assert _rec(hs) == HEAD + ROLES
    assert "wrote .asb/init.models" in out


def test_a_second_model_is_added_and_a_re_run_keeps_its_line(hs):
    assert hs.init("roles --no-env")[0] == 0
    assert hs.init("github --no-env")[0] == 0
    assert _rec(hs) == HEAD + ROLES + GITHUB
    ino = hs.p(REC).stat().st_ino
    st, out = hs.init("roles planner=2")  # writes .agent-sandbox; the record's text is the same
    assert st == 0, out
    assert _rec(hs) == HEAD + ROLES + GITHUB and hs.p(REC).stat().st_ino == ino
    assert "wrote .asb/init.models" not in out


def test_a_run_that_changes_nothing_writes_no_record(hs):
    assert hs.init("roles --no-env")[0] == 0
    os.unlink(hs.p(REC))
    before = hs.snap()
    st, out = hs.init("roles")
    assert st == 0 and "nothing added to it" in out, out
    assert not os.path.lexists(hs.p(REC)) and hs.snap() == before


def _old(hs, models):
    """The file as an --init before T83 left it: a mark above each model's first section
    (MODELS: each model and its first section's header), the record gone."""
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    text = "# ---- written by asb --init %s ----\n" % models[0][0] + text
    for m, head in models[1:]:
        text = text.replace("\n%s" % head, "\n# ---- added by asb --init %s ----\n%s" % (m, head), 1)
    df.write_text(text)
    os.unlink(hs.p(REC))


def test_it_is_filled_from_the_marks_for_this_model_and_another_then_the_marks_go(hs):
    assert hs.init("roles --no-env")[0] == 0
    assert hs.init("github --no-env")[0] == 0
    _old(hs, [("roles", ""), ("github", "[connect:gh-*]")])
    st, out = hs.init("roles planner=2")
    assert st == 0, out
    assert _rec(hs) == HEAD + ROLES + GITHUB
    # T83 (Q-a): the record filled, the marks dropped in the same write, said
    assert not re.search(r"(?m)^# ---- (written|added) by asb --init", hs.p(".agent-sandbox").read_text())
    assert "--init: removed 2 '# ---- written/added by asb --init MODEL ----' lines from .agent-sandbox; the models they named are in .asb/init.models" in out


def test_a_marked_model_not_found_is_recorded_by_its_regions_suffixes_or_by_its_name(hs):
    assert hs.init("roles --no-env")[0] == 0
    _old(hs, [("roles", "")])
    with open(hs.p(".agent-sandbox"), "a") as fh:
        fh.write("# ---- added by asb --init /gone/zz ----\n[connect:zz-*]\nx = 1\n[env]\n"
                 "# ---- added by asb --init yy ----\n[env]\n")
    st, out = hs.init("roles planner=2")
    assert st == 0, out
    assert _rec(hs) == HEAD + ROLES + "zz zz-*\nyy\n"
    assert "recorded model 'yy' in .asb/init.models with no role patterns" in out
    assert "model 'zz'" not in out


def test_a_refused_run_writes_no_record(hs):
    assert hs.init("github --no-env")[0] == 0
    os.unlink(hs.p(REC))
    ghx = _model(hs, "ghx", "[connect:gh-{n}]\n.asb/x-{n}/ = read-write\n")
    before = hs.snap()
    st, _ = hs.init(ghx)
    assert st == 1 and hs.snap() == before and not os.path.lexists(hs.p(REC))


def test_a_link_at_the_records_path_is_refused_and_nothing_written(hs):
    assert hs.init("roles --no-env")[0] == 0
    os.unlink(hs.p(REC))
    (hs.h / "elsewhere").write_text(HEAD + ROLES)
    os.symlink(hs.h / "elsewhere", hs.p(REC))
    before = hs.snap()
    st, out = hs.init("roles planner=2")
    assert st == 2 and ".asb/init.models is a symbolic link" in out and "nothing was written" in out
    assert hs.snap() == before and (hs.h / "elsewhere").read_text() == HEAD + ROLES


def test_a_record_that_is_no_regular_file_is_refused(hs):
    assert hs.init("roles --no-env")[0] == 0
    os.unlink(hs.p(REC))
    os.mkdir(hs.p(REC))
    st, out = hs.init("roles planner=2")
    assert st == 2 and ".asb/init.models is not a regular file" in out


@pytest.mark.parametrize("line, why", [
    ("/a/roles x-*", "a model's name has no '/'"),
    ("roles x-* #y", "a role pattern has no '#'"),
    ("roles x-*\nroles y-*", "model 'roles' has a line already"),
])
def test_a_line_that_is_no_models_is_refused_by_its_number(hs, line, why):
    assert hs.init("roles --no-env")[0] == 0
    hs.p(REC).write_text(HEAD + "\n" + line + "\n")
    before = hs.snap()
    st, out = hs.init("roles planner=2")
    assert st == 2 and "--init: .asb/init.models, line %d:" % (3 + line.count("\n")) in out and why in out, out
    assert hs.snap() == before


def test_record_parse_and_text_round_trip():
    r = record.Record.parse(HEAD + "\n  roles  a-*\tb \n# a note\ngh\n")
    assert r.models == (("roles", ("a-*", "b")), ("gh", ()))
    assert r.text() == HEAD + "roles a-* b\ngh\n"
    assert r.adding("gh", ["x"]).models[1] == ("gh", ("x",)) and r.adding("z", []).names() == ["roles", "gh", "z"]


# ---- the refusal kept, before the environment is asked for -------------------------------

def test_ghx_on_the_github_models_file_is_refused_with_no_environment_said_first(hs):
    # T80's oracle difference (init-models.bats 82), closed: the composition is checked
    # before _env_given, so no environment is read from github's [conda:gh-*] for ghx
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    assert hs.init("github --env %s" % (hs.h / "conda/envs/dev"))[0] == 0
    ghx = _model(hs, "ghx", "[connect:gh-{n}]\n.asb/x-{n}/ = read-write\n")
    for drop_record in (False, True):  # by the record, and by the marks alone
        if drop_record:
            os.unlink(hs.p(REC))
        st, out = hs.init(ghx)
        assert st == 1, out
        assert "/ghx' uses role pattern gh-*, and this .agent-sandbox already has sections for gh-*" in out
        assert "environment" not in out


def test_a_recorded_model_refuses_an_overlapping_one_with_none_of_its_sections_left(hs):
    assert hs.init("github --no-env")[0] == 0
    hs.p(".agent-sandbox").write_text("[env]\n")  # every section of github's gone by hand
    ghx = _model(hs, "ghx", "[connect:gh-{n}]\n.asb/x-{n}/ = read-write\n")
    st, out = hs.init(ghx)
    assert st == 1
    assert ("/ghx' uses role pattern gh-*, and model 'github', which --init has run in this project "
            "(.asb/init.models), uses gh-*: two models need distinct role names -- if model 'github' is gone "
            "from this project, remove its line from .asb/init.models, then run --init again") in out
    hs.p(REC).write_text(HEAD)  # its line removed: lifted
    st, out = hs.init(ghx)
    assert st == 0, out
    assert _rec(hs) == HEAD + "ghx gh-*\n"


def test_a_model_run_again_is_not_refused_by_its_own_line_or_sections(hs):
    assert hs.init("roles --no-env")[0] == 0
    assert hs.init("github --no-env")[0] == 0
    assert hs.init("roles")[0] == 0 and hs.init("github")[0] == 0


def test_the_record_alone_makes_a_file_with_no_marks_the_models(hs):
    assert hs.init("github --no-env")[0] == 0
    text = hs.p(".agent-sandbox").read_text()
    hs.p(".agent-sandbox").write_text("".join(x for x in text.splitlines(True) if not x.startswith("# ---- ")))
    # no mark, and a [connect:gh-review-bot] of no model's: by the record, github's own
    with open(hs.p(".agent-sandbox"), "a") as fh:
        fh.write("[connect:gh-review-bot]\n")
    st, out = hs.init("github")
    assert st == 0, out
    hs.p(REC).write_text(HEAD + "other x-*\n")  # a record without github, and no mark
    st, out = hs.init("github")
    assert st == 1 and "model 'github' uses role pattern gh-*, and this .agent-sandbox already has sections for gh-*" in out


def test_a_shared_env_run_checks_the_setup_role_too(hs):
    # behaviour change: the model's patterns are its template's with shared=False, the
    # #@own setup role included, whether or not this run writes it
    (hs.h / "env/conda-meta").mkdir(parents=True)
    solo = _model(hs, "solo", "[connect:solo]\nx = 1\n")
    m1 = _model(hs, "m1", "[connect:a-{n}]\ny = 1\n#@own [connect:solo]\n#@own z = 1\n")
    assert hs.init(solo)[0] == 0
    st, out = hs.init("%s --shared-env %s" % (m1, hs.h / "env"))
    assert st == 1, out
    assert "/m1' uses role pattern solo, and this .agent-sandbox already has sections for solo" in out


def test_the_compositions_refusal_comes_before_a_later_one(hs):
    # behaviour change: --env nosuch's refusal (1) came first on main
    assert hs.init("github --no-env")[0] == 0
    ghx = _model(hs, "ghx", "[connect:gh-{n}]\n.asb/x-{n}/ = read-write\n{envpath}/ = read-only\n")
    st, out = hs.init("%s --env nosuch" % ghx)
    assert st == 1 and "uses role pattern gh-*" in out and "nosuch" not in out


# ---- instances, by name ------------------------------------------------------------------

def _instances(text, inmodel=True):
    t = Template("roles", os.path.join(ROOT, "models/roles/agent-sandbox"), False)
    t.parse()
    t.counts([])
    doc = Document.parse(text)
    ex = rerun.read_file(doc)
    ex.inmodel = inmodel
    run = types.SimpleNamespace(tpl=t, render=Renderer("proj", "/h"), existing=ex, doc=doc)
    rerun.instances(run)
    return ex.insts_of


def test_an_instance_is_read_by_its_active_sections_names_anywhere_in_the_file():
    text = "[connect:implementer-2]\n# [serve:implementer-3]\n# [connect:implementer-3]\n[ serve : implementer-4 ]\n[connect:implementer-5]x\n"
    # 2: active; 3: commented out, no longer counted (T81); 4: the parser's header; 5: no header
    assert _instances(text)["implementer"] == [2, 4]
    # no region needed: a file with no mark, the model's by the record
    assert _instances("[connect:planner-3]\n")["planner"] == [3]
    # not the model's (a first --init of it): 1..count
    assert _instances("[connect:planner-3]\n", inmodel=False)["planner"] == [1]


def test_read_file_reads_the_documents_headers_commented_out_ones_too():
    ex = rerun.read_file(Document.parse("[a:x-1]\n# [b:y-*]  # n\n[ c : z ]\n[d]x\n# ---- added by asb --init /p/m ----\n[e:default]\n"))
    assert ex.heads == ["[a:x-1]", "[b:y-*]", "[c:z]", "[e:default]"]
    assert ex.sufs == ["x-1", "y-*", "z"] and ex.marks == ["/p/m"]
    assert ex.names == {"a:x-1", "c:z", "e:default"}
    with pytest.raises(Refused):
        rerun.read_file(Document.parse("[conda:@(a|b)]\n"))


def test_an_old_blocks_refusal_comes_before_the_default_environment_is_said(hs):
    # behaviour change (init-models.bats 84 on the oracle): main said the default first
    hs.p(".agent-sandbox").write_text("[connect]\nproject = read-only\n[net]\nretrieve-only = on\n[connect:planner-*]\n.asb/plan/ = read-write\n")
    st, out = hs.init("github")
    assert st == 1 and "has model 'roles''s common sections unsuffixed" in out
    assert "default" not in out


def test_completion_finds_the_models_sections_by_name_the_record_naming_it(hs):
    # T83: --init writes no marks; Completion finds the lines to complete in the sections the
    # model owns by name, the model the record names (T81's marks-only reading is gone)
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    assert hs.init("github --no-env")[0] == 0
    assert not re.search(r"(?m)^# ---- (written|added) by asb --init", hs.p(".agent-sandbox").read_text())
    st, out = hs.init("github --env %s" % (hs.h / "conda/envs/dev"))
    assert st == 0, out
    assert "--init: completed in .agent-sandbox, for --env" in out and "complete these by hand" not in out


def test_a_run_that_fails_after_the_one_write_has_recorded_the_models_its_marks_named(hs):
    # the one write drops the marks (Q-a), so the record is written with it, not at the
    # run's end: a run that fails later (here at an environment's clone) leaves the models
    # the marks named in .asb/init.models, as the run said
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
    st, said = hs.init("roles --env dev", env)
    assert st == 0, said
    df = hs.p(".agent-sandbox")
    df.write_text("# ---- written by asb --init roles ----\n" + df.read_text())  # as an old --init left it
    hs.p(".asb/init.models").unlink()
    stub.write_text("#!/bin/sh\nexit 1\n")  # the clone of the environment fails
    st, said = hs.init("roles implementer=2 --env dev", env)
    assert st == 1 and "conda create --clone" in said
    assert "# ---- written by asb --init roles ----" not in df.read_text()
    assert "the models they named are in .asb/init.models" in said
    assert any(line.split()[0] == "roles" for line in _rec(hs).splitlines() if line and not line.startswith("#"))
