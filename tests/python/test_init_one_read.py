"""--init reads .agent-sandbox once, and validates it there (T75, T66's A.2a; #523 part 3):
Run._read opens it O_NOFOLLOW | O_NONBLOCK, shows it a regular file on the descriptor,
reads it whole; a link, a file that is no regular file and one that cannot be read are
refused with what they are, nothing planned or written; a control character a launch and
the review refuse is refused by the engine's rule (the `clean` query), asked of the text
read; the problems of a file edited by hand are warned of, by line, and the run goes on.
Each refusal here is of a file planted in a fresh project, so "nothing written" is: no
.asb/, and the file as it was."""

import os
import signal

import pytest

from agent_sandbox import core, init
from agent_sandbox.core import files
from init_harness import Harness

nonroot = pytest.mark.skipif(os.getuid() == 0, reason="root reads a file whatever its mode")


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _refused_untouched(hs, words="roles"):
    """--init WORDS: (status, what it said); asserts nothing was written: no .asb/, and
    .agent-sandbox as it was (a link left a link, a directory a directory)."""
    df = hs.p(".agent-sandbox")
    before = os.readlink(df) if os.path.islink(df) else None if os.path.isdir(df) else df.read_bytes()
    st, out = hs.init(words)
    assert not hs.p(".asb").exists()
    if os.path.islink(df):
        assert os.readlink(df) == before
    elif before is not None:
        assert df.read_bytes() == before
    return st, out


@nonroot
def test_a_file_that_cannot_be_read_is_refused_with_the_reason_never_called_a_link(hs):
    # #523 part 3's reproducer: a file mode 000
    df = hs.p(".agent-sandbox")
    df.write_text("[allow]\nexample.org\n")
    df.chmod(0)
    try:
        st, out = hs.init("roles")
        assert st == 2
        assert out == "agent-sandbox: --init: .agent-sandbox could not be read: Permission denied; nothing was written\n"
        assert "symbolic link" not in out
        assert not hs.p(".asb").exists()
    finally:
        df.chmod(0o644)
    assert df.read_text() == "[allow]\nexample.org\n"


def test_a_directory_is_refused_as_not_a_regular_file(hs):
    hs.p(".agent-sandbox").mkdir()
    st, out = _refused_untouched(hs)
    assert st == 2
    assert out == "agent-sandbox: --init: .agent-sandbox is not a regular file (it is a directory): replace it with one, or remove it, and run --init again; nothing was written\n"


def test_a_fifo_is_refused_as_not_a_regular_file_and_the_open_does_not_hang(hs):
    os.mkfifo(hs.p(".agent-sandbox"))

    def hung(*_):
        raise AssertionError("--init hung on a FIFO at .agent-sandbox")

    old = signal.signal(signal.SIGALRM, hung)
    signal.alarm(20)
    try:
        st, out = hs.init("roles")
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
    assert st == 2
    assert "--init: .agent-sandbox is not a regular file (it is a FIFO)" in out
    assert not hs.p(".asb").exists()


@pytest.mark.parametrize("dangling", [False, True])
def test_a_link_is_refused_as_before(hs, dangling):
    target = hs.h / "elsewhere"
    if not dangling:
        target.write_text("[allow]\nexample.org\n")
    os.symlink(target, hs.p(".agent-sandbox"))
    st, out = _refused_untouched(hs)
    assert st == 2
    assert out == "agent-sandbox: --init: .agent-sandbox is a symbolic link, and asb does not write through one: replace it with a regular file and run --init again\n"
    assert dangling or target.read_text() == "[allow]\nexample.org\n"


def test_the_one_read_refuses_what_is_no_regular_file_by_the_descriptor(tmp_path):
    (tmp_path / "d").mkdir()
    with pytest.raises(files.NotRegular) as e:
        files.read_regular(tmp_path / "d")
    assert e.value.what == "a directory"
    with pytest.raises(FileNotFoundError):
        files.read_regular(tmp_path / "none")
    os.symlink(tmp_path / "f", tmp_path / "l")
    (tmp_path / "f").write_bytes(b"a\r\n\xff\n")
    with pytest.raises(OSError) as e2:
        files.read_regular(tmp_path / "l")
    assert e2.value.errno == 40  # ELOOP: never followed
    assert files.read_regular(tmp_path / "f").encode(core.ENC, core.ERRS) == b"a\r\n\xff\n"


# ---- a control character: the engine's rule, on the text read --------------------------------

ENGINE_SAYS = ("agent-sandbox: .agent-sandbox contains control characters (a terminal could hide lines when showing it); refusing it. "
               "Remove them: 'cat -v' shows each as ^X. A carriage return is allowed only at a line's end, directly before the newline: one ^M there.\n")


@pytest.mark.parametrize("bad", [b"x = 1\rgh = read-only", b"x\x00y = 1", b"x\x1b[2Jy = 1", b"x = 1\r",
                                 b"#" * 70000 + b"\nx\x1b[2Jy = 1"])
def test_a_control_character_is_refused_before_any_write_by_the_engines_rule(hs, bad):
    # a CR not before an LF (T68's lonecr.py: --init used to write into such a file, which
    # the review and every launch then refuse), a NUL, an ESC; a CR ending the text; an
    # ESC past 64 KiB of the file (the one read reads it whole)
    st, _ = hs.init("roles")
    assert st == 0
    df = hs.p(".agent-sandbox")
    text = df.read_bytes() + bad + (b"" if bad.endswith(b"\r") else b"\n")
    df.write_bytes(text)
    sums = hs.p(".asb/init.sums").read_bytes()
    st, out = hs.init("roles implementer=2")
    assert st == 2
    assert out == ENGINE_SAYS
    assert df.read_bytes() == text and hs.p(".asb/init.sums").read_bytes() == sums
    assert not hs.p(".asb/impl/2").exists()


def test_a_crlf_file_is_accepted(hs):
    st, _ = hs.init("roles")
    assert st == 0
    df = hs.p(".agent-sandbox")
    df.write_bytes(df.read_bytes().replace(b"\n", b"\r\n"))
    st, out = hs.init("roles implementer=2")
    assert st == 0, out
    assert b"[connect:implementer-2]\r\n" in df.read_bytes()


@pytest.mark.parametrize("read_bad", [False, True])
def test_what_is_validated_is_the_text_read_not_the_file_again(hs, monkeypatch, read_bad):
    # the file changes between the read and the query: the verdict is the text read's
    st, _ = hs.init("roles")
    assert st == 0
    df = hs.p(".agent-sandbox")
    good = df.read_bytes()
    bad = good + b"x\ry = 1\n"
    df.write_bytes(bad if read_bad else good)
    real, asked = core.Engine.ask, []

    def ask(self, name, *a, **k):
        if name == "clean":
            asked.append(k.get("stdin"))
            df.write_bytes(good if read_bad else bad)
        return real(self, name, *a, **k)

    monkeypatch.setattr(core.Engine, "ask", ask)
    st, out = hs.init("roles")
    assert len(asked) == 1 and asked[0].encode(core.ENC, core.ERRS) == (bad if read_bad else good)
    assert (st, out == ENGINE_SAYS) == ((2, True) if read_bad else (0, False))


# ---- the problems of a file edited by hand: warned of, and the run goes on ---------------------

def test_each_problem_is_warned_of_once_by_its_line_and_the_run_writes_as_it_would_have(hs):
    st, _ = hs.init("roles --no-env")
    assert st == 0
    df = hs.p(".agent-sandbox")
    clean = df.read_text()
    lines = clean.split("\n")
    at = lines.index("[sandbox:planner-*]")
    stray = ["stray.example", "@owner = roles", "[conda:planner-1"]
    hurt = stray + lines[:at + 1] + ["@owner = a", "@owner = b"] + lines[at + 1:]
    df.write_text("\n".join(hurt))
    n = 1  # the stray lines open the file, above every header
    st, out = hs.init("roles implementer=2")
    assert st == 0, out
    warned = [x for x in out.split("\n") if x.startswith("agent-sandbox: warning — .agent-sandbox, line ")]
    # T83: the file --init wrote has its own @owner line after the header: a and b come
    # before it, so b and it are the second ones
    assert [int(x.split("line ")[1].split(":")[0]) for x in warned] == [n, n + 1, n + 2, at + 6, at + 7]
    assert "above every header" in warned[0] and "directive" in warned[1] and "begins with '['" in warned[2]
    assert "second @owner" in warned[3] and "second @owner" in warned[4]
    # it wrote what it writes on the file without them: the stray lines kept where they were
    got = df.read_text().split("\n")
    assert got[:3] == stray and "[connect:implementer-2]" in got
    hs2 = Harness(hs.h.parent / "control", hs.capfd)
    try:
        hs2.init("roles --no-env")
        hs2.init("roles implementer=2")
        want = hs2.p(".agent-sandbox").read_text().split("\n")
    finally:
        hs2.stop()
    # (T83: the stray lines are the first three; an @owner line of the file's is --init's own)
    assert [x for x in got[3:] if x.strip() not in ("@owner = a", "@owner = b")] == [x.replace(str(hs2.proj), str(hs.proj)) for x in want]


@pytest.mark.parametrize("model", ["roles", "github", "market"])
def test_init_warns_of_nothing_in_a_file_it_wrote_itself(hs, model):
    for words in (model, model, model + (" implementer=2" if model == "roles" else "")):
        st, out = hs.init(words)
        assert st == 0, out
        assert "warning — .agent-sandbox, line" not in out, out


# ---- the readers take the text: no open of the file between the read and the writes ----------

def test_no_reader_opens_the_file_between_the_one_read_and_the_writes(hs, monkeypatch):
    # a run with no environment's lines to complete (Completion.plan re-reads them until A.4)
    st, _ = hs.init("roles --no-env")
    assert st == 0
    df = str(hs.p(".agent-sandbox"))
    real_read, real_open, real_osopen = init.Run._read, open, os.open
    state = {"read": False, "writing": False}

    def _read(self):
        real_read(self)
        state["read"] = True

    def _writes(self, clock, real=init.Run._writes):
        state["writing"] = True
        return real(self, clock)

    def guard(p):
        if state["read"] and not state["writing"] and os.fspath(p) == df:
            raise AssertionError("a reader opened .agent-sandbox again before the writes")

    def opened(f, *a, **k):
        if isinstance(f, (str, os.PathLike)):
            guard(f)
        return real_open(f, *a, **k)

    def osopened(p, *a, **k):
        guard(p)
        return real_osopen(p, *a, **k)

    monkeypatch.setattr(init.Run, "_read", _read)
    monkeypatch.setattr(init.Run, "_writes", _writes)
    monkeypatch.setattr("builtins.open", opened)
    monkeypatch.setattr(os, "open", osopened)
    st, out = hs.init("roles implementer=2 planner=2")
    assert st == 0, out
    assert state["read"] and state["writing"]


# ---- each reader reads the text read: what it finds there decides ---------------------------

def _env(hs):
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True, exist_ok=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}


def test_the_conda_base_query_is_asked_of_the_instances_the_text_has(hs):
    # envs.conda_base: an instance the file has a [conda:...] section of is asked too
    env = _env(hs)
    st, out = hs.init("roles implementer=2 --env dev", env)
    assert st == 0, out
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text().replace("[conda:implementer-2]", "[conda:implementer-2]\nbase = sandbox", 1))
    st, out = hs.init("roles --env dev", env)
    assert st == 2, out
    assert "two conda bases" in out and "sandbox for implementer-2" in out


def test_a_base_line_of_the_text_against_conda_base_is_refused(hs):
    # envs.record_base: the `base` items of the document read (envs._base_items)
    env = _env(hs)
    st, out = hs.init("roles --env dev", env)
    assert st == 0, out
    df = hs.p(".agent-sandbox")
    df.write_text("[conda]\nbase = sandbox\n" + df.read_text())
    st, out = hs.init("roles --env dev --conda-base host", env)
    assert st == 2, out
    assert "has a base line that gives roles of model 'roles' the other conda base" in out
    assert "line 2, in [conda]: base = sandbox" in out


def test_a_path_under_asb_the_text_declares_is_checked_as_the_new_ones_are(hs):
    # checks._decls: the file's own `.asb/X = ...` lines, from the text read
    st, _ = hs.init("roles")
    assert st == 0
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text().replace("[connect:supervisor]", "[connect:supervisor]\n.asb/../escape/ = read-write", 1))
    st, out = hs.init("roles")
    assert st == 2
    assert "--init: .agent-sandbox declares a path under .asb/ with '..' in it: '.asb/../escape/ = read-write'" in out
