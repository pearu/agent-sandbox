"""A running sandbox of the project, and --init again (T94, group 5; #389): the host's rename over a file, or its removal,
breaks a single-file mount of it in a sandbox that runs, so a run that would do either is refused before it writes, naming
each role, each file and what the role would lose, by what its keeper recorded. A run that does neither goes ahead. Each
was a bats test of tests/unit/init-mounts.bats that started the whole engine for every run. The sandboxes are faked
(Harness.running); real ones are tests/integration/init-running.bats'."""

import os
import shutil
import subprocess

import pytest

from agent_sandbox.core import path_slug
from init_harness import ROOT, Harness
from model_texts import says
from test_init_env import MSG, tree_of
from test_init_links import but_its_environment

HEAD = (MSG + "nothing was written: this run would replace or remove a file bound into a running sandbox, which a host write breaks for it. "
        "End each role below, then run --init again:\n")
OLD = " (started by an older asb, which records no binds: its declared files taken as bound)"
SUP, IMPL1, IMPL2 = (".asb/roles/%s.md" % x for x in ("supervisor", "implementer-1", "implementer-2"))
INDEX, TESTS = ".asb/coord/COORDINATION.md", ".asb/tests"
WRITABLE = "%s would become writable for it"
GONE = "%s would disappear for it"


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    h.models = h.h / "models"  # the shipped models, for a test to change
    shutil.copytree(os.path.join(ROOT, "models"), h.models)
    yield h
    h.stop()


def changed(hs, rel="roles/supervisor.md"):
    """The roles model's file REL has a line more."""
    with open(hs.models / "roles" / rel, "a") as fh:
        fh.write("NEW LINE\n")


def ran(hs, words="", *said):
    """`--init roles WORDS`, exit 0, with SAID in what it says."""
    st, out = hs.init("roles " + words, models=hs.models)
    assert st == 0, out
    says(out, *said)
    return out


def bound(hs, role, *binds, profile="claude", proj=None):
    """ROLE runs, with BINDS, `DIR MODE SELF PATH` each, PATH in the project."""
    recs = [(*x.split(" ", 3)[:3], str(hs.p(x.split(" ", 3)[3]))) for x in binds]
    return hs.running(role, profile=profile, proj=proj, binds=recs)


def declared(hs, role, *rels, record=None, mode="read-only"):
    """ROLE runs, and its policy declares RELS; with no record of its binds, but for RECORD."""
    return hs.running(role, "".join("connect:%s\t%s\tbuilt in, #222\n" % (hs.p(x), mode) for x in rels), binds=record)


def line(role, *why, note="", profile="claude"):
    return "  role '%s': %s%s -- first: agent-sandbox --role %s --shutdown %s\n" % (role, ", ".join(why), note, role, profile)


def refused(hs, words, *lines):
    """`--init roles WORDS` is refused, exit 2, by the roles of LINES and by nothing else, and changes nothing."""
    before, was = tree_of(hs.proj), hs.p(".agent-sandbox").stat().st_ino
    st, out = hs.init("roles " + words, models=hs.models)
    assert (st, but_its_environment(out)) == (2, HEAD + "".join(lines))
    assert tree_of(hs.proj) == before and hs.p(".agent-sandbox").stat().st_ino == was


def last(hs, rel):
    return hs.p(rel).read_text().splitlines()[-1]


# ---- a file replaced ----------------------------------------------------------------------------

def test_a_purpose_file_replaced_under_a_role_that_has_the_project_read_write(hs):
    ran(hs)
    changed(hs)
    # the file of the policy is bound too, and written in place: never a reason
    bound(hs, "supervisor", "rw ro y .agent-sandbox", "rw ro y " + SUP)
    refused(hs, "implementer=2", line("supervisor", WRITABLE % SUP))
    hs.stop()
    ran(hs, "implementer=2", "updated %s from model 'roles'\n" % SUP)
    assert last(hs, SUP) == "NEW LINE"


def test_a_role_that_has_the_project_read_only_sees_the_new_files(hs):
    ran(hs, "implementer=2")
    changed(hs)
    changed(hs, "roles/implementer.md")
    bound(hs, "implementer-1", "ro ro y .agent-sandbox", "ro ro y " + IMPL1)
    ran(hs, "implementer=1", "updated %s from model 'roles'\n" % IMPL1, "updated %s from model 'roles'\n" % SUP, "removed %s\n" % IMPL2)
    assert last(hs, IMPL1) == "NEW LINE"


def test_a_run_that_changes_nothing_bound_goes_ahead(hs):
    ran(hs)
    bound(hs, "supervisor", "rw ro y .agent-sandbox", "rw ro y " + SUP)
    was = hs.p(".agent-sandbox").stat().st_ino
    ran(hs, "implementer=2", "added to .agent-sandbox: [connect:implementer-2]")
    assert hs.p(".agent-sandbox").stat().st_ino == was


def test_a_role_whose_project_is_copy_on_write_keeps_its_own(hs):
    ran(hs, "implementer=2")
    changed(hs)
    bound(hs, "supervisor")  # no mount on a host file, so none recorded
    bound(hs, "implementer-2")
    ran(hs, "implementer=1", "updated %s from model 'roles'\n" % SUP, "removed %s\n" % IMPL2)


@pytest.mark.parametrize("bind, lost", [
    ("rw rw y", None), ("ro ro y", None),  # it writes the file before and after; it sees the new text
    ("ro rw y", "its read-write mount of %s would be replaced by the host's new file, read-only for it"),
    ("ro ro n", "its own copy over %s would be replaced by the host's new file"),
    ("rw rw n", "its own copy over %s would be replaced by the host's new file, writable for it"),
    ("- rw y", "its writes to %s would stop reaching the project's file (its mount keeps the file the host replaced)")])
def test_what_a_replace_does_by_the_mount_over_the_file(hs, bind, lost):
    ran(hs)
    changed(hs, "tests")
    bound(hs, "gate", "%s %s" % (bind, TESTS))
    if lost is None:
        ran(hs, "", "updated %s from model 'roles'\n" % TESTS)
    else:
        refused(hs, "", line("gate", lost % TESTS))


# ---- a file removed -----------------------------------------------------------------------------

def test_the_file_of_an_instance_above_the_count_and_a_line_for_each_role(hs):
    ran(hs, "implementer=2")
    bound(hs, "implementer-2", "ro ro y .agent-sandbox", "ro ro y " + IMPL2)
    refused(hs, "implementer=1", line("implementer-2", GONE % IMPL2))
    # and a role set to 0, under another profile; and one that has the project read-write
    bound(hs, "reviewer-1", "ro ro y .asb/roles/reviewer-1.md", profile="plain")
    bound(hs, "gate", "rw ro y .asb/roles/reviewer-1.md")
    changed(hs)
    bound(hs, "supervisor", "rw ro y " + SUP)
    refused(hs, "implementer=1 reviewer=0", line("gate", GONE % ".asb/roles/reviewer-1.md"), line("implementer-2", GONE % IMPL2),
            line("supervisor", WRITABLE % SUP), line("reviewer-1", GONE % ".asb/roles/reviewer-1.md", profile="plain"))


def test_a_purpose_file_of_yours_is_kept_so_nothing_bound_goes(hs):
    ran(hs, "implementer=2")
    with open(hs.p(IMPL2), "a") as fh:
        fh.write("MINE\n")
    bound(hs, "implementer-2", "ro ro y " + IMPL2)
    ran(hs, "implementer=1", "kept %s: changed since --init wrote it, and implementer-2 is removed" % IMPL2)
    assert last(hs, IMPL2) == "MINE"


def test_a_removal_under_a_project_copy_on_write(hs):
    ran(hs, "implementer=2")
    run = bound(hs, "implementer-2", "- rw y " + IMPL2)
    refused(hs, "implementer=1", line("implementer-2", "its writes to %s would stop reaching the project's file (its mount keeps the file the host removed)" % IMPL2))
    hs.stop(run)
    bound(hs, "implementer-2")  # read-only there, or a copy: nothing recorded
    ran(hs, "implementer=1", "removed %s\n" % IMPL2)


# ---- the files --init keeps for itself ----------------------------------------------------------

def test_the_index_the_sums_and_a_migration_copy(hs):
    ran(hs)
    with open(hs.p(SUP), "a") as fh:
        fh.write("MINE\n")
    changed(hs)
    ran(hs)  # the model's new text offered, as a copy
    copy, sums = ".asb/migrate/supervisor.md", hs.p(".asb/init.sums")
    assert last(hs, copy) == "NEW LINE"
    run = bound(hs, "supervisor", *("rw ro y " + x for x in (INDEX, ".asb/init.sums", copy)))
    was = sums.stat().st_ino
    ran(hs)  # nothing changes, and the same text is no write
    assert sums.stat().st_ino == was
    refused(hs, "implementer=2", line("supervisor", WRITABLE % INDEX, WRITABLE % ".asb/init.sums"))
    changed(hs)
    refused(hs, "", line("supervisor", WRITABLE % copy))
    hs.p(SUP).unlink()  # the offer taken: the next run writes the model's text, and drops the copy
    refused(hs, "", line("supervisor", WRITABLE % ".asb/init.sums", GONE % copy))
    hs.stop(run)
    ran(hs)
    assert not hs.p(copy).exists()


def test_a_row_that_goes_from_the_index(hs):
    ran(hs, "implementer=2")
    bound(hs, "supervisor", "rw ro y " + INDEX)
    refused(hs, "implementer=1", line("supervisor", WRITABLE % INDEX))


# ---- a sandbox with no record of its binds ------------------------------------------------------

def test_a_sandbox_an_older_asb_started(hs):
    ran(hs, "implementer=2")
    changed(hs)
    changed(hs, "roles/implementer.md")
    # read-only by its file, but a --connect of its launch is in no record
    two = [declared(hs, "supervisor", SUP), declared(hs, "implementer-1", IMPL1)]
    may = "%s may become writable for it"
    refused(hs, "implementer=2", line("implementer-1", may % IMPL1, note=OLD), line("supervisor", may % SUP, note=OLD))
    hs.stop(*two)
    declared(hs, "implementer-2", IMPL2)
    refused(hs, "implementer=1", line("implementer-2", GONE % IMPL2, note=OLD))
    hs.stop()
    ran(hs, "implementer=1")
    assert last(hs, IMPL1) == "NEW LINE"


def test_a_sandbox_whose_launch_could_not_record_its_mounts(hs):
    ran(hs)
    changed(hs)
    declared(hs, "supervisor", SUP)
    (hs.home / ".local/state/agent-sandbox/claude" / path_slug(str(hs.proj)) / "supervisor/keeper/binds.unread").write_text("")
    refused(hs, "", line("supervisor", SUP + " may become writable for it",
                         note=" (its mounts could not be recorded at its launch: its declared files taken as bound)"))


def test_a_sandbox_with_a_record_is_not_read_by_its_declarations(hs):
    ran(hs)
    changed(hs)
    declared(hs, "supervisor", SUP, record=())
    ran(hs, "", "updated %s from model 'roles'\n" % SUP)


# ---- an instance added again: its old clone is moved --------------------------------------------

@pytest.fixture
def again(hs):
    """The project with implementer-2 removed, its clone left."""
    ran(hs, "implementer=2")
    ran(hs, "implementer=1")
    assert hs.p(".asb/git/2").is_dir() and hs.p(".asb/impl/2").is_dir()
    return hs


def test_the_refusal_comes_before_the_old_clone_is_moved(again):
    changed(again)
    bound(again, "supervisor", "rw ro y " + SUP)
    refused(again, "implementer=2", line("supervisor", WRITABLE % SUP))


def test_a_file_of_the_old_clone_that_is_bound(again):
    again.p(".asb/impl/2/notes.md").write_text("work\n")
    bound(again, "reviewer-1", "ro ro y .asb/impl/2/notes.md")
    refused(again, "implementer=2", line("reviewer-1", GONE % ".asb/impl/2/notes.md"))


def test_the_old_clone_moves_inside_a_mount_around_it_and_one_that_is_gone_is_nobodys(again):
    declared(again, "supervisor", ".asb/impl", ".asb/git", record=())
    ran(again, "implementer=2", "implementer-2 is added again")
    ran(again, "implementer=1")
    shutil.rmtree(again.p(".asb/impl/2"))
    shutil.rmtree(again.p(".asb/git/2"))
    declared(again, "implementer-2", ".asb/impl/2", ".asb/git/2", record=(), mode="read-write")
    ran(again, "implementer=2", "cloned for implementer-2: ")


def test_the_old_clone_is_a_running_sandboxs_project(again):
    clone, sibling = again.p(".asb/impl/2"), again.p(".asb/impl/20")
    sibling.mkdir()
    bound(again, "default", proj=str(sibling))  # its name begins as the clone's
    run = bound(again, "default", proj=str(clone))
    refused(again, "implementer=2", "  role 'default' of the project %s: .asb/impl/2 would be moved from under it (its project; an instance added again, "
            "its old clone goes to .asb/backup/) -- first: cd %s && agent-sandbox --role default --shutdown claude\n" % (clone, clone))
    again.stop(run)
    ran(again, "implementer=2", "implementer-2 is added again")


# ---- another project's sandbox ------------------------------------------------------------------

def test_another_projects_path_is_quoted_whole(hs):
    ran(hs)
    changed(hs)
    other = "%s/odd\nname it's $HOME" % hs.h
    os.mkdir(other)
    bound(hs, "default", "rw ro y " + SUP, proj=other)
    q = "$'%s/odd\\nname it\\'s $HOME'" % hs.h
    refused(hs, "", "  role 'default' of the project %s: %s -- first: cd %s && agent-sandbox --role default --shutdown claude\n" % (q, WRITABLE % SUP, q))
    r = subprocess.run(["bash", "-c", "cd %s && pwd" % q], stdout=subprocess.PIPE, check=True)
    assert r.stdout.decode() == other + "\n"
