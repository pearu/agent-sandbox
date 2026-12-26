#!/usr/bin/env bats
# Engine flag parsing, profile selection and refusals, via the stub bwrap.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
}

@test "no command: exit 2 with the calling convention and the profiles" {
  run_engine -- asb
  [ "$status" -eq 2 ]
  [[ "$output" == *"no agent for role 'default'"*"asb --agent AGENT"*"asb [ENGINE FLAGS] CMD [AGENT ARGS]"*"[agent:default] command = AGENT, or for every role: asb --apply '[agent]' 'command = claude'"* ]]
  [[ "$output" == *"profiles available"*"claude"* ]]
  [ ! -s "$H/argv" ]
  # an agent option before any command is an option the engine does not have
  run_engine -- asb --json
  [ "$status" -eq 2 ]
  [[ "$output" == *"'--json' is not an option of agent-sandbox"*"asb --role reviewer claude -r"* ]]
  [ ! -s "$H/argv" ]
  run_engine -- asb --role x -r claude
  [ "$status" -eq 2 ]
  [[ "$output" == *"'-r' is not an option"* ]]
}

@test "--help before a command prints engine usage; after one it goes to the agent" {
  run_engine -- agent-sandbox --help
  [ "$status" -eq 0 ]
  [[ "$output" == usage:* ]]
  run_engine -- asb claude --help
  [ "$status" -eq 0 ]
  # the briefing's own --settings goes before the agent's arguments (JOINB), and
  # --help is the user's, as typed
  [ "${JOINV[1]}" = --help ]
  [ "${JOINB[0]}" = --settings ]
  # the agent's help ends with a footer pointing at --engine-help
  [[ "$output" == *"--engine-help"* ]]
  [[ "$output" == *"runs inside a sandbox"* ]]
}

@test "when bwrap itself cannot run, the engine names the unsandboxed way back in" {
  # The agent itself is not affected, and the message names it, resolved. 127 is
  # what a shell returns when the
  # command does not exist; a stub that exits 127 exercises OUR handling of it
  # without depending on PATH resolution (making the stub unexecutable does not
  # work: the lookup then finds the real bwrap further along PATH).
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
: >"${BWRAP_DUMP:?}"; exit 127
STUB
  chmod +x "$H/bin/bwrap"
  RUN_EXPECT=127 run_engine -- asb claude --version
  [ "$status" -eq 127 ]
  [[ "$output" == *"the sandbox did not start"* ]]
  [[ "$output" == *"without the sandbox"* ]]
  # the actual binary, not just the idea of one
  [[ "$output" == *"claude    ($H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude)"* ]]
  [[ "$output" == *"troubleshooting.md"* ]]
}

@test "a bubblewrap below 0.12.0 refuses the launch, naming its version and --rebuild-bwrap; nothing is started" {
  local v
  for v in 0.11.1 0.9.0 0.11.99; do
    rm -f "$H/argv.env"
    run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION="$v" -- asb claude --version
    [ "$status" -eq 1 ]
    [[ "$output" == *"bubblewrap $v ($H/bin/bwrap) is below 0.12.0, which agent-sandbox needs (it fixes CVE-2026-87766); refusing to launch."* ]]
    [[ "$output" == *"./install.sh --rebuild-bwrap"*"docs/troubleshooting.md, 'bubblewrap older than 0.12.0'"* ]]
    [ ! -s "$H/argv" ]     # bwrap was never run to launch
    [ ! -e "$H/argv.env" ] # (the stub writes this at every launch, never for --version)
    [ ! -s "$H/join" ]     # nothing joined
    [[ "$output" != *"the sandbox did not start"* ]]
  done
  # the same for --exec, which builds the same sandbox
  run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb --profile claude --exec true
  [ "$status" -eq 1 ]
  [[ "$output" == *"bubblewrap 0.11.1 ($H/bin/bwrap) is below 0.12.0"* ]]
  [ ! -s "$H/argv" ]
}

@test "a launch refused on a bubblewrap below 0.12.0 leaves no role store behind (--list shows no role)" {
  local st="$H/home/.local/state/agent-sandbox" before
  before="$(cd "$H/home" && find . | sort)"
  run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb --role r9 claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"is below 0.12.0"* ]]
  [ "$(cd "$H/home" && find . | sort)" = "$before" ]
  run ! compgen -G "$st/claude/*/r9"
  run_engine -- asb --list
  [[ "$output" != *r9* ]]
}

@test "a bwrap whose --version names no version is refused as below 0.12.0: nothing vouches for it" {
  local v
  for v in '' unknown 0.12.0-rc1 v0.12.0; do
    run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION="$v" -- asb claude --version
    [ "$status" -eq 1 ]
    if [[ -z "$v" ]]; then
      [[ "$output" == *"bwrap --version ($H/bin/bwrap) names no version; agent-sandbox needs bubblewrap 0.12.0 or newer"* ]]
    else
      [[ "$output" == *"bubblewrap $v ($H/bin/bwrap) is below 0.12.0"* ]]
    fi
    [[ "$output" == *"./install.sh --rebuild-bwrap"* ]]
    [ ! -s "$H/argv" ]
  done
}

@test "bubblewrap 0.12.0 and newer launch" {
  local v
  for v in 0.12.0 0.12.1 0.13.0 1.0 1.0.0 2; do
    run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION="$v" -- asb claude --version
    [ "$status" -eq 0 ]
    [[ "$output" != *"below 0.12.0"* ]]
    [ -s "$H/argv" ]
  done
}

@test "what never runs bwrap is not refused on an old bubblewrap: engine help, --check, --preset none, a verb with no role running" {
  local old=AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1
  run_engine "$old" -- agent-sandbox --help
  [ "$status" -eq 0 ]
  [[ "$output" == usage:* ]]
  run_engine "$old" -- asb --engine-help
  [ "$status" -eq 0 ]
  [[ "$output" != *"below 0.12.0"* ]]
  run_engine "$old" -- asb --check claude
  [ "$status" -eq 0 ]
  [[ "$output" != *"below 0.12.0"* ]]
  [ ! -s "$H/argv" ]
  run_engine "$old" -- asb --preset none claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: --version"* ]]
  [[ "$output" != *"below 0.12.0"* ]]
  run_engine "$old" -- asb --status claude
  [[ "$output" != *"below 0.12.0"* ]]
  run_engine "$old" -- asb claude agents
  [ "$status" -eq 0 ]
  [[ "$output" == *"is not running, so it has no background sessions"* ]]
  [[ "$output" != *"below 0.12.0"* ]]
}

@test "a normal non-zero exit from the agent is NOT mistaken for a broken sandbox" {
  # Only 126/127 from the launch mean bwrap could not run; anything else is the
  # agent's own status -- the joined command's -- and suggesting the emergency exit
  # there would be noise.
  run_engine JOIN_EXIT=3 -- asb claude --version
  [ "$status" -eq 3 ]
  [[ "$output" != *"the sandbox did not start"* ]]
}

@test "--version before the command prints the engine's version and exits without launching" {
  run_engine -- asb --version
  [ "$status" -eq 0 ]
  # derived from the VERSION file next to the engine, not hardcoded, so a
  # release bump does not need to touch this test; a build marker may follow.
  [[ "$output" == "agent-sandbox $(cat "$REPO_ROOT/VERSION")"* ]]
  [ ! -s "$H/argv" ]
  # after the command it is the agent's, untouched
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  join_has --version
  [[ "$output" != "agent-sandbox $(cat "$REPO_ROOT/VERSION")"* ]]
}

@test "--engine-help prints the engine usage even with a profile, and does not launch the agent" {
  run_engine -- asb --engine-help claude
  [ "$status" -eq 0 ]
  [[ "$output" == usage:* ]]
  [[ "$output" == *"--allow"* && "$output" == *"--trust"* && "$output" == *"--engine-help"* ]]
  [ ! -s "$H/argv" ]
  # also reachable without a profile via the engine name
  run_engine -- agent-sandbox --engine-help
  [ "$status" -eq 0 ]
  [[ "$output" == usage:* ]]
  [ ! -s "$H/argv" ]
}

@test "the command names the profile; --profile NAME, --profile=NAME and a path give identical argv" {
  # Session-scoped paths are normalised away: the briefing and state isolation
  # both bind files out of a per-launch session directory whose name is random,
  # so two identical invocations legitimately differ in exactly those paths.
  # How the profile was selected is what this test is about -- and normalising
  # beats switching those features off, since then the argv compared is the one
  # a real launch produces.
  norm() { sed 's/session\.[A-Za-z0-9]\{6\}/session.NORMALISED/g; s/[0-9a-f]\{32\}:x@/TOKEN:x@/g' "$1"; }
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  norm "$H/argv" >"$H/argv.a"
  run_engine -- agent-sandbox --profile claude claude --version
  [ "$status" -eq 0 ]
  norm "$H/argv" >"$H/argv.b" && cmp -s "$H/argv.b" "$H/argv.a"
  run_engine -- agent-sandbox --profile=claude claude --version
  norm "$H/argv" >"$H/argv.b" && cmp -s "$H/argv.b" "$H/argv.a"
  # a path whose basename is the profile's name, here the link on PATH itself: that
  # profile, but the file the path names is the agent, bound alone (#6), and that is
  # the only difference
  run_engine -- asb "$H/bin/claude" --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$STUB_AGENT_DIR/claude" "$STUB_AGENT_DIR/claude"
  run ! argv_has --ro-bind "$STUB_AGENT_DIR" "$STUB_AGENT_DIR"
  norm "$H/argv" | grep -vxF -e --ro-bind -e "$STUB_AGENT_DIR/claude" >"$H/argv.b"
  grep -vxF -e --ro-bind -e "$STUB_AGENT_DIR" -e --symlink -e 2.1.300 -e "${STUB_AGENT_DIR%/*}/current" "$H/argv.a" >"$H/argv.c"
  cmp -s "$H/argv.b" "$H/argv.c"
  # the normalisation must actually have had something to normalise, or this
  # test would be comparing raw argvs and passing for the wrong reason
  grep -q 'session\.NORMALISED' "$H/argv.a"
}

@test "the agent is what the command resolves to, through its symlinks, and the agent's options are its own" {
  run_engine -- asb claude --role x --version
  [ "$status" -eq 0 ]
  # $H/bin/claude links into versions/, as the native installer's launcher does
  [ "${JOINV[0]}" = "$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude" ]
  # everything after the command is the agent's, engine-looking words included
  join_has --role x --version
  [[ "$output" != *"role: x"* ]]
}

@test "a versioned binary runs with --profile; without it its basename names no profile" {
  mkdir -p "$H/opt"
  cp "$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude" "$H/opt/2.1.284"
  run_engine -- asb "$H/opt/2.1.284" --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"'$H/opt/2.1.284' names no profile"*"--profile NAME $H/opt/2.1.284"* ]]
  [ ! -s "$H/argv" ]
  run_engine -- asb --profile claude "$H/opt/2.1.284" --version
  [ "$status" -eq 0 ]
  [ "${JOINV[0]}" = "$H/opt/2.1.284" ]
  # bound read-only at its host path, so the sandbox sees it wherever it lives
  argv_has --ro-bind "$H/opt/2.1.284" "$H/opt/2.1.284"
  # relative to where the command is typed, as a shell would take it
  RUN_CWD="$H/opt" run_engine -- asb --profile claude ./2.1.284 --version
  [ "$status" -eq 0 ]
  [ "${JOINV[0]}" = "$H/opt/2.1.284" ]
  run_engine -- asb --profile claude "$H/opt/nosuch" --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"'$H/opt/nosuch' is not an executable file"* ]]
}

@test "no agent on PATH, for a profile with no install recipe: refused, naming the path form" {
  plain_profiles
  rm "$PLAIN_BIN"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb plain --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"no 'plain' on PATH to run"*"asb --profile plain /path/to/plain"* ]]
  [ ! -s "$H/argv" ]
}

@test "a verb needs a profile, not a command: both spellings name the same role" {
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  local a="$output"
  run_engine -- asb --profile claude --status
  [ "$status" -eq 0 ]
  [ "$output" = "$a" ]
  [[ "$output" == *"role 'default' of $H/proj"* ]]
}

@test "--exec needs --profile: the words after it are another command's" {
  run_engine -- asb --exec true
  [ "$status" -eq 2 ]
  [[ "$output" == *"--exec needs the profile whose sandbox it runs in: asb --profile NAME --exec true"* ]]
  [ ! -s "$H/argv" ]
}

@test "any name for the engine is the engine, a profile's name too" {
  mkdir -p "$H/mine"
  ln -s "$ENGINE" "$H/mine/sb"
  run_engine -- "$H/mine/sb" claude --version
  [ "$status" -eq 0 ]
  [ "${JOINV[0]}" = "$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude" ]
  mkdir -p "$H/old"
  ln -s "$ENGINE" "$H/old/claude"
  run_engine -- "$H/old/claude" --version
  [ "$status" -eq 0 ]
  [[ "$output" == "agent-sandbox $(cat "$REPO_ROOT/VERSION")"* ]]
  [ ! -s "$H/argv" ]
}

@test "a link to ANOTHER copy of the engine is passed over too: an installed copy, run from a checkout" {
  plain_profiles
  mkdir -p "$H/old" "$H/app"
  cp "$ENGINE" "$H/app/agent-sandbox"
  ln -s "$H/app/agent-sandbox" "$H/old/plain"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" PATH="$H/old:$H/bin:/usr/bin:/bin" -- asb plain --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"note: $H/old/plain is agent-sandbox itself, not the agent; passing over it"* ]]
  [ "${JOINV[0]}" = "$PLAIN_BIN" ]
}

@test "a link to the engine at the agent's name earlier on PATH is passed over, with a note: the agent is the next one" {
  plain_profiles
  mkdir -p "$H/old"
  ln -s "$ENGINE" "$H/old/plain"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" PATH="$H/old:$H/bin:/usr/bin:/bin" -- asb plain --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"note: $H/old/plain is agent-sandbox itself, not the agent; passing over it"* ]]
  [ "${JOINV[0]}" = "$PLAIN_BIN" ]
}

@test "unknown, path-like or missing profile names are refused with exit 2" {
  run_engine -- agent-sandbox --profile codex claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"no profile 'codex'"* ]]
  run_engine -- agent-sandbox --profile ../profiles/claude claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"bad profile name"* ]]
  run_engine -- agent-sandbox --profile
  [ "$status" -eq 2 ]
  printf '#!/bin/sh\n' >"$H/bin/nosuch"
  chmod +x "$H/bin/nosuch"
  run_engine -- asb nosuch --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"'nosuch' names no profile"* ]]
}

@test "AGENT_SANDBOX_PROFILE_DIR overrides where profiles live" {
  mkdir -p "$H/profiles2"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"names no profile"*"profiles available in $H/profiles2: (none)"* ]]
  # a profile is a directory holding profile.sh (#181); its own command is what a verb
  # or --exec runs, looked up on PATH
  mkdir -p "$H/profiles2/other"
  printf ':\n' >"$H/profiles2/other/profile.sh"
  printf '[agent]\ncommand = x\n' >"$H/profiles2/other/agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- agent-sandbox --profile other --exec true
  [ "$status" -ne 0 ]
  [[ "$output" == *"no 'x' on PATH to run"* ]]
  # a script that sets it is refused: the dot-file says it (T103)
  printf 'profile_command=y\n' >"$H/profiles2/other/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- agent-sandbox --profile other --exec true
  [ "$status" -ne 0 ]
  [[ "$output" == *"$H/profiles2/other/profile.sh sets profile_command, which its own dot-file says now"* ]]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb
  [[ "$output" == *"profiles available in $H/profiles2: other"* ]]
}

@test "a profile whose script sets what its dot-file says is refused, naming each variable and the key to write; --shutdown and --status go on (T103)" {
  local P="$H/profiles2/other" w how
  mkdir -p "$P"
  printf '[agent]\ncommand = true\n' >"$P/agent-sandbox"
  # what the script sets, the variable, the line to write
  # shellcheck disable=SC2016 # the script's own
  for w in "profile_command=/x y|profile_command|command = /x y" 'profile_command="${BASH_SOURCE[0]%/*}/a.sh"|profile_command|command = {profile}/a.sh' \
    "profile_command=|profile_command|command = " "profile_self_contained=1|profile_self_contained|self-contained = yes" \
    "profile_project_env_set=1|profile_project_env_set|project-env-set = yes" "profile_by_name_only=1|profile_by_name_only|by-name-only = yes" \
    "profile_dotfile_keys=(a b)|profile_dotfile_keys|project-keys = a b"; do
    how="${w%%|*}" w="${w#*|}"
    [[ "$how" != *" y" ]] || how="profile_command='/x y'"
    printf '%s\n' "$how" >"$P/profile.sh"
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --profile other --exec true
    [ "$status" -eq 1 ]
    [ "$output" = "agent-sandbox: profile 'other': $P/profile.sh sets ${w%%|*}, which its own dot-file says now: write '${w#*|}' in [agent] of $P/agent-sandbox, and take it out of the script (docs/profiles.md, The profile's dot-file)" ] || {
      echo "$how: $output"
      return 1
    }
    [ ! -s "$H/argv" ]
  done
  # two are said in the one line; --check refuses as a launch does
  printf 'profile_self_contained=1\nprofile_dotfile_keys=(k)\n' >"$P/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --profile other --check
  [ "$status" -ne 0 ]
  [[ "$output" == *"sets profile_self_contained, profile_dotfile_keys, which its own dot-file says now: write 'self-contained = yes', 'project-keys = k' in [agent]"* ]]
  # what looks at a role that runs, or stops it, goes on
  for w in --status --shutdown; do
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --profile other --role r "$w"
    [[ "$output" == *"which its own dot-file says now"*"role r"* || "$output" == *"which its own dot-file says now"*"role 'r'"* ]]
  done
  # the defaults, as the engine sets them before the script, are nothing set
  printf 'profile_command=other\nprofile_self_contained=0\nprofile_by_name_only=\nprofile_dotfile_keys=()\n' >"$P/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --profile other --exec true
  [ "$status" -eq 0 ]
}

@test "the profile name 'agent' is reserved: by --profile or by the command's name, refused (#355)" {
  mkdir -p "$H/profiles2/agent"
  printf 'profile_command=agent\n' >"$H/profiles2/agent/profile.sh"
  printf '#!/bin/sh\n' >"$H/bin/agent"
  chmod +x "$H/bin/agent"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --profile agent --exec true
  [ "$status" -eq 2 ]
  [[ "$output" == *"the profile name 'agent' is reserved"* ]]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb agent
  [ "$status" -eq 2 ]
  [[ "$output" == *"the profile name 'agent' is reserved"* ]]
  [ ! -s "$H/argv" ]
}

# shellcheck disable=SC2088 # a literal ~ is what a profile writes; the engine expands it
@test "[agent] base: the profile's state directory, bound read-write first and created when absent; checked as a bind (#175)" {
  mkdir -p "$H/profiles2/other"
  printf ':\n' >"$H/profiles2/other/profile.sh"
  printf '[agent]\ncommand = true\nbase = ~/.other\n' >"$H/profiles2/other/agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- agent-sandbox --profile other --exec true
  [ "$status" -eq 0 ]
  [ -d "$H/home/.other" ] # created
  argv_has --bind "$H/home/.other" "$H/home/.other"
  # a base that is protected, relative, or $HOME itself is refused, and nothing launches
  local base
  # a project's conda environment under agent-sandbox's conda root is declarable, but
  # not a profile's base: that is a declaration's carve-out only
  mkdir -p "$H/home/.local/share/agent-sandbox/conda/envs/proj-0123456789ab/dev"
  for base in '~/.ssh' 'rel/dir' '~' '~/.local/share/agent-sandbox/conda/envs/proj-0123456789ab/dev'; do
    printf '[agent]\ncommand = true\nbase = %s\n' "$base" >"$H/profiles2/other/agent-sandbox"
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- agent-sandbox --profile other --exec true
    [ "$status" -ne 0 ]
    [[ "$output" == *"[agent] base"* ]]
    [ ! -s "$H/argv" ]
  done
  # the claude profile's own is ~/.claude, bound before its channels layer on it
  # (isolated: there every channel has a bind of its own)
  TEST_PRESET=isolated run_engine -- asb claude --version
  [ "$(argv_index "$H/home/.claude")" -lt "$(argv_index "$H/home/.claude/CLAUDE.md")" ]
}

@test "a project's [claude] base is not the project's to set: warned of at the review, and ignored" {
  mkdir -p "$H/proj/elsewhere"
  printf '[claude]\nbase = %s\n' "$H/proj/elsewhere" >"$H/proj/.agent-sandbox"
  run_review
  [[ "$output" == *"[claude] key 'base' is not one this profile reads"* ]]
}

@test "sourced mode: agent_sandbox() takes the command as run, and never infers a profile from \$0" {
  pushd "$H/proj" >/dev/null
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm BWRAP_DUMP="$H/argv" \
    JOIN_DUMP="$H/join" AGENT_SANDBOX_JOIN="$H/bin/join-stub.py" AGENT_SANDBOX_KEEPER_GRACE=0 \
    bash -c "source '$ENGINE'; agent_sandbox claude --version"
  popd >/dev/null
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ]
  pushd "$H/proj" >/dev/null
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm BWRAP_DUMP="$H/argv" \
    bash -c "source '$ENGINE'; agent_sandbox"
  popd >/dev/null
  [ "$status" -eq 2 ]
  [[ "$output" == *"no agent for role 'default'"* ]]
}

@test "--ssh flags: values required, mutual exclusion, lifetime syntax, key readability" {
  run_engine -- asb --ssh
  [ "$status" -eq 2 ] && [[ "$output" == *"--ssh needs a host"* ]]
  run_engine -- asb --ssh-unrestricted --ssh example.test claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"mutually exclusive"* ]]
  run_engine -- asb --ssh-timeout 5m claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"need --ssh HOST"* ]]
  run_engine -- asb --ssh example.test --ssh-timeout 5x claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"bad lifetime"* ]]
  run_engine -- asb --ssh example.test --ssh-key /nope claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"cannot read"* ]]
  [ ! -s "$H/argv" ]
}

@test "--ssh: the public half of each loaded key is bound read-only at its path, never the private file; a key without one is said" {
  make_ssh_stubs
  local s="$H/home/.ssh"
  # the key ssh -G picks: with IdentitiesOnly yes, ssh inside finds the agent's key by its .pub
  : >"$s/id_ed25519.pub"
  run_engine -- asb --ssh example.test claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$s/id_ed25519.pub" "$s/id_ed25519.pub"
  run ! argv_has "$s/id_ed25519"
  # --ssh-key k with k.pub
  : >"$s/k"
  : >"$s/k.pub"
  run_engine -- asb --ssh example.test --ssh-key "$s/k" claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$s/k.pub" "$s/k.pub"
  run ! argv_has "$s/k"
  # no k.pub: no bind, and the launch says so
  rm "$s/k.pub"
  run_engine -- asb --ssh example.test --ssh-key "$s/k" claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session agent: no readable $s/k.pub; inside the sandbox ssh offers this key only where the config does not say IdentitiesOnly yes"* ]]
  run ! argv_has "$s/k.pub"
  run ! argv_has "$s/k"
}

@test "--allow: hostnames and .domains accepted, junk refused, ignored without a proxy" {
  run_engine -- asb --allow 'bad host' claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"--allow: bad host"* ]]
  run_engine -- asb --allow 'host/path' claude --version
  [ "$status" -eq 2 ]
  run_engine -- asb --allow
  [ "$status" -eq 2 ]
  run_engine AGENT_SANDBOX_NET=none -- asb --allow pypi.org claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"--allow is ignored"* ]]
  [ -z "$(ls -A "$H/base" 2>/dev/null)" ]
}

@test "--host-port/--agent-port: a port 1024-65535 or none; junk and system ports refused; noted and ignored outside strict" {
  run_engine -- asb --host-port
  [ "$status" -eq 2 ] && [[ "$output" == *"--host-port needs a port"* ]]
  run_engine -- asb --agent-port 80 claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"--agent-port: port 80 refused (below 1024"* ]]
  run_engine -- asb --host-port 70000 claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"--host-port: bad port '70000'"* ]]
  run_engine -- asb --host-port 8x claude --version
  [ "$status" -eq 2 ]
  [ ! -s "$H/argv" ]
  run_engine -- asb --host-port 5432 --agent-port=8000 claude --version # proxy mode
  [ "$status" -eq 0 ]
  [[ "$output" == *"--host-port/--agent-port are ignored with AGENT_SANDBOX_NET=proxy"* ]]
  run_engine AGENT_SANDBOX_NET=none -- asb --agent-port none claude --version
  [ "$status" -eq 0 ] && [[ "$output" == *"are ignored with AGENT_SANDBOX_NET=none"* ]]
  run_engine AGENT_SANDBOX_HOST_PORTS=80 -- asb claude --version # a bad knob value is a config error
  [ "$status" -eq 1 ] && [[ "$output" == *"below 1024"* ]]
}

@test "--agent-port [ADDR:]PORT: an IPv4 address or 0.0.0.0 taken, in the flag, its = form, the knob and [net]; a hostname, IPv6, a CIDR, a system port, two addresses for one port refused (#335)" {
  run_engine -- asb --agent-port 0.0.0.0:2222 --agent-port=192.168.1.153:2223 --agent-port 127.0.0.1:2224 claude --version
  [ "$status" -eq 0 ]
  local t
  for t in localhost:2222 ::1:2222 '[::1]:2222' 10.0.0.0/8:2222 192.168.1.0/24 256.1.1.1:2222 0.0.0.0:none :2222; do
    run_engine -- asb --agent-port "$t" claude --version
    [ "$status" -eq 2 ]
    [[ "$output" == *"--agent-port: bad port '$t' (expected PORT, or ADDR:PORT with ADDR an IPv4 address of this host or 0.0.0.0 for every one -- not a hostname, a CIDR or IPv6, which is not taken yet; or none)"* ]]
    [ ! -s "$H/argv" ]
  done
  run_engine -- asb --agent-port=example.org:2222 claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"bad port 'example.org:2222'"* ]]
  run_engine -- asb --agent-port 0.0.0.0:22 claude --version
  [ "$status" -eq 2 ] && [[ "$output" == *"--agent-port 0.0.0.0:22: port 22 refused (below 1024"* ]]
  run_engine -- asb --host-port 0.0.0.0:5432 claude --version # the other direction takes no address
  [ "$status" -eq 2 ] && [[ "$output" == *"--host-port: bad port '0.0.0.0:5432'"* ]]
  # one address per port, across the flag, the knob and the file
  run_engine -- asb --agent-port 2222 --agent-port 0.0.0.0:2222 claude --version
  [ "$status" -eq 1 ] && [[ "$output" == *"--agent-port: port 2222 is named twice, as 2222 and 0.0.0.0:2222; one address per port"* ]]
  run_engine AGENT_SANDBOX_AGENT_PORTS="192.168.1.153:2222" -- asb --agent-port 0.0.0.0:2222 claude --version
  [ "$status" -eq 1 ] && [[ "$output" == *"port 2222 is named twice, as 0.0.0.0:2222 and 192.168.1.153:2222"* ]]
  run_engine -- asb --agent-port 127.0.0.1:2222 --agent-port 2222 claude --version # one spelling of the same thing
  [ "$status" -eq 0 ]
  run_engine AGENT_SANDBOX_AGENT_PORTS="localhost:2222" -- asb claude --version
  [ "$status" -eq 1 ] && [[ "$output" == *"bad port 'localhost:2222'"* ]]
  local proj
  proj="$(cd "$H/proj" && pwd -P)"
  printf '[net]\nagent-port = 0.0.0.0:2222\n' >"$proj/.agent-sandbox"
  mkdir -p "$H/home/.config/agent-sandbox/trust"
  sha256sum -- "$proj/.agent-sandbox" | cut -d' ' -f1 >"$H/home/.config/agent-sandbox/trust/$(printf '%s' "$proj" | sha256sum | cut -d' ' -f1)"
  run_engine -- asb --agent-port 2222 claude --version
  [ "$status" -eq 1 ] && [[ "$output" == *"port 2222 is named twice, as 2222 and 0.0.0.0:2222"* ]]
}

@test "unknown network mode is refused" {
  run_engine AGENT_SANDBOX_NET=bogus -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"unknown AGENT_SANDBOX_NET"* ]]
}

@test "--exec runs the given command in the sandbox instead of the agent" {
  run_engine -- asb --profile claude --exec /bin/echo hello world
  [ "$status" -eq 0 ]
  # the sandbox is still built; only the command at the end differs
  argv_has --ro-bind "$STUB_AGENT_DIR" "$STUB_AGENT_DIR"
  # the command is what is joined into the keeper, exactly as given
  [ "${JOINV[*]}" = "/bin/echo hello world" ]
  # the agent binary is NOT the thing being executed
  run ! join_has "$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude"
}

@test "--exec passes flags of its own through untouched, and needs a command" {
  # the command's flags must reach the command, not be eaten by the engine
  run_engine -- asb --profile claude --exec python3 -c 'print(1)'
  [ "$status" -eq 0 ]
  [ "${#JOINV[@]}" -eq 3 ] && join_has python3 -c 'print(1)'
  run_engine -- asb --profile claude --exec
  [ "$status" -eq 2 ]
  [[ "$output" == *"--exec needs a command"* ]]
}

@test "engine flags before --exec still apply; everything after belongs to the command" {
  run_engine -- asb --allow pypi.org --profile claude --exec bash -l --allow evil.example
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist: pypi.org"* ]]
  [[ "$output" != *evil.example* ]] # the second --allow is the command's argument
  [ "${JOINV[*]}" = "bash -l --allow evil.example" ]
}

@test "--exec runs the words as a command inside, whatever agent verb they spell" {
  # `claude agents` is a verb the engine joins into the role's launch; under --exec
  # the words name a program to run INSIDE the sandbox instead
  run_engine -- asb --profile claude --exec update --foo
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ] # bwrap WAS invoked; it did not take the host-side path
  [ "${JOINV[*]}" = "update --foo" ]
  [[ "$output" != *"on the host"* ]]
  run_engine -- asb --profile claude --exec agents
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ]
  [ "${JOINV[*]}" = agents ]
  [[ "$output" != *"runs natively"* ]]
}

@test "quiet by default: the routine status lines appear only with --verbose" {
  run_engine AGENT_SANDBOX_VERBOSE= -- asb --allow pypi.org claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"session allowlist"* ]]               # quiet by default
  argv_has --ro-bind "$STUB_AGENT_DIR" "$STUB_AGENT_DIR" # and the launch is unchanged
  run_engine AGENT_SANDBOX_VERBOSE= -- asb --verbose --allow pypi.org claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist: pypi.org"* ]]
}

@test "AGENT_SANDBOX_VERBOSE does the same, and rejects a value it does not understand" {
  run_engine AGENT_SANDBOX_VERBOSE=on -- asb --allow pypi.org claude --version
  [[ "$output" == *"session allowlist: pypi.org"* ]]
  run_engine AGENT_SANDBOX_VERBOSE=off -- asb --allow pypi.org claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"session allowlist"* ]]
  run_engine AGENT_SANDBOX_VERBOSE=maybe -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"AGENT_SANDBOX_VERBOSE='maybe' is not recognised"* ]]
}

@test "quiet never hides a refusal, a warning, or an unsandboxed notice" {
  # a refusal: the launch must still explain itself, and still fail
  mkdir -p "$H/home/.aws"
  run_engine AGENT_SANDBOX_VERBOSE= -- asb --connect "$H/home/.aws = read-write" claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *refusing* ]]
  [ ! -s "$H/argv" ]
  # a warning about a path that is not there
  run_engine AGENT_SANDBOX_VERBOSE= -- asb --connect "$H/no-such-dir = read-only" claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"does not exist, so its declaration is skipped"* ]]
  # and a notice that something runs OUTSIDE the sandbox
  run_engine AGENT_SANDBOX_VERBOSE= -- asb --preset none claude -p hi
  [[ "$output" == *"preset none: running claude with no sandbox"* ]]
}

@test "--resume: the profile's resume words after the agent's own arguments; after the command it is the agent's (#355)" {
  run_engine -- asb --role r --resume claude --model x
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--model x --continue" ]
  run_engine -- asb --resume claude
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--continue" ]
  # after the command, --resume is Claude Code's own, and the engine adds nothing
  run_engine -- asb claude --resume 01234567-89ab-cdef-0123-456789abcdef
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--resume 01234567-89ab-cdef-0123-456789abcdef" ]
  # with no command, the role's agent: none named anywhere is refused
  run_engine -- asb --role r --resume
  [ "$status" -eq 2 ]
  [[ "$output" == *"no agent for role 'r'"* ]]
  # two profiles installed, only claude's command on PATH: the example names claude (#6)
  mkdir -p "$H/profiles2/other"
  ln -s "$REPO_ROOT/profiles/claude" "$H/profiles2/claude"
  printf 'profile_command=other\n' >"$H/profiles2/other/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --role r --resume
  [ "$status" -eq 2 ]
  [[ "$output" == *"or for every role: asb --apply '[agent]' 'command = claude'"* ]]
  # both on PATH: the example names none of them
  printf '#!/bin/sh\n' >"$H/bin/other"
  chmod +x "$H/bin/other"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --role r --resume
  [ "$status" -eq 2 ]
  [[ "$output" == *"or for every role: asb --apply '[agent]' 'command = AGENT'"* ]]
  rm "$H/bin/other"
  # a resolved agent missing on PATH (a profile with no install recipe): named where a
  # role's agent is named, not by --profile
  plain_profiles
  rm "$PLAIN_BIN"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" PATH="/usr/bin:/bin" -- "$H/bin/asb" --role r --agent plain
  [[ "$output" == *"no 'plain' on PATH to run. Install the agent, or name its binary for role 'r': --agent r=/path/to/plain, or in .agent-sandbox, [agent:r] command = /path/to/plain"* ]]
  [ ! -s "$H/argv" ]
  # no role named: the bare forms
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" PATH="/usr/bin:/bin" -- "$H/bin/asb" --agent plain
  [[ "$output" == *"no 'plain' on PATH to run. Install the agent, or name its binary: --agent /path/to/plain, or in .agent-sandbox, [agent] command = /path/to/plain"* ]]
  [ ! -s "$H/argv" ]
  # one named by --agent takes the resume words as a typed command does
  run_engine -- asb --role r --resume --agent claude
  [ "$status" -eq 0 ]
  [ "${JOINV[0]##*/}" = claude ]
  [ "${JOINV[*]:1}" = "--continue" ]
}

# ---- --agent (#355) ----

@test "--agent: refused with a role it does not match, with a command, with two that disagree, and when it names no profile (#355)" {
  run_engine -- asb --agent q=claude --role r
  [ "$status" -eq 2 ]
  [[ "$output" == *"--agent q=claude: 'q' matches no role of this launch (its role is 'r')"* ]]
  run_engine -- asb --agent q=claude --role r --shutdown # nor is the role ended by another agent
  [ "$status" -eq 2 ]
  [[ "$output" == *"--agent q=claude: 'q' matches no role of this launch (its role is 'r')"* ]]
  run_engine -- asb --agent 'q*=claude' --role r
  [ "$status" -eq 2 ]
  [[ "$output" == *"'q*' matches no role of this launch"* ]]
  run_engine -- asb --agent claude --role r claude
  [ "$status" -eq 2 ]
  [[ "$output" == *"the agent is named once: --agent claude or the command 'claude', not both"* ]]
  run_engine -- asb --agent r=claude --agent r=other --role r
  [ "$status" -eq 2 ]
  [[ "$output" == *"role 'r' is given two agents, 'claude' (--agent r=claude) and 'other' (--agent r=other)"* ]]
  run_engine -- asb --agent 'r*=claude' --agent 'r?=other' --role r1
  [ "$status" -eq 2 ]
  [[ "$output" == *"two globs give role 'r1' two agents"* ]]
  run_engine -- asb --agent claude --agent other --role r
  [ "$status" -eq 2 ]
  [[ "$output" == *"two agents for every role"* ]]
  run_engine -- asb --agent 'claude --model x' --role r
  [ "$status" -eq 2 ]
  [[ "$output" == *"AGENT is one word"* ]]
  run_engine -- asb --agent nosuch --role r
  [ "$status" -eq 2 ]
  [[ "$output" == *"'nosuch' names no profile"* ]]
  run_engine -- asb --agent claude --profile claude --exec true
  [ "$status" -eq 2 ]
  [[ "$output" == *"not combined with --exec"* ]]
  [ ! -s "$H/argv" ]
}

@test "--agent: a role verb with no command acts on the role's agent's profile, else on the default one (#355)" {
  mkdir -p "$H/profiles2/other"
  ln -s "$REPO_ROOT/profiles/claude" "$H/profiles2/claude"
  printf 'profile_command=other\n' >"$H/profiles2/other/profile.sh"
  printf '#!/bin/sh\n' >"$H/bin/other"
  chmod +x "$H/bin/other"
  local st="$H/home/.local/state/agent-sandbox" slug
  slug="$(cd "$H/proj" && pwd -P)"
  slug="${slug//[^A-Za-z0-9-]/-}"
  mkdir -p "$st/other/$slug/r" "$st/claude/$slug/r"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --role r --agent other --status
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'r' of "*": not running; its stores "*" are at $st/other/$slug/r"* ]]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --role r --agent r=claude --status
  [ "$status" -eq 0 ]
  [[ "$output" == *"are at $st/claude/$slug/r"* ]]
  # none named: two profiles, so the verb asks which
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --role r --status
  [ "$status" -eq 2 ]
  [[ "$output" == *"--status acts on one profile's stores, and there are several"* ]]
  # the line's agent naming no profile is refused
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --role r --agent nosuch --status
  [ "$status" -eq 2 ]
  [[ "$output" == *"--agent 'nosuch' names no profile"* ]]
}

@test "--resume: refused with --serve, --exec, a verb and a review; under a profile with no resume words, naming [agent] resume (#355)" {
  local f
  for f in --serve --summarize --status --shutdown --delete --check --trust; do
    run_engine -- asb --role r --resume "$f" claude
    [ "$status" -eq 2 ]
    [[ "$output" == *"--resume resumes the agent's last session at a launch; it is not combined with $f"* ]]
    [ ! -s "$H/argv" ]
  done
  run_engine -- asb --resume --profile claude --exec true
  [ "$status" -eq 2 ]
  [[ "$output" == *"not combined with --exec"* ]]
  [ ! -s "$H/argv" ]
  run_engine -- asb --resume claude agents
  [ "$status" -eq 2 ]
  [[ "$output" == *"not combined with the verb 'agents'"* ]]
  [ ! -s "$H/argv" ]
  mkdir -p "$H/profiles2/other"
  printf ':\n' >"$H/profiles2/other/profile.sh"
  printf '[agent]\ncommand = true\nclear = /clear\n' >"$H/profiles2/other/agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --resume --profile other true
  [ "$status" -eq 2 ]
  [[ "$output" == *"--resume: profile 'other' says nothing of how to resume a session ([agent] resume)"* ]]
  [ ! -s "$H/argv" ]
  # the same profile with the key: its words, after the agent's own
  printf '[agent]\ncommand = true\nresume = --last 1\n' >"$H/profiles2/other/agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" -- asb --resume --profile other true x
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "x --last 1" ]
}
