"""asb --role R --delete (agent_sandbox/roles/deletion.py, #126, T106): one role's own directory goes, whole, or it is said what stays and
why; and nothing goes while something runs in the role, or where the engine does not say. The engine is a stand-in here; the
real one's answer: tests/unit/role-verbs.bats, tests/integration/keeper.bats."""

import os
import subprocess
import sys

import pytest

from agent_sandbox.roles import deletion
from path_slug import path_slug
from test_stores import started

END = "asb --role r --shutdown plain"


class Host:
    def __init__(self, tmp, capfd):
        self.tmp, self.capfd, self.home, self.project = tmp, capfd, tmp / "home", tmp / "proj"
        self.home.mkdir()
        self.state = self.home / ".local/state/agent-sandbox"
        self.at = self.state / "plain" / path_slug(str(self.project))
        self.store, self.engine = self.at / "r", tmp / "engine"
        self.environ = {"HOME": str(self.home), "PATH": "/usr/bin:/bin"}
        self.answers("exit 0")

    def answers(self, text):
        """The engine does as the shell text TEXT, and writes down what it was asked."""
        self.engine.write_text('#!/bin/bash\nprintf "%%s|" "$@" >>"%s/asked"\n%s\n' % (self.tmp, text))
        self.engine.chmod(0o755)

    @property
    def asked(self):
        f = self.tmp / "asked"
        return f.read_text().replace(str(self.store), "STORE") if f.exists() else ""

    def fill(self):
        (self.store / "transcripts/own/x").mkdir(parents=True)
        (self.store / "transcripts/own/x/f").write_text("x" * 5000)
        (self.at / "other").mkdir()

    def __call__(self):
        self.capfd.readouterr()
        status = deletion.main(["asb", str(self.engine), path_slug(str(self.project)), "plain", "r", END, "daemon", "run"], self.environ)
        out, err = self.capfd.readouterr()
        assert out == ""
        return status, err.replace(str(self.store), "STORE").replace(str(self.state), "STATE")


@pytest.fixture
def host(tmp_path, capfd, monkeypatch):
    monkeypatch.setenv("LANG", "C.UTF-8")
    monkeypatch.delenv("LC_ALL", raising=False)
    return Host(tmp_path, capfd)


def test_nothing_stored(host):
    assert host() == (0, "agent-sandbox: role 'r' has nothing stored\n")
    assert host.asked == ""


def test_that_one_store_goes_and_no_other(host):
    host.fill()
    status, said = host()
    assert status == 0 and said.startswith("agent-sandbox: role 'r': deleted its stores (") and said.endswith("K, STORE); the next launch starts from the source\n")
    assert os.listdir(host.at) == ["other"]
    assert host.asked == "__query|asb|keeper-stop-idle|STORE|daemon|run|"  # what marks a daemon, which holds the role too


def test_what_cannot_be_read_or_written_goes_too(host):
    host.fill()
    d = host.store / "skills/work/x/work"
    d.mkdir(parents=True)
    (d / "f").write_text("")
    d.chmod(0)
    (host.store / "transcripts/own").chmod(0o500)
    assert host()[0] == 0 and not host.store.exists()


def test_a_tree_of_any_depth_goes(host):
    """A sandbox can make one deeper than a path can say, and than a program that calls itself can follow."""
    host.fill()
    subprocess.run([sys.executable, "-c", "import os\nfor _ in range(5000):\n    os.mkdir('deep'); os.chdir('deep')"], cwd=host.store, check=True)
    assert host()[0] == 0 and not host.store.exists()


def test_a_link_in_it_leads_nowhere(host):
    host.fill()
    mine = host.tmp / "mine"
    mine.mkdir()
    (mine / "f").write_text("")
    (mine / "f").chmod(0o400)
    (host.store / "link").symlink_to(mine)
    (host.store / "transcripts/file").symlink_to(mine / "f")
    assert host()[0] == 0 and not host.store.exists()
    assert (mine / "f").stat().st_mode & 0o777 == 0o400


@pytest.mark.parametrize("level", ["plain", "SLUG", "r"])
@pytest.mark.parametrize("what, why", [("link", "is a symlink"), ("file", "is not a directory")])
def test_nothing_goes_through_a_level_that_is_not_its_own(host, level, what, why):
    host.fill()
    path = {"plain": host.state / "plain", "SLUG": host.at, "r": host.store}[level]
    moved = host.tmp / "moved"
    os.rename(path, moved)
    if what == "link":
        path.symlink_to(moved)
    else:
        path.write_text("")
        if level != "r":  # nothing can be there
            assert host() == (0, "agent-sandbox: role 'r' has nothing stored\n")
            return
    status, said = host()
    assert status == 1 and said.startswith("agent-sandbox: role 'r': not removing its stores: ") and said.endswith(" %s\n" % why)
    assert host.asked == "" and moved.is_dir() and any(moved.iterdir()) and os.path.lexists(path)


# ---- the keeper's word (D1: no answer is no yes) ----


def runs(host):
    me = "%d %s" % (os.getpid(), started(os.getpid()))
    (host.store / "keeper").mkdir()
    (host.store / "keeper/id").write_text("%s %s %s\n" % (me, me, me))


@pytest.mark.parametrize("answer", ["exit 1", "exit 2", "exit 127", "kill -9 $$", "printf 'yes\\0'; exit 1"])
def test_while_the_role_runs_nothing_goes(host, answer):
    host.fill()
    runs(host)
    host.answers(answer)
    assert host() == (1, "agent-sandbox: role 'r' is running; end it first with: %s\n" % END)
    assert (host.store / "transcripts/own/x/f").exists()


@pytest.mark.parametrize("answer", ["exit 1", "exit 2", "kill -9 $$", "echo 'the lock is held' >&2; exit 1"])
def test_where_it_cannot_be_told_nothing_goes_and_that_is_said(host, answer):
    host.fill()
    host.answers(answer)
    status, said = host()
    assert status == 1 and said.endswith("agent-sandbox: role 'r': whether it is running could not be told, so its stores (STORE) are left as they are\n")
    assert (host.store / "transcripts/own/x/f").exists()


# ---- what stays (D2) ----


def test_what_cannot_be_removed_is_said_with_the_reason(host):
    if os.geteuid() == 0:
        pytest.skip("root removes it")
    host.fill()
    host.at.chmod(0o555)
    try:
        assert host() == (1, "agent-sandbox: role 'r': could not remove all of STORE: Permission denied\n")
        assert host.store.exists()
    finally:
        host.at.chmod(0o755)


def test_an_rm_that_leaves_it_is_not_believed(host):
    host.fill()
    (host.tmp / "bin").mkdir()
    (host.tmp / "bin/rm").write_text("#!/bin/sh\nexit 0\n")
    (host.tmp / "bin/rm").chmod(0o755)
    host.environ["PATH"] = "%s/bin:/usr/bin:/bin" % host.tmp
    assert host() == (1, "agent-sandbox: role 'r': could not remove all of STORE: rm failed\n")
