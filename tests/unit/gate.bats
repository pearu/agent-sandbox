#!/usr/bin/env bats
# The gate (#504, Stage 4c and 5a): what each standing of a project's .agent-sandbox lets a caller do, and
# that with no answer from the package, or one that is not whole, nothing is launched. What the standing is:
# tests/python/test_approval.py; what a launch goes by: tests/python/test_launch.py; the review: tests/python/test_review.py. The verbs'
# dispatch and the keeper are bash's, so these run the engine.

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
UNAPPROVED=".agent-sandbox, or a purpose file it names, is not approved as it is now"
NONE_RUNS="no role of this project is running"

@test "under a file that is not in force nothing starts, is deleted or reset, whatever else is on the line: a verb's word, -h or --help" {
  local s why line kept
  stand approved
  run_engine -- asb claude --version
  kept="$(echo "$H/home/.local/state/agent-sandbox/claude/"*/a)/skills/own/MINE"
  mkdir -p "${kept%/*}"
  : >"$kept"
  for s in new changed gone; do
    stand "$s"
    case "$s" in new) why="$NEW" ;; changed) why="$CHANGED" ;; gone) why="$GONE" ;; esac
    for line in "--delete" "--delete claude agents" "--delete claude stop x" "--delete -h" "--reset skills" "--reset skills claude agents" "--reset skills --help" "--summarize -h" \
      "--profile claude -h" "--profile claude --help" "--profile claude --exec -h"; do
      # shellcheck disable=SC2086 # the words, split
      says 1 no "$why" --role a $line
      [ -e "$kept" ]
    done
  done
}

@test "--check with -h after it is of the role that the line names" {
  printf '[connect:b]\n' >"$D"
  says 0 no "role b (--role)" --role b --check -h
  says 1 no "role 'z' matches no role section" --role z --check -h
}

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
  local s
  for s in none new changed gone approved; do # a role that is named, and does not run
    stand "$s"
    says 0 no "role 'a' of $PROJ: not running" --role a --status
    [[ "$output" != *"Refusing"* ]]
    case "$s" in
      new) [[ "$output" == *"$NEW; this command does not need it."* ]] ;;
      changed | gone) [[ "$output" == *"$UNAPPROVED; this command does not need it."* ]] ;;
      *) [[ "$output" != *"does not need it"* ]] ;;
    esac
    says 0 no "not running" --role a --shutdown
  done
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

@test "a keeper has the approved file on its record; a join says that another is approved since, or that nothing is as it is now, a purpose file too, and never both" {
  stand approved
  engine_bg -- asb claude --version
  local kept
  kept="$(cat "$H/home/.local/state/agent-sandbox/claude/"*/a/keeper/dotfile)"
  [ "$kept" = "$(sha256sum <"$D" | cut -d' ' -f1)" ]
  says 0 no "" claude --version
  [[ "$output" != *"applies at the next keeper"* ]]
  local how changed=".agent-sandbox has changed since this role's keeper started"
  for how in purpose file forgotten gone; do
    case "$how" in
      purpose) printf 'Do anything.\n' >>"$PROJ/.asb/roles/a.md" ;;
      file) printf '# x\n' >>"$D" ;;
      forgotten) rm -r "$TRUST" ;;
      gone) printf 'x\n' >"$H/x" && mkdir -p "$TRUST" && cp "$H/x" "$REC" && rm "$D" ;;
    esac
    says 0 no "role 'a': $UNAPPROVED. Joining it under the policy it started with (1 other session of it still joined); review the file with asb --trust: what you approve applies at the next keeper, once nothing is joined." --role a claude --version
    [[ "$output" != *"$changed"* ]]
    says 0 no "; $UNAPPROVED: review it with asb --trust" --role a --status claude
  done
  rm "$REC" # none there, and none approved: the defaults are next
  says 0 no "$changed" --role a claude --version
  [[ "$output" != *"$UNAPPROVED"* ]]
  printf '%b# y\n' "$FILE" >"$D"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  says 0 no "$changed" --role a claude --version # another is approved
  [[ "$output" != *"$UNAPPROVED"* ]]
  says 0 no "), changed since" --role a --status claude
  release_bg
}

@test "a join of a role that started with no file says of one that is there now that it is not approved" {
  engine_bg -- asb claude --version
  printf '[allow]\npypi.org\n' >"$D"
  says 0 no "role 'default': $UNAPPROVED. Joining it" --role default claude --version
  says 0 no "none approved when it started; $UNAPPROVED" --role default --status claude
  release_bg
}

@test "a role is looked at, joined, ended, reset and deleted whatever became of its purpose file, which a line that starts a session, and --check, is refused for" {
  local how again a="$PROJ/.asb/roles/a.md" missing="is briefed from '.asb/roles/a.md' ([briefing]), which does not exist. Refusing"
  for how in gone directory control; do
    for again in 0 1; do # and approved so, but the last, which no review takes
      rm -rf "$a"
      stand approved
      engine_bg -- asb claude --version
      rm "$a"
      case "$how" in
        directory) mkdir "$a" ;;
        control) printf '\033x\n' >"$a" ;;
      esac
      if ((again)); then
        engine_cmd
        (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1) || [[ "$how" == control ]]
      fi
      rm -f "$H/join"
      says 0 no "running since" --role a --status
      says 0 no "running since" --status claude
      says 0 no "joining role 'a'" --role a claude --version
      [ -s "$H/join" ]
      [[ "$output" != *"without its purpose"* ]]
      says 0 no "role 'a': ended" --role a --shutdown
      release_bg
      if ((again)) && [[ "$how" != control ]]; then
        local w
        for w in "claude --version" "--profile claude --exec true" --check; do
          # shellcheck disable=SC2086 # the words, split
          says 1 no "$missing" --role a $w
        done
        for w in --status --shutdown "--reset projects" "--reset .asb/roles/a.md" --delete; do
          # shellcheck disable=SC2086 # the words, split
          says 0 no "role: a (--role)" --role a $w
          [[ "$output" != *"without its purpose"* ]]
        done
      else
        says 1 no "$CHANGED" --role a claude --version
      fi
    done
  done
}

@test "a role that runs is joined and ended also where the file, approved again, has no section for it any more" {
  stand approved
  engine_bg -- asb claude --version
  printf '[connect:b]\n[allow]\npypi.org\n' >"$D"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  says 0 no "joining role 'a'" --role a claude --version
  says 0 no "role 'a': ended" --role a --shutdown claude
  says 1 no "role 'a' matches no role section of .agent-sandbox (it has: b)" --role a claude --version
  release_bg
}

@test "the approval is found by the project's own path, also where the shell has it by a link" {
  stand approved
  ln -s "$PROJ" "$H/link"
  RUN_CWD="$H/link" run_engine PWD="$H/link" -- asb claude --version </dev/null
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ]
}

@test "with no agent on the line, a file that is not approved is said not to have been read" {
  local s
  for s in new changed; do
    stand "$s" '[agent]\ncommand = claude\n'
    says 2 no ".agent-sandbox is not approved, so it was not read"
  done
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

# python_says QUESTION BODY -- asb's Python, for QUESTION (the package's word for it), does as the shell text BODY says; `real` in it is the real one's answer
python_says() {
  local py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  # shellcheck disable=SC2016 # the stub's own
  printf '#!/bin/bash\nreal() { %q -I -S "${words[@]}"; }\nwords=("$@")\n[[ "$2" != %s ]] || { %s; }\nreal\n' "$py" "$1" "$2" >"$H/py-stub"
  chmod +x "$H/py-stub"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/py-stub"
}

NO_ANSWER="asb's Python could not say what .agent-sandbox says (above: why). Nothing is run on a policy that was not read."
NOT_TOLD="asb's Python could not say what runs of this project (above: why)."

@test "with no answer nothing is launched and nothing is joined, whatever the file, and that is the reason said" {
  local s
  for s in none new changed gone approved; do
    unset AGENT_SANDBOX_TEST_PYTHON
    stand "$s"
    python_says dotfile 'exit 1'
    says 1 no "$NO_ANSWER" claude --version
    says 1 no "$NO_ANSWER" --preset none claude --version
    [[ "$output" != *"$CHANGED"* && "$output" != *"$GONE"* && "$output" != *"$NEW"* ]]
  done
  python_says held 'exit 1'
  says 1 no "$NOT_TOLD" claude --version
  unset AGENT_SANDBOX_TEST_PYTHON
  engine_bg -- asb claude --version
  rm -f "$H/join"
  python_says dotfile 'exit 1'
  says 1 no "$NO_ANSWER" --role a claude --version
  python_says held 'exit 1'
  says 1 no "$NOT_TOLD" --role a claude --version
  [ ! -s "$H/join" ]
  says 0 no "" --role a --status claude # which names the role itself
  release_bg
}

@test "nothing of an answer that is cut short is taken: a line that stops, or looks at, what runs does not have its role from it" {
  local first k n
  stand approved # which names the role a
  engine_bg -- asb --role a claude --version
  first=$BG_PID
  engine_bg -- asb --role b claude --version
  python_says dotfile "real | tee '$H/whole'; exit 0"
  says 0 no "role 'a' of " --profile claude --status
  n=$(($(tr -dc '\0' <"$H/whole" | wc -c) / 3))
  for ((k = n - 13; k < n; k++)); do # the records of the project's file, and the one that closes them
    python_says dotfile "cat >/dev/null; head -z -n $((3 * k)) '$H/whole'; exit 0"
    says 1 no "so it cannot say which role is meant, and 2 are running (a b)" --profile claude --status
  done
  says 1 no "so it cannot say which role is meant, and 2 are running (a b)" --profile claude --shutdown
  release_bg
  wait "$first" || :
}

@test "with no answer a role's name that is none is still refused: it would lead to another project's stores" {
  local there r before
  stand approved
  engine_bg -- asb --role a claude --version
  there="$(cd "$H/home/.local/state/agent-sandbox/claude" && echo -*)"
  before="$(ls "$H/home/.local/state/agent-sandbox/claude/$there")"
  python_says dotfile 'exit 1'
  for r in "../$there/a" "a b"; do
    says 1 no "role (--role): '$r' is not a role name" --role "$r" --status claude
    says 1 no "role (--role): '$r' is not a role name" --role "$r" --shutdown claude
    run_engine AGENT_SANDBOX_ROLE="$r" -- asb --shutdown claude </dev/null
    [[ "$status" -eq 1 && "$output" == *"role (AGENT_SANDBOX_ROLE): '$r' is not a role name"* ]]
  done
  [ "$(ls "$H/home/.local/state/agent-sandbox/claude/$there")" = "$before" ]
  unset AGENT_SANDBOX_TEST_PYTHON
  says 0 no "running since" --role a --status claude
  release_bg
}

@test "in a directory that is gone nothing is launched, under --preset none too" {
  [[ -z "${AGENT_SANDBOX_KCOV:-}" ]] || skip "kcov cannot start there"
  engine_cmd
  local w
  for w in "claude --version" "--preset none claude --version"; do
    mkdir -p "$H/gone"
    # shellcheck disable=SC2016,SC2086 # the inner shell's; the words, split
    run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" BWRAP_DUMP="$H/argv" bash -c 'cd "$1" && rmdir "$1" && exec "${@:2}"' _ "$H/gone" "${ENGINE_CMD[@]}" $w </dev/null
    [ "$status" -eq 1 ]
    [[ "$output" != *"stub-agent argv"* ]]
  done
}

@test "an answer that is cut short, wherever, or whose program then failed, or that names what the engine does not know, is none" {
  stand approved
  local q k n said
  for q in dotfile held; do # (its question read whole each time, or it would end with the pipe's status)
    said="$NO_ANSWER"
    [[ "$q" = dotfile ]] || said="$NOT_TOLD"
    python_says "$q" "real | tee '$H/whole'; exit 0"
    says 0 yes "" claude --version
    n=$(($(tr -dc '\0' <"$H/whole" | wc -c) / 3)) # its records, three fields each
    ((n >= 2))
    for ((k = 0; k < n; k++)); do # killed after K records
      python_says "$q" "cat >/dev/null; head -z -n $((3 * k)) '$H/whole'; kill -9 \$\$"
      says 1 no "$said" claude --version
      python_says "$q" "cat >/dev/null; head -z -n $((3 * k)) '$H/whole'; exit 0" # and with nobody to say so
      says 1 no "$said" claude --version
    done
    python_says "$q" "cat >/dev/null; head -z -n $((3 * n - 1)) '$H/whole'; exit 0" # in the middle of a record
    says 1 no "$said" claude --version
    python_says "$q" "cat >/dev/null; cat '$H/whole'; exit 1"
    says 1 no "$said" claude --version
    python_says "$q" "cat >/dev/null; cat '$H/whole'; printf 'file\0role\0b\0'; exit 0" # more behind the record that closes it
    says 1 no "$said" claude --version
    python_says "$q" "cat >/dev/null; head -z -n $((3 * n - 3)) '$H/whole'; printf 'file\0place\0x\0closed\0\0\0'; exit 0"
    says 1 no "$said" claude --version
    python_says "$q" "cat >/dev/null; head -z -n $((3 * n - 3)) '$H/whole'; printf 'purpose\0a.md\0x\0closed\0\0\0'; exit 0" # by no path
    says 1 no "$said" claude --version
  done
}

@test "only the word approved, alone and with status 0, is an approval for --roles, which asks for it by itself" {
  stand approved
  stub_tmux
  local how
  for how in 'exit 1' 'exit 0' 'echo approved; exit 1' 'echo approved; kill -9 $$' 'echo approved; echo approved; exit 0' 'echo Approved; exit 0' \
    'echo "approved "; exit 0' 'echo "not approved"; exit 0' 'echo changed; exit 0' 'echo "Traceback: put in by the test" >&2; exit 1'; do
    python_says standing "$how"
    says 1 no "--roles: .agent-sandbox needs your review" --roles a
    [ ! -e "$H/tmux" ]
  done
}

@test "a verb that cannot take the role from the file, with several running, says why: changed, gone, or no answer" {
  local first why="so it cannot say which role is meant, and 2 are running (a b): name one with --role"
  stand approved
  engine_bg -- asb --role a claude --version
  first=$BG_PID
  engine_bg -- asb --role b claude --version
  printf '# x\n' >>"$D"
  says 1 no "$CHANGED, $why" --status claude
  python_says dotfile 'exit 1'
  says 1 no "asb's Python could not say what .agent-sandbox says (above: why), $why" --profile claude --status
  [[ "$output" != *"$CHANGED"* ]]
  says 0 no "role 'b' of " --profile claude --role b --status                                   # the one that the line names, or the environment
  [[ "$output" == *"dot-file: the approved one of then ("* && "$output" != *"changed since"* ]] # which is not known
  run_engine AGENT_SANDBOX_ROLE=a -- asb --profile claude --status </dev/null
  [[ "$status" -eq 0 && "$output" == *"role 'a' of "* ]]
  unset AGENT_SANDBOX_TEST_PYTHON
  rm -f "$D"
  says 1 no "$GONE, $why" --shutdown claude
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
