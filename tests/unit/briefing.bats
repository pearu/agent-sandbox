#!/usr/bin/env bats
# The briefing (issue #15): the sandbox tells the session what it may and may
# not do, so a deliberate block is not mistaken for a fault and deliberately
# opened access actually gets used. Asserted on the bwrap argv and on the files
# the engine writes into the session directory, which a probing stub copies out
# before the engine removes it. What the text says, and of which launch: tests/python/test_briefing.py
# and test_briefs.py; here is what bash and the profile's hook make of it.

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

@test "the proxy's refusals reach the session: a Bash hook on both outcomes" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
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

@test "the agent's own telemetry (#276): one line in --check -- none under hosts = public" {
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

@test "the tools' telemetry (#304): the hook leaves gh's host out, by the engine's own file, one line in --check, and under native it does not say off" {
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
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
  # native: the host is still refused; the variables are the shell's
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

# shellcheck disable=SC2016 # stub scripts, literal
@test "the mounts are asked about once per launch, in every network mode" {
  local mode n py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  printf '#!/bin/bash\n[[ "$2" != launch ]] || echo asked >>"$MOUNTS_COUNT"\nexec %q -I -S "$@"\n' "$py" >"$H/counts"
  chmod +x "$H/counts"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash), in the place of coverage's
  AGENT_SANDBOX_TEST_PYTHON="$H/counts"
  strict_stubs
  make_fake_ca "$H/ca.pem"
  mkdir -p "$PROJ/a/b"
  touch "$PROJ/a/b/f.md"
  for mode in none open proxy strict; do
    rm -rf "$OUT" "$BATS_TEST_TMPDIR/count"
    run_engine BWRAP_COPY="$OUT" MOUNTS_COUNT="$BATS_TEST_TMPDIR/count" AGENT_SANDBOX_NET="$mode" AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
      -- asb --connect './a/b/f.md = read-only' claude --version
    [ "$status" -eq 0 ] || {
      echo "$mode: $output" >&2
      return 1
    }
    n="$(wc -l <"$BATS_TEST_TMPDIR/count")"
    [ "$n" -eq 1 ] || {
      echo "$mode: asked $n times" >&2
      return 1
    }
  done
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
