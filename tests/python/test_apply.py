"""--apply's edit of .agent-sandbox (agent_sandbox/dotfile/apply.py, #504, Stage 4a): the
place, the bytes, what is said, the status. The review and what follows it: test_apply_review.py."""

import errno
import os
import re
import stat

import pytest

from agent_sandbox.core import files
from agent_sandbox.dotfile import apply

ADDED, FAILED, REFUSED, NOTHING = 0, 1, 2, "nothing to add"


@pytest.fixture
def ask(tmp_path, capfd):
    """ask(BYTES, HEADER, LINE...) -> (status, the file's bytes, what was said); None for no file."""
    (tmp_path / "p").mkdir()
    for name in ("claude", "sshd", "unfinished"):
        (tmp_path / "profiles" / name).mkdir(parents=True)
        if name != "unfinished":
            (tmp_path / "profiles" / name / "profile.sh").write_text("")
    df = tmp_path / "p" / ".agent-sandbox"

    def run(raw, *words):
        if raw is not None:
            df.write_bytes(raw)
        st = apply.main(["add", str(tmp_path / "profiles"), str(tmp_path / "p"), *words], {"TMPDIR": str(tmp_path)}, None)
        out, err = capfd.readouterr()
        assert out == ""
        said = err.replace(str(df), "FILE").replace("agent-sandbox: ", "")
        st = NOTHING if NOTHING in said else st
        return st, df.read_bytes() if os.access(df, os.R_OK) and df.is_file() else None, said.splitlines()

    run.file = df
    return run


@pytest.mark.parametrize("before, words, after", [
    (None, ("[allow]", "a.org"), b"[allow]\na.org\n"),
    (b"", ("[allow]", "a.org"), b"[allow]\na.org\n"),
    # at the end of the section, after its last line: what follows is the next header's
    (b"# p\n[allow]\na.org   # pip\n\n# denied\n[deny]\nx\n", ("[allow]", "b.org", "c.org # why"),
     b"# p\n[allow]\na.org   # pip\nb.org\nc.org # why\n\n# denied\n[deny]\nx\n"),
    (b"[allow]\n\n# later\n[deny]\nx\n", ("[allow]", "b.org"), b"[allow]\nb.org\n\n# later\n[deny]\nx\n"),
    # the blanks and the odd bytes of the others stay; the header is read as a launch reads it
    (b"  [ allow : x-* ] # r\n\t a.org \n\xff\x00\n[deny]\n  x\t\n", ("[allow:x-*]", " b.org"),
     b"  [ allow : x-* ] # r\n\t a.org \n\xff\x00\n b.org\n[deny]\n  x\t\n"),
    # the section's last occurrence
    (b"[allow]\na\n[deny]\nx\n[allow]\nb\n[net]\n", ("[allow]", "c"), b"[allow]\na\n[deny]\nx\n[allow]\nb\nc\n[net]\n"),
    # a mark of --init's alone in the section counts as its last line
    (b"[allow]\n@owner = m\n[net]\ngit = fetch\n", ("[allow]", "a.org"), b"[allow]\n@owner = m\na.org\n[net]\ngit = fetch\n"),
    # none: at the end, an empty line before it, where there is none yet
    (b"[allow]\na.org\n", ("[deny]", "x"), b"[allow]\na.org\n\n[deny]\nx\n"),
    (b"[allow]\na.org\n\n", ("[deny]", "x"), b"[allow]\na.org\n\n[deny]\nx\n"),
    # a last line with no newline gets one
    (b"[allow]\na.org", ("[allow]", "b.org"), b"[allow]\na.org\nb.org\n"),
    (b"[allow]\na.org\n[deny]\nx", ("[allow]", "b.org"), b"[allow]\na.org\nb.org\n[deny]\nx\n"),
    (b"[allow]\na.org", ("[deny]", "x"), b"[allow]\na.org\n[deny]\nx\n"),
    # one kind of line end: CRLF throughout where the file has one
    (b"[allow]\r\na.org\r\n", ("[deny]", "x"), b"[allow]\r\na.org\r\n\r\n[deny]\r\nx\r\n"),
    (b"[allow]\r\na.org\n[deny]\nx\n", ("[allow]", "b.org"), b"[allow]\r\na.org\r\nb.org\r\n[deny]\r\nx\r\n"),
])
def test_the_lines_go_in_their_place_and_every_other_byte_is_kept(ask, before, words, after):
    st, now, said = ask(before, *words)
    assert (st, now) == (ADDED, after)
    created = ["created FILE"] if before is None else []
    added = ["added to %s: %s" % (words[0], x.split("#")[0].strip()) for x in words[1:]]
    assert [x for x in said if not x.startswith("warning")] == created + added


def test_a_line_the_section_has_is_not_added_twice(ask):
    raw = b"[allow]\r\na.org # why\r\n[deny]\r\nx\r\n[allow]\r\nb.org\r\n"
    st, now, said = ask(raw, "[allow]", "  a.org  # again", "b.org")
    assert (st, now) == (NOTHING, raw)
    assert said == ["already in [allow]: a.org", "already in [allow]: b.org", "nothing to add: [allow] has every line already."]
    st, now, said = ask(b"[deny]\na.org\n", "[allow]", "a.org", "a.org")  # another section's is no line of it; a word twice
    assert (st, now) == (ADDED, b"[deny]\na.org\n\n[allow]\na.org\n")
    assert said == ["already in [allow]: a.org", "added to [allow]: a.org"]


ROLE = "warning — %s is this file's first role section"


@pytest.mark.parametrize("before, head, warned", [
    (b"[allow]\na\n", "[allow:r]", True), (b"[seccomp:r]\n[remote:q]\n[allow:]\n", "[agent:r]", True),
    (b"[ net : z ]\n", "[allow:r]", False), (b"", "[remote:q]", False), (b"", "[allow]", False)])
def test_the_first_role_section_is_warned_of(ask, before, head, warned):
    st, _, said = ask(before, head, "a = b")
    assert st == ADDED
    assert [x.startswith(ROLE % head) for x in said] == [True, False][not warned:]


SECTIONS = ("[sandbox] [connect] [allow] [deny] [env] [conda] [net] [gpu] [ssh] [permissions] [briefing] [serve] [agent] "
            "[share-memory] [seccomp] [overlay] [remote] [claude] [sshd]")


@pytest.mark.parametrize("words, why", [
    *((( h, "x"), "'%s' is not a section header -- [NAME] or [NAME:ROLE-GLOB]" % h) for h in (
        "allow", "[allow", "[]", "[Allow]", "[allow:]", "[ allow ]", "[allow:a b]", "[allow:a[b]", "[allow] # c")),
    # a profile's file alone has the last two
    *((("[%s]" % h, "x"), "[%s] is not a section of .agent-sandbox (sections: %s)" % (h.split(":")[0], SECTIONS)) for h in (
        "bogus", "unfinished", "proxy-ca", "channel:x", "preset:shared")),
    *((("[%s:r]" % h, "x"), "[%s] does not take a role suffix (sandbox, connect, allow, deny, env, conda, net, gpu, ssh, permissions, briefing, serve and agent do)" % h)
      for h in ("seccomp", "share-memory", "claude")),
    *(((h, "x"), "[remote] takes the remote's name") for h in ("[remote]", "[remote:a/b]", "[remote:é]", "[remote:x*]")),
    (("[deny:!(x)]", "x"), "[deny:!(x)]: the role glob '!(x)' uses an extended pattern (@( ), !( ), +( ), ?( ) or *( )), which asb does not support"),
    (("[allow]", "b.org", "  # c"), "an empty line; give each line as it would appear in the file"),
    (("[allow]", "b.org", " @ owner = m"), "'@ owner = m' is a directive, which speaks about a section"),
    *((("[allow]", "b.org", x), "'%s' is no line of the file; it stands before the section: asb --apply %s '[SECTION]' LINE..." % (x.strip(), x.strip())) for x in ("--yes", "--all", " --yes ")),
])
def test_what_is_refused_and_nothing_is_written(ask, words, why):
    raw = b"[allow]\na.org"
    st, now, said = ask(raw, *words)
    assert (st, now, len(said)) == (REFUSED, raw, 1)
    assert said[0].startswith("--apply: " + why)


def test_an_entry_may_begin_with_an_at_sign(ask):
    assert ask(None, "[connect]", "@data/ = own")[1] == b"[connect]\n@data/ = own\n"


def test_what_is_no_file_it_can_read_is_refused_and_left(ask, tmp_path):
    outside = tmp_path / "outside"
    outside.write_bytes(b"[allow]\n")
    said = {}
    for kind, make in {"link": lambda f: f.symlink_to(outside), "dangling": lambda f: f.symlink_to(tmp_path / "none"),
                       "fifo": os.mkfifo, "directory": os.mkdir, "unreadable": lambda f: f.touch(0o200)}.items():
        if kind == "unreadable" and os.geteuid() == 0:
            continue
        make(ask.file)
        was = os.lstat(ask.file)
        st, _, said[kind] = ask(None, "[allow]", "a.org")
        assert (st, os.lstat(ask.file)[:3], len(said[kind])) == (REFUSED, was[:3], 1)
        os.rmdir(ask.file) if kind == "directory" else os.unlink(ask.file)
    assert said["link"] == said["dangling"] == ["--apply: .agent-sandbox is a symbolic link, and asb does not write through one: replace it with a regular file and run --apply again"]
    assert said["fifo"][0].startswith("--apply: .agent-sandbox is not a regular file (it is a FIFO)")
    assert said["directory"][0].startswith("--apply: .agent-sandbox is not a regular file (it is a directory)")
    assert said.get("unreadable", [""])[0] in ("", "--apply: .agent-sandbox could not be read: Permission denied; nothing was written")
    assert outside.read_bytes() == b"[allow]\n" and not (tmp_path / "none").exists()


def test_it_is_written_in_place_and_a_hard_link_is_said(ask, tmp_path):
    ask.file.write_bytes(b"[allow]\na.org\n")
    ask.file.chmod(0o640)
    (ask.file.parent / ".agent-sandbox.apply.tmp").symlink_to(tmp_path / "outside")  # a name asb once used
    was = os.stat(ask.file)
    assert ask(None, "[allow]", "b.org")[2] == ["added to [allow]: b.org"]
    os.link(ask.file, tmp_path / "other")
    said = ask(None, "[allow]", "c.org")[2]
    now = os.stat(ask.file)
    assert (now.st_ino, stat.S_IMODE(now.st_mode)) == (was.st_ino, 0o640)
    assert said[0].startswith("warning — FILE has 1 other name(s) (a hard link)") and said[1:] == ["added to [allow]: c.org"]
    assert (tmp_path / "other").read_bytes() == b"[allow]\na.org\nb.org\nc.org\n"
    assert sorted(os.listdir(ask.file.parent)) == [".agent-sandbox", ".agent-sandbox.apply.tmp"]
    assert not (tmp_path / "outside").exists()


def test_a_write_that_fails_is_said_once_and_adds_nothing(ask, monkeypatch):
    def full(*a):
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    # the private copy, in $TMPDIR, comes first: its failure names it, not .agent-sandbox alone
    monkeypatch.setattr(files.os, "write", full)
    st, now, said = ask(b"[allow]\n", "[allow]", "a.org")
    assert (st, now, len(said)) == (FAILED, b"[allow]\n", 1)
    assert re.fullmatch(r"FILE could not be written: %s/tmp\.\w+: No space left on device; nothing was written" % re.escape(str(ask.file.parent.parent)), said[0])
    ask.file.unlink()  # a new file's, beside it, is the file's own
    assert ask(None, "[allow]", "a.org") == (FAILED, None, ["FILE could not be written: No space left on device; nothing was written"])
    # once begun, what the file may be is write_checked's to say: never "nothing was written"
    monkeypatch.undo()
    monkeypatch.setattr(files.os, "ftruncate", full)
    st, _, said = ask(b"[allow]\n", "[allow]", "a.org")
    assert st == FAILED and len(said) == 1
    assert said[0].startswith("FILE could not be written in full, and may be half-written now")
