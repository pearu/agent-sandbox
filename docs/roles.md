# Roles: Planner, Implementer, Reviewer, Supervisor, Gate -- and you

A way to work on one project with several AI agents at once, each with a job and a
boundary: Planners work out what to do, Implementers do it, Reviewers check it, a
Supervisor coordinates them, and a Gate publishes what you accept. You decide, from the
Supervisor's terminal, and every message between the roles passes your approval there:
one by one, or, for the revisions between an Implementer and its Reviewer within a Task,
once, when the Task opens; two notices to the Planner, the Reviewer's acceptance and a
merged step's green CI run, go on their own (section 5). `asb --init roles` sets a
project up for it; this page says what each role may do, how the work moves, and how to
run a round. Why it is built this way is in [design.md](design.md#the-roles-model).

## 1. What a role is

One sandbox keeps a project apart from your other projects. Within a project, sessions
share everything -- right for one person working alone, wrong once sessions have
different jobs: an Implementer's memory and conversations hold its reasoning, tried
paths included, and a Reviewer should judge the change against `main`, not against how
the Implementer got there.

A **role** is a named, persistent instance of a project with a policy of its own
(`asb --role NAME`): its own memory, its own transcripts, and the paths and network its
section of `.agent-sandbox` gives it. Four rules hold throughout:

1. **A role is its inputs and its outputs.** It reads its inputs, writes its outputs,
   and has nothing else.
2. **The boundary is enforced; the purpose is told.** What a role *cannot* do is a
   mount, a refused request or a missing credential, held outside the agent. What a role
   is *for* -- report, do not fix; ask before installing -- is in its purpose file,
   which the agent is given at every start. This page says which is which, every time.
3. **You are between every pair of roles.** A role that writes an artefact says where,
   and hands it to nobody; a role reads one when its inbox tells it to, and only the
   Supervisor writes the inboxes, each message after you approved it, or, within a Task
   you opted in to the relay, on the word you gave when it opened, but for two notices
   to the Planner that go on their own (section 5). You read the artefact first, or,
   under the relay, as it goes by. The inboxes' writer is enforced (section 5); the rest
   is told: the artefact directories are readable to every role.
4. **A claim is its role's until the role marks it verified.** Before a role states
   something about your host, setup or install -- how you installed asb, what runs
   there -- it checks it, and what it cannot check from inside its sandbox it says as a
   condition, never as a fact; what it verified it marks "(verified: ...)", with what it
   ran or read. The Supervisor keeps the mark when it brings you a role's claim, so you
   see which is checked and which is the role's word alone. This is told, in every
   purpose file.

## 2. The artefacts

Everything the roles exchange is a file under `.asb/` in the repository, so the sandbox
can bind it and you can read it; `.asb/` is kept out of git. Each instance writes in a
directory of its own, read-only to the others, and `.asb/coord/COORDINATION.md` says
which is whose.

| artefact | written by | read by | what it is |
|---|---|---|---|
| **Statement** | Planner | Implementer, Reviewer, you | the problem: what is to be achieved, under which requirements and restrictions; the options considered and the one you chose, with the reasons |
| **Task** | Planner | one Implementer, Reviewer, you | the Statement, or one Implementer's part of it (`.asb/plan/planner-1/tasks/I1.md`), naming the Implementer the Planner wants |
| **Handoff** | Implementer | Reviewer, you; the Planner, when asked to rule (section 5) | what was done, how, what was not and why; the branch, and the diff against `main` -- an environment change included, as the specification's diff |
| **Review** | Reviewer | Implementer (through you, or relayed: section 5), you; the Planner, when asked to rule (section 5) | findings against the Statement and the current state, each with its evidence, facts first and prose last (section 5); suggestions; what it could not investigate and would need |
| **Objection** | Implementer | you; the Planner, when you send it (section 5) | a finding the Implementer holds to be wrong, with the reasons -- to you, not to the Reviewer; you decide it, and may first send it to the Planner for a ruling on the point in dispute |
| **Decision** | you | Planner, and whoever it addresses | the option chosen, an objection upheld or overruled, a change of direction |
| **Measurements** | Planner | Planner, you | what the Planner measured to compare the options, kept for the next round |
| **Messages** | each role, its own file | every role, you | what a role is doing, what it needs, what it wrote and where; `ack N` and `done N` for its inbox (section 5) |
| **Instructions** | the Supervisor, each one approved by you, or relayed on the word you gave for the Task (section 5) | the role it is for | the next step for one role, numbered `## N`, in that role's inbox `.asb/coord/to/<role>.md` (section 5) |
| **Scratch** | each role | that role only | test scripts, probes, notes, worktrees, measurements, drafts: `.asb/scratch/`, private to each role at the same path, kept across its launches; the session's start line names it as kept, and `~/.cache` and `/tmp` as gone at exit (#435) |

Every instance has a **handle** you and the roles address it by: `P1`, `P2`, `I1`, `I2`,
`R1`, `S`, `G`. The dot-file keeps the names (`implementer-1`); the purpose file says
"you are `implementer-1`, called I1". The handle is what makes your sentences short.

## 3. The roles

For each role: its purpose, its inputs and outputs, what it may and may not do, and for
every "may not" whether the sandbox **enforces** it or its purpose file **tells** it.
Every role but the Supervisor, the Gate and setup may run as several instances, each a
sandbox of its own with its own memory: a Planner that works in one field keeps that
field's knowledge, and its material -- documents, another project's sources -- is a
read-only line in its own section, so no other instance loads it. The Supervisor is one:
the terminal you stay in. The Gate is one: the only way out.

### Planner

**Purpose.** Compose the Statement of a problem from what you bring -- feedback, an
issue, a feature request. Research the code base and the material outside; lay out the
options, each with its consequences, and recommend one. Help you decide: answer
questions, measure what a decision needs. Then write the final Statement, and the
Tasks. Within a Task's revision loop, rule only on the point the Supervisor brings,
for a reason section 5 lists; a loop that is not converging comes back to it, to
revise or narrow the plan, or to split the Task.

| | |
|---|---|
| inputs | `main`, built; the project's documents and issues; its field's material; your questions and Decision; its earlier Measurements; an Objection, when you send it, and the Handoffs and Reviews of a point it is asked to rule on (section 5) |
| outputs | the Statement and the Tasks; the Measurements; its Messages |
| may | read everything in the project and on the web; run the code and write probes, in its scratch |
| may not | change the code (**enforced**: the project is read-only to it); publish -- an issue, a comment, a push (**enforced**: its network reads and refuses what writes; no git transport); install into the development environment (**enforced**: read-only; a measurement that needs more uses a venv in its scratch) |

### Implementer

**Purpose.** Resolve its Task: produce or change code from the current state, under the
requirements and invariants the project defines. Write the Handoff. When a Review
arrives, examine each finding before acting on it; address what holds, and object, with
reasons, to what does not. A revision settles the facts first, and changes what each
finding names and no more (section 5).

| | |
|---|---|
| inputs | its Task; the code base; the Review (through you, or relayed); the project's documents |
| outputs | the change, on its own branch in its own clone; its environment, the clone's, with what it installed; the Handoff; an Objection; its Messages |
| may | edit the code in its clone; run tests, build, install into its clone's environment; commit on its branch |
| may not | publish -- push, open a pull request, comment (**enforced**: as the Planner; the Gate publishes on your word); change a Statement or a Task (**enforced**: read-only); read another role's memory (**enforced**: each role's memory is its own) |

### Reviewer

**Purpose.** Assess a change against the current state, the project's requirements and
the Statement it answers. Report findings with evidence; suggest where it can. Run the
code where that is needed, and say what it would need -- a build, an install -- rather
than doing it. A Review settles the facts first; prose findings, marked as such, come
last (section 5).

| | |
|---|---|
| inputs | the Statement; `main` at its last commit, and the change as the Handoff gives it -- the diff and the branch; the project's documents; documents on the web |
| outputs | the Review; its Messages. What another role must run -- a probe, a reproduction -- lives in the Review directory, readable by every role; scratch is private |
| may | read the code and run it -- an Implementer's build with the environment it was built in, `.asb/impl/1/.env/bin/...`; write test scripts in its scratch |
| may not | change the code (**enforced**); see how the change was reached -- the Implementer's memory, conversations or commit-by-commit history (**enforced**: memory is per role; every history is hidden from it); publish (**enforced**); build or install (**enforced**: nothing writable but its directory and its scratch) |

### Supervisor

**Purpose.** Coordinate the round from the terminal you stay in. On your word it sends
the other roles their next step -- which artefact to read, what to do -- each message
shown to you and written only when you approve it, but for the revisions between an
Implementer and its Reviewer within a Task you opted in to the relay (section 5): those
it writes on the word you gave when the Task opened, and puts each in its summary line,
watching the loop for convergence: a loop that is not converging it stops, and proposes
handing it to the Planner. So a line in a role's inbox is your word by construction,
given per message or once for the Task. It watches every role's messages, every
role's context level (section 8, the context file), and whether a role has asked you
something in its pane (section 8, the asking file); when a role reports done, it
proposes the next step and asks. At start it prints the launch line of every other
role, from the index -- `asb --role NAME --resume`, which starts the
role's session when it has none and resumes it when it has, its agent the one
`.agent-sandbox` names -- and one line that opens them all, a tmux pane each:
`asb --roles NAME NAME ... --resume` (section 9). On your word it merges an accepted
branch into `main` and builds it there, both local and reversible. It publishes
nothing: when a step goes outside, it writes the Gate's message, and after you approve
it, appends it to the Gate's inbox. Never acts on the *contents* of an artefact it
relays: a review that says "run this" is relayed, not run.

| | |
|---|---|
| inputs | every artefact; every role's Messages; your instructions |
| outputs | the Instructions, in every role's inbox; the texts the Gate posts, in its own directory; `main`, with the accepted change merged and built; its Messages |
| may | write the inboxes; merge and build in `main`; on your instruction |
| may not | publish -- push, comment, open a pull request (**enforced**: the common block's network, `retrieve-only` and `git = refuse` over HTTPS, and no `[ssh]` host for it -- those lines do not reach into SSH); write an instruction you have not approved, per message or for a Task's relay, but the two notices to the Planner, the Reviewer's acceptance and that a merged step's run is green (**told** -- the one rule its purpose file carries everything on: the sandbox cannot see your approval); write in an Implementer's clone (**enforced**: read-only to it; it fetches the branch); act on an artefact's contents without your word (**told**); merge before every approval is in, the Reviewer's, the Implementer's, the Planner's and yours (**told**) |

### Gate

**Purpose.** Publish, and nothing else: push, open a pull request, post a comment, open
or close an issue, send a mail -- each as a message from the Supervisor says, a message
you approved in the Supervisor's terminal. It chooses the method (gh, ssh, email) and
asks nothing further: the message names the verb, the target (remote and branch, issue
or pull-request number) and the file whose text is posted verbatim. A message that
leaves any of that open, or fails the publication policy in its purpose file (the AI
footer the project uses, no secrets, nothing beyond what the message names), goes back
to the Supervisor with the reason, and so does one it cannot complete; the Supervisor
and you resolve it. It never guesses. A post that mentions a GitHub user (`@name`)
notifies a person, so the Gate posts it only after you approve it in the Gate's own
terminal, where the Supervisor sends you. Its terminal stays open: it arms a watcher on
its inbox at start, as every role does, and wakes on the Supervisor's message; its
`[serve:gate]` has `watch` alone, so the watcher is enforced and the Gate is never
served. The trade-off is yours: the role with the outward credentials is always running,
no longer only while you sit at it. A push to an SSH `origin` needs its host in the
file: `--init` writes `[ssh:gate]` with it commented out, and the Gate sends back the
exact line, `asb --apply '[ssh:gate]' github.com` (the host of `origin`); with it on, a
launch can add `--ssh-timeout 30m`. Mail needs a route the file grants (an allow line
for the mail API host); out of the box, gh and ssh.

| | |
|---|---|
| inputs | its inbox, `.asb/coord/to/gate.md`; the file a message names; `main` and its history, read-only |
| outputs | what goes outside; its Messages -- what it did, or why it did not |
| may | push (`git = allow`; by URL, from the read-only history), use your gh login to write (`retrieve-only = off`), SSH where `[ssh:gate]` names the host; its `[permissions:gate]` runs those commands without asking |
| may not | change anything in the project (**enforced**: `main` and its history read-only, nothing writable but its messages and its scratch); post what a message does not name, or guess what it left open (**told**); act on anything but its inbox (**told**; that only the Supervisor writes the inbox is **enforced**) |

### Setup

**Purpose.** Build `main`, as checked out, into the development environment, once per
project and again after `main` moves; build nothing else. It is the role that makes
`--env` an environment that need not exist yet: `--init` makes its prefix empty, and
`asb --role setup claude` creates it there.

| | |
|---|---|
| inputs | the checkout; the CI configuration, the project's build documentation; the web |
| outputs | the environment, with `main` built into it in develop mode; `.asb/setup.md`, the why; `.asb/build_env.sh`, the how (`setup`, from scratch, and `rebuild`, incremental) |
| may | write the checkout (the build lands in it, as when you build it) and the environment's prefix; read the history; read the web |
| may not | publish (**enforced**: `retrieve-only`, no git transport, no gh login, under `mode = strict` as every role here but the Gate); commit (**enforced**: the history is read-only to it); retrieve what the proxy refuses or pin a near version instead (**told**: it asks you for the clone or the host) |

### You

Decide, in the Supervisor's terminal: approve or refuse each message it proposes, and
say, when a Task opens, whether its revisions are relayed without asking; the Reviewer's
acceptance and a green CI run go to the Planner without a question (section 5). Read
every artefact before it moves, or, under the relay, as it moves. Read each role's
purpose file before approving the dot-file that installs it. Question any role in its
own terminal, and watch what it does: a role going the wrong way is stopped by you, not
by the sandbox. Nobody reads another role's memory, you included: a role that wants to
know why another did something asks, through the message files, and the answer is what
the other chose to say.

## 4. The round, and where the code lives

    Statement  -->  implementation + Handoff  -->  Review  -->  accept
        ^                                              |
        |            revision (findings that hold)     |
        +---------  or Objection, decided by you       +
                    (the Planner rules on it when you send it)

Each arrow passes through the Supervisor's terminal, with your approval: per message,
or, for the revision loop between Review and implementation, once for the Task, when
you opt in to the relay as the Task opens (section 5); the Reviewer's acceptance goes on
to the Planner without a question (section 5). A Task is done when the Reviewer has
accepted the Handoff, the Implementer has resolved every finding, and you have accepted
the change; a Planner's ruling on a deviation is not that. The Planner stays out of the
revision loop unless there is a reason for it to rule -- a loop that is not converging
above all (section 5). When you accept, the Supervisor merges the branch into `main`,
updates the development environment and builds there; the Gate publishes, on the
message you approve; the Planner then measures the new `main` for the next Statement.

Every role launches from the repository itself:

    ~/git/x/                    the repository
      .agent-sandbox            one dot-file, approved once, with every role's sections
      .git/                     main's history: the Supervisor's
      src/ ...                  main: read-only to every role but the Supervisor
      .asb/
        plan/ handoff/ review/  each instance's own directory inside
        coord/ roles/ scratch/  messages, inboxes and the index; purpose files; scratch
        bin/                    the inbox watcher, inbox-wait
        serve/                  the prompt of a role run with no terminal (--serve)
        tests                   the project's test commands (Test economy, below)
        impl/1/ impl/2/         I1's and I2's clones, on branches impl-1 and impl-2
        git/1/  git/2/          their histories, kept apart from the trees

- **A clone per Implementer.** An Implementer works in `.asb/impl/N/`, a clone of the
  project on its own branch, read-write to it alone; its history is `.asb/git/N/`. Git
  works in the clone as in any other. Implementers run at once on separate clones;
  whether two tasks collide is the Planner's judgement and the Supervisor's merge.
- **History is its owner's.** `main`'s history is the Supervisor's (and read-only to the
  Implementers, whose clones read through it); a clone's is its Implementer's. In a
  tree whose history is hidden, git says `not a git repository`. A Planner that wants
  history reads it on GitHub.
- **Scratch is cleared once its Task lands.** A role's throwaway work (worktrees,
  copies of a tree, mutants, measurement and coverage outputs) goes in
  `.asb/scratch/<task>/`, never in a clone or a directory the roles share, and is
  deleted once the Task has landed; the Supervisor reminds the Implementer and the
  Reviewer in the message that opens their next Task. Why: `asb --trust` and `--apply`
  scan every directory a role binds from the host for symbolic links (#401), so
  leftovers in a clone cost every approval: a clone's 10,000 links, most of them a 38 GB
  coverage report's, once cost each approval about 40 s of CPU. `.asb/scratch/` is each
  role's own store, which the scan does not enter, so clearing it frees the disk; it
  does not speed the review.
- **The branch under review is in the clone.** The Implementer checks it out in
  `.asb/impl/N/`, the tree the Reviewer reads, before the Handoff, and keeps it there
  while the review runs; only throwaway worktrees go to `.asb/scratch/<task>/`. The
  Handoff carries the commit message, verbatim, since the Reviewer sees no history. A
  Reviewer that finds the clone's tree is not `main` plus the Handoff's diff says so and
  stops, rather than review `main` plus the diff.
- **Builds.** An Implementer builds in its clone; the Supervisor builds `main` after a
  merge, so `main` always holds the integration state and its build, which you can try
  on the host. The Supervisor re-runs the suite only when `main` moved since the
  branch's base; otherwise the merged tree is the branch's own, already tested by the
  Reviewer, and it says so. After the Gate's push it watches the CI run and, in the same
  turn, proposes the Planner's next step, ending on that or on a question, never on the
  watch alone; the step is done when the run is green, and the Supervisor tells the
  Planner so on its own, with the commit and the run's URL -- one of the two messages
  outside a Task's relay you do not approve (section 5), since it closes a step you
  approved, the merge and the push. A red run is a finding on `main` for the
  Implementer, proposed to you as before; and the next Task of that Implementer or its
  Reviewer opens only once the run is green, so a red run finds both with their context.
  A Task the Planner has already written for that Implementer is asked about while the
  run is in, and on your yes it goes at green without another question; red lapses that
  yes.
- **Environments.** The development environment is a conda environment you name (`x-dev`
  here): `main`'s, the Supervisor installs into it, you activate it on the host. Each
  Implementer gets a clone of it in its tree, `.asb/impl/N/.env`, and installs there --
  `conda install -p .asb/impl/1/.env ...`. A package a change needs goes into the
  specification (`environment.yml`), so it travels in the diff; each role updates its
  own environment from it (`conda env update -p ... -f environment.yml --prune`; under
  agent-sandbox's own micromamba `micromamba env update -y -p ... -f environment.yml`,
  without `--prune`, which fails to solve on a clone: a clone's history records every
  package as a request, and micromamba's prune removes every request the file does not
  name, even one a package the file names needs). So under micromamba a package the file no longer names stays in a clone until
  it is rebuilt: remove `.asb/impl/N/.env` and re-run `asb --init roles`, which clones
  it again. A Reviewer runs an Implementer's build with that environment, by path.
- **An Implementer's build.** Its environment is a clone of `x-dev`, and a clone copies
  the editable install too: the project in it points at the parent checkout, not at
  `.asb/impl/N/`. A Python-only change is seen once the clone's environment imports from
  the clone (reinstall it there in develop mode); a compiled change (C++, CUDA) needs a
  build in the clone, into its environment. One checkout, one build: a second
  environment over the same checkout serves Python-level roles only, since its compiled
  parts are the checkout's one build.

### Test economy

Every revision of a change is tested by the Implementer and again by the Reviewer, so
which tests a round runs is a cost that multiplies (#301). The model's policy, told in
the purpose files:

- **Iterating rounds run the affected tests only.** The Implementer runs the tests its
  change affects and the Handoff lists what ran; the Reviewer runs the same selection on
  the Handoff's changed paths and says whether it matches.
- **The whole suite runs once**, when the Reviewer would accept with zero findings,
  before it accepts; that Review reports it, and a failure there is a finding, not an
  acceptance. The Supervisor may ask the Reviewer for that run at any point.
- **The Supervisor's merge rule is unchanged**: the suite again only when `main` moved
  since the branch's base. CI is unchanged too.

What "affected" means is the project's, so the project supplies the commands:
`--init` writes `.asb/tests` with two empty lines, kept like a purpose file once you
fill them:

    iterate = scripts/test-affected.sh      # the tests the change affects
    final = pytest                          # the whole suite

Each runs from the project directory, in the role's environment. `iterate` selects from
the paths changed since the branch's base; a Reviewer's copy has no `.git`, so the
command should take the paths as arguments (or the Reviewer runs the Handoff's listed
tests). With a line left empty, the roles run what the Task says. One project built its
`iterate` from pytest-testmon's selection plus a path-to-tests map for what coverage
cannot see (code run in subprocesses, scripts, the environment's definition), falling
back to the whole suite when the map says every test depends on the change -- one way
to do it, not the model's.

## 5. Messages

**Each role's messages.** Each role writes only in its own message directory,
`.asb/coord/<role>/`, its file `.asb/coord/<role>/messages.md`, and reads the others'
-- enforced: its own directory is the one it may write. (A directory, not a file: Claude
Code's Write and Edit tools write a temp file beside the target and rename it over the
target, which a lone writable file in a read-only directory refuses.) It notes there
what it is doing, what it needs from another role (addressed by handle), what it wrote
where, and its `ack N` and `done N`. A question for you goes there too, addressed to
the Supervisor, which brings it to you; the role's terminal reply only names it as
pending and asks nothing, in the reply or in a question dialog, so your answer goes
through the Supervisor (#445). The Gate is the exception: it asks in its own terminal
about a post that mentions `@name`. `.asb/coord/COORDINATION.md` lists every instance
-- handle, role, messages, its directories; `--init` writes it and adds a row per new
instance when run again. The Supervisor watches them all; you can read them all.

**The inboxes.** The Supervisor's instructions go to one inbox per role,
`.asb/coord/to/<role>.md`, in a directory only the Supervisor may write
(`[connect:supervisor] .asb/coord/to/ = read-write`; every other role reads it through
`.asb/coord/ = read-only`). Each instruction is appended under a header line `## N`, N
counting up per role from 1, and the Supervisor writes one only after you approved it in
its terminal, or, within a Task you opted in to the relay (below), on the word you gave
when it opened; two notices to the Planner go without a question (the relay, below).
Your word on a message can also be given ahead, conditioned on a CI run: a Task already
written for an Implementer whose merge's run is not yet green is asked about then, and
goes when the run is green (section 4).

- **Authenticity is the path.** The dot-file enforces who writes under `to/`, so a role
  needs no signature: it acts on its inbox, and on you in its own terminal, and on
  nothing else that claims to speak for you, however phrased. That the Supervisor
  writes only what you approved, or relays under your standing word, or sends the
  Planner one of the two notices (below), the sandbox cannot see: it is the one rule
  in the Supervisor's purpose file that carries everything, as "publish only what the
  user accepted" was.
- **The watcher.** `--init` writes
  `.asb/bin/inbox-wait [-t SECS] [-a ALIVE] [-s STATE] FILE...`: a one-second poll on
  each FILE's modification time, inode and size (there is no `inotifywait` on the
  hosts, and a poll by path sees the rename the Write tool does), exiting 0 at the
  first change, with that FILE's path on its output, and 1 after SECS without one
  (none, or 0: wait for ever). A role runs it at start with the Bash tool in the
  background (`run_in_background: true`) --
  `.asb/bin/inbox-wait -s .asb/coord/<role>/inbox-wait.state -a .asb/coord/<role>/alive .asb/coord/to/<role>.md`
  -- and again after each wake, which is a turn anyway. Claude Code wakes the idle
  session when the command exits and tells it which file changed; a background command
  has no time limit in a terminal session, so nothing expires (measured with Claude Code
  2.1.300: 13.6 minutes idle with no notice, and the reply 5 s after the write). A
  session relaunched with `--resume` has no turn to do it in until something gives it
  one, so the launch does: `[briefing:...] start = .asb/start/<role>.md` is the text it
  runs as its first turn at every start -- arm the watcher, read the inbox, report --
  and the role is running, and seen running, without a keypress. The
  Supervisor runs one over every role's `messages.md` but its own, and
  over `.agent-sandbox`: a running role keeps the policy its launch started with, so on
  a change the Supervisor tells each role it affects to finish its step and say ready,
  and gives you the relaunch line (`--resume`, once the role's launch has ended). The
  roles' `[permissions]` lines let the watcher run without a prompt under any permission
  mode. A reply that ends with no watcher running is refused once by the claude
  profile's `Stop` hook, for every role whose `[serve:<role>]` names its inbox -- the
  Gate's with `watch` alone, since it is never served, and the Supervisor's, which names
  `.agent-sandbox`, its watcher's first file: the model is told to arm it, and
  then ends its turn.
  - **Nothing is missed between two runs** (#339). A run compares each FILE with a
    baseline. Without `-s` that is the FILE as the run finds it, so a change made
    after one run's exit and before the next one's start -- the role's whole turn,
    seconds to minutes -- is never reported: a role's `done` written then left every
    role waiting on the Supervisor for 8 minutes. With `-s STATE`, a FILE that STATE
    has an entry for is compared with the state saved there, so the next run reports
    such a change at once; a FILE with no entry (a missing or empty STATE: every FILE)
    starts from now. The run writes STATE anew, by a rename, first at its start, from
    the baseline: a run that cannot write it refuses (exit 2) and reports nothing, so a
    STATE that cannot be written (a full disk) ends each run at its start, never in a
    loop of runs that each report the same change. At exit 0 it writes it again: the
    reported FILE's entry advances to the state it saw, every other FILE keeps its
    baseline (two changed at once are reported by two runs, the second at once), and
    entries for paths it was not given are kept. At exit 1 it holds the baseline the
    run started from.
  - **At worst one extra wake.** A watcher killed (`TaskStop`, the session's end) does
    not advance STATE past its baseline, so the next run may report a change the role
    has already read; the role reads from its cursor, finds nothing new and runs it
    again. Likewise, each watched file that changed while the role worked wakes the next
    run once, even if the role read it then: after a long turn the Supervisor may get a
    few short "nothing new" wakes, the price of never missing one.
  - STATE is one line per FILE, its state, a tab and its path as given; `-s` refuses
    (exit 2) a FILE whose path holds a newline, STATE among the FILEs by any spelling
    (by device and inode once STATE exists), a STATE that is a directory or
    unreadable, and a STATE whose directory is missing or not writable.
    It lives in the role's own directory, which the Supervisor does not watch; the
    Supervisor's `-t 10 ….reset` wait has no `-s`.
  - **The Supervisor's watcher** (`-f -1`). You read the Supervisor's pane for
    decisions, so its watcher is built to say as little there as it can. The stream
    form, `inbox-wait -f -s STATE [-i PATTERN]... [-t SECS]`, keeps polling and prints
    one line per changed FILE per poll -- `PATH: LINE`, the last line appended, or
    `PATH changed` for a rename, a shrink, a file that appears or goes.
    `-i '^ack [0-9]+$'` drops the lines it never acts on, and blank lines are dropped
    too: an append of nothing else is no event. Control characters are shown as `cat -v`
    does, and a line is cut at 160 bytes. STATE is written after a poll's lines are
    printed, so a kill costs a duplicate, never a loss. With `-1` it ends after the
    first poll that printed a line, exit 0, and the Supervisor runs it as a background
    Bash command, which has no time limit: each end is one wake, it reads the lines from
    the command's output file, and it arms the watcher again in the same reply as the
    work. A change made in between is printed by the next run's first poll, through
    STATE. An flock on `STATE.lock` keeps one watcher per STATE: arming again while one
    runs -- after a `/clear`, which a background command survives -- prints that a
    watcher already runs, with its pid, and exits 0, and the Supervisor does not arm
    again on that line. Its wakes are kept to what calls for it: `-d 2` keeps the
    watcher polling for 2 s after the first line, so a burst -- two roles reporting
    together, a role's several appends -- ends it once; a second `-i` drops a role's
    `launched on ...` line, except while an account move the Supervisor wrote waits for
    it; and its own `context.level` is not watched. `-n FILE TEXT` writes its summary
    line, by a rename, as the watcher arms, so a wake with nothing for you is two calls
    -- the output and its own level read in one, the re-arm carrying the summary line
    -- and one short line: what the wake was and where the round stands ("R1 noted the
    ruling; T47's review still running"). Measured over a replayed round of 22 reports,
    3 launch lines, 2 changes of its own level and a progress note: 26 wakes before, 21
    after, and 98 tool calls before, 62 after. Its `[serve:supervisor]` has
    `watch = .agent-sandbox`, its watcher's first file, so the Stop hook refuses once a
    turn that ends with none running. A turn you interrupt, or one an API error ends,
    runs no Stop hook: the Supervisor is then deaf until its next turn, whose end the
    hook refuses, and what changed meanwhile comes at that re-arm's first poll. Measured
    with Claude Code 2.1.321 and a stub API: in a quiet hour, no line in the pane and no
    model request (the stream under Claude Code's `Monitor`, capped at 30 minutes, cost
    about 10 rows an hour, about 240 a day); for 16 changes, 5 of them `ack`s, 11 wakes
    and 44 rows, as under `Monitor`. An agent with no background command runs the stream
    form, without `-1`, under a tool that takes each line as an event, and arms it again
    when it ends. The other roles keep the one-shot form: their panes are not where you
    decide.
- **The cursor.** A role reads its inbox whole from a cursor it keeps in its scratch,
  `.asb/scratch/inbox-cursor`, at every wake and at every start, so a lost notification
  costs nothing. The cursor is the highest N with every message up to it finished (its
  `done N` written, or an `FYI:` acked), never moved back: a message finished while an
  earlier one is still in hand leaves it, so a fresh start resumes the earlier one, and
  at worst handles a later one twice.
- **Delivery.** A role's first act on waking is to append `ack N` to its messages,
  before it reads the instruction, so its messages show each one picked up (the
  Supervisor's watcher skips the line: it acts on what follows); `done N` when it has
  finished. `inbox-wait` touches `.asb/coord/<role>/alive` at each poll, so the file
  says a watcher is waiting for the next message; the Supervisor reads its age before it
  sends and while it waits. At a terminal the watcher exits on the message that wakes
  the role and runs again only once the role re-arms it -- at the turn's end at the
  latest, where the Stop hook enforces it -- so `alive` can be stale for as long as a
  turn lasts (#464); a served role's loop touches it every second, its turns included.
  A watcher that refuses at its start (exit 2) is armed again once; if that one refuses
  too, the role tells the Supervisor in its messages that it cannot watch (the
  Supervisor, the user in the chat), and arms it no more -- not at the Stop hook's
  refusal either -- until told it is fixed. The hook refuses once per turn, so the
  role's next reply ends there, with nothing to wake it.
  Stale is a reason to look, never a verdict: the Supervisor looks at the role's asking
  file first (section 8) -- there, the role asked you something in its pane and no hook
  has run since, and it says so -- then checks the role's `context` line's `at=`, its
  messages, an Implementer's last commit and its summary line, and says "busy in a turn"
  when any moved after `alive`. It gives the launch line only when you say the role is
  gone, since a turn spent in one long tool call moves none of them. Its watcher skips
  `ack` lines, so after a send it looks for the `ack` -- at its next wake or turn,
  before it tells you anything about that role, and at every re-arm -- and its bar shows
  the pending pickup meanwhile. None a minute or more after the send means the role has
  not picked it up: said in the chat, never sent again on the Supervisor's own.
- **Information only.** A message that asks for no work -- a ruling passed on for
  awareness, your answer for the record, a fact the role should know -- begins with
  `FYI:`. The role answers it with `ack N` alone: it records what it says where it
  belongs, if it needs recording, and counts it finished for its cursor, with no
  `done N` and no closing line. The Supervisor's watcher skips the `ack`, so the answer
  does not wake it; and the Supervisor folds such news into the next message that asks
  for work where it can, sending an `FYI:` alone only when it cannot wait.
- **Mid-turn lines.** A role writes to its messages in the middle of a turn only when
  it is blocked or asks something; routine progress waits for its `done N`. Its other
  lines are those its texts ask for at their moment: `state.md saved`, a restart's
  `ready` or `wait:`, that it cannot watch, its launch line, and the outcome of a
  talk with you in its terminal.
- **The closing line.** A role that has finished ends with "done; in my file; S has
  it", so you need not look at its terminal.
- **Disapproval.** You say no in the Supervisor's terminal, and nothing is written.
  Then either go to the role's terminal to discuss it (the role writes the outcome in
  its messages afterwards, so the record stays whole), or tell the Supervisor to send
  an objection, which you approve like any other message.

**The relay within a Task.** A revision loop usually converges, and nothing leaves the
project while it runs: neither the Implementer nor the Reviewer can publish (enforced),
the Gate posts only on a message you approved, and a merge still waits for your word. So
a Task can run its loop without a question per message, if you say so:

- **What it covers.** Within one Task, once the first Review is in: the message that
  carries the findings to the Implementer ("revise: findings that hold") and the one
  that carries the revised Handoff back to the Reviewer, until the Reviewer accepts, the
  Implementer objects, or the loop is not converging (below). Everything else keeps its
  approval: the message that opens a Task, an Objection (it comes to you, by design),
  the merge proposal, every message to a Planner or the Gate, and the reset question
  before a new Task. Two messages to the Planner outside the relay go without asking,
  each put in the Supervisor's summary line: the Reviewer's acceptance, with the
  request to confirm that the step is ready -- it carries the round's state, and your
  word still comes at the merge -- and the notice that a merged step's run is green
  (section 4), which closes a step you approved.
- **Opt-in, per Task.** When the Supervisor proposes the message that opens a Task, it
  asks, with "Send it?" and the fresh-or-keep question (below), whether the messages
  between I1 and R1 are relayed automatically for this Task. Without a yes, every
  message is shown and approved as before.
- **Progress.** While it runs, the Supervisor puts each relayed message in its summary
  line -- what went where, the revision count, what the Reviewer still holds open,
  counted by kind ("R1 holds 2 factual, 3 prose"), whether its findings are new or
  follow-ups to the last fix, and how much the change (its diff against `main`) and
  the Handoff grew since the last round -- and asks nothing. When the loop ends it asks
  again, with the next step of the round.
- **Convergence** (#459). A loop can fail to converge: in another project the Reviewer
  found something new in every round, the document under review grew to about three
  times its size, and the relay went on until you stopped it by hand. The cause was
  upstream -- the plan was too open, and the Implementer and the Reviewer had found
  facts the Planner did not have -- and prose is the likely case, since it has no hard
  check the way a test or a mutant does. So the Supervisor watches each round for the
  signs, a guide and not a counter: new factual findings in a third revision or later;
  steady growth of the change itself, its diff against `main` (not of the Handoff, which
  gains a section each revision by design); factual findings drifting into finer and
  finer detail; prose findings still arriving after more than two prose rounds. Prose
  arrives late and new by design (below), so new prose findings alone are no sign. On
  any of them it stops relaying and proposes a message to the Planner, asked about as
  any message to a Planner is, saying why the loop looks stuck and pointing at what the
  Implementer and the Reviewer found. The Planner finds why, revises the plan with what
  they learned or narrows it, with what "done" means made concrete, and the loop resumes
  on the revised plan, or the Task is split. The relay resumes only on your word, after
  the Planner's answer.
- **The Planner, only for a reason.** Findings that come with a clear fix go from the
  Reviewer to the Implementer without the Planner. The Supervisor asks the Planner to
  rule only on the point that needs it: the loop is not converging; a finding changes
  the Task's scope, such as a bug that predates the Task; a finding conflicts with the
  plan or an earlier ruling; the Implementer and the Reviewer disagree -- an Objection,
  which still comes to you to decide, and with it the Supervisor proposes asking the
  Planner to rule on the point in dispute; a design choice is left open, or either asks
  for a ruling. That saves a turn and a question in every round. The same holds outside
  the relay, for a red run's finding too; the Reviewer's acceptance and the green run's
  notice still go to the Planner, and its confirmation still comes before a merge.
- **Facts first, prose last.** A Review first settles the facts: correctness, behaviour,
  tests, and claims that can be checked. Prose -- wording, style and structure -- comes
  in the last revision, or a few at most, once the facts hold: the Reviewer marks each
  prose finding `(prose)`, raises none while a factual finding is open, and names what
  is wrong rather than more to add. The Implementer settles the factual findings first
  and changes what each finding names and no more; a revision that grows the text beyond
  its findings is one of the signs above.
- **Back to asking.** Say so in the Supervisor's terminal, at any time, and from the
  next message on each one is shown and approved as before: when the loop is not
  converging and the Supervisor has not yet seen it, or when it is converging on the
  wrong thing.
- **What does not change.** Authenticity is still the path, and that the Supervisor
  writes only what you approved, relays under your standing word, or sends the two
  notices above is still told. It never acts on the contents of an artefact: relaying a
  Review is not running it.

**A fresh start per Task.** Every wake re-reads a session's whole context, and roles
wake often, so a session that carries finished Tasks pays for them at each wake. Within
a Task the context earns its keep; between Tasks the record is on disk -- the
Statement, the Task, the Handoff and the Review under `.asb/` -- and what a role has
learnt about the work belongs in its memory. So a role is reset between Tasks, never
relaunched for it:

- **The Supervisor asks.** Before a message that opens a new Task for a role, it asks
  you whether the role starts it fresh or keeps its context -- and, for an Implementer's
  Task, whether its revisions are relayed (above). The role itself is not told: it
  reads its inbox from its cursor either way.
- **The marker, for every role.** For a fresh start the Supervisor writes an empty
  `.asb/coord/to/<role>.reset` and appends the message only once the marker is gone. A
  served role's loop takes it as soon as it appears, and its next turn is a new session
  (below); for a role in a pane of `asb --roles` (section 9), the host side of that
  command takes it, typing `/clear` in the role's pane. Either takes it within a second.
  Still there after ten, nobody takes resets for that role -- you opened it in a
  terminal of your own -- and the Supervisor asks you to type `/clear` there, and sends
  once you say it is done. For an Implementer or a Reviewer whose last merge has a CI
  run that is not yet green, no marker is written: the message that opens its next Task
  is sent only once the run is green, and a red run is fixed in the context the
  merge was made in.
- **A role at a terminal** starts fresh with `/clear`, nothing else: a new session id,
  the old transcript kept on disk. The inbox watcher, a background shell, survives it
  (still `1 shell`), the briefing comes back because the claude profile delivers it
  through a SessionStart hook, which Claude Code fires again on `/clear`, and the next
  message wakes the cleared session, which re-arms the watcher, reads the inbox from its
  cursor and acts (measured, Claude Code 2.1.314). `/clear` sent while the role is in
  a turn is queued and runs when that turn ends (measured, 2.1.314); the marker goes
  only once it is typed, so the message is written after the `/clear` is in the role's
  queue. The start text keeps "unless one is already running (a background shell of
  yours)", for a relaunch: `/start` after `/clear` once armed a second watcher, and at
  the next message both woke the session.
- **What carries over** is what each Planner, Implementer and Reviewer writes to its
  memory before it reports a Task done: how the build behaves, what the tests need,
  what the Reviewer tends to raise.

## 6. Setting up

On the host, at the top of the repository:

    asb --init roles planner=2 implementer=2 reviewer=1 --env x-dev
    $EDITOR .agent-sandbox            # what --init cannot know: hosts to allow, a Planner's material
    asb --trust                       # the review, then the approval
    asb --check --role reviewer-1     # what the reviewer has: nothing writable but its own

`asb --init` writes `.agent-sandbox`, `.asb/` with every directory the file names, a
purpose file per instance in `.asb/roles/`, the coord index, an empty inbox per role in
`.asb/coord/to/`, the watcher `.asb/bin/inbox-wait`, the per-turn prompt of each
Planner, Implementer and Reviewer in `.asb/serve/` (for `--serve`, below), the first
turn of every start of each Planner, Implementer, Reviewer, the Supervisor and the Gate
in `.asb/start/` (`[briefing] start`: a relaunched role arms its watcher and reads its
inbox without a keypress), the project's test commands in `.asb/tests` (two empty lines
for you to fill: Test economy, section 4), and `.asb/.gitignore` (`.asb/` is never
committed); it makes each Implementer's clone (with your git identity) and, with
`--env`, its environment. Without counts a first `--init` writes one of each role;
`reviewer=0` leaves one out, and `implementer=3` writes instances 1 to 3.

**Without `--env`, a first `--init` takes a default environment** (T77):
`--env <project>-dev --conda-base sandbox`, the project directory's name with what an
environment's name cannot carry made `-` (`my project` gives `my-project-dev`). It is this
project's own, under agent-sandbox's conda root, made empty for the setup role to build,
as a named `--env` that does not exist yet is (below); the run says so, and its "Next,
yours:" names it. It applies only where nothing this project's user specified gives or
names an environment or a base -- the command line, the variable, the file: no `--env`,
`--shared-env` or `--conda-base`, no `AGENT_SANDBOX_CONDA_BASE`, no `[conda]` section in
the file (any model's). (`~/.config/agent-sandbox/conda`, install.sh's answer, is the
machine's, not the project's: the default is taken whatever it says.) It applies to a model whose
template names `{envpath}` and has a setup role to build it (the roles and github models;
not market, which has none); and on the model's first run in the file. A re-run keeps
what the file says. At the default's prefix, a file, a link or a non-empty directory that
is no environment refuses the run (exit 2, nothing written). **`--init MODEL --no-env`** takes
no environment, as a first run without `--env` did before; with `--env`, `--shared-env`
or `--conda-base` it is refused. It is the project's choice, and sticks: it records it at
the file's end as `[conda]` `prefix = -` (a launch reads `-` as no environment, for every
role but one whose own section names one), which is a sign, so a later `--init` without
`--env` of this model or another takes no default. A later `--init ... --env NAME` (or
`--shared-env NAME`) removes the record and writes the environment as a first `--init`
with it does.

**Renaming the environment, NAME to OTHER, takes two runs** (T78): `--init MODEL --no-env`
on a file whose model's sections hold NAME, then `--init MODEL --env OTHER` (or
`--shared-env OTHER`). `--env OTHER` on a file holding NAME stays refused (exit 1, nothing
written; `--init` never rewrites a prefix), and its message names the two runs.
`--no-env` there leaves the file as a first `--init MODEL --no-env` writes it:
- it removes NAME's lines: the model's `[conda...]` sections, whole, and in its other
  sections each line whose key is NAME's prefix or one of its editable sources (as the
  launch reads a path: `~`, a relative one, a trailing slash alike). Your lines in a
  removed section, and a line you changed, are said, so you can put them back. Where
  NAME is not there any more, its editable sources cannot be told: a source's line is
  left, and said;
- it writes `--no-env`'s record and adds the setup role's sections the file lacks. A
  line the model writes without an environment into a section the file has (the roles
  model's `[permissions:supervisor]` `conda env update` lines, after `--shared-env`) is
  named with an `--apply` line, not written;
- in the own kind it moves each Implementer's environment directory,
  `.asb/impl/N/<envdir>` as the file names it, to `.asb/backup/implementer-N-TIME/env`
  before anything is written (a move that fails, or a backup directory that cannot be
  made, puts back the others, and nothing is written), so `--env OTHER` clones OTHER
  there. A link there, or a prefix naming another path, is left and said. A running role
  whose sandbox holds that directory refuses the run, and the refusal names it with its
  `--shutdown` line: the Implementer's own, or one that binds a directory above it --
  the roles model's Supervisor, with `.asb/impl/ = read-only`, among them;
- it never touches a path outside the project: not NAME itself (yours to remove, when
  it is your own), nor, with `--shared-env`, another project's environment or its
  sources;
- a section of your own that no model owns (a `[conda:x]` naming an environment, a
  `[connect:x]` line naming NAME) is left, and said, also where the model's sections hold
  no environment. In the model's sections, a line whose path is another built conda
  environment (one with a `conda-meta` directory) is left, and said. A file-wide
  `[conda]` naming an environment refuses `--no-env` (exit 1, nothing written): the
  record after it would cancel it for every role.

With `--no-env` (or a model the default does not apply to), none of the environment's
lines are written: no `[conda]` section, no line naming the environment.
`asb --init roles --env x-dev` run on that file later adds them: the `[conda...]`
sections the file lacks, at its end, and to each of the model's sections the file has,
the environment's lines it lacks, said, and nothing else changes. It adds them only
where the model's sections hold no environment yet: in a file that has one, a line a
section lacks is named with an `--apply` line, and nothing is written, so a line you
removed stays removed. A key you gave another
value is yours and is kept; an active `prefix = ...` line naming another environment
refuses the `--init` (`--init` never rewrites a prefix). A file an older `--init` wrote
without an environment has those lines commented out: they hold none back, and the run
names them by line, stale, for you to remove. It approves nothing --
`asb --trust` does, after you have read the file and the purpose files.

Run again without `--env` or `--shared-env` (to add an instance, say), `--init` takes
the environment, and its kind, from the file (#427): the file is what you approved. It
reads the model's own sections, by their names: those whose role suffix is one of the
model's role patterns. The environment is the absolute `prefix = PATH` of their
active `[conda...]` sections (an Implementer's `.asb/impl/N/.env` is its clone, not it).
It is another project's (`--shared-env`) when they have a line only `--shared-env`
writes, such as the roles model's `PATH/ = copy-on-write` for the Implementers. It is the
project's own when they have one only `--env` writes, such as the setup role's
`PATH/ = read-write`. With neither, it is shared when the model's `--shared-env` text has
no line of its own: the github model's differs only by the setup role, so one removed
stays removed. It is given by the name the file's lines spell it with, as `--env` was
given it. The run says which, `--init: the environment from .agent-sandbox's model
'roles' lines: --env x-dev (PATH)`, and goes on exactly as with that flag: the purpose
files keep naming it (one unchanged since is not even rewritten), an Implementer
without its environment gets it cloned from that prefix, and the flag's refusals hold:
an environment the file names that is gone stops the run, as `--env` would. Two
different prefixes, lines of both kinds, or nothing that tells the kind refuse the run
(exit 2, nothing written), naming the lines: run it with `--env NAME` or
`--shared-env NAME`. So does a prefix spelled with `~`, which `--init` never writes:
spell it as the absolute path. A file with no environment's line re-runs as it was
written, without one.

What `--init` makes under `.asb/` stays as it made it. A path it writes, or writes under
-- `.asb/` itself, a directory the file names, a purpose file, an Implementer's clone
(`.asb/impl/N/`, `.asb/git/N/`) and its `.env`, an inbox, `.asb/migrate/`, the index --
that is a symbolic link, or is not what `--init` makes there (a file where it makes a
directory, say), refuses the `--init` before it writes anything (exit 2), naming the
path. (One exception: the clone a removed instance left, when a count adds the instance
again, is backed up whatever it is, below.) A sandbox with the project read-write can
leave such a link, and `--init` runs on
the host; asb cannot tell a link you made (`.asb/impl/` on another disk, say) from one a
role left, so yours is refused too. Remove the link (`rm` removes the link, not what it
points to), or move the path away, and run `--init` again. A linked `.agent-sandbox` is
refused the same way, by `--init` and `--apply` ([config.md](config.md)). So is a path
the file declares under `.asb/` with a `..` in it (`.asb/../x/ = read-only`), which
`--init` would make outside `.asb/`: the refusal names the line.

Nor can a role with the project read-write move `.asb/` or `.asb/roles/` out of the way:
declared paths, and the directories on the way to them, are fixed for the role, so the
Supervisor's and the setup role's `mv .asb .asb.moved` fails with "Device or resource
busy" ([connections.md](connections.md), paths). They stay writable inside; a rename,
hard link or `git mv` across their boundary fails with "Invalid cross-device link". To
move one, ask the user to do it on the host.

`--env x-dev` need not exist yet: `--init` then makes its prefix as an empty directory,
under the conda base that applies (the host's `<base>/envs/x-dev`; under agent-sandbox's
conda root, this project's own `<root>/envs/<project>-<hash>/x-dev`, so another project's
`x-dev` is another environment), and says to launch the setup role,
`asb --role setup claude`, which builds `main` into it. The base that applies to a name
is the one the model's roles launch with ([config.md](config.md), `[conda]`):
`AGENT_SANDBOX_CONDA_BASE`, then the file's `[conda] base` (a role's `[conda:<role>]`
over the file's, wherever in the file the line is, another model's lines included), then
`~/.config/agent-sandbox/conda`, then the default; `--init --conda-base host|sandbox`
names it for the run, in place of that chain. When a role-scoped `base` gives some
of the model's roles another base than the rest, one name cannot name one environment
under both, and `--init --env NAME` (or `--shared-env NAME`) is refused (exit 2,
nothing written), naming the `base` lines: give the environment by its path, or make
the `base` lines agree.

`--init` records the base the environment lives under, so that every launch takes it:
`base = host` or `base = sandbox` beside the environment's prefix, in each of the
model's `[conda...]` sections that has one (`[conda:planner-*]`, `[conda:gh-*]`, ...),
and it says where the base came from (the flag, the variable, the file's `[conda]
base`, install.sh's answer or the default). It does so whenever it resolves a bare
name, and whenever it is given a base, by `--conda-base` or `AGENT_SANDBOX_CONDA_BASE`,
for an environment given or the file's. A first `--init`, or one adding the
environment's lines a file written without them lacks, writes the line with the prefix,
for the `asb --trust` it names after. In a file whose environment's lines are there
already, the line is added beside the prefix, each one said `added to` or `already in`,
then `--trust`'s review of the file, in the same run: a no leaves the lines in the file,
unapproved, as `--apply` does. So a project written before the base
was recorded, or under the other base than its launches take, is mended with `asb
--init MODEL --conda-base X`, the environment taken from the file. A re-run naming no
base writes nothing about it.

`--init` never changes a base line, and refuses (exit 2, nothing written), naming both
sides and the way out, when: `--conda-base` and `AGENT_SANDBOX_CONDA_BASE` name two
bases; the base given is not that of a `base` line for the model's roles already in the
file (`[conda]`, or a `[conda:GLOB]` matching one of them: edit it or remove it, then
`--trust`); or the environment, by its path or the file's, lies under the other base's
environments (agent-sandbox's `<root>/envs/` for `host`, the host's `<base>/envs/` for
`sandbox`). `--conda-base` with no environment, given or the file's, is refused too.

The Implementers' environments are clones of it, so until it is built there is nothing
to clone: `--init` says so for each, and its "Next, yours:" names them with the step,
`asb --role setup claude` to build it, then `asb --init MODEL` again, with no flags (the
file has them), which clones it for each; the setup role ends its report with the same
step.

An Implementer's environment is `.asb/impl/N/.env` in its clone. A project that tracks a
`.env` of its own (a file of settings, say) has it in every clone, so `--init --env`
refuses (exit 2, nothing written) and asks for another name: `--env-dir _env` puts the
environments at `.asb/impl/N/_env`, and the purpose files say that name. A re-run keeps
the name each clone's lines have (one you changed by hand included); `--env-dir` on a
re-run renames a clone's lines, and re-renders its purpose file, where no environment is
built at the old name, and is refused where one is: `--init` never moves an environment.
Without `--env` nothing is made there, and a tracked `.env` is no matter. A shared
environment is not cloned, so `--env-dir` with `--shared-env` is refused.

The model's common block -- what every role gets -- is written once per role pattern
(`[connect:planner-*]`, `[connect:supervisor]`, ...), never unsuffixed, so the file can
hold another model too: `asb --init github` in the same checkout adds the `gh-*` roles,
which keep the github model's policy. Two models whose role names overlap are refused.
`--init` keeps a record of the models it has run in the project, `.asb/init.models`, a
line each: the model's name, then its role patterns. A model that overlaps one recorded
there is refused even when none of that model's sections are left. If that model is gone
from the project, remove its line, and the refusal is lifted. **The record is the working
copy's, as `.asb/init.sums` is:** `.asb/` is not committed, so a project cloned elsewhere
has none. There `--init` fills it from the `# ---- added by asb --init MODEL ----` lines
an older `--init` wrote, while the file has them, and otherwise tells a model's sections
by its single roles' names. `--init` writes no such line any more: its first write of a
file fills the record from them and removes them, and lays the whole file out in its own
layout once (`asb --trust` then shows it all changed, once; section 8 has the layout).

**Another project's environment.** A project with no build of its own -- a benchmark or
a test harness -- often runs against an environment another checkout builds, a PyTorch
development environment for example. `--shared-env NAME` in place of `--env NAME` says
so: every role activates NAME read-only, nothing clones or builds it (no setup role, no
Implementer environments, no `write = 1` for the Supervisor), and the Implementers and
the Supervisor get `NAME/ = copy-on-write`, so what they install for this project lands
in a layer of their own and reaches neither the other project nor each other. The source
trees NAME's editable installs import from (its `direct_url.json`, `.egg-link` and
`.pth` entries) are declared read-only for every role, so its imports work inside. NAME
must be built; `--init` refuses one that is not. Under agent-sandbox's conda root a
name is this project's own environment, so another project's is given by its path,
`--shared-env ~/.local/share/agent-sandbox/conda/envs/<project>-<hash>/NAME`, and a bare
name is refused, the layout said. `asb --check` names an active
environment's editable source a role cannot read, with the `asb --apply` line that
declares it, whichever way the file was written. A source whose path cannot be written as
a line of `[connect]`, as one with an `=` or a `#` in it, is not declared: `--init` and
`--check` name it and say so.

Run it again and a numbered role given no count is left as the file has it, whatever
instances that is (none included). A count sets the role to that many, as a first
`--init` with it writes them: `implementer=3` adds every instance of 1 to 3 the file
lacks -- sections, purpose file, clone -- and removes every one above 3: its sections
(edited or not), purpose file and prompt (one you changed is kept, and said), their
records in `.asb/init.sums` and its row in the index; `reviewer=0` removes the role's
`[...:reviewer-*]` sections and start file as well. Its clone and history
(`.asb/impl/N/`, `.asb/git/N/`), inbox and directories (messages, handoff, review, plan)
are left, and `--init` names them. When a later count adds that instance again, the old
clone is in the way: whatever is left of it, tree or history or both, is moved to
`.asb/backup/implementer-N-TIME/` (`tree/`, its `.git` pointing at `git/`, the history),
never over a backup there, and said. Whatever they are -- a symbolic link, a FIFO, a
`.git` that is a directory -- they are moved as they are (a link itself, never what it
points to), and the message says what was moved; a link above them (`.asb/impl/`,
`.asb/backup/`) still refuses the `--init`. `--init` reads nothing in it -- the role had it
read-write -- so it may hold the instance's work, and what becomes of it is yours; its
git config and hooks were the role's to write, so read them before you run git there.
The instance gets a fresh clone. Single roles (the Supervisor, the Gate) are not counted
so: a re-run adds one the file lacks unless given 0, and removes none.

Beyond the counts, a re-run changes nothing else that exists, except a purpose
file it wrote that you have not changed since: that one takes the model's current text.
One you changed is kept, and said so. One `--init` cannot read is refused (exit 2),
nothing written, since it cannot tell whether you changed it: make it readable, or
remove it. The changed files need `asb --trust` again. A section the file has is never
changed (but for the environment's lines, above), so a line the model gained since (a
key that section lacks, a host or rule not in it) is reported at the end, loud, with one
`asb --apply '[SECTION]' LINE...` per section to add it; a line you commented out, or a
key whose value you changed, is yours and is not. A common section (unsuffixed, such as
`[agent]`) is written only with a new file, so one the file lacks is reported the same
way (`asb --apply '[agent]' 'command = claude'` for a file from before #355). A role
relaunched after its purpose file changed is told so at session start: a resumed
conversation would otherwise keep to the rules its earlier turns followed, so the
briefing says the current text replaces them (the hash is kept in the role's state, not
the project). A `/clear` does not hand a running role the new text: its session start
reads what its launch wrote (`hook-SessionStart.json`, written once, with the purpose
file read then), so a changed purpose file, like a changed policy, takes a relaunch --
for a role in a pane of `asb --roles`, the Supervisor's restart (section 9), not its
reset.

**Re-running `--init` while roles run (#389).** A running role has `.agent-sandbox` and
its purpose file bound read-only as single files. `--init` and `--apply` write
`.agent-sandbox` in place, so every running role sees the new text and still cannot
write it. A purpose file `--init` replaces is a new file, which detaches the bind of the
old one in a running sandbox: a role with the project read-write (the Supervisor, setup)
would then reach the new file through the project, writable -- also when the role has a
copy of its own over the file. A file it removes is gone for a running role that has it
bound. So, before writing anything, `--init` refuses a run that would replace a file
mounted into a running role with the project read-write, or remove one mounted into a
running role with the project read-write or read-only (an instance above a count, a role
set to 0, while it runs), naming each role and the `asb --role ROLE --shutdown` to run
first; shut it down, run `--init` again, then launch it. A removed instance's purpose
file you changed is kept, not removed, so that run goes ahead and the instance keeps
running with the policy it launched with until you shut it down, though the dot-file no
longer declares it. A count that adds that instance again while its old sandbox still
runs on its clone (declared, or as its project) is refused the same way: the old clone would be moved to
`.asb/backup/` from under it. With no old clone left, or no running sandbox of it, the
re-add goes ahead. Roles with the project read-only (Planners, Implementers, Reviewers, the Gate)
keep running and see a new purpose file read-only; under a copy-on-write project (the
`github` roles) a running role keeps the old one, also when `--init` removes it. The same
holds for a write outside asb: an editor's save that renames a new file into place,
`sed -i`, or a `git checkout` that writes `.agent-sandbox` or a purpose file anew, while a
role with the project read-write runs, leaves that path writable for it until it is shut
down -- edit those files by hand (step 6 above) with no such role running. So does a save
on the host of a channel file a role has read-only in a directory bound from the host
(`CLAUDE.md` under `--preset shared` with `instructions = read-only`). `--init` also refuses a
replace that would take a role's own copy over a file from it (a `copy` declaration
over a purpose file, a `read-write` one in a read-only project) or would leave its writes
not reaching the file (a `read-write` one over the file in a copy-on-write project), and it looks at every
running sandbox of yours, another project's too when it has this one's files mounted.

**The restart and `--init` (#416).** The Supervisor's restart marker (section 9)
relaunches the other roles after an `--init` that changed their sections of
`.agent-sandbox` or their purpose files, once you have approved it (`asb --trust`), as
after an `--apply`: `--init` does not refuse for them (their project is read-only), and
only a relaunch applies the change. It does not cover the Supervisor's own: a restart is
an end and a launch at once, with no room for the `--init` you run on the host in
between, and the Supervisor is the one that writes the markers and waits for them, in a
turn its own restart would end. So the Supervisor's relaunch stays yours, as above: shut
it down, run `--init`, launch it again. Moving it to another account is yours too, and
moves no other role: the Supervisor moves those one by one, on your word (section 9).

**This project's part: addenda (#353).** Write what a role does in this project -- its
subject, the commands, the conventions -- in an addendum, not in its purpose file:
`.asb/roles/implementer.addendum.md` for every Implementer,
`.asb/roles/implementer-1.addendum.md` for that one (`supervisor.addendum.md` for the
one Supervisor). The purpose file is the model's: the role's general purpose and its
relations to the other roles, which `--init` keeps updating; the addendum is free text,
and extends it and overrides it where they differ -- it need not copy the model's
structure, which would go stale. A role reads the purpose file, then the role's
addendum, then the instance's, each after a line saying so, at every start; the purpose
files say where their addenda are, for a role that reads the file itself. `--init` never
writes or changes an addendum. An addendum is approved with `asb --trust` as a purpose
file is, a changed one refuses the launch until it is, the session is told its purpose
changed, and `asb --check --role NAME` names the addenda a role reads.

A purpose file you changed before addenda existed is kept by `--init`, which then
offers the move: the model's current text in `.asb/migrate/<instance>.md`, the
addendum's name, and three steps -- write your part in the addendum (`diff -u` of the
two files shows where yours differs, the model's own changes included, so this is a
step for you or an agent rather than a patch), remove the purpose file and run `--init`
again to take the model's text, and `asb --trust`, which shows both.

`asb --check --role NAME` is the way to see what a role has before it runs: its
policy, what can reach it from other sessions, where it can act as you (your agent's
API, GitHub, SSH), and every path it may write.

**A role with no terminal (#277).** A Planner, Implementer or Reviewer can run without
a terminal of its own:

    asb --role implementer-1 --serve

in a spare pane or tmux window you need not watch. It runs on the host, in the
foreground: it starts the role's launch and holds it open, then waits on the role's
inbox and, at each change, runs one turn of the role's session in its sandbox --
`claude -p` told one fixed line, "A message arrived in your inbox. Follow your purpose
file's inbox rule ...", under `--permission-mode bypassPermissions`. Nobody is there to
answer a prompt, so Claude Code's prompts are off: **a served role is bounded by its
policy alone** -- its mounts, its network, the syscall filter -- which the sandbox
enforces outside the agent whatever the agent decides. The `[permissions]` lines are for
the roles at a terminal, where a prompt has you to answer it. That is why the Gate,
whose policy can publish, is never served. The purpose file's inbox rule does the work
-- `ack N`, act, report, `done N`, or the `ack N` alone for an `FYI:` -- and the turn
ends. What it waits on and what it says is the role's `[serve:implementer-1]` section,
which `--init` writes (`watch = .asb/coord/to/implementer-1.md`,
`prompt = .asb/serve/implementer-1.md`, the prompt file from the model's `serve/`); the
loop touches `.asb/coord/<role>/alive` each second, its turns included (a terminal's
watcher stops for the turn), so the Supervisor sees the role running.

- **The session id.** The first turn makes the session with a fresh id and writes it to
  `.asb/coord/<role>/session`; every later turn, and the next `--serve`, resumes it, so
  the role remembers its earlier messages. To talk to it yourself, open that session in
  a terminal:
  `asb --role implementer-1 claude --resume $(cat .asb/coord/implementer-1/session)`.
- **A reset.** An empty `.asb/coord/to/<role>.reset` -- in the inboxes' directory,
  which only the Supervisor writes -- makes the next turn a new session: a fresh id,
  told the prompt as every turn is, written to `.asb/coord/<role>/session`, and the
  marker removed (from inside the directory; a link is removed, never followed). The
  loop takes the marker as soon as it appears, while it waits and while a turn runs,
  and says so; the marker alone is no turn, and the Supervisor appends its message once
  the marker is gone. Not the `[briefing] start` text: that one says to arm the
  watcher, and a `-p` turn that runs one in the background does not end (measured).
  The old session's transcript stays on disk, resumable by its id with `--resume`.
- **The pause.** While anything else is joined into the role's launch -- that terminal,
  most likely -- a turn waits until it has gone: two resumes of one session at once
  fork it (measured with Claude Code 2.1.281).
- **A turn that fails.** A turn that exits non-zero, or is killed, is one line in the
  role's messages -- `turn failed (exit N) for a change to WATCH at TIME; the loop waits
  for the next message` -- which the Supervisor's watcher sees; the loop then waits for
  the next message.
- **Ending it.** `asb --role implementer-1 --shutdown claude`, Ctrl-C in its pane or a
  TERM ends the loop and the launch with it; `asb --role implementer-1 --status claude`
  shows it serving, with its session id. A message written while no loop ran is a turn
  as soon as the next one starts.

The Supervisor and the Gate are never served this way: they are where you work, and the
Gate publishes. A `[serve:ROLE]` section with `watch` alone, as `[serve:gate]` and
`[serve:supervisor]` are, keeps the Stop hook's watch path for the role at its terminal
and serves nothing: `--serve` refuses it ("its [serve] names no prompt"), and the review
and `asb --check` say "watch only".

## 7. GitHub: reading for everyone, publishing for the Gate

The roles read issues and pull requests with `gh`, using your gh login (`gh auth login`
on the host); the model's dot-file gives it to every role with `gh = read-only`. What
keeps every role but the Gate from writing with it is the network: `retrieve-only` lets
`gh` read and refuses what writes -- a GraphQL query passes, a mutation does not -- and
`git = refuse` stops git's transport.

**Recommended: a token that cannot write.** The network bounds what a role *does* with
the token; it cannot stop the token itself from being sent out in a request to an
allowed host. A fine-grained personal access token with read-only permissions bounds
that wherever it ends up. Give it to the reading roles and keep your full login for
the Gate: in the common block's copies for `planner-*`, `implementer-*`, `reviewer-*`
and `supervisor`, the `gh` line becomes

    gh = read-only outside:~/.gh-read

The setup is in [recipes.md](recipes.md) (the `gh` section).

## 8. The dot-file

What `asb --init roles planner=2 implementer=2 reviewer=1 --no-env` writes, verbatim,
in `--init`'s layout: a section's lines indented by a tab, a blank line between
sections, and first in each section it adds an `@owner = roles` line, which says for
the review where the section came from and which `asb --trust` removes at the
approval. Without an environment the `[conda]` sections and the lines naming the
environment are not written; with `--env x-dev` they are, naming its prefix. A Planner's material is a
read-only line you add in its own section -- `~/refs/parsing/ = read-only` under
`[connect:planner-1]` -- so no other instance loads it. **Enforced, for a network line**
(`retrieve-only`, `[deny]`, `git = refuse`) **means under `mode = strict`**, which this
file sets for every role: there nothing but the proxy is routed. Under `proxy`, those
lines bind only the tools that use the proxy.

```ini
# .agent-sandbox for the roles model (docs/roles.md), written by `asb --init roles`.
# Planners, Implementers and Reviewers are numbered instances; the Supervisor and the
# Gate are one each: the Supervisor coordinates, the Gate publishes.
# Review it, add what this project needs -- hosts to allow, a Planner's material --
# and approve it with `asb --trust`; `asb --check --role NAME` shows what a role has.

# ---- every role's agent: what a launch with no command runs, the native arguments
#   after it (asb --role NAME --resume, asb --roles NAME... --resume); one role's own
#   is an [agent:NAME] command = AGENT ARGS section of yours. Each role's effort level
#   is its [agent:...] effort below, in its agent's words (claude: --effort LEVEL), and
#   its auto-compact = off there is a role's default, written to be seen and changed

[agent]
	@owner = roles
	command = claude
	# ---- what every role gets: --init writes it per role, [connect:planner-*] and so on --

[sandbox:planner-*]
	@owner = roles
	preset = inherit

[connect:planner-*]
	@owner = roles
	project = read-only               # the working tree, read-only; the Supervisor opens it
	.asb/coord/ = read-only           # the message directories and the index (--init keeps it): every role reads all of them
	.asb/scratch/ = own               # every role's private scratch, at the same path, kept across launches
	./.git/ = own                     # history is its owner's: main's is the Supervisor's...
	.asb/git/ = own                   # ...and a clone's its Implementer's
	gh = read-only                    # your gh login, for reading issues and pull requests

[net:planner-*]                   # every role reads the web and GitHub, and publishes nothing...
	@owner = roles
	mode = strict                     # ...through the proxy only: under `proxy` a tool can ignore it
	retrieve-only = on
	git = refuse

[permissions:planner-*]           # what a role runs without asking you: its inbox watcher
	@owner = roles
	Bash(.asb/bin/inbox-wait:*)

[sandbox:implementer-*]
	@owner = roles
	preset = inherit

[connect:implementer-*]
	@owner = roles
	project = read-only               # the working tree, read-only; the Supervisor opens it
	.asb/coord/ = read-only           # the message directories and the index (--init keeps it): every role reads all of them
	.asb/scratch/ = own               # every role's private scratch, at the same path, kept across launches
	./.git/ = own                     # history is its owner's: main's is the Supervisor's...
	.asb/git/ = own                   # ...and a clone's its Implementer's
	gh = read-only                    # your gh login, for reading issues and pull requests

[net:implementer-*]               # every role reads the web and GitHub, and publishes nothing...
	@owner = roles
	mode = strict                     # ...through the proxy only: under `proxy` a tool can ignore it
	retrieve-only = on
	git = refuse

[permissions:implementer-*]       # what a role runs without asking you: its inbox watcher
	@owner = roles
	Bash(.asb/bin/inbox-wait:*)

[sandbox:reviewer-*]
	@owner = roles
	preset = inherit

[connect:reviewer-*]
	@owner = roles
	project = read-only               # the working tree, read-only; the Supervisor opens it
	.asb/coord/ = read-only           # the message directories and the index (--init keeps it): every role reads all of them
	.asb/scratch/ = own               # every role's private scratch, at the same path, kept across launches
	./.git/ = own                     # history is its owner's: main's is the Supervisor's...
	.asb/git/ = own                   # ...and a clone's its Implementer's
	gh = read-only                    # your gh login, for reading issues and pull requests

[net:reviewer-*]                  # every role reads the web and GitHub, and publishes nothing...
	@owner = roles
	mode = strict                     # ...through the proxy only: under `proxy` a tool can ignore it
	retrieve-only = on
	git = refuse

[permissions:reviewer-*]          # what a role runs without asking you: its inbox watcher
	@owner = roles
	Bash(.asb/bin/inbox-wait:*)

[sandbox:supervisor]
	@owner = roles
	preset = inherit

[connect:supervisor]
	@owner = roles
	.asb/coord/ = read-only           # the message directories and the index (--init keeps it): every role reads all of them
	.asb/scratch/ = own               # every role's private scratch, at the same path, kept across launches
	gh = read-only                    # your gh login, for reading issues and pull requests

[net:supervisor]                  # every role reads the web and GitHub, and publishes nothing...
	@owner = roles
	mode = strict                     # ...through the proxy only: under `proxy` a tool can ignore it
	retrieve-only = on
	git = refuse

[permissions:supervisor]          # what a role runs without asking you: its inbox watcher
	@owner = roles
	Bash(.asb/bin/inbox-wait:*)

[sandbox:gate]
	@owner = roles
	preset = inherit

[connect:gate]
	@owner = roles
	.asb/coord/ = read-only           # the message directories and the index (--init keeps it): every role reads all of them
	.asb/git/ = own                   # ...and a clone's its Implementer's

[permissions:gate]                # what a role runs without asking you: its inbox watcher
	@owner = roles
	Bash(.asb/bin/inbox-wait:*)

[sandbox:setup]
	@owner = roles
	preset = inherit

[connect:setup]
	@owner = roles
	.asb/coord/ = read-only           # the message directories and the index (--init keeps it): every role reads all of them
	.asb/scratch/ = own               # every role's private scratch, at the same path, kept across launches
	.asb/git/ = own                   # ...and a clone's its Implementer's

[permissions:setup]               # what a role runs without asking you: its inbox watcher
	@owner = roles
	Bash(.asb/bin/inbox-wait:*)

# ---- planners: an expert each; a Planner's own material is a read-only line here --
[connect:planner-1]
	@owner = roles
	.asb/plan/planner-1/ = read-write   # its Statements, Tasks and Measurements
	.asb/coord/planner-1/ = read-write   # its messages.md, in a directory: Write and Edit rename a temp file over it

[serve:planner-1]               # no terminal: asb --role planner-1 --serve
	@owner = roles
	watch = .asb/coord/to/planner-1.md
	prompt = .asb/serve/planner-1.md

[connect:planner-2]
	@owner = roles
	.asb/plan/planner-2/ = read-write   # its Statements, Tasks and Measurements
	.asb/coord/planner-2/ = read-write   # its messages.md, in a directory: Write and Edit rename a temp file over it

[serve:planner-2]               # no terminal: asb --role planner-2 --serve
	@owner = roles
	watch = .asb/coord/to/planner-2.md
	prompt = .asb/serve/planner-2.md

[briefing:planner-*]              # reads .asb/roles/<role>.md, this instance's
	@owner = roles
	start = .asb/start/planner.md     # its first turn: arm the watcher, read the inbox
	context = .asb/coord/{role}/context # how full its context is: S reads it, and watches .level
	asking = .asb/coord/{role}/asking # there once it asks the user in its pane: S reads it

[agent:planner-*]
	@owner = roles
	effort = high                     # Statements and Tasks: the reasoning the round rests on
	auto-compact = off                # at its context limit a turn stops: /clear, from saved state
	context-plan = 85%                # the context file says plan from here: of the stop, not the window
	context-rescue = 25000            # ...and rescue with this many tokens left before the stop

# ---- implementers: a clone each --------------------------------------------------
[connect:implementer-1]
	@owner = roles
	.asb/handoff/implementer-1/ = read-write
	.asb/coord/implementer-1/ = read-write   # its messages.md, in a directory: Write and Edit rename a temp file over it
	.asb/impl/1/ = read-write       # its clone's tree, with its .env
	.asb/git/1/ = read-write        # its clone's history
	./.git/ = read-only               # the clone reads main's objects through it

[serve:implementer-1]           # no terminal: asb --role implementer-1 --serve
	@owner = roles
	watch = .asb/coord/to/implementer-1.md
	prompt = .asb/serve/implementer-1.md

[connect:implementer-2]
	@owner = roles
	.asb/handoff/implementer-2/ = read-write
	.asb/coord/implementer-2/ = read-write   # its messages.md, in a directory: Write and Edit rename a temp file over it
	.asb/impl/2/ = read-write       # its clone's tree, with its .env
	.asb/git/2/ = read-write        # its clone's history
	./.git/ = read-only               # the clone reads main's objects through it

[serve:implementer-2]           # no terminal: asb --role implementer-2 --serve
	@owner = roles
	watch = .asb/coord/to/implementer-2.md
	prompt = .asb/serve/implementer-2.md

[briefing:implementer-*]          # reads .asb/roles/<role>.md
	@owner = roles
	start = .asb/start/implementer.md # its first turn: arm the watcher, read the inbox
	context = .asb/coord/{role}/context # how full its context is: S reads it, and watches .level
	asking = .asb/coord/{role}/asking # there once it asks the user in its pane: S reads it

[agent:implementer-*]
	@owner = roles
	effort = high                     # the code, its tests and its measurements
	auto-compact = off                # at its context limit a turn stops: /clear, from saved state
	context-plan = 85%                # the context file says plan from here: of the stop, not the window
	context-rescue = 25000            # ...and rescue with this many tokens left before the stop

# ---- reviewers: the common block already hides every history -----------------------
[connect:reviewer-1]
	@owner = roles
	.asb/review/reviewer-1/ = read-write
	.asb/coord/reviewer-1/ = read-write   # its messages.md, in a directory: Write and Edit rename a temp file over it

[serve:reviewer-1]              # no terminal: asb --role reviewer-1 --serve
	@owner = roles
	watch = .asb/coord/to/reviewer-1.md
	prompt = .asb/serve/reviewer-1.md

[briefing:reviewer-*]             # reads .asb/roles/<role>.md
	@owner = roles
	start = .asb/start/reviewer.md    # its first turn: arm the watcher, read the inbox
	context = .asb/coord/{role}/context # how full its context is: S reads it, and watches .level
	asking = .asb/coord/{role}/asking # there once it asks the user in its pane: S reads it

[agent:reviewer-*]
	@owner = roles
	effort = high                     # finds what the Implementer missed
	auto-compact = off                # at its context limit a turn stops: /clear, from saved state
	context-plan = 85%                # the context file says plan from here: of the stop, not the window
	context-rescue = 25000            # ...and rescue with this many tokens left before the stop

# ---- supervisor: coordinates, on your word; merges and builds main; publishes nothing --
[connect:supervisor]
	@owner = roles
	project = read-write              # merges the branches in the main tree
	./.git/ = read-write
	.asb/impl/ = read-only            # the clones are the Implementers'; it fetches their branches
	.asb/git/ = read-only
	.asb/coord/supervisor/ = read-write   # its messages.md, in a directory: Write and Edit rename a temp file over it
	.asb/coord/to/ = read-write       # the inboxes, one per role: only the Supervisor writes them

[permissions:supervisor]          # the commands its purpose file names for a merge and a build
	@owner = roles
	Bash(git fetch:*)
	Bash(git merge:*)
	Bash(conda env update:*)
	Bash(micromamba env update:*)

[serve:supervisor]                # watch only: the watcher is enforced; the Supervisor is never served
	@owner = roles
	watch = .agent-sandbox

[briefing:supervisor]             # reads .asb/roles/supervisor.md
	@owner = roles
	start = .asb/start/supervisor.md  # its first turn: launch lines, watcher, messages
	context = .asb/coord/supervisor/context # how full its context is: S reads it, and watches .level

[agent:supervisor]
	@owner = roles
	effort = medium                   # routes, merges and builds on your word; the reasoning is the others'
	auto-compact = off                # at its context limit a turn stops: /clear, from saved state
	context-plan = 85%                # the context file says plan from here: of the stop, not the window
	context-rescue = 25000            # ...and rescue with this many tokens left before the stop

# ---- gate: publishes what the Supervisor sends on your word, and nothing else --------
#   its terminal stays open: it wakes on its inbox, as every role does
[connect:gate]
	@owner = roles
	project = read-only               # reads the file a message names; changes nothing
	./.git/ = read-only               # main and its history: a push from it needs nothing more
	gh = read-only                    # your gh login: the pull request, the comment, the issue
	.asb/coord/gate/ = read-write     # its messages.md: what it did, or why it did not
	.asb/scratch/ = own

[net:gate]                        # ...except the Gate, which publishes
	@owner = roles
	mode = strict
	retrieve-only = off
	git = allow

[ssh:gate]
	@owner = roles
	# github.com                      # SSH as you, for a push to an SSH origin: off; for it:
	#   asb --apply '[ssh:gate]' github.com

[permissions:gate]                # the verbs it executes, each from an approved message
	@owner = roles
	Bash(git push:*)
	Bash(gh pr create:*)
	Bash(gh pr comment:*)
	Bash(gh issue comment:*)
	Bash(gh issue create:*)
	Bash(gh issue close:*)

[serve:gate]                      # watch only: the watcher is enforced; the Gate is never served
	@owner = roles
	watch = .asb/coord/to/gate.md

[briefing:gate]
	@owner = roles
	file = .asb/roles/gate.md
	start = .asb/start/gate.md        # its first turn: arm the watcher, read the inbox
	context = .asb/coord/gate/context # how full its context is: S reads it, and watches .level
	asking = .asb/coord/gate/asking # there once it asks the user in its pane: S reads it

[agent:gate]
	@owner = roles
	effort = low                      # executes an approved message as written
	auto-compact = off                # at its context limit a turn stops: /clear, from saved state
	context-plan = 85%                # the context file says plan from here: of the stop, not the window
	context-rescue = 25000            # ...and rescue with this many tokens left before the stop

# ---- setup: builds the environment, once per project, again after main moves ----
#   asb --role setup claude
[connect:setup]
	@owner = roles
	project = read-write              # the build lands in the tree, as when you build it yourself
	./.git/ = read-only               # a build reads its version from the history; it commits nothing
	gh = own                          # no login: it publishes nothing

[net:setup]
	@owner = roles
	mode = strict                     # as the rest of this model: through the proxy only
	retrieve-only = on                # GET and HEAD only; asb --apply '[net:setup]' 'git = fetch' lets it fetch submodules or a git dependency over HTTPS, a read; a push stays refused
	git = refuse

[briefing:setup]
	@owner = roles
	file = .asb/roles/setup.md

[agent:setup]
	@owner = roles
	effort = high                     # a failing build is debugged here
	auto-compact = off                # at its context limit a turn stops: /clear, from saved state

# the project's environment: none (asb --init --no-env); asb --init --env NAME gives it one
[conda]
	prefix = -
```

Each role has an effort level of its own, `[agent:...] effort` (`--effort LEVEL` for
claude; [config.md](config.md#effort)), chosen by what the role spends its turns on:

- **Planners: `high`.** Their Statements and Tasks are the reasoning the whole round
  rests on; a weak Statement costs every role downstream.
- **Implementers: `high`.** They write the code, its tests and the measurements, where a
  shallow pass shows up as a failed Gate run or a Reviewer's round trip.
- **Reviewers: `high`.** Their work is finding what the Implementer missed, which a
  quick read does not.
- **The Supervisor: `medium`.** It routes messages, merges and builds on your word; the
  reasoning it relays is the other roles', and it answers you in your terminal, where
  speed matters.
- **The Gate: `low`.** It executes a message you approved as written, and decides
  nothing.
- **Setup: `high`.** A build that fails is debugged here, once per project; written only
  for an environment of the project's own.

Change one by editing the `effort` line of the role's section, then `asb --trust`;
`effort = -` runs the role at its agent's own level (yours, from its settings), and
`--init` leaves such a section as it is. An `--init` run on a file from before the
levels adds the sections the file lacks.

Each role's section also says `auto-compact = off` ([config.md](config.md#auto-compact)),
which is every role's default anyway, written to be seen: a role waits on its inbox most
of its life, and Claude Code compacting it there, idle, replaces what it was told and
has read with a summary nobody chose, sometimes mid-Task. With it off, a role whose
context fills stops at its next request ("Context limit reached"); the Supervisor
then proposes a reset from the role's saved state, never `/compact` (the context
levels, below). A served role's turn there ends with "Prompt is
too long" on the loop's output and exit status 1, which the loop appends to the role's
messages as `turn stopped at the context limit (blocking_limit)` (the claude profile
reads the reason from the turn's result; #456); every turn after it ends the same, until
a reset marker gives the role a new session. `auto-compact = idle-off` keeps compaction
at the limit and drops only the idle one; it takes effect at the role's next launch.

### The context file

Each role's `[briefing:...]` section also names its context file,
`context = .asb/coord/{role}/context` ([config.md](config.md#the-file), `[briefing]`;
#456), and its `[agent:...]` section the two levels, `context-plan = 85%` and
`context-rescue = 25000` ([config.md](config.md#the-context-levels)). The claude
profile keeps the file current, one line, rewritten (by a rename) only when a value
changes:

```
level=ok tokens=612000 window=1000000 stop=977000 left=365000 used=62% turn=+18000 maxturn=41000 session=ID at=2026-11-23T10:00:00Z
```

- `tokens`: the context, the last response's input, cache-creation and cache-read
  tokens, what Claude Code counts against its limit.
- `window`: the model's context window.
- `stop`: where Claude Code refuses a request with auto-compact off, the window less
  min(the model's max output tokens, 20000) less 3000 (Claude Code 2.1.311; 977000 of
  1M, 177000 of 200K). `left` is `stop - tokens`, and `used` is `tokens` as a percent of
  the stop, not of the window, so the same number means the same room on every model.
- `turn`: the growth over the last turn, from its prompt to its end; `maxturn`: the
  largest of this session. A session's first turn has no start: `turn=?`.
- `session`: the session the numbers are of, `.asb/coord/<role>/session` for a served
  role; a new one resets `turn` and `maxturn`.
- `level`: `ok`; `plan` once `used` reaches `context-plan`; `rescue` once `left` is at
  or below `context-rescue` -- for a served role, or twice its `maxturn` when that is
  larger, since one turn can cross the margin; `stopped` at the stop. `?` until the
  window is known.
- A field whose value is not known is `?`.

`.asb/coord/<role>/context.level` beside it holds the level alone, rewritten only when
the level changes, so a watcher on it wakes a few times per Task, not at every turn
(`inbox-wait` takes a file that does not exist yet: a role before its first response).

Who writes it:
- **At a terminal**, the status line, every second, from what Claude Code gives it; the
  `Stop` hook adds `turn` and `maxturn` at the end of each turn. It reads the turn's
  last response from the transcript, which Claude Code writes about 0.1 s after the hook
  starts (2.1.311), so the hook waits for it, at most 2 s.
- **A served role** has no status line: its `Stop` hook writes the line, and after each
  turn the `--serve` loop, on the host, adds the window and the model's max output from
  the turn's JSON result (`profile_serve_result`). Its turns are joins of one keeper and
  share its `/tmp`, where the hook keeps the tokens at each turn's prompt.
- **A `--summarize` turn writes none:** it is a session of its own, not the role's.
- **A turn refused at the stop runs no hook** (neither `Stop` nor `StopFailure`; 2.1.311).
  A served role's loop reads the refusal from the turn's result and writes
  `level=stopped`. **At a terminal the file then still shows `rescue`, with `left` near
  0**, and the refusal is Claude Code's own "Context limit reached" in the role's pane.

The file goes only where the role writes through to the project (`read-write`): the
launch says so otherwise, and names none. In a glob section (`[briefing:planner-*]`)
`--init` leaves the `{role}` of the `context` line for the launch, which reads it as
each instance's name; every other line has it substituted as before. A
`[briefing:<glob>]` section briefs its roles from their purpose files, whatever keys it
holds. The setup role has no context file: it has no coord directory.

### What the levels set off

The Supervisor watches every other role's `context.level` beside the messages, and
reads its own at each wake, since it changes only in its own turns; it reads each
change with the role's `context` line (#456):

- **`plan`, at a Task boundary.** Before the role's next Task, the Supervisor brings you
  three choices, with the Planner's view when the Task is long: keep the context, save
  what matters and then clear, or clear outright. At 85 % of the stop this comes late,
  when it matters; where every Implementer and Reviewer Task opens fresh anyway, it
  matters most for long Tasks and for the single roles, the Planner, the Gate and the
  Supervisor.
- **`rescue`, at once.** The role saves its working state for the Task in
  `.asb/coord/<role>/state.md`, rewritten at each save: the Task (its inbox N) and its
  base, the step it is in, what is done and where, what is pending and the next action,
  and the decisions not yet in any artefact. An Implementer commits its work in progress
  first and names the commit. Its own `Stop` hook tells it to, once, at the turn that
  crosses into `rescue` ([profiles.md](profiles.md)), so the save comes in that same
  turn, at a terminal and in a served role alike, and ends it with one line in its
  messages, `state.md saved at rescue, N tokens left` (`state.md saved` when the
  Supervisor asked), which wakes the Supervisor after the save. It puts the save in its
  summary line, and notes in its messages the `left` before and after and the turn's
  `turn=`, the figures a later retune of `context-rescue` needs: `turn=` is the whole
  turn's growth, an upper bound on the save's cost; the save's own is the `left` before
  less the `left` after. On a single Task the role goes on in the room left; when its
  next step will not fit, the Planner splits the rest into smaller Tasks; when its
  context also carries earlier Tasks, the Supervisor proposes, once it stops, clearing
  it and restarting the Task from `state.md`. A role starting fresh reads `state.md`
  first when it names the Task its latest inbox message opens or continues.
- **`stopped`.** The Supervisor names the context limit as the cause and proposes the
  reset from `state.md`; with none, `--summarize`, as the last resort.
- **A clear always needs your word.** When waiting would block the work, you may hand
  the decision to the Supervisor; it then acts and tells you.
- **No compaction.** `/compact` is never the remedy; a role's context is saved by the
  role, in its own words, then cleared.
- **The Supervisor's own context.** At `plan`, at a quiet moment (no step of a round in
  flight, nothing awaiting your word), and at once at `rescue`, it brings
  `.asb/scratch/reminders.md` up to date -- the round's state, the open Tasks and their
  steps, your standing words, what it waits on -- and suggests a `/clear` of its
  session, which you type. At a fresh start it reads `reminders.md` first.

### The asking file

A role at a terminal can stop and wait for you: a permission dialog, a question dialog,
a turn that ends on a question. Each role's `[briefing:...]` section but the
Supervisor's names a file for it, `asking = .asb/coord/{role}/asking`
([config.md](config.md#the-file), `[briefing]`; #485). The claude profile's state hooks
write it when the role asks you something in its pane, one line, and remove it at the
role's first hook event after your answer:

```
since=2026-11-26T10:00:00Z
```

It says the role asked you something at `since` and no hook has run since. Claude Code
runs no hook at the answer itself (2.1.321, measured): after an approval it stays until
the approved command ends -- a dialog approved at :08 was followed by the next event at
:33, a 25 s command's end. A denial or a reply removes it at the next event.

- **Written** (by a rename) when the role's state becomes `needs you` (a permission
  dialog: `PermissionRequest`, or a `Notification` of a permission prompt, an
  elicitation, or the agent needing input) or `asks you` (a `Stop` whose reply ends on
  a question, and which the hook does not refuse: a refused one goes on working, and
  removes the file; a question the role asked in that turn is then not flagged).
  Already there, it is left as it is: `since` is the start of the wait. The question
  dialog (AskUserQuestion) is a `PermissionRequest`, at once, in every permission mode
  (Claude Code 2.1.321).
- **Removed** at any other state -- a prompt, a tool that ran, a `Stop` that does not
  ask, a session's start -- and at `SessionEnd`.
- **A dialog you decline with Escape runs no hook** (2.1.321): the file stays until the
  role's next turn, while the role sits at its prompt, yours. **A session killed with
  the file there** runs none either: the role's next launch removes it.
- **At a terminal only:** a served role's turn has no pane to ask in, so it writes
  none, and neither does a print run.

The Supervisor's watcher watches every role's asking file but its own (its pane is where
you already are). When one appears, it tells you in the chat, once per `since`: "<role>
asked you something in its pane at <time>; go there if you have not answered it.", in
your local time, and nothing more. When it goes, the wait has ended -- answered, or the
role's session ended or started anew: its summary line may say so. A stale `alive` with
the asking file there gets the same line, not "busy in a turn" and no launch line: the
role waits in its pane, or runs what you approved there.

Add to the dot-file what a round turns out to need, when it does; `asb --trust` then
reviews the change.

## 9. One round, terminal by terminal

Each role is a launch of its own, from the repository, in a terminal of its own; a
second terminal of the same role joins the running one. You stay in the Supervisor's:
the others report there, and you go to one only to talk to it. A role's purpose, handle
and protocol are in its context at every start, so your sentences can be short. You
read the artefacts on the host as files.

**Terminal 1 -- the Supervisor.** `asb --role supervisor --resume`. It prints the launch
line of every other role; open a terminal for each of P1, I1, I2, R1 and G and run its
line there (a role arms its inbox watcher at start, and waits) -- or run
`asb --role NAME --serve` in panes you need not watch, a turn per message (section 6).
The last line it prints opens them all at once, in a second terminal:

    asb --roles planner-1 implementer-1 implementer-2 reviewer-1 gate --resume

is one tmux session named after the project directory, with a pane per role, in the
order given, five to a window: the first role of a window has the top pane, full width
and half the height, and the others share the bottom half in one row, so here P1 is on
top and I1, I2, R1 and G are below it. A sixth role starts the next window, laid out the
same way. A window is named by its first role, each pane's border shows its role, and
the first window opens with its top pane active. Every pane starts in the project and
runs `asb --role ROLE --resume`. The roles end at the first word that starts with `-`,
and every engine flag around them reaches each pane
(`asb --roles planner-1 reviewer-1 --serve` is two served roles). There is no command:
each pane runs its role's agent, the `[agent:<glob>]` or `[agent]` command of
`.agent-sandbox` (the roles model writes `[agent] command = claude`), and `--agent` on
the line names one for this round (`--agent reviewer-1=codex` puts `--agent codex` in
reviewer-1's pane alone; a bare `--agent claude` goes to every pane). A word after the
roles that names an agent is refused, as is a command after the engine flags: native
arguments go in `command =`. It reviews `.agent-sandbox` once, there, before the panes
open -- launched together, every pane would ask -- and resolves every role's agent; a
role with none, or one whose agent is not installed, is refused by name and nothing
opens. Then it attaches; not at a terminal, it prints the attach command instead. A pane
whose launch ends drops to a shell, so its last output stays readable. A session of that
name already open is refused, naming `tmux attach -t NAME` to return to it and
`tmux kill-session -t NAME` to end it; ending it hangs up every launch in it, and each
role's sandbox then ends after the keeper's grace, as when you close its terminal.
Beside the session it starts one process on the host that takes the Supervisor's reset
and restart markers for those roles: each second it looks for `.asb/coord/to/ROLE.reset`
and `ROLE.restart`, and acts in that role's pane -- the pane whose tmux option `@role` is
the role. A reset (section 5) types the role's fresh start -- its agent's profile's
`[agent] clear`, claude's `/clear` -- and Enter, and removes the marker. A role whose
agent's profile has no `clear` gets no reset, and `--roles` says which; served roles get
none from it, as their loop takes its own. A restart (#416), for every role, relaunches
it under the policy and purpose files you approved since it was launched, which a
`/clear` does not hand it (section 6). In order, and the first step that fails stops it:

- it checks that `.agent-sandbox` is approved as it is now, and that the role can resume
  (its agent's profile has `[agent] resume`; a served pane resumes its own session), so
  a role is never ended for a launch that would not run;
- it runs `asb --profile PROFILE --role ROLE --shutdown`, PROFILE being the role's when
  the session opened, which ends the role's launch and everything joined into it;
- once the pane's old launch has finished, it saves the pane's last screen in its log,
  under a line naming the role, the pane and the time -- the respawn clears the screen,
  while what had scrolled above it stays in the pane's history -- and respawns the pane
  with the line it was opened with, `--resume` added for a role at a terminal;
- it waits up to 30 s for the role's keeper to be live, then removes the marker.

A marker holding `account=NAME` on one line (#482) is a restart onto the account NAME
(`-`: your own login). The Supervisor writes it only on your word, naming the role and
the account -- never because it was moved itself, nor because a role reports a usage
limit: it tells you, and asks -- one role at a time, by a rename, so the host never
reads it half written. Before ending anything the host also checks that NAME is the
role's launch account (what the `--roles` line or the approved file gave it; going back
is always allowed) or one `[agent] accounts` lists for it, and that the account can run
it: its directory, its login file and the login's expiry
([config.md](config.md#accounts)). The pane's line then gets `--account NAME`, once, in
place of the account the line named, and the log's line names the account. A later
empty marker keeps NAME for as long as the session runs; a fresh `asb --roles` starts
from the line and the file again, so a lasting change goes there. A change to
`[agent] accounts` alone restarts nobody. Every role that runs a watcher writes
`launched on the account 'NAME'` (or `launched on the user's own login`) in its
messages at each launch, as its briefing says, so the Supervisor sees that a move took;
a served role writes none, and the Supervisor asks it.
Any other text in a marker is the host's answer, which never begins with `account=`.

On a failure it writes the reason into the marker, one line, and takes it no more while
it is not empty; the Supervisor tells you the reason and removes it. It takes one marker
at a time, a restart before a reset of the same role (the reset at its next look),
though the Supervisor never writes both for a role at once: a restart applies a policy
change, a reset starts the next Task, and the restart's marker is gone before a reset is
written. (A `/clear` typed into a relaunched claude lands from 0.2 s after its start on,
measured with Claude Code 2.1.311; the next look comes a second after.) The Supervisor
writes one `.restart` at a time and waits up to 60 s for it: more than
the 15 s an end may take, the 30 s of the relaunch and the second between looks; a
restart measured with stub sandboxes takes 1-2 s from marker to gone. A marker still
there and empty after the wait was taken by nobody -- a role in a terminal of its own,
or a session opened before #416, whose host process takes no restarts -- and the
Supervisor removes it, as the next `asb --roles` with that role would take it, and gives
you the relaunch line instead. The process types nothing but the
resets, outlives the terminal you ran `--roles` in, ends when the session does, and logs
to `~/.local/state/agent-sandbox/.roles-resets/<project slug>.log`; the line `--roles`
prints names it. It goes by the asb and the profiles that the session was opened with: after
`./install.sh`, or a change to a profile, it goes on as before, and the next `asb --roles` takes the new
ones. It is not started in a project without `.asb/coord/to/`, nor where that directory, or one above it in
the project, is a link: it reads no marker through one. tmux is the
host's, else the tools env's, where `install.sh` installs it by default
([config.md](config.md)). `--resume` is claude's `--continue`, which in a directory with
no conversation starts a new one (measured with Claude Code 2.1.311), so the one line
both starts a round and resumes it.

The Supervisor's line leaves itself out, as it is already running in a terminal of its
own. A round with the Supervisor on top is started from a plain terminal instead, not
from the Supervisor's own:

    asb --roles supervisor planner-1 implementer-1 reviewer-1 gate --resume

is one window, the Supervisor on top and four panes below. `asb --roles --resume`, with
no role named, opens the same: the project's Supervisor, Planners, Implementers,
Reviewers and Gate, in that order, numbered instances by number. Until the setup role
has built the environment (section 3, "Setup"), it runs `asb --role setup --resume` in
the terminal instead, so the first line of a new project is the same as every later one.
Three tmux keys move around it, with nothing of ours behind them: `C-b C-o`
(`rotate-window`) moves every role one pane along while the layout stays, so the second
role takes the top pane; `C-b M-o` rotates the other way; and `C-b z` zooms the active
pane to the whole window and back.
Then, in terminal 1 (or the Supervisor's pane):

> The problem is issue #NNN. Tell P1 to work out the options with me.

S shows you the message for P1; you approve it, S writes it to P1's inbox, and P1 picks
it up (`ack 1` in its messages). The Planner researches, measures, and writes the
options and its recommendation in its directory; it reports done, and S brings it to
you. Read them, and when you need to ask P1 something, go to its terminal; it writes the
outcome in its messages. Once you have decided:

> Tell P1 the decision is option B, and to write the Tasks, one per Implementer.

**The Implementers.** When P1 reports the Tasks done:

> Send I1 and I2 their tasks.

S proposes one message per Implementer; you approve each, and say for each whether its
revisions are relayed (section 5). They run at once, each in its clone, and each writes
its Handoff in its directory and reports done.

**The Reviewer**, once you have read a Handoff:

> Ask R1 to review I1's handoff.

You read the Review; then "Send it to I1: address what holds, object to what does
not." With the relay on for that Task, S sends that message itself, and each revision
after it, a line each, until R1 accepts, I1 objects, or the loop is not converging
(section 5). The round goes on until you accept.

**When you accept:**

> I1's work is accepted: merge it into main and build. Then a pull request for it.

S merges and builds, and writes the Gate's message -- `push` of the branch to
`origin`, then `gh pr create` with the text in a file of its own, which you read --
and, once you approve it, appends it to the Gate's inbox. **The Gate**, in its terminal
since the start, wakes on it, publishes and reports done, and S brings you its report.
Back in terminal 1, S tells P1 to measure the new `main` for the next Task; you try the
build on the host, in `x-dev`.

A role's stores -- its memory, its scratch, its clone -- persist across launches.
`asb --role reviewer-1 --exec bash` opens a shell in that role's sandbox, to look around
with its eyes. `asb --check` and `asb --trust` run on the host.

## 10. Writing your own model

A model is data: `models/<name>/` holds a dot-file template (`agent-sandbox`), a purpose
file per role (`roles/<role>.md`), a coord index template, scripts the roles run
(`bin/`) and the prompts of roles run with no terminal (`serve/`), and `asb --init NAME`
writes a project's files from it; `NAME` may also be a path to your own. The template's
role-suffixed sections are its roles -- `[connect:planner-{n}]` numbered instances,
`[connect:supervisor]` a single one -- and the roles need distinct initials, since the
handles come from them. A `#@ scope = roles` line makes the unsuffixed sections after it
the model's common block, written per role pattern so that models compose in one file;
a model's role names must not overlap another's already there. The format is in
[models/README.md](../models/README.md).

What makes a model a model is that every "may not" in it is either a line of the
dot-file (enforced) or a sentence of a purpose file (told), and its README says which.

The other model shipped is [github](../models/github/README.md): review, triage and fix,
one instance per pull request or issue (`asb --role gh-review-1234 claude`), each
working on your built checkout through a layer of its own, and posting only when you
say so. And [market](../models/market/README.md): research for a purchase or a tender,
one instance per topic (`asb --role market-laptops claude`), reaching every public
website with nothing of yours in reach.
