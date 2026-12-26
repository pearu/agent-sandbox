"""What --init writes through, and into (T94, group 5; #389): a role with the project read-write can leave a symbolic link,
or another kind of thing, where --init makes a path, or a line in .agent-sandbox that names one outside; and the file is
written in place, so that a running sandbox's bind of it holds. Each was a bats test of tests/unit/init-paths.bats or
init-mounts.bats that started the whole engine for every run. The kept one of .agent-sandbox as a link is there still."""

import os
import re
import shlex
import stat
import subprocess

import pytest

from init_harness import Harness
from model_texts import says
from test_init_env import MSG, Conda, tree_of

STAYS = "what --init makes under .asb/ stays as it made it"
LEFT = "(a role with the project read-write can leave one; one you made is refused too). Remove the link (rm removes the link, not what it points to)"
LINK = "%s is a symbolic link, where --init makes a %s: " + STAYS + ", and is never written through a link " + LEFT + " and run --init again, which makes the %s anew; nothing was written"
DECLARED = ("%s is a symbolic link, a path .agent-sandbox declares under .asb/, and --init never writes through a link there " + LEFT
            + ", put what you want there -- or nothing, and --init makes an empty file -- and run --init again; nothing was written")
NOT_DIR = "%s is not a directory, which --init makes there: " + STAYS + ". Move it away and run --init again; nothing was written"


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def ran(hs, words, env=None):
    """`--init WORDS`, exit 0: what it said."""
    st, out = hs.init(words, env)
    assert st == 0, out
    return out


def but_its_environment(out):
    """OUT, what a run said, but the line that says first which environment the file has."""
    return re.sub(r"\A%sthe environment from \.agent-sandbox's model '[a-z]+' lines: [^\n]*\n" % MSG, "", out)


def refused(hs, words, why, env=None):
    """`--init WORDS` says WHY and nothing else, exit 2, and changes nothing in the project."""
    before, df = tree_of(hs.proj), hs.p(".agent-sandbox")
    was = df.stat().st_ino if df.exists() else None
    st, out = hs.init(words, env)
    assert (st, but_its_environment(out)) == (2, MSG + why + "\n")
    assert tree_of(hs.proj) == before and (df.stat().st_ino if df.exists() else None) == was


def planted(hs, rel, target):
    """A link to TARGET at the project's REL, in place of what is there."""
    p = hs.p(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.symlink_to(target)


def outside(hs, name="out"):
    """An empty directory outside the project."""
    d = hs.h / name
    d.mkdir()
    return d


# ---- a link, or another kind, at a path --init makes --------------------------------------------

@pytest.mark.parametrize("rel, words", [(".asb/impl", "roles implementer=2 --env dev"), (".asb/git", "roles --env dev")])
def test_a_link_where_the_clones_go_stops_a_first_run(hs, rel, words):
    conda, out = Conda(hs), outside(hs)
    planted(hs, rel, out)
    refused(hs, words, LINK % (rel, "directory", "directory"), conda.vars)
    assert os.listdir(out) == [] and conda.asked() == []


def test_a_dangling_link_at_a_clones_environment_is_not_built_through(hs):
    conda = Conda(hs)
    ran(hs, "roles --no-env")
    planted(hs, ".asb/impl/1/.env", hs.h / "nowhere")
    refused(hs, "roles --env dev", LINK % (".asb/impl/1/.env", "directory", "directory"), conda.vars)
    assert not (hs.h / "nowhere").exists() and conda.asked() == []


def test_a_link_on_the_way_to_an_environment_under_asb(hs):
    out = outside(hs)
    planted(hs, ".asb/envs", out)
    refused(hs, "github --env .asb/envs/x", LINK % (".asb/envs", "directory", "directory"))
    assert os.listdir(out) == []
    hs.p(".asb/envs").unlink()
    ran(hs, "github --env .asb/envs/x")
    assert hs.p(".asb/envs/x").is_dir() and not hs.p(".asb/envs").is_symlink()


# PATH, what is planted there, what --init makes there
AT = [(".asb", "dir", "directory"), (".asb/roles", "dir", "directory"), (".asb/coord/to", "dir", "directory"), (".asb/migrate", "dir", "directory"),
      (".asb/plan/planner-1", "dangling", "directory"), (".asb/impl/1", "plain", "directory"), (".asb/roles/planner-1.md", "file", "file"),
      (".asb/roles/reviewer-1.md", "dangling", "file"), (".asb/migrate/reviewer-1.md", "file", "file"), (".asb/.gitignore", "dangling", "file"),
      (".asb/init.sums", "dangling", "file"), (".asb/init.models", "dangling", None), (".asb/coord/COORDINATION.md", "file", "file"),
      (".asb/coord/to/reviewer-1.md", "dangling", "file"), (".asb/serve/planner-1.md", "file", "file"), (".asb/start/planner.md", "dangling", "file"),
      (".asb/bin/inbox-wait", "file", "file"), (".asb/tests", "dangling", "file"), (".asb/impl/1/.git", "file", "file")]


def test_each_path_init_makes_is_looked_at_before_anything_is_written(hs):
    ran(hs, "roles")
    out, file = outside(hs), hs.h / "out-file"
    file.write_text("outside\n")
    for rel, kind, makes in AT:
        p, aside = hs.p(rel), hs.h / "aside"
        there = os.path.lexists(p)
        if there:
            p.rename(aside)
        if kind == "plain":
            p.write_text("x\n")
        else:
            planted(hs, rel, {"dir": out, "file": file, "dangling": hs.h / "nowhere"}[kind])
        if makes is None:  # the record is read first, and refused there
            why = rel + " is a symbolic link, and --init does not read or write through one: replace it with a regular file, or remove it, and run --init again; nothing was written"
        else:
            why = NOT_DIR % rel if kind == "plain" else LINK % (rel, makes, makes)
        # a run that would add sections, a purpose file, a clone and a row of the index
        refused(hs, "roles implementer=2", why)
        assert file.read_text() == "outside\n" and os.listdir(out) == [] and not (hs.h / "nowhere").exists(), rel
        p.unlink()
        if there:
            aside.rename(p)
    ran(hs, "roles implementer=2")  # and with nothing in the way it runs


def test_the_migration_copies_go_through_no_link(hs):
    ran(hs, "roles")
    mig = outside(hs)
    names = ["implementer-1.md", "planner-1.md"]  # as --init's copies are named
    for n in names:
        (mig / n).write_text("mine\n")
    planted(hs, ".asb/migrate", mig)
    for change in (False, True):  # a copy to remove; one to write
        if change:
            with open(hs.p(".asb/roles/implementer-1.md"), "a") as fh:
                fh.write("changed\n")
        refused(hs, "roles", LINK % (".asb/migrate", "directory", "directory"))
        assert sorted(os.listdir(mig)) == names and all((mig / n).read_text() == "mine\n" for n in names)


# ---- the paths the file declares ----------------------------------------------------------------

def declare(hs, *items):
    with open(hs.p(".agent-sandbox"), "a") as fh:
        fh.writelines(x + "\n" for x in items)


def test_a_declared_path_with_two_dots_is_refused_and_made_nowhere(hs):
    ran(hs, "github")
    plain = hs.p(".agent-sandbox").read_text()
    # as a sandbox with the project read-write can add them; ../.. from .asb/ is outside
    declare(hs, "[connect:gh-*]", ".asb/../../escape-dir/ = read-only", ".asb/../../escape-file = read-only")
    refused(hs, "github", ".agent-sandbox declares a path under .asb/ with '..' in it: '.asb/../../escape-dir/ = read-only'. --init makes the paths the "
            "file declares under .asb/, and only there: remove the line, or write the path without '..', and run --init again; nothing was written")
    assert not (hs.h / "escape-dir").exists() and not (hs.h / "escape-file").exists()
    hs.p(".agent-sandbox").write_text(plain)
    declare(hs, "[connect:gh-*]", ".asb/x..y/ = read-only")  # two dots in a name are not `..`
    ran(hs, "github")
    assert hs.p(".asb/x..y").is_dir()


def test_a_declared_path_and_what_is_there(hs):
    ran(hs, "roles")
    hs.p(".asb/notes").mkdir()
    hs.p(".asb/notes/keep").write_text("mine\n")
    declare(hs, ".asb/notes = read-only")
    ran(hs, "roles")  # without a `/`, whatever is there stays, a directory too
    assert os.listdir(hs.p(".asb/notes")) == ["keep"] and hs.p(".asb/notes/keep").read_text() == "mine\n"
    before = hs.p(".agent-sandbox").read_text()
    hs.p(".asb/x").write_text("mine\n")
    declare(hs, ".asb/x/ = read-only")
    refused(hs, "roles", NOT_DIR % ".asb/x")
    hs.p(".agent-sandbox").write_text(before)
    hs.p(".asb/notes/keep").unlink()
    hs.p(".asb/notes").rmdir()
    planted(hs, ".asb/notes", hs.h / "elsewhere")
    refused(hs, "roles", DECLARED % ".asb/notes")
    assert not (hs.h / "elsewhere").exists()


def test_a_file_in_place_of_a_directory_the_model_declares(hs):
    ran(hs, "roles")
    hs.p(".asb/plan/planner-1").rmdir()
    hs.p(".asb/plan/planner-1").write_text("x\n")
    refused(hs, "roles implementer=2", NOT_DIR % ".asb/plan/planner-1")


# ---- what changes while --init runs -------------------------------------------------------------

def at_the_clone(hs, act):
    """git, which does the shell command ACT once it has made a clone."""
    git = hs.bin / "git"
    git.write_text('#!/bin/sh\n/usr/bin/git "$@" || exit\ncase " $* " in *" clone "*) %s ;; esac\n' % act)
    git.chmod(0o755)


def test_the_declared_paths_made_are_the_ones_checked(hs):
    ran(hs, "roles")
    at_the_clone(hs, "echo '.asb/../../escape-dir/ = read-only' >>%s" % shlex.quote(str(hs.p(".agent-sandbox"))))
    says(ran(hs, "roles implementer=2"), "cloned for implementer-2")
    assert hs.p(".agent-sandbox").read_text().endswith(".asb/../../escape-dir/ = read-only\n")  # it was swapped in
    assert not (hs.h / "escape-dir").exists()


def test_a_link_that_appears_at_the_index_while_it_runs_stops_the_run(hs):
    ran(hs, "roles")
    out, idx = hs.h / "out-file", hs.p(".asb/coord/COORDINATION.md")
    out.write_text("outside\n")
    at_the_clone(hs, "ln -sfn %s %s" % (shlex.quote(str(out)), shlex.quote(str(idx))))
    st, said = hs.init("roles implementer=2")
    assert st == 2
    says(said, "cloned for implementer-2")
    assert said.endswith("\n" + MSG + ".asb/coord/COORDINATION.md became a symbolic link while --init ran: stopped before writing "
                         ".asb/coord/COORDINATION.md; remove the link and run --init again\n")
    assert out.read_text() == "outside\n" and idx.is_symlink()


# ---- .agent-sandbox is written in place ---------------------------------------------------------

def test_the_file_is_written_in_place_its_inode_and_mode_kept(hs):
    conda, df = Conda(hs), hs.p(".agent-sandbox")
    ran(hs, "roles --no-env")
    df.chmod(0o640)
    was = df.stat().st_ino
    for words, said in (("roles implementer=2 --no-env", "added to .agent-sandbox: [connect:implementer-2]"),
                        ("roles implementer=1 --no-env", "removed from .agent-sandbox: [connect:implementer-2]"),
                        ("roles --env dev", "added to .agent-sandbox, for --env dev")):
        text = df.read_text()
        says(ran(hs, words, conda.vars), said)
        assert df.read_text() != text
        assert (df.stat().st_ino, stat.S_IMODE(df.stat().st_mode)) == (was, 0o640)
        assert ("[connect:implementer-2]" in df.read_text()) == ("implementer=2" in words)
        assert [x for x in os.listdir(hs.proj) if x.startswith(".agent-sandbox")] == [".agent-sandbox"]


@pytest.mark.skipif(os.getuid() == 0, reason="root writes a file of mode 444")
def test_a_file_that_may_not_be_written(hs):
    ran(hs, "roles")
    df = hs.p(".agent-sandbox")
    df.chmod(0o444)
    before, was = tree_of(hs.proj), df.stat().st_ino
    st, out = hs.init("roles implementer=2")
    assert st == 1 and out.endswith("\n" + MSG + "%s: Permission denied; nothing was written -- put that right and run --init again\n" % df)
    assert tree_of(hs.proj) == before and df.stat().st_ino == was


def test_another_name_of_the_file_is_said_with_what_finds_it(hs):
    df, other = hs.p(".agent-sandbox"), hs.h / "other-name"
    ran(hs, "roles")
    assert "hard link" not in ran(hs, "roles implementer=2")
    os.link(df, other)
    at = subprocess.run(["stat", "-c", "%m", "--", str(df)], stdout=subprocess.PIPE, check=True).stdout.decode().rstrip("\n")
    says(ran(hs, "roles implementer=3"), "agent-sandbox: warning — %s has 1 other name(s) (a hard link): written in place, each shows the new text too, and "
         "anyone who can write one of them can change this file. asb cannot tell where they are; this lists them: find %s -xdev -samefile %s 2>/dev/null\n" % (
             df, shlex.quote(at), shlex.quote(str(df))))
    assert "[connect:implementer-3]" in other.read_text()
