# Updating the agent

Inside the sandbox an agent cannot update itself: the egress allowlist blocks
its download host, its install directory is not bound, and for Claude Code
`DISABLE_AUTOUPDATER=1` is set so a session never tries on its own.

For an agent asb installs (#6) -- Claude Code -- `asb claude` runs asb's own install,
the version the profile pins, never the `claude` on your PATH. Install it once, and
again to move to another version:

```
asb --install claude            # the profile's pinned version
asb --install claude@2.1.330    # another; one the profile was not tested with is said untested
```

Each version is kept beside the others under
`~/.local/state/agent-sandbox/claude/install/`, and the last one installed is the one
launches run (`install/current`). A running role keeps the one it started with: after
`asb --install` moves `current`, a launch of that role by name is refused while the
role is busy (something is joined to it), naming the version it runs and the one asked
for -- finish or `asb --role R --shutdown` it first -- and an idle role's sandbox is
replaced by one running the new version.

**Moving to a new pin.** An asb release may pin a newer version: re-running `install.sh`
never installs, updates or removes an agent -- it downloads none (only `--uninstall`
removes the agents asb installed) -- and only reports, in its Agents section, the
installed version against the pin, an older one with the command that moves to it:

```
    [warn] claude 2.1.300, pinned 2.1.321: asb --install claude moves to the pin
```

(`claude 2.1.321, the pin` once they agree). So after it brings the new pin, run
`asb --install claude` (no version: the pin) once. Until then launches go on running
the version installed before, and every launch line says so, whatever the verbosity:

```
agent-sandbox: agent: claude, running 2.1.300, pinned 2.1.321 (asb --install claude moves to the pin)
```

With the pin installed the line is `agent: claude 2.1.321`, shown only with `--verbose`.

**A version newer than the pin** that the profile's table lists has nothing wrong with it: the
report has `[ok] claude 2.1.358, tested with asb (the pin is 2.1.321)`, and a launch says so
with `--verbose` alone. One that the table does not list and that is not older is
`(untested with asb; the pin is 2.1.321)`, in the report and at every launch, with no advice
to go back: once the live tests pass with it, it goes into the table, `profiles/claude/versions`,
whose head has the steps ([tests/live/README.md](../tests/live/README.md)). `asb --status` names the version each role last ran.

With nothing installed at all, `asb claude` at a terminal asks once to install the
pin (`install claude 2.1.321 (342 MB from downloads.claude.ai)? [y/N]`); without a
terminal it refuses with the line that installs it.

**Upgrading from an asb before #6:** those ran whatever `claude` your PATH found. Now
`asb claude` asks to install it at a terminal, and otherwise refuses until you run
`asb --install claude` once, saying so. Your own Claude Code is not touched, and
`claude` at your shell is still it, updated the way its installer says
(`claude update`). A binary of your own still runs in the sandbox by its path:
`asb --profile claude /path/to/claude`.

`asb claude update` is not special: it runs inside the sandbox like any other
command, where the download is blocked and the version's directory is read-only,
so it fails. Use `asb --install claude`.

Updating agent-sandbox itself: pull the repository and re-run `./install.sh`. It is
idempotent, keeps your allowlist edits, and replaces the addon, the unit, and the
installed copy of the engine and profiles with the current ones. A plain `git pull`
alone does not take effect: the command runs from the copy under
`~/.local/share/agent-sandbox`, not from the checkout, so the re-run is what promotes
your pull. (If you installed with `--dev`, `asb` points at the checkout and a pull is
live immediately, but run `./install.sh --dev` after it anyway: see the next section.)

**asb's Python environment (#504).** Everything of asb's that is written in Python --
the join into a role's sandbox, the `copy` mode's sync, the claude profile's file
formats, the role listings -- runs from an environment of asb's own, never from the
host's `python3`: Python 3.13 or newer from conda-forge, under
`~/.local/share/agent-sandbox/python-env`, built by `install.sh` with its own
micromamba. A host needs no Python. `install.sh` reuses the environment while it is
whole and new enough, and otherwise builds a new one beside it and switches to it only
once it has been checked, so a launch running meanwhile keeps a complete one.

`asb` checks the environment at its start, before it starts or changes anything, and
refuses in three cases, each naming `install.sh`:

- **missing**: there is nothing at `python-env/current` -- install.sh has not been run
  since the update that brought the environment;
- **failing its integrity check**: `current` names a slot that is not there, its record
  does not say which Python it holds, or its interpreter or standard library is gone --
  something removed or damaged part of it;
- **older than this engine needs**: the message gives both versions (`asb's Python
  environment has Python 3.12.9, and this engine needs 3.13 or newer`) -- an update that
  raised the minimum.

In each case `./install.sh` (with `--dev` if that is how asb is installed) puts it
right. The check reads files only, so one case is met later: an interpreter that is
there but cannot start (a library it needs gone, say) is found at the first Python call
of that invocation, which then says so with the same integrity refusal -- by then the
launch may already have started something, such as its sandbox. Every line needs it, `asb
--help` and `asb --version` too, since asb's Python is what reads the line; an `asb` inside a
sandbox does not check: it runs the command that it names.

The same re-run updates the tools environment sandboxes find on PATH (`gh` by
default): `./install.sh` rebuilds it from conda-forge every time, so its packages are
the newest conda-forge has. A change to the list in `~/.config/agent-sandbox/tools.txt`
takes effect at that run too. A failed rebuild (no network, a spec conda-forge cannot
solve) warns and leaves the previous environment in place; the log of the failed run is
`~/.local/share/agent-sandbox/tools/<slot>.log`.
