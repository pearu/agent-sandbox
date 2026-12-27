"""core.external: the one place the package runs an external program (the user's ruling,
T65 commit 4). Each function, by a fake tool on PATH that records its argv: the command
line is the engine's, the output and status what the caller is given."""

import os
import sys

import pytest

from agent_sandbox import core
from agent_sandbox.core.external import conda, git, process

FAKE = r"""#!/bin/sh
# record the argv, NUL-separated, one call per line; act on FAKE_<step> settings
{ printf '%s\0' "$(basename "$0")" "$@"; printf '\n'; } >>"$FAKE_LOG"
[ "$1" = --no-pager ] && shift 3
step="$1"; [ "$1" = -C ] && step="$3"
eval "out=\${FAKE_OUT_$(printf %s "$step" | tr -c 'a-z\n' _)}"
eval "rc=\${FAKE_RC_$(printf %s "$step" | tr -c 'a-z\n' _):-0}"
printf '%s' "$out"
echo "the tool's own message" >&2
exit "$rc"
"""


@pytest.fixture
def fake(tmp_path):
    """A fake TOOL on a PATH of its own: (env, the calls' argvs)."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "log"
    log.write_bytes(b"")

    def make(*tools, **settings):
        for t in tools:
            (bindir / t).write_text(FAKE)
            (bindir / t).chmod(0o755)
        env = {"PATH": "%s:/usr/bin:/bin" % bindir, "FAKE_LOG": str(log), **settings}
        calls = lambda: [x.split("\0")[:-1] for x in log.read_text().splitlines()]  # noqa: E731
        return env, calls
    return make


def test_toplevel_is_rev_parses_answer_and_empty_outside_a_repository(fake, capfd):
    env, calls = fake("git", FAKE_OUT_rev_parse="/top/of it\n\n")
    assert git.toplevel("/p", env) == "/top/of it"
    assert calls() == [["git", "-C", "/p", "rev-parse", "--show-toplevel"]]
    assert capfd.readouterr().err == ""  # git's stderr goes nowhere, as the engine's 2>/dev/null
    env, calls = fake("git", FAKE_OUT_rev_parse="/x\n", FAKE_RC_rev_parse="128")
    assert git.toplevel("/p", env) == ""


@pytest.mark.parametrize("out, want", [("a\n", True), ("\"a\\nb\"\n", True), ("", False)])
def test_tracked_is_whether_ls_files_lists_the_literal_path(fake, out, want):
    env, calls = fake("git", FAKE_OUT_ls_files=out)
    assert git.tracked("/p", "*[x]", env) is want
    assert calls() == [["git", "--no-pager", "-c", "core.fsmonitor=false", "-C", "/p", "ls-files", "--", ":(literal)*[x]"]]


def test_clone_shared_clones_then_switches_and_says_gits_messages(fake, capfd):
    env, calls = fake("git")
    assert git.clone_shared("/p", "/p/t", "/p/g", "br", env) is True
    assert calls() == [["git", "-C", "/p", "clone", "-q", "--shared", "--separate-git-dir=/p/g", ".", "/p/t"],
                       ["git", "-C", "/p/t", "switch", "-q", "-c", "br"]]
    assert capfd.readouterr().err == "the tool's own message\n" * 2


@pytest.mark.parametrize("fail, n", [("clone", 1), ("switch", 2)])
def test_clone_shared_is_false_when_a_step_fails_and_switches_not_after_a_failed_clone(fake, fail, n):
    env, calls = fake("git", **{"FAKE_RC_" + fail: "1"})
    assert git.clone_shared("/p", "/p/t", "/p/g", "br", env) is False
    assert len(calls()) == n


def test_config_get_is_the_value_or_empty(fake, capfd):
    env, calls = fake("git", FAKE_OUT_config="A Name\n")
    assert git.config_get("/p", "user.name", env) == "A Name"
    assert calls() == [["git", "-C", "/p", "config", "user.name"]]
    assert capfd.readouterr().err == ""
    env, _ = fake("git", FAKE_RC_config="1")
    assert git.config_get("/p", "user.email", env) == ""


def test_config_set_sets_the_key_in_the_repository_at_path(fake):
    env, calls = fake("git")
    git.config_set("/p/t", "user.email", "a@b", env)
    assert calls() == [["git", "-C", "/p/t", "config", "user.email", "a@b"]]


def test_conda_clone_under_the_sandbox_base_is_micromambas_under_its_root(fake, tmp_path, capfd):
    env, calls = fake("micromamba", FAKE_OUT_create="the tool's progress\n")  # on stdout: it goes nowhere
    assert conda.clone("/src", "/p/.env", env, (str(tmp_path / "root"), str(tmp_path / "bin"))) is True
    assert calls() == [["micromamba", "create", "-q", "-y", "-r", str(tmp_path / "root"), "--clone", "/src", "-p", "/p/.env"]]
    said = capfd.readouterr()
    assert said.out == "" and said.err == "the tool's own message\n"  # its output nowhere, its errors said
    assert conda.tool((1, 2)) == "micromamba"


@pytest.mark.parametrize("by_exe", [True, False])
def test_conda_clone_else_is_conda_exe_or_conda_on_path(fake, tmp_path, by_exe, capfd):
    env, calls = fake("conda", FAKE_RC_create="1", FAKE_OUT_create="the tool's progress\n")
    if by_exe:
        os.rename(tmp_path / "bin" / "conda", tmp_path / "myconda")
        env["CONDA_EXE"] = str(tmp_path / "myconda")
    assert conda.clone("dev", "/p/.env", env) is False
    assert calls() == [["myconda" if by_exe else "conda", "create", "-q", "-y", "--clone", "dev", "-p", "/p/.env"]]
    assert conda.tool(None) == "conda"
    assert capfd.readouterr().out == ""  # its output nowhere, as the engine's >/dev/null


def test_run_says_what_was_said_before_the_programs_own_output(capfd):
    sys.stdout.write("before ")
    sys.stderr.write("err-before ")
    p = process.run(["sh", "-c", "echo child; echo child-err >&2"], {"PATH": "/usr/bin:/bin"})
    assert p.returncode == 0
    said = capfd.readouterr()
    assert said.out == "before child\n" and said.err == "err-before child-err\n"


def test_the_engines_query_runs_through_the_one_runner(monkeypatch):
    seen = []

    def run(argv, env, **kw):
        seen.append((argv, env["X"]))
        return type("P", (), {"returncode": 3, "stdout": b"a\0b\0"})()
    monkeypatch.setattr(process, "run", run)
    assert core.Engine("/e", "asb", {"X": "1"}).ask("q", "w") == (3, ["a", "b"])
    assert seen == [(["/e", "__query", "asb", "q", "w"], "1")]
