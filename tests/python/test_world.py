"""What a sandbox has beside what a line gives (agent_sandbox/launch/world.py), and the list of a launch as bwrap is told it (rows.py, #504, Stage 5a): by clause, over a host whose links are the test's."""

import os
import subprocess

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.conda import Conda as Whose
from agent_sandbox.core.external import git
from agent_sandbox.core.mounts import How, Mount
from agent_sandbox.core.ways import Ways
from agent_sandbox.core.which import Agent
from agent_sandbox.launch import environment, rows, world
from agent_sandbox.launch.plan import Conda
from agent_sandbox.launch.reach import Word
from plan_harness import World

HOME = "/home/user"


class Host(Ways):
    """One that has the paths of THERE, each a `dir` or a `file`, and those of LINKS, each with where it leads."""

    def __init__(self, there, links=()):
        links = dict(links)
        super().__init__(texts={**dict.fromkeys(there), **{p: links.get(p) for p in links}})
        self.there = there

    def text(self, path):
        return self._texts.get(path)

    def _kind(self, path):
        return self.there.get(path, "")


ORDINARY = {**dict.fromkeys(("/usr", "/etc", "/opt", "/usr/lib", "/usr/bin", "/tmp", "/var/tmp", "/sys", "/usr/local", "/run/user/%d" % os.getuid(), HOME), "dir"), "/etc/resolv.conf": "file", "/run/r/stub": "file", "/data/local": "dir"}
USR = {"/lib": "usr/lib", "/bin": "usr/bin"}


def of(links=(), nodes=(), native=False, there=ORDINARY):
    ways = Host(there, {**USR, **dict(links)})
    return [rows.row(m, ways).words for m in world.world(ways, HOME, nodes, native)]


def test_the_system_and_blank_places_and_nothing_else():
    assert of() == [("--ro-bind", "/usr", "/usr"), ("--ro-bind", "/etc", "/etc"), ("--ro-bind", "/opt", "/opt"), ("--ro-bind", "/usr/lib", "/lib"), ("--ro-bind", "/usr/bin", "/bin"), ("--proc", "/proc"), ("--dev", "/dev"),
                    *(("--tmpfs", d) for d in ("/tmp", "/var/tmp", "/run", HOME, HOME + "/.cache"))]


def test_under_native_the_places_are_the_hosts():
    own = "/run/user/%d" % os.getuid()
    assert of(native=True)[7:] == [("--bind", "/tmp", "/tmp"), ("--bind", "/var/tmp", "/var/tmp"), ("--tmpfs", "/run"), ("--bind", HOME, HOME), ("--bind", own, own)]
    less = {k: v for k, v in ORDINARY.items() if k not in ("/var/tmp", own)}
    assert of(native=True, there=less)[7:] == [("--bind", "/tmp", "/tmp"), ("--tmpfs", "/run"), ("--bind", HOME, HOME)]


def test_each_gpus_node_and_what_the_driver_reads():
    there = {**ORDINARY, "/dev/x": "file", "/dev/dri": "dir"}
    assert of(nodes=("/dev/x", "/dev/dri"), there=there)[-3:] == [("--dev-bind", "/dev/x", "/dev/x"), ("--dev-bind", "/dev/dri", "/dev/dri"), ("--ro-bind", "/sys", "/sys")] and "/sys" not in str(of())


@pytest.mark.parametrize("links, more", [
    ({"/usr/local": "/data/local"}, "/data/local"), ({"/usr/local": "/data/none"}, ""), ({"/usr/local": "/run/r/stub"}, ""),
    ({"/etc/resolv.conf": "../run/r/stub"}, "/run/r/stub"), ({"/etc/resolv.conf": "/run/r/none"}, ""), ({"/etc/resolv.conf": "own", "/x": ""}, "")])
def test_where_a_link_of_the_systems_leads_out_of_what_is_shown(links, more):
    there = {**{k: v for k, v in ORDINARY.items() if k not in links}, "/etc/own": "file"}
    assert of(links, there=there)[12:] == ([("--ro-bind", more, more)] if more else [])


def test_a_launch_has_the_nodes_that_the_lines_answer_found_and_no_other(tmp_path):
    w, devices = World(tmp_path), Word("/dev/null", "AGENT_SANDBOX_GPU_DEVICES")
    for nodes in ("/dev/zero",), ():  # none where the GPUs are off, whatever the list
        args = w.ask(reached={"devices": devices, "nodes": nodes})[2]
        assert [args[n + 1] for n, x in enumerate(args) if x == "--dev-bind"] == [*nodes] and ("/sys" in args) == bool(nodes)


def test_the_agent_by_its_version_or_by_its_file():
    version = Agent("/s/install/1.2/bin/x", "/s/install/1.2")
    both = [Mount("/s/install/1.2", How.READ_ONLY, "/s/install/1.2")]
    assert list(world.agent(version, HOME, False)) == list(world.agent(version, HOME, True)) == both and list(world.agent(version, "/s", True)) == both  # not to be written, though the home has it
    mine = Agent(HOME + "/bin/x")
    assert [m.at for m in world.agent(mine, HOME, False)] == [HOME + "/bin/x"] and list(world.agent(mine, HOME, True)) == [] and [m.at for m in world.agent(Agent("/opt/x"), HOME, True)] == ["/opt/x"]
    assert [r.words for r in world.names("/s/install/1.2", "", "/t/a")] == [("--symlink", "1.2", "/s/install/current"), ("--symlink", "a", "/t/current")]


def test_the_tools_are_shown_from_where_they_lie():
    ways = Host({"/disk/tools/a": "dir"}, {"/h/tools": "/disk/tools"})
    assert list(world.tools("", ways)) == [] and [rows.row(m, ways).words for m in world.tools("/h/tools/a", ways)] == [("--ro-bind", "/disk/tools/a", "/h/tools/a")]


def test_bwraps_other_words():
    w = world.told("/p", True, "/r/f.bpf")
    assert w[:6] == ["--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv"] and w[6:] == ["--uid", str(os.getuid()), "--gid", str(os.getgid()), "--chdir", "/p", "--share-net", "--seccomp-file", "/r/f.bpf"]
    assert world.told("/p", False, "")[10:] == ["--chdir", "/p"]


def test_what_a_launch_has_of_condas(tmp_path):
    w = World(tmp_path)
    os.makedirs(w.path("~/e"))
    os.makedirs(w.path("~/mm"))
    home, project = str(w.home), str(w.project)
    assert world.conda(w.reach(), home, project) == Conda("", "", "", "", "") == world.conda(w.reach(conda=("~/none", "read-write", "")), home, project)
    assert world.conda(w.reach(conda=("~/e", "read-write", "./c/../d")), home, project) == Conda("", "", w.path("~/e"), "read-write", w.path("./d"))
    assert world.conda(w.reach(conda=("~/e", "read-only", "c/./pkgs")), home, project).cache == w.path("./c/pkgs")  # a relative one is the project's
    r = w.reach(base="~/b")
    assert world.conda(r.__class__.read({**r.fields, "pkgs": ["", ""]}), home, project) == Conda(w.path("~/b"), "", "", "read-only", home + "/.cache/agent-sandbox/conda-pkgs")
    own = w.reach(base="~/root", tool="~/mm")
    with pytest.raises(Refused) as e:
        world.conda(own, home, project)
    assert e.value.messages == ("conda base = sandbox ([conda] base), but agent-sandbox's micromamba is not installed (%s/micromamba): run install.sh, which installs it -- or set [conda] base = host to use the host's conda" % w.path("~/mm"),)
    (w.home / "mm/micromamba").touch(0o755)
    assert world.conda(own, home, project).tool == w.path("~/mm") and isinstance(own.conda.whose, Whose)


def test_asbs_own_root_is_made_for_the_launch_that_binds_it(tmp_path):
    w = World(tmp_path)
    (w.home / "mm").mkdir()
    (w.home / "mm/micromamba").touch(0o755)
    root = w.home / "conda"
    status, _, args = w.ask(base="~/conda", tool="~/mm")
    assert status == 0 and root.is_dir() and ("--ro-bind-judged", str(root), str(root)) in zip(args, args[1:], args[2:])


def test_where_conda_is_in_play_the_homes_own_record_of_environments_is_blank(tmp_path):
    w = World(tmp_path)
    blank = lambda **how: ("--tmpfs", str(w.home / ".conda")) in zip(*(lambda a: (a, a[1:]))(w.ask(**how)[2]))  # noqa: E731
    assert blank(conda=("~/o", "read-only", "")) and not blank() and not blank(conda=("~/o", "read-only", ""), preset="native")


def test_bwrap_reads_the_keepers_copy_of_the_filter(tmp_path):
    """An install.sh that runs meanwhile changes nothing of a sandbox that is up."""
    w = World(tmp_path)
    args = w.ask(reached={"seccomp": Word("on"), "filter": "/installed/f.bpf"})[2]
    assert args[args.index("--seccomp-file") + 1] == w.store.path + "/keeper/seccomp.bpf" and "/installed/f.bpf" not in args and "--seccomp-file" not in w.ask()[2]


def test_the_tools_are_there_under_native_too_but_for_the_link_which_the_home_has(tmp_path):
    w, top = World(tmp_path), "/.local/share/agent-sandbox/tools/"
    slot = str(w.home) + top + "a"
    os.makedirs(slot + "/bin")
    open(slot + "/bin/gh", "w").close()
    for preset, linked in ("shared", True), ("native", False):
        args = w.ask(tools=slot, preset=preset)[2]
        assert w.variables["PATH"] == slot + "/bin:/usr/bin:/bin" and slot in [args[n + 2] for n, x in enumerate(args) if x.startswith("--ro-bind")]
        assert (("--symlink", "a", str(w.home) + top + "current") in zip(args, args[1:], args[2:])) is linked


# ---- what a launch says of the host ----

def test_a_node_that_a_list_names_and_this_host_lacks_is_said(tmp_path, capfd):
    w = World(tmp_path)
    assert w.ask(reached={"absent": ("/dev/x", "/dev/y*")}, quiet="1")[0] == 0
    assert capfd.readouterr().err == "".join("agent-sandbox: gpu: %s is not on this host; not passed in\n" % x for x in ("/dev/x", "/dev/y*"))


def test_from_the_home_it_is_said_that_it_is_not_bound_but_under_native(tmp_path, capfd):
    w = World(tmp_path)
    w.project = w.home
    assert w.ask(quiet="1")[0] == 0
    assert capfd.readouterr().err == "agent-sandbox: CWD is $HOME, which is not bound: of the home the sandbox has the agent's own state, what [connect] declares and the active conda environment\n"
    assert w.ask(quiet="1", preset="native")[0] == 0 and capfd.readouterr().err == ""


# ---- a repository that names no author ----

ENV = {"PATH": "/usr/bin:/bin", "HOME": "/none", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


@pytest.fixture
def repository(tmp_path):
    d = tmp_path / "it's $(a)\x1b repository"
    (d / "sub").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(d)], check=True, env=ENV)

    def configured(**names):
        for k, v in names.items():
            subprocess.run(["git", "-C", str(d), "config", "user." + k, v], check=True, env=ENV)
        return d
    return configured


def test_it_is_said_with_how_to_name_one_from_any_place_in_it(repository, capfd):
    d = repository()
    for at in d, d / "sub":
        world.no_author(str(at), ENV)
        said = capfd.readouterr().err.splitlines()
        assert said[0] == "agent-sandbox: no repo-local git identity; commits inside the sandbox will fail" and len(said) == 4 and "\x1b" not in "".join(said)
        assert said[1] == "               (~/.gitconfig is not bound in). Set it once, from a HOST shell:" and all(x.startswith("                 git -C ") for x in said[2:])
        assert [x.split(" config ", 1)[1] for x in said[2:]] == ['user.name  "$(git config --global user.name)"', 'user.email "$(git config --global user.email)"']
        command = said[2].strip().replace('"$(git config --global user.name)"', "named")  # as it is typed on the host
        subprocess.run(["bash", "-c", command], check=True, env=ENV)
        assert subprocess.run(["git", "-C", str(d), "config", "user.name"], capture_output=True, text=True, env=ENV).stdout == "named\n"
        subprocess.run(["git", "-C", str(d), "config", "--unset", "user.name"], check=True, env=ENV)


@pytest.mark.parametrize("names, one", [({}, False), ({"name": "n"}, False), ({"email": "e"}, False), ({"name": "n", "email": ""}, False), ({"name": "a\nb", "email": "e"}, True)])
def test_both_parts_of_a_name_are_wanted_and_the_repositorys_own(tmp_path, repository, capfd, names, one):
    d = str(repository(**names))
    (tmp_path / "users").write_text("[user]\nname = u\nemail = u\n")
    env = {**ENV, "GIT_CONFIG_GLOBAL": str(tmp_path / "users")}  # which the sandbox has not
    world.no_author(d, env)
    assert git.identity(d, env) is one and (capfd.readouterr().err == "") is one


def test_a_launch_says_it_but_not_under_native_which_has_the_users_own(tmp_path, capfd):
    w = World(tmp_path)
    subprocess.run(["git", "init", "-q", str(w.project)], check=True, env=ENV)
    for preset, said in ("shared", True), ("native", False):
        assert w.ask(preset=preset)[0] == 0 and ("no repo-local git identity" in capfd.readouterr().err) is said


def test_nothing_is_said_where_there_is_no_repository_or_no_git(tmp_path, repository, capfd):
    world.no_author(str(tmp_path), ENV)
    world.no_author(str(repository()), {**ENV, "PATH": str(tmp_path)})
    assert capfd.readouterr().err == ""


# ---- the list ----

def test_a_row_knows_its_mount_by_where_the_source_leads_and_bwrap_has_the_place_as_it_was_written(tmp_path):
    top = os.path.realpath(tmp_path)
    os.mkdir(top + "/d")
    os.symlink("d", top + "/l")
    open(top + "/f", "w").close()
    r = rows.row(Mount("//p/./x/", How.READ_WRITE, top + "/l"), Ways())
    assert r.at == "/p/x" and r.mount == Mount("/p/x", How.READ_WRITE, top + "/d") and r.words == ("--bind", top + "/l", "//p/./x/") and r.put(at="/q").words == ("--bind", top + "/l", "/q") and r.put(at="/q").line == "/p/x"
    assert rows.row(Mount("/p", How.READ_WRITE, top + "/f"), Ways()).mount == Mount("/p", How.FILE, top + "/f", directory=False) and rows.row(Mount("/p", How.READ_ONLY, top + "/f"), Ways()).mount.how is How.READ_ONLY
    layer = rows.row(Mount("/p", How.LAYER, top + "/l", upper="/u/", work="/w"), Ways())
    assert layer.words == ("--overlay-src", top + "/l", "--overlay", "/u", "/w", "/p") and layer.mount.source == top + "/d"
    assert rows.said([rows.Row("/l", text="to"), rows.row(Mount("/b", How.NOTHING, ""), Ways())]) == ["--symlink", "to", "/l", "--tmpfs", "/b"]


def test_a_launchs_words_begin_with_what_is_no_mount_and_end_with_the_homes_lock(tmp_path):
    """The variables behind what clears them; every mount before the home is made read-only."""
    w = World(tmp_path)
    status, _, args = w.ask("./sub/ = own", environ={"LANG": "x"})
    text = (w.top / "session/bwrap.args").read_text().split("\0")[:-1]
    assert status == 0 and text.index("--clearenv") < text.index("--setenv") < text.index("--ro-bind") and text[-2:] == ["--remount-ro", str(w.home)] and w.variables["LANG"] == "x"
    assert environment.words(w.variables)[:3] == ["--setenv", "HOME", str(w.home)] and "--remount-ro" not in w.ask(preset="native")[2]


def test_condas_variables_are_over_those_that_the_caller_forwards(tmp_path):
    w = World(tmp_path)
    (w.home / "e").mkdir()
    assert w.ask(conda=("~/e", "read-only", ""), environ={"CONDA_PREFIX": "/the/callers"}, reached={"forward": ("CONDA_PREFIX",)})[0] == 0 and w.variables["CONDA_PREFIX"] == str(w.home / "e")


def test_the_home_is_locked_by_the_name_that_it_has_inside(tmp_path):
    w = World(tmp_path)
    (w.top / "l").symlink_to(w.home)
    w.home = w.top / "l"
    status, _, args = w.ask()
    assert status == 0 and args[-2:] == ["--remount-ro", str(w.top / "l")]


def test_every_source_but_the_systems_is_opened_as_it_was_judged(tmp_path):
    w = World(tmp_path)
    tools = w.path("~/.local/share/agent-sandbox/tools/a")
    os.makedirs(tools + "/bin")
    (w.home / "s").write_text("x")
    agent = str(w.home / "o/f")
    w.adds(shown={w.path("~/s"): w.path("~/s")})
    _, _, args = w.ask("./sub/ = own", "~/d/ = read-only", tools=tools, agent=(agent, ""), conda=("~/o/in", "read-only", ""), proxy=("proxy", "8888", "0", "0", "0", "0"), briefing=True)
    named = {args[n + 1] for n, x in enumerate(args) if x in ("--bind", "--ro-bind", "--dev-bind")}
    assert named and not [x for x in named if x.startswith(str(w.top))] and all(x.split("/")[1] in ("usr", "etc", "opt", "lib", "lib64", "bin", "sbin", "run", "data", "snap") for x in named), named
    judged = {args[n + 2] for n, x in enumerate(args) if x.startswith(("--bind-", "--ro-bind-"))}
    assert {agent, tools, w.path("~/s"), w.path("~/d"), str(w.project), "/run/agent-sandbox"} <= judged
