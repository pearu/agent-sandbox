"""asb --role R --status (agent_sandbox/roles/status.py, #123, #126, #355, T106): what is said of a role that runs and of one that does not,
from the store, the keeper and /proc; and that nothing a sandbox wrote acts on the terminal. Of a role in a real sandbox:
tests/integration/keeper.bats."""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time

import pytest

from agent_sandbox.core import approval
from agent_sandbox.roles import status
from conftest import ROOT
from path_slug import path_slug
from test_stores import started

DAY = 86400
AGENT = "[agent]\ncommand = plain\nbase = ~/.plain\naccount-paths = login.json\naccount-expiry = login.json a.exp\nlogin-renew = /login\ninstall = file\n"


class Host:
    def __init__(self, tmp, capfd):
        self.capfd, self.home, self.project, self.profiles = capfd, tmp / "home", tmp / "proj", tmp / "profiles"
        for d in (self.home / ".plain", self.project, self.profiles / "plain"):
            d.mkdir(parents=True)
        (self.profiles / "plain/profile.sh").write_text("")
        (self.profiles / "plain/agent-sandbox").write_text(AGENT)
        (self.profiles / "plain/versions").write_text("1.0.0\n1.1.0 pinned\n")
        self.state = self.home / ".local/state/agent-sandbox"
        self.store = self.state / "plain" / path_slug(str(self.project)) / "r"
        self.environ = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        self.children = []

    def words(self, note="", port="8888"):
        return [str(self.profiles), "asb", str(self.project), path_slug(str(self.project)), "plain", "r", note, port]

    def __call__(self, note="", port="8888"):
        """What is said, a line each, its paths neutral; status 0, and nothing on stderr."""
        self.capfd.readouterr()
        assert status.main(self.words(note, port), self.environ) == 0
        sys.stdout.flush()
        out, err = self.capfd.readouterr()
        assert err == ""
        return out.replace(str(self.store), "STORE").replace(str(self.project), "PROJ").splitlines()

    def child(self, *argv, **kw):
        self.children.append(subprocess.Popen(argv, **kw))
        return self.children[-1]

    def runs(self, policy="account\t-\tnowhere\n", payload=None, init=None):
        """A keeper: this process its supervisor, a `sleep` the payload."""
        p = payload or self.child("sleep", "60")
        k = self.store / "keeper"
        k.mkdir(parents=True, exist_ok=True)
        me = "%d %s" % (os.getpid(), started(os.getpid()))
        (k / "id").write_text("%s %d %s %s\n" % (me, p.pid, started(p.pid), me if init is None else "%d %s" % (init.pid, started(init.pid))))
        (k / "policy").write_text(policy)
        (k / "dotfile").write_text("-")
        return p

    def login(self, days, account=""):
        d = self.state / "plain/accounts" / account if account else self.home / ".plain"
        d.mkdir(parents=True, exist_ok=True)
        end = time.time() + days * DAY - 3600
        (d / "login.json").write_text(json.dumps({"a": {"exp": end * 1000}, "secret": "SECRET"}))
        return time.strftime("%Y-%m-%d", time.localtime(end))


@pytest.fixture
def host(tmp_path, capfd, monkeypatch):
    for k in ("LC_ALL", "LC_CTYPE", "XDG_STATE_HOME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LANG", "C.UTF-8")
    h = Host(tmp_path, capfd)
    yield h
    for p in h.children:
        p.kill()
        p.wait()


def before(lines, end="  processes:"):
    return lines[:lines.index(end)]


# ---- a role that does not run (S1, S3) ----


def test_nothing_stored(host):
    assert host() == ["role 'r' of PROJ: not running, and nothing stored"]


def test_a_stopped_role_where_its_stores_are_and_what_it_ran_on(host):
    host.store.mkdir(parents=True)
    first = "role 'r' of PROJ: not running; its stores (%s) are at STORE" % subprocess.check_output(["du", "-sh", host.store], text=True).split()[0]
    assert host() == [first, "  account: none, the base (~/.plain)"]
    (host.store / "agent").write_text("dotfile:[agent:r]\nplain --x y\n")
    (host.store / "version").write_text("plain\t1.0.0\n")
    (host.store / "account").write_text("plain\twork\n")
    assert host()[1:] == ["  agent: plain --x y -- .agent-sandbox [agent:r]", "  version: plain, running 1.0.0, pinned 1.1.0", "  account: work (~/.local/state/agent-sandbox/plain/accounts/work)"]
    (host.store / "agent").write_text("line\nplain\n")
    (host.store / "version").write_text("other\t1.0.0\n")
    (host.store / "account").write_text("plain\té\n")
    assert host()[1:] == ["  agent: plain -- named on the line", "  account: é (~/.local/state/agent-sandbox/plain/accounts/é)"]
    (host.store / "agent").write_text("")
    (host.store / "account").write_text("plain\t../x\n")
    assert len(host()) == 1  # a record that is none says nothing


def test_the_size_of_a_store_with_a_part_that_cannot_be_read_is_said(host):
    (host.store / "work").mkdir(parents=True)
    (host.store / "big").write_bytes(b"x" * 300000)
    (host.store / "work").chmod(0)
    try:
        assert re.search(r"its stores \(\d+K\) are at STORE$", host()[0])
    finally:
        (host.store / "work").chmod(0o700)


@pytest.mark.parametrize("days, said, renewed", [(30, "login valid until %s", False), (3, "login due %s (in 3 days)", True), (1, "login due %s (in 1 day)", True), (-1, "login expired %s", True)])
def test_the_end_of_a_login_is_said_always(host, days, said, renewed):
    host.store.mkdir(parents=True)
    day = host.login(days)
    assert host()[1] == "  account: none, the base (~/.plain), " + said % day + (": run /login" if renewed else "")
    (host.home / ".plain/login.json").unlink()  # each has its own
    host.login(days, "work")
    (host.store / "account").write_text("plain\twork\n")
    out = host()
    assert out[1] == "  account: work (~/.local/state/agent-sandbox/plain/accounts/work), " + said % day + (": asb --agent plain --account work --login" if renewed else "")
    assert "SECRET" not in "".join(out)


def test_a_profile_that_says_no_base_and_no_renewal(host):
    (host.profiles / "plain/agent-sandbox").write_text("[agent]\ncommand = plain\n")
    host.store.mkdir(parents=True)
    assert host()[1:] == ["  account: none, the base"]


# ---- one that runs (S2) ----


def test_a_running_role(host):
    p = host.runs("account\tplain/now\tx\nversion\t1.1.0\tx\n")
    (host.store / "account").write_text("plain\tlast\n")
    (host.store / "agent").write_text("line\nplain\n")
    os.utime(host.store / "keeper/id", (1796205600, 1796205600))
    out = host()
    assert before(out) == ["role 'r' of PROJ: running since %s (supervisor pid %d)" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(1796205600)), os.getpid()),
                           "  agent: plain -- named on the line", "  version: plain 1.1.0", "  account: now (~/.local/state/agent-sandbox/plain/accounts/now)", "  dot-file: none approved when it started"]
    p.kill()
    p.wait()
    assert host()[0].startswith("role 'r' of PROJ: not running; its stores")


def test_the_approved_file_it_started_under_and_whether_that_has_changed(host):
    host.runs()

    def said():
        return before(host())[-1]

    def file(text, approve=True):
        (host.project / ".agent-sandbox").write_text(text)
        if approve:
            approval.Record(str(host.project), str(host.home)).approve(approval.Content.now(str(host.project), str(host.home)))
        return hashlib.sha256(text.encode()).hexdigest()
    one = file("[allow]\na.example\n")
    assert said() == "  dot-file: none approved when it started, changed since"
    (host.store / "keeper/dotfile").write_text(one)
    assert said() == "  dot-file: the approved one of then (%s)" % one[:12]
    then, unapproved = "  dot-file: the approved one of then (%s)" % one[:12], "; .agent-sandbox, or a purpose file it names, is not approved as it is now: review it with asb --trust"
    two = file("[allow]\nb.example\n", approve=False)
    assert said() == then + unapproved
    (host.store / "keeper/dotfile").write_text(two)
    assert said() == "  dot-file: the approved one of then (%s)" % two[:12] + unapproved  # its text is the same
    (host.store / "keeper/dotfile").write_text(one)
    file("[allow]\nb.example\n")
    assert said() == then + ", changed since"  # another is approved
    (host.project / ".agent-sandbox").unlink()
    assert said() == then + unapproved
    approval.Record(str(host.project), str(host.home)).forget()
    assert said() == then + ", changed since"  # to none, and none is approved
    (host.store / "keeper/dotfile").write_text("-")
    assert said() == "  dot-file: none approved when it started"
    (host.project / ".agent-sandbox").symlink_to("/etc/hostname")
    assert said() == "  dot-file: none approved when it started" + unapproved


def test_the_note_the_port_and_the_loop(host):
    p = host.runs()
    assert before(host("a note", "9001"))[-2:] == ["  a note", "  proxy: 127.0.0.1:9001"]
    (host.store / "keeper/own-proxy").write_text("9002\n")
    assert before(host("", "9001"))[-1] == "  proxy: its own, at 127.0.0.1:9002"
    (host.store / "keeper/own-proxy").unlink()
    session = "0f" * 4 + "-0000-0000-0000-" + "a" * 12
    (host.project / "s").write_text(session + "\n")
    loop = "%d %s\nin box.md\ns\n" % (p.pid, started(p.pid))
    (host.store / "serve").write_text(loop)
    line = "  serving: pid %d, a turn of session %%s per change to in box.md" % p.pid
    none = line % "(none yet: the first turn makes it)"
    assert before(host())[-1] == line % session
    for text in ("x" * 36 + "\n", "", session[:-1] + "\n"):
        (host.project / "s").write_text(text)
        assert before(host())[-1] == none
    (host.project / "s").unlink()
    assert before(host())[-1] == none
    (host.project / "elsewhere").write_text(session + "\n")
    (host.project / "s").symlink_to("elsewhere")
    assert before(host())[-1] == none
    (host.project / "s").unlink()
    os.mkfifo(host.project / "s")
    assert before(host())[-1] == none
    (host.store / "serve").write_text(loop.replace(" ", " 1", 1))  # another process with its PID
    assert before(host())[-1] == "  dot-file: none approved when it started"


def test_the_processes_of_its_sandbox_as_text(host):
    """The payload is in this process's PID namespace, whose processes stand for the sandbox's."""
    init = host.child("sleep", "60")
    payload = host.runs(init=init)

    def named(argv0):
        p = host.child("bash", "-c", 'exec -a "$0" sleep 60', argv0)  # wait-ok: a process that only has to live
        until = time.monotonic() + 10
        while not open("/proc/%d/cmdline" % p.pid, "rb").read().startswith(argv0.encode()):  # it is empty for a moment, as the program changes
            assert time.monotonic() < until
            time.sleep(0.01)  # wait-ok: an event wait on the exec
        return "%8d" % p.pid
    dirty, long, first = named("\x1b[2J\x1b[31mIN\u202eSIDE\u009b\nnext"), named("L" * 200), named("bwrap x")
    out = {x[4:12]: x[14:] for x in host()[host().index("  processes:") + 1:]}
    assert out[dirty] == "[2J[31mINSIDE next 60"
    assert out[long] == "L" * 120
    assert "%8d" % init.pid not in out and "%8d" % payload.pid not in out  # the sandbox's own two
    assert out[first] == "bwrap x 60"  # which none is by its name
    assert "%8d" % os.getpid() in out
    assert list(out) == sorted(out, key=int)
    assert all(c.isprintable() for x in host() for c in x)


def test_another_sandboxs_processes_are_none_of_its(host, monkeypatch):
    payload = host.runs()
    real = os.readlink
    monkeypatch.setattr(os, "readlink", lambda p, *a: "pid:[1]" if str(p) == "/proc/%d/ns/pid" % payload.pid else real(p, *a))
    assert host()[-1] == "  processes:"


@pytest.mark.parametrize("gone", ["id", "payload"])
def test_a_role_that_ends_while_it_is_looked_at(host, monkeypatch, gone):
    payload = host.runs()
    if gone == "id":
        monkeypatch.setattr(status, "_since", lambda s: "")
        assert host()[0].startswith("role 'r' of PROJ: not running; its stores")
    else:
        real = os.readlink

        def readlink(p, *a):
            if str(p) == "/proc/%d/ns/pid" % payload.pid:
                raise FileNotFoundError(p)
            return real(p, *a)
        monkeypatch.setattr(os, "readlink", readlink)
        assert host()[-1] == "  processes:"


def test_every_line_is_text_whatever_its_record_holds(host):
    host.runs("account\tplain/k\tx\n")
    (host.store / "agent").write_text("line\npl\x1b[31main\n")
    assert "  agent: pl[31main -- named on the line" in host()


def test_asbs_own_words_are_whole_where_the_locale_is_not_utf_8(host, monkeypatch):
    host.runs()
    (host.store / "agent").write_text("line\npl\u00dbain\n")  # its bytes have a 0x9b
    monkeypatch.setenv("LC_ALL", "C")
    out = host("warning \u2014 role 'r': the host replaced the bundle")
    assert "  warning \u2014 role 'r': the host replaced the bundle" in out
    assert "  agent: plain -- named on the line" in out


# ---- what the engine joined (`printed`) ----


def test_what_a_joined_command_says_is_printed_as_text():
    said = b"one\ttwo\n\x1b[2J\xe2\x80\xaethree\n\n\xff\xc2\x9bfour\nno end"
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "agent_sandbox/__main__.py"), "printed"], input=said, capture_output=True, env={"LANG": "C.UTF-8", "PATH": "/usr/bin:/bin"})
    assert (p.returncode, p.stderr) == (0, b"")
    assert p.stdout.decode().splitlines() == ["    one two", "    [2Jthree", "    ", "    \ufffdfour", "    no end"]


def test_a_line_without_end_is_printed_as_it_comes(capsys):
    assert status.joined(io.BytesIO(b"x" * (1 << 17) + b"\n")) == 0
    assert [len(x) for x in capsys.readouterr().out.splitlines()] == [4 + (1 << 16)] * 2 + [4]
