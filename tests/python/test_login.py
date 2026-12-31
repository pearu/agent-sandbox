"""`asb --account NAME --login` (agent_sandbox/install/login.py, T105): what it refuses with nothing made, what it makes, the launch
that it runs, what it removes, and what it says of the account after; and an account's directory, as a
launch is given it (core/accounts.py). The asb that it runs is a stub here; the real one: tests/integration/login.bats."""

import errno
import json
import os
import re
import signal
import subprocess
import sys
import time

import pytest

from conftest import ROOT
from install_harness import BINARY, Host
from path_slug import path_slug

from agent_sandbox.core import Refused, accounts, profiles, state_dir
from agent_sandbox.core.contract import read
from agent_sandbox.install import login
from system_path import a_bwrap

# asb as --login starts it: its words, directory, environment and signals recorded, then by LOGIN what the login does; and the engine's
# answer to the one question that is asked of it
ASB = r"""#!%s -I
import json, os, signal, sys
home = os.environ["HOME"]
if sys.argv[1] == "__query":
    with open(home + "/asked", "a") as f:
        f.write(" ".join(sys.argv[2:]) + "\n")
    no = {"keeper-stop-idle": "/busy"}[sys.argv[3]]
    sys.exit(int(open(home + no).read()) if os.path.exists(home + no) else 0)
status = signal.pthread_sigmask(signal.SIG_BLOCK, [])
json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(), "env": dict(os.environ), "group": os.getpgrp(), "tty": os.isatty(0),
           "ignored": signal.getsignal(signal.SIGINT) == signal.SIG_IGN, "held": signal.SIGINT in status}, open(home + "/ran", "w"))
stores = os.path.join(home, ".local/state/agent-sandbox/fake", os.getcwd().replace("/", "-").replace(".", "-").replace("_", "-"), "account-login")
os.makedirs(stores + "/config/shut")
open(stores + "/config/shut/x", "w").close()
os.chmod(stores + "/config/shut", 0o500)
exec(open(home + "/login").read()) if os.path.exists(home + "/login") else None
""" % sys.executable

LINES = "command = fakeagent\naccount-paths = .login .lock\nlogin = auth login\n"


class Accounts(Host):
    def __init__(self, tmp, capfd):
        super().__init__(tmp, capfd)
        self.profile("fake", LINES)
        self.accounts = self.state / "fake/accounts"
        self.scratch = self.home / ".cache/agent-sandbox/account-login"
        self.asb = tmp / "asb"
        self.lc_all = ""  # as the engine was called with it
        self.program(self.asb, ASB)

    def does(self, code):
        (self.home / "login").write_text(code)

    def argv(self, *forms):
        return ["login", str(self.asb), "asb", str(self.profiles), "", str(self.asb), str(self.scratch), self.stores.parent.name, self.lc_all, *forms]

    def login(self, *forms, line=("--agent=fake", "--account=work")):
        """(status, what was said), without --login's lead; by FORMS, or else the LINE's."""
        status = login.main(self.argv(*(forms or line))[1:], self.environ)
        out, err = self.capfd.readouterr()
        assert out == ""
        return status, re.sub("(?m)^agent-sandbox: (?!--login: )", "| ", err.replace(str(self.tmp), "T")).replace("agent-sandbox: --login: ", "")

    @property
    def ran(self):
        return json.loads((self.home / "ran").read_text()) if (self.home / "ran").exists() else None

    @property
    def stores(self):
        return self.state / "fake" / path_slug(str(self.scratch.resolve())) / "account-login"

    def nothing(self):
        """Nothing is made, and nothing is run."""
        return self.ran is None and not self.accounts.exists() and not self.scratch.exists()


@pytest.fixture
def h(tmp_path, capfd):
    return Accounts(tmp_path, capfd)


HINT = "if it asks for a code, paste it and press Enter; the code is not shown as you paste it.\n"
WHERE = "~/.local/state/agent-sandbox/fake/accounts/work"
MADE = "made %s, the account 'work' of fake\n" % WHERE
HAS = "the account 'work' of fake has its login: %s/.login\n" % WHERE
NONE = "the account 'work' of fake has no login: there is no %s/.login\n" % WHERE
WRITES = "open(%r, 'w').write('SECRET')"


def writes(h, name="work"):
    return WRITES % str(h.accounts / name / ".login")


# --- the login, whole ---

def test_the_account_is_made_the_login_runs_on_it_and_its_stores_go(h):
    h.does(writes(h))
    h.environ.update(AGENT_SANDBOX_NET="none", AGENT_SANDBOX_CONNECT="config=read-write", AGENT_SANDBOX_X="kept")
    before = signal.getsignal(signal.SIGINT)
    assert h.login() == (0, MADE + HINT + HAS)
    assert signal.getsignal(signal.SIGINT) == before
    assert (h.accounts / "work").stat().st_mode & 0o7777 == 0o700
    r = h.ran
    assert r["argv"] == ["--role", "account-login", "--preset", "isolated", "--account", "work", "fake", "auth", "login"]
    assert r["cwd"] == str(h.scratch) and not list(h.scratch.iterdir())
    env = {k: v for k, v in h.environ.items() if k not in ("AGENT_SANDBOX_NET", "AGENT_SANDBOX_CONNECT")}
    assert {k: v for k, v in r["env"].items() if k not in ("PWD", "SHLVL", "_", "LC_CTYPE")} == env
    assert r["group"] == os.getpgrp() and not r["ignored"] and not r["held"]
    assert not h.stores.parent.exists() and sorted(os.listdir(h.state / "fake")) == ["accounts"]


def test_a_second_login_takes_the_directory_as_it_is(h):
    (h.accounts / "work").mkdir(parents=True)
    (h.accounts / "work").chmod(0o750)
    (h.accounts / "work/history").write_text("mine")
    h.does(writes(h))
    assert h.login() == (0, HINT + HAS)
    assert (h.accounts / "work").stat().st_mode & 0o777 == 0o750 and (h.accounts / "work/history").read_text() == "mine"


def test_a_login_with_no_words_and_an_agent_named_by_its_path(h):
    h.profile("fake", "account-paths = .login\nlogin =\n")
    h.login("--account=work", "--agent=/x/y/fake")
    assert h.ran["argv"] == ["--role", "account-login", "--preset", "isolated", "--account", "work", "/x/y/fake"]


def test_the_agent_that_is_not_named_is_the_default(h):
    h.program(h.bin / "fakeagent", "")
    assert h.login("--account=work")[0] == 1 and h.ran["argv"][-3:] == ["fake", "auth", "login"]


@pytest.mark.parametrize("does, there, status, said", [
    ("", None, 1, NONE), ("sys.exit(7)", None, 7, "the login ended with status 7\n" + NONE),
    ("sys.exit(7)", "file", 7, "the login ended with status 7\n" + HAS), ("", "file", 0, HAS), ("", "link", 0, HAS),
    ("", "dangling", 1, NONE), ("", "directory", 1, NONE), ("os.kill(os.getpid(), 15)", None, 143, "the login ended with status 143\n" + NONE)])
def test_what_is_said_of_the_account_and_the_status(h, does, there, status, said):
    at = h.accounts / "work/.login"
    at.parent.mkdir(parents=True)
    if there == "file":
        at.write_text("SECRET")
        at.chmod(0)  # it is not opened
    elif there == "directory":
        at.mkdir()
    elif there:
        (h.tmp / "elsewhere").write_text("") if there == "link" else None
        at.symlink_to(h.tmp / "elsewhere")
    h.does(does)
    assert h.login() == (status, HINT + said)


# --- refused, with nothing made ---

BASE = "the base is still the agent's own native directory, your own login, and asb does not log it in; log in an account: asb --agent %s --account NAME --login\n"
REFUSED = [
    ([], "", BASE % "AGENT"), (["--agent=fake"], "", BASE % "fake"), (["--agent=fake", "--account=-"], "", BASE % "fake"),
    (["--agent=r=fake", "--account=work"], "", "--agent r=fake names a role's agent, and a login has no role: --agent AGENT\n"),
    (["--agent=fake", "--account=r*=work"], "", "--account r*=work names a role's account, and a login has no role: --account NAME\n"),
    (["--agent=fake", "--account=../x"], "", "| --account '../x': '../x' is not an account name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters -- nor '-', the agent's base (your own login)\n"),
    (["--agent=a b", "--account=work"], "", None),
    (["--agent=nosuch", "--account=work"], "", "'nosuch' names no profile. Profiles available in T/profiles: fake\n"),
    (["--account=work"], "", "no agent named, and there is no agent asb can run here (installed: fake): install one, or name one, asb --agent AGENT --account work --login\n"),
    (None, "account-paths = .login\n", "profile 'fake' does not say what starts its agent's login ([agent] login = ARGS, possibly empty)\n"),
    (None, "login = x\n", "profile 'fake' says nothing of which of its agent's files are an account's ([agent] account-paths), so it has no accounts to log in\n"),
    (None, LINES + "by-name-only = no\n", "profile 'fake' is broken: its file is refused: T/profiles/fake/agent-sandbox: [agent] by-name-only = 'no' is not yes\n")]


@pytest.mark.parametrize("forms, agent, why", REFUSED, ids=[str(x[0]) + x[1][-20:].strip() for x in REFUSED])
def test_refused_and_nothing_is_made(h, forms, agent, why):
    if agent:
        h.profile("fake", agent)
    status, said = h.login() if forms is None else h.login(line=forms)
    assert status == 2 and (why is None or said == why) and h.nothing()


def test_a_script_that_is_not_bash(h):
    (h.profiles / "fake/profile.sh").write_text("if then\n")
    assert h.login() == (2, "profile 'fake' is broken: its profile.sh is not bash\n") and h.nothing()


KINDS = [("link", "is a symlink"), ("dangling", "is a symlink"), ("file", "is not a directory")]


def stands(h, at, what):
    """WHAT is no directory of its own, AT."""
    at.parent.mkdir(parents=True, exist_ok=True)
    if what == "file":
        at.write_text("")
    else:
        at.symlink_to(h.tmp / "elsewhere")
        if what == "link":
            (h.tmp / "elsewhere").mkdir()


def untouched(h):
    return h.ran is None and (not (h.tmp / "elsewhere").exists() or not list((h.tmp / "elsewhere").iterdir()))


@pytest.mark.parametrize("level", ["fake", "fake/accounts", "fake/accounts/work"])
@pytest.mark.parametrize("what, why", KINDS)
def test_no_account_is_made_through_a_level_that_is_not_its_own(h, level, what, why):
    stands(h, h.state / level, what)
    assert h.login() == (2, "T/home/.local/state/agent-sandbox/%s %s; an account is a directory of its own, its login's one home\n" % (level, why))
    assert untouched(h) and not h.scratch.exists()


@pytest.mark.parametrize("what, why", KINDS)
def test_the_scratch_project_is_a_directory_of_its_own(h, what, why):
    stands(h, h.scratch, what)
    assert h.login() == (2, "T/home/.cache/agent-sandbox/account-login %s; the scratch project a login runs from is a directory of its own. Remove it, then run this again\n" % why)
    assert untouched(h) and not h.state.exists()


def test_what_is_above_the_scratch_project_may_be_a_link(h):
    (h.tmp / "cache").mkdir()
    (h.home / ".cache").symlink_to(h.tmp / "cache")
    assert h.login()[0] == 1 and h.ran["cwd"] == str(h.tmp / "cache/agent-sandbox/account-login")
    assert not h.stores.parent.exists()  # which are named after the project's own path


@pytest.mark.parametrize("dangling", [False, True])
def test_a_scratch_project_with_a_dot_file_is_refused(h, dangling):
    h.scratch.mkdir(parents=True)
    (h.scratch / ".agent-sandbox").symlink_to("nowhere") if dangling else (h.scratch / ".agent-sandbox").write_text("")
    assert h.login() == (2, "T/home/.cache/agent-sandbox/account-login/.agent-sandbox is there; the scratch project a login runs from has no dot-file, "
                            "so that no project's policy applies to it. Remove it, then run this again\n")
    assert h.ran is None and not h.state.exists()


# --- the agent, installed first ---

def test_an_agent_that_is_not_installed_is_installed_first(h):
    h.profile("fake", LINES + "install = file\n")
    h.release("1.1.0")
    h.does(writes(h))
    status, said = h.login()
    assert status == 0 and said == (
        "fake is not installed for agent-sandbox; installing its pinned version first\n"
        "| --install: downloading fake 1.1.0 for %s-gnu, 0 MB, from file://T/source/1.1.0/asset\n"
        "| --install: fake 1.1.0 is installed at ~/.local/state/agent-sandbox/fake/install/1.1.0/fakeagent, and is now fake's current version\n" % os.uname().machine + MADE + HINT + HAS)
    (h.source / "called").unlink()
    assert h.login() == (0, HINT + HAS) and not (h.source / "called").exists()  # there now


@pytest.mark.parametrize("asset, sum_, status", [(b"tampered", True, 1), (BINARY, False, 1)])
def test_an_install_that_fails_ends_it_with_nothing_of_the_account_made(h, asset, sum_, status):
    h.profile("fake", LINES + "install = file\n")
    d = h.release("1.1.0", size=False)
    (d / "asset").write_bytes(asset)
    if not sum_:
        (d / "sum").unlink()
    got, said = h.login()
    assert got == status and said.splitlines()[-1].startswith("| --install: ") and said.endswith("nothing installed\n") and h.nothing()
    h.profile("fake", LINES + "install = file\n", "1.0\n")
    assert h.login() == (2, "fake is not installed for agent-sandbox; installing its pinned version first\n| profile 'fake': T/profiles/fake/versions: no version is pinned\n"
                            "| --install: profile 'fake' has no pinned version; name one of its versions: asb --install fake@VERSION (listed: 1.0)\n")


def test_an_install_that_is_broken_is_refused_and_not_mended(h):
    h.profile("fake", LINES + "install = file\n")
    h.root.mkdir(parents=True)
    (h.root / "current").symlink_to("../..")
    assert h.login() == (2, "| fake is not installed for agent-sandbox (~/.local/state/agent-sandbox/fake/install/current points at '../..', which is not a version beside it): install it, asb --install fake\n")
    assert h.nothing() and os.readlink(h.root / "current") == "../.."


# --- the stores ---

@pytest.mark.parametrize("does", ["", "sys.exit(7)", "os.kill(os.getpid(), 9)"])
def test_what_a_killed_run_left_goes_first_and_after_however_the_login_ends(h, does):
    h.profile("fake", LINES + "daemon = daemon run\n")
    h.stores.mkdir(parents=True)
    (h.stores / "left").write_text("another account's")
    h.does("assert not os.path.exists(stores + '/left')\n" + does)
    status, said = h.login()
    assert status != 2 and "Traceback" not in said and not h.stores.parent.exists()
    assert (h.home / "asked").read_text().splitlines() == ["asb keeper-stop-idle %s daemon run" % h.stores] * 2  # with what marks a daemon, which holds the keeper too


@pytest.mark.parametrize("does, why", [
    ("os.chmod(stores + '/config/shut', 0o700); __import__('shutil').rmtree(stores); open(stores, 'w').close(); ", "not removing the login role's stores: "),
    ("p = os.open(stores, os.O_RDONLY)\nfor i in range(1100):\n    os.mkdir('d', dir_fd=p); q = os.open('d', os.O_RDONLY, dir_fd=p); os.close(p); p = q\n", "could not remove all of ")])
def test_stores_that_cannot_be_removed_take_nothing_from_a_login_that_succeeded(h, does, why):
    h.does(does + writes(h))
    status, said = h.login()
    assert status == 0 and said.endswith(HAS) and "\n" + why in said and "still at" not in said
    assert h.login()[0] in (1, 2)  # and so it is not said: the next one is refused for it


def test_whatever_fails_after_a_login_that_succeeded_it_is_said_to_be_there(h, monkeypatch):
    """A stub: no more processes, as the engine is asked for the keeper."""
    def ask(engine, *words):
        if (h.home / "ran").exists():
            raise OSError(errno.EAGAIN, "Resource temporarily unavailable")
        return 0, ""
    monkeypatch.setattr(login.Engine, "ask", ask)
    h.does(writes(h))
    status, said = h.login()
    assert status == 0 and said.endswith(HAS) and "\ncould not remove T/" in said and ": Resource temporarily unavailable\n" in said


def test_a_ctrl_c_while_the_stores_are_removed_is_passed_over(h):
    """Typed as the engine answers for the keeper: the login is over, and what it left is another account's to find."""
    h.program(h.asb, ASB.replace('    with open(home + "/asked", "a") as f:', '    if os.path.exists(home + "/ran"):\n        os.killpg(os.getpgrp(), signal.SIGINT)\n    with open(home + "/asked", "a") as f:'))
    h.does(writes(h))
    p = process(h)
    said = p.communicate(timeout=20)[0]
    assert p.returncode == 0 and "has its login" in said and "still at" not in said and not h.stores.parent.exists()


@pytest.mark.parametrize("lc_all", ["", "et_EE.ISO-8859-1"])
def test_the_login_has_the_locale_that_asb_was_called_in(h, lc_all):
    h.lc_all = lc_all
    h.environ["LC_ALL"] = "C"  # as _as_package has it for this process, where the locale is not UTF-8
    h.login()
    assert h.ran["env"].get("LC_ALL", "") == lc_all


def test_the_projects_directory_stays_where_another_role_is_in_it(h):
    (h.stores.parent / "other").mkdir(parents=True)
    h.login()
    assert os.listdir(h.stores.parent) == ["other"]


def test_a_bubblewrap_that_no_login_could_start_under_refuses_before_anything_is_made(h):
    a_bwrap(h.bin, "bubblewrap 0.11.1")
    status, said = h.login()
    assert status == 1 and said.startswith("| bubblewrap 0.11.1 (T/bin/bwrap) is below 0.12.0") and h.nothing() and not (h.home / "asked").exists()


def test_a_login_that_runs_already_is_not_ended(h):
    h.stores.mkdir(parents=True)
    (h.home / "busy").write_text("1")
    status, said = h.login()
    assert (status, said) == (2, "something still runs in the login's role (account-login of T/home/.cache/agent-sandbox/account-login); finish it, or end it with: "
                                 "cd T/home/.cache/agent-sandbox/account-login && asb --role account-login --shutdown fake\n")
    assert h.stores.is_dir() and h.nothing()


def test_stores_that_are_held_after_the_login_are_said_to_stay(h):
    h.does("open(home + '/busy', 'w').write('1'); " + writes(h))
    status, said = h.login()
    assert status == 0 and said == MADE + HINT + "the login role's stores are still at T/home/.local/state/agent-sandbox/fake/%s/account-login, as something still runs there; once it has ended, the next login removes them\n" % h.stores.parent.name + HAS


@pytest.mark.parametrize("level", ["project", "role"])
@pytest.mark.parametrize("what, why", KINDS)
def test_nothing_is_removed_through_a_level_that_is_not_its_own(h, level, what, why):
    at = h.stores if level == "role" else h.stores.parent
    stands(h, at, what)
    if what == "link":
        (h.tmp / "elsewhere/account-login").mkdir()
        (h.tmp / "elsewhere/account-login/mine").write_text("")
    if what != "link" and level == "project":
        assert h.login()[0] in (1, 2)
        return
    status, said = h.login()
    assert status == 2 and said.startswith("not removing the login role's stores: ") and said.endswith(why + "\n") and h.ran is None
    assert what != "link" or (h.tmp / "elsewhere/account-login/mine").exists()


def test_what_is_on_another_file_system_is_not_removed(h, monkeypatch):
    (h.stores / "mounted").mkdir(parents=True)
    (h.stores / "mounted/mine").write_text("")
    real = os.lstat
    monkeypatch.setattr(login.os, "lstat", lambda p, **k: os.stat_result([*real(p, **k)[:2], 99, *real(p, **k)[3:]]) if str(p).endswith("/mounted") else real(p, **k))  # a stub
    status, said = h.login()
    assert status == 1 and said.startswith("could not remove all of T/") and said.endswith("/mounted is on another file system\n") and (h.stores / "mounted/mine").exists()


# --- signals ---

def process(h, ignored=False):
    """--login in a session of its own, by the package's entry point."""
    def before():
        signal.signal(signal.SIGINT, signal.SIG_IGN if ignored else signal.SIG_DFL)
    return subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, "agent_sandbox/__main__.py"), *h.argv("--agent=fake", "--account=work")], env=h.environ,
                            preexec_fn=before, start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def running(h, p):
    until = time.monotonic() + 20
    while not (h.home / "up").exists():
        assert p.poll() is None and time.monotonic() < until, p.communicate()[0]
        time.sleep(0.01)  # wait-ok: an event wait on the login's mark


WAITS = "import time\nopen(home + '/up', 'w').close()\ntime.sleep(60)\n"  # wait-ok: ended by the test's signal


@pytest.mark.parametrize("ignored", [False, True])
def test_a_ctrl_c_is_the_logins_and_the_stores_go_all_the_same(h, ignored):
    h.does("signal.signal(signal.SIGINT, signal.SIG_DFL) if signal.getsignal(signal.SIGINT) != signal.SIG_IGN else None\n" + WAITS)
    p = process(h, ignored)
    running(h, p)
    assert not h.ran["ignored"] and not h.ran["held"]
    os.killpg(p.pid, signal.SIGINT)
    said = p.communicate(timeout=20)[0]
    assert p.returncode == 130 and "--login: the login ended with status 130\n" in said and "has no login" in said and "Traceback" not in said
    assert not h.stores.parent.exists()


def test_after_a_kill_the_next_login_removes_the_stores_first(h):
    h.does(WAITS)
    p = process(h)
    running(h, p)
    os.killpg(p.pid, signal.SIGKILL)
    p.communicate(timeout=20)
    assert (h.stores / "config/shut/x").exists()
    h.does("assert os.listdir(stores) == ['config']\n" + writes(h))
    assert h.login() == (0, HINT + HAS) and not h.stores.parent.exists()


# --- what cannot be written ---

def test_a_directory_that_cannot_be_made_is_said(h):
    if os.geteuid() == 0:
        pytest.skip("root writes everywhere")
    h.accounts.mkdir(parents=True)
    h.accounts.chmod(0o555)
    assert h.login() == (1, "T/home/.local/state/agent-sandbox/fake/accounts/work: Permission denied\n") and h.ran is None
    h.accounts.chmod(0o755)
    (h.home / ".cache").write_text("")
    assert h.login() == (1, MADE + "T/home/.cache/agent-sandbox: Not a directory\n") and h.ran is None


# --- an account's directory, for a launch ---

class Asked:
    def __init__(self, h):
        self.h = h

    def __call__(self, name="work", whence="--account"):
        c = profiles.contract_of(str(self.h.profiles), "fake", self.h.environ)
        try:
            return 0, accounts.directory(c, name, state_dir(self.h.environ), whence, "asb").replace(str(self.h.tmp), "T"), ""
        except Refused as e:
            return e.status, "", e.messages[0].replace(str(self.h.tmp), "T")


SAID = "the account 'work' (--account): "


def test_a_launch_is_given_the_directory_resolved(h):
    (h.tmp / "elsewhere/agent-sandbox/fake/accounts/work").mkdir(parents=True)
    h.environ["XDG_STATE_HOME"] = str(h.tmp / "xdg")
    (h.tmp / "xdg").symlink_to(h.tmp / "elsewhere")
    assert Asked(h)() == (0, "T/elsewhere/agent-sandbox/fake/accounts/work", "")


def test_a_launch_on_an_account_that_is_not_there_is_told_how_to_log_it_in(h):
    assert Asked(h)() == (1, "", SAID + "there is no T/home/.local/state/agent-sandbox/fake/accounts/work for the agent fake: log it in with asb --agent fake --account work --login")
    h.profile("fake", "command = x\n")
    assert Asked(h)(whence="a restart marker") == (1, "", "the account 'work' (a restart marker): profile 'fake' says nothing of which of its agent's files are an account's "
                                                   "([agent] account-paths), so it has no accounts; run it on its base: --account -")


@pytest.mark.parametrize("level", ["fake", "fake/accounts", "fake/accounts/work"])
@pytest.mark.parametrize("what, why", KINDS)
def test_a_launch_takes_no_account_through_a_level_that_is_not_its_own(h, level, what, why):
    stands(h, h.state / level, what)
    if what == "link":
        (h.tmp / "elsewhere/accounts/work").mkdir(parents=True)
    assert Asked(h)() == (1, "", SAID + "T/home/.local/state/agent-sandbox/%s %s; an account is a directory of its own, its login's one home" % (level, why))


@pytest.mark.parametrize("name", ["..", ".", "a/b", "", "-"])
def test_what_is_no_account_name_is_no_directory(h, name):
    h.accounts.mkdir(parents=True)
    assert Asked(h)(name)[:2] == (1, "")


def test_the_shipped_profile_has_accounts_and_a_login():
    with open(os.path.join(ROOT, "profiles/claude/agent-sandbox"), encoding="utf-8") as f:
        c = read("claude", "/x", f.read(), "", "/h", {})
    assert c.login == ("auth", "login") and c.accounts.files[0] == ".credentials.json"
