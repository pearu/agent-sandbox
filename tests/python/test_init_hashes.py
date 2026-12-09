"""The hashes of the files a purpose file's fate reads, read once before anything is
written (Purpose.read in Run._checks, T85): a purpose file that cannot be read refuses the
run (2), nothing written -- a behaviour change: it passed as "changed since --init wrote
it", kept, status 0 -- and a kept migration copy that cannot be read is replaced, as it
was, by a named PermissionError (ruling 6 of T85's step 1)."""

import os

import pytest

from agent_sandbox import core
from init_harness import Harness

# each test here takes a file's read permission away (mode 000), which root ignores
nonroot = pytest.mark.skipif(os.getuid() == 0, reason="root reads a file whatever its mode")


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def refused(rel):
    return ("agent-sandbox: --init: %s cannot be read (Permission denied), so --init cannot tell whether you changed it; "
            "nothing was written -- make it readable, or remove it, and run --init again\n" % rel)


def unreadable_run(hs, rel, words):
    """`--init WORDS` with REL mode 000: (status, what it said, whether .agent-sandbox and
    .asb/ were left as they were)."""
    f = hs.p(rel)
    before = hs.snap()
    f.chmod(0)
    try:
        st, out = hs.init(words)
    finally:
        f.chmod(0o644)
    return st, out, hs.snap() == before


@nonroot
def test_a_purpose_file_that_cannot_be_read_refuses_the_run_nothing_written(hs):
    # it was "kept .asb/roles/supervisor.md: changed since --init wrote it", status 0, the
    # model's text written to .asb/migrate/ (T85's checkpoint, measured on 5c497e84)
    assert hs.init("roles --no-env")[0] == 0
    st, out, same = unreadable_run(hs, ".asb/roles/supervisor.md", "roles")
    assert st == 2
    assert out.endswith(refused(".asb/roles/supervisor.md"))
    assert "kept .asb/roles/supervisor.md" not in out
    assert same
    assert not hs.p(".asb/migrate").exists()


@nonroot
def test_a_removed_instances_purpose_file_that_cannot_be_read_refuses_the_run_nothing_written(hs):
    # it was "kept .asb/roles/implementer-2.md: changed since --init wrote it, and
    # implementer-2 is removed ...", status 0, the instance's sections removed
    assert hs.init("roles implementer=2 --no-env")[0] == 0
    st, out, same = unreadable_run(hs, ".asb/roles/implementer-2.md", "roles implementer=1")
    assert st == 2
    assert out.endswith(refused(".asb/roles/implementer-2.md"))
    assert same
    assert "[connect:implementer-2]" in hs.p(".agent-sandbox").read_text()


@nonroot
def test_a_model_script_changed_and_unreadable_refuses_the_run_too(hs):
    # every file whose fate --init decides is read once: the model's scripts too
    assert hs.init("roles --no-env")[0] == 0
    rel = ".asb/bin/" + sorted(os.listdir(hs.p(".asb/bin")))[0]
    st, out, same = unreadable_run(hs, rel, "roles")
    assert st == 2
    assert out.endswith(refused(rel))
    assert same


def kept_with_a_copy(hs):
    """The supervisor's purpose file changed by hand, its record not its text: a re-run
    keeps it and writes the model's text to its migration copy."""
    assert hs.init("roles --no-env")[0] == 0
    hs.p(".asb/roles/supervisor.md").write_text("mine\n")
    st, out = hs.init("roles")
    assert st == 0 and "kept .asb/roles/supervisor.md" in out
    copy = hs.p(".asb/migrate/supervisor.md")
    assert copy.is_file()
    return copy


@nonroot
def test_a_kept_migration_copy_that_cannot_be_read_is_replaced_as_it_was(hs):
    # --init's own copy (the model's text, offered): replaced whatever it holds
    copy = kept_with_a_copy(hs)
    text = copy.read_bytes()
    copy.write_text("stale\n")
    copy.chmod(0)
    st, out = hs.init("roles")
    assert st == 0, out
    assert copy.read_bytes() == text


# checks._change, the simulation of the writes for a running sandbox's mounts: the copy
# is "replace" when it holds other than the model's text, and when it cannot be read (a
# named PermissionError); the model's text already, it is left
@pytest.mark.parametrize("copy_is, status", [pytest.param("unreadable", 2, marks=nonroot), ("stale", 2), ("the model's text", 0)])
def test_a_running_sandboxs_kept_migration_copy_counts_as_replaced_unless_it_holds_the_models_text(hs, copy_is, status):
    copy = kept_with_a_copy(hs)
    hs.running("supervisor")
    sb = hs.home / ".local/state/agent-sandbox/claude" / core.path_slug(str(hs.proj)) / "supervisor"
    (sb / "keeper/binds").write_bytes(("ro\0ro\0n\0%s\0" % copy).encode())
    if copy_is == "stale":
        copy.write_text("stale\n")
    if copy_is == "unreadable":
        copy.chmod(0)
    try:
        st, out = hs.init("roles")
    finally:
        copy.chmod(0o644)
    assert st == status, out
    said = "role 'supervisor': its own copy over .asb/migrate/supervisor.md would be replaced by the host's new file"
    assert (said in out) == (status == 2)


def test_a_removed_instances_purpose_file_already_gone_is_neither_kept_nor_removed(hs):
    # no hash for a file that is not there: unwrite passes it by, as it did
    assert hs.init("roles implementer=2 --no-env")[0] == 0
    os.remove(hs.p(".asb/roles/implementer-2.md"))
    st, out = hs.init("roles implementer=1")
    assert st == 0, out
    assert ".asb/roles/implementer-2.md" not in out


# a target's source (the supervisor's purpose file, on a run adding an instance), and a
# removed file's (reviewer=0 removes .asb/start/reviewer.md, compared with start/reviewer.md)
@nonroot
@pytest.mark.parametrize("source, words", [("roles/supervisor.md", "implementer=2"), ("start/reviewer.md", "reviewer=0")])
def test_a_model_source_that_cannot_be_read_ends_the_run_before_anything_is_written(hs, tmp_path, source, words):
    # a model source that is there (as Purpose.collect and the plan's removed files ask)
    # but cannot be read: rendered where its file is written, it ended the run at 1
    # partway, .agent-sandbox already written (T85's checkpoint, inventory item 11).
    # Rendered in Run._checks, it ends the run before any write.
    import shutil
    from conftest import ROOT
    m = tmp_path / "model"
    shutil.copytree(os.path.join(ROOT, "models", "roles"), m)
    assert hs.init("%s --no-env" % m)[0] == 0
    src = m / source
    before = hs.snap()
    src.chmod(0)
    try:
        st, out = hs.init("%s %s" % (m, words))  # a run that changes .agent-sandbox
    finally:
        src.chmod(0o644)
    assert st == 1
    # T85: the one handler's line, in place of sed's (changed in place): before any write
    assert out.endswith("agent-sandbox: --init: %s: Permission denied; nothing was written -- put that right and run --init again\n" % src)
    assert hs.snap() == before


@nonroot
def test_a_removed_file_already_gone_has_its_model_source_left_unread(hs, tmp_path):
    # only the removed files unwrite compares are rendered: one already gone is not, so its
    # source's state is no matter, as it was
    import shutil
    from conftest import ROOT
    m = tmp_path / "model"
    shutil.copytree(os.path.join(ROOT, "models", "roles"), m)
    assert hs.init("%s --no-env" % m)[0] == 0
    os.remove(hs.p(".asb/start/reviewer.md"))
    src = m / "start/reviewer.md"
    src.chmod(0)
    try:
        st, out = hs.init("%s reviewer=0" % m)
    finally:
        src.chmod(0o644)
    assert st == 0, out
    assert "Permission denied" not in out  # T85: the handler's words, in place of sed's
