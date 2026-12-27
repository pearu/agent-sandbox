"""The host's side of asb --roles (agent_sandbox/roles/watcher.py, #329, #416, #482, T106): each state of each marker, each condition of a restart, what is
typed and run and nothing else, and what is said of it in the marker and in the log. The tmux writes its words down, but in the last part, which has a real one: there the watcher is
the copy that asb leaves, with asb's own files taken away under it. With a real sandbox: tests/integration/roles-restart.bats."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

import pytest

from agent_sandbox.core.external.tmux import Tmux
from agent_sandbox.roles import watcher
from conftest import ROOT
from roles_harness import PLAIN, TMUX, Host, until
from test_stores import started

FILE = "[agent]\ncommand = plain\naccounts = work\n"
STAMP = r"(?m)^agent-sandbox: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d "

# asb: its words and its directory, and if the marker is there; it ends the role as HOME/shut says
ASB = r"""#!%s -I
import json, os, sys
home = os.environ["HOME"]
to = os.path.join(os.getcwd(), ".asb/coord/to")
with open(home + "/asb.said", "a") as f:
    f.write(json.dumps([os.getcwd(), sys.argv[1:], os.path.lexists(to + "/a.restart")]) + "\n")
print("asb's own words")
if os.path.exists(home + "/shut"):
    exec(open(home + "/shut").read())
""" % sys.executable


class Fake(Tmux):
    """A session that is there, whose panes show PANES; what is done in it is written down, and AT a respawn, something."""

    def __init__(self, h, panes=None):
        super().__init__("/nowhere/tmux", "proj", h.env)
        self.h, self.panes, self.done, self.at, self.ok, self.left, self.process = h, panes or {"a": "%1"}, [], lambda: h.runs("a"), True, 10**6, "0"

    def there(self):
        self.left -= 1
        return self.left >= 0

    def pane(self, role):
        self.done.append("pane " + role)
        return self.panes.get(role, "")

    def pid(self, pane):
        return self.process

    def screen(self, pane):
        return "last \x9b\x1b[31mscreen\n\nline 3\n"

    def respawn(self, pane, directory, line):
        self.done.append(("respawn", pane, directory, line))
        if self.ok:
            self.at()
        return self.ok

    def type(self, pane, keys):
        self.done.append(("type", pane, keys))
        return self.ok


class Side:
    def __init__(self, tmp, capfd):
        self.h, self.capfd = Host(tmp), capfd
        self.h.file(FILE)
        self.h.program(self.h.bin / "asb", ASB)
        self.h.env["AGENT_SANDBOX_RESTART_WAIT"] = "0"
        self.h.account("-")
        self.h.account("work")
        self.t = Fake(self.h)
        self.of()

    def of(self, *panes, **kw):
        self.w = watcher.Watcher(self.h.session(*panes, **kw), self.t, str(self.h.state), self.h.env)
        return self

    def mark(self, text="", name="a.restart"):
        (self.h.inbox / name).write_text(text)

    @property
    def marker(self):
        f = self.h.inbox / "a.restart"
        return f.read_text() if f.exists() else None

    @property
    def shut(self):
        f = self.h.home / "asb.said"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    @property
    def lines(self):
        """Of the respawns: what the pane runs, but asb's path and the shell after it."""
        return [x[3].removeprefix(str(self.h.bin / "asb") + " ").removesuffix('; exec "${SHELL:-bash}"') for x in self.t.done if x[0] == "respawn"]

    def look(self, n=1):
        """N looks; the log's lines, their time and the test's directory away."""
        self.capfd.readouterr()
        for _ in range(n):
            self.w.look()
        sys.stdout.flush()
        return re.sub(STAMP, "", self.capfd.readouterr().err).replace(str(self.h.tmp), "T").splitlines()

    def refused(self, why):
        """One look at the marker: the role is not ended, and the marker holds WHY, a line, which is no request."""
        why = "not restarted: %s; it runs on as it was" % why
        assert self.look() == ["role 'a': a restart marker -- " + why.replace(str(self.h.tmp), "T")]
        assert self.shut == [] and self.lines == [] and self.marker == why + "\n" and not why.startswith("account=")
        done = list(self.t.done)
        assert self.look(2) == [] and self.t.done == done  # an answer is not taken
        assert os.listdir(self.h.inbox) == ["a.restart"]


@pytest.fixture
def x(tmp_path, capfd):
    s = Side(tmp_path, capfd)
    yield s
    s.h.end()


SCREEN = ["asb's own words", "role 'a': the last screen of pane %1, before its relaunch:", "last [31mscreen", "", "line 3"]


def done(on="the base", lead=()):
    return [*lead, *SCREEN[1:], "role 'a': a restart marker -- ended it, relaunched it in pane %%1 on %s, its keeper is live, and removed the marker" % on]


# ---- a restart (W3, W8 to W10) ----


def test_a_restart_ends_the_role_and_runs_its_line_again_and_the_marker_goes_last(x):
    x.mark()
    there = []
    x.t.at = lambda: (there.append(x.marker), x.h.runs("a"))
    assert x.look() == done()
    assert x.shut == [[str(x.h.project), ["--profile", "plain", "--role", "a", "--shutdown"], True]]
    assert x.t.done == ["pane a", ("respawn", "%1", str(x.h.project), str(x.h.bin / "asb") + ' --role a --resume; exec "${SHELL:-bash}"')]
    assert there == [""] and x.marker is None
    assert x.look() == []


def test_the_keeper_that_is_waited_for_is_the_roles_own_in_this_project_under_any_profile(x):
    (x.h.profiles / "other").mkdir()
    for role, profile in (("b", "plain"), ("ab", "plain")):
        x.h.runs(role, profile)
    (x.h.state / "plain" / x.h.slug / "b").rename(x.h.state / "plain/-elsewhere-a")  # the role of this name in another project
    (x.h.state / "plain/-elsewhere").mkdir()
    (x.h.state / "plain/-elsewhere-a").rename(x.h.state / "plain/-elsewhere/a")
    x.t.at = lambda: None
    x.mark()
    assert x.look()[-1] == "role 'a': a restart marker -- relaunched in pane %1, but no keeper of it was running within 0 s; see that pane"
    assert x.marker == "relaunched in pane %1, but no keeper of it was running within 0 s; see that pane\n"
    x.t.at = lambda: x.h.runs("a", "newer")  # a profile that this asb never saw
    x.mark()
    assert x.look() == done() and x.marker is None


@pytest.mark.parametrize("wait, seconds", [("7", 7), ("", 30), ("-1", 30), ("x", 30), ("²", 30)])
def test_how_long_the_keeper_is_waited_for(x, monkeypatch, wait, seconds):
    x.h.env["AGENT_SANDBOX_RESTART_WAIT"] = wait
    clock = [0.0]
    monkeypatch.setattr(watcher.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(watcher.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    x.t.at = lambda: None
    x.mark()
    assert x.look()[-1].endswith("running within %d s; see that pane" % seconds) and seconds < clock[0] < seconds + 1


def test_the_panes_launch_is_let_finish_for_five_seconds(x, monkeypatch):
    p = subprocess.Popen(["bash", "-c", "sleep 60; :"])  # wait-ok: ended by the test
    children = "/proc/%d/task/%d/children" % (p.pid, p.pid)
    until(lambda: open(children).read())
    x.t.process, naps = str(p.pid), []

    def nap(s):
        naps.append(s)
        if len(naps) == 7 and p.poll() is None:
            os.kill(int(open(children).read().split()[0]), signal.SIGKILL)
            while os.path.exists(children) and open(children).read():
                pass
    monkeypatch.setattr(watcher.time, "sleep", nap)
    x.t.at = lambda: (naps.append("respawned"), x.h.runs("a"))
    x.mark()
    x.look()
    assert naps == [0.1] * 7 + ["respawned"]
    p.wait()
    q = subprocess.Popen(["bash", "-c", "sleep 60; :"], start_new_session=True)  # wait-ok: ended by the test
    until(lambda: open("/proc/%d/task/%d/children" % (q.pid, q.pid)).read())
    x.t.process = str(q.pid)
    naps.clear()
    x.mark()
    x.look()
    assert naps == [0.1] * 50 + ["respawned"]
    os.killpg(q.pid, signal.SIGKILL)
    q.wait()


@pytest.mark.parametrize("fails, why, respawns", [
    ("sys.exit(3)", "not relaunched: its shutdown failed (status 3; see the log), so its pane was left as it was", 0),
    ("os.kill(os.getpid(), 9)", "not relaunched: its shutdown failed (status 137; see the log), so its pane was left as it was", 0),
    (None, "ended, and not relaunched: tmux could not respawn its pane %1; relaunch it there yourself", 1)])
def test_a_restart_that_fails_on_the_way_is_answered_once(x, fails, why, respawns):
    if fails:
        (x.h.home / "shut").write_text(fails)
    else:
        x.t.ok = False
    x.mark("account=work")
    assert x.look(3)[-1] == "role 'a': a restart marker -- " + why
    assert x.marker == why + "\n" and len(x.shut) == 1 and len(x.lines) == respawns
    x.t.ok = True
    (x.h.home / "shut").unlink(missing_ok=True)
    x.mark()  # the role stays on the account that its pane has
    assert x.look()[-1:] == done()[-1:] and x.lines[-1] == "--role a --resume"


def test_a_marker_that_is_gone_meanwhile_is_not_made_again(x):
    (x.h.home / "shut").write_text("os.unlink(to + '/a.restart'); sys.exit(1)")
    x.mark()
    x.look()
    assert os.listdir(x.h.inbox) == []


def test_the_program_that_ends_a_role_is_not_there(x):
    (x.h.bin / "asb").unlink()
    x.mark()
    assert len(x.look(3)) == 1 and x.marker == "" and x.lines == []


def test_a_served_role_is_run_again_by_its_own_line_and_takes_no_reset(x):
    x.h.profile("dumb", "[agent]\nclear = /clear\n")
    x.of(x.h.pane(profile="dumb"), words=("--serve",))
    x.mark()
    x.mark(name="a.reset")
    assert x.look(2) == done() and x.lines == ["--role a --serve"] and os.listdir(x.h.inbox) == ["a.reset"]


# ---- when a restart ends nothing (W6, W7) ----

BAD = [
    ("account=", "the marker's account= names no account; write account=NAME, one line, or account=- for the base"),
    ("account=a\naccount=b\n", "the marker's account=... is more than one line; write account=NAME, one line"),
    ("account=a\n\n", "the marker's account=... is more than one line; write account=NAME, one line"),
    ("account=a\tb", "the marker's account=... is not printable text; write account=NAME, one line"),
    ("account=a\r\n", "the marker's account=... is not printable text; write account=NAME, one line"),
    ("account=\x1b[31m", "the marker's account=... is not printable text; write account=NAME, one line"),
    ("account=" + "a" * 4089, "the marker's account=... is longer than 4 KiB; write account=NAME, one line")]
NO_NAME = "the marker's account=%s is not an account name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters -- nor '-', the base"
BAD += [("account=" + n, NO_NAME % n) for n in ("a b", "work ", "../x", ".x", "a/b", "--", "/etc")] + [("account=" + "a" * 201, NO_NAME % ("a" * 40 + "..."))]


@pytest.mark.parametrize("text, why", BAD, ids=[repr(t)[:24] for t, _ in BAD])
def test_a_bad_request(x, text, why):
    x.mark(text)
    x.refused(why)


def test_a_profile_that_cannot_resume(x):
    x.h.profile("dumb", "[agent]\n")
    x.of(x.h.pane(profile="dumb"))
    x.mark()
    x.refused("its agent's profile says nothing of how to resume a session ([agent] resume), so its pane would start a new one")


NOT_NOW = ".agent-sandbox is not approved as it is now (review it on the host: asb --trust)"


@pytest.mark.parametrize("how, why", [
    (lambda h: h.file(FILE + "# more\n", approved=False), NOT_NOW), (lambda h: (h.project / ".agent-sandbox").unlink(), NOT_NOW),
    (lambda h: (h.file(None), h.file(FILE, approved=False)), NOT_NOW),
    (lambda h: h.file("[deny:!(a)]\nx.org\n"), None), (lambda h: ((h.project / ".agent-sandbox").unlink(), (h.project / ".agent-sandbox").symlink_to(h.home / "x")), None),
    (lambda h: ((h.project / ".agent-sandbox").unlink(), (h.project / ".agent-sandbox").mkdir()), None)], ids=["changed", "gone", "never", "unreadable", "a link", "a directory"])
@pytest.mark.parametrize("text", ["", "account=work", "account=other"])
def test_a_file_that_is_not_approved_as_it_is(x, how, why, text):
    how(x.h)
    x.mark(text)
    if why:
        x.refused(why)
        return
    x.look()
    assert x.shut == [] and x.lines == [] and x.marker.startswith("not restarted: ") and x.marker.endswith(" (review it on the host: asb --trust); it runs on as it was\n") and x.marker.count("\n") == 1


def test_a_project_with_no_file(x):
    x.h.file(None)
    x.mark()
    assert x.look() == done()
    x.mark("account=work")
    x.t.done.clear()
    assert x.look()[0].startswith("role 'a': a restart marker -- not restarted: the account 'work' is not one") and x.lines == []


LISTS = "%s is not one .agent-sandbox lists for role 'a' (%s), nor its launch account (%s); the user allows it on the host: asb --apply '%s' 'accounts = %s'"


@pytest.mark.parametrize("file, launch, asks, why", [
    ("[agent]\n", "team", "work", LISTS % ("the account 'work'", "no [agent] accounts line", "'team'", "[agent]", "work")),
    ("[agent]\naccounts = team -\n", "-", "work", LISTS % ("the account 'work'", "[agent] accounts = team -", "the base", "[agent]", "team - work")),
    ("[agent]\naccounts = work\n[agent:a]\naccounts = team\n", "-", "work", LISTS % ("the account 'work'", "[agent:a] accounts = team", "the base", "[agent:a]", "team work")),
    ("[agent]\naccounts = team\n", "team", "-", LISTS % ("the base, the user's own login", "[agent] accounts = team", "'team'", "[agent]", "team -")),
    ("[agent]\naccounts = works\n", "-", "work", LISTS % ("the account 'work'", "[agent] accounts = works", "the base", "[agent]", "works work"))])
def test_an_account_that_the_user_did_not_approve_for_the_role(x, file, launch, asks, why):
    x.h.file(file)
    x.of(x.h.pane(launch=launch))
    x.mark("account=" + asks)
    x.refused(why)


def test_the_list_is_read_in_the_text_whose_approval_was_found(x, monkeypatch):
    """The file is changed as soon as it was read once."""
    from agent_sandbox.core import approval
    x.h.file("[agent]\n")
    now, reads = approval.Content.now, []

    def once(project, home):
        c = now(project, home)
        reads.append(1)
        x.h.file(FILE, approved=False)
        return c
    monkeypatch.setattr(approval.Content, "now", once)
    x.mark("account=work")
    x.look()
    assert x.shut == [] and "is not one .agent-sandbox lists" in x.marker and len(reads) == 1


@pytest.mark.parametrize("preset", ["native", "none"])
def test_a_preset_that_binds_no_accounts_directory(x, preset):
    x.of(words=("--preset", preset), preset=preset)
    x.mark("account=work")
    x.refused("the account 'work': its line's --preset %s binds no account's directory; account=- runs it on the base" % preset)
    x.of(x.h.pane(launch="work"), words=("--preset", preset), preset=preset)
    x.h.file("[agent]\naccounts = -\n")
    x.mark("account=-")
    assert x.look() == done() and x.lines == ["--role a --account - --preset %s --resume" % preset]


def test_a_profile_with_no_accounts(x):
    x.h.profile("plain", "[agent]\nresume = x\n")
    x.of()
    x.mark("account=work")
    x.refused("the account 'work': profile 'plain' says nothing of which of its agent's files are an account's ([agent] account-paths), so it has no accounts; account=- runs it on its base")


def test_the_base_of_a_profile_with_no_accounts_is_asked_for_no_login(x):
    x.h.profile("plain", "[agent]\nresume = --resume\n")
    x.of()
    x.mark("account=-")
    assert x.look() == done()


LOGIN = "asb --agent plain --account work --login"
AT = "~/.local/state/agent-sandbox/plain/accounts/work"


def gone(d):
    shutil.rmtree(d)


def linked(d):
    d.rename(d.parent / "elsewhere")
    d.symlink_to(d.parent / "elsewhere")


def login_linked(d):
    (d / "login.json").rename(d / "real")
    (d / "login.json").symlink_to(d / "real")


def login_dir(d):
    (d / "login.json").unlink()
    (d / "login.json").mkdir()


NOT_IN = "the account 'work' is not logged in: its login file login.json is not a file in %s; %s" % (AT, LOGIN)


@pytest.mark.parametrize("how, why", [
    (gone, "the account 'work' (a restart marker): there is no DIR for the agent plain: log it in with " + LOGIN),
    (linked, "the account 'work' (a restart marker): DIR is a symlink; an account is a directory of its own, its login's one home"),
    (lambda d: (d / "login.json").unlink(), NOT_IN), (login_linked, NOT_IN), (login_dir, NOT_IN)], ids=["gone", "a link", "no login", "its login a link", "its login a directory"])
def test_an_account_that_cannot_run_it(x, how, why):
    d = x.h.state / "plain/accounts/work"
    how(d)
    x.mark("account=work")
    x.refused(why.replace("DIR", str(d)))


def test_the_bases_login_and_what_renews_it(x):
    (x.h.home / ".plain/login.json").unlink()
    x.of(x.h.pane(launch="work"))
    x.h.file("[agent]\naccounts = -\n")
    x.mark("account=-")
    x.refused("the base, the user's own login is not logged in: its login file login.json is not a file in ~/.plain; run /login")


def day(ms):
    return time.strftime("%Y-%m-%d", time.localtime(ms // 1000))


def test_a_login_that_has_expired_and_one_that_is_due(x):
    d = x.h.account("work", days=-2)
    x.mark("account=work")
    x.refused("the login of the account 'work' expired on %s; %s" % (day(json.loads((d / "login.json").read_text())["a"]["exp"]), LOGIN))
    for days, left in ((2.5, "3 days"), (0.5, "1 day")):
        x.h.account("work", days=days)
        said = "role 'a': a restart marker -- the login of the account 'work' is due on %s (in %s); %s" % (day(json.loads((d / "login.json").read_text())["a"]["exp"]), left, LOGIN)
        x.mark("account=work")
        assert x.look() == done("the account 'work'", [said])
    for text in ("{}", "no json"):  # when it ends is not known: it goes on
        (d / "login.json").write_text(text)
        x.mark("account=work")
        assert x.look() == done("the account 'work'")


# ---- on which account (W7, W10) ----


def test_a_move_stays_for_this_session(x):
    x.of(x.h.pane(account="team", launch="team"))
    x.h.account("team")
    for text in ("account=work", "", "account=work\n"):
        x.mark(text)
        assert x.look() == done("the account 'work'")
    x.mark("account=team")  # its launch's, which no list has
    assert x.look() == done("the account 'team'")
    assert x.lines == ["--role a --account %s --resume" % n for n in ("work", "work", "work", "team")]


def test_with_no_account_on_its_line_the_files_is_said(x):
    x.h.file(FILE + "[agent:a]\naccount = work\n")
    x.of(x.h.pane(launch="work"))
    x.mark()
    assert x.look() == done("the account 'work'") and x.lines == ["--role a --resume"]
    x.h.file(FILE + "[agent:a]\naccount = -\n")
    x.mark()
    assert x.look() == done()


# ---- what is no request (W2 to W4) ----


@pytest.mark.parametrize("text", [" account=work", "accounts=work", "Account=work", "\n", "not restarted: x\n", "\0", "account"])
def test_any_other_text_is_an_answer_and_is_left(x, text):
    x.mark(text)
    assert x.look(2) == [] and x.t.done == [] and x.marker == text


@pytest.mark.parametrize("make", [os.mkfifo, os.mkdir, lambda f: (f.write_text(""), f.chmod(0))], ids=["a FIFO", "a directory", "unreadable"])
def test_what_cannot_be_read_as_a_file_is_left_and_a_reset_beside_it_is_taken(x, make):
    if os.geteuid() == 0:
        pytest.skip("root reads everything")
    f = x.h.inbox / "a.restart"
    make(f)
    x.mark(name="a.reset")
    assert x.look(2) == ["role 'a': a reset marker -- typed /clear in pane %1, and removed the marker"] and x.shut == [] and os.path.lexists(f)


@pytest.mark.parametrize("make", [os.mkfifo, os.mkdir, lambda f: f.write_text("an answer"), lambda f: None], ids=["a FIFO", "a directory", "an answer", "nothing"])
def test_a_look_leaves_nothing_open_whatever_the_marker_is(x, make):
    make(x.h.inbox / "a.restart")
    before = os.listdir("/proc/self/fd")
    assert x.look(50) == [] and len(os.listdir("/proc/self/fd")) == len(before)


def test_a_link_is_a_request_and_what_it_leads_to_is_neither_read_nor_changed(x):
    v = x.h.home / "victim"
    v.write_text("account=other")
    f = x.h.inbox / "a.restart"
    f.symlink_to(v)
    assert x.look() == done() and not os.path.lexists(f) and v.read_text() == "account=other"
    x.h.file(FILE + "#\n", approved=False)
    f.symlink_to(v)
    x.look()
    assert f.read_text().startswith("not restarted: ") and not f.is_symlink() and v.read_text() == "account=other"


@pytest.mark.parametrize("level", [".asb", ".asb/coord", ".asb/coord/to"])
@pytest.mark.parametrize("outside", [True, False])
def test_no_marker_is_read_through_a_link(x, level, outside):
    """Neither acted on, nor answered, nor removed."""
    x.mark()
    x.mark(name="a.reset")
    at = x.h.project / level
    real = (x.h.home if outside else x.h.project) / "real"
    at.rename(real)
    at.symlink_to(real)
    assert x.look(3) == [] and x.t.done == [] and x.shut == [] and x.marker == ""


def test_a_link_put_on_the_way_while_a_marker_is_judged_leads_nowhere(x):
    to, away = x.h.inbox, x.h.home / "away"
    away.mkdir()
    (away / "a.restart").write_text("mine")

    def swap():
        to.rename(x.h.project / ".asb/coord/was")
        to.symlink_to(away)
        x.h.runs("a")
    x.t.at = swap
    x.mark()
    assert x.look() == done() and (away / "a.restart").read_text() == "mine" and os.listdir(x.h.project / ".asb/coord/was") == []


@pytest.mark.parametrize("name", ["a.restart", "a.reset"])
def test_no_marker_of_a_role_that_no_pane_shows_is_taken(x, name):
    x.t.panes = {"b": "%2"}
    x.mark(name=name)
    assert x.look(2) == [] and x.t.done == ["pane a"] * 2 and os.listdir(x.h.inbox) == [name]


def test_no_directory_no_marker_and_no_word_to_tmux(x):
    assert x.look(3) == []
    (x.h.inbox / "b.restart").write_text("")  # of a role that the session has not
    (x.h.inbox / "implementer-1.md").write_text("account=work")
    assert x.look(3) == [] and x.t.done == [] and x.shut == []


# ---- a marker that stays (W4) ----


def test_a_marker_that_can_be_neither_answered_nor_removed_is_taken_once(x):
    if os.geteuid() == 0:
        pytest.skip("root writes everywhere")
    x.mark()
    x.mark(name="a.reset")
    x.h.inbox.chmod(0o555)
    said = x.look(4)
    stays = "could not be removed (Permission denied); it is not taken again until it has gone"
    assert said[-4:] == [".asb/coord/to/a.restart " + stays, "role 'a': a restart marker -- ended it, relaunched it in pane %1 on the base, its keeper is live",
                         ".asb/coord/to/a.reset " + stays, "role 'a': a reset marker -- typed /clear in pane %1"]
    assert len(x.shut) == 1 and len(x.t.done) == 4
    x.h.inbox.chmod(0o755)
    assert x.look(2) == []
    x.mark("an answer of mine")
    (x.h.inbox / "a.reset").unlink()
    x.look()
    x.mark()
    x.mark(name="a.reset")
    assert len(x.look(2)) == len(done()) + 1 and os.listdir(x.h.inbox) == []


def test_an_answer_that_cannot_be_written(x):
    if os.geteuid() == 0:
        pytest.skip("root writes everywhere")
    x.mark("account=")
    x.h.inbox.chmod(0o555)
    assert x.look(3)[1:] == [".asb/coord/to/a.restart could not be answered (Permission denied); it is not taken again until it has gone"]
    x.h.inbox.chmod(0o755)
    assert x.look(3) == [] and x.marker == "account="


def test_an_answer_that_is_cut_short_leaves_nothing_beside_the_marker(x, monkeypatch):
    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(watcher.os, "rename", full)  # a stub: the disk is full
    x.mark("account=")
    assert x.look(2)[1:] == [".asb/coord/to/a.restart could not be answered (No space left on device); it is not taken again until it has gone"]
    assert os.listdir(x.h.inbox) == ["a.restart"] and x.marker == "account="


def test_one_that_was_answered_is_no_guard_against_the_next(x):
    x.mark("account=")
    x.look()
    x.mark()
    assert x.look() == done()
    x.mark()
    assert x.look() == done()


# ---- a reset (W5) ----


def test_a_reset_types_the_profiles_keys_and_then_the_marker_goes(x):
    x.mark("anything", "a.reset")
    x.t.type = lambda pane, keys: x.t.done.append((pane, keys, os.listdir(x.h.inbox))) or True
    assert x.look(2) == ["role 'a': a reset marker -- typed /clear in pane %1, and removed the marker"]
    assert x.t.done == ["pane a", ("%1", "/clear", ["a.reset"])] and os.listdir(x.h.inbox) == []


def test_a_reset_that_is_a_link_or_a_directory(x):
    (x.h.home / "v").write_text("v")
    (x.h.inbox / "a.reset").symlink_to(x.h.home / "v")
    assert len(x.look()) == 1 and os.listdir(x.h.inbox) == [] and (x.h.home / "v").exists()
    (x.h.inbox / "a.reset").mkdir()  # its keys are typed, once, and that is said
    assert x.look(3)[-1] == "role 'a': a reset marker -- typed /clear in pane %1" and [d for d in x.t.done if d[0] == "type"] == [("type", "%1", "/clear")] * 2


def test_keys_that_tmux_does_not_type(x):
    x.t.ok = False
    x.mark(name="a.reset")
    assert x.look(3) == ["role 'a': a reset marker -- tmux could not type /clear in pane %1"] and os.listdir(x.h.inbox) == ["a.reset"]


def test_a_profile_with_no_fresh_start_gets_none(x):
    x.h.profile("dumb", "[agent]\nresume = x\n")
    x.of(x.h.pane(profile="dumb"))
    x.mark(name="a.reset")
    assert x.look(2) == [] and x.t.done == []


def test_a_restart_comes_before_a_reset_which_waits_for_the_next_look(x):
    x.mark()
    x.mark(name="a.reset")
    assert x.look() == done() and os.listdir(x.h.inbox) == ["a.reset"]
    assert x.look() == ["role 'a': a reset marker -- typed /clear in pane %1, and removed the marker"]


# ---- a look, and the end (W1, W12) ----


def test_it_looks_once_a_second_and_ends_with_the_session(x, monkeypatch):
    naps = []
    monkeypatch.setattr(watcher.time, "sleep", naps.append)
    x.t.left = 3
    x.w.run()
    assert naps == [1] * 3 and x.t.done == []
    assert x.capfd.readouterr().err.endswith(" tmux session 'proj' is gone; no more resets taken\n")


def test_a_look_that_fails_as_nobody_foresaw_is_said_once_and_ends_nothing(x, monkeypatch):
    """A stub: what the program does of itself, at one role's marker, and as tmux is asked for the session."""
    x.t.panes = {"a": "%1", "b": "%2"}
    x.of(x.h.pane("a"), x.h.pane("b"))
    broken = RuntimeError("un\x1bforeseen")

    def asks(name, was=x.t.pane):
        if name == "a":
            raise broken
        return was(name)
    monkeypatch.setattr(x.t, "pane", asks)
    for r in "ab":
        x.mark(name=r + ".reset")
    monkeypatch.setattr(watcher.time, "sleep", lambda s: None)
    x.t.left = 4
    x.w.run()
    said = re.sub(STAMP, "", x.capfd.readouterr().err).splitlines()
    assert said == ["role 'a': a look failed, RuntimeError: unforeseen; the watcher goes on", "role 'b': a reset marker -- typed /clear in pane %2, and removed the marker",
                    "tmux session 'proj' is gone; no more resets taken"]
    answers = iter([OSError(2, "no tmux"), OSError(2, "no tmux"), True, OSError(2, "no tmux"), False])

    def there():
        if isinstance(a := next(answers), OSError):
            raise a
        return a
    monkeypatch.setattr(x.t, "there", there)
    x.w.run()
    assert x.capfd.readouterr().err.count("a look failed, FileNotFoundError") == 2


def test_a_marker_whose_look_failed_on_the_way_is_not_taken_again(x, monkeypatch):
    calls = []

    def breaks(*a, **k):
        calls.append(1)
        raise ValueError("x")
    monkeypatch.setattr(x.t, "screen", breaks)
    x.mark()
    assert x.look(4) == [*SCREEN[1:2], "role 'a': a look failed, ValueError: x; the watcher goes on"] and len(calls) == len(x.shut) == 1 and x.marker == ""


# ---- the copy that asb leaves (W1, W11, G5, R4), in a real tmux ----

real = pytest.mark.skipif(not TMUX, reason="no tmux")

# asb, from a copy of its package: the session is opened, the watcher starts, and it ends as asb does
OPENS = """import importlib.util, json, os, sys
tree, tmux, state, project, slug, asb, profile, env = json.loads(sys.argv[1])
sys.path.insert(0, tree)
from agent_sandbox.core import contract, streams
from agent_sandbox.core.external.tmux import Tmux
from agent_sandbox.roles import watcher
from agent_sandbox.roles.session import Pane, Session
streams()
class Gone:  # as asb's own Python is once an install has replaced it
    def find_spec(self, name, *_):
        raise ImportError("nothing is loaded in the copy: " + name)
run = watcher.Watcher.run
watcher.Watcher.run = lambda self: (sys.meta_path.insert(0, Gone()), run(self))
c = contract.read("plain", tree, profile, "", env["HOME"], {})
s = Session(project, slug, asb, "asb", (), "", tuple(Pane(r, c, "", "", "-") for r in ("a", "b")))
t = Tmux(tmux, "proj", env)
os.open(os.devnull, os.O_RDONLY)
if t.open(project, [(p.role, s.line(p, "")) for p in s.panes]):
    sys.exit(1)
print(watcher.start(s, t, state, env))
"""

# the asb of the panes: it writes its line down, and is a role that runs; and --shutdown ends that
RUNS = r"""#!/bin/bash
role=; for ((i = 1; i <= $#; i++)); do [ "${!i}" != --role ] || { j=$((i + 1)); role="${!j}"; }; done
k="$HOME/.local/state/agent-sandbox/plain/%s/$role/keeper"; mkdir -p "$k"
if [[ "$*" == *--shutdown* ]]; then read -r p _ <"$k/id"; kill "$p"; exit; fi
echo "$*" >>"$HOME/$role.lines"
read -r _ <"/proc/$$/stat"; f=(${REPLY:-$(</proc/$$/stat)}); printf '%%s %%s %%s %%s\n' $$ "${f[21]}" $$ "${f[21]}" >"$k/id.new"; mv "$k/id.new" "$k/id"
printf 'I am %%s \033[1mbold\033[0m\n' "$role"
while read -r x; do echo "$x" >>"$HOME/$role.typed"; done
"""


@pytest.fixture
def live(tmp_path):
    h = Host(tmp_path)
    h.file(FILE)
    h.account("-")
    h.account("work")
    h.env["AGENT_SANDBOX_RESTART_WAIT"] = "20"
    shutil.copytree(os.path.join(ROOT, "agent_sandbox"), h.tmp / "tree/agent_sandbox")
    h.program(h.bin / "asb", RUNS % h.slug)
    assert h.inbox.is_dir()
    yield h
    h.end()


def opens(h, **kw):
    words = [str(h.tmp / "tree"), TMUX, str(h.state), str(h.project), h.slug, str(h.bin / "asb"), PLAIN, h.env]
    p = subprocess.run([sys.executable, "-I", "-c", OPENS, json.dumps(words)], env=h.env, capture_output=True, text=True, timeout=30, **kw)
    assert p.returncode == 0, p.stderr
    log = h.state / ".roles-resets" / (h.slug + ".log")
    assert p.stdout == str(log) + "\n"
    for r in "ab":
        until(lambda r=r: (h.home / (r + ".lines")).exists())
    return log


def watchers(h):
    found = []
    for p in filter(str.isdecimal, os.listdir("/proc")):
        try:
            with open("/proc/%s/cmdline" % p, "rb") as fh:
                line = fh.read()
        except OSError:
            continue
        if b"OPENS" not in line and str(h.tmp / "tree").encode() in line and b"watcher.start" in line:
            found.append(p)
    return found


def answered(h, text, name="a.restart"):
    f = h.inbox / name
    f.with_suffix(".new").write_text(text)
    f.with_suffix(".new").rename(f)

    def now():  # in one step: the watcher may remove it at any moment
        try:
            return f.read_text()
        except FileNotFoundError:
            return None
    until(lambda: now() not in ("", text), 40)
    return now()


@real
def test_it_works_on_with_asbs_tree_its_profiles_and_its_modules_gone(live):
    """Every kind of marker, and every answer: a module that is loaded only when it is wanted would fail here."""
    h = live
    log = opens(h)
    shutil.rmtree(h.tmp / "tree")
    shutil.rmtree(h.profiles)
    t = h.tmux()
    a = t.pane("a")
    until(lambda: "I am a" in t.screen(a))
    assert answered(h, "") is None
    assert answered(h, "account=work") is None
    assert (h.home / "a.lines").read_text().splitlines() == ["--role a", "--role a --resume", "--role a --account work --resume"]
    assert (h.home / "b.lines").read_text() == "--role b\n"
    assert answered(h, "", "a.reset") is None
    until(lambda: (h.home / "a.typed").exists() and (h.home / "a.typed").read_text() == "/clear\n")
    for text, why in (("account=", "names no account"), ("account=other", "is not one .agent-sandbox lists"), ("account=x y", "is not an account name")):
        assert why in answered(h, text)
    h.account("work", days=3)
    assert answered(h, "account=work") is None
    h.account("work", days=-3)
    assert "expired on" in answered(h, "account=work")
    h.account("work")
    h.file("[agent]\n", approved=False)
    assert "not approved as it is now" in answered(h, "")
    h.file(FILE)
    (h.bin / "asb").write_text("#!/bin/sh\nexit 4\n")
    assert "its shutdown failed (status 4" in answered(h, "")
    said = log.read_text()
    assert "is due on" in said and "\x1b" not in said and "I am a bold\n" in said and "look failed" not in said
    subprocess.run([TMUX, "kill-session", "-t", "=proj"], env=h.env, check=True)
    until(lambda: "tmux session 'proj' is gone" in log.read_text())


@real
def test_the_copy_has_a_session_of_its_own_and_no_descriptor_but_its_log(live):
    h = live
    log = opens(h, stdin=subprocess.DEVNULL)
    (w,) = watchers(h)
    until(lambda: len(os.listdir("/proc/%s/fd" % w)) == 3)
    assert {f: os.readlink("/proc/%s/fd/%s" % (w, f)) for f in "012"} == {"0": "/dev/null", "1": str(log), "2": str(log)}
    with open("/proc/%s/stat" % w) as fh:
        f = fh.read().rpartition(")")[2].split()
    assert f[2] == f[3] == w and f[4] == "0" and started(w)  # its own group and session, and no terminal
    assert len(os.listdir("/proc/%s/task" % w)) == 1
    os.kill(int(w), signal.SIGKILL)


@real
def test_a_log_that_cannot_be_written_ends_nothing(live):
    h = live
    log = h.state / ".roles-resets" / (h.slug + ".log")
    log.parent.mkdir(parents=True)
    log.symlink_to("/dev/full")
    opens(h)
    assert "is not one .agent-sandbox lists" in answered(h, "account=other")
    assert answered(h, "") is None
    assert answered(h, "", "a.reset") is None
    assert (h.home / "a.lines").read_text().splitlines() == ["--role a", "--role a --resume"] and len(watchers(h)) == 1


@real
def test_a_session_closed_and_opened_again_at_once_has_one_watcher(live):
    """The first one's goes, though a session of that name is there at its next look: else both would take a marker."""
    h = live
    opens(h)
    (first,) = watchers(h)
    subprocess.run([TMUX, "kill-session", "-t", "=proj"], env=h.env, check=True)
    opens(h)
    until(lambda: first not in watchers(h), 5)
    assert len(watchers(h)) == 1
    assert answered(h, "") is None


@pytest.mark.parametrize("what", ["a link", "no log"])
def test_a_watcher_that_cannot_start_says_why(x, what):
    if what == "a link":
        (x.h.project / ".asb").mkdir()
        (x.h.project / ".asb/coord").symlink_to(x.h.home)
    else:
        x.h.state.mkdir(parents=True, exist_ok=True)
        (x.h.state / ".roles-resets").write_text("")
    with pytest.raises(OSError, match="coord is a symlink" if what == "a link" else "exists"):
        watcher.start(x.w.s, x.t, str(x.h.state), x.h.env)
