#!/usr/bin/env bats
# The role verbs (#126): --reset takes one channel or declared path back to the source,
# --delete removes every store of the role, --status shows what --shutdown would end.
# (--shutdown itself is in routing.bats, with the rest of #123.) Each does its work and
# exits; none launches the agent -- but --summarize (#314), whose one turn is the stub
# join below.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  C="$H/home/.claude"
  SBOX="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/default"
  mkdir -p "$C/rules" "$C/skills" "$C/commands"
  printf 'NATIVE\n' >"$C/rules/topic.md"
  printf 'NATIVE\n' >"$C/skills/s.md"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  return 0
}

slugify() {
  local s="${1//\//_}"
  printf '%s' "${s#_}"
}

@test "--reset CHANNEL re-seeds that channel and leaves the others" {
  run_engine AGENT_SANDBOX_CONNECT='instructions=copy native;skills=copy native' -- asb claude --version
  local ins sk
  ins="$SBOX/instructions/copy/$(slugify "$C/rules")"
  sk="$SBOX/skills/copy/$(slugify "$C/skills")"
  printf 'MINE\n' >"$ins/topic.md"
  printf 'MINE\n' >"$sk/s.md"
  run_engine -- asb --reset instructions claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"reset 'instructions' at $C/rules: its copy discarded, the next launch copies it from yours again"* ]]
  [ ! -s "$H/argv" ] # nothing launched
  [ ! -e "$ins" ]    # nothing read from the source here: the next launch copies it
  [ "$(cat "$sk/s.md")" = MINE ]
  run_engine AGENT_SANDBOX_CONNECT='instructions=copy native;skills=copy native' -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$ins/topic.md")" = NATIVE ]
  [ "$(cat "$sk/s.md")" = MINE ]
}

@test "--reset discards an own store too: its source's version is the empty start" {
  run_engine AGENT_SANDBOX_CONNECT='skills=own native' -- asb claude --version
  local own
  own="$SBOX/skills/own/$(slugify "$C/skills")"
  printf 'MINE\n' >"$own/x.md"
  run_engine -- asb --reset skills claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"its own store discarded, the next launch starts it empty"* ]]
  [ ! -e "$own/x.md" ]
}

@test "a role verb needs no command when asb can run one agent; with several and no default set it names the verb" {
  TEST_PRESET=isolated run_engine -- asb claude --version
  run_engine -- asb --reset config # no CMD: the only profile
  [ "$status" -eq 0 ]
  [[ "$output" == *"reset 'config' at "*": its own store discarded, the next launch starts it from the profile's template"* ]]
  [ ! -s "$H/argv" ]
  run_engine -- asb --status
  [ "$status" -eq 0 ]
  [[ "$output" != *"no command"* ]]
  mkdir -p "$H/profiles"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles/claude"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles/other"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --reset config
  [ "$status" -eq 2 ]
  [[ "$output" == *"--reset config acts on one profile's stores, and there are several agents asb can run (claude other) and no default is set: set it, asb --set-default-agent AGENT, or name one, asb --reset config AGENT or --profile NAME"* ]]
}

# two_agents -- $H/profiles with two agents that asb installs, claude and other, a role store of each, and `bad`, whose script is not bash
two_agents() {
  local p
  mkdir -p "$H/profiles/other" "$H/profiles/bad"
  ln -s "$REPO_ROOT/profiles/claude" "$H/profiles/claude"
  for p in other bad; do printf '[agent]\ncommand = claude\ninstall = file\n' >"$H/profiles/$p/agent-sandbox"; done
  printf ':\n' >"$H/profiles/other/profile.sh"
  printf 'if then\n' >"$H/profiles/bad/profile.sh"
  for p in claude other; do mkdir -p "$H/home/.local/state/agent-sandbox/$p/${PROJ//[^A-Za-z0-9-]/-}/r"; done
  install_stub_as other
}

@test "the default agent, set, printed and used by a verb; what asb cannot run is refused; --check goes through each that it can" {
  require_host "asb --set-default-agent is the host's; the engine refuses it inside a sandbox"
  two_agents
  local broken="bad, whose profile.sh is not bash"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role r --status
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --status acts on one profile's stores, and there are several agents asb can run (claude other; broken: $broken) and no default is set: set it, asb --set-default-agent AGENT, or name one, asb --status AGENT or --profile NAME
agent-sandbox: profiles available in $H/profiles: bad claude other" ]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --set-default-agent other
  [ "$status" -eq 0 ]
  [ "$output" = "agent-sandbox: --set-default-agent: the default agent is now other (~/.config/agent-sandbox/default-agent)" ]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --set-default-agent
  [ "$status" -eq 0 ]
  [ "$output" = other ]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role r --status
  [ "$status" -eq 0 ]
  [[ "$output" == *"its stores "*" are at $H/home/.local/state/agent-sandbox/other/"* ]]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --set-default-agent bad
  [ "$status" -eq 2 ]
  [ "$(cat "$H/home/.config/agent-sandbox/default-agent")" = other ]
  rm "$H/home/.config/agent-sandbox/default-agent"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- agent-sandbox --set-default-agent # by the other name of asb's
  [ "$status" -eq 0 ]
  [ "$output" = "agent-sandbox: --set-default-agent: none is set (~/.config/agent-sandbox/default-agent); agents asb can run here: claude other. Set one: agent-sandbox --set-default-agent AGENT" ]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --set-default-agent claude other
  [ "$status" -eq 2 ]
  [[ "$output" == *"--set-default-agent takes an agent, or nothing to print the one set, and nothing else on the line"* ]]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"--check: skipped $broken"*"=== profile claude ==="*"=== profile other ==="* ]]
  [[ "$output" != *"=== profile bad"* ]]
}

@test "an answer of the package's that is not whole is no default agent: a verb is refused, and removes nothing" {
  two_agents
  local how stores="$H/home/.local/state/agent-sandbox/other/${PROJ//[^A-Za-z0-9-]/-}/r"
  # a Python that answers `default` by $H/how, and is itself for all else
  # shellcheck disable=SC2016 # the stand-in's own expansions
  printf '#!/bin/bash\nif [[ "$2" == default ]]; then . "%s/how"; else exec "%s" -I -S "$@"; fi\n' \
    "$H" "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" >"$H/py"
  chmod +x "$H/py"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash), which has coverage.sh's there else
  AGENT_SANDBOX_TEST_PYTHON="$H/py"
  for how in 'exit 1' 'exit 0' "printf 'other\\0'" "printf 'other\\0\\0'; exit 1" "printf 'other\\0\\0x\\0'" "printf '../other\\0\\0'" "printf 'nosuch\\0\\0'" "printf '\\0\\0'"; do
    printf '%s\n' "$how" >"$H/how"
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role r --delete
    [ "$status" -eq 1 ] || {
      echo "$how: $status"
      false
    }
    [ -d "$stores" ]
  done
  # and a whole one is
  printf "printf 'other\\\\0\\\\0'\n" >"$H/how"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role r --delete
  [ "$status" -eq 0 ]
  [ ! -e "$stores" ]
}

@test "an answer of the package's with neither a profile to check nor why there is none is refused by --check" {
  two_agents
  local how
  # a Python that answers `to-check` by $H/how, and is itself for all else
  # shellcheck disable=SC2016 # the stand-in's own expansions
  printf '#!/bin/bash\nif [[ "$2" == to-check ]]; then . "%s/how"; else exec "%s" -I -S "$@"; fi\n' \
    "$H" "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" >"$H/py"
  chmod +x "$H/py"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash), which has coverage.sh's there else
  AGENT_SANDBOX_TEST_PYTHON="$H/py"
  for how in 'exit 1' 'exit 0' "printf '\0'" "printf 'why\0'; exit 1" "printf '\0other\0'; exit 1"; do
    printf '%s\n' "$how" >"$H/how"
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check
    [ "$status" -eq 1 ] || {
      echo "$how: $status"
      false
    }
    [[ "$output" != *"=== "* && "$output" != *why* ]]
  done
  # and one with either is whole
  printf "printf 'why\\\\0'\n" >"$H/how"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: why"* ]]
  printf "printf '\\\\0claude\\\\0other\\\\0'\n" >"$H/how"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"=== profile claude ==="*"=== profile other ==="* ]]
}

@test "--set-default-agent runs on the host only" {
  run_engine AGENT_SANDBOX=1 -- asb --set-default-agent claude
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --set-default-agent runs on the host: agent-sandbox's user config is not inside a sandbox." ]
  [ ! -e "$H/home/.config/agent-sandbox/default-agent" ]
}

@test "--check with no command checks every available profile, each under its heading; none available, the review alone; a named one always (#6)" {
  local acc="$H/home/.local/state/agent-sandbox/other/accounts/work" first second
  mkdir -p "$H/profiles" "$acc"
  ln -s "$REPO_ROOT/profiles/claude" "$H/profiles/claude"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles/other" # its command is claude too
  # several available (agents asb installs, installed or not): the plan of each, under
  # its name, exit 0
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"=== profile claude ==="*"Policy: profile claude,"*"=== profile other ==="*"Policy: profile other,"* ]]
  # the first one's launch refuses the file (claude has no account 'work'), the last's
  # does not: exit 1, said under the first only; the review once; the role's agent (a
  # command naming no installed profile) said under each
  printf 'WORK-LOGIN\n' >"$acc/.credentials.json"
  printf '[agent]\naccount = work\ncommand = codex\n' >"$PROJ/.agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check
  [ "$status" -eq 1 ]
  first="${output%%=== profile other ===*}" second="${output#*=== profile other ===}"
  [[ "$first" == *"=== profile claude ==="*"check: a launch refuses this role: its account 'work' cannot be its state directory (above)"* ]]
  [[ "$second" != *"check: a launch refuses"* ]]
  [[ "$first" == *"=== profile claude ==="*"  agent: codex -- .agent-sandbox [agent] wins"* ]]
  [[ "$second" == *"  agent: codex -- .agent-sandbox [agent] wins"* ]]
  [ "$(grep -c 'check: not approved yet' <<<"$output")" -eq 1 ]
  # _check_nested from the environment is not the engine's: the review is still made
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" _check_nested=1 -- asb --check
  [ "$status" -eq 1 ]
  [ "$(grep -c 'check: not approved yet' <<<"$output")" -eq 1 ]
  [[ "$output" == *"/proj/.agent-sandbox (sha256 "* ]]
  # a named profile is checked whether its agent is there or not
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check --profile claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"Policy: profile claude,"*"check: a launch refuses this role: its account 'work'"* ]]
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check other
  [ "$status" -eq 0 ]
  [[ "$output" == *"Policy: profile other,"* ]]
  [[ "$output" != *"=== profile"* ]]
  # none available (a profile with no install recipe, its command not on PATH): the
  # review alone, the skipped ones named, exit 0
  plain_profiles
  rm "$PLAIN_BIN" "$H/profiles/claude"
  rm -r "$H/profiles/other"
  rm "$PROJ/.agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"--check: no policy or mount plan shown: skipped plain, whose command is not on PATH; check one anyway: asb --check AGENT or --profile NAME"* ]]
  [[ "$output" != *"Policy:"* ]]
}

@test "--reset transcripts reaches this project's conversations directory too ({slug}, #176)" {
  # It used to be added to the channel by profile_prepare, which --reset never ran.
  local conv="$C/projects/${PROJ//[^A-Za-z0-9-]/-}" own
  mkdir -p "$conv"
  run_engine AGENT_SANDBOX_CONNECT='transcripts=own native' -- asb claude --version
  own="$SBOX/transcripts/own/$(slugify "$conv")"
  [ -d "$own" ]
  printf 'MINE\n' >"$own/x.jsonl"
  run_engine -- asb --reset transcripts claude
  [ "$status" -eq 0 ]
  [ ! -e "$own/x.jsonl" ]
}

@test "--reset PATH resets one declared path and leaves the others" {
  mkdir -p "$PROJ/scratch" "$PROJ/other"
  run_engine -- asb --connect './scratch/=own' --connect './other/=own' claude --version
  [ "$status" -eq 0 ]
  local s o
  s="$SBOX/@paths/own/$(slugify "$PROJ/scratch")"
  o="$SBOX/@paths/own/$(slugify "$PROJ/other")"
  printf 'MINE\n' >"$s/x"
  printf 'MINE\n' >"$o/x"
  run_engine -- asb --reset ./scratch/ claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"reset './scratch/'"* ]]
  [ ! -e "$s" ]
  [ "$(cat "$o/x")" = MINE ]
}

@test "--reset of a path that holds nothing says so; of a protected path it refuses" {
  run_engine -- asb --reset ./nothing-here/ claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"holds nothing at './nothing-here/'"* ]]
  # shellcheck disable=SC2088 # the engine expands `~`, as a declaration's does
  run_engine -- asb --reset '~/.ssh/' claude
  [ "$status" -ne 0 ]
}

@test "--reset of a name that is neither a channel nor a path is refused, listing the channels" {
  run_engine -- asb --reset nosuch claude
  [ "$status" -ne 0 ]
  [[ "$output" == *"no channel 'nosuch'"*"It carries:"* ]]
}

@test "--delete removes every store of the role, and the next launch starts from the source" {
  run_engine AGENT_SANDBOX_CONNECT='instructions=copy native' -- asb claude --version
  printf 'MINE\n' >"$SBOX/instructions/copy/$(slugify "$C/rules")/topic.md"
  run_engine -- asb --delete claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"deleted its stores"* ]]
  [ ! -s "$H/argv" ]
  [ ! -e "$SBOX" ]
  run_engine AGENT_SANDBOX_CONNECT='instructions=copy native' -- asb claude --version
  [ "$(cat "$SBOX/instructions/copy/$(slugify "$C/rules")/topic.md")" = NATIVE ]
}

@test "--delete removes a role whose overlays left an unreadable work directory" {
  # overlayfs leaves <work>/work at mode 000; du cannot read it and exits 1, which under
  # set -e ended --delete silently before the chmod that makes it removable
  run_engine -- asb claude --version
  mkdir -p "$SBOX/skills/work/x/work"
  chmod 000 "$SBOX/skills/work/x/work"
  run_engine -- asb --delete claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"deleted its stores"* ]]
  [ ! -e "$SBOX" ]
}

@test "--delete of a role with nothing stored says so" {
  run_engine -- asb --role fresh --delete claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'fresh' has nothing stored"* ]]
}

@test "--delete is refused while anything is joined, naming --shutdown, and removes nothing" {
  engine_bg -- asb claude --version
  run_engine -- asb --delete claude
  [ "$status" -ne 0 ]
  [[ "$output" == *"is running; end it first with:"*"--shutdown"* ]]
  [ -d "$SBOX" ]
  release_bg
}

@test "--delete ends an idle keeper first, as a reset does" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=600 -- asb claude --version # wait-ok: a margin, never waited out; the test ends the keeper itself
  release_bg
  [ -e "$SBOX/keeper/id" ] # waiting out its grace
  run_engine -- asb --delete claude
  [ "$status" -eq 0 ]
  [ ! -e "$SBOX" ]
}

@test "--status, --list and --delete find the project's own stores where LANG names a locale that the host has not (T106)" {
  local at=() p v
  mkdir "$H/pré" "$H/pr_" # two projects, whose stores a shell with no such locale keeps apart
  for p in "pré" pr_; do
    RUN_CWD="$H/$p" run_engine LANG=xx_XX.UTF-8 -- asb --role r claude --version
    [ "$status" -eq 0 ]
  done
  mapfile -t at < <(ls -d "${SBOX%/*/*}"/*-pr*/r)
  [ "${#at[@]}" -eq 2 ]
  for v in "--status claude" --list; do
    # shellcheck disable=SC2086 # words
    RUN_CWD="$H/pré" run_engine LANG=xx_XX.UTF-8 -- asb --role r $v
    [ "$status" -eq 0 ]
    [[ "$output" == *"not running; its stores ("* || "$output" == *"  r   stopped "* ]]
  done
  RUN_CWD="$H/pré" run_engine LANG=xx_XX.UTF-8 -- asb --role r --delete claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"deleted its stores"* ]]
  mapfile -t at < <(ls -d "${SBOX%/*/*}"/*-pr*/r)
  [ "${#at[@]}" -eq 1 ]
  [ "$(cat "${at[0]}/project")" = "$(cd "$H/pr_" && pwd -P)" ]
}

@test "--delete names only its own role" {
  run_engine -- asb --role keep claude --version
  run_engine -- asb --role gone claude --version
  run_engine -- asb --role gone --delete claude
  [ "$status" -eq 0 ]
  [ -d "${SBOX%/default}/keep" ]
  [ ! -e "${SBOX%/default}/gone" ]
}

@test "--status of a role that is not running says so, and where its stores are" {
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' of $PROJ: not running, and nothing stored"* ]]
  run_engine -- asb claude --version
  run_engine -- asb --status claude
  [[ "$output" == *"not running; its stores"*"$SBOX"* ]]
  [ ! -s "$H/argv" ]
}

@test "--status of a running role shows the keeper, its dot-file, and no daemon" {
  engine_bg -- asb claude --version
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' of $PROJ: running since"*"supervisor pid"* ]]
  [[ "$output" == *"dot-file: none approved when it started"* ]]
  [[ "$output" == *"no background daemon"* ]]
  [ ! -s "$H/argv" ] # it launched nothing
  release_bg
}

@test "--status of a running role whose CA bind is gone says so, with the --shutdown that fixes it" {
  make_fake_ca "$H/ca.pem"
  engine_bg AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  # The stub keeper runs where the suite runs, and a recorded bundle path nothing is
  # mounted at is a bind gone. Inside a sandbox -- a role running this suite -- the
  # bundle's own path IS a mount, that sandbox's CA bind; so the record is pointed at a
  # copy of the bundle that no namespace mounts, wherever the suite runs.
  local bundle gone="$H/ca-certificates.crt"
  bundle="$(cut -f1 "$SBOX/keeper/ca")"
  [[ "$bundle" == /etc/* ]]
  cp -- "$bundle" "$gone"
  printf '%s\t%s\n' "$gone" "$(cut -f2 "$SBOX/keeper/ca")" >"$SBOX/keeper/ca"
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"dot-file: none approved"*$'\n'"  warning — role 'default': the host replaced $gone "*"and the sandbox lost the proxy's CA -- HTTPS fails until the role is restarted: asb --role default --shutdown claude"$'\n'* ]]
  release_bg
  engine_bg -- asb claude --version # no proxy CA, so no bind to lose
  run_engine -- asb --status claude
  [[ "$output" != *"proxy's CA"* ]]
  release_bg
}

# ----- --list, --list-all (#314) -----------------------------------------------------

# store_dir PROJECT ROLE -- where the engine keeps that role's stores; made.
store_dir() {
  local d="$H/home/.local/state/agent-sandbox/claude/${1//[^A-Za-z0-9-]/-}/$2"
  mkdir -p "$d/transcripts/own"
  printf '%s' "$d"
}

# conv STORE NAME MTIME RECORD... -- a conversation file of the store, last written at
# MTIME, a time with its zone ("2026-10-21 09:00 UTC"): an instant, set as the file's
# mtime alone (the engine reads the mtime) and by epoch, read by the same `date` as
# `shown` reads it.
conv() {
  local d="$1/transcripts/own/home_tester_.claude_projects_x" f t
  mkdir -p "$d/memory"
  f="$d/$2.jsonl"
  printf '%s\n' "${@:4}" >"$f"
  t="$(date -d "$3" +%s)"
  touch -m -d "@$t" "$f"
}

# shown WHEN -- WHEN (a time with its zone: conv's MTIME, a record's ISO timestamp) as
# --list shows it to the user: in local time, the engine's "%Y-%m-%d %H:%M".
shown() { date -d "$1" '+%Y-%m-%d %H:%M'; }

user_rec() { printf '{"type":"user","message":{"role":"user","content":"%s"},"timestamp":"%s"}' "$1" "$2"; }

# The fixture: four roles of $PROJ, one of another project, all with known times.
list_fixture() {
  local sb
  sb="$(store_dir "$PROJ" rev)"
  printf '%s\n' "$PROJ" >"$sb/project"
  conv "$sb" old "2026-10-21 09:00 UTC" '{"type":"mode"}' "$(user_rec 'earlier' 2026-10-20T08:00:00.000Z)" \
    '{"type":"ai-title","aiTitle":"The old session"}'
  conv "$sb" new "2026-10-26 15:13 UTC" '{"type":"permission-mode"}' "$(user_rec 'look at CI' 2026-10-23T18:15:00.000Z)" \
    '{"type":"ai-title","aiTitle":"An AI title"}' '{"type":"custom-title","customTitle":"CUDA version pinned in CI"}' \
    '{"type":"ai-title","aiTitle":"A later AI title"}'
  sb="$(store_dir "$PROJ" tri)"
  conv "$sb" s "2026-10-26 12:01 UTC" "$(user_rec 'triage it' 2026-10-26T11:50:00.000Z)" \
    '{"type":"ai-title","aiTitle":"Issue triage: skip build"}'
  sb="$(store_dir "$PROJ" fresh)"
  conv "$sb" s "2026-10-25 10:00 UTC" \
    '{"type":"user","isMeta":true,"message":{"role":"user","content":"<meta caveat>"},"timestamp":"2026-10-25T09:00:00Z"}' \
    '{"type":"user","message":{"role":"user","content":[{"type":"text","text":"Fix the\nbuild   please"},{"type":"image"}]}}'
  sb="$(store_dir "$PROJ" setup)"
  conv "$sb" s "2026-10-24 10:00 UTC" '{"type":"mode","timestamp":"2026-10-14T16:20:00Z"}'
  sb="$(store_dir "$PROJ" own)"
  mkdir -p "$sb/summary"
  printf 'My own line\nnot this\n' >"$sb/summary/line"
  conv "$sb" s "2026-10-22 10:00 UTC" "$(user_rec 'hello' 2026-10-22T09:00:00Z)" '{"type":"ai-title","aiTitle":"Not shown"}'
  sb="$(store_dir /elsewhere/other gh-x)"
  printf '/elsewhere/other\n' >"$sb/project"
  conv "$sb" s "2026-10-27 08:00 UTC" "$(user_rec 'other project' 2026-10-27T07:00:00Z)"
}

@test "--list shows this project's roles, newest first: state, created, active, and the summary chain" {
  list_fixture
  run_engine -- asb --role ignored --list
  [ "$status" -eq 0 ]
  local want
  want="$PROJ
  rev     stopped   created $(shown 2026-10-20T08:00:00.000Z)   active $(shown '2026-10-26 15:13 UTC')   claude, base
    CUDA version pinned in CI
  tri     stopped   created $(shown 2026-10-26T11:50:00.000Z)   active $(shown '2026-10-26 12:01 UTC')   claude, base
    Issue triage: skip build
  fresh   stopped   created $(shown 2026-10-25T09:00:00Z)   active $(shown '2026-10-25 10:00 UTC')   claude, base
    Fix the build please
  setup   stopped   created $(shown 2026-10-14T16:20:00Z)   active $(shown '2026-10-24 10:00 UTC')   claude, base
    no conversation
  own     stopped   created $(shown 2026-10-22T09:00:00Z)   active $(shown '2026-10-22 10:00 UTC')   claude, base
    My own line
To resume: asb --role ROLE --agent claude --resume"
  [ "$output" = "$want" ]
  [ ! -s "$H/argv" ] # nothing launched
}

@test "--list-all, asb called by another name, from outside any project: every project's roles, and a line that resumes one by that name" {
  list_fixture
  printf 'line\nclaude\n' >"$(store_dir /elsewhere/other gh-x)/agent"
  mkdir -p "$H/nowhere"
  ln -s "$(readlink -f "$H/bin/asb")" "$H/bin/box"
  RUN_CWD="$H/nowhere" run_engine -- box --list-all
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = /elsewhere/other ]
  [ "${lines[1]}" = "  gh-x   stopped   created $(shown 2026-10-27T07:00:00Z)   active $(shown '2026-10-27 08:00 UTC')   claude, base" ]
  [ "${lines[3]}" = "$PROJ" ]
  [ "${lines[-1]}" = "To resume: cd PROJECT_DIR && box --role ROLE --agent claude --resume" ]
  RUN_CWD="$H/nowhere" run_engine -- box --list
  [ "$output" = "box --list: no role of this project has stores" ]
  RUN_CWD="$H/nowhere" run_engine -- box --list-all 'other PROJECT'
  [ "${lines[2]}" = "    other project" ]
  [ "${#lines[@]}" -eq 4 ]
}

@test "--list takes a command word and ignores it, as the other verbs do; a second other word is refused" {
  list_fixture
  run_engine -- asb --list
  local all="$output"
  [[ "$all" == *"  rev "*"  tri "* ]]
  run_engine -- asb --list claude # the profile, not a search word
  [ "$status" -eq 0 ]
  [ "$output" = "$all" ]
  run_engine -- asb --list-all /usr/local/bin/claude # a path whose basename names it
  [ "$status" -eq 0 ]
  [[ "$output" == *"  rev "*"  tri "* ]]
  run_engine -- asb --list cuda claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"  rev "* && "$output" != *"  tri "* ]]
  run_engine -- asb --list cuda foo
  [ "$status" -eq 2 ]
  [[ "$output" == *"--list takes one search word at most, then the command, which it ignores: asb --list [WORD] [CMD]"* ]]
  run_engine -- asb --list-all claude cuda
  [ "$status" -eq 2 ]
  [[ "$output" == *"--list-all takes one search word at most"* ]]
}

@test "--list through a symlink to the project finds the stores a launch through it made" {
  ln -s "$PROJ" "$H/link"
  RUN_CWD="$H/link" run_engine PWD="$H/link" -- asb --role via-link claude --version
  [ -d "${SBOX%/default}/via-link" ]                       # the launch keys the store by the resolved path
  RUN_CWD="$H/link" run_engine PWD="$H/link" -- asb --list # a shell exports the logical path
  [ "$status" -eq 0 ]
  [[ "$output" == "$PROJ"$'\n'"  via-link "* ]]
}

@test "--list colours role names cyan and the project's line bold at a terminal, nothing else; plain through a pipe and with NO_COLOR (#314)" {
  list_fixture
  # through a pipe (run captures it): plain
  run_engine -- asb --list
  [ "$status" -eq 0 ]
  [[ "$output" != *$'\e'* ]]
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the colour on"
  engine_cmd
  local C=$'\e[36m' R=$'\e[0m' B=$'\e[1m'
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" ${TZ+"TZ=$TZ"} script -qec "$(printf "%q " "${@:4}") --list" /dev/null' _ "$H/proj" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  output="${output//$'\r'/}"
  [ "${lines[0]//$'\r'/}" = "${B}$PROJ${R}" ]
  [[ "$output" == *$'\n'"  ${C}rev${R}     stopped   created $(shown 2026-10-20T08:00:00.000Z)   active $(shown '2026-10-26 15:13 UTC')   claude, base"$'\n'* ]]
  [[ "$output" == *$'\n'"  ${C}setup${R}   stopped   "* ]]
  # nothing but the role names and the project's line
  local plain="${output//$C/}"
  plain="${plain//$B/}"
  plain="${plain//$R/}"
  [[ "$plain" != *$'\e'* ]]
  [ "$(grep -o $'\e\\[36m' <<<"$output" | wc -l)" -eq 5 ]
  [[ "$output" == *$'\n'"To resume: "*" --role ROLE --agent claude --resume" ]] # as the engine was invoked
  # NO_COLOR at the terminal: plain
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" NO_COLOR=1 script -qec "$(printf "%q " "${@:4}") --list" /dev/null' _ "$H/proj" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"  rev "* && "$output" != *$'\e'* ]]
}

# ----- the agent, its account and the login's expiry (#355, P10) ----------------------

# expiry_ms DAYS -- epoch milliseconds DAYS days from now, less an hour: `due in DAYS
# days` (the days left are rounded up); a negative DAYS is past.
expiry_ms() { printf '%s' "$((($(date +%s) + $1 * 86400 - 3600) * 1000))"; }

# login_file FILE MS -- a stub credentials file holding the expiry and nothing else.
login_file() {
  mkdir -p "$(dirname -- "$1")"
  printf '{"claudeAiOauth":{"refreshTokenExpiresAt":%s}}\n' "$2" >"$1"
}

# acct_role ROLE ACCOUNT MTIME -- a stopped role of $PROJ whose record says ACCOUNT (empty:
# the base), with one conversation last written at MTIME.
acct_role() {
  local sb
  sb="$(store_dir "$PROJ" "$1")"
  printf '%s\n' "$PROJ" >"$sb/project"
  printf 'claude\t%s\n' "$2" >"$sb/account"
  conv "$sb" s "$3" "$(user_rec "$1" 2026-10-20T08:00:00Z)"
}

# The start of every acct_role row: ROLE, created as acct_role makes it, active at
# 09:00 UTC on 2026-10-DAY, all as --list shows them (local time).
acct_row() { printf '  %s   stopped   created %s   active %s' "$1" "$(shown 2026-10-20T08:00:00Z)" "$(shown "2026-10-$2 09:00 UTC")"; }

@test "--status prints the role's account, its directory and the login's expiry date, stopped and running (#355)" {
  local acc="$H/home/.local/state/agent-sandbox/claude/accounts" ms day block
  ms="$(expiry_ms 30)" day="$(date -d "@$((ms / 1000))" +%F)"
  login_file "$H/home/.claude/.credentials.json" "$ms"
  run_engine -- asb claude --version # the base: the record's NAME is empty
  [ "$(cat "$SBOX/account")" = "claude	" ]
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  account: none, the base (~/.claude), login valid until $day"* ]]
  # the base's login expired: the date, and what renews it
  ms="$(expiry_ms -1)" day="$(date -d "@$((ms / 1000))" +%F)"
  login_file "$H/home/.claude/.credentials.json" "$ms"
  run_engine -- asb --status claude
  [[ "$output" == *$'\n'"  account: none, the base (~/.claude), login expired $day: run /login"* ]]
  # the day is the user's: a second either side of UTC midnight, the local day of each
  # (in any zone off UTC, one of the two is another day than UTC's)
  local t
  for t in '2026-01-01 23:59:59 UTC' '2026-01-02 00:00:00 UTC'; do
    login_file "$H/home/.claude/.credentials.json" "$(($(date -d "$t" +%s) * 1000))"
    run_engine -- asb --status claude
    [[ "$output" == *$'\n'"  account: none, the base (~/.claude), login expired $(date -d "$t" +%F): run /login"* ]]
  done
  # an account's, due: from the stopped store's record
  ms="$(expiry_ms 3)" day="$(date -d "@$((ms / 1000))" +%F)"
  login_file "$acc/work/.credentials.json" "$ms"
  printf 'claude\twork\n' >"$SBOX/account"
  run_engine -- asb --status claude
  [[ "$output" == *$'\n'"  account: work (~/.local/state/agent-sandbox/claude/accounts/work), login due $day (in 3 days): asb --agent claude --account work --login"* ]]
  # unknown: the account and its directory, nothing of the login
  rm "$acc/work/.credentials.json"
  run_engine -- asb --status claude
  grep -qxF "  account: work (~/.local/state/agent-sandbox/claude/accounts/work)" <<<"$output"
  # a tampered record, a name that is no account's: no account line at all
  login_file "$H/home/.local/x/.credentials.json" "$(expiry_ms 3)" # where the name leads from accounts/
  printf 'claude\t../../../../x\n' >"$SBOX/account"
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"not running; its stores"* ]]
  # the role's lines under its `role ... of PROJ: ... at STORE` line, whose paths hold
  # whatever $TMPDIR holds (#486)
  block="$(awk 'f { print } /^role / { f = 1 }' <<<"$output")"
  [ -n "$block" ]
  [[ "$block" != *"account:"* ]]
  [[ "$block" != *login* ]]
  # running: the keeper's policy says it, whatever the record says now
  ms="$(expiry_ms 30)" day="$(date -d "@$((ms / 1000))" +%F)"
  login_file "$acc/work/.credentials.json" "$ms"
  engine_bg -- asb --account work claude --version
  printf 'claude\t\n' >"$SBOX/account"
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"running since"* ]]
  [[ "$output" == *$'\n'"  account: work (~/.local/state/agent-sandbox/claude/accounts/work), login valid until $day"$'\n'* ]]
  release_bg
}

@test "what renews the base's login is the profile's [agent] login-renew; a profile without it names none (#355)" {
  # two profiles on the same base: claude without the key, `other` with its own text
  mkdir -p "$H/profiles"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles/claude"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles/other"
  sed -i '/^login-renew = /d' "$H/profiles/claude/agent-sandbox"
  sed -i 's|^login-renew = .*|login-renew = sign in again from the menu|' "$H/profiles/other/agent-sandbox"
  run ! grep -q '^login-renew' "$H/profiles/claude/agent-sandbox"
  grep -qxF 'login-renew = sign in again from the menu' "$H/profiles/other/agent-sandbox"
  local rms day sb
  rms="$(expiry_ms -1)" day="$(date -d "@$((rms / 1000))" +%F)"
  login_file "$H/home/.claude/.credentials.json" "$rms"
  acct_role a "" "2026-10-25 09:00 UTC"
  sb="$H/home/.local/state/agent-sandbox/other/${PROJ//[^A-Za-z0-9-]/-}/b"
  mkdir -p "$sb/transcripts/own"
  printf '%s\n' "$PROJ" >"$sb/project"
  printf 'other\t\n' >"$sb/account"
  conv "$sb" s "2026-10-24 09:00 UTC" "$(user_rec b 2026-10-20T08:00:00Z)"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --list
  [ "$status" -eq 0 ]
  grep -qxF "$(acct_row a 25)   claude, base, login expired" <<<"$output"
  grep -qxF "$(acct_row b 24)   other, base, login expired: run sign in again from the menu" <<<"$output"
  # --status: the date, and a renewal only where the profile names one
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role a --status claude
  [ "$status" -eq 0 ]
  grep -qxF "  account: none, the base (~/.claude), login expired $day" <<<"$output"
  install_stub_as other # the agent a verb of the `other` profile resolves: a copy of claude, asb installs it (#6)
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role b --status other
  [ "$status" -eq 0 ]
  grep -qxF "  account: none, the base (~/.claude), login expired $day: run sign in again from the menu" <<<"$output"
  rms="$(expiry_ms 3)" day="$(date -d "@$((rms / 1000))" +%F)"
  login_file "$H/home/.claude/.credentials.json" "$rms"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role a --status claude
  grep -qxF "  account: none, the base (~/.claude), login due $day (in 3 days)" <<<"$output"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role b --status other
  [ "$status" -eq 0 ]
  grep -qxF "  account: none, the base (~/.claude), login due $day (in 3 days): run sign in again from the menu" <<<"$output"
  # an account's renewal is the engine's, with or without the key
  login_file "$H/home/.local/state/agent-sandbox/claude/accounts/old/.credentials.json" "$(expiry_ms -1)"
  printf 'claude\told\n' >"${SBOX%/default}/a/account"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --list
  grep -qxF "$(acct_row a 25)   claude, account old, login expired: asb --agent claude --account old --login" <<<"$output"
}

@test "the login file's other fields never reach any output: only the expiry is read (#355)" {
  local acc="$H/home/.local/state/agent-sandbox/claude/accounts" ms
  ms="$(expiry_ms 2)"
  mkdir -p "$acc/work"
  printf '{"claudeAiOauth":{"accessToken":"sk-ant-oat01-SECRETACCESS","refreshToken":"sk-ant-ort01-SECRETREFRESH","expiresAt":%s,"refreshTokenExpiresAt":%s,"scopes":["user:inference"],"subscriptionType":"SECRETPLAN"}}\n' "$ms" "$ms" >"$acc/work/.credentials.json"
  cp "$acc/work/.credentials.json" "$H/home/.claude/.credentials.json"
  acct_role a work "2026-10-25 09:00 UTC"
  acct_role b "" "2026-10-24 09:00 UTC"
  run_engine -- asb --list
  [ "$status" -eq 0 ]
  [[ "$output" == *"claude, account work, login due in 2 days"* ]]
  [[ "$output" == *"claude, base, login due in 2 days"* ]]
  [[ "$output" != *SECRET* && "$output" != *sk-ant* ]]
  run_engine -- asb --list-all
  [[ "$output" == *"claude, account work, login due in 2 days"* ]]
  [[ "$output" != *SECRET* && "$output" != *sk-ant* ]]
  run_engine -- asb --role a --status claude
  [[ "$output" == *"account: work ("*"login due "* ]]
  [[ "$output" != *SECRET* && "$output" != *sk-ant* ]]
  run_engine -- asb --role b --status claude
  [[ "$output" == *"account: none, the base ("*"login due "* ]]
  [[ "$output" != *SECRET* && "$output" != *sk-ant* ]]
}

@test "a launch writes the project's path into its store, and --list shows a running role" {
  run_engine -- asb claude --version
  [ "$(cat "$SBOX/project")" = "$PROJ" ]
  [ -d "$SBOX/summary" ] # the session's own line's directory (#314)
  engine_bg -- asb claude --version
  run_engine -- asb --list
  [ "$status" -eq 0 ]
  [[ "$output" == "$PROJ"$'\n'"  default   running (1 joined)   created "* ]]
  release_bg
}

# ----- --summarize (#314) --------------------------------------------------------------

# summ_setup -- a stopped default role with one conversation, and a stub join that plays
# the summarizing turn: it records its argv, then writes what a turn of the session its
# --session-id names would -- the transcript, a directory of the same name, a prompt
# history record -- into the role's transcripts stores, and the summary files
# ($SUMM_LINE, empty for none; no description when $SUMM_NODESC is set). Exits $JOIN_EXIT.
summ_setup() {
  local slug="${PROJ//[^A-Za-z0-9-]/-}"
  run_engine -- asb claude --version
  CONV="$SBOX/transcripts/own/$(slugify "$H/home/.claude/projects/$slug")"
  HIST="$SBOX/transcripts/own/$(slugify "$H/home/.claude/history.jsonl")"
  [ -d "$CONV" ]
  printf '%s\n' "$(user_rec 'the role at work' 2026-10-27T10:00:00Z)" >"$CONV/mine.jsonl"
  printf '%s\n' '{"display":"the role at work","sessionId":"mine"}' >"$HIST"
  # a python script: the engine runs its join through python3 (_as_python)
  cat >"$H/bin/summ-join" <<STUB
import os, sys
with open(os.environ["JOIN_DUMP"], "w") as fh:
    fh.writelines(a + "\\n" for a in sys.argv[1:])
a = sys.argv[1:]
if "--session-id" in a:
    i = a[a.index("--session-id") + 1]
    with open("$CONV/" + i + ".jsonl", "w") as fh:
        fh.write('{"type":"user","sessionId":"%s"}\\n' % i)
    os.makedirs("$CONV/" + i + "/subagents")
    with open("$HIST", "a") as fh:
        fh.write('{"display":"summarize","sessionId":"%s"}\\n' % i)
    with open("$SBOX/summary/line", "w") as fh:
        fh.write(os.environ.get("SUMM_LINE", "") + "\\n")
    if not os.environ.get("SUMM_NODESC"):
        with open("$SBOX/summary/description.md", "w") as fh:
            fh.write("# What the role did\\n")
sys.exit(int(os.environ.get("JOIN_EXIT", "0")))
STUB
  chmod +x "$H/bin/summ-join"
}

@test "--summarize runs one headless turn of a new session in the role's sandbox, then deletes its transcript (#314)" {
  summ_setup
  # A turn with its own prompt, as a --serve turn: no [briefing] start, so its file is
  # not read -- a missing one refuses a launch, but not this turn.
  printf '[briefing]\nstart = nosuch.md\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  run_engine -- asb claude -p hello
  [[ "$output" == *"([briefing] start), which does not exist. Refusing"* ]]
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=$'Pinned CUDA \e[31min CI' -- asb --summarize claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default': summarizing in its sandbox, one headless turn"* ]]
  # the turn: print mode, a fresh session id, no permission prompts, the engine's prompt last
  local id="" i
  for ((i = 0; i < ${#JOINV[@]}; i++)); do [[ "${JOINV[i]}" == --session-id ]] && id="${JOINV[i + 1]}"; done
  [[ "$id" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]
  [[ " ${JOINV[*]} " == *"/claude -p --session-id $id --permission-mode bypassPermissions --output-format json You are asked "* ]]
  # (the dump is one argument per line, and the prompt has several)
  local j
  j="$(cat "$H/join")"
  [[ "$j" == *$'\n'"bypassPermissions"$'\n'"--output-format"$'\n'"json"$'\n'"You are asked to summarize the work of this role"* ]]
  [[ "$j" == *"the .jsonl files under "*"$H/home/.claude/projects/"*"This session is $id; its own $id.jsonl is not one of them"* ]]
  [[ "$j" == *"/run/agent-sandbox/summary/line: one line"*"/run/agent-sandbox/summary/description.md: "*"Reply with the line only." ]]
  # its transcript, its directory and its history record are gone; the role's own stay
  [ ! -e "$CONV/$id.jsonl" ]
  [ ! -e "$CONV/$id" ]
  [ -s "$CONV/mine.jsonl" ]
  [ "$(cat "$HIST")" = '{"display":"the role at work","sessionId":"mine"}' ]
  # the new line, as text, and the description's host path
  [[ "$output" == *"role 'default' summarized:"$'\n'"    Pinned CUDA [31min CI"$'\n'"    description: $SBOX/summary/description.md"* ]]
  run_engine -- asb --list
  [[ "$output" == *$'\n'"    Pinned CUDA [31min CI"$'\n'"    # What the role did"$'\n'"To resume: "* ]]
  run_engine -- asb --list-all
  [[ "$output" == *$'\n'"    Pinned CUDA [31min CI"$'\n'"    description: $SBOX/summary/description.md"$'\n'* ]]
}

@test "[agent] effort and --summarize: its own invocation calls no effort hook; its one turn carries the level once, before -p (#314)" {
  effort_hook_profiles
  summ_setup
  printf '[agent]\ncommand = claude\neffort = high\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  effort_calls >/dev/null
  run_engine "$PE" AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=line -- asb --summarize claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' summarized:"* ]]
  # one call: the turn's (the engine again), none for the invocation that runs it
  [ "$(effort_calls)" = high ]
  [[ " ${JOINV[*]} " == *"/claude --effort high -p --session-id "* ]]
  [ "$(grep -c -x -- --effort "$H/join")" -eq 1 ]
}

@test "[agent] auto-compact and --summarize (#438): its own invocation calls no hook; its one turn, a launch, gets the value once" {
  effort_hook_profiles
  summ_setup
  printf '[agent]\ncommand = claude\nauto-compact = idle-off\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  auto_compact_calls >/dev/null
  run_engine "$PE" AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=line -- asb --summarize claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' summarized:"* ]]
  # one call: the turn's (the engine again), none for the invocation that runs it
  [ "$(auto_compact_calls)" = idle-off ]
  # a role's own invocation, which has the default for a role, calls none either (one
  # refused before its turn: no conversation)
  run_engine "$PE" AGENT_SANDBOX_JOIN="$H/bin/summ-join" -- asb --role fresh --summarize claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'fresh' has no conversation to summarize"* ]]
  [ -z "$(auto_compact_calls)" ]
}

@test "--summarize's turn, a session of its own, is handed no context file: the role's stays as its own sessions left it (#456)" {
  summ_setup
  mkdir -p "$PROJ/.asb/coord/default"
  printf '[briefing]\ncontext = .asb/coord/{role}/context\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  # the turn's join: its briefing settings copied out first, then the summarizing turn
  cat >"$H/bin/summ-join-copy" <<'STUB'
import glob, os, runpy, shutil, sys
for f in glob.glob(os.path.join(os.environ["AGENT_SANDBOX_SESSION_BASE"], "*", "briefing", "settings.json")):
    shutil.copy(f, os.environ["JOIN_COPY"])
runpy.run_path(os.environ["SUMM_JOIN"], run_name="__main__")
STUB
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join-copy" SUMM_JOIN="$H/bin/summ-join" JOIN_COPY="$H/settings.json" SUMM_LINE=line -- asb --summarize claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' summarized:"* ]]
  grep -qF 'state-hook.sh Stop' "$H/settings.json" # (the turn's settings, copied)
  run ! grep -qF AGENT_SANDBOX_CONTEXT "$H/settings.json"
}

@test "--summarize's clean-up never writes the prompt history through a link a sandbox left beside it: the old fixed temp name history.jsonl.asb-summarize pointing outside is left as it is, its target unchanged (#314)" {
  # A store the record names can be a directory the sandbox writes (transcripts
  # read-write: the native path); the clean-up runs on the host.
  local sb="$H/sb" d="$H/native" sid=0f0f0f0f-0000-4000-8000-000000000001
  mkdir -p "$sb" "$d"
  printf 'transcripts\tread-write\t%s\t%s\n' "$H/home/.claude/history.jsonl" "$d/history.jsonl" >"$sb/record.tsv"
  printf '%s\n' '{"display":"mine","sessionId":"mine"}' "{\"display\":\"summarize\",\"sessionId\":\"$sid\"}" >"$d/history.jsonl"
  chmod 640 "$d/history.jsonl"
  printf 'KEEP\n' >"$H/outside"
  ln -s "$H/outside" "$d/history.jsonl.asb-summarize"
  # shellcheck disable=SC2016 # expanded by the inner bash
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c 'source "$1" && _as_summarize_forget "$2" "$3"' \
    _ "$ENGINE" "$sb" "$sid"
  [ "$status" -eq 0 ]
  [ "$(cat "$H/outside")" = KEEP ]
  [ -L "$d/history.jsonl.asb-summarize" ]
  [ "$(cat "$d/history.jsonl")" = '{"display":"mine","sessionId":"mine"}' ]
  [ "$(stat -c %a "$d/history.jsonl")" = 640 ]   # its mode kept, not the temp's 600
  [ -z "$(find "$d" -name '.asb-summarize.*')" ] # no temp left
}

@test "the role's agent record: only the user's launch writes it; --summarize's turn and --exec leave it, and --list stays plain (#355)" {
  printf '[agent]\ncommand = claude --model m\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  summ_setup
  run_engine -- asb
  [ "$status" -eq 0 ]
  local rec=$'dotfile:[agent]\nclaude --model m'
  [ "$(cat "$SBOX/agent")" = "$rec" ]
  # the turn names the agent, its fixed arguments with it, and records nothing
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=line -- asb --summarize
  [ "$status" -eq 0 ]
  [[ " ${JOINV[*]} " == *"/claude --model m -p --session-id "* ]]
  [ "$(cat "$SBOX/agent")" = "$rec" ]
  run_engine -- asb --list
  [ "${lines[-1]}" = "To resume: asb --role ROLE --resume" ]
  # a launch naming no agent leaves it too
  run_engine -- asb --profile claude --exec true
  [ "$status" -eq 0 ]
  [ "$(cat "$SBOX/agent")" = "$rec" ]
  run_engine -- asb --profile claude
  [ "$status" -eq 0 ]
  [ "$(cat "$SBOX/agent")" = "$rec" ]
}

@test "--summarize needs no command when one profile is installed, takes no agent arguments, and is not combined with another verb (#314)" {
  summ_setup
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=line -- asb --role default --summarize
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' summarized:"* ]]
  run_engine -- asb --summarize claude -r
  [ "$status" -eq 2 ]
  [[ "$output" == *"--summarize takes no agent arguments"* ]]
  local v
  for v in --status --delete --shutdown --serve --list '--exec true'; do
    # shellcheck disable=SC2086 # --exec and its command are two words
    run_engine -- asb --summarize $v claude
    [ "$status" -eq 2 ]
    [[ "$output" == *"--summarize runs one turn in a stopped role's sandbox; it is not combined with"* ]]
  done
  [ ! -s "$H/join" ] # none of them ran a turn
}

@test "--summarize is refused while the role runs, naming --shutdown; for a role with no conversation; and under native (#314)" {
  summ_setup
  engine_bg -- asb claude --version
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" -- asb --summarize claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'default' is running; summarize it once it has stopped: asb --role default --shutdown claude"* ]]
  release_bg
  [ ! -s "$H/join" ]
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" -- asb --role fresh --summarize claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'fresh' has no conversation to summarize"* ]]
  rm "$CONV/mine.jsonl" # a transcript with no user record is no conversation either
  printf '{"type":"mode"}\n' >"$CONV/s.jsonl"
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" -- asb --summarize claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'default' has no conversation to summarize"* ]]
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" -- asb --preset native --summarize claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"--summarize is refused under --preset native"* ]]
  [ ! -s "$H/join" ]
}

@test "--summarize exits non-zero when the turn fails or leaves the line empty, and deletes the transcript all the same (#314)" {
  summ_setup
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=line JOIN_EXIT=3 -- asb --summarize claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'default': the summarizing turn ended with status 3"* ]]
  [[ "$output" != *"summarized:"* ]]
  [ "$(find "$CONV" -mindepth 1 -maxdepth 1 | wc -l)" -eq 1 ] # mine.jsonl alone
  [ "$(wc -l <"$HIST")" -eq 1 ]
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE= -- asb --summarize claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'default': the turn left no new summary line in $SBOX/summary/line"* ]]
  [ "$(find "$CONV" -mindepth 1 -maxdepth 1 | wc -l)" -eq 1 ]
  # a description older than the turn is not the turn's; none at all is said too. Its
  # atime is later than the turn: a read since is no write.
  touch -m -d '-1 hour' "$SBOX/summary/description.md"
  touch -a -d '+1 hour' "$SBOX/summary/description.md"
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=new SUMM_NODESC=1 -- asb --summarize claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"    new"$'\n'"    description: not rewritten by this turn; $SBOX/summary/description.md is an older one"* ]]
  rm "$SBOX/summary/description.md"
  run_engine AGENT_SANDBOX_JOIN="$H/bin/summ-join" SUMM_LINE=new SUMM_NODESC=1 -- asb --summarize claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"    new"$'\n'"    description: none written"* ]]
  # nor is a line older than the turn (read since)
  printf 'old\n' >"$SBOX/summary/line"
  touch -m -d '-1 hour' "$SBOX/summary/line"
  touch -a -d '+1 hour' "$SBOX/summary/line"
  run_engine -- asb --summarize claude # the harness's own join stub writes nothing
  [ "$status" -eq 1 ]
  [[ "$output" == *"the turn left no new summary line"* ]]
}

@test "--status names the proxy's port when it is not 8888 (#335)" {
  engine_bg -- asb claude --version
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" != *"proxy: "* ]] # the default is not said
  mkdir -p "$H/home/.config/agent-sandbox"
  printf '8890\n' >"$H/home/.config/agent-sandbox/proxy-port"
  run_engine -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n  proxy: 127.0.0.1:8890\n'* ]]
  run_engine AGENT_SANDBOX_PROXY_PORT=9123 -- asb --status claude
  [[ "$output" == *$'\n  proxy: 127.0.0.1:9123\n'* ]]
  release_bg
}
