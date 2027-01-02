# The readable engine: the program (#504)

`agent-sandbox` is 23,195 lines of bash in one file. This program makes it readable by a
software engineer: one module per feature, a low line count, and Python, in an
`agent_sandbox` package, where it serves that. It runs in stages, each its own pull
request, each measured before and after. This file is kept current by every stage.

## The target

**Decide, check, execute.**
- **Decide (Python):** one process per launch reads the flags, the project's
  `.agent-sandbox`, the profile and the host's state, makes every decision and every
  check, and produces a **plan**: the bwrap arguments, the environment, the steps before
  and after, and every message to print.
- **Check:** at a launch, the plan compiled at `asb --trust` is valid as long as the facts
  it was decided on are unchanged; a changed fact recompiles (Stage 5b).
- **Execute (bash, small):** carries the plan out: the keeper, bwrap, the terminal and
  the signals.

**One feature per module; a module's inputs are its arguments.** No module imports
another feature's module: they share only `core` and the data types. Where one feature's
output gathers what others say, each feature offers its part and the gatherer takes it
without importing them. The review's notes gather nothing: a note is a function of what
the file says, which `core` reads, so they are one module, `trust/notes.py`, and a value
that a note and a launch both judge is `core`'s (`core/values.py`).

| Module | The feature | Lines today | After (estimate) |
|---|---|---:|---:|
| `cli` | flags, the usage, which modes exclude which (and the file's header) | 1,290 | 520 |
| `dotfile` | `.agent-sandbox`: parse, read, write | 871 | 350 |
| `profile` | the profile contract, agents, accounts, effort, the context levels | 1,816 | 820 |
| `trust` | the record, the review, `--trust`, `--check` | 1,760 | 830 |
| `links` | the #401 link rules and records | 1,089 | 510 |
| `connect` | channels and modes, binds, pins, placeholders' paths | 3,379 | 1,550 |
| `briefing` | what the sandbox tells the agent: the purpose files, the briefing, every `[briefing]` key | 1,056 | 490 |
| `launch` | the order of a launch, which role it is; the plan | 626 | 300 |
| `init` | `--init` and the models | 2,449 | 1,130 |
| `roles` | `--roles`, restarts, `--list`, `--status`, the role verbs | 1,489 | 740 |
| `serve` | `--serve` and `--summarize` | 791 | 470 |
| `remote` | remote hosts, `--setup-remote` | 1,814 | 850 |
| `install` | `--install`, `--login`, agent versions, the tools | 826 | 510 |
| `net` | proxy, ports, ssh, gpu, conda, the CA, seccomp | 1,771 | 1,060 |
| `keeper` | the supervisor, joins, sessions, signals, placeholders' list | 1,843 | 1,570 (bash) |
| `core` | messages, paths, the state directory | 325 | 160 |
| **all** | | **23,195** | **about 11,900** |

"Lines today" is the map's count (below), at main fec9209. "After" applies the plan's
ratio for each module (Python logic about 0.4 to 0.5 of its bash, what stays bash about
0.85) to it; each stage corrects it with what it measures.

## The rules (the user's, for every stage)

- **The tests rule.** Each port moves its own tests to pytest, in its own stage. A bash test
  may be dropped only when all of these hold:
  - **the same coverage, written down:** a table of each bash test, the Python tests that
    replace it, and each thing it checks; what is not carried over is named, with a reason;
  - **both pass,** in one run on the same commit;
  - **both catch the same bugs:** each deliberate break the bash test catches is caught by
    its replacement too, the original bug among them where the test was written for one;
  - **the reviewer confirms it,** with breaks of its own choosing;
  - **the removal is a commit of its own,** easy to undo.

  Tests that run the real `asb` from start to finish stay for now, a small set per
  feature, until the bash side of the hand-over (arguments, exit codes, streams,
  environment) is gone. A test of a bash function that stays, or of a launch, keeps its
  form until the stage that moves what it tests. Two kinds of test are freed by a stage's
  first step, for the code that stage moves ("the pins, just in time"):
  - a test that calls an internal function is rewritten to drive `asb` once the kcov
    coverage of that function is equal or better (`scripts/func-coverage.py --compare`);
    or the function moves to Python at once, its bash function calling the Python;
  - a test that pins the mechanism (`tests/mechanism-pins.tsv`) is replaced, by name, with
    a Python test of the same behaviour, in that stage's pull request.
- **Python runs from asb's own environment** (Stage 1 built it: `install.sh`), Python
  3.13 or newer, isolated (`-I -S`), the standard library only at runtime, through the
  engine's `_as_python` alone. Nothing of asb's runs on the host's `python3` since
  Stage 1, so its Python may use 3.13.
- **Simpler code is the aim** (the user, 2026-12-26, for every stage from 4c on). Speeding
  things up is good only where it comes with simplifying; how often Python starts does not
  matter. So no answer is kept, cached or carried along to save time or a process: where
  asking Python again is the simpler code, it is asked again. What counts is that a launch
  does not get slower in a way a user notices.
- **A port starts from the spec, and translates nothing** (the user, the same day): what the
  bash's outputs are and their relation to its inputs, as statements that can be tested; then
  Python that meets them. The engine as it is tells the tests what the outputs are.
- **Every stage is measured before and after:** the line count by module, with the
  transitional lines apart; the time of a launch; the suite's result and wall time. (To Stage
  4b, the processes a launch started and how many were `python3`, too, in the table below.)
- **Messages stay word for word.** The tests read them.
- **The transitional mark.** A comment line `# transitional: STAGE` (the stage that removes
  it) marks code that exists only for the transition: in a function's header comment (or
  right above a Python `def`/`class`), the whole function; anywhere else, the lines to the
  next `# end transitional`. Every wrapper and bridge carries it, and
  `scripts/engine-size.py` counts the marked lines apart.

## The stages

| Stage | What | Bash lines | Python lines | Transitional | Engine time, ms (shared / inherit / default) | Whole launch, ms | Processes started | `python3` | Suite |
|---|---|---:|---:|---:|---|---|---|---|---|
| 0 | the tools, the baselines, the map, the pins (main fec9209) | 23,195 | 0 | 0 | 571 / 908 / 914 | 404 / 698 / 697 | 255 / 338 / 336 | 3 / 13 / 13 | 2,010 tests, 237 s |
| 1 | the bootstrap of asb's own Python environment, all of the engine's Python moved to it | 23,261 | 85 | 0 | 572 / 911 / 904 | 401 / 701 / 704 | 258 / 338 / 341 | 3 / 13 / 13 | 2,107 tests, 249 s |
| 2a | the bash regrouped in place, a section per module | 23,584 | 85 | 0 | 577 / 922 / 923 | not measured: no command changes | 258 / 340 / 341 | 3 / 13 / 13 | 2,150 tests, 260 s |
| 2b | the package's plumbing: pytest, its coverage, the boundary check | 23,584 | 85 | 0 | as 2a: the engine is untouched | not measured: no command changes | as 2a | as 2a | 2,154 tests, 255 s |
| 3a | `--init` in Python (`agent_sandbox/init/`), the engine call, the no-link file I/O in `core` | 21,149 | 3,539 | 110 | 566 / 912 / 911 | not measured: a launch runs no `--init` | 257 / 338 / 338 | 3 / 13 / 13 | 2,144 tests, 207 s |
| 3c | the agent that asb installs, its logins and the default agent, in Python (`install/`, `profile/default.py`, `core/which.py`, `core/runnable.py`, `core/accounts.py`, `core/profiles.py`); after 4c, and before 3d. The module `install` 824 lines to 223, 86 of them transitional; `profile` 1,344 to 1,154, 375 transitional | 18,342, from 19,147 just before | 9,916, from 8,731 | 817 | not measured apart | a role's, on an account: 800 / 1,039, from 726 / 969 just before, and 946 / 1,189 before 4c | not measured | not counted | 2,026 tests |
| 3d | `--roles` with the host's side of its session, `--list`, and a role's own `--status` and `--delete`, in Python (`roles/`, `core/stores.py`, `core/keeper.py`, `core/logins.py`, `core/external/tmux.py`); after 3c. The module `roles` 1,462 lines to 214, all but its banner until Stage 5a; the engine's readers of a profile that is not loaded go too | 16,908, from 18,344 just before | 11,172, from 9,940 | 783 | not measured apart | a launch runs none of it; `--roles` for five roles up to tmux: 202, from 286 before 3c; `--list` of 30 stores: 118, from 304 | not measured | not counted | 1,998 tests |
| 3b | the last verb off the launch path: remote | | | | | | | | |
| 4a | `.agent-sandbox` read, and `--apply`, in Python (`core/policy.py`, `dotfile/`) | 21,066 | 6,627 | 285 | not measured apart | 410 / 700, from 399 / 695 just before; a role's: 596 / 887, from 593 / 894 | not measured | as before | 2,203 tests |
| 4b | a profile's own file and a role's agent, in Python (`core/contract.py`, `core/agent.py`); what a profile declares, from its script to its dot-file; the module `profile` 1,815 lines to 1,499, 238 of them transitional | 20,768 | 7,341 | 553 | not measured apart | 384 / 649, from 429 / 684 just before; a role's: 559 / 871, from 607 / 930 | 161 / 240, from 262 / 341 just before (the unit harness) | as before | 2,138 tests |
| 4c | the approval of the project's file and its review, and what follows it in `--apply` and `--init`, in Python (`core/approval.py`, `trust/`, `dotfile/apply.py`); the module `trust` 1,983 lines to 953, `--check`'s plan the most of them. The links' record goes with Stage 5a | 19,147 | 8,731 | 594 | not measured apart | 459 / 774, from 381 / 697 just before; a role's: 604 / 914, from 817 / 1132 (with 15 purpose files) | not measured | not counted | 2,047 tests |
| 5a, 5b | the launch's decisions; the check and the plan store | | | | | | | | |
| 6 | what runs processes: measured, then decided | | | | | | | | |
| last | the bridges and the leaf helpers removed | | | | | | | | |

How each column is measured:
- **Bash lines, Python lines, transitional:** `scripts/engine-size.py`.
- **Engine time, processes, `python3`:** `scripts/launch-probe.sh`, in a role's sandbox: the
  median of 9 cold launches through the unit harness's stub bwrap, and one under
  `strace -ff` (each process to its own file, so no exec is split across lines). The
  processes are the execs that succeeded; they vary by about 3 from launch to launch (the
  engine's polling waits). The `python3` count includes the join (the harness's stub
  stands in for `join.py`).
- **Whole launch:** `scripts/launch-probe.sh --whole` on the test account: #411's
  reproducer, a stub agent under the real bwrap, median of 9.
- **Suite:** `.asb/host-tests.sh` (unit and integration) on the test account; the wall
  time as seen from the role.

Stage 0's measurements are in its pull request; the Python the engine ran on the host's
`python3` then: `components/join.py` 331 lines, `components/connect-sync.py` 514,
`profiles/claude/profile.py` 337, and 7 inline `python3 -` blocks of 310: 1,492 lines.
The host's `python3` (3.14.4 here) starts in 5 to 6 ms, with `-I` or without.

Stage 1 moved all of it to asb's own environment (`_as_python`): 0 lines on the host's
`python3`. conda-forge's Python starts as fast (3.13.18 and 3.15.2: 5.4 to 5.6 ms with
`-I`, in a role's sandbox and on the test account), and the Python starts per launch are
the same count, so the `python3` column counts the environment's interpreter from Stage
1 on. The launch now also checks the environment at its start: files only, no process,
50 to 60 µs.

Stage 2a regrouped the file in place, a section per module, and moved no code to Python,
so it frees no pin. `scripts/engine-regroup-check.py` proves that only the order changed
(`declare -f` and `declare -p` after sourcing, the lines as a multiset but for the
banners, the dispatch byte-identical). Every module's code lines are the same count, and
its comment lines grow by its banner's; the launch's time and processes are the same.

**The sections.** Each module's section opens with a banner, `# ===== MODULE NAME
=====`, and a line on what the module does and the stage that moves it: search for
`MODULE connect` to find connect. They run `cli core dotfile profile trust links connect
init roles serve remote install net keeper launch`, as `briefing` has nothing left in bash: the header first, `core`
after it since every module calls it, and `launch`, whose `agent_sandbox()` composes
every feature, last, right above the lines that run the engine. A function's phases and
nested functions stay inside it, whatever their module. A new function goes in its
module's section, and its row in the map at the same place: `scripts/check.sh` runs
`engine-size.py --check-map --counts --check-sections`, which fails on an item outside its section, and on a
row whose count of lines is no more so.

**shellcheck's ceiling (transitional: 5a).** Five of shellcheck's checks read a file in
order (SC2030, SC2031: a variable changed in a subshell and read after it; SC2128, SC2178,
SC2179: a name an array in one place and a string later). The new order gave them 73
findings, artefacts of it all, in 19 functions of 9 modules. They are capped, not turned
off: `scripts/check.sh` runs shellcheck on the engine without these codes, which must
find nothing, and `scripts/shellcheck-ceiling.py`, which fails on a finding
`scripts/shellcheck-ceiling.tsv` lacks, naming it, even where another has gone. Each
stage that moves a module out of bash lowers the record (`--record`, said in its
commit); by 5a it is about empty, and the ceiling goes.

Stage 2b gave the package what any Python code here needs to land: its tests, in
`tests/python/` with pytest (`scripts/check.sh` runs them, and so CI's check job), and
its coverage, by coverage.py, from pytest's runs (`scripts/coverage.sh package`) and from
the engine's (`_as_python`, through `coverage_run.py`, as the components), in the merged
report CI uploads (`python-coverage.xml`, the `package` component in Codecov). It
checks the rule above: `tests/python/test_boundaries.py` reads every import of every
module in `agent_sandbox/` and fails when a feature module imports, of the package,
anything but its own modules, `core` and the data types, `agent_sandbox/datatypes.py`,
and when `core` or the data types import a feature: the rule is a direction. The module
names are the map's. `launch` is held to it too until Stage 5a, whose composer imports
the features and gets the check's one exception, named. It added no Python to the package and changed no line
of the engine; `engine-size.py` counts `agent_sandbox/` only, so the tests' lines are
not in the columns. The bridge, the Python message function and the verb dispatch, which
section 4 of the plan put in Stage 2, come with their first callers: the message function
and the dispatch in Stage 3a, the bridge in Stage 4.

Stage 3a moved the first verb, `--init`, to the package (its 2,653 lines of bash to 124, of
them 61 transitional; 3,088 of Python, about 1.2 to 1 against the plan's 0.4 to 0.5,
ruled to stay a faithful port, with a restructuring of its own to follow): `agent_sandbox/init/`, whose
`go()` is the run, a call per phase in the engine's old order (the template, the
environment, the plan of changes, the checks before any write, the writes, the report),
with the no-link file I/O in `core` (`core/files.py`), which every feature that writes in
a project will need, and every external program it runs behind `core/external/` (`git`,
`conda`, over one runner, `process.run`), each function named for what the code needs, not
for a tool's flags, so that swapping a tool changes that module only. The engine keeps the flag parse and its refusals (cli) and hands the
flags over as explicit arguments (`_as_init_py`). **What a bash module still owns, the
Python asks the engine:** `ENGINE __query INVOKED NAME ARG...` (core.Engine), answered by
`_as_query` in the engine's core, refused inside a sandbox, in no usage text. Each of its
arms is a call of the function that owns the rule and nothing more, its answer fields on
stdout ended by NULs, the function's own messages on stderr. `keeper-live` stays. The shipped
models' list the Python makes itself, as `_as_models_list` does. The Python reads the keepers' records itself (`keeper/binds`, `keeper/policy`,
`project`, as `_as_keeper_binds` and `_as_keeper_policy` write them) and asks only whether
a keeper runs. Messages and files are byte for byte the engine's, with one difference,
ruled: bash's own error for a missing `keeper/policy` is not said. The oracle (below)
proved it on every `--init` of the unit suites. The tests that pinned the mechanism (a
`date` stub for a backup's stamp, a wrapper of the engine's read) are pytest tests of the
same behaviour now, the clock injected and the read hooked (`tests/python/`). **Two checked
writes of `.agent-sandbox`, until Stage 3b:** `--init`'s, `--apply`'s and `--trust`'s is
`core.files.write_checked` (T86): one `O_NOFOLLOW | O_NONBLOCK` open decides, and a failure
is one line. `--setup-remote`'s script keeps the engine's `_as_dotfile_write`: an
`lstat` compared with the open descriptor, a reopen through `/proc`, and its own words.
Both write an existing file in place, keep its inode and mode, and note a hard link.
They differ in how they check the file and in what a failure says.

**The dot-file as a document** (`core/document.py`, `init`'s restructuring, T66 to T68):
the project's `.agent-sandbox` read once as the launch's parser reads it, into sections,
and written by one writer in one layout (a tab before a section's lines, an empty line
before each header, the file's one kind of line end), which bash reads exactly as it
read the file: a test runs the engine's parser on what it writes. **While bash reads the
file (until Stages 4 and 5a), the layout stays within today's syntax.** Then the format is
free, and today's reading becomes the reader of old files. **A named difference goes with
bash's reader:** the blanks of a line are the same in every locale, those a launch's
`[[:space:]]` has in a UTF-8 one, U+3000 and fourteen others besides the ASCII ones (`BLANKS` in
`core/text.py`). bash reads these as text in the C locale, and in a UTF-8 one on a line with a
byte that is not UTF-8. The writer never adds one.

**What the dot-file says** (`core/policy.py`, Stage 4a): the policy, each line of the
document given its meaning once. One table holds the grammar: what a section's suffix is, its
keys, whether a later line replaces an earlier one or adds to it, and what lines mean together
(a conda environment's name or its prefix, `-` for none, `~`). The policy is total: a line that
is refused or ignored is in it, with why, so that an approval can be over all the file says.
`for_role(ROLE)` gives what applies to a role, in the order it applies. No bash reads a line of
the file for its meaning any more; `tests/python/test_policy.py` holds this reader to the answers
the bash one gave, recorded before it went.

**The bridge, until Stage 5a:** the bash that remains has what a file says in the `_df_*` variables.
The line's own answer brings them, for the one file that the line goes by, its role and its profile:
`dotfile/bridge.py` has the variables' names and their packing, and no rule of the
file. No bash reads or asks for a file by itself. `--setup-remote`, and what `--check` says of the remotes, ask for the names of
the `[remote:NAME]` sections, and for what one of them says (`remote/`), until Stage 3b. With no answer a
launch, a review and an approval refuse: there is never an empty policy.

**What a profile's own file says, and a role's agent** (`core/contract.py`, `core/agent.py`,
Stage 4b): `core` holds what the files say, a feature what a verb does, so these are `core`'s
beside the policy: the review, `--install`, `--roles` and the launch need them, and a feature
imports no other. The contract is one frozen value, a field for each thing that docs/profiles.md
says a file may state and a channel a value of its own, and a function of the texts, the
profile's directory, the home and the environment. Each line of the file is read for itself: one
that refuses the file takes nothing from the others (T110). It looks at no path: the
base is held against the protected paths once the file is read, for every line that reads it
(`core/profiles.py`, T125), and `{slug}`, which the profile's
module knows, stays a template until a launch fills it in. What a profile is, the five keys
that its script declared until this stage, is in it too, so what asks of a profile that is not
loaded reads its files alone, and sources no script.
A role's agent is one value too: the
command, the account and the levels, each with where it was said, by one order for every
reader; a form of the line's that does not reach the role is a refusal, and no value. The contract's variables come with the
line's answer (`launch/names.py`), and bash plays them once it has sourced the profile's script (`_as_contract_play`), since a list
of the file's adds to the script's own. `tests/python/test_contract.py` holds the reader, and the engine's variables, to what the bash
reader gave, recorded before it went; `tests/python/test_agent.py` holds a role's agent so.

**The approval** (`core/approval.py`, Stage 4c): an approval is of a content, the file's text and
that of every purpose file and addendum that a launch can brief a role from. The record holds its
digest, which alone decides, and the content, for the next review to compare with. What a project's
file is against its record is one of five words, its standing: none, new, approved, changed, gone. What is left of the
bash that asks for that word alone (`_as_standing`: `--setup-remote`) asks each time it wants to know, and
keeps no answer. There only `approved`, alone and with status 0, is an approval.

**What a line of asb says** (`core/line.py`, Stage 5a). Two tables, a row for each flag and a row for each verb, and one list of what cannot
stand on one line. The reader says the verb, its own words, the role that the line names and where, the
values, and the command with its words untouched, or the one reason why the line is refused. A word
that asb does not read is the command's, or the line is refused.
`tests/python/test_line.py` holds it to the clauses by hand, and to what holds of every line that its
own flags and verbs make, so that a new flag is under it from its first day; a record of what the bash
loop said stands beside.

**The one question** (`entry.py`). Every line begins with one start of asb's Python, which judges the line before it reads or asks
anything, and then does one of two things. A verb that needs nothing of the engine's is done in that process: the usage, the version,
every refusal, `--init`, `--install`, `--set-default-agent`, the lists, `--login` and `--apply`. For any other line the answer has what the
engine's later phases read of the line (`cli/__init__.py` names them), who runs, and what the project's file and the profile's own say of
that role (`launch/names.py`); `_as_line_names` is the engine's table of the names. Where the project's file is to be reviewed first and someone is at a
terminal, the answer is that and no more: the review is asked, and then the same question again. The answer is on fd 3 and says at its end that it is whole; with none, or with one that is not, nothing is run, and the
gate is closed until an answer opens it (`_line_open`, looked at once, right after the answer, and set by its player alone). The engine takes it by a command substitution, in which a Ctrl-C reaches such a verb under every
bash. An `asb` inside a sandbox asks nothing: it runs a command as it is (`_as_inside`), and refuses any other line.
`tests/python/test_entry.py` holds the answers to the clauses, and `tests/unit/line.bats` the engine to them, for each kind of line.

**Who runs** (`launch/who.py`, Stage 5a, T110): the role's agent and its arguments, its
profile, binary, account and levels, or why the line is refused, as one function of the line, what
`launch/file.py` has of the project's file, and the host. It is in the order in which a user meets
it: what the line alone says, the review, the role's agent, what runs, the gate, the levels and the
account. A kind of line that needs no binary, account or level asks for none. What is left to bash decides nothing of it: a level goes
to the profile's hook, and where there is none, which only the script can tell, the answer's own sentence says so (`_as_levels_apply`); an account's directory is
wanted by a cold start alone, which only the keeper's phase knows (`_as_account_start`); and the offer to install an agent comes after what the later
phases refuse (`_as_install_now`).
`tests/python/test_who.py` holds it by clause, over lines made of every way to name an agent, a
profile and an account, and beside a record of what the engine did.

**What each channel and path is given** (`launch/given.py`, Stage 5a, T112): the preset, how copy-on-write is made, and for each channel of the
profile's, for the project and for each path declared its mode, source and scope, as one value, by one loop over what is said, in one order: the preset, `[share-memory]`,
the file's `[connect]` for the role, the variable, the line. The same value has which files the role is briefed from. A line of `[connect]` has one reader, `core/connect.py`, which the
review asks too, so the two say the same of it; what no sandbox is given is `core/protected.py`'s. bash is handed the maps that
the keeper reads (`_as_line_maps`), and the whole as one word, which it holds and hands to the launch's question unread (`Handed`).
`tests/python/test_given.py` holds it by clause, over whole inputs drawn from every place where a word may stand, and beside a record of what the engine did.

**What is read from a source into a role's store** (`launch/reads.py`, Stage 5a, T116): the seed, the three-way sync, the shadow check, the copy that a profile's filter reads, and what a session that joins has of its own, which is taken away here too.
Each opens its source once, part by part, as the launch judged it, with no part a symbolic link (`core/opened.py`, a file that stands alone), and reads below that opening. A store is made below an opening of its own directory, beside its name, and has the
name once it is whole. A launch opens every source before it makes anything, and then reads (`launch/made.py`); a session that joins has its stores made by a question of bash's (`_as_read`), until Stage 6. The sync itself stays a component, `components/connect-sync.py`, which the package loads and hands the opening. The component answers with values, and what a launch says of them is made here (`Notices`), a sentence for each file.
`tests/python/test_reads.py` and `test_opened.py` hold it by clause.

**What a role keeps for a path** has one name, by whose path it is, what it is, the path and the scope: `Store.slot`, in `core/stores.py` (Stage 5a, T117). `--reset` goes by it (`launch/reset.py`, held by `tests/python/test_reset.py`), and so does a
session that joins, for the role's own files that its profile changes (`kept_at`, `launch/given.py`). A launch's plan goes by it too (`launch/plan.py`), so nothing else names a store.

**What the links and the pins make of a launch's mounts** (`launch/links.py`, `launch/pins.py`, Stage 5a, T116). Each is a function of a list of mounts, the paths that were declared, and
the host, which is read into one table, each part of each path once (`core/ways.py`). The links: a mount goes to where the links on the way of its place lead, and with it each that lies below, and binds what its declared source leads to; what gives the role something that it has not without the link, in the link's mode, is named, for the gate; and what an approved link
brings is bound at its own place. The pins: each directory by which the role could move what it was given is bound onto itself. A pin and a link's mount stand by one rule, behind the mount in which their place lies and before all that is at it or below; and where a line's own
mount stands at the very place, there is none for the link. So no link changes what a line gives its own place, or what lies below it. In the
list as it ends, the way of each place is looked at once more: a link that lies in asb's own, a store, the role's directory of a layer or an account's, is covered, as the role may have left it there; any other refuses the
launch. A row of the list is a mount or a link that is made inside, and has bwrap's words only as it is told them (`launch/rows.py`). `tests/python/test_launch_links.py` and `test_pins.py` hold them by clause, and over trees and lists at random beside the kernel's own following.

**A launch's one question** (`launch/mounted.py`, Stage 5a, T116, T120). bash hands down once, in a file of groups (`_as_launch_question`), the line's answer as one word that it has not read (`given.Handed`, with what the sandbox may reach), and what the profile's script and the launch alone say. The package decides
all that the sandbox has, from the outer to the inner: its world (`launch/world.py`), the base and the places (`launch/base.py`, `launch/plan.py`), ssh's and the proxy's, and the variables (`launch/environment.py`); it judges the links, leaves the view on record, asks what has to be approved, makes the pins, and
does what is to be done on the host. It writes all that bwrap is told, and answers the list of the mounts, for the keeper's record, what a session that joins reads, and the mount points that the session's end takes away. The view (`core/mounts.py`) has what shows at each path, what a link brought, and of each link on a declared path's way where it leads and whether it gives the role something: so
`asb --trust` asks about the links for which a launch is refused, and no others. The gate is the review's (`trust/__init__.py`), handed in by the entry, as no feature imports another. Under `--preset native` nothing is asked: what was decided is made, and bound as it is.

**What a launch does on the host** (`launch/made.py`, Stage 5a, T117) is done in one place, once all of it is judged and approved, and nowhere else: each source is opened; a link that lies in asb's own is covered; what is to be there is made, an account's links
too, and each missing place below what shows the host read-only, where bwrap can make none; the sources are read into their stores; the pins' directories; and last the role's record. So a launch that is refused for what a path is leaves its view on record and
nothing else. Each thing is made in a directory that was opened part by part. No mode and no owner of a place is known there. The view of a source that a profile's `filter:` names is made of its bytes, by the profile's module (`core/module.py`), and written by the package.
Every source is opened as it was judged, but the system's own, on whose way neither a role nor the user writes. The working directory is the one that the launch began in, by the kernel's own word for it: a shell looks for it by its name. Whatever is at that place since, a link or another directory, refuses. A
profile's own bind and an agent that is named by its path are judged by the guard where they lead (`core/protected.py`), and a link on the bind's way has to be the user's own, as no line shows it to a person who could be asked. `tests/python/test_made.py` holds it by the whole question, with a path turned before each step, and over hosts and lines drawn at random; `tests/integration/places.bats`, under the real bwrap.

**The world and the environment** (`launch/world.py`, `launch/environment.py`, Stage 5a, T120). The world is what a sandbox has whatever a line says: the system, read-only; blank places to write in, or the host's own under `native`; the GPUs' nodes; the agent and asb's tools. The home is never bound for being the
working directory, whatever name `HOME` has for it (`reach.working`). A variable is there by one of nine rules or not at all, and of two for one name the later holds. `tests/python/test_world.py` and `test_environment.py` hold them by clause, and over callers, profiles and files at random; `tests/unit/world-launch.bats` has whole launches.

**A launch's ssh** (`launch/ssh_files.py`, `launch/broker.py`, `core/external/ssh.py`, Stage 5a, T120). ssh's configuration, with every file that an `Include` names, and `known_hosts` are judged before any program of ssh's runs: by the line's answer, for a launch and
`--check`, and first in the launch's question. The guard has two answers for them (`core/protected.py`): a file `stays` where no line can give it, and a directory is one in which the user's links stand `alone`. The mounts that are known by then are decided with the others; each host is
resolved behind the gate, and with it which key is for it. The agent runs before anything of the role's is made. The session's end goes
by `agent.pid`, whoever ends it. `tests/python/test_ssh_files.py` holds the judgement, its reader of `Include` beside the real `ssh -G`; `test_broker.py` the rest, by the whole question; `tests/unit/ssh-launch.bats` has it by whole launches.

**The network's mode** (`launch/network.py`, `launch/strict.py`, `core/external/pasta.py`, Stage 5a, T120). The question answers the whole command that the keeper starts, which bash runs unread: the program that becomes bwrap, or under `strict` pasta, which starts
`strict.py` in a network namespace of its own. That reads the gateway from the kernel's table, loads the firewall, and becomes the same. The firewall's text is written on the host, whole; the gateway is a name in it, which the program inside defines. `/bin/sh` stands before the program, as pasta's AppArmor
profile lets it start nothing outside the system's directories. Whether this host's bubblewrap can make a sandbox (`core/external/bwrap.py`), and which filter of system calls it has (`reach.filter_at`), the line's answer finds, for a line that may start one; bash says the first where it is about to, as it alone knows when (Stage 6).
`tests/python/test_network.py` holds each by clause; `tests/unit/network-launch.bats`, `strict.bats` and `seccomp.bats` have whole launches, and `tests/integration/strict.bats` the real pasta, nft and bwrap.

**What becomes bwrap** (`launch/start.py`, Stage 5a, T116) is started by its path, with no environment, in bwrap's place, by the keeper, and under `strict` by the program in pasta's namespace. The package's words name the sources that were judged by options of
its own; it opens each, through no link, by the one function that the reads use (`core/opened.py`), and hands bwrap descriptors, and its words by a file that has no name. An option that nobody turned stops bwrap.
`tests/python/test_mounted.py` and `test_start.py` hold them, and `tests/unit/ro-pins.bats` whole launches.

**The role's own layers** (`launch/layers.py`, Stage 5a, T116) are mounted by a program of their own, started by its path by the keeper's supervisor, beside bwrap. For bwrap a layer's place is a blank, with what lies below it mounted there; and it waits,
by `--block-fd`, at a named pipe that it holds open for both itself, so that without a word there it waits for ever. bwrap ties the sandbox to its parent only after that, so whoever is left ends the launch's process group: the supervisor where the program fails or is killed, the program where the supervisor is. The program takes the rights of bwrap's own user namespace, makes each layer of openings (`core/opened.py`) in
a copy of the host's mounts of its own, enters the sandbox, puts the layer over the blank, moves what was on that onto it, and writes the word. So nothing of a layer's directories is in the sandbox at any moment, and no program runs there before they are
in their places: the keeper's payload is found by the sandbox's `PATH`, so it may be one of the role's. A session's own layer (`join-scoped`) is `components/join.py`'s, and comes here with Stage 6.
`tests/python/test_layers.py` holds the step with the kernel's part played, and `tests/integration/layers.bats` with the real one.

**What a session is told of its sandbox** (`launch/briefing.py`, `launch/briefs.py`, Stage 5a, T123). The text is a function of values, which reads nothing: the whole of it, the short form that the agent is handed at each start, and a word each for the
profile's refusal hook. The launch's question makes the values, once its list of mounts is as it ends: what is said of a place is read off the mount that the launch made there, and a place with none is in no list. Each file is written once, before anything of the
role's is made, and one that cannot be refuses the launch; the record of the purpose that the role was last told is the last thing that the question does. The profile's hook puts files of its own into the same directory before that, so bash makes the directory. `tests/python/test_briefing.py` has each sentence as a session reads it, by every value; `test_briefs.py` has the sentences and the mounts of one launch side by side.

**What a role is started and watched with** (`launch/told.py`, Stage 5a, T113): the text of its first turn, the context and the asking file, its inbox, and where its summary line is, for a line of asb, by the file in
force for the role. One line of a key holds, and a path in the project is `core/values.py`'s `project_path`, for the review too. A file that the role keeps is named by what `launch/given.py` gives the file's own place and that of
the one beside it. The first turn's text is all of one file, read by one opening of it, for a line that starts a session of the agent's and for `--check`, and by no other. A level of the context file's that is no value refuses a
session where the other two levels do (`launch/who.py`). bash hands the answer's names on to the profile's hooks (docs/profiles.md), and `--serve` keeps a rule of its own for its prompt and its paths until Stage 6, each held to the package's by a test.
`tests/python/test_told.py` holds it by clause and over the forms of a path by what is given each place, and `test_entry.py` by the kind of line.

**What `--check` says of the policy** (`launch/check.py`, Stage 5a, T113): who runs, what the sandbox may reach, and what the role is briefed from, started and watched with, a line for each thing that holds, and a row for each
channel and path, once. No sentence is worked out there: each says a value that a launch goes by, so the two cannot differ. What the profile's module says, which levels its agent takes, its own
telemetry and its notes of the role, is asked of it in the process (`core/module.py`); of its script, for `--check` alone, the lists that it sets (`core/external/profile.py`'s `lists`). The GPUs' nodes on this host, and the sentence for a port that is published at an address, are the package's too (`launch/reach.py`), and the
launch binds and says what it is handed.

**What a profile says as code** (`core/module.py`, Stage 5a, T125) is a module of Python, `profile.py` beside the profile's own file: the agent's name for a project, whether a line is one that the profile runs, its notes for `--check` and for
the review, its agent's own hosts and levels, and the views that a store is seeded with. Values in and values out: `core/questions.py` has what is handed, and is all of the package that a module imports (`test_boundaries.py`). It is loaded once, in the process that
asks, and `--status` and `--shutdown` ask nothing of it. The words and settings of a session are still its script's, until no profile has one.

**What a profile adds to a launch** (`launch/prepared.py`, Stage 5a, T125) is a value of its module's too (`questions.Launch`): files of the role's own, programs that check them or make one, what is shown inside, variables, a refusal. It is asked for before anything is made, by `--check` as by a launch, and made with
the rest of what a launch makes (`launch/made.py`), behind the gate. A profile opens no file of the user's: the package reads it once, where the guard takes each link on its way for the user's own (`core/protected.py`). What the agent forgets where the account is another (`questions.Change`) is written to the role's own store in
place, by one opening. `tests/python/test_prepared.py` holds both by the whole question, `test_profile_sshd.py` what OpenSSH is given, and `tests/integration/sshd.bats` that it takes it.

**What a launch gives its role is decided before anything of it is done** (`launch/plan.py`, `launch/base.py`, Stage 5a, T117). A place is a channel's path, a line's, or a hidden one. `gives` is the one clause of a mode for each of them, and the two
kinds differ only where the source is not there; `planned` goes through the places, the outer ones first, so that the deeper line governs what is below it; and `based` is the agent's state directory, or an account's in its place with the base's
own entries. A `Plan` is all that comes out: the mounts, what is to be made and to be read for them, what is on record, what is said, and of each place what it is given or why it is refused. The host is asked by one table of ways alone
(`core/ways.py`), in which what is to be made is there for every place after it; so nothing has to be made in order to be seen, and neither module can make anything. What another role's store has at a path is one lookup in that role's record
(`core/stores.py`'s `Store.held`), and what lies below that store is reached through no link. `tests/python/test_plan.py` and `test_base.py` hold them by clause, by the table of modes, and over hosts and lines drawn at random. A launch goes
by it, and `--check` prints it.

**What `--check` says that crosses between sessions, and of the lines that change nothing** (`launch/check.py`'s `crosses` and `unheeded`, T125): a row for each channel and path that is not the role's own, by the profile's `reach`; and the
lines of `[connect]`, `[share-memory]` and `[agent]` that no launch goes by. With them all that `--check` says of a role is one text (`text`), which the engine prints: no bash of its tables is left, and none asks a profile for a project's name.

**What `--check` says that a launch binds** (`launch/check.py`'s `binds`, T117) is that plan, printed: a row for each place, in the launch's order, with what the launch gives there, or the sentence by which it is refused. It is of the place as it was
declared: what a link on its way makes of it is the review's.

**What `--check` says of names that asb did not choose** (`launch/check.py`, Stage 5a, T113): the source trees that the active conda environment imports from and the role cannot read, and what is
in the agent's state directory and the profile has no word for. A name in it is shown by `core/terminal.py`'s `shown`: of
a character that does not print, its bytes. The source trees have one reader, `core/conda.py`'s `sources`, for `--init` too; and a line is written for one, in `--init`'s file and
in the `--apply` command alike, where it reads back as that path, a directory, `read-only`, and nothing else (`core/connect.py`'s `reading`).
`tests/python/test_check.py`, `test_connect.py` and `test_init_envlines.py` hold it by clause and over a table of odd names (`odd_names.py`).

**A message of the package's** (`core.msg`) is one line, and what does not print in it is shown, whoever gave it: a caller has nothing to remember. A block of lines (`core.say`) keeps its own line breaks and tabs, and
a list in one is `core/text.py`'s `indented`, which shows each line. The review's line alone says that it is asb's own, for its colour. What bash says of an answer is shown where the answer is handed over, by the names of the sentences (`launch/names.py`, `handed`).
`tests/python/test_messages.py` holds it, and `conftest.py` looks at every message of the Python suite.

**What a launch goes by** (`launch/file.py`, Stage 5a). A launch reads the project's file, and each purpose file that it
names, once. Whether they are approved, the role, the policy, what is said, what the keeper has on record, the copy that a join goes by and
the text that a role is briefed from, its purpose file's and each addendum's as one (`launch/given.py`'s `briefed`), are of that one reading, which bash hands on as text. `--status` is given the digest, and that the file is not approved, in place of a reading of its own. A role's purpose is asked
for by a line that starts a session in a sandbox, and by `--check`, and by no other. After a review the question is asked again.
What runs of the project, and so whether the keeper's copy is the one to go by, is asked of the state directory in the same answer (`held`), and that copy read (`kept`).

**The review** (`trust/review.py`, `trust/notes.py`, Stage 4c): the content is read once, shown, and a
yes approves that or nothing. What is shown is a value, and so are the notes, in the order of the file's
lines. One process shows, asks and records, for `--trust`, `--check`, `--apply`, a launch and `--roles`
(`trust.Trust`; for all but `--apply` where the line is read, `entry.py`), and returns no answer to "is it approved": who needs to know asks for the standing. The
links' questions come after it, in the same process. It took the place of 1,440 lines
of the engine, with its temporary copies, its signal handlers and its results in globals.

**The links that lead out** (`core/links.py`, `trust/links.py`, Stage 5a; #401, #409). A symbolic link P that leads to T
stands for the declaration `P = MODE outside:T`, and is approved by itself. It is a value: P, each link on its way with its text, T, whether
that is a directory, and the mode. It is read from the host each time, and is approved where the record has the line of
what was read; nothing is read back from the record into a link, so an approval outlives no change of one. What waits is
found from the views that launches leave, one for each profile and role: what a launch found of the links of its paths is on
record there, and the review goes by it; one that leads elsewhere since is judged by what the view shows. What
shows at a path of a view has one answer, `core/mounts.py`'s: the last of the mounts at it or above it. A launch hands its
gate the links that it read (`launch/mounted.py`), and a join asks for its source by itself (`_as_src_guard`, until Stage 6). The answer hands bash the view's name.

**The agent, its installs and its logins** (Stage 3c). Which file is the agent that a word names is
`core/which.py`'s to say, for a launch, a role verb, `--roles` and `--login` alike: a path, the version that asb
installed, or the first on PATH. An `asb` inside a sandbox has no Python of asb's and keeps a lookup of its
own (`_as_nested_bin`), held to the same by a test. `core/runnable.py` says which profiles have an agent that asb
can run and which is the default; `core/accounts.py` where an account is. `install/` is `--install`, the offer of
it at a launch, and `--login`: a version, and an account, is whole or not there, and nothing is made or removed through a link
(`core.files.not_own`). The bash that remains asks for the offer of an install (`install/launch.py`), until Stage 5a, and takes an answer only when it is whole.

**The roles' stores** (Stage 3d). Which directory is a role's store, and what the records in it say, is `core/stores.py`'s, for
every verb that asks; whether a role runs is `core/keeper.py`'s, a second copy of the keeper's rule until Stage 6, held to it by a
test; when a login ends is `core/logins.py`'s. `roles/listing.py` is `--list`: it asks the engine nothing, and reads the state directory
alone. `roles/status.py` and `roles/deletion.py` are a role's own verbs. `--delete` does not judge by that second copy: it asks the
keeper, by the engine's query, and no answer leaves the stores. What only bash can ask, the note on the proxy's CA, its port and the sessions of
a daemon inside, `_as_role_status` hands over or joins for, until Stage 5a. `roles/opening.py` is `--roles`, once bash has
asked its reviews: it checks each role as its launch will have it, and opens the session (`roles/session.py`, `core/external/tmux.py`). `roles/watcher.py` is the host's
side of that session, a copy of the process that opened it: it goes by the code and the profiles of that time, whatever is installed under it later, and
reads the project's file, its approval and the accounts when it takes a marker. So every module that it can need is loaded before the copy is made. What `--list` knows of Claude Code's own files is `roles/transcripts.py`, until a profile's hooks are Python (Stage 5a). A file
that a sandbox writes is read by `core.files.read_if_regular`, and printed by `core.terminal.printed`.

**A remote host** (`core/remote.py`, Stage 4c): what a `[remote:NAME]` section says, its values,
whether it can be used, and what the review says of each line. `--setup-remote` and `--check`
ask it of a file's one remote (`_as_remote_eval`, a player until Stage 3b). What a
value may be, where more than one feature asks, is `core/values.py`'s; and what no sandbox is
given, a secret store, asb's own files, the agent's state and login, is `core/protected.py`'s
(Stage 5a), and no rule of bash's.

**`--apply`** (`dotfile/apply.py`, Stage 4a): the header's check, by the grammar's table; the
place, which the document finds; the lines put into the text as it was read, never the
document's own layout, so every other byte stays; the write; and what is said of them. Then,
since Stage 4c, the review and what follows it: the standing afterwards, not the review's
status, says whether the change was approved. The review is `trust`'s (`trust.written`), which
`__main__.py` hands to the verb as a function (`core.approval.Review`), as no feature imports
another; `--init` is handed it too. `--setup-remote DEST` takes the lines alone
(`add`), and asks for the review and the standing itself, until Stage 3b.

**Two things the program keeps true.** The version has one source, `VERSION`: the
engine's `--version`, the package's `__version__` and the installed copy's read the file
beside them, and no code holds the release as a literal. `install.sh` installs from one
unpacked tree with no git: its git uses are the standalone run's clone, and the
installed copy's build marker, best-effort. `tests/unit/installer.bats` installs from a
copy of the tracked tree with no `.git` and every git call failing, and gets the same
files.

## The tables

- **`scripts/engine-modules.tsv`, the map:** every function of the engine, every phase of
  `agent_sandbox()` and `_as_init`, and the file's header and top-level glue, each
  assigned to a module, with a note where the assignment isn't obvious. Its items are
  anchored to names and text, so moving whole functions changes no row but a glue block's,
  `(after FUNC)`, named by the function before it. Its rows are in the file's order.
  `scripts/engine_parse.py` says how each item is found.
- **`tests/pins.tsv`:** every engine function a test uses by name, per test file: its
  kind, its module, the stage that moves it and its route. `tests/unit/pins-table.bats`
  fails when a use has no row, or a row no use.
- **`tests/mechanism-pins.tsv`:** every test that pins how the engine does something
  rather than what it does, with the behaviour a Python test would assert instead, and
  the stage whose pull request replaces it.

## The tools

```
scripts/engine-size.py                 # lines: the file, by module, the largest functions
scripts/engine-size.py --tsv           # the same as records, for a baseline file
scripts/engine-size.py --functions     # every function, with its module
scripts/engine-size.py --state         # per module, the shared state it reads and writes
scripts/engine-size.py --check-map     # what the map gets wrong (--counts: its lines too)
scripts/engine-size.py --check-sections  # what sits outside its module's section
scripts/engine-regroup-check.py OLD NEW  # the proof that a regroup changed only the order
scripts/shellcheck-ceiling.py          # the engine's shellcheck ceiling (transitional: 5a)

scripts/launch-probe.sh                # the engine's own launch, per preset, here
scripts/launch-probe.sh --whole        # the whole launch, on the test account

scripts/oracle/oracle.sh OLD NEW VERB OUT [BATS...]  # a verb's every run, OLD's engine against NEW's

scripts/coverage.sh engine             # kcov over the unit and integration suites, merged
scripts/func-coverage.py coverage-out FUNC...                # its coverage, per function
scripts/func-coverage.py --compare BEFORE AFTER FUNC...      # the gate: two such outputs

scripts/pins-used.py                   # the engine functions the tests use by name
```

**The coverage gate counts only what kcov counts.** kcov reads the script itself to
choose the lines it counts. Its default bash parser loses its place at a quoted command
substitution that spans lines (`x="$(` ... `)"`) and counts no line after it until it
finds its place again: at fec9209 it counted 7,590 lines of the engine, 43 of them in
`agent_sandbox()`'s 3,234, all from its line 3,166 on. Its basic parser counts 13,793, every
line the default one counts among them, with the same verdict. So `scripts/coverage.sh`
runs kcov with the basic parser (`COVERAGE_KCOV_PARSER=kcov` gives the default one), and
leaves the engine's heredoc bodies (742 lines, never run) out of the merged report, as
`func-coverage.py` leaves them out of its counts. A function whose code kcov counts no
line of is `blind`, and `--compare` fails it.

## The oracle

A verb that moves to Python must say and write what the engine did, byte for byte. The
tests assert on parts; `scripts/oracle/oracle.sh OLD NEW VERB OUT` compares the whole. It
runs NEW's bats files (default: the unit init suites) with an engine of its own: any call
without VERB runs NEW's engine; a run of VERB in a test's harness runs twice on the same
state, OLD's engine first, then the harness restored from a snapshot (`rsync`, content
checked, in place) and NEW's, whose result the test gets. It compares the status, stdout,
stderr and the harness's tree after each (every path's kind, mode, content and link
target, and whether a file there before was written in place or replaced), and exits 1 on
a difference, naming it (OUT/verdict). Its exceptions, applied to both runs alike: the
engines' own directories; a backup's time stamp; a temporary file's name; a git
directory's index and the times in its logs; bash's own diagnostic's line number; and the
one ruled difference of Stage 3a. It is run by hand at a verb's move (OLD the base, NEW the
branch) and at a later change to moved code (OLD the code before it), not in CI: after the
move the old code is gone from the tree. A test that reads the engine's own text
(`$(dirname "$ENGINE")/agent-sandbox`) cannot pass under it, and runs no verb.
