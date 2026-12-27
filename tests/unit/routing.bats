#!/usr/bin/env bats
# Routing (#123): every session runs in its role's sandbox, `--bg` included; the scope
# that once chose between foreground and background is refused in every form; running
# without a sandbox is `--preset none`, typed per launch. The management verbs join the
# role's launch and never start one. A sandboxed launch runs the stub bwrap ($H/argv
# non-empty) and joins the command ($H/join); a native one execs the stub agent
# directly, which echoes its argv.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  SBOX="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}"
  CFG="$H/home/.config/agent-sandbox"
  BIN="$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  return 0
}

sandboxed() { [ -s "$H/argv" ] && [ -s "$H/join" ]; }
native() { [ ! -s "$H/argv" ] && [ ! -s "$H/join" ]; }
trust() {
  mkdir -p "$CFG/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 \
    >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

@test "a foreground session is sandboxed" {
  run_engine -- asb claude -p hello
  [ "$status" -eq 0 ]
  sandboxed
  join_has "$BIN" -p hello
}

@test "--bg is sandboxed too: joined into the role's launch, with no wrapper anywhere" {
  run_engine -- asb claude --bg 'do a thing'
  [ "$status" -eq 0 ]
  sandboxed
  join_has "$BIN" --bg 'do a thing'
  run ! grep -q CLAUDE_CODE_PROCESS_WRAPPER "$H/argv"
  run ! grep -q CLAUDE_CODE_PROCESS_WRAPPER "$H/join"
  [ ! -e "$H/base/wrap-claude.sh" ]
}

@test "--preset none runs the agent with no sandbox, and says so" {
  run_engine -- asb --preset none claude -p hello
  [ "$status" -eq 0 ]
  native
  [[ "$output" == *"stub-agent argv: -p hello"* ]]
  [[ "$output" == *"preset none"*"no sandbox"* ]]
  run_engine -- asb --preset none claude --bg 'do a thing'
  native
  [[ "$output" == *"stub-agent argv: --bg do a thing"* ]]
}

@test "--preset none with --exec runs the command with no sandbox" {
  run_engine -- asb --preset none --profile claude --exec /bin/echo plain
  [ "$status" -eq 0 ]
  native
  [[ "$output" == *"plain"* ]]
}

@test "none is the flag only: from the environment or a project file it is refused" {
  run_engine AGENT_SANDBOX_PRESET=none -- asb claude -p hello
  [ "$status" -ne 0 ]
  [[ "$output" == *"'none' runs the agent with no sandbox at all"* ]]
  native
  printf '[sandbox]\npreset = none\n' >"$PROJ/.agent-sandbox"
  trust
  TEST_PRESET="" run_engine -- asb claude -p hello
  [ "$status" -ne 0 ]
  [[ "$output" == *"only accepted as the --preset flag"* ]]
  native
}

@test "--preset none is not stopped by an unapproved dot-file: there is no policy to apply" {
  printf '[net]\nmode = none\n' >"$PROJ/.agent-sandbox"
  trust
  printf '[net]\nmode = open\n' >"$PROJ/.agent-sandbox" # changed since approved
  run_engine -- asb --preset none claude -p hello
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: -p hello"* ]]
}

@test "AGENT_SANDBOX=1 on the host is not \"inside a sandbox\": the launch is sandboxed (#197)" {
  require_host "AGENT_SANDBOX=1 with pid 1 not bubblewrap is the host's case; inside a sandbox pid 1 is bwrap"
  # The passthrough runs the agent unsandboxed, so it needs the marker AND pid 1 being
  # bubblewrap (_as_inside_sandbox); the marker alone is a variable any shell can set.
  # The real inside case is in tests/integration/exec.bats.
  run_engine AGENT_SANDBOX=1 -- asb claude -p hello
  sandboxed
}

@test "a management verb with no running role starts none: a question gets the empty answer" {
  local v
  for v in agents logs; do
    run_engine -- asb claude "$v" --json
    [ "$status" -eq 0 ]
    [[ "$output" == *"role 'default' is not running"* ]]
    native
  done
}

@test "a management verb that acts on a session is refused when the role is not running" {
  local v
  for v in attach stop rm daemon; do
    run_engine -- asb claude "$v" x
    [ "$status" -ne 0 ]
    [[ "$output" == *"role 'default' is not running"* ]]
    native
  done
}

@test "a management verb joins the running role, with no briefing on its argv" {
  engine_bg -- asb claude --bg 'a task'
  run_engine -- asb claude agents --json
  [ "$status" -eq 0 ]
  [ ! -s "$H/argv" ] # nothing built
  [ "${JOINV[*]}" = "$BIN agents --json" ]
  release_bg
}

@test "under an unapproved edit, a verb finds the one running role; with none it answers, with two it asks" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb --role r claude --version
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox" # not approved
  run_engine -- asb claude agents
  [ "$status" -eq 0 ]
  [ "${JOINV[*]}" = "$BIN agents" ]
  release_bg
  run_engine -- asb claude agents
  [ "$status" -eq 0 ]
  [[ "$output" == *"no role of this project is running"* ]]
  run_engine -- asb claude stop x
  [ "$status" -ne 0 ]
}

@test "under an unapproved edit, with two roles running, a verb asks for --role" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb --role r claude --version
  local first=$BG_PID
  engine_bg -- asb --role s claude --version
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb claude agents
  [ "$status" -ne 0 ]
  [[ "$output" == *"2 are running"*"--role"* ]]
  release_bg
  wait "$first" 2>/dev/null
}

@test "--shutdown ends the role's launch; with none running it says so" {
  run_engine -- asb --shutdown claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' is not running"* ]]
  engine_bg -- asb claude --version
  [ -e "$SBOX/default/keeper/id" ]
  run_engine -- asb --shutdown claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"ended, with everything that ran in it"* ]]
  [ ! -e "$SBOX/default/keeper" ]
  release_bg
}

@test "--shutdown names the role it ends, and ends no other" {
  engine_bg -- asb --role one claude --version
  run_engine -- asb --role two --shutdown claude
  [[ "$output" == *"role 'two' is not running"* ]]
  [ -e "$SBOX/one/keeper/id" ]
  release_bg
}

@test "a --bg records workspace trust in the role's own config file when it is not there, once" {
  TEST_PRESET=isolated run_engine -- asb claude --bg 'a task'
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'default'"* ]]
  local store
  store="$(find "$SBOX/default/config" -name '*claude.json' | head -1)"
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["projects"][sys.argv[2]]["hasTrustDialogAccepted"]' "$store" "$PROJ"
  TEST_PRESET=isolated run_engine -- asb claude --bg 'another'
  [[ "$output" != *"recorded workspace trust"* ]]
  # a foreground session records nothing: it can ask
  rm -rf "$SBOX"
  TEST_PRESET=isolated run_engine -- asb claude -p hi
  [[ "$output" != *"recorded workspace trust"* ]]
}

@test "a --bg in a project whose path is past 200 characters finds the role's config store too" {
  # The profile once rebuilt the store's path with Claude Code's project slug; the
  # engine names the directory with its own, and past 200 characters the two differ,
  # so the store was never found and the trust never recorded.
  local long
  long="$H/$(printf 'd%.0s' {1..220})"
  mkdir -p "$long"
  long="$(cd "$long" && pwd -P)"
  RUN_CWD="$long" TEST_PRESET=isolated run_engine -- asb claude --bg 'a task'
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $long in role 'default'"* ]]
  local store
  store="$(find "$H/home/.local/state/agent-sandbox/claude" -path '*/default/config/*' -name '*claude.json' | head -1)"
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["projects"][sys.argv[2]]["hasTrustDialogAccepted"]' "$store" "$long"
}

# A role's config store and whether it records the project as trusted (#448).
cfg_store() { find "$SBOX/$1/config" -name '*claude.json' | head -1; }
has_trust() {
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if d.get("projects",{}).get(sys.argv[2],{}).get("hasTrustDialogAccepted") else 1)' "$1" "$PROJ"
}

@test "a role launch in a project whose .agent-sandbox is approved records workspace trust in the role's own config file, once, under every preset that gives it one (#448)" {
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  local p store sum
  for p in isolated shared ""; do # own; seed-only; inherit, the engine's default: seed-only
    rm -rf "$SBOX"
    TEST_PRESET=$p run_engine -- asb --role r claude -p hi
    [ "$status" -eq 0 ]
    [ "$(grep -c 'recorded workspace trust' <<<"$output")" -eq 1 ]
    [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (its .agent-sandbox is approved)"* ]]
    store="$(cfg_store r)"
    has_trust "$store"
    sum="$(sha256sum <"$store")"
    TEST_PRESET=$p run_engine -- asb --role r claude -p again
    [ "$status" -eq 0 ]
    [[ "$output" != *"recorded workspace trust"* ]]
    [ "$(sha256sum <"$store")" = "$sum" ]
  done
  printf '[connect]\nconfig = copy\n' >"$PROJ/.agent-sandbox" # copy: the role's own too
  trust
  rm -rf "$SBOX"
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (its .agent-sandbox is approved)"* ]]
  has_trust "$(cfg_store r)"
}

@test "the role the approved file names ([sandbox] role) records workspace trust too; a plain launch (role default) does not (#448)" {
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" != *"recorded workspace trust"* ]]
  run ! has_trust "$(cfg_store default)"
  printf '[sandbox]\nrole = r\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (its .agent-sandbox is approved)"* ]]
  has_trust "$(cfg_store r)"
}

@test "a role launch with no .agent-sandbox records no workspace trust (#448)" {
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" != *"recorded workspace trust"* ]]
  run ! has_trust "$(cfg_store r)"
}

@test "a join into a running role records workspace trust once at the join, and not under an edit to .agent-sandbox not yet approved (#448)" {
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb --role r --profile claude --exec true # an --exec records nothing
  local store
  store="$(cfg_store r)"
  run ! has_trust "$store"
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox" # not approved
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [[ "$output" != *"recorded workspace trust"* ]]
  run ! has_trust "$store"
  trust
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [ "$(grep -c 'recorded workspace trust' <<<"$output")" -eq 1 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (its .agent-sandbox is approved)"* ]]
  has_trust "$store"
  run_engine -- asb --role r claude -p hi
  [[ "$output" != *"recorded workspace trust"* ]]
  release_bg
}

@test "a management verb's join into a role records no workspace trust and says nothing (#448)" {
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb --role r --profile claude --exec true # an --exec records nothing
  local store
  store="$(cfg_store r)"
  run_engine -- asb --role r claude agents --json # stdout and stderr, both
  [ "$status" -eq 0 ]
  [ "${JOINV[*]}" = "$BIN agents --json" ]
  [[ "$output" != *"recorded workspace trust"* ]]
  run ! has_trust "$store"
  release_bg
}

@test "under read-write or native config a role launch records no workspace trust, and the native file is untouched (#448)" {
  printf '{"projects": {}}\n' >"$H/home/.claude.json"
  local sum
  sum="$(sha256sum <"$H/home/.claude.json")"
  printf '[connect]\nconfig = read-write\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" != *"recorded workspace trust"* ]]
  [ "$(sha256sum <"$H/home/.claude.json")" = "$sum" ]
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb --preset native --role q claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" != *"recorded workspace trust"* ]]
  [ "$(sha256sum <"$H/home/.claude.json")" = "$sum" ]
}

@test "under copy-on-write config, the role's own copy, a role launch records workspace trust there, and the native file is untouched (#448)" {
  printf '{"projects": {}}\n' >"$H/home/.claude.json"
  local sum store
  sum="$(sha256sum <"$H/home/.claude.json")"
  printf '[connect]\nconfig = copy-on-write\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (its .agent-sandbox is approved)"* ]]
  store="$(cfg_store r)"
  [[ "$store" == "$SBOX/r/config/copy/"* ]] # copy-on-write on a file is copy
  has_trust "$store"
  [ "$(sha256sum <"$H/home/.claude.json")" = "$sum" ]
}

@test "a --bg keeps its own reason in any role; a --bg of a role whose .agent-sandbox is approved says one line, the approval (#448)" {
  TEST_PRESET=isolated run_engine -- asb --role r claude --bg 'a task'
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (a --bg cannot ask)"* ]]
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  TEST_PRESET=isolated run_engine -- asb --role s claude --bg 'a task'
  [ "$status" -eq 0 ]
  [ "$(grep -c 'recorded workspace trust' <<<"$output")" -eq 1 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 's' (its .agent-sandbox is approved)"* ]]
  TEST_PRESET=isolated run_engine -- asb claude --bg 'a task' # role default: the --bg's own reason
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'default' (a --bg cannot ask)"* ]]
}

@test "inside a sandbox, where any .agent-sandbox counts as approved, no workspace trust is recorded (#448)" {
  printf '[connect]\n' >"$PROJ/.agent-sandbox" # never approved
  # The engine: an asb inside a sandbox runs its agent before the hook (#197). Inside
  # is pid 1 being bubblewrap (_as_inside_sandbox), which a unit test cannot arrange.
  # shellcheck disable=SC2016 # expanded by the inner bash
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c '
    cd "$1" && source "$2" && _as_inside_sandbox() { return 0; } && agent_sandbox --role r claude -p hi
  ' _ "$PROJ" "$ENGINE" </dev/null
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: -p hi"* ]]
  [[ "$output" != *"recorded workspace trust"* ]]
  # The hook itself, called inside: nothing written; outside, the approved file is.
  local store="$H/store.json"
  printf '{}\n' >"$store"
  # shellcheck disable=SC2016 # expanded by the inner bash
  local hook='source "$1" && source "$2/profile.sh" && profile_home="$2" profile_base="$3" cwd="$4" _role=r t_store="$5"
    declare -A _connect_mode=([config]=own)
    _as_channel_store() { printf "%s" "$t_store"; } # not $store: the hook has a local by that name
    [[ "$6" == inside ]] && _as_inside_sandbox() { return 0; }
    _lf_sha="$7" # the digest of the file in force
    profile_before_join -p hi'
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c "$hook" _ "$ENGINE" "${ENGINE%/*}/profiles/claude" "$H/base" "$PROJ" "$store" inside abc
  [ "$status" -eq 0 ]
  [[ "$output" != *"recorded workspace trust"* ]]
  run ! has_trust "$store"
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c "$hook" _ "$ENGINE" "${ENGINE%/*}/profiles/claude" "$H/base" "$PROJ" "$store" outside -
  [ "$status" -eq 0 ]
  run ! has_trust "$store" # none is in force
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c "$hook" _ "$ENGINE" "${ENGINE%/*}/profiles/claude" "$H/base" "$PROJ" "$store" outside abc
  [ "$status" -eq 0 ]
  [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (its .agent-sandbox is approved)"* ]]
  has_trust "$store"
}

# The projects a config file records as trusted, sorted, space-separated (T91).
trusted_dirs() {
  python3 -c 'import json,sys; print(*sorted(k for k, v in json.load(open(sys.argv[1])).get("projects",{}).items() if v.get("hasTrustDialogAccepted")))' "$1"
}
# start_text -- an approved .agent-sandbox under which every role has a start text, so a
# session of one gets /start with --add-dir; the arguments are further lines of it.
start_text() {
  printf 'Read your inbox.\n' >"$PROJ/start.md"
  printf '%s\n' '[briefing]' 'start = start.md' '[connect]' "$@" >"$PROJ/.agent-sandbox"
  trust
}
# record_py -- from here on each run of the engine's Python is a line, its words, in $H/py.calls.
record_py() {
  printf '#!/bin/sh\necho "$*" >>%q\nexec %s "$@"\n' "$H/py.calls" "${AGENT_SANDBOX_TEST_PYTHON:-python3}" >"$H/py-rec"
  chmod +x "$H/py-rec"
  AGENT_SANDBOX_TEST_PYTHON="$H/py-rec"
}
BRIEF_SAID="recorded asb's briefing directory, /run/agent-sandbox, as trusted by Claude Code in role"

@test "a role with a start text whose project is recorded already gets asb's briefing directory recorded too, once, the rest of the file kept" {
  # The roles that are there when Claude Code moves past 2.1.326: their project was
  # recorded at their first launch, before a start text put --add-dir on the command.
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  TEST_PRESET=isolated run_engine -- asb --role r claude
  [ "$status" -eq 0 ]
  local store sum
  store="$(cfg_store r)"
  [ "$(trusted_dirs "$store")" = "$PROJ" ]
  python3 - "$store" "$PROJ" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["keep"] = 1
d["projects"][sys.argv[2]]["allowedTools"] = ["x"]
d["projects"]["/p/other"] = {"y": 2}
d["projects"]["/run/agent-sandbox"] = {"z": 3}
json.dump(d, open(sys.argv[1], "w"))
PY
  start_text
  record_py # one question for both directories
  TEST_PRESET=isolated run_engine -- asb --role r claude
  [ "$status" -eq 0 ]
  [ "${JOINB[*]:2}" = "--add-dir /run/agent-sandbox" ]
  [ "$(grep -cF "$BRIEF_SAID 'r' (it holds /start)" <<<"$output")" -eq 1 ]
  [[ "$output" != *"recorded workspace trust"* ]]
  [ "$(trusted_dirs "$store")" = "$(printf '%s\n' "$PROJ" /run/agent-sandbox | LC_ALL=C sort | paste -sd' ')" ]
  python3 - "$store" "$PROJ" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
p = d["projects"]
assert d["keep"] == 1 and p["/p/other"] == {"y": 2}, d
assert p[sys.argv[2]]["allowedTools"] == ["x"] and p["/run/agent-sandbox"]["z"] == 3, d
PY
  [ "$(grep -c 'profile.py trust-recorded' "$H/py.calls")" -eq 1 ]
  [ "$(grep -c 'profile.py mark-trust' "$H/py.calls")" -eq 1 ]
  sum="$(sha256sum <"$store")"
  : >"$H/py.calls"
  TEST_PRESET=isolated run_engine -- asb --role r claude --continue
  [ "$status" -eq 0 ]
  [ "${JOINB[*]:2}" = "--add-dir /run/agent-sandbox" ]
  [[ "$output" != *recorded* ]]
  [ "$(sha256sum <"$store")" = "$sum" ]
  [ "$(grep -c 'profile.py trust-recorded' "$H/py.calls")" -eq 1 ]
  run ! grep -q 'profile.py mark-trust' "$H/py.calls"
}

@test "a role's first launch with a start text records its project and asb's briefing directory in one write, under every config the role owns" {
  local c
  record_py
  for c in own seed-only copy copy-on-write; do
    rm -rf "$SBOX"
    : >"$H/py.calls"
    start_text "config = $c"
    run_engine -- asb --role r claude
    [ "$status" -eq 0 ]
    [ "$(grep -c 'recorded workspace trust' <<<"$output")" -eq 1 ]
    [[ "$output" == *"recorded workspace trust for $PROJ in role 'r' (its .agent-sandbox is approved)"* ]]
    [ "$(grep -cF "$BRIEF_SAID 'r'" <<<"$output")" -eq 1 ]
    [ "$(trusted_dirs "$(cfg_store r)")" = "$(printf '%s\n' "$PROJ" /run/agent-sandbox | LC_ALL=C sort | paste -sd' ')" ]
    [ "$(grep -c 'profile.py trust-recorded' "$H/py.calls")" -eq 1 ]
    [ "$(grep -c 'profile.py mark-trust' "$H/py.calls")" -eq 1 ]
  done
}

@test "with asb's briefing directory recorded and the project not, a launch records and says the project alone" {
  start_text
  run_engine -- asb --role r claude
  [ "$status" -eq 0 ]
  local store
  store="$(cfg_store r)"
  python3 - "$store" "$PROJ" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
del d["projects"][sys.argv[2]]
json.dump(d, open(sys.argv[1], "w"))
PY
  [ "$(trusted_dirs "$store")" = /run/agent-sandbox ]
  run_engine -- asb --role r claude
  [ "$status" -eq 0 ]
  [ "$(grep -c 'recorded workspace trust' <<<"$output")" -eq 1 ]
  [[ "$output" != *"briefing directory"* ]]
  has_trust "$store"
}

@test "a join records asb's briefing directory, never its own join.PID below it; a directory the user adds is passed and not recorded" {
  start_text
  engine_bg -- asb --role r --profile claude --exec true # an --exec records nothing
  local store
  store="$(cfg_store r)"
  [ -z "$(trusted_dirs "$store")" ]
  run_engine -- asb --role r claude --add-dir /x
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [[ "${JOINB[*]:2}" =~ ^--add-dir\ /run/agent-sandbox/join\.[0-9]+$ ]]
  [ "${JOINV[*]:1}" = "--add-dir /x -- Read your inbox." ]
  [ "$(grep -cF "$BRIEF_SAID 'r'" <<<"$output")" -eq 1 ]
  [ "$(trusted_dirs "$store")" = "$(printf '%s\n' "$PROJ" /run/agent-sandbox | LC_ALL=C sort | paste -sd' ')" ]
  run_engine -- asb --role r claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [[ "$output" != *"recorded "* ]]
  release_bg
}

@test "role default with a start text gets asb's briefing directory recorded, and its project is not" {
  start_text
  run_engine -- asb claude
  [ "$status" -eq 0 ]
  [ "$(grep -cF "$BRIEF_SAID 'default' (it holds /start)" <<<"$output")" -eq 1 ]
  [[ "$output" != *"recorded workspace trust"* ]]
  [ "$(trusted_dirs "$(cfg_store default)")" = /run/agent-sandbox ]
}

@test "where --add-dir is not passed asb's briefing directory is not recorded: no start text, -p, --bg, the briefing off, a verb, --exec" {
  start_text
  local -a c
  local w
  for w in "-p hi" "--bg task" "mcp list"; do
    read -ra c <<<"$w"
    run_engine -- asb --role r claude "${c[@]}"
    [ "$status" -eq 0 ]
    [[ "$output" != *"briefing directory"* ]]
    [ "$(trusted_dirs "$(cfg_store r)")" = "$PROJ" ]
  done
  run_engine AGENT_SANDBOX_BRIEFING=off -- asb --role r claude
  [ "$status" -eq 0 ]
  [ "$(trusted_dirs "$(cfg_store r)")" = "$PROJ" ]
  engine_bg -- asb --role v --profile claude --exec true
  run_engine -- asb --role v claude agents --json
  [ "$status" -eq 0 ]
  [ -z "$(trusted_dirs "$(cfg_store v)")" ]
  release_bg
  printf '[connect]\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb --role q claude
  [ "$status" -eq 0 ]
  [ "$(trusted_dirs "$(cfg_store q)")" = "$PROJ" ]
}

@test "under read-write or native config asb's briefing directory is recorded nowhere, and the native file is untouched" {
  printf '{"projects": {}}\n' >"$H/home/.claude.json"
  local sum
  sum="$(sha256sum <"$H/home/.claude.json")"
  start_text 'config = read-write'
  run_engine -- asb --role r claude
  [ "$status" -eq 0 ]
  [ "${JOINB[*]:2}" = "--add-dir /run/agent-sandbox" ] # still passed: Claude Code asks
  [[ "$output" != *"recorded"* ]]
  [ "$(sha256sum <"$H/home/.claude.json")" = "$sum" ]
  start_text
  run_engine -- asb --preset native --role q claude
  [ "$status" -eq 0 ]
  [ "${JOINB[*]:2}" = "--add-dir /run/agent-sandbox" ]
  [[ "$output" != *"recorded"* ]]
  [ "$(sha256sum <"$H/home/.claude.json")" = "$sum" ]
}

@test "asb's briefing directory that cannot be recorded is said, and the launch goes on" {
  start_text
  run_engine -- asb claude -p hi # the store made
  local store
  store="$(cfg_store default)"
  chmod 400 "$store"
  run_engine -- asb claude
  chmod 600 "$store"
  [ "$status" -eq 0 ]
  [[ "$output" == *"could not record asb's briefing directory, /run/agent-sandbox, as trusted in $store; Claude Code may ask about it"* ]]
  [[ "$output" != *"workspace trust"* ]] # not asked for in role default
  [ "${JOINB[*]:2}" = "--add-dir /run/agent-sandbox" ]
  # In a role both are asked for, and each is said.
  engine_bg -- asb --role r --profile claude --exec true # the store made, nothing recorded
  store="$(cfg_store r)"
  chmod 400 "$store"
  run_engine -- asb --role r claude
  chmod 600 "$store"
  release_bg
  [ "$status" -eq 0 ]
  [[ "$output" == *"could not record workspace trust for '$PROJ' in $store"* ]]
  [[ "$output" == *"could not record asb's briefing directory, /run/agent-sandbox, as trusted in $store"* ]]
}

@test "where the /start command cannot be written, --add-dir is not passed and asb's briefing directory is not recorded" {
  start_text
  # shellcheck disable=SC2016 # the stub's own words
  printf '#!/bin/bash\n[[ "${*: -1}" != */.claude/commands ]] || exit 1\nexec %q "$@"\n' "$(PATH=/usr/bin:/bin command -v mkdir)" >"$H/bin/mkdir"
  chmod +x "$H/bin/mkdir"
  run_engine -- asb claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"cannot write the /start command"* ]]
  [[ "${JOINB[*]}" != *"--add-dir"* ]]
  [[ "$output" != *"briefing directory, "* ]]
  [ -z "$(trusted_dirs "$(cfg_store default)")" ]
}

@test "an unknown [claude] key is warned of at the review (typo guard), known ones are not; a launch ignores it quietly" {
  printf '[claude]\nhide = ide\nbogus = x\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude -p hello
  [[ "$output" != *"is not one this profile reads"* ]]
  run_review
  [[ "$output" == *"[claude] key 'bogus' is not one this profile reads"* ]]
  [[ "$output" != *"key 'hide' is not one"* ]]
}
