"""asb --roles (agent_sandbox/roles/opening.py; #317, #320, #355, #401, T106): each reason to open nothing, in the order that a user meets them and with tmux never asked to
open; which roles it opens, or that it runs the setup in their place; and what tmux and the watcher get. The engine and tmux are stand-ins. As a user runs it: tests/unit/roles-tmux.bats."""

import json
import os
import pty
import subprocess
import sys

import pytest

from agent_sandbox.core.conda import own_env
from agent_sandbox.roles import opening, watcher
from conftest import ROOT
from roles_harness import PLAIN, Host

# the engine: what it was asked, and its answers, by the query, from HOME/answers
ENGINE = r"""#!%s -I
import json, os, sys
home = os.environ["HOME"]
with open(home + "/engine.said", "a") as f:
    f.write(json.dumps([sys.argv[1:], os.environ.get("LC_ALL")]) + "\n")
status, fields = json.load(open(home + "/answers"))[sys.argv[3]]
sys.stdout.write("".join(x + "\0" for x in fields))
sys.exit(status)
""" % sys.executable


class Roles:
    def __init__(self, tmp, capfd, monkeypatch):
        self.h, self.capfd = Host(tmp), capfd
        monkeypatch.chdir(self.h.project)
        self.engine, self.asb = self.h.program(tmp / "engine", ENGINE), self.h.program(tmp / "asb", "#!/bin/sh\n")
        self.answers(bwrap=[0, []])
        self.h.stand_in()
        self.h.file("[agent]\ncommand = plain\n")
        self.lc_all, self.tools, self.started = "", "", []
        monkeypatch.setattr(watcher, "start", self.start)

    def start(self, s, t, state, env):
        self.started.append((s, t, state, env, bool(self.h.said)))
        return "LOG"

    def answers(self, **kw):
        (self.h.home / "answers").write_text(json.dumps(kw))

    @property
    def asked(self):
        f = self.h.home / "engine.said"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def argv(self, *roles, forms=(), words=(), preset=""):
        return [str(self.h.profiles), "asb", str(self.engine), str(self.asb), self.h.slug, self.tools, self.lc_all, preset, *roles, "--", *forms, "--", *words]

    def __call__(self, *roles, **kw):
        """(status, the lines said)."""
        self.capfd.readouterr()
        status = opening.main(self.argv(*roles, **kw), self.h.env)
        out, err = self.capfd.readouterr()
        assert out == ""
        return status, [x.removeprefix("agent-sandbox: ") for x in err.replace(str(self.h.tmp), "T").splitlines()]

    def refused(self, status, *said, roles=("a",), **kw):
        """Nothing is opened, and tmux is not called at all."""
        (self.h.home / "tmux.said").unlink(missing_ok=True)
        got = self(*roles, **kw)
        assert got == (status, list(said))
        assert not (self.h.home / "tmux.said").exists() and self.started == []

    @property
    def panes(self):
        """{role: its line, but asb's path and the shell after it}."""
        w = self.h.said[-1]
        lines = [w[i + 2].removeprefix(str(self.asb) + " ").removesuffix('; exec "${SHELL:-bash}"') for i in range(len(w) - 2) if w[i:i + 2] == ["bash", "-c"]]
        return dict(zip([w[i + 1] for i in range(len(w)) if w[i] == "@role"], lines, strict=True))


@pytest.fixture
def x(tmp_path, capfd, monkeypatch):
    r = Roles(tmp_path, capfd, monkeypatch)
    yield r
    r.h.end()


# ---- every reason to open nothing (O1) ----

NOT = "--roles: role 'a' cannot start; nothing was opened"


def test_each_reason_in_the_order_that_a_user_meets_them(x):
    """All of them at once, and then one after the other mended."""
    h = x.h
    file = "[agent]\naccount = work\n[connect:a]\n[connect:c]\n"
    h.file(file, approved=False)
    h.profile("plain", "[agent]\nbase = rel\n")
    (h.bin / "plain").unlink()
    (h.bin / "tmux").rename(h.bin / "no-tmux")
    h.env["PATH"] = str(h.bin)
    x.answers(bwrap=[1, []])
    kw = dict(roles=("b",), forms=["--agent=z=plain", "--agent=other", "--account=a=.x"], words=["--resume"], preset="none")
    x.refused(1, ".agent-sandbox is not approved as it is now", "not approved; --roles opens no panes.", **kw)
    h.file(file)
    kw["roles"] = ()
    x.refused(2, "--roles: .agent-sandbox names no supervisor, planner, implementer, reviewer or gate role to open; name the roles: asb --roles ROLE... [ENGINE FLAGS]", **kw)
    kw["roles"] = ("b",)
    x.refused(2, "--roles: role 'b' matches no role section of .agent-sandbox (it has: a c); add [connect:*] if every name should be accepted. Nothing was opened", **kw)
    kw["roles"] = ("a",)
    x.refused(2, "--agent z=plain: 'z' matches none of the roles --roles opens (a); nothing was opened", **kw)
    kw["forms"] = ["--agent=other", "--agent=plain", "--account=a=.x"]
    x.refused(2, "--agent: two agents for every role, 'other' (--agent other) and 'plain' (--agent plain); name it once", **kw)
    kw["forms"] = ["--account=a=.x"]
    x.refused(2, "--account 'a=.x': '.x' is not an account name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters -- nor '-', the agent's base (your own login)", **kw)
    kw["forms"] = []
    x.refused(2, "--roles: no agent for role 'a'. Name it on the line, --agent a=AGENT (or --agent AGENT for every role), or in .agent-sandbox, [agent:a] command = AGENT, "
              "or for every role: asb --apply '[agent]' 'command = AGENT'; nothing was opened", **kw)
    kw["forms"] = ["--agent=/x/other"]
    x.refused(2, "--roles: role 'a': its agent '/x/other' (named on the line) names no profile installed here; profiles available in T/profiles: plain. Nothing was opened", **kw)
    kw["forms"] = ["--agent=plain"]
    status, said = x("a", **{k: v for k, v in kw.items() if k != "roles"})
    assert status == 2 and "plain" in said[0] and "base" in said[0] and said[1:] == [NOT] and h.said == []
    h.profile("plain", "[agent]\n")
    (h.bin / "plain").unlink()
    x.refused(1, "no 'plain' on PATH to run. Install the agent, or name its binary for role 'a': --agent a=/path/to/plain, or in .agent-sandbox, [agent:a] command = /path/to/plain", NOT, **kw)
    h.profile("plain", "[agent]\n")
    x.refused(2, "--roles: role 'a': --resume: profile 'plain' says nothing of how to resume a session ([agent] resume); nothing was opened", **kw)
    h.profile("plain", PLAIN)
    x.refused(2, "--roles: role 'a': the account 'work' (.agent-sandbox [agent] account): --preset none binds no account's directory; --account a=- runs it on the base. Nothing was opened", **kw)
    kw["preset"] = ""
    x.refused(2, "the account 'work' (.agent-sandbox [agent] account): there is no T/home/.local/state/agent-sandbox/plain/accounts/work for the agent plain: log it in with asb --agent plain --account work --login", NOT, **kw)
    h.account("work")
    x.refused(1, "--roles: a would start a sandbox; nothing was opened", **kw)
    assert x.asked[-1][0] == ["__query", "asb", "bwrap"]
    x.answers(bwrap=[0, []])
    x.refused(1, opening.NO_TMUX, **kw)
    (h.bin / "no-tmux").rename(h.bin / "tmux")
    (h.home / "session").touch()
    assert x("a", forms=kw["forms"], words=kw["words"]) == (1, ["a tmux session named 'proj' is already open. To return to it: tmux attach -t proj", "to end it, and every launch in it: tmux kill-session -t proj"])
    assert h.said == []
    (h.home / "session").unlink()
    assert x("a", forms=kw["forms"], words=kw["words"])[0] == 0 and x.panes == {"a": "--role a --agent plain --resume"}


def test_every_role_is_checked_before_anything_is_opened(x):
    x.h.file("[agent]\ncommand = plain\n[agent:b]\ncommand = nosuch\n[connect:a]\n")
    x.refused(2, "--roles: role 'b': its agent 'nosuch' (.agent-sandbox [agent:b]) names no profile installed here; profiles available in T/profiles: plain. Nothing was opened", roles=("a", "b"))
    x.h.file("[agent]\ncommand = plain\n[agent:b]\naccount = gone\n[connect:a]\n")
    status, said = x("a", "b", words=["--preset", "native"], preset="native")
    assert status == 2 and said == ["--roles: role 'b': the account 'gone' (.agent-sandbox [agent:b] account): --preset native binds no account's directory; --account b=- runs it on the base. Nothing was opened"]
    status, said = x("a", "b", forms=["--account=b=gone", "--account=b=-"])
    assert status == 2 and said == ["--account: role 'b' is given two accounts, 'gone' (--account b=gone) and '-' (--account b=-); name it once"]


def test_the_example_is_the_default_agent(x):
    x.h.file("[agent]\n")
    assert x("a")[1][0].endswith("'command = plain'; nothing was opened")


@pytest.mark.parametrize("answer", [[1, []], [127, []], [2, ["x"]]])
def test_only_roles_that_run_need_no_bubblewrap(x, answer):
    x.answers(bwrap=answer)
    x.h.runs("a")
    x.refused(1, "--roles: b c would start a sandbox; nothing was opened", roles=("b", "a", "c"))
    n = len(x.asked)
    assert x("a")[0] == 0 and len(x.asked) == n
    x.h.runs("b", "other")  # that is another agent's
    assert x("b")[0] == 1


def test_the_text_is_read_once_and_is_the_one_approved(x, monkeypatch):
    """A change that comes between the approval and the use is not used (O3)."""
    from agent_sandbox.core import approval
    now = approval.Content.now

    def then(project, home):
        c = now(project, home)
        x.h.file("[agent]\ncommand = other\n", approved=False)
        return c
    monkeypatch.setattr(approval.Content, "now", then)
    assert x("a")[0] == 0 and x.panes == {"a": "--role a"}


def test_no_file_at_all(x):
    x.h.file(None)
    assert x("a", forms=["--agent=plain"])[0] == 0
    assert x(forms=["--agent=plain"])[0] == 2


# ---- which roles (O2) ----


def test_the_projects_own_roles_in_their_order(x):
    names = ("implementer-10", "implementer-2", "reviewer-1", "gate", "supervisor", "planner-01", "planner-1", "planner-x", "writer", "implementer-*", "gate-1", "xsupervisor", "planner-2")
    x.h.file("[agent]\ncommand = plain\n" + "".join("[connect:%s]\n" % n for n in names) + "[deny:gate]\n")
    assert x()[0] == 0
    assert list(x.panes) == ["supervisor", "planner-01", "planner-1", "planner-2", "implementer-2", "implementer-10", "reviewer-1", "gate"]


OWN = "[agent]\ncommand = plain\n[connect:gate]\n"


def setup(x, *argv, **kw):
    """--roles by the package's entry point: another program may take its place. (its status, what was said, the words that asb was run again with, its LC_ALL, and if SIGPIPE is ignored there)."""
    x.h.program(x.asb, '#!/bin/bash\nprintf "%s\\n" "$@" "LC_ALL=$LC_ALL" "$(grep SigIgn /proc/$$/status)" >"$HOME/again"\nexit 5\n')
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "agent_sandbox/__main__.py"), "roles", *x.argv(*argv, **kw)], env=x.h.env, capture_output=True, text=True)
    f = x.h.home / "again"
    return p.returncode, p.stderr.replace(str(x.h.tmp), "T"), f.read_text().splitlines() if f.exists() else None


def test_a_setup_that_has_not_run_runs_here_in_their_place(x):
    x.h.file(OWN + "[conda:setup]\nprefix = ~/env\n")
    x.lc_all = "et_EE.ISO-8859-1"
    status, said, again = setup(x, forms=["--agent=s*=plain", "--agent=gate=plain", "--account=-"], words=["--allow", "a b"])
    assert status == 5 and said.startswith("agent-sandbox: --roles: the setup role has not built the environment at ~/env yet: running asb --role setup\n")
    assert again[:-1] == ["--role", "setup", "--allow", "a b", "--agent", "s*=plain", "--account", "-", "LC_ALL=et_EE.ISO-8859-1"]
    assert not int(again[-1].split()[1], 16) & 1 << 12  # SIGPIPE is at its default there
    assert x.h.said == []
    (x.h.home / "env/conda-meta").mkdir(parents=True)
    assert x(forms=["--agent=setup=plain"])[0] == 0 and x.panes == {"gate": "--role gate"}  # the same line holds after it


def test_the_roles_that_are_named_need_no_setup(x):
    x.h.file(OWN + "[conda:setup]\nprefix = ~/env\n")
    assert x("gate")[0] == 0
    assert x("gate", forms=["--agent=setup=plain"])[0] == 2


@pytest.mark.parametrize("base, shell, path", [
    ("sandbox", {}, None), ("host", {"MAMBA_ROOT_PREFIX": "cb"}, "cb/envs/dev"), ("sandbox", {"MAMBA_ROOT_PREFIX": "cb"}, None), ("host", {"CONDA_PREFIX": "loose"}, "")])
def test_an_environment_by_its_name_is_where_its_conda_has_it(x, base, shell, path):
    """asb's own, or the host's; and none where that one has no base: then the setup is as one that has run."""
    x.h.file(OWN + "[conda:setup]\nname = dev\nbase = %s\n" % base)
    for variable, d in shell.items():
        (x.h.home / d).mkdir()
        x.h.env[variable] = str(x.h.home / d)
    at = own_env(str(x.h.home / ".local/share/agent-sandbox/conda"), "dev", str(x.h.project)) if path is None else str(x.h.home / path)
    status, said, again = setup(x)
    if path == "":
        assert status == 0 and again is None
        return
    assert status == 5 and "has not built the environment at %s yet" % at.replace(str(x.h.home), "~") in said
    os.makedirs(at + "/conda-meta")
    (x.h.home / "again").unlink()
    assert setup(x)[::2] == (0, None)


def test_a_base_that_is_none_opens_nothing(x):
    x.h.file(OWN + "[conda:setup]\nname = dev\n")
    x.h.env["AGENT_SANDBOX_CONDA_BASE"] = "hots"
    assert setup(x)[::2] == (2, None)
    x.refused(2, "AGENT_SANDBOX_CONDA_BASE='hots' is none of host, sandbox", "--roles: which environment the setup role makes could not be told; nothing was opened", roles=())


def test_a_setup_role_with_no_environment_of_its_own(x):
    x.h.file(OWN + "[connect:setup]\n")
    assert x()[0] == 0 and list(x.panes) == ["gate"]


# ---- what the panes get (O4) ----


def test_a_panes_agent_and_account_are_there_where_the_line_named_them(x):
    x.h.profile("other", PLAIN.replace("plain", "other"))
    for n in ("work", "team"):
        x.h.account(n)
    x.h.file("[agent]\ncommand = plain -x\naccount = work\n[agent:c]\ncommand = other\naccount = -\n[connect:*]\n")
    assert x("a", "b", "c", "d1", "d2", forms=["--agent=b=%s" % (x.h.bin / "plain"), "--account=b=team", "--account=d*=-", "--account=d2=team"], words=["--allow", "h"])[0] == 0
    assert x.panes == {"a": "--role a --allow h", "b": "--role b --agent %s --account team --allow h" % (x.h.bin / "plain"), "c": "--role c --allow h",
                       "d1": "--role d1 --account - --allow h", "d2": "--role d2 --account team --allow h"}


@pytest.mark.parametrize("name, session", [("a.b:c", "a_b_c"), ("a b", "a b"), ("-x", "-x")])
def test_the_session_is_named_after_the_directory(x, monkeypatch, name, session):
    d = x.h.tmp / name
    d.mkdir()
    monkeypatch.chdir(d)
    status, said = x("a", forms=["--agent=plain"])
    assert status == 0 and x.h.said[-1][:4] == ["new-session", "-d", "-s", session] and x.h.said[-1][x.h.said[-1].index("-c") + 1] == str(d)
    assert said == ["tmux session '%s': a pane per role (a). To attach to it: tmux attach -t %s" % (session, "'a b'" if " " in session else session)]


def test_a_tmux_of_the_tools_env_is_the_second_choice(x):
    x.tools = str(x.h.tmp / "tools")
    (x.h.tmp / "tools/bin").mkdir(parents=True)
    x.h.program(x.h.tmp / "tools/bin/tmux", '#!/bin/sh\necho theirs >>"$HOME/theirs"\nexit 1\n')
    assert x("a")[0] == 0 and not (x.h.home / "theirs").exists()
    (x.h.bin / "tmux").unlink()
    x.h.env["PATH"] = str(x.h.bin)
    assert x("a")[0] == 1 and (x.h.home / "theirs").exists()


def test_a_tmux_that_fails_ends_it_with_its_status(x):
    (x.h.home / "tmux.fails").write_text("3")
    assert x.h.inbox.is_dir() and x("a") == (3, []) and x.started == []


@pytest.mark.parametrize("lc_all", ["", "et_EE.ISO-8859-1"])
def test_all_that_is_run_has_the_locale_that_asb_was_called_in(x, lc_all):
    x.h.env["LC_ALL"], x.lc_all = "C", lc_all  # as _as_package has it for this process
    x.h.program(x.h.bin / "tmux", '#!/bin/sh\necho "$1 ${LC_ALL-none}" >>"$HOME/env"\n[ "$1" != has-session ]\n')
    assert x("a")[0] == 0 and x.asked[0][1] == (lc_all or None)
    assert (x.h.home / "env").read_text() == "has-session %s\nnew-session %s\n" % ((lc_all or "none",) * 2)


def test_at_a_terminal_it_attaches_and_tmuxs_status_is_asbs(x):
    x.h.program(x.h.bin / "tmux", '#!/bin/sh\necho "$1" >>"$HOME/calls"\ncase "$1" in has-session) exit 1 ;; attach-session) exit 4 ;; esac\n')
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(x.h.project)
        os.execve(sys.executable, [sys.executable, "-I", os.path.join(ROOT, "agent_sandbox/__main__.py"), "roles", *x.argv("a")], x.h.env)
    said = b""
    while True:
        try:
            said += os.read(fd, 4096)
        except OSError:
            break
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 4 and said == b""
    assert (x.h.home / "calls").read_text().split() == ["has-session", "new-session", "attach-session"]


# ---- the watcher (O7) ----

RESTARTS = ("the host takes restarts: an empty .asb/coord/to/ROLE.restart ends the role and runs its pane's line again, resumed, under the approved .agent-sandbox, then goes; "
            "one holding account=NAME does it on the account NAME (- the base), its launch account or one .agent-sandbox's [agent] accounts lists for it; "
            "on a failure its reason is written into it (log: LOG)")


def test_the_watcher_starts_once_the_session_is_there_and_what_it_takes_is_said(x):
    x.h.profile("new", "[agent]\nclear = /new\n")
    x.h.profile("dumb", "[agent]\n")
    x.h.account("work")
    x.h.file("[agent]\ncommand = plain\naccount = work\n[agent:b]\ncommand = new\n[agent:c]\ncommand = dumb\naccount = -\n[connect:*]\n")
    assert x("a")[1][0].startswith("tmux session") and x.started == []  # no markers' directory
    assert x.h.inbox.is_dir()
    status, said = x("a", "b", "c", "d", forms=["--account=b=-", "--account=d=work"], words=["--preset", "shared"], preset="shared")
    assert status == 0 and said[:-1] == [
        "no reset taken for c: their agent's profile says nothing of a fresh start ([agent] clear); a fresh start there is yours to give",
        "the host takes resets: an empty .asb/coord/to/ROLE.reset types the role's fresh start (/clear, /new) in that role's pane, then goes (log: LOG)", RESTARTS]
    (s, t, state, env, after), = x.started
    assert after and t.name == "proj" and state == str(x.h.state) and env["HOME"] == str(x.h.home)
    assert (s.project, s.slug, s.asb, s.invoked, s.words, s.preset) == (str(x.h.project), x.h.slug, str(x.asb), "asb", ("--preset", "shared"), "shared")
    assert [(p.role, p.c.name, p.agent, p.account, p.launch) for p in s.panes] == [("a", "plain", "", "", "work"), ("b", "new", "", "-", "-"), ("c", "dumb", "", "", "-"), ("d", "plain", "", "work", "work")]


def test_served_roles_take_no_reset_and_none_is_missed(x):
    x.h.profile("plain", "[agent]\n")
    assert x.h.inbox.is_dir()
    assert x("a", words=["--serve"])[1][:-1] == [RESTARTS]


@pytest.mark.parametrize("e, why", [(OSError(13, "Permission denied", "/s/x.log"), "/s/x.log: Permission denied"), (OSError(20, "/p/.asb is a symlink"), "/p/.asb is a symlink")])
def test_a_watcher_that_does_not_start(x, monkeypatch, e, why):
    def fails(*_):
        raise e
    monkeypatch.setattr(watcher, "start", fails)
    assert x.h.inbox.is_dir()
    status, said = x("a")
    assert status == 0 and said[:-1] == ["could not start the watcher that takes resets (%s); a fresh start is the role's (/clear) typed in its pane by you" % why,
                                         "could not start the watcher that takes restarts (%s); a restart is yours: end the role and launch it again in its pane" % why]
    assert len(x("a", words=["--serve"])[1]) == 2
