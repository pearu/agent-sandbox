"""core.external: the one place the package runs an external program (the user's ruling,
T65 commit 4). Each function, by a fake tool on PATH that records its argv: the command
line is the engine's, the output and status what the caller is given."""

import os
import subprocess
import sys

import pytest

from agent_sandbox import core
from agent_sandbox.core.external import conda, git, process, profile
from system_path import SYSTEM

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
        env = {"PATH": "%s:%s" % (bindir, SYSTEM), "FAKE_LOG": str(log), **settings}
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


@pytest.mark.parametrize("url, host", [
    ("ssh://git@one.example/a/b.git", "one.example"), ("ssh://git@one.example:2222/a", "one.example"), ("ssh://one.example", "one.example"), ("ssh://a@b@one.example/x@y:1", "one.example"), ("git@one.example:a/b.git", "one.example"),
    ("one.example:a@b:c", "one.example"), ("192.0.2.1:/a", "192.0.2.1"), ("h:a", "h"), ("h:a://b", ""),
    ("https://one.example/a", ""), ("https://u@one.example:443/a", ""), ("git+ssh://one.example/a", ""), ("file:///a", ""), ("/a:b", ""), ("./a:b", ""), ("../a:b", ""), ("a/b:c", ""), ("a/x@h:c", ""), ("a", ""), ("", ""), (":a", ""), ("git@:a", ""),
    ("ssh://[2001:db8::1]/a", ""), ("[2001:db8::1]:a", ""), ("-oProxyCommand=x:a", ""), ("one.example-:a", ""), (".one:a", ""), ("one example:a", ""), ("one;x:a", ""), ("one\nx:a", ""), ("ssh://$(x)/a", "")])
def test_ssh_origin_is_the_host_of_a_remote_that_is_reached_by_ssh(fake, url, host):
    env, calls = fake("git", FAKE_OUT_remote=url + "\n")
    assert git.ssh_origin("/p", env) == host
    assert calls() == [["git", "--no-pager", "-c", "core.fsmonitor=false", "-C", "/p", "remote", "get-url", "origin"]]


def test_ssh_origin_is_none_where_git_fails_or_is_not_there(fake, tmp_path, capfd):
    env, _ = fake("git", FAKE_OUT_remote="git@one.example:a\n", FAKE_RC_remote="2")
    assert git.ssh_origin("/p", env) == "" == git.ssh_origin("/p", {"PATH": str(tmp_path)}) and capfd.readouterr().err == ""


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


def test_conda_clone_under_a_root_is_the_roots(fake, tmp_path, capfd):
    env, calls = fake("micromamba", FAKE_OUT_create="the tool's progress\n")  # on stdout: it goes nowhere
    assert conda.clone(str(tmp_path / "bin/micromamba"), "/src", "/p/.env", env, str(tmp_path / "root")) is True
    assert calls() == [["micromamba", "create", "-q", "-y", "-r", str(tmp_path / "root"), "--clone", "/src", "-p", "/p/.env"]]
    said = capfd.readouterr()
    assert said.out == "" and said.err == "the tool's own message\n"  # its output nowhere, its errors said


def test_conda_clone_that_fails(fake, capfd):
    env, calls = fake("conda", FAKE_RC_create="1", FAKE_OUT_create="the tool's progress\n")
    assert conda.clone("conda", "dev", "/p/.env", env) is False
    assert calls() == [["conda", "create", "-q", "-y", "--clone", "dev", "-p", "/p/.env"]]
    assert capfd.readouterr().out == ""  # its output nowhere, as the engine's >/dev/null


def test_condas_base_is_what_it_says_where_it_ends_well(fake, tmp_path):
    env, calls = fake("conda", FAKE_OUT_info="/b\n")
    assert conda.base("conda", env) == "/b" and calls() == [["conda", "info", "--base"]]
    assert conda.base("conda", env | {"FAKE_RC_info": "1"}) == conda.base("mamba", env) == conda.base(str(tmp_path / "none"), env) == ""


def test_a_program_named_by_a_word_is_an_absolute_entrys_of_path(tmp_path, monkeypatch):
    """Whichever directory asb is in; its first word stays as it was given. One by a path is that one."""
    for d in ("here", "one", "two", "three/p"):
        (tmp_path / d).mkdir(parents=True)
    for d in ("here", "two", "three"):
        (tmp_path / d / "p" if d != "three" else tmp_path / "here/q").write_text("#!/bin/sh\necho %s $1\n" % d)
    for f in ("here/p", "here/q", "two/p"):
        (tmp_path / f).chmod(0o755)
    (tmp_path / "one/p").write_text("no program\n")
    monkeypatch.chdir(tmp_path / "here")

    def path(*ds):
        return {"PATH": ":".join(d if d in ("", ".", "../here") else str(tmp_path / d) for d in ds)}

    def said(word, env):
        return process.run([word, "x"], env, stdout=subprocess.PIPE).stdout.decode()
    for ds in (("two",), ("", "two"), (".", "../here", "one", "three", "two", "here")):
        assert said("p", path(*ds)) == "two x\n"
    for env in (path("", ".", "../here", "one", "three"), path()):
        with pytest.raises(FileNotFoundError) as e:
            process.run(["p"], env)
        assert (e.value.filename, e.value.strerror) == ("p", "No such file or directory")
    assert said("./q", path("")) == "three x\n"
    assert process.run(["sh", "-c", "head -c 3 /proc/$$/cmdline"], {"PATH": "/usr/bin:/bin"}, stdout=subprocess.PIPE).stdout == b"sh\0"
    assert process.run(["sh", "-c", "exit 3"], {}).returncode == 3  # with no PATH, the system's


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


@pytest.mark.parametrize("path", [":%s:/usr/bin:/bin", ".:%s:/usr/bin:/bin", "b:%s:/usr/bin:/bin:", "%s:/usr/bin:/bin", "", ":", "b"])
def test_what_is_a_profiles_has_the_absolute_entries_of_path(tmp_path, monkeypatch, path):
    """Its script asked for a word, the check of that script, its resolver; and the programs that they start."""
    cwd, tools, prof, log = tmp_path / "cwd", tmp_path / "tools", tmp_path / "prof", tmp_path / "log"
    for d in (cwd, cwd / "b", tools, prof):
        d.mkdir(parents=True, exist_ok=True)
    for d in (cwd, cwd / "b", tools):
        (d / "curl").write_text("#!/bin/sh\necho %s\n" % d.name)
        (d / "bash").write_text('#!/bin/sh\necho %s >>%s\nexec /bin/bash "$@"\n' % (d.name, log))
        for name in ("curl", "bash"):
            (d / name).chmod(0o755)
    (prof / "profile.sh").write_text('profile_env_pass=("$PATH" "$(curl 2>/dev/null)")\n')
    (prof / "resolve.sh").write_text('echo "$PATH"; curl 2>/dev/null\n')
    (prof / "resolve.sh").chmod(0o755)
    monkeypatch.chdir(cwd)
    absolute = "%s" in path
    env = {"HOME": str(tmp_path), "PATH": path % tools if absolute else path}
    said = ["\n".join(profile.lists(env, str(prof))["profile_env_pass"]).rstrip("\n"), profile.resolved(env, str(prof), "1", "p", "")[1].rstrip("\n")]
    assert profile.is_bash(env, str(prof))
    assert said == (["%s:/usr/bin:/bin\ntools" % tools] * 2 if absolute else [os.defpath] * 2)  # the system's curl says nothing on stdout
    assert set(log.read_text().split() if log.exists() else ()) == ({"tools"} if absolute else set())
