"""The environment's stages (T76 part 2, init/envs.py): Given, then Resolved with its Conda,
each frozen, and the clones' directories apart (render.EnvDirs, run.dirs). What the types
forbid is held by one mypy run over stage_probe.py; what the stages hold, by the runs.
(EnvDirs' rename of the file's text, and its tests, went with T83(b): the rename is an edit
of the document's items, tested in test_init_envlines.py.)"""

import os
import re
import subprocess
import sys

import pytest

from conftest import ROOT
from init_harness import Harness

PROBE = os.path.join(ROOT, "tests/python/stage_probe.py")


def test_mypy_refuses_every_misuse_of_a_stage_the_probe_names():
    pytest.importorskip("mypy")
    expect = {(n, m.group(1)) for n, line in enumerate(open(PROBE), 1) if (m := re.search(r"# expect: ([a-z-]+)$", line))}
    assert len(expect) >= 10
    p = subprocess.run([sys.executable, "-m", "mypy", "--config-file", os.path.join(ROOT, "mypy.ini"), PROBE],
                       cwd=ROOT, capture_output=True, text=True)
    got = {(int(m.group(1)), m.group(2)) for m in re.finditer(r"^tests/python/stage_probe\.py:(\d+): error: .*\[([a-z-]+)\]$", p.stdout, re.M)}
    errors = [x for x in p.stdout.splitlines() if ": error: " in x]
    assert got == expect, p.stdout
    assert len(errors) == len(expect), p.stdout


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _conda(hs):
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True, exist_ok=True)
    stub = hs.bin / "conda"  # `conda create -p P` makes P/conda-meta
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}


def test_no_environment_is_no_stage_and_the_clones_directories_are_there_still(hs, monkeypatch):
    from agent_sandbox import init
    got = {}
    real = init.Run._env_resolved

    def after(self):
        real(self)
        got.update(given=self.given, env=self.env, dirs=self.dirs)
    monkeypatch.setattr(init.Run, "_env_resolved", after)
    st, said = hs.init("roles implementer=1 --no-env")
    assert st == 0, said
    assert got["given"] is None and got["env"] is None and got["dirs"].envdir == ".env"


def test_a_resolved_stage_carries_its_given_one_whole(hs, monkeypatch):
    from agent_sandbox import init
    got = {}
    real = init.Run._env_resolved

    def after(self):
        real(self)
        got.update(given=self.given, env=self.env)
    monkeypatch.setattr(init.Run, "_env_resolved", after)
    st, said = hs.init("roles --env dev --conda-base host", _conda(hs))
    assert st == 0, said
    g, e = got["given"], got["env"]
    assert e.given is g and g.name == "dev" and g.base == "host" and g.base_said == "--conda-base host"
    assert g.word == ("host", "--conda-base") and e.recorded_base == "host"
    assert e.prefix == str(hs.h / "conda/envs/dev") and isinstance(e.editable, tuple)


def test_a_variable_that_names_no_base_is_refused_beside_a_base_of_the_lines_too(hs):
    before = sorted(hs.p(".").iterdir())
    for words, said in (("roles --env dev", "agent-sandbox: AGENT_SANDBOX_CONDA_BASE='hots' is none of host, sandbox\n"), ("roles --env dev --conda-base host", "--conda-base host and AGENT_SANDBOX_CONDA_BASE=hots name two conda bases")):
        st, got = hs.init(words, dict(_conda(hs), AGENT_SANDBOX_CONDA_BASE="hots"))
        assert st == 2 and said in got and sorted(hs.p(".").iterdir()) == before
    assert hs.init("roles --no-env", dict(_conda(hs), AGENT_SANDBOX_CONDA_BASE="hots"))[0] == 0  # which asks for none


def test_the_conda_base_the_variable_gives_is_the_given_ones(hs, monkeypatch):
    from agent_sandbox import init
    got = {}
    real = init.Run._env_resolved

    def after(self):
        real(self)
        got.update(env=self.env)
    monkeypatch.setattr(init.Run, "_env_resolved", after)
    st, said = hs.init("roles --env dev", dict(_conda(hs), AGENT_SANDBOX_CONDA_BASE="host"))
    assert st == 0, said
    g = got["env"].given
    assert (g.base, g.base_said, g.word) == ("host", "AGENT_SANDBOX_CONDA_BASE=host", ("", ""))
    assert "(from AGENT_SANDBOX_CONDA_BASE)" in said


def test_a_re_run_takes_the_files_shared_environment_and_the_template_as_shared(hs):
    # the environment the file gives (#427) is another project's: the template drops its
    # #@own lines (the setup role, the clones' environments), as --shared-env does
    other = hs.h / "other/envs/dev"
    (other / "conda-meta").mkdir(parents=True)
    env = _conda(hs)
    st, said = hs.init("roles --shared-env %s" % other, env)
    assert st == 0, said
    before = hs.p(".agent-sandbox").read_text()
    st, said = hs.init("roles", env)
    assert st == 0, said
    assert "--init: the environment from .agent-sandbox's model 'roles' lines: --shared-env" in said
    assert hs.p(".agent-sandbox").read_text() == before and "[connect:setup]" not in before
