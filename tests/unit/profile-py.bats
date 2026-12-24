#!/usr/bin/env bats
# profiles/claude/profile.py, the claude profile's file formats, driven directly: each
# subcommand, its refusals, and the exit codes profile.sh's fallbacks depend on. The
# hooks around it (what a launch does when it fails) are tested through the engine in
# config-channel.bats, transcripts.bats, briefing.bats and routing.bats.
#
# AGENT_SANDBOX_TEST_PYTHON may wrap the interpreter, e.g. "coverage run -a ..." for the
# coverage stage.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  PY="$REPO_ROOT/profiles/claude/profile.py"
  T="$BATS_TEST_TMPDIR"
}
py() { ${AGENT_SANDBOX_TEST_PYTHON:-python3} "$PY" "$@"; }
pyget() { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(eval(sys.argv[2]))" "$@"; }

@test "config-view: every top-level key, and of the projects only this one's" {
  printf '%s' '{"oauthAccount":{"e":"x"},"mcpServers":{"m":{}},"projects":{"/p/mine":{"t":1},"/p/other":{"secret":1}}}' >"$T/c.json"
  run py config-view "$T/c.json" "$T/view" --project /p/mine
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/view" 'sorted(d)')" = "['mcpServers', 'oauthAccount', 'projects']" ]
  [ "$(pyget "$T/view" 'list(d["projects"])')" = "['/p/mine']" ]
  [ "$(stat -c %a "$T/view")" = 600 ]
}

@test "config-view: a missing or unparsable source is an empty config, which still parses" {
  run py config-view "$T/none.json" "$T/v1" --project /p
  [ "$status" -eq 0 ]
  [ "$(cat "$T/v1")" = '{"projects": {}}' ]
  printf 'not json' >"$T/bad.json"
  run py config-view "$T/bad.json" "$T/v2" --project /p
  [ "$status" -eq 0 ]
  [ "$(cat "$T/v2")" = '{"projects": {}}' ]
}

@test "config-view: an existing view is never overwritten (the hook removes it first)" {
  printf 'KEEP' >"$T/view"
  run py config-view "$T/none.json" "$T/view" --project /p
  [ "$status" -eq 1 ]
  [ "$(cat "$T/view")" = KEEP ]
}

@test "history-view: matches the project FIELD, not the bytes anywhere on the line" {
  # MEASURED, leak study row 4 (#73). The old filter was a fixed-string grep for
  # "project":"<dir>": the closing quote rules out prefix collisions and nothing else,
  # so a record whose own project is someone else's reached this sandbox as soon as it
  # quoted or nested the target path.
  {
    printf '%s\n' '{"display":"MINE","project":"/home/u/mine"}'
    printf '%s\n' '{"display":"THEIRS","project":"/home/u/other"}'
    printf '%s\n' '{"display":"NESTED","meta":{"project":"/home/u/mine"},"project":"/home/u/other"}'
    printf '%s\n' '{"display":"\"project\":\"/home/u/mine\"","project":"/home/u/other"}'
  } >"$T/h.jsonl"
  run py history-view "$T/h.jsonl" "$T/view" --project /home/u/mine
  [ "$status" -eq 0 ]
  [[ "$(cat "$T/view")" == *'"display":"MINE"'* ]]
  [ "$(grep -c . "$T/view")" -eq 1 ]
  [ "$(stat -c %a "$T/view")" = 600 ]
}

@test "history-view: drops a line it cannot parse; a missing source is an empty view" {
  {
    printf '%s\n' 'not json at all "project":"/home/u/mine"'
    printf '%s' '{"display":"MINE","project":"/home/u/mine"}' # no trailing newline
  } >"$T/h.jsonl"
  run py history-view "$T/h.jsonl" "$T/view" --project /home/u/mine
  [ "$status" -eq 0 ]
  [ "$(grep -c . "$T/view")" -eq 1 ]
  [[ "$(tail -c 1 "$T/view" | od -An -c)" == *'\n'* ]] # a record ends its line
  run py history-view "$T/none.jsonl" "$T/v2" --project /home/u/mine
  [ "$status" -eq 0 ]
  [ -e "$T/v2" ]
  [ ! -s "$T/v2" ]
}

@test "trust-recorded and mark-trust: recorded in place, everything else kept" {
  printf '%s' '{"keep":1,"projects":{"/p/other":{"x":2}}}' >"$T/c.json"
  run py trust-recorded "$T/c.json" /p/mine
  [ "$status" -eq 1 ]
  local inode
  inode="$(stat -c %i "$T/c.json")"
  run py mark-trust "$T/c.json" /p/mine
  [ "$status" -eq 0 ]
  [ "$(stat -c %i "$T/c.json")" = "$inode" ] # in place: a bind-mounted file stays the one bound
  run py trust-recorded "$T/c.json" /p/mine
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/c.json" 'd["keep"], d["projects"]["/p/other"]')" = "(1, {'x': 2})" ]
}

@test "trust-recorded and mark-trust: several directories, one answer each in order, one write" {
  printf '%s' '{"projects":{"/a":{"hasTrustDialogAccepted":true},"/b":{"hasTrustDialogAccepted":false,"x":1}}}' >"$T/c.json"
  run py trust-recorded "$T/c.json" /b /a /c
  [ "$status" -eq 1 ]
  [ "$output" = $'no\nyes\nno' ]
  run py mark-trust "$T/c.json" /b /c
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/c.json" 'sorted(d["projects"].items())')" = "[('/a', {'hasTrustDialogAccepted': True}), ('/b', {'hasTrustDialogAccepted': True, 'x': 1}), ('/c', {'hasTrustDialogAccepted': True})]" ]
  run py trust-recorded "$T/c.json" /b /a /c
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run py trust-recorded "$T/missing.json" /a /b # unreadable: recorded for none
  [ "$status" -eq 1 ]
  [ "$output" = $'no\nno' ]
  run py trust-recorded "$T/c.json" # no directory: a usage error, not "all recorded"
  [ "$status" -eq 2 ]
}

@test "mark-trust: a config that is not an object, or has no usable projects, becomes one" {
  for body in '[]' '{"projects":[]}' '{"projects":{"/p":"str"}}' 'garbage'; do
    printf '%s' "$body" >"$T/c.json"
    run py mark-trust "$T/c.json" /p
    [ "$status" -eq 0 ]
    run py trust-recorded "$T/c.json" /p
    [ "$status" -eq 0 ]
  done
  run py trust-recorded "$T/missing.json" /p
  [ "$status" -eq 1 ]
  run py mark-trust "$T/missing.json" /p # nothing to write in place
  [ "$status" -eq 1 ]
}

OURS='{"hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"cat b"}]}]}}'

@test "merge-settings: our hook entries after theirs, the rest of theirs untouched; a path or inline JSON" {
  printf '%s' '{"model":"m","hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"theirs"}]}],"Stop":[]}}' >"$T/user.json"
  run py merge-settings --ours "$OURS" --user "$T/user.json" --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$(pyget "$T/out.json" 'd["model"], sorted(d["hooks"])')" = "('m', ['SessionStart', 'Stop'])" ]
  [ "$(pyget "$T/out.json" '[e["hooks"][0]["command"] for e in d["hooks"]["SessionStart"]]')" = "['theirs', 'cat b']" ]
  run py merge-settings --ours "$OURS" --user ' {"x":1}' --out "$T/out2.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/out2.json" 'd["x"], len(d["hooks"]["SessionStart"])')" = "(1, 1)" ]
}

@test "merge-settings: says hooks-disabled when theirs switch every hook off" {
  run py merge-settings --ours "$OURS" --user '{"disableAllHooks":true}' --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ "$output" = hooks-disabled ]
}

@test "merge-settings: a shape it does not recognise is refused, and nothing is written" {
  local u
  printf '[1]' >"$T/array.json" # inline JSON starts with `{`; anything else is a path
  for u in "$T/array.json" '{"hooks":[]}' '{"hooks":{"SessionStart":{}}}'; do
    run py merge-settings --ours "$OURS" --user "$u" --out "$T/out.json"
    [ "$status" -eq 1 ]
    [[ "$output" == *"refusing to merge --settings, leaving yours untouched"* ]]
    [ ! -e "$T/out.json" ]
  done
  run py merge-settings --ours "$OURS" --user "$T/none.json" --out "$T/out.json"
  [ "$status" -eq 1 ]
  [[ "$output" == *"cannot read --settings"* ]]
}

@test "merge-settings: our permission rules after theirs, each once; theirs unchanged otherwise; a bad shape kept verbatim, the hooks merged, said" {
  local ours='{"hooks":{},"permissions":{"allow":["Read","Bash(git push:*)"]}}'
  run py merge-settings --ours "$ours" --user '{"permissions":{"allow":["Read"],"deny":["Bash(rm:*)"]}}' --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/out.json" 'd["permissions"]')" = "{'allow': ['Read', 'Bash(git push:*)'], 'deny': ['Bash(rm:*)']}" ]
  run py merge-settings --ours "$ours" --user '{"model":"m"}' --out "$T/out2.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/out2.json" 'd["permissions"], d["model"]')" = "({'allow': ['Read', 'Bash(git push:*)']}, 'm')" ]
  # a permissions that is not an object, or an allow that is not an array: merged all the
  # same -- the hooks in, their permissions exactly as it was, none of our rules -- and said
  local u
  ours='{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"ours"}]}]},"permissions":{"allow":["Read","Bash(git push:*)"]}}'
  for u in '{"permissions":[]}' '{"permissions":{"allow":"Read","deny":["Bash(rm:*)"]}}'; do
    rm -f "$T/out3.json"
    run py merge-settings --ours "$ours" --user "$u" --out "$T/out3.json"
    [ "$status" -eq 0 ]
    [ "$output" = permissions-skipped ]
    python3 -I - "$T/out3.json" "$u" <<'CHECK'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["permissions"] == json.loads(sys.argv[2])["permissions"], d
assert d["hooks"]["Stop"][0]["hooks"][0]["command"] == "ours", d
CHECK
  done
}

@test "merge-settings: our compaction key (a role's auto-compact, #438) only when theirs sets neither autoCompactEnabled nor idleCompaction; theirs kept as it is" {
  local ours u k
  for k in autoCompactEnabled idleCompaction; do
    ours="{\"hooks\":{},\"$k\":false}"
    # theirs sets neither: ours is added
    run py merge-settings --ours "$ours" --user '{"model":"m"}' --out "$T/out.json"
    [ "$status" -eq 0 ]
    [ "$(pyget "$T/out.json" '{x: d[x] for x in ("autoCompactEnabled", "idleCompaction", "model") if x in d}')" = "{'$k': False, 'model': 'm'}" ]
    # theirs sets either key, to either value: theirs alone, ours not added
    for u in '{"autoCompactEnabled":true}' '{"autoCompactEnabled":false}' '{"idleCompaction":true}' '{"idleCompaction":false}'; do
      run py merge-settings --ours "$ours" --user "$u" --out "$T/out2.json"
      [ "$status" -eq 0 ]
      [ "$output" = compact-kept ]
      python3 -I - "$T/out2.json" "$u" <<'CHECK'
import json, sys
d, theirs = json.load(open(sys.argv[1])), json.loads(sys.argv[2])
assert {x: d[x] for x in ("autoCompactEnabled", "idleCompaction") if x in d} == theirs, (d, theirs)
CHECK
    done
  done
  # ours without a key (a plain session, or `on`): nothing added
  run py merge-settings --ours '{"hooks":{}}' --user '{"model":"m"}' --out "$T/out3.json"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$(pyget "$T/out3.json" 'sorted(d)')" = "['hooks', 'model']" ]
  # and theirs setting one: nothing displaced, nothing said
  run py merge-settings --ours '{"hooks":{}}' --user '{"idleCompaction":true}' --out "$T/out4.json"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# A role's: /auto-mode-setup off.
OURS_SKILLS='{"hooks":{},"skillOverrides":{"auto-mode-setup":"off"}}'

@test "merge-settings: theirs sets skillOverrides auto-mode-setup: theirs decides, ours not added, said" {
  run py merge-settings --ours "$OURS_SKILLS" --user '{"skillOverrides":{"auto-mode-setup":"on","simplify":"off"}}' --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ "$output" = auto-mode-setup-kept ]
  [ "$(pyget "$T/out.json" 'd["skillOverrides"]')" = "{'auto-mode-setup': 'on', 'simplify': 'off'}" ]
}

@test "merge-settings: theirs has a skillOverrides object without auto-mode-setup: ours added into it, theirs kept" {
  run py merge-settings --ours "$OURS_SKILLS" --user '{"skillOverrides":{"simplify":"off"},"model":"m"}' --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$(pyget "$T/out.json" 'd["skillOverrides"]["simplify"]')" = off ]
  [ "$(pyget "$T/out.json" 'd["skillOverrides"]["auto-mode-setup"]')" = off ]
  [ "$(pyget "$T/out.json" 'sorted(d["skillOverrides"])')" = "['auto-mode-setup', 'simplify']" ]
  [ "$(pyget "$T/out.json" 'd["model"]')" = m ]
}

@test "merge-settings: theirs has no skillOverrides: ours as it is" {
  run py merge-settings --ours "$OURS_SKILLS" --user '{"model":"m"}' --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$(pyget "$T/out.json" 'd["skillOverrides"]')" = "{'auto-mode-setup': 'off'}" ]
}

@test "merge-settings: theirs has a skillOverrides that is not an object: left as it is, nothing added, said; the hooks still merged" {
  local u ours='{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"ours"}]}]},"skillOverrides":{"auto-mode-setup":"off"}}'
  for u in '{"skillOverrides":["auto-mode-setup"]}' '{"skillOverrides":"off"}' '{"skillOverrides":null}'; do
    rm -f "$T/out.json"
    run py merge-settings --ours "$ours" --user "$u" --out "$T/out.json"
    [ "$status" -eq 0 ]
    [ "$output" = skills-skipped ]
    [ "$(pyget "$T/out.json" 'json.dumps(d["skillOverrides"])')" = "$(python3 -I -c 'import json, sys; print(json.dumps(json.loads(sys.argv[1])["skillOverrides"]))' "$u")" ]
    [ "$(pyget "$T/out.json" 'd["hooks"]["Stop"][0]["hooks"][0]["command"]')" = ours ]
  done
}

@test "merge-settings: ours without skillOverrides (a plain session): theirs untouched, nothing added, nothing said" {
  run py merge-settings --ours '{"hooks":{}}' --user '{"skillOverrides":"off"}' --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run py merge-settings --ours '{"hooks":{}}' --user '{"model":"m"}' --out "$T/out2.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/out2.json" 'sorted(d)')" = "['hooks', 'model']" ]
}

@test "merge-settings: our statusLine only when theirs has none; theirs, even an odd one, is kept as it is (#287)" {
  local ours='{"hooks":{},"statusLine":{"type":"command","command":"bash s.sh r","refreshInterval":1}}'
  run py merge-settings --ours "$ours" --user '{"model":"m"}' --out "$T/out.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/out.json" 'd["statusLine"], d["model"]')" = "({'type': 'command', 'command': 'bash s.sh r', 'refreshInterval': 1}, 'm')" ]
  run py merge-settings --ours "$ours" --user '{"statusLine":{"type":"command","command":"mine"}}' --out "$T/out2.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/out2.json" 'd["statusLine"]')" = "{'type': 'command', 'command': 'mine'}" ]
  run py merge-settings --ours "$ours" --user '{"statusLine":null}' --out "$T/out3.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/out3.json" 'd["statusLine"]')" = "None" ]
}

@test "forget-profile: oauthAccount.profileFetchedAt becomes 0, by a rename that keeps the file's mode; the other keys stay (#355)" {
  printf '%s' '{"oauthAccount":{"organizationName":"X","profileFetchedAt":123},"projects":{"/p":{"t":1}}}' >"$T/c.json"
  chmod 640 "$T/c.json"
  local ino
  ino="$(stat -c %i "$T/c.json")"
  run py forget-profile "$T/c.json"
  [ "$status" -eq 0 ]
  [ "$(pyget "$T/c.json" 'd["oauthAccount"]["profileFetchedAt"]')" = 0 ]
  [ "$(pyget "$T/c.json" 'd["oauthAccount"]["organizationName"], d["projects"]["/p"]["t"]')" = "('X', 1)" ]
  [ "$(pyget "$T/c.json" '"profileFetchedAt" in d')" = False ] # not added at the top
  [ "$(stat -c %a "$T/c.json")" = 640 ]
  [ "$(stat -c %i "$T/c.json")" != "$ino" ] # renamed over, not rewritten in place
  # no temporary file left beside it
  [ "$(find "$T" -maxdepth 1 -name '.forget-profile.*' | wc -l)" -eq 0 ]
}

@test "forget-profile: no oauthAccount, none in it, or 0 already, leaves the file as it is; a missing file is no error and is not made (#355)" {
  printf '%s' '{"projects":{}}' >"$T/n.json"
  local ino
  ino="$(stat -c %i "$T/n.json")"
  run py forget-profile "$T/n.json"
  [ "$status" -eq 0 ]
  [ "$(stat -c %i "$T/n.json")" = "$ino" ]
  printf '%s' '{"oauthAccount":{"organizationName":"X"}}' >"$T/c.json"
  cp "$T/c.json" "$T/before"
  ino="$(stat -c %i "$T/c.json")"
  run py forget-profile "$T/c.json"
  [ "$status" -eq 0 ]
  cmp "$T/c.json" "$T/before"
  [ "$(stat -c %i "$T/c.json")" = "$ino" ]
  printf '%s' '{"oauthAccount":{"organizationName":"X","profileFetchedAt":0}}' >"$T/z.json"
  ino="$(stat -c %i "$T/z.json")"
  run py forget-profile "$T/z.json"
  [ "$status" -eq 0 ]
  [ "$(stat -c %i "$T/z.json")" = "$ino" ]
  run py forget-profile "$T/none.json"
  [ "$status" -eq 0 ]
  [ ! -e "$T/none.json" ]
}

@test "forget-profile: a top-level profileFetchedAt is not Claude Code's key and is left as it is (#355)" {
  printf '%s' '{"profileFetchedAt":123,"projects":{}}' >"$T/t.json"
  cp "$T/t.json" "$T/before"
  local ino
  ino="$(stat -c %i "$T/t.json")"
  run py forget-profile "$T/t.json"
  [ "$status" -eq 0 ]
  cmp "$T/t.json" "$T/before"
  [ "$(stat -c %i "$T/t.json")" = "$ino" ]
}

@test "forget-profile: a file that is not JSON is left as it is, and said, exit 1 (#355)" {
  printf 'not json' >"$T/bad.json"
  run py forget-profile "$T/bad.json"
  [ "$status" -eq 1 ]
  [[ "$output" == *"not JSON, left as it is"* ]]
  [ "$(cat "$T/bad.json")" = "not json" ]
}

@test "a call it does not understand is a usage error, exit 2" {
  run py
  [ "$status" -eq 2 ]
  run py config-view only-one --project /p
  [ "$status" -eq 2 ]
  [[ "$output" == *"profile.py config-view SOURCE VIEW --project DIR"* ]]
  run py bogus
  [ "$status" -eq 2 ]
}
