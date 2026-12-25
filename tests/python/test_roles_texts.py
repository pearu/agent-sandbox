"""The words of the roles model's purpose files and of docs/roles.md (T94, group 1): what
--init writes for each role says how the roles work together, and docs/roles.md says the
same. Each test was a bats test of tests/unit/init-roles.bats that rendered the model to
look for these words; the model is rendered once here (the fixtures one and two), and a
phrase is looked for wherever its lines break (Text.flat), unless a test is about a line."""

import re

import pytest

from model_texts import (EXECUTING, ONE, PROTOCOL, SENDING, TWO, Project, has_lines, lacks, says, tree, values,
                         wrapped)

# where each role records an FYI: message, in its own words
WHERE_IT_BELONGS = {
    "planner-1": " where it belongs (a Task file, your notes, your memory), ",
    "implementer-1": " where it belongs (your Handoff, your notes, your memory), ",
    "reviewer-1": " where it belongs (your Review, your notes, your memory), ",
    "gate": " in your scratch, ",
}


@pytest.fixture(scope="module")
def one(tmp_path_factory):
    """The roles model with one Planner, Implementer and Reviewer."""
    return Project.rendered(tmp_path_factory.mktemp("one"), ONE)


@pytest.fixture(scope="module")
def two(tmp_path_factory):
    """The roles model with two Planners."""
    return Project.rendered(tmp_path_factory.mktemp("two"), TWO)


def test_a_stale_alive_is_a_reason_to_look(one):
    """A stale alive is a reason to look, never a verdict: the Supervisor checks at=, the messages,
    the last commit and the summary line, and gives no launch line on alive alone; docs/roles.md
    says the same (#464)."""
    sup = one.role("supervisor")
    doc = tree("docs/roles.md")
    flat = sup.flat
    dflat = doc.flat
    # what alive means: a watcher waiting; at a terminal it is stale for a turn; a served loop's is not
    says(flat,
         "read the age of `.asb/coord/<role>/alive`. It says a watcher is waiting for the next message.",
         "At a terminal, the role's watcher touches it every second, but exits on the message that wakes the role, and the role arms it again, at the turn's end at the latest: a stale `alive` there most often means a long turn.",
         "A served role's loop touches it every second, its turns included.",
         # a reason to look; the four checks, in order
         "- Stale, or missing, is a reason to look, never a verdict. Look at the role's `asking` file first: there, the role asked the user at its `since` and no hook has run since -- it waits in its pane, or runs a tool the user approved there -- so give the `asking` line of **At start.**, once per `since`: not \"busy in a turn\", not \"it is asking you\", and no launch line (the user then finding the pane gone is the last case below). Then check, in this order: the role's `context` line's `at=`; its `messages.md` and the time of its last change; for an Implementer, its clone's last commit (`git -C .asb/impl/N log -1 --format=%cd`, the committer date, which an amend moves); its summary line, where you can see it.",
         # any moved: busy in a turn, no launch line
         'Any of them later than `alive`: say the role is "busy in a turn", and give no launch line.',
         # none moved: still none, and why; the user looks
         "None of them: still no launch line on `alive` alone -- `at=` moves only when the context's numbers change, so a turn spent in one long tool call (a test suite) moves none of the four.",
         "Ask the user to look at the role's terminal, or its `--serve` pane, and give its launch line from the index only when the user says the role is gone.",
         # the pickup is checked by a look, not an event: the stream skips acks (T39, P1's ruling)
         "- When you send, put the pending pickup in your summary line (e.g. `sent 143 to implementer-1, waiting for its ack`): your watcher skips `ack N` lines, so no event tells you of a pickup.",
         "Look for `ack N` in the role's messages instead: at your next wake or turn after the send, before you tell the user anything about that role, and at every re-arm of your watcher.",
         "The ack found: the summary line moves on. A look that finds none a minute or more after the send: say in the chat that the role has not picked it up. Never send again on your own; the user decides.")
    lacks(sup,
         "within a minute: say the role",
         # the old verdict is gone
         "the role is not running -- say",
         "tell the user its launch line, as for any role")
    wrapped(sup.part(r"^- Before you send, and while you wait", r"the user decides\.$"))
    # docs/roles.md: the same
    says(dflat,
         "so the file says a watcher is waiting for the next message;",
         "At a terminal the watcher exits on the message that wakes the role and runs again only once the role re-arms it -- at the turn's end at the latest, where the Stop hook enforces it -- so `alive` can be stale for as long as a turn lasts (#464); a served role's loop touches it every second, its turns included.",
         "Stale is a reason to look, never a verdict: the Supervisor looks at the role's asking file first (section 8) -- there, the role asked you something in its pane and no hook has run since, and it says so -- then checks the role's `context` line's `at=`, its messages, an Implementer's last commit and its summary line, and says \"busy in a turn\" when any moved after `alive`.",
         "It gives the launch line only when you say the role is gone, since a turn spent in one long tool call moves none of them.",
         "each second, its turns included (a terminal's watcher stops for the turn), so the Supervisor sees the role running.",
         "Its watcher skips `ack` lines, so after a send it looks for the `ack` -- at its next wake or turn, before it tells you anything about that role, and at every re-arm -- and its bar shows the pending pickup meanwhile.",
         "None a minute or more after the send means the role has not picked it up: said in the chat, never sent again on the Supervisor's own.")
    lacks(doc,
         "Stale means the role is not running",
         "as the watcher in a terminal does")
    # docs/config.md and the watcher's own header: the same meaning
    cfg = tree("docs/config.md").flat
    says(cfg, "the loop touches `.asb/coord/ROLE/alive` every second, its turns included (a terminal role's watcher stops for the turn).")
    lacks(tree("docs/config.md"), "as a terminal role's watcher does")
    says(one.text(".asb/bin/inbox-wait"),
         "# ALIVE, a path, is touched at every poll, so its age says whether a watcher is",
         "# waiting: it goes stale while the role works a turn (#464).")
    lacks(one.text(".asb/bin/inbox-wait"), "whether the role that waits")


def test_the_watchers(two):
    """Every watcher but the Supervisor's is a background Bash wait, re-run after each wake, never a
    Monitor; the Supervisor runs one over every other role's messages in the index, the Gate's too
    (#288)."""
    sup = two.role("supervisor")
    idx = two.text(".asb/coord/COORDINATION.md")
    for r in ("planner-1", "planner-2", "implementer-1", "reviewer-1"):
        f = two.role(r)
        has_lines(f,
             f".asb/bin/inbox-wait -s .asb/coord/{r}/inbox-wait.state \\",
             f"  -a .asb/coord/{r}/alive .asb/coord/to/{r}.md")
        says(f, "with the Bash tool and")
        has_lines(f, "`run_in_background: true`, and run it again after each wake; a change to your inbox")
        says(f,
             "background command has no time limit in a terminal session, so nothing expires.",
             "arm no watcher, read and act")
        # a watcher that fails at its start: armed again once, then said, and no more -- the
        # Stop hook's refusal included (message 175: the bound of R1's F2, for every role)
    for r in ("planner-1", "planner-2", "implementer-1", "reviewer-1", "gate"):
        f = two.role(r).flat
        says(f, "If it ends naming no file -- it refused at its start, exit 2 -- run it again once. If that one ends so too, tell S in your messages that you cannot watch, and arm it no more -- not at the Stop hook's refusal either -- until told it is fixed.")
    dd = tree("docs/roles.md").flat
    says(dd, "A watcher that refuses at its start (exit 2) is armed again once; if that one refuses too, the role tells the Supervisor in its messages that it cannot watch")
    # the Gate arms one as the others do; it is never served, so no --serve rule
    f = two.role("gate")
    has_lines(f,
         ".asb/bin/inbox-wait -s .asb/coord/gate/inbox-wait.state \\",
         "  -a .asb/coord/gate/alive .asb/coord/to/gate.md",
         "**At start.** From the project directory, run this command with the Bash tool and",
         "`run_in_background: true`, and run it again after each wake; a change to your inbox")
    says(f, "background command has no time limit in a terminal session, so nothing expires.")
    has_lines(f, "At start and at every wake, read your inbox, `.asb/coord/to/gate.md`, from your")
    assert not f.matching(r"you have no watcher|opened when it is|arm no watcher|--serve")
    wrapped(tree("models/roles/roles/gate.md"))
    # the Supervisor: one command, its paths from the index, every role's but its own
    has_lines(sup,
         "- Watch every role's messages with one watcher, a command that waits for a change and",
         "  prints a line for it: `.agent-sandbox`, then one path per role in the index but",
         "  yourself, then every role's `context.level` but yours, then every role's `asking`",
         # the window, then the two -i, the launch line's second (T45)
         ".asb/bin/inbox-wait -f -1 -d 2 -i '^ack [0-9]+$' \\",
         "  -i '^launched on the ' \\",
         "  -s .asb/coord/supervisor/inbox-wait.state \\",
         # the summary line rides on the arming (T45)
         "  -a .asb/coord/supervisor/alive -n SUMMARY 'TEXT' .agent-sandbox \\",
         "  .asb/coord/planner-1/messages.md .asb/coord/implementer-1/messages.md ... \\",
         "  .asb/coord/gate/messages.md \\",
         # and every other role's context level (#456), its own not (T45): not in the command
         "  .asb/coord/planner-1/context.level ... .asb/coord/gate/context.level \\")
    cmd = sup.part(r"^\.asb/bin/inbox-wait -f -1", r"^```$").text
    says(cmd, ".asb/coord/gate/context.level")
    lacks(cmd, "supervisor/context.level")
    # and every role's asking file but its own, last (#485)
    has_lines(sup, "  .asb/coord/planner-1/asking ... .asb/coord/gate/asking")
    assert sup.near(r"^  \.asb/coord/planner-1/asking \.\.\. ", 1) == "```"
    assert not sup.matching(r"but the Gate|Gate has no watcher|only when it is its turn")
    # one event (T43): a background Bash command that ends at the first line, read from its
    # output file; re-armed only after an end with an event line; one short line for a wake
    # with nothing for the user; the stream as the agent-neutral fallback; no Monitor
    w = sup.part(r"^- Watch every role's messages with one watcher", r"^\*\*Where things are").flat
    says(w,
         "then every role's `context.level` but yours, then every role's `asking` file but yours (a file not written yet is fine). Your own level changes only in your own turns, so you read it at each wake instead.",
         "`-i '^ack [0-9]+$'` drops a role's `ack N` lines, which you never act on, and the second `-i` a role's launch line, which you act on only to check an account move:",
         # the launch line's pattern is left out while a move waits for its line (T45)
         "leave that one out from your writing an `account=` marker until that move has ended (below): the role's line has come, its marker held a reason or was not taken, or a served role, which writes none, has named its account. Every other change is a line.",
         "`-d 2` keeps it polling for 2 s after the first line, so a burst is one end.",
         "`-n` writes your summary line as it arms: SUMMARY is the path your briefing names for it, TEXT the line:",
         '- Run it with the Bash tool and `run_in_background: true`, description "role reports".',
         "It waits as long as it takes -- a background command has no time limit in a terminal session -- and ends 2 s after the first poll that printed a line, so each end is one wake.",
         # the output and its own level, in one call (T45)
         "Read its output file and your own level in one call, `cat OUTPUT .asb/coord/supervisor/context.level`, OUTPUT the output file:",
         "a line per change, `PATH: LINE`, the last line appended there, or `PATH changed`, then your level (**Context.**, below). Act on them, and read the file when the line is not enough.",
         "- Arm it again only after an end whose output carries such a line: in the same reply as the work, in a call of its own, whose `-n` carries your summary line -- this wake's progress (the progress rule, below), or `watch re-armed`.",
         "A change made before it runs again is printed by its first poll. Never after another end:",
         "- `a watcher already runs`: it is still armed (one survives a `/clear`); arming again would end at once, and wake you again.",
         '- A "stopped" notice, after `/exit`, a respawn or a relaunch: your start text arms it.',
         "- Any other end with no such line, or one that says it could not write its STATE, a failure: act on the lines it printed, once -- your messages say what you have routed -- and arm it again once.",
         # bounded, the Stop hook's refusal included (R1's F2, P1's ruling 244)
         "If that one ends so too, tell the user in the chat that you cannot watch, and arm it no more -- not at the Stop hook's refusal either -- until the user says it is fixed.",
         # what the wake was and where the round stands, not a bare `ok` (T49)
         "- A wake with nothing for the user is the read, the re-arm with your summary line, and one short line: what the wake was and where the round stands, e.g. `R1 noted the ruling; T47's review still running.` -- not the raw line, and nothing the user must act on.",
         "A turn always ends with a reply, and that is the least it can be.")
    lacks(w,
         "one short word",
         "`ok`")
    says(w,
         "One that needs the user gets your own words -- the report, the question, the proposal -- never the raw line.",
         "- With no background command, run the same with `-f` and without `-1` and `-d` under a tool that takes each line of a command as an event, and arm it again when it ends.",
         "- The waits on a `.reset` or `.restart` marker, below, are no watchers: run them in the foreground, not `run_in_background`, so they have ended by your turn's end.")
    # no Monitor, no -t and no one-shot form in the watch any more
    lacks(w, "Monitor", "timeout_ms", "ToolSearch", "1790", "without `-f`, `-i` and `-t`", "one stream")
    # the one short line is said once, in the watch: the progress rule is not repeated there
    assert len(sup.matching(r"one short line: what the wake was")) == 1
    lacks(w, "goes in your summary line, which the bar of your pane shows")
    # docs/roles.md says the same, with the measured counts
    d = tree("docs/roles.md").part(r"^  - \*\*The Supervisor's watcher\*\* \(`-f -1`\)", r"^- \*\*The cursor\.\*\*").flat
    says(d,
         "With `-1` it ends after the first poll that printed a line, exit 0, and the Supervisor runs it as a background Bash command, which has no time limit:",
         "prints that a watcher already runs, with its pid, and exits 0, and the Supervisor does not arm again on that line.",
         # fewer wakes, and two calls for a quiet one (T45)
         "Its wakes are kept to what calls for it: `-d 2` keeps the watcher polling for 2 s after the first line, so a burst -- two roles reporting together, a role's several appends -- ends it once;",
         "a second `-i` drops a role's `launched on ...` line, except while an account move the Supervisor wrote waits for it; and its own `context.level` is not watched.",
         "`-n FILE TEXT` writes its summary line, by a rename, as the watcher arms, so a wake with nothing for you is two calls -- the output and its own level read in one, the re-arm carrying the summary line -- and one short line: what the wake was and where the round stands (\"R1 noted the ruling; T47's review still running\").")
    lacks(d, "the word `ok`")
    says(d,
         "in a quiet hour, no line in the pane and no model request",
         # a turn that runs no Stop hook is said, not hidden (R1's F3)
         "A turn you interrupt, or one an API error ends, runs no Stop hook: the Supervisor is then deaf until its next turn, whose end the hook refuses, and what changed meanwhile comes at that re-arm's first poll.")
    lacks(d, "-t 1790")
    # its progress goes to the summary line, written with the shell in the work's call (T39)
    sflat = sup.flat
    # at a wake, on the re-arm (T45); otherwise with the shell, in a call of its own
    says(sflat,
         "- Progress that needs nothing from the user -- a message routed, a run partway, a wait -- goes in your summary line, which the bar of your pane shows; at a wake, on your watcher's re-arm (`-n`, above), and otherwise with the shell, in the same reply as the work, in a call of its own; do not reply with it beyond a quiet wake's line (above).",
         # a report that ends a step with nothing for the user goes to the summary line; none is
         # reported in one line in the chat any more (P1's ruling)
         "- Put each relayed message in your summary line -- what went where, the revision count,")
    assert len(sup.matching(r"in one line")) == 0
    says(sflat, "Any other reply in the chat is for what needs the user: a decision, a question, a result to act on, a problem.")
    # the Gate's turn: it wakes on its inbox; a stale alive is looked into, as any role's (#464)
    flat = sup.flat
    says(flat,
         "`.asb/coord/to/gate.md` as above: the Gate wakes on its inbox like any role, and when its `alive` is stale, look before you say it is down, as for any role, and give its launch line only when the user says it is gone.",
         "is in `.asb/coord/gate/messages.md`, which your watcher sees; bring it to the user.",
         "A post that mentions a GitHub user (`@name`) the Gate posts only after the user approves it in the Gate's terminal")
    lacks(sup, "tell the user it is the Gate's turn")
    for r in ("planner-1", "planner-2", "implementer-1", "reviewer-1"):
        assert idx.matching(r"^\| [A-Z][0-9]* \| %s \| \.asb/coord/%s/messages\.md \|" % (r, r))
    assert idx.matching(r"^\| G \| gate \| \.asb/coord/gate/messages\.md \|")
    # no Monitor watcher and no tail anywhere else the model wrote, nor a rule for it: the
    # stream is the Supervisor's alone (T39)
    others = [x for d in ("roles", "serve") for x in sorted(two.p(".asb/" + d).glob("*.md")) if x.name != "supervisor.md"]
    assert len(others) == 6 + 4  # every purpose file but the Supervisor's, every served role's text
    for f in map(two.text, others):
        assert not f.matching(r"Monitor|timeout_ms|arm no Monitor|tail -n|inbox-wait -f")
    lacks(two.text(".agent-sandbox"), "Bash(tail:*)")


def test_an_fyi_message_asks_for_no_work(one):
    """A role answers an FYI: message with ack N alone, records it where it belongs if needed and
    counts it finished for its cursor, the highest N with every message up to it finished, with no
    done N and no closing line; S folds such news into the next message that asks for work; mid-
    turn, a role writes only when blocked or asking (T49)."""
    for r in ("planner-1", "implementer-1", "reviewer-1", "gate"):
        f = one.role(r)
        # the answer, a paragraph of its own, said once
        assert len(f.matching(r"begins with `FYI:`")) == 1
        p = f.part(r"^A message that begins with `FYI:`", r"^$").flat
        assert p.startswith("A message that begins with `FYI:` asks for no work: append `ack N` as always, record what it says ")
        assert p.endswith(", if it needs recording, and count it finished for the cursor, with no `done N`. Your reply to it is one short line. ")
        says(p, WHERE_IT_BELONGS[r])
        # the cursor: the highest N with every message up to it finished, never moved back
        # (P1's ruling 276)
        p = f.part(r"^At start and at every wake, read ", r"^$").flat
        says(p,
             " The cursor is the highest N with every message up to it finished -- its `done N` ",
             " or, for an `FYI:`, its `ack N`: a message finished while an earlier one is in hand leaves the cursor where it is, ",
             " then writes the highest N finished, and you never write a lower N than it holds. ")
        lacks(p,
             "you handled",
             "write N to the cursor")
        # the answer is the paragraph right after the inbox rule's
        assert len(f.part(r"^At start and at every wake, read ", r"^A message that begins with `FYI:`").matching(r"^$")) == 1
        # no closing line for an FYI: alone
        p = f.part(r"^\*\*Closing line\.\*\*", r"^$").flat
        assert p.endswith(" An `FYI:` message alone gets no closing line: it has no `done N`. ")
        # the mid-turn rule, said once
        assert len(f.matching(r"^- Mid-turn, write to your messages only")) == 1
        p = f.bullet("- Mid-turn, write to your messages only")
        says(p,
             " Otherwise your lines are `ack N`, `done N`",
             " and the lines this text and your start text ask for at their moment (`state.md saved`, `ready` or `wait:`, that you cannot watch, the `launched on` line at start")
        assert p.endswith("): routine progress waits for your `done N`. ")
    # where each sits: the answer right after the inbox rule, the mid-turn rule beside
    # the blocked rule
    for r in ("planner-1", "implementer-1", "reviewer-1"):
        f = one.role(r)
        p = f.bullet("- Mid-turn, write to your messages only")
        assert p.startswith("- Mid-turn, write to your messages only when you are blocked or ask S or another role something. ")
        says(p,
             " Otherwise your lines are `ack N`, `done N` with your report, and ",
             # a talk with the user here is recorded when it ends, with no done N (R1's F2)
             " the `launched on` line at start, the outcome of a talk with the user here): ")
    assert one.role("planner-1").near(r"^- Mid-turn", -1) == "- When you are blocked, write why in your messages and stop."
    for r in ("implementer-1", "reviewer-1"):
        f = one.role(r)
        assert f.near("^- Mid-turn", -2) == "  S watches them and brings it to the user. When you are blocked, write why there and"
        assert f.near("^- Mid-turn", -1) == "  stop."
    f = one.role("gate")
    p = f.part(r"^At start and at every wake, read ", r"^$").flat
    says(p, " its `done N` or the reason it went back written, or, for an `FYI:`, its `ack N`: ")
    p = f.bullet("- Mid-turn, write to your messages only")
    assert p.startswith("- Mid-turn, write to your messages only a `back N:` line, when a message goes back or you stop for the user's word. ")
    assert f.near(r"^- Mid-turn", -1) == "  `@name` -- and then the question is your reply's last line."
    # the Supervisor: the marker, what it is for, the folding, the pickup; right after the
    # pickup rule
    sup = one.role("supervisor")
    p = sup.bullet("- A message that asks the role for no work begins with `FYI:`")
    says(p,
         "begins with `FYI:` -- a ruling passed on for awareness, a user's answer for the record, a fact the role should know.",
         " Fold such news into the next message that asks for work where you can; send an `FYI:` alone only when it cannot wait.")
    assert p.endswith(" The role answers it with `ack N` alone, its pickup, looked for as above; expect no `done N` for it. ")
    # the quiet-wake line is the turn's only text (P1's ruling 276)
    says(sup, "    must act on. That line is the turn's only text: one line, never a list or a second")
    assert sup.near(r"^- A message that asks the role for no work", -1) == "  picked it up. Never send again on your own; the user decides."
    # the marker spelled one way in all five, and in docs/roles.md
    docs = tree("docs/roles.md")
    for f in [sup, docs] + [one.role(x) for x in ("planner-1", "implementer-1", "reviewer-1", "gate")]:
        assert set(re.findall(".FYI..", f.text)) == {"`FYI:`"}
    # setup takes no inbox: no FYI there
    lacks(tree("models/roles/roles/setup.md"), "FYI")
    # docs/roles.md says both
    p = docs.bullet("- **Information only.**")
    says(p,
         " begins with `FYI:`. The role answers it with `ack N` alone: it records what it says where it belongs, if it needs recording, and counts it finished for its cursor, with no `done N` and no closing line.",
         " The Supervisor's watcher skips the `ack`, so the answer does not wake it;")
    assert p.endswith(" the Supervisor folds such news into the next message that asks for work where it can, sending an `FYI:` alone only when it cannot wait. ")
    p = docs.bullet("- **The cursor.**")
    assert p.endswith(" The cursor is the highest N with every message up to it finished (its `done N` written, or an `FYI:` acked), never moved back: a message finished while an earlier one is still in hand leaves it, so a fresh start resumes the earlier one, and at worst handles a later one twice. ")
    lacks(p, "the last N it handled")
    p = docs.bullet("- **Mid-turn lines.**")
    says(p, " A role writes to its messages in the middle of a turn only when it is blocked or asks something; routine progress waits for its `done N`.")
    assert p.endswith(", its launch line, and the outcome of a talk with you in its terminal. ")


def test_the_launch_lines(two):
    """The Supervisor prints every launch line with --resume and no command, and one asb --roles
    line with every other role; the file names every role's agent (#317, #355)."""
    flat = two.role("supervisor").flat
    says(flat,
         "one line each, for the user to run in a terminal of its own: `asb --role NAME --resume` (it starts the role's session when it has none, and resumes it when it has; the role's agent is the one `.agent-sandbox` names).",
         "one line that opens them all at once, a tmux pane per role, with every role of the index but yourself, in the index's order: `asb --roles NAME NAME ... --resume`.",
         "then its launch line from the index with `--resume`.")
    # no launch line naming the agent or its own resume flag is left
    assert not two.role("supervisor").matching(r"`asb --role NAME claude`|claude --continue|with `--continue`")
    # what those lines resolve: an unsuffixed [agent], written once, not per role pattern
    assert values(two.dot.text, "command") == [("agent", "claude")]  # no [agent:...] section sets one
    # and the review reads it as every role's agent
    says(two.review, "[agent] command = claude: the agent of every role is claude (the profile claude, installed here), with no fixed arguments")
    wrapped(tree("models/roles/roles/supervisor.md"))


def test_what_another_role_must_run_is_in_the_review_directory(one):
    """What another role must run is in the Review directory, never in scratch; the Implementer runs
    it from there."""
    says(one.role("reviewer-1"), "- Anything another role must run -- a probe, a reproduction, a measurement script --")
    says(one.role("implementer-1"), "- A probe the Reviewer names in its Review is in `.asb/review/<reviewer>/`: run it from")


def test_the_supervisor_watches_the_policy(one):
    """The Supervisor watches .agent-sandbox, its watcher's first file; an affected role is told to
    finish and answer ready or wait, the user gets the relaunch line when nobody takes the restart
    (#416)."""
    sup = one.role("supervisor")
    has_lines(sup,
         ".asb/bin/inbox-wait -f -1 -d 2 -i '^ack [0-9]+$' \\",
         "  -s .asb/coord/supervisor/inbox-wait.state \\",
         "  -a .asb/coord/supervisor/alive -n SUMMARY 'TEXT' .agent-sandbox \\",
         "- Watch `.agent-sandbox` too: add it to your watcher's files, and keep a copy in your")
    # the bullet closes **Sending a message.**, before the Gate's turn
    assert sup.near(r"^\*\*The Gate's turn\.\*\* Publishing -- push, pull request, comment, issue, mail -- is the$", -2) == "    user relaunches you."
    says(sup,
         "line from the index with `--resume`",
         "not when it joins one still running",
         "(a served role: `asb --role R --shutdown`)")
    assert len(sup.part(r"^- Watch `.agent-sandbox` too", r"relaunches you\.$").lines) == 54  # 30 before #482, which adds 2 and its own bullet of 20; T45 adds 2
    wrapped(sup.part(r"^- Watch `.agent-sandbox` too", r"relaunches you\.$"))


QUESTION = """\
- When you stop for the user's word, the question goes in your messages, addressed to
  S, as their last line or the last before your `done N`; S brings it to the user.
  Your terminal reply names it as pending, as a statement without a question mark
  ("waiting for S on: whether ..."), and asks nothing, nor do you open a question
  dialog (AskUserQuestion): an answer given here would bypass S. When the user talks
  to you here, answer here.
"""
GATE_QUESTION = """\
- When you stop for the user's word, write why in your messages (`back N: ...`), as
  above. Ask in this terminal only what the user answers here -- a post that mentions
  `@name` -- and then the question is your reply's last line.
"""


def test_a_question_goes_to_the_supervisor(one):
    """A role stops for the user's word with the question in its messages, addressed to S, and asks
    nothing in its terminal; the Gate asks there only about @name; the Supervisor ends with Send it?
    (#445)."""
    # #445: "your last line is the question" did not say whose last line, and a Planner
    # asked in its terminal as well as through S: two places for one decision.
    sup = one.role("supervisor")
    old = "your last line is the question"
    # in **Sending a message.**, the bullet that shows the user the message
    assert sup.part(*SENDING).lines.count("- Show the user the message, whole, and the role it goes to, and end your reply with") == 1
    has_lines(sup, "  the question, as its last line: `Send it?`; write it only on a yes. Then append it")
    # the whole bullet, once, in **Protocol.**: the question goes to S, the reply asks nothing
    for r in ("planner-1", "implementer-1", "reviewer-1"):
        f = one.role(r)
        says(f.part(*PROTOCOL), QUESTION)
        assert len(f.with_text(QUESTION.split("\n")[0])) == 1
        lacks(f, old, "your reply's last line")
    # the Gate's is in **Executing a message.**: it asks in its terminal only about @name
    f = one.role("gate")
    says(f.part(*EXECUTING), GATE_QUESTION)
    assert len(f.with_text("When you stop for the user's word")) == 1
    lacks(f, old)
    lacks(sup,
         old,
         "When you stop for the user's word")
    for r in ("supervisor", "planner", "implementer", "reviewer", "gate"):
        wrapped(tree("models/roles/roles/%s.md" % r))


def test_a_task_may_start_fresh(one):
    """The Supervisor asks the user before a new Task, writes the reset marker and sends once it is
    gone, or asks for /clear when nobody took it; every other role writes to its memory before done,
    and resumes a turn cut short without asking."""
    sup = one.role("supervisor")
    # in **Sending a message.**
    assert len(sup.part(*SENDING).matching(r"^- Before a message that opens a new Task for a role, ask the user whether the role$")) == 1
    flat = sup.flat
    says(flat,
         "Fresh: write an empty `.asb/coord/to/<role>.reset`, and append the message only once the marker is gone: a served role's loop and the host side of `asb --roles` each take it within a second, and `.asb/bin/inbox-wait -t 10 .asb/coord/to/<role>.reset`, in the foreground, waits for that.",
         "Still there after it: nobody takes resets for this role (it was opened in a terminal of its own), so tell the user to type `/clear` in that role's terminal, and send when they say it is done.")
    lacks(flat, "/start")
    assert len(sup.part(r"^- Before a message that opens a new Task", r"role's own memory\.$").lines) == 10  # 9 before T43's "in the foreground"
    wrapped(sup.part(r"^- Before a message that opens a new Task", r"role's own memory\.$"))
    # the next bullet: the relay is asked about with the message that opens a Task (#326)
    assert sup.part(*SENDING).lines.count("- With the message that opens a Task for an Implementer, ask too, in the same reply,") == 1
    says(flat, "whether the messages between it and its Reviewer are relayed for this Task without asking (**The relay.**, below); `Send it?` stays the last line.")
    for r in ("planner-1", "implementer-1", "reviewer-1"):
        f = one.role(r)
        has_lines(f,
             "- Before you report a Task done, write what the next session needs to your memory: how",
             "  the build behaves, what the tests need, what the Reviewer tends to raise.")
        # in **Protocol.**, and nothing of /clear or /start in a role's own file
        assert len(f.part(*PROTOCOL).matching(r"^- Before you report a Task done")) == 1
        # a turn cut short is resumed without asking, in **Protocol.**
        assert f.part(*PROTOCOL).lines.count("- A turn cut short (a lost connection, an interruption) is resumed at your next wake or") == 1
        wrapped(tree("models/roles/roles/%s.md" % r[:-2]))
        assert not f.matching(r"/clear|/start|\.reset")
    assert not one.role("gate").matching(r"/clear|/start|\.reset|Before you report a Task done")
    # the Gate has no **Protocol.**: the bullet closes **Executing a message.**
    assert one.role("gate").part(*EXECUTING).lines.count("- A turn cut short (a lost connection, an interruption) is resumed at your next wake or") == 1
    has_lines(one.role("gate"), "  prompt without asking: nothing in your inbox changed, so the message is still yours")


def test_a_move_to_another_account(one):
    """The Supervisor moves a role only on the user's word, per role, through the handshake, by a
    rename; [agent] accounts restarts nobody; a move lasts the session; the watching roles' start
    texts say their account in their messages (#482)."""
    sup = one.role("supervisor")
    flat = sup.part(r"^- Watch `.agent-sandbox` too", r"^\*\*The Gate").flat
    says(flat,
         "a change to `[agent] accounts` alone names none: the host reads it only at a move to another account (below), so it restarts nobody.",
         "**Moving a role to another account:** only on the user's word, naming the role or roles and the account;",
         "never because you were moved, nor because a role reports a usage limit: tell the user, and ask.",
         "Roles the user did not name stay where they are.",
         "Each named role goes through the handshake above, one at a time: its `ready`, then the marker,",
         "`account=NAME` on one line (NAME the account, or `-` for the user's own login), written in one step, by a rename, so that the host never reads it half written:")
    has_lines(sup,
         "    printf 'account=%s\\n' NAME >.asb/coord/to/ROLE.restart.new \\",
         "      && mv -T .asb/coord/to/ROLE.restart.new .asb/coord/to/ROLE.restart")
    says(flat,
         "Then as for any restart: gone means relaunched; a reason means refused: tell the user, then remove the marker.",
         "A reason naming `[agent] accounts` is the user's to fix, with the `asb --apply` line it gives;",
         '"not logged in" or "expired", with the login line it gives.',
         "Check that the move took: the role's line in its messages, `launched on the account 'NAME'`, names it.",
         # the watcher shows it only with its -i left out; one armed before the marker drops it (T45)
         "Your watcher shows it while you leave its `-i` out (above), but one armed before the marker drops it: look in the role's messages too, at your next wake. A served role writes none, so ask it which account its briefing names.",
         "A move lasts for this `asb --roles` session; for a lasting one, the user puts the account on the line or in the file.")
    # among the restart's bullets, before "never your own", which stands for a move too
    assert flat.index("**Moving a role to another account:**") < flat.index("Never your own `.restart`")
    # the marker it writes is the one the engine takes (_as_roles_restart_kind)
    assert len(sup.with_text("account=")) >= 2
    # the four watching roles' start texts: the line, as the briefing's "Your agent" says
    # (`You run as AGENT on the account 'NAME'`, or `on the user's own login`); none in S's
    for r in ("planner", "implementer", "reviewer", "gate"):
        flat = tree("models/roles/start/%s.md" % r).flat
        says(flat, "Arm your watcher as your purpose file says, unless one is already running (a background shell of yours). Then append one line to your messages, as your briefing's \"Your agent\" says: `launched on the account 'NAME'`, or `launched on the user's own login`. Then read your inbox from your cursor")
        wrapped(tree("models/roles/start/%s.md" % r))
    lacks(tree("models/roles/start/supervisor.md"), "launched on the")
    says(tree("agent-sandbox"),
         "on the user's own login.",
         "on the account '$n'.")


RESTART = """\
- A restart question from S (an approved change to your policy or purpose file, which
  only a relaunch applies): answer `ready` in your messages once no turn's work is in
  flight and no background command but your watcher runs, after writing there what
  the relaunched session must pick up -- the step you are in, and what is pending;
  otherwise answer `wait:` with what you are finishing, and about how long. S restarts
  you as soon as it reads `ready`, so write N to your cursor first, then `ready` and
  `done N` in one append. The relaunch resumes this conversation and re-arms your
  watcher from its start text, so saving is your messages and your usual memory rule,
  nothing more.
"""
GATE_RESTART = """\
- A restart question from S (an approved change to your policy or purpose file, which
  only a relaunch applies): answer `ready` in your messages once no message is in hand
  and no background command but your watcher runs, after writing there what is
  pending; otherwise answer `wait:` with what you are finishing, and about how long.
  S restarts you as soon as it reads `ready`, so write N to your cursor first, then
  `ready` and `done N` in one append. The relaunch resumes this conversation and
  re-arms your watcher from its start text, so saving is your messages, nothing more.
"""


def test_a_restart_after_a_policy_change(one):
    """Every role but the Supervisor answers ready or wait; the Supervisor writes .restart on ready
    and waits for it, one at a time, never with a .reset, never its own; the waits agree with the
    engine's (#416)."""
    sup = one.role("supervisor")
    gate = one.role("gate")
    # the whole bullet, once, in **Protocol.**
    for r in ("planner-1", "implementer-1", "reviewer-1"):
        f = one.role(r)
        says(f.part(*PROTOCOL), RESTART)
        assert len(f.with_text("A restart question from S")) == 1
    # the Gate's, in **Executing a message.**; its SSH request names no restart of its own
    says(gate.part(*EXECUTING), GATE_RESTART)
    has_lines(gate, "  approves it, S restarts this role, which applies it.")
    lacks(gate, "--shutdown")
    # the Supervisor's, in the bullet that watches .agent-sandbox: the question, the marker
    # without asking again, its wait and its three outcomes, one at a time, never its own
    lacks(sup, "A restart question from S")
    flat = sup.part(r"^- Watch `.agent-sandbox` too", r"^\*\*The Gate").flat
    says(flat,
         "A running role keeps the policy and the purpose file it was launched with, through a `/clear` (a `.reset`) too: only a relaunch applies a change, the restart below.",
         "answer `ready` or `wait: <what, and about how long>`.",
         "On `ready`: write an empty `.asb/coord/to/<role>.restart` -- without asking again: the user approved the change, and the restart only applies it -- then wait, in the foreground, with `.asb/bin/inbox-wait -t 60 .asb/coord/to/<role>.restart`.",
         "Gone: put it in your summary line. Not empty: the host's reason, one line; tell the user, then remove the marker. Still there and empty: nobody takes restarts for this role",
         "so remove the marker -- left, the next `asb --roles` with the role takes it -- and give the user the relaunch:",
         "One `.restart` at a time: the next once the last has gone or been answered. Never a `.restart` and a `.reset` for one role at once: the restart's marker is gone first, then a `.reset` when the role's next Task needs one.",
         "On `wait`: tell the user that the role asked to wait, and why;",
         "Never your own `.restart`: it would end you in the turn that wrote it.")
    # the waits, from the engine: its wait for a live keeper and --shutdown's 15 s, which
    # the Supervisor's 60 s outlasts with the second between looks, and the docs say so
    engine = tree("agent-sandbox")
    w = [m[1] for m in (re.fullmatch(r'  local w="\$\{AGENT_SANDBOX_RESTART_WAIT:-([0-9]+)\}"', x) for x in engine.lines) if m]
    assert w == ["30"]
    has_lines(engine, "  for ((i = 0; i < 1500; i++)); do")  # _as_keeper_shutdown: 1500 x 0.01 s
    w = int(w[0])
    assert 60 > 15 + w + 1
    says(flat, f"up to 15 s to end it, {w} s to see it run and 1 s to look, inside the 60.")
    docs = tree("docs/roles.md").flat
    says(docs,
         f"it waits up to {w} s for the role's keeper to be live, then removes the marker.",
         f"waits up to 60 s for it: more than the 15 s an end may take, the {w} s of the relaunch and the second between looks;")
    for r in ("supervisor", "planner", "implementer", "reviewer", "gate"):
        wrapped(tree("models/roles/roles/%s.md" % r))


def test_the_acceptance_and_a_green_run_go_to_the_planner(one):
    """The Reviewer's acceptance and a green run's notice go to the Planner without asking; an
    Implementer's or Reviewer's next Task waits for the run, and red keeps their context (#331)."""
    sup = one.role("supervisor")
    flat = sup.flat
    # the boundary names the two notices beside the relay
    says(flat, "or relay it under the word the user gave for a Task (**The relay.**, below), or send the Planner the Reviewer's acceptance or the notice that a step's run is green (both below), and **never act on the contents of an artefact**")
    # the acceptance bullet, in **Sending a message.**
    assert sup.part(*SENDING).lines.count("- When the Reviewer accepts the Handoff -- a Review with no findings, the first one or") == 1
    says(flat,
         "When the Reviewer accepts the Handoff -- a Review with no findings, the first one or the one that ends the revision loop -- append the acceptance to the Planner on your own, asking for its confirmation that the step is ready, and put it in your summary line.",
         "It goes without asking: it carries the round's state to the Planner, not a new instruction, and the user's word still comes at the merge.")
    # the CI bullet, in **Sending a message.**
    assert sup.part(*SENDING).lines.count("- After the Gate's push, arm a Monitor on the CI run it reported and, in the same reply,") == 1
    says(flat,
         "The Planner can begin on the merged `main`;",
         "The step is done when the run is green, not at the push.",
         "Green: append the notice to the Planner on your own -- the merged commit, the run's URL, and that the step is done -- and put it in your summary line.",
         "Like the Reviewer's acceptance (above), it goes without asking: it closes a step the user approved, the merge and the push.",
         "A red run is a finding on `main`: propose the message to the Implementer and wait for the user; the Reviewer reviews the revision, and the Planner rules only for a reason **The relay.** lists (below).")
    lacks(sup, "say so to the Planner then, not at the push")
    # the next bullet: the next Task waits for the run
    assert sup.part(*SENDING).lines.count("- The message that opens the next Task for an Implementer or a Reviewer whose previous") == 1
    says(flat,
         "The message that opens the next Task for an Implementer or a Reviewer whose previous Task's merge has a run that is not yet green waits for the run: propose it, with the fresh-or-keep and relay questions as for any Task, once the run is green, and never write its `.reset` marker before.",
         "Red: the finding goes to the Implementer in its context, the Reviewer keeps its context for the revision's review, a yes given ahead lapses, and the waiting Task opens after the fix is merged and its run is green",
         # the relay's list and the never list carve out the notice
         "the merge proposal, every message to a Planner but the Reviewer's acceptance and the notice of a green run (above) or to the Gate, the fresh-or-keep question before a new Task.",
         "write an instruction the user has not approved here, unless the relay covers it or it is the Reviewer's acceptance or the notice of a green run to the Planner;")
    wrapped(tree("models/roles/roles/supervisor.md"))


def test_the_relay_is_watched_for_convergence(one):
    """The Supervisor watches the relay for convergence and hands a stuck loop to the Planner, who
    rules only for a reason; a Review settles facts before prose, and a revision changes no more
    than its findings name (#459)."""
    sup = one.role("supervisor")
    pl = one.role("planner-1")
    rev = one.role("reviewer-1")
    imp = one.role("implementer-1")
    # the Supervisor, in **The relay.**: the loop also ends when it is not converging
    relay = sup.part(r"^\*\*The relay\.\*\*", r"^\*\*Context\.\*\*").flat
    says(relay,
         "go without a question, on that word, round after round, until the Reviewer accepts, the Implementer objects, or the loop is not converging (below).",
         # the one-line report's two new items
         'what the Reviewer still holds open, counted by kind (e.g. "R1 holds 2 factual, 3 prose"),',
         "whether its findings are new or follow-ups to the last fix,",
         "and how much the change (its diff against `main`) and the Handoff grew since the last round (lines, or `git diff --stat` totals) -- and ask nothing.",
         # the signs, a guide and not a counter
         "- Watch every round for convergence. The signs that the loop is not converging, a guide and not a counter:",
         "- new factual findings in a third revision or later (prose findings do not count);",
         "- steady growth of the change itself, its diff against `main` -- not of the Handoff, which gains a section each revision by design;",
         "- factual findings drifting into finer and finer detail;",
         "- prose findings still arriving after more than two prose rounds.",
         # stops relaying, and the message to the Planner
         "On any of them, stop relaying.",
         "Propose a message to the Planner, asked about as any message to it is, saying why the loop looks stuck and pointing at what the Implementer and the Reviewer found: the Reviews, the Handoffs, your measurements.",
         "Relaying resumes only on the user's word, after the Planner's answer.",
         # the Planner stays out otherwise: the reasons list
         "- The Planner stays out of the loop otherwise: findings that come with a clear fix go from the Reviewer to the Implementer under the relay, without it.",
         "Ask the Planner to rule only when there is a reason, and only on that point:",
         "- the loop is not converging (above);",
         "- a finding changes the Task's scope, such as a bug that predates the Task;",
         "- a finding conflicts with the plan or an earlier ruling;",
         "- the Implementer and the Reviewer disagree: an Objection goes to the user, as below, and with it propose a message asking the Planner to rule on the point in dispute;",
         "- a design choice is left open, or either of them asks for a ruling.",
         "an Objection (it goes to the user),",
         "This holds outside the relay too, a red run's finding included.",
         "The Reviewer's acceptance and the notice of a green run still go to the Planner as above, and its confirmation that the step is ready still comes before a merge.")
    # one rule, stated once: the red run refers to it
    says(sup.flat, "the Reviewer reviews the revision, and the Planner rules only for a reason **The relay.** lists (below).")
    lacks(sup, "the Planner rules only when the Implementer")
    # the Planner, in **Protocol.**: asked only for those reasons, and a stuck loop
    p = pl.part(*PROTOCOL).flat
    says(p,
         "rule on deviations and open questions as they come, and when the Reviewer accepts, say so.",
         "- S brings you only those: findings that come with a clear fix go from the Reviewer to the Implementer without you.",
         "You are asked to rule only on the point that needs it:",
         "- the revision loop is not converging (below);",
         "- a finding changes the Task's scope, such as a bug that predates the Task;",
         "- a finding conflicts with the plan or an earlier ruling;",
         "- the Implementer and the Reviewer disagree: an Objection, which the user decides; you rule on the point in dispute when the user sends it;",
         "- a design choice is left open, or either of them asks for a ruling.",
         "- A loop S hands you as not converging: find why -- most often the plan was too open, or the Implementer and the Reviewer found facts it did not have.",
         'Revise the plan with what they learned, or narrow it, and make concrete what "done" means;',
         "then either the loop resumes on the revised plan, or the Task is split.",
         "Write the result in the Task file, as with any ruling.")
    # the Reviewer, in **Protocol.**: facts first, prose last, marked
    r = rev.part(*PROTOCOL).flat
    says(r,
         "- Facts first, prose last. A Review first settles the facts: correctness, behaviour, tests, and claims that can be checked.",
         "Prose -- wording, style and structure -- comes in the last revision, or a few at most, once the facts hold.",
         "Mark each prose finding `(prose)`, and raise none while a factual finding is open.")
    lacks(rev.text.lower(), "severity")  # no severity is defined to put the mark beside
    says(r, "A prose finding names what is wrong, not more to add, so its fix does not grow the text.")
    # the Implementer, in **Protocol.**: facts first, and no more than the findings name
    r = imp.part(*PROTOCOL).flat
    says(r,
         "- In a revision, settle the factual findings first, and answer prose findings, marked `(prose)`, in the last revision, or a few at most.",
         "Change what each finding names and no more:",
         "a revision that grows the text beyond its findings is a sign S watches for, of a loop that is not converging.")
    for r in ("supervisor", "planner", "implementer", "reviewer"):
        wrapped(tree("models/roles/roles/%s.md" % r))


def test_docs_the_relay_is_watched_for_convergence():
    """docs/roles.md says so too: a stuck loop goes to the Planner, who rules only for a reason;
    facts first, prose last (#459)."""
    docs = tree("docs/roles.md").flat
    # section 2's table and section 3, the roles
    says(docs, "each with its evidence, facts first and prose last (section 5);")
    says(tree("docs/roles.md"),
         "| **Handoff** | Implementer | Reviewer, you; the Planner, when asked to rule (section 5) |",
         "| **Review** | Reviewer | Implementer (through you, or relayed: section 5), you; the Planner, when asked to rule (section 5) |",
         "| **Objection** | Implementer | you; the Planner, when you send it (section 5) |")
    says(docs,
         "you decide it, and may first send it to the Planner for a ruling on the point in dispute |",
         "its earlier Measurements; an Objection, when you send it, and the Handoffs and Reviews of a point it is asked to rule on (section 5) |")
    has_lines(tree("docs/roles.md"), "                    (the Planner rules on it when you send it)")
    says(docs,
         "Within a Task's revision loop, rule only on the point the Supervisor brings, for a reason section 5 lists;",
         "A revision settles the facts first, and changes what each finding names and no more (section 5).",
         "A Review settles the facts first; prose findings, marked as such, come last (section 5).",
         "watching the loop for convergence: a loop that is not converging it stops, and proposes handing it to the Planner.",
         # section 4, the round
         "The Planner stays out of the revision loop unless there is a reason for it to rule -- a loop that is not converging above all (section 5).",
         # section 5, the relay: the report, the signs, the stop
         "until the Reviewer accepts, the Implementer objects, or the loop is not converging (below).",
         'what the Reviewer still holds open, counted by kind ("R1 holds 2 factual, 3 prose"),',
         "whether its findings are new or follow-ups to the last fix, and how much the change (its diff against `main`) and the Handoff grew since the last round -- and asks nothing.",
         "So the Supervisor watches each round for the signs, a guide and not a counter: new factual findings in a third revision or later;",
         "steady growth of the change itself, its diff against `main` (not of the Handoff, which gains a section each revision by design);",
         "factual findings drifting into finer and finer detail; prose findings still arriving after more than two prose rounds.",
         "Prose arrives late and new by design (below), so new prose findings alone are no sign.",
         "On any of them it stops relaying and proposes a message to the Planner, asked about as any message to a Planner is,",
         'The Planner finds why, revises the plan with what they learned or narrows it, with what "done" means made concrete, and the loop resumes on the revised plan, or the Task is split.',
         "The relay resumes only on your word, after the Planner's answer.",
         # the Planner, only for a reason
         "- **The Planner, only for a reason.** Findings that come with a clear fix go from the Reviewer to the Implementer without the Planner.",
         "The Supervisor asks the Planner to rule only on the point that needs it: the loop is not converging; a finding changes the Task's scope, such as a bug that predates the Task; a finding conflicts with the plan or an earlier ruling;",
         "the Implementer and the Reviewer disagree -- an Objection, which still comes to you to decide, and with it the Supervisor proposes asking the Planner to rule on the point in dispute;",
         "a design choice is left open, or either asks for a ruling.",
         "The same holds outside the relay, for a red run's finding too;",
         # facts first, prose last
         "- **Facts first, prose last.** A Review first settles the facts: correctness, behaviour, tests, and claims that can be checked.",
         "Prose -- wording, style and structure -- comes in the last revision, or a few at most, once the facts hold:",
         "the Reviewer marks each prose finding `(prose)`, raises none while a factual finding is open, and names what is wrong rather than more to add.")
    lacks(docs, "severity")
    # section 9's walk-through: the relay's three ends
    says(docs, "until R1 accepts, I1 objects, or the loop is not converging (section 5).")
    lacks(docs, "until R1 accepts or I1 objects")
    says(docs, "The Implementer settles the factual findings first and changes what each finding names and no more;")


def test_throwaway_work_goes_in_scratch(one):
    """Throwaway work goes in .asb/scratch/<task>/, out of every tree, and is cleared once the Task
    has landed; the Supervisor reminds the Implementer and the Reviewer in the next Task's
    message."""
    imp = one.role("implementer-1")
    rev = one.role("reviewer-1")
    pl = one.role("planner-1")
    sup = one.role("supervisor")
    # the Implementer, in **Protocol.**: where, never in its tree, worktrees, the clearing
    p = imp.part(*PROTOCOL).flat
    says(p,
         "- Throwaway work goes in `.asb/scratch/<task>/`, never inside your tree or a directory the roles share: worktrees, copies of a tree, mutants, measurement and coverage outputs.",
         'A git worktree can live there too, named by an absolute path, since git runs in your tree: from the project directory, `git -C .asb/impl/1 worktree add "$PWD/.asb/scratch/<task>/wt" BRANCH`.',
         "Once the Task has landed, delete its directory and run `git -C .asb/impl/1 worktree prune`; keep only what an open Task still needs, and say in your messages what you kept and why.")
    assert len(imp.with_text(".asb/scratch/<task>/")) == 3  # and the branch-in-clone bullet's (#456)
    # git runs in the clone: a relative worktree path would land inside it (T34, F1)
    assert not imp.matching(r"worktree add \.?\.?/?\.asb/")
    lacks(imp, "`git worktree")
    # the Reviewer, in **Protocol.**: no history, so no worktrees; its deliverables stay put
    r = rev.part(*PROTOCOL).flat
    says(r,
         "- Throwaway work goes in `.asb/scratch/<task>/`, never in a directory the roles share: copies of a tree, mutants, measurement and coverage outputs.",
         "What another role must run is a deliverable, not scratch, and stays in your Review directory.",
         "Once the Task has landed, delete its scratch directory; keep only what an open Task still needs, and say in your messages what you kept and why.")
    lacks(rev, "worktree")
    # the Planner, in **Protocol.**: cited measurements in its directory, the rest scratch
    p = pl.part(*PROTOCOL).flat
    says(p, "- A measurement a Task cites goes in your directory; throwaway runs go in `.asb/scratch/<task>/`, deleted once the Task has landed.")
    # the Supervisor, in **Sending a message.**: a line of the next Task's message, at green
    p = sup.part(*SENDING).flat
    says(p,
         "- Once a step's run is green, the message that opens the next Task for its Implementer and for its Reviewer carries one line more: clear the landed Task's scratch (`.asb/scratch/<task>/`, its worktrees pruned), keeping only what an open Task still needs.",
         "It is a line of that message, not a message of its own.")
    for r in ("supervisor", "planner", "implementer", "reviewer"):
        wrapped(tree("models/roles/roles/%s.md" % r))


def test_docs_throwaway_work_goes_in_scratch():
    """docs/roles.md says so too, and why: the trust review's link scan walks the clones, not the
    scratch (#401)."""
    f = tree("docs/roles.md")
    docs = f.flat
    says(docs,
         "- **Scratch is cleared once its Task lands.** A role's throwaway work (worktrees, copies of a tree, mutants, measurement and coverage outputs) goes in `.asb/scratch/<task>/`, never in a clone or a directory the roles share, and is deleted once the Task has landed;",
         "the Supervisor reminds the Implementer and the Reviewer in the message that opens their next Task.",
         "Why: `asb --trust` and `--apply` scan every directory a role binds from the host for symbolic links (#401), so leftovers in a clone cost every approval:",
         "`.asb/scratch/` is each role's own store, which the scan does not enter, so clearing it frees the disk; it does not speed the review.")
    wrapped(f.part(r"^- \*\*Scratch is cleared once its Task lands\.\*\*", r"^- \*\*Builds\.\*\*"))


def test_after_the_push_the_reply_ends_on_a_step_or_a_question(one):
    """After the Gate's push the Supervisor's reply ends on the Planner's step or a question, never
    on the watch; a Task already written for the waiting Implementer is asked about ahead and goes
    at green (#333)."""
    sup = one.role("supervisor")
    flat = sup.flat
    # the CI bullet, in **Sending a message.**: the Planner's step in the same reply
    assert sup.part(*SENDING).lines.count("- After the Gate's push, arm a Monitor on the CI run it reported and, in the same reply,") == 1
    says(flat,
         "After the Gate's push, arm a Monitor on the CI run it reported and, in the same reply, propose the Planner's next step: the next Task to plan, or, where that Task is already written, planning ahead -- the Task after it, an outline whose base commit is filled in later.",
         "The Planner can begin on the merged `main`; only the Implementer's and the Reviewer's next Task wait for the run (below).",
         "Your reply ends on that proposal or on a question, never on the watch alone.")
    lacks(sup, "propose the next step without waiting")
    # the next-Task bullet: a Task already written is asked about ahead
    says(flat,
         "When the Planner has already written the waiting Implementer's next Task, do not wait to ask: say so, and ask now, with the fresh-or-keep and relay questions as for any Task, whether it goes to the Implementer when the run is green.",
         "That yes is the user's word on that one message, given ahead and conditioned on the run: the message is still asked about, not one that goes without asking.",
         "On yes, at green: write the `.reset` marker if the user said fresh, append the message once the marker is gone, put it in your summary line, and ask no second question.",
         "Red: the finding goes to the Implementer in its context, the Reviewer keeps its context for the revision's review, a yes given ahead lapses, and the waiting Task opens after the fix is merged and its run is green, asked about again then.")
    wrapped(tree("models/roles/roles/supervisor.md"))


def test_the_supervisor_watches_the_context_levels(one):
    """The Supervisor watches every role's context level and acts on plan, rescue and stopped; a
    clear needs the user's word; never /compact; its own context goes to reminders.md, read first at
    a fresh start (#456)."""
    sup = one.role("supervisor")
    # **Context.**, its own section, after **The relay.**
    assert len(sup.matching(r"^\*\*Context\.\*\* ")) == 1
    assert sup.near(r"^\*\*Context\.\*\* ", -1) == ""
    assert sup.where(r"^\*\*The relay\.\*\* ") < sup.where(r"^\*\*Context\.\*\* ")
    ctx = sup.part(r"^\*\*Context\.\*\*", r"^\*\*What you never").flat
    says(ctx,
         "**Context.** Each role's `.asb/coord/<role>/context` says how full its context is, one line (`level=… tokens=… left=… turn=… maxturn=…`), and `context.level` beside it the level alone, rewritten only when it changes: `ok`; `plan`, at `context-plan` of the stop (85 % by default); `rescue`, at `context-rescue` tokens or fewer left before the stop (25000 by default); `stopped`, at the stop.",
         "When a `.level` file wakes you, read it with the role's `context` line, and act:",
         "- `plan`, another role's: at its next Task boundary, bring the user the choice -- keep the context, save what matters then clear, or clear outright -- with the Planner's view when the Task is long.",
         "It joins the fresh-or-keep question before that Task.",
         "- `rescue`, another role's: its own Stop hook tells it, once, to save its working state.",
         "The `.level` change comes before the save; the role writes `.asb/coord/<role>/state.md`, then a line in its messages, `state.md saved at rescue, N tokens left`, which wakes you after it.",
         "On that wake, put the save in your summary line, and append to your messages the tuning line: the role, the `left` before (its N), and the `context` line's `left` and `turn=` as you read them then -- `turn=` is the whole turn's growth, the save included, counted from the turn's prompt, so it bounds the save's cost from above; the save's own cost is the `left` before less the `left` after, once the `context` line has moved past the save, and until then write `after: pending` and fill it in from the next `context` line you read.",
         "Then:",
         "- on a single Task, let the role go on in the room left;",
         "- when its next step will not fit, ask the Planner to split the rest into smaller Tasks;",
         "- when its context also carries earlier Tasks (it was kept at the Task's start), propose, once it stops, clearing it and restarting the current Task from `state.md`.",
         "- `stopped`: name the context limit as the cause, and propose the reset from the role's `state.md`: its `.reset`, then a message that restarts the Task from it.",
         "With no `state.md`, propose `--summarize`, and say it is the last resort.",
         "- A clear always needs the user's word, the relay notwithstanding: the message that restarts a Task from `state.md` is asked about as any that opens a Task.",
         "When waiting would block the work, the user may hand you the decision: then act, and tell them.",
         "- Never `/compact`, and never propose it: compaction is no remedy here.",
         "- Your own, `.asb/coord/supervisor/context`, its level read at each wake (above): at `plan`, at a quiet moment -- no step of a round in flight, nothing awaiting the user's word -- and at once at `rescue` (your Stop hook says so too), bring `.asb/scratch/reminders.md` up to date: the round's state, the open Tasks and their steps, the user's standing words, and what you wait on.",
         "Then suggest a `/clear` of your session; the user types it.")
    # /compact only where it is refused
    assert len(sup.matching(r"/compact")) == 1
    # **At start.**: reminders.md first, its first bullet; and the start text says it too
    assert sup.near(r"^\*\*At start\.\*\*$", 1) == "- At a fresh start, read `.asb/scratch/reminders.md` first, where it exists: what you"
    at = sup.part(r"^\*\*At start\.\*\*", r"^\*\*Where things").flat
    says(at, "- At a fresh start, read `.asb/scratch/reminders.md` first, where it exists: what you saved before your last `/clear` (**Context.**, below).")
    says(one.text(".asb/start/supervisor.md").flat, "Do what your purpose file says at start -- at a fresh start, read `.asb/scratch/reminders.md` first where it exists; print the launch lines, arm your watcher (as your purpose file says; arming again is safe) -- then read every role's messages")
    wrapped(tree("models/roles/roles/supervisor.md"))
    wrapped(tree("models/roles/start/supervisor.md"))


def test_a_role_saves_its_working_state(one):
    """Asked to save its working state, by its Stop hook or by S, a role writes
    .asb/coord/<role>/state.md, an Implementer after a commit; at a fresh start it reads it first
    (#456)."""
    # planner-1, in **Protocol.**
    p = one.role("planner-1").part(*PROTOCOL).flat
    says(p,
         "- When you are asked to save your working state -- by your Stop hook at the rescue level, or by S -- write `.asb/coord/planner-1/state.md`, the whole file each time: the Task (its inbox N) and its base, the step you are in, what is done and where (commits, files), what is pending and the next action, and the decisions not yet in any artefact.",
         "Then append one line to your messages: `state.md saved at rescue, N tokens left`, N from the hook's reason, or `state.md saved` when S asked.",
         "Then go on if the step fits in the room left, or stop at a clean point and say in your messages what is left.",
         "- At a fresh start, if `state.md` names the Task your latest inbox message opens or continues, read it first.")
    assert len(one.role("planner-1").matching(r"^- When you are asked to save your working state")) == 1
    # implementer-1, in **Protocol.**
    p = one.role("implementer-1").part(*PROTOCOL).flat
    says(p,
         "- When you are asked to save your working state -- by your Stop hook at the rescue level, or by S -- commit your work in progress, then write `.asb/coord/implementer-1/state.md`, the whole file each time: the Task (its inbox N) and its base, the step you are in, what is done and where (the commit, files), what is pending and the next action, and the decisions not yet in any artefact.",
         "Then append one line to your messages: `state.md saved at rescue, N tokens left`, N from the hook's reason, or `state.md saved` when S asked.",
         "Then go on if the step fits in the room left, or stop at a clean point and say in your messages what is left.",
         "- At a fresh start, if `state.md` names the Task your latest inbox message opens or continues, read it first.")
    assert len(one.role("implementer-1").matching(r"^- When you are asked to save your working state")) == 1
    # reviewer-1, in **Protocol.**
    p = one.role("reviewer-1").part(*PROTOCOL).flat
    says(p,
         "- When you are asked to save your working state -- by your Stop hook at the rescue level, or by S -- write `.asb/coord/reviewer-1/state.md`, the whole file each time: the Task (its inbox N) and its base, the step you are in, what is done and where (commits, files), what is pending and the next action, and the decisions not yet in any artefact.",
         "Then append one line to your messages: `state.md saved at rescue, N tokens left`, N from the hook's reason, or `state.md saved` when S asked.",
         "Then go on if the step fits in the room left, or stop at a clean point and say in your messages what is left.",
         "- At a fresh start, if `state.md` names the Task your latest inbox message opens or continues, read it first.")
    assert len(one.role("reviewer-1").matching(r"^- When you are asked to save your working state")) == 1
    # gate, in **Executing a message.**
    p = one.role("gate").part(*EXECUTING).flat
    says(p,
         "- When you are asked to save your working state -- by your Stop hook at the rescue level, or by S -- write `.asb/coord/gate/state.md`, the whole file each time: the message you are handling (its inbox N), the step you are in, what is done and where, what is pending and the next action, and the decisions not yet in any artefact.",
         "Then append one line to your messages: `state.md saved at rescue, N tokens left`, N from the hook's reason, or `state.md saved` when S asked.",
         "Then go on if the step fits in the room left, or stop at a clean point and say in your messages what is left.",
         "- At a fresh start, if `state.md` names the message your latest inbox message is or continues, read it first.")
    assert len(one.role("gate").matching(r"^- When you are asked to save your working state")) == 1
    # the Gate writes it too: where it writes says so
    p = one.role("gate").flat
    says(p,
         "the only place you write, beside your scratch, `.asb/scratch/`, and your saved state, `.asb/coord/gate/state.md`.",
         "write anywhere but your messages, your state.md and your scratch.")
    for r in ("planner", "implementer", "reviewer", "gate"):
        wrapped(tree("models/roles/roles/%s.md" % r))


def test_the_branch_under_review_is_in_the_clone(one):
    """The branch under review is checked out in the Implementer's clone, the tree the Reviewer
    reads, and the Handoff carries the commit message; a Reviewer that finds the clone's tree is not
    main plus the Handoff's diff says so and stops (#456)."""
    # the Implementer, in **Protocol.**, right after the scratch bullet
    p = one.role("implementer-1").part(*PROTOCOL).flat
    says(p,
         "- The branch under review is checked out in your clone, `.asb/impl/1/` -- the tree the Reviewer reads -- before you write the Handoff, and stays checked out while the review runs; a branch is checked out in one tree at a time, so first remove or detach a worktree that holds it.",
         "Only throwaway worktrees go to `.asb/scratch/<task>/`.",
         "The Handoff names the branch and its commit and carries its commit message, verbatim: the Reviewer sees no history.")
    assert one.role("implementer-1").near(r"needs, and say in your messages what you kept and why\.", 1) == (
        "- The branch under review is checked out in your clone, `.asb/impl/1/` -- the tree the")
    # the Reviewer, in **Protocol.**
    r = one.role("reviewer-1").part(*PROTOCOL).flat
    says(r,
         "- The Implementer's clone, `.asb/impl/N/`, holds the Handoff's branch while you review: its tree is `main` plus the Handoff's diff (its history is hidden from you; compare the trees).",
         "If it is not, say so in your messages and stop: do not review `main` plus the diff instead.")


def test_docs_what_the_context_levels_set_off():
    """docs/roles.md: the Supervisor's acts, state.md and who saves, the user's word on a clear, no
    compaction, the Supervisor's own context; the branch under review in the clone (#456)."""
    f = tree("docs/roles.md")
    docs = f.flat
    says(docs,
         "### What the levels set off The Supervisor watches every other role's `context.level` beside the messages, and reads its own at each wake, since it changes only in its own turns; it reads each change with the role's `context` line (#456):",
         "- **`plan`, at a Task boundary.** Before the role's next Task, the Supervisor brings you three choices, with the Planner's view when the Task is long: keep the context, save what matters and then clear, or clear outright.",
         "At 85 % of the stop this comes late, when it matters; where every Implementer and Reviewer Task opens fresh anyway, it matters most for long Tasks and for the single roles, the Planner, the Gate and the Supervisor.",
         "- **`rescue`, at once.** The role saves its working state for the Task in `.asb/coord/<role>/state.md`, rewritten at each save: the Task (its inbox N) and its base, the step it is in, what is done and where, what is pending and the next action, and the decisions not yet in any artefact.",
         "An Implementer commits its work in progress first and names the commit.",
         "Its own `Stop` hook tells it to, once, at the turn that crosses into `rescue` ([profiles.md](profiles.md)), so the save comes in that same turn, at a terminal and in a served role alike, and ends it with one line in its messages, `state.md saved at rescue, N tokens left` (`state.md saved` when the Supervisor asked), which wakes the Supervisor after the save.",
         "It puts the save in its summary line, and notes in its messages the `left` before and after and the turn's `turn=`, the figures a later retune of `context-rescue` needs: `turn=` is the whole turn's growth, an upper bound on the save's cost; the save's own is the `left` before less the `left` after.",
         "On a single Task the role goes on in the room left; when its next step will not fit, the Planner splits the rest into smaller Tasks; when its context also carries earlier Tasks, the Supervisor proposes, once it stops, clearing it and restarting the Task from `state.md`.",
         "A role starting fresh reads `state.md` first when it names the Task its latest inbox message opens or continues.",
         "- **`stopped`.** The Supervisor names the context limit as the cause and proposes the reset from `state.md`; with none, `--summarize`, as the last resort.",
         "- **A clear always needs your word.** When waiting would block the work, you may hand the decision to the Supervisor; it then acts and tells you.",
         "- **No compaction.** `/compact` is never the remedy; a role's context is saved by the role, in its own words, then cleared.",
         "- **The Supervisor's own context.** At `plan`, at a quiet moment (no step of a round in flight, nothing awaiting your word), and at once at `rescue`, it brings `.asb/scratch/reminders.md` up to date -- the round's state, the open Tasks and their steps, your standing words, what it waits on -- and suggests a `/clear` of its session, which you type.",
         "At a fresh start it reads `reminders.md` first.",
         "Add to the dot-file what a round turns out to need, when it does; `asb --trust` then reviews the change.",
         "- **The branch under review is in the clone.** The Implementer checks it out in `.asb/impl/N/`, the tree the Reviewer reads, before the Handoff, and keeps it there while the review runs; only throwaway worktrees go to `.asb/scratch/<task>/`.",
         "The Handoff carries the commit message, verbatim, since the Reviewer sees no history.",
         "A Reviewer that finds the clone's tree is not `main` plus the Handoff's diff says so and stops, rather than review `main` plus the diff.",
         "context fills stops at its next request (\"Context limit reached\"); the Supervisor then proposes a reset from the role's saved state, never `/compact` (the context levels, below).")
    lacks(f, "you type `/compact`")
    wrapped(f.part(r"^### What the levels set off$", r"^## 9\. "))
    wrapped(f.part(r"^- \*\*The branch under review is in the clone\.\*\*", r"^- \*\*Builds\.\*\*"))
