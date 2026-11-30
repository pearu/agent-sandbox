#!/usr/bin/env bats
# The `config` channel (#119): Claude Code's config file follows a mode as ONE file, like
# any channel. Its source is the native ~/.claude.json, its path inside is
# ~/.claude/.claude.json (CLAUDE_CONFIG_DIR points Claude Code there). The seeding modes
# seed a FILTERED view -- every top-level key and only this project's entry -- and the
# engine never reads or writes `mcpServers` after that: what is inside is Claude Code's.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  SBOX="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/default"
  INSIDE="$H/home/.claude/.claude.json"
  NATIVE_CFG="$H/home/.claude.json"
  printf '{"a":1,"mcpServers":{"host":{}},"projects":{"%s":{"t":true},"/elsewhere":{"lastSessionFirstPrompt":"SECRET"}}}' "$PROJ" >"$NATIVE_CFG"
  cp "$NATIVE_CFG" "$H/native-before.json"
}

slugify() {
  local s="${1//\//_}"
  printf '%s' "${s#_}"
}
store() { printf '%s/config/%s/%s' "$SBOX" "$1" "$(slugify "$INSIDE")"; }
json_get() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(eval(sys.argv[2]))' "$1" "$2"; }

@test "config is a channel the profile declares, and a spec for it parses" {
  run_engine -- asb --connect 'config=seed-only native' claude --version
  [ "$status" -eq 0 ]
  run_engine -- asb --connect 'nosuch=own native' claude --version
  [[ "$output" == *"It carries:"*"config"* ]]
}

@test "under inherit, config is seed-only: this project's filtered seed, bound inside, CLAUDE_CONFIG_DIR set, the native file untouched" {
  TEST_PRESET=inherit run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  local s
  s="$(store seed-only)"
  argv_has --bind "$s" "$INSIDE"
  [ "$(setenv_value CLAUDE_CONFIG_DIR)" = "$H/home/.claude" ]
  [ "$(json_get "$s" 'd["a"]')" = 1 ]
  [ "$(json_get "$s" 'sorted(d["mcpServers"])')" = "['host']" ]
  [ "$(json_get "$s" 'len(d["projects"])')" = 1 ]
  [ "$(json_get "$s" 'list(d["projects"].values())[0]["t"]')" = True ]
  run ! grep -q SECRET "$s"
  [ "$(stat -c %a "$s")" = 600 ]
  cmp "$NATIVE_CFG" "$H/native-before.json"
  run ! argv_has --bind "$NATIVE_CFG" "$INSIDE"
}

@test "seed-only config is never touched again: a server added inside stays, a native change never arrives (#119)" {
  run_engine -- asb --connect 'config=seed-only native' claude --version
  local s
  s="$(store seed-only)"
  python3 - "$s" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["mcpServers"] = {"inside": {}}
json.dump(d, open(sys.argv[1], "w"))
PY
  cp "$s" "$H/store-before.json"
  printf '{"a":2,"mcpServers":{"native2":{}},"projects":{"/third":{}}}' >"$NATIVE_CFG"
  run_engine AGENT_SANDBOX_VERBOSE= -- asb --connect 'config=seed-only native' claude --version
  [ "$status" -eq 0 ]
  cmp "$s" "$H/store-before.json" # byte-identical: the engine did not rewrite it
  [[ "$output" != *"mcpServers"* ]]
}

@test "copy config is seeded from the same filtered view, and other projects never arrive" {
  run_engine -- asb --connect 'config=copy native' claude --version
  [ "$status" -eq 0 ]
  local s
  s="$(store copy)"
  argv_has --bind "$s" "$INSIDE"
  [ "$(json_get "$s" 'len(d["projects"])')" = 1 ]
  run ! grep -q SECRET "$s"
  # the store is untouched, the source moves: the next launch takes the new view
  printf '{"a":3,"projects":{"%s":{"t":false},"/elsewhere":{"lastSessionFirstPrompt":"SECRET2"}}}' "$PROJ" >"$NATIVE_CFG"
  run_engine -- asb --connect 'config=copy native' claude --version
  [ "$(json_get "$s" 'd["a"]')" = 3 ]
  run ! grep -q SECRET2 "$s"
}

@test "own config is the role's own, starting past the onboarding with nothing of yours" {
  run_engine -- asb --connect 'config=own native' claude --version
  [ "$status" -eq 0 ]
  local s
  s="$(store own)"
  argv_has --bind "$s" "$INSIDE"
  [ "$(cat "$s")" = '{"hasCompletedOnboarding": true}' ] # else 2.1.285 asks for a login
  TEST_PRESET=isolated run_engine -- asb claude --version
  argv_has --bind "$s" "$INSIDE"
}

@test "read-only and read-write bind the native file itself, whole, only when asked for" {
  run_engine -- asb --connect 'config=read-only native' claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$NATIVE_CFG" "$INSIDE"
  run_engine -- asb --connect 'config=read-write native' claude --version
  argv_has --bind "$NATIVE_CFG" "$INSIDE"
}

@test "under shared, config is seed-only: shared is the engine before 0.3, and 0.2.1 already had the per-project copy (#90 stays closed)" {
  TEST_PRESET=shared run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$(store seed-only)" "$INSIDE"
  run ! argv_has --bind "$NATIVE_CFG" "$INSIDE"
  run ! grep -q SECRET "$(store seed-only)"
}

@test "under native the config file is neither copied nor relocated" {
  run_engine -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  run ! grep -qF "$INSIDE" "$H/argv"
  run ! grep -q CLAUDE_CONFIG_DIR "$H/argv"
  [ ! -e "$SBOX/config" ]
}

@test "--reset config discards the store, and the next launch seeds a fresh filtered view" {
  run_engine -- asb --connect 'config=seed-only native' claude --version
  local s
  s="$(store seed-only)"
  printf '{"a":9,"projects":{}}' >"$NATIVE_CFG"
  run_engine -- asb --reset config claude
  [ "$status" -eq 0 ]
  [ ! -e "$s" ]
  run_engine -- asb --connect 'config=seed-only native' claude --version
  [ "$(json_get "$s" 'd["a"]')" = 9 ]
}

@test "without asb's Python environment nothing is seeded: the launch is refused first, naming install.sh (#504)" {
  # Replaces "without python3 nothing is seeded ..." (a Stage 1 mechanism pin): the
  # engine's Python is asb's own environment now, never the python3 on PATH, so the same
  # behaviour -- no Python for the engine, the launch refused before anything is made --
  # is pinned on the environment's absence.
  rm -rf "$H/home/.local/share/agent-sandbox/python-env"
  run_engine -- asb --connect 'config=seed-only native' claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"asb's Python environment is missing"*"Run install.sh"* ]]
  [ ! -e "$(store seed-only)" ]
  [ ! -s "$H/argv" ]
}

@test "a config view that cannot be made refuses the launch: the whole native file is never the seed" {
  # It fails the view (profile.py config-view) only: everything else runs in the harness's
  # Python environment, as the engine would run it. Seeding the whole file instead would
  # hand this project every other project's entry (leak study row 10). The stub is the
  # engine's interpreter by AGENT_SANDBOX_TEST_PYTHON alone, the only way to replace it
  # (#504; under coverage too, where profile.py then runs past coverage, unmeasured here).
  # shellcheck disable=SC2016 # the stub's own $2 and $@
  printf '#!/usr/bin/env bash\n[ "$2" = config-view ] && exit 3\nexec "%s" -I "$@"\n' \
    "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" >"$H/py-stub"
  chmod +x "$H/py-stub"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/py-stub"
  run_engine -- asb --connect 'config=seed-only native' claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"could not make this project's view"*"refusing rather than seeding the whole file"* ]]
  [ ! -e "$(store seed-only)" ]
  [ ! -s "$H/argv" ]
}

@test "the empty mount-point file bwrap leaves for the config file is removed after the launch" {
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
: >"${BWRAP_DUMP:?}"
for a in "$@"; do printf '%s\n' "$a" >>"$BWRAP_DUMP"; done
[ -e "$HOME/.claude/.claude.json" ] || : >"$HOME/.claude/.claude.json"
. "${0%/*}/keeper-tail"
STUB
  chmod +x "$H/bin/bwrap"
  run_engine -- asb --connect 'config=seed-only native' claude --version
  [ "$status" -eq 0 ]
  [ ! -e "$INSIDE" ]
}

@test "a user-scope claude mcp under asb runs in the sandbox like any command: typed natively, claude is Claude Code" {
  run_engine -- asb --connect 'config=read-only native' claude mcp add --scope user foo -- true
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ] # the sandbox was built, and the command joined into it
  [[ " ${JOINV[*]} " == *"/claude mcp add --scope user foo -- true "* ]]
}
