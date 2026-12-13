""""The first" where several apply (T88 PR E, the user's D2): the file's own order, the
template's, or the instance number, not bash's order of an associative array's keys
(core/text.py's bash_order, 1,024 buckets by FNV-1 hash) or the locale's collation. Each
behaviour change against its base, pinned here:
  rerun.read_file's suffixes  the overlap refusal names the file's first: `reviewer-x`
                              before `implementer-x` (it named the sorted first);
  envs.env_dirs               the first instance refused is the lowest number, for a
                              `.` directory and for one built at an old name under
                              --env-dir: implementer-1 before implementer-2 (bash's order
                              put implementer-2 first);
  envs._conda_instances       a numbered role's instances by their number: `-2` before
                              `-10` (the collation put `-10` first);
  writes' renamed message     by the instance number: code-rev-2 before code-rev-10
                              (`sort -t- -k2 -n` read no number from a dashed role's).
The roles set to 0 (plan.py) are taken in the template's order, as they were added; what
is removed is said in the file's order either way, so nothing said changes (measured)."""

import os

import pytest

from agent_sandbox.core.document import Document
from agent_sandbox.init import envs
from agent_sandbox.init.template import Template
from conftest import ROOT
from init_harness import Harness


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


def test_the_overlap_refusal_names_the_files_first_suffix(hs):
    hs.p(".agent-sandbox").write_text("[connect:reviewer-x]\n[connect:implementer-x]\n")
    st, out = hs.init("roles --no-env")
    assert st == 1
    assert ("--init: model 'roles' uses role pattern reviewer-*, and this .agent-sandbox already has sections for "
            "reviewer-x (another model, or an earlier --init)") in out


def test_the_first_environment_directory_refused_is_the_lowest_instances(hs):
    env = _conda(hs)
    st, out = hs.init("roles implementer=2 --env dev", env)
    assert st == 0, out
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    for n in (1, 2):
        assert text.count("prefix = .asb/impl/%d/.env" % n) == 1
    # the file's first prefix line names implementer-2's, its second implementer-1's: the
    # number decides, not the file's order
    text = text.replace("prefix = .asb/impl/1/.env", "@@").replace("prefix = .asb/impl/2/.env", "prefix = .asb/impl/1/.")
    df.write_text(text.replace("@@", "prefix = .asb/impl/2/."))
    st, out = hs.init("roles implementer=2 --env dev", env)
    assert st == 2
    assert "--init: .agent-sandbox gives implementer-1's environment directory as '.' (.asb/impl/1/.)" in out


def test_the_first_environment_built_at_an_old_name_said_is_the_lowest_instances(hs):
    # envs.env_dirs, the same loop: --env-dir refused for an environment built at a name the
    # file has, naming the lowest instance (bash's order named implementer-2; the oracle's
    # two DIFFs, init-env.bats 50 and 52)
    env = _conda(hs)
    st, out = hs.init("roles implementer=2 --env dev", env)
    assert st == 0, out
    for n in (1, 2):
        assert hs.p(".asb/impl/%d/.env/conda-meta" % n).is_dir()
    st, out = hs.init("roles implementer=2 --env dev --env-dir other", env)
    assert st == 2
    assert "--init: --env-dir other: implementer-1's environment is built at .asb/impl/1/.env, a name" in out


def test_a_numbered_roles_conda_instances_are_by_their_number():
    tpl = Template("roles", os.path.join(ROOT, "models/roles/agent-sandbox"), False)
    tpl.parse()
    tpl.counts([])
    doc = Document.parse("".join("[conda:implementer-%d]\nprefix = .asb/impl/%d/.env\n" % (n, n) for n in (10, 2, 1)))
    call = envs._conda_instances(tpl, doc)
    impl = [x for x in call if x.startswith("implementer-")]
    assert impl == ["implementer-1", "implementer-2", "implementer-10"]


def test_the_renamed_environment_directories_are_said_by_instance_number(hs, tmp_path):
    # writes: --env-dir's renamed instances by envs.instance_number. `sort -t- -k2 -n`
    # (writes._dash_key) read the number from the second dash field, so a role named with a
    # dash had none: code-rev-10 came before code-rev-2, by name
    import shutil
    m = tmp_path / "m/model"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    (m / "agent-sandbox").write_text(t.replace("implementer", "code-rev"))
    for d in ("roles", "serve"):
        os.rename(m / d / "implementer.md", m / d / "code-rev.md")
    env = _conda(hs)
    st, out = hs.init("%s code-rev=10 --env dev" % m, env)
    assert st == 0, out
    for n in range(1, 11):
        shutil.rmtree(hs.p(".asb/impl/%d/.env" % n), ignore_errors=True)
    st, out = hs.init("%s code-rev=10 --env dev --env-dir _env" % m, env)
    assert st == 0, out
    names = " ".join("code-rev-%d" % n for n in range(1, 11))
    assert "--init: renamed in .agent-sandbox the environment's directory of %s to _env" % names in out
