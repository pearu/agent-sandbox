"""--init's edges that tests/unit/init-*.bats do not reach: a file with CR LF lines, a
prefix written with a slash at its end, a backup's every name taken, an old clone's tree
that is a plain file, a clone that fails, a removed instance's migration copy, a single
role's per-turn prompt. Each runs agent_sandbox.init.main in-process (init_harness)."""

import os

import pytest

from init_harness import Harness

B = ".asb/backup/implementer-2-20260101T000000Z"


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def built(hs, name="dev"):
    """A built environment NAME in a host base at $H/conda."""
    (hs.h / "conda/envs" / name / "conda-meta").mkdir(parents=True)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda")}


def test_the_files_environment_is_read_from_crlf_lines_and_a_prefix_with_a_slash_at_its_end(hs):
    env = built(hs)
    st, _ = hs.init("github --env dev", env)
    assert st == 0
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    prefix = str(hs.h / "conda/envs/dev")
    assert "prefix = %s " % prefix in text
    said = "agent-sandbox: --init: the environment from .agent-sandbox's model 'github' lines: --env dev (%s)\n" % prefix
    df.write_text(text.replace("\n", "\r\n"))
    st, out = hs.init("github", env)
    assert st == 0
    # as the engine's bash said it (checked against main 472735b): the name, and the prefix
    assert said in out
    assert "agent-sandbox: .agent-sandbox already has every section for these roles; nothing added to it\n" in out
    # the prefix with a slash at its end: read as the prefix; the run then refuses it as
    # another environment, as it does on the LF file (#523, a part T72 leaves). Before
    # #534 a CRLF file's marks were not read, so its run went on, unlike the LF file's.
    df.write_text(text.replace("prefix = %s " % prefix, "prefix = %s/ " % prefix).replace("\n", "\r\n"))
    st, out = hs.init("github", env)
    assert said in out
    assert (st, "has 'prefix = %s/', another environment than --env dev" % prefix in out) == (1, True)


def test_the_files_environment_is_read_across_two_regions_of_the_model_the_second_without_a_header(hs):
    # the section a region's lines are in carries over to the model's next region: a
    # prefix line after a mark, with no header of its own, is still its [conda...] line
    env = built(hs)
    st, _ = hs.init("github --env dev", env)
    assert st == 0
    df = hs.p(".agent-sandbox")
    lines = df.read_text().split("\n")
    prefix = str(hs.h / "conda/envs/dev")
    # T83: the file in --init's layout -- a section's lines indented, its @owner line first
    (at,) = [i for i, x in enumerate(lines) if x.lstrip("\t").startswith("prefix = %s " % prefix)]
    assert lines[at - 1] == "\t@owner = github" and lines[at - 2].startswith("[conda")
    lines.insert(at, "# ---- added by asb --init github ----")
    df.write_text("\n".join(lines))
    st, out = hs.init("github", env)
    assert "agent-sandbox: --init: the environment from .agent-sandbox's model 'github' lines: --env dev (%s)\n" % prefix in out


def test_a_backup_whose_every_name_is_taken_refuses_the_run(hs):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    hs.p(B).mkdir(parents=True)
    for s in range(2, 100):
        hs.p("%s-%d" % (B, s)).mkdir()
    st, out = hs.init("roles implementer=2")
    assert st == 1
    # T85: "or it is not writable" gone: only names taken refuse so (changed in place)
    assert ("--init: no backup directory could be made for implementer-2's old clone under .asb/backup/ (%s-99 and 98 more names taken); nothing was written -- make room there and run --init again" % B) in out
    assert hs.p(".asb/impl/2/.git").is_file()


@pytest.mark.skipif(os.getuid() == 0, reason="root ignores the permissions this takes away")
def test_a_backup_directory_that_cannot_be_made_for_another_reason_is_the_handlers(hs):
    # T85: only a name taken tries the next; .asb/backup/ not writable is the OSError, said
    # by the one handler (it was 99 tries, then "names taken, or it is not writable")
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    before = hs.p(".agent-sandbox").read_bytes()
    hs.p(".asb/backup").mkdir()
    hs.p(".asb/backup").chmod(0o555)
    try:
        st, out = hs.init("roles implementer=2")
    finally:
        hs.p(".asb/backup").chmod(0o755)
    assert st == 1
    assert out.endswith("agent-sandbox: --init: %s/%s: Permission denied; nothing was written -- put that right and run --init again\n" % (hs.proj, B))
    assert hs.p(".agent-sandbox").read_bytes() == before
    assert hs.p(".asb/impl/2/.git").is_file()


def test_an_old_clone_whose_tree_is_a_plain_file_is_moved_as_it_is_and_said(hs):
    import shutil
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    shutil.rmtree(hs.p(".asb/impl/2"))
    hs.p(".asb/impl/2").write_text("notes\n")
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "moved to %s/ -- tree, where its working tree was, a file, git/ its history. It may hold" % B in out
    assert hs.p(B + "/tree").read_text() == "notes\n"


def test_a_clone_that_fails_is_said_and_fails_the_run(hs):
    git = hs.bin / "git"
    git.write_text('#!/bin/sh\nfor a; do [ "$a" = clone ] && exit 3; done\nexec /usr/bin/git "$@"\n')
    git.chmod(0o755)
    st, out = hs.init("roles")
    assert st == 1
    assert out.endswith("agent-sandbox: --init: the clone for implementer-1 (.asb/impl/1) failed\n")


def test_a_removed_instances_migration_copy_goes_with_its_purpose_file(hs):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    mig = hs.p(".asb/migrate/implementer-2.md")
    mig.parent.mkdir(parents=True, exist_ok=True)
    mig.write_text("the model's text, offered\n")
    st, out = hs.init("roles implementer=1")
    assert st == 0
    assert "agent-sandbox: removed .asb/roles/implementer-2.md\n" in out
    assert not mig.exists()
    assert ".asb/roles/implementer-2.md" not in hs.p(".asb/init.sums").read_text()


def test_a_single_roles_per_turn_prompt_is_written_from_the_models_serve_file(hs, tmp_path):
    m = tmp_path / "model"
    (m / "serve").mkdir(parents=True)
    (m / "agent-sandbox").write_text("[connect:solo]\n#@ inbox = .asb/in/{role}.md\n[serve:solo]\nprompt = .asb/serve/{role}.md\n")
    (m / "serve/solo.md").write_text("turn of {role} ({handle})\n")
    st, out = hs.init(str(m))
    assert st == 0
    assert hs.p(".asb/serve/solo.md").read_text() == "turn of solo (S)\n"
    assert hs.p(".asb/in/solo.md").read_text() == ""
    assert "agent-sandbox: wrote .asb/serve/solo.md\n" in out
    assert os.path.isfile(hs.p(".asb/init.sums"))
