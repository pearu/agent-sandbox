"""The step that mounts a role's own layers (agent_sandbox/launch/layers.py, #504, Stage 5a): what it finds on a blank, what it makes of that on the layer, and when it lets bwrap go on. The kernel's calls are played here, as a mount
takes rights that a test has not; the real ones are in tests/integration/layers.bats."""

import ast
import os
import pathlib
import stat
import subprocess
import sys
import time

import pytest

from agent_sandbox.launch import layers

FILE = pathlib.Path(layers.__file__)


@pytest.fixture
def top(tmp_path):
    return pathlib.Path(os.path.realpath(tmp_path))


class Mounts:
    """The kernel's part of `put`: what is moved onto PLACE takes its place, and what is moved below it is noted, as (what, where). A name that begins with MNT is a mount's place."""

    def __init__(self, monkeypatch, place, layer):
        self.place, self.layer, self.moved = place, layer, []
        real = os.stat

        def stat_(path, **kw):
            s = real(path, **kw)
            return os.stat_result([*s[:2], s.st_dev + 1, *s[3:]]) if isinstance(path, str) and path.startswith("mnt") and "dir_fd" in kw else s

        monkeypatch.setattr(layers.os, "stat", stat_)
        monkeypatch.setattr(layers, "call", self.call)

    def call(self, what, number, a, _a, b, _b, flags):
        assert (what, number, _a, _b, flags) == ("move_mount", 429, b"", b"", 0x44)
        a, b = (os.readlink("/proc/self/fd/%d" % fd) for fd in (a, b))
        if a == str(self.layer):
            assert b == str(self.place)
            os.rename(self.place, str(self.place) + ".blank")
            os.rename(self.layer, self.place)
        else:
            self.moved.append((os.path.relpath(a, str(self.place) + ".blank"), os.path.relpath(b, self.place)))
        return 0


def tree(d):
    return {os.path.relpath(os.path.join(a, x), d): os.readlink(p) if os.path.islink(p := os.path.join(a, x)) else "%o" % stat.S_IMODE(os.stat(p).st_mode) for a, ds, fs in os.walk(d) for x in ds + fs}


@pytest.fixture
def blank(top, monkeypatch):
    """A place with what bwrap makes on a blank: ways to mounts, a mount in a directory of its own, a file's, and a link."""
    monkeypatch.setattr(os, "umask", lambda _: 0)
    old = os.umask(0)
    (top / "p/way/mnt").mkdir(parents=True)
    (top / "p/way").chmod(0o700)
    (top / "p/mntd").mkdir()
    (top / "p/mntd/inside").mkdir()  # what a mount shows is its own
    (top / "p/mntf").write_text("")
    (top / "p/l").symlink_to("way/mnt")
    (top / "layer").mkdir()
    os.umask(old)
    return Mounts(monkeypatch, top / "p", top / "layer")


def put(m):
    fd, before = os.open(m.layer, os.O_PATH), len(os.listdir("/proc/self/fd"))
    old = os.umask(0)
    try:
        layers.put(str(m.place), fd)
    finally:
        os.umask(old)
        os.close(fd)
    assert len(os.listdir("/proc/self/fd")) == before - 1


def test_a_layer_is_put_over_the_blank_and_has_all_that_was_on_it(blank):
    subprocess.run(["true"], check=True)
    put(blank)
    assert tree(blank.place) == {"way": "700", "way/mnt": "755", "mntd": "755", "mntf": "444", "l": "way/mnt"}
    assert blank.moved == [("mntd", "mntd"), ("mntf", "mntf"), ("way/mnt", "way/mnt")]


def test_what_the_layer_has_already_is_left_as_it_is(blank):
    for d in "way", "way/mnt", "mntd":
        (blank.layer / d).mkdir(mode=0o711)
    (blank.layer / "mntf").write_text("text")
    (blank.layer / "l").symlink_to("way/mnt")
    before = tree(blank.layer)
    put(blank)
    assert tree(blank.place) == before and (blank.place / "mntf").read_text() == "text" and len(blank.moved) == 3


@pytest.mark.parametrize("name", ["mntd", "mntf", "way", "way/mnt"])
def test_no_mount_goes_through_a_link_that_the_layer_has(blank, top, name):
    """Nor is anything made where it leads, a place that could be written."""
    there = top / "there"
    there.mkdir()
    (there / "mntf").write_text("")
    (blank.layer / os.path.dirname(name)).mkdir(exist_ok=True)
    (blank.layer / name).symlink_to(there / "mntf" if name == "mntf" else there)
    with pytest.raises(OSError):
        put_loose(blank)
    assert all(where != name and not where.startswith((name + "/", "..")) for _, where in blank.moved) and os.listdir(there) == ["mntf"]


def test_nothing_is_made_where_a_link_to_nothing_leads(blank, top):
    """A role may leave one at the place of a file that is mounted."""
    (blank.layer / "mntf").symlink_to(top / "none")
    with pytest.raises(OSError):
        put_loose(blank)
    assert not os.path.lexists(top / "none")


def test_a_link_that_reads_otherwise_in_the_layer_is_no_answer(blank):
    (blank.layer / "l").symlink_to("/etc")
    with pytest.raises(OSError):
        put_loose(blank)


def test_what_bwrap_does_not_make_on_a_blank_is_no_answer(blank):
    (blank.place / "way/file").write_text("x")
    with pytest.raises(OSError, match="is no mount, link or directory"):
        put_loose(blank)
    assert blank.layer.is_dir()


def put_loose(m):
    fd = os.open(m.layer, os.O_PATH)
    try:
        layers.put(str(m.place), fd)
    finally:
        os.close(fd)


# ---- which process has the sandbox ----

def test_the_end_of_the_chain_is_found_and_a_process_of_the_hosts_is_no_sandbox():
    with subprocess.Popen(["sh", "-c", "sh -c 'sleep 60; :'; :"], stdout=subprocess.DEVNULL) as p:  # wait-ok: a process that only has to live
        until = time.monotonic() + 20
        while time.monotonic() < until and b"sleep" != pathlib.Path("/proc/%d/cmdline" % layers.last(p.pid)).read_bytes().split(b"\0")[0]:
            time.sleep(0.01)  # wait-ok: the chain's end, polled
        end = layers.last(p.pid)
        assert end != p.pid and pathlib.Path("/proc/%d/cmdline" % end).read_bytes() == b"sleep\x0060\0" and layers.last(end) == end
        assert not layers.ready(end)
        os.kill(end, 9)


def test_a_launch_that_has_ended_is_not_waited_for(capsys):
    with subprocess.Popen(["true"]) as p:
        begun = time.monotonic()
        with pytest.raises(SystemExit, match="did not come up"):
            layers.sandbox(p.pid)  # ended, and not yet waited for
        p.wait()
        with pytest.raises(SystemExit, match="did not come up"):
            layers.sandbox(p.pid)
        assert time.monotonic() - begun < layers.WAIT / 2


# ---- the whole, with the kernel's part played ----

PLAY = """
import ctypes, fcntl, os, sys
sys.argv = ["layers", *%r]
above = {0xB701: ["net"], 0xB702: ["uts", "user"]}  # stand-ins: the user namespace of the mounts, the one above it, and ours
fcntl.ioctl = lambda fd, what: os.open("/proc/self/ns/" + above[what].pop(0), os.O_RDONLY)
class Barred:  # after the first setns nothing can be imported
    def find_spec(self, name, *a): raise ImportError("import of " + name + " inside")
os.kill = lambda one, signal: print("ended one", one)
os.killpg = lambda group, signal: print("ended", group, int(signal))
class Libc:
    def prctl(self, what, signal): print("tied", what, int(signal)); return 0
    def setns(self, fd, kind):
        print("setns", os.readlink("/proc/self/fd/%%d" %% fd).split(":")[0]); sys.meta_path[:] = [Barred()]; return 0
    def unshare(self, what): print("unshare"); return 0
    def mount(self, a, at, *b): print("private", at.decode()); return 0
    def syscall(self, number, *a):
        v = [x.value for x in a]
        if number.value == 431 and v[1] == 1: print("set", v[2].decode(), os.fsdecode(os.readlink(v[3])) if v[3].startswith(b"/proc") else v[3].decode())
        elif number.value == 431: print("flag" if v[1] == 0 else "create", (v[2] or b"").decode())
        elif number.value == 429: print("move")
        elif number.value == 432: print("fsmount", v[2]); return os.open("/", os.O_PATH)
        else: return os.open("/", os.O_PATH)
        return ctypes.set_errno(22) or -1 if number.value == %r else 0
ctypes.CDLL = lambda *a, **k: Libc()
os.rmdir = lambda p: print("rmdir", p)
code = compile(open(%r).read(), %r, "exec")
space = {"__name__": "played", "__file__": %r}
exec(code, space)
space["ready"] = lambda pid: True
space["main"](sys.argv[1:])
"""


ENDED = "ended %d 9\n" % os.getpid()  # the launch's whole group, as it waits


class Session:
    def __init__(self, top):
        self.top, self.s = top, top / "s"
        for d in "s", "home/proj", "ext/low", "state/up", "state/wk", "home/proj/p":
            (top / d).mkdir(parents=True)
        os.mkfifo(self.s / "layers.go")
        self.fields = [str(top / "home/proj/p"), "judged", str(top / "ext/low"), str(top / "state/up"), str(top / "state/wk")]

    def run(self, fails=0):
        (self.s / "layers").write_bytes(b"".join(os.fsencode(x) + b"\0" for x in self.fields))
        go = os.open(self.s / "layers.go", os.O_RDWR | os.O_NONBLOCK)
        argv = [str(self.s), str(os.getpid()), str(os.getpid()), str(self.top / "home"), str(self.top / "home/proj")]
        r = subprocess.run([sys.executable, "-I", "-S", "-c", PLAY % (argv, fails, str(FILE), str(FILE), str(FILE))], capture_output=True, text=True, timeout=30)
        try:
            self.told = os.read(go, 9)
        except BlockingIOError:
            self.told = b""
        os.close(go)
        return r


@pytest.fixture
def session(top):
    return Session(top)


def test_the_layer_is_made_outside_of_openings_and_put_whole_and_then_bwrap_goes_on(session):
    second = [str(session.top / "home/proj"), "own", str(session.top / "state/up"), str(session.top / "ext/low"), str(session.top / "state/wk")]
    session.fields += second
    r = session.run()
    f = session.fields
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and r.stderr == "" and session.told == b"1", r.stderr
    one = lambda n: ["set source overlay", "set lowerdir " + f[n + 2], "set upperdir " + f[n + 3], "set workdir " + f[n + 4], "flag userxattr", "create ", "fsmount 6"]  # nosuid, nodev  # noqa: E731
    assert lines[:5] == ["tied 1 15", "setns uts", "setns net", "tied 1 15", "unshare"]  # asked again once its rights have changed
    lines = [x for x in lines if x != "tied 1 15"]
    inside = [n for n, x in enumerate(lines) if x == "setns mnt"]
    assert lines[inside[0] - 16:] == ["unshare", "private /", *one(0), *one(5), "setns mnt", "move", "move", "rmdir " + layers.MARK]
    assert lines[:inside[0] - 16] == ["setns uts", "setns net"] and len(inside) == 1  # the outermost first, and not ours


@pytest.mark.parametrize("n, turned", [(2, "ext/low"), (2, "ext"), (3, "state/up"), (4, "state/wk"), (2, "home/proj")])
def test_a_path_that_is_a_link_by_then_is_no_layer_and_bwrap_waits(session, n, turned):
    """The project as any other: a launch begins in a real path."""
    session.fields[2] = str(session.top / "home/proj") if turned == "home/proj" else session.fields[2]
    os.rename(session.top / turned, session.top / "was")
    (session.top / turned).symlink_to(session.top / "was")
    r = session.run()
    assert r.returncode == 1 and session.told == b"" and "setns mnt" not in r.stdout and r.stdout.endswith(ENDED)
    assert "connect: %s became a symbolic link while this launch looked at it" % (session.top / turned) in r.stderr and r.stderr.endswith(". Refusing to launch\n")


@pytest.mark.parametrize("own", [True, False])
def test_the_way_to_asbs_own_is_the_users(session, own):
    os.rename(session.top / "state", session.top / "disk")
    (session.top / "state").symlink_to(session.top / "disk")
    low = session.top / "state/low"
    low.mkdir()
    session.fields[1:3] = ["own" if own else "judged", str(low)]
    r = session.run()
    assert (r.returncode, session.told) == ((0, b"1") if own else (1, b"")), r.stderr


def test_what_is_gone_is_said_with_nothing_that_acts_on_a_terminal(session):
    session.fields[2] = str(session.top / "ext/\x1b[2Jno")
    r = session.run()
    assert r.returncode == 1 and session.told == b"" and "?[2Jno is gone since this launch looked at it. Refusing to launch" in r.stderr and "\x1b" not in r.stderr


def test_a_failure_before_any_layer_names_the_first(session, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "PLAY", PLAY.replace('["net"]', '["none"]'))
    r = session.run()
    assert r.returncode == 1 and session.told == b"" and "the copy-on-write layer of %s could not be mounted: No such file" % session.fields[0] in r.stderr


@pytest.mark.parametrize("fails", [431, 429])
def test_a_call_that_fails_is_no_layer_and_bwrap_waits(session, fails):
    session.fields[0] = str(session.top / "home/proj/\x1bp")
    os.mkdir(session.fields[0])
    r = session.run(fails)
    assert r.returncode == 1 and session.told == b"" and r.stdout.endswith(ENDED), r.stderr
    assert "the copy-on-write layer of %s could not be mounted: " % (session.top / "home/proj/?p") in r.stderr and "Invalid argument. Refusing to launch" in r.stderr


def group(leader):
    """The processes of a group, by their own numbers."""
    found = []
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            state, _, its = pathlib.Path("/proc/%s/stat" % p).read_text().rpartition(")")[2].split()[:3]
        except OSError:
            continue
        found += [int(p)] if state != "Z" and int(its) == leader else []
    return found


STEP = """
import os, time
space = {"__name__": "played"}
exec(compile(open(%r).read(), "layers", "exec"), space)
def waits(*a):
    with open(%r, "w") as fh: fh.write("%%d\\n" %% os.getpid())
    time.sleep(300)  # wait-ok: it is ended
space["mounted"] = waits
space["main"](["", %r, str(0 if %r else os.getppid()), "", ""])
"""


@pytest.mark.parametrize("how", ["the supervisor is killed", "the step is told to end", "the supervisor had ended before"])
def test_a_launch_that_waits_is_ended_with_its_supervisor(top, how):
    """All of its group, which nobody else would end: a process of it stays when its parent ends."""
    said, before = top / "step", how == "the supervisor had ended before"
    launch = subprocess.Popen(["sh", "-c", "sleep 300 & exec sleep 300"], start_new_session=True, stdout=subprocess.DEVNULL)  # wait-ok: processes that only have to live
    supervisor = subprocess.Popen([sys.executable, "-c", "import subprocess, sys\nsubprocess.run([sys.executable, '-I', '-S', '-c', sys.argv[1]])", STEP % (str(FILE), str(said), str(launch.pid), before)], stdout=subprocess.DEVNULL)
    until = time.monotonic() + 30

    def wait(true):
        while not true():
            assert time.monotonic() < until, how
            time.sleep(0.01)  # wait-ok: polled, with an end
    try:
        if not before:
            wait(lambda: len(group(launch.pid)) == 2)  # so the search finds what waits
            wait(lambda: said.exists() and said.read_text().endswith("\n"))
            os.kill(supervisor.pid, 9) if how == "the supervisor is killed" else os.kill(int(said.read_text()), 15)
        launch.wait(timeout=30)
        wait(lambda: group(launch.pid) == [])
    finally:
        for p in group(launch.pid):
            os.kill(p, 9)
        supervisor.kill()
        supervisor.wait()


def test_the_file_stands_alone():
    """It is started by its path, and has the packages' one rule of which link is followed."""
    tree_ = ast.parse(FILE.read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree_) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree_) if isinstance(n, ast.ImportFrom)}
    assert names == {"__future__", "collections.abc", "contextlib", "ctypes", "fcntl", "os", "signal", "stat", "sys", "time", "types", "typing", "opened"}
