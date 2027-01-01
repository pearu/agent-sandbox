"""Where the user's sessions are, and that no sandbox is given that (agent_sandbox/core/protected.py, #504, Stage 5a): by a line, or as the working directory (launch/reach.py)."""

import os

import pytest

from agent_sandbox.core import Refused, policy, session_base
from agent_sandbox.core.protected import Guard
from agent_sandbox.launch import mounted, reach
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
    assert reach.working(g.home + "/p", g) and reach.working(rt + "/other", g)
    root = g.home + "/.local/share/agent-sandbox/conda"
    for d in "/envs/p/e", "/envs/p/e/lib":  # a project's own environment, which a line may declare
        with pytest.raises(Refused) as e:
            reach.working(root + d, g._replace(root=root))
        assert "as CWD: it is inside the sandbox's own control plane" in e.value.messages[0]
    os.symlink(g.home, tmp_path / "lh")
    assert not any(reach.working(g.home, g._replace(home=h)) for h in (g.home, str(tmp_path / "lh"), "/" + g.home, g.home + "/", g.home + "/p/.."))  # by whatever name


def test_a_launch_binds_the_directory_that_it_began_in_and_never_the_home(tmp_path, capfd):
    """However the engine has it. A launch from the home starts there, by the name that HOME has."""
    w = World(tmp_path)
    home, tree = str(w.home), str(w.project)
    for w.project in home, "/" + home:
        status, _, args = w.ask()
        assert status == 0 and "CWD is $HOME, which is not bound" in capfd.readouterr().err and home not in [args[n + 1] for n, x in enumerate(args) if x.startswith(("--bind", "--ro-bind"))] and args[args.index("--chdir") + 1] == home, w.project
    w.home, w.project = w.top / "l", home
    w.home.symlink_to(home)
    status, _, args = w.ask()
    assert status == 0 and args[args.index("--chdir") + 1] == str(w.home) and home not in [args[n + 2] for n, x in enumerate(args) if x.startswith(("--bind", "--ro-bind"))]  # by the name that it has inside
    w.home, w.project = w.top / "home", "/" + tree
    status, _, args = w.ask()
    assert status == 0 and args[args.index("--chdir") + 1] == tree and ("--bind-judged", tree, tree) in zip(args, args[1:], args[2:])
    (w.home / ".ssh").mkdir()
    for at, why in (w.home.parent, "as CWD (it contains $HOME)"), (w.home / ".ssh", "as CWD: it is the secret store"):
        w.project = str(at)
        assert w.ask()[0] == 1 and why in capfd.readouterr().err


@pytest.mark.parametrize("seen", [True, False])
@pytest.mark.parametrize("turned", ["in/p", "in"])
def test_a_working_directory_at_whose_place_something_else_is_since_refuses_the_launch(tmp_path, capfd, monkeypatch, turned, seen):
    """A link there, or one above it, by a role that writes there; as the question begins, or right behind its first look (SEEN no more). Nobody is asked, and nothing of the place that it leads to is bound."""
    w = World(tmp_path)
    (w.home / "in/p").mkdir(parents=True)
    (w.home / "o/p").mkdir(parents=True)
    w.project = w.home / "in/p"
    assert w.ask()[0] == 0
    at = w.home / turned
    at.rename(w.top / "kept")
    at.symlink_to(w.home / "o")
    if not seen:
        monkeypatch.setattr(mounted, "_is_here", lambda project: True)
    for preset in "shared", "native":
        capfd.readouterr()
        assert w.ask(preset=preset, began=str(w.top))[0] == 1 and "what is at '~/in/p' is not it. Refusing to launch" in capfd.readouterr().err


def test_a_launch_goes_by_the_directory_that_it_stands_in_and_by_no_other_name_for_it(tmp_path, capfd):
    """A shell looks for its own by the name that it had, and may find another directory there, a real one, or nothing: the engine hands that down. However that name is spelled, it is the directory that counts."""
    w = World(tmp_path)
    began = str(w.project)
    for w.project in "/" + began, began + "/", began + "/./":
        assert w.ask(began=began)[0] == 0, w.project
    for w.project, preset in ((w.home / x, p) for x in ("o", "none") for p in ("shared", "native")):
        capfd.readouterr()
        assert w.ask(preset=preset, began=began)[0] == 1 and "the directory in which this launch began was moved or replaced while it started: what is at '~/%s' is not it. Refusing to launch" % w.project.name in capfd.readouterr().err
