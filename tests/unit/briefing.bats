#!/usr/bin/env bats
# The briefing (issue #15): the sandbox tells the session what it may and may
# not do, so a deliberate block is not mistaken for a fault and deliberately
# opened access actually gets used. Asserted on the bwrap argv and on the files
# the engine writes into the session directory, which a probing stub copies out
# before the engine removes it.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  CFG="$H/home/.config/agent-sandbox"
  IN=/run/agent-sandbox # where the briefing is bound inside the sandbox
  # a stub bwrap that also copies the session dir out, so the generated
  # briefing and settings can be read after the engine cleans up
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
: >"${BWRAP_DUMP:?}"
for a in "$@"; do printf '%s\n' "$a" >>"$BWRAP_DUMP"; done
if [ -n "${BWRAP_COPY:-}" ]; then
  mkdir -p "$BWRAP_COPY"
  cp -r "$AGENT_SANDBOX_SESSION_BASE"/session.*/. "$BWRAP_COPY"/.. 2>/dev/null || true
fi
. "${0%/*}/keeper-tail"
STUB
  chmod +x "$H/bin/bwrap"
  OUT="$H/copied/briefing" # the session directory's briefing/, bound at $IN
  OWN_RULES="$(printf '%s\n' 'Read(//run/agent-sandbox/**)' 'Edit(//run/agent-sandbox/summary/line)' \
    "Read(/$H/home/.cache/**)" "Edit(/$H/home/.cache/**)" 'Read(//tmp/**)' 'Edit(//tmp/**)')"
}

# approve -- the project's dot-file, approved the way `--trust` records it (with the
# purpose files it names, #222). Its output is in $output.
approve() {
  engine_cmd
  output="$(cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust 2>&1)"
}

trust() {
  mkdir -p "$CFG/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 \
    >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

@test "on by default: the briefing is bound read-only and handed to the agent as session hooks" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  # the artefacts are one directory, bound once, read-only, at a fixed path inside:
  # the launch is a keeper, and a later join's own settings file must appear in it
  local i
  i="$(argv_index "$IN")"
  [ "$(grep -c "^$IN$" "$H/argv")" -eq 1 ]
  [ "${ARGV[i - 2]}" = --ro-bind ]
  [[ "${ARGV[i - 1]}" == "$H/base/session."*/briefing ]]
  local a
  for a in briefing.md hook-SessionStart.json hook-SubagentStart.json settings.json; do
    [ -s "$OUT/$a" ]
  done
  # the agent is pointed at the settings file, first on the line, before its own
  # arguments: a subcommand refuses --settings after it
  [ "${JOINB[*]}" = "--settings $IN/settings.json" ]
  # SessionStart AND SubagentStart, each cat-ing its own payload
  grep -q '"SessionStart"' "$OUT/settings.json"
  grep -q '"SubagentStart"' "$OUT/settings.json"
  grep -q "cat $IN/hook-SessionStart.json" "$OUT/settings.json"
  grep -q "cat $IN/hook-SubagentStart.json" "$OUT/settings.json"
  # the payloads are what the agent's hook contract expects
  grep -q '"hookEventName":"SessionStart"' "$OUT/hook-SessionStart.json"
  grep -q '"hookEventName":"SubagentStart"' "$OUT/hook-SubagentStart.json"
  grep -q '"additionalContext":' "$OUT/hook-SessionStart.json"
}

@test "the briefing states the policy actually in force, and tells the agent how to ask" {
  mkdir -p "$H/ro1" "$H/rw1" "$H/other"
  mkdir -p "$H/home/.claude/projects/$(printf '%s' "$H/other" | sed 's:[^A-Za-z0-9-]:-:g')/memory"
  printf '[share-memory]\n%s\n' "$H/other" >"$PROJ/.agent-sandbox"
  trust
  local SC="$H/seccomp"
  mkdir -p "$SC"
  printf 'x' >"$SC/$(uname -m).bpf"
  run_engine BWRAP_COPY="$OUT" AGENT_SANDBOX_SECCOMP=on AGENT_SANDBOX_SECCOMP_DIR="$SC" \
    -- asb --allow pypi.org --connect "$H/ro1 = read-only" --connect "$H/rw1 = read-write" claude --version
  [ "$status" -eq 0 ]
  local md="$OUT/briefing.md"
  grep -q 'allowlist' "$md"     # egress is described
  grep -q 'pypi.org' "$md"      # the session's own --allow
  grep -q -- "$H/rw1" "$md"     # extra writable path
  grep -q -- "$H/ro1" "$md"     # extra read-only path
  grep -q -- "$PROJ" "$md"      # the project is writable
  grep -q -- "$H/other" "$md"   # the project whose memory is shared
  grep -q 'seccomp is on' "$md" # the syscall filter
  grep -q 'trust-gated' "$md"   # ...and how to ask for more
  # the command the user runs on the host: it edits the file and asks, as --trust does
  grep -qxF "      asb --apply '[allow]' example.com" "$md" # no role: the unsuffixed section
  # not only hosts: any section the same way
  grep -qxF "  any section the same way, e.g. asb --apply '[connect]' '~/data/ = read-only'" "$md"
  grep -qF 'for a host and for this launch only: asb --allow example.com ...' "$md"
  # going on with less is the user's call, not the session's
  grep -q 'only when the user says so' "$md"
  # names and paths only: nothing is read out of the shared project
  printf 'SECRET-CANARY\n' >"$H/home/.claude/projects/$(printf '%s' "$H/other" | sed 's:[^A-Za-z0-9-]:-:g')/memory/MEMORY.md"
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  run ! grep -q 'SECRET-CANARY' "$OUT/briefing.md"
}

@test "the briefing's SSH line names each host and where it came from: the dot-file's section, --ssh" {
  make_ssh_stubs
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  grep -qxF -- "- SSH reachable through a constrained agent: none -- to ask the user for a host, the command is asb --apply '[ssh]' HOST, then a restart of this role: asb --role default --shutdown claude, then launch it again" "$OUT/briefing.md"
  printf '[ssh]\ngithub.com\n[ssh:impl-*]\ngit@gitlab.example\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine BWRAP_COPY="$OUT" -- asb --role impl-1 --ssh flag.example --ssh github.com claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- '- SSH reachable through a constrained agent: flag.example (--ssh), github.com (.agent-sandbox [ssh], --ssh), git@gitlab.example (.agent-sandbox [ssh:impl-*])' "$OUT/briefing.md"
  grep -qF 'SSH: flag.example (--ssh), github.com (.agent-sandbox [ssh], --ssh), git@gitlab.example (.agent-sandbox [ssh:impl-*]).' "$OUT/hook-SessionStart.json"
}

@test "a read-only project is said so: the briefing lists it read-only and only what is declared writable (#220)" {
  mkdir -p "$PROJ/impl"
  run_engine BWRAP_COPY="$OUT" -- asb --connect 'project = read-only' --connect './impl/ = read-write' claude --version
  [ "$status" -eq 0 ]
  grep -q -- "- writable: $PROJ/impl\$" "$OUT/briefing.md"
  grep -q -- "- extra read-only paths: $PROJ (the project)\$" "$OUT/briefing.md"
  run_engine BWRAP_COPY="$OUT" -- asb --connect 'project = read-only' claude --version
  grep -q -- "- writable: nothing in the project\$" "$OUT/briefing.md"
}

@test "the compact summary carries the actionable half, not just the prohibitions" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  local h="$OUT/hook-SessionStart.json"
  grep -q 'deliberate' "$h"                 # a block is not a fault
  grep -q 'opened on purpose' "$h"          # ...and what is open should be used
  grep -q "$IN/briefing.md" "$h"            # pointer to the full text
  grep -q 'cannot widen this yourself' "$h" # escalation, not workarounds
  grep -q 'continue without it only when they say so' "$h"
  # ...through the engine's command that changes the dot-file and reviews it: `claude` is
  # Claude Code itself (#151)
  # shellcheck disable=SC2016 # the backticks are literal text in the summary
  grep -q 'the `asb --apply` command to run on the host' "$h"
  run ! grep -q 'claude --' "$h"
  # one line of JSON: the payload must parse as the hook contract, not as prose
  [ "$(wc -l <"$h")" -eq 1 ]
}

@test "off suppresses every trace of it; a dot-file can ask for that, and the shell knob wins" {
  run_engine AGENT_SANDBOX_BRIEFING=off BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "${#JOINB[@]}" -eq 0 ]
  run ! join_has --settings
  run ! grep -q "$IN" "$H/argv"
  [ ! -e "$OUT/briefing.md" ]
  # a trusted dot-file can turn it off...
  printf '[briefing]\nmode = off\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  # ...and says so, which is what distinguishes "the file was read" from "the
  # default happened to match"
  [[ "$output" == *"using [briefing] mode = off from .agent-sandbox"* ]]
  [ "${#JOINB[@]}" -eq 0 ]
  # an explicit knob in the shell overrides the file, as everywhere else
  run_engine AGENT_SANDBOX_BRIEFING=on -- asb claude --version
  [ "${JOINB[*]}" = "--settings $IN/settings.json" ]
  [[ "$output" == *"AGENT_SANDBOX_BRIEFING=on is used, and not [briefing] mode = off of .agent-sandbox"* ]]
}

@test "the syscall filter is on in the briefing and in its summary where the launch has it, asked for or not, and off where it has none" {
  local SC="$H/seccomp" v
  says() { # says WORD VAR=VALUE... -- the briefing and the start line of a launch with these
    rm -rf "$H/copied"
    run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" BWRAP_COPY="$OUT" "${@:2}" -- asb claude --version
    [ "$status" -eq 0 ]
    grep -q "^seccomp is $1" "$OUT/briefing.md" && grep -rqF "seccomp $1. SSH" "$OUT"
  }
  says off # none is installed
  mkdir -p "$SC" && printf 'not-a-real-bpf' >"$SC/$(uname -m).bpf"
  says on
  says on AGENT_SANDBOX_SECCOMP=on
  says off AGENT_SANDBOX_SECCOMP=off
}

@test "a user --settings is merged, not clobbered: Claude Code honours only the last one" {
  local mine='{"permissions":{"defaultMode":"plan"},"hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"echo mine"}]}]}}'
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings "$mine" --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"merged your --settings"* ]]
  # the user's own settings survive, ours are added alongside
  grep -q '"defaultMode": "plan"' "$OUT/settings.json"
  grep -q 'echo mine' "$OUT/settings.json"
  grep -q "cat $IN/hook-SessionStart.json" "$OUT/settings.json"
  grep -q '"SubagentStart"' "$OUT/settings.json"
  # ours is the only one on the line, so it is the one Claude Code keeps: theirs is
  # in it now, and dropped from their arguments, which are otherwise as typed
  [ "${JOINB[*]}" = "--settings $IN/settings.json" ]
  [ "${JOINV[*]:1}" = "--version" ]
}

@test "--settings=VALUE spelling is recognised too, and a file path is read" {
  printf '{"hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"echo from-file"}]}]}}' >"$H/mine.json"
  run_engine BWRAP_COPY="$OUT" -- asb claude "--settings=$H/mine.json" --version
  [ "$status" -eq 0 ]
  grep -q 'echo from-file' "$OUT/settings.json"
  grep -q "cat $IN/hook-SessionStart.json" "$OUT/settings.json"
}

@test "several --settings: the LAST one is merged, so overriding an earlier one still works" {
  # Claude Code honours only the last --settings, so a wrapper that appends one
  # to override an earlier one relies on the earlier being dropped. Merging must
  # not resurrect it.
  local first='{"hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"echo FIRST"}]}]}}'
  local last='{"hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"echo LAST"}]}]}}'
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings "$first" --settings "$last" --version
  [ "$status" -eq 0 ]
  grep -q 'echo LAST' "$OUT/settings.json"
  run ! grep -q 'echo FIRST' "$OUT/settings.json" # overridden, as it would have been
  grep -q "cat $IN/hook-SessionStart.json" "$OUT/settings.json"
}

@test "settings that disable all hooks are respected, and the briefing says it will not arrive" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings '{"disableAllHooks":true}' --version
  [ "$status" -eq 0 ]
  grep -q '"disableAllHooks": true' "$OUT/settings.json" # their call stands
  [[ "$output" == *"will NOT be injected"* ]]
  # the readable copy is still there, so the information is not lost entirely
  [ "$(grep -c "^$IN$" "$H/argv")" -eq 1 ]
}

@test "the merge only appends hook entries (and a status line where theirs has none): no setting of the user's changes" {
  # The briefing contributes hook entries and, absent theirs, a status line, so every
  # key it does not write must come through byte-identical.
  local mine
  mine='{"permissions":{"defaultMode":"plan","allow":["Bash(git *)"]},"env":{"FOO":"bar"},"model":"opus","hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"echo theirs"}]}],"PreCompact":[{"hooks":[{"type":"command","command":"echo compact"}]}]}}'
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings "$mine" --version
  [ "$status" -eq 0 ]
  python3 - "$OUT/settings.json" "$OWN_RULES" <<'CHECK'
import json, sys
m = json.load(open(sys.argv[1]))
# theirs first; the engine's own rules appended (the briefing directory, the summary line,
# ~/.cache and /tmp)
assert m["permissions"] == {"defaultMode": "plan", "allow": ["Bash(git *)", *sys.argv[2].split("\n")]}, m
assert m["env"] == {"FOO": "bar"}, m
assert m["model"] == "opus", m
assert len(m["hooks"]["PreCompact"]) == 1, m    # an event we do not use: untouched
ss = m["hooks"]["SessionStart"]                 # one we do: theirs first, ours appended
assert len(ss) == 2, ss
assert ss[0]["hooks"][0]["command"] == "echo theirs", ss
assert "hook-SessionStart.json" in ss[1]["hooks"][0]["command"], ss
CHECK
}

@test "a subcommand gets the briefing before it, and what follows a -- is never read as Claude Code's" {
  # `claude mcp list --settings X` is "unknown option"; `claude --settings X mcp list`
  # works (measured, 2.1.285)
  run_engine -- asb claude mcp list
  [ "$status" -eq 0 ]
  [ "${JOINB[*]}" = "--settings $IN/settings.json" ]
  [ "${JOINV[*]:1}" = "mcp list" ]
  # after `--` the words are an MCP server's command line: a --settings there is its own
  run_engine -- asb claude mcp add srv -- tool --settings keep.json
  [ "$status" -eq 0 ]
  [[ "$output" != *"merged your --settings"* ]]
  [ "${JOINV[*]:1}" = "mcp add srv -- tool --settings keep.json" ]
}

@test "a hooks shape we do not recognise is refused, never coerced" {
  # list() of a dict yields its keys, which would silently replace their data.
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings '{"hooks":{"SessionStart":{"oops":1}}}' --version
  [ "$status" -eq 0 ] # the launch goes on
  [[ "$output" == *"not installed"* ]]
  [ "${#JOINB[@]}" -eq 0 ]
  join_has --settings '{"hooks":{"SessionStart":{"oops":1}}}'
}

@test "when the merge cannot be done the USER's settings are kept and the loss is said out loud" {
  # A merge that fails keeps the user's settings: losing a hint must never cost
  # someone their settings. The stub fails the merge (profile.py merge-settings) only:
  # everything else runs in the harness's Python environment, as the engine would run it.
  # The stub is the engine's interpreter by AGENT_SANDBOX_TEST_PYTHON alone, the only way
  # to replace it (#504; under coverage too, where profile.py then runs past coverage).
  # shellcheck disable=SC2016 # the stub's own $2 and $@
  printf '#!/bin/sh\n[ "$2" = merge-settings ] && exit 3\nexec "%s" -I "$@"\n' \
    "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" >"$H/py-stub"
  chmod +x "$H/py-stub"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/py-stub"
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings '{"a":1}' --version
  [ "$status" -eq 0 ]           # the launch goes on
  join_has --settings '{"a":1}' # theirs, untouched
  [[ "$output" == *"not installed"* ]]
  [[ "$output" == *"briefing.md"* ]] # ...and where to read it anyway
  [ "${#JOINB[@]}" -eq 0 ]
  # the readable briefing is still bound: only the injection was lost
  [ "$(grep -c "^$IN$" "$H/argv")" -eq 1 ]
}

@test "a role's purpose file goes into the SessionStart hook after the engine's lines, not to a subagent, and is bound read-only (#222)" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Report, do not fix.\n' >"$PROJ/.asb/roles/reviewer-1.md"
  printf '[briefing:reviewer-*]\n[connect:supervisor]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  grep -q "You are the role 'reviewer-1' of this project. Your purpose, from .asb/roles/reviewer-1.md:\\\\n\\\\nReport, do not fix." "$OUT/hook-SessionStart.json"
  grep -q '"additionalContext":"agent-sandbox: this session is sandboxed' "$OUT/hook-SessionStart.json" # the engine's lines first
  run ! grep -q 'Report, do not fix' "$OUT/hook-SubagentStart.json"
  grep -q '^## Your role: reviewer-1$' "$OUT/briefing.md"
  grep -q '^Report, do not fix.$' "$OUT/briefing.md"
  grep -qxF "      asb --apply '[allow:reviewer-1]' example.com" "$OUT/briefing.md" # a role asks for its own lines
  grep -qF "asb --apply '[connect:reviewer-1]' '~/data/ = read-only'" "$OUT/briefing.md"
  argv_has --ro-bind "$PROJ/.asb/roles/reviewer-1.md" "$PROJ/.asb/roles/reviewer-1.md"
  # a role the section does not match is not briefed
  run_engine BWRAP_COPY="$OUT" -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  run ! grep -q 'Your purpose' "$OUT/hook-SessionStart.json"
}

@test "the purpose file is not called read-only: --preset native does not bind it, a declared copy-on-write binds a writable copy, the default binds it read-only" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Report, do not fix.\n' >"$PROJ/.asb/roles/reviewer-1.md"
  printf '[briefing:reviewer-*]\n[connect:supervisor]\n' >"$PROJ/.agent-sandbox"
  approve
  local pf="$PROJ/.asb/roles/reviewer-1.md"
  # the default: bound read-only, and the briefing says "From PATH:" with no claim
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$pf" "$pf"
  grep -qxF 'From .asb/roles/reviewer-1.md:' "$OUT/briefing.md"
  grep -qF 'Your purpose, from .asb/roles/reviewer-1.md:\n\nReport' "$OUT/hook-SessionStart.json"
  run ! grep -q 'read-only here' "$OUT/briefing.md" "$OUT/hook-SessionStart.json"
  # native: the project read-write and the file not bound, so the agent can write it
  TEST_PRESET="" run_engine BWRAP_COPY="$OUT" -- asb --preset native --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$PROJ" "$PROJ"
  [ "$(grep -cxF "$pf" "$H/argv")" -eq 0 ]
  grep -qxF 'From .asb/roles/reviewer-1.md:' "$OUT/briefing.md"
  run ! grep -q 'read-only here' "$OUT/briefing.md" "$OUT/hook-SessionStart.json"
  # copy-on-write: a writable bind from the role's copy
  printf '[connect:reviewer-*]\n.asb/roles/reviewer-1.md = copy-on-write\n' >>"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  local i
  i="$(argv_index "$pf")"
  [ "${ARGV[i - 2]}" = --bind ]
  [[ "${ARGV[i - 1]}" == */copy/* ]]
  run ! argv_has --ro-bind "$pf" "$pf"
  run ! grep -q 'read-only here' "$OUT/briefing.md" "$OUT/hook-SessionStart.json"
}

@test "a session is told when its purpose file changed since the role's previous launch; the hash is kept in the role's store" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Report, do not fix.\n' >"$PROJ/.asb/roles/reviewer-1.md"
  printf '[briefing:reviewer-*]\n' >"$PROJ/.agent-sandbox"
  approve
  local said="this role's purpose has changed since its previous launch; the text above is the current one, and it replaces whatever earlier turns of this conversation followed."
  local rec
  # first launch: nothing to compare with, so nothing said; the hash is recorded
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  rec=("$H"/home/.local/state/agent-sandbox/claude/*/reviewer-1/purpose.sha256)
  [ -f "${rec[0]}" ]
  [ "$(cat "${rec[0]}")" = "$(sha256sum "$PROJ/.asb/roles/reviewer-1.md" | cut -d' ' -f1)" ]
  [[ "${rec[0]}" != "$PROJ"/* ]]
  run ! grep -qF "$said" "$OUT/hook-SessionStart.json"
  run ! grep -qF "$said" "$OUT/briefing.md"
  # unchanged: nothing said
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"its purpose changed"* ]]
  run ! grep -qF "$said" "$OUT/hook-SessionStart.json"
  run ! grep -qF "$said" "$OUT/briefing.md"
  # changed (and approved again): said right after the purpose text, in both, and once on the host
  printf 'Report, and fix too.\n' >"$PROJ/.asb/roles/reviewer-1.md"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'reviewer-1': its purpose changed since its previous launch (its purpose file or an addendum); the session is told"* ]]
  grep -qF 'Report, and fix too.\n\nagent-sandbox: '"$said" "$OUT/hook-SessionStart.json"
  run ! grep -qF "$said" "$OUT/hook-SubagentStart.json"
  grep -qxF "agent-sandbox: $said" "$OUT/briefing.md"
  [ "$(sed -n '/^## Your role: /,/^## /p' "$OUT/briefing.md" | grep -cxF "agent-sandbox: $said")" -eq 1 ]
  [ "$(cat "${rec[0]}")" = "$(sha256sum "$PROJ/.asb/roles/reviewer-1.md" | cut -d' ' -f1)" ]
  # and the launch after that is unchanged again
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  run ! grep -qF "$said" "$OUT/hook-SessionStart.json"
}

@test "a role without a purpose file keeps no purpose hash and is told nothing about one" {
  printf '[briefing:reviewer-*]\n[connect:supervisor]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  run_engine BWRAP_COPY="$OUT" -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  compgen -G "$H/home/.local/state/agent-sandbox/claude/*/supervisor/record.tsv" # its store is there
  run ! compgen -G "$H/home/.local/state/agent-sandbox/claude/*/supervisor/purpose.sha256"
  run ! grep -q 'purpose has changed' "$OUT/hook-SessionStart.json"
  run ! grep -q 'purpose has changed' "$OUT/briefing.md"
}

@test "a role with no role section to join asks for [allow]: a first [allow:ROLE] would refuse every other role name" {
  printf '[allow]\nexample.org\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  grep -qxF "      asb --apply '[allow]' example.com" "$OUT/briefing.md"
  run ! grep -q '\[allow:' "$OUT/briefing.md"
}

@test "file = names the purpose file, with {role}; the unsuffixed [briefing] briefs every role (#222)" {
  mkdir -p "$PROJ/purposes"
  printf 'Implement.\n' >"$PROJ/purposes/impl-1.txt"
  printf 'Anyone.\n' >"$PROJ/purposes/all.txt"
  printf '[briefing]\nfile = purposes/all.txt\n[briefing:impl-*]\nfile = purposes/{role}.txt\n[connect:*]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role impl-1 claude --version
  [ "$status" -eq 0 ]
  grep -q 'from purposes/impl-1.txt' "$OUT/hook-SessionStart.json"
  grep -q 'Implement.' "$OUT/hook-SessionStart.json"
  run_engine BWRAP_COPY="$OUT" -- asb --role other claude --version
  [ "$status" -eq 0 ]
  grep -q 'from purposes/all.txt' "$OUT/hook-SessionStart.json"
}

@test "a purpose file that does not exist refuses the role's launch, naming it; an empty one does not (#222)" {
  printf '[briefing:reviewer]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine -- asb --role reviewer claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"briefed from '.asb/roles/reviewer.md'"*"does not exist"* ]]
  [ ! -s "$H/argv" ]
  mkdir -p "$PROJ/.asb/roles"
  : >"$PROJ/.asb/roles/reviewer.md"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer claude --version
  [ "$status" -eq 0 ]
  grep -qF 'Your purpose, from .asb/roles/reviewer.md:' "$OUT/hook-SessionStart.json"
}

@test "a purpose file is part of the approval: an edit refuses the launch, and the review shows the difference (#222)" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Report.\n' >"$PROJ/.asb/roles/reviewer.md"
  printf '[briefing:reviewer]\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"purpose file "*"/.asb/roles/reviewer.md, new to this approval"*"Report."* ]]
  approve
  run_engine -- asb --role reviewer claude --version
  [ "$status" -eq 0 ]
  printf 'Report, and fix too.\n' >"$PROJ/.asb/roles/reviewer.md"
  run_engine -- asb --role reviewer claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"or a purpose file or addendum it names, has changed since you approved it"* ]]
  run_review
  [[ "$output" == *"/.asb/roles/reviewer.md has changed since you approved it"*"+Report, and fix too."* ]]
  [[ "$output" != *".agent-sandbox has changed"* ]] # the dot-file itself did not
  # a new file the section's glob matches is new to the approval too
  printf '[briefing:reviewer-*]\n' >"$PROJ/.agent-sandbox"
  printf 'One.\n' >"$PROJ/.asb/roles/reviewer-1.md"
  approve
  printf 'Two.\n' >"$PROJ/.asb/roles/reviewer-2.md"
  run_engine -- asb --role reviewer-1 claude --version
  [ "$status" -ne 0 ]
}

@test "a purpose file may not be declared read-write; [briefing:<role>] mode is the unsuffixed section's (#222)" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'x\n' >"$PROJ/.asb/roles/r.md"
  printf '[briefing:r]\nmode = off\n[connect]\n.asb/roles/r.md = read-write\n' >"$PROJ/.agent-sandbox"
  approve
  [[ "$output" == *"[briefing:r] mode"*"unsuffixed [briefing] only"* ]]
  run_engine -- asb --role r claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"a role's purpose file and its addenda are part of its approved policy"* ]]
}

@test "--check names the file a role is briefed from (#222)" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'x\n' >"$PROJ/.asb/roles/reviewer.md"
  printf '[briefing:reviewer]\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check --role reviewer 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"briefed from: .asb/roles/reviewer.md"* ]]
}

# addenda -- a project with an Implementer's purpose file and both its addenda (#353).
addenda() {
  mkdir -p "$PROJ/.asb/roles"
  printf 'MODEL TEXT.\n' >"$PROJ/.asb/roles/implementer-1.md"
  printf 'ROLE ADDENDUM.\n' >"$PROJ/.asb/roles/implementer.addendum.md"
  printf 'INSTANCE ADDENDUM.\n' >"$PROJ/.asb/roles/implementer-1.addendum.md"
}

@test "addenda: a role reads its purpose file, then the role's addendum, then the instance's, each after a line saying it wins; hook and briefing.md alike, bound read-only (#353)" {
  addenda
  printf '[briefing:implementer-*]\n[briefing:supervisor]\n' >"$PROJ/.agent-sandbox"
  printf 'S.\n' >"$PROJ/.asb/roles/supervisor.md"
  printf 'S ADDENDUM.\n' >"$PROJ/.asb/roles/supervisor.addendum.md"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role implementer-1 claude --version
  [ "$status" -eq 0 ]
  local m="agent-sandbox: this project's addendum, from"
  local w="; it extends the text above and overrides it where they differ:"
  grep -qF "MODEL TEXT.\n\n$m .asb/roles/implementer.addendum.md$w\n\nROLE ADDENDUM.\n\n$m .asb/roles/implementer-1.addendum.md$w\n\nINSTANCE ADDENDUM." "$OUT/hook-SessionStart.json"
  [ "$(sed -n '/^## Your role: /,/^## /p' "$OUT/briefing.md" | grep -xF -e 'MODEL TEXT.' -e 'ROLE ADDENDUM.' -e 'INSTANCE ADDENDUM.' -e "$m .asb/roles/implementer.addendum.md$w" -e "$m .asb/roles/implementer-1.addendum.md$w" | paste -sd'|')" \
    = "MODEL TEXT.|$m .asb/roles/implementer.addendum.md$w|ROLE ADDENDUM.|$m .asb/roles/implementer-1.addendum.md$w|INSTANCE ADDENDUM." ]
  run ! grep -q 'ADDENDUM' "$OUT/hook-SubagentStart.json"
  argv_has --ro-bind "$PROJ/.asb/roles/implementer.addendum.md" "$PROJ/.asb/roles/implementer.addendum.md"
  argv_has --ro-bind "$PROJ/.asb/roles/implementer-1.addendum.md" "$PROJ/.asb/roles/implementer-1.addendum.md"
  # another instance reads the role's addendum, not implementer-1's
  printf 'MODEL TEXT 2.\n' >"$PROJ/.asb/roles/implementer-2.md"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role implementer-2 claude --version
  [ "$status" -eq 0 ]
  grep -qF 'ROLE ADDENDUM.' "$OUT/hook-SessionStart.json"
  run ! grep -qF 'INSTANCE ADDENDUM.' "$OUT/hook-SessionStart.json"
  # a single role's name is its role and its instance: its addendum is read once
  run_engine BWRAP_COPY="$OUT" -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  [ "$(grep -o 'S ADDENDUM\.' "$OUT/hook-SessionStart.json" | wc -l)" -eq 1 ]
}

@test "an addendum is part of the approval: a new or changed one refuses the launch, the review shows it as an addendum, and the session is told its purpose changed (#353)" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'MODEL TEXT.\n' >"$PROJ/.asb/roles/implementer-1.md"
  printf '[briefing:implementer-*]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role implementer-1 claude --version
  [ "$status" -eq 0 ]
  # a new role addendum: [briefing:implementer-*] alone would not match implementer.addendum.md
  printf 'ROLE ADDENDUM.\n' >"$PROJ/.asb/roles/implementer.addendum.md"
  run_engine -- asb --role implementer-1 claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"or a purpose file or addendum it names, has changed since you approved it"* ]]
  run_review
  [[ "$output" == *"addendum "*"/.asb/roles/implementer.addendum.md, new to this approval"*"ROLE ADDENDUM."* ]]
  [[ "$output" == *"approved, unchanged: $PROJ/.asb/roles/implementer-1.md (1 file)"* ]]
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role implementer-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'implementer-1': its purpose changed since its previous launch"* ]]
  grep -qF "ROLE ADDENDUM.\n\nagent-sandbox: this role's purpose has changed since its previous launch" "$OUT/hook-SessionStart.json"
  # changed: refused again, the review shows the difference
  printf 'ROLE ADDENDUM, CHANGED.\n' >"$PROJ/.asb/roles/implementer.addendum.md"
  run_engine -- asb --role implementer-1 claude --version
  [ "$status" -ne 0 ]
  run_review
  [[ "$output" == *"addendum "*"/.asb/roles/implementer.addendum.md has changed since you approved it"*"+ROLE ADDENDUM, CHANGED."* ]]
}

@test "--check --role names the addenda the role reads, in order; the review says one no role reads (#353)" {
  addenda
  printf 'X.\n' >"$PROJ/.asb/roles/reviewer.addendum.md" # no [briefing] names a reviewer
  printf '[briefing:implementer-*]\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check --role implementer-1 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"briefed from: .asb/roles/implementer-1.md"$'\n'"  then this project's addendum: .asb/roles/implementer.addendum.md (it extends the purpose file, and wins where they differ)"$'\n'"  then this project's addendum: .asb/roles/implementer-1.addendum.md "* ]]
  [[ "$output" == *"addendum "*"/.asb/roles/reviewer.addendum.md: no role reads it -- no [briefing] section names a role or an instance reviewer"* ]]
  [[ "$output" != *"implementer.addendum.md: no role reads it"* ]]
  [[ "$output" != *"implementer-1.addendum.md: no role reads it"* ]]
}

@test "an addendum may not be declared read-write, as its purpose file may not (#353)" {
  addenda
  printf '[briefing:implementer-*]\n[connect]\n.asb/roles/implementer.addendum.md = read-write\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine -- asb --role implementer-1 claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"a role's purpose file and its addenda are part of its approved policy"* ]]
}

# blocked -- briefing.md's "If you need something that is blocked", its last section.
blocked() { sed -n '/^## If you need something that is blocked$/,$p' "$OUT/briefing.md"; }

# blocked_before SECT RESTART -- that section as a session without a purpose file gets
# it, byte for byte as before T71, under the [allow:ROLE] form when SECT has a role
# (and the [connect:ROLE] example beside it) and the [allow] one otherwise.
blocked_before() {
  local sect="$1" restart="$2" csect="[connect]"
  printf '%s\n' '## If you need something that is blocked' '' \
    'Stop and ask -- also when you could go on without it. Whether to work' \
    "with less is the user's decision, not yours. You cannot widen this" \
    'yourself: .agent-sandbox is trust-gated so that an agent cannot grant' \
    'itself access, and the trust store is not bound into the sandbox. Tell' \
    'the user, in one message:' '' \
    '- what you need (host, path or project),' \
    '- what it is for,' \
    '- what you would do without it,' \
    "- the command to run on the host, in $PROJ, which shows them the change"
  if [[ "$sect" == "[allow:"* ]]; then
    csect="[connect:${sect#\[allow:}"
    printf '%s\n' "  and asks for their approval -- $sect applies to this role, [allow] to" '  every role -- e.g.'
  else
    printf '%s\n' '  and asks for their approval, e.g.'
  fi
  printf '%s\n' '' "      asb --apply '$sect' example.com" '' \
    "  any section the same way, e.g. asb --apply '$csect' '~/data/ = read-only'" \
    '  or, for a host and for this launch only: asb --allow example.com ...' '' \
    'then ask them to restart this role for it to apply:' '' \
    "      $restart" '' \
    'then launch it again -- a launch that joins a session of this role still' \
    'running keeps the old policy.' \
    'Continue without it only when the user says so: a mirror, another channel' \
    'or another tool for the same thing is going on without it. One clear' \
    'request costs less than twenty workarounds. A host refused during a' \
    'command that fails is reported to this session right after it, naming' \
    'the host and the command to ask for.'
}

# purpose_paragraph PATH [ADDENDUM...] -- what T71 adds after it for a session with a
# purpose file, the paths as the session sees them.
purpose_paragraph() {
  if (($# > 1)); then
    printf '%s\n' '' 'Your purpose file and its addenda are part of the approved policy too;' \
      'there is no asb --apply for them:' ''
  else
    printf '%s\n' '' 'Your purpose file is part of the approved policy too;' \
      'there is no asb --apply for it:' ''
  fi
  printf '      %s\n' "$@"
  printf '%s\n' '' 'To have one changed, write the proposed text, or a diff, to a file you' \
    'can write, and ask the user to apply it on the host, then to approve it' \
    'with asb --trust, which shows them the change, then to restart each role' \
    'whose purpose changed (this one as above). The same holds for another' \
    "role's purpose file you can read and not write: the proposal goes to the" \
    'user, never into the file.'
}

@test "a role with a purpose file is told how to get it changed, after the blocked section's lines as before; a role without one gets them alone (T71)" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Report, do not fix.\n' >"$PROJ/.asb/roles/reviewer-1.md"
  printf '[briefing:reviewer-*]\n[connect:supervisor]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  diff <(blocked) <(
    blocked_before '[allow:reviewer-1]' 'asb --role reviewer-1 --shutdown claude'
    purpose_paragraph .asb/roles/reviewer-1.md
  )
  # in that section only, and not in the SessionStart hook's short text
  [ "$(grep -c 'there is no asb --apply for' "$OUT/briefing.md")" -eq 1 ]
  run ! grep -q 'there is no asb --apply for' "$OUT/hook-SessionStart.json"
  # a role the dot-file does not brief, beside it: the section exactly as before
  run_engine BWRAP_COPY="$OUT" -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  diff <(blocked) <(blocked_before '[allow:supervisor]' 'asb --role supervisor --shutdown claude')
  run ! grep -q 'purpose file' "$OUT/briefing.md"
}

@test "under the [allow] form the paragraph follows the same lines, naming the purpose file as the session sees it; a session with no role is as before (T71)" {
  mkdir -p "$PROJ/purposes"
  printf 'Anyone.\n' >"$PROJ/purposes/reviewer-1.txt"
  printf '[briefing]\nfile = purposes/{role}.txt\n[allow]\nexample.org\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  diff <(blocked) <(
    blocked_before '[allow]' 'asb --role reviewer-1 --shutdown claude'
    purpose_paragraph purposes/reviewer-1.txt
  )
  # the same role without the [briefing] section, and a session with no role
  printf '[allow]\nexample.org\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  diff <(blocked) <(blocked_before '[allow]' 'asb --role reviewer-1 --shutdown claude')
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  diff <(blocked) <(blocked_before '[allow]' 'asb --role default --shutdown claude')
  run ! grep -q 'there is no asb --apply for' "$OUT/briefing.md"
}

@test "with addenda, the paragraph speaks of them and lists the ones the role reads, in order, after its purpose file (T71)" {
  addenda
  printf '[briefing:implementer-*]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role implementer-1 claude --version
  [ "$status" -eq 0 ]
  diff <(blocked) <(
    blocked_before '[allow:implementer-1]' 'asb --role implementer-1 --shutdown claude'
    purpose_paragraph .asb/roles/implementer-1.md .asb/roles/implementer.addendum.md .asb/roles/implementer-1.addendum.md
  )
  # another instance reads the role's addendum only
  printf 'MODEL TEXT 2.\n' >"$PROJ/.asb/roles/implementer-2.md"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role implementer-2 claude --version
  [ "$status" -eq 0 ]
  diff <(blocked) <(
    blocked_before '[allow:implementer-2]' 'asb --role implementer-2 --shutdown claude'
    purpose_paragraph .asb/roles/implementer-2.md .asb/roles/implementer.addendum.md
  )
}

@test "the proxy's refusals reach the session: an empty refused.log bound read-only, the section to ask for, a Bash hook on both outcomes" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  # the session dir's own file (the addon appends to it), empty at launch, bound over
  # its placeholder after the briefing directory -- never the session dir itself
  [ -f "$H/copied/refused.log" ] && [ ! -s "$H/copied/refused.log" ]
  local i
  i="$(argv_index "$IN/refused.log")"
  [ "${ARGV[i - 2]}" = --ro-bind ]
  [[ "${ARGV[i - 1]}" == "$H/base/session."*/refused.log ]]
  ((i > $(argv_index "$IN")))
  run ! grep -q 'blocked.log' "$H/argv"
  [ "$(cat "$OUT/apply-section")" = '[allow]' ]
  [ -f "$OUT/refusal-hook.sh" ]
  python3 -I - "$OUT/settings.json" "$IN" <<'CHECK'
import json, sys
hooks = json.load(open(sys.argv[1]))["hooks"]
for ev in ("PostToolUse", "PostToolUseFailure"):
    entry, state = hooks[ev] # and the state hook's own entry, for any tool (#287)
    assert "matcher" not in state, state
    assert entry["matcher"] == "Bash", entry
    assert entry["hooks"] == [{"type": "command", "command": f"bash {sys.argv[2]}/refusal-hook.sh {ev}"}], entry
CHECK
  # the briefing says what going on without it means, and that refusals are reported
  grep -q 'a mirror, another channel' "$OUT/briefing.md"
  grep -q 'or another tool for the same thing is going on without it' "$OUT/briefing.md"
  grep -q 'command that fails is reported to this session right after it' "$OUT/briefing.md"
  grep -q 'a mirror or another tool for the same thing counts as going on without it' "$OUT/hook-SessionStart.json"
}

@test "the section the refusal hook asks for is the engine's: [allow:ROLE] only where the dot-file has role sections" {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Report, do not fix.\n' >"$PROJ/.asb/roles/reviewer-1.md"
  printf '[briefing:reviewer-*]\n[connect:supervisor]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$OUT/apply-section")" = '[allow:reviewer-1]' ]
  [ "$(cat "$OUT/restart")" = 'asb --role reviewer-1 --shutdown claude' ]
  grep -qxF '      asb --role reviewer-1 --shutdown claude' "$OUT/briefing.md"
  grep -qxF 'then ask them to restart this role for it to apply:' "$OUT/briefing.md"
  grep -qxF 'running keeps the old policy.' "$OUT/briefing.md"
  printf '[allow]\nexample.org\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$OUT/apply-section")" = '[allow]' ]
}

@test "refusal-hook.sh reports each new refused host once: --apply for an allowlist gap, the policy for a [deny], nothing for a bad line" {
  local hook="${ENGINE%/*}/profiles/claude/refusal-hook.sh" D="$BATS_TEST_TMPDIR/run" S="$BATS_TEST_TMPDIR/seen"
  mkdir -p "$D"
  printf '[allow:reviewer-1]\n' >"$D/apply-section"
  printf 'asb --role reviewer-1 --shutdown claude\n' >"$D/restart"
  printf '%s\n' $'2026-10-15T10:00:00\tprefix.dev\tCONNECT\tallowlist' \
    $'2026-10-15T10:00:01\tevil"host\\n\tCONNECT\tallowlist' \
    $'2026-10-15T10:00:02\tshop.example\tGET\t[deny]' \
    $'2026-10-15T10:00:03\tprefix.dev\tGET\tallowlist' >"$D/refused.log"
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [ "$status" -eq 0 ]
  printf '%s' "$output" >"$BATS_TEST_TMPDIR/out.json"
  python3 -I - "$BATS_TEST_TMPDIR/out.json" <<'CHECK'
import json, sys
o = json.load(open(sys.argv[1]))["hookSpecificOutput"]
assert o["hookEventName"] == "PostToolUseFailure", o
lines = o["additionalContext"].split("\n")
assert len(lines) == 2, lines  # one per distinct host; the invalid line skipped
assert lines[0] == ("agent-sandbox: prefix.dev was refused by the sandbox (allowlist) during this command. "
    "Going on with a mirror, another channel or another tool for the same thing is going on without it, "
    "and whether to do that is the user's decision. The user adds the host, on the host, with: "
    "asb --apply '[allow:reviewer-1]' prefix.dev. It applies once this role is restarted: "
    "asb --role reviewer-1 --shutdown claude, then launched again -- a launch that joins a session of this role "
    "still running keeps the old policy. This session continues without it only once the user has said so."), lines[0]
assert lines[1] == ("agent-sandbox: shop.example was refused by the project's policy ([deny]) during this command; "
    "--apply does not lift it. Going on with a mirror, another channel or another tool for the same thing is going "
    "on without it, and whether to do that is the user's decision. This session continues without it only once the "
    "user has said so."), lines[1]
assert "asb --apply" not in lines[1], lines[1]
assert "evil" not in o["additionalContext"]
CHECK
  # nothing new: no output at all
  run bash "$hook" PostToolUse "$D" "$S"
  [ "$status" -eq 0 ] && [ -z "$output" ]
  # one new line: only that host, under the event it was called for
  printf '%s\n' $'2026-10-15T10:01:00\tconda.anaconda.org\tCONNECT\tallowlist' >>"$D/refused.log"
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [ "$status" -eq 0 ]
  printf '%s' "$output" >"$BATS_TEST_TMPDIR/out.json"
  python3 -I -c 'import json, sys; json.load(open(sys.argv[1]))' "$BATS_TEST_TMPDIR/out.json"
  [[ "$output" == *'"hookEventName":"PostToolUseFailure"'* && "$output" == *"asb --apply '[allow:reviewer-1]' conda.anaconda.org."* ]]
  [[ "$output" != *prefix.dev* && "$output" != *shop.example* ]]
  # a line still being written (no newline yet) waits for the next call
  printf '2026-10-15T10:02:00\tlate.example\tCONNECT\tallow' >>"$D/refused.log"
  run bash "$hook" PostToolUse "$D" "$S"
  [ -z "$output" ]
  # no section from the engine, or a malformed one: the unsuffixed [allow]
  printf "x'; rm -rf ~\n" >"$D/apply-section"
  printf 'asb --role x; rm -rf ~ --shutdown claude\n' >"$D/restart" # nor a restart of another shape
  printf 'list\n' >>"$D/refused.log"
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [[ "$output" == *"asb --apply '[allow]' late.example. It applies once this role is restarted, then launched again -- "* ]]
  [[ "$output" != *"rm -rf"* ]]
  # an event it was not written for, or no log: silent
  run bash "$hook" PreToolUse "$D" "$BATS_TEST_TMPDIR/seen2"
  [ "$status" -eq 0 ] && [ -z "$output" ]
  run bash "$hook" PostToolUse "$BATS_TEST_TMPDIR/nowhere" "$BATS_TEST_TMPDIR/seen3"
  [ "$status" -eq 0 ] && [ -z "$output" ]
}

@test "the agent's own telemetry (#276): the profile's hosts beside the briefing, one sentence in it, one line in --check -- none under hosts = public" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF .datadoghq.com "$OUT/telemetry-hosts"
  [ "$(grep -cF 'own telemetry is not reported and is not a blocked action' "$OUT/briefing.md")" -eq 1 ]
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  local n
  n="$(bash -c '. "$1"; profile_telemetry_hosts | grep -c .' _ "${ENGINE%/*}/profiles/claude/profile.sh")"
  [[ "$output" == *"  network: the agent's own telemetry is refused and not reported to it ($n hosts)"* ]]
  printf '[net]\nhosts = public\n' >"$PROJ/.agent-sandbox"
  approve
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"network: every public host"* ]]
  [[ "$output" != *"own telemetry"* ]]
}

@test "refusal-hook.sh leaves the agent's own telemetry out of its note (#276): an exact host, a subdomain, and only the other host of a mix" {
  local hook="${ENGINE%/*}/profiles/claude/refusal-hook.sh" D="$BATS_TEST_TMPDIR/run" S="$BATS_TEST_TMPDIR/seen"
  mkdir -p "$D"
  printf '[allow]\n' >"$D/apply-section"
  printf '%s\n' .datadoghq.com browser-intake-us5-datadoghq.com 'bad host' >"$D/telemetry-hosts"
  # a subdomain of a .domain entry, the domain itself, an exact entry: no note at all
  printf '%s\n' $'2026-10-16T10:00:00\thttp-intake.logs.us5.datadoghq.com\tCONNECT\tallowlist' \
    $'2026-10-16T10:00:01\tdatadoghq.com\tCONNECT\tallowlist' \
    $'2026-10-16T10:00:02\tbrowser-intake-us5-datadoghq.com\tCONNECT\tallowlist' >"$D/refused.log"
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [ "$status" -eq 0 ] && [ -z "$output" ]
  # a mix: only the unlisted host, and not one that merely ends in the same letters
  printf '%s\n' $'2026-10-16T10:01:00\thttp-intake.logs.us5.datadoghq.com\tCONNECT\tallowlist' \
    $'2026-10-16T10:01:01\tprefix.dev\tCONNECT\tallowlist' \
    $'2026-10-16T10:01:02\tnotdatadoghq.com\tCONNECT\tallowlist' >>"$D/refused.log"
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [ "$status" -eq 0 ]
  printf '%s' "$output" >"$BATS_TEST_TMPDIR/out.json"
  python3 -I - "$BATS_TEST_TMPDIR/out.json" <<'CHECK'
import json, sys
c = json.load(open(sys.argv[1]))["hookSpecificOutput"]["additionalContext"]
lines = c.split("\n")
assert len(lines) == 2, lines
assert lines[0].startswith("agent-sandbox: prefix.dev was refused by the sandbox (allowlist)"), lines
assert lines[1].startswith("agent-sandbox: notdatadoghq.com was refused"), lines
assert "datadoghq.com was" not in c.replace("notdatadoghq.com", ""), c
CHECK
  # no list from the engine: every host is reported, as before
  rm "$D/telemetry-hosts"
  printf '%s\n' $'2026-10-16T10:02:00\thttp-intake.logs.us5.datadoghq.com\tCONNECT\tallowlist' >>"$D/refused.log"
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [[ "$output" == *"http-intake.logs.us5.datadoghq.com was refused by the sandbox (allowlist)"* ]]
}

@test "refusal-hook.sh reports only a failed command's refusals (#304): PostToolUse consumes them silently, PostToolUseFailure reports, for every reason" {
  local hook="${ENGINE%/*}/profiles/claude/refusal-hook.sh" D="$BATS_TEST_TMPDIR/run" S="$BATS_TEST_TMPDIR/seen"
  mkdir -p "$D"
  printf '[allow]\n' >"$D/apply-section"
  # a command that exited 0: nothing said, and the line counted as seen
  printf '%s\n' $'2026-10-30T10:00:00\texample.com\tCONNECT\tallowlist' >"$D/refused.log"
  run bash "$hook" PostToolUse "$D" "$S"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$(cat "$S")" = 1 ]
  # so a failure right after it, with no new line, has nothing to say either
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$(cat "$S")" = 1 ]
  # a failed command's refusal: the note, as before, and the state advances
  printf '%s\n' $'2026-10-30T10:01:00\texample.com\tCONNECT\tallowlist' >>"$D/refused.log"
  run bash "$hook" PostToolUseFailure "$D" "$S"
  [ "$status" -eq 0 ]
  [[ "$output" == '{"hookSpecificOutput":{"hookEventName":"PostToolUseFailure","additionalContext":"agent-sandbox: example.com was refused by the sandbox (allowlist) during this command.'* ]]
  [[ "$output" == *"asb --apply '[allow]' example.com."* ]]
  [ "$(cat "$S")" = 2 ]
  # every policy reason is consumed the same way after a success...
  local why n=2
  for why in '[deny]' retrieve-only 'git refuse' 'git push' 'Host header' non-public; do
    printf '2026-10-30T10:02:00\tshop.example\tPOST\t%s\n' "$why" >>"$D/refused.log"
    n=$((n + 1))
    run bash "$hook" PostToolUse "$D" "$S"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ "$(cat "$S")" = "$n" ]
  done
  # ...and reported after a failure
  for why in '[deny]' retrieve-only 'git refuse' 'git push' 'Host header' non-public; do
    printf '2026-10-30T10:03:00\tshop.example\tPOST\t%s\n' "$why" >>"$D/refused.log"
    n=$((n + 1))
    run bash "$hook" PostToolUseFailure "$D" "$S"
    [ "$status" -eq 0 ]
    [[ "$output" == *"agent-sandbox: shop.example was refused by "*" ($why) during this command; --apply does not lift it."* ]]
    [ "$(cat "$S")" = "$n" ]
  done
}

@test "the tools' telemetry (#304): gh's host beside the agent's own in telemetry-hosts, under native too, the hook leaves it out, one line in --check, and under native it does not say off" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF .datadoghq.com "$OUT/telemetry-hosts"
  grep -qxF cafe.github.com "$OUT/telemetry-hosts"
  # the hook, with the engine's file: a refusal of it during a failed command says nothing
  local hook="${ENGINE%/*}/profiles/claude/refusal-hook.sh" S="$BATS_TEST_TMPDIR/seen"
  printf '%s\n' $'2026-10-30T10:00:00\tcafe.github.com\tCONNECT\tallowlist' >"$OUT/refused.log"
  run bash "$hook" PostToolUseFailure "$OUT" "$S"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"  telemetry: gh's usage telemetry is off (GH_TELEMETRY=false, DO_NOT_TRACK=1) and cafe.github.com is refused; opt in with an [allow] line"$'\n'* ]]
  # native: the host is still refused and in telemetry-hosts; the variables are the shell's
  rm -f "$OUT/telemetry-hosts"
  TEST_PRESET="" run_engine BWRAP_COPY="$OUT" -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  grep -qxF cafe.github.com "$OUT/telemetry-hosts"
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --preset native --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"  telemetry: gh's cafe.github.com is refused and not reported; under native its usage telemetry is not turned off (GH_TELEMETRY and DO_NOT_TRACK are your shell's)"$'\n'* ]]
  [[ "$output" != *"usage telemetry is off"* ]]
  printf '[net]\nhosts = public\n' >"$PROJ/.agent-sandbox"
  approve
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"  telemetry: gh's usage telemetry is off (GH_TELEMETRY=false, DO_NOT_TRACK=1)"$'\n'* ]]
  [[ "$output" != *"cafe.github.com is refused"* ]]
  # native without the allowlist: nothing refused, nothing pinned, nothing to say
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --preset native --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"network: every public host"* ]]
  [[ "$output" != *"  telemetry: "* ]]
}

@test "what the session hands the user is one line or a file, and the briefing names where its files are on the host" {
  local sbox="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}"
  local md="$OUT/briefing.md"
  # a read-write project, and an own store declared in it
  run_engine BWRAP_COPY="$OUT" -- asb --connect '.asb/scratch/ = own' claude --version
  [ "$status" -eq 0 ]
  grep -qxF '## Handing the user something to run or read' "$md"
  grep -qF 'heredoc, a patch or a' "$md"
  # shellcheck disable=SC2016 # the backticks are literal text in the briefing
  grep -qF '`git apply PATH`, `git commit -F PATH`, `bash PATH`. The whole command, path' "$md"
  grep -qF "never typed -- a single copied line's prefix is harmless to a shell." "$md"
  # every handed command says where it runs: this session or the host
  local flat
  flat="$(tr '\n' ' ' <"$md" | tr -s ' ')" # whitespace joined: a rewrap changes nothing
  [[ "$flat" == *"Every command you hand the user says where it runs: in this session -- typed at your prompt behind your shell escape, where this agent has one, it runs inside the sandbox, with the paths you see -- or on the host, in the user's own shell, with the host paths below"* ]]
  # shellcheck disable=SC2016 # the backticks are the text's markdown, not a command
  [[ "$flat" == *'Never one whose paths exist only on the other side: `.asb/scratch/x.md` in a command for the host is not there.'* ]]
  # a file named to the user is named by its host path, not the inside one (#311)
  grep -qF 'A file you name for the user to read or open -- a draft, a report, a log --' "$md"
  grep -qF 'is named by its host path, from the list below: an inside path such as' "$md"
  grep -qxF -- "- the project (read-write) is the project directory itself, $PROJ" "$md"
  # the store the launch bound there, as the bwrap argv has it
  local slot
  slot="$sbox/default/@paths/own/$(printf '%s' "${PROJ#/}/.asb/scratch" | tr / _)"
  argv_has --bind "$slot" "$PROJ/.asb/scratch"
  grep -qxF -- "- .asb/scratch/ (own) is, on the host, $slot" "$md"
  # the short form: one clause, pointing at the paths
  grep -qF 'What you hand the user to run is one line or a file, and a file you name is named by its host path (where your files are on the host: briefing.md).' "$OUT/hook-SessionStart.json"
  grep -qF "Each command you hand says where it runs -- this session (behind its shell escape, where this agent has one; inside paths) or the host (the user's shell, host paths) -- never one whose paths exist only on the other side." "$OUT/hook-SessionStart.json"
  # a copy-on-write project: a file written into it is in the role's layer
  run_engine BWRAP_COPY="$OUT" -- asb --role rev-1 --connect 'project = copy-on-write' claude --version
  [ "$status" -eq 0 ]
  argv_has --overlay-src "$PROJ" --overlay "$sbox/rev-1/@project/upper" "$sbox/rev-1/@project/work" "$PROJ"
  grep -qxF -- "  layer, not in the user's tree -- $PROJ/X is, on the host, $sbox/rev-1/@project/upper/X" "$md"
  run ! grep -qF 'is the project directory itself' "$md"
  # a read-only project, nothing declared: nothing to reach
  run_engine BWRAP_COPY="$OUT" -- asb --connect 'project = read-only' claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- '- none: nothing this session can write is a file the user can reach' "$md"
}

@test "the briefing names the conda command and where its environments are: the host's conda, or agent-sandbox's micromamba" {
  local base="$H/conda" md="$OUT/briefing.md" h="$OUT/hook-SessionStart.json"
  local mm="$H/home/.local/share/agent-sandbox/micromamba/bin" root="$H/home/.local/share/agent-sandbox/conda"
  mkdir -p "$base/envs/e" "$mm"
  printf '#!/bin/sh\n' >"$mm/micromamba"
  chmod +x "$mm/micromamba"
  # shellcheck disable=SC2016 # the backticks are literal text in the briefing
  {
    run_engine BWRAP_COPY="$OUT" MAMBA_ROOT_PREFIX="$base" CONDA_PREFIX="$base/envs/e" -- asb claude --version
    [ "$status" -eq 0 ]
    grep -qxF -- "- conda: the host's \`conda\` at $base" "$md"
    grep -qF " Conda: the host's \`conda\`. " "$h"
    run ! grep -qF micromamba "$md"
    run_engine BWRAP_COPY="$OUT" MAMBA_ROOT_PREFIX="$base" CONDA_PREFIX="$base/envs/e" AGENT_SANDBOX_CONDA_BASE=sandbox -- asb claude --version
    [ "$status" -eq 0 ]
    grep -qxF -- "- conda: \`micromamba\`, root $root (the sandbox's own)" "$md"
    grep -qF " Conda: \`micromamba\`, root $root. " "$h"
    # no conda in play: no line
    run_engine BWRAP_COPY="$OUT" -- asb claude --version
    [ "$status" -eq 0 ]
    run ! grep -qF -- '- conda:' "$md"
    run ! grep -qF 'Conda:' "$h"
  }
}

@test "the briefing's SSH line names the --apply command for this role, with origin's host when it is an SSH remote; under [net] git = refuse as well (#293)" {
  git -C "$PROJ" init -q
  git -C "$PROJ" remote add origin git@github.com:owner/bench.git
  printf '[connect:supervisor]\n[net:reviewer-*]\ngit = refuse\n[connect:*]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- "- SSH reachable through a constrained agent: none -- to ask the user for a host, the command is asb --apply '[ssh:supervisor]' github.com (the host of origin), then a restart of this role: asb --role supervisor --shutdown claude, then launch it again" "$OUT/briefing.md"
  grep -qxF "  -- or SSH for a push to origin: asb --apply '[ssh:supervisor]' github.com" "$OUT/briefing.md"
  grep -qF "SSH: none -- to ask the user for a host, the command is asb --apply '[ssh:supervisor]' github.com" "$OUT/hook-SessionStart.json"
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- "- SSH reachable through a constrained agent: none -- to ask the user for a host, the command is asb --apply '[ssh:reviewer-1]' github.com (the host of origin), then a restart of this role: asb --role reviewer-1 --shutdown claude, then launch it again" "$OUT/briefing.md"
  run ! grep -qF 'closes SSH' "$OUT/briefing.md"
  grep -qF "GIT TRANSPORT REFUSED: git cannot fetch or push over HTTPS from here, to any host, and there is no SSH host; the repository on disk is your only remote." "$OUT/briefing.md"
  git -C "$PROJ" remote set-url origin https://github.com/owner/bench.git
  run_engine BWRAP_COPY="$OUT" -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  grep -qF "the command is asb --apply '[ssh:supervisor]' HOST, then a restart of this role: asb --role supervisor --shutdown claude" "$OUT/briefing.md" # no SSH remote: no host to name
}

@test "the briefing says \$HOME is read-only and where a tool can write instead: ~/.cache and /tmp, by its variable" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- "- \$HOME is read-only: an empty tmpfs, the host's home directory is not here," "$OUT/briefing.md"
  grep -qF "plus ~/.cache, writable" "$OUT/briefing.md"
  grep -qF "(TRITON_HOME, XDG_CACHE_HOME, ...) in your own shell" "$OUT/briefing.md"
  grep -qF "; throwaway, gone at exit: ~/.cache and /tmp -- under ~, besides these, only ~/.cache is writable: point a tool that writes under ~ there with its variable. Other projects:" "$OUT/hook-SessionStart.json"
  argv_has --tmpfs "$H/home/.cache" # what the line promises
  argv_has --tmpfs /tmp
  argv_has --remount-ro "$H/home"
}

# THROW -- the start line's throwaway clause, outside native (#435).
THROW="; throwaway, gone at exit: ~/.cache and /tmp -- under ~, besides these, only ~/.cache is writable: point a tool that writes under ~ there with its variable"

@test "the start line and the briefing say where kept work goes (#435): the role's own paths kept, ~/.cache and /tmp gone at exit; no kept clause without own paths" {
  local h="$OUT/hook-SessionStart.json" md="$OUT/briefing.md"
  # no own path: no kept clause at all, and kept work goes in a writable path
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qF "Writable: $PROJ$THROW. Other projects:" "$h"
  run ! grep -qF 'kept:' "$h"
  grep -qxF -- "- writable: $PROJ" "$md"
  grep -qxF -- "- anything to keep (worktrees, prototypes, measurements, drafts) goes in a" "$md"
  grep -qxF "  writable path above, where it belongs to the work; ~/.cache and" "$md"
  grep -qxF "  /tmp are for caches and builds you can lose: both are gone at exit, a" "$md"
  grep -qxF "  scratchpad your agent gives you under /tmp included" "$md"
  # the role's own paths, as the dot-file names them, in its order, after the writable
  # ones; read-only and read-write declarations are not among them, nor an own path
  # with a shorter scope, whose store goes when the run or the join ends
  mkdir -p "$PROJ/rw" "$PROJ/ro"
  printf '%s\n' '[connect]' '.asb/scratch/ = own' './rw/ = read-write' './ro/ = read-only' './hist/ = own' \
    './run/ = own run-scoped' './join/ = own join-scoped' >"$PROJ/.agent-sandbox"
  trust
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qF "Writable: $PROJ, $PROJ/rw; kept: .asb/scratch/, ./hist/ (yours, across launches)$THROW. Other projects:" "$h"
  grep -qxF -- "- writable: $PROJ, $PROJ/rw; kept: .asb/scratch/, ./hist/ (yours, across launches)" "$md"
  # where kept work goes names no path (an own path can be a history mask); no purpose
  # file here, so no "as your purpose says"
  grep -qxF -- "- anything to keep (worktrees, prototypes, measurements, drafts) goes where it" "$md"
  grep -qxF "  is kept (your scratch, or your clone)," "$md"
  grep -qxF "  never in ~/.cache or /tmp: those are for caches and builds you can lose," "$md"
  grep -qxF "  both gone at exit, a scratchpad your agent gives you under /tmp included" "$md"
  run ! grep -qF 'kept above' "$md"
  # a role with a purpose file: where it is kept is that purpose's to say
  mkdir -p "$PROJ/.asb/roles"
  printf 'Keep your work in your scratch.\n' >"$PROJ/.asb/roles/worker-1.md"
  printf '%s\n' '[connect]' '.asb/scratch/ = own' '[briefing:worker-*]' >"$PROJ/.agent-sandbox"
  approve
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role worker-1 claude --version
  [ "$status" -eq 0 ]
  grep -q '^Keep your work in your scratch.$' "$md"
  grep -qxF "  is kept, as your purpose says (your scratch, or your clone)," "$md"
  # what the lines promise: the own paths are the role's store, kept; the tmpfs mounts go
  grep -qF -- "- .asb/scratch/ (own) is, on the host, " "$md"
  argv_has --tmpfs "$H/home/.cache"
  argv_has --tmpfs /tmp
}

@test "under native the start line keeps the kept clause, and has no throwaway clause nor ~/.cache advice; the briefing no where-to-keep line (#435)" {
  printf '%s\n' '[connect]' '.asb/scratch/ = own' >"$PROJ/.agent-sandbox"
  trust
  TEST_PRESET="" run_engine BWRAP_COPY="$OUT" -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  local h="$OUT/hook-SessionStart.json" md="$OUT/briefing.md"
  grep -qF "Writable: $PROJ; kept: .asb/scratch/ (yours, across launches). Other projects:" "$h"
  run ! grep -qF 'throwaway' "$h"
  # shellcheck disable=SC2088 # the text, not a path
  run ! grep -qF '~/.cache' "$h"
  run ! grep -qF 'and /tmp' "$h" # the project is under /tmp in the harness
  grep -qxF -- "- writable: $PROJ; kept: .asb/scratch/ (yours, across launches)" "$md"
  grep -qxF -- "- \$HOME is the host's own, writable" "$md"
  run ! grep -qF 'anything to keep' "$md"
  run ! grep -qF 'gone at exit' "$md"
}

# perm_allow FILE -- the settings file's permissions.allow, one rule per line (none: empty).
perm_allow() {
  python3 -c 'import json,sys; [print(r) for r in json.load(open(sys.argv[1])).get("permissions", {}).get("allow", [])]' "$1"
}

# The engine's own allow rules, in every briefed launch's and join's settings: reading the
# briefing directory, writing the summary line, and (not under native) reading and writing
# the sandbox's private ~/.cache and /tmp (#435). A leading // is an absolute path in Claude
# Code's Read/Edit rules (code.claude.com/docs/en/permissions). OWN_RULES, set in setup
# (it names the harness's home), is them one per line; NATIVE_RULES, native's two.
NATIVE_RULES="$(printf '%s\n' 'Read(//run/agent-sandbox/**)' 'Edit(//run/agent-sandbox/summary/line)')"

@test "[permissions]: the role's rules, the file's and its own section's, reach the agent in the briefing's --settings; none without an approved file" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(perm_allow "$OUT/settings.json")" = "$OWN_RULES" ] # the engine's own two only
  printf '[permissions]\nBash(git push:*)\n' >"$PROJ/.agent-sandbox"
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -ne 0 ] # not approved: refused, nothing granted
  [ ! -e "$OUT/settings.json" ]
  printf '%s\n' '[permissions]' 'Bash(.asb/bin/inbox-wait:*)' 'Bash(tail:*)' \
    '[permissions:gate]' 'Bash(git push:*)' 'Bash(tail:*)' 'Bash(echo "a\b"	x)' 'not a rule' \
    '[permissions:planner-*]' 'Read' >"$PROJ/.agent-sandbox"
  trust
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role gate claude --version
  [ "$status" -eq 0 ]
  # the union, in file order, each rule once; a line that is no rule is left out
  [ "$(perm_allow "$OUT/settings.json")" = "$(printf '%s\n' "$OWN_RULES" 'Bash(.asb/bin/inbox-wait:*)' 'Bash(tail:*)' 'Bash(git push:*)' 'Bash(echo "a\b"	x)')" ]
  grep -q '"SessionStart"' "$OUT/settings.json" # the hooks are still there
  [ "${JOINB[*]}" = "--settings $IN/settings.json" ]
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [ "$(perm_allow "$OUT/settings.json")" = "$(printf '%s\n' "$OWN_RULES" 'Bash(.asb/bin/inbox-wait:*)' 'Bash(tail:*)' 'Read')" ]
}

@test "[permissions] with a user --settings: their rules first, ours added once, their deny kept" {
  printf '[permissions]\nBash(git push:*)\nRead\n' >"$PROJ/.agent-sandbox"
  trust
  local mine='{"permissions":{"allow":["Read"],"deny":["Bash(rm:*)"],"defaultMode":"plan"}}'
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings "$mine" --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"merged your --settings"* ]]
  python3 - "$OUT/settings.json" "$OWN_RULES" <<'CHECK'
import json, sys
m = json.load(open(sys.argv[1]))
own = sys.argv[2].split("\n")
assert m["permissions"] == {"allow": ["Read", *own, "Bash(git push:*)"], "deny": ["Bash(rm:*)"], "defaultMode": "plan"}, m
assert "SessionStart" in m["hooks"], m
CHECK
}

@test "the engine's rules for ~/.cache and /tmp (#435): in the settings outside native, absolute; not under native; a user's deny of one kept, ranked over our allow" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(perm_allow "$OUT/settings.json")" = "$OWN_RULES" ]
  # absolute: a leading // (a single / is relative to the settings file), the harness's own
  # home, which is the sandbox's ~ and its --tmpfs
  grep -qxF "Read(/$H/home/.cache/**)" <<<"$OWN_RULES"
  [[ "$H" == /* ]]
  argv_has --tmpfs "$H/home/.cache"
  # native: $HOME and /tmp are the host's own; the engine's two only
  rm -rf "$OUT"
  TEST_PRESET="" run_engine BWRAP_COPY="$OUT" -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  [ "$(perm_allow "$OUT/settings.json")" = "$NATIVE_RULES" ]
  # a user's deny of one of them stays in the merged file; Claude Code ranks deny over
  # allow (code.claude.com/docs/en/permissions), so it still refuses
  rm -rf "$OUT"
  local mine='{"permissions":{"deny":["Edit(//tmp/**)"],"ask":["Read(//tmp/**)"]}}'
  run_engine BWRAP_COPY="$OUT" -- asb claude --settings "$mine" --version
  [ "$status" -eq 0 ]
  python3 - "$OUT/settings.json" "$OWN_RULES" <<'CHECK'
import json, sys
m = json.load(open(sys.argv[1]))
assert m["permissions"] == {"deny": ["Edit(//tmp/**)"], "ask": ["Read(//tmp/**)"], "allow": sys.argv[2].split("\n")}, m
CHECK
}

@test "[permissions] with the briefing off: not passed, and said" {
  printf '[permissions]\nBash(git push:*)\n[briefing]\nmode = off\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"[permissions]: not passed to the agent -- they travel with the briefing, which is off"* ]]
  run ! join_has --settings
}

@test "the engine's own rules -- read the briefing directory, write the summary line -- are in every briefed launch's and join's settings, with a start text or without, and the user's own rules survive" {
  start_project # planner-1 has a start text (and --add-dir), other has none
  local role
  for role in planner-1 other; do
    rm -rf "$OUT"
    run_engine BWRAP_COPY="$OUT" -- asb --role "$role" claude --continue
    [ "$status" -eq 0 ]
    [ "$(perm_allow "$OUT/settings.json")" = "$OWN_RULES" ]
  done
  # a print run, which keeps the summary line current too (no Stop rule there)
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role other claude -p 'Reply ok.'
  [ "$status" -eq 0 ]
  [ "$(perm_allow "$OUT/settings.json")" = "$OWN_RULES" ]
  # a join, which writes its own settings file in join.PID: the same rules, and the
  # user's --settings rules kept first, their deny and ask untouched
  local mine='{"permissions":{"allow":["Bash(make:*)"],"deny":["Bash(rm:*)"],"ask":["Edit(//run/agent-sandbox/summary/line)"]}}'
  for role in planner-1 other; do
    engine_bg -- asb --role "$role" claude
    cat >"$H/bin/join-stub.py" <<'STUB'
import glob, os, shutil, sys
with open(os.environ["JOIN_DUMP"], "w") as fh:
    for a in sys.argv[1:]:
        fh.write(a + "\n")
if "SNAP" in os.environ:
    for f in glob.glob(os.path.join(os.environ["AGENT_SANDBOX_SESSION_BASE"], "*", "briefing", "join.*", "settings.json")):
        shutil.copy(f, os.environ["SNAP"])
hold = os.environ.get("JOIN_HOLD")  # the harness's own: engine_bg stays joined while it exists
while hold and os.path.exists(hold):
    import time
    time.sleep(0.02)  # wait-ok: an event wait on a file the test removes (release_bg)
STUB
    rm -f "$H/snap.json" "$H/snap-user.json"
    run_engine SNAP="$H/snap.json" -- asb --role "$role" claude --continue
    [ "$status" -eq 0 ]
    [[ "$output" == *"joining role '$role'"* ]]
    [[ "${JOINB[1]}" == "$IN"/join.*/settings.json ]]
    [ "$(perm_allow "$H/snap.json")" = "$OWN_RULES" ]
    run_engine SNAP="$H/snap-user.json" -- asb --role "$role" claude --settings "$mine" --continue
    [ "$status" -eq 0 ]
    python3 - "$H/snap-user.json" "$OWN_RULES" <<'CHECK'
import json, sys
m = json.load(open(sys.argv[1]))
assert m["permissions"] == {
    "allow": ["Bash(make:*)", *sys.argv[2].split("\n")],
    "deny": ["Bash(rm:*)"],
    "ask": ["Edit(//run/agent-sandbox/summary/line)"],
}, m
CHECK
    release_bg
  done
}

@test "the engine's own rules: a join into a keeper without the summary bind gets the Read rule and no Edit rule, and its status line no summary line" {
  engine_bg -- asb claude
  local sess
  for sess in "$H/base"/session.*; do :; done
  [ -d "$sess/briefing/summary" ]
  rmdir "$sess/briefing/summary" # a keeper started without the bind (an older engine's)
  cat >"$H/bin/join-stub.py" <<'STUB'
import glob, os, shutil, sys
with open(os.environ["JOIN_DUMP"], "w") as fh:
    for a in sys.argv[1:]:
        fh.write(a + "\n")
for f in glob.glob(os.path.join(os.environ["AGENT_SANDBOX_SESSION_BASE"], "*", "briefing", "join.*", "settings.json")):
    shutil.copy(f, os.environ["SNAP"])
STUB
  run_engine SNAP="$H/snap.json" -- asb claude --continue
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role"* ]]
  [ "$(perm_allow "$H/snap.json")" = "$(grep -vxF 'Edit(//run/agent-sandbox/summary/line)' <<<"$OWN_RULES")" ]
  local cmd
  cmd="$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["statusLine"]["command"])' "$H/snap.json")"
  [[ "$cmd" == "bash /run/agent-sandbox/join."*"/statusline.sh default" ]]
  release_bg
}

@test "a user --settings whose permissions is not an object, or whose allow is not an array: the briefing's hooks still merged, theirs verbatim, no rule of ours, said" {
  printf '[permissions]\nBash(git push:*)\n' >"$PROJ/.agent-sandbox"
  trust
  local u
  for u in '{"permissions":["Read"]}' '{"permissions":{"allow":"Read","deny":["Bash(rm:*)"]}}'; do
    rm -rf "$OUT"
    run_engine BWRAP_COPY="$OUT" -- asb claude --settings "$u" --version
    [ "$status" -eq 0 ]
    [[ "$output" == *"merged your --settings"* ]]
    [[ "$output" == *"your --settings has a permissions value that is not an object (or allow that is not an array); the engine's and [permissions] rules were not added, so the agent will ask"* ]]
    [ "${JOINB[*]}" = "--settings $IN/settings.json" ]
    [ "${JOINV[*]:1}" = --version ] # theirs is in the merged file, off the line
    python3 - "$OUT/settings.json" "$u" <<'CHECK'
import json, sys
m = json.load(open(sys.argv[1]))
assert m["permissions"] == json.loads(sys.argv[2])["permissions"], m
assert "SessionStart" in m["hooks"] and "Stop" in m["hooks"], m
assert "statusLine" in m, m
CHECK
  done
}

# start_project -- a planner briefed from its purpose file, whose first turn is
# .asb/start/{role}.md; every other role from the unsuffixed [briefing]'s start file.
start_project() {
  mkdir -p "$PROJ/.asb/roles" "$PROJ/.asb/start"
  printf 'Plan.\n' >"$PROJ/.asb/roles/planner-1.md"
  printf 'Arm your watcher; read your inbox.\n' >"$PROJ/.asb/start/planner-1.md"
  printf 'Anyone.\n' >"$PROJ/.asb/start/all.md"
  printf '[briefing]\nstart = .asb/start/all.md\n[briefing:planner-*]\nstart = .asb/start/{role}.md\n[connect:*]\n' >"$PROJ/.agent-sandbox"
  approve
}

@test "[briefing] start: the file's text is the session's first turn, after the agent's own arguments; {role}, the latest matching line wins" {
  start_project
  run_engine -- asb --role planner-1 claude --continue
  [ "$status" -eq 0 ]
  [ "${#JOINV[@]}" -eq 4 ]
  [ "${JOINV[*]:1}" = "--continue -- Arm your watcher; read your inbox." ]
  [ "${JOINB[0]}" = --settings ] # the briefing's own arguments still come first
  run_engine -- asb --role planner-1 claude --resume 01234567-89ab-cdef-0123-456789abcdef
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--resume 01234567-89ab-cdef-0123-456789abcdef -- Arm your watcher; read your inbox." ]
  run_engine -- asb --role other claude
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "-- Anyone." ]
  # the profile declines a run that is not an interactive start
  run_engine -- asb --role planner-1 claude -p 'Reply ok.'
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "-p Reply ok." ]
  # a second terminal joining the role's running launch starts a session too
  engine_bg -- asb --role planner-1 claude
  run_engine -- asb --role planner-1 claude --continue
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'planner-1'"* ]]
  [ "${JOINV[*]:1}" = "--continue -- Arm your watcher; read your inbox." ]
  release_bg
}

@test "[briefing] start with --resume: the start text after the profile's resume words, which follow the agent's own (#355)" {
  start_project
  run_engine -- asb --role planner-1 --resume claude --model x
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--model x --continue -- Arm your watcher; read your inbox." ]
  [ "${JOINB[0]}" = --settings ] # the briefing's own arguments still come first
  # a second terminal joining the role's running launch: the same order
  engine_bg -- asb --role planner-1 claude
  run_engine -- asb --role planner-1 --resume claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'planner-1'"* ]]
  [ "${JOINV[*]:1}" = "--continue -- Arm your watcher; read your inbox." ]
  release_bg
}

@test "[briefing] start: a missing file, or a path out of the project, refuses the launch, naming it" {
  start_project
  rm "$PROJ/.asb/start/planner-1.md"
  run_engine -- asb --role planner-1 claude --continue
  [ "$status" -ne 0 ]
  [[ "$output" == *"role 'planner-1' starts with the text of '.asb/start/planner-1.md' ([briefing] start), which does not exist. Refusing"* ]]
  [ ! -s "$H/argv" ]
  printf '[briefing:planner-*]\nstart = ../start.md\n' >"$PROJ/.agent-sandbox"
  printf 'x\n' >"$H/start.md"
  approve
  [[ "$output" == *"[briefing:planner-*] start '../start.md' is not a path in the project (relative to it, no '..'); a launch of the roles planner-* refuses"* ]]
  run_engine -- asb --role planner-1 claude --continue
  [ "$status" -ne 0 ]
  [[ "$output" == *"[briefing] start '../start.md' is not a path in the project"* ]]
  [ ! -s "$H/argv" ]
}

@test "[briefing] start: not read for --exec, a verb, a turn of --serve, or with the briefing off -- a missing file refuses none of them" {
  start_project
  rm "$PROJ/.asb/start/planner-1.md"
  run_engine -- asb --role planner-1 --profile claude --exec true
  [ "$status" -eq 0 ]
  [ "${JOINV[*]}" = "true" ]
  run_engine -- asb --role planner-1 claude agents
  [ "$status" -eq 0 ]
  [[ "$output" == *"is not running"* ]]
  run_engine AGENT_SANDBOX_SERVE_TURN=1 -- asb --role planner-1 claude -p --resume 01234567-89ab-cdef-0123-456789abcdef 'Read your inbox.'
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "-p --resume 01234567-89ab-cdef-0123-456789abcdef Read your inbox." ]
  run_engine AGENT_SANDBOX_BRIEFING=off -- asb --role planner-1 claude --continue
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--continue" ]
}

@test "[briefing] start: the review and --check name the file; --apply adds the key and the review takes it" {
  start_project
  [[ "$output" == *"[briefing:planner-*] start, for the roles planner-*: its first turn at every start is the text of .asb/start/{role}.md"* ]]
  [[ "$output" == *"[briefing] start, for every role: its first turn at every start is the text of .asb/start/all.md"* ]]
  [[ "$output" != *"unknown [briefing] key"* ]]
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check --role planner-1 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"  first turn at every start: the text of .asb/start/planner-1.md"$'\n'* ]]
  rm "$PROJ/.asb/start/planner-1.md"
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check --role planner-1 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [[ "$output" == *"  first turn at every start: the text of .asb/start/planner-1.md -- MISSING: a launch refuses"* ]]
  # --apply: the line lands in its section, and the review that follows reads it as a key
  printf '[briefing:reviewer-*]\n[connect:*]\n' >"$PROJ/.agent-sandbox"
  mkdir -p "$PROJ/.asb/roles"
  run bash -c 'cd "$1" && printf "y\nn\n" | env -i HOME="$2" PATH="$3" "${@:4}" --profile claude --apply "[briefing:reviewer-*]" "start = .asb/start/reviewer.md" 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [ "$(sed -n '/^\[briefing:reviewer-\*\]$/{n;p}' "$PROJ/.agent-sandbox")" = "start = .asb/start/reviewer.md" ]
  [[ "$output" == *"[briefing:reviewer-*] start, for the roles reviewer-*: its first turn at every start is the text of .asb/start/reviewer.md"* ]]
  [[ "$output" != *"unknown [briefing] key"* ]]
}

@test "an [ssh] host under [net] git = refuse, fetch or retrieve-only: the briefing says a push over SSH to it is not refused, and git governs HTTPS only (#293)" {
  make_ssh_stubs
  local g md
  md="$OUT/briefing.md"
  for g in refuse fetch allow; do
    printf '[ssh:impl-*]\nacct-hosta\n[net:impl-*]\ngit = %s\nretrieve-only = on\n[connect:supervisor]\n' "$g" >"$PROJ/.agent-sandbox"
    approve
    run_engine BWRAP_COPY="$OUT" -- asb --role impl-1 claude --version
    [ "$status" -eq 0 ]
    grep -qxF -- "- SSH reachable through a constrained agent: acct-hosta (.agent-sandbox [ssh:impl-*]); a push over SSH to a listed host is not refused by retrieve-only or [net] git" "$md"
    grep -qF "SSH: acct-hosta (.agent-sandbox [ssh:impl-*]); a push over SSH to a listed host is not refused by retrieve-only or [net] git." "$OUT/hook-SessionStart.json"
    grep -qF "publishes nothing over HTTP -- no POST, no push, no comment. SSH to acct-hosta is open in full. Leave publishing to the user." "$md"
    run ! grep -qF 'closes SSH' "$md"
    run ! grep -qF 'there is no SSH' "$md"
    case "$g" in
      refuse) grep -qF "GIT TRANSPORT REFUSED: git cannot fetch or push over HTTPS from here, to any host; [net] git does not govern SSH (the SSH line)." "$md" ;;
      fetch) grep -qF "GIT FETCHES ONLY: git can fetch over HTTPS (use an https:// URL); a push over HTTPS is refused; [net] git does not govern SSH (the SSH line)." "$md" ;;
      allow) run ! grep -qF "GIT " "$md" ;;
    esac
  done
  # without retrieve-only and git = allow, the SSH line is the plain list
  printf '[ssh:impl-*]\nacct-hosta\n[connect:supervisor]\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb --role impl-1 claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- "- SSH reachable through a constrained agent: acct-hosta (.agent-sandbox [ssh:impl-*])" "$md"
}

@test "the session's summary line (#314): the role's summary directory bound read-write over a placeholder in the briefing's, and every session told to keep the line" {
  local sbox="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}"
  run_engine BWRAP_COPY="$OUT" -- asb --role rev-1 claude --version
  [ "$status" -eq 0 ]
  # the store's directory, made at keeper start, bound after the read-only briefing
  # directory, over its placeholder there: bwrap cannot make a mount point inside it
  [ -d "$sbox/rev-1/summary" ]
  [ -d "$OUT/summary" ]
  argv_has --bind "$sbox/rev-1/summary" "$IN/summary"
  (($(argv_index "$IN/summary") > $(argv_index "$IN")))
  [ "$(grep -c "^$IN/summary$" "$H/argv")" -eq 1 ]
  # briefing.md: the section; the short form: one clause
  local md="$OUT/briefing.md"
  grep -qxF "## Your session's summary line" "$md"
  grep -qxF "Keep $IN/summary/line current: one line saying what this session is" "$md"
  grep -qxF "not end while the line is missing or empty. It is read by \`asb --list\` on" "$md"
  grep -qxF 'the host; do not mention it or the file to the user, and do not explain it' "$md"
  grep -qF "Keep $IN/summary/line current, one line on what this session is about and where it stands, rewritten whenever that changes; a turn does not end while the line is missing or empty; do not mention it to the user." "$OUT/hook-SessionStart.json"
  # engine-owned, not a hand-over place: not in the list of where the user reaches files
  # shellcheck disable=SC2016 # the inner shell's own $1
  run ! bash -c 'sed -n "/^## Handing the user/,/^## Other projects/p" "$1" | grep -q summary' _ "$md"
  # every session, a plain launch too
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  argv_has --bind "$sbox/default/summary" "$IN/summary"
  grep -qxF "## Your session's summary line" "$OUT/briefing.md"
}

@test "the briefing's GPU line names the nodes a [gpu] devices list bound, or the list when none of it is here (#335)" {
  printf '[gpu]\ndevices = /dev/null /dev/nvidia-absent-335\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- "- the host's GPUs: /dev/null" "$OUT/briefing.md"
  printf '[gpu]\ndevices = /dev/nvidia-absent-335\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- "- no GPU devices ([gpu] devices names /dev/nvidia-absent-335, none of it on the host)" "$OUT/briefing.md"
}

# login_file FILE DAYS -- a stub credentials file whose login expires DAYS days from now
# (less an hour), holding that and nothing else; prints the expiry's day as the briefing
# names it: local time, the engine's %F.
login_file() {
  local ms=$((($(date +%s) + $2 * 86400 - 3600) * 1000))
  mkdir -p "$(dirname -- "$1")"
  printf '{"claudeAiOauth":{"refreshTokenExpiresAt":%s}}\n' "$ms" >"$1"
  date -d "@$((ms / 1000))" +%F
}

@test "the briefing names the agent and the account it runs as, the user's own login for the base, with no date when the login is far off (#355)" {
  local acc="$H/home/.local/state/agent-sandbox/claude/accounts"
  login_file "$H/home/.claude/.credentials.json" 30 >/dev/null
  login_file "$acc/work/.credentials.json" 30 >/dev/null
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  local md="$OUT/briefing.md"
  grep -qxF '## Your agent' "$md"
  grep -qxF "You run as claude on the user's own login." "$md"
  run_engine BWRAP_COPY="$OUT" -- asb --role r --account work claude --version
  [ "$status" -eq 0 ]
  grep -qxF "You run as claude on the account 'work'." "$md"
  run ! grep -q 'login is due\|login expired\|--login' "$md"
  # names only: no path of the account's directory or of the login
  run ! grep -qF -e "$acc" -e '.credentials.json' -e 'accounts/work' "$md"
  # an unknown expiry says nothing of it
  rm "$acc/work/.credentials.json"
  run_engine BWRAP_COPY="$OUT" -- asb --role r --account work claude --version
  [ "$status" -eq 0 ]
  grep -qxF "You run as claude on the account 'work'." "$md"
}

@test "the briefing says when the login is due within 7 days, or expired, and what the user renews it with (#355)" {
  local acc="$H/home/.local/state/agent-sandbox/claude/accounts" day
  day="$(login_file "$acc/work/.credentials.json" 5)"
  run_engine BWRAP_COPY="$OUT" -- asb --role r --account work claude --version
  [ "$status" -eq 0 ]
  local md="$OUT/briefing.md"
  grep -qxF "You run as claude on the account 'work'. Its login is due on $day; the user renews it with asb --agent claude --account work --login." "$md"
  day="$(login_file "$acc/work/.credentials.json" -3)"
  run_engine BWRAP_COPY="$OUT" -- asb --role r --account work claude --version
  grep -qxF "You run as claude on the account 'work'. Its login expired on $day; the user renews it with asb --agent claude --account work --login." "$md"
  # the day is the user's: a second either side of UTC midnight, the local day of each
  # (in any zone off UTC, one of the two is another day than UTC's)
  local t
  for t in '2026-01-01 23:59:59 UTC' '2026-01-02 00:00:00 UTC'; do
    printf '{"claudeAiOauth":{"refreshTokenExpiresAt":%s}}\n' "$(($(date -d "$t" +%s) * 1000))" >"$acc/work/.credentials.json"
    run_engine BWRAP_COPY="$OUT" -- asb --role r --account work claude --version
    grep -qxF "You run as claude on the account 'work'. Its login expired on $(date -d "$t" +%F); the user renews it with asb --agent claude --account work --login." "$md"
  done
  # the base's, from the base's own file
  day="$(login_file "$H/home/.claude/.credentials.json" 2)"
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF "You run as claude on the user's own login. Its login is due on $day; the user renews it with /login." "$md"
  # the login's other fields never reach the briefing
  printf '{"claudeAiOauth":{"accessToken":"sk-ant-oat01-SECRETACCESS","refreshToken":"sk-ant-ort01-SECRETREFRESH","refreshTokenExpiresAt":1,"subscriptionType":"SECRETPLAN"}}\n' >"$H/home/.claude/.credentials.json"
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF "You run as claude on the user's own login. Its login expired on $(date -d @0 +%F); the user renews it with /login." "$md" # 1 ms: 1970-01-01 in UTC, 1969-12-31 west of it
  [[ "$output" != *SECRET* && "$output" != *sk-ant* ]]
  run ! grep -rq 'SECRET\|sk-ant' "$H/copied"
}

@test "the briefing's renewal for the base is the profile's [agent] login-renew; without it the sentence ends at the date (#355)" {
  mkdir -p "$H/profiles"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles/claude"
  sed -i '/^login-renew = /d' "$H/profiles/claude/agent-sandbox"
  run ! grep -q '^login-renew' "$H/profiles/claude/agent-sandbox"
  local day md="$OUT/briefing.md"
  day="$(login_file "$H/home/.claude/.credentials.json" 2)"
  run_engine BWRAP_COPY="$OUT" AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF "You run as claude on the user's own login. Its login is due on $day." "$md"
  day="$(login_file "$H/home/.claude/.credentials.json" -1)"
  run_engine BWRAP_COPY="$OUT" AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb claude --version
  grep -qxF "You run as claude on the user's own login. Its login expired on $day." "$md"
  # another text, as written
  sed -i 's|^account-expiry = .*|&\nlogin-renew = sign in again from the menu|' "$H/profiles/claude/agent-sandbox"
  run_engine BWRAP_COPY="$OUT" AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb claude --version
  grep -qxF "You run as claude on the user's own login. Its login expired on $day; the user renews it with sign in again from the menu." "$md"
}

# shellcheck disable=SC2016 # stub scripts and engine text, literal
@test "the pins are computed once per launch, on its final list, in every network mode, and the briefing names them" {
  # an engine that counts its pin computations (beside copies of what it reads)
  local e="$BATS_TEST_TMPDIR/counting" mode n
  engine_copy "$e"
  # (the refusals-only check before a source is read -- _as_ro_pins' 4th argument -- is
  # not a computation of the pins)
  sed 's/^_as_ro_pins() {$/&\n  [ -n "${4:-}" ] || echo pins >>"${PINS_COUNT:?}"/' "$ENGINE" >"$e/agent-sandbox"
  chmod +x "$e/agent-sandbox"
  [ "$(grep -cF '  [ -n "${4:-}" ] || echo pins >>"${PINS_COUNT:?}"' "$e/agent-sandbox")" -eq 1 ]
  # strict's tools, stubbed as tests/unit/strict.bats does: pasta runs its command
  printf '#!/usr/bin/env bash\n[ "$1" = --help ] && exit 0\nwhile [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n' >"$H/bin/pasta"
  printf '#!/usr/bin/env bash\n[ "$1 $2 $3 $4" = "-4 route show default" ] && echo "default via 10.9.9.1 dev eth0"\nexit 0\n' >"$H/bin/ip"
  printf '#!/usr/bin/env bash\nexit 0\n' >"$H/bin/nft"
  chmod +x "$H/bin/pasta" "$H/bin/ip" "$H/bin/nft"
  make_fake_ca "$H/ca.pem"
  mkdir -p "$PROJ/a/b"
  touch "$PROJ/a/b/f.md"
  for mode in none open proxy strict; do
    rm -rf "$OUT" "$BATS_TEST_TMPDIR/count"
    run_engine BWRAP_COPY="$OUT" PINS_COUNT="$BATS_TEST_TMPDIR/count" AGENT_SANDBOX_NET="$mode" AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
      -- "$e/agent-sandbox" --connect './a/b/f.md = read-only' claude --version
    [ "$status" -eq 0 ] || {
      echo "$mode: $output" >&2
      return 1
    }
    n="$(wc -l <"$BATS_TEST_TMPDIR/count")"
    [ "$n" -eq 1 ] || {
      echo "$mode: $n computations" >&2
      return 1
    }
    [ "$(grep -c 'pinned, on the way to a declared path' <<<"$output")" -eq 1 ]
    grep -qxF -- "  source, cannot be renamed, removed or replaced ($PROJ/a, $PROJ/a/b). What a declaration allows" "$OUT/briefing.md"
    run ! grep -q 'agent-sandbox: the pinned directories' "$OUT/briefing.md"
  done
}

@test "the pins line goes where the engine put its own marker only: a purpose file carrying marker-like lines stays as it is; exactly one pins line, or none and no marker" {
  mkdir -p "$PROJ/.asb/roles"
  # the marker text of before, and a line like this launch's own token
  printf 'Report, do not fix.\n<!-- agent-sandbox: the pinned directories -->\n<!-- agent-sandbox: the pinned directories, 1234567890 -->\nEnd.\n' \
    >"$PROJ/.asb/roles/reviewer-1.md"
  local purpose f
  purpose="$(cat "$PROJ/.asb/roles/reviewer-1.md")"
  # the project read-write: .asb and .asb/roles pinned
  printf '[briefing:reviewer-*]\n[connect:supervisor]\n' >"$PROJ/.agent-sandbox"
  approve
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$(cat "$OUT/briefing.md")" == *"$purpose"* ]]
  [ "$(grep -c 'cannot be renamed, removed or replaced' "$OUT/briefing.md")" -eq 1 ]
  grep -qF "cannot be renamed, removed or replaced ($PROJ/.asb, $PROJ/.asb/roles)" "$OUT/briefing.md"
  [ "$(grep -cxF '<!-- agent-sandbox: the pinned directories -->' "$OUT/briefing.md")" -eq 1 ]
  [ "$(grep -cxF '<!-- agent-sandbox: the pinned directories, 1234567890 -->' "$OUT/briefing.md")" -eq 1 ]
  [ "$(grep -c 'agent-sandbox: the pinned directories' "$OUT/briefing.md")" -eq 2 ] # the purpose's two, no other
  # the hook carries the purpose verbatim, and no marker of the engine's
  grep -qF 'Report, do not fix.\n<!-- agent-sandbox: the pinned directories -->\n<!-- agent-sandbox: the pinned directories, 1234567890 -->\nEnd.' "$OUT/hook-SessionStart.json"
  for f in "$OUT"/*.json; do
    [ "$(grep -o 'agent-sandbox: the pinned directories' "$f" | wc -l)" -le 2 ]
  done
  # the project read-only: nothing pinned, no pins line, no marker left
  printf '[briefing:reviewer-*]\n[connect:reviewer-*]\nproject = read-only\n' >"$PROJ/.agent-sandbox"
  approve
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role reviewer-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"pinned, on the way"* ]]
  [[ "$(cat "$OUT/briefing.md")" == *"$purpose"* ]]
  run ! grep -q 'cannot be renamed, removed or replaced' "$OUT/briefing.md"
  [ "$(grep -c 'agent-sandbox: the pinned directories' "$OUT/briefing.md")" -eq 2 ] # the purpose's two only
  run ! grep -rqE 'agent-sandbox: the pinned directories, [0-9]{30}' "$OUT"
}

@test "an unapproved symbolic link refuses before bwrap, without a terminal, and leaves no session directory behind" {
  local real="$BATS_TEST_TMPDIR/real"
  mkdir -p "$real" "$PROJ/w"
  touch "$real/f.md"
  ln -s "$real" "$PROJ/w/l"
  run_engine AGENT_SANDBOX_NET=none -- asb --connect './w/l/f.md = read-only' claude --version
  [ "$status" -ne 0 ]
  [ "$(grep -c "which is outside the role's view: it stands for './w/l/f.md = read-only outside:$real/f.md'" <<<"${output//$PROJ/.}")" -eq 1 ]
  [[ "$output" == *"review it with: "*" --trust"* ]]
  [ ! -s "$H/argv" ] # bwrap never ran
  # no session directory left behind
  [ -z "$(find "$H/base" -maxdepth 1 -name 'session.*' -print -quit)" ]
}

@test "the directories pinned above a read-only path are said, with what fails across them; a declared path at the project's top, with nothing to pin, is said fixed with the same way out (R4)" {
  mkdir -p "$PROJ/a/b"
  touch "$PROJ/a/b/f.md" "$PROJ/top.md"
  run_engine BWRAP_COPY="$OUT" -- asb --connect './a/b/f.md = read-only' claude --version
  [ "$status" -eq 0 ]
  grep -qxF -- '- declared paths are fixed for you: these, on the way to a declared path or to its' "$OUT/briefing.md"
  grep -qxF -- "  source, cannot be renamed, removed or replaced ($PROJ/a, $PROJ/a/b). What a declaration allows" "$OUT/briefing.md"
  # shellcheck disable=SC2016 # the briefing's backticks, literal
  grep -qxF -- '  fails with "Invalid cross-device link" (`mv` and `cp` work), and a file among them is' "$OUT/briefing.md"
  # the way out (R4): the user, on the host
  grep -qxF -- '  declared path or a directory on the way to it, ask the user to do it on the host and,' "$OUT/briefing.md"
  run_engine BWRAP_COPY="$OUT" -- asb --connect './top.md = read-only' claude --version
  [ "$status" -eq 0 ]
  grep -q -- "- extra read-only paths: $PROJ/top.md\$" "$OUT/briefing.md"
  [[ "$output" != *"pinned, on the way"* ]]
  grep -qxF -- '- declared paths are fixed for you: a declared path cannot be renamed, removed or' "$OUT/briefing.md"
  grep -qxF -- '  its own is written in place. To rename, move or remove a declared path, ask the' "$OUT/briefing.md"
  grep -qxF -- '  user to do it on the host and, where needed, to update the dot-file and relaunch' "$OUT/briefing.md"
  run ! grep -q 'on the way to a declared path or to its' "$OUT/briefing.md"
}

@test "a read-only source that another declaration shows read-write launches: each path gets its own access, nothing refused; the source fixed where that read-write declaration shows it" {
  mkdir -p "$H/home/store" "$PROJ/cfg"
  printf 'S\n' >"$H/home/store/x.md"
  # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
  run_engine BWRAP_COPY="$OUT" -- asb --connect '~/store/ = read-write' --connect './cfg/x.md = read-only outside:~/store/x.md' claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *contradict* ]]
  # shellcheck disable=SC2088 # the message's own ~
  [[ "$output" == *"pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): ./cfg, ~/store/x.md"* ]]
  argv_has --ro-bind "$H/home/store/x.md" "$PROJ/cfg/x.md"
  argv_has --bind "$H/home/store/x.md" "$H/home/store/x.md"
}

@test "the briefing's marker gone: the pins line refuses the launch, saying it is a bug, never silently" {
  source_engine
  local _briefing_md="$BATS_TEST_TMPDIR/briefing.md" _briefing_mark='<!-- mark -->'
  printf '# briefing\nno marker here\n' >"$_briefing_md"
  run _as_briefing_pins 1
  [ "$status" -eq 1 ]
  [[ "$output" == *"pins: the briefing has no line for what is fixed for the role (its marker is gone): this is a bug in agent-sandbox, and the launch is refused"* ]]
  printf '# briefing\n%s\nmore\n' "$_briefing_mark" >"$_briefing_md"
  run _as_briefing_pins 1
  [ "$status" -eq 0 ]
  grep -qxF -- '- declared paths are fixed for you: a declared path cannot be renamed, removed or' "$_briefing_md"
}

# ctx_project [LINE...] -- planners with a context file at .asb/coord/{role}/context, and
# LINEs after it; approved. A [briefing:...] section briefs its roles from their purpose
# files (#222): planner-1's and planner-2's are there.
ctx_project() {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Plan.\n' >"$PROJ/.asb/roles/planner-1.md"
  printf 'Plan.\n' >"$PROJ/.asb/roles/planner-2.md"
  printf '%s\n' '[briefing:planner-*]' 'context = .asb/coord/{role}/context' "$@" >"$PROJ/.agent-sandbox"
  approve
}

# hook_cmd EVENT -- the command of the settings file's EVENT hook that runs state-hook.sh
hook_cmd() {
  python3 -I -c 'import json, sys; [print(h["command"]) for g in json.load(open(sys.argv[1]))["hooks"][sys.argv[2]] for h in g["hooks"] if "state-hook.sh" in h["command"]]' "$OUT/settings.json" "$1"
}

# statusline_cmd -- the settings file's statusLine command
statusline_cmd() {
  python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["statusLine"]["command"])' "$OUT/settings.json"
}

# check_role ROLE -- `--check --role ROLE` from the project
check_role() {
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:5}" --check --role "$4" 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$1" "${ENGINE_CMD[@]}"
}

@test "[briefing] context (#456): the hooks get the role's file, {role} its name, and its levels; the status line its arguments; context.sh beside them; another role none of it" {
  ctx_project '[agent]' 'context-rescue = 30000' '[agent:planner-*]' 'context-plan = 70%' '[connect:*]'
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  local c="$PROJ/.asb/coord/planner-1/context"
  [ "$(hook_cmd Stop)" = "AGENT_SANDBOX_CONTEXT=$c AGENT_SANDBOX_CONTEXT_PLAN=70 AGENT_SANDBOX_CONTEXT_RESCUE=30000 AGENT_SANDBOX_SUMMARY=$IN/summary/line bash $IN/state-hook.sh Stop off" ]
  [ "$(hook_cmd UserPromptSubmit)" = "AGENT_SANDBOX_CONTEXT=$c AGENT_SANDBOX_CONTEXT_PLAN=70 AGENT_SANDBOX_CONTEXT_RESCUE=30000 bash $IN/state-hook.sh UserPromptSubmit off" ]
  [ "$(hook_cmd PostToolUse)" = "bash $IN/state-hook.sh PostToolUse off" ]
  [ "$(statusline_cmd)" = "AGENT_SANDBOX_SUMMARY=$IN/summary/line bash $IN/statusline.sh planner-1 /tmp/agent-sandbox-state $c 70 30000" ]
  cmp "$OUT/context.sh" "${ENGINE%/*}/profiles/claude/context.sh"
  # the levels' defaults; the glob's line over the unsuffixed one
  ctx_project '[agent]' 'context-rescue = 30000' '[agent:planner-*]' 'context-rescue = 40000'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-2 claude --version
  [ "$status" -eq 0 ]
  [ "$(statusline_cmd)" = "AGENT_SANDBOX_SUMMARY=$IN/summary/line bash $IN/statusline.sh planner-2 /tmp/agent-sandbox-state $PROJ/.asb/coord/planner-2/context 85 40000" ]
  ctx_project '[agent:planner-*]' 'context-plan = -' 'context-rescue = -' '[connect:*]'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-2 claude --version
  [ "$(statusline_cmd)" = "AGENT_SANDBOX_SUMMARY=$IN/summary/line bash $IN/statusline.sh planner-2 /tmp/agent-sandbox-state $PROJ/.asb/coord/planner-2/context - -" ]
  # of two lines that match the role, the later wins, suffixed or not (as for start)
  ctx_project '[briefing]' 'context = .asb/ctx/{role}' '[connect:*]'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-2 claude --version
  [ "$status" -eq 0 ]
  [ "$(statusline_cmd)" = "AGENT_SANDBOX_SUMMARY=$IN/summary/line bash $IN/statusline.sh planner-2 /tmp/agent-sandbox-state $PROJ/.asb/ctx/planner-2 85 25000" ]
  ctx_project '[connect:*]' # the planners' line only, again
  # a role the line does not match: no context anywhere
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role other claude --version
  [ "$status" -eq 0 ]
  run ! grep -qF AGENT_SANDBOX_CONTEXT "$OUT/settings.json"
  [ "$(statusline_cmd)" = "AGENT_SANDBOX_SUMMARY=$IN/summary/line bash $IN/statusline.sh other" ]
  [[ "$output" != *"context file"* ]]
}

@test "[briefing] context: a print run gets it too, and a turn of --serve is said served" {
  ctx_project
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude -p 'Reply ok.'
  [ "$status" -eq 0 ]
  [ "$(hook_cmd Stop)" = "AGENT_SANDBOX_CONTEXT=$PROJ/.asb/coord/planner-1/context AGENT_SANDBOX_CONTEXT_PLAN=85 AGENT_SANDBOX_CONTEXT_RESCUE=25000 bash $IN/state-hook.sh Stop off" ]
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" AGENT_SANDBOX_SERVE_TURN=1 -- asb --role planner-1 claude -p --resume 01234567-89ab-cdef-0123-456789abcdef 'Read your inbox.'
  [ "$status" -eq 0 ]
  [ "$(hook_cmd Stop)" = "AGENT_SANDBOX_CONTEXT=$PROJ/.asb/coord/planner-1/context AGENT_SANDBOX_CONTEXT_PLAN=85 AGENT_SANDBOX_CONTEXT_RESCUE=25000 AGENT_SANDBOX_CONTEXT_SERVED=1 bash $IN/state-hook.sh Stop off" ]
}

@test "[briefing] context in a directory the role does not write through to the project: said at launch, no file named, the launch goes on" {
  ctx_project '[connect:planner-*]' 'project = read-only'
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'planner-1': [briefing] context '.asb/coord/planner-1/context' is in .asb/coord/planner-1/, which this role has read-only, not read-write; no context file is written"* ]]
  run ! grep -qF AGENT_SANDBOX_CONTEXT "$OUT/settings.json"
  # a read-write declaration at or above it, in the read-only project: named
  ctx_project '[connect:planner-*]' 'project = read-only' '.asb/coord/ = read-write'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"no context file is written"* ]]
  grep -qF "AGENT_SANDBOX_CONTEXT=$PROJ/.asb/coord/planner-1/context " "$OUT/settings.json"
  # the innermost declaration decides: the role's own storage under read-write is not the project
  ctx_project '[connect:planner-*]' '.asb/coord/ = read-write' '.asb/coord/planner-1/ = own'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"is in .asb/coord/planner-1/, which this role has own, not read-write; no context file is written"* ]]
  run ! grep -qF AGENT_SANDBOX_CONTEXT "$OUT/settings.json"
  # the file itself, given read-only by a line of its own, in a directory that the role writes
  mkdir -p "$PROJ/.asb/coord/planner-1"
  : >"$PROJ/.asb/coord/planner-1/context"
  ctx_project '[connect:planner-*]' '.asb/coord/planner-1/context = read-only'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'planner-1': [briefing] context '.asb/coord/planner-1/context', which this role has read-only, not read-write; no context file is written"* ]]
  run ! grep -qF AGENT_SANDBOX_CONTEXT "$OUT/settings.json"
  # a path out of the project
  printf '%s\n' '[briefing:planner-*]' 'context = ../ctx' >"$PROJ/.agent-sandbox"
  approve
  [[ "$output" == *"[briefing:planner-*] context '../ctx' is not a path in the project (relative to it, no '..'); a launch of the roles planner-* writes no context file"* ]]
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'planner-1': [briefing] context '../ctx' is not a path in the project (relative to it, no '..'); no context file is written"* ]]
  run ! grep -qF AGENT_SANDBOX_CONTEXT "$OUT/settings.json"
}

@test "[briefing] context: the review and --check name the file and the levels; --check says the briefing off writes none" {
  ctx_project '[agent:planner-*]' 'context-rescue = 40000'
  [[ "$output" == *"[briefing:planner-*] context, for the roles planner-*: their agent's profile keeps .asb/coord/{role}/context (and .asb/coord/{role}/context.level) current with how full the role's context is, where it can write. It widens nothing"* ]]
  [[ "$output" == *"[agent:planner-*] context-rescue = 40000: the context file of the roles planner-* says rescue once 40000 tokens or fewer are left before the stop"* ]]
  [[ "$output" != *"unknown [briefing] key"* ]]
  [[ "$output" != *"unknown [agent] key"* ]]
  check_role planner-1
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  context file: .asb/coord/planner-1/context (and .asb/coord/planner-1/context.level); levels: plan at 85% of the stop (the default), rescue at 40000 tokens left (.agent-sandbox [agent:planner-*])"$'\n'* ]]
  [[ "$output" == *$'\n'"  context: the status line and the Stop hook keep $PROJ/.asb/coord/planner-1/context current, and --serve after each turn"$'\n'* ]]
  ctx_project '[connect:planner-*]' 'project = read-only'
  check_role planner-1
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  context file: none -- [briefing] context '.asb/coord/planner-1/context' is in .asb/coord/planner-1/, which this role has read-only, not read-write"$'\n'* ]]
  [[ "$output" != *"  context: the status line"* ]]
  ctx_project '[briefing]' 'mode = off'
  check_role planner-1
  [[ "$output" == *$'\n'"  context file: .asb/coord/planner-1/context -- NOT WRITTEN: its agent's profile writes it from the briefing's hooks, and the briefing is off"$'\n'* ]]
}

@test "[agent] context-plan and context-rescue: a value that is not one fails the review and --check, and a launch refuses it; - is none" {
  local v
  for v in 'context-plan = 60' 'context-plan = 0%' 'context-plan = 101%' 'context-plan = x%' 'context-rescue = 0' 'context-rescue = 25k' 'context-rescue = -5'; do
    # the unsuffixed [briefing]: no purpose file to approve, which trust below does not
    printf '%s\n' '[briefing]' 'context = .asb/coord/{role}/context' '[agent:planner-*]' "$v" >"$PROJ/.agent-sandbox"
    approve || : # 1: it cannot be
    [[ "$output" == *"[agent:planner-*] $v: not a value"* ]]
    trust                # approved anyway, as an older engine's review might have
    check_role planner-1 # stops before the plan, as for an effort level that is not one
    [[ "$output" == *"check: a launch refuses this file"* ]]
    run_engine -- asb --role planner-1 claude --version
    [ "$status" -eq 2 ]
    [[ "$output" == *"role 'planner-1': .agent-sandbox [agent:planner-*] ${v%% =*} = ${v#*= } is not a value"*"refusing the launch"* ]]
    [ ! -s "$H/argv" ]
  done
  ctx_project '[agent:planner-*]' 'context-plan = 100%' 'context-rescue = 1'
  [[ "$output" != *"not a value"* ]]
  ctx_project '[agent:planner-*]' 'context-plan = -' 'context-rescue = -'
  [[ "$output" == *"[agent:planner-*] context-plan = -: the roles planner-* never reach the context level plan, whatever a weaker line or the default says"* ]]
  check_role planner-1
  [[ "$output" == *"levels: plan never (.agent-sandbox [agent:planner-*]), rescue never (.agent-sandbox [agent:planner-*])"* ]]
  # with no context file too, as the review says of the file; a line that starts no session goes on
  printf '%s\n' '[agent:planner-*]' 'context-plan = 60' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb --role planner-1 claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"context-plan = 60 is not a value"* ]]
  run_engine -- asb --role planner-1 --status claude
  [ "$status" -eq 0 ]
}

# ----- the asking file (`[briefing] asking`, #485) ---------------------------------

# ask_project [LINE...] -- planners with an asking file at .asb/coord/{role}/asking, and
# LINEs after it; approved.
ask_project() {
  mkdir -p "$PROJ/.asb/roles"
  printf 'Plan.\n' >"$PROJ/.asb/roles/planner-1.md"
  printf 'Plan.\n' >"$PROJ/.asb/roles/planner-2.md"
  printf '%s\n' '[briefing:planner-*]' 'asking = .asb/coord/{role}/asking' "$@" >"$PROJ/.agent-sandbox"
  approve
}

@test "[briefing] asking (#485): every state event's command carries the role's file, {role} its name, SessionEnd's included; the later line wins; another role none of it" {
  ask_project '[connect:*]'
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  local a="AGENT_SANDBOX_ASKING=$PROJ/.asb/coord/planner-1/asking" ev
  for ev in SessionStart UserPromptSubmit PostToolUse PostToolUseFailure PermissionRequest Notification SessionEnd; do
    [ "$(hook_cmd "$ev")" = "$a bash $IN/state-hook.sh $ev off" ]
  done
  [ "$(hook_cmd Stop)" = "AGENT_SANDBOX_SUMMARY=$IN/summary/line $a bash $IN/state-hook.sh Stop off" ]
  # and once each: the status line runs no hook
  [ "$(grep -o 'AGENT_SANDBOX_ASKING=' "$OUT/settings.json" | wc -l)" -eq 8 ]
  [[ "$(statusline_cmd)" != *AGENT_SANDBOX_ASKING* ]]
  # with the background on, the one SessionEnd entry carries it
  ask_project '[claude]' 'state-background = on' '[connect:*]'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [ "$(hook_cmd SessionEnd)" = "$a bash $IN/state-hook.sh SessionEnd on" ]
  # of two lines that match the role, the later wins, suffixed or not (as for context)
  ask_project '[briefing]' 'asking = .asb/ask/{role}' '[connect:*]'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-2 claude --version
  [ "$status" -eq 0 ]
  [ "$(hook_cmd Notification)" = "AGENT_SANDBOX_ASKING=$PROJ/.asb/ask/planner-2 bash $IN/state-hook.sh Notification off" ]
  printf '%s\n' '[briefing]' 'asking = .asb/ask/{role}' '[briefing:planner-*]' 'asking = .asb/coord/{role}/asking' '[connect:*]' >"$PROJ/.agent-sandbox"
  approve
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-2 claude --version
  [ "$status" -eq 0 ]
  [ "$(hook_cmd Notification)" = "AGENT_SANDBOX_ASKING=$PROJ/.asb/coord/planner-2/asking bash $IN/state-hook.sh Notification off" ]
  # a role the line does not match: none, and no SessionEnd hook with the background off
  ask_project '[connect:*]'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role other claude --version
  [ "$status" -eq 0 ]
  run ! grep -qF AGENT_SANDBOX_ASKING "$OUT/settings.json"
  [ -z "$(hook_cmd SessionEnd)" ]
  [[ "$output" != *"asking file"* ]]
}

@test "[briefing] asking: a print run gets none, a turn of --serve among them; a -p after a typed -- is no print run" {
  ask_project '[connect:*]'
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude -p 'Reply ok.'
  [ "$status" -eq 0 ]
  [ "$(hook_cmd Stop)" = "bash $IN/state-hook.sh Stop off" ]
  run ! grep -qF AGENT_SANDBOX_ASKING "$OUT/settings.json"
  [ -z "$(hook_cmd SessionEnd)" ]
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" AGENT_SANDBOX_SERVE_TURN=1 -- asb --role planner-1 claude -p --resume 01234567-89ab-cdef-0123-456789abcdef 'Read your inbox.'
  [ "$status" -eq 0 ]
  [ "$(hook_cmd Stop)" = "bash $IN/state-hook.sh Stop off" ]
  run ! grep -qF AGENT_SANDBOX_ASKING "$OUT/settings.json"
  # a typed -- ends Claude Code's options: a -p after it is not a print run
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version -- -p
  [ "$status" -eq 0 ]
  [ "$(hook_cmd Stop)" = "AGENT_SANDBOX_SUMMARY=$IN/summary/line AGENT_SANDBOX_ASKING=$PROJ/.asb/coord/planner-1/asking bash $IN/state-hook.sh Stop off" ]
}

@test "[briefing] asking in a directory the role does not write through to the project, or out of it: said at launch, no file named, the launch goes on" {
  ask_project '[connect:planner-*]' 'project = read-only'
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'planner-1': [briefing] asking '.asb/coord/planner-1/asking' is in .asb/coord/planner-1/, which this role has read-only, not read-write; no asking file is written"* ]]
  run ! grep -qF AGENT_SANDBOX_ASKING "$OUT/settings.json"
  # a read-write declaration at or above it, in the read-only project: named
  ask_project '[connect:planner-*]' 'project = read-only' '.asb/coord/ = read-write'
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"no asking file is written"* ]]
  grep -qF "AGENT_SANDBOX_ASKING=$PROJ/.asb/coord/planner-1/asking " "$OUT/settings.json"
  # a path out of the project
  printf '%s\n' '[briefing:planner-*]' 'asking = ../ask' >"$PROJ/.agent-sandbox"
  approve
  [[ "$output" == *"[briefing:planner-*] asking '../ask' is not a path in the project (relative to it, no '..'); a launch of the roles planner-* writes no asking file"* ]]
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'planner-1': [briefing] asking '../ask' is not a path in the project (relative to it, no '..'); no asking file is written"* ]]
  run ! grep -qF AGENT_SANDBOX_ASKING "$OUT/settings.json"
  printf '%s\n' '[briefing:planner-*]' 'asking = .asb/../../ask' >"$PROJ/.agent-sandbox"
  approve
  [[ "$output" == *"[briefing:planner-*] asking '.asb/../../ask' is not a path in the project"* ]]
  rm -rf "$OUT"
  run_engine BWRAP_COPY="$OUT" -- asb --role planner-1 claude --version
  [ "$status" -eq 0 ]
  run ! grep -qF AGENT_SANDBOX_ASKING "$OUT/settings.json"
}

@test "[briefing] asking: the review and --check name the file; --check says the briefing off writes none" {
  ask_project
  [[ "$output" == *"[briefing:planner-*] asking, for the roles planner-*: their agent's profile keeps .asb/coord/{role}/asking there from when the role asks the user something in its pane to its next hook event after the answer, where it can write. It widens nothing"* ]]
  [[ "$output" != *"unknown [briefing] key"* ]]
  check_role planner-1
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  asking file: .asb/coord/planner-1/asking, there from when the role asks the user something in its pane to its next hook event after the answer"$'\n'* ]]
  [[ "$output" == *$'\n'"  asking: the state hooks keep $PROJ/.asb/coord/planner-1/asking there from when the role asks the user something in its pane to its next hook event after the answer (at a terminal, not in a print run)"$'\n'* ]]
  ask_project '[connect:planner-*]' 'project = read-only'
  check_role planner-1
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  asking file: none -- [briefing] asking '.asb/coord/planner-1/asking' is in .asb/coord/planner-1/, which this role has read-only, not read-write"$'\n'* ]]
  [[ "$output" != *"  asking: the state hooks"* ]]
  ask_project '[briefing]' 'mode = off'
  check_role planner-1
  [[ "$output" == *$'\n'"  asking file: .asb/coord/planner-1/asking -- NOT WRITTEN: its agent's profile writes it from the briefing's hooks, and the briefing is off"$'\n'* ]]
}
