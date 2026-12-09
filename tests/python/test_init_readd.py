"""An instance added again: its old clone backed up, whatever it is (#389). These replace,
by name, the tests of tests/unit/init-readd.bats and the one of init-mounts.bats that
stubbed `date` for the backup's stamp (tests/mechanism-pins.tsv, Stage 3a): the Python
--init takes the time from the clock it is given, here 20260101T000000Z."""

import os
import signal
import stat

import pytest

from init_harness import Harness

B = ".asb/backup/implementer-2-20260101T000000Z"


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()
    for d, dirs, _ in os.walk(tmp_path):
        for x in dirs:
            p = os.path.join(d, x)
            if not os.path.islink(p):
                os.chmod(p, os.stat(p).st_mode | stat.S_IWUSR)


def removed_then_readded(hs):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    st, _ = hs.init("roles implementer=1")
    assert st == 0


def within(seconds):
    """A run that hangs fails the test instead of hanging it."""
    def boom(*_):
        raise TimeoutError("--init hung")
    signal.signal(signal.SIGALRM, boom)
    signal.alarm(seconds)


def test_an_instance_added_again_its_old_clone_untouched_or_not_is_moved_to_a_backup_both_halves_and_said_a_fresh_clone_made(hs):
    removed_then_readded(hs)
    hs.p(".asb/git/2/marker").write_text("old\n")
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert ("--init: implementer-2 is added again: the clone it had before it was removed is moved to %s/ -- tree/ its working tree, git/ its history; tree/.git points at git/. It may hold implementer-2's work, and what becomes of it is yours (its git config and hooks were writable by the role: read them before you run git there); implementer-2 gets a fresh clone" % B) in out
    assert "cloned for implementer-2" in out
    assert hs.p(B + "/tree/.git").read_text() == "gitdir: %s/%s/git\n" % (hs.proj, B)
    assert hs.p(B + "/git/marker").read_text() == "old\n"
    assert not hs.p(".asb/git/2/marker").exists()
    assert hs.branch(".asb/impl/2") == "impl-2"


def test_an_instance_added_again_over_a_hostile_old_clone_a_fifo_for_head_config_a_link_to_dev_zero_hooks_moved_without_a_hang_nothing_of_it_read_or_run(hs):
    removed_then_readded(hs)
    g = hs.p(".asb/git/2")
    evil = hs.h / "evil"
    evil.write_text("#!/bin/sh\ntouch %s/ran\n" % hs.h)
    evil.chmod(0o755)
    for hook in ("pre-commit", "post-checkout", "reference-transaction", "fsmonitor-watchman"):
        (g / "hooks" / hook).write_bytes(evil.read_bytes())
        (g / "hooks" / hook).chmod(0o755)
    (g / "HEAD").unlink()
    (g / "config").unlink()
    os.mkfifo(g / "HEAD")
    os.symlink("/dev/zero", g / "config")
    hs.p(".asb/impl/2/.gitattributes").write_text("* filter=x\n")
    within(60)
    try:
        st, out = hs.init("roles implementer=2")
    finally:
        signal.alarm(0)
    assert st == 0
    assert not (hs.h / "ran").exists()
    assert "moved to %s/ -- tree/ its working tree, git/ its history; tree/.git points at git/." % B in out
    assert stat.S_ISFIFO(os.lstat(hs.p(B + "/git/HEAD")).st_mode)
    assert os.readlink(hs.p(B + "/git/config")) == "/dev/zero"
    assert hs.branch(".asb/impl/2") == "impl-2"


def test_an_instance_added_again_a_backup_there_already_is_never_overwritten(hs):
    removed_then_readded(hs)
    hs.p(".asb/impl/2/untracked").write_text("notes\n")
    hs.p(B).mkdir(parents=True)
    hs.p(B + "/keep").write_text("earlier\n")
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "moved to %s-2/" % B in out
    assert hs.p(B + "/keep").read_text() == "earlier\n"
    assert not hs.p(B + "/tree").exists()
    assert hs.p(B + "-2/tree/untracked").read_text() == "notes\n"
    assert not hs.p(".asb/impl/2/untracked").exists()


def test_an_instance_added_again_over_half_a_clone_a_tree_whose_history_is_gone_or_a_history_whose_tree_is_gone_each_backed_up_alone_no_failure(hs):
    import shutil
    removed_then_readded(hs)
    shutil.rmtree(hs.p(".asb/impl/2"))
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "moved to %s/ -- git/ its history (its working tree was gone). It may hold" % B in out
    assert hs.p(B + "/git").is_dir()
    assert not hs.p(B + "/tree").exists()
    assert hs.branch(".asb/impl/2") == "impl-2"
    st, _ = hs.init("roles implementer=2")  # and the next run has nothing in its way
    assert st == 0
    # the history gone, the tree left: the tree's .git never points at the fresh clone's
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    shutil.rmtree(hs.p(".asb/git/2"))
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "moved to %s-2/ -- tree/ its working tree (its history was gone); tree/.git rewritten not to point at .asb/git/2, the fresh clone's history. It may hold" % B in out
    assert hs.p(B + "-2/tree/.git").read_text() == "gitdir: %s/%s-2/git\n" % (hs.proj, B)
    assert not hs.p(B + "-2/git").exists()
    assert hs.branch(".asb/impl/2") == "impl-2"
    assert all(os.listdir(hs.p(".asb/backup/" + d)) for d in os.listdir(hs.p(".asb/backup")))  # no empty backup


def test_an_instance_added_again_over_a_link_at_its_tree_the_link_is_moved_as_it_is_what_it_points_to_outside_untouched(hs):
    import shutil
    removed_then_readded(hs)
    outside = hs.h / "outside"
    outside.mkdir()
    (outside / "keep").write_text("mine\n")
    shutil.rmtree(hs.p(".asb/impl/2"))
    os.symlink(outside, hs.p(".asb/impl/2"))
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "moved to %s/ -- tree, where its working tree was, a symbolic link (moved as it is; what it points to is untouched), git/ its history. It may hold" % B in out
    assert "tree/.git points at" not in out
    assert os.readlink(hs.p(B + "/tree")) == str(outside)
    assert os.listdir(outside) == ["keep"]
    assert (outside / "keep").read_text() == "mine\n"
    assert hs.p(B + "/git").is_dir()
    assert not os.path.islink(hs.p(".asb/impl/2"))
    assert hs.branch(".asb/impl/2") == "impl-2"


def test_an_instance_added_again_over_a_link_at_its_history_moved_as_it_is_its_target_untouched_the_trees_git_pointed_away_from_the_fresh_history(hs):
    import shutil
    removed_then_readded(hs)
    outside = hs.h / "outside"
    outside.mkdir()
    (outside / "keep").write_text("mine\n")
    shutil.rmtree(hs.p(".asb/git/2"))
    os.symlink(outside, hs.p(".asb/git/2"))
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "moved to %s/ -- tree/ its working tree, git, where its history was, a symbolic link (moved as it is; what it points to is untouched); tree/.git rewritten not to point at .asb/git/2, the fresh clone's history. It may hold" % B in out
    assert os.readlink(hs.p(B + "/git")) == str(outside)
    assert os.listdir(outside) == ["keep"]
    assert hs.p(B + "/tree/.git").read_text() == "gitdir: %s/%s/git\n" % (hs.proj, B)
    assert hs.p(".asb/git/2").is_dir() and not os.path.islink(hs.p(".asb/git/2"))
    assert hs.branch(".asb/impl/2") == "impl-2"


def test_an_instance_added_again_over_a_tree_whose_git_is_a_directory_or_a_tree_that_is_a_fifo_backed_up_as_they_are_said(hs):
    import shutil
    removed_then_readded(hs)
    hs.p(".asb/impl/2/.git").unlink()
    hs.p(".asb/impl/2/.git").mkdir()
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "moved to %s/ -- tree/ its working tree, git/ its history; tree/.git is a directory, not a file --init wrote, and is left as it is. It may hold" % B in out
    assert hs.p(B + "/tree/.git").is_dir()
    assert hs.branch(".asb/impl/2") == "impl-2"
    # a FIFO where the tree was
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    shutil.rmtree(hs.p(".asb/impl/2"))
    os.mkfifo(hs.p(".asb/impl/2"))
    within(60)
    try:
        st, out = hs.init("roles implementer=2")
    finally:
        signal.alarm(0)
    assert st == 0
    assert "moved to %s-2/ -- tree, where its working tree was, a FIFO, git/ its history. It may hold" % B in out
    assert stat.S_ISFIFO(os.lstat(hs.p(B + "-2/tree")).st_mode)
    assert hs.branch(".asb/impl/2") == "impl-2"


@pytest.mark.skipif(os.getuid() == 0, reason="root ignores the permissions this takes away")
def test_an_old_clone_that_cannot_be_moved_nothing_written_the_run_fails_and_the_next_one_tries_again_a_tree_a_history_the_tree_put_back(hs):
    removed_then_readded(hs)
    hs.p(".asb/impl/2/old.txt").write_text("old\n")
    before = hs.p(".agent-sandbox").read_bytes()
    hs.p(".asb/impl/2").chmod(0o555)
    st, out = hs.init("roles implementer=2")
    assert st != 0
    # T85: the error's text in the refusal, in place of mv's own line (changed in place)
    assert "moving implementer-2's old clone .asb/impl/2 to %s/tree failed (Permission denied); nothing was written (.agent-sandbox unchanged)" % B in out
    assert hs.p(".agent-sandbox").read_bytes() == before
    assert not hs.p(".asb/roles/implementer-2.md").exists()
    assert os.listdir(hs.p(".asb/backup")) == []
    hs.p(".asb/impl/2").chmod(0o755)
    st, _ = hs.init("roles implementer=2")  # the same state: it tries again
    assert st == 0
    assert hs.p(B + "/tree/old.txt").read_text() == "old\n"
    # the history unmovable: the tree, moved first, is put back
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    hs.p(".asb/impl/2/old.txt").write_text("old2\n")
    before = hs.p(".agent-sandbox").read_bytes()
    hs.p(".asb/git/2").chmod(0o555)
    st, out = hs.init("roles implementer=2")
    assert st != 0
    # T85: the error's text in the refusal, in place of mv's own line (changed in place)
    assert "moving implementer-2's old history .asb/git/2 to %s-2/git failed (Permission denied); nothing was written (.agent-sandbox unchanged)" % B in out
    assert hs.p(".agent-sandbox").read_bytes() == before
    assert hs.p(".asb/impl/2/old.txt").read_text() == "old2\n"
    assert not hs.p(B + "-2").exists()
    hs.p(".asb/git/2").chmod(0o755)
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    assert hs.p(B + "-2/tree/old.txt").read_text() == "old2\n"
    assert hs.p(B + "-2/git").is_dir()


def test_re_adding_an_instance_whose_old_sandbox_still_runs_with_its_clone_declared_refused_2_the_clone_where_it_was_no_backup_nothing_written_after_it_ends_the_run_goes_ahead(hs):
    """init-mounts.bats's, by name (#389)."""
    removed_then_readded(hs)  # removed while nothing runs; its clone left
    hs.running("implementer-2", policy="connect:%s\tread-write\t.agent-sandbox [connect:implementer-2]\n"
               "connect:%s\tread-write\t.agent-sandbox [connect:implementer-2]\n" % (hs.p(".asb/impl/2"), hs.p(".asb/git/2")))
    before = hs.snap()
    st, out = hs.init("roles implementer=2")
    assert st == 2
    assert ("\n  role 'implementer-2': .asb/impl/2 would be moved from under it (an instance added again; its old clone goes to .asb/backup/), .asb/git/2 would be moved from under it (an instance added again; its old clone goes to .asb/backup/) -- first: agent-sandbox --role implementer-2 --shutdown claude") in out
    assert "is added again" not in out
    assert not hs.p(".asb/backup").exists()
    assert hs.p(".asb/impl/2/.git").is_file()
    assert hs.p(".asb/git/2").is_dir()
    assert hs.snap() == before
    hs.stop()
    st, out = hs.init("roles implementer=2")
    assert st == 0
    assert "implementer-2 is added again" in out
    assert hs.p(B).is_dir()
