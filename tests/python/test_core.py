"""core: the message, the paths, bash's %q, the engine call, and the safe file I/O on a path
a sandbox can write (#389) -- each link check with a link planted between the check and
the write."""

import errno
import os
import shlex
import stat
import subprocess
import sys
from types import SimpleNamespace

import pytest

from conftest import ROOT

from agent_sandbox import core
from agent_sandbox.core import files

ENGINE = os.path.join(ROOT, "agent-sandbox")


@pytest.fixture
def err(capfdbinary):
    return lambda: capfdbinary.readouterr().err.decode("utf-8", "surrogateescape")


def umask_now():
    """The process's umask, read here (os.umask sets as it reads)."""
    m = os.umask(0)
    os.umask(m)
    return m


def bash(script, *args, env=None):
    return subprocess.run(["bash", "-c", script, "_", *args], stdout=subprocess.PIPE, check=True,
                          env=env or {"PATH": "/usr/bin:/bin"}).stdout.decode("utf-8", "surrogateescape")


def test_msg_is_the_engines_line_on_stderr_the_bytes_as_read(err):
    core.msg("a path \udcff\udcfe here")
    assert err().encode("utf-8", "surrogateescape") == b"agent-sandbox: a path \xff\xfe here\n"


def test_tilde():
    assert core.tilde("/h/u", "/h/u") == "~"
    assert core.tilde("/h/u/x", "/h/u") == "~/x"
    assert core.tilde("/h/ux", "/h/u") == "/h/ux"


@pytest.mark.parametrize("path", ["/tmp/p", "/a b/c.d_e", "/x" * 150, "/ünï/çödé", "/ü" * 120])
@pytest.mark.parametrize("lang", ["", "C.UTF-8"])
def test_path_slug_is_the_engines(path, lang):
    env = {"PATH": "/usr/bin:/bin"}
    if lang:
        env["LC_ALL"] = lang
    want = bash('source "$1"; _as_path_slug "$2"', ENGINE, path, env=env)
    assert core.path_slug(path, env) == want


TEXTS = ["", "a\nb\n", "a\r\nb\r\n", "a\r\nb\n", "a\nb\r\n", "a\r\nb", "a\nb", "\n\r\n\n", "a\r\r\nb\n",
         "a\rb\n", "a\nb\r", "a\r\nb\r", "\r\n", "\n",
         # a CRLF line, then more than a pipe holds of LF lines, and no final newline
         "[allow]\r\n" + "".join("h%d.org\n" % k for k in range(25000)) + "last"]


@pytest.mark.parametrize("text", TEXTS)
def test_one_line_end_is_the_engines_write(tmp_path, text):
    """core.one_line_end, --init's rule for what it saves, is _as_dotfile_write's (#534):
    the bytes the engine saves, to a new file and over an old one, are its."""
    want = core.one_line_end(text).encode()
    for f in (tmp_path / "new", tmp_path / "old"):
        if f.name == "old":
            f.write_bytes(b"old text\n")
        # as the engine runs it: under pipefail
        subprocess.run(["bash", "-c", 'set -euo pipefail; source "$1"; _as_dotfile_write "$2"', "_", ENGINE, str(f)], input=text.encode(),
                       check=True, env={"PATH": "/usr/bin:/bin", "TMPDIR": str(tmp_path)})
        assert f.read_bytes() == want, f.name
    assert core.line_end(text) == ("\r\n" if "\r\n" in text else "\n")


# T88: test_deprecated_shell_quote_is_bashs_printf_q is gone with the helper (bash's
# `printf %q`, 22 words in two locales); --init's one quoter is text.quote, tested in
# test_quote.py (shlex.quote's form, the $'...' form, bash reading each word back), and its
# messages here and in test_init_running.py


def test_state_dir():
    assert core.state_dir({"HOME": "/h"}) == "/h/.local/state/agent-sandbox"
    assert core.state_dir({"HOME": "/h", "XDG_STATE_HOME": "/s"}) == "/s/agent-sandbox"


def test_the_engine_answers_a_query_and_refuses_another(tmp_path, capfd):
    eng = core.Engine(ENGINE, "asb", {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    st, f = eng.ask("prefix", "/" + "x" * 300, "--init: --env x")
    assert st == 1
    assert "--init: --env x: the conda prefix /xxx" in capfd.readouterr().err
    st, f = eng.ask("nonesuch")
    assert st == 2 and f == []
    assert "agent-sandbox: internal: no query 'nonesuch'\n" == capfd.readouterr().err
    st, f = eng.ask("nonesuch", quiet=True)
    assert st == 2 and capfd.readouterr().err == ""
    assert eng.asked == ["prefix", "nonesuch", "nonesuch"]


@pytest.mark.parametrize("text, status", [
    ("[a]\nx = 1\n", 0),
    ("[a]\r\nx = 1\r\n", 0),  # CRLF (#534)
    ("caf\udce9 = \udcff\n", 0),  # bytes that are not UTF-8, given as they were read
    ("x\ry = 1\n", 1),  # a CR not before an LF
    ("x = 1\r", 1),  # ...at the text's end too
    ("x\0y\n", 1),
    *(("x%sy\n" % chr(c), int(c < 32 and c not in (9, 10) or c == 127)) for c in (*range(1, 13), *range(14, 33), 127, 128)),  # each; a CR above
    ("a" * 300000 + "\nx\x1by\n", 1),  # read whole: the ESC is past 64 KiB of a pipe
])
def test_a_control_character_is_refused_by_one_rule_to_the_review_and_to_a_launch(tmp_path, text, status):
    # the package's, for the review and --init; and the engine's own, a launch's until Stage 5a
    says = (".agent-sandbox contains control characters (a terminal could hide lines when showing it); refusing it. "
            "Remove them: 'cat -v' shows each as ^X. A carriage return is allowed only at a line's end, directly before the newline: one ^M there.")
    if status:
        with pytest.raises(core.Refused) as e:
            files.no_controls(".agent-sandbox", text, 2)
        assert (e.value.status, e.value.messages) == (2, (says,))
    else:
        files.no_controls(".agent-sandbox", text, 2)
    f = tmp_path / "f"
    f.write_bytes(text.encode(core.ENC, core.ERRS))
    p = subprocess.run(["bash", "-c", 'source "$1"; _as_dotfile_clean "$2"', "_", ENGINE, str(f)], env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}, capture_output=True)
    assert (p.returncode, p.stderr.decode()) == (status, "agent-sandbox: %s\n" % says if status else "")


def test_the_engine_refuses_every_query_inside_a_sandbox(tmp_path):
    out = subprocess.run(
        ["bash", "-c", 'source "$1"; _as_pid1_bwrap() { return 0; }; AGENT_SANDBOX=1 agent_sandbox __query asb keeper-live',
         "_", ENGINE], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    assert out.returncode == 2
    assert out.stdout == b""
    assert out.stderr == b"agent-sandbox: internal: no query inside a sandbox\n"


# ---- the safe file I/O ----

def test_first_link(tmp_path):
    (tmp_path / "a/b").mkdir(parents=True)
    os.symlink("/", tmp_path / "a/l")
    assert files.first_link(str(tmp_path), "a/b/c") is None
    assert files.first_link(str(tmp_path), "a/l/x/") == "a/l"
    assert files.first_link(str(tmp_path), "a/l") == "a/l"


def test_put_writes_beside_and_renames_and_the_same_text_renames_nothing(tmp_path):
    p = tmp_path / "d/f"
    files.put(str(p), "one\n")
    assert p.read_text() == "one\n"
    assert stat.S_IMODE(p.stat().st_mode) == 0o666 & ~umask_now()
    ino = p.stat().st_ino
    files.put(str(p), "one\n")
    assert p.stat().st_ino == ino  # a running sandbox's mount on it holds
    files.put(str(p), "two\n")
    assert p.stat().st_ino != ino and p.read_text() == "two\n"
    assert os.listdir(tmp_path / "d") == ["f"]  # no temporary left


def test_put_replaces_a_link_planted_at_the_path_never_follows_it(tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("mine\n")
    os.symlink(secret, tmp_path / "f")
    files.put(str(tmp_path / "f"), "new\n")
    assert not os.path.islink(tmp_path / "f")
    assert secret.read_text() == "mine\n"


# T86: these were test_deprecated_write_checked_*, the function renamed with its planned
# form (one O_NOFOLLOW | O_NONBLOCK open decides); a test whose assertion changed says so

def test_write_checked_writes_an_existing_file_in_place(tmp_path, err):
    f = tmp_path / ".agent-sandbox"
    f.write_text("old text, longer\n")
    f.chmod(0o640)
    ino = f.stat().st_ino
    files.write_checked(str(f), "new\n", {})
    assert f.read_text() == "new\n" and f.stat().st_ino == ino and stat.S_IMODE(f.stat().st_mode) == 0o640
    assert err() == ""


def test_write_checked_a_new_file_beside_replaces_a_link_never_follows_it(tmp_path):
    f, secret = tmp_path / ".agent-sandbox", tmp_path / "secret"
    secret.write_text("mine\n")
    os.symlink(secret, f)
    files.write_checked(str(f), "new\n", {})
    assert not os.path.islink(f) and f.read_text() == "new\n" and secret.read_text() == "mine\n"


# T86: test_deprecated_write_checked_refuses_a_file_swapped_after_the_open is gone with
# the lstat comparison and its words ("became a symbolic link or another file while it
# was written"); the one O_NOFOLLOW open holds its protection, the test below
@pytest.mark.parametrize("when", ["before the open", "after the open"])
def test_write_checked_a_link_planted_after_the_checks_is_not_written_through(tmp_path, monkeypatch, err, when):
    f, secret = tmp_path / ".agent-sandbox", tmp_path / "secret"
    f.write_text("old\n")
    secret.write_text("mine\n")

    def plant():
        os.rename(f, tmp_path / "moved")
        os.symlink(secret, f)
    real_open, real_fstat = os.open, os.fstat

    def opened(p, *a, **k):  # planted between the caller's checks and the open
        if p == str(f) and not os.path.islink(f):
            plant()
        return real_open(p, *a, **k)

    def fstat(fd):  # planted once the descriptor is open
        if not os.path.islink(f):
            plant()
        return real_fstat(fd)
    monkeypatch.setattr(files.os, *(("open", opened) if when == "before the open" else ("fstat", fstat)))
    files.write_checked(str(f), "new\n", {"TMPDIR": str(tmp_path)})
    assert secret.read_text() == "mine\n"  # never written through the link
    if when == "before the open":  # ELOOP: a new file renamed over the link
        assert not os.path.islink(f) and f.read_text() == "new\n" and (tmp_path / "moved").read_text() == "old\n"
    else:  # the file the descriptor holds, written in place; the link left as it is
        assert os.path.islink(f) and (tmp_path / "moved").read_text() == "new\n"
    assert sorted(os.listdir(tmp_path)) == [".agent-sandbox", "moved", "secret"]  # no temporary, no copy left
    assert err() == ""


@pytest.mark.skipif(os.getuid() == 0, reason="root writes a read-only file")
def test_write_checked_refuses_a_file_it_may_not_write(tmp_path, err):
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    f.chmod(0o444)
    # T86: the open's EACCES, for the one handler, in place of "could not be written: it
    # is not writable (mode 444)", os.access's words (changed in place)
    with pytest.raises(PermissionError) as e:
        files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    assert e.value.filename == str(f)
    assert err() == ""
    assert f.read_text() == "old\n" and os.listdir(t) == []


@pytest.mark.parametrize("reader", [False, True])
def test_write_checked_a_fifo_at_the_path_neither_blocks_nor_is_written(tmp_path, err, reader):
    f = tmp_path / ".agent-sandbox"
    os.mkfifo(f)
    r = os.open(f, os.O_RDONLY | os.O_NONBLOCK) if reader else None
    try:
        with pytest.raises(OSError) as e:
            files.write_checked(str(f), "new\n", {"TMPDIR": str(tmp_path)})
        if reader:  # opened: refused by what it is, named
            assert isinstance(e.value, files.NotRegular) and e.value.what == "a FIFO" and e.value.filename == str(f)
            assert os.read(r, 100) == b""
        else:  # no reader: the open says so, and does not wait for one
            assert e.value.errno == errno.ENXIO and e.value.filename == str(f)
    finally:
        if r is not None:
            os.close(r)
    assert stat.S_ISFIFO(os.lstat(f).st_mode) and sorted(os.listdir(tmp_path)) == [".agent-sandbox"]
    assert err() == ""


@pytest.mark.parametrize("old", [None, "old\n"])
def test_write_checked_keeps_the_line_ends_it_is_given(tmp_path, old):
    # CRLF as core.one_line_end gives it (#534): the bytes as they are, new or in place
    f = tmp_path / ".agent-sandbox"
    if old is not None:
        f.write_text(old)
    files.write_checked(str(f), "[allow]\r\n\texample.org\r\n", {"TMPDIR": str(tmp_path)})
    assert f.read_bytes() == b"[allow]\r\n\texample.org\r\n"


def test_write_checked_says_a_hard_link_with_the_command_that_finds_it(tmp_path, err):
    f = tmp_path / "a b" / ".agent-sandbox"
    f.parent.mkdir()
    f.write_text("old\n")
    os.link(f, tmp_path / "other")
    files.write_checked(str(f), "new\n", {})
    assert (tmp_path / "other").read_text() == "new\n"
    mnt = subprocess.run(["stat", "-c", "%m", str(f)], stdout=subprocess.PIPE).stdout.decode().strip()
    assert err() == ("agent-sandbox: warning — %s has 1 other name(s) (a hard link): written in place, each shows the new "
                     "text too, and anyone who can write one of them can change this file. asb cannot tell where they "
                     "are; this lists them: find %s -xdev -samefile %s 2>/dev/null\n") % (
                         f, shlex.quote(mnt), "'%s'" % f)  # T88: the space quoted whole (was printf %q's a\\ b)


# T85: test_deprecated_mkdir_p_says_mkdirs_failure is gone with the helper and its mkdir:
# line (GNU mkdir's words); a directory --init cannot make raises its OSError, said by the
# one handler (test_init_handler.py)
@pytest.mark.parametrize("rel", ["file/sub", "file/sub/deeper"])
def test_a_directory_that_cannot_be_made_raises_its_oserror_and_says_nothing(tmp_path, err, rel):
    from agent_sandbox.init.writer import Writer
    (tmp_path / "file").write_text("")
    with pytest.raises(NotADirectoryError) as e:
        Writer(tmp_path, {}).mkdir(rel)
    assert e.value.filename == str(tmp_path / "file/sub")  # the first directory it could not make
    assert err() == ""


def test_main_runs_init_by_its_verb(monkeypatch):
    import agent_sandbox.__main__ as m
    seen = SimpleNamespace(argv=None)
    import agent_sandbox.init as init
    monkeypatch.setattr(init, "main", lambda argv, environ, cwd: setattr(seen, "argv", (argv, environ, cwd)) or 7)
    assert m.main(["init", "--model", "x"]) == 7
    assert seen.argv == (["--model", "x"], os.environ, os.getcwd())  # the process's, given here


# ---- the failures each write says, and the temporary files it leaves (none) ----

nonroot = pytest.mark.skipif(os.getuid() == 0, reason="root ignores the permissions this takes away")


# T85: was test_put_where_no_temporary_file_can_be_made_says_mktemps_error; its mktemp:
# line is gone, and the OSError goes to the one handler
@nonroot
def test_put_where_no_temporary_file_can_be_made_raises_its_oserror(tmp_path, err):
    d = tmp_path / "d"
    d.mkdir()
    d.chmod(0o555)
    try:
        with pytest.raises(PermissionError):
            files.put(str(d / "f"), "x\n")
    finally:
        d.chmod(0o755)
    assert err() == ""


# T85: was test_put_whose_rename_fails_says_mvs_error_and_leaves_no_temporary; its mv:
# line is gone, and the OSError goes to the one handler
def test_put_whose_rename_fails_raises_its_oserror_and_leaves_no_temporary(tmp_path, monkeypatch, err):
    def fail(a, b):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(files.os, "rename", fail)
    with pytest.raises(PermissionError):
        files.put(str(tmp_path / "f"), "x\n")
    assert err() == ""
    assert os.listdir(tmp_path) == []


@nonroot
def test_write_checked_a_new_file_where_no_temporary_can_be_made(tmp_path, err):
    d = tmp_path / "d"
    d.mkdir()
    d.chmod(0o555)
    try:
        # T86: the OSError, for the one handler, in place of mktemp:'s line and "no
        # temporary file beside it" (changed in place)
        with pytest.raises(PermissionError) as e:
            files.write_checked(str(d / ".agent-sandbox"), "x\n", {})
    finally:
        d.chmod(0o755)
    assert e.value.filename.startswith("%s/.agent-sandbox." % d)  # the temporary it could not make
    assert err() == "" and os.listdir(d) == []


def test_write_checked_a_new_file_takes_the_umasks_mode(tmp_path):
    f = tmp_path / ".agent-sandbox"
    files.write_checked(str(f), "x\n", {})
    assert stat.S_IMODE(f.stat().st_mode) == 0o666 & ~umask_now()


@pytest.fixture
def set_umask():
    old = os.umask(0o022)
    os.umask(old)

    def set_(m):
        os.umask(m)
    yield set_
    os.umask(old)


@pytest.mark.parametrize("mask", [0o022, 0o077, 0o002])
def test_a_new_file_each_writer_makes_takes_the_umask_and_an_existing_files_mode_is_kept(tmp_path, set_umask, mask):
    """The kernel applies the umask to the temporary file renamed into place (created
    0o666): the mode a chmod to `0666 & ~umask` gave it. A file written in place keeps
    its own."""
    set_umask(mask)
    files.put(str(tmp_path / "d/put"), "x\n")
    files.write_checked(str(tmp_path / ".agent-sandbox"), "x\n", {})
    for f in (tmp_path / "d/put", tmp_path / ".agent-sandbox"):
        assert stat.S_IMODE(f.stat().st_mode) == 0o666 & ~mask
    old = tmp_path / "old"
    old.write_text("old\n")
    old.chmod(0o640)
    files.write_checked(str(old), "new\n", {"TMPDIR": str(tmp_path / "d")})
    assert stat.S_IMODE(old.stat().st_mode) == 0o640 and old.read_text() == "new\n"


def test_write_checked_a_new_file_whose_rename_fails_leaves_no_temporary(tmp_path, monkeypatch, err):
    def fail(a, b):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(files.os, "rename", fail)
    # T86: the rename's OSError, for the one handler, in place of mv's line and the
    # message after it (changed in place)
    with pytest.raises(PermissionError):
        files.write_checked(str(tmp_path / ".agent-sandbox"), "x\n", {})
    assert err() == ""
    assert os.listdir(tmp_path) == []


def test_write_checked_in_place_leaves_no_temporary(tmp_path):
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    assert os.listdir(t) == []


def test_write_checked_in_place_with_no_temporary_in_tmpdir_writes_nothing(tmp_path, err):
    # no recovery copy can be made in $TMPDIR: the file as it was
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    # T86: mkstemp's OSError, naming the copy it could not make, for the one handler, in
    # place of "no temporary file for its new text" (changed in place)
    with pytest.raises(FileNotFoundError) as e:
        files.write_checked(str(f), "new\n", {"TMPDIR": str(tmp_path / "nowhere")})
    assert e.value.filename.startswith("%s/tmp." % (tmp_path / "nowhere"))
    assert err() == ""
    assert f.read_text() == "old\n" and os.listdir(tmp_path) == [".agent-sandbox"]


def test_write_checked_in_place_that_fails_keeps_the_text_and_says_where(tmp_path, monkeypatch, err, set_umask):
    set_umask(0o022)  # so that a temporary made 0o666 would show it
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    real = os.write

    def fail(fd, data):
        if data == b"new\n" and os.readlink("/proc/self/fd/%d" % fd) == str(f):
            raise OSError(28, "No space left on device")
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", fail)
    with pytest.raises(OSError) as e:  # T86: its OSError, naming F, for the one handler (was Refused)
        files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    assert e.value.errno == errno.ENOSPC and e.value.filename == str(f)
    [kept] = os.listdir(t)
    assert (t / kept).read_text() == "new\n"
    assert stat.S_IMODE((t / kept).stat().st_mode) == 0o600  # the policy's text: private, as mktemp made it
    assert err() == ("agent-sandbox: %s could not be written in full, and may be half-written now. The text it was to have is "
                     "kept in %s: put it in place with  cat %s >%s  (or restore the file), then review it with --trust\n") % (
                         f, t / kept, t / kept, f)


def test_write_checked_in_place_writes_all_of_it_through_short_writes(tmp_path, monkeypatch, err):
    # a write may take fewer bytes than given and say no error (a full disk, the first
    # time): the rest is written, and a write that then fails is said as one
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    f.write_text("old line\n" * 40)
    new = "NEW LINE\n" * 40
    real = os.write
    calls = []

    def short(fd, data):
        if os.readlink("/proc/self/fd/%d" % fd) == str(f):
            calls.append(len(data))
            return real(fd, bytes(data[:7]))
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", short)
    files.write_checked(str(f), new, {"TMPDIR": str(t)})
    assert f.read_text() == new
    assert len(calls) > 1 and err() == "" and os.listdir(t) == []

    def short_then_full(fd, data):
        if os.readlink("/proc/self/fd/%d" % fd) == str(f):
            if len(data) < len(new):
                raise OSError(28, "No space left on device")
            return real(fd, bytes(data[:7]))
        return real(fd, data)
    f.write_text("old line\n" * 40)
    monkeypatch.setattr(files.os, "write", short_then_full)
    with pytest.raises(OSError):  # T86: was Refused
        files.write_checked(str(f), new, {"TMPDIR": str(t)})
    assert "could not be written in full, and may be half-written now" in err()


def test_write_checked_a_write_that_takes_nothing_and_says_no_error_is_a_full_disk(tmp_path, monkeypatch, err):
    # T86, new: os.write returning 0 bytes ends the write as ENOSPC, naming F, never a
    # loop, with the half-written words
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    real = os.write
    monkeypatch.setattr(files.os, "write", lambda fd, data: 0 if os.readlink("/proc/self/fd/%d" % fd) == str(f) else real(fd, data))
    with pytest.raises(OSError) as e:
        files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    assert e.value.errno == errno.ENOSPC and e.value.filename == str(f)
    assert "could not be written in full, and may be half-written now" in err()


@pytest.mark.parametrize("which", ["the new file beside", "the recovery copy"])
def test_write_checked_writes_the_new_file_and_the_copy_whole_through_short_writes(tmp_path, monkeypatch, err, which):
    # T86 (R1): a write that takes fewer bytes than given and says no error, on the new
    # file renamed into place or on the private copy: each is written whole, or a new file
    # cut short replaces F, or the copy a failure names holds part of the text
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    new = "NEW LINE\n" * 40
    short_at = str(tmp_path / ".agent-sandbox.") if which == "the new file beside" else str(t / "tmp.")
    if which == "the recovery copy":
        f.write_text("old\n")
    real = os.write

    def short(fd, data):
        p = os.readlink("/proc/self/fd/%d" % fd)
        if p.startswith(short_at):
            return real(fd, bytes(data[:7]))
        if p == str(f):  # in place: fails, so that the copy is kept and can be read
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", short)
    if which == "the new file beside":
        files.write_checked(str(f), new, {"TMPDIR": str(t)})
        assert f.read_text() == new and err() == ""
    else:
        with pytest.raises(OSError):
            files.write_checked(str(f), new, {"TMPDIR": str(t)})
        [kept] = os.listdir(t)
        assert (t / kept).read_text() == new


def test_write_checked_a_new_file_whose_write_fails_raises_its_oserror_naming_it_and_leaves_nothing(tmp_path, monkeypatch, err):
    # T86 (R1): the new file's own write failing (a full disk): its OSError names the file
    # written (a descriptor's error names none), for the one handler; nothing is left
    real = os.write

    def full(fd, data):
        if os.readlink("/proc/self/fd/%d" % fd).startswith(str(tmp_path / ".agent-sandbox.")):
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", full)
    with pytest.raises(OSError) as e:
        files.write_checked(str(tmp_path / ".agent-sandbox"), "x\n", {})
    assert e.value.errno == errno.ENOSPC and e.value.filename.startswith("%s/.agent-sandbox." % tmp_path)
    assert err() == "" and os.listdir(tmp_path) == []


@pytest.mark.parametrize("which", ["the new file beside", "the recovery copy"])
def test_write_checked_interrupted_before_it_begins_leaves_no_temporary(tmp_path, monkeypatch, which):
    # T86 (R1): Ctrl-C reaches --init as KeyboardInterrupt (core.main); one while the new
    # file or the copy is written removes it, as an OSError does, and F is as it was
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    at = str(tmp_path / ".agent-sandbox.") if which == "the new file beside" else str(t / "tmp.")
    if which == "the recovery copy":
        f.write_text("old\n")
    real = os.write

    def interrupted(fd, data):
        if os.readlink("/proc/self/fd/%d" % fd).startswith(at):
            raise KeyboardInterrupt
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", interrupted)
    with pytest.raises(KeyboardInterrupt):
        files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    assert os.listdir(t) == []
    assert sorted(os.listdir(tmp_path)) == ([".agent-sandbox", "tmp"] if which == "the recovery copy" else ["tmp"])
    if which == "the recovery copy":
        assert f.read_text() == "old\n"


def test_main_an_interrupted_verb_ends_by_the_signal_and_says_nothing():
    # Ctrl-C during --init: no Python traceback, the status a shell gives SIGINT (#504)
    script = (
        "import runpy, sys\n"
        "ns = runpy.run_path(sys.argv[1], run_name='by_path')\n"
        "init = ns['_package']().__name__ + '.init'\n"
        "import importlib\n"
        "def stop(argv, environ, cwd):\n"
        "    raise KeyboardInterrupt\n"
        "importlib.import_module(init).main = stop\n"
        "sys.exit(ns['main'](['init']))\n")
    p = subprocess.run([sys.executable, "-I", "-c", script, os.path.join(ROOT, "agent_sandbox", "__main__.py")],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert p.returncode == -2
    assert p.stderr == b"" and p.stdout == b""


# T86: test_deprecated_write_checked_a_file_it_may_write_but_not_read is removed with the
# /proc reopen, whose read-only open (the engine's `exec {fd}<"$f"`) refused such a file.
# New: the one open is for writing, so the file is written. --init never gets here with
# such a file: its one read (read_regular) refuses it first (test_init_one_read.py: "could not be read")
@nonroot
def test_write_checked_a_file_it_may_write_but_not_read_is_written_in_place(tmp_path, err):
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    f.chmod(0o200)
    ino = f.stat().st_ino
    try:
        files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    finally:
        f.chmod(0o600)
    assert err() == ""
    assert os.listdir(t) == []
    assert f.read_text() == "new\n" and f.stat().st_ino == ino


# ---- read_lines: a file's lines, as a shell loop reads them (T65 commit 5) ----

@pytest.mark.parametrize("data, sep, want", [
    (b"", "\n", []),
    (b"a", "\n", ["a"]),
    (b"a\n", "\n", ["a"]),
    (b"a\nb", "\n", ["a", "b"]),
    (b"a\n\n", "\n", ["a", ""]),
    (b"\n", "\n", [""]),
    (b"a\r\nb\rc\n", "\n", ["a\r", "b\rc"]),
    (b"x\xff\n", "\n", ["x\udcff"]),
    (b"a\0b\0", "\0", ["a", "b"]),
    (b"a\0b", "\0", ["a", "b"]),
    (b"\0", "\0", [""]),
    (b"a\nb\0", "\0", ["a\nb"]),
])
def test_read_lines_is_lines_of_the_files_exact_text(tmp_path, data, sep, want):
    f = tmp_path / "f"
    f.write_bytes(data)
    assert core.read_lines(str(f), sep) == want
    assert core.lines(data.decode("utf-8", "surrogateescape"), sep) == want


def test_read_lines_of_a_missing_file_raises_as_read_text_does(tmp_path):
    with pytest.raises(FileNotFoundError):
        core.read_lines(str(tmp_path / "none"))
