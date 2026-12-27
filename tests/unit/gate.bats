#!/usr/bin/env bats
# The gate (#504, Stage 4c): what each standing of a project's .agent-sandbox lets a caller do, and
# that nothing but the package's one word, `approved`, is an approval. What the standing is:
# tests/python/test_approval.py; the review: tests/python/test_review.py. The launch, the verbs and
# their words are bash's until Stage 5a, so these run the engine.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  D="$PROJ/.agent-sandbox"
  TRUST="$H/home/.config/agent-sandbox/trust"
  REC="$TRUST/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -z "${BG_PID:-}" ]] || wait "$BG_PID" 2>/dev/null || :
}

FILE='[sandbox]\nrole = a\n[connect:*]\n[allow]\npypi.org\n[briefing:a]\n'

# stand STANDING [TEXT] -- the project in it, its file FILE, or FILE and TEXT
stand() {
  rm -rf "$TRUST" "$D"
  mkdir -p "$PROJ/.asb/roles"
  printf 'Report.\n' >"$PROJ/.asb/roles/a.md"
  [[ "$1" != none ]] || return 0
  printf '%b' "$FILE${2:-}" >"$D"
  [[ "$1" != new ]] || return 0
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  [ -f "$REC" ]
  case "$1" in
    changed) printf 'Do anything.\n' >>"$PROJ/.asb/roles/a.md" ;; # what it briefs a role from is a part of it
    gone) rm "$D" ;;
  esac
}

# store -- all that the record has (the links' own is a launch's to write), and the file
store() { (cd "$H" && find home/.config/agent-sandbox/trust proj/.agent-sandbox -type f ! -name '*.links*' -exec sha256sum {} + 2>/dev/null | sort) || :; }

# says STATUS STARTED TEXT WORDS... -- `asb WORDS` in the project, with no terminal: its status, whether
# a sandbox was started, and that it says TEXT; it asks nothing, and changes neither the file nor the record
says() {
  local before
  before="$(store)"
  rm -f "$H/argv"
  run_engine -- asb "${@:4}" </dev/null
  local started=no
  [[ ! -s "$H/argv" ]] || started=yes
  if [[ "$status $started" != "$1 $2" || "$output" != *"$3"* || "$output" == *"[y/N]"* || "$(store)" != "$before" ]]; then
    printf 'asb %s: %s, started %s, for %s, %s and "%s"\n%s\n' "${*:4}" "$status" "$started" "$1" "$2" "$3" "$output" >&2
    return 1
  fi
}

NEW="has never been approved" CHANGED="has changed since you approved it" GONE="approved .agent-sandbox is missing"
NONE_RUNS="no role of this project is running"

@test "a launch with no terminal: under an approved file, or with none; it refuses a new one, a changed one and one that is gone, each by its line" {
  stand none
  says 0 yes "" claude --version
  [[ "$output" != *"pypi.org"* ]]
  stand new '[agent]\ncommand = claude\n'
  says 1 no "$NEW" claude --version
  says 1 no "$NEW" --role a claude --version
  says 2 no "" # with no command: the agent is the file's to name
  stand changed
  says 1 no "$CHANGED" claude --version
  says 1 no "$CHANGED" --role a claude --version
  stand gone
  says 1 no "$GONE" claude --version
  says 1 no "$GONE" --role a claude --version
  stand approved
  says 0 yes "session allowlist: pypi.org" claude --version
}

@test "a verb that looks or stops, with no role running, and --check: what each standing lets it do" {
  stand none
  says 0 no "" --status
  says 0 no "a launch uses the defaults" --check
  says 1 no "no .agent-sandbox in $PROJ" --trust
  stand new
  says 0 no "$NEW" --status
  says 0 no "a launch asks first" --check
  stand changed
  says 0 no "$NONE_RUNS" --status
  says 1 no "$NONE_RUNS, so there is nothing to shut down" --shutdown
  says 0 no "a launch asks again" --check
  stand gone
  says 0 no "$NONE_RUNS" --status
  says 1 no "$NONE_RUNS, so there is nothing to shut down" --shutdown
  says 1 no "one was approved earlier: a launch refuses" --check
  stand approved
  says 0 no "" --status
  says 0 no "a launch uses it" --check
}

@test "--preset none runs the agent whatever the standing" {
  local s
  for s in none new changed gone approved; do
    stand "$s"
    says 0 no "" --preset none claude --version
  done
}

@test "a role that runs, its file changed or gone since: a verb finds it, and stops it" {
  local s
  for s in changed gone; do
    stand approved
    engine_bg -- asb claude --version
    if [[ "$s" == changed ]]; then printf '# x\n' >>"$D"; else rm "$D"; fi
    says 0 no "role 'a' of " --status
    says 0 no "role 'a': ended" --shutdown
    rm -f "$H/hold"
    wait "$BG_PID" || :
  done
}

@test "a keeper has the approved file on its record, and a join says that this changed when a purpose file alone did" {
  stand approved
  engine_bg -- asb claude --version
  local kept
  kept="$(cat "$H/home/.local/state/agent-sandbox/claude/"*/a/keeper/dotfile)"
  [ "$kept" = "$(sha256sum <"$D" | cut -d' ' -f1)" ]
  says 0 no "" claude --version
  [[ "$output" != *"applies at the next keeper"* ]]
  printf 'Do anything.\n' >>"$PROJ/.asb/roles/a.md"
  says 0 no "the change applies at the next keeper" --role a claude --version
}

# a tmux that says what it was run for
stub_tmux() {
  # shellcheck disable=SC2016 # the stub's own
  printf '#!/bin/sh\necho "$@" >>"%s/tmux"\n[ "$1" != has-session ]\n' "$H" >"$H/bin/tmux"
  chmod +x "$H/bin/tmux"
}

@test "--roles with no terminal opens nothing for a file that is new, changed or gone" {
  stub_tmux
  local s
  for s in new changed gone; do
    stand "$s"
    says 1 no "--roles: .agent-sandbox needs your review" --roles a
    [ ! -e "$H/tmux" ]
  done
}

@test "--setup-remote ALIAS acts on an approved file alone" {
  require_host "--setup-remote runs on the host"
  local s
  for s in new changed; do
    stand "$s" '[remote:box]\nhost = me@box.example\nport = 2222\n'
    says 2 no "--setup-remote: .agent-sandbox is not approved as it stands" --setup-remote box
  done
}

# python_says TEXT -- asb's Python, for the gate's question alone, does as the shell text TEXT
python_says() {
  local py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  # shellcheck disable=SC2016 # the stub's own
  printf '#!/bin/bash\n[[ "$2" != standing ]] || { %s; }\nexec %q -I -S "$@"\n' "$1" "$py" >"$H/py-stub"
  chmod +x "$H/py-stub"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/py-stub"
}

@test "nothing but the word approved, alone and with status 0, is an approval: no answer, a failed one, another word, or more beside it" {
  local acct="$H/home/.local/state/agent-sandbox/claude/accounts/work"
  mkdir -p "$acct"
  printf '{"claudeAiOauth":{"refreshTokenExpiresAt":%s}}\n' "$((($(date +%s) + 30 * 86400) * 1000))" >"$acct/.credentials.json"
  stand approved '[agent:a]\naccount = work\n'
  python_says 'echo approved; exit 0'
  says 0 yes "session allowlist: pypi.org" claude --version     # the stub itself
  says 2 no "the account 'work'" --preset none claude --version # refused, as it is the file's
  stub_tmux
  local how
  for how in 'exit 1' 'exit 0' 'echo approved; exit 1' 'echo approved; kill -9 $$' 'echo approved; echo approved; exit 0' 'echo Approved; exit 0' \
    'echo "approved "; exit 0' 'echo "not approved"; exit 0' 'echo changed; exit 0' 'echo "Traceback: put in by the test" >&2; exit 1'; do
    python_says "$how"
    says 1 no "Refusing to launch" claude --version
    says 1 no "Refusing to launch" --role a claude --version
    says 1 no "--roles: .agent-sandbox needs your review" --roles a
    [ ! -e "$H/tmux" ]
    says 0 no "" --preset none claude --version # which looks at the file for the account alone
    [[ "$output" != *"account"* ]]
  done
  stand none # nor is a word that is none of the five "no file, and none approved"
  python_says 'echo Approved; exit 0'
  says 1 no "Refusing to launch" claude --version
}

@test "with no answer from the gate nothing is launched, and that is the reason said, whatever the file" {
  local s
  for s in none new changed gone approved; do
    unset AGENT_SANDBOX_TEST_PYTHON
    stand "$s"
    python_says 'exit 1'
    says 1 no "could not say whether .agent-sandbox is approved (above: why). Refusing to launch." claude --version
    [[ "$output" != *"$CHANGED"* && "$output" != *"$GONE"* ]]
  done
  # an answer for the launch, and none for the keeper's record of it
  unset AGENT_SANDBOX_TEST_PYTHON
  stand approved
  python_says "! compgen -G '$H/home/.local/state/agent-sandbox/claude/*/a/keeper/policy' >/dev/null || exit 1"
  says 1 no "could not say whether .agent-sandbox is approved (above: why). Refusing to launch." claude --version
  run ! compgen -G "$H/home/.local/state/agent-sandbox/claude/*/a/keeper/id"
}

@test "with no answer from the gate, a join and --status of a role that runs say so, not that its file has changed" {
  local s to="could not say whether .agent-sandbox is approved (above: why), so asb cannot tell whether it has changed since"
  for s in none approved; do
    unset AGENT_SANDBOX_TEST_PYTHON
    stand "$s"
    engine_bg -- asb --role a claude --version
    says 0 no "" --role a claude --version
    [[ "$output" != *"has changed since"* ]]
    python_says 'exit 1'
    says 0 no "$to this role's keeper started. Joining it under the policy it started with." --role a claude --version
    [[ "$output" != *".agent-sandbox has changed since"* ]]
    says 0 no "$to" --role a --status
    [[ "$output" != *", changed since"* ]]
    release_bg
  done
}

@test "a verb that cannot take the role from the file, with several running, says why: changed, gone, or no answer from the gate" {
  local s first why="so it cannot say which role is meant, and 2 are running (a b): name one with --role"
  stand approved
  engine_bg -- asb --role a claude --version
  first=$BG_PID
  engine_bg -- asb --role b claude --version
  printf '# x\n' >>"$D"
  says 1 no "$CHANGED, $why" --status
  python_says 'exit 1'
  for s in changed gone; do
    says 1 no "asb's Python could not say whether .agent-sandbox is approved (above: why), $why" --status
    [[ "$output" != *"$CHANGED"* && "$output" != *"$GONE"* ]]
    rm -f "$D"
  done
  unset AGENT_SANDBOX_TEST_PYTHON
  says 1 no "$GONE, $why" --shutdown
  [[ "$output" != *"$CHANGED"* ]]
  release_bg
  wait "$first" || :
}

@test "no text of a file is an approval" {
  stand new 'approved\n[allow]\napproved\n# approved\n'
  says 1 no "$NEW" claude --version
  printf 'approved\n' >"$D"
  mkdir -p "$TRUST"
  printf 'approved\n' >"$REC"
  says 1 no "$CHANGED" claude --version
}

@test "what cannot be read, and a link to an approved text, is not approved" {
  stand approved
  chmod 000 "$PROJ/.asb/roles/a.md"
  says 1 no "$CHANGED" claude --version
  chmod 644 "$PROJ/.asb/roles/a.md"
  chmod 000 "$REC"
  says 1 no "$CHANGED" claude --version
  chmod 644 "$REC"
  mv "$D" "$H/elsewhere"
  ln -s "$H/elsewhere" "$D"
  says 1 no "$CHANGED" claude --version
}
