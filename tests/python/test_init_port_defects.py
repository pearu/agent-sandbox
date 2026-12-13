"""The port's defects the sweep found (T65 revision 2, A): inputs the oracle did not cover,
where the Python departed from the engine's bash. Each test asserts the bash's behaviour,
and failed on 60858627, the port before the fix."""

import errno
import os
import random
import stat
import subprocess

import pytest

from agent_sandbox.core import Refused, files
from agent_sandbox.core.document import Document
from agent_sandbox.init import envs, purpose
from agent_sandbox.core import syntax, text as T
from agent_sandbox.core.syntax import clone_words
from init_harness import Harness

nonroot = pytest.mark.skipif(os.getuid() == 0, reason="root ignores the permissions this takes away")


def bash(script, *args):
    return subprocess.run(["bash", "-c", script, "_", *args], stdout=subprocess.PIPE, check=True,
                          env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}).stdout.decode("utf-8", "surrogateescape")


@pytest.fixture
def err(capfdbinary):
    return lambda: capfdbinary.readouterr().err.decode("utf-8", "surrogateescape")


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()
    for d, dirs, _ in os.walk(tmp_path):
        for x in dirs:
            p = os.path.join(d, x)
            if not os.path.islink(p):
                os.chmod(p, os.stat(p).st_mode | stat.S_IRWXU)


# ---- field splitting: awk's FS splits on space, tab and newline only ----

# T88: a template's `#@ clone` words and a header's role suffix split on any blank, as
# str.split splits (they split as bash's `read` did, on space, tab and newline only:
# renamed from test_clone_words_split_as_bashs_read and test_role_of_splits_as_bashs_read,
# the same inputs; a `\v`, `\r`, `\x1c` or `\xa0` now separates two words)
@pytest.mark.parametrize("w, want", [("a\vb c", ["a", "b", "c"]), ("a\xa0b c", ["a", "b", "c"]),
                                     ("x\x1cy\tz w", ["x", "y", "z w"]), (" t g  b r ", ["t", "g", "b r"]),
                                     ("a\rb c d", ["a", "b", "c d"]), ("t g", ["t", "g", ""]), ("", ["", "", ""])])
def test_clone_words_split_on_any_blank(w, want):
    assert list(clone_words(w)) == want


@pytest.mark.parametrize("head, want", [("[x:a\rb]", ("a", "b single")), ("[x:a\vb-{n}]", ("a", "b multi")),
                                        ("[x:a\xa0b-*]", ("a", "b group")), ("[x:a b]", ("a", "b single")),
                                        ("[x:ab-{n}]", ("ab", "multi"))])
def test_role_of_splits_on_any_blank(head, want):
    assert syntax.role_of(head) == want


@pytest.mark.parametrize("line", ["h  a\xa0b", "h\ta\vb", "h a\x1cb", "  h   a b  "])
def test_init_sums_fields_are_awks(line):
    want = bash("printf '%s\\n' \"$1\" | awk '{ printf \"%s\\0%s\", $1, $2 }'", line).split("\0")
    assert T.awk_fields(line)[:2] == want


def test_init_sums_record_found_replaced_and_dropped_by_awks_fields(hs):
    sums = hs.p(".asb/init.sums")
    sums.parent.mkdir(parents=True)
    sums.write_bytes("h1  bin/a\xa0b\nh2  c\rh3  d\n".encode())
    pur = purpose.Purpose(type("R", (), {"proj": hs.proj})())
    assert pur.recorded("bin/a\xa0b") == "h1"
    assert pur.recorded("d") == ""  # a lone CR is no line end: `c\rh3` is one field
    lns = pur.sums_lines()
    assert purpose.sums_put(lns, "bin/a\xa0b", "h9") == "h9  bin/a\xa0b\nh2  c\rh3  d\n"
    assert purpose.sums_drop(lns, "bin/a\xa0b") == "h2  c\rh3  d\n"


def test_a_bound_init_sums_is_not_renamed_over_for_a_script_named_with_a_non_ifs_blank(hs, tmp_path):
    """A model's script named with \\x1c: the writer keeps its record (no duplicate), and
    the simulation agrees, so a sandbox with init.sums bound keeps its mount."""
    m = tmp_path / "model"
    (m / "bin").mkdir(parents=True)
    (m / "agent-sandbox").write_text("[connect:solo]\nproject = read-only\n")
    (m / "bin" / "my\x1ctool").write_text("#!/bin/sh\n")
    st, _ = hs.init(str(m))
    assert st == 0
    sums = hs.p(".asb/init.sums")
    before, ino = sums.read_bytes(), sums.stat().st_ino
    st, out = hs.init(str(m))
    assert st == 0
    assert sums.read_bytes() == before and sums.stat().st_ino == ino  # no duplicate record, no rename


# ---- exact reads: a lone CR is a character, as the engine's tools read it ----

def test_a_model_file_and_the_template_keep_their_cr(hs, tmp_path):
    m = tmp_path / "model"
    (m / "roles").mkdir(parents=True)
    (m / "agent-sandbox").write_bytes(b"# head\rcomment\n[connect:solo]\nproject = read-only\n")
    (m / "roles/solo.md").write_bytes(b"line one\r\nline\rtwo\n")
    st, _ = hs.init(str(m))
    assert st == 0
    assert b"# head\rcomment\n" in hs.p(".agent-sandbox").read_bytes()
    assert hs.p(".asb/roles/solo.md").read_bytes() == b"line one\r\nline\rtwo\n"


# ---- the writes' failures, said as the engine's tools said them ----

class Full:
    """A file object whose write fails as a full disk's does."""

    def __init__(self, fd):
        os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def write(self, data):
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))


# T85: was test_put_on_a_full_disk_says_cats_error_and_leaves_no_temporary; its cat: line
# is gone, and the OSError goes to the one handler
def test_put_on_a_full_disk_raises_its_oserror_and_leaves_no_temporary(tmp_path, monkeypatch, err):
    monkeypatch.setattr(files.os, "fdopen", lambda fd, mode: Full(fd))
    with pytest.raises(OSError) as e:
        files.put(str(tmp_path / "f"), "x\n")
    assert e.value.errno == errno.ENOSPC
    assert err() == ""
    assert os.listdir(tmp_path) == []


# T85: was test_put_over_a_directory_says_mvs_words; mv's words are gone, and the OSError
# goes to the one handler
def test_put_over_a_directory_raises_its_oserror_and_leaves_no_temporary(tmp_path, err):
    (tmp_path / "d").mkdir()
    with pytest.raises(IsADirectoryError):
        files.put(str(tmp_path / "d"), "x\n")
    assert err() == ""
    assert [n for n in os.listdir(tmp_path)] == ["d"]


# T86: was test_deprecated_write_checked_in_place_on_a_full_tmpdir_says_cats_error_and_the_message;
# cat:'s line and the message after it are gone: the copy's OSError, naming it, for the
# one handler. The copy is written through its descriptor (os.write), not fdopen's file
def test_write_checked_in_place_on_a_full_tmpdir_raises_its_oserror_naming_the_copy(tmp_path, monkeypatch, err):
    t = tmp_path / "tmp"
    t.mkdir()
    f = tmp_path / ".agent-sandbox"
    f.write_text("old\n")
    real = os.write

    def full(fd, data):
        if os.readlink("/proc/self/fd/%d" % fd).startswith(str(t)):
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real(fd, data)
    monkeypatch.setattr(files.os, "write", full)
    with pytest.raises(OSError) as e:
        files.write_checked(str(f), "new\n", {"TMPDIR": str(t)})
    assert e.value.errno == errno.ENOSPC and e.value.filename.startswith("%s/tmp." % t)
    assert err() == ""
    assert os.listdir(t) == [] and f.read_text() == "old\n"


# T85: was test_a_migration_copy_that_cannot_be_removed_is_said_and_the_run_goes_on; its
# rm: line is gone (the removal is unchecked, a suppressed OSError, as the engine's rm -f)
@nonroot
def test_a_migration_copy_that_cannot_be_removed_is_left_and_the_run_goes_on(hs):
    st, _ = hs.init("roles")
    assert st == 0
    hs.p(".asb/roles/supervisor.md").unlink()  # written anew: its migration copy then goes
    mig = hs.p(".asb/migrate")
    mig.mkdir(exist_ok=True)
    (mig / "supervisor.md").write_text("old offer\n")
    mig.chmod(0o555)
    try:
        st, out = hs.init("roles")
    finally:
        mig.chmod(0o755)
    assert st == 0
    assert "rm: cannot remove" not in out and "Permission denied" not in out
    assert (mig / "supervisor.md").read_text() == "old offer\n"  # left
    assert "Next, yours:" in out


@nonroot
def test_a_removed_instances_migration_copy_that_cannot_be_removed_is_left_and_the_run_goes_on(hs):
    # its purpose file removed with the instance; its copy's removal unchecked, as the
    # engine's rm -f (T85: a suppressed OSError)
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    mig = hs.p(".asb/migrate")
    mig.mkdir(exist_ok=True)
    (mig / "implementer-2.md").write_text("old offer\n")
    mig.chmod(0o555)
    try:
        st, out = hs.init("roles implementer=1")
    finally:
        mig.chmod(0o755)
    assert st == 0, out
    assert "removed .asb/roles/implementer-2.md" in out
    assert (mig / "implementer-2.md").read_text() == "old offer\n"  # left

# ---- an unreadable .agent-sandbox (#523 part 3): refused at the one read, with the reason ----


@nonroot
@pytest.mark.parametrize("words, status, said", [
    (w, 2, ["agent-sandbox: --init: .agent-sandbox could not be read: Permission denied; nothing was written"])
    for w in ("roles", "github", "github --env dev")
])
def test_an_unreadable_agent_sandbox_is_refused_with_the_reason_never_called_a_link(hs, words, status, said):
    """Before T75 each reader said its tool's line (`awk: fatal: cannot open file`, `sed:
    can't read`), and the roles model's checked read called it a link (#523 part 3); the
    one read (Run._read) refuses it now, with the OS's reason, before anything is planned."""
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda")}
    st, _ = hs.init(words.split()[0], env)
    assert st == 0
    hs.p(".agent-sandbox").chmod(0)
    st, out = hs.init(words, env)
    assert st == status
    assert out == "".join(x.format(df=hs.p(".agent-sandbox")) + "\n" for x in said)


def test_env_given_with_a_leading_double_slash_is_read_as_realpath_reads_it(hs):
    env_dir = hs.h / "conda/envs/dev"
    (env_dir / "conda-meta").mkdir(parents=True)
    st, out = hs.init("github --env /%s" % env_dir, {"MAMBA_ROOT_PREFIX": str(hs.h / "conda")})
    assert st == 0
    text = hs.p(".agent-sandbox").read_text()
    assert "prefix = %s " % env_dir in text and "//" + str(env_dir).lstrip("/") not in text


# bash's [[ NAME == PATTERN ]], pinned: the answers of bash 5.3.9 (LC_ALL=C.UTF-8, one bash
# reading NUL-separated pairs: `while IFS= read -r -d "" n && IFS= read -r -d "" p; do
# [[ "$n" == $p ]] && printf y || printf n; done`). Not the host's bash, asked here: bash
# versions differ in a malformed bracket. Where a `[` opens none that closes, or a `[:`,
# `[=` or `[.` in one does not complete, 5.3 reads the `[` as itself, as POSIX does, and
# the port does too; Ubuntu 24.04's 5.2.21 (CI's) answers otherwise in some of those --
# ("[", "[[:]") below, and 28 of the random draw's 12,000 (PR #525's check job).

GLOB_CASES = [("a", "[[:alnum:]]", True), ("1", "[[:alnum:]]", True), ("[]", "[[:alnum:]]", False),
              (":]", "[[:alnum:]]", False), (" ", "[[:space:]]", True), ("\t", "[[:space:]]", True),
              ("-", "[![:alnum:]]", True), ("gh-x", "gh-[[:alpha:]]", True), ("gh-1", "gh-[![:alpha:]]", True),
              ("5", "[[:alpha:][:digit:]]", True), ("x", "[[:alpha:]x]", True), ("f", "[[:foo:]]", False),
              ("b", "[a-[:alpha:]]", False), (":]", "[a-[:alpha:]]", True), ("]", "[\\]]", True),
              ("-", "[a\\-z]", True), ("x", "[a\\-z]", False), ("a", "[[=a=]]", True), ("a", "[[.a.]]", True),
              ("[", "[[:]", True), (":", "[[:]", True), ("*\\", "*\\", False)]


@pytest.mark.parametrize("name, pat, bash", GLOB_CASES)
def test_fnmatch_reads_a_bracket_as_bash_does(name, pat, bash):
    # [:class:] inside a bracket, an escape in one, a range ending in [, an unknown class, a
    # trailing \ after a *: the port's bracket ended at its first ], or raised re.error
    assert T.fnmatch(name, pat) is bash


def random_pairs():
    """The random draw: 12,000 (NAME, PATTERN) pairs of brackets, classes, escapes and
    globs, the same on every run (seed 7)."""
    r = random.Random(7)
    parts = list("ab1-][!^:\\*?.= ") + ["[:alnum:]", "[:space:]", "[:alpha:]", "[:foo:]", "[=a=]", "[.a.]", "[:",
                                       ":]", "[[", "]]", "[!", "[^", "a-c", "\\]", "\\["]
    pairs = []
    for _ in range(4000):
        p = "".join(r.choice(parts) for _ in range(r.randint(0, 7)))
        pairs.append(("".join(r.choice("ab1-][!^:\\.= \t") for _ in range(r.randint(0, 4))), p))
        pairs.append((p.replace("[", "").replace("]", "")[:3], p))
        pairs.append((p, p))
    return pairs


def test_fnmatch_agrees_with_bash_on_random_patterns():
    # bash 5.3.9's answers to random_pairs(), y or n each, in order (above)
    with open(os.path.join(os.path.dirname(__file__), "fnmatch-bash-5.3.txt")) as fh:
        bash = [c == "y" for c in fh.read() if c in "yn"]
    pairs = random_pairs()
    assert len(bash) == len(pairs)
    differ = [(n, p, b) for (n, p), b in zip(pairs, bash) if T.fnmatch(n, p) is not b]
    assert differ == []


# ---- extglob: refused where a header is read (the user's ruling 276, the oracle's exception) ----
# The engine's [[ "$role" == $glob ]] had extglob on, so @(a|b) was a pattern there; the
# port read it as characters. --init now refuses such a role glob, a deliberate difference.

EXTGLOB_SAID = "uses an extended pattern (@( ), !( ), +( ), ?( ) or *( )), which --init does not support"


def test_a_models_role_glob_with_an_extended_pattern_is_refused(hs, tmp_path):
    m = tmp_path / "model"
    m.mkdir()
    (m / "agent-sandbox").write_text("[connect:gh-@(a|b)]\nproject = read-only\n")
    st, out = hs.init(str(m))
    assert st == 1
    assert "--init: model '%s', section [connect:gh-@(a|b)]: the role glob 'gh-@(a|b)' %s" % (m, EXTGLOB_SAID) in out
    assert not hs.p(".agent-sandbox").exists()


# (a commented-out header, `# [briefing:r-+(1)]`, was one of these until T83(b): it is a
# comment now, read as none, and that case is retired with the reading)
@pytest.mark.parametrize("head", ["[connect:!(x)]", "[conda : ?(a)-*]", "[agent:*(a|b)]"])
def test_an_agent_sandbox_role_glob_with_an_extended_pattern_is_refused(hs, head):
    st, _ = hs.init("roles")
    assert st == 0
    df = hs.p(".agent-sandbox")
    text = df.read_text() + head + "\n"
    df.write_text(text)
    st, out = hs.init("roles")
    assert st == 1
    assert EXTGLOB_SAID in out
    assert df.read_text() == text


def test_a_conda_section_glob_with_an_extended_pattern_is_refused_as_its_base_is_read():
    doc = Document.parse("[conda]\nbase = /a\n[conda:@(x|y)]\nbase = /b\n")
    with pytest.raises(Refused) as e:
        envs._base_items(doc)
    assert e.value.status == 1
    assert ".agent-sandbox, line 3, section [conda:@(x|y)]" in e.value.messages[0]


@pytest.mark.parametrize("glob", ["gh-*", "a(b)", "x?", "[ab]-*", "(a|b)"])
def test_a_role_glob_with_no_extended_pattern_is_read(glob):
    assert syntax.no_extglob(glob, "here") is None


# ---- a removed instance's file whose model source cannot be read (R1's F4) ----

# T85: was test_unwrite_with_its_model_source_missing_says_seds_error_ends_at_1_and_keeps_the_file;
# sed's line and the Refused(1) are gone: the OSError goes to the one handler
def test_unwrite_with_its_model_source_missing_raises_its_oserror_and_keeps_the_file(tmp_path, err):
    # the engine rendered the source (`sed -- SRC`) before it compared, under errexit: the
    # run ends there, the file and its record kept
    import hashlib
    import types
    from agent_sandbox.init.render import Renderer
    from agent_sandbox.init.writer import Writer
    proj = tmp_path / "p"
    (proj / ".asb/roles").mkdir(parents=True)
    text = b"the purpose\n"
    (proj / ".asb/roles/dev-2.md").write_bytes(text)
    sums = "%s  .asb/roles/dev-2.md\n" % hashlib.sha256(text).hexdigest()
    (proj / ".asb/init.sums").write_text(sums)
    run = types.SimpleNamespace(proj=proj, writer=Writer(proj, {}), render=Renderer("p", "/h"),
                                tpl=types.SimpleNamespace(keep="own", drop="shared"))
    src = str(tmp_path / "model/roles/dev.md")
    f = types.SimpleNamespace(src=src, rel=".asb/roles/dev-2.md", inst="dev-2", n="2", handle="", addenda="")
    pur = purpose.Purpose(run)
    pur.read([f.rel])  # the hashes Run._checks reads before any write (T85): unwrite compares them
    with pytest.raises(FileNotFoundError) as e:
        pur.unwrite(f)
    assert e.value.filename == src
    assert err() == ""
    assert (proj / ".asb/roles/dev-2.md").read_bytes() == text and (proj / ".asb/init.sums").read_text() == sums
