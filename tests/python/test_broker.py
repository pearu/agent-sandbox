"""A launch's ssh (agent_sandbox/launch/broker.py, #504, Stage 5a), by the launch's whole question: what is judged before anything of ssh's runs; which key is loaded, by what, and for which hosts; what the role is shown; what strict opens.
And what is left of a launch that fails on the way.

The programs are stubs that write down their words, on a host of the test's own; the last tests have the real ssh-agent and ssh-add. test_ssh_files.py has the judgement by itself, and tests/unit/ssh-launch.bats whole launches."""

import getpass
import os
import pwd
import shutil
import signal
import subprocess

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.external import ssh as programs
from agent_sandbox.launch import broker, mounted
from mounts_harness import mounting
from plan_harness import World

ROOTS = pwd.getpwuid(0).pw_dir + "/.ssh/"
STUBS = {  # $T is the host's top; each writes down its words
    "ssh": 'echo "$SHELL" >>"$T/shells"; cat "$T/says/$2"',
    "ssh-keygen": '[[ ! -e "$T/says/unknown" ]]',
    "ssh-agent": '[[ -e "$T/says/turn" ]] && . "$T/says/turn"; ls -l /proc/self/fd >"$T/agent-fds"; : >"$3"; [[ -e "$T/says/no-agent" ]] || echo "SSH_AUTH_SOCK=$3; export SSH_AUTH_SOCK; SSH_AGENT_PID=4194304; export SSH_AGENT_PID; echo Agent pid 4194304;"',
    "ssh-add": 'cat "${@: -1}" >>"$T/loaded"; cat "${SSH_AUTH_SOCK%/*}/agent.pid" >>"$T/pid-at-add"; [[ ! -e "$T/says/no-add" ]]',
    "getent": 'cat "$T/says/addresses" 2>/dev/null',
}


class Host(World):
    def __init__(self, top):
        super().__init__(top)
        self.programs = str(self.programs)  # the harness's, with its bwrap
        for d in (str(self.top / "says"), self.path("~/.ssh")):
            os.makedirs(d)
        for name, does in STUBS.items():
            self.program(name, "{ printf %%s %s; printf ' [%%s]' \"$@\"; echo; } >>\"$T/log\"; %s" % (name, does))
        for name in "pasta", "nft":  # what `strict` looks for on this host
            self.program(name, "")
        for f in ("known_hosts", "id", "id.pub"):
            self.put("~/.ssh/" + f, f + "\n")
        self.says("one.example")
        self.on_disk()

    def program(self, name, does):
        self.put(self.programs + "/" + name, "#!/bin/bash\nT=%s\n%s\n" % (self.top, does))
        os.chmod(self.programs + "/" + name, 0o755)

    def put(self, path, text=""):
        path = self.path(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def says(self, name, user="", port="22", keys=("~/.ssh/id",), host=""):
        """What ssh says of the host NAME."""
        self.put(str(self.top / "says" / name), "host x\nuser %s\nhostname %s\nport %s\n%s" % (user or getpass.getuser(), host or name, port, "".join("identityfile %s\n" % k for k in keys)))

    def ssh(self, *hosts, key="", unrestricted="0", time="", mode="proxy", lines=(), **more):
        """A launch: its status, bwrap's words, and what each program was told."""
        for f in ("log", "loaded", "pid-at-add"):
            (self.top / f).unlink(missing_ok=True)
        status, _, args = self.ask(*lines, ssh=(unrestricted, self.path(key), time, mode, *hosts), programs=self.programs, **more)
        return status, args

    def file(self, name):
        """What is in the FILE of the host's top, by the test's own words."""
        path = self.top / name
        return [self.said(x).replace(str(self.top), "") for x in path.read_text().splitlines()] if path.exists() else []


@pytest.fixture
def w(tmp_path, monkeypatch):
    w = Host(tmp_path)
    monkeypatch.setattr(broker.pwd, "getpwuid", lambda uid, real=pwd.getpwuid: real(uid) if uid == 0 else real(uid).__class__([*real(uid)[:5], str(w.home), real(uid)[6]]))
    return w


def bound(w, args):
    """What is mounted of ssh's: place -> (the option, the source)."""
    return {w.said(args[n + 2]).replace(ROOTS, "root:").replace(str(w.top), ""): (args[n].removeprefix("--"), w.said(args[n + 1]).replace(str(w.top), "")) for n in range(len(args) - 2)
            if mounting(args[n]) and any(x in args[n + 1] for x in ("/.ssh/", "/session/", ".pub"))}


def said(capfd):
    return [x.removeprefix("agent-sandbox: ") for x in capfd.readouterr().err.splitlines()]


# ---- what runs, and with which words ----

def test_each_program_and_its_words_in_their_order(w):
    w.says("two.example", "you", "2222", ("~/.ssh/none", "~/.ssh/id"))
    status, args = w.ssh("one.example", "two.example", time="30m")
    assert status == 0
    assert w.file("log") == ["ssh [-G] [one.example]", "ssh-keygen [-F] [one.example] [-f] [~/.ssh/known_hosts]", "ssh [-G] [two.example]", "ssh-keygen [-F] [[two.example]:2222] [-f] [~/.ssh/known_hosts]", "ssh-agent [-s] [-a] [/session/agent.sock]",
                             "ssh-add [-t] [30m] [-h] [one.example] [-h] [you@[two.example]:2222] [-H] [~/.ssh/known_hosts] [~/.ssh/id]"]
    assert w.variables["SSH_AUTH_SOCK"] == str(w.top / "session/agent.sock")


def test_a_limit_is_the_word_that_was_made_whatever_files_the_project_has(w, monkeypatch):
    w.says("myhost", "u", "2222")
    for f in ("u@m:2222", "u@h:2222", "m:2222"):
        w.put("./" + f)
    monkeypatch.chdir(w.project)
    assert w.ssh("myhost")[0] == 0
    assert w.file("log")[-1] == "ssh-add [-h] [u@[myhost]:2222] [-H] [~/.ssh/known_hosts] [~/.ssh/id]"


@pytest.mark.parametrize("name, user, limit", [("one.example", "", "one.example"), ("me@one.example", "me", "me@one.example"), ("alias", "configured", "configured@alias")])
def test_a_limit_has_the_user_where_one_was_asked_for(w, name, user, limit):
    w.says(name, user, host=name.partition("@")[2] or name)
    assert w.ssh(name)[0] == 0 and "[-h] [%s] [-H]" % limit in w.file("log")[-1]
    w.says("me@one.example", getpass.getuser(), host="one.example")  # the caller's own login, on the line
    assert w.ssh("me@one.example")[0] == 0 and "[-h] [%s@one.example]" % getpass.getuser() in w.file("log")[-1]


def test_a_host_that_is_named_twice_is_one_limit_and_a_key_of_two_hosts_is_loaded_once(w):
    w.says("alias", host="one.example")
    w.says("two.example")
    assert w.ssh("one.example", "alias", "one.example", "two.example")[0] == 0
    assert [x for x in w.file("log") if x.startswith("ssh-add")] == ["ssh-add [-h] [one.example] [-h] [two.example] [-H] [~/.ssh/known_hosts] [~/.ssh/id]"]


def test_each_key_is_for_its_own_hosts_alone(w):
    w.put("~/.ssh/second")
    w.says("two.example", "you", keys=("~/.ssh/second",))
    w.says("three.example", keys=("~/.ssh/second",))
    assert w.ssh("one.example", "two.example", "three.example")[0] == 0
    assert [x for x in w.file("log") if x.startswith("ssh-add")] == ["ssh-add [-h] [one.example] [-H] [~/.ssh/known_hosts] [~/.ssh/id]", "ssh-add [-h] [you@two.example] [-h] [three.example] [-H] [~/.ssh/known_hosts] [~/.ssh/second]"]


def test_one_key_by_two_names_has_the_limits_of_both(w):
    w.link("~/.ssh/also", "~/.ssh/id")
    w.says("two.example", keys=("~/.ssh/also",))
    assert w.ssh("one.example", "two.example")[0] == 0
    assert [x for x in w.file("log") if x.startswith("ssh-add")] == ["ssh-add [-h] [one.example] [-h] [two.example] [-H] [~/.ssh/known_hosts] [~/.ssh/id]"]


def test_which_key(w):
    w.put("~/.ssh/with blank", "blank")
    w.put("~/.ssh/x_sk")
    w.put("./none")
    w.says("one.example", keys=("none", "~/.ssh/gone", "~/.ssh/x_sk", "~/.ssh", "~/.ssh/with blank", "~/.ssh/id"))
    assert w.ssh("one.example")[0] == 0 and w.file("loaded") == ["blank"]
    assert w.ssh("one.example", key="~/.ssh/id")[0] == 0 and w.file("loaded") == ["id"]


def test_an_unrestricted_key_has_no_limit(w, capfd):
    w.says("agent-sandbox.invalid")
    assert w.ssh(unrestricted="1", quiet="1")[0] == 0
    assert w.file("log") == ["ssh [-G] [agent-sandbox.invalid]", "ssh-agent [-s] [-a] [/session/agent.sock]", "ssh-add [~/.ssh/id]"]
    assert said(capfd) == ["session agent: %s UNRESTRICTED" % w.path("~/.ssh/id")]
    assert w.ssh(unrestricted="1", key="~/.ssh/id")[0] == 0 and w.file("log") == ["ssh-agent [-s] [-a] [/session/agent.sock]", "ssh-add [~/.ssh/id]"]


def test_how_long_a_key_is_held_is_said_with_it(w, capfd):
    w.says("agent-sandbox.invalid")
    assert w.ssh(unrestricted="1", time="30m", quiet="1")[0] == 0
    assert said(capfd) == ["session agent: %s UNRESTRICTED  (lifetime 30m)" % w.path("~/.ssh/id")]
    assert w.ssh("one.example", time="30m")[0] == 0
    assert "session agent: %s constrained to: one.example  (lifetime 30m)" % w.path("~/.ssh/id") in said(capfd)
    assert w.ssh("one.example", time="30m", quiet="1")[0] == 0 and said(capfd) == []  # a limit is said with --verbose alone


def test_with_no_key_for_every_host_the_launch_is_refused(w, capfd):
    w.says("agent-sandbox.invalid")
    os.unlink(w.path("~/.ssh/id"))
    assert w.ssh(unrestricted="1", quiet="1") == (1, None) and said(capfd) == ["no readable private key found under ~/.ssh; pass --ssh-key PATH"] and not any("ssh-agent" in x for x in w.file("log"))


def test_ssh_is_asked_with_a_shell_that_only_fails_and_that_is_the_systems(w, monkeypatch):
    w.program("false", "true")  # first on PATH
    monkeypatch.setenv("SHELL", "/bin/bash")
    w.says("agent-sandbox.invalid")
    assert w.ssh("one.example")[0] == 0 and w.ssh(unrestricted="1")[0] == 0
    shells = (w.top / "shells").read_text().splitlines()
    assert len(shells) == 2 and set(shells) <= {"/bin/false", "/usr/bin/false"} and subprocess.run([shells[0], "-c", "true"], check=False).returncode == 1


def test_a_match_exec_is_said_once_with_verbose_or_not(w, capfd):
    w.put("~/.ssh/config", "Match exec x\n")
    assert w.ssh("one.example", quiet="1")[0] == 0
    assert said(capfd) == ["ssh: a Match exec (~/.ssh/config, line 1): asb does not run its command on this host, and takes each host as if it had failed"]


# ---- what is refused, and what it leaves ----

def left(w):
    return [x for x in os.listdir(w.top / "session") if x != "question"]


def test_nothing_of_sshs_runs_before_its_files_are_judged(w, capfd):
    w.put("~/dot/c")
    w.link("~/.ssh/config", "~/dot/c")
    was = w.tree_modes()
    assert w.ssh("one.example") == (1, None) and w.file("log") == [] and w.tree_modes() == was
    assert said(capfd)[0].startswith("ssh: ~/.ssh/config is read from ~/dot/c, which a sandbox can be given to write")
    assert w.ssh("one.example", preset="native") == (1, None) and w.file("log") == []


REFUSED = {
    "ssh fails": (lambda w: w.program("ssh", 'cat "$T/says/$2"; exit 1'), "cannot resolve 'one.example' (ssh -G failed)"),
    "ssh does not say": (lambda w: os.unlink(w.top / "says/one.example"), "cannot resolve 'one.example' (ssh -G failed)"),
    "no key on record": (lambda w: w.put(str(w.top / "says/unknown")), "no trusted host key for 'one.example' (--ssh one.example) in ~/.ssh/known_hosts. Connect once from a HOST shell to record it: ssh one.example"),
    "no key": (lambda w: os.unlink(w.path("~/.ssh/id")), "no readable private key for 'one.example'; pass --ssh-key PATH"),
    "a key that ssh names, by a link of a role's": (lambda w: (w.link("~/dot/k", "~/.ssh/id"), w.says("one.example", keys=("~/dot/k",))), "ssh: the key ~/dot/k is read through ~/dot/k, which a sandbox can be given to write, and a launch with an ssh host "
                                                    "goes by no such file. Name the key by the place where it really is. Refusing to launch"),
    "the agent does not start": (lambda w: w.put(str(w.top / "says/no-agent")), "ssh-agent failed to start"),
    "ssh-add fails": (lambda w: w.put(str(w.top / "says/no-add")), "ssh-add failed for ~/.ssh/id"),
    "no known_hosts": (lambda w: os.unlink(w.path("~/.ssh/known_hosts")), "~/.ssh/known_hosts not readable; --ssh needs pre-trusted host keys there"),
}


@pytest.mark.parametrize("does, says", REFUSED.values(), ids=REFUSED)
def test_a_launch_that_ssh_refuses_has_made_nothing_of_the_roles(w, does, says, capfd):
    does(w)
    was = w.tree_modes()
    assert w.ssh("one.example", quiet="1", lines=("./sub/ = copy", "./n/ = own")) == (1, None)
    assert [w.said(x) for x in said(capfd)] == [says]
    now = {x: y for x, y in w.tree_modes().items() if x not in (str(w.top / f) for f in ("log", "loaded", "pid-at-add", "agent-fds", "shells"))}
    assert now == {x: y for x, y in was.items() if x in now} and set(was) == set(now)


def test_a_host_with_no_key_on_record_is_said_by_the_name_to_look_up_and_by_the_word_of_the_line(w, capfd):
    w.says("alias", port="2222", host="one.example")
    w.put(str(w.top / "says/unknown"))
    assert w.ssh("alias", quiet="1") == (1, None)
    assert [w.said(x) for x in said(capfd)] == ["no trusted host key for '[one.example]:2222' (--ssh alias) in ~/.ssh/known_hosts. Connect once from a HOST shell to record it: ssh alias"]


def test_the_programs_that_hold_a_key_are_missing(w, monkeypatch, capfd):
    monkeypatch.setattr(programs, "lacking", lambda env: True)
    assert w.ssh("one.example")[0] == 1 and said(capfd) == ["ssh-agent/ssh-add/ssh-keygen not found (install openssh-client)"] and w.file("log") == []


def test_the_agent_is_ended_where_what_comes_after_it_fails(w, monkeypatch):
    ended = []
    monkeypatch.setattr(broker.ssh, "ends", ended.append)
    w.put(str(w.top / "says/no-add"))
    assert w.ssh("one.example")[0] == 1 and ended == [4194304]
    os.unlink(w.top / "says/no-add")
    monkeypatch.setattr(mounted.made, "recorded", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        w.ssh("one.example")
    assert ended == [4194304] * 2


def test_only_an_agent_is_ended(tmp_path, monkeypatch):
    """By the name that the kernel has for a process, a script's by its file. Nothing is ended here: what would be is written down."""
    ended = []
    for name in ("ssh-agent", "another"):
        (tmp_path / name).write_text("#!/bin/bash\nread -r\n")
        (tmp_path / name).chmod(0o755)
        p = subprocess.Popen([tmp_path / name], stdin=subprocess.PIPE)
        try:
            with monkeypatch.context() as m:
                m.setattr(programs.os, "kill", lambda pid, how, name=name, own=p.pid: ended.append((name, pid == own, how)))
                programs.ends(p.pid)
        finally:
            p.communicate()
    programs.ends(p.pid)  # one that is gone
    assert ended == [("ssh-agent", True, signal.SIGTERM)]


def test_the_agents_pid_is_on_record_before_a_key_is_loaded_and_it_has_no_file_of_the_launchs(w):
    held = os.open(w.top / "lock", os.O_CREAT | os.O_RDWR)
    try:
        os.set_inheritable(held, True)
        assert w.ssh("one.example")[0] == 0
    finally:
        os.close(held)
    assert w.file("pid-at-add") == ["4194304"] and not any("lock" in x for x in w.file("agent-fds")) and w.file("agent-fds")


# ---- a key where a sandbox can be given to write ----

def test_a_key_of_the_projects_is_loaded_by_its_opening_and_named_always(w, capfd):
    w.put("./k", "the project's")
    w.put("./k-cert.pub")
    was = len(os.listdir("/proc/self/fd"))
    assert w.ssh("one.example", key="k", quiet="1")[0] == 0 and len(os.listdir("/proc/self/fd")) == was
    assert w.file("log")[-1].startswith("ssh-add [-h] [one.example] [-H] [~/.ssh/known_hosts] [/proc/self/fd/") and w.file("loaded") == ["the project's"]
    assert said(capfd) == ["session agent: k constrained to: one.example", "session agent: k-cert.pub is not loaded, as k lies where a sandbox can be given to write"]


@pytest.mark.parametrize("turn", ["ln -sfn {home}/.ssh/id {project}/d/k", "mv {project}/d {project}/was; ln -s {home}/.ssh {project}/d"])
def test_a_key_that_becomes_a_link_while_the_launch_runs_is_not_loaded(w, turn, capfd):
    w.put("./d/k", "the project's")
    w.put("~/.ssh/k", "another")
    w.put(str(w.top / "says/turn"), turn.format(home=w.home, project=w.project))
    assert w.ssh("one.example", key="./d/k", quiet="1")[0] != 0 and w.file("loaded") == []
    assert "became a symbolic link while this launch looked at it" in said(capfd)[-1]


def test_a_key_that_is_gone_by_then_refuses(w, capfd):
    w.put("./k")
    w.put(str(w.top / "says/turn"), "rm %s/k" % w.project)
    assert w.ssh("one.example", key="k", quiet="1")[0] == 1 and said(capfd)[-1] == "ssh-add failed for k" and w.file("loaded") == []


# ---- what the role is shown ----

def test_what_is_shown_is_bound_from_what_was_judged(w):
    w.put("~/.ssh/real", "Host x\n")
    w.link("~/.ssh/config", "~/.ssh/real")
    got = bound(w, w.ssh("one.example")[1])
    copies = {x: y for x, y in got.items() if y[1].startswith("/session/ssh_config.d/")}
    assert {x: y for x, y in got.items() if x not in copies} == {
        "~/.ssh/known_hosts": ("ro-bind-judged", "~/.ssh/known_hosts"), "root:known_hosts": ("ro-bind-judged", "~/.ssh/known_hosts"), "~/.ssh/config": ("ro-bind-judged", "~/.ssh/real"), "root:config": ("ro-bind-judged", "~/.ssh/real"),
        "~/.ssh/id.pub": ("ro-bind-judged", "~/.ssh/id.pub"), "/session/agent.sock": ("bind-own", "/session/agent.sock")}


def test_under_native_the_role_has_the_same(w):
    args = w.ssh("one.example", preset="native")[1]
    n = args.index(w.path("~/.ssh/id.pub"))
    assert args[n - 1:n + 2] == ["--ro-bind", w.path("~/.ssh/id.pub"), w.path("~/.ssh/id.pub")] and w.file("log")[-1].startswith("ssh-add [-h] [one.example]") and w.variables["SSH_AUTH_SOCK"] == str(w.top / "session/agent.sock")


@pytest.mark.parametrize("spelled", ["%s//", "%s/.", "%s/../home"])
def test_the_places_in_the_home_are_plain_however_the_home_is_spelled(w, spelled, monkeypatch):
    monkeypatch.setenv("PATH", w.programs + ":/usr/bin:/bin")
    b = broker.Broker(broker.Asked(("x",), False, "", "", "proxy"), w.of.guard._replace(home=spelled % w.home), str(w.project), str(w.top / "session"), os.environ, broker.aloud(False))
    at = [m.at for m in b.mounts() if m.source.startswith(w.path("~/.ssh"))]
    assert at == [w.path("~/.ssh/known_hosts"), ROOTS + "known_hosts"]


def test_the_systems_own_files_are_copies_of_the_sessions(w, monkeypatch):
    monkeypatch.setattr(broker, "SYSTEMS", w.path("~/.aws/etc"))
    w.put("~/.aws/lib/a.conf", "Host a\n")
    w.link("~/.aws/etc/ssh_config.d/a.conf", "~/.aws/lib/a.conf")
    w.put("~/.aws/etc/ssh_config.d/.hidden", "")
    os.mkdir(w.path("~/.aws/etc/ssh_config.d/no-file"))
    args = w.ssh("one.example")[1]
    n = args.index(w.path("~/.aws/lib/a.conf"))
    assert (args[n - 2], args[n - 1]) == ("--ro-bind-own", str(w.top / "session/ssh_config.d/a.conf")) and os.listdir(w.top / "session/ssh_config.d") == ["a.conf"]
    assert (w.top / "session/ssh_config.d/a.conf").read_text() == "Host a\n"


def test_the_files_of_the_session_are_the_users_alone(w):
    w.put(str(w.top / "says/addresses"), "192.0.2.1 STREAM x\n")
    assert w.ssh("one.example", mode="strict")[0] == 0
    for name in ("agent.pid", "etc-hosts", "firewall"):
        assert os.stat(w.top / "session" / name).st_mode & 0o777 == 0o600


@pytest.mark.parametrize("lines, mounts", [((), 1), (("./keys/ = own",), 0), (("./keys/ = read-write",), 0), (("./keys/k.pub = read-only",), 1), (("./other/ = own",), 1)])
def test_a_line_that_gives_the_place_of_a_public_half_governs_there(w, lines, mounts):
    w.put("./keys/k")
    w.put("./keys/k.pub")
    args = w.ssh("one.example", key="./keys/k", lines=lines)[1]
    assert [args[n - 2] for n in range(2, len(args)) if args[n] == args[n - 1] == w.path("./keys/k.pub")] == ["--ro-bind-judged"] * mounts


@pytest.mark.parametrize("name", ["{p}//k", "{p}/./k", "{p}/../proj/k", "k", "./k"])
def test_the_public_halfs_place_is_plain_however_the_key_is_spelled(w, name):
    w.put("./k")
    w.put("./k.pub")
    assert [x for x in bound(w, w.ssh("one.example", key=name.format(p=w.project) if "{" in name or name == "k" else w.path(name))[1]) if x.endswith("k.pub")] == ["./k.pub"]


def test_a_key_with_no_public_half_is_said_with_verbose(w, capfd):
    os.unlink(w.path("~/.ssh/id.pub"))
    assert w.ssh("one.example", quiet="1")[0] == 0 and said(capfd) == []
    assert w.ssh("one.example")[0] == 0 and any("no readable %s; inside the sandbox ssh offers this key only where the config does not say IdentitiesOnly yes" % w.path("~/.ssh/id.pub") in x for x in said(capfd))


def test_a_key_goes_to_the_sessions_agent_where_the_user_has_one_too(monkeypatch):
    told = []
    monkeypatch.setattr(programs.process, "run", lambda argv, env, **kw: told.append(env["SSH_AUTH_SOCK"]) or subprocess.CompletedProcess(argv, 0))
    assert programs.add("/k", None, (), "/known_hosts", "", "/session/agent.sock", {"SSH_AUTH_SOCK": "/the/users"}) and told == ["/session/agent.sock"]


# ---- strict ----

def test_strict_opens_each_address_of_each_host_once(w, capfd):
    w.says("two.example", "you", "2222", host="one.example")
    w.put(str(w.top / "says/addresses"), "192.0.2.8 STREAM one.example\n192.0.2.8 DGRAM\n192.0.2.7 STREAM x\nno address\n")
    w.says("alias", host="one.example")
    status, args = w.ssh("one.example", "two.example", "one.example", "alias", mode="strict", quiet="1")
    assert status == 0 and args[args.index("/etc/hosts") - 1] == str(w.top / "session/etc-hosts")
    assert "".join(x for x in (w.top / "session/firewall").read_text().splitlines(True) if "$gateway" not in x and "daddr" in x) == "".join("  ip daddr %s tcp dport %s accept\n" % (a, p) for p in ("22", "2222") for a in ("192.0.2.7", "192.0.2.8"))
    with open("/etc/hosts", encoding="utf-8") as fh:
        assert (w.top / "session/etc-hosts").read_text() == fh.read() + "192.0.2.7 one.example\n192.0.2.8 one.example\n"
    assert said(capfd) == ["strict --ssh: one.example reachable at 192.0.2.7 192.0.2.8 on port %s (direct, outside the proxy)" % p for p in ("22", "2222", "22")]


def test_strict_gives_each_host_its_name(w):
    w.says("two.example", host="two.example")
    w.put(str(w.top / "says/addresses"), "192.0.2.7 STREAM x\n")
    assert w.ssh("one.example", "two.example", mode="strict", quiet="1")[0] == 0
    assert (w.top / "session/etc-hosts").read_text().endswith("192.0.2.7 one.example\n192.0.2.7 two.example\n") and (w.top / "session/firewall").read_text().count("192.0.2.7") == 1


def test_the_hosts_file_of_a_host_that_has_it_by_a_link_is_read(w, monkeypatch):
    w.put("~/static", "192.0.2.1 printer\n")
    monkeypatch.setattr(broker, "HOSTS", w.link("~/hosts", "~/static"))
    w.put(str(w.top / "says/addresses"), "192.0.2.7 STREAM x\n")
    assert w.ssh("one.example", mode="strict", quiet="1")[0] == 0
    assert (w.top / "session/etc-hosts").read_text() == "192.0.2.1 printer\n192.0.2.7 one.example\n"


@pytest.mark.parametrize("lacks, says", [(False, "strict --ssh: cannot resolve 'one.example' to an IPv4 address to pin the firewall (IPv6-only is not supported yet)."), (True, "strict --ssh needs 'getent' to resolve hosts and pin the firewall; not found.")])
def test_a_host_that_strict_cannot_open_refuses_before_an_agent_is_started(w, lacks, says, monkeypatch, capfd):
    if lacks:
        assert programs.addresses("one.example", {"PATH": "/nowhere"}) is None
        monkeypatch.setattr(programs, "addresses", lambda name, env: None)
    assert w.ssh("one.example", mode="strict", quiet="1") == (1, None) and said(capfd) == [says] and not any("ssh-agent" in x for x in w.file("log"))
    assert w.ssh("one.example")[0] == 0 and "/etc/hosts" not in w.ssh("one.example")[1]  # in another mode none is asked for


@pytest.mark.parametrize("name, says", [("ssh_config.d/a", "cannot copy /etc/ssh/ssh_config.d/a for the sandbox's ssh: No space left on device"), ("etc-hosts", "strict --ssh: cannot write in /s: No space left on device")])
def test_what_is_said_where_a_file_of_the_session_cannot_be_written(name, says, monkeypatch):
    b = broker.Broker.__new__(broker.Broker)
    b.session, b.copies, b.names, b.asked = "/s", {"a": "/dev/null"} if "/" in name else {}, {}, broker.Asked(("x",), False, "", "", "strict")
    monkeypatch.setattr(broker.os, "mkdir", lambda *_: None)
    monkeypatch.setattr(b, "_put", lambda *_: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(Refused) as e:
        b._writes()
    assert e.value.messages == (says,)


# ---- by the real programs ----

REAL = pytest.mark.skipif(not all(shutil.which(x) for x in ("ssh-agent", "ssh-add", "ssh-keygen")), reason="no openssh-client on this host")


@pytest.mark.skipif(not shutil.which("ssh"), reason="no ssh on this host")
def test_the_real_ssh_runs_no_command_of_the_configuration_and_goes_by_the_other_branch(w):
    """And it does run each where it has a shell: so the marker can be there."""
    w.put("~/.ssh/config", "Match exec \"touch %s/ran\"\n  Port 2201\nMatch !exec \"touch %s/ran\"\n  Port 2202\nHost *\n  ProxyCommand touch %s/ran\n  KnownHostsCommand /usr/bin/touch %s/ran\n  LocalCommand touch %s/ran\n  PermitLocalCommand yes\n" % ((w.top,) * 5))
    os.chmod(w.path("~/.ssh/config"), 0o600)
    w.program("ssh", 'exec %s -F "%s" "$@"' % (shutil.which("ssh"), w.path("~/.ssh/config")))
    env = {"PATH": w.programs + ":/usr/bin:/bin", "HOME": str(w.home), "SHELL": "/bin/sh"}
    assert programs.resolved("one.example", env).port == "2202" and not (w.top / "ran").exists()
    out = subprocess.run([w.programs + "/ssh", "-G", "one.example"], env=env, capture_output=True, text=True, check=True).stdout
    assert "port 2201\n" in out and (w.top / "ran").exists()


@pytest.fixture
def real(w, monkeypatch):
    """The host with the real agent and keys: `id` in ~/.ssh, `k` in the project, and the host's own on record."""
    for name in ("ssh-agent", "ssh-add", "ssh-keygen"):
        os.unlink(w.programs + "/" + name)
    monkeypatch.setenv("SSH_ASKPASS_REQUIRE", "never")
    for path in ("~/.ssh/id", "./k", "~/.ssh/hostkey"):
        for x in (path, path + ".pub"):
            if os.path.exists(w.path(x)):
                os.unlink(w.path(x))
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "key " + path, "-f", w.path(path)], check=True, stdin=subprocess.DEVNULL)
    with open(w.path("~/.ssh/hostkey.pub"), encoding="utf-8") as fh:
        w.put("~/.ssh/known_hosts", "one.example %s\n" % " ".join(fh.read().split()[:2]))
    yield w
    pid = w.top / "session/agent.pid"
    if pid.exists() and running(int(pid.read_text())):
        os.kill(int(pid.read_text()), signal.SIGTERM)


def running(pid):
    try:
        with open("/proc/%d/comm" % pid, encoding="utf-8") as fh:
            return fh.read() == "ssh-agent\n"
    except OSError:
        return False


def holds(w):
    p = subprocess.run(["ssh-add", "-l"], env={**os.environ, "SSH_AUTH_SOCK": str(w.top / "session/agent.sock")}, capture_output=True, text=True, check=False)
    return [" ".join(x.split()[2:4]) for x in p.stdout.splitlines()]


@REAL
@pytest.mark.parametrize("key, holds_", [("", "key ~/.ssh/id"), ("k", "key ./k")])
def test_the_real_agent_holds_the_key_by_its_path_and_by_its_opening(real, key, holds_):
    assert real.ssh("one.example", key=key)[0] == 0 and holds(real) == [holds_]


@REAL
def test_the_real_agent_is_gone_where_the_launch_fails(real, monkeypatch):
    seen = []
    monkeypatch.setattr(mounted.made, "recorded", lambda *_: seen.append(int((real.top / "session/agent.pid").read_text())) or (_ for _ in ()).throw(Refused(1, "x")))
    assert real.ssh("one.example")[0] == 1
    deadline = 200
    while running(seen[0]) and deadline:
        deadline -= 1
        signal.sigtimedwait([], 0.02)
    assert seen and not running(seen[0])


@REAL
def test_the_real_ssh_add_loads_no_certificate_beside_an_opening_and_one_beside_a_path(real, capfd):
    for path in ("~/.ssh/id", "./k"):
        subprocess.run(["ssh-keygen", "-q", "-s", real.path("~/.ssh/hostkey"), "-I", "cert", "-n", "u", real.path(path) + ".pub"], check=True, capture_output=True)
    assert real.ssh("one.example")[0] == 0 and len(holds(real)) == 2
    os.kill(int((real.top / "session/agent.pid").read_text()), signal.SIGTERM)
    assert real.ssh("one.example", key="k")[0] == 0 and holds(real) == ["key ./k"]
    assert "session agent: k-cert.pub is not loaded, as k lies where a sandbox can be given to write" in said(capfd)
