"""What install.sh reports of the agents (agent_sandbox/install/agents.py, #6, T108): the line that each profile gets (A1), the default (A2), and an answer
that is whole. How install.sh prints it and asks: tests/unit/installer.bats."""

import os
import subprocess
import sys

import pytest
from conftest import ROOT

from agent_sandbox.install import agents

ENGINE = "/nowhere/agent-sandbox"


class Host:
    def __init__(self, tmp):
        self.tmp, self.home, self.profiles, self.bin = tmp, tmp / "home", tmp / "profiles", tmp / "bin"
        for d in (self.home, self.profiles, self.bin):
            d.mkdir()
        self.root = self.home / ".local/state/agent-sandbox/p/install"
        self.default = self.home / ".config/agent-sandbox/default-agent"
        self.environ = {"HOME": str(self.home), "PATH": "%s:/usr/bin:/bin" % self.bin}

    def profile(self, name="p", agent="", versions=None, script=":\n"):
        d = self.profiles / name
        d.mkdir()
        (d / "profile.sh").write_text(script)
        (d / "agent-sandbox").write_text(agent and "[agent]\n" + agent)
        if versions is not None:
            (d / "versions").write_text(versions)
        return d

    def program(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
        return path

    def version(self, v, binary=True, current=True):
        (self.root / v).mkdir(parents=True)
        if binary:
            self.program(self.root / v / "p")
        if current:
            (self.root / "current").symlink_to(v)

    def set(self, text):
        self.default.parent.mkdir(parents=True, exist_ok=True)
        self.default.write_text(text)

    @property
    def all(self):
        return [(k, t.replace(str(self.tmp), "T")) for k, t in agents.report(str(self.profiles), ENGINE, self.environ)]

    @property
    def lines(self):
        """The profiles' records: the default's away."""
        return [x for x in self.all if "default agent" not in x[1] and x[0] != "ask"]


@pytest.fixture
def h(tmp_path):
    return Host(tmp_path)


# ---- A1: a profile's line, the first that holds ----

@pytest.mark.parametrize("agent, script, said", [
    ("", "if\n", "p: its profile.sh is not bash"),
    ("command = ./a.sh\n", ":\n", "p: its file is refused: T/profiles/p/agent-sandbox: [agent] command = './a.sh' is neither a name nor an absolute path"),
    ("by-name-only = no\ncommand = c\n", ":\n", "p: its file is refused: T/profiles/p/agent-sandbox: [agent] by-name-only = 'no' is not yes")])
def test_a_broken_profile(h, agent, script, said):
    h.profile(agent=agent, script=script)
    (kind, text), = h.lines
    assert kind == "warn" and text.startswith(said)


def test_a_script_is_read_and_never_run(h):
    h.profile(script="touch %s/ran\nreturn 1\n" % h.tmp)
    h.program(h.bin / "p")
    assert h.lines == [("ok", "p: `p` is T/bin/p"), ("named", "p\t-\tp")] and not (h.tmp / "ran").exists()


def test_a_command_that_is_a_path(h):
    h.program(h.profile("ships", "command = {profile}/bin/a.sh # its own\n") / "bin/a.sh")
    h.profile("gone", "command = {profile}/a.sh\n")
    h.program(h.tmp / "opt/x")
    h.profile("other", "command = %s/opt/x\n" % h.tmp)
    h.profile("shipsnot", "command = {profile}2/x\n")
    h.program(h.profiles / "shipsnot2/x")
    assert h.lines == [("warn", "gone: its agent, T/profiles/gone/a.sh, is not there as an executable file"), ("ok", "other: its agent is T/opt/x"), ("ok", "ships: its agent ships with the profile (a.sh)"),
                       ("ok", "shipsnot: its agent is T/profiles/shipsnot2/x")]


@pytest.mark.parametrize("versions, current, kind, said", [
    ("2.0.0\n1.0.0 pinned\n", "1.0.0", "ok", "p 1.0.0, the pin"), ("2.0.0\n1.0.0 pinned\n", "2.0.0", "ok", "p 2.0.0, tested with asb (the pin is 1.0.0)"),
    ("2.0.0 pinned\n1.0.0\n", "1.0.0", "warn", "p 1.0.0, pinned 2.0.0: asb --install p moves to the pin"), ("2.0.0 pinned\n", "1.0.0", "warn", "p 1.0.0, pinned 2.0.0: asb --install p moves to the pin"),
    ("2.0.0 pinned\n", "10.0.0", "warn", "p 10.0.0 (untested with asb; the pin is 2.0.0): once the live tests pass with it, it goes into profiles/p/versions (tests/live/README.md)"),
    ("2.0.0\n", "3.0.0", "warn", "p 3.0.0 (untested with asb): once the live tests pass with it, it goes into profiles/p/versions (tests/live/README.md)"),
    ("1.0.0\n", "1.0.0", "ok", "p 1.0.0"), ("latest pinned\n1.0.0\n", "1.0.0", "ok", "p 1.0.0"), ("1.0.0 pinned\n2.0.0 pinned\n", "1.0.0", "ok", "p 1.0.0"), (None, "1.0.0", "ok", "p 1.0.0")])
def test_the_version_that_asb_installed_against_the_pin(h, versions, current, kind, said):
    h.profile(agent="install = file\n", versions=versions)
    h.version(current)
    h.program(h.bin / "p")  # one on PATH is none of it
    assert h.lines == [(kind, said), ("named", "p\tasb\tp")]


def test_an_agent_that_is_not_installed_is_offered_and_a_damaged_install_is_not(h):
    h.profile(agent="install = file\ncommand = p\n")
    assert h.lines[0] == ("warn", "p: not installed; asb --install p, or it is offered at the first launch")
    h.version("1.0.0", binary=False)
    current = h.root / "current"
    for to in "1.0.0", "../..", "9.9.9", "latest":
        current.unlink()
        current.symlink_to(to)
        assert h.lines[0] == ("warn", "p: not installed; asb --install p"), to


def test_a_command_that_is_a_name_is_looked_up_on_path_as_a_launch_does(h, monkeypatch):
    h.profile(agent="command = c\n")
    not_there = [("warn", "p: `c` is not on PATH"), ("info", "Install it, then re-run. asb runs it once `c` is on PATH (or: asb --profile p /path/to/it)."), ("named", "p\t-\tc")]
    assert h.lines == not_there
    h.program(h.tmp / "rel/c")
    monkeypatch.chdir(h.tmp)
    h.environ["PATH"] = "rel::.:" + h.environ["PATH"]
    assert h.lines == not_there  # nothing of the directory it is run in
    h.program(h.bin / "c")
    assert h.lines == [("ok", "p: `c` is T/bin/c"), ("named", "p\t-\tc")]


def test_a_profile_that_names_no_command(h):
    h.profile(agent="command =\n")
    assert h.lines == [("info", "p: names no command; asb runs it by path only (asb --profile p /path/to/it)")]


def test_the_profiles_by_name_and_no_other_directory(h):
    for n in "b", "a-1", "a", "Other":
        h.profile(n)
    (h.profiles / "empty").mkdir()
    assert [t.split(":")[0] for k, t in h.lines if k == "warn"] == ["a", "a-1", "b"]


# ---- A2: the default ----

def two(h):
    for n in "a", "b":
        h.profile(n)
        h.program(h.bin / n)


def default(h):
    return [x for x in h.all if x not in h.lines]


FILE = "T/home/.config/agent-sandbox/default-agent"


def test_none_is_set(h):
    assert default(h) == []
    two(h)
    h.profile("byname", "by-name-only = yes\ncommand = a\n")
    h.profile("c", "command = not-there\n")
    assert default(h) == [("ask", "a"), ("ask", "b")]
    (h.bin / "b").unlink()
    assert default(h) == [("ok", "the default agent is a, the only one asb can run here")]


@pytest.mark.parametrize("text, kind, said", [
    ("b\n", "ok", "the default agent is b (%s); change it: asb --set-default-agent AGENT" % FILE), (" \tb x\r\n", "ok", "the default agent is b (%s); change it: asb --set-default-agent AGENT" % FILE),
    ("c\n", "warn", "the default agent 'c' (%s) is not one asb can run here (a b); set another: asb --set-default-agent AGENT" % FILE)])
def test_one_is_set(h, text, kind, said):
    two(h)
    h.set(text)
    assert default(h) == [(kind, said)]


def test_one_is_set_and_none_can_run(h):
    h.set("c\n")
    assert default(h) == [("warn", "the default agent 'c' (%s) is not one asb can run here (none); set another: asb --set-default-agent AGENT" % FILE)]


def test_a_default_that_cannot_be_read(h):
    two(h)
    h.default.mkdir(parents=True)
    assert default(h) == [("warn", "the default agent cannot be read (%s: it is not a file); set it again: asb --set-default-agent AGENT" % FILE)]


# ---- the answer ----

def test_the_answer_is_whole_and_closed(h):
    h.profile("é")  # no profile's name
    h.profile(agent="command = c\n")
    argv = [sys.executable, "-I", os.path.join(ROOT, "agent_sandbox/__main__.py"), "agents", str(h.profiles), ENGINE]
    r = subprocess.run(argv, env=h.environ, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    f = r.stdout.decode().split("\0")
    assert (r.returncode, r.stderr, f[-3:]) == (0, b"", ["end", "", ""])
    assert [x for x in zip(f[:-3:2], f[1:-3:2], strict=True)] == list(agents.report(str(h.profiles), ENGINE, h.environ))
    r = subprocess.run(argv[:-1], env=h.environ, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    assert r.returncode != 0 and r.stdout == b""
