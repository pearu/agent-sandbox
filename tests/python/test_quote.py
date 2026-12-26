"""A word quoted in --init's messages and its --apply lines (text.quote, T88): shlex.quote's
form, or $'...' with its control characters made visible -- the user's ruling on T88's Q1,
which narrows T65's "shlex.quote": shlex.quote leaves a control character as it is, so an
ESC in a path would reach the terminal as an escape sequence."""

import os
import shlex
import shutil
import subprocess

from agent_sandbox.core import ENC, ERRS
from agent_sandbox.core import text as T
from agent_sandbox import init
from init_harness import ROOT, Harness, clock, handover

import pytest

PLAIN = ["", "plain", ".readthedocs.io", "a b", "it's", "$HOME", "~home", "#x", "a#b", "[ab]*?", "back\\slash",
         "ü", "\udcff", "\udca0", "!bang", "`cmd`", "a;b|c&d", "(x)", " "]
CONTROL = ["\x1b[31mred", "a\nb", "tab\there", "\x01", "\x00x", "\x7f", "it's\n", "back\\slash\x1b", "\u0085", "\u009b2J",
           "\udc9b2J", "\udc80", "\x1f\udcff", "\x01a", "\x1bf"]


def _bash_reads(quoted, loc):
    """The bytes a bash command line gives for the word QUOTED, in locale LOC."""
    r = subprocess.run(["bash", "-c", 'eval "w=$1"; printf %s "$w"', "_", quoted.encode(ENC, ERRS)],
                       stdout=subprocess.PIPE, env={"PATH": "/usr/bin:/bin", "LC_ALL": loc}, check=True)
    return r.stdout


@pytest.mark.parametrize("word", PLAIN)
def test_a_word_with_no_control_character_is_shlex_quoted(word):
    assert T.quote(word) == shlex.quote(word)


@pytest.mark.parametrize("word", CONTROL)
def test_a_control_character_is_made_visible(word):
    q = T.quote(word)
    assert q.startswith("$'") and q.endswith("'")
    assert not any(c < " " or "\x7f" <= c <= "\x9f" or "\udc80" <= c <= "\udc9f" for c in q)


@pytest.mark.parametrize("loc", ["C", "C.UTF-8"])
@pytest.mark.parametrize("word", PLAIN + CONTROL)
def test_bash_reads_the_quoted_word_as_the_word(word, loc):
    if "\x00" in word:
        pytest.skip("a NUL is no part of a shell word: bash's $'\\x00' ends it")
    assert _bash_reads(T.quote(word), loc) == word.encode(ENC, ERRS)


def test_the_named_escapes():
    assert T.quote("/h/\x1b[31mx") == "$'/h/\\E[31mx'"
    assert T.quote("a\nb's\\") == "$'a\\nb\\'s\\\\'"
    assert T.quote("\u009b") == "$'\\xc2\\x9b'"
    assert T.quote("\udc9b") == "$'\\x9b'"
    assert T.quote("\a\b\t\v\f\r") == "$'\\a\\b\\t\\v\\f\\r'"


def test_an_apply_line_of_safe_characters_is_said_bare(tmp_path, capfd):
    # T88: the --apply lines quote as shlex.quote does -- a host line is bare (it was
    # '.readthedocs.io'); a header, with its brackets, is quoted; and each line, as said,
    # applies as it reads
    hs = Harness(tmp_path, capfd)
    hs.p(".agent-sandbox").write_text("[allow:gh-*]\n.github.io\n")
    st, out = hs.init("github --no-env")
    hs.stop()
    assert st == 0, out
    assert "    agent-sandbox --apply '[allow:gh-*]' .readthedocs.io .readthedocs.org docs.python.org .python.org\n" in out


def test_an_apply_lines_command_name_is_quoted(tmp_path, capfd):
    # T88: the --apply line's command name as text.quote quotes it, as the running role's
    # refusal says it: a path with a space whole
    hs = Harness(tmp_path, capfd)
    hs.p(".agent-sandbox").write_text("[allow:gh-*]\n.github.io\n")
    argv = handover(shlex.split("github --no-env"))
    argv[argv.index("--invoked") + 1] = "/opt/my asb/asb"
    hs.capfd.readouterr()
    st = init.main(argv, environ=hs.environ, cwd=str(hs.proj), clock=clock)
    out, err = hs.capfd.readouterr()
    hs.stop()
    assert st == 0, out + err
    assert "\n    '/opt/my asb/asb' --apply '[allow:gh-*]' .readthedocs.io " in out + err


def _supervisor_bound_in(hs, tmp_path, other, invoked=None):
    """--init of a copy of the roles model again, its supervisor.md changed, while another
    project's (OTHER's) default role has the project's .asb/roles/supervisor.md bound
    read-only (test_init_running.py's #389 case): (status, what it said)."""
    m = tmp_path / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    assert hs.init("%s --no-env" % m)[0] == 0
    with open(m / "roles/supervisor.md", "a") as fh:
        fh.write("NEW LINE\n")
    os.makedirs(other.encode(ENC, ERRS))
    hs.running("default", proj=other, binds=[("rw", "ro", "y", str(hs.p(".asb/roles/supervisor.md")))])
    argv = handover(shlex.split("%s --no-env" % m))
    if invoked is not None:
        argv[argv.index("--invoked") + 1] = invoked
    hs.capfd.readouterr()
    st = init.main(argv, environ=hs.environ, cwd=str(hs.proj), clock=clock)
    out, err = hs.capfd.readouterr()
    hs.stop()
    return st, out + err


@pytest.mark.parametrize("name, said", [("a b", "'{o}'"), ("e\x1b[31mx", "$'{h}/e\\E[31mx'")])
def test_another_projects_path_is_quoted_in_the_running_roles_refusal(tmp_path, capfd, name, said):
    # T88: checks.running's project and its cd as text.quote quotes them (was printf %q:
    # a\ b; $'...\E...' the same); run.invoked quoted too
    hs = Harness(tmp_path, capfd)
    other = "%s/%s" % (hs.h, name)
    st, out = _supervisor_bound_in(hs, tmp_path, other, invoked="/opt/my asb/asb")
    assert st == 2, out
    q = said.format(o=other, h=hs.h)
    assert ("  role 'default' of the project %s: .asb/roles/supervisor.md would become writable for it -- first: "
            "cd %s && '/opt/my asb/asb' --role default --shutdown claude\n" % (q, q)) in out
    assert "\x1b" not in out
    r = subprocess.run(["bash", "-c", "cd %s && pwd" % q], stdout=subprocess.PIPE, check=True)
    assert r.stdout == (other + "\n").encode()


def test_the_half_written_files_command_quotes_its_paths(tmp_path, monkeypatch, capfdbinary):
    # T88: write_checked's "could not be written in full" names its command's two paths as
    # text.quote does: one with a space whole, one with an ESC as $'...\E...' (was printf
    # %q: a\ b, and $'...\E...')
    from agent_sandbox.core import files
    t = tmp_path / "t\x1bmp"
    t.mkdir()
    (tmp_path / "a b").mkdir()
    f = tmp_path / "a b" / ".agent-sandbox"
    f.write_text("old\n")
    real = os.write

    def fail(fd, data):
        if data == b"new\n" and os.readlink("/proc/self/fd/%d" % fd) == str(f):
            raise OSError(28, "No space left on device")
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", fail)
    with pytest.raises(OSError):
        files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    [kept] = os.listdir(t)
    copy = "%s/t\x1bmp/%s" % (tmp_path, kept)
    err = capfdbinary.readouterr().err.decode("utf-8", "surrogateescape")
    # the copy said bare first ("kept in"), raw: no quoted word, so no part of Q1's ruling
    # (T88's Handoff names it)
    assert err == ("agent-sandbox: %s could not be written in full, and may be half-written now. The text it was to have is "
                   "kept in %s: put it in place with  cat $'%s/t\\Emp/%s' >'%s'  (or restore the file), then review it with "
                   "--trust\n") % (f, copy, tmp_path, kept, f)


def test_the_hard_links_command_quotes_the_mount_point(tmp_path, monkeypatch, capfdbinary):
    # T88: the hard link's `find M -xdev -samefile F` quotes M as text.quote does (a mount
    # point with a space or an ESC in it: one the test cannot mount, so _mount_point says it)
    from agent_sandbox.core import files
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    os.link(f, tmp_path / "other")
    monkeypatch.setattr(files, "_mount_point", lambda _: "/mnt/a b\x1b")
    files.write_checked(str(f), "new\n", {})
    err = capfdbinary.readouterr().err.decode("utf-8", "surrogateescape")
    assert err.endswith("; this lists them: find $'/mnt/a b\\E' -xdev -samefile %s 2>/dev/null\n" % shlex.quote(str(f)))
