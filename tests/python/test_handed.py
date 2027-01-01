"""What one part of a launch hands the next (agent_sandbox/launch/mounted.py, #504, Stage 5a), by the launch's own question: a test of each part by itself does not see that what it is given is another's, or lost.
What the line's answer hands the launch: test_entry.py."""

import os
import pathlib
import pwd

import pytest

from agent_sandbox import trust
from agent_sandbox.launch import broker, session
from agent_sandbox.launch.reach import Ports, Word
from mounts_harness import mounting
from plan_harness import World
from test_broker import Host, said


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def threes(args):
    return list(zip(args, args[1:], args[2:]))


def bound(args, at):
    """What is bound AT the path: (the option, the source)."""
    return [(x[0], x[1]) for x in threes(args) if x[2] == at and mounting(x[0])]


# ---- conda ----

def test_conda_has_the_callers_own_variables_and_a_relative_cache_is_the_projects(w):
    (w.home / "e").mkdir()
    status, _, args = w.ask(conda=("~/e", "read-only", ""), reached={"pkgs": Word("c/./pkgs")}, environ={"CONDA_PYTHON_EXE": "/py"})
    cache = w.path("./c/pkgs")
    assert status == 0 and (w.variables["CONDA_PYTHON_EXE"], w.variables["CONDA_PKGS_DIRS"]) == ("/py", cache) and bound(args, cache)
    at = w.path("~/.cache/agent-sandbox/conda-pkgs")
    assert bound(w.ask(conda=("~/e", "read-only", ""), reached={"pkgs": Word("")})[2], at) and w.variables["CONDA_PKGS_DIRS"] == at  # asb's own is in the home


def test_the_path_inside_is_the_one_that_conda_makes(w):
    inside = w.reach().conda._replace(path="/c/bin:/usr/bin")
    assert w.ask(reached={"conda": inside})[0] == 0 and w.variables["PATH"] == "/c/bin:/usr/bin"


# ---- the profile's script, and the caller ----

def test_what_the_profiles_script_sets_passes_and_refuses_is_handed_on(w, capfd):
    assert w.ask(sets=("A=b",), passed=("MINE",), refuses=("NO",), environ={"MINE": "m", "NO": "n", "OTHER": "o"}, reached={"forward": ("NO",)}, quiet="1")[0] == 0
    assert (w.variables["A"], w.variables["MINE"]) == ("b", "m") and not {"NO", "OTHER"} & w.variables.keys()
    assert "agent-sandbox: not forwarding NO: profile 'pr' sets or refuses it inside the sandbox\n" in capfd.readouterr().err  # with --verbose or not


def test_the_bases_variable_is_there_where_the_caller_moved_the_base(w):
    (w.home / "moved").mkdir()
    status, _, args = w.ask(environ={"PR_HOME": w.path("~/moved")})
    assert status == 0 and w.variables["PR_HOME"] == w.path("~/moved") and bound(args, w.path("~/moved"))


def test_the_locale_is_the_callers_and_not_that_of_asbs_own_python(w):
    assert w.ask(environ={"LC_ALL": "C.UTF-8"}, locale=("et_EE.UTF-8",))[0] == 0 and w.variables["LC_ALL"] == "et_EE.UTF-8"
    assert w.ask(environ={"LC_ALL": "C.UTF-8"})[0] == 0 and "LC_ALL" not in w.variables


# ---- the network, and the filter of system calls ----

@pytest.mark.parametrize("mode, shared", [("none", False), ("open", True), ("proxy", True)])
def test_with_no_network_the_hosts_is_not_shared(w, mode, shared):
    status, _, args = w.ask(reached={"net": Word(mode)})
    assert status == 0 and ("--share-net" in args) is shared and "--unshare-all" in args


def test_the_filter_that_is_lacking_refuses_who_asked_for_it_and_else_is_said(w, capfd):
    place = "%s/f/%s.bpf" % (w.project, os.uname().machine)
    status, _, args = w.ask(reached={"seccomp": Word("on", "AGENT_SANDBOX_SECCOMP")}, environ={"AGENT_SANDBOX_SECCOMP_DIR": "./f"})
    assert (status, args) == (1, None) and " at %s; re-run install.sh" % place in capfd.readouterr().err
    status, _, args = w.ask(reached={"seccomp": Word("on")}, environ={"AGENT_SANDBOX_SECCOMP_DIR": "./f"}, quiet="1")
    assert status == 0 and "--seccomp-file" not in args and " at %s, so this session runs WITHOUT one." % place in capfd.readouterr().err


def test_the_session_has_the_profiles_own_hosts_and_says_what_was_allowed(w, capfd):
    w.on_disk("[allow]\nown.example\n")
    assert w.ask(proxy=("proxy", "8888"), allow=("a.example",))[0] == 0
    hosts = [x for x in (w.top / "session/allow.txt").read_text().splitlines() if not x.startswith("#")]
    assert hosts == ["a.example", "own.example"] and "agent-sandbox: session allowlist: a.example (" in capfd.readouterr().err


def test_under_strict_the_firewall_opens_the_port_of_the_sessions_own_proxy_and_the_ports_are_said(tmp_path, monkeypatch, capfd):
    w = Host(tmp_path)
    monkeypatch.setattr(session, "own_proxy", lambda c, port, environ, say: ("/mitmdump", "9001"))
    w.on_disk("[agent]\nself-contained = yes\n")
    status, _, _ = w.ask(proxy=("proxy", "8888"), reached={"net": Word("strict"), "host_ports": Ports(("5432",))}, programs=w.programs, quiet="1")
    rules = (w.top / "session/firewall").read_text()
    assert status == 0 and "dport 9001" in rules and "8888" not in rules
    assert "strict: host ports the sandbox may reach at 127.0.0.1: 5432" in said(capfd)


# ---- the home, the agent and the tools ----

def test_the_home_is_blank_and_under_native_it_is_the_hosts_and_so_is_tmp(w):
    home = str(w.home)
    args = w.ask()[2]
    assert [(a, b) for a, b in zip(args, args[1:]) if a == "--tmpfs" and b in ("/tmp", home)] == [("--tmpfs", "/tmp"), ("--tmpfs", home)]
    args = w.ask(preset="native")[2]
    assert ("--bind", "/tmp", "/tmp") in threes(args) and bound(args, home) and not {"/tmp", home} & {b for a, b in zip(args, args[1:]) if a == "--tmpfs"}


def test_an_agent_that_asb_installed_is_bound_by_its_version_which_has_its_name_as_the_one_in_use(w):
    top = w.path("~/.local/state/agent-sandbox/pr/install")
    os.makedirs(top + "/1.2/bin")
    pathlib.Path(top + "/1.2/bin/x").touch(0o755)
    status, _, args = w.ask(agent=(top + "/1.2/bin/x", top + "/1.2"))
    assert status == 0 and bound(args, top + "/1.2") and not bound(args, top + "/1.2/bin/x") and ("--symlink", "1.2", top + "/current") in threes(args)


def test_the_tools_that_go_on_the_path_are_named_and_asbs_own_beside_them_are_not(w, capfd):
    slot = w.path("~/.local/share/agent-sandbox/tools/a")
    os.makedirs(slot + "/engine-bin")
    pathlib.Path(slot + "/engine-bin/pasta").touch(0o755)
    assert w.ask(tools=slot)[0] == 0 and w.variables["PATH"] == "/usr/bin:/bin" and "tools env" not in capfd.readouterr().err  # with no program of the user's it is not there
    os.mkdir(slot + "/bin")
    pathlib.Path(slot + "/bin/gh").touch(0o755)
    assert w.ask(tools=slot)[0] == 0 and "agent-sandbox: tools env %s on PATH before the system directories: gh\n" % slot in capfd.readouterr().err


def test_the_agent_stays_read_only_in_a_directory_that_the_profiles_script_gives_to_be_written(w):
    """What comes later covers: else the role could write the program that its next launch runs."""
    (w.home / "d/v").mkdir(parents=True)
    (w.home / "d/v/x").touch(0o755)
    status, _, args = w.ask(binds=(w.path("~/d"),), agent=(w.path("~/d/v/x"), w.path("~/d/v")))
    at = [(x[0], x[2]) for x in threes(args) if mounting(x[0]) and x[2] in (w.path("~/d"), w.path("~/d/v"))]
    assert status == 0 and at == [("--bind-judged", w.path("~/d")), ("--ro-bind-judged", w.path("~/d/v"))]


# ---- a link on the way, and a command that is named ----

@pytest.fixture
def asked(w, monkeypatch):
    """At a terminal, with a link of the project's that nobody has approved: each question, answered with a no."""
    w.link("./l", str(w.top / "ext/d"))
    found = []
    monkeypatch.setattr(trust, "at_a_terminal", lambda: True)
    monkeypatch.setattr("agent_sandbox.trust.links.confirmed", lambda question: found.append(question))
    return found


def test_a_link_that_was_declined_before_in_this_launch_is_not_asked_about_again(w, asked, capfd):
    to = str(w.top / "ext/d")
    line = "\t".join((w.path("./l"), "%s -> %s" % (w.path("./l"), to), to, "dir", "read-only"))
    for declined, times in ((), 1), ((line,), 0):
        asked.clear()
        assert w.ask("./l = read-only", declined=declined)[0] == 1 and len(asked) == times
        assert said(capfd)[-1] == "not approved; refusing to launch."


def test_a_launch_inside_a_sandbox_asks_about_no_link(w, asked):
    status, _, args = w.ask("./l = read-only", inside="1")
    assert (status, asked) == (0, []) and bound(args, str(w.top / "ext/d")) and not os.path.exists(w.view)


def test_the_command_in_a_sentence_has_the_name_by_which_asb_was_called(w, capfd):
    (w.home / "d/f").write_text("one")
    assert w.ask("~/d/ = copy", invoked="agent-sandbox")[0] == 0
    pathlib.Path(w.store.slot("", "copy", w.path("~/d")), "f").write_text("the role's")
    (w.home / "d/f").write_text("two")
    capfd.readouterr()
    assert w.ask("~/d/ = copy", invoked="agent-sandbox")[0] == 0 and [x.rpartition(": ")[2] for x in said(capfd) if "kept" in x] == ["agent-sandbox --reset ~/d/ pr"]


# ---- what the channels and the account are judged beside ----

def test_what_the_line_hands_to_be_said_is_said_with_verbose_or_not(w, capfd):
    assert w.ask(hide=((), ("a name is passed over",)), quiet="1")[0] == 0 and said(capfd) == ["a name is passed over"]


def test_an_empty_one_in_the_place_of_what_is_not_there_is_the_sessions(w):
    at = w.path("~/.pr/cache/hist.md")
    args = w.ask("hist = read-only")[2]
    (_, source), = bound(args, at)
    assert source.startswith(str(w.top / "session/connect/hist/"))


def test_a_link_at_a_channels_source_elsewhere_is_named_as_that(w, capfd):
    (w.home / "far-src").rmdir()
    w.link("~/far-src", "~/o")
    assert w.ask()[0] == 1 and "connect: ~/far-src (the far channel's source) is reached through the symbolic link ~/far-src -> " in capfd.readouterr().err


def test_an_account_that_has_no_directory_is_refused_by_its_name(w, capfd):
    assert w.ask(account=w.account._replace(directory=""))[0] == 1 and "the account 'w': its directory was not resolved" in capfd.readouterr().err


def test_with_an_account_a_hidden_path_behind_a_link_of_the_bases_is_refused_by_the_users_link(tmp_path, capfd):
    """It is made again in the account's directory, which is asb's own, and there it would be covered, and the launch start. From a home that is a link, too."""
    w = World(tmp_path)
    os.makedirs(w.account.directory)
    (w.top / "l").symlink_to(w.home)
    for home in w.home, w.top / "l":
        w.home, w.state = home, home / ".local/state/agent-sandbox"
        w.profile()
        (w.home / ".pr/x").unlink(missing_ok=True)
        w.link("~/.pr/x", "~/o")
        for account in None, w.account._replace(directory=str(w.state / "pr/accounts/w")):
            assert w.ask(account=account, hide=([w.path("~/.pr/x/in")], ()))[0] == 1, (home, account)
            assert "connect: ~/.pr/x/in (a hidden path) is reached through the symbolic link " in capfd.readouterr().err, (home, account)


def test_with_an_account_no_entry_of_the_bases_is_bound_where_the_launch_has_a_place(w):
    (w.home / ".pr/own").mkdir()
    (w.home / ".pr/there").mkdir()
    args = w.ask(account=w.account, hide=([w.path("~/.pr/own")], ()))[2]
    assert bound(args, w.path("~/.pr/there")) and not bound(args, w.path("~/.pr/own"))


def test_with_asbs_state_outside_a_home_that_is_a_link_the_view_of_an_account_names_the_base_where_it_leads(tmp_path):
    """As the base's own line has it: the home a link, and asb's state outside it."""
    w = World(tmp_path)
    (w.top / "l").symlink_to(w.home)
    w.home, w.state = w.top / "l", w.top / "state/agent-sandbox"
    w.profile()
    a = w.account._replace(directory=str(w.state / "pr/accounts/w"))
    os.makedirs(a.directory)

    def line(account):
        assert w.ask(account=account, environ={"XDG_STATE_HOME": str(w.top / "state")})[0] == 0
        return [x for x in pathlib.Path(w.view).read_text().splitlines() if x.startswith(w.path("~/.pr") + "\t")]
    assert line(None) == line(a) != []


def test_a_package_cache_in_condas_base_is_written_over_it(w):
    """Where conda itself has it: what comes later covers, and the base is read-only."""
    (w.home / "c/pkgs").mkdir(parents=True)
    (w.home / "c/envs/e").mkdir(parents=True)
    args = w.ask(conda=("~/c/envs/e", "read-only", "~/c/pkgs"), base="~/c")[2]
    at = [x[2] for x in threes(args) if mounting(x[0])]
    assert bound(args, w.path("~/c/pkgs"))[0][0].startswith("--bind") and at.index(w.path("~/c")) < at.index(w.path("~/c/pkgs"))


def test_check_says_that_the_filter_which_was_asked_for_is_lacking(w):
    x = w.looked(reached={"seccomp": Word("on", "AGENT_SANDBOX_SECCOMP")}, environ={"AGENT_SANDBOX_SECCOMP_DIR": "./f"})
    assert [(place, e.status) for place, e in x.refuses] == [("", 1)] and "re-run install.sh" in x.refuses[0][1].messages[0]


def test_sshs_own_files_stay_over_a_place_that_a_line_gives_above_them(tmp_path, monkeypatch):
    """What comes later covers, and a line may name the home of uid 0, by which ssh would go were the role ever mapped to it."""
    w = Host(tmp_path)
    root = w.top / "root"
    root.mkdir()
    monkeypatch.setattr(broker.pwd, "getpwuid", lambda uid, real=pwd.getpwuid: real(uid).__class__([*real(uid)[:5], str(root if uid == 0 else w.home), real(uid)[6]]))
    status, args = w.ssh("one.example", lines=("%s/ = read-only" % root,))
    at = [x[2] for x in threes(args) if mounting(x[0])]
    assert status == 0 and at.index(str(root)) < at.index(str(root / ".ssh/known_hosts"))
