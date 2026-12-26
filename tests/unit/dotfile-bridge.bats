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
[[ "\$2" != dotfile ]] || printf '%s\n' "\${@:5}" >"$H/words" # what it is to bring beside the files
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

# words -- those of the last question, up to the profiles' names
words() { sed '/^--$/,$d' "$H/words" | paste -sd' '; }

@test "one question an invocation, with the role's agent and the logins it will ask for: a launch on the base, on the file's account and on the line's; --status; --list; none for what reads no file (T103)" {
  login "$H/home/.claude"
  login "$H/home/.local/state/agent-sandbox/claude/accounts/work"
  asb claude --version # no file
  [ "$status" -eq 0 ]
  [ "$RAN" = dotfile ]
  [ "$(words)" = "whose=launch profile=claude" ]
  printf '[sandbox]\nrole = r\n[agent:r]\ncommand = claude --version\naccount = work\n[deny]\nx.example\n' >"$D"
  approve
  local w
  for w in "claude --version" ""; do # the agent typed; the file's
    # shellcheck disable=SC2086 # the words, split
    asb $w
    [ "$status" -eq 0 ]
    [ "$RAN" = dotfile ]
    [[ "$(setenv_value CLAUDE_CONFIG_DIR)" == "$H/home/.claude" ]]
    argv_has --bind "$H/home/.local/state/agent-sandbox/claude/accounts/work"
  done
  asb --status # of a role that has run: its file and its login in one start
  [ "$status" -eq 0 ]
  [[ "$output" == *"account: work "*", login due "*" (in 3 days)"* ]]
  [ "$RAN" = dotfile ]
  [ "$(words)" = "whose=status" ]
  run_engine AGENT_SANDBOX_ROLE=r -- asb --status # a role that the environment names
  [ "$(words)" = "whose=status role=r" ]
  : >"$H/ran"
  run_engine -- asb --roles a r --agent a=claude --agent r=claude # each of several, in the one start
  [[ "$output" == *"role 'a' matches no role section"* ]]
  [ "$(words)" = "whose=roles role=a role=r agent=a=claude agent=r=claude" ]
  [ "$(grep -c dotfile "$H/ran")" -eq 1 ]
  asb --role x --account x=work claude --version
  [ "$status" -ne 0 ] # no section names x
  [ "$(words)" = "whose=launch role=x profile=claude account=x=work" ]
  asb --account - claude --version
  [ "$status" -eq 0 ]
  [ "$RAN" = dotfile ]
  asb --list
  [[ "$output" == *", base, login due in "*" days"* ]]
  [ "$RAN" = dotfile ]
  [ "$(words)" = whose=here ]
  login "$H/home/.local/state/agent-sandbox/claude/accounts/other"
  asb --account r=other claude --version # so that --list has two logins, in the one start
  asb --list
  [ "$(grep -c "login due in" <<<"$output")" -ge 2 ]
  [ "$RAN" = dotfile ]
  asb --profile claude --exec true
  [ "$(words)" = "whose=launch profile=claude" ]
  asb "$H/bin/claude" --version # the command as a path
  [ "$(words)" = "whose=launch profile=claude" ]
  for w in "--check claude" --trust "--role r --shutdown" "--role r --delete" "--apply [deny] y.example"; do # none of these reads a login
    # shellcheck disable=SC2086 # the words, split
    asb $w
    [[ "$RAN" = dotfile || "$w" = --apply* ]] # which asks about the file it made too
    [[ "$(words)" != *whose=* ]]
  done
  asb --engine-help
  [ -z "$RAN" ]
  asb --init github --no-env
  [ "$RAN" = init ]
}

@test "a restart marker asks one question for its role's agent, in the host side's process, which has asked none (T103)" {
  printf '[agent:r]\naccount = work\naccounts = a b\n' >"$D"
  local call
  # shellcheck disable=SC2016 # expanded by the inner bash
  for call in '_as_roles_account_now "$2" r ""' '_as_roles_account_ok "$2" r c - claude shared || echo "$_ra_why"'; do
    : >"$H/ran"
    # shellcheck disable=SC2016 # expanded by the inner bash
    run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX_TEST_PYTHON="$H/py-stub" \
      bash -c 'source "$1"; engine="$1" invoked=asb profile_dir="${1%/*}/profiles"; '"$call" _ "${ENGINE:?}" "$PROJ"
    [[ "$output" == "on the account 'work'" || "$output" == *"([agent:r] accounts = a b)"* ]]
    [ "$(grep -c dotfile "$H/ran")" -eq 1 ]
  done
}

@test "--list asks of each profile what its dot-file says, and sources no script (T103)" {
  mkdir -p "$H/profiles"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles/claude"
  printf 'echo x >>"%s"\n' "$H/sourced" >>"$H/profiles/claude/profile.sh"
  login "$H/home/.claude"
  local w
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --role r claude --version
  [ -s "$H/sourced" ] # a launch does
  for w in "--list" "--list-all"; do
    rm -f "$H/sourced"
    # shellcheck disable=SC2086 # the words, split
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb $w
    [ "$status" -eq 0 ]
    [[ "$output" == *"login due in 3 days"* ]] # which its facts say how to read
    [ ! -e "$H/sourced" ]
  done
}

@test "every form of the line is held against the roles --roles opens, not the last alone (T103)" {
  asb --roles r --agent q=claude --agent r=claude --account r=-
  [ "$status" -eq 2 ]
  [[ "$output" == *"--agent q=claude: 'q' matches none of the roles --roles opens (r); nothing was opened"* ]]
}

@test "a role's agent that Python cannot give stops what needs it: the levels, and a restart marker's account; and a question asked meanwhile leaves the file that is current as it was (T103)" {
  source_engine
  # shellcheck disable=SC2034 # the engine's, by dynamic scope
  local profile=claude invoked=asb profile_dir="${ENGINE%/*}/profiles" engine="$ENGINE"
  profile_effort_args() { echo "effort given: $1"; }
  profile_auto_compact_args() { echo "auto-compact given: $1"; }
  printf '[agent]\neffort = high\n' >"$D"
  # shellcheck disable=SC2034 # _as_role_agent's
  local -A _ra=()
  local _dp_place="" _dp_role="" _ra_why="" _ra_note=""
  _as_df_cur="7 9"
  _as_dotfile_place "$D"
  [ -n "$_dp_place" ]
  _as_role_agent unforeseen "$_dp_place"
  [ "${_ra[effort]}" = high ]
  [ "$_as_df_cur" = "7 9" ]
  local f
  # shellcheck disable=SC2317,SC2329 # what they all ask
  eval "_as_role_agent() { return 1; }"
  for f in _as_effort_resolve _as_auto_compact_resolve _as_context_levels_resolve _as_effort_apply _as_auto_compact_apply; do
    run "$f" r "$_dp_place"
    [ "$status" -eq 1 ] || {
      echo "$f: $status"
      return 1
    }
    [ -z "$output" ]
  done
  for f in _as_agent_resolve _as_account_resolve; do # nor is a launch run on the base for want of an answer
    run "$f" r "$_dp_place"
    [ "$status" -eq 2 ]
  done
  if _as_roles_account_ok "$PROJ" r c - claude shared; then return 1; fi
  [ "$_ra_why" = "asb could not read which accounts .agent-sandbox lists for role 'r'" ]
}

@test "an --agent or an --account that is none is refused, 2, before the review asks about the file and before anything is made; which of two faults of a line is said (T103)" {
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  printf '[agent]\ncommand = claude -u\n' >"$D"
  local w before wide=$'\u3000'
  before="$(find "$H/home" "$PROJ" | sort)"
  for w in "--agent|a b|--agent 'a b': AGENT is one word" "--agent=|x|--agent '': AGENT is one word" "--account|a/b|--account 'a/b': 'a/b' is not an account name" \
    "--account|a b=c|--account 'a b=c': 'a b' is not a role or a glob of roles" "--agent|x${wide}y|AGENT is one word"; do
    local f="${w%%|*}" v="${w#*|}"
    v="${v%%|*}"
    if [[ "$f" == *= ]]; then run_engine_tty 'y\n' -- asb --role r "$f"; else run_engine_tty 'y\n' -- asb --role r "$f" "$v"; fi
    [ "$status" -eq 2 ]
    [[ "$output" == *"${w##*|}"* && "$output" != *"approve this"* ]] || {
      echo "$w: $output"
      return 1
    }
  done
  [ "$(find "$H/home" "$PROJ" | sort)" = "$before" ]
  # the options are read to their end first: a fault of theirs is said, and not the form's before it
  asb --agent 'a b' --overlay
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --overlay needs a value (auto or off)" ]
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

@test "with no answer --status and --shutdown act on the default agent, whatever --agent names; a launch refuses (T103)" {
  engine_bg -- asb --agent claude --role r
  printf '#!/bin/bash\nexit 1\n' >"$H/instead"
  chmod +x "$H/instead"
  asb --agent r=claude --role r
  [ "$status" -eq 1 ]
  asb --agent other --role r --status
  [ "$status" -eq 0 ]
  [[ "$output" == *"asb's Python could not say"* ]]
  [[ "$output" == *"role 'r' of "*": running since "* ]]
  asb --agent other --role r --shutdown
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'r': ended"* ]]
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
