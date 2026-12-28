# Development models

A model is a set of roles, what each may do, and how they hand work to each other, as
data: `asb --init MODEL [ROLE=N ...] [--env NAME]` writes a project's files from one.
`MODEL` is a directory here or a path to your own.

A model directory holds:

- `agent-sandbox` -- the dot-file template. Its role-suffixed sections declare the
  roles: `[connect:planner-{n}]` a role with numbered instances, `[connect:supervisor]`
  a single one; `[briefing:planner-*]` is written once when the role has any instance.
  Placeholders, inside a role's own sections: `{role}` (`planner-1`), `{n}` (`1`),
  `{handle}` (`P1`; the role's initial, and `S` for a single role -- two roles with one
  initial are refused); anywhere: `{project}` (the directory's name), `{env}` (`--env`),
  `{envpath}` (that environment's prefix), `{envdir}` (the environment's directory in a
  clone: `.env`, or `--env-dir`'s, or the one the file's lines name for that clone, in
  that clone's own texts; in every other text the name the clones share, or `ENVDIR`),
  `{editable}` (each source tree the
  environment's editable installs import from, outside the project and the environment:
  the line is written once per source, or not at all; a source for which it would say
  something else than that path is not declared, and `--init` says so). Without `--env`, the `[conda]`
  sections and the lines naming `{envpath}` are not written at all; `--init` run again
  with `--env` (or `--shared-env`) adds them: the `[conda...]` sections the file lacks,
  and to each of the model's sections the file has, the environment's lines it lacks
  (one whose key the section has, with another value, is the user's and is kept) -- only
  where the model's sections hold no environment yet; in a file that has one, a line a
  section lacks is named with an `--apply` line, and nothing is written. An
  active `KEY = PREFIX` line (`prefix = ...`) naming another environment refuses the
  `--init`, before anything is written. No prefix is rewritten. A file an older `--init`
  wrote without an environment has those lines commented out: they hold none back, and
  the run names them, stale, for you to remove. A line
  `#@own LINE` is the template's only with an environment of the project's own (`--env`,
  or none), `#@shared LINE` only with one another project owns (`--shared-env`): the tag
  is stripped from the kept one and the other is dropped, in the dot-file template and
  in the purpose files alike -- the roles model drops its setup role, the Implementers'
  environment clones and the Supervisor's `write = 1` under `--shared-env`, and gives
  the Implementers and the Supervisor `{envpath}/ = copy-on-write` instead. A role with
  no `{n}` sections at all -- only `[x:name-*]` -- has its instances named at launch
  (`asb --role name-<anything>`) and no handles (so its initial may repeat another's),
  and a `[briefing:name-*]` with its own `file = PATH` gets `roles/name.md` written
  there. `[x:default]` keeps the unnamed role admitted once role sections exist. A line
  `#@ clone = TREE GITDIR BRANCH` in a role's section makes a clone of the project per
  instance (`git clone --shared --separate-git-dir=GITDIR . TREE`, on BRANCH), with an
  environment cloned from `--env` at that role's `[conda:...] prefix`, and needs the
  project to be a git repository, at its top; a model without one runs in any directory,
  a repository's subdirectory included. A line `#@ inbox = PATH` in a role's section
  makes an empty file at PATH per instance (`{role}` and the like substituted), when
  there is none: the role's inbox, which another role appends to and its watcher waits
  on (the roles model's `.asb/coord/to/{role}.md`). It is not declared: a file bound
  into a sandbox keeps its inode, and Claude Code's Write tool renames a new one over
  it, so an inbox lives in a directory a declaration binds. A line `#@ setup = ROLE`
  names the role that builds the `--env` environment: `--init` then takes a NAME not
  built yet, makes its prefix as an empty directory (for conda to create into, and for a
  declaration of it to bind), and says to launch ROLE; without one, a missing
  environment is refused. The setup role has no handle and no row in the index, and
  while the environment is not built a `#@ clone` role gets no environment: `--init`
  says so, and run again once ROLE has built it, clones it. A line `#@ scope = roles`
  makes the unsuffixed sections after it the model's common block, written once per role
  pattern of the model instead of unsuffixed -- `[connect:planner-*]`,
  `[connect:supervisor]`, the broadest pattern of each role with an instance -- each
  line as the template has it, the block's comments with the first copy, before the
  roles' own sections, so a role's own key wins; a key a role's own section of the same
  header sets is left out of that copy. Put the line before the block, and the block
  before the roles. Nothing the model writes is then unsuffixed, and it composes with
  other models in one `.agent-sandbox`; without the line an unsuffixed section is
  written as it is, once, with a new file, and reaches every role. `--init` refuses a
  model whose role patterns (`name-*`, `name`) meet a role section the file already has
  -- the same pattern, or one glob matching the other (`gh-*` and `gh-review-bot`) --
  naming both, unless the section is the model's own: `.asb/init.models`, `--init`'s
  record of the models it has run in the project, names the model, or the file does in a
  `# ---- written by` or `# ---- added by asb --init MODEL ----` line (a file with
  neither: it has a section of one of the model's single or launch-named roles). A model
  whose patterns meet those of another model the record names is refused even with none
  of that model's sections left; removing its line from the record lifts it. A model's
  patterns include its `#@own` roles (the setup role), with `--shared-env` too.
  `[x:default]` and `[x:*]` are nobody's. Any model's `--init` refuses a file that has a
  scoped model's block unsuffixed -- this model's or a shipped one's -- next to sections
  of that model's roles, as the --init before this wrote it: remove those blocks (or
  start from a fresh file) and run it again. A model the record names is not looked at
  so: its sections were per role from the start, and an unsuffixed one is yours. `.asb/.gitignore` keeps `.asb/` out of git.
  Every path the written file declares under `.asb/` is created.
- `roles/<role>.md` -- one purpose file per role, written per instance to
  `.asb/roles/<instance>.md` with the same placeholders; `[briefing:<role>]` injects it
  at every start, followed by the project's addenda, `.asb/roles/<role>.addendum.md` and
  `.asb/roles/<instance>.addendum.md` (#353), which `--init` never writes: the model's
  text is the role's general purpose and its relations to the other roles, the addendum
  the project's, winning where they differ. A section a project may sensibly override
  says so, and the file ends naming its addenda, for a role that reads it directly.
- `coord/COORDINATION.md` -- the coord index; `{instances}` becomes a table row per
  instance.
- `bin/` -- scripts the roles run, written to `.asb/bin/` executable, with the purpose
  files' placeholders (the roles model's `inbox-wait`, the watcher a role runs in the
  background with the Bash tool: docs/roles.md section 5).
- `serve/<role>.md` -- the per-turn prompt of `asb --role R --serve claude` (#277), for
  a role whose template section `[serve:<role>-{n}]` has `prompt = PATH`: written per
  instance to that PATH, with the purpose files' placeholders, and kept as they are.
- `tests` -- the project's test commands for the roles (the roles model's `iterate` and
  `final`, empty for the project to fill: docs/roles.md, "Test economy"), written to
  `.asb/tests` and kept as the purpose files are.
- `README.md` -- what the model is, and which of its "may not"s are enforced.

Run again, `--init` leaves a numbered role given no count as the file has it, and sets
one given `ROLE=N` to instances 1..N, as a first `--init` writes them: the missing ones
added, those above N removed (their sections, and the purpose files and prompts nobody
changed; clones and data left; docs/roles.md). It touches nothing else that exists,
except a purpose file, a `bin/` script, a prompt or `.asb/tests` it wrote
and nobody changed since: that one takes the model's current text (`.asb/init.sums`
records what it wrote). The changed `.agent-sandbox` or purpose file then needs
`asb --trust` again. `.agent-sandbox` is written in place, so a running role keeps it
read-only; a re-run that would replace a file mounted into a running role with the
project read-write, or remove one mounted into a running role with the project read-write
or read-only, is refused until that
role is shut down (docs/roles.md).
A purpose file kept because it changed, with no addendum, gets the
offer to move the project's text into one (the model's current text in `.asb/migrate/`;
docs/roles.md). A section that exists is never changed: a re-run reports the lines the
model gained that such a section lacks (a key it does not set, a bare line not in it;
commented-out lines count as there), with an `asb --apply` line per section to add them.
A common (unsuffixed) section is written only with a new file; the lines of one an
existing file lacks are reported the same way.
