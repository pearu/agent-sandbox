#!/usr/bin/env bats
# A launch reads the project's .agent-sandbox once (#504, Stage 5a): the text that was judged is the one that its policy is from, that the keeper has on
# record, and that a join goes by; a change after the reading is the next launch's. What it goes by: tests/python/test_launch.py. These run the engine, whose bash hands
# the text on to the launch's phases and to the keeper.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  D="$PROJ/.agent-sandbox"
  mkdir -p "$H/home/one" "$H/home/two"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -z "${BG_PID:-}" ]] || wait "$BG_PID" 2>/dev/null || :
}

# text ONE -- a file that binds ~/ONE, for the role a
text() { printf '[sandbox]\nrole = a\n[connect:*]\n~/%s/ = read-only\n[permissions]\nBash(%s)\n' "$1" "$1"; }

approve() {
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
}

# after QUESTION -- the project's file is another, once asb's Python has answered QUESTION for the first time
after() {
  local py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  text two >"$H/next"
  # shellcheck disable=SC2016 # the stub's own
  printf '#!/bin/bash\n%q -I -S "$@"\nrc=$?\n[[ "$2" != %s || ! -e %q ]] || mv %q %q\nexit $rc\n' "$py" "$1" "$H/next" "$H/next" "$D" >"$H/py-stub"
  chmod +x "$H/py-stub"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/py-stub"
}

@test "a file that changes after the launch has read it touches nothing of that launch: its binds, the keeper's record and copy, and what a join goes by, are the approved text's" {
  local q kd
  for q in dotfile which held version; do
    unset AGENT_SANDBOX_TEST_PYTHON
    text one >"$D"
    approve
    after "$q"
    engine_bg -- asb claude --version
    [ ! -e "$H/next" ] # it has changed
    unset AGENT_SANDBOX_TEST_PYTHON
    grep -qxF "$H/home/one" "$H/argv.bg"
    run ! grep -qxF "$H/home/two" "$H/argv.bg"
    kd="$(echo "$H/home/.local/state/agent-sandbox/claude/"*/a/keeper)"
    [ "$(cat "$kd/dotfile")" = "$(text one | sha256sum | cut -d' ' -f1)" ]
    cmp "$kd/dotfile.copy" <(text one)
    run_engine -- asb --role a claude --version </dev/null
    [ "$status" -eq 0 ]
    [[ "$output" == *"connect: ~/one/ = read-only"* && "$output" != *"~/two/"* ]]
    [[ "$output" == *".agent-sandbox, or a purpose file it names, is not approved as it is now. Joining it"* ]]
    release_bg
    run_engine -- asb claude --version </dev/null # the next launch judges it anew
    [ "$status" -eq 1 ]
    [[ "$output" == *"has changed since you approved it"* ]]
  done
}

@test "after a review the launch goes by the text that the yes was given to, its agent too; with nothing to ask there is no review" {
  local agent
  { text one && printf '[agent]\ncommand = claude --version\n'; } >"$D"
  approve
  for agent in "" "claude --version"; do # which the file names, and the line
    # shellcheck disable=SC2086 # the words, split
    run_engine_tty 'n\n' -- asb $agent
    [ "$status" -eq 0 ]
    [[ "$output" != *"[y/N]"* && "$output" != *"already approved"* ]]
  done
  for agent in "" "claude --version"; do
    { text two && printf '[agent]\ncommand = claude --version\n# %s\n' "$agent"; } >"$D"
    # shellcheck disable=SC2086 # the words, split
    run_engine_tty 'y\n' -- asb $agent
    [ "$status" -eq 0 ]
    [ "$(grep -c 'y/N' <<<"$output")" -eq 1 ]
    argv_has --ro-bind "$H/home/two"
    [[ "$output" == *"role: a (.agent-sandbox [sandbox] role)"* ]]
    printf '# more\n' >>"$D"
    # shellcheck disable=SC2086 # the words, split
    run_engine_tty 'n\n' -- asb $agent
    [ "$status" -ne 0 ] # a no: nothing starts
    [[ "$output" == *"not approved"* ]]
  done
}

# opened TTY WORDS... -- how often `asb WORDS`, at a terminal that answers yes (TTY 1) or with none, opens the project's file for reading
opened() {
  local tty="$1" line
  shift
  engine_cmd
  local -a cmd=(env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm LANG=C.UTF-8 BWRAP_DUMP="$H/argv" JOIN_DUMP="$H/join"
    AGENT_SANDBOX_JOIN="$H/bin/join-stub.py" AGENT_SANDBOX_KEEPER_GRACE=0 AGENT_SANDBOX_SESSION_BASE="$H/base" AGENT_SANDBOX_SECCOMP_DIR="$H/no-such-seccomp"
    AGENT_SANDBOX_PRESET=shared strace -f -qq -e "trace=open,openat" -o "$H/trace" "${ENGINE_CMD[@]}" "$@")
  printf -v line '%q ' "${cmd[@]}"
  if ((tty)); then
    (cd "$PROJ" && printf 'y\n' | script -qec "$line" /dev/null) >"$H/out" 2>&1
  else
    (cd "$PROJ" && "${cmd[@]}") </dev/null >"$H/out" 2>&1
  fi
  grep -cE '/proj/\.agent-sandbox", O_RDONLY.* = [0-9]' "$H/trace"
}

@test "a launch, a join and --shutdown open the project's file once; a launch whose review is answered yes four times, five where the yes takes @owner lines out" {
  command -v strace >/dev/null || skip "no strace"
  [[ -z "${AGENT_SANDBOX_KCOV:-}" ]] || skip "kcov traces the launch itself"
  text one >"$D"
  approve
  [ "$(opened 0 claude --version)" -eq 1 ]
  [ "$(opened 0 --role a claude --version)" -eq 1 ]
  [ "$(opened 0 --preset none claude --version)" -eq 1 ]
  engine_bg -- asb claude --version
  [ "$(opened 0 --role a claude --version)" -eq 1 ]
  grep -q "joining role 'a'\|agent: claude" "$H/out"
  # --status reads it a second time, for whether it has changed
  [ "$(opened 0 --role a --status claude)" -eq 2 ]
  [ "$(opened 0 --shutdown claude)" -eq 1 ]
  release_bg
  # what the launch read first, what is shown, that it is still that, and what the launch goes by
  text two >"$D"
  [ "$(opened 1 claude --version)" -eq 4 ]
  grep -qxF "$H/home/two" "$H/argv"
  { text one && printf '@owner = roles\n'; } >"$D"
  [ "$(opened 1 claude --version)" -eq 5 ]
  grep -qxF "$H/home/one" "$H/argv"
}
