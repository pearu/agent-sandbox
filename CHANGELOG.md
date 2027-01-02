# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com); the project
uses [Semantic Versioning](https://semver.org). Pre-1.0, minor versions may
break compatibility.

## Unreleased

Roles, the keeper, and the claude profile as data. Several defaults change and several
names are gone; there are no aliases for removed names before 1.0.

### Security

- **A security fix in the egress proxy's addon: run `install.sh` again to have it.** The
  proxy runs the copy of the addon that `install.sh` puts in `~/.config/agent-sandbox`,
  and nothing says that the copy is old. The addon now answers a request before it logs
  the refusal, and a hook of the addon that fails refuses: the client gets a 403 that
  says the proxy could not judge the request, `blocked.log` a line ending in
  `not judged`, and the proxy's own log
  (`journalctl --user -u agent-sandbox-mitmproxy`) the cause. A list that is there but
  cannot be read, `allowlist.txt` or a session's own, refuses the same way and is named.
  A name that cannot be looked up is refused, with a 502.
- **`install.sh` puts the proxy's addon in place by a rename,** a part of the same security
  fix. It is written beside the old one first, so an install that fails midway, on a full
  disk say, leaves the old addon as it was, says so, and restarts nothing.
- **A second security fix in the same addon, by the same `install.sh`: the proxy passes
  HTTP only,** with HTTPS and WebSocket. **Another protocol sent through the proxy to an
  allowed host, SSH or DNS in a tunnel say, no longer passes.** asb's own SSH (`[ssh]`,
  `--ssh`) does not go through the proxy and is as before.
- **A third, by the same `install.sh`: names, paths and the `Host` header are compared as
  a server takes them.** **A request that names another host than the one it is sent to, in
  its `Host` header, its target or its TLS server name, is refused with a 403 that names
  both;** a client that does so on purpose, a test of a virtual host say, meets it. Hosts
  are compared whatever their case, final dot or `xn--` form, in `allowlist.txt`, `[allow]`
  and `[deny]` alike, so a line in capitals now counts. Under `retrieve-only` and
  `[net] git` a push and a GraphQL document are read the way a server reads them; under
  `retrieve-only` git's fetch is the request that git sends, and **a GET or a HEAD with a
  body is refused,** which a search API that takes one meets, and so is a request with an
  `X-HTTP-Method-Override` header or its like. A header with a line end or a
  NUL in its value is refused. Control characters of a request are written as `\xNN` in the
  logs.
- **asb's proxy no longer reads your own mitmproxy configuration,**
  `~/.mitmproxy/config.yaml`; it reads the one in `~/.config/agent-sandbox/mitmproxy`.
- **A line of `.agent-sandbox` that ends in a character cut short no longer takes the next
  line with it.** Under bash before 5.3, in a UTF-8 locale, a line whose last byte begins a
  character that does not end (an `é` saved in another encoding, a cut at a length) was
  read as one with the line below it, so that line was lost: with a `[deny]` header there,
  the hosts it denies were allowed. The review's yes, which takes out the `@owner` lines, could take
  the line below one out of the file. A purpose file whose path ends so was not shown, nor
  part of the approval. `--setup-remote` read the account's policy, keys file and allowlist
  the same way. Each such line now ends where it ends, whatever the bash. A file with such a
  line is read otherwise than before under those versions: look at it with `asb --check`.

- **An approval of a `.agent-sandbox` covers every file that a launch briefs a role from, and nothing
  else passes for the approved file (T104): run `install.sh` again to have it.** Five things were
  open, and are closed:
  - a file whose text was the very list that the approval's digest is made of was taken as
    approved, and the launch went on under the defaults. Who could write a project's
    `.agent-sandbox` could do so where the approval covered a purpose file;
  - a purpose file at its default place under an empty `file =`, and an addendum beside another
    role glob's purpose file, were not covered: a change to one was not noticed;
  - nor was any purpose file of a project whose own path has a `[`, `*` or `?` in it, or one that
    a `file =` line names with such a character, or by a `..` past a symbolic link;
  - a `[net:ROLE] mode = open` that another role's `mode` line followed had no note in the review,
    and neither had a channel written with a blank inside its name that takes another sandbox's
    instructions as yours;
  - a note or a path was printed with the bytes it has, so U+009B or U+202E in one could act on
    the terminal. What does not print, or shows as nothing, is now shown as `cat -v` shows it,
    wherever it stands, and in a locale that is not UTF-8 all that is not ASCII.

  A project that one of these touches is asked about once more; any other approval stands.
- **At your yes, asb starts no program that the project names (T104).** The offer to add
  `.agent-sandbox` to git's exclude file, and `asb --init`, ask git about the project, and git starts
  what the repository's own `.git/config`, which a sandbox may write, names as a monitor of its
  files, as a pager, or as the transport of an object it lacks. All three are off now. And the line is
  not added through a symbolic link that is put there while the question stands.

### Breaking

- **A role glob in `.agent-sandbox` with one of bash's extended patterns, `[deny:!(x)]` or
  `[allow:@(a|b)]`, refuses the file until it is rewritten with `*`, `?` and `[...]` (T95).**
- **A model's environment under agent-sandbox's conda root launches; each project's
  environments are its own.** Under `[conda] base = sandbox`, `asb --init MODEL --env
  NAME` made the environment at `~/.local/share/agent-sandbox/conda/envs/NAME` and wrote
  `[connect]` lines naming it, which every role refused: that directory is the sandbox's
  control plane, refused in every mode. Measured: the github model's every `gh-*` role
  (`{envpath}/ = copy-on-write`) and its gh-setup (`read-write`) could not launch, nor
  `--check` (`refusing '.../conda/envs/dev/' (... is inside the sandbox's own control
  plane ...), in every mode`); the roles model's setup role, the market model's roles
  and `--shared-env`'s copy-on-write lines hit the same rule. A role that only activated
  a built environment worked, so it went unseen. Now a name under the sandbox's conda
  root is this project's own, `<root>/envs/<project>-<hash>/NAME` (the project directory's
  name made safe and cut to 32 characters, a `-`, and the first 12 hex digits of the
  SHA-256 of its path: short, and distinct for paths that differ only in punctuation),
  for `--init --env NAME` (its prefix, `{envpath}`, made empty there), a
  `[conda] name = NAME` at launch, `--roles`' setup check and the Implementers' clones
  (`micromamba create --clone PATH`): two projects' `dev` are two environments. That
  directory and what is inside it -- any project's, never shallower -- is declarable;
  the root, its `envs/`, a project's directory there and everything else under
  `~/.local/share/agent-sandbox` stay refused, and a link out of an environment is
  judged by where it leads. `--shared-env` takes another project's environment there by
  its path; a bare name is refused, the layout said. The host's base is unchanged
  (`<base>/envs/NAME`, shared by name). An environment built at the old
  `<root>/envs/NAME` is not found. The roles model's Supervisor and Implementers
  update their environment by its prefix, with the conda command the briefing names:
  `conda env update -p PREFIX ...`, or `micromamba env update -y -p PREFIX ...` under
  agent-sandbox's own (the Supervisor's `-n NAME` named the root's shared `envs/NAME`,
  and there is no `conda` inside); `[permissions:supervisor]` names both. A conda
  prefix longer than 255 bytes is refused under either base, by `--init --env` (a name
  or a path, and an Implementer's clone) and by a launch's `[conda] name` or `prefix`:
  conda packages' binaries are relocated through a 255-byte placeholder, and micromamba
  2.9.0 installs past it silently, leaving binaries that crash.
  **Upgrade:** a project that ran `asb --init MODEL --env NAME` under the sandbox base
  keeps the old absolute path in its `.agent-sandbox` and stays refused -- its setup
  role cannot start a rebuild, and `--init` does not rewrite a prefix. Edit the file:
  every line naming the old path, `~/.local/share/agent-sandbox/conda/envs/NAME` (written
  absolute: the `prefix = ` lines and the `[connect]` lines), names the new path instead, which the refusal names
  (`... this project's NAME is now <root>/envs/<project>-<hash>/NAME`; `--check` shows
  it too), then approve the file again (`asb --trust`) and build the environment there
  (`asb --role setup claude`, or `gh-setup`). A hand-written `[conda] base = sandbox` with
  `name = NAME` that used a built `<root>/envs/NAME` now finds nothing there, and the
  launch says so: rebuild the environment at the new path, or move it there (a moved
  environment's scripts still name the old path, so a rebuild is the safer way).
- **bubblewrap 0.12.0 or newer is required.** A launch that would start a sandbox
  refuses on an older `bwrap`, or one whose `--version` names no version, naming the
  version found and the way to 0.12.0 (`./install.sh --rebuild-bwrap` on Ubuntu,
  `docs/troubleshooting.md` elsewhere). The refusal comes before the launch asks or
  changes anything: before the install offer, the role's store, stopping an idle keeper;
  `--login` before it installs or makes the account, `--serve` before it writes to the
  project, `--roles` before it opens the tmux session (when a listed role is not
  running). A join into a running role, `--check`, the engine's help and `--preset none`
  run no bwrap and are not refused. `install.sh` stops there too (exit 1) where it
  warned, before it writes anything, naming the route that applies; `--dry-run` reports
  it and goes on; `--rebuild-bwrap` is a run of its own and works from the old
  bubblewrap. Ubuntu 22.04, 24.04 and 26.04 ship less and need the rebuild. The engine
  no longer asks `bwrap --help` whether it can mount an overlay: `copy-on-write` falls
  back to `copy` only with `[overlay] mode = off` and on a single file.
- **`asb claude` runs asb's own install of Claude Code, never the `claude` on your
  PATH** (#6), under every preset, `native` and `none` included: a name -- the command,
  `--agent R=claude`, `[agent] command = claude` -- of a profile with an install recipe
  is the version `asb --install` made current. **Migration: run `asb --install claude`
  once**; until then a launch refuses with
  `claude is not installed for agent-sandbox: install it, asb --install claude`. A
  binary of your own still runs by its path, `asb --profile claude /path/to/claude`. The
  launch binds that version's directory alone, read-only (also under `native`, over its
  read-write `$HOME`), where it bound the binary's file. A profile without a recipe is
  looked up on PATH as before. `install.sh` reports such an agent as installed for asb
  or not, and no longer asks for it on PATH.
- **The default agent of a role verb with no command** (#6) is the only profile asb can
  run -- one with an install recipe, installed or not, or one whose command is on PATH
  -- or, with several, the one set with the new `asb --set-default-agent AGENT`
  (`~/.config/agent-sandbox/default-agent`; no AGENT prints it); with none set, the verb
  refuses, naming that line. `--check` with no command checks every such profile.
- **An account is logged in with `asb [--agent AGENT] --account NAME --login`** (#6,
  #355): `--login` is a verb, and `--agent` and `--account` are the launch flags, in
  their bare forms only (a login has no role: the `ROLE=` and glob forms are refused),
  with nothing else on the line and no command word. AGENT defaults to the default agent
  (above; several and none set: refused, naming `asb --set-default-agent AGENT` and
  `--agent AGENT`). NAME is required for now: a login to the base (no `--account`, or
  `--account -`) is refused while the base is the agent's own native directory
  (claude: `~/.claude`). Every message, `--list`/`--status` renewal and briefing line
  that names the command says this form.
- **The proxy serves sandbox sessions only**: every proxied launch carries a token, and
  a request without a live session's token gets `407` with a Basic challenge, where it
  got the global allowlist. A session's `[deny]` and `retrieve-only` hang on that token,
  and a client that did not send it -- git, until challenged -- or an agent that dropped
  it from the proxy URL escaped both. A host tool pointed at the proxy by hand is
  refused.
- **A gh login in `~/.claude/gh` is no longer visible to every project** (#88): it is
  blanked. gh is the `gh` channel, at `~/.config/gh` where `gh auth login` keeps it: the
  role's own (empty) under every preset but `native`, and `gh = read-only` in
  `[connect]` hands your login to a sandbox, live. `gh = read-only outside:PATH` gives
  another one.
- **The sandbox is invoked explicitly** (#151): `asb [OPTIONS] CMD [AGENT OPTIONS]`,
  with `agent-sandbox` the canonical name. Nothing shadows `claude` any more: `claude`
  is Claude Code itself, unsandboxed, everywhere. Engine options come before the
  command.
- **Memory is the role's own under `inherit`** (#196). A sandboxed session no longer
  writes your native `~/.claude/projects/<slug>/memory/`, and starts with none of it;
  `memory = copy-on-write` (read yours live) or `seed-only` (carry it over once) under
  `[connect]` brings it in. Other projects' state is out of view under every preset but
  `native`. The global `memory_default` is gone: `[share-memory] all` says the same per
  project, and is reviewed.
- **`[forward]` is `[env]`** (#177): `NAME` forwards, `NAME = VALUE` sets (a profile's
  only), `-NAME` refuses.
- **`[ro]`, `[rw]`, `AGENT_SANDBOX_RO` and `AGENT_SANDBOX_RW` are gone** (#161): a path
  is declared under `[connect]`, `./data = read-only`, with every mode a channel has.
- **`--engine-version` is `--version`** before the command (#159); after it, `--version`
  is the agent's. **`--quiet` is gone**: quiet is the default, `--verbose` shows the
  routine status lines (#162).
- **The host-side subcommands are gone** (#178), and so is the 0.3 config-copy migration
  (#179, #167).
- **The claude profile is a directory**, `profiles/claude/`, with `profile.sh` and its
  dot-file `agent-sandbox` (#181); `profiles/claude.allowlist` is the dot-file's
  `[allow]`, opened per launch.
- **A config or history view that cannot be made refuses the launch** (#207), rather
  than seeding the whole native file.
- **No empty `~/.claude.json` is created** (#204): Claude Code calls a 0-byte one
  corrupted.
- **`asb --roles ROLE... [OPTIONS]` takes no command** (#355): each pane runs
  `asb --role ROLE` with the line's options and resolves its role's agent from
  `.agent-sandbox` (`[agent:<glob>]`, then `[agent]` command), so its record says where
  it was named. `--agent` on the line names agents for the round: a pane gets
  `--agent AGENT` only when the line named its role's (`--agent b=codex` reaches b's
  pane alone, a bare `--agent X` every pane), and a role or glob matching none of the
  listed roles is refused. Every role's agent is resolved before tmux is called; a role
  with none, or with an agent not installed, is refused by name and nothing opens. A
  word among the roles that names a profile, a command or agent arguments after the
  options, and `--profile` are refused. The reset watcher types each role's own fresh
  start, its agent's profile's `[agent] clear`; a role whose profile has none is not
  watched, and `--roles` names it. Its log is
  `~/.local/state/agent-sandbox/.roles-resets/<slug>.log`. `asb --init roles` writes
  `[agent] command = claude`, and the Supervisor prints `asb --role NAME --resume` and
  `asb --roles NAME ... --resume`. A project an earlier `--init` wrote adds the section
  once: `asb --apply '[agent]' 'command = claude'`; the no-agent refusals say it, and
  `asb --init roles` run again names it with that line. `--init` on an existing file now
  reports any common (unsuffixed) section line it lacks the same way, still without
  writing it. A missing agent binary is named as `--agent ROLE=/path/to/W` or
  `[agent:ROLE] command = /path/to/W` when the agent was resolved, not `--profile`.
  `--setup-remote` is refused with `--roles`.

### Added

- **`asb --trust --yes` approves a `.agent-sandbox` without asking (T104):** the review is shown, and
  its question about the file, to approve it or to forget one that is gone, is answered yes. Nothing
  else is: a symbolic link that waits is named and stays unapproved, git's exclude file is left as it
  is, and what cannot be approved is refused as ever. A launch with no terminal names it where a new
  file waits for your approval.
- **`asb --apply --yes '[SECTION]' LINE...` approves the lines that it adds without asking (T115),** and nothing else: the review is shown, and its question answered yes where the file and its
  purpose files are what you approved with these lines added, or these lines are all there is. Where anything else waits it says so and asks, and without a terminal it approves nothing and ends with 1.
  `--yes` and `--all` stand before the section, on either side of `--apply`.
- **Claude Code 2.1.358 is in the claude profile's versions table: tested live, not the
  pin (T91).** `asb --install claude@2.1.358` installs it without calling it untested,
  and a launch says `agent: claude, running 2.1.358, pinned 2.1.321`, with no `(untested
  with asb)`. `asb --install claude` still installs the pin, 2.1.321.
- **Every session under the claude profile is told how to write an `rm` that Claude
  Code's removal check can read (T74).** Claude Code stops an `rm` whose target it
  cannot know before the command runs, and waits for a person to approve it; a role with
  no one at its terminal waits in vain. Each session and each subagent now starts with this text: "**Writing
  `rm` so Claude Code's removal check can read it.** The check must know each target
  before the command runs, so it stops an `rm` whose target needs something run first to
  be known (a `$(…)`, backticks, or a function's output), and that command then waits for
  a person to approve it. So compute such a path in a call of its own first, and give
  `rm` the result as a literal path." It is the profile's data
  (`profiles/claude/rm-hint.md`), given by a `SessionStart` hook of its own after the
  engine's briefing -- so it arrives whole however long the briefing is -- and by a
  `SubagentStart` one. Every role of every project, the default one included, gets it at
  its next launch.

- **The briefing says how to get a purpose file changed (T71).** A role with a purpose
  file is told, under "If you need something that is blocked", that it and its addenda
  have no `asb --apply`: write the proposed text, or a diff, to a file it can write,
  and ask the user to apply it on the host, approve it with `asb --trust` and restart
  each role whose purpose changed. A session without one gets the section as before.

- **A section's directives, and `@owner` (T69).** A line `@owner = MODEL` in any section
  of `.agent-sandbox` speaks about its section and is none of its items: no host, path,
  variable or key. It names the model whose `--init` wrote the section (T68's writer
  emits it), for the review: a launch reads nothing from it, and approving the file
  removes it from the file, in place, every other byte kept (the review says so before it
  asks; a no leaves it). Until now such a line was an item of its section: a launch failed
  on it in `[share-memory]` and `[connect]`, and `[claude]` handed the profile a key
  `@owner`. A line is a directive by its name alone; any other line starting with `@` is
  read as before (`[connect] @data/ = read-only`, a path relative to the project), and an
  entry named exactly `owner` is written another way (`./@owner/`). `--apply` refuses to
  add `@owner`. docs/config.md, "The file".

- **The readable-engine program's tools and document (#504, Stage 0):**
  `docs/engine-refactor.md`, the map `scripts/engine-modules.tsv`,
  `scripts/engine-size.py`, `scripts/launch-probe.sh`, the coverage gate
  `scripts/func-coverage.py`, `tests/pins.tsv` and `tests/mechanism-pins.tsv`.

- **The tests wait for events, and a stress check runs them under load (#502).** A test
  that waited a fixed time for an event failed when the event came late, under kcov or
  on a loaded host (#421, #449, #470, and `serve.bats`' reset-marker test in #501's
  coverage job). A quiet period before a negative check passed falsely the same way.
  - `tests/helpers/common.bash` has `wait_until`, which polls a condition against a
    deadline by the clock, and `quiet_for`, `within` and `scaled`.
    `AGENT_SANDBOX_TEST_WAIT_FACTOR` scales their times. Only the harness sets it:
    `scripts/coverage.sh` sets 5, and `scripts/stress.sh slow` sets 10.
  - `scripts/stress.sh crowded|slow` runs the suites K times under load and names every
    test that failed, with its runs:
    - `crowded`: many tests at once beside busy processes, at factor 1;
    - `slow`: the engine under kcov, CPUs pinned, at factor 10.
  - On main before this change, crowded mode failed every run: 15 and 32 failures in
    two runs on the test account, 27 of them the launch helpers' count deadlines
    running out. The tree before #449's fix failed its test in 13 of 20 slow runs.
  - CI runs both modes nightly (`.github/workflows/stress.yml`, informational).
    CONTRIBUTING.md has the rule.
  - `scripts/check.sh` refuses a fixed wait in `tests/` (`scripts/lint-waits.sh`): a
    `sleep` with a number, or a count-poll loop, unless its line says why
    (`# wait-ok: REASON`).

- **The keeper's log says what its supervisor decided (#502).** `<sandbox>/keeper.log`
  has one line per decision, each with what ended its last wait (`woken by USR1`, `its
  5 s turn ran out`, `its grace ran out`), never one per turn:
  - `agent-sandbox: keeper: 1 joined: staying (woken by USR1)`;
  - `agent-sandbox: keeper: idle: ending in 2 s unless something joins (...)`;
  - `agent-sandbox: keeper: a join came during the grace: staying (...)`;
  - `agent-sandbox: keeper: nothing joined: held by a daemon (...)`, once per hold;
  - `agent-sandbox: keeper: ending: nothing joined (...)`, or `ending: --shutdown`,
    `ending: nothing joined, and it was told to stop`, `ending: the sandbox ended from
    inside`.

  A user learns why a keeper stayed or went, and the tests wait for these lines
  instead of for a time.

- **A signal held while a sandbox starts is said on the terminal (#502).** A Ctrl-C (or
  a TERM or HUP) during a keeper's start is acted on once the start is done, up to its
  15 s, and until now nothing showed it had come. The launch now says each one as it
  comes: `agent-sandbox: SIGINT received while the sandbox starts; it is acted on once
  the start is done` (SIGTERM, SIGHUP for those).

- **A role's first launch no longer stops at Claude Code's workspace-trust prompt (#448).**
  Each role keeps its own config file, so the prompt ("Is this a project you created or
  one you trust?") came once per role and per project, asking for a consent already
  given: the user wrote or approved the project's `.agent-sandbox` and launched the role
  in that folder. Now a session of a role (not `default`, not a management verb) in a
  project whose `.agent-sandbox` is approved as it is records the trust in the role's
  own config file (`own`, `seed-only`, `copy` or `copy-on-write`) when it is not there,
  at a cold start or a join, and says it once: `recorded workspace trust for PROJECT in
  role 'R' (its .agent-sandbox is approved)`. The project's own `.claude/settings.json`
  hooks, the `.mcp.json` servers that file enables, and plugins then load without Claude
  Code's prompt, inside the sandbox. A `--bg` keeps its own rule, in any role (`(a --bg
  cannot ask)`); both at once say the approval. Under `config = copy-on-write`, where
  the store is the role's own copy, a `--bg` now records the trust too: it was left out
  before. A plain `asb claude` keeps the prompt, as do a project with no approved file
  and a launch inside a sandbox. No key turns it off: under `config = read-write` or
  `--preset native` nothing is written, and the prompt stays Claude Code's.
- **The Supervisor tells you when a role has asked you something in its pane (#485).** A
  role at a terminal stopped at a permission dialog, a question dialog or a turn that
  ends on a question, and nothing outside its pane said so: the Supervisor's stream saw
  no change, and the work stalled until someone looked. Now `[briefing] asking = PATH`
  (`{role}` its name; in the project, where the role writes) names an `asking` file,
  written when a role asks the user something in its pane (a dialog, an input request,
  a reply ending on a question) and removed at its next hook event after the answer:
  one line, `since=` the wait's start in UTC, written by the claude profile's state
  hooks when the state becomes `needs you` or `asks you` (a second one keeps it, a Stop
  the hook refuses is none), removed at any other state and at `SessionEnd`; at a
  terminal only, never in a print run. Claude Code runs no hook at the answer itself
  (2.1.321, measured: a dialog approved at :08, the next event at :33, a 25 s command's
  end), so after an approval the file stays until the approved command ends. The
  question dialog (AskUserQuestion) is a `PermissionRequest` in every permission mode;
  a dialog declined with Escape runs no hook, so the file stays until the next turn,
  the role at its prompt. `asb --init roles` writes the line for every role but the
  Supervisor, whose stream watches the files and says, once per `since`, "<role> asked
  you something in its pane at <time>; go there if you have not answered it.", in local
  time; a stale `alive` with the file there gets that line, not "busy in a turn". The
  review and `--check` name it. A role gets the file at its relaunch under the new
  model, the Supervisor the rules at its own.
- **The Supervisor moves a role of `asb --roles` to another account, on your word
  (#482).** Usage limits are per account, and a role could only be moved by ending the
  whole session and opening it again with `--account`. Now a restart marker holding
  `account=NAME` (`-`, the base) relaunches that one role, resumed, on NAME, through the
  same `ready` handshake; a later restart keeps it there until the next `asb --roles`.
  The host takes NAME only when it is the role's launch account or one the approved
  file lists for it, in a new key, `[agent] accounts = NAME...` (per role with
  `[agent:<glob>]`; none: no move), and only when the account can run it (its
  directory, its login file, a login not expired); otherwise it writes why into the
  marker and ends nothing. Every role that runs a watcher writes
  `launched on the account 'NAME'` (or `on the user's own login`) in its messages at
  each launch, so the Supervisor sees where it runs.

- **The Supervisor acts on the roles' context levels, and a role saves its working
  state at the rescue level (#456).** The context file and its `.level` (below) were
  written, but nobody acted on them. Now:
  - **The Supervisor's watcher** takes every role's `.asb/coord/<role>/context.level`,
    its own included, beside the messages. At `plan`, before the role's next Task, it
    brings the user the choice: keep the context, save then clear, or clear. At
    `rescue`, the role's line after its save wakes it: it reports the save in one line,
    notes the figures for a later retune (the `left` before and after, and the turn's
    growth), and lets the role go on, asks the Planner to split, or proposes a clear
    that restarts the Task from the saved state. At `stopped`, it proposes that reset,
    or `--summarize` as the last resort when nothing was saved. A clear always needs
    the user's word, and `/compact` is never the remedy. For its own context, it
    brings `.asb/scratch/reminders.md` up to date and suggests a `/clear`, and reads
    that file first at a fresh start.
  - **Every role saves** to `.asb/coord/<role>/state.md` when asked: the Task (its
    inbox N) and its base, the step, what is done and where, what is pending, the next
    action, and the decisions not yet in any artefact. An Implementer commits its work
    in progress first. Then one line in its messages, `state.md saved at rescue, N
    tokens left`, tells the Supervisor the save is done. A role starting fresh reads it
    first when it names the Task.
  - **The claude profile's `Stop` hook asks for the save,** once, at the turn that
    crosses into `rescue`: "your context is at its rescue level (N tokens left before
    the stop): save your working state as your purpose file says, then end your turn".
    The role saves in that same turn, at a terminal or served. A drop below `rescue`
    or a new session rearms it; `stopped` never prompts. The hook keeps its own record
    of the crossing, since the status line and the `--serve` loop rewrite the file
    between turns.
  - **The Implementer checks the branch under review out in its clone,** the tree the
    Reviewer reads, and the Handoff carries the commit message verbatim, since the
    Reviewer sees no history. The Reviewer stops when the clone's tree is not `main`
    plus the Handoff's diff, instead of reviewing `main` plus a diff.
  - **The roles model's `auto-compact = off` comment** says "/clear, from saved state"
    at the context limit, no longer "/compact or /clear". An existing line is kept.

- **The claude profile turns `/auto-mode-setup` off for a role.** After a `/clear`,
  Claude Code's dialog "Teach auto mode about your environment?" held a role until the
  user answered: a served or unwatched role would stall on it, inside the sandbox its
  draft is built from partial material, and its result goes to the account's shared
  `~/.claude/settings.json`, past the reviewed `.agent-sandbox`. Now the briefing's
  `--settings` of every role but `default` carries `"skillOverrides":
  {"auto-mode-setup": "off"}`, which turns off the command and the offer; a plain
  session gets nothing. With your own `--settings`, ours goes into your
  `skillOverrides` object, your other overrides kept; an entry of yours for
  `auto-mode-setup` decides it, and a `skillOverrides` that is not an object is left as
  it is, with nothing added; the launch says either. Measured on Claude Code 2.1.311:
  with the key `/auto-mode-setup` is out of the command list and answers "Skill
  "auto-mode-setup" is disabled via skillOverrides", and a `--settings`
  `skillOverrides` merges with your `settings.json` one per key, so a skill you turned
  off there stays off in a role. A role gets it at its next launch.

- **A role's context size, where the Supervisor reads it (#456).** S handed a role Task
  after Task with nothing telling it how full the role's context was, and with
  `auto-compact = off` the first sign was a stopped role. Now `[briefing] context = PATH`
  (`{role}` its name) names a file the role's agent's profile keeps current, one line:
  `level=plan tokens=612000 window=1000000 stop=977000 left=365000 used=62% turn=+18000
  maxturn=41000 session=ID at=...`, rewritten only when a value changes, and `PATH.level`
  beside it, the level alone, for a watcher. `used` is a percent of the stop, where the
  agent refuses a request (claude: the window less min(max output, 20000) less 3000;
  88.5 % of a 200K window), not of the window. The levels are per role:
  `[agent] context-plan = 60%` and `context-rescue = 25000` (tokens left), the
  defaults; a served role's rescue level is at least twice its largest turn. The claude
  profile writes the file from its status line and its `Stop` hook (which waits for the
  turn's own record: Claude Code writes it to the transcript after the hook starts),
  and the `--serve` loop, through a new optional profile hook `profile_serve_result`,
  adds the window from the turn's JSON result, and writes "turn stopped at the context
  limit (blocking_limit)" to the role's messages instead of `turn failed (exit 1)`. A
  file the role cannot write through to the project is said at launch, and not named.
  `asb --init roles` writes `context = .asb/coord/{role}/context` and the two levels for
  each role but setup; a file from before gets them as `--apply` lines. In a glob
  section `--init` now leaves the `context` line's `{role}` for the launch
  ([config.md](docs/config.md#the-context-levels), [roles.md](docs/roles.md#the-context-file)).

- **The host restarts a role in an `asb --roles` pane after a policy change you
  approved, once the role says it is ready (#416).** A role's policy and purpose file
  are fixed when its keeper starts: after an `asb --apply` (or a hand edit and
  `asb --trust`) you exited the role and resumed it by hand, and `tmux respawn-pane`
  alone only joined the role's running keeper, under the old policy. Now the Supervisor
  asks each affected role to finish its step, record what is in flight and answer
  `ready` or `wait: ...`; on `ready` it writes an empty `.asb/coord/to/ROLE.restart`.
  The host process `--roles` starts beside its session -- now for every role, served
  ones too, while resets stay with the roles they covered -- checks that
  `.agent-sandbox` is approved as it is and that the role can resume, ends it
  (`asb --profile PROFILE --role ROLE --shutdown`), saves the pane's last screen in its
  log, respawns the pane with its own line, `--resume` added, and removes the marker
  once the role's keeper is live (within 30 s). A failure leaves its reason in the
  marker, one line, which the Supervisor brings to you; a marker nobody takes within
  its 60 s wait gets you the relaunch line, as before. Measured with stub sandboxes:
  1-2 s from marker to gone. A `/clear` does not hand a running role a changed purpose
  file (its session-start text is written at launch), so a restart applies that too.
  The Supervisor never restarts itself: after an `--init` that changes its own file you
  relaunch it, as before. The Planner's, Implementers', Reviewers' and Gate's purpose
  files say how to answer; `asb --init roles` run again takes them where you have not
  changed them, and a `--roles` session opened before this takes no restarts until it
  is opened again.
- **Whether a role's agent compacts on its own: `[agent] auto-compact = on | off |
  idle-off`, off by default for roles (#438).** Claude Code compacts a conversation by
  itself at its context limit and, on accounts its server enables it for, after about
  54 minutes idle at 200K tokens or more; a role spends most of its life idle on its
  inbox, so it compacted while it waited, sometimes mid-Task, and nothing could turn
  that off: the launch's `--settings` file outranks your `settings.json`. Now every role
  but `default` gets `off` with no line (named by `--role`, `AGENT_SANDBOX_ROLE` or
  `[sandbox] role`, its `--serve` and `--summarize` turns included); a plain session
  gets nothing, as before. Per role with `[agent:<glob>]`, which beats `[agent]`, as for
  `effort`; `-` is none, the agent's own default. The value is the engine's word,
  handed once per launch to a new optional profile hook, `profile_auto_compact_args
  VALUE`, after it is validated; it travels with the briefing. claude: `off` writes
  `"autoCompactEnabled": false` into the briefing's `--settings` file (all automatic
  compaction: at the threshold, the reactive one, idle), `idle-off`
  `"idleCompaction": false` (only idle), `on` neither; the merge adds it only when your
  own `--settings` sets neither key. A join writes it into its own file too. With no
  briefing (`[briefing] mode = off`, `--preset none`, a join of a role with none, an
  `asb` inside a sandbox), or a profile without the hook, the launch says, once, that it
  is not applied. A launch says the value and where it came from; the review says each
  line and refuses a value that is not one of the three, as `--check` and a launch do;
  `--check` shows the value, "the default for a role" included. The roles model writes
  `auto-compact = off` in each role's `[agent:...]` section, beside `effort`. With it
  off, a full context ends the turn ("Context limit reached · /compact or /clear to
  continue"; a served turn: "Prompt is too long", exit 1, a `turn failed` line in the
  role's messages). Measured on Claude Code 2.1.311 against a local stub API: with the
  profile's file, 0 `compacting` events where 2 without the key, the same with
  `"autoCompactEnabled": true` in the user's own `settings.json`.

- **`docs/developing.md`, agent-sandbox's own repository under the roles model**
  (#425): the development environment (`asb --init roles --env agent-sandbox-dev`, the
  conda base on a first run, `micromamba create -p PREFIX -f environment.yml` as CI),
  and a test account where the suites that need real bwrap run, over ssh, since inside
  a role they skip and report success: the account, its forced command, the key and the
  alias, a port on `127.0.0.1` forwarded to sshd by two systemd user units, with no
  sudo, and the `[127.0.0.1]:PORT` host key when the account is on the same machine, the
  project's `.asb/host-tests.sh` and `.asb/iterate.sh` in full, the `[ssh:...]` and
  `host-port` grants for the Implementers, Reviewers and Planners, and the checks. Also
  the Gate's grants for landing a pull request (SSH to GitHub, the `gh pr merge` verbs,
  the fetch after a merge) and the way a change lands: a pull request, a squash merge, a
  fetch, and the Supervisor's fast-forward, tree check and build. README and
  CONTRIBUTING link it.
- **A role's effort level: `[agent] effort = LEVEL`.** One of `low medium high xhigh max`
  (Claude Code's `--effort` levels, from its `--help` on 2.1.311), or `-` for none (the
  agent's own), per role with `[agent:<glob>]`, which beats `[agent]`. The level is the
  engine's word: the agent's profile gives it to its agent through a new optional hook,
  `profile_effort_args LEVEL`, which fills `profile_effort_argv` (claude: `--effort
  LEVEL`), so a role keeps its level when its agent changes. A launch of the role, a
  typed command's and a join's too, under every preset, puts those words before the
  agent's own arguments, after the briefing's: a subcommand takes them there
  (`claude --effort high mcp list`), what follows a typed `--` is left as it was, and an
  `--effort` typed on the line comes later and wins (Claude Code takes the last,
  measured on 2.1.311). The role's level wins over an `effortLevel` in a settings file;
  `effort = -` keeps that. An agent whose profile has no hook runs without it, and the
  launch says so. `--roles` panes carry nothing: each resolves its own role's level;
  `--serve` and `--summarize` take it in their turns, not their own invocation. Another
  value is refused at the review, by `--check` and at a launch; the review and
  `--check` show the level and where it came from. The shipped
  models set one per role: the roles model's planners, implementers, reviewers and setup
  `high`, the Supervisor `medium`, the Gate `low`; the github model's every role `high`;
  the market model's `high`. `--init` on a file from before adds the sections it lacks.
- **`asb --roles` with no role named opens the project's roles.** The approved
  `.agent-sandbox`'s supervisor, planner-N, implementer-N, reviewer-N and gate roles, in
  that order and by number, and no other role; `asb --roles --resume` is the one line
  that opens a round. A project that needs its setup -- a setup role whose
  `[conda:setup]` names an environment -- and has not had it, the environment having no
  `conda-meta` yet (conda makes it when it creates the environment), runs
  `asb --role setup` with the line's words in this terminal instead. With none of those
  roles in the file it is refused, naming `asb --roles ROLE...`. tmux is now looked for
  after the dot-file review and the role list, so a setup launch needs none.
- **The `github` model grants each role the commands it publishes with** (#391), so
  Claude Code's auto-mode classifier no longer blocks a post the user asked for (a
  gh-review role's `gh pr review` was): `[permissions:gh-review-*]` `gh pr review`, `gh
  pr comment` and `gh issue create`; `[permissions:gh-triage-*]` `gh issue comment`, `gh
  issue edit` and `gh issue create`; `[permissions:gh-fix-*]` `ghstack submit`, `gh pr
  create`, `gh pr comment`, `gh issue comment` and `gh issue create` (the purpose files
  now run the apply and the rebuild as two commands, never chained: the classifier
  refused the chain). gh-fix.md gains the reviewer's and triager's clause: a finding
  beyond N becomes an issue, drafted, shown, and filed only when the user says so. There
  is no push rule: Claude Code's auto mode judges each `git push` (by default it blocks
  a force push and a push to a third party's repository), and a push it refuses goes to
  the user. The purpose files name each comment's form (`gh pr comment N`, `gh pr review
  N --comment`, `gh issue comment N`), still post only on the user's word, and the
  sandbox's policy is unchanged. `gh api` gets no rule: a rule for it would cover every
  API call. An existing project gets the sections from `asb --init github` run again
  (appended, then `--trust`); a section it already has reports the lines it lacks as
  `--apply` lines.
- **install.sh reports agents and asks for the default agent** (#6): its Agents section
  says, for an agent asb installs, the installed version against the profile's pin
  (`claude 2.1.321, the pin`;
  `claude 2.1.300, pinned 2.1.321: asb --install claude moves to the pin`;
  `claude: not installed; asb --install claude, or it is offered at the first launch`),
  and for any other the command on PATH, as before. An install or a re-run never
  installs, updates or removes an agent, and downloads none (`--uninstall` removes asb's
  installs, below). At a terminal, with several agents asb can run and no default set,
  it asks once which is the default (a number or a name; empty: none) and sets it
  through the installed engine, `asb --set-default-agent`; without a terminal, with
  `--yes` or with one set, it asks nothing and says how to set or change it.
  `--uninstall` removes the agents asb installed
  (`~/.local/state/agent-sandbox/<agent>/install/`) and keeps the rest of that directory
  -- role stores, transcripts and the accounts' logins, now named in its plan (they were
  kept before too, unsaid).
- **The setup roles stop and ask when no environment is declared**: `gh-setup` and the
  roles model's `setup`, launched on a file `--init` wrote without `--env` -- their
  prefix reads `ENVPATH`, or is not there -- ask for `asb --init MODEL --env NAME`, then
  `--trust` and their relaunch, instead of improvising `--apply` lines. Where the file
  activates a shared environment (`--shared-env`) for the other roles, they say there is
  nothing to build, that they are left over from the no-env `--init`, and how to remove
  them, and stop.
- **Agents asb installs are installed when first needed** (#6):
  `asb --agent AGENT --account NAME --login` installs the profile's pin first, unasked,
  before the account's directory is made (a failed download leaves nothing); a launch at
  a terminal with nothing installed asks once,
  `install claude 2.1.321 (342 MB from downloads.claude.ai)? [y/N]`, and installs and
  launches on `y`, once the launch's own checks have passed. Without a terminal, and for
  `--exec`, the verbs, `--status`, `--shutdown`, `--serve`, `--summarize` and `--roles`,
  it refuses with the line that installs it, never asking (`--check` never looks the
  agent up). A broken `install/current` is refused, never mended, by `--login` too,
  before anything is made.
- **The agent's version on the launch line** (#6): `agent: claude 2.1.321` with
  `--verbose`; always `agent: claude, running V, pinned W` when it is not the pin (and
  `(untested with asb)` for one the table does not list). Recorded per launch in the
  role's store (`<store>/version`) and its keeper's policy: `--status` says it, `--list`
  shows it (`claude 2.1.321, base`), a join says the running role's, and a busy role's
  refusal after `asb --install` moved `current` names both versions.
- **`asb --install AGENT[@VERSION] [--from FILE [--sha256 SUM]]`** (#6), the host-side
  installer of the install recipe: VERSION (default the pin; an exact version not in the
  profile's table installs too, said to be untested with asb) is named by the profile's
  resolver, downloaded with curl (or taken from FILE; with `--sha256 SUM` the resolver
  is not run and FILE is checked against SUM, offline), refused unless its size and
  SHA-256 are the ones stated, a tarball's members checked (no absolute or `..` member,
  no symlink out of the tree, nothing but files, directories and symlinks, the binary at
  its PATH), and renamed into
  `~/.local/state/agent-sandbox/<profile>/install/<VERSION>/`; a failure leaves nothing.
  `install/current`, a symlink, names the version launches will run, and every
  `--install` moves it; a version already there is not downloaded again. Refused inside
  a sandbox. The versions table's problems are said here. `install.sh` adds
  conda-forge's `gnupg` to the tools env for the resolvers, its `gpg` linked in the
  slot's new `engine-bin/`, which no sandbox has on its PATH; so a `tools.txt` listing
  nothing now leaves an env with none of your tools instead of removing it. A launch
  runs what it installed (above, under Breaking). `AGENT_SANDBOX_INSTALL_BASE` (tests)
  is the resolver's source.
- **The install recipe, as profile data** (#6), the first step to agents asb installs
  itself: `[agent] install = file | tar PATH` in a profile's dot-file, a `versions`
  table of the live-tested versions with one `pinned` (exact versions, no checksums),
  and a resolver, `resolve.sh VERSION PLATFORM [BASE]`, that prints the binary's URL and
  SHA-256 from the vendor's own metadata. claude's checks the release manifest's GPG
  signature against Anthropic's key, pinned as `profiles/claude/release-key.asc`, and
  pins 2.1.321. `_as_profile_facts` emits `install`, `version` and `pin` lines, reading
  the table silently: its problems are said by the installer that comes next, and a bad
  table never breaks a launch or `--check`. Nothing installs or launches differently
  yet.
- **`profile_session_args`, a profile hook whose arguments every session carries** (#6),
  the briefing on or off, first on the line, with the sandbox's preset in scope; never
  for `--exec` or a verb.
- **`[agent]` and `[agent:<glob>]` in a project's `.agent-sandbox`** (#355, the first of
  its launch-side steps): `command = AGENT [ARGS]`, a role's agent and the native
  arguments always passed to it, per role with the suffix, which defines a role as the
  other suffixed sections do. The review says each line, for which roles, whether AGENT
  names an installed profile (a note, not a refusal), the fixed arguments as written,
  and what `--permission-mode bypassPermissions` or `--dangerously-skip-permissions`
  there means; `--check` lists the role's lines and a key set twice in one section;
  `asb --apply '[agent:ROLE]' 'command = AGENT'` writes it. A launch with no command
  runs it (below). The profile name `agent` is reserved, since a profile of that name
  would take the section as its own.
- **`--agent`, and a launch with no command runs the role's agent** (#355):
  `asb --role R` runs what `--agent` on the line, else `[agent:<glob>] command`, else
  `[agent] command` names for R, its fixed arguments first, as if typed:
  `[agent:r] command = claude --model x` makes `asb --role r --resume` run
  `claude --model x --continue`. `--agent AGENT` is every role's, `--agent ROLE=AGENT`
  and `--agent 'GLOB=AGENT'` one role's; an exact name beats a glob, which beats a bare
  one; two that disagree, a role or glob that matches no launched role, and `--agent`
  with a command are refused, and so is a launch with no agent anywhere, naming both
  places. A line `--agent` replaces the dot-file's whole command. A role verb or
  `--check` with no command acts on the role's agent's profile; `--check` shows the
  agent that wins, and the review says when a later `[agent:<glob>]` line takes a role
  an earlier section names exactly. The user's launch records the agent and where it was
  named in the role's store (`agent`; not `--summarize`'s turn, `--exec` or `--profile`
  alone); `--status` prints it, and `--list` ends with `asb --role ROLE --resume`,
  adding `--agent WORD` only where the line gave the agent, or the profile for a store
  from before the record.
- **Accounts: `[agent] account`, `[agent:<glob>] account` and `--account`** (#355): an
  account is a directory per agent and name,
  `~/.local/state/agent-sandbox/<agent>/accounts/NAME/`, bound where the agent's base is
  (claude: `~/.claude`) in place of the base, so the role runs on that account's login,
  refreshed in its one home, while `{base}`, `CLAUDE_CONFIG_DIR` and every channel's
  store stay what they are (memory and transcripts carry across a switch). `--account`
  takes `--agent`'s forms, precedence and refusals and beats the file; `-` names the
  base anywhere. Refused when the directory is missing (naming
  `asb --agent AGENT --account NAME --login`), a symlink or not a directory, for a
  profile with no `[agent] account-paths`, and under `--preset native` or `none`;
  `--exec` counts; `--roles` checks every role's up front and gives a pane
  `--account NAME` only for its own role; a join asking for another account is refused.
  The launch records `PROFILE<TAB>NAME` in the role's store (`account`); the review says
  each line and `--check` shows the account and its directory. The claude profile's new
  `[agent] account-paths` is
  `.credentials.json .oauth_refresh.lock .oauth_refresh.lock.owner` (`.credentials.json`
  leaves `visible`). An account role sees every other top-level entry of the base (hook
  scripts, `ide/`, `cache/`, ...), bound one by one, read-write at its path, before the
  channels, as it is at launch: not the channels' own paths, the `hide` list (blanked)
  or the `account-paths`, so never the base's login; a symlink entry is made again with
  its target as written, never followed (any symlink in the account's directory under a
  name the base has is taken as one an earlier launch made, and replaced when stale; any
  other same-name entry of another kind there refuses the launch, naming both paths). A
  `read-write` file channel missing in the base is created there under an account, as a
  directory channel's is (`{}` for a `.json` path, empty otherwise), unless the profile
  gives it a `start:` file. A base that resolves to a protected path is refused under an
  account too, as it is without one. A `[connect]` key or `outside:` source that is the
  base, a parent of it, or one of the profile's `account-paths` is refused, account or
  not. A join takes the running role's account; `--check` reports an unusable account
  directory with the plan and exits 1. A cold start on another account than the role's
  stores last ran on (the record; none is the base), `--exec` included, calls the new
  profile hook `profile_account_switched` once the stores are ready: the claude profile
  sets `oauthAccount.profileFetchedAt` to 0 in the role's `.claude.json` store (never
  the native file under `config = read-write`), so `/status` names the account in force
  from the first turn, not the last one's organisation for up to a day
  (`profile.py forget-profile`). `asb [--agent AGENT] --account NAME --login`, alone on
  the line and host only, makes the account's directory (mode 700; an existing one is a
  re-login; a symlink or a non-directory at any level is refused) and runs the agent's
  own login in it in the foreground: the new profile key `[agent] login` (claude:
  `login = auth login`), sandboxed as the role `account-login` of the scratch project
  `~/.cache/agent-sandbox/account-login/` (no dot-file, so no project's policy applies)
  under `--preset isolated` and the default network mode; the shell's
  `AGENT_SANDBOX_NET` and `AGENT_SANDBOX_CONNECT` are unset for it. That role's stores
  are removed afterwards, after a failed or interrupted login too (a killed run's by the
  next run), and the scratch project is left out of `--list` and `--list-all`. It ends
  by saying whether the account has its login file (the profile's first `account-paths`
  entry), by path; the exit status is the login's when it failed, 1 with no login file,
  else 0. A profile without `login`, or without `account-paths`, refuses it.
  `asb --list` and `--list-all` end each role's line with its agent and account
  (`claude, account work`, `claude, base`), plus `, login due in N days` within 7 days
  of the login's expiry and `, login expired: asb --agent AGENT --account NAME --login`
  past it (for the base, the profile's `login-renew`: claude's `run /login`); `--status`
  prints the account, its directory and the expiry date always; the briefing says which
  agent and account the session runs as, and when the login is due within the window, by
  names only. The new profile key `[agent] account-expiry` (claude:
  `.credentials.json claudeAiOauth.refreshTokenExpiresAt`, epoch milliseconds) says
  where the expiry is written; the engine reads that one number and nothing else of the
  file, and says nothing when it is unknown. What renews the base's login is the
  profile's, `[agent] login-renew` (claude: `login-renew = /login`); a profile without
  it gets no renewal named for its base.
- **`[remote:<alias>]` in a project's `.agent-sandbox`** (#344, step 1 of its plan): a
  sandboxed login on another host, described where the rest of the policy is. `host`
  (an ssh destination, required), `account` (a name as `adduser` takes it; absent, the
  ssh user), `port` (an `--agent-port` token, required), `scratch` (absolute or under
  `~`), `gpu` (as `[gpu] devices`), `allow` and `env` (`NAME=VALUE`; lines add up). The
  review says each line and what it means, an `[ssh]` line naming the alias, a remote no
  `[ssh]` line reaches, and one line for the whole; a bad value or a missing `host` or
  `port` makes the section unusable, an unknown key is ignored, a name written twice
  makes the file unusable (`--trust` does not ask, `--check` exits 1). `--check` lists
  each remote after the role's plan. `asb --setup-remote <alias>` acts on it (below).
- **`asb --setup-remote <alias>`, its first phase: the preflight and the admin's
  script** (#344, step 2 of its plan). One read-only ssh session to the section's host,
  a probe on stdin, a report line per item: packages (bubblewrap and apt's candidate,
  passt, nftables, sshd), user namespaces as measured for an unconfined binary, bwrap
  and pasta, AppArmor's restriction and profiles, sudo (reported, never used), the
  account, GPUs and the section's nodes, egress to conda-forge and GitHub. Everything
  present and working: "ready for the account's part", exit 0. Otherwise the admin's
  script goes to `.asb/remote/<alias>/admin.sh` with only what was measured missing --
  the packages, install.sh's AppArmor profiles where the restriction blocks bwrap or
  pasta, Ubuntu's bubblewrap rebuild below 0.12.0 (install.sh carried inside it), the
  named account with your public key -- and the command copies it to
  `~/asb-admin-<alias>.sh` in your home on the host, prints the one line that runs it
  (`ssh -t HOST sudo bash asb-admin-<alias>.sh`) and exits 1; asb never runs it, nor
  sudo. Refused inside a sandbox, without the section, for an unusable section, and
  while the file is not approved. `install.sh` records the checkout it ran from in
  `install.manifest`, where the command takes install.sh and the profile texts from.
- **`asb --setup-remote <alias>`, the account's part and its update** (#344, step 3 of
  its plan). After a ready preflight, as the account (`ssh -l ACCOUNT HOST`, BatchMode,
  never sudo): the checkout, as a `git archive` of its HEAD, and your micromamba are
  carried into the account's install and `install.sh` runs there when that install is
  of another commit (the remote needs neither git nor curl); the login's policy is
  generated from the section into the scratch (strict, the port, `[allow]`, `[gpu]
  devices`, `[env]`, and `[sshd] authorized-keys` naming a keys file outside it with
  the public half of `~/.ssh/asb-<alias>`, a key made once here), approved there and the
  login launched in the background. Here: its host key into `~/.ssh/known_hosts` under
  `[HostName]:PORT`, the alias `<alias>` in a marked block of `~/.ssh/config` (appended,
  rewritten in place on every run, the file backed up once; `ProxyJump HOST` for a bare
  port), and the checks through it -- the account inside the sandbox, an allowed host
  2xx/3xx, `example.com` 403, no direct connection, exactly the section's cards -- whose
  failure is the exit status. A re-run is the update: the diff of a changed policy and a
  relaunch, a launch after a reboot, or `up to date`. It ends with the `--apply
  '[ssh:ROLE]' <alias>` line when no `[ssh]` line names the remote, and the line to run
  after a reboot. `host` equal to the section's name, and a scratch that is `/`, the
  account's home or has a `..` component, are refused. `asb --apply '[remote:<alias>]'
  LINE...` adds to the section and ends with `then: asb --setup-remote <alias>`.
  `install.sh` needs curl only when micromamba is not already in place. The preflight
  says `pasta ok (its build names no version)` for Ubuntu 24.04's `pasta unknown
  version`, and no longer notes a pasta without `--hostname`.
- **`asb --setup-remote [ACCOUNT@]HOST[:SSHPORT] [--port [ADDR:]PORT]`** (#344): a word
  that names no `[remote:<alias>]` of the project is a destination. Its section is
  `[remote:ACCOUNT-HOST]` (ACCOUNT the one given, else your ssh login name for HOST):
  used when the file has it and it agrees with the command line (else refused, each
  difference said), else appended through `--apply`'s review -- `host = HOST[:SSHPORT]`,
  `account`, `port` (`--port`, else 2222) and `scratch = ~/ACCOUNT-HOST` -- and set up
  once approved; declined, the file is as it was. `--port` with an alias must match its
  section's port.
- **`host = HOST:SSHPORT` in a `[remote:<alias>]`** (#344): the port of that host's own
  sshd, used for every ssh to it (the preflight, the admin's copy and its run line, the
  account's part) and in the alias block's `ProxyJump HOST:SSHPORT`. `[ssh]` is
  unchanged. **`gpu = none`** means no GPU, as an empty `gpu =` does.
- **`[sshd] home = project`** (#344): the sessions' HOME is the project directory, and
  every session -- a login shell, a command, sftp, scp, rsync -- starts there. Inside
  the sandbox the account's `/etc/passwd` entry names the project (sshd takes HOME and
  the directory it changes into from it; `SetEnv HOME` would leave sessions in the old
  one, measured). Opt-in: without the line nothing changes. The review says it; another
  value refuses the launch. `--setup-remote` writes it into every policy it generates,
  so the next run relaunches an existing remote login once, as a policy change.
- **`--setup-remote` on the machine it runs on** (#344, step 4): when the preflight's
  `/etc/machine-id` and boot id are this machine's, the alias block is
  `HostName 127.0.0.1` with the login's port and no `ProxyJump`, for a bare port and
  `0.0.0.0:PORT` alike, and the host key is filed as `[127.0.0.1]:PORT`. The end adds
  the `asb --apply '[net:ROLE]' 'host-port = PORT'` line for the roles `[ssh]` names it
  with: a strict sandbox on that host has the host's own addresses (measured on Ubuntu
  24.04 and 26.04), so by the host's address a role there reaches itself, and the login
  only at `127.0.0.1`. A login at one other address is said to be out of their reach.
- **`asb --setup-remote ALIAS --status` and `--shutdown`** (#344): one ssh session as
  the account (`ssh [-p SSHPORT] -l ACCOUNT HOST`, BatchMode, never sudo) runs the
  account's own `asb --profile sshd --role ALIAS --status` (or `--shutdown`) in the
  scratch there; its answer is said and its exit status is the command's. No preflight,
  nothing carried or written, nothing changed here; a destination is refused with these
  flags. `--shutdown` removes nothing, and `asb --setup-remote ALIAS` starts the login
  again. docs/remote.md's retiring a login uses it.
- **`--setup-remote` makes the section's `TMPDIR`** (#344): an `env = TMPDIR=PATH` line
  whose PATH (`~` the account's home) is under the scratch has that directory made
  there, as the account, before the launch; said once, when it is made. Other `env`
  values, and a `TMPDIR` outside the scratch, are left as written.
- **Role addenda** (#353): `.asb/roles/<role>.addendum.md` (every instance of a role,
  `implementer.addendum.md` for `implementer-1` and `-2`) and
  `.asb/roles/<instance>.addendum.md`, beside the purpose file, are the project's part
  of a role's purpose, so the model's purpose file stays the model's and `--init` keeps
  updating it. A role reads the purpose file, then the role's addendum, then the
  instance's, each after a line saying it extends the text above and wins where they
  differ: the `SessionStart` hook, `briefing.md` and the change notice alike. Addenda
  are part of the approval (`--trust` shows each, new or as a diff; a changed one
  refuses the launch until approved, and the session is told its purpose changed),
  read-only inside, named by `--check --role R`; an addendum no role reads is said in
  the review. `--init` never writes one; a purpose file it keeps because you changed it,
  with no addendum, gets the offer: the model's current text in `.asb/migrate/`, the
  addendum's name, and the steps (write your part, remove the file and run `--init`
  again, `--trust`). The shipped purpose files name their addenda, for a role that reads
  the file itself.
- **`asb --resume`, the profile's resume verb** (#355): an engine flag that resumes the
  agent's last session in the profile's own words, `[agent] resume` in its dot-file
  (claude: `resume = --continue`). The words go after the agent's own arguments and
  before a `[briefing] start` text: `asb --role R --resume claude --model x` runs
  `claude --model x --continue`, and `asb --roles A B --resume` gives every pane
  `--resume`. After the command, `--resume` stays the agent's
  (`asb claude --resume ID`). Refused under a profile without the key, naming
  `[agent] resume`, and with `--serve`, `--exec`, a verb or a review. A command is still
  required on the line.
- **`docs/remote.md`** (#344): the guide to `--setup-remote`, for you and for a
  Supervisor role proposing your commands: the two forms, prerequisites, root, what a
  run does, updates, how roles reach the login by port form, the files it touches here
  and there, the same host as a stand-in, and retiring a login.
- **`docs/sshd.md`, the operator's guide to the `sshd` profile** (#335, step 5 of its
  plan): the policy line by line, the recipe on a shared host (a dedicated ordinary
  account, `install.sh` as it, the launch in the background) and on a cloud instance,
  the roles' side (`[ssh] ALIAS`, and `[net] host-port` when they run on the same host),
  what a session sees and never sees, operations and limits, measured on an Ubuntu 24.04
  host. `docs/design.md` gains the profile's mechanism and its residual risks: an escape
  lands in the launching account, every GPU's bus is listed, the keys file is the next
  launch's, the host key is readable by sessions, and the proxy of its own is orphaned
  with the sandbox by a SIGKILL of the keeper's supervisor.
- **The `sshd` profile: a sandboxed ssh login** (#335, step 4 of its plan).
  `asb --profile sshd --role NAME`, run in a project directory, runs an OpenSSH server
  as the role's agent, in the foreground (background it: nohup, tmux; `--shutdown` ends
  it and every job in it), so another machine logs in to this account inside the role's
  sandbox: commands, `bash -s`, sftp, rsync, detached jobs, pty sessions, egress only
  through the sandbox's proxy, the project's `.agent-sandbox` the policy. It needs the
  `strict` mode and exactly one agent port (`--agent-port [ADDR:]PORT` or its other
  forms), which is where sshd listens, and `[sshd] authorized-keys = PATH`, the keys
  that may log in, copied at each launch; the review warns when that file is inside the
  project. Every session gets the launch's environment (the proxy URL with its token,
  the CA variables, the policy's `[env]`, PATH) but what sshd sets per session itself.
  The profile is self-contained: every launch runs a proxy of its own -- the installed
  mitmdump and addon with the unit's options, on the account's port when nothing listens
  there, else the next free one, said at launch -- a child of the role's keeper, and
  keeps its session directory in the role's store instead of `$XDG_RUNTIME_DIR`, which
  logind removes at the account's last logout; so no linger, unit or root is needed, and
  the launch outlives the owner's login. A project's `[env] NAME = VALUE` is set under
  this profile (the review says for which roles; still ignored under `claude`).
  `install.sh` on an account with no user manager writes the unit, says so and goes on.
  New profile-contract declarations: `profile_ro_binds`, `profile_self_contained`,
  `profile_project_env_set`, `profile_by_name_only` and the `profile_trust_notes` hook;
  `AGENT_SANDBOX_MITMDUMP` names the proxy's binary. See `docs/profiles.md` and
  `docs/config.md`.
- **`--agent-port ADDR:PORT` publishes an agent's port at an address of the host, not
  only its loopback** (#335, step 3 of its plan): `0.0.0.0` for every IPv4 address, or
  one IPv4 literal; the same token in `AGENT_SANDBOX_AGENT_PORTS` and
  `[net] agent-port`. A bare `PORT` is the host's `127.0.0.1` as before. A hostname, a
  CIDR and IPv6 are refused, and so is one port named with two addresses. It is said
  loudly at launch, in the review, `--check` and the briefing, and the keeper's policy
  carries the address. In `strict` mode the nft chain lets out the replies on those
  ports (`tcp sport { ... } ct state established accept`): a client that is not on the
  host's loopback was answered through the namespace's interface, which the chain
  dropped. See `docs/network.md`.
- **`[gpu] devices = NODE ...` names a role's GPUs** (#335, step 2 of its plan), so the
  Implementer and the Reviewer on a two-GPU host get a card each instead of both landing
  on GPU 0. It is the dot-file form of `AGENT_SANDBOX_GPU_DEVICES` (which wins over it):
  paths or globs under `/dev/`, replacing the default list -- one card for CUDA is
  `/dev/nvidiactl /dev/nvidia-uvm /dev/nvidia-uvm-tools /dev/nvidiaN` -- and per role in
  `[gpu:<role>]`, where it replaces the unsuffixed list. An entry outside `/dev/` or
  with `..` is said at the review and ignored; a node the host lacks is said and
  skipped. The review prints each list, `--check` the nodes and the list's source, and a
  join that names another list than its running role's is refused. See `docs/config.md`.
- **The proxy's port is chosen per account** (#335, step 1 of its plan), so a second
  install in another account on the same host has a proxy of its own. `install.sh` takes
  `8888`, or, when a listener that is not this account's proxy holds `8888`, the next
  free port above it, or `--proxy-port N`; it records the port in
  `~/.config/agent-sandbox/proxy-port`, fills the unit's `--listen-port` from it, and a
  re-run keeps it. The engine reads the file at each launch, `AGENT_SANDBOX_PROXY_PORT`
  overrides it, and the port goes into the proxy URL and, in `strict` mode, the nft
  rule; `--status` names a port that is not `8888`. See `docs/network.md`.
- **After the Gate's push the roles model's Supervisor proposes the Planner's next step
  in the same reply, and a Task already written for the waiting Implementer is asked
  about ahead and goes when the run is green** (#333). Only the Implementer's and the
  Reviewer's next Task wait for the CI run; the Planner's step -- the next Task to plan,
  or, where it is already written, planning ahead -- is proposed with the watch, and the
  reply ends on that proposal or on a question, never on the watch alone. When the
  Planner has already written the waiting Implementer's next Task, the Supervisor says
  so and asks then, with the fresh-or-keep and relay questions as for any Task; on your
  yes, at green, it writes the `.reset` marker if fresh, sends the message once the
  marker is gone and reports it in one line, with no second question. A red run lapses
  that yes: the finding goes to the Implementer as before, and the Task is asked about
  again once the fix is merged and its run is green. It is your word on that one
  message, given ahead, not a message that goes without asking. `docs/roles.md` says so
  in section 4's builds and section 5's inboxes; `asb --init roles` run again takes the
  new purpose file where you have not changed it.
- **The roles model's Supervisor tells the Planner on its own that the Reviewer accepted
  and that a merged step's CI run is green, and an Implementer's next Task waits for the
  run** (#331). Two messages to the Planner outside a Task's relay go without asking,
  each reported in one line: the Reviewer's acceptance of a Handoff, with the request to
  confirm that the step is ready -- it carries the round's state, and your word still
  comes at the merge -- and, when the run on a merge the Gate pushed is green, the
  notice with the merged commit, the run's URL and that the step is done, which closes
  a step you approved. The message that opens the next Task for an Implementer or a
  Reviewer whose merge has a run not yet green waits for the run, and no `.reset`
  marker is written before; a red run is still proposed to you as a finding for the
  Implementer, which keeps its context, as does the Reviewer, and the waiting Task
  opens after the fix is merged and green. The Planner plans on the merged `main`
  meanwhile. Everything else stays asked. `docs/roles.md`, `docs/design.md`, the model's
  README, the coord index and the Supervisor's purpose file say so wherever they state
  that every message passes your approval; `asb --init roles` run again takes the new
  purpose file where you have not changed it.
- **The host takes resets for the roles in `asb --roles` panes; a fresh start at a
  terminal is `/clear` alone** (#329). Beside the tmux session it opens, `--roles`
  starts one host process that, every second, looks for the Supervisor's
  `.asb/coord/to/ROLE.reset`, types the profile's `[agent] clear` (claude: `/clear`) and
  Enter in that role's pane, and removes the marker (a link removed, never followed);
  it types nothing else, outlives the terminal, ends with the session, and logs to
  `.roles-resets.log` in the project's state directory. A `--serve` loop takes the
  marker as soon as it appears, not only when a message arrives. The Supervisor has one
  rule for every role: write the marker, send once it is gone, and ask you for `/clear`
  in the role's terminal only when nobody took it in ten seconds. `/start` after
  `/clear` is gone from the docs: the inbox watcher survives `/clear`, the briefing
  comes back through the SessionStart hook, and the next message wakes the cleared
  session (measured, Claude Code 2.1.314); `/clear` sent mid-turn is queued and runs
  when the turn ends.
- **The roles model's Supervisor relays the revisions within a Task, on your opt-in**
  (#326): with the message that opens a Task it asks too, beside "Send it?" and the
  fresh-or-keep question, whether the messages between the Implementer and its Reviewer
  are relayed for this Task. With a yes, once the first Review is in, the findings to
  the Implementer and the revised Handoff back to the Reviewer go on that word, each
  reported in one line (what went where, the revision count, what the Reviewer still
  holds open), until the Reviewer accepts or the Implementer objects; then it asks
  again, with the next step. Opening a Task, an Objection, the merge proposal, every
  message to a Planner or the Gate and the reset question keep their approval, and you
  return to asking at any time by saying so in its terminal. `docs/roles.md`, the
  Supervisor's purpose file and the coord index describe it; `asb --init roles` run
  again takes the new purpose file where you have not changed it.
- **`asb --roles ROLE... [OPTIONS] CMD [AGENT OPTIONS]`: one tmux session with a pane
  per role** (#317, #320), five to a window: in each window the first role has the top
  pane, full width and half the height, and the others share the bottom half in one
  row; a sixth role starts the next window, laid out the same way. The session is named
  after the project directory; a window is named by its first role, a pane's border
  shows its role, and each pane starts in the project and runs `asb --role ROLE` with
  the rest of the command line, then drops to a shell when its launch ends. The roles
  end at the first word that starts with `-` or names a profile. The dot-file review
  runs once, in the terminal that runs `--roles`, before the panes open; then it
  attaches with the first window's top pane active, or, not at a terminal, prints the
  attach command. A session of that name already open is refused, naming
  `tmux attach -t NAME` and `tmux kill-session -t NAME`; so are `--role`, a verb,
  `--exec`, a review and a sandbox. tmux is the host's, else the tools env's:
  `install.sh` now installs `gh` and `tmux` there by default. The roles model's
  Supervisor prints the one line besides the per-role ones, and every launch line says
  `claude --continue`, which starts a session or resumes it.
- **`asb --list [WORD]` and `asb --list-all [WORD]`: the role sessions you can resume**
  (#314): one block per project -- this one's, or every project's from any directory --
  and in it one entry per role store, newest activity first: running or stopped,
  created and last active, and a one-line summary; one last line names the command that
  resumes one, `asb --role ROLE claude --continue` (`cd PROJECT_DIR && ` before it for
  `--list-all`). The summary is the store's own line when present
  (`summary/line`), else the title Claude Code recorded in the newest conversation
  (`custom-title`, then `ai-title`), else its first prompt. WORD keeps the roles whose
  name, summary or conversations mention it. Every launch now writes the project's path
  to the store's `project` file, since the store's slug does not keep it; an older store
  falls back to its history's first record.
- **Every session keeps a one-line summary of itself, which `asb --list` shows** (#314):
  the role store's `summary/`, made at keeper start, is bound read-write at
  `/run/agent-sandbox/summary/`, and the briefing tells every session to keep
  `summary/line` current -- what it is about and where it stands -- and not to mention
  it to the user. The claude profile's `Stop` hook refuses once a turn that ends with
  the line missing or empty; not in a print run, `--serve`'s turns included; `--check`
  says it. `asb --list` and `--list-all` colour role names cyan on a terminal (not with
  `NO_COLOR`).
- **`asb --role R --summarize claude`: a stopped role's summary, from all its work**
  (#314): one headless turn of a new session in the role's sandbox, under its policy, as
  a `--serve` turn runs (`-p`, a fresh `--session-id`,
  `--permission-mode bypassPermissions`), reads the role's conversations, memory and
  files and writes its summary line and a description, `<store>/summary/description.md`:
  what the sessions worked on, what they found, what is left open, and the files they
  produced by their host paths. It prints both, then deletes the turn's own transcript,
  so `--continue` resumes the role's conversation and `--list` never sees the
  summarizer. One model call; refused while the role runs, when it has no conversation,
  and under `--preset native`. `asb --list` shows the description under the role's line,
  its first 5 non-blank lines and then `full description: PATH` when there is more;
  `asb --list-all` names it, `description: PATH`. Both print each project's line bold on
  a terminal (not with `NO_COLOR`).
- **A tools environment on every sandbox's PATH**: inside a sandbox `gh` was the host's
  `/usr/bin/gh`, and Ubuntu ships 2.46 even in its newest series, without
  `gh pr checks --json`. `install.sh` now builds a conda-forge environment with its own
  micromamba at `~/.local/share/agent-sandbox/tools` and rebuilds it at every run, so it
  stays current. Its packages are `~/.config/agent-sandbox/tools.txt`, one conda spec
  per line, and `gh` without that file. A sandbox binds it read-only with its `bin/`
  after the conda env and before the system directories, so a project's own `gh` still
  wins; only the listed packages' commands are on PATH, not their dependencies'. A
  failed rebuild warns and keeps the previous environment, and without one a sandbox is
  unchanged; it applies under every preset, `--preset native` included. `--uninstall`
  removes it.
- **A test policy per project in the roles model** (#301). Nothing told the roles which
  tests a round runs, so the Implementer and the Reviewer each ran the whole suite on
  every revision -- eight full GPU runs across four rounds that changed one plotting
  module. Iterating rounds now run only the affected tests, and the Reviewer runs the
  whole suite once, when it would accept with zero findings; the Supervisor's merge rule
  and CI are unchanged. The project supplies the two commands in `.asb/tests`
  (`iterate`, `final`), which `--init roles` writes empty and keeps once filled; left
  empty, a role runs what the Task says.
- **`--init` run again says which lines the model gained that an existing section
  lacks**. It never changes a section the file has, so a key a model added later -- the
  `start = .asb/start/gate.md` of `[briefing:gate]` -- was silently absent after an
  upgrade: the Gate launched with no first turn and showed `IDLE` until the user found
  the line and applied it by hand. A re-run now ends with one loud block, before "Next,
  yours:", that counts the missing lines and gives one `asb --apply '[SECTION]' LINE...`
  per section. A key is compared by name only (a value you changed is yours), a
  commented-out line counts as there, and only the model being initialised is checked.
- **A turn does not end without the role's watcher**. An Implementer ended a reply with
  its inbox watcher spent, re-armed by nothing, so the Supervisor's next message would
  have gone unnoticed. For a role whose `[serve:ROLE] watch` names its inbox, the engine
  hands the profile that path, and the claude profile's `Stop` hook refuses a turn that
  ends with no `inbox-wait` running under Claude Code -- once: not when the input's
  `stop_hook_active` is true -- telling the model the watcher on PATH is not running
  and to arm it in the background. Not in a print run, nor on a turn of `--serve`.
  `--check` says it for the role (a new optional profile hook, `profile_check_notes`).
- **A Task may start fresh: a served role's reset marker, and `/start` at a terminal**.
  Every wake re-reads a session's whole context, so a role carrying finished Tasks paid
  for them at each one. A file `.asb/coord/to/ROLE.reset` beside a served role's inbox
  makes the loop's next turn a new session -- a fresh id in `.asb/coord/ROLE/session`,
  the marker removed (a link removed, never followed), the old transcript left on disk,
  resumable by its id. The claude profile gives a role with a `[briefing] start` the
  text as a command, `/start` (`.claude/commands/start.md` in the briefing directory,
  added with `--add-dir`), so after `/clear` at its terminal `/start` re-arms it. The
  roles model's Supervisor asks you before each new Task whether the role starts it
  fresh, and resets a served role by the marker or asks you for `/clear` and `/start`;
  the Planner, Implementer and Reviewer write what the next session needs to their
  memory before they report a Task done.
- **A relaunched role runs a first turn without a keypress: `[briefing] start = PATH`**.
  After every role was launched, the Supervisor read them all as not running: a session
  relaunched with `claude --continue` sits at its prompt until something gives it a
  turn, so the purpose file's "at start, arm the watcher" never ran, no `alive` file was
  touched, and the user typed "hi" in each terminal. `start = PATH`, in `[briefing]` or
  `[briefing:<glob>]`, names a file in the project (`{role}` its name) whose text the
  session runs as its first turn at every interactive start; the profile hands it over
  (`profile_start_args`; claude: the prompt after its own arguments, behind a `--`,
  which `--continue` and `--resume ID` take as the first turn -- measured with Claude
  Code 2.1.300 -- and a prompt you type wins). Not under `--serve`, `--exec`, a verb,
  `-p`, `--bg` or `[briefing] mode = off`. Read on the host at launch; a missing file
  refuses the launch; the review and `--check` name it. The roles model's `--init`
  writes one for the Planners, Implementers, Reviewers and the Supervisor,
  `.asb/start/<role>.md`, from the model's `start/`, kept as the purpose files are.
- **A role's status line shows which role it is and what it is doing** (#287). Six role
  terminals looked alike, the one that needed you included. The claude profile now sets
  Claude Code's `statusLine` in the `--settings` it builds: the role (the project's name
  for the default role) in bold, then `working` (yellow), `waiting` (green) or `needs
  you` (red, bold), in reverse video, redrawn every second. Hooks on `SessionStart`,
  `UserPromptSubmit`, `Stop`, `PermissionRequest`, `Notification` (a permission
  prompt, an elicitation, a question; not the idle reminder) and after any tool
  (`PostToolUse`, `PostToolUseFailure`) write the state to the
  sandbox's `/tmp`; your own hooks on those events run beside them, and a `statusLine`
  in your `--settings` wins. `[claude] state-background = on` also tints the terminal's
  background per state over Claude Code's own stdout, reset while it waits and at exit.
  Both come with the briefing, so not with `[briefing] mode = off`; and no hook fires
  on an Esc interrupt, so an interrupted turn shows `working` until the next event.
- **A session is told when its role's purpose file changed** since the role's previous
  launch. A relaunched role that resumed its conversation kept to the rules its earlier
  turns followed, though the `SessionStart` hook carried the new text, until told by
  hand to re-read it. The engine now keeps the purpose file's sha256 in the role's state
  directory (`purpose.sha256`, beside `record.tsv`; never in the project) and, when it
  differs, adds one sentence after the purpose text in the hook and in `briefing.md`'s
  "Your role": the text is the current one and replaces what earlier turns followed.
  Nothing on a first launch or when unchanged; `--verbose` names it on the host too.
- **A role with no terminal: `asb --role R --serve claude`** (#277). A host-side loop,
  in the foreground, that holds the role's launch open and runs one turn of the role's
  session per change to a file: the agent with the profile's turn arguments (claude:
  `-p`, the session named by id -- `--session-id` the first time, `--resume` after --
  and `--permission-mode bypassPermissions`: with nobody to answer a prompt, Claude
  Code's prompts are off and the role is bounded by its sandbox's policy alone) and a
  fixed prompt, joined into the launch like any other session. A new `[serve]` /
  `[serve:ROLE]` section says what to wait on and what to say, `watch = PATH` and
  `prompt = PATH`, both in the project; reviewed (as information), listed by `--check`,
  accepted by `--apply`. The session id goes to `.asb/coord/R/session`, which a later
  `--serve` resumes; a turn waits while a terminal is joined into the role; a turn that
  fails is one line in the role's `.asb/coord/R/messages.md`; `--status` shows the loop,
  and `--shutdown`, Ctrl-C or a TERM ends it with the launch. Refused without `--role`,
  under `--preset native`, and for a role with no section. The profile contract gains
  `[agent] serve-new` and `serve-resume`. In the roles model, `--init` writes
  `[serve:...]` for every Planner, Implementer and Reviewer (not the Supervisor, the
  Gate or setup), with the one-line prompt from the model's `serve/` as
  `.asb/serve/<instance>.md`; the Supervisor's launch lines name both forms, and how to
  open a terminal on a served role by its session id.
- **The roles model's Supervisor coordinates, and a Gate publishes** (#274). You stay in
  the Supervisor's terminal: it sends each role its next step in the role's inbox,
  `.asb/coord/to/<role>.md` (a directory only it may write), each message shown to you
  and written only on your approval, numbered `## N` per role; a role acknowledges
  `ack N` and reports `done N` in its messages, which the Supervisor watches. `--init`
  ships the watcher, `.asb/bin/inbox-wait FILE [SECS [ALIVE]]` (a one-second poll by
  path; ALIVE touched each poll, so a stale file says the role is not running), which
  a role arms with Claude Code's Monitor tool, the `[permissions]` that let it run
  without a prompt, and an empty inbox per role. The new Gate role (`G`) publishes --
  push, pull request, comment, issue -- exactly as an approved message names it, and
  nothing else: `main` and its history read-only, your gh login, `retrieve-only = off`,
  `git = allow`, `[ssh:gate]` with origin's host commented out. A template's
  `#@ inbox = PATH` line and a model's `bin/` directory are how a model says so.

- **`[permissions]` and `[permissions:<role-glob>]` in `.agent-sandbox`** (#274): agent
  permission rules a role gets without asking, one per line in the agent's own syntax --
  for claude, its settings' `permissions.allow` (`Bash(git push:*)`, `Read`) -- a union
  across the sections that match the role. The claude profile adds them to the
  `--settings` file the briefing passes, after a `--settings` of yours; with the
  briefing off they are not passed, and the launch says so. A widening: the review names
  each rule with its section, and `asb --check` lists the role's.

- **`asb --init MODEL --shared-env NAME`** (#268): a project whose roles run against an
  environment another project owns -- a test harness against a PyTorch development
  environment. Every role activates NAME read-only; nothing clones or builds it (the
  roles model drops its setup role, the Implementers' environment clones and the
  Supervisor's `write = 1`); the Implementers and the Supervisor get a copy-on-write
  layer over it; the source trees of its editable installs are declared read-only.
  Templates mark such lines `#@own` / `#@shared`, and `{editable}` names the sources.
  `asb --check` names an active environment's editable source a role cannot read, with
  the `asb --apply` line that declares it.

- **Models compose in one `.agent-sandbox`** (#267): a template's `#@ scope = roles`
  line makes its common block -- for `roles`, the `[sandbox]`, `[conda]`, `[connect]`
  and `[net]` every role gets -- written once per role pattern of the model
  (`[connect:planner-*]`, ..., `[connect:supervisor]`) instead of unsuffixed, where it
  reached every role of the file, a second model's included: `asb --init roles` in a
  checkout set up with `github` gave gh-review `retrieve-only` and hid its `.git`. Now
  `--init github` and `--init roles` share one file, in either order. `--init` refuses a
  model whose role patterns meet another's already in the file (the same, or one glob
  matching the other), naming both. **Breaking, pre-1.0**: a file the earlier
  `--init roles` wrote has that block unsuffixed, and `--init` refuses it until those
  blocks are removed (or the file started afresh); nothing is rewritten for you.
- **A setup role for `roles`** (#267): `asb --role setup claude` builds `main` into the
  `--env` environment, as `github`'s gh-setup does, so `--init roles --env NAME` takes a
  NAME not built yet; the Implementers' clones of it are made by `--init` run again
  after. The roles' `[conda]` line names the environment by its prefix now.
  docs/roles.md says what an Implementer's environment is: a clone of `{env}` whose
  editable install points at the parent checkout, so a compiled change needs a build in
  the clone.

- **Codecov reports per component** (`codecov.yml`): engine, proxy addon, Python
  components, claude profile, each its own number in the PR comment; every status is
  informational, so coverage movement never blocks a PR.
- **agent-sandbox's own micromamba**: conda inside a sandbox is the sandbox's concern,
  so a host needs no conda and a broken host install does not break a role. `install.sh`
  installs a pinned micromamba (2.9.0-0, checked against SHA-256 sums pinned per
  architecture and the release's own `.sha256`) at
  `~/.local/share/agent-sandbox/micromamba/bin/micromamba`, and an empty conda root at
  `~/.local/share/agent-sandbox/conda`; where the host has conda it asks once which one
  sandboxes use (`~/.config/agent-sandbox/conda`). **`[conda] base = host | sandbox`**
  (role-suffixable; `AGENT_SANDBOX_CONDA_BASE` wins) picks per project: under `sandbox`
  micromamba and the root are bound read-only, `MAMBA_ROOT_PREFIX` is the root, an env
  `name` resolves under its `envs/`, and nothing of the host's conda is bound. `--check`
  and the briefing name the command (`micromamba` or the host's `conda`);
  `--init --env NAME` makes the prefix under the base that applies. `--uninstall` asks
  before removing the conda root (`--yes` keeps it).
- **What a session hands you to run is one line or a file**: the CLI prefixes every line
  of a reply, so a heredoc, a patch or a commit message pasted from it breaks. The
  briefing says so, and names where the session's writable stores are on the host --
  `.asb/scratch/` under the role's state directory, a `copy-on-write` project's layer --
  so the message can give `git apply PATH` or `git commit -F PATH` with a path that
  works.
- **`[ssh]` and `[ssh:<role-glob>]` in `.agent-sandbox`**: SSH hosts for a project's
  sessions, per role, one per line in the forms `--ssh HOST` takes. Honoured only once
  approved; the review names each as a widening, and `--check` and the briefing name
  each host with its section. At a launch they join the `--ssh` hosts in one list
  through the broker (destination constraint, `known_hosts`, strict mode's pinholes);
  `--ssh-unrestricted`, `--ssh-key` and `--ssh-timeout` stay launch-only, and a role
  whose `[net] git` is `fetch` or `refuse` gets none of them. The github model writes
  `[ssh:gh-fix-*]` with `github.com` commented out and the line that turns it on,
  `asb --apply '[ssh:gh-fix-*]' github.com`, for ghstack; a ghstack fixer without SSH
  asks for exactly that.
- **A refused host reaches the session as it happens**: the proxy also appends each
  refusal of a session to that session's own `refused.log`, bound read-only at
  `/run/agent-sandbox/refused.log`, and the claude profile's hook after every Bash call
  reports a new one next to the command's result -- the host, that a mirror or another
  tool for the same thing is going on without it, and the `asb --apply` line to ask
  for. `blocked.log`, which records every session, is never bound in.
- **`asb --apply '[SECTION]' LINE...`**: adds the lines to that section of the project's
  `.agent-sandbox` -- creating the file or the section, leaving a line already there
  alone -- then runs `--trust`'s review of the result. Host only; it warns at a file's
  first role section. The briefing prints it, e.g. `asb --apply '[allow]' example.com`,
  where it asked the user to type lines into the file and re-run `asb --trust`.
- **A refused host, path or project is the user's call**: the briefing tells the session
  to stop and ask also when it could go on without it -- what it needs, what for, what
  it would do without it, and the lines to add (`[allow:ROLE]` under a role) -- and to
  continue without it only when the user says so. A session used to report the refusal
  and carry on with less.
- **`./install.sh --rebuild-bwrap`** builds Ubuntu's own bubblewrap 0.12.0-1 source
  package locally, checked against pinned SHA-256 sums, with the local version
  `0.12.0-1~<codename>1`, and installs it; `--dry-run` prints the plan and runs nothing.
  Ubuntu 26.04 is exposed to CVE-2026-87766 like 24.04: its resolute-security
  0.11.1-1ubuntu0.3 dropped the fix too. The installer's warning below 0.12.0 now names
  the route that applies: `sudo apt install bubblewrap` when apt has 0.12.0 or newer,
  this option on Ubuntu otherwise, `docs/troubleshooting.md` elsewhere.
- **The `market` model** and **`[net] hosts = public`**: `asb --init market --env NAME`
  in any directory, then `asb --role market-<topic> claude` -- research for a purchase
  or a tender (makers, shops, review and test sites, prices), reaching every public
  website by any method, POST included, through the proxy; localhost, the LAN and
  `[deny]` stay refused. Nothing of yours is in reach: `preset = isolated`, no `gh`,
  `git = refuse`, GPUs off. `hosts = public` is any role's to set. `--init` needs a git
  repository only for a model that clones the project; any other runs in any
  directory, a repository's subdirectory included, and `.asb/` keeps itself out of git
  with a `.gitignore` of its own (no longer a line in `.git/info/exclude`).
- **Roles** (#136): `asb --role NAME`, a persistent instance of a project under a policy
  of its own, selected by `[sandbox:<glob>]` and `[connect:<glob>]` sections. Each
  role's stores are its own; two roles share the project directory and nothing else
  unless connected.
- **One launch per role -- the keeper** (#121, #139): the first command starts the
  role's sandbox, and every later one joins it, with the same mounts, network and
  filter. Background sessions run inside the role (#123), and `--shutdown` ends it. The
  role verbs: `--status`, `--delete`, `--reset CHANNEL|PATH` (#126).
- **Path declarations** (#130, #106): a `[connect]` key with a `/` names a path, at any
  mode, including `copy-on-write` on a directory (#150) and `own` on a file that does
  not exist yet (#189). Declarations nest, bound by depth with channels (#196).
- **`seed-only`** (#131): seeded once, the role's own after that.
- **Storage scopes** (#105, #125, #147): `run-scoped` (one run of the role's launch) and
  `join-scoped` (one joined command, in a mount namespace of its own), for `own`,
  `copy`, `seed-only` (#153), `copy-on-write` as an overlay per join (#153) and
  `read-only`.
- **More channels**: `config` (Claude Code's config file, filtered to this project's
  entry, #119), `transcripts` and `logs` (#120; nothing is merged back at exit),
  `artefacts` (downloads, uploads, tasks, #154), `policy` and `changelog` (#109),
  `projects` and `memory` (#196).
- **Sources other than native**: `outside:<path>` (#174) and `sandbox:[PROJECT][@ROLE]`,
  another role's store (#200); `[share-memory] P` now reads P's role store.
- **`asb --check`** (#210-#213): the dot-file's review without the question or the
  record -- usable in CI or a pre-commit hook -- then, for a role, the policy, what
  crosses the boundary ordered by how it reaches a session (`context`, `searched`,
  `pointed`, or `UNMEASURED`), what in `~/.claude` no channel, `hide` or `visible` line
  classifies (#82), lines with no effect, and the mount plan.
- **The dot-file review is part of the launch** (#143): a new, changed or missing file
  is shown (a changed one as a diff) and asked about at a terminal, and refused without
  one. The file is read-only inside the sandbox.
- **The claude profile as data** (#173): `[agent]` (base, base-env, hide, verbs),
  `[env]`, `[allow]`, `[channel:<name>]` sections and `[preset:<name>]` rungs in its
  dot-file, with `{base}`, `{slug}`, `{slug:PATH}` and `{profile}`; Claude Code's file
  formats in `profiles/claude/profile.py`.
- `~/.local/bin` may be declared read-only (#168).
- **The host's GPUs are in the sandbox** by default: their device nodes and `/sys`
  read-only, for CUDA, ROCm and the driver's tools; `[gpu] mode = off` (per role with
  `[gpu:<role>]`, or `AGENT_SANDBOX_GPU=off`) keeps them out, and `asb --init MODEL
  --disable-gpu` writes that for a model's roles.
- **The `github` model**: `asb --init github --env NAME` appends, once, sections for
  `gh-review-<N>`, `gh-triage-<N>` and `gh-fix-<N>` -- a reviewer, a triager and a fixer
  per pull request or issue, each seeing your built checkout and environment through a
  layer of its own. Review and triage never push; the fixer publishes over HTTPS with
  your gh login, or with ghstack; every post is on your word, after the project's AI
  policy.
- **`gh-setup` in the `github` model**: one per project, it builds `main` as checked out
  into the `--env` environment from the project's CI and documentation, records why in
  `.asb/setup.md` and how in `.asb/build_env.sh` -- `setup` for the full build,
  `rebuild` for the incremental one the other `gh-*` roles run -- and those roles layer
  over that build. A model's `#@ setup = ROLE` marker lets `asb --init MODEL --env NAME`
  take an environment not built yet: its prefix is made empty, and ROLE builds it.
  gh-setup asks you for a dependency it cannot retrieve (built from git, or from a
  refused host): a clone under `~/git/<org>/<repo>`, `copy-on-write` to the `gh-*`
  roles, installed into the environment.
- **gh-review's briefing** says it once: what is on record for the PR is linked, not
  restated; a reply answers its question; what the draft leaves out is listed for the
  user to opt in; a one-line reply the user takes as their own carries no footer where
  the project's policy allows. It files a new issue for a problem the review finds
  beyond the PR, on your word: it looks for it on record first, shows you the draft, and
  runs `gh issue create` when told.
- **gh-triage files a new issue for a problem the triage finds beyond the issue**, on
  your word, as gh-review does: it lists such findings with the triage, looks for each
  on record first, shows you the draft, and runs `gh issue create` when told. Labels,
  assignees and mentions only when you name them.
- **`[net] git = fetch`**: git fetches over HTTPS, a push and `--ssh` are refused.
- **`project = copy-on-write`**: an overlay at the project's own path, the role's writes
  in its own layer, kept until `asb --delete`.
- **`asb --init MODEL [ROLE=N ...] [--env NAME]`** (#225) and `models/roles/`: a
  project's `.agent-sandbox`, `.asb/`, a purpose file per role instance, the coord
  index, and a clone per Implementer (its tree under `.asb/impl/N/`, its history under
  `.asb/git/N/`) written from a development model; run again with more instances, it
  adds what is missing, and a purpose file it wrote that you have not changed since
  takes the model's current text (one you changed is kept). It approves nothing.
- **`--check` says where a role can act as you** (#226): per outside service -- your
  agent's API, GitHub, SSH, forwarded credentials -- whether the role holds a credential
  there, and what its `[net]` lines leave it able to do with it.
- **`[net] git = refuse`** (#224), per role: git's smart-HTTP transport refused to every
  host (pages still load), and `--ssh` refused for the role.
- **`[net] retrieve-only = on`** (#223), per role with `[net:<role>]`: every request but
  GET and HEAD is refused, but to the profile's own hosts -- a session that reads and
  publishes nothing. A GraphQL query to `api.github.com` passes, a mutation does not.
- **A role's purpose** (#222): `[briefing:<glob>]` briefs those roles from a purpose
  file (`.asb/roles/{role}.md`, or `file =`), injected after the engine's own lines at
  every session start, read-only inside, and part of the approval -- an edit to it
  re-opens the review.
- **More role-suffixed sections** (#221): `[allow:<role>]`, `[env:<role>]`,
  `[conda:<role>]` and `[net:<role>]`, as `[connect:<role>]` -- a key overrides the
  unsuffixed one, a list adds to it. **`[deny]`**, also per role, takes hosts out of the
  global allowlist and the session's grant, never the profile's own.
  **`[conda] prefix = PATH`** activates an env by its path, such as a clone in a role's
  tree.
- **`project = read-only`** (#220): the working tree read-only for a role, with a
  read-write declaration inside it for the part it may change; `--check` shows the
  project's mode.
- The sandbox-owned conda package cache is bound whenever a conda env is active, not
  only in write mode (#219): an env written by path, `conda install -p`, keeps its
  downloads across launches.
- Coverage now measures the Python components: `components/join.py` and
  `components/connect-sync.py`, reported at 0%, are measured by coverage.py where they
  run -- in the engine's joins and copy syncs, and in their unit tests -- through
  `AGENT_SANDBOX_TEST_PYTHON`, and uploaded to Codecov with the engine's and the
  addon's.

### Changed

- **A `copy` does not follow a symbolic link in its source (T116):** a link there is passed over; to give a role the file that it leads to, declare that file, or put the file in the link's place.
- **What a launch copies into a role's store, it reads from one opening of the source, and it refuses where it cannot** (#504, T116). For `seed-only`, for `copy`, and for
  `copy-on-write` where it is a copy:
  - **A source that becomes a symbolic link while a launch starts, or a directory on its way that does, refuses the launch,** and names it.
  - **A role's store that is a symbolic link refuses the launch,** which says what to remove. asb never makes one.
  - **What a joined session has of its own, at `join-scoped`, is made new for it.** Where a name is there already, the session is refused, and the refusal names it. A session's directory is
    cleared without following a link.
  - **A source that cannot be read, that is neither a file nor a directory, or that is a directory where a file is wanted, is refused in a sentence.** Nothing half copied is left.
  - **A seed is a copy of the source's directories, files and symbolic links,** with their modes and times. Two names of one file are two files in it, a file with holes is written out whole, and neither a file's group nor its extended attributes are copied.
- **asb reads its command line in one place, and refuses a word that it does not read** (#504). What
  changes for a line that was taken before:
  - **`-h` or `--help` anywhere before the command prints the usage, and nothing is done.** After a
    verb it was passed over: `asb --delete --help` deleted the role's stores. With `--profile` too it is
    asb's usage, and `asb --profile claude -h` no more the agent's: that is `asb claude --help`.
  - **A line does one verb.** Of two, one was done and the other not said: `asb --shutdown --delete`
    deleted nothing. Both are named now, and neither is done.
  - **A word that a verb does not read is refused:** `asb --trust claude`, `asb --status claude x`. A name
    of an agent after `--list` too, which was ignored.
  - **An empty value or command is refused,** `--role=`, `--reset=`, `asb ""`, as an unset variable leaves
    it. `asb --reset= claude` launched claude. A value that is a word of its own does not begin with `-`;
    `--ssh-key=-k` names such a file.
  - **`--preset none` goes with a launch, `--exec` and `--roles`,** and is refused beside any other verb.
  - A line is judged before the project's file is read: one that is refused asks nothing.
  - Some refusals have other words for the same reason: `--install` and `--set-default-agent` beside a flag, and `--agent` with
    `--exec`; beside `--list-all` a refusal names it, where it said `--list`.
  - `AGENT_SANDBOX_PROFILE_DIR` has to be an absolute path.
  - `asb --help` and `asb --version` need asb's Python environment, as every line does.
  - `asb --version` of a checkout says its commit, and no more whether files in it have changed.
- **A role is looked at, ended, reset and deleted under the agent that it has (T110).** What changes for a line that names no agent:
  - `--status` and `--shutdown` find a role that runs under another agent than the default one, where `.agent-sandbox` names none or is not approved as it is now:
    they said that it was not running. One that runs under several is not chosen: they are named, and `--profile NAME` says which.
  - Where the agent that `.agent-sandbox` names for the role is no profile here, `--status`, `--shutdown`, `--reset` and `--delete` are refused, as a launch is; they went to the default agent's roles.
  - Where which role is meant is not known, `--agent ROLE=X` and `--account ROLE=X` are refused, and `--role` is asked for.
- **`--status`, `--shutdown`, `--reset` and `--delete` need no installed agent (T110):** a role whose agent is gone from the host can be ended and deleted.
- **A `profile.sh` that sets `profile_verbs`, `profile_verbs_observe`, `profile_resume`, `profile_clear`, `profile_login`, `profile_install` or `profile_account_expiry` is refused at a launch (T110),**
  with the line to write in `[agent]` of the profile's `agent-sandbox`, which alone says them now. The profiles that asb ships are not touched.
- **A join is refused where what `.agent-sandbox` said when the role started can no longer be read (T110).** It went on without the file's lines, `[permissions]` among them, and said nothing.
- Who runs is found by the question that a launch begins with, in place of several (T110): a launch, and a join, start sooner. A word that names no profile is refused in the same words everywhere, by `--check`
  before it shows the file; and a line that is refused for its agent, its account or a level no more says first what network, conda environment or ports it would have had.
- **A line of `.agent-sandbox` whose value is none of its key's is no line (T111),** as the review says of it, and what stands before it holds. It is so for the modes of `[net]`, `[seccomp]`,
  `[gpu]` and `[briefing]`, for `[net] retrieve-only`, `hosts` and `git`, for `[conda] base`, and for a host or a rule of a list. An empty value is its key's default, and a port that is none refuses the launch.
  The review names two more: a `[conda] base` that is neither `host` nor `sandbox`, and a `[conda] name` with a `/` in it, or `.` or `..`, which is no environment's name; `prefix = PATH` gives one by its path.
- **What a sandbox may reach is found before anything is made for it (T111).** What a user sees:
  - **A variable of asb's whose value is none is refused at once,** `AGENT_SANDBOX_NET`, `_SECCOMP`, `_GPU`, `_BRIEFING` and `_CONDA_BASE`, with the values that it takes, by a launch, a join and `--check`; the last also by `--init` and `--roles`, where they ask whose conda it is. The first four were refused late, and by
    `--check` not at all; the last was said and passed over.
  - **`--check` is refused by what refuses the launch,** once it has shown the file: a `host-port` or an `agent-port` that is no port, or one port with two addresses.
  - **`--status`, `--shutdown`, `--reset` and `--delete` look at none of it:** an environment's prefix that is too long, or `--ssh-key` with no host, no more stops them.
  - **The host's conda base is bound read-only wherever conda is in play,** as the documentation has it. It was left out where a `[conda] prefix` was there and only the active environment, or `conda` itself, says where the base is.
    It is the base of the host's conda, and no other: a `prefix` under another directory's `envs/` brings nothing of that directory with it.
    The root, the home and what holds the home are no base and no environment of conda's, whatever names them: asb says so, and goes on without.
  - **Where no environment is active in the shell, the file's comes first on the `PATH`,** and nothing of the `PATH` gives way to it. It stood where the conda base's `bin` stood; on a host whose conda is known by `CONDA_EXE` or `MAMBA_EXE` alone it took the
    place of `/bin`.
  - Under `[conda] base = sandbox` a project whose name is not ASCII has its environments in one place under every locale, that of a UTF-8 one. One made under `LC_ALL=C`, or under a locale that the host does not have, may be in another:
    it is said to be not found, with where it is looked for.
  - A `[conda] name` is an environment once it has its `conda-meta/`, as a `prefix` is; a directory that has none yet is said to be none. The host's conda is the one that `CONDA_EXE` names, where it does, for its base as for `--init`'s clones.
  - `AGENT_SANDBOX_FORWARD` takes commas between names too, and a name that no variable can have is said and left out; each ended the launch. `--check` counts each name in it: a token named with a colon beside it was left out of "Can act as you at".
  - A host, a permission rule and a port count once, however many lines name them, and a join by `--host-port 05432` is one by 5432.
  - One sentence says which word is used, for every key alike: `using [net] mode = strict from .agent-sandbox`, with `--verbose`, and `AGENT_SANDBOX_NET=open is used, and not [net] mode = strict of .agent-sandbox`, where the two differ.
- **What each channel and path is given is found before anything is made for it (T112).** What a user sees:
  - **A line break in `AGENT_SANDBOX_CONNECT` or in a `--connect` is a blank,** so what stands behind it is read, or the whole is refused.
  - **A path of `[connect]`, and an `outside:` source, is judged by its name and by where it leads, and so is each place that is protected.**
  - **Nothing is `read-write` that leads to the project's `.agent-sandbox`, or to a file that the role is briefed from,** by a link, by an `outside:` source, or by a channel's own directory, whether a line or the preset has it so; the launch is refused, and says where it leads. Any other mode is given as before, and `--preset native` has no such rule. At its own place a directory that
    holds it may be, and the file is read-only in it. The review says it of the project's file.
  - **`--status`, `--shutdown`, `--delete` and `--reset` look at none of it:** a bad line of `[connect]`, a bad preset or a bad share no more stops them.
  - **An `--overlay` or `AGENT_SANDBOX_OVERLAY` that is neither `auto` nor `off` is refused,** 2; asb said so and took `auto`. A `--preset` or `AGENT_SANDBOX_PRESET` that is none ends 2 too; it was 1.
  - **`[share-memory]`: a project may have any character in its path.** One with a blank or an `=` refused every launch, and one with an `@` was taken for another. A relative project is relative to this one, as a pattern is;
    `~user/x` is refused, as in `[connect]`; and `all` stands alone.
  - A channel's `outside:` source has `{base}`, `{slug}` and `{profile}` filled in, as a path's has. One rule and one sentence say what such a source may not be.
  - **A join says that the mode of `project`, or an `outside:` source, which its line names is not compared with what runs.** It has what the role was started with.
  - A login that a channel's source lacks is looked for in that source, another sandbox's store too.
  - With `--verbose`: what differs from the preset stands in the order in which it is said, with its scope and its `outside:` source, and before the role's own line.
  - **A profile's script that sets its channels, or its `account-paths`, is refused,** with where in the profile's own file to write them (docs/profiles.md). No profile that asb ships does.
- **The review reads a line of `[connect]` as a launch does (T112),** with `{base}`, `{slug}` and `{profile}` filled in, and says where a launch refuses it, in the launch's words: a channel that the profile has not, a word that
  is no mode, source or scope, a path that is protected. It says the same of a `[sandbox] preset` that a file may not name. None of it stops an approval. Of a line that is refused it says nothing else.
- **`--init --shared-env` declares a source tree of the environment's editable installs where the line for it reads back as that path, `read-only`, and nothing else (T113).** One whose path cannot be written
  so, with an `=` or a `#` in it, say, is named, and not declared. A character in a source's name that does not print is shown as `cat -v` shows it.
- **A version of an agent that is newer than the profile's pin is not told to go back to it (T113).** One that the profile's `versions` table lists is `ok` in `install.sh`'s report, "claude 2.1.358, tested with asb (the pin is
  2.1.321)", and a launch says it with `--verbose` alone; one that it does not list is said to be untested with asb. Only an older one is warned of with `asb --install claude`, as before.
- **A message of asb's Python is one line, and a character in it that does not print is shown as `cat -v` shows it (T113),** a line break and a tab too: a path, a word of the line, what a program printed. Where the locale is not UTF-8
  that is so of every character that is not ASCII, as in the review.
- **`--reset` takes what the role has as what it is, and says only what went (T117).** A store that is a symbolic link goes as a link, wherever it leads, and nothing there is changed, a mode neither. What cannot be taken away is named, with
  status 1, and the rest goes all the same. A name that is no channel of the profile's is refused before an idle keeper is ended.
- **`asb --check` says what a launch gives at each place (T117),** in its last table: whose a store is, the role's, one run's or each session's; that a place with nothing at its source is an empty one, read-only, or has nothing; what
  `--preset native` leaves as it is; that a file at `copy-on-write` is a copy. Where a launch would be refused for what a line asks, that place says why, and the last line says so.
- **`asb --check` judges what a launch judges (T120).** A place whose way has a symbolic link that stops a launch, or that a launch would ask you about, says so in the launch's own sentence; one that an approved link moves says where it is.
  Below the places stands what else would refuse a launch on this host: no `pasta` for `strict`, no `known_hosts` for an `[ssh]` host, a bubblewrap that is too old. The last line has a third form, for a link that waits for your review
  and for a `.agent-sandbox` that is new or has changed: "a launch would ask about what is said above first, and is refused where nobody can answer". The exit status is the file's, as before.
- **`asb --check` says rightly where a role can act as you at GitHub (T120).** It looked for the `gh` login in your own directory where a line gives the role another role's store, or where the role has a login in its own; it called GitHub not
  reachable under `[net] hosts = public`; and it passed over a token that the role has under `--preset native`.
- **`asb --check` names another project's directory as the channel that it is (T125)** in the tables of what reaches a session and what leaves it: a line that gives `{base}/projects/{slug:~/o}/` from `sandbox:~/o` is "transcripts of ~/o", and
  was "memory of ~/o"; and where the channel's path begins with `~`, the line is named so too, and was shown by its path. The rows of a table stand in one order in every locale, and a character in a name or a value that does not print is shown there, and among the lines with no effect, as in the other tables. A channel whose `reach` is
  `never` is shown with `AGENT_SANDBOX_VERBOSE` too, as with `--verbose`; where it is all that a table has, the table says without them that there is such a one, and was empty.
- **A declared path that is not there yet gets its place below any directory that the role is given read-only (T117),** as in a read-only project: asb makes the empty directory, which stays, or the empty file, which goes when the
  session ends. Outside the project such a launch ended in bubblewrap's `Can't create file`. Nothing is made there through a symbolic link that nobody approved, nor in
  another role's store, which a `sandbox:` line shows: such a launch is refused, and names the place.
- **A `sandbox:` source is read and bound through no symbolic link in the other role's store (T117).** A link at the path that the line names, or above it in the store, refuses the launch, and the message names the line and the link.
- **A launch that is refused for what a line or a path asks leaves nothing on the host but what the review shows of it (T117):** no store, no mount point, no link in an account's directory. One exception: where a file deep in a source cannot be read,
  or a place cannot be made as a directory of yours is closed, what was made before it stays, the role's own stores above all, and the next launch uses it. Where a file stands on the way of what a launch has to make, or a store is a symbolic
  link, a sentence says so before anything is made, where some of these ended in `mkdir`'s own words.
- **A `join-scoped` line is read as the role's would be (T117):** with nothing at its path it is skipped, and said, in every mode but `own`; and one that ends in `/` over a file is refused.
- **The agent's state directory is refused where a protected place leads to it (T117),** `~/.ssh` as a symbolic link to it or into it, say, and not by its name alone.
- **The base of the host's conda, the environment, the package cache and conda's configuration files are judged as a declared path is (T120),** whether `[conda] name`, `prefix` or `pkgs`, `AGENT_SANDBOX_CONDA_PKGS` or your shell names them.
  - One that is a protected place, in it or above it, by its name or by where a symbolic link leads, refuses the launch, a join and `asb --check`, and the sentence names the key, or what it is. That takes in a `pkgs` in agent-sandbox's own directory, and an environment right
    below its conda root (`envs/NAME`): a project's environments are in `envs/PROJECT-HASH/NAME` there.
  - A symbolic link on the way of one of them is asked about once, as one on a declared path's way is; a launch with nobody at a terminal is refused until `asb --trust` has it. **Not one that stands in your home directory itself or above it, or in a directory
    that holds a protected place by that place's own name:** a `~/.cache`, a `~/miniforge3` or a `~/.local/share` that is a link to another disk is followed as before.
    Of the others, two are refused, and a review does not change it: a link that is agent-sandbox's own directory (`~/.local/share/agent-sandbox`), or is above it, for `base = sandbox`; and one on the way of a package cache that is missing, until you make the cache.
  - A package cache that is missing is made once the launch is judged, so a refused launch leaves none.
- **A launch with an ssh host takes ssh's files only from where no sandbox can be given to write (T120):** `~/.ssh/config`, `/etc/ssh/ssh_config`, each file that an `Include` in them names, and `~/.ssh/known_hosts`.
  - One that lies elsewhere, or is reached by a symbolic link that stands elsewhere, refuses the launch and `asb --check`, before `ssh` is asked anything; the sentence names the file and where it is. **A `~/.ssh/config` that is a link into a directory of
    dotfiles is one:** keep the file in `~/.ssh`. So is an `Include` whose name has a token, a variable or another user's home in it.
  - A key that `--ssh-key` names may lie anywhere, but no symbolic link on its way, or on that of its `KEY.pub`, may stand in a directory that a sandbox can be given.
  - `asb --check` refuses `--ssh-unrestricted` under `strict` as a launch does.
- **The session's ssh agent, its keys and what the role is shown of ssh are the package's (T120).** What changes for a launch with an ssh host:
  - Each limit of a key goes to `ssh-add` as it is written, that of a host with another port than 22, `[HOST]:PORT`, too.
  - **A key whose path has a blank in it is found,** where ssh's configuration names one: such a launch was refused.
  - A key that lies where a sandbox can be given to write, the project say, is loaded from what was judged, and a certificate beside it, `KEY-cert.pub`, is not; both are said. A key in `~/.ssh` is loaded with its certificate, as before.
  - Where a line of `[connect]` gives the place of a `KEY.pub`, or a directory above it, the line says what shows there.
  - ssh is asked about a host, and a passphrase is asked for, once the launch has nothing left to ask about its links. A launch that is refused for a host, a key or a passphrase has made nothing of the role's.
  - **The command of a `Match exec` in ssh's configuration is not run on the host when a launch asks ssh about a host:** ssh goes on as if it had failed, and the launch and `asb --check` name the line. Where such a line of yours decides the address, the port, the
    user or the key of a host that a launch names, write a `Host` block that says them, above that line and under a name of its own, and name that one: inside the sandbox ssh reads `~/.ssh/config` as before, and runs the command there.
  - Where `ssh-agent` does not start, the launch says so. The two lines about a host with no key on record are one.
- **The directory in which a launch keeps its session is asb's own (T120):** `$XDG_RUNTIME_DIR/agent-sandbox.UID`, `/tmp/agent-sandbox.UID` where there is no such place, or what `AGENT_SANDBOX_SESSION_BASE` names. A line that gives it, something in it or a directory that holds it is refused, and so is a
  launch from there. An agent started in `/tmp` itself is one such, on a host that keeps the sessions there.
- **The working directory is judged as a path of `[connect]` is, by a protected place's name and by where it leads (T120):** a project that holds the directory to which your `~/.ssh` is a link, say, is refused, by a launch and by `asb --check`.
  Your home itself is never bound as the working directory, whatever name `HOME` has for it and however you entered it: a launch from it starts there, with the home not bound.
- **A launch's session at the proxy, and the proxy's CA inside, are the package's (T120).** What changes:
  - **The bundle with the proxy's CA is each session's own,** made whole or not at all. A CA that is not there, is a directory, cannot be read or has no certificate in it is said in one sentence, and the launch goes on with the system's bundle as it is.
  - **Of the file that `AGENT_SANDBOX_PROXY_CA` names, only the certificates go in.**
  - **A CA variable that you set, `SSL_CERT_FILE` say, is yours alone:** the others name the bundle with the proxy's CA. They took your file, which the sandbox may not have.
  - What is asked of the proxy where none filters, `[net] mode = open` or `none`, is named as it was said, `--allow` or `[allow]`, and so is the mode. `[net] git` is named under `none` too.
  - A port of the proxy's that is none, `AGENT_SANDBOX_PROXY_PORT=80`, is refused by `asb --check` too.
- **All that a sandbox has beside what a line gives, and every variable in it, are the package's (T120).** What changes:
  - **A launch goes by the directory in which it began:** it is refused where another one, or a symbolic link, is at that place by then.
  - The agent's program where a launch names it by its path, asb's tools, and what a profile's script has bound are taken as the launch judged them: one that is made a link meanwhile refuses the launch.
  - An agent that is named by its path is taken where that leads, and refused where that is a secret store or asb's own machinery.
  - **What a profile's script has bound is judged too:** a path that gives your home whole, a secret store or asb's own machinery is refused, and so is one that is reached through a symbolic link in a directory that a sandbox can be given to write.
  - `AGENT_SANDBOX_FORWARD` and `[env]` pass what your shell exports. A name that only asb's own shell has, `HOSTNAME` say, is not passed, nor a variable that a profile's script sets, does not export, and names in `profile_env_pass`.
  - An empty `TERM` is `dumb` inside, as one that is not set.
  - Under `--preset native` the agent has the functions that your shell exports too, and none of asb's own `SHLVL` and `PWD`.
  - A launch from the home says what the sandbox has of it, and names no knob that is gone. Under `--preset native`, which has your home and your `~/.gitconfig`, neither that nor the hint about git's identity is said.
  - The path in the hint about git's identity is quoted for a shell where it needs it.
- **The network's mode is carried out, and the sandbox started, by the package (T120).** What changes:
  - `AGENT_SANDBOX_NET=strict` does not need `ip` (iproute2) any more: the gateway inside the namespace is read from the kernel's own table.
  - asb looks for `bwrap`, `pasta` and `nft` in the entries of `PATH` that are absolute, and for `nft` in `/usr/sbin` and `/sbin` too.
  - **A host with no `bwrap` is refused at once,** as one with a version that is too old is: before an agent's install is offered, and with nothing made. A launch ends with 127 and says the way to the agent itself, as before, and `--serve`, which ended with 0, with 127 too; `--login` and `--roles` stop there too.
  - `--host-port`, `--agent-port`, their variables and their keys of `[net]` are each said to be ignored where the mode is not `strict`, as they were asked for; and where a filter of system calls was asked for and this host has none, the refusal names where: `[seccomp] mode = on`, say.
  - `pasta` runs with no environment of its own, as `bwrap` does.
- **Under `strict`, a port that `--agent-port` publishes reaches a server that listens at 127.0.0.1 inside with a `pasta` of 2026 too (T120),** as many dev servers do: the connection was accepted on the host, and never answered. With such a `pasta` a
  connection from the host's loopback came to the sandbox's public address; it comes to its loopback now, as with an older one. A server that listens at that public address alone is not reached from there any more; at 0.0.0.0 it is.
- **`[agent] hide` and `account-paths` are read from the profile's `agent-sandbox` file alone (T117):** a `profile_hide` or `profile_account_paths` that a profile's script sets is read no more.
- **What a launch says of a file in a role's copy, or in its layer, is one sentence for each file, whatever the file is called (T117):** that the role and you have both changed it, or that something
  stands where yours would go. A character in its name that does not print, a line break too, is shown as `cat -v` shows it. A look at a layer that could not be made is said in one line, and the launch goes on, as before.
- **A `copy` says nothing of a file that is the same in the role's copy and in yours (T119):** such a file was said to be kept over a change of yours at every launch, after a first copy that was cut short, or once you had taken
  the role's version over by hand. It stays the role's file, as before: what you change in yours later does not replace it.
- **A symbolic link that waits for approval is asked about by a person at a terminal alone (T114).** Without one, `asb --trust` names the links that wait, whatever is on its input, and approves none; the first line of a pipe is the
  `.agent-sandbox`'s answer. To have a link with no question, write the declaration that it stands for in the file, as the question says.
- **A launch names, or asks about, every link that its declared paths need, in one round (T114),** a path declared inside a declared directory that is a link among them, with its own mode: an approved link covers what lies in it where its
  mode grants that. What a launch of a role could not ask about is asked by the review that comes next; after a launch of the same role under another preset, by that one's.
- **A link is asked about only where its approval can be recorded as that link (T114):** one whose name has a tab, a line break, ` ; ` or ` -> ` in it is named and stays unapproved, and so is one to what a written `outside:` may not name, by its
  name or by where it leads. The question shows a name as the file's review does, and proposes a line for `.agent-sandbox` where the file reads that line as that very link.
- **A declared path or source with a tab or a line break in it is refused where the line is read (T116),** in a sentence that names it, by a launch, by `--check` and in the review. Such a path ended a launch by an error of bash's own.
  It is so for a path under a home or a project whose own name has one. **A source there was taken before:** `outside:~/x` in such a home, `sandbox:@role` in such a project, and a line of `[share-memory]` that names or matches one.
- **A session that joins a role copies what a path's source leads to (T114):** where the source of a path that a join copies is a symbolic link to something that the role may see, the session has the file or the directory there, and not a
  copy of the link.
- **The review of the links in a project is quicker (T114):** some 0.3 s for some 3 s, among 5,600 links.
- **`--check` shows each entry of the agent's state directory under "Unclassified" on a line of its own (T113),** and a character in its name that does not print as `cat -v` shows it.
  Its `--apply` line for a source tree of the active conda environment is given where `--init` would declare that source; another is named without one.
- **`--check` shows a name in its table with what prints (T113):** a path, an account, a word of the project's file, the host's conda. A character that does not print is shown as `cat -v` shows it.
- **A role's context file and its asking file are named where the role can write the file itself (T113),** and `PATH.level`: a file that a line of `[connect]` gives the role `read-only`, or that it is
  briefed from, is none, and so is one in a directory that a link takes out of the project. The launch and `--check` say why.
- **The text of a role's first turn is the whole of one regular file in the project, or the launch is refused (T113):** one of over 64 KiB is never sent in part, and a file that is a directory or cannot be read is named as that.
  `--check` says of the file what a launch would do.
- **A `context-plan` or `context-rescue` that is no value refuses every session of the role's (T113),** with a context file or without one, as `effort` does and as the review says; `--status` and `--shutdown` are not refused for it.
- **An `[overlay] mode` that is neither `auto` nor `off` is no line (T112):** the review says so, as of the other modes, and what stood before it holds.
- `--check`'s lines with no effect take a key as a launch does (T112): `~/d` and `~/d/` are one.
- **asb looks for `conda`, and `asb --roles` for `tmux`, in the entries of `PATH` that are absolute (T111).** A profile's resolver, which `--install` and the offer of an install start, has those entries as its `PATH`.
- **The briefing says that the syscall filter is on where the launch has it (T111).** It said that it was off where nothing asked for it, which is the default, and it is on.
- `--status` and `--shutdown` of a role whose profile's own file is refused go by every other line of that file, wherever it stands,
  and so do the notes of a review and of `--check` (T110).
- **Inside a sandbox asb takes `asb CMD ARGS...` and `asb --exec CMD ARGS...`,** and refuses any other line
  in one sentence (#504). A role's effort level is not given there, as no file is read.

- **A launch reads the project's `.agent-sandbox` once (T107).** The text whose approval it finds is the one that its policy is from, that
  the running role has on record, and that a join goes by. A change that comes later is the next launch's to judge. What a user sees change:
  - where the file cannot say which role is meant and the one that runs is taken, asb says "the one that runs"; it said that the file named it;
  - when asb's Python cannot say what the file says, or what runs, nothing is launched and nothing is joined, and one line says which. A join went on
    where Python failed at some of its questions;
  - a file that changes while a launch starts is said to have changed, where it was said that it could not be read.
- **A join, and `--status`, say which it is of a `.agent-sandbox` that is not the running role's (T107):** that another has been approved since the role started, or that the file,
  or a purpose file it names, is not approved as it is now, and how to review it. Both were said to have "changed since", also where only the approval was gone.
- **What a session is told of its sandbox is read off what its launch decided and mounted (T123).** The text is made once, in Python. Where a sentence was true it is the same to the byte, but for the label of the line
  of added hosts; where it was not, it says now what is so:
  - what is writable or read-only is what the launch mounted so. From your home directory the home is not called writable, nor your own tree, except under `--preset native`, where it is. A declared path that is not there, or that
    `native` does not bind, is in no list; the advice to keep work in a writable path is left out where there is none;
  - "everything else is read-only" names what is not: the agent's own state, what conda writes, and the places listed below it;
  - under `strict` with an SSH host or a host port, "no route except the proxy" adds what was opened for the session;
  - hosts added to the allowlist are not said to be `--allow`'s, nor an open network `AGENT_SANDBOX_NET`'s, as the file may have said it; with no allowlist in force no added host is listed;
  - with no network no SSH host is called reachable, and under `--ssh-unrestricted` SSH is not called constrained, or absent;
  - an allowlist of one host is "1 host", and one of none no longer breaks the line;
  - under `native` the allowlist, the trust store and other sessions' files are not said to be out of sight;
  - other projects are said to be visible where the role has your store of them, or a copy of it, and not where the profile has no channel for them; a `[share-memory]` line is named where there is a memory to read;
  - a conda environment with no conda beside it is said to be that.
- **The start text is valid JSON whatever the project's directory is called (T123).** With a control character in its name, or a byte that is no UTF-8, it was not, and what the agent was told then was the agent's to say.
- **A briefing that cannot be written refuses the launch (T123),** in one line that names the file and the reason. The launch went on, and its session was told nothing.
- **A profile's `profile_briefing_args` runs before asb's own files are in the briefing's directory (T123),** as the launch writes them once it has decided its mounts. A hook that reads one of them there finds none, and one that writes a file of such a name
  has the launch refused; the agent finds them all inside, as before.
- **A role is told that its purpose changed by the launch that starts, and not by one that is refused (T123).** A launch that noticed the change and was then refused, at a link that waited for your review, say, said "the session is told" and used the
  notice up. The line may stand later among a launch's lines than it did. An `--exec` and a turn of `--summarize` leave the notice for the role's next session; they used it up too, and that session was told nothing.
- **A role that is served is told when its login ends (T123),** within seven days of that and after it, and what you renew it with, as a session at a terminal is. Under `--serve` it was told neither.
- **The host that the briefing names for a push to `origin` is none for a path (T123)** that reads like an SSH address, as `a/x@h:c`, which git takes for a directory.
- **A channel whose `sandbox:` source has nothing there is given an empty place, read-only, for that launch (T124);** at `copy` and `seed-only` a role that has a store of its own there keeps it. `--check` says
  which, and so does the launch, for most of them with `--verbose`. No store is made for it, so a `seed-only` one is seeded once the other role has one. A path that a line declares is skipped, and under `--preset native` no channel is moved.
- **A sandbox starts where a channel or a line has its place below an empty one (T124),** as `memory` has it below `projects`. With a `read-only` channel of which the host has nothing it did not.
- **What renews an agent's login is its profile's `[agent] login-renew` alone (T123)** in the briefing too, as it was for `--list` and `--status`; a variable of the profile's script no longer says it.
- **A profile whose `[agent] base` is, holds or lies in a place that no sandbox is given is refused by every line that uses the profile (T125),** `--install`, `--login`, `--roles`, `--check` and `--preset none` among them, and by where a symbolic link leads, not by the name alone. The sentence names the place.
  Only a launch looked at that before, so `--check` said that a launch would apply such a file. Where no agent is named it is none of those that asb can run, as any profile that is broken: `--check` passes over it, says why, and ends with 0, where it ended with 1 for a base refused by its name;
  `--delete`, `--reset`, `--summarize` and `--login` go by the others, and take the only other one also where the refused one is the default that you set. `--set-default-agent` does not take it.
  `--status` and `--shutdown` go on, and with no agent named they now take a profile whose file is refused, but for its `command`, where it is the one that is set or the only one.
- **What a profile says as code, with nothing made, it says in a module of Python, `profile.py` beside its own file (T125);** docs/profiles.md has its names. A `profile.sh` is not asked for it any more: `profile_slug`, `profile_telemetry_hosts`, `profile_check_notes`,
  `profile_trust_notes` and `profile_route` are `slug`, `TELEMETRY`, `notes`, `reviewed` and `runs`, and a channel's `filter:NAME` names a view of `VIEWS`, and no function of bash: one that names none refuses the launch in one line. A module that cannot be loaded, or a function of its that fails, refuses the line in one sentence; for the
  default agent a profile whose module is no Python is a broken one. `--status` and `--shutdown` ask the module nothing, so they no longer say that a profile gave no usable slug.
- **What a launch makes and shows for a profile, its module says too (T125):** `launch()` and `other_account()` of `profile.py` take the place of `profile_prepare` and `profile_account_switched`, of `profile_ro_binds` and of `profile_config_binds`, and a variable is its own file's to pass, set or refuse, in `[env]`. A
  `profile.sh` that has one of them still is refused, by a line that says where each goes. Read-write, a profile gives the agent's state directory, `[agent] base`, and what its channels are. docs/profiles.md has the functions.
- **`asb --check --profile sshd` says what a launch would refuse (T125):** no agent port or several, a file of keys that is not there, a wrong `home`, no `sshd` on the host. It said that a launch would apply the policy.
- **The file that `[sshd] authorized-keys` names is read through no symbolic link but the user's own (T125):** one in your home itself, above it or directly in `~/.config`, `~/.local`, `~/.local/share` or `~/.local/state`, in a secret store as `~/.ssh`, or in a directory of the system's. Any other on its way refuses the launch, one in `~/.config/agent-sandbox` too, in a
  line that names the link: name where it leads, and approve the change.
- **What an `sshd` launch makes for the role is made once nobody is left to be asked (T125),** so a launch that is refused at the review leaves nothing of it; its files are the account's alone to read. A file that cannot be written, and an `ssh-keygen` that fails, are said with why. A second launch of a running role is refused
  by what is so: the role is running, and sshd is started only with it; it said that an sshd runs, of a role that `--exec` started too. With `home = project` taken out of the policy, the `passwd` of an earlier launch stays in the role's own directory, where nothing reads it.
- **A profile's bind of the role's own directory is not refused for a symbolic link on the way to asb's state directory (T125).** An `sshd` role did not start where `~/.local` is a link and `state` in it a second one.
- **`--check` shows the config file's true source where `CLAUDE_CONFIG_DIR` is set (T125);** at `read-write` it named `~/.claude.json`. Any profile's path below a base that its variable moved has its source there, whatever the file's `outside:` says.
- **A role's config file that cannot be reset on another account is said in one line, with why (T125);** the reason stood in a line of its own, with no name before it. It is written in place, by one opening through no link.
- **What a session of the agent is started with, its profile's module says (T125):** `session()` of `profile.py` takes the place of `profile_session_args`, `profile_briefing_args`, `profile_effort_args`, `profile_auto_compact_args`, `profile_start_args` and
  `profile_before_join`. A `profile.sh` that still has one is refused at a launch, in a line that names it. Claude Code is given the same words and the same settings as before, but for the lines below.
- **Your own `--settings FILE` is read through no symbolic link but your own (T125),** by the rule of `[sshd] authorized-keys` above: one in your home itself, above it or directly in `~/.config`, `~/.local`, `~/.local/share` or `~/.local/state`, in a secret store, or in a directory of the system's. Any other on its way refuses the launch or the
  join, in a line that names the link. So do a pipe of your shell's, `--settings <(...)`, and a file by a descriptor, `/dev/stdin`: give the file by its path, or the JSON itself. `asb --check` says it too of a `--settings` in the command that `.agent-sandbox` gives a role.
- **A prompt of your own behind `--settings FILE` is run (T125)** for a role that has a `[briefing] start` text and no `effort` level: `asb --role R claude --settings FILE "fix the bug"` lost it to asb's `--add-dir`, which takes several values and is now the first of asb's words. The role's own first turn is then not asked; `/start` gives it.
- **asb takes `--settings` as Claude Code does (T125):** the word behind it is its value, a `--` too; an empty one is none, and the session has asb's hooks, which it lacked with nothing said; and `~NAME/s.json` is a path in the project.
- **A `--settings` that cannot be merged is said in one line, with why (T125);** the reason stood in a line of its own, with no name before it.
- **`claude --background` is a session in the background to asb, as `--bg` is (T125),** and a `--bg` behind a `--` is another command's word, `claude mcp add x -- cmd --bg` say, and records nothing as trusted.
- **A role's `.claude.json` that is no object of JSON, one that was cut short say, is left as it is (T125),** and `could not record workspace trust` is said. It was replaced by one with the trust alone, so that the role's login, onboarding and MCP servers were gone.
- **Of several lines of `[claude] state-background` the last decides (T125),** also where its value is none that asb knows, which is then off, as is said.
- **A session that joins a role whose briefing is off says that the `[permissions]` rules are not passed to the agent (T125),** as a launch does. An `--exec`, which runs no agent, does not say it any more.
- **A level that a role has by default is not said to be lacking under a profile that takes none (T125),** at every launch of an `sshd` role say. One that a line of the file gives is. No sentence on a level names a function of the profile's any more, nor does the review.
- **A file of the session's own that cannot be written refuses the launch or the join (T125),** in a line that names it. It went on without the hooks that give the briefing.
- **What is recorded as trusted in a role's config file is said before the sandbox starts (T125),** and not behind it; and a join that the `sshd` profile refuses, before the line that it joins.
- **The claude profile names a project as Claude Code does, whatever the locale and the characters of its path (T125).** The name hung on the locale of the shell that asb was called in, and it was never Claude Code's for a character that Claude Code counts as two, an emoji say, nor for a name cut at 200 characters of a path that has any character that is not ASCII: a
  role's conversations and memory were then not in the stores of its channels. In such a project a role starts with new ones; what it had stays in its `projects` store. A path of ASCII characters has the name that it had.
- **A role is briefed from its purpose file and addenda as that launch read them to judge them (T107),** and what is on record to tell a later session that its purpose
  has changed is of the same text. `--status` goes by that one reading too: when asb's Python cannot say what `.agent-sandbox` says, it says nothing of a change.
- **`install.sh` asks the installed asb whether the host has a conda, once asb's Python environment is there (T111),** so it finds the one that a launch finds. The question of which conda sandboxes use has a section of its own, after
  that environment's; a dry run on a host that has no such environment yet does not say what it would ask. A base that a launch passes over is said to be here too.
- **`install.sh`'s Agents section asks the installed asb (T108),** so what it reports is what a launch finds; it had rules of its own. It runs no profile's
  script any more. What a user sees change:
  - an install of an agent that a launch would refuse, its binary gone or `current` naming no version, is `not installed`; it was `ok`, or behind the pin. And it is not
    said to be offered at the first launch, where only one that is not there at all is;
  - an entry of `PATH` that is not an absolute path is passed over, as a launch does;
  - a profile whose own `agent-sandbox` file is refused (`by-name-only` with another value than `yes`, a relative `command`) is reported so. One whose script is not bash is too;
    one whose script is bash and fails as it loads is not told apart here: its launch ends there, with what the script says and its status;
  - an agent named by an absolute path is said to ship with its profile only where it does, and one that is not there is said not to be;
  - a default agent that cannot be read is said to be so, where none was said to be set;
  - the last notes name the line that runs an agent whose command has another name than its profile, `asb --profile NAME`;
  - with `--dry-run`, and no Python environment of asb's or one that would be rebuilt, one line says that the agents are reported once it is built.
- **`asb --roles`, and the host's side of its session, run in Python (T106).** What a user sees change:
  - **the host's side goes by the asb and the profiles that the session was opened with,** over an install too. A profile that
    changes under a session, its `account-paths` or `account-expiry`, was read again at each restart; the next `asb --roles` takes it now;
  - where `.asb/coord/to`, or a directory above it in the project, is a link, the host's side does not start, and `--roles`
    says so. It took markers through one: a restart that failed was taken again every second, `--shutdown` with it;
  - a session that is closed and opened again at once has one host's side. The first one's took the new session for its own, by the
    name, and with two of them one restart marker could end a role twice;
  - a marker for an account whose name has a letter that is not ASCII is taken;
  - a role whose profile's own `agent-sandbox` file is refused opens nothing, and that is said first; its pane was opened, and refused;
  - an `--account` that is none is said before a profile that cannot resume, or an agent that is not there;
  - the project's file is read in the text that you approved: a change that comes after your yes opens nothing;
  - a pane's last screen is in the log as text alone, and each line of the log says what was done: a reset whose marker could
    not be removed said "no reset", though its keys were typed;
  - the reason is said where the host's side cannot start;
  - a word with a blank is quoted `'a b'` in a pane's line, where it was `a\ b`; `--verbose` no longer lists the project's roles
    apart, which the last line names.
- **`--status` and `--delete` of a role run in Python (T106).** What a user sees change:
  - the command lines of the processes in the sandbox, and what the agent says of its background sessions,
    are printed as text alone: a character that does not print is left out, and one that is not ASCII too where the
    locale is not UTF-8. A line break in a command line is a blank;
  - a process in the sandbox that calls itself `bwrap` is listed: the sandbox's own two are left out by their PIDs, and no longer
    by that name;
  - an account whose name has a letter that is not ASCII is shown, in every locale;
  - `--status` says nothing of a role when asb's Python fails: only what Python said, with status 1.
    `--shutdown` ends the role as before;
  - `--status` exits 0 for a role that runs, whatever the command that lists the background sessions exits with;
  - `--delete` of a role whose directory, or one above it in the state directory, is a symbolic link is refused, where it
    changed the modes of what the link leads to and removed the link;
  - `--login` beside one that runs is refused with "something still runs in the login's role", as it may be the daemon that an
    earlier login left;
  - what `--delete` cannot remove is said in one line, with the path and the reason; and where asb cannot tell whether the
    role is running, that is said, and its stores are left.
- **`asb --list` and `--list-all` run in Python (T106).** What a user sees change:
  - what an agent wrote is printed as text alone, a project's path that comes from the agent's own history
    with it: a character that does not print is left out, and one that is not ASCII too where the locale is
    not UTF-8;
  - a conversation, a history or a record that is odd is passed over, and the other roles are listed: a line
    of a transcript that was no record as expected ended the list with a traceback, and a FIFO there kept it waiting.
    A transcript that is a symbolic link is not read;
  - a role that runs is listed with the account and the version that it runs on, where the last launch's
    record was shown;
  - an account whose name has a letter that is not ASCII is shown;
  - a project whose roles are under two profiles is one block, and what was active at the same time goes by
    name, in every locale;
  - a directory in the state directory that no launch can have made is not listed: under a profile whose name is
    none, or with a name that is no role's;
  - the project's `.agent-sandbox` is not read, so nothing is said of it.
- **A role's name is of ASCII letters and digits in every locale (T106),** with `.`, `_` and `-` after the first, 200
  characters at most. A name such as `é1` was a role's under some locales and refused under others; it is refused.
- **`--apply` and `--init` know the project's running roles in every locale (T106).** In a project whose path is not ASCII, with a
  `LANG` that the host has no locale of, `--apply` did not say which roles run and keep their policy until they are ended, or
  named another project's; and `--init` named this project's roles as another's.
- **`asb --install` runs in Python (T105).** What a user sees change:
  - "is now the current version" is said only where it is: a directory left at
    `install/current.new` took the place of `current`, and no launch could run;
  - **a tarball (`[agent] install = tar PATH`) is read by asb's own Python, not by the host's `tar`:**
    plain, gzip, bzip2, xz, lzma, and zstd where that Python is 3.14 or newer. Another format, lzip or
    compress say, is refused, naming these. A version that is installed is not touched;
  - every member of it is judged before one is written, and three shapes more are refused: a name
    that comes twice, a member below a link or a file of the tarball's own, and a hard link to a
    symlink of its own;
  - a directory of a version can be read, written and entered by its owner, whatever the tarball says: one of
    mode 555 in it is 755 on disk;
  - a tarball with a symlink that leads through itself (`m -> m/e/d/m`) is refused at once: `--install`
    never ended on one;
  - a failure that a tool said in its own words is a line of asb's, with the path and the
    reason: a directory that cannot be made or written, a full disk, no `curl`;
  - the resolver's answer is taken only as the one line that it is to be: no tab before, after or
    twice between its fields. A size such as `08` is a number;
  - a Ctrl-C ends `asb` by the signal wherever it comes, a TERM and a HUP too, with nothing said;
  - a profile whose own `agent-sandbox` file is refused is refused here too, as at every launch of
    it; and one of the message's two forms, "is a symlink" or "is not a directory", is said of
    a level of the state directory that asb does not install through.
- **`asb --login`, and the check of an account's directory, run in Python (T105).** What a user sees change:
  - **a login that is refused leaves nothing.** A dot-file in the scratch project, or a login that runs
    already, was found after the account's directory was made: a launch on it then ran with no login;
  - the scratch project is a directory of its own: a symlink there is refused, where it was followed and
    the login ran with what it led to as its project;
  - "has its login" is said of a file, or a symlink to one, and no longer of a symlink that leads nowhere or of a
    directory;
  - a symlink above an account's directory is named, by a launch too, where it said that the directory resolves
    elsewhere. One wording serves `--login` and a launch;
  - a Ctrl-C at the login reaches it even where asb was started with it ignored, from a script's
    background job say;
  - after a login its role's stores go, the account is spoken of, and a second login at once goes on. For the two seconds
    that an idle role is kept, bash said "profile_daemon_argv: unbound variable" instead: asb ended there with status 1,
    the stores stayed, and a second login was refused as one that runs already;
  - with a bubblewrap below 0.12.0 that is said first, before anything that is wrong with the line.
- **The default agent and `--set-default-agent` run in Python (T105).** What a user sees change:
  - "the default agent is now NAME" is said only where the file holds it. With a directory at
    `~/.config/agent-sandbox/default-agent` it was said, and nothing was set;
  - a `default-agent` that cannot be read is said, with the reason: it was taken for none;
  - **a broken profile is named with what was found of it,** `whose profile.sh is not bash` or `whose file is
    refused: ...`. One whose own file is refused was offered as one that asb can run, and every launch of
    it refused;
  - no profile's script is run to find this out: it is read with `bash -n`. A script that is bash, and
    fails as it runs, is found at the launch of its profile, as before.
- **Which file is the agent is Python's to say (T105).** What a user sees change:
  - **an entry of PATH that is not an absolute path (`.`, `bin`, `~/bin` unexpanded) is passed over** as asb looks
    for an agent on PATH, for a profile whose agent asb does not install. Such an entry is searched from the
    project's directory, so a file there could be taken for the agent. An empty entry was passed over already. Write
    the entry in full, or name the binary by its path;
  - **a profile's own `[agent] command` is a name or an absolute path,** `{profile}` in it the profile's directory. A
    profile that has a relative path there, or one under `~`, is refused, with what to write: a relative path is a file
    of whichever project asb is run in. A path that you type, or that a project's `.agent-sandbox` has, is as before;
  - an entry with a newline in it no longer hides those after it;
  - `install/current` with a newline after the version, and a version whose binary is a link out of
    its directory, are refused as not installed;
  - a profile whose command is empty says so, in place of "no '' on PATH to run";
  - an `asb` inside a sandbox that finds no agent names a line that works there.
- **A profile's name is a word of a to z, digits, `_` and `-`, and not `agent`, wherever asb lists or
  takes one (T105).** A directory `Foo` or `agent` in the profiles' directory was listed among those
  available, and no launch took it. The list is by code point, in every locale.
- **The review of a `.agent-sandbox` runs in Python, and asks less (T104).** What a user sees change:
  - **an approved file, unchanged, is not asked about:** `asb --trust` says so, with `--all` too. Only
    where the approved content was not kept does it ask, so that a yes keeps it. A script's first
    line of answers is still the file's, asked for or not, and approves no symbolic link;
  - **in a UTF-8 locale what prints is shown as it is:** `ö` shows as `ö`, in the file, a difference, a
    note and a path, where the file showed `M-CM-6`. In any other it shows as `M-CM-6`, in the review
    that `--init` runs too;
  - the notes come in the order of the file's lines, each with the roles and the section it is of. A
    port that is none has one note, not two; `hosts = public x` is a warning, as a launch does not
    take it; a `[connect]` line for `/` is refused in the review as at a launch;
  - a purpose file that is gone is named, and `--all` shows what the plain review shows and beside it
    all that this leaves out;
  - the file's part comes whole, its last line and the offer for git's exclude file too; then the
    questions about symbolic links;
  - which lines a difference shows as changed may be others than `diff` picked;
  - **statuses:** `asb --trust` and `--apply` exit 1, no longer 0, for a file that a launch refuses
    whatever the answer (a `[remote:<alias>]` written twice, an `[agent]` level that is none), and
    `asb --check` for what `--trust` refuses too: a symbolic link, a purpose file with a control
    character or one that cannot be read;
  - an approval no longer depends on the locale it was given in, and a `.agent-sandbox` that is a
    symbolic link to an approved text is refused as one that changed;
  - a full disk, or a store that cannot be written, leaves the approval as it was or gives it
    without its copy, and the line says which and what a launch will do.
  - **`asb --apply` says that an unapproved change stays in the file however its review ends,** a
    Ctrl-C at the question, a file that cannot be approved and a store that cannot be written among
    the ways, where it said so after a no alone; `--init`, where it adds a base to a file's sections,
    says the same;
  - `asb --setup-remote DEST` goes on where its section was approved and only the copy for the next
    review could not be kept, where it took the section out again; and it exits 2, the file not
    touched, where it refuses to write to it, a symbolic link say.
- **A letter in a `[remote:<alias>]` section is a to z in every locale (T104).** A `host`, an
  `account`, an `allow` host or a variable's name with a letter such as `é` was taken under
  some locales and refused under others. It is refused now, and the review says why.
- **A profile of your own declares in its dot-file, not in its script (T103).** The agent's
  command, that every launch has a proxy of its own, that a project's `[env] NAME = VALUE` is
  set, that the profile is chosen by `--profile` alone, and the keys a project's section may
  have are now `command`, `self-contained = yes`, `project-env-set = yes`, `by-name-only = yes`
  and `project-keys = KEY...` in `[agent]` of `profiles/NAME/agent-sandbox`. A `profile.sh`
  that still sets one is refused at a launch: "profile 'NAME': .../profile.sh sets
  profile_by_name_only, which its own dot-file says now: write 'by-name-only = yes' in [agent]
  of .../agent-sandbox, and take it out of the script". `--roles`, `--login`, `--list`,
  `--install` and the review no longer take a value from a profile's script: what they need of it
  is what its dot-file says ([docs/profiles.md](docs/profiles.md#the-profiles-dot-file)).
- **An `asb` inside a sandbox with no Python of asb's there runs what the line names, and
  does not read `.agent-sandbox` (T95).** That is a checkout of agent-sandbox in a role's
  project; an installed `asb` is not inside a sandbox, except under `native`, which has its
  Python too. `asb CMD` and `--exec` run the command and say that the file was not read, so
  its effort level is not applied. `--check`, `--trust`, a role verb and an `asb` with no
  command refuse there: they run on the host.
- **`asb --apply` writes `.agent-sandbox` as `--init` does, and refuses what is no file it can
  read (T95).** A write that fails is one line, with the system's reason: "PATH could not be
  written: Permission denied; nothing was written". A FIFO, a directory or a file that
  cannot be read, at `.agent-sandbox`, is refused with status 2 and left as it is; a FIFO was
  replaced by the new file, and a file that cannot be read was called a symbolic link. A
  section whose role glob has an extended pattern is refused before it is written.
  A NUL in the file is no longer dropped as a line is added: the review refuses the file.
- **`asb --init` writes `.agent-sandbox` through one open; a failure is the one line
  (T86).** Its write read the file, compared it with the path, and reopened it for
  writing through `/proc`, after checks of its own. A failure said the engine's words:
  "it is not writable (mode 444)", "became a symbolic link or another file", or a
  `mktemp:`, `mv:` or `cat:` line. Now one open for writing decides, and it never
  follows a link. Nothing there, or a link: a new file is written beside it and renamed
  into place. A regular file: written in place, after a private copy of the new text, so
  its inode and mode stay and a running sandbox's bind of it holds; a hard link is noted,
  as before. Anything else (a FIFO) is refused. A failure is the one handler's line: the
  file, the error, and "nothing was written" while the file is untouched, or "--init
  stopped partway" once the write has begun, after the note, as before, that the file may
  be half-written and where its text is kept. A file that can be written but not read is
  no longer refused by the write, but `--init`'s read refuses it first. `--trust` and
  `--setup-remote` keep the engine's own write, and its words, until it moves to Python.
- **`asb --init` quotes a word in its messages and `--apply` lines as Python's
  `shlex.quote` does, and shows a control character (T88).** The `--apply` lines put each
  header and line in `'...'`. The messages that name a path in a command (the
  half-written `.agent-sandbox`'s `cat COPY >FILE`, the hard link's `find`, a running
  role's `cd PROJECT && asb --role ...`) quoted it as bash's `printf %q`, with a
  backslash before each special character (`my\ proj`). Now a word the shell reads as it
  is stays bare (`--apply '[allow:gh-*]' .readthedocs.io`), and any other is quoted whole
  (`'my proj'`). A word with a control character in it (C0, DEL, C1, or a byte 0x80-0x9f
  that is no UTF-8) is written `$'...'` with each one made visible (`\n`, `\E`, `\x9b`),
  so the terminal shows it instead of acting on it, and the command still gives the word.
  The command name as typed is quoted too, in the `--apply` lines and the running role's
  command (it was bare).
- **`asb --init` reads a path's name and parent as Python's `pathlib` does (T88).** They
  were coreutils' `basename` and `dirname`. Three cases change. A model typed with a
  trailing `/.` (`--init ~/models/mine/.`) is recorded in `.asb/init.models` as `mine`,
  not `.`. A model whose `#@ clone` paths end in `/.` is cloned, where the clone failed.
  A project at `/` has no directory name: the default environment's refusal names `''`
  (was `'/'`).
  A model is named by its path made absolute against the directory you run `--init`
  in, as your shell names it (through a link too), so `./` and `x/..` name the
  directory they lead to: `--init ./` inside `~/models/mine` records `mine`, not `.`.
  A record written before, with `.` or `..` for such a model, still reads as that
  model's, and the next run that writes `.agent-sandbox` rewrites the line with its
  name.
- **`asb --init` splits a model's template words on any blank, as Python's `str.split`
  does, and drops a template line's edges (T88).** A model's `#@ clone = TREE GITDIR
  BRANCH` words and a section's role suffix were split as bash's `read` splits, on space,
  tab and newline only. A template line compared with the file's (the environment's
  lines) was squeezed as `tr -s` does, keeping one blank at each edge. Now a vertical
  tab, a carriage return or a Unicode space separates two words too, so a `#@ clone` line
  whose words one separates is cloned, where the clone failed. A template line's edges
  go, so one with a blank at its end still tells the environment's name from the file.
  Every shipped model reads the same.
- **`asb --init` orders what it lists by code point, not by the locale (T88).** The paths
  `.agent-sandbox` declares under `.asb/`, the running roles a refusal names, the names
  said for a clone's environment directory, the models looked at for old unsuffixed
  sections, and a model's scripts (written to `.asb/bin/`, said, and recorded in
  `.asb/init.sums`, whose new lines follow this order) were sorted as the shell's `sort`
  and glob sort in your locale. Now they are sorted by code point, whatever the locale:
  in en_US.UTF-8, `.asb/X` comes before `.asb/a`. The models are taken by their names:
  `a` before `a b`, which C and C.UTF-8 put the other way (the glob sorted the whole
  path).
  In C and C.UTF-8 nothing changes but a non-UTF-8 byte's place. The shipped models'
  list (`Shipped: ...`) keeps the shell's order, as the engine lists them.
- **Where several apply, `asb --init` names the first in the file's order or by instance
  number (T88).** Two models' role patterns that overlap are refused naming the file's
  first section that collides, not the alphabetically first. Of a clone's environment
  directories the file gives as `.`, `..` or `.git`, the lowest instance's is refused
  first, not the one bash's internal order of names gave (`implementer-2` before
  `implementer-1`), and so is the first of those `--env-dir` finds built at a name the
  file gives. The instances `--env-dir` renames are said by number for a role
  whose name has a dash too (`code-rev-2` before `code-rev-10`, which came first).

- **`asb --init` says a file-system error in one line, with what it left (T85).** An
  error no step had words for (a full disk, a permission, a file that went away) ended
  in a Python traceback. Now it is one line, exit 1: the file, the error, and either
  "nothing was written" or "--init stopped partway, and what it wrote is kept", with
  what to do. A traceback now means a bug.

- **`asb --init` refuses a file it renders from the model that it cannot read (T85).** A
  purpose file, prompt, start file or model script that is there but unreadable (mode
  000, say) passed as "changed since --init wrote it": kept, said so, exit 0, and a role's
  purpose file got the migration offer. That was not true: `--init` could not tell. Now
  the run is refused (exit 2) before anything is written, naming the file: make it
  readable, or remove it, and run `--init` again. Each such file is read once, before
  the run writes. A kept migration copy (`.asb/migrate/`) is `--init`'s own text, so an
  unreadable one is still replaced.

- **`asb --init MODEL --no-env` on a file holding an environment removes it, so a project's
  environment is renamed in two runs (T78).** It was refused (exit 1). Now `--no-env`
  leaves the file as a first `--init MODEL --no-env` writes it, and `--init MODEL --env
  OTHER` (or `--shared-env OTHER`) then adds OTHER's lines.
  - It removes the model's `[conda...]` sections, whole, and in its other sections each
    line keyed by the environment's prefix or one of its editable sources. Your lines
    in a removed section, and a line you changed, are said.
  - In the own kind, each Implementer's environment directory moves to
    `.asb/backup/implementer-N-TIME/env` first, so the next `--env OTHER` clones afresh.
    A failed move, or a backup directory that cannot be made, puts back the others and
    writes nothing. A running role whose sandbox holds that directory refuses the run:
    the Implementer's, or one that binds a directory above it, the roles model's
    Supervisor (`.asb/impl/ = read-only`) among them, so shut the Supervisor down too.
  - Nothing outside the project is touched: not the environment, nor, with
    `--shared-env`, another project's environment or its sources.
  - A section of your own naming an environment is left and said, with or without one
    to remove. In the model's sections, a line naming another built conda environment
    is left and said. A file-wide `[conda]` naming one still refuses `--no-env`.
  - `--env OTHER` on a file holding another environment is still refused; its message
    names the two runs.

- **`asb --init` without an environment writes none of its lines (T83(b), Q3).** It used
  to write them commented out: `# [conda:...]` sections and lines naming `ENVPATH`.
  - A later `--init --env NAME` (or `--shared-env`) adds them: the `[conda...]`
    sections the file lacks, at its end, and to each of the model's sections the file
    has, the environment's lines it lacks, said. Before, it uncommented them in place.
  - Only where the model's sections hold no environment yet: in a file that has it, a
    line a section lacks is named with an `--apply` line, as before, and nothing is
    written, so a line the user removed is not written back by a re-run.
  - A key the user gave another value is kept. A `prefix` naming another environment
    still refuses the run.
  - A file an older `--init` wrote without an environment keeps its commented-out
    copies: they hold no line back, and the run names them by line, stale, for the user
    to remove.
  - `--init` no longer reads a commented-out header as a section, so a lowered count
    leaves those copies as the comments they are.
  - The `--env-dir` rename is an edit of the instances' items. A commented-out line
    naming the old directory is left as it is.

- **`asb --init` writes `.agent-sandbox` once per run, in its own layout (T83, A.4).**
  - Its edits are composed as one document and written once: new sections, removed
    instances, completed environment lines, the `--env-dir` rename, and `--no-env`'s
    record.
  - The layout: a section's lines indented by a tab, a blank line between sections,
    one kind of line end, and a final newline.
  - The first such write converts the whole file. It says how many lines differ in
    layout only, and `asb --trust` shows the file changed, once. No item's text and no
    order of lines changes.
  - A run that changes nothing writes nothing.
  - The base `--init` records beside the environment's prefix (`base = X`) is part of
    that one write too: the review then runs once after it, as before.
  - **Changed since the read:** the write is refused, with nothing written, when
    `.agent-sandbox` changed while `--init` ran: the file is read again just before
    the write and compared byte for byte. The re-reads before each of the old four
    writes are gone.
  - **The marks go:** `--init` writes no `# ---- written by` / `added by asb --init
    MODEL ----` lines. Each section it adds starts with `@owner = MODEL`, which the
    approval removes. Its first write fills `.asb/init.models` from an older file's
    marks, then removes them, and says how many.
  - **By name:** a lowered count removes an instance's sections wherever they stand,
    not only in a model's marked region, with the user's lines in them. The run names
    those lines, per section ("with [S] went the line --init did not write there,
    yours: ..."). A user's comments after a removed section stay. The
    environment's commented-out lines are completed in the sections the model owns,
    whether or not a mark names it.

- **`asb --init` keeps a record of the models it has run in a project, `.asb/init.models`
  (T81):** a line per model, its name and its role patterns. A run that writes
  `.agent-sandbox` writes it last. Until the `# ---- added by asb --init MODEL ----` lines
  go, the record is filled from them, so an existing project gets its record at its next
  run that writes. With it, a model is told its own sections by their names, not by
  those lines: a numbered role's instances are its active sections anywhere in the file,
  and a commented-out header no longer counts. Two models with one role pattern are still
  refused, now before any environment is read: `--init` of a model whose patterns meet
  another's says nothing of an environment first. A model whose patterns meet a model's
  the record names is refused even with none of that model's sections left; the message
  says to remove its line from `.asb/init.models` if the model is gone. A model's patterns
  include its `#@own` setup role with `--shared-env` too. The file's composition is
  checked first, so its refusal comes before an environment's or a template's. Like
  `.asb/init.sums`, the record is the working copy's: `.asb/` is not committed, so a
  project cloned elsewhere has none.

- **A project's first `asb --init` without `--env` gives the roles an environment (T77):**
  `--env <project>-dev --conda-base sandbox`, this project's own under agent-sandbox's conda
  root, made empty for the setup role to build, where it wrote the environment's lines
  commented out before. The name is the project directory's, each run of characters an
  environment's name or the dot-file cannot carry made one `-` (`my project` gives
  `my-project-dev`; a name with nothing left is refused, saying to give `--env`). The run
  says the default it took, and how to choose another: `--env NAME`, or **`--no-env`**,
  which keeps the behaviour before (and is refused beside `--env`, `--shared-env` or
  `--conda-base`), and sticks: it records the project's choice at the file's end as
  `[conda]` `prefix = -`, which a launch reads as no environment and a later `--init`
  without `--env`, of any model, as a sign; a later `--env NAME` removes it. On a file that
  names an environment `--no-env` is refused, exit 1, as `--env` with another one is. An asb
  older than this reads the record otherwise: its `--init` refuses the file (its detector of
  an old `--init`'s unsuffixed blocks reads `[conda] prefix = -` as one), and its launch
  takes `-` as an environment's path in the project. It applies only when nothing this project's user specified gives or
  names an environment or a conda base -- `--env`, `--shared-env`, `--conda-base`,
  `AGENT_SANDBOX_CONDA_BASE`, a `[conda]` section in the file; install.sh's answer,
  `~/.config/agent-sandbox/conda`, is the machine's and no sign -- to a model with a setup role
  that builds it (roles, github; not market), and on the model's first run in the file: a
  re-run keeps what the file says. A file, a link or a non-empty directory that is no
  environment at the default's prefix refuses the run, exit 2, nothing written.
- **`asb --init` warns of what looks like a mistake typed into `.agent-sandbox`, by line,
  and goes on.** A line that begins with `[` and is no header (`[conda:x-1`, an unclosed
  header, or `[conda]x`, text after its `]`: an item of the section above, which a
  `[permissions]` or `[connect]` section takes silently), an item above every header (a
  launch ignores it), an `@owner` line where it is no directive (above every header, or
  under `[]`), and a second `@owner` in one section are each said, `warning —
  .agent-sandbox, line N: ...`; the run is not refused, since a launch reads the file the
  same way and the review is where it is approved. A file `--init` wrote itself has none.
- **A line of `.agent-sandbox`, a purpose file or an addendum may end in CRLF (#534).**
  A carriage return directly before the newline, as a Windows editor saves a line, mixed
  with LF or not, is accepted at the review and at a launch, where every carriage return
  was refused until now: it can hide nothing, and the line is read as its LF twin -- the
  same review, `--check` and launch (measured on the files `--init` writes for each
  shipped model, and the example). The review shows it as one `^M` at the line's end. A
  carriage return anywhere else -- inside a line, two before the newline, one at the end
  of the file with no newline after it -- is refused, as every other control character
  is. So a `.agent-sandbox` saved with CRLF line ends, refused until now, is accepted.
  `asb --init` reads such a file as its LF twin: its own `# ---- written by asb --init
  MODEL ----` lines, which a re-run, a count raised or lowered and another model need,
  and the environment's lines an `--env` completes.

- **What asb writes into `.agent-sandbox` keeps one kind of line end (#534).** When the
  text `asb --apply`, `asb --init` or `asb --setup-remote` saves has a CRLF line end
  anywhere, every line of it ends in CRLF, the lines it added included; otherwise it is
  saved as it is, and a new file is LF. So asb never makes a file with mixed line ends,
  and `--apply` on a CRLF file no longer adds LF lines to it; the first write to a file
  whose line ends are mixed makes them one kind, and the review shows those lines as
  changed. The approval's removal of `@owner` lines is not such a writer: it keeps every
  other byte, line ends included.

- **`asb --init` records the conda base it resolved the environment under; `--init
  --conda-base host|sandbox` chooses it.** `AGENT_SANDBOX_CONDA_BASE=sandbox asb --init
  roles --env NAME` resolved NAME under agent-sandbox's conda root but wrote no `[conda]
  base`, so every later launch, without the variable, took the next base in the chain
  (`~/.config/agent-sandbox/conda`, say: `host`), and the roles launched under another
  base than their environment's. Now, whenever `--init` resolves a bare name, or is
  given a base (the flag, or the variable), it writes `base = X` beside the
  environment's prefix in each of the model's `[conda...]` sections, says where X came
  from, and refuses (exit 2, nothing written) a flag and a variable that disagree, a
  base line for the model's roles with the other base (it never changes one), and an
  environment under the other base's `envs/`. An existing project mends itself with
  `asb --init MODEL --conda-base X`: the lines are added through `--apply`'s code and
  `--trust`'s review, in the same run. The variable no longer overrides a file's `base`
  line during `--init` (that is refused now), and the two-bases refusal advises making
  the base lines agree, not setting the variable; it now also reads a later instance's
  own section (`[conda:implementer-2] base = host`), which it missed (#432), and so does
  the refusal of a given base. "Next, yours:" names the Implementers
  left without an environment that is not built yet, and the `asb --init MODEL` that
  clones it once the setup role has built it; the setup role's report ends with that
  step, and that re-run, taking the environment from the file, clones it with the conda
  of the base the file records.
- **Every role's purpose text carries the rule "Claims: verify, never assume."** A claim
  about the user's host, setup or install is checked before a role states it or acts on
  it, and what a role cannot check is said as a condition, never as a fact; a verified
  claim is marked "(verified: what was run or read)", and an unmarked one, another
  role's or an artefact's, is its author's, not a fact. The Supervisor keeps the mark
  when it presents a claim to you. The same paragraph is in all 11 purpose files of the
  roles, github and market models, `AGENTS.md` rule 4 says the same for this
  repository's maintainers, and [roles.md](docs/roles.md) lists it as section 1's
  fourth rule. An existing project takes the new text when `asb --init MODEL` is re-run
  for its model (`roles`, `github`, `market`): a purpose file `--init` wrote and nobody
  changed takes the model's current text, and one you changed is kept, and `--init` says
  so. Checked in a test project made from the previous models, then `--init roles`
  re-run with these: the five unchanged purpose files were updated and carry the
  paragraph, the one changed by hand was kept and named. The updated files need
  `asb --trust` again, as any change to a purpose file does; a running role takes the
  new text at its next relaunch.

- **asb's Python runs from asb's own environment; after this update, run `install.sh`
  once (#504).** Until you do, every `asb` refuses, naming it: run `./install.sh` (with
  `--dev` if that is how asb is installed) right after updating, and
  `asb --setup-remote ALIAS` again for each remote host. All of the engine's Python
  (the join into a role's sandbox, the `copy` mode's sync, the claude profile's
  `profile.py`, the role listings: 1,492 lines) ran on the host's `python3`; it now runs
  from a conda-forge environment of asb's own, Python 3.13 or newer, under
  `~/.local/share/agent-sandbox/python-env`, which `install.sh` builds with its own
  micromamba, reuses while it is whole and new enough, and rebuilds aside when it is not.
  A host needs no Python. `asb` checks the environment at its start and refuses when it
  is missing, fails its integrity check, or is older than the engine needs, saying which
  and naming `install.sh` ([updating.md](docs/updating.md)); the help and `--version`
  need none, and an `asb` inside a sandbox does not check. The join now imports
  everything it needs before it enters the sandbox: under Python 3.15 its PATH search
  imported a module there, and every join of a command found on PATH failed with a
  traceback. An older `proxy-venv` (a venv of the host's `python3`) is replaced by
  `proxy-env` and removed once the proxy runs from it. `profiles/` may run a helper with
  `_as_python` ([profiles.md](docs/profiles.md)).

- **The engine's coverage is counted over every line of it (#504).** kcov's default bash
  parser lost its place at a quoted command substitution spanning lines and counted
  nothing until it found it again: 7,590 of the engine's 23,195 lines, 43 of them in
  `agent_sandbox()`. `scripts/coverage.sh` now runs kcov with its basic parser, which
  counts about 13,800, less the 742 lines of heredoc bodies that the report leaves out.
  So the coverage percentage moves, and the old one is not comparable with it.
  `COVERAGE_KCOV_PARSER=kcov` gives the old parser.

- **The engine is regrouped by module (#504, Stage 2).** `agent-sandbox` is one file in
  16 sections, one per module of `scripts/engine-modules.tsv`, each opened by a
  `# ===== MODULE NAME` banner; whole functions and glue blocks moved, nothing in them
  changed, and nothing a launch does changes (`scripts/engine-regroup-check.py` proves
  it). `scripts/check.sh` fails on a function outside its module's section
  (`engine-size.py --check-sections`), and caps the five shellcheck checks that read the
  file in order at what the new order gave them (`scripts/shellcheck-ceiling.py`), rather
  than turning them off.

- **The `agent_sandbox` package is tested with pytest and measured (#504, Stage 2).** Its
  tests are in `tests/python/`, and `scripts/check.sh` runs them, as CI's check job does
  (`environment.yml` adds pytest, for development only). `scripts/coverage.sh package` runs
  them under coverage.py, and the merged report, now `coverage-out/python-coverage.xml`
  (it was `components-coverage.xml`), has the package beside the components, from those
  runs and the engine's. A test fails when a feature module of the package imports
  another's, or `core` or the data types import a feature.

- **`asb --init` runs in Python (#504, Stage 3a).** The engine parses `--init`'s flags as
  before and hands them to the `agent_sandbox` package, whose `init` modules do the rest: the
  template, the environment, the plan of changes, the checks before any write, the writes
  and what is left to you. Nothing you see changes: every message, its order and every file
  it writes are as before (`scripts/oracle/` compared every `--init` the tests run with the
  engine's before, whole), but for one line: bash's own error for a running sandbox's
  missing `keeper/policy` record (`agent-sandbox: line N: ...: No such file or
  directory`), which is not said any more. A rule another module still owns in bash (the
  conda base, a prefix's length, `--apply` and the review, whether a keeper runs) is asked
  of the engine, through an internal verb a sandbox refuses. A first `--init roles` takes
  about 60 ms where it took about a second.

- **A message that asks for no work wakes nobody, and a quiet wake says what it was.**
  In a round, the Supervisor woke for a `done N` that only said "noted", one that
  recorded your answer, and a role's progress note in the middle of its turn, and each
  such wake ended with a bare `ok`. Now:
  - **`FYI:`** begins a message that asks the role for no work: a ruling passed on for
    awareness, your answer for the record, a fact the role should know. The role answers
    it with `ack N` alone, records it where it belongs if it needs recording, and writes
    no `done N` and no closing line; the Supervisor's watcher skips the `ack`. The
    Supervisor folds such news into the next message that asks for work where it can,
    and sends an `FYI:` alone only when it cannot wait.
  - **A role's cursor** is the highest N with every message up to it finished, and
    never moves back. Before, each `done N` wrote its own N, so a message finished while
    an earlier one was in hand moved the cursor past the earlier one, and that one's
    `done` moved it back: the later message was read again, and a fresh start in between
    skipped the unfinished one. An `FYI:`, which arrives during a Task, made that the
    usual case.
  - **Mid-turn**, a role writes to its messages only when it is blocked or asks
    something; routine progress waits for its `done N`.
  - **A wake with nothing for you** ends with one short line, what the wake was and
    where the round stands, instead of `ok`.

  Measured with Claude Code 2.1.321 and a stub API playing the Supervisor, over the
  replayed round of the entry below with those three quiet wakes added: 24 wakes, now
  20; the quiet ones 4, now none; 68 tool calls, now 60; 96 rows in its pane, now 80.
  The replay shows the mechanism (the watcher drops `ack` lines), not that the models
  follow the texts: the Supervisor counts its quiet wakes over the next round. The texts
  reach each role at its next relaunch after `asb --init roles`.

- **The Supervisor wakes less, and a wake with nothing for you costs two calls.** Of
  29 wakes in a round, about 6 needed nothing -- its own context level, a role's launch
  line, a progress note -- and each cost 3-4 tool calls: the read, the summary line,
  the re-arm. Now:
  - **`inbox-wait -f -1 -d SECS`** polls SECS more times after the poll that printed
    the first line, printing and saving as before, then ends, so one end carries a
    burst: two roles reporting together, a role's several appends. 0, the default, is
    no window; `-d` without `-f -1` is refused.
  - **`inbox-wait -n FILE TEXT`**, in any form, writes TEXT as FILE's one line, by a
    rename from a file beside it (a symbolic link is replaced, never written through),
    before the first poll, and when a watcher already runs. A newline in TEXT becomes
    a space. A write that fails is said on stderr and the watch goes on; FILE among
    the FILEs or STATE is refused.
  - **The Supervisor's watch** passes `-d 2`; drops a role's `launched on ...` line,
    except while an account move it wrote waits for one; no longer watches its own
    `context.level`, which changes only in its own turns, and reads it with the
    watcher's output in one call; and carries its summary line on the re-arm (`-n`).
    Measured with Claude Code 2.1.321 and a stub API playing the Supervisor, over a
    replayed round (22 `done N`, 3 launch lines, 2 changes of its own level, a progress
    note): 26 wakes, now 21; the quiet ones 6 at 3 calls, now 1 at 2; 98 tool calls,
    now 62. Bursts with appends a second apart: 8 wakes, now 4.

- **The Supervisor's watcher says nothing while nothing happens.** Under `Monitor`, its
  stream ended every 30 minutes, the tool's cap, and each end put about 5 rows in the
  Supervisor's pane -- the end, the re-arm, a reply -- about 240 a day of nothing, in
  the pane you read for decisions. Now:
  - **`inbox-wait -f -1`** is the stream that ends after the first poll that printed a
    line: that poll's lines, STATE saved, exit 0. A poll whose changes were all dropped
    (`-i`, blank lines) does not end it. The lock is the stream's: a second run says a
    watcher already runs and exits 0. `-1` without `-f` is refused.
  - **Every form of `inbox-wait` with `-s STATE`** -- the one-shot form every other role
    runs, `-f` and `-f -1` -- now saves its baseline before the first poll, and refuses
    (exit 2) before it reports anything when that save fails. A STATE that cannot be
    written (a full disk) then ends each run at its start; before, a one-shot run named
    the same change again at once, a loop of wakes. At exit 1, or killed, STATE holds
    the baseline the run started from, not the file as it was.
  - **The Supervisor runs it as a background Bash command**, which has no time limit,
    reads its lines from the output file at each end, and arms it again in the same
    reply as the work -- only after an end that carries a line: not on "a watcher
    already runs" (one survives a `/clear`), and not on a "stopped" notice, since the
    start text arms it. A failure is armed again once; then the Supervisor tells you it
    cannot watch, and arms it no more, not even at the Stop hook's refusal, until you
    say it is fixed. A wake with nothing for you ends with one short word, after the
    summary line says what happened; one that needs you is said in its own words, never
    the raw line. With no background command, an agent runs the stream (`-f`, no `-1`)
    under a tool that takes each line as an event. `Monitor` and the one-shot form leave
    the Supervisor's watch.
  - **`[serve:supervisor]`** has `watch = .agent-sandbox`, as `[serve:gate]` has its
    inbox: the Stop hook refuses once a Supervisor turn that ends with no watcher
    running. A turn you interrupt, or one an API error ends, runs no Stop hook: the
    Supervisor is then deaf until its next turn, whose end the hook refuses, and what
    changed meanwhile comes at that re-arm's first poll. Its `.reset` and `.restart`
    waits run in the foreground. `asb --init roles` writes the section, and adds it to a
    file written before.
  - **Every role whose watcher the Stop hook enforces at a terminal** -- the Gate, the
    Planners, the Implementers, the Reviewers -- gets the same bound: a watcher that
    refuses at its start is armed again once; if that one refuses too, the role tells
    the Supervisor in its messages that it cannot watch, and arms it no more, not even
    at the Stop hook's refusal, until told it is fixed. Before, each failing run woke
    the role, and the re-arm (or the hook's refusal) started it again: a loop of turns.
  - Measured with Claude Code 2.1.321 and a stub API: in a quiet hour, no row and no
    model request; for 16 changes, 5 of them `ack`s, 11 wakes and 44 rows, as under
    `Monitor`.

- **`asb --trust` shows what is new to be trusted, and says plainly that the rest
  stands** (#491). After a small change to an approved `.agent-sandbox`, the review
  behind `--trust`, `--apply`, a launch's question and `--check` printed every note on
  the whole file and one line per unchanged purpose file. What you decided was buried
  in what you had approved before. Measured on an `asb --init roles` project with
  `[permissions:planner-*] Read` added, the review went from 85 lines to 18. Now:
  - **The notes are made twice**, for the approved content and for the file now, and
    compared by their text as a multiset. The review shows the new ones (`new —`), then
    the approved ones the file no longer gives, under `no longer in force (approved
    before, not in the file now):` (`no longer —`). It ends with
    `N notes as in your approval, not shown; asb --trust --all shows the whole review.`
  - **Each `[allow]` and `[deny]` host is a note,** for the roles it is for, so an added
    or removed host reads as `new` or `no longer`. A `[deny]` that would take a
    profile's own host says that a launch under that profile leaves it out.
  - **A refusal (`refused —`) or a warning (`warning —`)** is always shown, new or not:
    an engine newer than the approval may refuse what it accepted. A warning is a line
    that is ignored or unusable as written.
  - **Unchanged purpose files and addenda** are one line,
    `approved, unchanged: NAMES (N files)`; so is the dot-file, when only they changed.
  - **An approved file, unchanged,** is `this exact content is already approved` and the
    count: 2 lines where there were 305.
  - **With nothing to compare with** (no approval, an earlier engine's that kept no
    content, or inside a sandbox, where none is recorded), the whole review prints,
    after a line that says which.
  - **`--all`** (with `--trust`, `--check` or `--apply`) prints the whole review.
  - **At a terminal** each kind has a colour, beside its word: red, yellow, green, cyan,
    and dim for the count. There is no colour through a pipe, or with `NO_COLOR` set
    to a value.

- **The Supervisor watches with one stream, and its progress goes to the status line.**
  Claude Code's own notices filled the Supervisor's pane, the one you read for
  decisions. Each wake of its one-shot watcher showed a completion and a re-arm, and
  every role's `ack N` was a wake it never acted on. Now:
  - **`inbox-wait -f`** keeps polling and prints one line per changed file per poll:
    `PATH: LINE`, the last line appended, or `PATH changed`. Blank lines, and appended
    lines matching `-i PATTERN`, are dropped, and an append of nothing else is no event.
    Control characters are escaped, and a line is cut at 160 bytes. STATE is written
    after the lines, and an flock keeps one stream per STATE, so arming again is safe: a
    second stream says a watcher already runs, with its pid, and exits 0. A planned end
    (`-t`) exits 0. The one-shot form is unchanged.
  - **The Supervisor runs it under `Monitor`** with `-i '^ack [0-9]+$'`, and arms it
    again only when the stream ends. Without such a tool, it keeps the one-shot form.
    Measured with Claude Code 2.1.321 and a stub API, for 16 changes, 5 of them
    `ack`s: Claude Code's notices went from 32 to 11, and the wakes from 16 to 11.
  - **The claude profile's status line shows the session's summary line** after the
    state, in every role's pane. It is sanitized and cut to the bar's width. The
    Supervisor writes its progress there, with the shell in the same reply as the work
    and in a call of its own, and keeps the chat for what needs you. A report that ends
    a step with nothing for you -- the Reviewer's acceptance routed, a green run's
    notice, a restart that went through, a relayed round, a rescue save -- goes there
    too. Since the stream skips `ack` lines, the Supervisor looks for a role's `ack`
    after a send, and says in the chat when none came within a minute.
  - The other roles' watchers are unchanged.

- **`[agent] context-plan` defaults to 85 % of the stop, not 60 % (#456).** At 60 %
  the planning level came far too early: in use, saving what mattered worked with only
  2 % of the context left. The engine's default for a role with a context file and no
  line, and the roles model's `[agent:...]` sections, now say `85%`. An existing
  `context-plan` line is the user's: `asb --init roles` keeps it and offers no new one.
  `context-rescue` stays 25000.

- **A role keeps its throwaway work in `.asb/scratch/<task>/` and clears it once the
  Task has landed.** In this project `asb --trust` and `--apply` took about 40 s of CPU
  before the approval prompt. The trust review's link scan (#401) walked about 10,000
  symbolic links in an Implementer's clone, most of them a 38 GB coverage report left
  in a worktree inside it. The roles model's purpose files said where each role's
  scratch is, but not what goes there or when it is cleared. Now:
  - **The Implementer and the Reviewer** put worktrees, copies of a tree, mutants and
    measurement and coverage outputs in `.asb/scratch/<task>/`, never in their tree or
    a directory the roles share. Once the Task has landed they delete that directory
    (the Implementer prunes its worktrees), keep only what an open Task still needs,
    and say what they kept. A Reviewer's probes for another role stay in its Review
    directory.
  - **The Planner** keeps a measurement a Task cites in its directory, and its
    throwaway runs in `.asb/scratch/<task>/`, deleted the same way.
  - **The Supervisor** adds a line to the message that opens the Implementer's and the
    Reviewer's next Task, once the step's run is green: clear the landed Task's scratch.
  - **docs/roles.md** says so, and why: the scan walks every directory a role binds
    from the host, its clone included, but not `.asb/scratch/`, a role's own store.
    Clearing the scratch frees the disk; it does not speed the review.

- **The Supervisor hands a revision loop that is not converging to the Planner, and a
  Review settles facts before prose** (#459). Under the relay, findings and revisions
  went back and forth "until the Reviewer accepts or the Implementer objects", and
  nothing said what to do when neither happened: in another project the Reviewer found
  something new in every round, the document under review grew to about three times
  its size, and the user stopped the loop by hand. The roles model's purpose files now
  say:
  - **The Supervisor** reports, with each relayed message, the Reviewer's open findings
    by kind (factual and prose), whether they are new or follow-ups to the last fix,
    and how much the change (its diff against `main`) and the Handoff grew. On a sign
    that the loop is not converging -- new factual findings in a third revision or
    later, steady growth of the change, factual findings drifting into finer detail,
    prose findings still arriving after more than two prose rounds; a guide, not a
    counter -- it stops relaying and proposes a message to the Planner, asked about as
    any is. It asks the Planner to rule only for a reason: that, a change of the Task's
    scope, a conflict with the plan or a ruling, a disagreement, an open choice, or a
    request for a ruling. That one rule replaces the red run's "the Planner rules only
    when the Implementer or the Reviewer asks". An Objection still goes to the user,
    who decides it; with it the Supervisor proposes asking the Planner to rule on the
    point in dispute.
  - **The Planner** finds why a loop handed to it is stuck, revises or narrows the plan
    with what "done" means made concrete, and the loop resumes or the Task is split.
  - **The Reviewer** settles the facts first; prose findings, marked `(prose)`, come in
    the last revision or a few at most, none while a factual one is open, and name what
    is wrong, not more to add. **The Implementer** settles the facts first and changes
    what each finding names and no more.

  docs/roles.md (sections 2 to 5, and section 9's walk-through) says the same. A
  project's own copies change when `asb --init roles` is run again (a purpose file
  edited since it was written is kept, and said).
- **The Markdown prose is re-flowed to 88 columns**, with no wording change. The github
  model's purpose files (gh-setup, gh-review, gh-fix) change in layout only, so a
  project's next `asb --init github` rewrites its copies and asks for `--trust` once
  (the review shows a whitespace-only diff).
- **gh-review's stand-in marker is never posted** (#391): the lead paragraph of a
  comment it drafts in the user's voice is marked as a stand-in (`[Stand-in for you to
  rewrite]`) in the copy shown to the user only. On the user's approval the role removes
  the marker itself and posts the paragraph as approved; a body still carrying it is
  never posted, and told to post text the user has not approved as shown, it asks about
  the stand-in first. The pre-posting check now includes "no stand-in marker in the
  body". A role had posted a review with the marker still in it.
- **The briefing says where a command handed to the user runs** (#391): every command a
  session hands the user says whether it runs in this session (typed at its prompt
  behind the agent's shell escape, where it has one -- claude: `!` -- inside the
  sandbox, with inside paths) or on the host (the user's shell, with the host paths the
  briefing lists), and none names paths that exist only on the other side. A gh-review
  role had handed `! gh pr review N --body-file .asb/scratch/review-N.md`, which fails
  pasted into a host shell, where `.asb/scratch/` is the role's private store. In
  `briefing.md`'s handing section and the short SessionStart briefing.
- **`NO_PROXY` is `127.0.0.1,localhost` inside** (#6), in the `proxy` and `strict`
  modes, where it was empty: a client that honours the proxy variables dials loopback
  directly, since the proxy refuses it (codex's TUI's own MCP server failed its
  handshake with the proxy's 502). In `proxy` mode those clients now reach the host's
  loopback services, as a raw socket already could.

- **The policy's signatures and sync time are in the policy channel** (#355):
  `policy-limits.json.signature.json`, `policy-limits.json.signature-iat.json`,
  `remote-settings.json.signature.json`, `remote-settings.json.signature-iat.json` and
  `remote-settings.json.synced-at`, which Claude Code rewrites together with the bodies
  at a refetch, are seeded with them under `inherit` and the role's own under `isolated`
  (starting empty; there is no template for a signature). Before, they were your native
  files in every sandbox, so a role's bodies sat beside your signatures and its refetch
  wrote its signatures into your base. `asb --check` no longer lists them as
  unclassified.
- **install.sh builds the proxy's environment with its own micromamba**, from
  conda-forge, as it builds the tools env, and no longer with the host's conda or a venv
  from the host's python: a host needs neither conda nor `python3-venv`. Found at #335's
  live step: an install as a dedicated account with no conda on its PATH and a system
  python 3.12 without `ensurepip` stopped at the proxy with `no way to run mitmproxy`.
  The micromamba is now fetched before the proxy step. A working `proxy-env` or
  `proxy-venv` an earlier run made is kept; a broken one is recreated, now with
  micromamba, and a create that fails stops the install with micromamba's last line and
  its log.
- **The github model's fixer pushes over HTTPS, as you, with your gh login; SSH is for
  ghstack.** The model's file already gave fixers `[net:gh-fix-*] git = allow` and
  `[connect:gh-*] gh = read-only`, so a fixer could push over HTTPS with no opt-in, yet
  its purpose file said to push over SSH or stop and ask for `[ssh:gh-fix-*]`: some
  fixers pushed over HTTPS, others stopped. `gh-fix` now pushes to the HTTPS URL of the
  remote the fork rule picks, whatever its scheme, with `gh auth git-credential` as
  git's credential helper, and says once when that remote is SSH. `[ssh:gh-fix-*]
  github.com` stays a reviewed opt-in, for ghstack, which pushes through `origin` as it
  is. Measured 2026-10-25 on a private scratch repository: with `git = allow` and the
  gh login, an HTTPS push from inside the sandbox created the branch (no SSH agent
  inside); with `git = fetch` the proxy refused it, HTTP 403.
- **gh-setup ends with a readiness check, recorded under `## Readiness` in
  `.asb/setup.md`**, which gh-review, gh-triage and gh-fix read at start: a current `gh`
  (`gh pr checks --json`; else re-run `install.sh` on the host), the user's gh login,
  the fixers' push path (fork or direct, the HTTPS URL; for a ghstack project the two
  `--apply` lines), and, when the build used CUDA, the missing `/dev/nvidia-uvm` after a
  host reboot (`nvidia-smi` lists the GPUs, CUDA says "unknown error"; on the host
  `nvidia-modprobe -u -c 0`, then the role's restart). It fixes what is in its reach and
  names the host-side command for the rest, so an issue is found before a role trips on
  it.
- **A gh-review, gh-triage or gh-fix instance re-syncs its layer when `main` moved under
  it; nothing is deleted or reset after a pull.** The github model's docs said to delete
  or reset every live instance after `main` moved on the host, since their
  copy-on-write layers lie over the old tree: impractical with many instances. Measured
  2026-10-25 on a scratch repository: a fixer's next launch after `main` moved had its
  branch checked out with its commit, `main` at the host's new commit, and the host's
  changes showing through as changes it did not make; `git reset --hard` to the branch,
  removing the untracked files `main` tracks, and a rebase put its commit on the new
  `main`. The three purpose files now say so in step 1: a fixer rebases its branch, a
  reviewer without one re-applies the PR's diff on `main`, a triager resets to `main`,
  and each rebuilds. The rebase is `git rebase --fork-point main`: when the host
  rewrote `main`'s history, a plain `git rebase main` replayed the rewritten-away commit
  too and conflicted, while `--fork-point` (the host's reflog of `main` shows through)
  replayed only the fixer's commit. Such a branch keeps its old base only as long as the
  host's reflog does (30 days by default, `gc.reflogExpireUnreachable`; an expired
  reflog plus `git gc --prune=now` broke one), so an unpublished fixer is launched or
  published within that window. An instance running while `main` moves -- including
  one that exited within its keeper's two-second grace -- is shut down first
  (`asb --role R --shutdown claude`): a lower tree changing under a mounted overlay is
  undefined, and a session joined in the grace kept seeing the old `main`. The four
  purpose files (gh-setup's too) also say once that `main` is the project's default
  branch, `master` where that is its name.
- **The status line's `ASKS YOU` and `NEEDS YOU` are blue, and `ASKS YOU` looks at the
  reply's last three lines** (the red bar was found ugly; and a Supervisor that asked
  for the user's yes in prose above a quoted message ending "Report done 22." showed no
  question). `needs you` stays bold; with `[claude] state-background = on` both tint
  `#202840` instead of `#402020`. The question may end any of the last three lines,
  not counting blank lines, quotes (`>`, `▎`) and fenced code. The roles model's
  purpose files make the question the last line: the Supervisor ends the reply that
  shows a message with `Send it?`, and every other role's file says "When you stop for
  the user's word, your last line is the question."
- **The status line says `RUNNING` when a background command of the role's own is still
  going; `WAITING` is the watcher alone** (a Reviewer whose CUDA suite ran in the
  background, beside its inbox watcher, ended a turn and its bar read `WAITING`, as if
  it waited for the Supervisor, while it was at work and would wake when the suite
  ended). After a reply, and after `ASKS YOU`, the state is `running` (yellow, as
  `working`) when the `Stop` input's `background_tasks` holds a task whose command does
  not name `inbox-wait` -- or, without that field, Claude Code runs a Bash tool wrapper
  other than the watcher's; then `waiting`, then `idle`. With `[claude]
  state-background = on`, `running` tints like `working`.
- **The roles model's Gate watches its inbox like every other role, and the Supervisor
  watches the Gate's messages**. In a live roles project the Gate's status bar read
  `IDLE` at start and stayed so after it had pushed: it had no watcher, its terminal
  being opened only on its turn. And the Supervisor never heard the Gate's reports: its
  watcher ran over every role's messages "but the Gate and yourself", so
  `.asb/coord/gate/messages.md` was not watched. The Gate now arms `inbox-wait` at start
  and after each wake, its terminal stays open, and `--init` writes it a `[briefing]
  start` file and a `[serve:gate]` with `watch` alone, so the Stop hook keeps its
  watcher armed; the Supervisor's watcher includes the Gate's messages, and a stale
  `alive` gets the Gate's launch line as any role's. The role with the outward
  credentials is now always running. The engine takes a `[serve:ROLE]` with `watch`
  alone as a watch only: the review and `--check` say so, and `--serve` refuses the
  role ("its [serve] names no prompt"); `prompt` is required for `--serve` only. (And
  a turn cut short -- an Implementer's ended with "API Error: Connection lost
  mid-response", then "I'll carry on unless you want something else", and its Task sat
  idle until the user typed "carry on" -- is now resumed at the next wake or prompt
  without asking: the Planner's, Implementer's, Reviewer's and Gate's purpose files say
  so.)
- **The roles model's closing line comes with the `done N` write, never before**. An
  Implementer ended a reply with "done; in my file; S has it" while its suite still ran
  and its Handoff was unwritten, so nothing had reached the Supervisor. The Planner's,
  Implementer's, Reviewer's and Gate's purpose files now say the line once, in the reply
  that appends `done N`, and a reply with work pending ends by naming what is pending
  and what follows.
- **The roles model's Reviewer puts what another role must run in its Review
  directory** -- a probe, a reproduction, a measurement script -- named in the Review,
  never in its scratch, which no other role can read; the Implementer runs it from
  `.asb/review/<reviewer>/` instead of rewriting it from its description. (A Reviewer
  asked the Implementer to run a probe from its private `.asb/scratch/`; the Implementer
  could not read it and rewrote it from the Review, and the Reviewer then asked for its
  own to be run as well.)
- **`[ssh]` stands alone from `[net] git`** (#293). `git = fetch` and `git = refuse`
  no longer refuse `--ssh` or drop the file's `[ssh]` hosts: they govern git over
  HTTPS, what the proxy can see, and `[ssh]` governs hosts, which the broker enforces.
  This widens: a role under `git = fetch` (or `retrieve-only`) with an `[ssh]` host now
  reaches it, and can push over SSH to a remote there where the account allows. The
  `--trust` review, `--check` and the briefing say so per host; `--check`'s `git
  transport` lines drop ", and --ssh", and the briefing's "this role's [net] git closes
  SSH" is gone. What the key may do on a host is the remote's rule: `authorized_keys`
  (a forced command, `restrict`) or an account without push rights
  ([ssh.md](docs/ssh.md#what-the-key-may-do-on-a-host)).
- **The status line is a bar across the terminal, and tells "asks you" from "waiting"**
  (#287). A Supervisor that had asked "Send it?" and a Reviewer idle with its watcher
  armed both showed `waiting`, and the one-word tag was easy to miss across six
  terminals. After a reply the state is now `ASKS YOU` (red) when the reply's last line
  ends with a question, `WAITING` (green) when a watcher runs in the session -- a
  process named `inbox-wait` -- and `IDLE` (grey) otherwise; a session that starts
  with no watcher is `IDLE`. The line is one row in reverse video of the state's
  colour, the role in bold and the state in capitals, padded to the terminal's width
  (Claude Code shows `COLUMNS` less 4 of it). With `[claude] state-background = on`,
  `asks you` tints like `needs you`, and `idle` resets like `waiting`.
- **The roles model's Supervisor watches `.agent-sandbox`**. A change made with
  `asb --apply` while the roles ran reached none of them -- a running role keeps the
  policy its launch started with -- and nobody told them or the user. The Supervisor's
  watcher now names `.agent-sandbox` first; on a change it reads which sections changed
  (`[x:ROLE]` one role, a pattern every role it matches, an unsuffixed section all),
  tells each affected role to finish its step, record its state and say ready, and gives
  the user the relaunch, one line per role: exit the session (`asb --role R --shutdown`
  for a served one), then the launch line with `--continue`. The new policy applies only
  to a launch that starts fresh, not to a join of one still running.
- **The roles model's watchers are background waits, not Monitors** (#288): every role
  runs `.asb/bin/inbox-wait` with the Bash tool in the background and runs it again
  after each wake, so nothing expires -- a Supervisor with a Monitor per role got three
  expiry notices and three re-arms every 30 minutes; an interactive session puts no time
  limit on a background command (measured with Claude Code 2.1.300: 13.6 minutes idle
  with no notice, the reply 5 s after the write).
  `inbox-wait [-t SECS] [-a ALIVE] FILE...` takes several files and prints the one that
  changed, so the Supervisor runs one over every role's `messages.md`; the old
  `FILE [SECS [ALIVE]]` form is refused. `Bash(tail:*)` leaves the roles'
  `[permissions]`: no purpose file runs `tail` any more.
- **The roles model's Planner and Supervisor are told when a Task is done and when a
  merge may be proposed**: the Reviewer accepted the Handoff, the Implementer resolved
  every finding, the Planner confirmed the step, the user accepted; not at the Planner's
  own ruling, and not bundled with a message still waiting for its answer; and the
  Supervisor re-runs the suite after a merge only when `main` moved since the branch's
  base, watches CI after the Gate's push without holding the round, and the Gate
  reports the run's URL and stops (seen on a live project: a Planner declared a step
  ready for merge while the review was in progress, and a Supervisor proposed the merge
  before the Planner's confirmation and the user's acceptance).
- **`retrieve-only` admits git's fetch where `[net] git` permits one** (#280): the
  `git-upload-pack` advertisement and endpoint pass under `git = fetch` or
  `git = allow`, so a retrieve-only role can `git clone`, `git fetch` and
  `pip install git+https://...`; `git-receive-pack` stays refused whatever `git` says,
  and `git = refuse` refuses both as before. This widens what `retrieve-only` lets
  through, on purpose: a fetch reads, as a GraphQL query does. The roles model keeps
  `git = refuse` in its common block; a role that needs a repository gets
  `asb --apply '[net:ROLE]' 'git = fetch'` instead of `retrieve-only = off`.
- **The roles model's Supervisor publishes nothing** (#274): its `[net:supervisor]` and
  `[ssh:supervisor]` sections are gone, so it runs under the common block's
  `retrieve-only = on` and `git = refuse` like every other role; it still merges into
  `main` and builds there. Publishing is the Gate's, and `[ssh:supervisor]`'s opt-in is
  `[ssh:gate]`'s. A file an earlier `--init` wrote keeps its sections: remove its
  `[net:supervisor]` sections and `[ssh:supervisor]`, and run `--init` again, which
  writes the common block's `[net:supervisor]`, the inboxes and the Gate's sections; the
  Supervisor's inbox directory is then
  `asb --apply '[connect:supervisor]' '.asb/coord/to/ = read-write'`.
- **CI has one gate job, `ci-ok`**, which needs every job that must pass (`check`, the
  unit shards, `integration`, `e2e`; not coverage, and not the allowed-to-fail
  `e2e-real-systemd` experiment) and fails unless each of them
  succeeded, a failed, cancelled or skipped one included. The ruleset on `main` is to
  require that one check, so renaming a job or adding a matrix entry no longer leaves a
  PR waiting for a check that never runs. A new job goes in `ci-ok`'s `needs`;
  `tests/unit/ci-workflow.bats` fails when one is missing. Coverage stays informational.
- **CI runs every bwrap job on bubblewrap 0.12.0** (`integration` and `e2e` on 22.04,
  24.04 and 26.04, `e2e-real-systemd`, coverage's integration shards), where it ran each
  release's own (0.6.1, 0.9.0, 0.11.1). A composite action, `.github/actions/bwrap`,
  installs the package `./install.sh --rebuild-bwrap` builds from Ubuntu's 0.12.0-1
  source, kept in the Actions cache per release and architecture under a key of the
  pinned source (version, sums) and install.sh's `rebuild_bwrap` function: a job installs
  it in seconds, and builds it (about a minute) when its key has no entry -- a change's
  first run, `main`'s first run after a merge (a PR's entries are visible to that PR
  alone), a change to the pins or the recipe, or after GitHub evicts the entry (7 days
  unused, or the 10 GB limit). A cached package that does not install, is not this
  release's build, or cannot run a sandbox is built over in the same job, which names
  the `gh cache delete` that drops the entry. Where a release's apt offers 0.12.0 or
  newer, the action installs that instead. The tests that skip where bwrap has no
  `--overlay` now run on 22.04 and 24.04 too. The `e2e` job checks the dry run of
  `--rebuild-bwrap` on the distribution's bubblewrap (the plan, or apt's package where it
  is new enough) and again after the action (nothing to rebuild).
- **CI's coverage stage runs the unit tests as six shards, where it ran four (#462).**
  At four, its jobs took 7 to 13.7 minutes. The plain `unit` job stays at four.
  - **`tests/shard-times.tsv` is now a fit, not a mean.** `scripts/shard-times.sh` fits
    log seconds = the job's factor + the file's weight over every run it is given, so
    a runner's speed no longer carries into the table. On CI, a job's files ran at
    its own factor, 0.77 to 1.34 of the usual speed, each within about 10%.
  - **`scripts/shard-times.sh --factors`** prints each job's factor, and its seconds
    with the factor taken out: a shard's balance, whatever runner it got.
  - **The table's header names the runs** it was fitted on.

### Fixed

- **A prompt history with a line that is no UTF-8 no longer stops a launch that seeds a role from it (T125).** The launch ended in a Python traceback; such a line is left out, as any that is no record. A line of the history is seeded as it is, a carriage return at its end included, and a line feed alone ends one.
- **`--status` and `--shutdown` of a role that does not run say so, status 0, whatever became of `.agent-sandbox` (T107).** With the file changed since its approval,
  or missing, they were refused with the words of a launch, status 1. They say that the file is not approved and not needed.
- **A role's purpose file that is gone stops no line that briefs nobody (T107).** A running role is shut down, looked at and joined, also where the file has a control character;
  and once `.agent-sandbox` is approved without the file, `--delete` and `--reset` do their work. All were refused with the words of a launch, and a role that ran could not be ended.
- **The offer to keep `.agent-sandbox` out of git works below the repository's top (T104):** the line
  added names the file by its path from there, where `/.agent-sandbox` ignored nothing. It is a line
  of its own also after a last line with no newline, and a missing `info` directory is made.
- **An approval is not forgotten while its file is back (T104).** With the question to forget open and
  `.agent-sandbox` there again, a yes said that launches use the defaults; it says now that the file
  is there, and changes nothing.
- **`--account` takes the names that `.agent-sandbox` takes (T103).** A letter of any alphabet
  may be in one, in every locale; the option took ASCII alone. And `--agent` with a Unicode
  blank in it is refused in every locale, as with any other blank: it is one word.
- **A refusal of a profile's own file no longer names `agent` for the profile (T103).** For a
  `{base}` with no `[agent] base`, or a slug the profile cannot give, it said
  `profile 'agent'`, whatever the profile. A file refused for the role glob of one of its
  sections stopped the launch and said nothing; it names the profile and the line now, and
  says why, and so does a `[preset:...]` line that names no channel in a file
  that has none. And a base whose path has a `&` in it is taken, where bash 5.2 and later
  refused the profile.
- **`asb --init`, run again, no longer takes a section of your own for one of its own.** A
  file with your own `[net]` and `mode = strict` in it took a model's sections at the first
  `--init`, and every later one, of any model, refused it: the block was "written by an
  earlier --init" and to be removed, which would have taken `strict` from the roles that are
  not the model's. A model that `.asb/init.models` records has had its sections per role
  from the start, so an unsuffixed one is yours, and is left. In a file with no record
  `--init` cannot tell, and still refuses; it now says so, and what to do in either case.
- **A launch reads `.agent-sandbox` the same in every locale (T95).** The file is read by asb's
  Python now, not by bash. In the C locale a Unicode blank at a line's edge was text, and in
  C.UTF-8 an account's name with a letter outside ASCII was refused; both are taken in every
  locale. The name of a variable, a remote or a channel is ASCII in every one. And a `~` in
  `[share-memory]` or `[conda] pkgs` is the right path when the home's own path has a `&`.
- **`asb --init` reads a Unicode blank in `.agent-sandbox` as a launch does (T95).** A launch
  in a UTF-8 locale takes U+3000, the ideographic space, and fourteen other blanks as it takes a
  space: at a line's edge, and inside a section's name or a key. `--init` read them as text, so a
  header or a line with one beside it was another to it than to the launch. Now they are blanks
  to it in every locale. A no-break space is text, to both, as it was.
- **`install.sh` says why its check of the proxy got no answer (T93).** Whatever went
  wrong it said "no answer through the proxy", to check the service, and that
  api.github.com is in `allowlist.txt`. Where a DNS filter or a local proxy answers the
  name with a local address, all three were beside the point: the proxy runs and has the
  name, and refuses the address, by its own rule. Now it names the address and says so.
  It also tells apart a name that is not in `allowlist.txt`, a probe session the proxy
  did not know, a lookup or a connection that failed, and no answer in 15 s, from a proxy
  that does not run or is still trying. And where the check of a client with no session
  token gets no answer, it no longer says "SECURITY: ... can be bypassed", but that it
  shows nothing.
  What the proxy lets through is unchanged, and so is how the install ends.

- **A role with a start text no longer stops at Claude Code's "Adding a new directory:
  /run/agent-sandbox" at every launch (T91).** Since 2.1.326 Claude Code asks whether you
  trust each directory given with `--add-dir`, with "No, exit" selected, and a Yes holds
  for that session alone. asb passes its own briefing directory so, for `/start`, in
  every interactive session of a role with a `[briefing] start`: each such launch and
  join stopped there. Now a launch or join that passes it records that directory, and no
  other, as trusted in the role's own config file (`own`, `seed-only`, `copy` or
  `copy-on-write`) when it is not there, in any role, and says it once: `recorded asb's
  briefing directory, /run/agent-sandbox, as trusted by Claude Code in role 'R' (it holds
  /start)`. A directory you add yourself is still asked about. Under `config =
  read-write` or `--preset native` the file is your own: nothing is written, and Claude
  Code asks (`docs/config.md`, under `start`, gives the entry to add by hand).

- **`asb --init` with its output or error stream closed, or the error stream open for
  reading only, runs as with them open (T85).** When such a stream reached its Python
  closed (`bash agent-sandbox --init ... >&-`), it ended in a traceback, status 1, and
  wrote nothing; with stderr closed it ended at 1, saying nothing. With `2>&-`, bash 5.3
  leaves the engine's own script on fd 2, read-only, and it ended at 120. Now each such
  stream is opened on `/dev/null` first, for each of the package's verbs: what is said
  there goes nowhere, and the run writes what it writes, with its status. The package's
  self-check and its usage line do the same. (An `env` that opens `/dev/null` on a closed
  stream itself, as uutils' does, hid this when the engine was run by its `#!` line.)

- **`asb --init` with a model file it cannot read stops before it writes anything
  (T85).** A model's purpose, prompt or start file, or one of its scripts, that was
  there but unreadable ended the run (exit 1) where that file was written, after
  `.agent-sandbox` and the files before it. The model's texts are now read before the
  first write.

- **`asb --init --shared-env OTHER` on a file holding no environment writes the editable
  sources' lines (T84).** After a first `--init MODEL --no-env`, it added the
  environment's other lines but named each `SRC/ = read-only` line (one per source of
  OTHER's editable installs) with an `--apply` line, where a first `--init MODEL
  --shared-env OTHER` writes them. It now writes them too, where the model's sections hold
  no environment yet, and its message says `for --shared-env OTHER`, not `for --env`.

- **`asb --init` refuses a model whose paths leave the project, or give two targets one
  path, before it writes anything (#522).** A model is data a user may write, and its
  template names the paths `--init` writes: the purpose files, the serve prompts, the
  starts, a glob role's `file =`, a clone's tree and history (`#@ clone`), the inboxes
  (`#@ inbox`), a clone role's environment prefix. One with a `..` was written outside the
  project, and an absolute one inside it (`PROJ//ABS`); and a numbered role's per-instance
  file written without `{role}` or `{n}` in its path was one file for every instance,
  which a re-run then said "kept ... changed since --init wrote it" of twice. Now each
  such path is refused, exit 1, nothing written, naming the path and where the model gives
  it: `model 'M' writes outside the project: implementer-1's clone (#@ clone TREE) is
  ../x/1/, which has a '..' component`, or `model 'M' gives two targets one path,
  .asb/serve/implementer.md: implementer-1's per-turn prompt ([serve:...] prompt) and
  implementer-2's ...; a numbered role's per-instance file needs {role} or {n} in its
  path`. An environment's prefix outside a clone is the environment's own, and may be
  absolute. No shipped model has such a path. A clone's environment directory that
  `.agent-sandbox` gives as `.`, `..` or `.git` is refused as the file's, exit 2, as
  `--env-dir` refuses one: correct its lines, or rename them with `--env-dir NAME`.
- **`asb --init` refuses an `.agent-sandbox` it cannot read with the reason, and one
  that is no regular file as such, before it plans anything (#523, part 3).** It read
  the file once per reader, each in its own way: a file it could not read (mode 000,
  say) was reported by a tool's line (`awk: fatal: cannot open file ...`, `sed: can't
  read ...`) or called a symbolic link (".agent-sandbox became a symbolic link while
  --init ran"), and a directory there was refused only by the write (`mv: cannot
  overwrite directory ...`, exit 1). Now `--init` reads it once, at its start, through one
  descriptor (no link followed, a FIFO never waited on) and refuses, exit 2, nothing
  written: `.agent-sandbox could not be read: Permission denied`, or `.agent-sandbox is
  not a regular file (it is a directory)` (a FIFO, a device). A link is refused as before.
  Everything it reads of the file before it writes is that one text, but for the
  environment's commented-out lines, which it reads again where it completes them, until
  those go.
- **`asb --init` refuses an `.agent-sandbox` with a control character, as the review and
  a launch do, before it writes.** A file with a NUL, an ESC or a carriage return that is
  not directly before a newline was re-run over, exit 0, and given its sections, and the
  review and every launch then refused it. Now `--init` asks the engine's rule of the text
  it read and stops with its message (`.agent-sandbox contains control characters ...`),
  exit 2, nothing written. A CRLF file is accepted, as everywhere (#534).
- **`asb --trust` refuses a purpose file or an addendum with a control character, as a
  launch does, and the message names the file (#534).** A purpose file a `[briefing]`
  names, or its addendum, with a control character in it -- a NUL, an ESC, a carriage
  return a launch refuses -- was shown through `cat -v` and approved, and every launch of
  a role it briefs then refused, saying that `.agent-sandbox` contained control
  characters: that file was clean, and approving again changed nothing. Now the review
  holds each purpose file and addendum to the dot-file's rule, refuses one that breaks
  it before it is shown, records nothing, and exits 1; and the message, at the review
  and at a launch, names the file by its path: `purpose file PATH contains control
  characters ...`, `addendum PATH ...`, or `.agent-sandbox ...`. It says what is allowed:
  a carriage return only at a line's end, directly before the newline.

- **`asb --init` finds an old `--init`'s unsuffixed block in a CRLF `.agent-sandbox`
  too (#523).** An `--init` from before the role-suffixed sections wrote a model's common
  block (`[net]`, `[connect]`, ...) unsuffixed, where it reaches every role of every
  model, and `--init` refuses such a file, naming the block to remove. Its detector read
  `[net]` with a carriage return after it, as a Windows editor saves a line, as no
  header, so a CRLF file was not refused and `--init` added the model's sections beside
  the block. Now a CRLF line is read as its LF twin there, and the file is refused as
  the LF one is, with the same message.

- **A NUL byte in `.agent-sandbox` or a purpose file is a control character, refused like
  the others.** The check read the file's control characters back through a command
  substitution, which drops a NUL, so a file holding one passed it, and bash's parser,
  which drops it too, read `[brie<NUL>fing]` as `[briefing]` while the approval's digest
  read the bytes and found no `[briefing]`: the purpose file was outside the approval.
  Now the review and a launch refuse such a dot-file, and a launch a purpose file with
  one, with the message any control character gets.

- **The briefing no longer calls a role's purpose file read-only.** "Your role" said
  "From PATH, read-only here:" and the `SessionStart` hook "(read-only here)". That was
  false under `--preset native` with no `[connect]` line for the file, where the file
  is not bound (the agent can write it on the host, as it can the rest of the project),
  and under a declared `copy-on-write`, which binds a writable copy. Both now name the
  file with no claim. docs/config.md says how the file is bound in each case.

- **`asb --trust` approved the purpose files as they were at the yes, not as the review
  showed them (#527, T70).** A purpose file a `[briefing]` names, or its addendum, edited
  while the question waited -- a line appended, measured -- was approved unseen, and a
  launch then ran with it. Now each is read once as the review begins, the review shows
  those copies, and the yes records them. When one has changed by the yes, or one
  appeared or is gone (the section's glob matching more or fewer), nothing is recorded,
  the file is named, and the exit status is 1: review it again. One that cannot be read
  is refused with the reason, never taken as empty. A signal while it asks (a ^C) removes
  the review's copies, as every other ending does. A `[briefing]` header written with
  whitespace inside its brackets (`[ briefing ]`), which the parser reads as
  `[briefing]`, left its purpose files out of the approval: an edit to one was not a
  change. They are in it now, so such a file is to be approved again.

- **`asb --trust` approved the dot-file as it was at the yes, not as the review showed it
  (part of #527, T69).** A line written into `.agent-sandbox` while the question waited
  -- an `[allow]` host appended, measured -- was approved unseen. Now the file is read
  once as the review begins, and a yes when it has changed since records nothing, says
  so, and exits 1: review it again. What is recorded is the text checked. A
  `.agent-sandbox` that is a symbolic link, which `--trust` approved and every launch
  then refused, is now refused at the review ("is a symbolic link, and asb approves only
  a regular file"), and one it cannot read says why ("could not be read: Permission
  denied").

- **The roles model's environment sync failed on every Implementer's environment.** The
  Implementer's and the Supervisor's purpose texts said to run `micromamba env update -y
  -p PREFIX -f environment.yml --prune` at every start (or after a merge), under
  agent-sandbox's own micromamba. micromamba's `--prune` takes every request in an
  environment's history as explicit and removes those the file does not name, even one
  a package the file names needs. `asb --init` makes each Implementer's environment with
  `micromamba create --clone`, whose history requests every package, so the solve failed
  on every clone ("Could not solve for environment specs") and changed nothing. It also
  failed on the dev environment, where packages installed into it by hand include ones
  a package the file names needs (kcov's build dependencies openssl and libcurl, which
  git needs). The micromamba command is now the same without
  `--prune`. The cost: a package the file no longer names stays in an environment until
  it is rebuilt (an Implementer's: remove `.asb/impl/N/.env` and re-run `asb --init
  roles`, which clones it again). conda's `conda env update --prune` works on a clone
  (conda 26.10.0) and keeps it. CI's `check` job and `scripts/check.sh` now run the
  purpose text's exact command on a clone of the environment (`scripts/check-env-sync.sh`),
  with setup-micromamba's micromamba and with the version `install.sh` pins. An existing
  project takes the new text on a re-run of `asb --init roles` (unchanged purpose files
  are updated, changed ones kept and named); the updated files need `asb --trust` again.
- **A failed seccomp compile no longer removes the filter, which broke joins into running
  sandboxes.** When `install.sh` could not compile `seccomp/<arch>.bpf` (pyseccomp not
  fetched, libseccomp changed, the generator failing), it removed the filter: each
  running sandbox's keeper hands that path to every join, so a role's second terminal,
  `--status` and the Supervisor's work in a pane all failed until the next good compile.
  Now the filter is compiled into a temporary file beside it and renamed over it only on
  success, so a launch reads the old filter or the new one, whole, never part of one. A
  failed compile keeps the previous filter, and the step says so, with its date: new
  launches go on using it, and re-running `install.sh` retries. With no previous filter
  the step says, as before, that sessions warn and run without one.
- **A running sandbox keeps the seccomp filter it was launched with.** Its keeper
  recorded the installed filter's path, and each join opened that file when it ran, so
  what a join got was whatever `install.sh` had last left there: a failed run that
  removed it failed every join into a running sandbox, and a successful one (a newer
  libseccomp, a new kernel, a changed profile) put new joins under another filter than
  the processes already inside. Now the keeper copies the installed filter into its own
  directory (`<sandbox>/keeper/seccomp.bpf`) at its start, before bwrap runs; bwrap's
  fd 10, the strict wrapper's and every join read that copy, and it goes with the
  keeper. An `install.sh` run applies to new launches only. A copy that cannot be taken
  refuses the launch, saying so. The launch's line still names the installed filter.
- **Claude Code's `/doctor` and `/usage` reported a broken install inside a sandbox.**
  They said "install method is 'not set'" and, twice, "claude command at
  ~/.local/bin/claude missing or broken": checks of a native install under `~/.local`,
  where asb runs the binary it installed (#6), with the updater off. The claude
  profile now sets `DISABLE_INSTALLATION_CHECKS=1`, which skips them, and refuses to
  forward it, as it does `DISABLE_AUTOUPDATER`. It applies from a role's next start (a
  launch with no keeper running, a relaunch, a restart); a join into a keeper already
  running has the keeper's environment as it started, without it.
- **A linked `~/.claude/cache` needed two rounds of `asb --trust` (#409).** A launch
  refused for a link wrote no record of what it bound, so the review after it could not
  scan the directories it binds: it asked only `~/.claude/cache/changelog.md`, and
  `~/.claude/cache` itself only after a launch that ran; at a terminal, the second launch
  asked nothing, so the cache waited for a `--trust`. Now the launch's view is on record
  before it can refuse -- at the gate a store's read meets first (the changelog's `copy`
  under `inherit` and the default preset) as at the full one -- so the one review after
  it, or the launch's own questions at a terminal, ask every link it would meet in one
  round, under every preset, on the base and on an account.
- **An approved link did not cover a path through it (#409).** With `~/.claude/cache`
  approved and its changelog not, a launch refused for the changelog, saying its target
  was outside the view and new or changed, both false. Now a link approved `read-write`
  covers every path through it into its target (`read-only`: every such path but a
  `read-write` one): neither a launch nor a review asks about such a path, and the review
  asks a link before the paths through it, saying of each covered one that it is not
  asked.
- **Under `--account`, a linked `~/.claude/cache` collected the agent's writes in the
  account's directory and stopped every later launch on it (#409).** The account's copy
  of the base's link was covered with a directory the agent could write in, so its first
  write beside the changelog made it a directory with content where the base has a
  link, and each later launch refused. An approval of the link had no effect on an
  account. Now the account's copy is the base's link, as on the base: approved, its
  target is bound where it leads and the write lands there; not approved, nothing written
  through it reaches the host (a write beside the changelog is refused, or, where the
  link leads into a directory of the sandbox's own such as `~/.cache`, stays in the
  sandbox and is gone at exit); nothing written through it lands in the account's
  directory. An account left with such a
  directory still refuses (the engine removes no content), and the refusal now says what
  an earlier launch may have left there; see docs/troubleshooting.md.
- **A record the trust review could not write was said as "not approved", or not said
  (#487).** The review returned one failure for a no and for a record that could not be
  written. So after a yes to the file and a link whose record could not be written,
  `--roles`, a launch and the role's agent said `not approved` of the approved file, and
  `--roles` opened no panes. A failed write of the file's own approval showed only a
  raw bash error, or `cannot create trust store DIR`. Now each write failure is one
  line, where it happens, naming the path: `the approval could not be written to PATH:
  not approved.`, or `this exact content stays approved, as it was.` when an earlier
  approval of the same content is untouched; and `the link's record could not be
  written to PATH; the file's approval stands, and the link stays unapproved (asked
  again at the next review).` After the link's line, `--roles` opens its panes and a
  launch goes on, as after a declined link; a launch that needs the link refuses,
  saying `not approved; refusing to launch.` as after a no. `asb --trust` (and
  `--apply`) exits 1 when a record could not be written, and 0 on a no, as before.
  The copies the next review compares against are no longer written before the
  approval itself: a failure part-way left a newer copy beside the older approval, and
  the next review called the unapproved change approved, hiding a new `[allow]` host
  among the notes not shown. Every part is now staged first, the approval moved in
  before the copies, and a copy that cannot be moved in is removed, said as `approved;
  its copy for the next review could not be written to PATH, so a review after it
  changes shows the whole file.`
- **A declined `asb --trust` said an approved file was now refused (#484).** Answering
  `n` for a `.agent-sandbox` approved as it is printed `not approved; launches from here
  refuse until it is.`, though a no records nothing and launches went on as before. A
  no to the file's question when it is approved as it is now says `left as it was: this
  exact content stays approved.`; a file changed since it was approved, or never
  approved, keeps the old line. A file approved in the review, whose link record then
  could not be written, gets no line after its `approved.`, and a file approved as it
  is that the review refuses without asking gets none after `cannot be approved`. A
  declined link fails nothing, so it never printed the old line.
- **The Supervisor called a working role stopped when its `alive` was stale (#464).**
  At a terminal, a role's watcher exits on the message that wakes the role, and runs
  again only once the role re-arms it, at the turn's end at the latest, where the
  `Stop` hook enforces it; so `alive` can stay stale for as long as a turn lasts
  (measured, Claude Code 2.1.311: `/clear` leaves the watcher running, and no zombie is
  left behind). The Supervisor read a stale `alive` as a stopped role and
  gave the relaunch line, which risks a second session on the same clone. Now `alive`
  is described as what it is, a watcher waiting for the next message, and a stale one
  is a reason to look, never a verdict. The Supervisor checks the role's `context`
  line's `at=`, its messages, an Implementer's last commit and its summary line, and
  reports "busy in a turn" when any moved. It gives the launch line only when the user
  has looked and says the role is gone. The same goes for the Gate.
- **CI's coverage shards hid their failed tests, and could hang (#462).** The coverage
  jobs passed whatever their tests did: on c30147f shard 1 printed `FAILED: 12` and
  shard 2 `FAILED: 8`, both green, and nobody could see which tests they were. One
  run hung until it was cancelled. Three causes, all in the test harness, none in the
  engine:
  - kcov v43 relays the traced engine's stdout through a pipe of its own, and drains it
    only between trace lines. One write bigger than the pipe (`--help`, `--status`)
    blocked the test for good: 11 tests here, where pipes are 8 KiB.
  - kcov writes the continuation lines of a multi-line trace record to its own stderr,
    which was the test's output: 23 tests saw `]* ]]` lines.
  - Under `--preset native` the argv carries kcov's per-launch `BASH_ENV`.

  Now kcov runs inside `tests/helpers/kcov-exec.sh`, which gives the engine the test's
  stdout and stderr and keeps kcov's own from the test. One test compares argvs under
  `--preset native`, and skips that comparison under kcov, saying why.
  - A test that fails under kcov fails its coverage job. That job is not in `ci-ok`'s
    needs, so it shows red without blocking a merge.
  - The `not ok` lines go in the job's step summary (`scripts/coverage.sh failures`),
    and each shard uploads its `.tap`, its timing file and kcov's stderr log.
  - A test now fails after 600 s instead of hanging (`COVERAGE_TEST_TIMEOUT`).
  - `coverage-merge` runs whatever the shards' results were.
  - Measured on 16 cores: the unit stage under kcov took 4478 s with 37 failures, and
    now takes 376 s with none of kcov's. Engine coverage is 70.74% (70.17% before).
  - A failed test's `.tap` has the output of its last `run`
    (`--print-output-on-failure`).

  Once seen, the runner's coverage jobs showed four more failures, all in the harness:
  - `scripts/coverage.sh` set `LD_LIBRARY_PATH` to the conda environment's libraries,
    so that kcov finds them, and the engine and its tools got it too. The system `curl`
    then loaded conda's libcurl and said `no version information available` in the
    output of four `--install` and `--login` tests. Now only kcov gets it
    (`AGENT_SANDBOX_KCOV_LIBS`), and the engine gets the caller's `LD_LIBRARY_PATH`
    back.
  - `tests/integration/host-only.bats` gave `bwrap` the engine's command words, which
    under coverage start with a `NAME=value`. `bwrap` can't exec that, so they now go
    through `env`.
  - `tests/unit/coverage.bats` inherited CI's `COVERAGE_SHARD`, and its setup now
    unsets it.
  - `tests/integration/roles-restart.bats` skips under kcov, saying why.
    `asb --roles` leaves a tmux server and a watcher running, and both hold kcov's
    trace pipe, so kcov returns only once they end. The old wrapper hung there too.

- **`tests/shard.sh` weighs a test file by its time, not its number of tests (#462).**
  - The times are in `tests/shard-times.tsv`, measured under kcov and refreshed by
    `scripts/shard-times.sh`.
  - A file the table doesn't list weighs its tests times the table's median rate.
  - Ties go by name under `LC_ALL=C`, the same in every locale.
  - `init.bats` alone is 37% of the unit tests' time under kcov, so its shard stays
    the slowest until it is split (#462's second part). The predicted slowest shard
    drops 18% (coverage) and 21% (unit).
  - **Two bugs this found in `scripts/coverage.sh`:**
    - Its `timing-<stage>.tsv` named each file as bats' JUnit report does: relative to
      the first file's directory, or absolute. So no table could have matched the
      paths `tests/shard.sh` is given.
    - Its "slowest tests" list was always empty under bats 1.14, which writes
      `# in N ms`.

- **`--serve` wrote its files in the role's directory through a second open of a temp
  name (#456).** The loop writes the role's session id, its `alive` file and the
  `turn failed` lines of its `messages.md` in `.asb/coord/ROLE/`, which the role's
  sandbox writes, by `mktemp` then `>"$tmp"`, on the host. A process left running in
  that sandbox could put a link at the temp file's name the moment it appeared and have
  the host write through it, to any file of yours: 40 of 40 in a probe. It is now one
  `O_EXCL` open under a name no one knows before it exists (noclobber, `mktemp -u`):
  0 of 40. Pre-existing since `--serve` first wrote its session id (#277); the new
  context file's host-side write (#456) had the same pattern, and is fixed the same way.

- **The keeper's supervisor keeps a wake that comes outside its wait** (#441). A join's
  exit, `--shutdown` and a reset wake it with one USR1, and its handler was `:`, which
  only cuts a `wait` short: a USR1 that came between its `keeper/id` record and its
  first wait, or during its checks after a wake, was lost, and it slept its five-second
  poll (or a whole grace) before it acted on a stop, a reset or a join's exit. Measured
  with the supervisor held in its checks while a join ends and a stop is written: 50 of
  50 runs ended 5.0 s late on main. Now the handler records the wake
  (`_as_woke=1`, a builtin assignment, as the handler rule needs), the flag is cleared
  before each turn's checks read any state, and each wait -- the poll and the grace's --
  is skipped when it is already set: 50 of 50 ended within 0.03 s. What is left is the
  gap between that test and the `wait`. The hand-over's wake loop (#422) stays, though
  one USR1 now does.

- **The roles model's Gate pushes under its rule; the ruled roles run one command per
  call.** The Gate's purpose file pushed with
  `git push "$(git remote get-url origin)" BRANCH`, and a `$(…)` in the arguments
  defeats a `Bash(git push:*)` rule even for a command run alone (measured, Claude Code
  2.1.311: denied 3 of 3 in default mode, where the push to the literal URL passed), so
  every push prompted, or went to auto mode's classifier, which can refuse it. It now
  reads the URL with `git config --get remote.origin.url` (read-only: no rule needed),
  then pushes to that URL written out. A compound line is matched part by part as well:
  auto mode's classifier refused this project's Gate two `gh pr merge` runs joined with
  an `echo >>` and a fetch. The purpose files of the roles with `[permissions]` rules --
  the Gate, the Supervisor, and the github model's gh-review, gh-triage and gh-fix --
  now say to run each ruled command as a Bash call of its own, exactly as written, with
  no `cd`, separator, pipe, redirect or `$(…)`. A project's own copies change when
  `asb --init roles` or `asb --init github` is run again (a purpose file edited since it
  was written is kept, and said).

- **A role behind the Supervisor asks its question in its messages, not in its terminal**
  (#445). The roles model's Planner, Implementer, Reviewer and Gate were told "When you
  stop for the user's word, your last line is the question", which did not say whose
  last line: the messages file, or the terminal reply. A Planner sent each question to
  the Supervisor in its messages and also ended its terminal replies with it, so the
  user was asked one decision in two places, and an answer typed in the role's terminal
  bypassed the Supervisor. The Planner's, Implementer's and Reviewer's line now says the
  question goes in the role's messages, as their last line or the last before the role's
  `done N`, addressed to the Supervisor, which brings it to the user; the terminal reply
  names it as pending, without a question mark ("waiting for S on: whether ..."), and
  asks nothing, nor opens a question dialog; and a user who talks to the role in its
  terminal is answered there. The Gate asks in its terminal only what the user answers
  there, a post that mentions `@name`, and writes every other stop in its messages
  (`back N: ...`). A project's own copies change when `asb --init roles` is run again (a
  purpose file edited since it was written is kept, and said).

- **The roles' watcher no longer misses a change made between two of its runs** (#339).
  `inbox-wait` took each FILE's state when it started as its baseline, so a change made
  after one run's exit and before the next one's start -- a role's whole turn, seconds
  to minutes for the Supervisor -- was never reported: an Implementer's `done` written
  then left every role waiting on the Supervisor for about 8 minutes. A new option,
  `-s STATE`, carries the baseline across runs: a FILE with an entry there is compared
  with the saved state, so the next run reports such a change at once, and an exit 0
  writes STATE anew by a rename, advancing only the reported FILE. A killed watcher
  leaves STATE as it was: at worst one extra wake, never a missed change. Without
  `-s`, nothing changes. The roles model's purpose files now run it with
  `-s .asb/coord/<role>/inbox-wait.state`; a project's own copy changes when
  `asb --init roles` is run again (a purpose file edited since it was written is kept,
  and said).

- **Under bash 5.2, a signal no longer abandons a run at a command with two command
  substitutions; `--serve` ends cleanly under a flood of signals; a signal during a
  launch's exit cleanup is ignored** (#423). Bash 5.2 (5.2.15, 5.2.21 and 5.2.37
  measured; not 4.4 to 5.1, nor 5.3) runs a handler for a signal that arrived during one
  command substitution when it parses the next one of the same simple command, and the
  handler fails there (``trap: line 2: unexpected EOF while looking for matching `)'``),
  abandoning the run. A launch sent one TERM at a random moment in setup ended that way,
  with status 2 instead of 143, in 54 of 1000 runs under bash 5.2.37: CI's ubuntu-24.04
  has 5.2.21. Now no simple command of the engine holds two substitutions side by side:
  72 commands, engine-wide, are wrapped (`v="$(_as_one "$(a)/$(b)")"`, which keeps the
  expression and its status, or `( cmd "$(a)" "$(b)" )`) or split, and
  `tests/unit/traps.bats` keeps it so. The same measurement gives 3 in 1000: what is
  left is a signal landing in bash's parse of a single substitution, with the same clean
  outcome (the cleanup run, nothing left), said in `docs/design.md` ("Signals") with the
  three forms. `--serve` reset INT, TERM and HUP to their default before shutting its
  launch down, so the second signal of a flood killed it there: 113 of 120 spread floods
  left the loop's record, some the holder and the keeper too, on bash 5.2 and 5.3 alike;
  it now ignores them from the start of its ending until it returns, and polls its
  parent with no substitution. A launch's EXIT cleanup now ignores INT, TERM and HUP
  while it runs (a Ctrl-C there is not taken; the cleanup is bounded by the mount-point
  list's 10-second lock), where a signal used to run the cleanup a second time over the
  first and change the launch's status to 128 + the signal.
- **A launch signalled while it is set up ends, cleaned up once** (#422). From making
  its session directory until it hands the session to the keeper's supervisor, a
  launch ran its cleanup on INT, TERM or HUP and went on, without its session
  directory; every further signal ran the cleanup again, over the one in progress.
  Measured on main 58c516a, a launch sent repeated TERM there crashed bash in 48 of 48
  runs (`Segmentation fault`, exit 139), 8 of them after "unexpected EOF while looking
  for matching `)'"; on main 7a8f9d7, bash 5.2.37 printed "pop_var_context: head of
  shell_variables not a function context". Now the first INT, TERM or HUP ignores all
  three, runs the cleanup once (the session directory, the ssh agent, the mount-point
  files) and **ends the launch with 128 + the signal** (130, 143, 129), where a single
  signal used to let it go on. A launch's normal exit still runs the cleanup; after
  the handoff the launch's signals are untouched.
- **A launch signalled while its keeper starts leaves the session to one owner** (#422).
  Between starting the keeper's supervisor, which takes the session over, and seeing the
  keeper live, a launch's INT, TERM or HUP ran the launch's cleanup on the session the
  starting keeper had been given (its directory removed, its ssh agent stopped, its
  mount-point files released), and the supervisor's cleanup ran over it again when the
  keeper ended, about five seconds plus its grace later. Measured with one TERM at a
  random moment under bash 5.2.37, on main d0080b7: 93 of 1000 runs cleaned the session
  up twice, the launch and then the supervisor. Now a signal there is only recorded and
  acted on once the start's outcome is known: a keeper that came up is the supervisor's,
  and the launch does not join it but stops it (no grace), waits for it to end with its
  cleanup, and ends with 128 + the signal; a start that failed leaves the session the
  launch's, which cleans it up once and ends with 128 + the signal. The same
  measurement: 0 of 1000 cleaned it up twice; the 98 runs whose TERM came during the
  start ended 143 with the keeper and its cleanup done, and nothing was left in any run.
  A Ctrl-C during a start that hangs waits for the start's own bound (15 s), and is not
  lost.
- **A strict keeper ends with its supervisor, a SIGKILL of it included** (#430). Under
  `AGENT_SANDBOX_NET=strict` a supervisor killed with -9 (or by the OOM killer, or a
  crash) left its sandbox running: measured on 12d04c6 and again on 7a8f9d7, pasta, both
  bwraps and the keeper's payload were reparented to pid 1 and stayed, while under `none`
  they went. bwrap's `--die-with-parent` tied bwrap to pasta, not to the supervisor, and
  on Ubuntu, where passt's AppArmor profile confines pasta, no parent-death signal holds
  across it: one set before the exec into pasta is lost (`setpriv --pdeathsig KILL pasta`
  changed nothing), and one a dying pasta sends is not delivered. So the leaked sandbox
  held the role's resources, its mount-point files among them, the next launch started a
  second keeper beside it (the live check judges by the supervisor), and
  `probes/orphans.sh` did not list it (the payload's parent, bwrap, was alive); from
  reading the code, not measured, the next launch's janitor also removed the session
  directory of the sandbox still running, its owner being dead. Now the supervisor of a
  strict keeper starts a watcher beside pasta, an unconfined process with a parent-death
  signal of its own; when the supervisor dies it collects pasta's subtree, each process
  by pid and start time, and kills each one still the process collected. Measured on the
  account: after the supervisor's -9, pasta, the payload and the watcher are gone within
  5 s; a normal end leaves no watcher. A strict start that fails ends pasta's whole
  subtree too, through the watcher (pasta sent TERM left its child running), and its
  message now says `(exit 137)`, the launch's true status, where it said `(exit 1)`. A
  watcher that is killed with its supervisor leaves the sandbox as before, and
  `probes/orphans.sh` now lists that shape (a pasta whose parent is gone with a keeper
  payload below it, or a watcher whose parent is gone) and ends it with `--kill`. The
  other network modes are unchanged.
- **`probes/orphans.sh`, run inside a sandbox, no longer takes that sandbox for an orphan.**
  bwrap is pid 1 there and the parent of the role's own keeper payload, which the probe
  listed, and with `--kill` ended, the role with it. It goes by what pid 1 is. An orphan
  inside has the same parent, so none is listed there; on the host nothing changes.
- **A role is told where its kept work goes, and Claude's file tools no longer ask
  about `~/.cache` and `/tmp`** (#435). The session's start line listed as writable the
  project's mode and the paths declared `read-write`, but not the role's `own` ones (its
  `.asb/scratch/`, a history of its own), and then named `~/.cache` and `/tmp`, which are
  tmpfs mounts gone at exit; the briefing's "writable:" line had the same gap. An
  Implementer put a Task's worktrees in `~/.cache`, where every Read prompted the user
  and the work would have gone with the session. Now both lines add `kept: .asb/scratch/,
  ... (yours, across launches)`, every `own` path that is not scoped to a run or a
  join; the start line names `~/.cache` and `/tmp` as throwaway, gone at exit; and the
  briefing says that anything to keep goes where it is kept, as the role's purpose says,
  never in `~/.cache` or `/tmp`, which are for what can be lost. Under `native`, where
  both are the host's own, neither the throwaway clause nor the sentence. The claude
  profile adds `Read` and `Edit` rules for `~/.cache/**` and `/tmp/**` beside the
  engine's own two, outside `native`: the sandbox's own mounts, so no dot-file line or
  trust review.
- **`--init --env NAME` resolves NAME under the conda base the model's roles launch with,
  the file's `[conda] base` included** (#432). `--init` skipped that key, while a launch
  honours it. Measured on main 2a6172a, with a file holding only `[conda]`
  `base = sandbox`, a host with conda, and `dev` built under agent-sandbox's conda root:
  `--init github --env dev` and `--init roles ... --env dev` exited 0, wrote the host
  base's `<base>/envs/dev`, and made that directory empty there ("not built yet"),
  passing over the built environment; only `AGENT_SANDBOX_CONDA_BASE=sandbox` gave the
  root's. Now a bare `--env NAME` or `--shared-env NAME` takes the base each of the
  model's roles launches with (`AGENT_SANDBOX_CONDA_BASE`, then the file's `[conda]
  base`, a role's own over the file's and wherever in the file it is, then
  `~/.config/agent-sandbox/conda`). When a role-scoped `base` gives some roles another
  base, the run is refused (exit 2, nothing written), naming the lines: give the
  environment by its path, or set `AGENT_SANDBOX_CONDA_BASE`. So under a file's
  `base = sandbox`, a bare `--shared-env NAME` meets the refusal it met under the
  variable. `--env PATH`, a file with no `base`, and a re-run without the flags are
  unchanged.
- **An `--init` re-run without `--env` keeps the environment the file declares, in the
  purpose files too** (#427). A project set up with `asb --init roles --env NAME` and
  run again without it (to add an instance, say) kept its `[conda]` lines, but rewrote
  every purpose file nobody had changed with the placeholders: `supervisor.md` and
  `setup.md` named `ENVPATH`, and the setup role read that as "No environment declared"
  and stopped. Measured on main 89341b4: the lines naming the environment went from 3 to
  0 in `supervisor.md` and from 4 to 0 in `setup.md`, while `.agent-sandbox` kept its 6.
  A `--shared-env` project was rewritten with the project-own texts. Now a re-run with
  neither flag takes the environment, and its kind, from the model's own lines in the
  file. The environment is their active absolute `prefix = PATH`. The kind comes from a
  line only `--env` or only `--shared-env` writes; with neither, it is shared when the
  model's `--shared-env` text has no line of its own. Its name is the one the file's
  lines spell it with, else PATH's basename when that name resolves to PATH, else PATH.
  The run says which, and goes on exactly as with that flag. So the purpose files come
  out byte for byte as the first `--init` wrote them. Also as with the flag, a plain
  re-run now clones an Implementer's missing environment (from the file's prefix), and
  stops when the environment the file names is gone. Two prefixes, lines of both kinds,
  nothing that tells the kind, or a prefix spelled with `~` refuse the re-run (exit 2,
  nothing written), naming the lines.
- **An account launch no longer leaves its mount-point files behind when the join that
  ends it signals the keeper's supervisor** (#419). Now and then every mount-point file
  in the account's directory was left (CI on #418, integration ubuntu-24.04: 12 empty
  files in `accounts/work/`). The join that ends a launch keeps sending USR1 to the
  supervisor until it is gone (under `AGENT_SANDBOX_KEEPER_GRACE=0`; joins that die
  with the sandbox send one each under any grace), and the supervisor's `trap ':' USR1`
  handler, run while bash 5.2.21 parses a command substitution, failed with "trap: line
  2: unexpected EOF while looking for matching `)'" and abandoned the rest of the
  supervisor: the release stopped at its list of mount points. Now the supervisor
  ignores USR1 from the end of its loop, before its cleanup, and computes its grace
  before writing its keeper record, so it runs no command substitution while a join can
  signal it with the handler installed.
- **`--init` no longer takes the user's own unsuffixed sections for an old --init's
  common block.** A file with a scoped model's role sections (`--init roles`) and an
  unsuffixed section of the user's under a header of the model's common block -- `[conda]`
  `base = sandbox` from `asb --apply '[conda]' 'base = sandbox'`, or a hand-written
  `[conda]` `name = ...` -- was refused by every model's `--init` as "common sections
  unsuffixed, written by an earlier --init": the check went by the header alone. Now an
  unsuffixed section is the old block only when it has one of the block's own lines
  (`prefix = ...`, `.asb/coord/ = read-only`, its placeholders matching any text),
  commented out or not; a section with none of them is the user's, and `--init` goes on
  and leaves it. The refusal names each old block by the line of its header in
  `.agent-sandbox`: "remove its unsuffixed [conda] block at line 12 and [connect] block
  at line 30".
- **`--roles` refuses a role the dot-file does not have, before opening anything.** A
  listed role matching no role section of the approved `.agent-sandbox` opened the
  session with the other roles' panes, and only that role's own pane refused, as
  `asb --role NAME` does. Now `--roles` checks every listed name against the file's
  role sections first and, for one that matches none, opens nothing: "--roles: role
  'NAME' matches no role section of .agent-sandbox (it has: ...); add [connect:*] if
  every name should be accepted. Nothing was opened". A file with no role section
  accepts any name, as a single launch does.
- **Declared paths are fixed for the role.** A declaration's access governs what is
  inside its path, not the path: in every mode, `read-write` included, the role can no
  longer rename, remove or replace a declared path, the directories on the way to it
  that it has read-write from the host, its source, or the directories on the way to the
  source wherever a read-write host mount shows them, so it cannot choose which host
  path a later launch binds. Measured before: the `roles` model's Supervisor and setup
  role ran `mv .asb .asb.moved` and their purpose files were writable there; a rename
  above an `own` path uncovered the host's original; a `read-write`, `copy` or
  `copy-on-write` source in a read-write store, replaced by a link, had the next launch
  bind an undeclared `~/secret`; a channel whose source the profile relocates was no
  different. A source is one the mode reads or binds, fixed from the first launch that
  finds it there. Each such directory, and a source file, is bound onto itself at launch
  (a pin), so its rename or removal fails with EBUSY: in the shipped models `.asb` and
  `.asb/roles` for the `roles` Supervisor and setup role, the `github` setup role and
  the `market` role, none for the roles with a read-only or copy-on-write project; and,
  under the claude profile, `~/.claude/cache` for every role whose changelog channel is
  bound -- its own store, or under `shared` the base's file once it is there (a
  directory on the way that the host does not have yet is made where bwrap would make
  it, and pinned at the first launch already). A `read-write` channel at its own path,
  which the state directory's bind already shows (claude's `CLAUDE.md`, `settings.json`,
  `skills/` under `shared`), is bound onto itself, so it is fixed too: measured before,
  a role under `shared` renamed `~/.claude/CLAUDE.md` away and put a link to
  `~/secret/g` there, which the next launch on an account bound, read and wrote. A
  `join-scoped` path declaration's source is fixed like any other, and so is a
  `sandbox:` source that resolves to a native path of the user's (a role with no record,
  or a read-write or read-only one); another role's own store is not a path of the
  user's. A symbolic link is taken as the declaration it implies: `P -> T` on a declared
  path or a channel's path, on a source's way, or inside a directory bound plainly from
  the host (the project, `~/.claude`, a `read-only` or `read-write` declaration) stands
  for `P = MODE outside:T`, MODE being what P has without the link -- the channel's mode
  under the preset, the declaration's, or the mode of what shows its directory. An
  implied declaration passes the refusals a written `outside:` passes (a secret store,
  the engine's own directories, `~`). Where it would hand the role a host object outside
  its view, the user approves it: each such link is asked about on its own, apart from
  the dot-file, at a terminal (`asb --trust`, a launch's review there, `--roles` before
  its panes), and the question names the declaration that, written in the dot-file,
  skips it. The approval is recorded per project in the trust store with the links on
  the way, the target, its kind and the mode; every launch resolves the path again
  against it and binds and reads the target it resolved, never the link's path. A new or
  changed link -- another target, a link on the way replaced, another mode -- on a
  declared or channel path asks again at a terminal and refuses without one (and under
  `--serve`), naming `asb --trust`, with nothing read, copied, hashed, bound or made
  through it before; a no at a launch refuses only for such a link. A link that no
  declaration names, to what the role already sees, with any access, implies nothing: the
  role reaches the target with the access the target has. A declaration written for a path
  that leads to what the role already has, read-write where the declaration is, keeps its
  mount, at the target's own path with the declaration's mode, fixed there; `read-write`
  through a link to what shows read-only is asked about. No link changes what a line gives
  its own place, or what lies below it, whatever was approved: where a line stands at the
  target, that holds and nothing is asked. A link at a path
  under `own` needs no approval either (the role's own store goes where the link leads).
  Each path is followed once, and what was judged is what is bound: bwrap is started by a
  program that opens each source that it binds for a declared path, and binds the opening; a
  `copy-on-write` layer is made of such openings too. A path that became another one while the
  launch looked at it refuses the launch, which says so. A role's `copy-on-write` layers are
  mounted before anything runs in the sandbox, and one that cannot be mounted refuses the
  launch. What a role leaves
  in its own store or layer on the way of a declared path is covered. A yes holds in the
  launch that asked. `asb --trust` asks about the links for which a launch is refused.
  A dangling link implies nothing until its target appears, and a source the engine
  would make where one stands is refused, nothing made through it. Of the claude
  profile's channel paths only `CLAUDE.md`, `skills/` and the cache's `changelog.md` may
  be reached through a link (a profile marks such a path `links:yes`); any other channel
  path or source through a link -- a linked `settings.json`, `plugins/`, `agents/`,
  `projects/`, `rules/`, `commands/` or `~/.claude.json`, among others -- refuses the
  launch (under `isolated` a linked `~/.claude.json` launches: its channel is `own`
  there and reads nothing from it), as do a project whose `.agent-sandbox` is a link and
  a hide through a link; each such refusal names the link and invites a feature request
  at the project's issues. A linked agent base (`~/.claude -> elsewhere`) refuses too,
  naming `CLAUDE_CONFIG_DIR` for a base that lives elsewhere. bwrap cannot mount on a
  link, so the mount goes where it leads: in a directory the role has from the host, at
  the target's own path, each link of a chain the view does not show made again inside
  -- so the role sees the target at its own path too, and in a read-write directory it
  can replace the link, which the next launch asks about; in a directory of the engine's
  (an account's, a role's store, a copy-on-write layer) the link is covered and the path
  fixed. Links inside plainly bound directories are found by a scan during the review,
  never at an ordinary launch, and a no to one blocks nothing. An ordinary launch
  resolves each approved one again; one that changed, or whose mode differs (a role that
  sees its directory with other access), is left unbound and pending, per role, until
  the next review, and a link made after the last review dangles inside until the next.
  The review also reads the links on each role's declared and channel paths as its last
  launch had them (no search), so a link there is asked about once, the mode shown being
  that launch's. `--check` lists what the review would. A join refuses a source that
  gained a link since its launch unless the link leads to what the role already sees, or
  is approved. A link inside a `copy`, `seed-only` or `copy-on-write` source is not
  covered here (#407). Measured before: `~/.claude/CLAUDE.md -> ../dot/claude/CLAUDE.md`
  (dotfiles) was unreadable under `shared` and failed with "bwrap: Can't mount on
  symlink destination" under `inherit` and `isolated`. A launch that refuses has read
  nothing through the link: a source is seeded or copied only once what its links imply
  is approved, and a channel whose path a declaration takes over is not read in that
  launch. `--reset` of a `copy` channel no longer copies from the source itself: it
  discards the copy, and the next launch copies the source again. The engine touches a
  source -- reads, copies, hashes (copy-on-write's shadow check) or makes it when
  missing -- only through one check of the links on its way (not of links inside a
  source directory): at a launch, on that launch's view; at a join, against the keeper's
  view and what was approved. One source shown at two paths with different access is
  valid, each path its own; a hard link of a read-only file that a read-write
  single-file mount shows is warned of. The briefing names the fixed paths and the way
  out: ask the user to rename, move or remove on the host and, where needed, update the
  dot-file and relaunch. A pinned directory stays writable inside as declared; a rename,
  hard link or `git mv` across its boundary fails with "Invalid cross-device link" (`mv`
  and `cp` copy instead), and a single-file source reached through a read-write
  directory view is written in place, not replaced by a temp-file rename. Nothing
  changes under `--preset native`. The pins are computed once per launch on its final
  list, every decision on the final view, with no `find`; an option list the computation
  cannot read refuses the launch.
- **A `copy-on-write` channel reads its relocated source.** With a source elsewhere --
  the profile's relocation, or `outside:` on the `[connect]` line -- the channel's
  overlay read through the channel's own path instead, so it showed other content than
  `copy` for the same line; its lower is now the source, as a path declaration's overlay
  and a join's already were. A write still lands in the role's layer. A relocated source
  that is missing is not made on the host: the overlay starts from an empty stand-in, as
  `copy` starts empty.
- **A claude session no longer asks to read its own briefing or to write its summary
  line.** Claude Code asked "Allow this read outside the working directories?" for
  `/run/agent-sandbox/briefing.md` in every role without a `[briefing] start` (only
  those got the briefing directory with `--add-dir`), and a `-p` session could not
  update `/run/agent-sandbox/summary/line` without a prompt. The briefing's
  `--settings`, at a launch and at a join, now carries two `permissions.allow` rules of
  the engine's own, `Read(//run/agent-sandbox/**)` and
  `Edit(//run/agent-sandbox/summary/line)` (a leading `//` is an absolute path in Claude
  Code's rules; `Edit` covers `Write`), after the user's own `--settings` rules and
  before the dot-file's `[permissions]`; nothing the user set is dropped, and their
  `deny` and `ask` rules still win (a `permissions` of theirs that is not an object, or
  an `allow` that is not an array, is kept as it is, no rule is added, and the launch
  says the agent will ask; the hooks still go in). The trust review and `--check` do not
  list them: no dot-file line asks for them, and they reach nothing the sandbox's binds
  do not already give.
- **`--init` and `--apply` refuse a symbolically linked `.agent-sandbox`** (exit 2): a
  sandbox with the project read-write can create the file as a link (to `~/.bashrc`,
  say) where none existed, and the host-side command wrote through it. Both read the file
  through a descriptor shown to be it, so a link swapped in after the check does not
  have its target copied into the new file (#389). **What `--init` makes under `.asb/` is
  static** (#389): a path it writes, or writes under -- `.asb/` itself, purpose files,
  the migration copy, `.asb/init.sums`, the coord index, inboxes, declared paths,
  `.asb/.gitignore`, an Implementer's clone, its history and its `.env` -- that is a
  symbolic link, or not what `--init` makes there (a file where it makes a directory),
  refuses the `--init` with exit 2, naming it, before anything is written; it used to be
  skipped and said, and the rest written, with exit 0 (a linked `.asb/migrate` had a
  same-named file removed from its target). A link you made is refused too. So is a path
  the file declares under `.asb/` with a `..` in it (`.asb/../../x/ = read-only`), which
  `--init` made, empty, outside the project; the refusal names the line. **`--init
  --env-dir DIR`** names the environment's directory in each Implementer's clone
  (`.asb/impl/N/DIR`, default `.env`), written into the prefix lines and the purpose
  files; a project that tracks a `.env` refuses `--init --env` (exit 2, nothing written)
  until it is given another name. A re-run keeps each clone's name, and `--env-dir` on a
  re-run renames the clones' lines where no environment is built at the old name; one
  built there refuses it (`--init` never moves an environment), as does `--env-dir` with
  `--shared-env`. A file but an existing `.agent-sandbox` (below) is
  written to a temporary one beside it and renamed into place, and a link that appears
  while `--init` runs stops it there (exit 2).
- **`asb --init MODEL --env NAME` run on a file `--init MODEL` wrote without `--env`
  completes the environment's lines it wrote commented out** -- the `[conda]` sections
  and the lines naming the env's prefix, in the sections under its
  `# ---- written/added by asb --init MODEL ----` marks -- exactly as a first `--init`
  with `--env` writes them, and touches nothing else (`--shared-env` likewise); the file
  changed, so `--trust` reviews it again. It used to make the env directory and tell you
  to uncomment the sections yourself, after the no-env run had told you to run `--init`
  again with `--env`. A line changed by hand since is left and said, with the model's
  line; an active `prefix = ...` line naming another environment refuses the `--init`
  before anything is written, and a path line naming one is left and said. A file
  without the model's mark (or with CR LF lines) is not completed: its commented
  environment lines are named, to complete by hand. A `--shared-env` run on a file that
  has the model's setup role (an earlier `--init` wrote it, with `--env` or without) says
  a shared environment needs none and how to remove it, and leaves it. A re-run
  completes the numbered instances the model's sections in the
  file have (`implementer-2` of an earlier `implementer=2`), their environment clones
  included; a section whose commented header was changed by hand keeps all its lines,
  each named. **On a re-run, a numbered role given no count is left exactly as the file
  has it** (nothing added, nothing removed, a role the file has none of included), and
  **`ROLE=N` sets the role to instances 1..N, as a first `--init` with `ROLE=N` writes
  them** (#389): every missing one is added (over 1 and 3, `implementer=4` adds 2 and 4)
  and every one above N removed -- its sections, whatever you edited in them, its purpose
  file and prompt (one you changed is kept, and said), their `.asb/init.sums` records
  and its index row; `ROLE=0` removes the role's glob sections and start file too. Its
  clone, history, inbox and data directories are left, and said. A count that adds a
  removed instance again moves whatever is left of the clone it had to
  `.asb/backup/INSTANCE-TIME/` (`tree/`, `git/`), never read and never over a backup
  there, and says so; the instance gets a fresh clone. A link, a FIFO or a `.git`
  directory there is moved as it is, not refused; a link above it still refuses.
- **`--init` and `--apply` no longer make the dot-file writable for a running role**
  (#389). They wrote `.agent-sandbox` by renaming a new file over it, which detaches the
  read-only bind a running sandbox has of it; in a role with the project read-write (the
  roles model's Supervisor and setup) the path then led to the host's new file, writable
  (measured). An existing `.agent-sandbox` is now written in place, the same inode and
  mode (`--setup-remote`'s policy too): a running role sees the new text and still cannot
  write it. One you made unwritable is no longer replaced: the write is refused before
  anything is written, and said; a write that fails midway says the file may be
  half-written and keeps the intended text in a file it names. `--init` also refuses
  (exit 2), before it writes anything, a run that would replace a file a single-file mount
  of a running sandbox of the project sits on, in a directory the role has read-write --
  a running Supervisor's purpose file whose model text changed, or one it has a copy of
  its own over -- or remove one mounted into a running role with the project read-write
  or read-only (`implementer=1` while `implementer-2` runs, `reviewer=0` while a Reviewer
  runs), naming each role, the file and the `asb --role ROLE --shutdown` to run first.
  For this a launch records those mounts in its keeper directory (`keeper/binds`); for a
  role an older asb started, its declared files are taken as mounted, and a change or a
  removal of one refuses. A role with the project read-only keeps running and sees the
  new text. `--init` no longer renames a file over one of the same text (`.asb/init.sums`
  keeps each record in its place), and `--apply` says what it added only once it is
  written. A count that adds an instance again while its old sandbox still runs with its
  clone declared is refused too (its clone would be moved to `.asb/backup/` from under
  it). A dot-file with another name (a hard link) is still written in place, with a
  warning that the other name shows the new text, and the `find -samefile` line that
  lists it. The record says what each mount was (its directory's mode, its own mode,
  whether its source is the file itself), so a role's `read-write` declaration over a file
  in a read-write project is no reason to refuse, while a role's own copy over a file, or
  a `read-write` declaration in a read-only project, refuses (the role would lose it). A
  running sandbox of another project with this one's files mounted is looked at too, and
  named with its project. A `read-write` declaration over a file in a copy-on-write
  project refuses a replace too (its writes would stop reaching the file), and a re-add
  refuses when a running sandbox has the old clone as its project. `--setup-remote` brings
  back what the policy write said there. The hard-link warning's `find` line starts at
  the file's mount point.
- **`--setup-remote` and `--summarize` no longer write through a fixed temp name a
  sandbox can leave a link at.** The policy `--setup-remote` writes in the remote's
  scratch went through `.agent-sandbox.asb-new`, and the prompt history `--summarize`
  filters through `history.jsonl.asb-summarize` beside it; a role with that directory
  read-write could point the name at any file you can write (`~/.bashrc`), and the next
  host-side run overwrote it. Each temp is now a new file `mktemp` makes, removed on
  every path, and keeps the file's mode (the remote's policy follows the account's umask
  when it is new). `--setup-remote` leaves a link at `.asb/remote/.gitignore`, a
  dangling one included, alone.
- **A `copy` channel's sync no longer writes through a link the sandbox left in its
  copy.** The copy is the sandbox's to change; a dangling link at the name of one of
  your files made the host-side sync create that file wherever the link pointed. The
  copy is now read and written through no link: a symlink, a FIFO or another special
  file at the name or in a parent directory is neither followed, read nor replaced, and
  where the sync had something to write there the launch names it (a link at a file of
  yours that has not changed is left, silently). Likewise `--trust` does not append to a
  `.git/info/exclude` when it, `.git/info` or `.git` is a symlink, `--setup-remote`
  refuses a symlink at `.asb`, `.asb/remote` or the remote's directory, and a read-only
  project's mount point is not made through a dangling link; each is said.
- **Two roles on one base or one account no longer strip each other's files.** When
  the first of them exited, its cleanup removed the empty mount-point files bwrap had
  created on the host (`.claude.json`, `history.jsonl`, the hook logs), expecting a
  file still mounted by the other to refuse with EBUSY; on Linux >= 3.18 the unlink
  succeeds and detaches the mount, so the running role lost its config file and prompt
  history. The engine now lists the mount-point files it creates in
  `<state>/placeholders`, and a file is removed only by the last session out that
  holds it, never while another live session or keeper still has it mounted. An empty
  file of your own at such a path is never removed.
- **install.sh fetches micromamba from micro.mamba.pm where GitHub's release download
  fails.** The pinned build comes from micro.mamba.pm as a conda package instead, its
  `bin/micromamba` checked against the same pinned SHA-256 (the release's `.sha256`
  cross-check is skipped with a warning when GitHub cannot serve it either). Unpacking
  the package needs bzip2.
- **`--setup-remote`'s egress check went by the host's HTTP status** (#344): an allowed
  host answering 403 itself (download.pytorch.org at `/`) failed it, and a 403 from
  example.com counted as the proxy's refusal wherever it came from. It now goes by the
  proxy's answer to the CONNECT: an allowed host passes when the proxy opens the tunnel
  and the host answers with any status, and fails on the proxy's 403 or no answer;
  example.com passes only when the proxy refuses it at CONNECT. With no `allow` line the
  check takes the first host of the account's `allowlist.txt`, where it said "not
  measured".
- **`--setup-remote` said "(its marked block rewritten)" for a new block** appended to a
  `~/.ssh/config` that already had another remote's block; it says appended.
- **A strict sandbox keeps the host's name on a 2026 passt.** passt as of git20260120
  (Ubuntu 26.04) names the namespace it makes `pasta-<host>` unless told otherwise, so
  `hostname` inside said `pasta-hostb`, and a tool there that records the host's name
  recorded that; the 2024 passt (24.04) left the name alone. The engine now passes
  `--hostname` with the host's name to a pasta whose `--help` lists the option
  (measured 2026-11-01 on both; found at #335's live step).
- **A tool's own telemetry stopped a session** (#304): gh sends usage telemetry to
  `cafe.github.com`, which the proxy refused, and the refusal hook reported it beside an
  ordinary `gh` call that had succeeded; the session stopped to ask for the host. The
  engine now keeps a table of the tools env's telemetry: gh's host joins the agent's own
  in `telemetry-hosts`, so the hook leaves it out of its note, and every sandbox but
  `--preset native` gets `GH_TELEMETRY=false` and `DO_NOT_TRACK=1`, so gh does not send
  it; under `native` an opt-out is your state, so the values are your shell's, and the
  host is still refused. `--check` says so in one line; an `[allow]` line and a
  forwarded `GH_TELEMETRY` opt in. And the hook now reports refusals only after a
  command that failed: on `PostToolUse` it counts them as seen and says nothing, for
  every reason. They are still in `refused.log` and `blocked.log`.
- **A file a session named for you to read was named by its inside path** (#311): "the
  draft is ready in .asb/scratch/x.md", a path you cannot open on the host. The briefing
  now says a file named to the user is named by its host path, from the list of where
  the session's stores are on the host, and the short form at session start says so too.
- **A running role whose proxy CA the host had taken away failed every HTTPS request
  without a word**. The CA is a single-file bind over
  `/etc/ssl/certs/ca-certificates.crt`, and a `ca-certificates` upgrade (unattended, at
  06:00) replaced the host's file by a rename, which detached the bind in the role's
  long-lived keeper: no mount at that path in its `mountinfo`, the host's new bundle
  showing through, and `x509: certificate signed by unknown authority` for everything
  until the role was restarted. Each join into a running role, and `--status`, now check
  the keeper's bind and say so, loud, naming the fix (`asb --role R --shutdown claude`);
  the join goes on. A bind still there over a host bundle that changed since the launch
  is a one-line note, since HTTPS works. Silent outside the proxy modes. See
  [network.md](docs/network.md#the-proxy-ca).
- **The refusal of a join that would change a running role's policy names
  `--shutdown`**: "exit what is joined into it (or `asb --role R --shutdown claude` from
  any terminal, when its own is out of reach), then launch again" -- a role joined from
  a terminal that is gone, or from `--serve`, has nothing to exit by hand. **So does
  every message whose change reaches a running role only at its next keeper**: a role
  asked for a host, the user ran `asb --apply '[allow:R]' HOST` and relaunched, but a
  morning session of the role in another terminal was still joined, so the relaunch
  joined the old keeper under the old policy, and the role went on being refused and
  recommending the same `--apply`. The join's "`.agent-sandbox` has changed" line now
  counts the other sessions still joined and ends "To apply it now, end the role from
  any terminal: `asb --role R --shutdown claude`, then launch it again."; the briefing's
  "ask them to relaunch" and its SSH line, the refusal hook's note on an allowlist
  refusal (from a new `restart` file beside the briefing, checked against the engine's
  shape), and the Gate's and `gh-fix`'s purpose files name that restart instead of "a
  relaunch".
- **An SSH host whose config says `IdentitiesOnly yes` refused the broker's key**: a
  `~/.ssh/config` stanza with `IdentityFile ~/.ssh/acct_hosta` and `IdentitiesOnly yes`, the
  host named under `[ssh:implementer-1]`; the engine loaded `~/.ssh/acct_hosta` into the
  session agent, and inside the sandbox `ssh acct-hosta true` failed with "no such
  identity: ... No such file or directory" and "Permission denied (publickey)" (OpenSSH
  10.2, Ubuntu 26.04). Only `config` and `known_hosts` were bound, so ssh could read
  neither the key nor its `.pub`, offered only the identities the config names, and
  never matched the agent's. The public half, `KEY.pub`, of each key the broker loads is
  now bound read-only at its path (never the private file); a key without one is said
  with `--verbose`. Measured against a local sshd inside the sandbox: "Will attempt key:
  .../k explicit" then "no such identity" before, "explicit agent" and "Authenticated"
  after.

- **mamba did not trust the proxy's CA**: mamba 2.x and micromamba (libmamba) read
  neither `SSL_CERT_FILE` nor `CONDA_SSL_VERIFY`, the variables the engine points at the
  bundle with the proxy CA, so under `proxy` and `strict` they failed TLS on every
  download -- measured by an Implementer role on Ubuntu 26.04, where setting
  `MAMBA_SSL_VERIFY` to the sandbox's bundle made mamba work. That includes the
  engine's own micromamba (`[conda] base = sandbox`). `MAMBA_SSL_VERIFY` is now set
  beside `CONDA_SSL_VERIFY`, and forwarded when you set it yourself.

- **A relative `[conda] pkgs` path landed in the wrong place**: `pkgs =
  .asb/scratch/conda-pkgs` was taken as written, so the engine created and bound it
  relative to its own working directory and `CONDA_PKGS_DIRS` carried the relative
  path, which conda resolved against *its* working directory -- from an Implementer's
  clone, `.asb/scratch/.asb/scratch/conda-pkgs`. A relative `pkgs` is now the
  project's, as a `prefix` already was, and the bind and `CONDA_PKGS_DIRS` carry the
  absolute path; so is a relative `AGENT_SANDBOX_CONDA_PKGS`.

- **The agent's own telemetry was reported as a blocked action** (#276): Claude Code
  flushes telemetry on its own schedule, and a flush inside a Bash call was refused (as
  it should be) and reported by the refusal hook next to the result, with an `--apply`
  line inviting the user to allow it; in a headless loop every reply ended with a
  sentence about the refused Datadog intake. The profile now names its agent's telemetry
  hosts (`profile_telemetry_hosts`: `.datadoghq.com` and
  `browser-intake-us5-datadoghq.com`, from Claude Code's network requirements), the
  engine writes them beside the briefing, and the hook leaves a refusal of one out of
  its note. It is still refused and still in `refused.log`; `--check` says so in one
  line, and the briefing in one sentence.

- **A role's Write and Edit tools could not write its message file** in the `roles`
  model: the file was bound read-write inside the read-only `.asb/coord/`, and Claude
  Code's Write and Edit write a temp file beside the target (`NAME.tmp.PID.HEX`) and
  rename it over the target, so the temp file failed with "read-only file system"; only
  a shell redirect could write it (measured with Claude Code 2.1.300). Each role's
  messages now live in a directory of its own, `.asb/coord/<role>/messages.md`, bound
  read-write inside the read-only `.asb/coord/`, where Write and Edit work and the other
  roles' directories stay read-only. The coord index is `--init`'s alone: it writes it
  and adds a row per new instance, so the Supervisor no longer declares it read-write.

- **The briefing said `$HOME` is "a fresh tmpfs"**, which reads as writable; it is
  remounted read-only, so a tool that writes under `~` (Triton's `~/.triton`) failed and
  a role took it for a policy question. The briefing now says `$HOME` is read-only, that
  `~/.cache` (session-private) and `/tmp` are writable, and to point such a tool there,
  or at the role's scratch, with its variable in the role's own shell; the session-start
  summary says it in one clause.

- **SSH failed inside every sandbox on Ubuntu 26.04**: OpenSSH 10.2 refuses an
  included config file owned by neither root nor you, and in the sandbox's user
  namespace root's `/etc/ssh/ssh_config.d/20-systemd-ssh-proxy.conf` belongs to
  "nobody", so every `ssh` exited 255 before connecting, `[ssh]` or `--ssh` granted.
  A launch with SSH now binds each `/etc/ssh/ssh_config.d/*` as a copy owned by you,
  made fresh in the session directory (at a symlink's target: bubblewrap 0.12 refuses a
  mount on a symlink). Verified on Ubuntu 26.04: `ssh -T git@github.com` authenticates.
- **A role without SSH could not say how to get it**: the briefing's SSH line said
  "none", and its `--apply` examples covered `[allow]` and `[connect]` only, so a
  Supervisor whose push to an SSH `origin` failed offered to hand the push to the user
  instead. The SSH line now names the exact command for the role --
  `asb --apply '[ssh:ROLE]' HOST`, with the host of `origin` when it is an SSH remote --
  or says the role's `[net] git` closes SSH. The roles model writes `[ssh:supervisor]`
  with the host commented out, and the Supervisor's purpose file says to ask for that
  line rather than switch the remote or hand the push over.
- **The github model's fixer no longer gets `~/.ghstackrc` in every project**: the file
  carries a GitHub token, and only a project that uses ghstack needs it. The line is
  written commented out; `asb --apply '[connect:gh-fix-*]' '~/.ghstackrc = read-only'`
  turns it on for one project.
- **The role verbs need no command** when one profile is installed:
  `asb --role R --reset config` (and `--status`, `--shutdown`, `--delete`) used to stop
  at "no command. Name the agent to run"; with several profiles the refusal names the
  verb. `--reset` says what comes back per store -- an `own` store "starts from the
  profile's template", a copy "taken from yours again" -- where it said "from your own
  copy" for all of them.
- **An `isolated` role asked for a login** on Claude Code 2.1.285: its own config
  started from `{}`, and that version's first-run onboarding asks for a login method
  although the credentials are valid. An `own` config now starts from
  `{"hasCompletedOnboarding": true}`.
- Two cross-project leaks, each with a regression test written first (#111).
- Three paths every project's sandbox could read: `image-cache/` is blanked every
  launch (#77), `usage-data/` goes with the role's transcripts (#79), and
  `agent-memory/` is a channel at memory's rungs (#74).
- bwrap runs with no environment of its own, and its options reach it through a file,
  not its command line, so neither is readable from inside (#170, #171).
- The overlay check could misread a racing `bwrap --help` as "no overlay", and a
  copy-on-write channel then read a fresh copy (#203).
- `--preset native` with an active conda env under a symlinked `$HOME` path (#205).
- A joined command keeps the terminal where the kernel blocks TIOCSTI (#166), and its
  exit status is right on Python older than 3.9 (#164).
- **No conda inside when no env was active in the launching shell**: a dot-file
  `[conda]` env that is not there yet -- a role's empty `prefix`, for `gh-setup` to
  create -- got no conda at all from a shell with `MAMBA_ROOT_PREFIX` set and nothing
  activated, and the prefix was "ignoring"-ed. The conda base is now bound read-only
  whenever the file names an env or prefix, active env or not, with its config, the
  package cache and `<base>/condabin` on PATH, so the env can be created; a host with no
  conda base is said. The briefing also shows that `asb --apply` takes any section, e.g.
  `asb --apply '[connect]' '~/data/ = read-only'`, where it showed `[allow]` only.
- **`--trust` offered to git-ignore a tracked `.agent-sandbox`**: it asked whether the
  file was ignored, not whether it was tracked, and an exclude line does nothing for a
  tracked file. A repository that ships its policy now gets no offer; the file is still
  approved on every machine.

## 0.3.0 — 2026-09-21

### Added

- `install.sh` warns when bubblewrap is older than 0.12.0. That release fixes
  CVE-2026-87766, a sandbox escape during setup: a symlink in a directory the
  sandboxed process controls could redirect the files and directories bwrap
  creates as mount points onto the host, and this sandbox creates mount points
  inside the agent's writable state directory. Ubuntu 24.04 ships 0.9.0, and
  its noble-security update 0.9.0-1ubuntu0.3 dropped Canonical's backport of
  the fix again. `docs/troubleshooting.md` gains the recipe for a no-change
  rebuild of Ubuntu's own 0.12.0 source on 24.04, with pinned checksums;
  measured on such a host, the engine's integration suite passes unchanged and
  overlay mounts work inside bubblewrap's user namespace.

- **Connections**: what of your native Claude Code install reaches a project's sandbox,
  per channel, under a mode from the scale
  `own < copy < copy-on-write < read-only < read-write`. A **channel** is named by what
  it carries (`instructions`, `settings`, `skills`, `agents`, `workflows`, `plugins`); a
  **mode** says how much of the source reaches the sandbox; the only **source** so far
  is `native`, your own `~/.claude`. The order is how much of *your* files reach the
  sandbox, not what the sandbox may do: it can write under `copy-on-write` but not under
  `read-only`, and `read-only` is still the higher rung, because it hands over the real
  file where `copy-on-write` gives only a shadow of one. Set with `[connect]` in an
  approved `.agent-sandbox`, `--connect 'channel=mode [source]'`, or
  `AGENT_SANDBOX_CONNECT` (`;`-separated), in that precedence. A channel name the
  profile does not carry refuses the launch rather than being ignored, because a typo
  that quietly left a channel open would read to you as a channel you had closed.
  `--reset-connection CHANNEL` throws the sandbox's copy away and re-seeds it from your
  files, which is the supported way back.
- **`copy` and `copy-on-write`**, the two modes that let a sandbox read your
  files without writing back. `copy` seeds from the source and refreshes
  anything the sandbox has not touched, comparing source, copy and a manifest of
  what the source held at the last sync; nothing is ever merged textually and
  nothing is ever written back, and when both sides changed a file the sandbox
  keeps its own and the launch says which file, at every launch until a reset.
  `copy-on-write` layers an overlay instead, so reads fall through until the
  sandbox writes. Where an overlay is unavailable — bubblewrap older than 0.11,
  `[overlay] mode = off`, or a channel path naming a single **file**, which
  overlayfs cannot stack on — it behaves as `copy`, and the launch says so. The
  two differ only *within* a running session. `[overlay] mode = auto|off`,
  `--overlay` and `AGENT_SANDBOX_OVERLAY` choose the implementation, never
  whether a channel is shared.
- **The holder**: one bubblewrap process per sandbox that mounts every overlay
  the sandbox could need and then sleeps, which each session joins. Without it,
  two sessions of one sandbox were two independent overlay mounts over one upper
  directory — an arrangement overlayfs documents as undefined. They now report
  the same superblock. No behavioural test can see this: both arrangements let
  each session read the other's writes, so only the superblock tells them apart,
  and it is asserted in `tests/integration/connect-holder.bats`. Where the
  holder cannot run (no `nsenter`, no `flock`, or the `strict` network mode) the
  per-session overlay remains, with the concurrency warning it always had.
- **Presets**: one position for every channel at once. `isolated` gives the
  sandbox nothing of your install; `inherit` lets it read your instructions,
  settings, skills, agents, workflows and plugins live while keeping its own
  writes to itself; `shared` is one directory in both directions. Set with
  `[sandbox] preset`, `--preset` or `AGENT_SANDBOX_PRESET`; a `[connect]` line
  overrides the preset for its own channel and nothing else, which is the whole
  vocabulary. An unknown name is refused rather than defaulted, because a preset
  positions everything at once and guessing is the one thing it must never do. A
  preset moves only the channels the engine manages as connections; memory,
  transcripts, the configuration file and the rest keep their own controls until
  they are folded in, and `docs/config.md` carries the full twelve-row table
  naming what governs each row today.
- **`--preset native`**, whose contract is an equality: it must behave
  identically to `--sandbox none` while still going through bubblewrap, the
  network mode and the syscall filter, so a difference between the two is a bug
  in agent-sandbox. It is a test instrument rather than a way to run — state
  isolation is off, including the host's own `$HOME`, `/tmp` and the full
  environment — and it is accepted as the `--preset` flag only, never from the
  environment or a project file, with a notice on every launch that `--quiet`
  does not suppress. `tests/integration/native-parity.bats` runs the same agent
  both ways and diffs the whole report; writing it found four divergences that
  nothing else had, none of which failed anything at the time.

### Changed

- **A sandboxed session's writes to your instructions, settings, skills,
  agents, workflows and plugins no longer reach your own files.** The engine
  now starts every one of those channels at `copy-on-write` (the `inherit`
  preset) instead of binding the state directory through. A session still reads
  your files live; what it writes stays in the sandbox, so a model choice or a
  permission save made inside no longer edits your own settings. This is the
  behaviour change in this release. `preset = shared`, in any of its three
  forms, restores exactly what 0.2.1 did.

## 0.2.1 — 2026-09-18

### Added

- **`user-mcp`**: whether the host's user-level MCP servers (the `mcpServers`
  block of `~/.claude.json`) reach a project's sandbox. `inherit`, the default,
  carries them into the project's copy of the config file and refreshes them
  at every launch; `none` leaves them out, closing the one MCP channel that
  copy keeps open (a server configured natively is otherwise live in every
  project's sandbox, and a stdio server is a command that runs at session
  start). Set with `--user-mcp`, `AGENT_SANDBOX_CLAUDE_USER_MCP` or
  `[claude] user-mcp` in an approved dot-file, in that precedence. A launch that
  asks for `none` without a working `python3` is refused rather than run with
  the block in.
- The engine has a **wrapper role** (`--wrap`), the mechanism for opt-in
  sandboxing of background `claude` workers (issue #45). Invoked as Claude
  Code's `CLAUDE_CODE_PROCESS_WRAPPER`, it runs the discovered native binary
  (discarding the launcher path Claude passes) and switches on the spawned
  process's own argv: the supervisor (`daemon run`) and the PTY provider
  (`--bg-pty-host`) pass through to the host — trusted infra that must stay
  host-side to spawn, and themselves wrap, their children — while the pooled
  worker (`--bg-spare`, and any unknown verb, fail-safe) is sandboxed, with only
  the rendezvous-socket directories named in its argv bound in. Not yet wired to
  a knob: the opt-in delivery, the host e2e confirming the pty-host/spare split,
  and CI via an extended `fake-claude.sh` are the remaining pieces of #45.

### Changed

- **Claude Code's config file is per project inside the sandbox.** `~/.claude.json`
  holds the account, the user-level `mcpServers`, app state, and one entry per
  project (folder trust, allowed tools, project MCP servers, the last opening
  prompt). Bound whole it was two channels at once (leak study rows 10 and 11):
  a sandboxed session read every other project's entry, and what it wrote
  reached every other session. Each project's sandbox now gets its own copy,
  kept under `~/.local/state/agent-sandbox/claude/<slug>/claude.json` (a new
  control path, refused by `[ro]`/`[rw]`), seeded from the host file with every
  top-level key and only that project's entry, and refreshed at each launch in
  the user-level `mcpServers` alone -- manage those natively. Trust, allowed
  tools and app state a session changes inside persist for that project and
  reach neither the host file nor another project; a native session in the
  same directory keeps using `~/.claude.json`. Background workers are keyed by
  the project they were launched for and pre-trusted in the copy. Without a
  working `python3` the copy is the whole file, made once, and the launch says
  so. `docs/config.md` has the details.

### Fixed

- **Every write a sandboxed Claude Code made to its own `~/.claude.json` was
  silently lost.** Claude Code writes the file through a lock directory and a
  temp file created *beside* it, then a rename over it. The engine bound the
  file at `$HOME/.claude.json`, and beside it is the read-only `$HOME` tmpfs:
  the lock and the temp file failed with EROFS, no fallback ran, and the
  session reported success (measured with strace and against the real
  launcher, Claude Code 2.1.274). Folder trust accepted inside, per-project
  allowed tools, MCP servers added with `claude mcp add`, tips and app state:
  none of it persisted. The claude profile now binds the host's `~/.claude.json`
  *inside* the state directory, at `~/.claude/.claude.json`, and sets
  `CLAUDE_CONFIG_DIR=$HOME/.claude` so Claude Code looks for it there (with the
  variable at its own default value nothing else moves). The rename onto the
  bind mount fails and Claude Code then rewrites the file in place, which
  reaches the host. Visible from inside: the file is at
  `~/.claude/.claude.json` and there is nothing at `~/.claude.json`.
  `profile_config_binds` entries may now be `SRC<TAB>DEST`, and the engine
  removes the empty mount-point file bwrap leaves on the host for such a bind
  once no session uses it. Names a profile pins (`profile_env_set`, and a new
  `profile_env_refuse`) are no longer forwardable through `[forward]` or
  `AGENT_SANDBOX_FORWARD`; they are refused with a message. The claude profile
  refuses `CLAUDE_CODE_PROJECT_DIR_NAME`, which Claude Code honours once
  `CLAUDE_CONFIG_DIR` is set and which would move memory and transcripts out
  from under the per-project scoping.

## 0.2.0 — 2026-09-12

### Fixed

- The repository checks scanned the working tree, so an untracked local note or
  a gitignored review artifact could fail an otherwise-clean tree: a file
  containing "seccomp opt-in" failed the drift test, an unformatted stray script
  failed `shfmt -d .`, while CI on a fresh checkout stayed green. `scripts/check.sh`
  now derives its file lists from `git ls-files` and runs `shfmt` on that list,
  and the docs drift scan uses `git grep`; both see only tracked files. A real
  edit to a tracked file is still caught, staged or not. (Adversarial-review
  finding F2.)

- **The egress allowlist could be bypassed for plain HTTP with a spoofed `Host`
  header, and could be pointed at host-local services.** The addon decided on
  `pretty_host`, which returns the `Host` header, while mitmproxy connects to
  the request-line authority: `GET http://<any-dest>/` with `Host: <allowlisted>`
  reached `<any-dest>` -- any external host, the LAN, or cloud metadata --
  through the proxy, unlogged. Verified reproduced against the shipped mitmproxy
  12.2.2. The request hook now gates `request.host`, the address actually dialed
  (`http_connect` already did). Separately, the allowlist gates a destination's
  *name* but never the address it resolves to, so an allowlisted name that
  resolves to a non-public address (`localhost`, or a public name under DNS
  rebinding) reached host-local services; a new `server_connect` hook refuses to
  dial any destination that resolves to a loopback, private, link-local or other
  non-public address, before the socket opens, whatever the allowlist says about
  its name. Both are covered by unit tests (stubbed mitmproxy, mutation-checked)
  and an end-to-end test against the real installed proxy; the residual zero-TTL
  rebinding race is documented in `docs/design.md`. (Adversarial-review finding
  F1, refined by measurement: the reviewer's literal-IP framing did not
  reproduce -- literal IPs are not on the allowlist, so they were already
  refused -- but the `Host`-header and resolved-address paths did.)

- Two documented lists had fallen behind the code, both of them the kind a
  reader checks a claim against. `docs/profiles.md`'s contract table says "the
  declarations above are the whole interface" and was missing four hooks the
  engine calls -- `profile_memory_scope`, `profile_isolate`,
  `profile_briefing_args`, `profile_fallback_hint` -- so a second profile would
  be written without knowing they exist. `docs/design.md`'s isolation guarantee
  named nine paths where the profile isolates eleven; the two it left out are
  the logs a user's own hooks write (`responses.log`, `alerts.log`), which is a
  guarantee nobody knew they had. Both lists are now derived from the code by a
  test -- the hooks from the engine's own `declare -F` guards, the paths from
  `profile_isolate` -- so neither can drift again without a red suite.

- Two more places still described seccomp as off by default, both missed when
  #29 fixed the five the review found: `docs/agent-sandbox.example`, the file
  people copy into a project, said `Default: off`, and the engine's own comment
  on the `[seccomp]` dot-file section explained why `mode = off` was "a no-op
  today" -- the opposite of the truth, in the source a reviewer reads to check
  what the trust gate is for. The drift check no longer takes a hand-written
  list of files: it derives one from every shipped file that mentions seccomp
  (the changelog excepted, since its history is meant to say the filter used to
  be opt-in), and a second test derives each `on|off` default from the engine
  and requires the example file's block to state it.

- **50 negative assertions in the test suite could not fail.** `! cmd` does
  not fail a bats test unless it is the test's last line: bash suppresses
  `errexit` -- and the `ERR` trap bats fails on -- for a negated command, so
  `! true` followed by any other statement is reported `ok` (measured, bats
  1.14.0). 62 had accumulated across nine files; 12 happened to be last lines
  and worked, 50 did not. They cover the things this project most needs to
  prove *absent*: no `--share-net` in `none` mode, no `HTTPS_PROXY`, no
  `AWS_SECRET_ACCESS_KEY` forwarded, another project's memory not bound, a
  secret canary not in the briefing. All now use bats' own `run ! cmd`, with
  the 1.5.0 floor it needs declared in the shared helper; the nine that were
  followed by a message check are reordered, since `run` replaces `$output`.
  Two were asserting the opposite of what the engine does: with seccomp on by
  default since #28, an unknown `[seccomp] mode` value or a malformed line
  leaves the filter **on**, and an unapproved file cannot turn it off -- which
  is what those tests now check.
- **The `.bats` suites are under ShellCheck.** They never were: `scripts/check.sh`
  listed every shell file in the repository except the tests, and ShellCheck
  has a dedicated error for the bug above (SC2314, "In Bats, ! does not cause
  a test failure") that would have failed CI on the first one. The 37 other
  findings it raised are fixed or waived with a stated reason; two were real if
  small -- `rm -rf "$V"/*` with nothing stopping `$V` from being empty, and a
  drift-test failure message that split its items on spaces.
  `tests/unit/harness.bats` proves `run !` is live on the bats actually
  running, by running it in a child bats and reading the report.

### Added

- `[claude] hide` in `.agent-sandbox`: a space-separated list of paths under
  `~/.claude` to blank inside the sandbox, on top of the cross-session state
  that is already replaced per launch. `~/.claude` is bound read-write because
  the agent needs its own state, which makes the directory a catch-all -- a
  `GH_CONFIG_DIR` kept there is a working way to give a sandboxed agent GitHub
  access, and someone who does not want *this* project's agent reaching it now
  has a way to say so. Paths are relative to the state directory; absolute or
  `..` is refused, an unknown key warns, and the pairs reach the profile only
  from an **approved** dot-file. `daemon/` is hidden unconditionally (the
  background supervisor's control key and its roster of other sessions -- a
  channel between sessions, not this session's state); `gh/` and `ide/` stay
  visible on purpose, since both exist to let Claude Code work from inside a
  sandbox.
- The dot-file accepts a section named after the **active** profile. The engine
  does not interpret it: it checks each line is `key = value` and hands the
  pairs to the profile, which is the only thing that knows what its agent keeps
  where. A section naming another profile is unknown and ignored, so `[codex]`
  says nothing in a claude run. See [docs/profiles.md](docs/profiles.md).
- `probes/`: the harness that runs a probe prompt in a fresh sandbox and
  collects its report (`run.sh`), plus `netdiag.sh` and `claude-state-probe.sh`.
  The permission gate is opened with `--allowedTools` rather than
  `--permission-mode bypassPermissions`: the bypass is refused outright when the
  agent sees itself as root, which is the case in `strict` where it runs as
  uid 0 inside pasta's user namespace -- so the tightest mode, the one most
  worth probing, could not be probed at all. The same list goes to every mode,
  so a difference between runs belongs to the sandbox rather than to the gate.
- `docs/recipes.md`: ordinary tools from inside the sandbox. Most things that
  "don't work in the sandbox" are one of five boundary crossings -- egress,
  credentials, loopback, paths, host config -- so the doc names the crossing
  for each tool rather than only the fix, which is what lets someone solve a
  tool it does not list. Covers finding out what is blocking you
  (`blocked.log`, the briefing, the launch messages), `git` over the SSH broker,
  the git-identity trap (`~/.gitconfig` is not bound), `gh` with a forwarded
  token and what that costs, package indexes, dev servers and local services in
  `strict` mode, extra paths, conda environments, and editors.
- `probes/whats-running.sh`, plus the VS Code and startup-timing probes. The
  first answers "is this session actually sandboxed?" by reading process
  ancestry rather than by assurance, and is what the README and recipes point at
  for checking an editor.
- `install.sh` refuses to run through `sudo`, and says why. agent-sandbox is a
  **single-user tool**: the proxy is a systemd *user* unit, and the allowlist,
  trust store and launcher belong to one account, so there is nothing for a
  system-wide install to mean. Through sudo it would either install for root (a
  launcher not on the caller's PATH) or leave root-owned files in their home
  that later runs and the proxy itself cannot write -- and `--uninstall` under
  sudo would inspect root's home, find nothing, and report success while the
  real install sat untouched. `SUDO_USER` with euid 0 is the signal; plain root
  with no `SUDO_USER` is a container image and is allowed through. The check
  calls `id -u` rather than reading `$EUID`, because bash keeps `$EUID`
  readonly and always set, which would make the guard impossible to test
  without actually being root.
- `install.sh --uninstall` (issue #22). It shows exactly what it will touch and asks
  before touching it (`--dry-run` only prints, `--yes` skips the question). It
  **repoints** `~/.local/bin/claude` at the agent's own binary rather than deleting it
  -- the symlink is the engine, so removing it would leave no `claude` on PATH, the dead
  end the previous entry exists for. It stops and removes the proxy unit, deletes
  `~/.local/share/agent-sandbox`, keeps `~/.config/agent-sandbox` (your allowlist and
  trust approvals) unless `--purge-config`, and never touches the agent, `~/.mitmproxy`,
  or the AppArmor profiles, printing the command for those instead. Anything it did not
  create is left alone and reported, and if the agent's own binary is missing it refuses
  to repoint into nothing and says the launcher is now broken. What it undoes is read
  from `~/.local/share/agent-sandbox/install.manifest`, written at install time with a
  fingerprint per path (a symlink's target, a file's sha256). An entry whose fingerprint
  no longer matches is **not acted on**: it is listed with what was recorded and what is
  there now, and the state directory is kept so a later run can finish the job.
  Re-running is safe -- a path that is already gone is reported, not an error.
- **The launcher now actually wins on PATH.** Previously, if `claude` already
  existed at `~/.local/bin/claude` -- which is what Claude Code's own installer
  leaves -- `install.sh` declined with a warning and the agent ran
  **unsandboxed**, which is the one outcome this project exists to prevent. The
  installer now takes the name: a launcher in a writable directory is moved
  aside to `<cmd>.pre-agent-sandbox` (never overwriting an existing backup, the
  only copy of your original), one in a read-only directory such as `/usr/bin`
  is shadowed from the first writable PATH directory before it, and with no
  launcher at all the first writable PATH directory is used. If none of those
  is possible it stops and shows how to fix PATH, rather than installing
  something that would lose. `--dry-run` reports the move without making it: a
  preview must not move a command you depend on.
- An emergency exit is documented, and pointed at from the engine. The
  launcher on `PATH` is the engine itself, so a sandbox that will not start
  leaves no working agent to repair it with. `docs/troubleshooting.md` opens
  with "The sandbox will not start", naming the agent's own binary under
  `~/.local/share/claude/versions/`, which agent-sandbox never touches; and
  when `bwrap` cannot be executed (exit 126 or 127) the engine prints that path
  itself, resolved by the profile. No `--no-sandbox` flag, deliberately: the
  way out should be discoverable, not ergonomic.
- Cross-session state in `~/.claude` is now isolated, unconditionally and with
  no knob. Scoping `projects/` (the default since the previous entry) left the
  rest of the state directory readable, and most of it is keyed by session
  rather than by project. Measured on one developer machine: `file-history`
  held **40M of verbatim file contents** from twelve sessions across thirty
  projects, and `history.jsonl` held every prompt typed in any of them; also
  `plans/`, `paste-cache/`, `session-env/`, `sessions/`, `jobs/`,
  `shell-snapshots/`, `debug/`. None of it was ever asked for.
  Each launch gets its own view: the throwaway parts behind a tmpfs, the rest
  staged empty and merged back on exit, so a session keeps its own undo history
  and prompt history across a resume without seeing another session's.
  `history.jsonl` comes in filtered to this project's records. The user's own
  hook logs in the same directory (`responses.log`, `alerts.log`) start empty
  and are appended back, so they stay complete on the host. A session killed
  before its cleanup runs has its pending appends flushed by the janitor at the
  next launch. `.claude.json` and `telemetry/` are deliberate gaps, recorded in
  `docs/design.md`: paths and an email rather than project content, and
  filtering the former risks breaking Claude Code.
- The sandbox now tells the session what it allows (issue #15). `AGENT_SANDBOX_BRIEFING`
  / `[briefing] mode`, **on by default**. Each launch writes a briefing from the policy
  actually in force -- egress mode and allowlist size, session `--allow` hosts, extra
  writable and read-only paths, which projects' memory is readable, `--ssh` hosts,
  seccomp state -- and binds it read-only at `/run/agent-sandbox/briefing.md`. The
  claude profile installs `SessionStart` and `SubagentStart` hooks that inject a compact
  summary, so it arrives on every launch, on `--continue`/`--resume` and again after
  compaction: what a session is told can never be older than its launch. It says both
  halves. A blocked action is deliberate, so retrying it or routing around it only
  spends the budget; and what is open was opened on purpose, so it should be used rather
  than worked around. It ends with the escalation recipe, because a sandboxed agent
  cannot widen its own access: state what you need, what for, and the exact
  `.agent-sandbox` lines, then ask the user to run `--trust`. Names and paths only,
  never the contents of anything shared. Turning it off grants and hides nothing; it
  only stops the sandbox describing itself. A user-supplied `--settings` is merged
  rather than clobbered -- specifically the last one, which is the value Claude Code
  would have honoured, so a wrapper that overrides an earlier `--settings` behaves as
  before. No setting of theirs is overridden, because the briefing's whole contribution
  is a list of two hook entries: only `hooks` is written, and only by appending, and an
  unrecognised `hooks` shape is refused rather than coerced. `disableAllHooks` is
  respected, with a note that the briefing will then not be injected.
- `.agent-sandbox` accepts a `[seccomp]` section with `mode = on|off`, so a
  project can ask for the syscall filter the way it already pins a network
  mode. An `AGENT_SANDBOX_SECCOMP` in your shell wins, as with `[net] mode`.
  Its own section rather than a key in a shared `[security]`/`[options]`
  group: the environment variable's name is the section (plus key) uppercased,
  and `[security] seccomp` would map to `AGENT_SANDBOX_SECURITY_SECCOMP`, which
  is not the variable. `mode` also leaves room for a `profile` key if a second
  filter ever ships. With the built-in default off a project can only turn the
  filter *on*, so this cannot weaken the sandbox today.
- Opt-in seccomp syscall filtering (issue #4): `AGENT_SANDBOX_SECCOMP=on`
  loads a default-deny filter into the sandbox, Docker's default profile
  (moby/profiles, Apache-2.0, vendored under `components/seccomp/`) compiled as
  for a container with no capabilities. Every syscall not allowlisted fails
  with EPERM; `unshare`/`setns`/`mount`/`bpf`/`ptrace`-with-caps stay denied,
  `clone` is allowed only without namespace flags and `clone3` returns ENOSYS,
  so the agent cannot make its own user namespace to regain capabilities.
  `install.sh` compiles the filter on the installing host with pyseccomp in the
  proxy's Python env, against that host's libseccomp; nothing binary ships.
  Verified: the real agent completes turns under it in proxy and strict.
  The knob takes `on`/`1` and `off`/`0`, and says nothing about which profile:
  the value is the state, so it still reads correctly if the filter ever becomes
  the default. An earlier iteration on `main` spelled the on value `default`,
  which is now refused with a message naming `on`/`off` rather than treated as
  an alias -- a stale `AGENT_SANDBOX_SECCOMP=default` in a shell profile must
  not quietly launch without the filter it was asking for.
- `tests/unit/docs.bats` checks the README's knobs table against the engine in
  both directions: every engine flag, every `AGENT_SANDBOX_*` the engine reads
  and every `.agent-sandbox` section and key is documented, and the table
  claims nothing the engine no longer has. Each extraction asserts it found a
  plausible number of items, so a rename or reformat that breaks it fails the
  test instead of silently checking nothing.

### Changed

- **The seccomp filter is on by default** (issue #4). It was opt-in on the understanding
  that it added depth to capability-dropping. A probe run showed otherwise: the AppArmor
  profile `install.sh` installs for bwrap is `flags=(unconfined)` with `userns,`, and
  AppArmor profiles are inherited by children -- so every process under bwrap is exempt
  from `kernel.apparmor_restrict_unprivileged_userns=1`, the restriction that would
  otherwise stop a sandboxed agent creating a user namespace and regaining capabilities
  in it. On an installed machine the filter is not depth, it is the only control.
  `tests/live/seccomp.bats` had asserted the behaviour all along ("without seccomp
  (control) ... a user namespace can be created"); what was missing was the cause. If no
  filter is compiled for this architecture the engine warns at every launch and runs
  without it, rather than refusing a tool the user never asked to change -- `install.sh`
  only warns when it cannot build one. Asking for it explicitly
  (`AGENT_SANDBOX_SECCOMP=on`) still refuses in that situation, since what was requested
  cannot be delivered. `off` disables it.
- **Breaking:** memory scoping is now the default. Without any configuration,
  a session sees only the current project's directory under
  `~/.claude/projects/`; other projects' transcripts, todos and shell
  snapshots are hidden behind a tmpfs. Previously the default was `shared`
  (every project visible) and scoping had to be asked for with a
  `[share-memory]` section in an approved `.agent-sandbox`. The README claimed
  sessions are isolated from each other, which was true only once configured;
  it now holds out of the box. To go back to the old behaviour, set
  `memory_default = shared` in `~/.config/agent-sandbox/config` (global, so an
  agent inside the sandbox cannot set it), or list `all` under
  `[share-memory]` in the project's dot-file.
- **Breaking:** `AGENT_SANDBOX_PASSENV` is now `AGENT_SANDBOX_FORWARD`, with no
  alias. Every other setting's variable is its `.agent-sandbox` section (plus
  key) uppercased -- `[ro]`/`AGENT_SANDBOX_RO`, `[net] mode`/`AGENT_SANDBOX_NET`,
  `[conda] write`/`AGENT_SANDBOX_CONDA_WRITE` -- and this was the one exception,
  made obvious by the new knobs table putting both names side by side. Renamed
  rather than aliased because pre-1.0 is when it is free.
- README's "Knobs and flags" is now one table with a column per way to set a
  setting (command line, environment variable, `.agent-sandbox` entry) plus the
  default, instead of an environment-only table with the flags and the dot-file
  described in prose. Each column carries only the name; values, defaults and a
  link to the relevant document live in the last column. It also states how the
  three combine: hosts, paths, forwarded names and ports add up, while the
  network mode and the conda settings are taken over by the environment
  variable when set.
- README opens with a non-technical "Why" section: what the project is for,
  which two failures (an agent led astray, and an agent simply wrong) it puts a
  boundary around, why that boundary is enforced around the agent rather than by
  it (rules given to an agent drift and need repeating), and when running an
  agent sandboxed is worth the setup at all.
- README no longer claims "there is no seccomp filter"; syscall filtering is
  opt-in as of issue #4.
- `code.claude.com` (Claude Code's documentation) is in the starter allowlist:
  agents working on Claude Code configuration reach for it, and it was the most
  refused host in the author's `blocked.log`. It is a convenience host like
  `github.com`, not something an agent needs to run, so it is in the global
  starter list rather than the `claude` profile's required seeds.
- `docs/design.md` brought back in line with the code: guarantee rows for
  capability dropping and opt-in seccomp; residual risks split (capabilities,
  uid 0 in strict, seccomp/limits) and the uid-0 consequences documented;
  resolved items removed from "Open design questions" (syscall filtering, and
  per-session proxy identity, which shipped as issue #5).
- `install.sh` chooses the proxy runtime so it works from any shell state: an
  existing environment is reused only if `mitmdump --version` still succeeds
  and is otherwise recreated (it is installer-owned); a dedicated conda env is
  preferred whenever mamba/conda is available; a venv is built only from a
  regular-build `python3 >= 3.12` with `venv`/`ensurepip` (free-threaded
  builds cannot use mitmproxy's abi3 `aioquic` wheel), trying `/usr/bin/python3`
  before `PATH`'s and warning if the interpreter belongs to a conda env. This
  fixes a real outage-in-waiting: a venv built from a dev conda env's python
  stopped importing mitmproxy after that env switched interpreters, while the
  running service masked it until its next restart.
- Drop all capabilities in the sandbox (`bwrap --cap-drop ALL`). In
  `proxy`/`open`/`none` this is a no-op (bwrap is unprivileged), but in `strict`
  the agent ran inside pasta's root-owned user namespace and started as uid 0
  with the full capability set; it now starts with none, matching the other
  modes. Namespaced and host-harmless before, but an unnecessary surface.

### Fixed

- `docs/design.md` now states that `~/.claude` is writable and steers later
  sessions: `settings.json` must stay writable for `/model` and `/permissions`,
  and it can register arbitrary hook commands, so a compromised session can
  affect every later session and -- via the documented unsandboxed recovery
  path or `claude update` -- the host. No subset can be made read-only without
  breaking the feature, since `settings.json` is itself the channel. Found by
  the adversarial review (finding F2); documented rather than half-closed.
- The documentation said seccomp was opt-in / off by default; #28 had made it
  on by default. Swept every statement -- README, `docs/design.md` (including
  the residual-risk list, the trust surface, which had it flatly wrong), the
  engine `--help`, `components/seccomp/README.md`, and two `install.sh` messages
  the review missed -- to "on by default (`AGENT_SANDBOX_SECCOMP=off` disables
  it)". A `tests/unit/docs.bats` guard now pins the engine, its `--help` and the
  shipped docs to one another so the default cannot drift again silently. Found
  by the adversarial review (finding F3).
- The seccomp generator judged `minKernel`-gated profile rules against a
  hard-coded 5.15 floor instead of the host's kernel, so a rule gated above
  that was dropped even on a newer host. Harmless with the vendored profile
  (its only gate is 4.8) and the error direction was always deny, but latent: a
  future moby update adding a higher-gated allow rule would have silently left
  that syscall denied. `install.sh` now passes `uname -r`; an absent or
  unparseable kernel falls back to the floor, and an unparseable gate drops the
  rule, because the safe direction is deny and never allow. Found by the
  adversarial review (finding F4).
- `tests/unit/docs.bats` checked the whole table row for a `[section]`, so a
  markdown link in the last column could satisfy the search while the dot-file
  column said the setting did not exist. It now reads the dot-file column only,
  and derives the sections whose keys it checks instead of listing `conda net`,
  so a new key-taking section is not silently exempt. Latent until a section's
  name appeared in one of its own doc links.
- `platform.claude.com` is in the claude profile's seed allowlist. Without it
  `/login` failed with "OAuth error: proxy refused the connection": the OAuth
  flow reaches that host from inside the sandbox, and the only way to sign in
  was `AGENT_SANDBOX_NET=open`, which turns egress filtering off for the whole
  session -- a wide door for a narrow need. Found by reading
  `~/.config/agent-sandbox/blocked.log` after a failed sign-in. Existing
  installs pick it up by re-running `install.sh`, or by adding the line to
  `~/.config/agent-sandbox/allowlist.txt` (re-read per request, no restart).
- Memory scoping used the wrong project-state directory for any project path
  containing a character Claude Code rewrites. The profile mapped a path to a
  slug by replacing `/` only; Claude Code replaces every character outside
  `[A-Za-z0-9-]`, one for one. For a project like `~/work/site.com`, scoping put
  a tmpfs over `~/.claude/projects`, created and bound a directory that had
  never existed, and left the project's real memory and transcripts hidden, so
  notes did not persist and `--continue`/`--resume` found nothing -- silently.
  The scheme is undocumented, so it is now derived empirically by
  `probes/slug-probe.sh` and pinned by a unit test using a path with `.` and
  `+`; the previous tests shared the same wrong rule in their own helper and so
  passed, because bats temp paths happen to contain no dots.
- A `.agent-sandbox` `[conda] name = <env>` set `CONDA_PREFIX` and bound that
  env, but left PATH as the launching shell had it. So the sandbox got a
  contradiction (`CONDA_PREFIX` naming one env, PATH resolving another) and none
  of the pinned env's tools were found inside, defeating the documented
  "run in this conda env instead of whatever env is active in your shell".
  The env's `bin/` now takes the active env's place on PATH inside, as
  `conda activate` does, and is prepended when no env was active. The engine's
  own PATH is untouched, so it still finds bwrap, pasta and nft as before.
  Covered for all three starting points: no env active, a different env active,
  and conda's base active (the case that surfaced it).
- Strict-mode `--ssh` failed host-key verification. In strict the agent runs as
  uid 0 (pasta maps the one uid to root), so ssh resolves `~` through
  `getpwuid(0)` to root's home, not `$HOME`, and never saw the bound
  `~/.ssh/known_hosts`. The engine now also binds `known_hosts` and `config` at
  uid 0's home, so `--ssh` works in strict as in proxy. A live `--ssh` test
  covers it (the stubbed-toolchain unit test could not).
- Strict network mode (`AGENT_SANDBOX_NET=strict`) launched the agent with no
  proxy variables, so it resolved `api.anthropic.com` directly and failed with
  ENOTFOUND (strict has no DNS route by design). The strict wrapper set the
  proxy `--setenv` before the base `--clearenv`, which cleared them; the env is
  now set after `--clearenv`. Strict mode had never delivered a working proxy to
  the agent.
- `--allow` (and a `.agent-sandbox` `[allow]` line) no longer hangs the agent.
  The per-session proxy token went into the sandbox's proxy URL with an empty
  password (`TOKEN@host`), and Node's HTTP stack hangs on that, so the agent
  could not reach the API whenever a per-session allow host was set. The URL now
  carries a dummy password (`TOKEN:x@host`); the proxy addon reads the token
  from the username and ignores the password.

## 0.1.0 — 2026-09-09

First tagged version. Extracted from the author's private sandbox repository
(history preserved) and generalized.

- Engine + profiles: `claude.sh` became the provider-agnostic `agent-sandbox`
  engine with a `claude` profile; `--profile NAME` or inference from the symlink
  name. Knobs are `AGENT_SANDBOX_*`.
- `--allow HOST`: per-session egress hosts, honoured only while the session's
  owner process lives.
- Per-project `.agent-sandbox` file (trust-gated with `--trust`): `allow`
  hosts and `share-memory` for per-project memory scoping. Memory scoping hides
  `~/.claude/projects` and rebinds only the current project plus approved
  projects' memory; default stays `shared`, a global `memory_default = scoped`
  or a dot-file opts in. The trust store and global config live under
  `~/.config/agent-sandbox`, never bound into the sandbox.
- Egress proxy: blocked hosts are refused at CONNECT before any upstream
  connection; responses are streamed and HTTP/2 disabled in mitmproxy, taking
  throughput from ~1 MB/s to near-native; mitmproxy 12+ runs from a private
  environment (venv or conda) instead of the distro package.
- The proxy CA is trusted inside the sandbox only, bound over the system
  bundle; no system-wide trust and no sudo for it. Tools with private CA stores
  get the standard CA variables.
- Conda write mode bounded to the active env with a sandbox-owned package
  cache; every session gets an ephemeral `~/.cache`.
- Refusals extended: read-only binds into secret stores, and `/`, `$HOME` or a
  parent of `$HOME` as CWD or bind.
- Refusals extended again: more secret stores (`~/.azure`, `~/.config/gh`,
  `~/.local/share/keyrings`, `~/.netrc`, `~/.git-credentials`, `~/.npmrc`,
  `~/.pypirc`), the sandbox's own control plane (`~/.config/agent-sandbox`,
  `~/.mitmproxy`, `~/.local/share/agent-sandbox`, `~/.local/bin`,
  `~/.config/systemd`), and any directory that contains a protected path
  (`~/.config`, `~/.local`); one rule for CWD and for RO/RW binds.
- Fixed: the session liveness stamp recorded the wrong process's start time,
  so `--allow` never took effect and the SSH janitor could reap live sessions.
- Fixed: setting `RW` and `PASSENV` together aborted the launch (IFS leak).
- Installer split into `components/` + `install.sh.in`, bundled into a
  self-contained `install.sh`; per-profile symlinks and allowlist seeds;
  `--dry-run`; standalone `curl | bash` mode; migration from the pre-rename
  layout.
- `AGENT_SANDBOX_NET=strict` now works, via pasta (from the `passt` package)
  instead of the non-functional slirp4netns: pasta owns an isolated network
  namespace and forwards it in userspace, bwrap runs inside sharing it, and an
  nftables rule allows only the proxy on the gateway, so a tool that ignores
  `HTTPS_PROXY` has no route out (closes the raw-socket egress gap, issue #1).
  pasta's port forwarding is off both ways (its defaults would mirror every host
  port into the sandbox and publish sandbox listeners on the host).
  Needs `passt` and its AppArmor profile (added by `install.sh`) and nftables.
  In strict mode `--ssh HOST` works: the egress firewall is opened to the host's
  resolved IPv4 address(es) and its name is added to `/etc/hosts` (DNS is
  otherwise blocked); `--ssh-unrestricted` is refused, since the firewall must
  pin a named host. IPv6-only SSH hosts are not supported yet.
- Strict-mode port opt-ins: `--host-port PORT` (the sandbox may reach the
  host's 127.0.0.1:PORT) and `--agent-port PORT` (a port the agent listens on is
  published at the host's 127.0.0.1:PORT), also as `AGENT_SANDBOX_HOST_PORTS` /
  `AGENT_SANDBOX_AGENT_PORTS` and a trusted `.agent-sandbox` `[net]` section;
  TCP, 1024-65535, the sources form a union, `none` closes a direction, noted
  and ignored outside strict.
- The network mode can be set per project: a trusted `.agent-sandbox` `[net]`
  `mode = proxy|strict|open|none` line; an `AGENT_SANDBOX_NET` in the shell
  wins over it.
- `--allow` is now scoped to the session that granted it, not shared across
  concurrent sessions. The engine mints a per-session token, carries it in the
  sandbox's proxy URL (`http://<token>@127.0.0.1:8888`), and the addon grants
  the global allowlist plus only the matching live session's `--allow`. A
  concurrent session with a different token, or none, sees the global allowlist
  only (issue #5).
- A `.agent-sandbox` that was approved and then edited or deleted now refuses
  launches from that directory until `--trust` re-reviews it (or, with the file
  gone, forgets the approval). Ignoring it fell back to the defaults, which for
  memory scoping (`shared`) is wider than a scoped policy the agent could have
  removed.
- `--trust` shows the file through `cat -v` and refuses one containing control
  characters (at review and at launch), so a repo-shipped file cannot hide a
  line from the review with an escape sequence or a carriage return.
- `install.sh` is now a true install: it copies the engine and profiles under
  `~/.local/share/agent-sandbox` and points the launcher there, so the command
  no longer depends on the checkout (move or delete it and it keeps working)
  and a `git pull` takes effect on the next `install.sh`. `--dev` keeps the
  previous symlink-into-the-checkout for developing agent-sandbox; it also
  means an edit to the checked-out engine (including one a sandboxed agent
  makes to a checkout it has as CWD) is no longer a live host-code path under a
  normal install.
- Documentation: `docs/` (design and threat model, network, SSH, profiles,
  updating, troubleshooting, prior art), `AGENTS.md`, `scripts/check.sh`.
- Tests: bats suites under `tests/` (unit with a stub bwrap, integration with
  the real bwrap and a probe profile, opt-in live), run by `scripts/check.sh`;
  each guarantee in `docs/design.md` names the test that checks it. An opt-in
  end-to-end test installs for real into a throwaway HOME with a fake Claude
  binary and a `systemctl` shim, then runs the fake agent through the installed
  proxy.
- CI (`.github/workflows/ci.yml`): `scripts/check.sh` (lint, format, bundle
  sync, unit tests), and integration and end-to-end installer jobs on Ubuntu
  22.04, 24.04 and 26.04, with an allowed-to-fail real-user-systemd experiment.
