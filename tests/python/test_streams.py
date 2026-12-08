"""The standard streams, set up once at the entry point (core.streams, T85): a closed fd 0-2,
or a read-only fd 1 or 2, opened on /dev/null; sys.stdout and sys.stderr made or set to
utf-8 with surrogateescape. Each verb is run as a child with the fd closed (or read-only),
as a caller leaves it: its status and the files it writes are those of a run with every
stream open."""

import os
import subprocess
import sys

import pytest

from conftest import ROOT
from init_harness import handover

MAIN = os.path.join(ROOT, "agent_sandbox", "__main__.py")

# how the caller leaves the fds: closed, or (1, 2) open for reading only -- bash 5.3 runs
# a script given `2>&-` with its own script on fd 2, read-only
CASES = ["0 closed", "1 closed", "2 closed", "1 read-only", "2 read-only", "0 1 2 closed"]
VERB_CASES = ["open", "1 closed", "2 closed", "2 read-only", "0 1 2 closed"]


def run(argv, case, tmp_path, cwd=None, env=None):
    """ARGV run as a child whose fds 0-2 are as CASE leaves them ("open": each its own
    file), fd 9 a pipe it may write to: (status, what it wrote on fd 9)."""
    touched = [int(x) for x in case.split() if x.isdigit()]
    ro = tmp_path / "read-only"
    ro.write_text("")
    r, w = os.pipe()

    def child():
        os.dup2(w, 9)
        for fd in touched:
            if case.endswith("read-only"):
                os.dup2(os.open(ro, os.O_RDONLY), fd)
            else:
                os.close(fd)

    (tmp_path / "in").write_text("")
    with open(tmp_path / "in", "rb") as in_, open(tmp_path / "out", "wb") as out, open(tmp_path / "err", "wb") as err:
        p = subprocess.Popen(argv, stdin=in_, stdout=out, stderr=err, pass_fds=(9,),
                             preexec_fn=child, cwd=cwd, env=env)
    os.close(w)
    with os.fdopen(r, encoding="utf-8") as fh:
        log = fh.read()
    return p.wait(), log


PROBE = """
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
from agent_sandbox import core
core.streams()
log = os.fdopen(9, "w")
for fd in (0, 1, 2):
    print(fd, os.readlink("/proc/self/fd/%d" % fd), os.get_inheritable(fd), file=log)
print(sys.stdout.encoding, sys.stdout.errors, sys.stderr.encoding, sys.stderr.errors, file=log)
def link(fd):
    try:
        return os.readlink("/proc/self/fd/%d" % fd)
    except OSError:  # listdir's own fd, closed since
        return None
print(sum(link(int(fd)) == os.devnull for fd in os.listdir("/proc/self/fd") if int(fd) > 2), file=log)
log.flush()
subprocess.run([sys.executable, "-c", "import os; print(*(os.readlink('/proc/self/fd/%d' % fd) for fd in (0, 1, 2)), "
                "file=os.fdopen(9, 'w'))"], pass_fds=(9,))
"""


@pytest.mark.parametrize("case", CASES)
def test_streams_open_dev_null_on_a_closed_or_read_only_fd_for_the_run_and_its_children(tmp_path, case):
    st, log = run([sys.executable, "-I", "-c", PROBE, ROOT], case, tmp_path)
    assert st == 0, log
    got = log.splitlines()
    fds = {int(line.split()[0]): line.split()[1:] for line in got[:3]}
    child = got[5].split()
    touched = {int(x) for x in case.split() if x.isdigit()}
    for fd in touched:
        assert fds[fd] == [os.devnull, "True"]  # /dev/null, inheritable
        assert child[fd] == os.devnull  # a child inherits it
    for fd in {0, 1, 2} - touched:
        assert fds[fd][0] != os.devnull  # left as the caller gave it
    assert got[3] == "utf-8 surrogateescape utf-8 surrogateescape"
    assert got[4] == "0"  # no other fd left open on /dev/null


def test_streams_set_utf8_with_surrogateescape_on_the_streams_python_made():
    # in process: pytest's capture streams, set by the conftest's pytest_runtest_call
    assert (sys.stdout.encoding, sys.stdout.errors) == ("utf-8", "surrogateescape")
    assert (sys.stderr.encoding, sys.stderr.errors) == ("utf-8", "surrogateescape")


# the encoding too, not only the errors: a caller whose streams are not utf-8 -- the C
# locale with Python's UTF-8 mode off gives ascii -- gets utf-8 streams all the same
ASCII = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}


@pytest.mark.parametrize("case", ["open", "1 closed", "2 closed"])
def test_streams_are_utf8_where_the_callers_locale_is_not(tmp_path, case):
    given = subprocess.run([sys.executable, "-I", "-X", "utf8=0", "-c", "import sys; print(sys.stdout.encoding)"],
                           env=ASCII, capture_output=True, check=True).stdout
    assert given == b"ascii\n"  # the caller's, not utf-8: what this test needs
    st, log = run([sys.executable, "-I", "-X", "utf8=0", "-c", PROBE, ROOT], case, tmp_path, env=ASCII)
    assert st == 0, log
    assert log.splitlines()[3] == "utf-8 surrogateescape utf-8 surrogateescape"


# each verb: its status with the fds as the caller leaves them
@pytest.mark.parametrize("case", VERB_CASES)
def test_self_check_with_a_stream_closed_or_read_only_keeps_its_status(tmp_path, case):
    assert run([sys.executable, "-I", MAIN, "self-check"], case, tmp_path)[0] == 0


@pytest.mark.parametrize("case", VERB_CASES)
def test_the_usage_with_a_stream_closed_or_read_only_keeps_its_status(tmp_path, case):
    assert run([sys.executable, "-I", MAIN, "no-such-verb"], case, tmp_path)[0] == 2


def _project(tmp_path, name):
    home, proj = tmp_path / name / "home", tmp_path / name / "proj"
    home.mkdir(parents=True)
    proj.mkdir()
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    subprocess.run(["git", "init", "-q", str(proj)], check=True, env=env)
    return proj, env


def _files(proj):
    """What --init wrote in PROJ: each path under it but .git, with its bytes, PROJ's path
    in them as PROJ; a clone's history (.asb/git/) by its paths alone (its index holds
    times)."""
    got = {}
    for d, dirs, names in os.walk(proj):
        dirs[:] = sorted(x for x in dirs if x != ".git")
        for n in names:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, proj)
            with open(p, "rb") as fh:
                got[rel] = None if rel.startswith(".asb/git/") else fh.read().replace(os.fsencode(proj), b"PROJ")
    return got


@pytest.mark.parametrize("case", VERB_CASES)
@pytest.mark.parametrize("words, status", [(["github", "--no-env"], 0), (["roles", "--no-env"], 0), (["no-such-model"], 1)])
def test_init_with_a_stream_closed_or_read_only_keeps_its_status_and_writes_what_it_writes(tmp_path, case, words, status):
    proj, env = _project(tmp_path, "p")
    assert run([sys.executable, "-I", MAIN, "init", *handover(words)], case, tmp_path, cwd=proj, env=env)[0] == status
    ref, renv = _project(tmp_path, "ref")
    subprocess.run([sys.executable, "-I", MAIN, "init", *handover(words)], cwd=ref, env=renv, capture_output=True)
    assert _files(proj) == _files(ref)
    assert bool(_files(proj)) == (status == 0)


# a path's bytes, said as read: through the entry point, its streams set by core.streams
# (in process, by the conftest's hook: test_core's msg test)
def test_a_path_byte_not_utf8_is_said_as_the_byte_through_the_entry_point(tmp_path):
    proj, env = _project(tmp_path, "p")
    with open(tmp_path / "err", "wb") as err:
        st = subprocess.run([sys.executable, "-I", os.fsencode(MAIN), b"init", *map(os.fsencode, handover(["x\udcffy"]))],
                            cwd=proj, env=env, stdout=subprocess.DEVNULL, stderr=err).returncode
    assert st == 1
    assert b"agent-sandbox: --init: no model 'x\xffy' (" in (tmp_path / "err").read_bytes()


def test_say_writes_a_path_byte_not_utf8_as_the_byte(capfdbinary):
    from agent_sandbox import core
    core.say("a \udcfe b\n")
    assert capfdbinary.readouterr().err == b"a \xfe b\n"


# the order: what was said, then a child's output (process.run's two flushes, and say's
# and msg's own): in a child, whose stdout to a file is block-buffered, as the engine's is
ORDER = """
import os, sys
sys.path.insert(0, sys.argv[1])
from agent_sandbox import core
from agent_sandbox.core.external import process
core.streams()
how = sys.argv[2]
child = lambda fd: process.run(["sh", "-c", "printf child >&%d" % fd], {"PATH": "/usr/bin:/bin"})
if how == "msg":
    core.msg("said")
    child(2)
elif how == "say":
    core.say("said ")
    os.write(2, b"child")
elif how == "stdout":
    sys.stdout.write("said ")
    child(1)
elif how == "stderr":
    sys.stderr.write("said ")
    child(2)
"""


@pytest.mark.parametrize("how, fd, want", [
    ("msg", 2, b"agent-sandbox: said\nchild"),  # a message, then a child's line on stderr
    ("say", 2, b"said child"),  # say flushes: no newline needed
    ("stdout", 1, b"said child"),  # process.run flushes stdout first
    ("stderr", 2, b"said child"),  # and stderr
])
def test_what_was_said_comes_before_what_a_child_then_writes(tmp_path, how, fd, want):
    with open(tmp_path / "1", "wb") as out, open(tmp_path / "2", "wb") as err:
        subprocess.run([sys.executable, "-I", "-c", ORDER, ROOT, how], stdout=out, stderr=err, check=True)
    assert (tmp_path / str(fd)).read_bytes() == want


def test_a_message_not_ascii_is_said_in_utf8_where_the_callers_locale_is_not(tmp_path):
    # "warning — ...", its dash said as utf-8 on a caller's ascii streams: print writes
    # in the stream's encoding, which core.streams sets (_write encoded utf-8 itself)
    proj, env = _project(tmp_path, "p")
    (proj / ".agent-sandbox").write_text("stray.example\n")
    with open(tmp_path / "err", "wb") as err:
        st = subprocess.run([sys.executable, "-I", "-X", "utf8=0", MAIN, "init", *handover(["github", "--no-env"])],
                            cwd=proj, env=dict(env, LC_ALL="C"), stdout=subprocess.DEVNULL, stderr=err).returncode
    said = (tmp_path / "err").read_bytes()
    assert st == 0, said
    assert "agent-sandbox: warning — .agent-sandbox, line 1: ".encode() in said
