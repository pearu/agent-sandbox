# Troubleshooting

## `install.sh: do not run this with sudo`

agent-sandbox is a single-user tool: the proxy is a systemd *user* unit, and the
allowlist, trust store and `asb` belong to one account. Run the installer as
yourself — it asks for sudo itself for the one step that needs it (the AppArmor
profile that lets `bwrap` use user namespaces).

Through `sudo` it would either install for root (an `asb` not on your PATH, a
proxy nobody uses) or leave root-owned files in your home that later runs and
the proxy cannot write. `--uninstall` under sudo is worse: it would examine
root's home, find nothing, and report success while your install stays where it
is.

Being root with no `SUDO_USER` — a container image — is allowed, since there
being root is ordinary rather than a mistake.

## Removing agent-sandbox

```
./install.sh --uninstall            # shows the plan, then asks
./install.sh --uninstall --dry-run  # shows the plan and stops
```

It stops and removes the proxy's systemd unit, deletes
`~/.local/share/agent-sandbox` (engine copy, proxy runtime, compiled seccomp
filter), removes the `asb` and `agent-sandbox` commands it added, as
recorded in `~/.local/share/agent-sandbox/install.manifest`, and removes the
agents `asb --install` installed, `~/.local/state/agent-sandbox/<agent>/install/`
(every version; the plan lists them, and `asb --install` puts one back after a
reinstall). It never touched `claude`, so there is nothing to put back.

The rest of `~/.local/state/agent-sandbox` is kept, and the plan says so: the
sandboxes' state (role stores, transcripts) and the accounts' logins,
`<agent>/accounts/NAME/`, which the plan names one by one. Remove it by hand
(`rm -rf ~/.local/state/agent-sandbox`) when you want those gone too.

An install from before 0.4 did put the engine at `~/.local/bin/claude` (#151).
Running `./install.sh` again takes that back, and so does `--uninstall`,
depending on what that install did:

- it moved your launcher aside → the original is **restored** over ours;
- it shadowed a launcher elsewhere on PATH → ours is **removed**, so that one
  wins again;
- it created the only launcher there was → ours is **repointed** at the agent's
  own binary under `~/.local/share/claude/versions/`, because deleting it would
  leave no `claude` on your PATH at all.

Each manifest entry records what the path looked like when the installer left
it. **Anything that has changed since is not touched** — it is listed, with what
was recorded and what is there now, and the state directory is kept so you can
sort it out and run `--uninstall` again. Re-running is always safe: what is
already gone is reported as such, not treated as an error.

Kept unless you say otherwise: `~/.config/agent-sandbox`, which holds your allowlist and
your `--trust` approvals, so a later install picks up where you left off
(`--purge-config` removes it). Never touched: an agent installed any other way (your own
`claude`), `~/.mitmproxy` (mitmproxy's own CA), and the AppArmor profiles for `bwrap`
and `pasta` — they grant a permission Ubuntu 24.04+ withholds, they are harmless, and
other tools may rely on them by now. The plan prints the command to remove those by
hand.

Anything the installer did not create is left alone and reported: an `asb` or
a `claude` that is not a symlink to the engine, for instance, is never rewritten.

## The sandbox will not start

`asb claude` fails, but `claude` itself is not affected: nothing shadows it
(#151), so typing `claude` runs Claude Code natively, as it would without
agent-sandbox installed. The engine names it, resolved, when this
host has no `bwrap`:

```
agent-sandbox: bwrap not found on PATH
agent-sandbox: the sandbox did not start, so 'claude' cannot run in it. The agent itself is not affected; ...
agent-sandbox:   claude    (/home/you/.local/share/claude/versions/2.1.284)
```

That is a full agent with your ordinary environment and no sandbox at all — no
allowlist, no read-only paths, no state isolation. Use it to repair the
install, then go back to `asb claude`.

There is deliberately **no `--no-sandbox` flag**. The escape should be
documented and discoverable, not convenient: a one-flag bypass tends to become
the habit rather than the last resort, and the point of the tool is that the
limits do not depend on remembering to keep them.

**`agent-sandbox: no command`** / **`'-r' is not an option of agent-sandbox`**
Name the agent after the sandbox's options: `asb [OPTIONS] CMD [AGENT OPTIONS]`,
so `asb --role reviewer claude -r`, not `asb claude --role reviewer -r` (there
`--role` is Claude's) nor `asb -r claude`. The message lists the profiles found.

**`'.../2.1.284' names no profile`** The profile is the command's basename. A binary
named otherwise needs it said: `asb --profile claude /path/to/2.1.284`.

**`claude is not installed for agent-sandbox: install it, asb --install claude`**
`asb claude` runs asb's own install of Claude Code (#6), never the `claude` on your
PATH, and there is none yet (or `current` under
`~/.local/state/agent-sandbox/claude/install/` names nothing, said in parentheses).
Run `asb --install claude` once; or run a binary of your own by its path, `asb
--profile claude /path/to/claude`.

**`no 'AGENT' on PATH to run`** A profile with no install recipe runs whatever its
command finds on your PATH, and there is none. Install the agent, or name its binary
with `asb --profile NAME /path/to/AGENT`. Only entries of PATH that are absolute paths are
searched: `.` or `bin` would be the project's own files, which are no place to take the
agent from.

**`bwrap: setting up uid map: Permission denied` /
`No permissions to create new namespace`** Ubuntu 24.04+ restricts unprivileged user
namespaces (`kernel.apparmor_restrict_unprivileged_userns = 1`) and ships no AppArmor
profile for bwrap. `install.sh` installs one (this is the one step that needs sudo).
Verify with:

```
bwrap --ro-bind / / --unshare-user --unshare-pid -- /bin/true && echo OK
```

The coarser alternative is disabling the restriction system-wide:
`sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`.

**`Can't bind mount ... on /newroot/usr/local`** `/usr/local` is a symlink whose target
is not exposed. The engine handles the common case (a symlink off `/usr`, e.g. for
CUDA). If you still hit it: `asb --connect '/path/to/real/local = read-only' claude`.

**API or DNS errors such as `FailedToOpenSocket`** Usually `/etc/resolv.conf` is a
symlink into `/run` on systemd-resolved systems. The engine binds the resolved target
automatically; verify with `readlink -f /etc/resolv.conf`.

**Every HTTPS request fails with certificate errors** The proxy CA is not reaching the
sandbox. The engine binds it over the system bundle when
`~/.mitmproxy/mitmproxy-ca-cert.pem` exists (or the file named by
`AGENT_SANDBOX_PROXY_CA`) and warns at launch if it does not; run `install.sh` to
(re)generate the CA. Tools with a private CA store (conda/mamba, pip, a conda-provided
git, node, npm, cargo) are covered by the CA variables the engine sets (see
[network.md](network.md)); a tool with yet another knob needs it forwarded via
`AGENT_SANDBOX_FORWARD`. If you changed the host's CA state while a session was running,
relaunch.

**`creating ~/.local/share/agent-sandbox/proxy-env with micromamba failed (...); the log is ...`
(install.sh)** The installer builds the proxy's environment from conda-forge with its
own micromamba, the one it fetched in the step before
(`fetching ... micromamba-linux-64 failed` is that step's). The parenthesis is
micromamba's last line and the log has the rest; the usual cause is that the host cannot
reach `conda.anaconda.org`. The host's conda and python play no part, so installing one
does not help. Fix the cause and re-run `./install.sh`; everything lands under
`~/.local/share/agent-sandbox`, so nothing system-wide changes.

**`certificate verify failed: Missing Authority Key Identifier` (Python 3.13+)**
The proxy is an old mitmproxy (8.x) whose leaf certificates lack that
extension. Re-run `install.sh`; it installs mitmproxy 12 or newer.

**`CONNECT tunnel failed, response 403` / allowed hosts still 403**
The host is not in `~/.config/agent-sandbox/allowlist.txt` (bare hostnames;
leading `.` for subdomains) and not in this session's `--allow`. Check
`~/.config/agent-sandbox/blocked.log`, `systemctl --user status
agent-sandbox-mitmproxy`, and `journalctl --user -u agent-sandbox-mitmproxy -f`.
A `--allow` host that is refused means the addon does not see this session as
alive; relaunch, and if it persists report it: it is a bug.

**`strict mode needs pasta` / `needs nft` / `found no IPv4 gateway inside the network namespace`**
`AGENT_SANDBOX_NET=strict` needs the `passt` package (`sudo apt install passt`),
`nftables`, and a default route (pasta maps its gateway to the host proxy).
Install passt, then re-run `install.sh` so it adds pasta's AppArmor profile;
without that profile Ubuntu's userns restriction blocks pasta.

**`.agent-sandbox has changed since you approved it ... Refusing to launch`**
The project's `.agent-sandbox` no longer matches the content you approved:
you edited it, or a pull did (inside the sandbox it is read-only, so not the
agent). The launch refuses like this only without a terminal; from a terminal it
shows what changed and asks. Or run `asb --trust` from the project directory: the
same review, without a launch. Do not approve a change you did not make without
reading it.

**`.agent-sandbox is here but has never been approved ... Refusing to launch`**
A new `.agent-sandbox` — yours, or one a cloned repository ships. From a terminal
the launch shows it and asks; from a script, approve it first with
`asb --trust` (`asb --trust --yes` answers yes without asking, so read the
file before you do).

**`.agent-sandbox contains control characters ... refusing it`**, **`purpose file
PATH contains ...`** or **`addendum PATH contains ...`** The file named -- the dot-file, or
a role's purpose file or addendum that it names -- holds a byte other than tab, newline,
printable ASCII or UTF-8 text: an escape sequence, a NUL, a carriage return anywhere but
at a line's end. Such bytes could hide a line from the `--trust` review, so the file is
refused, at the review and at a launch, until they are gone; `cat -v FILE` shows each as
`^X`. A line may end in CRLF, as a Windows editor saves it (one `^M` at its end), mixed
with LF or not: that carriage return hides nothing, and the line is read as its LF twin.

**`this project's approved .agent-sandbox is missing ... Refusing to launch`**
A `.agent-sandbox` you approved is gone. Launching anyway would replace its
policy with the defaults, which for memory scoping is wider. Restore the file,
launch from a terminal to be asked, or run `asb --trust` from the project
directory: with the file missing, either offers to forget the approval.

**`the account 'NAME': '.../accounts/NAME/cache' is a directory where the base's
'~/.claude/cache' is a symlink ... Nothing was started`** The base's entry is a symbolic
link (a dotfiles `~/.claude/cache -> ../dot/cache`), and the account's directory has a
directory with content under the same name. One way it got there: before #409's fix, a
launch on the account covered its copy of the link with that directory and let the agent
write into it, which a launch now never does (the account's copy is the base's link, as
on the base). Another: the account's directory is read-write to a role on it, so a role
can replace the copy of the link with a directory of its own. Either way, what is in it
is what was written there: look, keep what you want elsewhere, and remove the account's
directory to see the base's link there -- or remove the base's link to keep the
account's. The engine does not remove a directory with content.

**`asb: command not found` (or it runs an old version) after moving or pulling the
repo** A normal install copies the engine and profiles under
`~/.local/share/agent-sandbox` and `asb` points there, so moving the clone is fine but a
`git pull` takes effect only after you re-run `./install.sh` (it re-copies). If you used
`./install.sh --dev`, `asb` points at the checkout instead: moving or deleting it breaks
the command (`~/.local/bin/asb` becomes a dangling symlink) — re-run `./install.sh` from
the new location.

**Processes left behind after a sandbox's parent was killed** A keeper whose supervisor
was killed with `-9`, or the overlay holder of an engine before 0.4, can outlive what
started it, holding its namespaces and mounts. List them, then end them, with:

```
probes/orphans.sh           # lists what it finds; changes nothing
probes/orphans.sh --kill
```

It matches by structure only -- a keeper payload, or a holder's `sleep infinity` in a
mount namespace of its own, reparented to pid 1 -- so a running sandbox is never
touched.

**A tool inside cannot find an API token (`AWS_*`, `GH_TOKEN`, ...)**
By design: only an explicit allowlist of variables is forwarded. Per session:
`AGENT_SANDBOX_FORWARD="GH_TOKEN" asb claude`.

**A tool inside cannot reach a file outside the project** Expose it:
`asb --connect '/some/dir = read-only' claude` (or `= read-write`), or a path
declaration under `[connect]`. Secret stores, the sandbox's own configuration
(`~/.config/agent-sandbox`, `~/.mitmproxy`, `~/.local/share/agent-sandbox`,
`~/.local/bin`, `~/.config/systemd`), any directory containing one of those
(`~/.config`, `~/.local`), `/`, `$HOME` and its parents are refused; bind a specific
subdirectory instead. The full list is in `docs/design.md`.

**`refusing to bind '...' as CWD: it is|is inside|contains the secret store ...` /
`... the sandbox's own control plane ...` / `refusing to bind '/' as CWD`** You ran the
agent from a secret store, from the sandbox's own configuration, from a directory
containing one of them, from `/`, or from a parent of your home. Run from a project
directory.

**`mamba install` or `pip install` fails inside** Launch with
`AGENT_SANDBOX_CONDA_WRITE=1`; by default the active env is read-only. The base install
stays read-only either way.

**`no trusted host key for '<host>'` (with `--ssh`)** The host is not in
`~/.ssh/known_hosts` on the host side. Connect once from a host shell (`ssh <host>`) to
record it, then relaunch. Inside the sandbox `known_hosts` is read-only, so unknown
hosts cannot be added from there.

**`Permission denied (publickey)` to host B while running with `--ssh A`**
Working as designed: the agent only signs for hosts named in `--ssh`. Add
`--ssh B` (or `--ssh-unrestricted`).

**Commits inside fail with `Author identity unknown`**
`~/.gitconfig` is not bound in. Set a repo-local identity from a host shell;
the engine prints the exact commands at launch.

## Login expired

An agent's login ends (claude's about a month after it was made), whether it is the
base, your own `~/.claude`, or an [account](config.md#accounts). The engine reads the
expiry from the login file and says it: `asb --list` adds `, login due in N days` to a
role's line within 7 days of it and `, login expired: ...` past it, `asb --role R
--status` prints the date always, and the briefing tells the session in the same
window, so it can tell you. What renews it, as they name it:

- an account: `asb --agent claude --account NAME --login`, from a shell on the host. On
  an existing account directory it runs the agent's login there again;
- the base: `/login` inside a session.

Nothing is said when the expiry cannot be read: no login file, or no expiry in it.

## "no seccomp filter for <arch>"

The filter is compiled per machine by `install.sh` into
`~/.local/share/agent-sandbox/seccomp/<arch>.bpf`, so nothing binary ships. Re-run
`install.sh`. It needs `libseccomp2` (present on any Ubuntu) and installs
`pyseccomp` into the proxy's private Python environment; if that step reported
"seccomp filter NOT compiled", read `~/.local/share/agent-sandbox/seccomp/gen.log`.
A failed compile keeps a filter an earlier run compiled ("the new seccomp filter was NOT
compiled ... The previous one ... is kept"), so this message means none was ever
compiled on this machine, or it was removed.
The filter is on by default, so a launch says this and continues without it,
warning each time. `AGENT_SANDBOX_SECCOMP=on` turns the same situation into a
refusal, which is what you want in a script that must not run unfiltered; and
`AGENT_SANDBOX_SECCOMP=off` stops the warnings.

It is worth fixing rather than silencing: the AppArmor profile `install.sh`
installs for bwrap permits user namespaces to everything running under it, so
on an installed machine the seccomp filter is what stops a sandboxed agent
creating one and regaining capabilities.


## `install.sh` says the proxy environment "is broken ... recreating it"

The proxy runtime (`~/.local/share/agent-sandbox/proxy-env`) is probed with
`mitmdump --version` on every run and rebuilt if it no longer works. Nothing to do: the
rebuild is automatic. A `proxy-venv` an earlier `install.sh` built (a venv of the host's
`python3`, which a later `mamba env update` could swap under it) is no longer used: the
installer builds `proxy-env`, a conda-forge environment made with its own micromamba,
moves the proxy to it, and then removes the venv, saying so (#504). Note that the running proxy
service keeps working until its next restart, so a broken environment is a latent
outage; the rebuild (and the restart the installer performs) is what removes it.


## bubblewrap older than 0.12.0 (Ubuntu 24.04 and 26.04)

agent-sandbox requires bubblewrap 0.12.0 or newer: `install.sh` stops, and `asb`
refuses to launch, when `bwrap --version` is below 0.12.0 or names no version. That
release fixes
**CVE-2026-87766** (GHSA-pxhw-h44j-8pfx): during sandbox setup, a symlink in a
directory the sandboxed process controls could redirect the files and
directories bwrap creates as mount points onto the host, as the launching user.
agent-sandbox creates mount points inside the agent's writable state directory
(`~/.claude`), which is exactly that shape, so the fix matters here. The engine
also uses the overlay options (`--overlay-src`, `--overlay`, `--tmp-overlay`,
`--ro-overlay`, added in 0.11.0) without asking whether bwrap has them.

Ubuntu 24.04 ships 0.9.0. Canonical backported the fix in `0.9.0-1ubuntu0.2`,
then **dropped it again** in `0.9.0-1ubuntu0.3` (noble-security, 2026-09-17,
"Incompatibility with Flatpak"), so a routine `apt upgrade` on 24.04 removes the
fix. Ubuntu 26.04 ships 0.11.1 and is exposed the same way: `0.11.1-1ubuntu0.2`
added the fix (2026-09-14) and `0.11.1-1ubuntu0.3` (resolute-security) dropped it
for the same Flatpak regression. Launchpad publishes 0.12.0-1 only in the
development series. There is no supported PPA: take bubblewrap from Ubuntu's own
source, rebuilt locally. It takes a few minutes and needs root only for `apt`.

**The installer does it:**

```
./install.sh --rebuild-bwrap --dry-run   # the plan: the version it builds, the pinned sums, every command
./install.sh --rebuild-bwrap
```

It runs on Ubuntu only (elsewhere it refuses and points here). It does nothing when the
installed `bwrap` is 0.12.0 or newer, and says `sudo apt install bubblewrap` instead
when apt's candidate is. Otherwise it fetches Ubuntu's 0.12.0-1 source package into
`${TMPDIR:-/tmp}/agent-sandbox-bwrap-0.12.0-1`, checks it against SHA-256 sums pinned in
the installer, holds the installed bubblewrap, builds the package as you with the local
version `0.12.0-1~<codename>1`, installs it, releases the hold, and checks the installed
`bwrap`. Two build messages are expected: dpkg-source cannot verify the `.dsc` signature
without a Debian keyring (the pinned sums are the check), and dpkg-genchanges calls
`0.12.0-1~<codename>1` earlier than `0.12.0-1` (the tilde version, by design). The
`.deb` stays in that directory, so it can be reinstalled. If a step fails, the hold
stays in place and the message says so; `sudo apt-mark unhold bubblewrap` releases it.
`install.sh` itself names this option when it stops on an older bubblewrap on Ubuntu,
and `sudo apt install bubblewrap` when apt already has 0.12.0 or newer; `asb`'s refusal
names it too. `--rebuild-bwrap` is a run of its own, so it works from the old
bubblewrap; run the plain `./install.sh` after it.

**By hand**, the same steps:

1. **Protect the installed version first**, so an `apt upgrade` in the meantime
   cannot regress it, then install the build tools:

   ```
   sudo apt-mark hold bubblewrap
   sudo apt update
   sudo apt install build-essential fakeroot dpkg-dev
   ```

2. **Fetch Ubuntu's 0.12.0-1 source from Launchpad, verify it, and install its
   Build-Depends**, which `apt-get build-dep` reads from the `.dsc` (no package list to
   keep per release). The `.dsc` lists SHA-256 sums for the two tarballs; the orig
   tarball is byte-identical to upstream's release asset (verified 2026-09-18). The
   `.dsc` is signed by the Debian maintainer's key
   `7A073AD1AE694FA25BFF62E5235C099D3EB33076`; with `debian-keyring` installed,
   `gpg --verify --keyring /usr/share/keyrings/debian-keyring.gpg bubblewrap_0.12.0-1.dsc`
   checks it.

   ```
   mkdir bwrap-0.12 && cd bwrap-0.12
   B=https://launchpad.net/ubuntu/+archive/primary/+sourcefiles/bubblewrap/0.12.0-1
   for f in bubblewrap_0.12.0-1.dsc bubblewrap_0.12.0.orig.tar.xz bubblewrap_0.12.0-1.debian.tar.xz; do
     curl -sSL -o "$f" "$B/$f"
   done
   sha256sum -c <<'SUMS'
   e81987f8d90b30b581299870592affaa8d9a17caf05112d303916312b7afd60a  bubblewrap_0.12.0-1.dsc
   9760d007363e3abba7c747489910f9f82d9fca53ba3bd3282e396fa3c97a3314  bubblewrap_0.12.0.orig.tar.xz
   60691fa8488db2de4dd19d59fb0b084e692695c38616dcf8e20b08a4d372ab93  bubblewrap_0.12.0-1.debian.tar.xz
   SUMS
   sudo apt-get build-dep ./bubblewrap_0.12.0-1.dsc
   dpkg-source -x bubblewrap_0.12.0-1.dsc src
   ```

3. **Give it a local version that outranks anything the release will ship** (and stays
   below a real 0.12.0-1), and build without the package's test suite. The tests run the
   freshly built `bwrap` from the build directory, which the AppArmor restriction on
   unprivileged user namespaces refuses (only `/usr/bin/bwrap` has the installer's
   profile); the installed binary is tested afterwards instead.

   ```
   cd src
   c=$(. /etc/os-release && echo "$VERSION_CODENAME")
   { printf 'bubblewrap (0.12.0-1~%s1) %s; urgency=medium\n\n  * No-change rebuild of 0.12.0-1 for %s.\n\n -- %s <%s>  %s\n\n' \
       "$c" "$c" "$c" "$(git config user.name)" "$(git config user.email)" "$(date -R)"; cat debian/changelog; } >debian/changelog.new
   mv debian/changelog.new debian/changelog
   DEB_BUILD_PROFILES=nocheck DEB_BUILD_OPTIONS=nocheck dpkg-buildpackage -us -uc -b
   ```

4. **Install and release the hold.** The local version is higher than the
   archive's, so apt will not replace it. The install needs
   `--allow-change-held-packages`, since the package is on hold from step 1.

   ```
   sudo apt install --allow-change-held-packages ../bubblewrap_0.12.0-1~"$c"1_"$(dpkg --print-architecture)".deb
   sudo apt-mark unhold bubblewrap
   bwrap --version
   ```

5. **Verify the sandbox still works.** The installer's AppArmor profile is keyed
   on `/usr/bin/bwrap`, so it still applies; `bwrap --ro-bind / / --unshare-user
   --unshare-pid -- /bin/true` must succeed. From a checkout, `tests/run.sh
   integration` runs the real-bwrap suite. Measured on 24.04 with this recipe:
   the suite passes unchanged, a launch through the installed engine behaves as
   before, and an overlay mount works inside bubblewrap's user namespace with the
   engine's own flags.

Re-run `install.sh` afterwards only if you want its report to show the new
version; nothing it installs depends on it.
