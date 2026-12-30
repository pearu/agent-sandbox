"""The stores of the roles and their keepers (agent_sandbox/core/stores.py, core/keeper.py, #504, T106): which directory is one, what its
records say, and whether the role runs, by the same rule as the bash that has the keeper until Stage 6."""

import os
import shutil
import subprocess

import pytest

from agent_sandbox.core import files, keeper
from agent_sandbox.core.stores import NOT_ONE, Held, On, Store, role_name_ok, slug, stores
from conftest import ROOT

ENGINE = os.path.join(ROOT, "agent-sandbox")


def started(pid):
    with open("/proc/%s/stat" % pid) as fh:
        return fh.read().rpartition(")")[2].split()[19]


@pytest.mark.parametrize("name, ok", [
    ("a", True), ("0", True), ("planner-1", True), ("A.b_c-", True), ("a..b", True), ("a" * 200, True),
    ("", False), ("a" * 201, False), (".a", False), ("-a", False), ("_a", False), ("a b", False), ("a/b", False), ("a\n", False), ("*", False), ("a@b", False),
    ("é1", False), ("aé", False), ("\u0661", False)])  # an Arabic one: a digit to str.isdigit
def test_a_roles_name(name, ok):
    assert role_name_ok(name) is ok


@pytest.mark.parametrize("locale", ["C", "C.UTF-8", "en_US.UTF-8"])
def test_a_roles_name_is_the_engines_in_every_locale(locale):
    """_as_role_name_ok, which bash's callers keep until Stages 3b and 5a."""
    names = ["", "a", "é1", "aé", "\u0661", "\u00aa", "a" * 200, "a" * 201, "..", "a\n", "\udcff", "a\udcff", *map(chr, range(1, 128)), *("a" + chr(n) for n in range(1, 128))]
    ask = 'source "$1"; for n in "${@:2}"; do ! _as_role_name_ok "$n" || printf "%s\\0" "$n"; done'
    env = {"LC_ALL": locale, "PATH": "/usr/bin:/bin"}
    got = subprocess.run(["bash", "-c", ask, "_", ENGINE, *names], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, check=False).stdout
    assert got.decode().split("\0")[:-1] == [n for n in names if role_name_ok(n)]


# ---- which are stores ----


def test_a_store_is_a_directory_of_its_own_at_each_level(tmp_path):
    state = tmp_path / "state"
    for d in ("p/-w-x/a", "p/-w-x/b", "p/-w-y/a", "p/accounts/a", "p/-w-x/.h", "p/-w-x/é1", "q/-w-x/a", "other/-w-x/a"):
        (state / d).mkdir(parents=True)
    (state / "p/-w-x/file").write_text("")
    (state / "p/-w-x/link").symlink_to("a")
    (state / "p/-linked").symlink_to("-w-x")
    (state / "linked").symlink_to("p")
    found = [(s.profile, s.slug, s.role) for s in stores(str(state), ["linked", "none", "p", "q"])]
    assert found == [("p", "-w-x", "a"), ("p", "-w-x", "b"), ("p", "-w-y", "a"), ("q", "-w-x", "a")]
    assert [(s.path, s.role) for s in stores(str(state), ["p"], "-w-y")] == [(str(state / "p/-w-y/a"), "a")]
    assert list(stores(str(state), ["p"], "-none")) == list(stores(str(tmp_path / "none"), ["p"])) == []


# ---- its records ----


@pytest.fixture
def store(tmp_path):
    (tmp_path / "keeper").mkdir()
    return Store(str(tmp_path), "plain", "-p", "a")


def record(s, name, text):
    with open(os.path.join(s.path, name), "wb") as fh:
        fh.write(text if isinstance(text, bytes) else text.encode())


def test_a_projects_name_in_the_state_directory_is_the_engines():
    paths = ["/a/b", "/a b/c.d_e", "/é/x", "/", "/x" * 100, "/x" * 100 + "y", "/é" * 150]
    said = subprocess.run(["bash", "-c", 'source "$1"; shift; for p; do printf "%s\n" "$(_as_path_slug "$p")"; done', "_", os.path.join(ROOT, "agent-sandbox"), *paths], capture_output=True, text=True, encoding="utf-8",
                          env={"PATH": "/usr/bin:/bin", "HOME": "/h", "LC_ALL": "C.UTF-8"}, check=True).stdout.split("\n")
    assert [slug(p) for p in paths] == said[:-1] and len({len(x) for x in said[-4:-1]}) == 2


def test_what_the_last_launch_had_at_a_path(store):
    """By the longest path that holds it: a place in a store of the role's, the user's own, or none; and for a role that was never launched, the user's own."""
    assert store.has("/h/a", "/native") == "/native"
    rows = [("one", "own", "/h/a", "/s/a"), ("two", "read-write", "/h/a/b", "/h/a/b"), ("three", "copy-on-write", "/h/c", "-"), ("four", "own", "/h/d", ""), ("bad", "row")]
    for order in rows, rows[::-1]:
        with open(store.path + "/record.tsv", "w", encoding="utf-8") as fh:
            fh.write("".join("\t".join(r) + "\n" for r in order))
        assert [store.has(p, "/native") for p in ("/h/a", "/h/a/x", "/h/a/b/x", "/h/ab", "/h/c", "/h/c/x", "/h/d", "/h")] == ["/s/a", "/s/a/x", "/h/a/b/x", "", "", "", "", ""]


def test_what_a_path_is_held_by_is_the_longest_of_the_record_and_the_rest_below_it(store):
    assert store.held("/h/d") is None  # never launched
    record(store, "record.tsv", "c\town\t/h/d\t/s/own\nd\tcopy\t/h/d/in\t/s/copy\ne\tread-only\t/h/e\t\nf\tcopy-on-write\t/h/f\t-\nshort\t/h/g\n")
    held = {p: store.held(p) for p in ("/h/d", "/h/d/x/y", "/h/d/in", "/h/d/in/x", "/h/e/x", "/h/f/x", "/h/dd", "/h/g")}
    assert held == {"/h/d": Held("c", "own", "/s/own", ""), "/h/d/x/y": Held("c", "own", "/s/own", "/x/y"), "/h/d/in": Held("d", "copy", "/s/copy", ""), "/h/d/in/x": Held("d", "copy", "/s/copy", "/x"), "/h/e/x": Held("e", "read-only", "", "/x"),
                    "/h/f/x": Held("f", "copy-on-write", NOT_ONE, "/x"), "/h/dd": Held(), "/h/g": Held()}
    assert [store.has(p, "/n") for p in held] == ["/s/own", "/s/own/x/y", "/s/copy", "/s/copy/x", "", "", "", ""]


def test_the_place_on_record_is_given_plain_whatever_the_state_directory_was_written_with(store):
    """An asb from before wrote it as a variable of the user's had it; and by that name it would be no store in the state directory. A `..` stays: above a link it is another directory than the text says."""
    for place, want in (("/x/./state/b/own", "/x/state/b/own"), ("/x//state/b/own/.", "/x/state/b/own"), ("/x/l/../state/b/own", "/x/l/../state/b/own"), (NOT_ONE, NOT_ONE), ("", "")):
        record(store, "record.tsv", "c\town\t/h/d\t%s\n" % place)
        assert store.held("/h/d/x") == Held("c", "own", want, "/x")


def test_its_project(store):
    assert store.project == ""
    for text, want in (("/p/x\n", "/p/x"), ("/p/x", "/p/x"), ("/a b \nmore\n", "/a b "), ("", ""), (b"/p/\xff\n", "/p/\udcff")):
        record(store, "project", text)
        assert store.project == want


def test_its_agent_and_where_it_was_named(store):
    assert store.agent is None
    for text, want in (("line\nclaude\n", ("line", "claude")), ("dotfile:[agent:a]\nclaude --x y\n", ("dotfile:[agent:a]", "claude --x y")), ("x\ny\nz\n", ("x", "y")),
                       ("line\n", None), ("line", None), ("\nclaude\n", None), ("", None)):
        record(store, "agent", text)
        assert store.agent == want


@pytest.mark.parametrize("text, account", [
    (None, ""), ("plain\t\n", ""), ("plain\twork\n", "work"), ("plain\té\n", "é"), ("plain\n", ""),
    ("other\twork\n", None), ("plain\t../x\n", None), ("plain\t-\n", None), ("plain\ta\tb\n", None), ("", None), ("\n", None), (b"plain\t\xff\n", None)])
def test_the_account_of_its_last_launch(store, text, account):
    if text is not None:
        record(store, "account", text)
    assert store.on(False) == On(account, "")


@pytest.mark.parametrize("text, version", [("plain\t1.2.3\n", "1.2.3"), ("plain\t\n", ""), ("other\t1.2.3\n", ""), ("plain\t../x\n", ""), ("", ""), ("plain\t1.2.3\n\n", "1.2.3")])
def test_the_version_of_its_last_launch(store, text, version):
    record(store, "version", text)
    assert store.on(False) == On("", version)


def test_a_record_that_is_a_link_or_a_fifo_says_nothing(store, tmp_path):
    record(store, "elsewhere", "plain\twork\n")
    os.symlink("elsewhere", tmp_path / "account")
    os.mkfifo(tmp_path / "version")
    os.mkfifo(tmp_path / "project")
    (tmp_path / "agent").mkdir()
    assert (store.on(False), store.project, store.agent) == (On(None, ""), "", None)


@pytest.mark.parametrize("make", [os.mkfifo, os.mkdir, lambda f: f.symlink_to("/dev/null"), lambda f: f.write_text("x"), lambda f: None], ids=["a FIFO", "a directory", "a link", "a file", "nothing"])
def test_reading_what_a_sandbox_can_write_leaves_nothing_open_whatever_it_is(tmp_path, make):
    make(tmp_path / "x")
    before = os.listdir("/proc/self/fd")
    for _ in range(50):
        files.read_if_regular(tmp_path / "x")
    assert len(os.listdir("/proc/self/fd")) == len(before)


@pytest.mark.parametrize("policy, on", [
    ("preset\tshared\t--preset\naccount\t-\tnowhere\nversion\t2.0.0\tx\n", On("", "2.0.0")), ("account\tplain/k\t--account\n", On("k", "")), ("account\tplain/é\tx\n", On("é", "")),
    ("account\tother/k\tx\nversion\tx\tx\n", On(None, "")), ("account\tplain/../k\tx\n", On(None, "")), ("", On(None, "")), ("account\n", On(None, ""))])
def test_what_a_role_that_runs_is_on_is_its_keepers_to_say(store, policy, on):
    record(store, "account", "plain\tlast\n")
    record(store, "version", "plain\t1.0.0\n")
    record(store, "keeper/policy", policy)
    assert store.on(True) == on
    assert store.on(False) == On("last", "1.0.0")


# ---- its keeper ----


def test_a_keeper_runs_as_bash_has_it(tmp_path):
    me = os.getpid()
    program = tmp_path / "a ) (b"  # its name in /proc/PID/stat, which bash and this read to the last `)`
    shutil.copy("/bin/sleep", program)
    other = subprocess.Popen([program, "60"])
    try:
        i, o = "%d %s" % (me, started(me)), "%d %s" % (other.pid, started(other.pid))
        gone = subprocess.Popen(["true"])
        gone.wait()
        cases = {
            "both": "%s %s %s\n" % (i, o, i), "four": "%s %s\n" % (i, o), "blanks": " %s\t%s \n" % (i, o),
            "payload gone": "%s %d 5 %s\n" % (i, gone.pid, i), "supervisor gone": "%d 5 %s %s\n" % (gone.pid, o, i),
            "another's pid": "%d 1 %s\n" % (me, o), "another's payload": "%s %d 1\n" % (i, other.pid),
            "cut": "%s %s" % (i, o), "three": "%s %d\n" % (i, other.pid), "empty": "", "a line": "\n", "second line": "\n%s %s\n" % (i, o),
            "words": "a b c d\n", "a path": "../%d 1 %s\n" % (me, o), "negative": "-1 1 %s\n" % o, "a NUL": "\0 1 %s\n" % o, "none": None}
        for n, text in cases.items():
            (tmp_path / n / "keeper").mkdir(parents=True)
            if text is not None:
                (tmp_path / n / "keeper/id").write_text(text)
        ours = {n: keeper.live(str(tmp_path / n)) for n in cases}
        assert {n for n, x in ours.items() if x} == {"both", "four", "blanks"}
        assert ours["both"] == [str(me), str(other.pid), str(me)]
        ask = 'source "$1"; for sb in "${@:2}"; do _keeper_spid= _keeper_target=; _as_keeper_live "$sb" && echo "${sb##*/}:$_keeper_spid:$_keeper_target"; done; :'
        said = subprocess.run(["bash", "-c", ask, "_", ENGINE, *(str(tmp_path / n) for n in cases)], capture_output=True, text=True, check=True).stdout
        assert said.splitlines() == ["%s:%s:%s" % (n, *x[:2]) for n, x in ours.items() if x]
    finally:
        other.kill()
        other.wait()


def test_who_is_joined(tmp_path):
    me = "%d %s\n" % (os.getpid(), started(os.getpid()))
    assert keeper.joined(str(tmp_path)) == 0
    d = tmp_path / "keeper/joined"
    d.mkdir(parents=True)
    for n, text in (("1", me), ("2", me), ("3", "%d 1\n" % os.getpid()), ("4", ""), (".5", me), ("6", "%d\n" % os.getpid())):
        (d / n).write_text(text)
    (d / "dir").mkdir()
    os.mkfifo(d / "fifo")
    assert keeper.joined(str(tmp_path)) == 2
