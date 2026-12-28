"""The one handler (init.main, T85): an OSError no step made a refusal is one line and
status 1, saying what the run left -- nothing, or what it wrote, kept (Writer.changed);
any other exception stays a traceback."""

import os
import subprocess
import sys

import pytest

from agent_sandbox import init
from agent_sandbox.init import checks, writes
from agent_sandbox.init.writer import Writer
from conftest import ROOT
from init_harness import Harness, clock, handover

NOTHING = "nothing was written -- put that right and run --init again\n"
PARTWAY = "--init stopped partway, and what it wrote is kept -- put that right and run --init again, which finishes the job\n"


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def raising(exc):
    def f(*args, **kw):
        raise exc
    return f


def test_an_oserror_before_any_write_says_nothing_was_written(hs, monkeypatch):
    assert hs.init("roles --no-env")[0] == 0
    before = hs.snap()
    monkeypatch.setattr(checks, "running", raising(PermissionError(13, "Permission denied", "/x/y")))
    st, out = hs.init("roles implementer=2")
    assert st == 1
    assert out.endswith("agent-sandbox: --init: /x/y: Permission denied; " + NOTHING)
    assert "Traceback" not in out
    assert hs.snap() == before


def test_an_oserror_after_a_file_was_written_says_stopped_partway_and_keeps_it(hs, monkeypatch):
    assert hs.init("roles --no-env")[0] == 0
    os.remove(hs.p(".asb/roles/supervisor.md"))
    monkeypatch.setattr(writes, "_index", raising(OSError(28, "No space left on device", "/p/f")))
    st, out = hs.init("roles")
    assert st == 1
    assert out.endswith("agent-sandbox: --init: /p/f: No space left on device; " + PARTWAY)
    assert hs.p(".asb/roles/supervisor.md").is_file()  # written before, kept


def test_a_rerun_that_wrote_nothing_before_the_oserror_says_nothing_was_written(hs, monkeypatch):
    # the same place as above, every file already the model's: put renames nothing, and
    # nothing is counted as written
    assert hs.init("roles --no-env")[0] == 0
    monkeypatch.setattr(writes, "_index", raising(OSError(28, "No space left on device", "/p/f")))
    st, out = hs.init("roles")
    assert st == 1
    assert out.endswith("agent-sandbox: --init: /p/f: No space left on device; " + NOTHING)


@pytest.mark.parametrize("exc, said", [
    (OSError(18, "Invalid cross-device link", "/a", None, "/b"), "/a -> /b: Invalid cross-device link"),  # a rename's two
    (OSError(28, "No space left on device"), "No space left on device"),  # no file
    (OSError("no errno"), "no errno"),  # no strerror: the exception's text
    (OSError(9, "Bad file descriptor", 7), "7: Bad file descriptor"),  # a descriptor
])
def test_the_handlers_line_names_what_the_error_names(hs, monkeypatch, exc, said):
    assert hs.init("roles --no-env")[0] == 0
    monkeypatch.setattr(checks, "running", raising(exc))
    st, out = hs.init("roles")
    assert st == 1
    assert out.endswith("agent-sandbox: --init: %s; %s" % (said, NOTHING))


def test_a_files_name_not_utf8_is_shown_by_its_bytes(tmp_path, monkeypatch, capfdbinary):
    h = Harness(tmp_path, capfdbinary)  # its init's output is bytes here
    try:
        assert h.init("roles --no-env")[0] == 0
        monkeypatch.setattr(checks, "running", raising(PermissionError(13, "Permission denied", b"/x/\xff")))
        capfdbinary.readouterr()
        assert init.main(handover(["roles"]), environ=h.environ, cwd=str(h.proj), review=None, clock=clock) == 1
        assert capfdbinary.readouterr().err.endswith(b"agent-sandbox: --init: /x/M-^?: Permission denied; " + NOTHING.encode())
    finally:
        h.stop()


def test_any_other_exception_stays_a_traceback(hs, monkeypatch):
    assert hs.init("roles --no-env")[0] == 0
    monkeypatch.setattr(checks, "running", raising(ValueError("a bug")))
    with pytest.raises(ValueError):
        hs.init("roles")


def test_the_handlers_line_on_a_closed_pipe_is_dropped_and_the_status_is_still_1(tmp_path):
    # stderr a pipe whose reader has gone: the line cannot be said (EPIPE), and Python's
    # flush at exit must not fail on it again (status 120)
    code = (
        "import sys; sys.path[:0] = [%r, %r]\n"
        "from agent_sandbox import core, init\n"
        "from agent_sandbox.init import checks\n"
        "from init_harness import Harness, clock, handover\n"
        "import pathlib\n"
        "core.streams()\n"
        "h = Harness(pathlib.Path(%r), None)\n"
        "def boom(*a, **k): raise PermissionError(13, 'Permission denied', '/x')\n"
        "checks.running = boom\n"
        "sys.exit(init.main(handover(['roles', '--no-env']), environ=h.environ, cwd=str(h.proj), review=None, clock=clock))\n"
    ) % (ROOT, os.path.join(ROOT, "tests", "python"), str(tmp_path))
    r, w = os.pipe()
    os.close(r)
    p = subprocess.run([sys.executable, "-I", "-c", code], stdout=subprocess.DEVNULL, stderr=w)
    os.close(w)
    assert p.returncode == 1


# the one write of .agent-sandbox (T86): its failures are the handler's, worded by
# whether the write had begun

@pytest.mark.parametrize("how", ["not writable", "no recovery copy"])
def test_the_one_write_that_fails_before_its_first_byte_says_nothing_was_written(hs, how):
    assert hs.init("roles --no-env")[0] == 0
    df = hs.p(".agent-sandbox")
    before = hs.snap()
    if how == "not writable":
        if os.getuid() == 0:
            pytest.skip("root writes a file of mode 444")
        df.chmod(0o444)
        st, out = hs.init("roles implementer=2")
        df.chmod(0o644)
        assert out.endswith("agent-sandbox: --init: %s: Permission denied; %s" % (df, NOTHING))
    else:
        st, out = hs.init("roles implementer=2", {"TMPDIR": str(hs.p("nowhere"))})
        assert "\nagent-sandbox: --init: %s/tmp." % hs.p("nowhere") in out  # the copy it could not make
        assert out.endswith(": No such file or directory; " + NOTHING)
    assert st == 1
    assert hs.snap() == before


def test_the_one_write_that_fails_once_begun_says_where_its_text_is_and_stopped_partway(hs, monkeypatch):
    from agent_sandbox.core import files
    assert hs.init("roles --no-env")[0] == 0
    df = hs.p(".agent-sandbox")
    t = hs.p("tmp")
    t.mkdir()
    real = os.write

    def full(fd, data):
        if os.readlink("/proc/self/fd/%d" % fd) == str(df):
            raise OSError(28, "No space left on device")
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", full)
    st, out = hs.init("roles implementer=2", {"TMPDIR": str(t)})
    assert st == 1
    [kept] = os.listdir(t)
    assert "[connect:implementer-2]" in (t / kept).read_text()
    assert out.endswith(
        "agent-sandbox: %s could not be written in full, and may be half-written now. The text it was to have is kept in %s: put it "
        "in place with  cat %s >%s  (or restore the file), then review it with --trust\n"
        "agent-sandbox: --init: %s: No space left on device; %s" % (df, t / kept, t / kept, df, df, PARTWAY))


# what counts as a change that stays (Writer.changed)

def test_the_writer_counts_a_change_where_one_stays(tmp_path):
    w = Writer(tmp_path, {})
    w.mkdir("a")
    assert w.changed  # a new directory
    w = Writer(tmp_path, {})
    w.mkdir("a")
    w.put("a/f", "x\n")
    assert w.changed  # a file renamed into place
    w = Writer(tmp_path, {})
    w.put("a/f", "x\n")
    w.rm("a/none")
    w.mkdir("a")
    assert not w.changed  # the same text, nothing to remove, a directory there: nothing
    w.rm("a/f")
    assert w.changed  # removed
    (tmp_path / "s").write_text("")
    w = Writer(tmp_path, {})
    w.chmod("s", 0o755)
    assert w.changed


def test_the_writer_counts_a_change_where_a_failure_may_have_begun_one(tmp_path, monkeypatch):
    # T86: its first case is gone -- the one write's helper failing, which asserted a
    # change ("an in-place write that fails may have written part") for a helper that
    # never began; the one write is counted once it has begun, the test below
    w = Writer(tmp_path, {})
    monkeypatch.setattr(os, "makedirs", raising(OSError(28, "No space left on device")))
    with pytest.raises(OSError):
        w.mkdir("b/c")
    assert w.changed  # a parent may have been made


def test_the_writer_counts_the_one_write_once_it_has_begun_and_not_before(tmp_path, monkeypatch):
    # T86 (the user's condition, inbox 512): .agent-sandbox is a change from its first
    # byte in place, or once a new file is renamed into place; a failure before that point
    # has written nothing, and says so
    from agent_sandbox.core import files
    df = tmp_path / ".agent-sandbox"
    df.write_text("old\n")
    w = Writer(tmp_path, {"TMPDIR": str(tmp_path / "nowhere")})
    with pytest.raises(FileNotFoundError):  # no recovery copy of the new text: before the first byte
        w.dotfile("x\n")
    assert not w.changed and df.read_text() == "old\n"
    real = os.write

    def full(fd, data):  # the first byte to the file fails
        if os.readlink("/proc/self/fd/%d" % fd) == str(df):
            raise OSError(28, "No space left on device")
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", full)
    w = Writer(tmp_path, {"TMPDIR": str(tmp_path)})
    with pytest.raises(OSError):
        w.dotfile("x\n")
    assert w.changed  # it may be half-written
    monkeypatch.undo()
    df.unlink()
    monkeypatch.setattr(files.os, "rename", raising(PermissionError(13, "Permission denied")))
    w = Writer(tmp_path, {})
    with pytest.raises(PermissionError):  # a new file whose rename fails: none there
        w.dotfile("x\n")
    assert not w.changed and not df.exists()
    monkeypatch.undo()
    w = Writer(tmp_path, {})
    w.dotfile("x\n")
    assert w.changed  # a new file, renamed into place
    w = Writer(tmp_path, {})
    w.dotfile("y\n")
    assert w.changed and df.read_text() == "y\n"  # written in place


# each place a change is counted, pinned where nothing else counts it first

def test_the_writer_counts_a_put_whose_directory_it_made_when_the_rename_then_fails(tmp_path, monkeypatch):
    from agent_sandbox.core import Refused, files
    w = Writer(tmp_path, {})
    monkeypatch.setattr(files.os, "rename", raising(PermissionError(13, "Permission denied")))
    with pytest.raises((Refused, OSError)):  # Refused while put says mv's line; its OSError after
        w.put("new/f", "x\n")
    assert (tmp_path / "new").is_dir() and w.changed  # the directory stays


def test_a_stale_clones_moves_are_a_change_that_stays(hs, monkeypatch):
    # a re-added instance whose old clone is its history alone: the history moved (no
    # tree .git to write), then the one write fails: stopped partway, the history kept moved
    assert hs.init("roles implementer=2 --no-env")[0] == 0
    assert hs.init("roles implementer=1")[0] == 0
    import shutil
    shutil.rmtree(hs.p(".asb/impl/2"))
    monkeypatch.setattr(Writer, "dotfile", raising(OSError(28, "No space left on device")))
    st, out = hs.init("roles implementer=2")
    assert st == 1
    assert out.endswith("agent-sandbox: --init: No space left on device; " + PARTWAY)
    assert not hs.p(".asb/git/2").exists()  # moved to .asb/backup/


def test_a_git_clone_that_fails_is_a_change_that_stays(hs, monkeypatch):
    # nothing else written on this re-run: the clone, made anew, fails -- it may leave part
    assert hs.init("roles implementer=2 --no-env")[0] == 0
    import shutil
    shutil.rmtree(hs.p(".asb/impl/2"))
    shutil.rmtree(hs.p(".asb/git/2"))
    monkeypatch.setattr(writes.git, "clone_shared", raising(OSError(28, "No space left on device", "/c")))
    st, out = hs.init("roles implementer=2")
    assert st == 1
    assert out.endswith("agent-sandbox: --init: /c: No space left on device; " + PARTWAY)


def test_a_conda_clone_that_fails_is_a_change_that_stays(hs, tmp_path, monkeypatch):
    from test_init_noenv import _conda
    env = _conda(hs, tmp_path / "conda")
    assert hs.init("roles --env dev", env)[0] == 0
    import shutil
    shutil.rmtree(hs.p(".asb/impl/1/.env"))
    monkeypatch.setattr(writes.external, "clone", raising(OSError(28, "No space left on device", "/e")))
    st, out = hs.init("roles --env dev", env)
    assert st == 1
    assert out.endswith("agent-sandbox: --init: /e: No space left on device; " + PARTWAY)
