"""--init run again (T94, group 2): the counts, what a run adds and takes away, a purpose file
the model or the user changed, and what a file from an older model lacks. Each was a bats
test of tests/unit/init-rerun.bats or init-roles.bats that started the whole engine; #389,
#353, #355 and #267 are the issues they came from. In-process (init_harness)."""

import os
import re
import shutil

import pytest

from agent_sandbox.core import read_text
from dotfile_view import items
from init_harness import ROOT, Harness
from model_texts import Project, dot_view, has_section

APPLY = "    agent-sandbox --apply "


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


@pytest.fixture
def other(tmp_path, capfd):
    """A second project, for a first --init to compare a run again with."""
    (tmp_path / "other").mkdir()
    h = Harness(tmp_path / "other", capfd)
    yield h
    h.stop()


@pytest.fixture
def models(tmp_path):
    """A copy of the shipped models, the test's to change."""
    return shutil.copytree(os.path.join(ROOT, "models"), tmp_path / "models")


def ok(hs, words, **kw):
    """`--init WORDS`, exit 0: what it said."""
    st, out = hs.init(words, **kw)
    assert st == 0, out
    return out


def dot(hs):
    return read_text(hs.p(".agent-sandbox"))


def edit(hs, *changes, rel=".agent-sandbox"):
    """REL's text with each (PATTERN, NEW) of CHANGES made on its lines (re.M), each found."""
    text = read_text(hs.p(rel))
    for pattern, new in changes:
        text, n = re.subn(pattern, new, text, flags=re.M)
        assert n, "not in %s: %s" % (rel, pattern)
    hs.p(rel).write_text(text)
    return text


def append(path, text):
    with open(path, "a") as fh:
        fh.write(text)


def last(path):
    return read_text(path).splitlines()[-1]


def connects(hs, role):
    """The numbers N of the sections [connect:ROLE-N], in file order."""
    return [int(n) for n in re.findall(r"^\[connect:%s-([0-9]+)\]$" % role, dot(hs), re.M)]


def row(hs, handle):
    """How many rows the index has for HANDLE."""
    return len([x for x in read_text(hs.p(".asb/coord/COORDINATION.md")).splitlines() if x.startswith("| %s |" % handle)])


def drop_instance(hs, name):
    """NAME's sections out of the file, by hand."""
    out, on = [], False
    for x in dot(hs).splitlines(keepends=True):
        if re.match(r"(# )?\[", x):
            on = bool(re.match(r"(# )?\[[a-z]+:%s\]" % name, x))
        if not on:
            out.append(x)
    hs.p(".agent-sandbox").write_text("".join(out))


def same_tree(a, b, rel):
    """REL, a file or a directory with files alone, is the same in the projects A and B."""
    def files(hs):
        p = hs.p(rel)
        return {x.name: x.read_bytes() for x in p.iterdir()} if p.is_dir() else p.read_bytes()
    assert files(a) == files(b), rel


# ---- the counts ------------------------------------------------------------------------------

def test_the_counts_of_a_first_run(hs, other):
    """None given is one instance, 0 is none, N is 1 to N; a role set to 0 is nowhere in the
    file; an unknown role, a second Supervisor and a count that is no number are refused with
    nothing written."""
    ok(hs, "roles planner=0 implementer=3")
    assert (connects(hs, "planner"), connects(hs, "implementer"), connects(hs, "reviewer")) == ([], [1, 2, 3], [1])
    assert not re.search(r"planner-[0-9]*\]", dot(hs))
    for words, said in (("tester=1", "has no role 'tester' (it has: planner implementer reviewer supervisor gate setup)"),
                        ("supervisor=2", "0 or 1 for supervisor"), ("planner=x", "planner=x")):
        st, out = other.init("roles " + words)
        assert st != 0 and said in out, out
        assert not other.p(".agent-sandbox").exists()
    ok(other, "roles reviewer=0")
    assert connects(other, "planner") == [1] and "reviewer" not in dot(other)


def test_a_count_is_decimal_on_a_run_again(hs):
    """#389: 08, 010, 09 and 00 are 8, 10, 9 and none; a single role's 01 is 1, its 02 refused."""
    ok(hs, "roles implementer=2 --no-env")
    for given, n in (("08", 8), ("010", 10), ("09", 9), ("00", 0)):
        ok(hs, "roles implementer=" + given)
        assert sorted(connects(hs, "implementer")) == list(range(1, n + 1)), given
    assert not re.search(r"implementer-[0-9]*\]", dot(hs))
    st, out = hs.init("roles supervisor=02")
    assert st != 0 and "0 or 1 for supervisor" in out
    ok(hs, "roles supervisor=01")


# ---- what a run adds and takes away -----------------------------------------------------------

def test_more_instances_are_added_at_the_end_and_nothing_there_is_touched(hs):
    """The file as it was, then the new instance; its files, clone and one index row; a purpose
    file you changed stays. The same counts again add nothing."""
    ok(hs, "roles planner=1 implementer=1 reviewer=1")
    before = dot(hs)
    hs.p(".asb/roles/implementer-1.md").write_text("NOTES\n")
    out = ok(hs, "roles planner=1 implementer=2 reviewer=1")
    assert "added to .agent-sandbox: [connect:implementer-2]" in out
    assert "removed" not in out
    assert dot(hs).startswith(before) and connects(hs, "implementer") == [1, 2]
    assert read_text(hs.p(".asb/roles/implementer-1.md")) == "NOTES\n"
    assert hs.p(".asb/roles/implementer-2.md").is_file()
    assert hs.branch(".asb/impl/2") == "impl-2" and row(hs, "I2") == 1
    assert read_text(hs.p(".asb/.gitignore")) == "*\n"
    assert "nothing added to it" in ok(hs, "roles planner=1 implementer=2 reviewer=1")


def test_a_run_with_no_count_gives_and_takes_nothing(hs):
    """#389: a role with none, with a gap, with more than one: the file byte for byte, and the
    gap's purpose file left."""
    ok(hs, "roles planner=3 implementer=3 reviewer=0")
    drop_instance(hs, "implementer-2")
    assert connects(hs, "implementer") == [1, 3]
    before = hs.p(".agent-sandbox").read_bytes()
    out = ok(hs, "roles")
    assert hs.p(".agent-sandbox").read_bytes() == before
    assert "removed" not in out
    assert hs.p(".asb/roles/implementer-2.md").is_file() and hs.p(".asb/roles/planner-3.md").is_file()
    assert not hs.p(".asb/roles/reviewer-1.md").exists()


def test_a_count_fills_the_gaps_below_it(hs):
    """#389: implementer=4 over 1 and 3 adds 2 and 4, each whole and once."""
    ok(hs, "roles implementer=3 --no-env")
    drop_instance(hs, "implementer-2")
    for d in ("impl/2", "git/2"):
        shutil.rmtree(hs.p(".asb/" + d))
    hs.p(".asb/roles/implementer-2.md").unlink()
    out = ok(hs, "roles implementer=4")
    assert "added to .agent-sandbox: [connect:implementer-2] [serve:implementer-2] [connect:implementer-4] [serve:implementer-4]" in out
    assert sorted(connects(hs, "implementer")) == [1, 2, 3, 4]
    for n in range(1, 5):
        assert hs.p(".asb/roles/implementer-%d.md" % n).is_file()
        assert hs.branch(".asb/impl/%d" % n) == "impl-%d" % n and row(hs, "I%d" % n) == 1


def test_a_count_removes_the_instances_above_it(hs, other):
    """#389: their sections, purpose files, prompts, records and index rows go, each said;
    their clones, history, inboxes and data stay, said too. The result is what a first
    --init with the count writes."""
    ok(hs, "roles implementer=3 --no-env")
    out = ok(hs, "roles implementer=1")
    assert "removed from .agent-sandbox: [connect:implementer-2] [serve:implementer-2] [connect:implementer-3] [serve:implementer-3]" in out
    for x in ("removed .asb/roles/implementer-2.md", "removed .asb/serve/implementer-3.md", "removed from .asb/coord/COORDINATION.md: I2 I3", "--trust"):
        assert x in out, x
    left = next(x for x in out.splitlines() if "--init: removed implementer-2, implementer-3; left as they are" in x)
    assert ".asb/impl/2/ .asb/git/2/" in left and ".asb/coord/to/implementer-3.md" in left
    assert not re.search("implementer-[23]", dot(hs))
    for n in (2, 3):
        name = "implementer-%d" % n
        assert not hs.p(".asb/roles/%s.md" % name).exists() and not hs.p(".asb/serve/%s.md" % name).exists()
        assert name not in read_text(hs.p(".asb/init.sums")) and row(hs, "I%d" % n) == 0
        assert hs.branch(".asb/impl/%d" % n) == "impl-%d" % n and hs.p(".asb/git/%d" % n).is_dir()
        assert hs.p(".asb/coord/to/%s.md" % name).is_file()
        assert hs.p(".asb/coord/" + name).is_dir() and hs.p(".asb/handoff/" + name).is_dir()
    ok(other, "roles implementer=1 --no-env")
    for rel in (".agent-sandbox", ".asb/roles", ".asb/serve", ".asb/coord/COORDINATION.md"):
        same_tree(hs, other, rel)
    recorded = [sorted(x.split(" ")[2] for x in read_text(h.p(".asb/init.sums")).splitlines()) for h in (hs, other)]
    assert recorded[0] == recorded[1]


def test_a_role_set_to_0_goes_whole(hs, other):
    """#389: its instances, its glob sections and its start file; its data stays. The file is
    what a first --init without the role writes, and a run with no count leaves it so."""
    ok(hs, "roles reviewer=2 --no-env")
    out = ok(hs, "roles reviewer=0")
    assert ("removed from .agent-sandbox: [sandbox:reviewer-*] [connect:reviewer-*] [net:reviewer-*] [permissions:reviewer-*] [connect:reviewer-1] "
            "[serve:reviewer-1] [connect:reviewer-2] [serve:reviewer-2] [briefing:reviewer-*]") in out
    assert "removed .asb/start/reviewer.md" in out
    assert "reviewer" not in dot(hs) and "reviewer" not in read_text(hs.p(".asb/init.sums"))
    assert not hs.p(".asb/start/reviewer.md").exists() and hs.p(".asb/review/reviewer-2").is_dir()
    ok(other, "roles reviewer=0 --no-env")
    for rel in (".agent-sandbox", ".asb/roles", ".asb/start", ".asb/coord/COORDINATION.md"):
        same_tree(hs, other, rel)
    ok(hs, "roles")
    same_tree(hs, other, ".agent-sandbox")


def test_a_removed_section_goes_whatever_you_edited_and_a_changed_purpose_file_stays(hs):
    """#389: the section with your lines in it; the purpose file you changed is kept, and said."""
    ok(hs, "roles implementer=2")
    edit(hs, (r"^(\s*)\.asb/handoff/implementer-2/ = read-write$", r"\1.asb/handoff/implementer-2/ = read-only   # mine"),
         (r"^\[serve:implementer-2\].*$", r"\g<0>\nextra = line"))
    append(hs.p(".asb/roles/implementer-2.md"), "MINE\n")
    out = ok(hs, "roles implementer=1")
    assert "removed from .agent-sandbox: [connect:implementer-2] [conda:implementer-2] [serve:implementer-2]" in out
    assert "kept .asb/roles/implementer-2.md: changed since --init wrote it, and implementer-2 is removed" in out
    assert "removed .asb/roles/implementer-2.md" not in out and "removed .asb/serve/implementer-2.md" in out
    assert last(hs.p(".asb/roles/implementer-2.md")) == "MINE"
    assert not re.search("implementer-2|extra = line|# mine", dot(hs))


def test_a_removal_never_follows_a_link(hs):
    """#389: a link at a file to be removed, or at .asb/backup where a clone in the way would
    go, refuses with exit 2; nothing is changed, here or where the link leads."""
    ok(hs, "roles implementer=3")
    outside, elsewhere = hs.h / "outside", hs.h / "elsewhere"
    outside.write_text("SECRET\n")
    f = hs.p(".asb/roles/implementer-3.md")
    f.unlink()
    f.symlink_to(outside)
    before = hs.snap()
    st, out = hs.init("roles implementer=1")
    assert st == 2
    assert re.search(r"\.asb/roles/implementer-3\.md is a symbolic link.*nothing was written", out, re.S)
    assert hs.snap() == before and f.is_symlink() and outside.read_text() == "SECRET\n"
    f.unlink()
    ok(hs, "roles implementer=1")
    elsewhere.mkdir()
    hs.p(".asb/backup").symlink_to(elsewhere)
    before = hs.snap()
    st, out = hs.init("roles implementer=2")
    assert st == 2 and ".asb/backup is a symbolic link" in out
    assert hs.snap() == before and not list(elsewhere.iterdir()) and hs.p(".asb/git/2").is_dir()


# ---- a header is read as a launch reads it (#389) -----------------------------------------------

def test_a_spaced_header_of_yours_is_the_section(hs):
    ok(hs, "roles implementer=2")
    edit(hs, (r"^\[connect:implementer-2\]$", "  [ connect:implementer-2 ]"))
    out = ok(hs, "roles")
    assert "that your .agent-sandbox lacks" not in out and "nothing added to it" in out


def test_a_section_of_yours_ends_a_removed_one_and_a_spaced_header_is_removed_by_its_name(hs):
    ok(hs, "roles implementer=3")
    edit(hs, (r"^\[connect:implementer-3\]$", "  # my hosts\n  [allow]\n  example.org\n[ connect:implementer-3 ]"))
    out = ok(hs, "roles implementer=1")
    assert ("removed from .agent-sandbox: [connect:implementer-2] [conda:implementer-2] [serve:implementer-2] "
            "[connect:implementer-3] [conda:implementer-3] [serve:implementer-3]") in out
    kept = dot_view(dot(hs)).lines
    i = kept.index("# my hosts")
    assert kept[i:i + 3] == ["# my hosts", "[allow]", "example.org"]
    assert not re.search("implementer-[23]", dot(hs))


def test_an_instance_is_known_by_its_header_whatever_comment_follows(hs):
    """A comment added to a header, or taken from it, changes nothing: the live clone stays
    where it is, and a count still removes the instance."""
    ok(hs, "roles implementer=2 --no-env")
    edit(hs, (r"^\[connect:implementer-2\]$", "[connect:implementer-2]   # mine"), (r"^(\[serve:implementer-2\]) .*", r"\1"))
    hs.p(".asb/impl/2/notes").write_text("work\n")
    before = dot(hs)
    out = ok(hs, "roles implementer=2")
    assert "is added again" not in out and dot(hs) == before
    assert hs.p(".asb/impl/2/notes").read_text() == "work\n" and not hs.p(".asb/backup").exists()
    edit(hs, (r"^\[serve:implementer-2\]$", "[serve:implementer-2]  # mine too"))  # on every header it has
    before = dot(hs)
    ok(hs, "roles implementer=2")
    assert dot(hs) == before and not hs.p(".asb/backup").exists()
    out = ok(hs, "roles implementer=1")
    assert "removed from .agent-sandbox: [connect:implementer-2] [serve:implementer-2]" in out and "implementer-2" not in dot(hs)


# ---- the purpose files, their record, the migration offer ----------------------------------------

def test_a_purpose_file_nobody_changed_takes_the_models_text(hs, models):
    """It is said, and the approval asked for again; a changed one is kept, said too; one that
    is the model's already is not named. With no record a file is kept, even one with the
    model's old text."""
    ok(hs, "github", models=models)
    assert hs.p(".asb/init.sums").is_file()
    append(hs.p(".asb/roles/gh-triage.md"), "MINE\n")
    for r in ("gh-review", "gh-triage"):
        append(models / ("github/roles/%s.md" % r), "NEW LINE\n")
    out = ok(hs, "github", models=models)
    assert "updated .asb/roles/gh-review.md from model 'github'" in out and last(hs.p(".asb/roles/gh-review.md")) == "NEW LINE"
    assert "kept .asb/roles/gh-triage.md: changed since --init wrote it" in out and last(hs.p(".asb/roles/gh-triage.md")) == "MINE"
    assert ".asb/roles/gh-fix.md" not in out
    assert "  - agent-sandbox --trust            the review, then the approval" in out.splitlines()  # the offer's step 3 names --trust too
    append(models / "github/roles/gh-review.md", "NEWER\n")
    hs.p(".asb/init.sums").unlink()
    out = ok(hs, "github", models=models)
    assert "kept .asb/roles/gh-review.md" in out and last(hs.p(".asb/roles/gh-review.md")) == "NEW LINE"


def test_the_record_is_never_written_through_a_link_left_in_asb(hs):
    """The old fixed temporary name, init.sums.new, a link that leads outside: left as it is."""
    outside, link = hs.h / "outside", hs.p(".asb/init.sums.new")
    outside.write_text("KEEP\n")
    hs.p(".asb").mkdir()
    link.symlink_to(outside)
    ok(hs, "github")
    assert outside.read_text() == "KEEP\n" and link.is_symlink()
    sums = hs.p(".asb/init.sums")
    assert sums.is_file() and not sums.is_symlink() and re.search(r" \.asb/roles/gh-review\.md$", sums.read_text(), re.M)
    assert [x.name for x in hs.p(".asb").iterdir() if x.name.startswith("init.sums")] in (["init.sums", "init.sums.new"], ["init.sums.new", "init.sums"])


def test_a_changed_purpose_file_gets_the_migration_offer(hs, models):
    """#353: the model's text in .asb/migrate/, rendered for the instance, the addenda named, the
    steps. With an addendum there is no offer. The file removed, it takes the model's text and
    the copy goes. No addendum is ever touched."""
    words = "roles planner=0 reviewer=0"
    role, sup, mig = (hs.p(".asb/" + x) for x in ("roles/implementer-1.md", "roles/supervisor.md", "migrate/implementer-1.md"))
    ok(hs, words, models=models)
    for mine, src in ((role, "implementer"), (sup, "supervisor")):
        append(mine, "MINE\n")
        append(models / ("roles/roles/%s.md" % src), "NEW LINE\n")
    out = ok(hs, words, models=models)
    assert "kept .asb/roles/implementer-1.md: changed since --init wrote it, and model 'roles' has another text (to receive it, move your part into an addendum: below)" in out
    assert "--init: to keep receiving model 'roles''s text for a purpose file you changed, move this project's part of it into an addendum" in out
    said = out.splitlines()
    assert ("  .asb/roles/implementer-1.md: the model's current text is in .asb/migrate/implementer-1.md; the addendum: "
            ".asb/roles/implementer.addendum.md (every implementer) or .asb/roles/implementer-1.addendum.md (this one)") in said
    assert "  .asb/roles/supervisor.md: the model's current text is in .asb/migrate/supervisor.md; the addendum: .asb/roles/supervisor.addendum.md" in said
    assert "  2. remove the purpose file and run this --init again: it takes the model's text" in out
    assert last(mig) == "NEW LINE" and "`implementer-1`, called I1" in mig.read_text()
    assert last(role) == "MINE"
    ours = hs.p(".asb/roles/implementer.addendum.md")
    ours.write_text("OURS\n")
    out = ok(hs, words, models=models)
    assert ("kept .asb/roles/implementer-1.md: changed since --init wrote it, and model 'roles' has another text "
            "(remove the file and run --init again for the model's)") in out
    assert "the model's current text is in .asb/migrate/implementer-1.md" not in out
    role.unlink()
    ok(hs, words, models=models)
    assert last(role) == "NEW LINE" and not mig.exists() and ours.read_text() == "OURS\n"


def test_the_offer_for_a_role_the_launch_names_has_its_one_addendum(hs, models):
    ok(hs, "github", models=models)
    append(hs.p(".asb/roles/gh-triage.md"), "MINE\n")
    append(models / "github/roles/gh-triage.md", "NEW LINE\n")
    out = ok(hs, "github", models=models)
    assert ("  .asb/roles/gh-triage.md: the model's current text is in .asb/migrate/gh-triage.md; the addendum: "
            ".asb/roles/gh-triage.addendum.md") in out.splitlines()


# ---- what a file from an older model lacks: said with its --apply line, never written -------------

def lacking(out):
    """The --apply lines that OUT offers."""
    return [x for x in out.splitlines() if x.startswith(APPLY)]


ONE_LINE = ("agent-sandbox: --init: 1 line model 'roles' has now that your .agent-sandbox lacks -- --init does not write into an "
            "existing file; add it with:")


def test_lines_an_existing_section_lacks_are_said_one_apply_line_a_section(hs):
    out = ok(hs, "roles")
    assert "your .agent-sandbox lacks" not in out and "--apply line" not in out  # a new file
    edit(hs, (r"^\tstart = \.asb/start/gate\.md\b.*\n", ""), (r"^\tBash\(gh pr comment:\*\)\n", ""))
    before = hs.p(".agent-sandbox").read_bytes()
    out = ok(hs, "roles")
    assert hs.p(".agent-sandbox").read_bytes() == before
    said = out.splitlines()
    head = ("agent-sandbox: --init: 2 lines model 'roles' has now that your .agent-sandbox lacks -- --init does not write into an "
            "existing file; add them with:")
    assert sorted(lacking(out)) == [APPLY + "'[briefing:gate]' 'start = .asb/start/gate.md'", APPLY + "'[permissions:gate]' 'Bash(gh pr comment:*)'"]
    assert said.index(head) < said.index("Next, yours:")
    assert "  - the --apply lines above: what model 'roles' gained that your existing sections lack" in out


def test_a_common_section_the_file_lacks_is_said_and_one_with_another_value_is_yours(hs):
    """#355: [agent], which is written with a new file only."""
    assert "your .agent-sandbox lacks" not in ok(hs, "roles")
    edit(hs, (r"^\[agent\]\n(\t@owner.*\n)?.*\n", ""))
    assert not re.search(r"^\[agent\]", dot(hs), re.M)
    before = hs.p(".agent-sandbox").read_bytes()
    out = ok(hs, "roles")
    assert hs.p(".agent-sandbox").read_bytes() == before
    assert ONE_LINE in out.splitlines() and lacking(out) == [APPLY + "'[agent]' 'command = claude'"]
    append(hs.p(".agent-sandbox"), "[agent]\ncommand = codex --model x\n")
    out = ok(hs, "roles")
    assert "your .agent-sandbox lacks" not in out and "--apply line" not in out


def test_a_line_you_commented_out_or_gave_another_value_is_yours(hs):
    ok(hs, "roles")
    edit(hs, (r"^\tstart = \.asb/start/gate\.md\b.*$", "# start = .asb/start/gate.md"),
         (r"^\tstart = \.asb/start/supervisor\.md\b.*$", "start = other.md"),
         (r"^\tBash\(gh pr comment:\*\)$", "# Bash(gh pr comment:*)"))
    out = ok(hs, "roles")
    assert "nothing added to it" in out
    assert "your .agent-sandbox lacks" not in out and "--apply line" not in out


def test_only_the_model_that_is_run_is_reported(hs):
    """#267: on a file of two models. Added to a file that is there, the roles model's own
    [agent] is said, not written."""
    ok(hs, "github")
    out = ok(hs, "roles")
    assert ONE_LINE[:-len(" -- --init does not write into an existing file; add it with:")] in out
    assert lacking(out) == [APPLY + "'[agent]' 'command = claude'"] and not re.search(r"^\[agent\]$", dot(hs), re.M)
    edit(hs, (r"^\tfile = \.asb/roles/gh-fix\.md\b.*\n", ""), (r"^\tstart = \.asb/start/gate\.md\b.*\n", ""))
    append(hs.p(".agent-sandbox"), "[agent]\ncommand = claude\n")
    out = ok(hs, "roles")
    assert ONE_LINE in out.splitlines() and lacking(out) == [APPLY + "'[briefing:gate]' 'start = .asb/start/gate.md'"]
    assert "  - the --apply line above: what model 'roles' gained" in out
    assert lacking(ok(hs, "github")) == [APPLY + "'[briefing:gh-fix-*]' 'file = .asb/roles/gh-fix.md'"]


def test_a_file_from_before_the_effort_levels(hs):
    """It gets the [agent:...] sections it lacks, what was there as it was; a section you wrote
    gets its missing lines as one --apply line."""
    words = "roles planner=1 implementer=1 reviewer=1"
    ok(hs, words)
    text = "".join(x for x in re.split(r"(?m)^(?=\[)", dot(hs)) if not x.startswith("[agent:"))
    assert "effort = " not in text
    hs.p(".agent-sandbox").write_text(text + "[agent:gate]\ncommand = claude --model x\n")
    before = dot_view(dot(hs)).lines
    out = ok(hs, words)
    assert "added to .agent-sandbox: [agent:planner-*] [agent:implementer-*] [agent:reviewer-*] [agent:supervisor] [agent:setup]" in out
    assert dot_view(dot(hs)).lines[:len(before)] == before
    assert "effort = medium" in items(dot(hs), "agent:supervisor")
    assert APPLY + "'[agent:gate]' 'effort = low' 'auto-compact = off' 'context-plan = 85%' 'context-rescue = 25000'" in out.splitlines()


def test_a_roles_effort_of_none_is_yours_and_the_review_takes_it(hs):
    """effort = -, the agent's own level: a run again leaves the file as it is and says nothing."""
    words = "roles planner=1 implementer=1 reviewer=1"
    ok(hs, words)
    edit(hs, (r"^(\[agent:gate\]\n(?:\t@owner.*\n)?\s*effort) = .*", r"\1 = -"))
    assert items(dot(hs), "agent:gate")[0] == "effort = -"
    before = hs.p(".agent-sandbox").read_bytes()
    out = ok(hs, words)
    assert hs.p(".agent-sandbox").read_bytes() == before and "[agent:gate]" not in out
    said = Project(hs).review
    assert "[agent:gate] effort = -: the roles gate run at their agent's own effort level" in said and "not an effort level" not in said


def test_a_file_from_before_the_supervisors_watch(hs):
    """It gets [serve:supervisor], and says so."""
    words = "roles planner=1 implementer=1 reviewer=1"
    ok(hs, words)
    edit(hs, (r"^\[serve:supervisor\].*\n(\t.*\n)+", ""))
    assert not has_section(dot_view(dot(hs)), "serve:supervisor")
    out = ok(hs, words)
    assert "added to .agent-sandbox: [serve:supervisor]" in out
    assert Project(hs).section("serve:supervisor").lines == ["watch = .agent-sandbox"]  # no comment either
