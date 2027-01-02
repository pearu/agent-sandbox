# Design and threat model

agent-sandbox runs an AI coding agent inside a
[bubblewrap](https://github.com/containers/bubblewrap) sandbox with a default-deny
filesystem, an egress allowlist enforced by a host-side proxy, and an opt-in SSH broker
whose keys never enter the sandbox. This document is the trust surface: what is
guaranteed, by which mechanism, how it is checked, and, just as plainly, what is not
guaranteed.

**This document is for developers** -- of the engine, of a profile, of a model -- and
for anyone auditing what the sandbox promises. To *use* agent-sandbox, start with the
[README](../README.md); [recipes.md](recipes.md), [config.md](config.md) and
[roles.md](roles.md) are the user's documents.

## Architecture

```
 host                                             sandbox (bwrap, user namespace)
 ─────────────────────────────────────────────    ───────────────────────────────
 agent-sandbox (engine, bash)  ──── exec/launch ─▶  the agent binary (read-only)
   ├─ profiles/<name>/    (sourced)                 /usr /etc /opt /lib* /bin  ro
   ├─ session dir: owner.id, agent.sock,            /tmp /var/tmp /run /proc /dev fresh
   │   agent.pid, proxy.token, allow.txt,           $HOME  tmpfs, read-only
   │   ca-bundle.crt = system bundle + proxy CA       ├─ profile state (rw)
   └─ ssh-agent (per session, constrained key)        ├─ $CWD (rw)
                                                      ├─ $CONDA_PREFIX (ro / rw)
 agent-sandbox-mitmproxy.service (systemd --user)     ├─ ~/.cache, ~/.conda (tmpfs)
   mitmdump ≥ 12 on 127.0.0.1:PORT¹                   └─ agent.sock (with --ssh)
   ├─ components/allowlist_addon.py                 /etc/ssl/certs/ca-certificates.crt
   ├─ ~/.config/agent-sandbox/allowlist.txt           = ca-bundle.crt (bind)
   └─ ~/.config/agent-sandbox/blocked.log            env: cleared + explicit allowlist
                                                    HTTPS_PROXY=http://127.0.0.1:PORT¹
```

¹ `PORT` is 8888 unless `install.sh` chose another ([network.md](network.md#its-port)).

- **Engine** (`agent-sandbox`, alias `asb`): provider-agnostic bash, invoked by name --
  `asb [OPTIONS] CMD [AGENT OPTIONS]` (#151). It parses its own flags, takes the agent
  from CMD (a path, or a name: asb's install of the agent for a profile with an install
  recipe, #6, else looked up on PATH; resolved), selects the profile CMD's basename
  names, assembles the bwrap invocation, sets up per-session state (SSH agent, `--allow`
  file, CA bundle) and launches. Everything the agent can see or reach is decided here.
- **Profile** (`profiles/<name>/`: `profile.sh` and its dot-file): what is specific to
  one agent, behind a small contract (see [profiles.md](profiles.md)). The `claude`
  profile is the flagship.
- **Egress proxy**: a mitmproxy 12+ instance run as a systemd user service from
  a private environment under `~/.local/share/agent-sandbox`, loading the
  allowlist addon. It terminates TLS with its own CA. See [network.md](network.md).
- **Keeper** (#121): one launch per role. The first invocation of a role starts
  bwrap with a payload that only holds the sandbox's namespaces, and every app, the
  first included, is joined into it by `components/join.py` (`setns`, then the same
  capability set, `no_new_privs` and seccomp filter). A second invocation of a
  running role builds nothing: it joins. The launch's host side is a supervisor, a
  background copy of the engine, which ends the keeper once nothing is joined (after
  a two-second grace) and then does what a launch's exit did. A supervisor killed with
  SIGKILL takes the sandbox with it: bwrap's `--die-with-parent` under `none`, `proxy`
  and `open`, and a watcher of its own under `strict` (#430, see the residual risks). See
  [connections.md](connections.md#the-keeper-one-running-instance-per-role-121).
- **Session state**: `$XDG_RUNTIME_DIR/agent-sandbox.<uid>/session.XXXXXX/`
  (`/run/user/<uid>` where that variable is not set, `/tmp` where the directory is not
  there or cannot be written)
  holds the liveness stamp (`owner.id`: the keeper's supervisor's PID and start
  time), the SSH agent socket and PID, the proxy's token and lists, the bundle with the
  proxy's CA and the briefing. One
  per keeper. The directory in which a launch keeps
  its session is asb's own: no line of its may give it, or what holds it, and it does not
  start in it or above it. A janitor reaps
  orphans at every launch.
- **Installer** (`install.sh`, generated from `install.sh.in` and `components/`):
  host setup, per profile. See the repository `README.md`.

Launch order matters for the guarantees below: the base conda install is bound
before the env inside it, the CA bundle after `/etc`, `--remount-ro $HOME` after
every bind under `$HOME`, and the SSH socket and `--allow` file exist before
bwrap starts.

### Background sessions (#123)

A background session (`asb claude --bg`) hands its task to a per-user daemon that
pre-warms a pool of worker processes and dispatches the task to one. The engine does
not launch those workers, so it does not wrap them: it runs `claude --bg` *inside the
role's launch*, as a join like any other, and the daemon, its spares and its pty
hosts start there (measured on 2.1.283, `probes/claude-bg-in-launch-probe.sh`). They
are in the role's namespaces by construction, each role gets its own daemon, and
nothing of it is left once the role's launch ends.

- **The daemon holds the launch.** A keeper ends when nothing is joined; `claude
  --bg` returns as soon as the daemon has the task, so the keeper also counts a
  daemon among its processes (the profile names it: `profile_daemon_argv`, `daemon
  run` for Claude Code). The daemon does not exit when idle (measured), so a role
  that has one ends by `asb --role x --shutdown claude`.
- **The management verbs join** (`daemon`, `agents`, `attach`, `logs`, `stop`, `rm`):
  they run inside the role's launch, where its daemon is, and never start one. With
  no launch running, `agents` and `logs` answer that the role is not running and exit
  0; the others refuse. A verb needs the project's `.agent-sandbox` only to find the
  role: when an unapproved edit keeps the file from being read and exactly one role
  of the project is running, that one is meant.
- **Workspace trust.** Claude Code's trust prompt asks for a consent the user has
  given in two cases, and in those the claude profile records the project as trusted in
  the role's own config file when it is not there already, and says so, at a cold start
  and at a join. A role's session (not `default`, not a management verb) in a project
  whose `.agent-sandbox` is approved as it is (#448): writing or approving the file and
  launching the role in the folder is the consent, and roles are the launches that are
  many, unattended or served. A plain `asb claude` keeps the prompt: its user is at the
  terminal and answers once. And a `--bg`, in any role: its worker cannot answer the
  prompt, and the user running `asb claude --bg` in the folder is the consent. Never in
  the native file, and never inside a sandbox, where any file counts as approved. With
  the trust recorded, the project's own `.claude/settings.json` hooks, the `.mcp.json`
  servers that file enables, and plugins load without Claude Code's prompt, inside the
  sandbox whose policy the approval covers; `.agent-sandbox`'s review does not show
  them. No key turns it off: to keep Claude Code's prompt, run the role with `config =
  read-write` or `--preset native`, where nothing is written. One directory of asb's own
  is recorded there too, in any role: `/run/agent-sandbox`, the briefing directory, when
  the launch or join passes it with `--add-dir` for `/start`, since Claude Code 2.1.326
  and later ask about each added directory. It needs no consent of the user's: asb
  writes it, and inside it is read-only but for the summary line's directory. The record
  covers what is below it (a join's own directory) and nothing beside it.
- **What went.** The wrapper machinery that sandboxed each worker from a daemon on
  the host: `--wrap`, `CLAUDE_CODE_PROCESS_WRAPPER`, the per-`--bg` project record,
  the pool reap and the daemon restart, and the `sandbox` scope that made it opt-in
  (`--sandbox`, `AGENT_SANDBOX_CLAUDE_SANDBOX`, `[claude] sandbox`, each refused by
  name). A session runs without a sandbox only by `--preset none`, typed per launch.

### A role with no terminal: `--serve` (#277)

`asb --role R --serve claude` is a loop on the host, in the foreground, that holds R's
launch and runs one turn of R's session per change to the file `[serve:R] watch` names:
the agent with the profile's turn arguments (claude: `-p --session-id ID` the first
time, `-p --resume ID` after, `--permission-mode bypassPermissions`) and the text of
`[serve:R] prompt`. **A served role is bounded by its policy alone**: with nobody to
answer a prompt, Claude Code's permission prompts are off, which the threat model allows
-- it treats the agent as compromised and enforces every limit outside it -- and is why
the Gate, whose policy can publish, is never served. `asb --role R --summarize claude`
(#314) runs one such turn too, in a stopped role's own launch, with the engine's prompt
to read the role's conversations, memory and files and write its summary line and
`summary/description.md`: it is bounded by R's policy alone in the same way, and what it
reads and writes is what R's sessions could. A turn that exits non-zero is one line in
the role's `messages.md`, written by a rename. It is the daemon-holds-the-launch pattern
above with the engine as the daemon: the loop starts a *holder*, the engine again with
the same words, which joins the launch with a command that only waits (`--status` lists
it as `agent-sandbox-serve`); every turn is the engine again too, a join like any other,
so it gets the keeper's policy and the briefing's `--settings` with the role's
`[permissions]`. The holder knows itself by descending from the loop its record
(`<sandbox>/serve`) names. The session's id goes to `.asb/coord/R/session`; a turn waits
while any join that is not the loop's own is live (the keeper's `joined/` records, by
process descent), since two resumes of one session fork it. A signal to the loop, or the
loop losing its parent, ends the launch (`--shutdown`'s path); `--shutdown` from
elsewhere ends the holder, and the loop with it. **Nothing of the project runs on the
host**: the loop polls the watched file itself (modification time, inode, size -- the
model's `inbox-wait`, which a sandbox with the project read-write could rewrite, is not
run), touches `.asb/coord/R/alive` itself, reads the prompt through one open file whose
real path must be in the project, and writes the session id by a rename in the role's
directory, so a link planted there is replaced, never written through.

### Signals (#422, #423)

The engine's own handlers, and what each does with INT, TERM and HUP:

- **A launch's setup.** From making its session directory until it starts the keeper's
  supervisor, the first INT, TERM or HUP ignores all three, runs the session's cleanup
  once (the directory, the ssh agent, the mount-point files) and ends the launch with
  128 + the signal. A launch that ends otherwise in that time (a refusal, a failed
  start) runs the same cleanup on its way out, with the three ignored while it runs, so
  a Ctrl-C there is not taken (the cleanup is bounded by the mount-point list's 10-second
  lock).
- **The hand-over.** The session has one owner at a time: the launch until its keeper is
  live, the keeper's supervisor from then on. From the supervisor's start until the
  start's outcome is known, a signal is only recorded (a builtin assignment, no
  cleanup), and the launch acts on it then. A keeper that came up is the supervisor's:
  the launch does not join, tells the keeper to stop (`keeper/stop`, as `--shutdown`
  does, so no grace), wakes its supervisor until it has ended, with its cleanup, and
  then ends with 128 + the signal. A start that failed leaves the session the launch's:
  its cleanup runs once and it ends with 128 + the signal. A Ctrl-C during a start that
  hangs waits for the start's own bound (15 s) and is not lost. The launch says each one
  on its terminal as it comes, `agent-sandbox: SIGINT received while the sandbox starts;
  it is acted on once the start is done` (or SIGTERM, SIGHUP), from its wait for the
  start, not from the handler (#502). Before, the launch's
  cleanup ran on the session the starting keeper was given, and the supervisor's ran
  over it again (#422, R1's N3 on it).
- **`--serve`.** A signal ends the loop at its next check, and the launch with it. From
  then until it returns it ignores the three, so a flood of them neither cuts the shutdown
  short nor changes its status. A shutdown that fails (a stuck keeper) ends it at once,
  with status 1.
- **A join, `--login`, `--summarize`.** The handler only waits for one foreground
  command and decides what this process does after it.

**Bash 5.2.** A handler that runs while bash 5.2 parses a command substitution fails
(``trap: line 2: unexpected EOF while looking for matching `)'``), and bash abandons the
command it was in: for the engine, the whole run, of which only the EXIT trap still
runs. Bash 4.4 to 5.1 and 5.3 do not have this (measured: 4.4.18, 5.0.18, 5.1.16,
5.2.15, 5.2.21, 5.2.37, 5.3.0, 5.3.9). It happens deterministically when the signal
arrived during an earlier substitution of the same simple command (`v="$(a)$(b)"`, two
arguments, two assignments), so the engine runs **one substitution per simple command**
(`$(…)`, `<(…)` or `>(…)`; `tests/unit/traps.bats` checks the engine and the profiles'
scripts). What is nested in one, or in a `( … )` subshell, is expanded in the child,
where no handler is installed, and so is an element of a pipeline. The exception is a
child that arms its own handler, such as `agent_sandbox() ( … )`; the check reads such
a body line by line, so the rule holds there too. Three forms comply:

- **an assignment, wrapped:**
  `dir="$(_as_one "$(_as_state_dir)/$p/$(_as_path_slug "$x")")"` keeps the expression as
  written; `_as_one` returns the status the shell had on entry, the last inner
  substitution's, so the assignment's status is the expression's;
- **a command that leaves the shell's state alone, in a subshell:**
  `(mkdir -p -- "$(dirname -- "$a")" "$(dirname -- "$b")") || return 1`,
  `if ([[ "$(a)" == "$(b)" ]]); then`;
- **hoisted**, where neither does: a loop's words, two variables set at once, an array
  element list, a background job; a part whose status the command ignored gets `|| :`.

What is left is a signal that lands in the microseconds bash spends parsing a single
`$(`:

- **a launch's setup:** measured, three launches in 1000 sent a single TERM at a random
  moment, under bash 5.2.37 (54 in 1000 before #423). It ends with status 2 and that
  message instead of 128 + the signal, its cleanup run by the EXIT trap, nothing left
  behind;
- **`--serve`:** its loop runs a few single substitutions a second (the watched file's
  `stat` among them; bash has no builtin for it), and no flood showed it;
- **`--install`'s fetch:** single substitutions only; a hit ends the fetch, its
  temporary directory removed and nothing installed.

## Threat model

**Adversary**: the agent process and anything it runs inside the sandbox,
assumed compromised: by prompt injection through the content it reads, by a
malicious dependency it installs, or by a bug. It runs arbitrary code as your
uid inside the sandbox. Its goals: read secrets, exfiltrate data, persist on
the host, reach internal services, act as you (push code, ssh, call APIs).

**Trusted**: the kernel, bubblewrap and user namespaces, the engine (it runs on
the host, before the sandbox exists), the proxy process and its addon, systemd,
your shell, and you. In the strict network mode, also `pasta` (it owns the
sandbox's network namespace) and `nftables` (the in-namespace firewall).

**Out of scope**: kernel or bubblewrap escapes, a compromised host, side
channels, and resource exhaustion (there are no CPU, memory or disk limits).

## Guarantees, mechanisms, checks

Each row names the mechanism in the engine and how it is (or will be, in the
bats suite under `tests/`) checked. The standard harness is a stub `bwrap`
that records the argv it receives; the argv is the contract.

| Guarantee | Mechanism | Check |
|---|---|---|
| Default-deny filesystem. Only `/usr`, `/etc`, `/opt`, `/lib*`, `/bin`, `/sbin` are visible, read-only. `/tmp`, `/var/tmp`, `/run`, `/proc`, `/dev` are fresh. `$HOME` is a read-only tmpfs; only the profile's state paths, `$CWD`, the conda env, `~/.cache`, `~/.conda`, and paths you list are visible under it. | bwrap argument list built in the engine; `--remount-ro $HOME` last. | `tests/unit/argv.bats` (argv per configuration), `tests/integration/sandbox.bats` (HOME read-only, secrets invisible, host `/tmp` invisible, system read-only). A/B argv identity against the reference script was checked once at extraction. |
| Secret stores and the sandbox's own control plane never enter. Secret stores (`~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.azure`, `~/.kube`, `~/.docker`, `~/.password-store`, `~/.config/{gcloud,sops,gh}`, `~/.local/share/keyrings`, `~/.netrc`, `~/.git-credentials`, `~/.npmrc`, `~/.pypirc`) and the control plane (`~/.config/agent-sandbox`: trust store, allowlist, addon; `~/.mitmproxy`: the CA key; `~/.local/share/agent-sandbox`: the proxy runtime; `~/.local/state/agent-sandbox`: per-project state such as each project's copy of the agent's config file; `~/.local/bin`: the launcher; `~/.config/systemd`: user units) are refused as CWD and as a path declaration, read-only included, and so is any directory that contains one (`~/.config`, `~/.local`). The one exception is `~/.local/bin` declared read-only: its harm is a write (re-pointing a launcher), and read-only it puts your commands on the sandbox's PATH. And a project's conda environment under agent-sandbox's conda root, `~/.local/share/agent-sandbox/conda/envs/<project>-<hash>/<name>` and what is inside it, is declarable in any mode, as a path declaration only (never as CWD or a profile's `[agent] base`); the root, its `envs/` and a project's directory there are not. `/`, `$HOME` and any parent of `$HOME` are refused too. The list is a blocklist and cannot be complete; a path not on it that you bind is yours to judge. | `agent_sandbox/core/protected.py` (one rule for binds, CWD and the profile's base). | `tests/python/test_protected.py` (each kind, by its name and by where it leads, containing directories, siblings pass; `tests/python/test_profiles.py` for the profile's base), `tests/python/test_sessions_place.py` (the working directory), `tests/unit/proxy-launch.bats` and `world-launch.bats` (CWD and bind refusals: exit 1, bwrap never invoked). |
| Clean environment. Everything is cleared; only locale, colour hints, the profile's variables, proxy and CA variables, CUDA variables (`CUDA_HOME`, `CUDAToolkit_ROOT`, `LD_LIBRARY_PATH`), and `AGENT_SANDBOX_FORWARD` names are forwarded. bwrap itself, pid 1 inside and readable there, runs with no environment, and its options are not on its command line. | `--clearenv` plus an explicit `--setenv` for each name that a rule gives (`launch/environment.py` in `agent_sandbox/`); bwrap is executed with an empty environment and `--args` from a file in the session directory, removed once opened (`launch/start.py`, `_as_keeper_exec`; under `strict` `launch/strict.py`, which also reads the proxy token from there rather than from pasta's command line). | `tests/python/test_environment.py` (each rule; over callers at random no name but by one; the names that go in unasked, FORWARD), `tests/unit/argv.bats` (bwrap given nothing), `tests/unit/strict.bats` (the same through pasta), `tests/integration/sandbox.bats` (a host variable is unset inside, and pid 1's environment is empty). |
| Egress allowlist (default `proxy` mode). Every client that honours `HTTPS_PROXY` reaches the network only through the host proxy, which refuses non-allowed hosts at the CONNECT stage, before any upstream connection, and again per request inside an allowed tunnel. The decision is made on the destination the proxy actually dials -- the request-line authority, not a client-supplied `Host` header -- and any destination that resolves to a non-public address (loopback, private LAN, link-local/cloud-metadata) is refused before the socket opens, whatever its name, so the proxy cannot be turned into a path to host-local services. Refusals are logged. | `components/allowlist_addon.py`: `http_connect` and `request` gate `request.host`; `server_connect` refuses non-public resolved destinations (`_forbidden_destination`, `_addr_is_public`). | `tests/unit/addon.bats` (CONNECT and request refusals with a stubbed mitmproxy; the request-line-vs-Host-header gate; the resolved-destination gate for literals and for a name that resolves to a private address); `tests/e2e/install.bats` (a spoofed `Host` and an allowlisted loopback literal both refused against the real installed proxy, the loopback listener never hit). Zero upstream connects on a blocked CONNECT was verified once with a local mitmdump log. |
| Strict network mode (opt-in, `AGENT_SANDBOX_NET=strict`). The sandbox gets its own network namespace, owned by `pasta` and forwarded in userspace; an nftables rule inside allows only the proxy on the gateway -- exactly one port, the proxy's; `AGENT_SANDBOX_PROXY_PORT` only selects which, as `--host-port` does for its ports, so it adds no exposure -- and pasta's port forwarding is off both ways, so a tool ignoring `HTTPS_PROXY`, host loopback services and the LAN are all unreachable — only the proxy is. The agent is root only in bwrap's child user namespace, which has no authority over the netns pasta's parent namespace owns, so it cannot alter the firewall. `--host-port`/`--agent-port` open named TCP ports, and `--ssh HOST` opens a firewall pinhole to that host's resolved IPv4 (with an `/etc/hosts` entry so its name resolves without DNS; `--ssh-unrestricted` is refused, as the firewall must pin a named host). | `launch/network.py` in `agent_sandbox/` (pasta's words, the whole of the nft ruleset, but for the gateway's address), `launch/strict.py` (inside the namespace: the gateway from the kernel's table, the ruleset loaded, then bwrap), `launch/broker.py` (the named hosts), the userns nesting. | `tests/python/test_network.py` (each word of pasta's; over ports and hosts at random no rule but one that was asked for), `tests/unit/network-launch.bats` (no gateway, no firewall: no launch), `tests/unit/strict.bats` (the pasta/nft argv: netns, `policy drop`, only the gateway proxy, port forwarding off, ports opened on request), `tests/integration/strict.bats` (real pasta+bwrap+nft: proxy reachable at the gateway only, raw egress, host loopback and publishing a sandbox listener all blocked, ports opened on request). `install.sh` re-checks the contract on the host. |
| Per-session `--allow` hosts are scoped to their session and lapse with it. The engine writes them to the session dir with a per-session token, carried in the sandbox's proxy URL; the addon applies them only for a request bearing that token, and only while the process stamped in `owner.id` is alive (PID and start time, so a recycled PID never counts). Another session's `--allow` is not reachable. | `launch/session.py` in `agent_sandbox/` (token + hosts), `_session_allow`/`_token_from`/`_owner_alive` in the addon. | `tests/unit/addon.bats` (a host is reachable only with its session's token and while the owner is alive; dead, recycled-PID, unstamped and cross-session all denied; the CONNECT token carries into the tunnel's inner requests), `tests/unit/argv.bats` and `proxy-launch.bats` (the token is minted, stored 0600, and set as the proxy URL's userinfo; no role is given the sessions' directory), `tests/python/test_proxy_session.py`. Verified live once: alive 200, owner killed 403. |
| The proxy CA is trusted inside the sandbox only. A launch makes (system bundle + the CA's certificates) in its session's directory, binds it over `/etc/ssl/certs/ca-certificates.crt` and points the CA variables of tools with private stores at it. Nothing of the CA's file but its certificates goes in. The host trust store is never touched. | `launch/session.py` in `agent_sandbox/`; `_as_ca_check` says when a running role's bind was detached by the host replacing the file (a join and `--status`). | `tests/python/test_proxy_session.py`, `tests/unit/proxy-launch.bats`, `tests/unit/helpers.bats` (`_as_ca_check`), `tests/integration/sandbox.bats` (bundle inside is the system bundle plus the given CA; plain system bundle with a warning when the CA is missing), `tests/integration/keeper.bats` (the bind taken off under a running role: loud at a join and in `--status`). Python 3.14 strict verification through the live proxy was checked once by hand. |
| SSH keys never enter. `--ssh HOST` starts a per-session ssh-agent on the host, loads the key with an OpenSSH destination constraint, and binds the socket and ssh's public files read-only: `known_hosts` and `config`, also at uid 0's home, and each loaded key's `KEY.pub` at its place. The agent refuses to sign for any other host. ssh's configuration, with every file that it includes, and `known_hosts` are judged before any program of ssh's runs on the host: each lies where no sandbox can be given to write, or the launch is refused. No command that the configuration names is run on the host: `ssh -G`, which would run that of a `Match exec`, is started with `false` for its shell. What is bound is what was judged, by its opening, and so is a key that is loaded from a directory that a sandbox can be given. Teardown kills the agent and removes the socket. | `launch/ssh_files.py` and `launch/broker.py` in `agent_sandbox/`; `_as_session_cleanup`. | `tests/python/test_ssh_files.py`, `tests/python/test_broker.py`; `tests/unit/ssh-launch.bats`; `tests/integration/ssh.bats` (generated host key: constrained key listed inside, `~/.ssh` and the private key invisible, known_hosts read-only, agent dead and dir gone after exit; unknown host refused before any session exists). |
| Concurrency-safe sessions. Each keeper gets its own directory; the janitor reaps only directories whose owner (PID and start time) is gone and never touches unstamped or live ones. | `_as_session_begin`, `_as_session_sweep`; the keeper's supervisor restamps the directory as its own. | `tests/unit/helpers.bats` (`_as_session_sweep`), `tests/unit/keeper.bats` (the supervisor owns it, and it goes with the keeper), `tests/integration/ssh.bats` (janitor at launch; `--ssh` and `--allow` share one dir). |
| One launch per role. Two invocations of one role at once are one sandbox: the second is a process joined into the first one's launch, in the same mount namespace, so there is never a second set of mounts -- in particular never two overlays over one upper layer, which overlayfs calls undefined. A joined process is the launch's equal in mounts, uid and gid, capabilities, `no_new_privs` and seccomp, the filter being the keeper's own copy of the one the launch had, so no `install.sh` run changes what a join gets; its environment is the launch's but for the terminal's variables. Policy is fixed when the launch starts: a join that sets a knob to a value other than the running one is refused, naming it, while anything is joined; an idle launch in its grace is replaced instead. A join parses the keeper's copy of the approved dot-file, so an unapproved edit to the live file refuses it only when the role has to be read from that file. The launch ends once nothing is joined, never while a join is in progress. | `_as_keeper_*` in the engine (the lock, the record, the supervisor, `_as_keeper_admit` for the policy), `components/join.py` (the `setns` chain, the bounding set, `no_new_privs`, the filter). | `tests/unit/keeper.bats` (a second invocation builds nothing and joins; the policy rule per knob; the dot-file warning; the terminal's variables; a failed start), `tests/integration/keeper.bats` (real bwrap: one mount namespace and one superblock for two sessions; the joined process's status lines and mounts equal the launch's, with the real filter; the environment split; stores shared; the keeper outliving any one join and ending after the last; a join during the grace; Ctrl-C; `proxy` and `strict`). Mutation-checked: the policy check, the terminal variables, the recount, the join's filter and the join count. |
| Self-update runs on the host, never inside. `claude update` typed at your shell is Claude Code's own, since nothing shadows `claude` (#151); `asb claude update` runs inside like any command, where the download is blocked and the versions directory is not bound. `DISABLE_AUTOUPDATER=1` inside. | The profile's `[env]`. | `tests/unit/profile-claude/profile-claude.bats` (`asb claude update` is joined like any command). |
| Per-project policy is trust-gated. A project's `.agent-sandbox` (allow hosts, memory scoping, paths, environment, conda, network) is honored only once approved, its SHA-256 and its content recorded -- with every purpose file and addendum that a launch can brief a role from (#222), so an edit to one is an edit to the policy; what cannot be read is not approved, nor is a link. The review is part of the launch (#143): with a terminal, a new, changed or missing file is shown -- a changed one as a diff from the approved content -- and asked about, yes approving and launching, no launching nothing; without a terminal the launch refuses, and `--trust` is the same review without a launch. A new file refuses too, rather than being ignored. The file is read-only inside the sandbox (a built-in path declaration; `copy` may be declared, `read-write` is refused; not under `native`), so the agent is never its author. The engine writes an existing file in place (`--init`, `--apply`, `--setup-remote`'s policy), never by a rename over it: a rename detaches the read-only bind of the file in a running sandbox, and where the role has the project read-write the path then leads to the host's new file, writable (#389); in place, the bind holds and the role sees the new text, read-only. Inside a sandbox -- pid 1 is bubblewrap, not merely the marker set -- there is no gate: a nested sandbox only narrows. Refusing rather than ignoring matters because ignoring would fall back to the defaults, and a default can be wider than the policy you approved (a project pinning `[net] mode = strict` would drop to the default `proxy`). So the agent can neither grant itself anything nor quietly regain the defaults. The review shows as `cat -v` does each character that does not print or shows as nothing, and in a locale that is not UTF-8 all that is not ASCII; and a file containing control characters is refused at review and at launch, so no line can be hidden from the reviewer -- the dot-file, and each purpose file and addendum it names (#534), the message naming the one refused; a carriage return directly before a newline is allowed (a CRLF line end hides nothing, and reads as its LF twin), one anywhere else is not. The trust store and global config live under `~/.config/agent-sandbox`, which is never bound into the sandbox. | `agent_sandbox/core/approval.py` (what is covered, the record, the standing), `agent_sandbox/trust/` (the review, the question, the yes), `agent_sandbox/launch/file.py` (what is in force, and no control character in it), and in the engine `_as_standing`, `_as_dotfile_trusted`, `_as_inside_sandbox`, `_as_line`, the gate at launch, the built-in `./.agent-sandbox` declaration, `_as_dotfile_write`. | `tests/unit/gate.bats` (what each standing of the file lets a launch, a verb, `--check`, `--roles` and `--setup-remote` do; nothing but the package's one word, with status 0, is an approval), `tests/python/test_approval.py` (what an approval covers, held against what real launches brief a role from; what cannot be read; every write that fails), `tests/python/test_review.py` (what is shown, the question, a yes only of what was shown; no program that the project's `.git/config` names is started), `tests/unit/dotfile-review.bats` (at a terminal: new shown whole, changed as a diff, missing offers to forget; no records and launches nothing; a join is asked and joins under the keeper's policy; `AGENT_SANDBOX=1` on the host keeps the gate; read-only bind, `copy`, `read-write` refused, not under `native`), `tests/integration/dotfile.bats` (unwritable inside under the real bwrap; `copy` writable and the project's file untouched; the engine inside knows it and needs no approval), `tests/unit/dotfile.bats` (unapproved refused with a pointer to `--trust`; an edit and a deletion refuse to launch, bwrap never invoked, until `--trust` re-approves or forgets; an approved file adds allow hosts; `--trust` records the hash and offers to git-ignore; a file with an ESC sequence or a carriage return not before a newline is refused at review and at launch, UTF-8 is accepted, and in a UTF-8 locale shown as it is where it prints; `--apply` and `_as_dotfile_write` keep the inode), `tests/unit/dotfile-crlf.bats` (#534: LF, CRLF and mixed line ends accepted and every other control character refused in the dot-file, a purpose file and an addendum, at review and at launch, by the file's own name; a CRLF dot-file reviewed, approved, checked and launched as its LF twin, over --init's corpus), `tests/integration/init-running.bats` (real bwrap: a role with the project read-write sees `--apply`'s and `--init`'s new text, the bind still there and the file unwritable). Mutation-checked: the in-place write turned back into a rename. |
| Declared paths are fixed for the role; it cannot choose which host path a later launch binds. A declaration's access governs what is inside its path, not the path: in every mode, `read-write` included, the role cannot rename, remove or replace the declared path, the directories on the way to it that it has read-write from the host, its source, or the directories on the way to the source wherever a read-write host mount shows them. The declared path is a mount point already; every other one is bound onto itself at launch (a pin; a single-file source a self-bind too), so the kernel refuses its rename or removal (EBUSY). A symbolic link `P -> T` on a declared path's or a source's way, or inside a directory bound plainly from the host, is the declaration it implies, `P = MODE outside:T` (MODE what P has without the link); where it would hand the role a host object outside its view it is asked about on its own, one question per link (`--trust`; a launch at a terminal asks, one without refuses), recorded per project in the trust store with its mode, and asked again when new or changed or used with another mode (one the scan found is resolved again at every launch and, changed, left unbound until the next review); a declaration the user wrote for that path and source asks nothing; a declaration (the user's or a channel) naming a path whose link leads to what the view shows, in a mode that is enough for it, asks nothing and keeps its mount, at the target's own path with the declaration's mode, fixed there; no link changes what a line gives its own place or what lies below it, so where another mount stands at the target there is none for the link; a link no declaration names whose target the view shows, with any access, is ordinary content; nothing is read, copied, hashed, bound or made through it before. bwrap cannot mount on a link, so the mount goes to T's own path (a link in a host directory, kept; the chain's links the view does not show made again inside) or covers the link (in a directory of the engine's; a place that another link's directory would lead elsewhere refuses the launch). Links inside plainly bound directories are found by a scan during the review, never at a launch. A source is one the mode reads or binds, fixed from the first launch that finds it there. What is beside a declared path is governed by the declaration covering it (`project = ...` for the rest of the project); one source shown at two paths with different access is valid, each path its own; a hard link of a read-only file that a read-write single-file mount shows is warned of, never refused. The role's way out, said in the briefing: ask the user to rename, move or remove on the host and, where needed, update the dot-file and relaunch. Every decision is made on the final view; pins placed before every bind beneath them, parents first; none under `--preset native` (the exception: parity with no sandbox), inside a read-only mount, or a `copy-on-write` mount's directory its source has (one only the role's layer has is pinned with the layer's own directory). Measured first in real `--init roles` launches (the Supervisor's and setup role's `mv .asb .asb.moved` moved the directory on the host), then for a replaced source (a link to an undeclared `~/secret`, bound read-write at the next launch). | the package's one question of a launch (`agent_sandbox/launch/mounted.py`, which writes the briefing's line too): the list replayed (the final view: the mount that shows at a path is the latest at or above it, `core/mounts.py`), then the links (`launch/links.py`), then the pins (`launch/pins.py`), each path followed link by link once (`core/ways.py`); a list it cannot read refuses the launch; bwrap is started by `launch/start.py`, which opens what was judged | `tests/python/test_pins.py` and `test_launch_links.py` (which directory is pinned, where a pin and a link's mount stand, what each link asks, by clause and over trees and lists at random beside the kernel's own following), `test_mounted.py` (the order, the view, the review that goes by it, what is made) and `test_start.py` (what bwrap is handed); `tests/unit/ro-pins.bats` (whole launches: the two pins of a file two levels down and none where there is nothing to fix, under `native` too; the key side and the source side in every mode; a link to what the role has, one that is asked about, one in a declared directory that is one; the `roles`, `github` and `market` models' pins per role, exact, under each model's preset with and without the changelog file and under a linked `$HOME`), `tests/unit/briefing.bats` (one computation per launch in each network mode), `tests/python/test_briefing.py` and `test_briefs.py` (the briefing naming the fixed paths and the way out), `tests/integration/ro-pins.bats` (real bwrap: rename and removal of each pinned directory refused and the host unchanged, for each mode; the measured leak closed for `read-write`, `copy` and `copy-on-write` -- the source cannot be renamed or replaced, the next launch binds it; a single-file source written in place, its rename, removal and temp-file replace refused; the key's directory fixed for a `read-write` or `read-only` `outside:` directory, content beside it as the project allows; the links as implied declarations (`tests/integration/profile-claude/links.bats`: the dotfiles case per preset and with an account, a linked directory, cache and chain, the `--trust` scan, the former leak shapes refused without a terminal with nothing read through them); a channel whose source the profile relocates fixed in every mode that reads it, a link on its source's way outside the view asked about, an `own` one neither, a missing one's directories made nowhere and the link the role then puts there asked about, refused without a terminal; the first launch's new directories on the way pinned; a source shown read-write elsewhere launching, the write as declared; hard links; the roles model in normal operation -- inbox by temp file and rename, messages.md, git commit/branch/checkout/stash/merge in the Supervisor's tree and an Implementer's clone; a pin beside a copy-on-write directory, ordinary work inside and beside a pinned directory, a join, the Supervisor's `.asb` layout), `tests/integration/init-running.bats` (`--init` with pinned roles running, a self-bound source replaced by `--init`). |
| Memory is scoped per project by default. Two channels cover `~/.claude/projects` (#196): `projects`, every project's state, is the role's own store under every preset but `native`, so a session cannot read other projects' notes or transcripts; `memory`, this project's `projects/<slug>/memory/`, is the role's own under `isolated` and `inherit` and the native memory under `shared` and `native`. Channel paths and declarations are bound by depth, outer first, so `projects`, this project's conversations (`transcripts`) and its memory nest, each at its own mode. "The current project" is the session's directory: the engine binds that directory and not its parents, so a session below a repository root has no `.git` in view and Claude Code keys its memory to the directory, not the repository -- subdirectories of one repository are separate projects inside the sandbox, though they share one memory natively. `[share-memory]` is sugar: a path P is the declaration `{base}/projects/{slug:P}/memory/ = read-only sandbox:P` -- P's default role's store, from its record of its last launch, or P's native memory if it never ran sandboxed (#200), a wildcard is expanded at launch to the matching projects whose memory resolves, `all` is `projects = read-write`; a share naming the current project is dropped. | `agent_sandbox/launch/plan.py` (one pass by depth: channels, declarations, the per-session scratch), `agent_sandbox/launch/given.py` (what `[share-memory]` declares), `agent_sandbox/core/stores.py` and the per-launch record (`sandbox:`; no link below another role's store is followed), `{slug:PATH}` in `agent_sandbox/core/connect.py`; the `projects` and `memory` channels and their `[preset:...]` rungs in `profiles/claude/agent-sandbox`. | `tests/unit/transcripts.bats` (memory inside the transcripts store inside the projects store, by depth; the native memory bound back under `shared`; `copy-on-write`), `tests/unit/dotfile.bats` (a share read-only, a wildcard, the current project dropped, `all`, the slug scheme), `tests/unit/connect.bats` (declarations nested by depth; a channel inside a declaration keeps its mode), `tests/unit/sandbox-source.bats` (the record, a store by mode, no record as native, the refusals, shares and wildcards through `sandbox:`), `tests/integration/profile-claude/memory.bats` (real bwrap: other project invisible, shared `memory/` read-only, current writable; under `inherit` the native memory out of view and a write kept in the role; a reviewer reading its implementer's memory read-only). |
| Conda write mode is bounded. Only the active env becomes writable; the base install, other envs, conda itself, its shell hook and the host package cache stay read-only. Downloads go to a sandbox-owned cache, in every mode (#219), so an env written by path keeps its downloads across launches too. The base, the env and that cache are judged, opened and bound as a declared path is. | conda block in the engine; `CONDA_PKGS_DIRS`; `conda` in `agent_sandbox/launch/plan.py`. | `tests/python/test_launch_conda.py`; `tests/unit/argv.bats` (bind order and modes), `tests/integration/conda.bats` (fake layout: env writable only in write mode; base, other env and host cache never; sandbox cache first and writable in both modes). A real nested `mamba install` was checked once at extraction. |
| All capabilities are dropped. The agent's effective and bounding capability sets are empty in every network mode, so a setuid binary or a capability-checking syscall gains it nothing. Needed most in `strict`, where bwrap runs inside pasta's root-owned user namespace and would otherwise start the agent as uid 0 with the full set. | `--cap-drop ALL` in the base bwrap arguments. | `tests/python/test_world.py` (the flag is in the words of every launch), `tests/unit/argv.bats` (and so in the argv). Confirmed on a host that a root-in-userns bwrap goes from `CapEff: 000001ffffffffff` to `0000000000000000` with it. |
| Cross-session state is isolated, unconditionally. The `projects` channel covers `~/.claude/projects` and leaves the rest of the state directory readable, and most of it is keyed by session rather than by project. The per-launch parts are replaced by a tmpfs at every launch: `session-env`, `sessions`, `jobs`, `shell-snapshots`, `debug`, `paste-cache`, `backups` (config snapshots that kept purged projects, #75), `feedback-bundles` (unsent bug reports, #80), `image-cache` (images attached up to 2.1.274, which later versions keep under the fresh `/tmp`, #77), and `daemon`, the background supervisor's control key and its roster of other sessions, a channel between sessions rather than this session's state. The rest are channels since #120, each the role's own under every preset but `native`: `transcripts` -- this project's conversations under `projects/<slug>/`, `file-history` (verbatim file contents -- 40M across twelve sessions and thirty projects on one developer machine), `plans`, `history.jsonl` (every prompt typed anywhere), `usage-data` (`/insights` reports and their per-session analysis, #79) -- `agent-memory` (subagent memory, kept per subagent rather than per project, the role's own under `isolated` and `inherit`, #74) -- and `logs`, what the user's own hooks write (`responses.log`, `alerts.log`). Nothing is merged back into the native state when a launch ends. A role starts with none of the native history; `transcripts = seed-only` seeds it once, the prompt history filtered to this project's records by the JSON `project` field, so another project's records cannot pass. The project's memory, inside `projects/<slug>/`, is the `memory` channel, bound on top of the role's store by depth. What is left visible in `~/.claude` is visible on purpose (`ide` exists to let Claude Code work from inside a sandbox; a GitHub login in `gh` is a channel, `own` unless asked for, #88), and `[claude] hide` is there for a user who disagrees about a particular path. The list is ours to maintain and will lag what upstream adds -- `ide` appeared after this isolation was built. | `agent_sandbox/launch/plan.py` (the tmpfs mechanism); `[agent] hide` in the claude profile's dot-file (which paths); the `transcripts` and `logs` channels in `profile_channels`, `_claude_history_view` for the seed filter. | `tests/unit/isolation.bats` (tmpfs for the per-launch parts, the role's stores for the rest, a canary from another session absent, nothing merged back), `tests/unit/transcripts.bats` (every preset, the seed filter, memory inside, two roles), `tests/integration/profile-claude/isolation.bats` (real bwrap: a canary in another session's `file-history` and `plans` unreadable from inside, the session's writes persisting to the next launch in the role and never reaching the host). |
| The config file `.claude.json` is the `config` channel (#119): one file following its mode. The native file holds the account, the user-level `mcpServers`, app state, and one entry per project (trust, allowed tools, project MCP servers, the last opening prompt). Under `inherit` and `shared` the role gets its **own copy**, `seed-only`: seeded once with every top-level key and only this project's entry, kept under `~/.local/state/agent-sandbox/claude/<slug>/<role>/config/` (a control path, never bound in), and after that Claude Code's alone -- the engine never reads or writes anything inside it again, `mcpServers` included. `own` (under `isolated`) starts from `{"hasCompletedOnboarding": true}`; Claude Code runs on it beside the credentials file and rebuilds the account block itself. On a bare `{}`, 2.1.285 runs its first-run onboarding, whose login step asks for a login although the credentials are valid (measured 2026-10-12 on that version natively: `{}` and `{"oauthAccount": ...}` ask, `{"hasCompletedOnboarding": true}` runs logged in; 2.1.296 does not ask on `{}`). `read-only`/`read-write` bind the native file whole, valid but not advocated; `native` binds and relocates nothing. The file is bound **inside** the state directory at `~/.claude/.claude.json`, with `CLAUDE_CONFIG_DIR` pointing Claude Code there, because Claude Code writes it through a lock directory and a temp file created beside it, and beside the read-only `$HOME` those failed silently: before this, every write a sandboxed session made to it was lost while the session reported success. The rename onto the bind mount fails and Claude Code rewrites the file in place; that write is not atomic. `user-mcp` is removed and refused, naming `config = own` (#132). `telemetry/` stays a deliberate cap: no project paths were found in it. | the profile's `outside:`, `filter:` and `start:` (`agent_sandbox/launch/plan.py`, made and read by `made.py`; its rung under a preset is `agent_sandbox/launch/given.py`'s), filled from `profiles/claude/agent-sandbox` (the `config` channel's section and `start:` template, the `[preset:...]` rungs, the `[env]` pins); `profiles/claude/profile.sh` (`_claude_config_filter`, `_claude_config_prepare`: the base's own config file when `CLAUDE_CONFIG_DIR` is set, and `native`); asb's state directory is one of the places of `agent_sandbox/core/protected.py`, and the empty mount-point files bwrap creates on the host are listed in `<state>/placeholders` (`_as_placeholder_register`) and removed by the last session out that holds them (`_as_placeholder_release`), never while another live session still has one mounted. | `tests/unit/config-channel.bats` (every mode, the filter, the presets, the migration, reset, a missing Python environment and a failing view, the `user-mcp` refusal, the native `mcp` routing), `tests/unit/argv.bats` (the bind and the variable), `tests/python/test_protected.py` (the state dir is refused), `tests/integration/profile-claude/config-file.bats` (inside: the role's filtered seed, the write lands in the store and the native file is byte-identical; at `read-write` it lands in the native file). |
| The sandbox tells the agent what it allows. Each launch writes a briefing from what it decided and mounted -- egress mode and allowlist size, the hosts added for the session, extra writable and read-only paths, which projects' memory is readable, `--ssh` hosts, seccomp state -- bound read-only at `/run/agent-sandbox/`, plus the recipe for asking the user to open something. Names and paths only, never the contents of anything shared. On by default: the sessions that most need it are the ones nobody configured. | `agent_sandbox/launch/briefing.py` has the text and `briefs.py` the launch's values for it; a briefing that cannot be written refuses the launch. `session()` of the claude profile's module delivers it as `SessionStart`/`SubagentStart` hooks via `--settings`. Hooks rather than `--append-system-prompt`, which switches system-prompt snapshotting off; with snapshotting on a recorded prompt is reused until compaction, so a resumed session would keep describing a policy the user had since changed. A hook is re-run every launch, resume and compaction instead. Claude Code honours only the last `--settings`, so a user-supplied one is merged (`profiles/claude/profile.py`) and ours is the only one left; if the merge is refused the user's is kept and the loss is announced. Its file is read by one opening, through no symbolic link but the user's own, and is refused else. For a role, not `default`, the same file turns `/auto-mode-setup` off (`"skillOverrides": {"auto-mode-setup": "off"}`), as its dialog would hold an unwatched role and its result goes to the account's shared `settings.json`, past the reviewed policy. | `tests/python/test_briefing.py` and `test_briefs.py` (each sentence, and beside the mounts of one launch; both hook payloads; the canary never read out of a shared project), `tests/unit/briefing.bats` (binds and flag present and read-only, `off` suppresses everything, dot-file and knob precedence, an unknown value refused), `tests/python/test_profile_claude_session.py` (a user's `--settings` merged, and kept where it cannot be) and `test_words.py` (the links on its way). |
| Syscall filtering. With the filter on (the default) every syscall not on an allowlist fails with `EPERM`: `unshare`, `setns`, `mount`, `pivot_root`, `chroot`, `bpf` and the capability-gated `ptrace` family stay denied, `clone` is allowed only without namespace flags and `clone3` returns `ENOSYS`, so the agent cannot create a user namespace to regain capabilities. On by default (issue #4). It is not merely defence in depth on a machine where `install.sh` ran: the AppArmor profile it installs for bwrap is `flags=(unconfined)` with `userns,`, and an AppArmor profile is inherited by children -- so every process under bwrap is exempt from `kernel.apparmor_restrict_unprivileged_userns=1`, the very restriction that would otherwise stop a sandboxed agent creating a user namespace. With the filter off, nothing else does. Found by a probe run, 2026-09-11; the behaviour was already asserted by `tests/live/seccomp.bats` ("without seccomp (control) ... a user namespace can be created") but its cause was not written down. If no filter is compiled for the architecture the engine warns each launch and runs without it, rather than refusing a tool the user never asked to change. | Docker's default seccomp profile (vendored, Apache-2.0) compiled *as for a container with no capabilities* by `components/seccomp/gen-seccomp.py`; `install.sh` builds it per machine against that host's libseccomp; bwrap gets `--seccomp` with a descriptor that `launch/start.py` opened on the keeper's own copy of the installed filter, taken at its start (`<sandbox>/keeper/seccomp.bpf`, bound into no sandbox but `native`'s, whose `$HOME` is the host's), which every join applies too: a running sandbox keeps the filter it was launched with, and an `install.sh` run applies to new launches only. A copy that cannot be taken refuses the launch. | `tests/python/test_network.py` (which filter a host has, per-arch, none when it is off; what refuses), `tests/unit/seccomp.bats` (on by default, and the warning where there is no filter; the keeper's copy: bwrap and the joins read it, a join after the installed filter was replaced or removed, a copy that fails, never bound but under `native`, gone with the keeper), `tests/unit/strict.bats` (the same through pasta), `tests/integration/keeper.bats` (a join under the launch's filter after the installed one was removed, then replaced), `tests/live/seccomp.bats` (filter active inside; creating a user namespace refused, versus a control launch), `tests/live/agent.bats` (the real agent completes a turn under it, in proxy and strict). |

### Running something other than the agent: `--exec`

`--exec CMD [ARGS...]` runs CMD in place of the agent, in the sandbox the profile would
have built for it. It is a deliberately small mechanism -- every launch is a keeper that
the command is joined into, and `--exec` substitutes only the command joined -- which is
what makes it **a simple but reliable way to run a command in an environment identical
to a sandboxed agent session**. Identical is meant literally: the same binds,
environment, PATH, network mode and allowlist, seccomp filter, state isolation and
per-project `.agent-sandbox` policy, because they are computed by the same code before
the command is chosen. A shell there is the agent's sandbox with a different entrypoint,
which is why it needs no profile-composition machinery. Beside a running agent of the
same role it is not even a copy: it is a process in that agent's own sandbox. That makes
it the tool of choice for inspecting or reproducing what a session sees, and for hosting
agent sessions inside one sandbox: the agent binary stays bound read-only, so an agent
started from within runs natively there.

Two dispatches are bypassed under `--exec`, because each interprets the first argument:
the management verbs (`agents`, `daemon`), and the profile's words for a session, whose
`--settings` would corrupt an arbitrary command line. `briefing.md` is still bound
read-only.

**Scope note.** A project's `.agent-sandbox`, once approved, grants its policy to
whatever `--exec` runs there, not only to an agent session. This is not an
escalation -- the user already has full access to their own host, and types the
command themselves -- but the trust review's scope is properly read as "this
policy, for what I run in this project", not "this policy, for the agent".

### The host's GPUs

The sandbox's `/dev` is bubblewrap's minimal one (`--dev`), so a GPU is passed in on
purpose: its device nodes are bound with `--dev-bind` (`/dev/nvidia*`, `/dev/kfd`,
`/dev/dri`; `AGENT_SANDBOX_GPU_DEVICES` names others), and `/sys` read-only, because the
NVIDIA management library reads the devices' PCI records there -- without it, measured,
"GPU access blocked by the operating system". On by default, since an agent that builds
and tests GPU code needs it; `[gpu] mode = off`, per role, keeps all of it out. Measured
2026-10-06 on a host with two NVIDIA GPUs: `nvidia-smi` lists both, the CUDA driver API
initialises, makes a context and allocates, and a PyTorch CUDA matmul runs, with the
default syscall filter on; without the nodes, "no CUDA GPUs are available". What it
grants: the GPUs themselves (their memory, compute, and whatever the driver exposes
through its ioctls), and a read-only view of the host's hardware description in `/sys`.

Which nodes are the GPUs' is the policy's: `[gpu] devices = NODE ...` (#335), per role
with `[gpu:<role>]`, replaces the default list, and `AGENT_SANDBOX_GPU_DEVICES` in the
launching shell wins over it. It is how two roles on one host get a card each: measured
2026-10-31 on a host with two NVIDIA cards, binding only `/dev/nvidiactl`,
`/dev/nvidia-uvm`, `/dev/nvidia-uvm-tools` and `/dev/nvidia1` shows that card alone to
`nvidia-smi -L` and to PyTorch (one device, numbered 0, a CUDA computation runs); with
no `/dev/nvidiaN` bound PyTorch counts none; `/dev/nvidia-modeset` and
`/dev/nvidia-caps` are not needed for CUDA. The split is enforced by the nodes, not by
`CUDA_VISIBLE_DEVICES`, which a process inside can change. `/proc/driver/nvidia/gpus`
still lists every card's bus (information, not access). A `--dev-bind` of any path is a
widening, so an entry must be under `/dev/` and have no `..` component; the review says
and drops any other, and prints each list as written.

### A sandboxed ssh login: the `sshd` profile

`asb --profile sshd --role NAME` (#335, [sshd.md](sshd.md)) makes the agent an
unprivileged OpenSSH server, so another machine logs in to the account inside the
role's sandbox. It is built from the mechanisms above, not beside them:

- **sshd holds the keeper.** It is the agent joined into the role's launch, so the
  launch lives as long as the daemon, a job a session detaches survives its session, and
  `--shutdown` ends the sandbox with every session and job. A login shell that joined
  per session could not carry a detached job past the keeper's grace (measured).
- **A proxy of its own, and the session directory in the role's store.** logind removes
  `/run/user/UID` at the account's last logout and stops its user manager with the proxy
  unit (pam_systemd(8)); such a launch outlives its owner's login, on an account that
  may never log in. So every launch runs the installed mitmdump and addon as a child of
  the keeper's supervisor, on the account's port or the next free one, and keeps its
  session directory (the proxy token) under the role's store, which is never bound in.
  No linger, unit or root.
- **The launch's environment is handed over per session.** sshd gives a session an
  environment of its own; the profile's agent writes the launch's (proxy URL with its
  token, CA variables, PATH, the policy's `[env]`) into one `SetEnv` line before
  exec'ing sshd.
- **`/etc/group` without the `tty` line**, bound over the system's: a pty's `chown` to
  gid 5 fails in the user namespace, and with no `tty` group sshd uses the user's own.
- **sshd listens on `0.0.0.0` inside.** A 2026 passt delivers a connection from the
  host's loopback to the namespace's own address; the namespace is private, so only the
  published port is reachable.
- **The policy is the project's `.agent-sandbox`**: `strict` and exactly one agent port
  are required, `[sshd] authorized-keys` names the keys that may log in (copied at each
  launch into the role's store, bound read-only with the host key and the generated
  configuration), and the configuration turns off PAM, passwords, forwarding, tunnels,
  user rc files and user environment.

## Residual risks

Stated plainly. These are what the adversary above can still do.

- **A bind protects a name, not a file with several names (hard links).** What the user
  declares read-write is writable under every name that declaration shows: another name
  of a read-only file in a read-write directory, or declared read-write itself, lets the
  role write the file, and the read-only name shows the change. That is the declaration
  doing what it says, not a leak the engine closes. The one cheap case is said: a
  read-only single file with more than one link whose identity is a read-write single-file
  mount's of the same launch gets one warning line, and the launch goes on. Nothing is
  looked for in read-write directories or inside read-only directories (it would take a
  tree walk at every launch). The shipped models make no hard links (their clones share
  objects through `git clone --shared`).

- **The admin's script of `asb --setup-remote` carries code from a checkout to root on
  another host.** Where a remote host needs root (#344), the script embeds install.sh's
  AppArmor profile texts and, for the bubblewrap rebuild, install.sh itself, taken from
  the engine's own checkout or the one `install.sh` ran from. A checkout a sandbox can
  write to -- one that is a session's working directory -- is then a path from that
  sandbox to root there, at the admin's next run. The script names the checkout, its
  `git describe` (`-dirty` when it has local changes) and install.sh's SHA-256 in its
  header; asb never runs it, so it is read first. Run the command from an install whose
  checkout no session has open read-write.

- **`asb --setup-remote` installs code from a checkout as the remote's account.** The
  account's part (#344) carries a `git archive` of the checkout's HEAD to the account
  and runs its `install.sh` there, and the login then runs that engine. A checkout a
  sandbox can commit to is a path from that sandbox to the remote account at the next
  run. The command names the checkout and the commit it carries; run it from a checkout
  no session has open read-write, as for the admin's script above.
- **`~/.ssh/asb-<alias>` is the roles' key for a remote login, without a passphrase.**
  The engine makes it once; any process of yours on the host can read it, and it logs in
  to that login (only that: the account's sshd role takes it, inside its sandbox). A
  role with `[ssh] <alias>` gets it through the broker, constrained to that host and
  port as any `[ssh]` key.
- **A bare-port remote is reached through your own ssh to its host.** The alias says
  `ProxyJump HOST`: the hop is your ssh, with your key, to the host's system sshd, and
  the login's host key is filed under `[127.0.0.1]:PORT`, a name it shares with any
  loopback service on that port elsewhere (ssh accepts any key filed under a name; the
  command leaves another tool's line for that name and says so). A role reaching such a
  remote from inside a `strict` sandbox through the jump is not measured. When the
  preflight's machine-id and boot id are this machine's, the host is taken to be this
  one and the block is `HostName 127.0.0.1` with no jump; those two values are what the
  host says over your ssh, so a host that reports this machine's gets that block, which
  then reaches whatever listens on this machine's `127.0.0.1:PORT`, with the host key
  the host sent filed for it.

- **Raw-socket egress is unfiltered in `proxy` mode.** The sandbox shares the host
  network namespace. A tool that ignores `HTTPS_PROXY` (raw sockets, its own resolver)
  can reach anything the host can, including localhost services, databases and the LAN.
  `AGENT_SANDBOX_NET=strict` closes this (pasta owns an isolated netns; an nftables rule
  allows only the proxy; pasta's port forwarding is off both ways, so host loopback
  services are not mirrored in and sandbox listeners are not published on the host,
  except the TCP ports you open with `--host-port`/`--agent-port`; a host port is a raw
  path to that service, and if the service forwards traffic, egress control ends there;
  an agent port with an address, `--agent-port 0.0.0.0:PORT`, is reachable from the
  network, and whatever reaches it talks to the agent's listener, with the host's
  firewall the only gate), at the cost of a `passt` dependency. In the default `proxy`
  mode the allowlist is a control on well-behaved clients, not a network boundary; the
  user chooses the mode and its residual risk. `NO_PROXY` is `127.0.0.1,localhost`
  inside (#6), so in `proxy` mode every proxy-honouring client (curl, git, pip, the
  agent's own HTTP client) also reaches the host's loopback services directly, as a raw
  socket could before; in `strict` that loopback is the namespace's own.
- **DNS rebinding with a zero-TTL name can still race the destination check.**
  The proxy refuses to dial a destination that resolves to a non-public address,
  but for a domain name it resolves once to decide and mitmproxy resolves again
  to connect. An attacker who both gets a name onto the allowlist and controls
  its DNS to return a public address on the first lookup and a private one on
  the second could slip a single connection through between the two. The static
  cases -- an allowlisted name that simply resolves to loopback/private (`localhost`,
  an `/etc/hosts` entry, a stable record) -- are closed deterministically; only
  the time-of-check/time-of-use race on an attacker-controlled zero-TTL record
  remains, and it still requires the name to be on the allowlist. `strict` mode
  narrows it further (the netns has no route but the proxy).
- **The session's summary line is the agent's text, shown on the host.** Every session
  has its role store's `summary/` read-write (#314), and `asb --list` prints the first
  line of `summary/line` on the user's terminal. The agent chooses the text, so a line
  can mislead about what the session did. `asb --list` drops control characters from it,
  reads at most 4 KiB, and opens only a regular file, not following a link, so the line
  cannot carry terminal escapes, name a host file to be read, or block the listing with
  a FIFO. `--summarize` prints the line it wrote the same way; `asb --list` prints the
  first 5 non-blank lines of `summary/description.md` the same way (a regular file only,
  its first 64 KiB read, control characters dropped); `--list-all` and `--summarize`
  only name its path. The directory holds nothing else of the engine's, and its size is
  bounded only by the store's filesystem, as the other writable stores are. A title, a
  prompt, and a project's path that the agent's history gives where the store has none on
  record, are printed the same way, and read from the role's transcripts, from a regular file alone with
  no link followed: a record there that is not as expected is passed over, so one role's files hide no
  other's from the list.
  `--status` prints the command lines of a role's processes, and what its agent says of its
  background sessions, the same way: they are text of the sandbox's too, and can mislead as the line can.
- **`--allow` is scoped per session.** The engine mints a per-session token,
  carries it in the sandbox's proxy URL, and the addon grants the global
  allowlist plus only the matching live session's `--allow`, so one session's
  `--allow` hosts are not reachable from another (issue #5). The token is
  visible inside its own sandbox but grants only that session's own `--allow`,
  and another session's token (random, mode 0600, never bound in) cannot be
  forged. A client that drops the proxy's `Proxy-Authorization` gets the global
  allowlist only — fail-closed for `--allow`, never wider.
- **The agent's own credentials are inside, and so is anything else kept
  there.** `~/.claude` holds Claude's OAuth or API tokens and is read-write;
  the agent authenticates with them, so they cannot be hidden. Any allowed
  host, api.anthropic.com first among them, is an exfiltration channel for
  anything the agent can read. The sandbox cannot prevent this. Beyond the
  tokens the directory is a catch-all: Claude Code keeps its own state there,
  and so does anything you put there. Your gh login is the `gh` channel, at
  `~/.config/gh` (#88): the role's own (empty) unless the dot-file says
  `gh = read-only`, which hands the agent that token -- a second way to grant
  GitHub access besides `[env] GH_TOKEN`, deliberate and reviewed. A channel is a
  declared grant, so the secret-store rule, which keeps credentials out unasked,
  does not apply to it; a path declaration at `~/.config/gh` stays refused. A
  login left in `~/.claude/gh` by the channel's first design is blanked.
  `[claude] hide` blanks named subpaths for the cases where you want one gone,
  at the cost of whatever feature used it.
- **An account's directory is shared read-write by every role on that account, in
  every project, as the base is today.** With an account named (`--account NAME`,
  `[agent] account = NAME`, #355), `~/.local/state/agent-sandbox/<agent>/accounts/NAME/`
  is bound read-write at the base's inside path in place of the base: its login, and
  whatever the agent writes there that no channel takes, is readable and writable from
  every role that runs on it, and a role can leave there what a later role on the
  account reads -- the base's cross-project exposure, scoped to the account instead of
  the user. The base's own login is not in such a role; that is the point of an
  account, and a `[connect]` key or `outside:` source cannot bring it, or the base,
  back (refused as written and resolved, in every mode, account or not, and again
  at the bind, so a symlink repointed after the parse cannot either). The base's
  entries outside every channel (hook scripts `settings.json` runs, `ide/`, `cache/`,
  and whatever else is there) are in an account role as they are in a role on the
  base: native and read-write, bound one by one at their paths -- the same exposure
  as the base's directory bind, minus the hide list and the profile's
  `account-paths`, which are never bound. **The login guarantee is by name**: what
  is kept out is the profile's `account-paths` at the base's top, nothing else, and
  every other entry is shared read-write between the base and all its accounts -- a
  copy of a login left under `ide/` or `cache/` (by you, or by an agent asked to) is
  in every account role, and writable from it, like any other entry. A `read-write`
  file channel missing in the base is created there under an account (`{}` for a
  `.json` path, empty otherwise), so it is shared too, unless the profile gives it a
  `start:` file. Which of those entries an agent writes per
  account, and what it leaves there for another session to read, is the profile's to
  classify (an unclassified entry is a residual risk per host; `--check` lists them).
  The entries are listed when the launch starts and mounted by bwrap after: an entry
  another session replaces with a symlink in between is followed at the mount, the
  window a declaration's bind has too. Mount points bwrap creates for the channels and
  the entries are made inside the account's directory (under an entry bound from the
  base, inside the base's entry, as with no account) -- the shape CVE-2026-87766
  describes, already noted for the base, and why a launch refuses a bubblewrap below
  0.12.0, which lacks its fix -- and the empty files among them are removed
  after the launch (recorded as the host path bwrap made them at, never an empty file
  of the same name elsewhere).
- **What a session writes in `~/.claude` can steer later sessions -- how far
  depends on the preset.** `settings.json` has to stay writable -- `/model` and
  `/permissions` write it, and so does the agent when the user asks it to change
  a setting -- and that file can register arbitrary hook commands.
  - Under **`inherit`** (the default) and **`isolated`** the declared channels are
    the role's own: `settings.json` and `CLAUDE.md` are its `copy` stores (`own`
    under `isolated`), `skills/`, `agents/`, `workflows/` and `plugins/` its
    overlays, the config file its `seed-only` copy. A hook a session registers,
    or an edit to the global `CLAUDE.md`, stays with that role (measured, #142).
  - Under **`shared`** and **`native`** those are your native files, so the same
    write runs in every later session of every project that shares them, and on
    the host the next time you run `claude` itself.
  - Under **every** preset, what no channel declares is the native directory,
    bound read-write: the scripts your hooks run (a `response-hook.py` wired to
    `Stop`, say), the rest of `cache/`, `telemetry/`, `usage-data/`,
    `stats-cache.json`, and whatever else you keep there. A session
    that rewrites a hook script runs code in every later native `claude` session
    -- which, with nothing shadowing `claude` (#151), is every one you start without
    `asb` -- and in every role whose settings register it. Where such files should
    belong is open (#142); `[claude] hide` blanks a path you would rather keep out.
  Isolation here covers reading -- another project's transcripts are hidden --
  and, at the default preset, writing to the declared channels; not writing to
  the rest of the shared directory. Stated plainly rather than half-closed.
- **`$CWD` is read-write**, including `.git`, `.env` and anything else in the
  project. Files the host later executes (git hooks, project scripts) are a
  persistence path from inside the sandbox to the host.
- **`$CONDA_PREFIX` is readable**, including secrets in
  `etc/conda/activate.d/*.sh`. With `AGENT_SANDBOX_CONDA_WRITE=1` the agent can
  put anything into that env, and you run it on the host the next time you
  activate it; the sandbox-owned package cache can be poisoned for future
  sandbox sessions.
- **Under `[conda] base = sandbox` the conda root is shared read-only.** Every
  sandbox that uses agent-sandbox's micromamba sees the root and every environment
  under its `envs/` (read-only; each project's in a directory of its own,
  `envs/<project>-<hash>/<name>`), so an environment one project built is readable
  from another's sandbox; a role that may write an environment there (a read-write
  declaration of its prefix) can reshape what other projects' sandboxes then run.
  The micromamba binary itself is a pinned release (a SHA-256 per architecture in
  `install.sh`), bound read-only.
- **The agent asb installed is what every launch of it runs, and `native` can change
  it** (#6). For a profile with an install recipe the agent is the version
  `~/.local/state/agent-sandbox/<profile>/install/current` names, checked at `asb
  --install` against the vendor's checksum (claude: a manifest signed by the pinned key)
  and never again: whoever can write that directory on the host decides what the next
  launch runs, under every preset. A sandbox gets that one version's directory,
  read-only at its own path; outside `native` nothing else of the state directory, a
  control path, is there. Under `native` `$HOME` is the host's, read-write, so although
  the version's directory is bound read-only over it, a `native` session can write a
  new version beside it and point `current` at it -- the same reach it has over a
  native install in `~/.local/share/claude`, now over what sandboxed launches run too.
- **The tools environment comes from conda-forge unpinned.** `install.sh` rebuilds it at
  every run with the newest builds of the packages in
  `~/.config/agent-sandbox/tools.txt` (`gh` and `tmux` by default), on the host,
  trusting conda-forge as conda does; no checksum here pins them. What it builds runs
  only inside sandboxes, from a read-only bind of one slot (not the package cache it is
  hardlinked to), and its commands come before `/usr/bin` on the sandbox's PATH, so a
  package listed there shadows the system's command of the same name in every sandbox.
  Only the listed packages' own commands are linked onto PATH, not their dependencies'.
- **The path refusals are a blocklist.** Secret stores and the sandbox's
  control plane are refused by name (the guarantees table has the list), and
  so is a directory containing one. A credential inside a directory you
  choose to bind is exposed with it: `~/.cargo/credentials.toml` under
  `~/.cargo`, the Hugging Face token under `~/.cache/huggingface`, a `.env` in
  `$CWD`. Nothing under `$HOME` is visible unless something binds it, so every
  such exposure is an explicit act of yours; the list catches the well-known
  mistakes in those acts, not all of them. Bind the narrowest path that works.
- **Project state is keyed by a lossy slug.** Claude Code names a project's
  state directory after its path with every character outside `[A-Za-z0-9-]`
  turned into `-`, so two projects whose paths differ only in a converted
  character (`~/x.y` and `~/x-y`) share one directory, and scoping cannot
  separate them. The scheme is Claude Code's, undocumented, and pinned by
  `probes/slug-probe.sh` plus a unit test; a release that moved it would break
  scoping, which is why the test exists.
- **The `projects` channel covers `~/.claude/projects` only.** It isolates per-project
  memory and transcripts; the rest of `~/.claude` is the other channels' and the
  per-session scratch's, and what none of them names stays visible. And a
  `.agent-sandbox` grants exactly what you approved: `--trust` shows the file before
  recording it, so review is where the security sits.
- **All capabilities are dropped** (`--cap-drop ALL`), in every network mode.
  In `proxy`/`open`/`none` bwrap is unprivileged and the agent has none anyway;
  in `strict`, where bwrap runs inside pasta's root-owned user namespace, the
  drop is what keeps the agent from starting with the full capability set. A
  determined agent can still make its own user namespace and hold namespaced
  capabilities inside it (in any mode, via `unshare -U -r`), but they are
  confined there and grant nothing over the host; the seccomp filter, on by
  default, refuses that too.
- **In `strict` the agent runs as uid 0.** pasta maps your single uid to root in
  its user namespace, and bwrap's child namespace inherits that, so `id -u` is 0
  inside. It is root only there, with no capabilities, and files it writes land
  as you on the host, so it grants nothing extra. It does change behaviour:
  tools that refuse to run as root behave differently, and anything resolving
  `~` through the passwd database sees root's home instead of `$HOME` (which is
  why `--ssh` binds `known_hosts` and `config` at both).
- **Seccomp can be disabled, and there are no resource limits.** The
  default-deny syscall filter is on by default, but `AGENT_SANDBOX_SECCOMP=off`
  turns it off, and a host with no filter compiled for its architecture runs
  without one (with a warning). Without the filter nothing narrows the syscall
  surface, so a kernel bug reachable from an unprivileged process is reachable
  from the sandbox. There are no CPU, memory or disk limits in any
  configuration.
- **SSH constraints are host-level, not operation-level.** Within a permitted
  host the tunnel is opaque: a force-push cannot be blocked, and `[net] git` and
  `retrieve-only`, which the proxy applies to HTTPS, do not reach into it -- a role
  under `git = fetch` with an SSH host can push to a remote on that host (#293). What
  the key may do there is the remote's rule (`authorized_keys`, the account's rights).
  `--ssh-unrestricted` lets the session authenticate as you to any host that trusts
  the key, for as long as it lives (`--ssh-timeout` bounds that).
- **An approved `.agent-sandbox` can grant SSH.** Its `[ssh]` hosts are loaded with
  the same destination constraint as `--ssh`, but every launch of the roles it names
  gets them without a flag: approving such a file is approving a role that can sign
  in as you there, for as long as the file stays approved. The review says so per
  host; the private key, the timeout and `--ssh-unrestricted` stay on the command line.
- **A role whose store another role reads can stop that one's launches.** What a
  `sandbox:` line gives lies in a store that its own role writes, and nothing there is
  reached through a symbolic link: a link that the role leaves at the path that the line
  names, or above it, refuses the reader's launch, by a message that names the link. It
  gives neither role anything.
- **An approved `.agent-sandbox` can stop the agent asking.** Its `[permissions]` rules
  go to the agent as rules it applies without a prompt (`Bash(git push:*)`), for every
  launch of the roles they name. The prompt is the agent's control, not the sandbox's:
  what a rule lets run still meets the mounts, the network and the syscall filter, so a
  rule widens nothing the sandbox enforces -- but a role whose network lets it publish
  then publishes without the question it would have asked. The review names each rule.
  A rule approves a command run on its own. In a compound line (`;`, `&&`, `||`, a
  pipe, a newline) every part must be approved, by a rule or as one of Claude Code's
  read-only commands, and a `$(…)` in the arguments defeats the rule even for a
  command run alone (measured, Claude Code 2.1.311:
  `git push "$(git remote get-url origin)" BRANCH` under `Bash(git push:*)`). Such a
  line prompts, or goes to auto mode's classifier, which can refuse it; so the purpose
  files of the roles with rules say "one command per call".
  The `github` model's file grants its roles their publishing commands this way (#391):
  a gh-review, gh-triage or gh-fix instance posts and files without a prompt,
  kept to N and to the user's word by its purpose file only (gh-fix's pushes stay
  auto mode's to judge).
- **Retrieve-only reads a POST's path, not the server's intent.** Under
  `retrieve-only` with `git = fetch` or `git = allow`, a POST whose path ends in
  `/git-upload-pack` passes to any host the session reaches, with whatever body it
  carries (#280). A git server treats it as a fetch; a host that serves something else
  at such a path could take it as a write. A secret could already leave in a GET; what
  this adds is a request body. `git = refuse` closes it.
- **What a `--serve` turn is told is a project file.** The loop reads `[serve:R]
  prompt` at every turn, and the watched file is what starts one, so whoever can write
  them -- a role with the project read-write, the Supervisor in the roles model, which
  writes the inboxes anyway -- chooses when the served role runs and what it is told,
  within its own sandbox and policy. The prompt file is not part of the approval.
- **Whoever can write `.asb/coord/to/` can clear a role in a pane of `asb --roles`.**
  The host side of `--roles` (#329) types the role's keys -- its agent's profile's
  `[agent] clear` (claude: `/clear`), per role, so a round of mixed agents types each
  its own; a role whose profile has none is not watched -- and Enter into the pane of a
  role whose `ROLE.reset` appears there, and nothing else: only the file's presence is
  read, never its content. A sandbox that can write that directory -- the Supervisor in
  the roles model, or a role with the project read-write -- can make a role in a pane
  start a new session at the end of its current turn; the old transcript stays on disk.
  The marker is removed from inside the directory, a link never followed.
- **An escape from an `sshd` sandbox lands in the account that launched it** (#335).
  That account has the host's full network and loopback, its own home with the install,
  the trust store and the keys file, and every GPU node its permissions allow (NVIDIA's
  are mode 0666 on the Ubuntu 24.04 host measured). On a shared host a dedicated
  ordinary account, no sudo and none of the owner's keys, is what keeps an escape out of
  the owner's; on a cloud instance it is the instance user, with sudo where that user
  has it, and the instance is the boundary.
- **An `sshd` session sees every GPU's bus, not only its own card.**
  `/proc/driver/nvidia/gpus` lists every card on the host (information, not access: the
  device nodes are what grant a card), and `/sys` is visible read-only, as for any
  sandbox with its GPUs on.
- **The `sshd` keys file is the next launch's, not the running one's.** It is copied
  into the role's store at launch and the copy is bound read-only, so a session cannot
  widen the running sshd's keys (measured: a write is refused). A keys file inside the
  project is writable by every session, which could add a key the next launch lets in;
  the review warns of such a path. Outside the project, under `~/.config/agent-sandbox`,
  no session sees it. It is read by one opening, through no symbolic link but one that
  stands where no sandbox can be given to write.
- **An `sshd` session can read the role's host key.** The host's private key is in the
  role's sshd directory, bound read-only, and sessions run as its owner (measured). A
  session that sends it out through an allowed host gives its holder a way to pose as
  this sshd to a client whose traffic they can intercept. It does not log anyone in or
  sign anything else: the clients' keys are their own. Removing the role's store makes a
  new one, which the clients must then be given.
- **The `sshd` profile's proxy of its own is an unsandboxed process of the account.**
  It runs the installed mitmdump and addon, as the account's own proxy unit does, and
  ends with the keeper. A SIGKILL of the keeper's supervisor orphans it: the sandbox ends
  with the supervisor (#430, below), the proxy keeps running and holding its port, and is
  ended by hand ([sshd.md](sshd.md#limits)).
- **An orphaned ssh-agent is reaped, not prevented.** If the engine is
  SIGKILLed, its agent lives until the next launch's janitor finds it dead.
- **A strict keeper ends with its supervisor through a watcher, which can be killed with
  it** (#430). A supervisor killed with SIGKILL (or by the OOM killer, or a crash) runs
  nothing, so the sandbox has to be tied to it by the kernel. Under `strict` the
  supervisor's child is pasta and bwrap is pasta's, and on Ubuntu, where passt's AppArmor
  profile confines pasta (`pasta (enforce)`), neither parent-death signal holds. Measured
  on kernel 7.0, passt 2026-01-20, util-linux 2.41.3:

  | `setpriv --pdeathsig KILL CMD` under a bash, the bash killed with -9 | CMD after it |
  |---|---|
  | `python3` sleeping (`unconfined`) | gone |
  | `pasta --config-net -- python3 ...` (`pasta (enforce)`) | running, reparented to pid 1 |

  | a child that sets its own `PR_SET_PDEATHSIG(SIGKILL)`; its parent killed with -9 | the child after it |
  |---|---|
  | its parent is pasta | running, reparented to pid 1 |
  | its parent is a plain bash | gone |

  The signal set before the exec into pasta's profile is lost (likely the profile
  transition's secure exec, which clears it), and the one a dying pasta sends is not
  delivered (its profile has no `signal` rule). So a supervisor killed with -9 left pasta,
  both bwraps and the payload running under pid 1, holding the role's resources, its
  mount-point files among them; the next launch started a second keeper beside it. Now the
  supervisor starts a watcher beside pasta (`_as_keeper_tie`): an unconfined process with
  a parent-death signal of its own, which on the supervisor's death collects pasta's whole
  subtree, each process by pid and start time, and sends SIGKILL to each one still the
  process it collected; the sandbox's pid 1 takes the rest of its pid namespace. A watcher
  that is killed with its supervisor (`pkill -9 -f agent-sandbox` matches it) leaves the
  sandbox running as before: `probes/orphans.sh` lists that shape (a pasta whose parent is
  gone with a keeper payload below it, or a watcher whose parent is gone) and `--kill` ends
  it. It costs a strict keeper two processes, the watcher and the sleep it waits on. The
  other modes are unchanged: bwrap is the supervisor's child, and its `--die-with-parent`
  is sent by an unconfined parent. Without `setpriv` (util-linux) there is no watcher,
  and the keeper's log says so.
- **The mount-point files the engine created are removed by path, from a list.** The
  last session out removes an empty file listed in `<state>/placeholders`. After a
  SIGKILL the entry stays: if you then delete that file and make an empty one of your
  own at the same path, a later launch takes it for the engine's and removes it at its
  exit (only an empty regular file; anything with content stays). The list is under
  `$XDG_STATE_HOME`; the live sessions and their keepers are found under the session
  base (and the keepers under the state directory too). A launch with a different
  `XDG_STATE_HOME` has a list of its own, so it does not adopt the other's files and
  leaves them behind, but its mounts are held from its start: its session record names
  every existing file it binds over. A launch with a different session base
  (`AGENT_SANDBOX_SESSION_BASE`, or another `XDG_RUNTIME_DIR`) is seen only through
  its keeper record under the shared state directory, so not while it starts (before
  its supervisor writes that record), and not at all when its `XDG_STATE_HOME` differs
  too: in those cases, if it binds over the same files, another session's exit can
  detach its mount points. A launch whose list lock times out (10 s) lists nothing and
  leaves its empty files behind.
- **Host-side subcommands run unsandboxed.** `asb claude update` runs the agent
  on the host with your full environment, as `claude update` does.
- **`asb --init` and `--apply` write, on the host, into a project a sandbox can write.**
  They follow no link a sandbox left there: both refuse a `.agent-sandbox` that is a
  symbolic link, and read it through a descriptor shown to be the file; `--init` refuses,
  before it writes anything, when a path it makes under `.asb/` is a link or not what it
  makes there (#387, #389); every file is written to a temporary one beside it and
  renamed into place, so a link planted later is replaced, never followed -- but an
  existing `.agent-sandbox`, written in place through a descriptor shown to be the file,
  so a running sandbox's read-only bind of it holds (#389). `--init` refuses, before it
  writes anything, a run that would rename over or remove the file a single-file mount of
  any running sandbox of the user's (this project's or another's) sits on where that
  breaks it: in a directory the role has read-write from the host, unless the mount was
  the file itself read-write (it would reach the host's new file, writable); its own copy
  or read-write mount in a read-only one (it would lose it); a read-write mount of a file
  over itself on a copy-on-write project (its writes would stop reaching the file); a
  removal in a directory it sees from the host; and a re-added instance's old clone that
  a running sandbox has declared, or has as its project (#389). What remains: a sandbox with
  the project read-write can make either command refuse, by leaving a link in place; the
  coord index and `.asb/init.sums` are read by path just before `--init` rewrites them,
  so a link swapped in after the last check and before that read has its target's text
  copied into the project; a role launched after `--init` looked for running ones and
  before it writes is not seen. A writer outside asb that puts a new file in place of
  `.agent-sandbox`, a purpose file, or a read-only channel file in a directory bound from
  the host (`CLAUDE.md` under `shared` with `instructions = read-only`) -- an editor's save
  by temporary file and rename, `sed -i`, a `git checkout` that writes the file anew,
  Claude Code's own save on the host -- detaches a running sandbox's read-only mount of it
  the same way (measured: `mv`, `sed -i`, remove and create; `CLAUDE.md` with `mv`):
  where that directory is read-write for the role -- the project by default, so a plain
  `asb claude` too -- the path then leads to the host's new file, writable for the role
  until it is shut down. So does a host save over a file a role has its own copy of
  mounted in such a directory: under `--preset shared` the state directory is the host's,
  and the role's copies of `~/.claude/.claude.json`, `history.jsonl`, `responses.log` and
  `alerts.log` sit on the host's files -- after a host rename over one, the role's copy is
  swapped for the host's real file, and its writes land in it (measured). A
  writable dot-file makes this window reachable from inside: a launch hashes the dot-file
  and later parses it again by path, so a file rewritten between the two is applied, as
  before; written in place, the text it reads in that window can be half-written. Two
  in-place writers at once (`--init` and `--apply` take no lock) can each write over the
  file and each cut it, leaving a mix of the two texts where a rename left one whole. A
  failed in-place write can leave a
  half-written file, which a launch refuses through the trust gate (its hash is not the
  approved one). A hard link to `.agent-sandbox` made while it was not bound keeps
  pointing at the live file after an in-place write, where a rename used to cut it: the
  write warns when the file has another name, and gives the `find -samefile` line to list
  it. An instance a count removes while its sandbox runs, with no file of it bound going
  (its purpose file changed by you, and kept), is not refused: that sandbox keeps running
  with the policy it launched with until it is shut down, though the dot-file no longer
  declares it. (Re-adding an instance whose old sandbox still has its clone declared is
  refused: the clone would be moved from under it.)
- **The proxy is a host process that sees all traffic.** Its CA's private key
  lives in `~/.mitmproxy` on the host (not visible inside). Compromise of the
  proxy or that key is compromise of every sandbox's TLS.
- **The engine trusts the host's `/etc` and `/usr`.** A compromised host is out
  of scope.

## The roles model

What [roles.md](roles.md) describes for a user, and why it is built that way.

**Enforced or told.** A role is defined by its inputs and outputs, and its boundary is
derived from them: inputs read-only, outputs writable, every other route closed. What a
role *cannot* do is a mount, a refused request or a missing credential, held outside the
agent; what it is *for* is its purpose file, injected by `[briefing:<role>]` at every
session start (#222). A model is a model only when every "may not" is one or the other,
and its README says which. The user-between-roles rule is half enforced (#274): a role
acts on its inbox, which only the Supervisor may write, and the Supervisor writes a
message only after the user approved it in its terminal, or, for the revisions within a
Task the user opted in to the relay (#326), under the word the user gave when the Task
opened, or, for two notices to the Planner that carry the round's state, the Reviewer's
acceptance and a merged step's green CI run (#331), on its own -- the one step the
sandbox cannot see, so told. The artefacts themselves are not routed: every artefact
directory is readable to every role, since copying artefacts into inboxes would cost a
copy per hand-off, and the message names the artefact anyway.

**The mechanisms, need by need.**

| need | mechanism |
|---|---|
| a role per purpose, with its own policy | `--role`; role-suffixed `[sandbox]`, `[connect]` (#136), `[allow]`, `[deny]`, `[env]`, `[conda]`, `[net]` (#221), `[briefing]` (#222) |
| each role's memory and transcripts its own | `own` under `inherit` (#196, #120) |
| the project read-only for every role but the Supervisor, a clone read-write inside it | `project = read-only` (#220): a read-only mount, then a read-write mount on a subdirectory, which bubblewrap allows and the depth-ordered bind pass expresses |
| history its owner's | `./.git/ = own` and `.asb/git/ = own` in the common block, redeclared per role |
| the `gh` login for every role | the `gh` channel at `~/.config/gh`, `own` unless asked, your login live with `gh = read-only` (#88) |
| instructions from one writer | `.asb/coord/to/ = read-write` for the Supervisor alone; every other role reads `.asb/coord/` read-only (#274) |
| a role woken by its inbox | `.asb/bin/inbox-wait`, a one-second poll by path, run in the background with the Bash tool (#288); `[permissions]` so it runs without a prompt (#274); `-s STATE` carries its baseline from one run to the next, so a change between two runs is not missed (#339) |
| publishing by one role, on its turn | the Gate: `retrieve-only = off`, `git = allow`, `[ssh:gate]`, with `main` and its history read-only; every other role under the common block's network (#274) |
| no publishing | `[net] retrieve-only` (#223): GET and HEAD only, but to the profile's hosts, a GraphQL query passing and a mutation refused by the body, git's fetch passing where `[net] git` allows it and a push refused whatever it says (#280); `[net] git = refuse` (#224); both hang on the session's proxy token, which every proxied request must carry (#233) |
| a Reviewer running an Implementer's build | the clone read-only to it, its environment in the clone, run by path |
| installs without touching the shared environment | a conda clone in the Implementer's tree; the sandbox-owned package cache bound whenever conda is active (#219); `[conda:<role>] prefix` to activate it, `write = 1` per role (#221) |
| what a role has, before it runs | `asb --check --role NAME`, with "can act as you at" (#226) |
| a project set up for the model | `asb --init` and `models/` (#225) |

**Network lines are enforced under `strict` only.** `retrieve-only`, `[deny]` and
`git = refuse` are applied by the proxy. Under `strict` the role's network namespace has
no route but the proxy; under `proxy` nothing forces a tool through it, so those lines
bind only clients that honour the proxy variables -- the allowlist's own standing. The
model's dot-file therefore sets `mode = strict`.

**Clones with shared objects, not worktrees.** Separation holds only if an Implementer's
commits never touch the main `.git/`. A `git worktree` shares it -- the worktree's refs
and objects go to the main store -- so a committing Implementer would need `.git/`
writable and could move `main`. `git clone --shared --separate-git-dir=.asb/git/N .
.asb/impl/N` reads the main objects through an alternates file (`./.git/objects`,
read-only to the Implementer, the same path inside) and writes its own objects and refs
in `.asb/git/N/`. The tree's `.git` is a one-line file pointing there, the worktree
mechanism: git follows it with no flag and no variable, in the tree and its
subdirectories (measured), and with the git directory empty -- what `own` shows a
non-owner -- git says `not a git repository`. Trees and histories have one parent each,
so hiding every history is one line, and no line of the model's template names another
role's instance; that is what lets `--init` render it with per-role placeholders alone.
Costs: the pointer and the alternates are absolute paths, so a project moved on disk
needs them rewritten; a tool that tests for a `.git` directory sees a file; a tree and
its history are one unit. `clone -b` cannot make the branch (it must exist), so
`--init` switches after cloning.

**No locks.** Concurrent sessions sharing one tree need a single-git-writer guard and
per-file locks; a clone per writer needs neither. Whether two Tasks collide is the
Planner's judgement and the Supervisor's merge, as for any parallel work.

**Why not copy-on-write for a role that must not change the code.** A tree bound
`copy-on-write` keeps a role's writes in its own layer, but for a large code base with a
long build the layer goes stale and a rebuild per round is the cost. Clones on branches
carry their builds; a role that must not change code gets the tree read-only.

**Environments.** A conda clone per Implementer works for whatever conda manages, is
independent of the base and of every other clone, and travels with the tree, so a
read-only reader runs a build with the environment it was built in. Measured
2026-10-02 on a 1.6 GB env: 11-15 s and 255 MB of new disk -- the files conda rewrites
its prefix in; the other 1.35 GB are hardlinks into the package cache, free while the
clone is on the cache's filesystem; `conda` and `mamba` behave the same. Alternatives,
when a clone is the wrong size: a venv per clone (`--system-site-packages`) when only
Python packages are installed; `<env>/ = copy-on-write` in a role's section (measured:
an overlay over the env, writes in the role's layer), when installs must reach nobody
and the base changes only between rounds. Environment changes travel as text -- the
specification's diff -- and each clone is updated in place from it (`conda env update
--prune`, or `micromamba env update` without `--prune`), which costs the delta; no
environment is copied between roles. The update adds and changes what the file names;
under micromamba it does not remove what the file no longer names. micromamba's
`--prune` takes every request in an environment's history as explicit and removes those
the file does not name, even one a package the file names needs. A clone's history
requests every package, so that solve fails on every clone (measured 2026-12-01,
micromamba 2.9.0; conda 26.10.0's `--prune` works on a clone). A clone sheds such a
package only when it is rebuilt: removed, and cloned again by `asb --init`.

**Messages.** Per-role message files are the method concurrent Claude Code sessions use
(`COORDINATION.md`): each writes only its own, an index names them, no shared file means
no contention. That method needs a cooperative hook to refuse edits to another session's
file; here the role's own file is a `read-write` declaration inside a read-only
directory, so the guard is a mount.

## The github model

Three kinds over one boundary: `gh-review-<N>`, `gh-triage-<N>`, `gh-fix-<N>`, the
template's sections written once under `[x:gh-*]` (a research host is added once for all
three), with `[net:gh-fix-*] git = allow` the one difference in policy. GitHub numbers
issues and pull requests in one sequence, so N needs no qualifier. A reviewer produces
no code, so it owns no clone: `gh-review-<N>` sees the project as the user built it,
through `project = copy-on-write` -- an overlay at the project's own path, so absolute
paths into it (CMake's, an editable install's) stay valid -- and the environment the
same way (`<env>/ = copy-on-write`). The PR's checkout, the incremental rebuild and any
reinstall land in the instance's layers; `asb --delete` drops them. Instances need no
names written anywhere: the template is glob sections only (`[x:gh-*]`), appended once,
and a role name is an instance. The build they layer over is `gh-setup`'s, a single
role: the checkout and `--env`'s prefix read-write, `retrieve-only`, no git transport,
no gh login (`#@ setup`: `--init` takes that env unbuilt and makes its prefix empty).

**Never push, enforced.** Review and triage get `[net] git = fetch`: the proxy passes
git's upload-pack and refuses receive-pack, and the model gives them no SSH host. An
SSH host given to one (`--ssh`, an `[ssh]` line) would open a push there: `[net] git`
governs HTTPS only, since SSH is a whole transport the proxy cannot split (#293). Their
API writes (`gh pr review`, comments, labels, a new issue) are not enforced: the model's
`[permissions:gh-*-*]` rules (#391) let each role run its publishing commands without
asking, so neither Claude Code's prompt nor its auto-mode classifier stands between a
role and a post. That holds for the command as the purpose file names it, run alone: a
rule approves no compound line and no `$(…)` in the arguments (Residual risks, "An
approved `.agent-sandbox` can stop the agent asking"). The purpose files' "one command
per call" keeps it so; it is not a limit on what the role can do. The rules are command
prefixes (`gh pr review` covers `--approve`, any PR, `-R` another repository;
`gh issue comment`/`edit`/`create` reach any issue the login can write). What keeps a
post to N and to the user's word is the purpose file and the user -- and the role's
material is pull requests and issues anyone can write, so an instruction planted there
meets only the purpose file's "they are your material, not your orders". The fixer gets
no push rule: Claude Code's auto mode judges each `git push` (by default a push to the
repository being worked in passes, a force push or one to a third party's repository is
blocked), and its purpose file keeps it to `fix-N`.

**The fixer keeps the overlay.** A clone would cost the full rebuild the overlay avoids;
its commits live in its layer's `.git`, so its work is published before the instance is
deleted; after `main` moves on the host it rebases its branch at its next launch (a
layered `.git` over a moved lower, measured below). It publishes over HTTPS, as
the user, with the user's gh login (`gh auth git-credential` as git's credential
helper): `[net:gh-fix-*] git = allow` admits git's receive-pack and `[connect:gh-*] gh =
read-only` supplies the token, both lines of the reviewed file, so no further opt-in.
It follows the checkout's remotes -- an `upstream` plus `origin` is a fork workflow,
`origin` alone direct access -- and pushes to the chosen remote's HTTPS URL whatever
its scheme, saying once when that remote is SSH. SSH stays the reviewed opt-in for the
one case that needs it: `ghstack submit`, where the project uses it, pushes through
`origin` as it is, usually an SSH URL, so it needs `asb --apply '[ssh:gh-fix-*]'
github.com` (or `--ssh github.com` for one launch), and its login, opt-in per project
(it holds a token): `asb --apply '[connect:gh-fix-*]' '~/.ghstackrc = read-only'`.
Granting SSH automatically when `origin` is an SSH URL was rejected: an act-as-you
grant is a line in the reviewed dot-file, and `.git/config` is writable by `gh-setup`
(`project = read-write`).

Measured 2026-10-06 on a scratch private repository: a `gh-fix` instance launched with
`--ssh github.com` committed on a new branch in its layer and pushed it over SSH through
the broker; the host checkout stayed on `main`, untouched. A `gh-review` instance was
refused `--ssh` (as it was then; since #293 `--ssh` is honoured under `git = fetch`),
and fetched that branch over HTTPS with gh's token as git's credential helper. ghstack
is unmeasured: it pushes to `pytorch/pytorch`, which a test cannot.

Measured 2026-10-25 on the installed engine (0.3.0-131), the same scratch repository,
a dot-file of `[net] mode = proxy, git = allow` and `[connect] gh = read-only`: inside
the sandbox, with no SSH agent socket, `git -c credential.helper='!gh auth
git-credential' push https://github.com/<owner>/<repo>.git HEAD:<branch>` created the
branch (exit 0; seen on GitHub from the host). With `git = fetch` the same push was
refused by the proxy, HTTP 403, exit 128.

Measured 2026-10-06 on a pytorch checkout built two days earlier and its environment
(torch an editable scikit-build-core install: Python from the tree, 524 MB compiled in
site-packages), with bubblewrap's overlay: a Python-only PR's diff applied on the built
`main` was ready in ~2 s with no rebuild (a 4 MB layer); a one-file C++ PR rebuilt in 11
ninja steps, 22 s, and `pip install -e .` then took 63 s -- ~1 GB of layers, the
relinked libraries and the reinstalled package copied up whole. The build needs the
user's build environment: the env activated and CUDA on `PATH`, else CMake reconfigures
with other flags and queues ~700 steps. A PR's base is usually newer than the built
`main`; applying the PR's own diff keeps the rebuild small (hunks against newer code may
not apply), and the reviewer rebases only when the PR needs newer changes. Measured
2026-10-25 (0.3.0-131, a scratch repository, `project = copy-on-write`): after a fixer
committed on its branch and exited, and `main` moved on the host, its next launch had
the branch checked out with its commit, `main` at the host's new commit, and the host's
changes showing through as changes it did not make (a modified file, an untracked file
`main` tracks); `git reset --hard` to the branch, removing those untracked files, and
`git rebase main` put the commit on the new `main`, the host's checkout untouched. When
the host rewrote `main` instead (the branch's base D replaced by a D' changing the same
file), `git rebase main` replayed D too and conflicted, while
`git rebase --fork-point main` replayed only the fixer's commit onto D' (`main`'s reflog
shows through from the host, so `git merge-base --fork-point` finds D); on a plain move
it did what `git rebase main` did. The old base lives only in the host's repository: a
plain `git gc` there kept D, but
`git reflog expire --expire=now --expire-unreachable=now --all && git gc --prune=now`
pruned it and broke the layer's branch ("Could not read" D in `git log` and the rebase);
unreachable reflog entries expire after 30 days by default, so an unpublished branch is
re-synced or pushed within that window. A launch within the keeper's two-second grace
(`AGENT_SANDBOX_KEEPER_GRACE`) joined the still-mounted overlay, and a host change to
`main` inside it was not seen: the joined session kept the old `main` and the old files,
a fresh launch after the grace the new ones. So an instance re-syncs its layer at its
next launch -- the purpose files say how -- and nothing is deleted or reset; only an
instance running while `main` moves is shut down first, since a lower changing under a
mounted overlay is undefined.

Posting is told, not enforced: the reviewer drafts, shows, and posts only on the user's
word, after reading the project's policy on AI-written contributions. A read-only
reviewer whose draft the user posts from a file was the enforced alternative, declined
for convenience.

## The market model

One kind, `market-<topic>`, glob sections only, in any directory: a model that makes no
clone needs no git repository. Its sites -- shops, makers, review and test sites -- are
neither known in advance nor few, so a role allowlist would stall the work at every
refusal; `[net] hosts = public` takes the allowlist away for the role and keeps
everything the proxy subtracts, the non-public refusal included. POST is allowed: many
sites hand their data only to a search form or an API's POST. With every public host
and every method open, egress itself bounds nothing, so the bound is what is in reach:
`preset = isolated`, no `gh`, `git = refuse`, no `[ssh]` host, GPUs off. What a page
can make it do -- post a form, sign up -- is told against in its purpose file, not
enforced. `mode = strict` closes the raw-socket route around the proxy.

## Open design questions

Recorded so they are not re-derived from scratch; each has measurements or
reasons attached in the repository history.

- **Running without a user systemd** (WSL with systemd disabled, containers).
  The installer and the unit assume `systemctl --user`. A no-systemd mode needs
  a story for starting the proxy at login, restarting it on failure and
  logging, not only a flag; and under Docker's default seccomp profile bwrap's
  user namespaces are blocked anyway. Deferred.


- **SNI/TLS-passthrough allowlisting.** Enforce the allowlist on the CONNECT
  host and relay TLS untouched (as
  [FoamoftheSea/claude-code-sandbox](prior-art.md) does with Squid). Measured:
  71 MB/s versus 50 to 74 MB/s for interception with `http2=false` and response
  streaming; it would remove the CA entirely. Rejected for now because
  interception keeps per-path logging and 403 bodies, and because a non-HTTP
  protocol could then be tunnelled to an allowed host's port 443. Revisit if
  the CA proves a burden.
- **Strict network mode** (decided, shipped) is implemented with pasta (it owns the
  netns; bwrap runs inside sharing it; an nftables rule allows only the proxy).
  slirp4netns could not, because it cannot enter bwrap's unprivileged netns from
  outside.
- **A standalone mitmproxy binary route** was for hosts with neither
  `python3-venv` nor conda; since `install.sh` builds the proxy's environment with its
  own micromamba (#335), there are none. `downloads.mitmproxy.org` serves a 119 MB
  tarball but publishes no checksums or signatures, so it would need a SHA256 pinned per
  version and architecture in this repository. Not pursued.
- **What passes between sandboxes** (issues #90, #55). The per-path dispositions above
  default an unclassified path to *shared*, and the leak study found six such paths.
  [connections.md](connections.md) proposes the replacement: a sandbox is an
  installation keyed by project and role, and what it shares is a set of explicit
  connections, each on a
  `own < seed-only < copy < copy-on-write < read-only < read-write` scale, with identity
  and the project directory the only mandatory ones. Proposed, not implemented; the
  config file's per-project copy (0.2.1) is its first channel.
