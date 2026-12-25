#!/usr/bin/env bats
# The engine and what a .agent-sandbox says (#504, Stage 4a): it asks asb's Python, once an
# invocation, and with no answer there is no policy. What the answer is: tests/python/
# test_policy.py. Goes with the bridge, at Stage 5a.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$H/proj"
  D="$PROJ/.agent-sandbox"
  # the engine's Python, by the only way to replace it: what it is run for goes to $H/ran,
  # a word a line, and for `dotfile` $H/instead runs in its place, when it is there
  cat >"$H/py-stub" <<X
#!/bin/bash
case "\$1" in *__main__.py) echo "\$2" ;; *) echo other ;; esac >>"$H/ran"
[[ "\$2" != dotfile ]] || echo "\$5" >"$H/whose" # whose logins' dates it is to bring
[[ "\$2" != dotfile || ! -x "$H/instead" ]] || exec "$H/instead" "\$@"
exec "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" -I "\$@"
X
  chmod +x "$H/py-stub"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/py-stub"
}

teardown() { # a background launch has ended before its directory goes
  rm -f "$H/hold" 2>/dev/null
  [[ -z "${BG_PID:-}" ]] || wait "$BG_PID" 2>/dev/null || :
}

# asb ARGS... -- run it in the project; what its Python was run for, in RAN
asb() {
  : >"$H/ran"
  rm -f "$H/argv"
  run_engine -- asb "$@" </dev/null
  RAN="$(grep -v other "$H/ran" | paste -sd' ')"
}

approve() {
  engine_cmd
  bash -c 'cd "$1" && printf "y\n" | env -i HOME="$2" PATH="$3" "${@:4}" --trust >/dev/null 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
}

login() { # DIR -- a login there, due in 3 days
  mkdir -p "$1"
  printf '{"claudeAiOauth":{"refreshTokenExpiresAt":%s}}\n' "$((($(date +%s) + 3 * 86400) * 1000))" >"$1/.credentials.json"
}

@test "one question an invocation, and the login's date comes with it: a launch on the base, on the file's account and on the line's; --list; none for what reads no file" {
  login "$H/home/.claude"
  login "$H/home/.local/state/agent-sandbox/claude/accounts/work"
  asb claude --version # no file
  [ "$status" -eq 0 ]
  [ "$RAN" = dotfile ]
  printf '[sandbox]\nrole = r\n[agent:r]\naccount = work\n[deny]\nx.example\n' >"$D"
  approve
  asb claude --version
  [ "$status" -eq 0 ]
  [ "$RAN" = dotfile ]
  asb --role x --account x=work claude --version
  [ "$status" -ne 0 ] # no section names x
  asb --account - claude --version
  [ "$status" -eq 0 ]
  [ "$RAN" = dotfile ]
  asb --list
  [[ "$output" == *", base, login due in "*" days"* ]]
  [ "$RAN" = dotfile ]
  [ "$(cat "$H/whose")" = here ]
  local w
  for w in "--check claude" --trust; do # a review reads no login
    # shellcheck disable=SC2086 # the words, split
    asb $w
    [ "$RAN" = dotfile ]
    [ -z "$(cat "$H/whose")" ]
  done
  asb --engine-help
  [ -z "$RAN" ]
  asb --init github --no-env
  [ "$RAN" = init ]
}

@test "with no answer there is no policy: Python that fails, or says less than it was asked, stops a launch, the review and an approval, and records nothing" {
  printf '[net]\nmode = none\n[briefing:r]\n' >"$D"
  approve
  local rec how w before
  rec="$(echo "$H/home/.config/agent-sandbox/trust/"*.approved)"
  [ -f "$rec" ]
  before="$(cat "${rec%.approved}")"
  for how in 'echo "Traceback: put in by the test" >&2; exit 1' 'printf "%s\0" - end ""' 'exit 0'; do
    printf '#!/bin/bash\n%s\n' "$how" >"$H/instead"
    chmod +x "$H/instead"
    for w in "claude --version" "--role r claude" "--check" "--trust" "--apply [allow] c.example"; do
      # shellcheck disable=SC2086 # the words, split
      asb $w
      [ "$status" -eq 1 ]
      [[ "$output" == *"asb's Python could not say what .agent-sandbox says"* ]]
      [ ! -s "$H/argv" ]
    done
    approve || :
    [ "$(cat "${rec%.approved}")" = "$before" ]
  done
  [ "$(cat "$D")" = $'[net]\nmode = none\n[briefing:r]' ]
}

@test "an approval's digest fails when the purpose files cannot be listed: never one without them" {
  source_engine
  mkdir -p "$PROJ/.asb/roles"
  echo "be good" >"$PROJ/.asb/roles/r.md"
  printf '[briefing:r]\n' >"$D"
  local with
  with="$(_as_trust_digest "$PROJ" "$D")"
  [ -n "$with" ]
  [ "$with" != "$(_as_sha256_file "$D")" ]
  _as_dotfile_ask() { return 1; }
  run _as_trust_digest "$PROJ" "$D"
  [ "$status" -ne 0 ]
  [ -z "$output" ]
}

@test "a step sets a variable of a dot-file's and no other" {
  source_engine
  local what
  # shellcheck disable=SC2016 # not to be run
  for what in =PATH +_as_df_steps '=_df_net_mode[$(touch x)]' =_dfx "=_df_A" =; do
    _as_df_steps=(- "$what" /nowhere) _as_df_cur="0 3"
    run _as_dotfile_play -
    [ "$status" -eq 1 ]
    [ "$output" = "agent-sandbox: internal: asb's Python named '$what', which is no variable of a dot-file's" ]
  done
  local _df_net_mode="" _df_hosts_seen=" a"
  local -a _df_allow=(a)
  _as_df_steps=(- "=_df_net_mode" strict - ._df_hosts_seen " b" - +_df_allow "b c") _as_df_cur="0 9"
  _as_dotfile_play -
  [ "$_df_net_mode|$_df_hosts_seen|${_df_allow[*]}|${#_df_allow[@]}" = "strict| a b|a b c|2" ]
}

@test "why a file is refused is said of plain text alone: one with a control character gets that refusal, and its bytes reach no terminal" {
  printf '[deny:!(\033[2J)]\nx.example\n' >"$D"
  local w
  for w in "claude --version" --check --trust --list "--profile claude --shutdown"; do
    # shellcheck disable=SC2086 # the words, split
    asb $w
    [[ "$output" == *".agent-sandbox contains control characters"* ]]
    [[ "$output" != *$'\033'* ]]
  done
}

@test "--apply of a section that is refused says why it is not approved" {
  printf '[allow]\na.example\n' >"$D"
  approve
  asb --apply '[deny:!(x)]' b.example
  [ "$status" -eq 1 ]
  [[ "$output" == *"the role glob '!(x)' uses an extended pattern"*"not approved"* ]]
}

@test "a running role is stopped, and looked at, when Python cannot answer" {
  engine_bg -- asb claude --version
  printf '#!/bin/bash\nexit 1\n' >"$H/instead"
  chmod +x "$H/instead"
  asb --profile claude --status
  [ "$status" -eq 0 ]
  [[ "$output" == *"running"* && "$output" != *"not running"* ]]
  asb --profile claude --shutdown
  [ "$status" -eq 0 ]
  [[ "$output" != *"is not running"* ]]
  rm "$H/instead"
  asb --profile claude --status
  [[ "$output" == *"not running"* ]]
}

@test "a file that changes after the first question is asked about again: with no answer then, or a refusal, nothing is launched" {
  local how rec
  rec="$H/home/.config/agent-sandbox/trust/$(printf '%s' "$(cd "$PROJ" && pwd -P)" | sha256sum | cut -d' ' -f1)"
  mkdir -p "${rec%/*}"
  # the first digest after the first question finds another file there: the approved one
  cat >"$H/bin/sha256sum" <<X
#!/bin/bash
[ ! -e "$H/once" ] || [ ! -e "$H/next" ] || mv "$H/next" "$D"
PATH=/usr/bin:/bin exec sha256sum "\$@"
X
  # Python answers once; after that it does as HOW says
  cat >"$H/instead" <<X
#!/bin/bash
[ ! -e "$H/once" ] || [ ! -e "$H/fails" ] || exit 1
touch "$H/once"
exec "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" -I "\$@"
X
  chmod +x "$H/bin/sha256sum" "$H/instead"
  for how in fails refused; do
    rm -f "$H/once" "$H/fails"
    printf '[net]\nmode = none\n' >"$H/next"
    if [ "$how" = fails ]; then touch "$H/fails"; else printf '[deny:!(x)]\nb.example\n' >>"$H/next"; fi
    sha256sum <"$H/next" | cut -d' ' -f1 >"$rec"
    printf '[allow]\na.example\n' >"$D"
    asb claude --version
    [ ! -e "$H/next" ] # it was there
    [ "$status" -eq 1 ]
    [ ! -s "$H/argv" ]
    [[ "$how" = fails || "$output" == *"uses an extended pattern"* ]]
  done
}

@test "a running role is looked at and stopped under an approved file that asb refuses now, and under one Python has no answer for" {
  local how rec
  rec="$H/home/.config/agent-sandbox/trust/$(printf '%s' "$(cd "$PROJ" && pwd -P)" | sha256sum | cut -d' ' -f1)"
  for how in fails refused; do
    printf '[allow]\na.example\n[sandbox]\nrole = r\n[deny:r]\nb.example\n' >"$D"
    approve
    engine_bg -- asb claude --version
    if [ "$how" = fails ]; then
      printf '#!/bin/bash\nexit 1\n' >"$H/instead"
      chmod +x "$H/instead"
    else # approved by an asb that read it
      printf '[sandbox]\nrole = r\n[deny:!(x)]\nb.example\n' >"$D"
      sha256sum <"$D" | cut -d' ' -f1 >"$rec"
    fi
    asb --profile claude --status
    [ "$status" -eq 0 ]
    [[ "$output" == *"role 'r' of "*": running since "* ]]
    asb --profile claude --shutdown
    [ "$status" -eq 0 ]
    [[ "$output" == *"role 'r': ended"* ]]
    rm -f "$H/instead" "$H/hold"
    wait "$BG_PID" || : # before the next one takes its place
  done
}
