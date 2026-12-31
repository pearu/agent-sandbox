"""Where the user's sessions are, and that no sandbox is given that (agent_sandbox/core/protected.py, #504, Stage 5a): by a line, or as the working directory (launch/reach.py)."""

import os

import pytest

from agent_sandbox.core import Refused, policy, session_base
from agent_sandbox.core.protected import Guard
from agent_sandbox.launch import reach
from agent_sandbox.trust import Trust, notes
from conftest import ROOT
from plan_harness import World


def test_the_directory_of_the_sessions(tmp_path, monkeypatch):
    me = os.getuid()
    monkeypatch.chdir(tmp_path)
    assert session_base({"AGENT_SANDBOX_SESSION_BASE": "/x//y/."}) == "/x/y" and session_base({"AGENT_SANDBOX_SESSION_BASE": "b"}) == str(tmp_path / "b")
    assert session_base({"XDG_RUNTIME_DIR": str(tmp_path)}) == "%s/agent-sandbox.%d" % (tmp_path, me) and session_base({"XDG_RUNTIME_DIR": str(tmp_path / "none")}) == "/tmp/agent-sandbox.%d" % me
    monkeypatch.setattr(os.path, "isdir", lambda d: d == "/run/user/%d" % me)  # a login's, where no variable names it
    monkeypatch.setattr(os, "access", lambda d, mode: True)
    assert session_base({}) == "/run/user/%d/agent-sandbox.%d" % (me, me)
    monkeypatch.setattr(os, "access", lambda d, mode: mode != os.W_OK)  # one that is there and cannot be written, as the engine has it (_as_session_base)
    assert session_base({}) == "/tmp/agent-sandbox.%d" % me


def guarded(tmp_path):
    for d in ("home/p", "rt/base/session.x", "rt/other"):
        (tmp_path / d).mkdir(parents=True)
    home = str(tmp_path.resolve() / "home")
    return Guard(home, home + "/.local/state/agent-sandbox", home + "/conda", sessions=str(tmp_path.resolve() / "rt/base"))


def test_no_line_gives_the_sessions(tmp_path):
    g, rt = guarded(tmp_path), str(tmp_path.resolve() / "rt")
    for path, how in ((rt, "contains"), (rt + "/base", "is"), (rt + "/base/session.x", "is inside")):
        for mode in ("read-write", "read-only"):
            assert "%s the sandbox's own control plane '%s/base'" % (how, rt) in g.source(path, mode)
    os.symlink(rt + "/base", tmp_path / "home/l")
    assert g.source(str(tmp_path.resolve() / "home/l"), "read-only") and g.source(rt + "/other", "read-write") == ""


def test_what_holds_the_sessions_alone_is_not_the_users_alone(tmp_path):
    """/tmp may be it, where another account can have made a link."""
    g, rt = guarded(tmp_path), str(tmp_path.resolve() / "rt")
    assert g.protected(rt).how == "contains" and not g.users_alone(rt) and g.users_alone(g.home) and g.users_alone(str(tmp_path.resolve()))


def test_the_review_knows_them_too(tmp_path):
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "AGENT_SANDBOX_SESSION_BASE": "/x/sessions"}
    guards = Trust.of(str(tmp_path), os.path.join(ROOT, "profiles"), "asb", "", env).links.guards
    assert guards and all(g.sessions == "/x/sessions" for g in guards)
    t = Trust.of(str(tmp_path), str(tmp_path / "none"), "asb", "", env)
    assert [g.sessions for g in t.links.guards] == ["/x/sessions"]
    facts = Trust.of(str(tmp_path), os.path.join(ROOT, "profiles"), "asb", "claude", env).facts
    assert "contains the sandbox's own control plane '/x/sessions'" in str(notes.notes(policy.read("[connect]\n./d/ = read-only outside:/x\n", facts.contracts), facts))


def test_the_working_directory_is_judged_by_a_places_name_and_by_where_it_leads(tmp_path):
    g, rt = guarded(tmp_path), str(tmp_path.resolve() / "rt")
    (tmp_path / "dot/ssh").mkdir(parents=True)
    os.symlink(tmp_path.resolve() / "dot/ssh", tmp_path / "home/.ssh")
    for d, says in ((rt, "it contains the sandbox's own"), (rt + "/base/session.x", "it is inside"), (str(tmp_path.resolve() / "dot"), "it contains the secret store"), (str(tmp_path.resolve() / "dot/ssh"), "it is the secret store"), (str(tmp_path.resolve()), "(it contains $HOME)"), ("/", "(it contains $HOME)")):
        with pytest.raises(Refused) as e:
            reach.working(d, g)
        assert says in e.value.messages[0] and e.value.messages[0].startswith("refusing to bind '%s' as CWD" % d)
    for d in g.home, g.home + "/p", rt + "/other":
        reach.working(d, g)
    os.symlink(g.home, tmp_path / "lh")
    for h, bound in ((str(tmp_path / "lh"), False), ("/" + g.home, False), (g.home + "/", False), (g.home, True)):  # by another name than HOME has; and where it is to be bound
        with pytest.raises(Refused) as e:
            reach.working(g.home, g._replace(home=h), bound)
        assert "(it is $HOME)" in e.value.messages[0]


def test_a_launch_judges_the_working_tree_where_it_is_bound(tmp_path, capfd):
    """By where it leads, whatever the engine took it for. A home that is not to be bound is none."""
    w = World(tmp_path)
    home, w.project = w.home, w.top / "l"
    for to, why in (home, "is $HOME"), (home.parent, "contains $HOME"):
        w.project.symlink_to(to)
        assert w.ask()[0] == 1 and "refusing to bind '%s' as CWD (it %s)" % (to, why) in capfd.readouterr().err
        w.project.unlink()
    w.project = home / ".ssh"
    w.project.mkdir()
    assert w.ask()[0] == 1 and "as CWD: it is the secret store" in capfd.readouterr().err
    w.project = home
    assert w.ask()[0] == 1 and w.ask(project=False)[0] == 0
