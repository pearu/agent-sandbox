"""What --init writes from a model beside its purpose files' words (T94, group 1): each
role's sections and their keys, the files and directories, what the engine's review and
--check say of them, and what a run again keeps and says of a file from an older model.
Each was a bats test of tests/unit/init-roles.bats, init-models.bats or init-conda.bats. A
rendering several tests read is made once (the fixtures); a test that edits the project
or runs --init again has its own (new)."""

import os
import re
import shutil
import subprocess

import pytest

from init_harness import ROOT
from model_texts import (ONE, PROTOCOL, ROLES, TWO, Project, Text, has_lines, has_section, lacks, says,
                         section, tree, values, without, wrapped)

INSTANCES = ("planner-*", "implementer-*", "reviewer-*")
SINGLES = ("supervisor", "gate")


@pytest.fixture(scope="module")
def full(tmp_path_factory):
    """The roles model, two Planners and two Implementers, no environment."""
    return Project.rendered(tmp_path_factory.mktemp("full"), "roles planner=2 implementer=2 reviewer=1 --no-env")


@pytest.fixture(scope="module")
def one(tmp_path_factory):
    return Project.rendered(tmp_path_factory.mktemp("one"), ONE)


@pytest.fixture(scope="module")
def two(tmp_path_factory):
    return Project.rendered(tmp_path_factory.mktemp("two"), TWO)


@pytest.fixture(scope="module")
def every(tmp_path_factory):
    """Every shipped model, in one project."""
    return Project.rendered(tmp_path_factory.mktemp("every"), "roles", "github", "market")


@pytest.fixture(scope="module")
def github(tmp_path_factory):
    return Project.rendered(tmp_path_factory.mktemp("github"), "github")


@pytest.fixture
def new(tmp_path):
    """A project of the test's own."""
    return lambda *runs, env=None: Project.rendered(tmp_path, *runs, env=env)


def git(proj, *args):
    return subprocess.run(["git", *args], cwd=proj, capture_output=True, text=True, check=True).stdout.strip()


def apply_line(said, head, *items):
    """SAID has the --apply line that adds ITEMS to [HEAD]."""
    has_lines(Text(said, "what --init said"), "    agent-sandbox --apply '[%s]' %s" % (head, " ".join("'%s'" % x for x in items)))


# ---- the roles model ----

def test_every_instances_sections_files_and_clones(full):
    """Every instance's sections, purpose files, clones and directories, the index and
    .asb/.gitignore; nothing approved."""
    says(full.said, "--trust", "--check --role NAME")
    for s in ("connect:planner-1", "connect:planner-2", "briefing:planner-*", "connect:implementer-1",
              "connect:implementer-2", "connect:reviewer-1", "connect:supervisor", "net:supervisor", "briefing:supervisor"):
        assert has_section(full.dot, s), s
    # every placeholder substituted, but a glob section's {role}, the launch's (#456, #485)
    assert full.dot.with_text("{") == [
        "context = .asb/coord/{role}/context # how full its context is: S reads it, and watches .level",
        "asking = .asb/coord/{role}/asking # there once it asks the user in its pane: S reads it"] * 3
    lacks(full.dot, "conda:implementer-1")  # no --env: no conda section (T83(b))
    assert full.dot.matching(r"^\.asb/impl/2/ = read-write")
    # purpose files, one per instance, named and handled
    says(full.role("implementer-2").lines[0], "`implementer-2`, called I2")
    says(full.role("implementer-2"), "`.asb/impl/2/`")
    says(full.role("supervisor").lines[0], "called S")
    # a clone per Implementer: its tree, its history apart, its branch, main's objects shared
    says(full.text(".asb/impl/1/.git"), "gitdir: %s/.asb/git/1" % full.proj)
    assert git(full.p(".asb/impl/2"), "branch", "--show-current") == "impl-2"
    says(full.text(".asb/git/1/objects/info/alternates"), "%s/./.git/objects" % full.proj)
    assert git(full.proj, "config", "-f", ".asb/git/1/config", "user.name") == "tester"  # your identity, for commits inside
    # every declared .asb/ path exists; a role's messages are in a directory, for Write's temp+rename
    for d in ("review/reviewer-1", "plan/planner-2", "scratch", "coord/planner-1"):
        assert full.p(".asb/" + d).is_dir(), d
    index = full.text(".asb/coord/COORDINATION.md")
    has_lines(index, "| I1 | implementer-1 | .asb/coord/implementer-1/messages.md | .asb/handoff/implementer-1/, .asb/impl/1/, .asb/git/1/ |")
    assert index.matching(r"^\| S \| supervisor \| \.asb/coord/supervisor/messages\.md \|")
    lacks(full.text(".agent-sandbox"), ".asb/coord/COORDINATION.md")  # --init keeps the index
    # .asb/ kept out of git by its own .gitignore, and not by the repository's exclude
    assert full.text(".asb/.gitignore").lines == ["*"]
    assert git(full.proj, "status", "--porcelain", "--untracked-files=all", "--", ".asb") == ""
    exclude = full.p(".git/info/exclude")
    assert not exclude.exists() or ".asb" not in exclude.read_text()
    assert not (full.hs.home / ".config/agent-sandbox/trust").exists()  # it approves nothing


def test_the_gate_publishes_and_the_supervisor_does_not(one):
    """[ssh:gate] commented out with its --apply line, the Gate's network, no
    [ssh:supervisor] (#274)."""
    at = one.dot.lines.index("[ssh:gate]")
    says("\n".join(one.dot.lines[at + 1:at + 3]), "#   asb --apply '[ssh:gate]' github.com")
    assert not one.dot.matching(r"^github\.com")
    lacks(one.text(".agent-sandbox"), "[ssh:supervisor]")
    # the Supervisor's network is the common block's: it reads, and publishes nothing
    net = one.section("net:supervisor")
    has_lines(net, "retrieve-only = on", "git = refuse")
    assert "retrieve-only = off" not in net.lines
    assert len(one.dot.matching(r"^\[net:supervisor\]")) == 1
    # the Gate's: strict, writes allowed, git allowed; main and its history read-only
    has_lines(one.section("net:gate"), "mode = strict", "retrieve-only = off", "git = allow")
    connect = one.section("connect:gate")
    for x in (r"project = read-only .*", r"\./\.git/ = read-only .*", r"gh = read-only .*", r"\.asb/coord/gate/ = read-write .*"):
        assert connect.matching("^%s$" % x), x
    has_lines(one.section("briefing:gate"), "file = .asb/roles/gate.md")
    gate = one.role("gate")
    says(gate.lines[0], "called G: the Gate of")
    # the push by URL, two calls: the URL read on its own (read-only), then pushed to as written
    says(gate.flat, "in two calls: read `origin`'s URL with `git config --get remote.origin.url` (read-only, so it needs no rule), then run `git push URL BRANCH` with that URL written out.")
    lacks(gate, "git remote get-url")
    says(gate, "asb --apply '[ssh:gate]' HOST")
    has_lines(gate, "  approves it, S restarts this role, which applies it.")
    lacks(one.role("supervisor"), "publish -- push the branch")
    has_lines(one.text(".asb/coord/COORDINATION.md"), "| G | gate | .asb/coord/gate/messages.md | - |")


def test_an_inbox_per_role_and_the_watcher(two):
    """An inbox per role under .asb/coord/to/, only the Supervisor's to write; the watcher
    shipped executable (#274)."""
    for r in ("planner-1", "planner-2", "implementer-1", "reviewer-1", "gate"):
        assert two.p(".asb/coord/to/%s.md" % r).read_bytes() == b"", r
    assert not two.p(".asb/coord/to/supervisor.md").exists() and not two.p(".asb/coord/to/setup.md").exists()
    assert not two.p(".asb/coord/planner-1/alive").exists()  # the watcher makes it
    # the Supervisor alone writes the inboxes; every other role reads them with .asb/coord/
    assert len(two.dot.matching(r"^\.asb/coord/to/ = read-write")) == 1
    assert two.section("connect:supervisor").matching(r"^\.asb/coord/to/ = read-write")
    lacks(two.text(".agent-sandbox"), "#@")
    has_lines(two.text(".asb/coord/COORDINATION.md"), "| S | supervisor | .asb/coord/supervisor/messages.md | .asb/coord/to/ |")
    # the watcher, and the rules that run it without a prompt, for every role
    wait = two.p(".asb/bin/inbox-wait")
    assert os.access(wait, os.X_OK)
    assert wait.read_bytes() == (ROLES / "bin/inbox-wait").read_bytes()
    for r in INSTANCES + SINGLES:
        has_lines(two.section("permissions:" + r), "Bash(.asb/bin/inbox-wait:*)")
    at = two.dot.lines.index("[permissions:gate]                # the verbs it executes, each from an approved message")
    assert "Bash(git push:*)" in two.dot.lines[at:at + 7]
    # the purpose files arm it, with the role's own inbox and alive file
    has_lines(two.role("planner-2"),
              ".asb/bin/inbox-wait -s .asb/coord/planner-2/inbox-wait.state \\",
              "  -a .asb/coord/planner-2/alive .asb/coord/to/planner-2.md")
    # the closing line comes with the done N write, never before
    for r in ("planner-1", "implementer-1", "reviewer-1", "gate"):
        says(" ".join(two.role(r).lines), '**Closing line.** "done; in my file; S has it" is said once, in the reply in which you append `done N` to your messages, and never before: a reply with work still pending (a suite running, a section unwritten) ends by naming what is pending and what follows.')
    has_lines(two.role("supervisor"),
              ".asb/bin/inbox-wait -f -1 -d 2 -i '^ack [0-9]+$' \\",
              "  -s .asb/coord/supervisor/inbox-wait.state \\",
              "  -a .asb/coord/supervisor/alive -n SUMMARY 'TEXT' .agent-sandbox \\")


def test_a_run_again_keeps_inboxes_and_a_changed_watcher(new):
    """An inbox with messages and a changed watcher are kept; a missing inbox is made again
    (#274)."""
    p = new(TWO)
    p.p(".asb/coord/to/planner-1.md").write_text("## 1\nread P1\n")
    p.p(".asb/bin/inbox-wait").write_text("#!/bin/sh\nexit 0\n")
    p.p(".asb/coord/to/reviewer-1.md").unlink()
    says(p.again(TWO), "kept .asb/bin/inbox-wait: changed since --init wrote it")
    assert p.p(".asb/coord/to/planner-1.md").read_text() == "## 1\nread P1\n"
    assert p.p(".asb/coord/to/reviewer-1.md").is_file()
    assert p.p(".asb/bin/inbox-wait").read_text() == "#!/bin/sh\nexit 0\n"


def test_the_review_names_each_permission_rule(one):
    """The written file passes the review: each [permissions] rule named, the Gate's too
    (#274)."""
    says(one.review,
         "[permissions:gate] Bash(git push:*): a permission rule the agent gets without asking you, for the roles gate",
         "[permissions:planner-*] Bash(.asb/bin/inbox-wait:*): a permission rule")
    lacks(one.review, "bad rule", "set twice")


def test_a_serve_section_per_served_role(two):
    """A [serve:ROLE] per Planner, Implementer and Reviewer, with its prompt file; the Gate's
    and the Supervisor's watch only; none for setup; what the review and --check say of them
    (#277)."""
    for r in ("planner-1", "planner-2", "implementer-1", "reviewer-1"):
        assert two.section("serve:" + r).lines == ["watch = .asb/coord/to/%s.md" % r, "prompt = .asb/serve/%s.md" % r]
        assert two.p(".asb/serve/%s.md" % r).read_bytes() == (ROLES / "serve" / (r[:-2] + ".md")).read_bytes()
        says(two.role(r), "Under `--serve` (no terminal) each message is a turn of your own")
    has_lines(two.dot,
              "[serve:implementer-1]           # no terminal: asb --role implementer-1 --serve",
              # the Supervisor: watch alone, its watcher's first file -- its watcher enforced (T43)
              "[serve:supervisor]                # watch only: the watcher is enforced; the Supervisor is never served")
    lacks(two.text(".agent-sandbox"), "[serve:setup]")
    assert two.section("serve:supervisor").lines == ["watch = .agent-sandbox"]
    # the Gate: watch alone -- its watcher enforced, never served
    assert two.section("serve:gate").lines == ["watch = .asb/coord/to/gate.md"]
    for r in ("supervisor", "setup", "gate"):
        assert not two.p(".asb/serve/%s.md" % r).exists(), r
    # the Supervisor names both forms, and the terminal on a served session
    # (no command: the role's agent from [agent], as integration/serve.bats runs it)
    sup = two.role("supervisor")
    says(sup, "`asb --role NAME --serve`,", "the role's agent with its resume-by-id flag (claude:",
         "`asb --role NAME claude --resume $(cat .asb/coord/NAME/session)`")
    lacks(sup, "--serve claude")
    # the review says what each loop waits on and reads; --check names the role's
    says(two.review,
         "[serve:implementer-1], for the roles implementer-1: `asb --role ROLE --serve CMD` holds the role's launch on the host and, at each change to .asb/coord/to/implementer-1.md, runs one turn of the role's session in its sandbox, told the text of .asb/serve/implementer-1.md",
         "[serve:gate], for the roles gate: watch only -- the watcher on .asb/coord/to/gate.md is enforced, the role is not served",
         "[serve:supervisor], for the roles supervisor: watch only -- the watcher on .agent-sandbox is enforced, the role is not served")
    lacks(two.review, "[serve:gate] has no")
    for r, watched in (("supervisor", ".agent-sandbox"), ("gate", ".asb/coord/to/gate.md")):
        says(two.check(r),
             "  --serve: watch only -- the watcher on %s is enforced, the role is not served\n" % watched,
             "  watcher: a turn does not end while %s has no watcher running (the Stop hook refuses once)\n" % watched)
    says(two.check("implementer-1"), "--serve: a turn of its session per change to .asb/coord/to/implementer-1.md, told the text of .asb/serve/implementer-1.md\n")


def test_a_run_again_keeps_a_changed_prompt(new):
    """A served role's prompt you changed is kept (#277)."""
    p = new(TWO)
    p.p(".asb/serve/planner-1.md").write_text("mine\n")
    says(p.again(TWO), "kept .asb/serve/planner-1.md: changed since --init wrote it")
    assert p.p(".asb/serve/planner-1.md").read_text() == "mine\n"


def test_a_briefing_start_for_the_working_roles(new):
    """A [briefing] start for the Planners, Implementers, Reviewers, the Supervisor and the
    Gate, its file written from the model's start/ and kept once changed; none for setup, nor
    for a role with no instance."""
    run = "roles planner=2 implementer=1 reviewer=0"
    p = new(run)
    for r, sec in (("planner", "planner-*"), ("implementer", "implementer-*"), ("supervisor", "supervisor"), ("gate", "gate")):
        assert ("briefing:" + sec, ".asb/start/%s.md" % r) in values(p.dot.text, "start")
        assert p.p(".asb/start/%s.md" % r).read_bytes() == (ROLES / "start" / (r + ".md")).read_bytes()
        wrapped(tree("models/roles/start/%s.md" % r))
    wrapped(Text("".join(x + "\n" for x in p.dot.matching("^start = "))))
    says(p.text(".asb/start/planner.md"), "Arm your watcher as your purpose file says")
    says(p.text(".asb/start/supervisor.md"), "read every role's messages")
    assert p.p(".asb/start/gate.md").read_bytes() == (ROLES / "start/planner.md").read_bytes()  # the watching roles' text
    # no Reviewer instance: no file for it; setup starts as typed
    assert not p.p(".asb/start/reviewer.md").exists() and not p.p(".asb/start/setup.md").exists()
    assert not p.section("briefing:setup").matching("^start = ")
    # the review names each; --check names a Planner's
    for sec, r in (("planner-*", "planner"), ("supervisor", "supervisor"), ("gate", "gate")):
        says(p.review, "[briefing:%s] start, for the roles %s: its first turn at every start is the text of .asb/start/%s.md" % (sec, sec, r))
    says(p.check("planner-2"), "  first turn at every start: the text of .asb/start/planner.md\n")
    # run again: a start text you changed is kept, one nobody changed takes the model's
    p.p(".asb/start/planner.md").write_text("mine\n")
    says(p.again(run), "kept .asb/start/planner.md: changed since --init wrote it")
    assert p.p(".asb/start/planner.md").read_text() == "mine\n"
    assert p.p(".asb/start/implementer.md").read_bytes() == (ROLES / "start/implementer.md").read_bytes()


EFFORT = [("agent:planner-*", "high"), ("agent:implementer-*", "high"), ("agent:reviewer-*", "high"),
          ("agent:supervisor", "medium"), ("agent:gate", "low"), ("agent:setup", "high")]


def test_each_roles_effort_level(two):
    """An [agent:...] section of its own per role pattern, never per instance: Planners,
    Implementers, Reviewers and setup high, the Supervisor medium, the Gate low."""
    assert sorted(values(two.dot.text, "effort")) == sorted(EFFORT)
    says(two.review, "[agent:gate] effort = low: the roles gate run at the effort level low")
    lacks(two.review, "not an effort level")


def test_no_setup_role_and_no_level_for_it_under_a_shared_environment(new, tmp_path):
    """Under --shared-env there is no setup role."""
    (tmp_path / "h/conda/envs/torch-dev/conda-meta").mkdir(parents=True)
    p = new("roles planner=1 --shared-env torch-dev", env={"MAMBA_ROOT_PREFIX": str(tmp_path / "h/conda")})
    lacks(p.text(".agent-sandbox"), "[agent:setup]")
    assert sorted(values(p.dot.text, "effort")) == sorted(EFFORT[:-1])


def test_auto_compact_is_off_for_each_role(two):
    """auto-compact = off beside each role's effort, the default made visible (#438), its
    comment proposing a clear from the saved state and no compaction (#456)."""
    said = [x.partition("#") for x in two.dot.matching("^auto-compact = ")]
    assert [(a.strip(), c.strip()) for a, _, c in said] == [("auto-compact = off", "at its context limit a turn stops: /clear, from saved state")] * 6
    for sec, _ in EFFORT:  # the line right after the section's effort line
        assert two.section(sec).near("^effort = ", 1).startswith("auto-compact = off "), sec
    lacks(two.text(".agent-sandbox"), "/compact")
    assert not two.section("agent").matching("^auto-compact")  # not in the unsuffixed [agent]: a plain session keeps its own
    says(two.review, "[agent:gate] auto-compact = off: the roles gate run with auto-compact off")
    lacks(two.review, "not a value")


def test_a_file_from_before_auto_compact(new):
    """Its older comment is kept, nothing offered for it; a file with no auto-compact line
    gets it per role as --apply lines, itself unchanged (#438, #456)."""
    p = new(TWO)
    p.edit(".agent-sandbox", lambda x: x.replace("# at its context limit a turn stops: /clear, from saved state\n", "# at its context limit a turn stops: /compact or /clear\n"))
    before = p.text(".agent-sandbox").text
    assert before.count("/compact or /clear\n") == 6
    lacks(p.again(TWO), "auto-compact")
    assert p.text(".agent-sandbox").text == before
    p.edit(".agent-sandbox", lambda x: without(x, "auto-compact"))
    before = p.text(".agent-sandbox").text
    said = p.again(TWO)
    assert p.text(".agent-sandbox").text == before
    for h in INSTANCES + SINGLES + ("setup",):
        apply_line(said, "agent:" + h, "auto-compact = off")


def test_each_role_names_its_context_file_and_levels(two):
    """[briefing:...] context, .asb/coord/{role}/context, and the two levels after
    auto-compact in [agent:...]; not the setup role's, which has no coord directory (#456)."""
    want = [("briefing:" + h, ".asb/coord/{role}/context") for h in INSTANCES] + [("briefing:" + h, ".asb/coord/%s/context" % h) for h in SINGLES]
    assert sorted(values(two.dot.text, "context")) == sorted(want)
    for h in INSTANCES + SINGLES:
        assert two.section("briefing:" + h).matching(r"^context = \S+ +# "), h
        levels = two.section("agent:" + h)
        assert re.match("context-plan = 85%  *# ", levels.near("^auto-compact = ", 1)), h
        assert re.match("context-rescue = 25000  *# ", levels.near("^auto-compact = ", 2)), h
    assert len(values(two.dot.text, "context-plan")) == len(values(two.dot.text, "context-rescue")) == 5
    says(two.review, "[briefing:planner-*] context, for the roles planner-*: their agent's profile keeps .asb/coord/{role}/context")
    lacks(two.review, "not a value")


def test_a_file_from_before_the_context_levels(new):
    """A line at the earlier default (60%) is the user's, kept, the new one not offered; a
    file with none gets them per role as --apply lines, itself unchanged (#456)."""
    p = new(TWO)
    p.edit(".agent-sandbox", lambda x: x.replace("context-plan = 85% ", "context-plan = 60% "))
    assert [v for _, v in values(p.dot.text, "context-plan")] == ["60%"] * 5
    before = p.text(".agent-sandbox").text
    lacks(p.again(TWO), "context-plan")
    assert p.text(".agent-sandbox").text == before
    p.edit(".agent-sandbox", lambda x: without(x, "context", "context-plan", "context-rescue"))
    before = p.text(".agent-sandbox").text
    said = p.again(TWO)
    assert p.text(".agent-sandbox").text == before
    for h in INSTANCES + SINGLES:
        apply_line(said, "briefing:" + h, "context = .asb/coord/%s/context" % ("{role}" if h in INSTANCES else h))
        apply_line(said, "agent:" + h, "context-plan = 85%", "context-rescue = 25000")


def test_each_role_but_the_supervisor_names_its_asking_file(two):
    """The Supervisor watches them, says each since once, in local time, and looks at the file
    first for a stale alive; docs/roles.md says the same (#485)."""
    want = [("briefing:" + h, ".asb/coord/{role}/asking") for h in INSTANCES] + [("briefing:gate", ".asb/coord/gate/asking")]
    assert sorted(values(two.dot.text, "asking")) == sorted(want)
    for _, x in want:
        has_lines(two.dot, "asking = %s # there once it asks the user in its pane: S reads it" % x)
    says(two.review,
         "[briefing:planner-*] asking, for the roles planner-*: their agent's profile keeps .asb/coord/{role}/asking there from when the role asks the user something in its pane to its next hook event after the answer, where it can write. It widens nothing",
         "[briefing:gate] asking, for the roles gate: their agent's profile keeps .asb/coord/gate/asking there")
    lacks(two.review, "unknown [briefing] key")
    sup = two.role("supervisor")
    # the Supervisor's stream: every role's asking file but its own, last
    has_lines(sup, "  file but yours (a file not written yet is fine). Your own level changes only in your")
    lacks(sup, ".asb/coord/supervisor/asking")
    # an asking event: read it; there, the chat line once per since, in local time; gone, no chat
    w = sup.part(r"^- Watch every role's messages with one watcher", r"^\*\*Where things are").flat
    says(w,
         "- An `asking` file changed: read it.",
         "There: its role asked the user something in its pane -- a permission dialog, a question -- at its `since=`, and no hook has run since: it waits for the answer, or runs a tool the user approved there.",
         "Tell the user in the chat, once per `since`, `<role> asked you something in its pane at <time>; go there if you have not answered it.`,")
    lacks(sup, "it is asking you something")
    says(w,
         "the time in local time (`date -d <since> +%H:%M`, the date too when it is not today's), and nothing more: no guess at what it asks, and no launch line.",
         "It needs the user, so it is a chat line, not your summary line.",
         "A `since` you have said, seen again at a re-arm or a re-read, is not said again.",
         "Gone: the wait has ended -- answered, or the role's session ended or started anew; your summary line may say so, and the chat no more than a quiet wake's line (below).")
    lacks(sup, "moved on")
    # a stale alive: the asking file first, then the four checks
    flat = sup.part(r"^- Stale, or missing, is a reason to look", r"^- When you send").flat
    says(flat, "is a reason to look, never a verdict. Look at the role's `asking` file first: there, the role asked the user at its `since` and no hook has run since -- it waits in its pane, or runs a tool the user approved there -- so give the `asking` line of **At start.**, once per `since`: not \"busy in a turn\", not \"it is asking you\", and no launch line (the user then finding the pane gone is the last case below). Then check, in this order:")
    # docs/roles.md: what the file says, the measured gap, and S's line
    d = tree("docs/roles.md").part(r"^### The asking file$", r"^Add to the dot-file").flat
    says(d,
         "It says the role asked you something at `since` and no hook has run since.",
         "Claude Code runs no hook at the answer itself (2.1.321, measured): after an approval it stays until the approved command ends",
         "A denial or a reply removes it at the next event.",
         'once per `since`: "<role> asked you something in its pane at <time>; go there if you have not answered it.", in your local time, and nothing more.',
         "When it goes, the wait has ended -- answered, or the role's session ended or started anew: its summary line may say so.",
         "a refused one goes on working, and removes the file; a question the role asked in that turn is then not flagged).")
    lacks(tree("docs/roles.md"), "the role has moved on")
    lacks(tree("docs/roles.md").text.lower(), "exactly while the role waits", "it is asking you something")
    wrapped(tree("models/roles/roles/supervisor.md"))


def test_a_file_from_before_the_asking_files(new):
    """It gets the lines per role as --apply lines, itself unchanged (#485)."""
    p = new(TWO)
    p.edit(".agent-sandbox", lambda x: without(x, "asking"))
    before = p.text(".agent-sandbox").text
    said = p.again(TWO)
    assert p.text(".agent-sandbox").text == before
    for h in INSTANCES:
        apply_line(said, "briefing:" + h, "asking = .asb/coord/{role}/asking")
    apply_line(said, "briefing:gate", "asking = .asb/coord/gate/asking")
    lacks(said, "'[briefing:supervisor]' 'asking")


def test_role_stays_the_launchs_in_context_and_asking_alone(tmp_path):
    """--init keeps {role} for the launch in a glob section's context and asking lines only:
    another key's {role} there is substituted (#456, #485)."""
    models = tmp_path / "models"
    shutil.copytree(os.path.join(ROOT, "models"), models)
    tpl = models / "roles/agent-sandbox"
    was = tpl.read_text()
    now = re.sub(r"(?m)^\s*start = \.asb/start/planner\.md ", "start = .asb/start/{role}.md ", was)
    assert now != was
    tpl.write_text(now)
    (tmp_path / "p").mkdir()
    p = Project.rendered(tmp_path / "p", ONE.replace("roles", str(models / "roles"), 1))
    got = p.section("briefing:planner-*")
    for x in (r"^start = \.asb/start/planner\.md ", r"^context = \.asb/coord/\{role\}/context ", r"^asking = \.asb/coord/\{role\}/asking "):
        assert got.matching(x), x


def test_the_projects_test_commands(one):
    """.asb/tests, the project's iterate and final commands, written empty; the purpose files
    tell the test economy (#301)."""
    says(one.said, "wrote .asb/tests")
    t = one.text(".asb/tests")
    assert t.text == tree("models/roles/tests").text
    assert [x for x in t.lines if not x.startswith("#")] == ["iterate =", "final ="]
    has_lines(t, "# The project's test commands for the roles (docs/roles.md, \"Test economy\"). Fill in")
    says(t,
         "# iterate: what an iterating round runs: the tests the change affects",
         "# final: the whole suite, run once by the Reviewer when it would accept with zero")
    wrapped(tree("models/roles/tests"))
    # the purpose files: each sentence in its section, its file wrapped at 88
    f = one.role("implementer-1")
    assert f.part(*PROTOCOL).lines.count("- Tests, while iterating: run the `iterate` command of `.asb/tests` (the tests your") == 1
    says(f.flat, "The whole suite is the Reviewer's, once, at acceptance; a failure there comes back as a finding.")
    f = one.role("reviewer-1")
    assert f.part(*PROTOCOL).lines.count("- Tests, per round: run the `iterate` command of `.asb/tests` on the Handoff's changed") == 1
    says(f.flat, "run the `final` command once, the whole suite, before you accept, and report it in that Review; a failure is a finding, not an acceptance. Nobody else runs the whole suite in a round.")
    f = one.role("supervisor")
    says(f.part(r"^- After a merge, run the suite only when", r"^- After the Gate").flat, "Build `main` either way. You may ask the Reviewer for the `final` run at any point; the rounds themselves run only the affected tests (`.asb/tests`).")
    f = one.role("planner-1")
    assert f.part(*PROTOCOL).lines.count("- A Task names what its tests cover only when the project's `.asb/tests` does not; the") == 1
    for r in ("planner", "implementer", "reviewer", "supervisor"):
        wrapped(tree("models/roles/roles/%s.md" % r))


def test_a_run_again_keeps_the_test_commands_once_filled(new):
    """An unchanged file stays the model's, with nothing said; a filled one is kept and said, and
    is no dot-file section to report with --apply (#301)."""
    p = new(ONE)
    lacks(p.again(ONE), ".asb/tests")
    assert p.text(".asb/tests").text == tree("models/roles/tests").text
    p.edit(".asb/tests", lambda x: x.replace("iterate =\n", "iterate = scripts/test-affected.sh\n").replace("final =\n", "final = pytest\n"))
    filled = p.text(".asb/tests").text
    said = p.again(ONE)
    says(said, "kept .asb/tests: changed since --init wrote it")
    lacks(said, "lacks -- --init never")
    assert p.text(".asb/tests").text == filled


# ---- the github and market models ----

def test_the_github_and_market_models_effort_levels(github, new):
    """Every role's effort level high, gh-setup's with an environment of the project's own."""
    assert sorted(values(github.dot.text, "effort")) == [("agent:gh-fix-*", "high"), ("agent:gh-review-*", "high"), ("agent:gh-setup", "high"), ("agent:gh-triage-*", "high")]
    assert values(new("market").dot.text, "effort") == [("agent:market-*", "high")]


def test_a_model_without_a_tests_file_writes_none(github):
    """No .asb/tests (#301)."""
    assert not github.p(".asb/tests").exists()


RULES = {
    "gh-review": ["gh pr review", "gh pr comment", "gh issue create"],
    "gh-triage": ["gh issue comment", "gh issue edit", "gh issue create"],
    "gh-fix": ["ghstack submit", "gh pr create", "gh pr comment", "gh issue comment", "gh issue create"],
}


def rules(dot, role):
    """The rule lines of [permissions:ROLE-*], comments dropped."""
    return [x for x in section(dot, "permissions:%s-*" % role).lines if not x.startswith("#")]


def test_the_github_roles_publishing_commands(github):
    """Each role's [permissions] section, its publishing commands exactly, which --check lists
    for that role alone; what its purpose file says of each (#391)."""
    for r, verbs in RULES.items():
        assert rules(github.dot, r) == ["Bash(%s:*)" % v for v in verbs]
    assert not github.dot.matching(r"^Bash\(git")  # no push rule: auto mode judges each push
    assert not github.dot.matching(r"^Bash\(gh api")  # it would cover every API call
    assert not github.dot.matching(r"^\[permissions:gh-setup")  # it publishes nothing
    for r in ("gh-review", "gh-fix"):
        has_lines(Text(github.check(r + "-7"), "--check"), "  permission rules the agent gets without asking: " + ", ".join(
            "Bash(%s:*) ([permissions:%s-*])" % (v, r) for v in RULES[r]))
    # the purpose files' prose, whitespace joined: a rewrap changes nothing below
    # the fixer files a finding beyond N as the reviewer and the triager do: on the user's word
    for r in ("gh-review", "gh-triage", "gh-fix"):
        flat = github.role(r).flat
        says(flat,
             "**A finding beyond N.**",
             "`gh issue create --title '<title>' --body-file .asb/scratch/issue-<slug>.md` only when told")
        # the reviewer's stand-in marker is its own: removed on approval, never posted
    flat = github.role("gh-review").flat
    says(flat,
         "`[Stand-in for you to rewrite]`; the marker is yours, not part of their text: when they approve the text for posting, remove it yourself",
         "A body that still carries it is never posted; told to post without having approved the text as shown, stop and ask about the stand-in first;",
         "Before posting, check that the body carries no stand-in marker,",
         "ask whether it goes as a comment (`gh pr comment N`, or `gh pr review N --comment`) or as `gh pr review N --request-changes`.")
    says(github.role("gh-fix").flat, "only to N -- a comment with `gh pr comment N` or `gh issue comment N`, as N is a pull request or an issue --")
    # the push rules are prefixes: the fixer's purpose keeps them to fix-N, no force, no other branch
    flat = github.role("gh-fix").flat
    says(flat,
         "**What you push.** Your own branch alone -- `fix-N` (or the name you gave it under the project's convention), to the remote above -- and never by force.",
         "explicit word you push no other branch -- another person's pull request branch above all -- and no force push",
         "needs `--force` or `--force-with-lease` (after a rebase) is asked for first, saying why.",
         "A push the agent's own permission check refuses goes to the user, who may push it themselves or approve it; you try no other way.")
    # the apply and the rebuild are two commands, the rebuild in the instance's own layer
    for r in ("gh-review", "gh-triage", "gh-fix"):
        flat = github.role(r).flat
        says(flat, "The apply and the rebuild are two commands, never one chained with `&&`: the agent's permission check has refused the chain. A rebuild it refuses goes to the user; you try no other way. It rebuilds in your layer, never the user's build or another instance's.")
    flat = github.role("gh-review").flat
    says(flat, "(`gh pr diff N | git apply`), then, as a command of its own, rebuild (`.asb/build_env.sh rebuild`)")


def test_a_github_file_from_before_the_permission_rules(new):
    """--init github run again appends the block, exactly it; a line gone from a section the file
    has is said, with its --apply line (#391)."""
    p = new("github")
    whole = p.dot.lines
    i = next(i for i, x in enumerate(whole) if x.startswith("# ---- what each publishes with"))
    j = next(i for i, x in enumerate(whole) if x.startswith("# ---- the setup role"))
    block = whole[i:j]
    assert len([x for x in block if x.startswith("[permissions:")]) == 3
    p.edit(".agent-sandbox", lambda x: re.sub(r"(?ms)^\s*# ---- what each publishes with.*?(?=^\s*# ---- the setup role)", "", x))
    before = p.dot.lines
    assert not [x for x in before if x.startswith(("[permissions:", "Bash("))]
    said = p.again("github")
    says(said,
         "added to .agent-sandbox: [permissions:gh-review-*] [permissions:gh-triage-*] [permissions:gh-fix-*]",
         "--trust            the review, then the approval")
    # nothing before it changed, and the block appended, exactly it (T83: by what the lines say)
    assert p.dot.lines == before + block
    p.edit(".agent-sandbox", lambda x: re.sub(r"(?m)^(\[permissions:gh-review-\*\].*(?:\n(?!\[).*)*?)\n\s*Bash\(gh issue create:\*\)$", r"\1", x, count=1))
    assert rules(p.dot, "gh-review") == ["Bash(gh pr review:*)", "Bash(gh pr comment:*)"]
    said = p.again("github")
    says(said, "agent-sandbox: --init: 1 line model 'github' has now that your .agent-sandbox lacks -- --init does not write into an existing file; add it with:")
    apply_line(said, "permissions:gh-review-*", "Bash(gh issue create:*)")


# ---- every model ----

def test_every_purpose_file_names_the_addenda_its_role_reads(every):
    """For a reader of the file alone (#353)."""
    seen = 0
    for f in sorted(every.p(".asb/roles").glob("*.md")):
        r, text = f.stem, every.role(f.stem)
        seen += 1
        if r in ("planner-1", "implementer-1", "reviewer-1"):
            says(text, "`.asb/roles/%s.addendum.md` (every " % r[:-2], "`.asb/roles/%s.addendum.md` (you alone)" % r)
        elif r in ("gh-review", "gh-triage", "gh-fix", "market"):
            says(text, "`.asb/roles/%s.addendum.md` (every %s-* role)" % (r, r))
        else:
            says(text, "`.asb/roles/%s.addendum.md`, where it exists" % r)
    assert seen == 11  # the roles model's 6, github's 4, market's 1


CLAIMS = "**Claims: verify, never assume.**"


def claims(text):
    """The paragraphs of TEXT, a Text, that begin with CLAIMS, their lines as they are."""
    return [x for x in text.text.split("\n\n") if x.startswith(CLAIMS)]


def test_every_models_purpose_files_carry_the_claims_paragraph():
    """Once, just before **What you never do.**, the same in all (T55)."""
    files = sorted(os.path.relpath(x, ROOT) for x in ROLES.parent.glob("*/roles/*.md"))
    assert len(files) >= 11  # the roles model's 6, github's 4, market's 1
    first = claims(tree(files[0]))[0]
    for f in files:
        text = tree(f)
        assert claims(text) == [first], f
        assert len(text.matching("^" + re.escape(CLAIMS))) == 1, f
        # the next bold-led paragraph (the Supervisor's one sentence between them leads with no bold)
        i = text.where("^" + re.escape(CLAIMS))
        assert next(x for x in text.lines[i + 1:] if x.startswith("**")).startswith("**What you never do.**"), f
    # the user's words, and the mark a verified claim carries
    says(first, "never as a fact", '"(verified: what you ran or read)"', "is its author's claim, not a fact")
    # the Supervisor, where a claim reaches the user, keeps its mark
    says(tree("models/roles/roles/supervisor.md"), "When you present a role's claim to the user, keep its mark")


def test_init_writes_the_claims_paragraph_as_the_model_has_it(every):
    """Into every purpose file it renders; the Reviewer's own sentence beside it (T55)."""
    model = claims(tree("models/roles/roles/gate.md"))
    assert len(model) == 1
    files = [f.stem for f in every.p(".asb/roles").glob("*.md") if not f.name.endswith(".addendum.md")]
    assert len(files) == 11
    for r in files:
        assert claims(every.role(r)) == model, r
    # a Handoff's claims are reviewed whatever their mark
    says(" ".join(every.role("reviewer-1").lines), "A Handoff's claims, marked or not, are what you review: check those your acceptance rests on, whatever their mark. What lies outside the change -- a measurement the Task cites, another role's marked finding -- you may build on.")


def commands(text):
    """The commands a purpose file's TEXT holds: each line of a fenced block (a trailing \\ joins
    the next), and each inline code span of the prose joined into one line, so a span may wrap."""
    out, prose, fence, cont = [], "", False, ""
    for x in text.lines:
        x = re.sub(r"^#@[a-z]+ ", "", x)
        if re.match(r"[ \t]*```", x):
            fence = not fence
        elif fence and x.endswith("\\"):
            cont += x[:-1] + " "
        elif fence:
            out.append(cont + x)
            cont = ""
        else:
            prose += " " + x
    spans = prose.split("`")
    assert len(spans) % 2, "%s: an odd number of backticks in its prose" % text.name
    return [re.sub(r"[ \t]+", " ", x).strip(" ") for x in spans[1::2] + out]


def test_a_ruled_command_is_written_as_one_call():
    """A command a [permissions] rule names is written in its model's purpose files as one call,
    with no $(...), separator, pipe or redirect, and each ruled role is told one command per
    call. A Bash(PREFIX:*) rule approves PREFIX run on its own: in a compound line each part is
    matched, and a $(...) in the arguments defeats the rule (Claude Code 2.1.311), so the
    command prompts or goes to auto mode's classifier (docs/design.md, Residual risks). Not
    seen: a verb named in prose only. A double-quoted operator is flagged: a safe false
    positive. No text of a model is empty."""
    seen, bad = 0, []
    for model in sorted(x for x in ROLES.parent.iterdir() if x.is_dir()):
        rel = "models/%s/" % model.name
        # the rules and the suffixes of every [permissions] section, #@own/#@shared too
        prefixes, suffixes, on = set(), [], False
        for x in tree(rel + "agent-sandbox").lines:
            x = re.sub(r"^#@[a-z]+ ", "", x)
            head, rule = re.match(r"\[permissions(?::([^]]*))?\]", x), re.match(r"Bash\((.*?):\*\)", x)
            if x.startswith("["):
                on = bool(head)
                suffixes += [head[1]] if head and head[1] else []
            elif on and rule:
                prefixes.add(rule[1])
        for f in sorted(y for d in ("roles", "start", "serve") for y in (model / d).glob("*.md")):
            name = str(f.relative_to(ROOT))
            assert tree(name).text.strip(), "%s: an empty text" % name
            for c in commands(tree(name)):
                # a single-quoted word and a <placeholder> hold no operator
                c = re.sub(r"<[A-Za-z][A-Za-z0-9_-]*>", "", re.sub(r"'[^']*'", "", c))
                # where a command can start: the span's start, and after each operator
                parts = [y.lstrip(" ") for y in re.split(r"[;&|()]", c)]
                for p in prefixes:
                    if any(y == p or y.startswith(p + " ") for y in parts):
                        seen += 1
                        if re.search(r"\$\(|[;&|<>]", c):
                            bad.append("%s: %s" % (name, c))
        for r in suffixes:
            name = "%sroles/%s.md" % (rel, r.removesuffix("-*"))
            if "**One command per call.** Run each command your `[permissions:" not in tree(name).text:
                bad.append("%s: no **One command per call.** for [permissions:%s]" % (name, r))
    assert not bad, "\n".join(bad)
    # the scan saw them: the Gate's push and its gh verbs, the Supervisor's fetch, the github
    # roles' posts, the watcher of every roles-model role
    assert seen >= 20


# ---- the environment, as the texts name it ----

@pytest.fixture
def built(new, tmp_path):
    """The roles model with the environment E, built, under the host's conda."""
    conda, stub = tmp_path / "h/conda", tmp_path / "conda-stub"
    (conda / "envs/E/conda-meta").mkdir(parents=True)
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return new(ONE + " --env E", env={"MAMBA_ROOT_PREFIX": str(conda), "CONDA_EXE": str(stub)})


def test_the_supervisor_updates_the_environment_by_its_prefix(built, tmp_path):
    """With conda or agent-sandbox's micromamba, under either base; its permissions name
    both."""
    (tmp_path / "root").mkdir()
    root = Project.rendered(tmp_path / "root", ONE + " --env dev", env={"AGENT_SANDBOX_CONDA_BASE": "sandbox"})
    prefix = dict(values(root.dot.text, "prefix"))["conda:planner-*"]
    assert re.fullmatch(re.escape(str(root.hs.home)) + r"/\.local/share/agent-sandbox/conda/envs/[^/]+/dev", prefix)
    for p, name, ep in ((built, "E", "%s/conda/envs/E" % built.hs.h), (root, "dev", prefix)):
        sup = p.role("supervisor")
        says(sup, "`conda env update -p %s -f environment.yml --prune`" % ep, "`micromamba env update -y -p %s -f environment.yml`" % ep)
        lacks(sup, "-n " + name, "{env}", "{envpath}")
        has_lines(p.section("permissions:supervisor"), "Bash(conda env update:*)", "Bash(micromamba env update:*)")
    says(built.role("implementer-1"), "`micromamba env update -y -p .asb/impl/1/.env -f environment.yml`")


def test_the_environment_sync_is_one_command_everywhere(built):
    """In the Implementer's text, the Supervisor's and docs/roles.md: conda's with --prune,
    micromamba's without, which fails on a clone (T58)."""
    for text in (built.role("implementer-1"), built.role("supervisor"), tree("docs/roles.md")):
        assert [re.sub(" -p [^ ]+ ", " -p ... ", x) for x in re.findall(r"`(?:conda|micromamba) env update [^`]*`", text.flat)] == [
            "`conda env update -p ... -f environment.yml --prune`", "`micromamba env update -y -p ... -f environment.yml`"], text.name
