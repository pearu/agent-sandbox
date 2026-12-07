"""The environment's stages (T76 part 2, init/envs.py): Given, then Resolved with its Conda,
each frozen, and the clones' directories apart (render.EnvDirs, run.dirs). What the types
forbid is held by one mypy run over stage_probe.py; what the stages hold, by the runs.
EnvDirs.rename is today's edrentext, as a function of the run's one text."""

import os
import re
import shutil
import subprocess
import sys

import pytest

from agent_sandbox import core
from agent_sandbox.init import envs
from conftest import ROOT
from dotfile_view import has_item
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


def _today(dirs, text):
    """edrentext as envs.env_dirs computed it before T76 (main 63a0793), verbatim but for
    its inputs: the renamed instances, ENVDIR and the patterns, from DIRS."""
    res, cres = (list(x) for x in dirs.pats)
    edren, envdir = dirs.renamed, dirs.envdir

    def renamed(line):
        for pats in (res, cres):
            m, role = envs._first(pats, line)
            if m and "%s-%s" % (role, m.group(4)) in edren:
                return m.group(1) + envdir + m.group(6)
        return line
    out = "\n".join(map(renamed, core.lines(text)))
    return out + "\n" if text.endswith("\n") else out


@pytest.mark.parametrize("steps, crlf", [
    (["roles --env dev implementer=2", "!rm", "roles --env dev --env-dir _env implementer=2"], False),
    (["roles --env dev implementer=2", "!rm", "roles --env dev --env-dir _env implementer=2"], True),
    (["roles implementer=2", "", "roles implementer=2 --env-dir _env"], False),  # commented out: no environment
])
def test_rename_is_todays_edrentext_and_the_same_text_twice_over(hs, monkeypatch, steps, crlf):
    env = _conda(hs)
    st, said = hs.init(steps[0], env)
    assert st == 0, said
    if steps[1] == "!rm":
        for n in (1, 2):
            p = hs.p(".asb/impl/%d/.env" % n)
            if p.exists():
                shutil.rmtree(p)
    df = hs.p(".agent-sandbox")
    if crlf:
        df.write_bytes(df.read_bytes().replace(b"\n", b"\r\n"))
    seen = []
    real = envs.env_dirs

    def spy(run, doc, shared):
        d = real(run, doc, shared)
        seen.append((d, run.dftext))  # the rename is of the text read, the document's
        return d
    monkeypatch.setattr(envs, "env_dirs", spy)
    st, said = hs.init(steps[2], env)
    assert st == 0, said
    (d, text), = seen
    assert sorted(d.renamed) == ["implementer-1", "implementer-2"]  # in bash_order, as edren was
    once = d.rename(text)
    assert once == _today(d, text) != text
    assert d.rename(text) == once and d.rename(once) == once
    assert "prefix = .asb/impl/1/_env" in once.replace("# ", "")


def test_rename_with_nothing_renamed_is_the_text_itself():
    from agent_sandbox.init.render import EnvDirs
    assert EnvDirs().rename("[a]\r\nx = 1") == "[a]\r\nx = 1"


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
    assert dict(g.query_env) == {"AGENT_SANDBOX_CONDA_BASE": "host"} and e.recorded_base == "host"
    assert e.prefix == str(hs.h / "conda/envs/dev") and isinstance(e.editable, tuple)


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
    assert (g.base, g.base_said, dict(g.query_env)) == ("host", "AGENT_SANDBOX_CONDA_BASE=host", {})
    assert "(from AGENT_SANDBOX_CONDA_BASE)" in said


def test_a_completion_with_a_rename_completes_the_renamed_lines(hs):
    # Completion.plan takes the renamed text where the run renames (EnvDirs.rename), and
    # writes it with the completed lines
    env = _conda(hs)
    st, said = hs.init("roles implementer=2 --no-env", env)
    assert st == 0, said
    st, said = hs.init("roles --env dev --env-dir _env implementer=2", env)
    assert st == 0, said
    text = hs.p(".agent-sandbox").read_text()
    for n in (1, 2):
        # T83: the file in --init's layout -- the item asked of the document
        assert has_item(text, "conda:implementer-%d" % n, "prefix = .asb/impl/%d/_env" % n) and ".asb/impl/%d/.env" % n not in text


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
