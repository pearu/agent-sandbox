"""What becomes bwrap (agent_sandbox/launch/start.py, #504, Stage 5a): it opens what was judged, and hands bwrap the openings. A stand-in for bwrap says what it was given."""

import ast
import json
import os
import pathlib
import re
import stat
import subprocess
import sys

import pytest

from agent_sandbox.launch import start
from conftest import ROOT

FILE = pathlib.Path(start.__file__)
SAYS = """#!%s -IS
import fcntl, json, os, sys
a = sys.argv[1:]
fds = {n: os.readlink("/proc/self/fd/" + n) for n in os.listdir("/proc/self/fd") if int(n) > 2 and os.path.lexists("/proc/self/fd/" + n)}
words = [os.fsdecode(w) for w in open(int(a[1]), "rb", closefd=False).read().split(b"\\0")[:-1]] if a[0] == "--args" else None
print(json.dumps({"first": a[0], "rest": a[2:], "words": words, "fds": {n: p for n, p in fds.items() if n != a[1]}, "file": fds[a[1]], "environ": sorted(os.environ), "modes": {n: fcntl.fcntl(int(n), fcntl.F_GETFL) & os.O_ACCMODE for n in fds}}))
""" % sys.executable


@pytest.fixture
def place(tmp_path):
    top = pathlib.Path(os.path.realpath(tmp_path))
    for d in "home/proj/sub", "ext/d", "s", "state/r":
        (top / d).mkdir(parents=True)
    (top / "ext/f").write_text("x")
    (top / "bwrap").write_text(SAYS)
    (top / "bwrap").chmod(0o755)
    return top


def run(top, *words, command=("sh", "-c", "a  b")):
    (top / "s/bwrap.args").write_bytes(b"".join(os.fsencode(str(w)) + b"\0" for w in words))
    return subprocess.run([sys.executable, "-I", "-S", str(FILE), str(top / "bwrap"), str(top / "s/bwrap.args"), str(top / "home"), "--", *command], capture_output=True, text=True, timeout=30,
                          env={"SECRET": "x"}, stdin=subprocess.DEVNULL)


def test_what_was_judged_is_handed_over_open_and_every_other_word_as_it_is(place):
    d, f, r = place / "ext/d", place / "ext/f", place / "state/r"
    odd = place / "ext/a\nb\t "
    odd.mkdir()
    got = json.loads(run(place, "--unshare-all", "--ro-bind", "/usr", "/usr", "--bind-judged", d, "/d", "--ro-bind-judged", f, "/f", "--bind-own", r, "/r", "--ro-bind-own", r, "/r2", "--ro-bind-judged", odd, odd, "--setenv", "A", "").stdout)
    w = got["words"]
    fds = [w[5], w[8], w[11], w[14], w[17]]
    assert [got["fds"].pop(n) for n in fds] == [str(d), str(f), str(r), str(r), str(odd)] and got["fds"] == {}
    assert [x for x in w if x not in fds] == ["--unshare-all", "--ro-bind", "/usr", "/usr", "--bind-fd", "/d", "--ro-bind-fd", "/f", "--bind-fd", "/r", "--ro-bind-fd", "/r2", "--ro-bind-fd", str(odd), "--setenv", "A", ""]
    assert got["first"] == "--args" and got["rest"] == ["--", "sh", "-c", "a  b"] and "SECRET" not in got["environ"]


def test_bwrap_has_its_words_from_a_file_with_no_name_and_the_ones_that_were_given_are_gone(place):
    """They name every path of the host that is bound, and what the environment has."""
    got = json.loads(run(place, "--unshare-all").stdout)
    assert got["file"].startswith(str(place / "s") + "/") and got["file"].endswith(" (deleted)") and os.listdir(place / "s") == []


@pytest.mark.parametrize("option", ["--bind-judged", "--ro-bind-judged"])
@pytest.mark.parametrize("turned", ["ext/d", "ext"])
def test_a_part_that_is_a_link_by_then_is_no_mount(place, option, turned):
    os.rename(place / turned, place / "was")
    (place / turned).symlink_to(place / "was")
    r = run(place, option, place / "ext/d", "/d")
    assert r.returncode == 1 and r.stdout == "" and "%s became a symbolic link while this launch looked at it" % (place / turned) in r.stderr


def test_of_asbs_own_the_way_is_the_users_and_its_name_is_no_link(place):
    """The user may have asb's state on another disk; no role can write on the way there."""
    os.rename(place / "state", place / "disk")
    (place / "state").symlink_to(place / "disk")
    assert json.loads(run(place, "--bind-own", place / "state/r", "/r").stdout)["words"][0] == "--bind-fd"
    assert "became a symbolic link" in run(place, "--bind-judged", place / "state/r", "/r").stderr
    os.rename(place / "disk/r", place / "disk/s")
    (place / "disk/r").symlink_to("s")
    assert "became a symbolic link" in run(place, "--bind-own", place / "state/r", "/r").stderr


def test_a_home_that_is_a_link_places_what_is_there_and_the_working_directory_is_none(place):
    """A launch begins in a real path: a link at its place was made since, whoever made it."""
    os.rename(place / "home", place / "h")
    (place / "home").symlink_to(place / "h")
    got = json.loads(run(place, "--bind-judged", place / "home/proj/sub", "/d").stdout)
    assert list(got["fds"].values()) == [str(place / "h/proj/sub")]
    os.rename(place / "h/proj", place / "p")
    (place / "h/proj").symlink_to(place / "p")
    for source in "home/proj", "home/proj/sub":
        r = run(place, "--bind-judged", place / source, "/d")
        assert r.returncode == 1 and "%s became a symbolic link while this launch looked at it" % (place / "home/proj") in r.stderr


def test_what_is_gone_or_cannot_be_opened_is_said_with_nothing_that_acts_on_a_terminal(place):
    r = run(place, "--bind-judged", place / "ext/\x1b[2Jno", "/d")
    assert r.returncode == 1 and "?[2Jno is gone since this launch looked at it. Refusing to launch" in r.stderr and "\x1b" not in r.stderr
    r = run(place, "--bind-judged", str(place / "ext") + "/" + "x" * 300, "/d")
    assert r.returncode == 1 and "could not be opened: File name too long. Refusing to launch" in r.stderr


def test_where_a_file_must_have_a_name_nothing_is_started(place):
    """The filesystem of the session's directory may have no such file."""
    code = "import os, runpy, sys\nreal = os.open\ndef opens(p, flags, *a, **k):\n    if flags & os.O_TMPFILE == os.O_TMPFILE: raise OSError(95, 'Operation not supported')\n    return real(p, flags, *a, **k)\nos.open = opens\nsys.argv = ['start', *%r]\nrunpy.run_path(%r, run_name='__main__')"
    (place / "s/w").write_bytes(b"--unshare-all\0")
    r = subprocess.run([sys.executable, "-I", "-S", "-c", code % ([str(place / "bwrap"), str(place / "s/w"), "/", "--", "sh"], str(FILE))], capture_output=True, text=True, timeout=30)
    assert (r.returncode, r.stdout) == (1, "") and r.stderr == "agent-sandbox: what bwrap is told could not be written to a file with no name in %s: Operation not supported. Refusing to launch\n" % (place / "s")


@pytest.mark.parametrize("after", [["--unshare-all"], []])
@pytest.mark.parametrize("word", [*start.options(), start.WAIT, start.FILTER])
def test_a_value_that_reads_as_a_word_of_its_own_is_said_to_be_one(place, word, after):
    """Under the preset that asks the package nothing, say. What the package writes behind such a word is a path from the root."""
    r = run(place, "--setenv", "X", word, *after)
    assert (r.returncode, r.stdout) == (1, "") and r.stderr == "agent-sandbox: bwrap is to have the value %s, a word that asb keeps for itself there. Give it another value. Refusing to launch\n" % word
    assert os.listdir(place / "s") == []


def test_the_filter_of_system_calls_is_handed_over_open_by_its_name(place):
    """The keeper's own copy, in asb's state, wherever the user has that: no role writes on its way."""
    (place / "state/r/f.bpf").write_text("x")
    os.rename(place / "state", place / "disk")
    (place / "state").symlink_to(place / "disk")
    got = json.loads(run(place, "--unshare-all", start.FILTER, place / "state/r/f.bpf").stdout)
    assert got["words"] == ["--unshare-all", "--seccomp", n := got["words"][2]] and got["fds"] == {n: str(place / "disk/r/f.bpf")} and got["modes"][n] == os.O_RDONLY


def test_bwrap_has_no_option_of_these():
    """One that nobody turned stops it."""
    table = re.search(r"(?m)^_as_bwrap_table='([^']*)'", pathlib.Path(ROOT, "agent-sandbox").read_text(encoding="utf-8"))[1]  # held to `bwrap --help` by init-mounts.bats
    OPTIONS = {x.split()[0] for x in table.splitlines()}
    assert "--bind" in OPTIONS and start.WAIT not in OPTIONS and not set(start.options()) & set(OPTIONS) and {fd for fd, _ in start.options().values()} <= set(OPTIONS)


def test_bwrap_waits_at_a_pipe_that_never_ends(place):
    """It is open for both in bwrap itself: where nobody is left to write there, bwrap waits, and starts nothing."""
    pipe = place / "s/go"
    got = json.loads(run(place, "--unshare-all", start.WAIT, pipe, "--dir", "/d").stdout)
    assert got["words"] == ["--unshare-all", "--block-fd", n := got["words"][2], "--dir", "/d"] and got["fds"] == {n: str(pipe)}
    assert stat.S_ISFIFO(os.stat(pipe).st_mode) and stat.S_IMODE(os.stat(pipe).st_mode) == 0o600 and got["modes"][n] == os.O_RDWR


def test_it_loads_the_packages_own_opening_and_nothing_else_of_it(place):
    """One rule of which link is followed: the file that the package imports, by its path."""
    tree = ast.parse(FILE.read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names == {"__future__", "os", "sys", "opened"}
    code = "import runpy, sys\nsys.argv = ['start', '/none', %r, '/', '--']\ntry:\n    runpy.run_path(%r, run_name='__main__')\nexcept OSError:\n    print(sys.modules['opened'].__file__, [m for m in sys.modules if m.startswith('agent_sandbox')])"
    (place / "s/w").write_bytes(b"")
    r = subprocess.run([sys.executable, "-I", "-S", "-c", code % (str(place / "s/w"), str(FILE))], capture_output=True, text=True, timeout=30)
    assert r.stdout == "%s []\n" % (FILE.parents[1] / "core/opened.py"), r.stderr
