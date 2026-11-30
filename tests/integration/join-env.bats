#!/usr/bin/env bats
# The join under asb's own Python environment, with the real bwrap (#504). The engine runs
# components/join.py with that environment's interpreter, whose directory is not inside
# the sandbox (in any preset but native, which binds the host's $HOME whole, the engine's
# own copy with it; these tests run under shared): after its setns into the sandbox's
# namespaces, nothing more can be imported from it. Measured at T52's step 1: under
# Python 3.15, os.execvpe imported `warnings` there, and every join of a command found on
# PATH failed with a traceback. Each ending of a join, here as the user meets it;
# tests/unit/join-imports.bats checks the imports themselves, ending by ending, with no
# namespaces.
#
# The harness's environment points at the development Python
# (tests/helpers/python-env.bash). What a command prints goes to a file in the project
# ($IWORK/out): the launch's own output has kcov's trace in it under coverage. Every test
# first asserts that its prefix is not inside the sandbox: where it is (a
# layout that binds the development environment in), these tests would pass without
# testing anything, so they fail instead, saying so.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  make_integration <<'PROBE'
#!/usr/bin/env bash
printf 'agent_ran=yes\n' >"$PWD/report"
PROBE
  PREFIX="$(cd "$IHOME/.local/share/agent-sandbox/python-env/current/env" && pwd -P)"
  # the engine's own interpreter words, not a coverage wrapper's (which would be another
  # interpreter outside the sandbox, and would test the same, less directly)
  unset AGENT_SANDBOX_TEST_PYTHON
}

# outside CMD... -- run CMD in the sandbox unless the interpreter's prefix is visible
# there, which fails the test with the reason (exit 99)
# shellcheck disable=SC2016 # the inner sh's
outside=(sh -c 'if [ -e "$0" ]; then echo "PRECONDITION: the interpreter prefix $0 is inside the sandbox; this test would test nothing" >&2; exit 99; fi; exec "$@"')

@test "the precondition: asb's Python environment's interpreter is not inside the sandbox" {
  # shellcheck disable=SC2016 # the inner sh's
  run_sandboxed -- --profile probe --exec sh -c 'if [ -e "$1" ]; then echo "visible $1"; else echo "absent $1"; fi >"$PWD/out"' sh "$PREFIX"
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/out")" = "absent $PREFIX" ]
}

@test "a command that runs: its status and output, as the user sees them" {
  # shellcheck disable=SC2016 # the inner sh's
  run_sandboxed -- --profile probe --exec "${outside[@]}" "$PREFIX" sh -c 'echo "in $0" >"$PWD/out"; exit 3' sh-name
  [ "$status" -eq 3 ]
  [[ "$output" != *PRECONDITION* ]]
  [[ "$output" != *Traceback* ]]
  [ "$(cat "$IWORK/out")" = "in sh-name" ]
}

@test "a command not found, by name or by path: 127 and the join's own line, no traceback" {
  run_sandboxed -- --profile probe --exec no-such-cmd-504
  [ "$status" -eq 127 ]
  [[ "$output" == *"agent-sandbox: join: no-such-cmd-504: No such file or directory"* ]]
  [[ "$output" != *Traceback* ]]
  run_sandboxed -- --profile probe --exec /no/such/cmd
  [ "$status" -eq 127 ]
  [[ "$output" == *"agent-sandbox: join: /no/such/cmd: No such file or directory"* ]]
  [[ "$output" != *Traceback* ]]
}

@test "a command killed by a signal: 128 + the signal; a broken pipe stops the writer" {
  # shellcheck disable=SC2016 # the inner sh's
  run_sandboxed -- --profile probe --exec "${outside[@]}" "$PREFIX" sh -c 'kill -TERM $$'
  [ "$status" -eq 143 ]
  [[ "$output" != *PRECONDITION* ]]
  # shellcheck disable=SC2016 # the inner sh's
  run_sandboxed -- --profile probe --exec "${outside[@]}" "$PREFIX" sh -c 'yes | head -n 2 >"$PWD/out"'
  [ "$status" -eq 0 ]
  [ "$(paste -sd' ' "$IWORK/out")" = "y y" ]
}

# bg_launch -- a launch in the background whose command says it started, then sleeps;
# BG its pid
bg_launch() {
  rm -f "$IWORK/started"
  engine_cmd
  # shellcheck disable=SC2016 # the inner sh's
  (cd "$IWORK" && exec env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" TERM=xterm \
    AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" AGENT_SANDBOX_SESSION_BASE="$I/base" AGENT_SANDBOX_KEEPER_GRACE=0 \
    AGENT_SANDBOX_PRESET="${TEST_PRESET-shared}" "${ENGINE_CMD[@]}" --profile probe --exec \
    "${outside[@]}" "$PREFIX" sh -c 'echo $$ >"$PWD/started"; exec sleep 1000') </dev/null >"$I/bg.out" 2>&1 3>&- & # wait-ok: the command lives until the signal ends it
  BG=$!
  wait_until -m "the joined command started" test -s "$IWORK/started"
}

# join_pid -- the launch's descendant running components/join.py
join_pid() {
  local -A kids=()
  local pid ppid queue=("$BG") p
  while read -r pid ppid; do kids[$ppid]+=" $pid"; done < <(ps -e -o pid=,ppid=)
  while ((${#queue[@]})); do
    p=${queue[0]}
    queue=("${queue[@]:1}")
    if tr '\0' ' ' <"/proc/$p/cmdline" 2>/dev/null | grep -q 'components/join\.py'; then
      echo "$p"
      return 0
    fi
    # shellcheck disable=SC2206 # pids
    queue+=(${kids[$p]:-})
  done
  return 1
}

@test "the join sent SIGTERM or SIGHUP while its command runs: passed on, 128 + the signal" {
  local s want jp rc
  for s in TERM HUP; do
    want=143
    [[ "$s" == HUP ]] && want=129
    bg_launch
    jp="$(join_pid)"
    kill -s "$s" "$jp"
    rc=0
    wait "$BG" || rc=$?
    [ "$rc" -eq "$want" ]
    run ! grep -q 'PRECONDITION\|Traceback' "$I/bg.out"
  done
}

@test "the terminal: the command's standard input is the user's terminal" {
  engine_cmd
  local -a line=(env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" TERM=xterm
  AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" AGENT_SANDBOX_SESSION_BASE="$I/base" AGENT_SANDBOX_KEEPER_GRACE=0
  AGENT_SANDBOX_PRESET="${TEST_PRESET-shared}" "${ENGINE_CMD[@]}" --profile probe --exec
  "${outside[@]}" "$PREFIX" sh -c 'if [ -t 0 ]; then echo stdin-tty; fi')
  printf 'cd %q && exec' "$IWORK" >"$I/tty.sh"
  printf ' %q' "${line[@]}" >>"$I/tty.sh"
  run script -qec "bash $I/tty.sh" /dev/null
  [ "$status" -eq 0 ]
  [[ "$output" != *PRECONDITION* ]]
  [[ "$output" == *stdin-tty* ]]
}
