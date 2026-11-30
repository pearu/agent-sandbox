#!/usr/bin/env bats
# components/join.py imports nothing after its first setns (#504). It runs in asb's own
# Python environment, which is never inside a sandbox (in any preset but native, which
# binds the host's $HOME whole, the engine's own copy with it): once join.py has entered
# the sandbox's namespaces, a module not yet loaded cannot be found any more. Measured: under
# Python 3.15 os.execvpe's PATH search imported `warnings` there, and every join of a
# command found on PATH failed with "No module named 'warnings'".
#
# tests/helpers/join_trace.py runs the real join.py with the namespace calls faked (so no
# namespaces are needed, and this runs in the unit stage) and takes the interpreter's
# directory away at the first setns. Every ending of a join runs through it, and each
# test asserts the ending's status and output, and that every module whose import is
# attempted after the setns is one join.py imports itself before it -- its own import
# lines, read from its source -- or a built-in one. That holds on any Python: a version
# that happens to load a module early (3.13's ctypes loads warnings) does not hide one
# join.py relies on without importing it. The real-bwrap ending is
# tests/integration/join-env.bats.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  dev_python
  PY="$DEV_PY_PREFIX/bin/python3"
  JOIN="$REPO_ROOT/components/join.py"
  W="$BATS_TEST_TMPDIR/w"
  mkdir -p "$W/bin" "$W/stage/j1/a" "$W/stage/j1/o1/upper" "$W/stage/j1/o1/work" "$W/dest"
  printf '#!/bin/sh\necho never\n' >"$W/bin/noexec"
  chmod 644 "$W/bin/noexec"
  head -c 8 /dev/zero >"$W/filter"
  # the join's target: a process with a working directory and an environment of its own
  (cd "$W" && exec env -i PATH="$W/bin:/usr/bin:/bin" HOME="$W" "$PY" -I -c 'import time; time.sleep(100000)') </dev/null >/dev/null 2>&1 3>&- & # wait-ok: a process that only has to live (the join's target)
  TARGET=$!
  wait_until -m "the join's target runs" target_runs
}

teardown() {
  [[ -n "${TARGET:-}" ]] && kill "$TARGET" 2>/dev/null
  [[ -n "${JP:-}" ]] && kill "$JP" 2>/dev/null
  return 0
}

target_runs() { tr '\0' ' ' <"/proc/$TARGET/cmdline" 2>/dev/null | grep -q 'time.sleep'; }

# trace [-N] NAME MODE JOIN-ARGS... -- one join through join_trace.py; $status, $output
# (-N: bats' `run -N`, the status expected, where it is 127)
trace() {
  local -a expect=()
  [[ "$1" == -[0-9]* ]] && expect=("$1") && shift
  local name=$1 mode=$2
  shift 2
  LOG="$W/$name.log"
  run "${expect[@]}" "$PY" -I "$REPO_ROOT/tests/helpers/join_trace.py" "$LOG" "$mode" "$JOIN" "$@" </dev/null
}

# after_setns_imports -- the names whose import was attempted after the first setns
# (one per line), that are neither join.py's own imports nor built-in modules; nothing
# when there are none. Fails if the trace never reached a setns.
after_setns_imports() {
  grep -q ' setns$' "$LOG" || {
    echo "the trace never reached a setns: $LOG" >&2
    return 1
  }
  "$PY" -I - "$JOIN" "$LOG" <<'PY'
import ast, sys
join, log = sys.argv[1], sys.argv[2]
own, seen = set(sys.builtin_module_names), []
for node in ast.parse(open(join).read()).body:
    if isinstance(node, ast.Import):
        own.update(a.name for a in node.names)
    elif isinstance(node, ast.ImportFrom) and node.module:
        own.add(node.module)
for line in open(log):
    parts = line.split()
    if len(parts) >= 3 and parts[1] == "import" and parts[2] not in own and parts[2] not in seen:
        seen.append(parts[2])
print("\n".join(seen), end="\n" if seen else "")
PY
}

@test "a command that runs: its status and output; nothing imported after the setns but join.py's own" {
  # shellcheck disable=SC2016 # the inner sh's
  trace ok sim "$TARGET" -- sh -c 'echo "in $0"; exit 3' sh-name
  [ "$status" -eq 3 ]
  [ "$output" = "in sh-name" ]
  run after_setns_imports
  [ "$status" -eq 0 ]
  [ "$output" = "" ]
}

@test "a command not found by name, or by path: 127 and the join's own line; nothing imported but join.py's own" {
  trace -127 notfound sim "$TARGET" -- no-such-cmd-504
  [ "$status" -eq 127 ]
  [ "$output" = "agent-sandbox: join: no-such-cmd-504: No such file or directory" ]
  run after_setns_imports
  [ "$output" = "" ]
  trace -127 notfound-abs sim "$TARGET" -- /no/such/cmd
  [ "$status" -eq 127 ]
  [ "$output" = "agent-sandbox: join: /no/such/cmd: No such file or directory" ]
  run after_setns_imports
  [ "$output" = "" ]
}

@test "a command that is not executable, by name and by path: 127, Permission denied; nothing imported but join.py's own" {
  trace -127 noexec-name sim "$TARGET" -- noexec
  [ "$status" -eq 127 ]
  [ "$output" = "agent-sandbox: join: noexec: Permission denied" ]
  run after_setns_imports
  [ "$output" = "" ]
  trace -127 noexec-path sim "$TARGET" -- "$W/bin/noexec"
  [ "$status" -eq 127 ]
  [ "$output" = "agent-sandbox: join: $W/bin/noexec: Permission denied" ]
  run after_setns_imports
  [ "$output" = "" ]
}

@test "a setns that fails, the first or a later one: 125 and which; nothing imported but join.py's own" {
  trace setns-fail-1 setns-fail-1 "$TARGET" -- true
  [ "$status" -eq 125 ]
  [[ "$output" =~ ^"agent-sandbox: join: setns user user:["[0-9]+"]: Operation not permitted"$ ]]
  run after_setns_imports
  [ "$output" = "" ]
  trace setns-fail-2 setns-fail-2 "$TARGET" -- true
  [ "$status" -eq 125 ]
  [ "$output" = "agent-sandbox: join: setns ipc: Operation not permitted" ]
  run after_setns_imports
  [ "$output" = "" ]
}

@test "a command killed by a signal: 128 + the signal; nothing imported but join.py's own" {
  # shellcheck disable=SC2016 # the inner sh's $$
  trace selfkill sim "$TARGET" -- sh -c 'kill -TERM $$'
  [ "$status" -eq 143 ]
  run after_setns_imports
  [ "$output" = "" ]
}

@test "a join's own stores (--private, a path and an overlay), its seccomp filter, --env and --unset; nothing imported but join.py's own" {
  trace private sim --private "$W/stage" /inside "$W/dest" j1 --private-path a /x \
    --private-overlay o1 /lower/x /y "$TARGET" -- sh -c 'echo private'
  [ "$status" -eq 0 ]
  [ "$output" = private ]
  [ -d "$W/dest/j1" ] # moved out of staging by the parent
  run after_setns_imports
  [ "$output" = "" ]
  trace seccomp sim --seccomp "$W/filter" "$TARGET" -- true
  [ "$status" -eq 0 ]
  run after_setns_imports
  [ "$output" = "" ]
  # shellcheck disable=SC2016 # the inner sh's
  trace env sim --env A=1 --unset HOME "$TARGET" -- sh -c 'echo "A=$A HOME=${HOME-unset}"'
  [ "$status" -eq 0 ]
  [ "$output" = "A=1 HOME=unset" ]
  run after_setns_imports
  [ "$output" = "" ]
}

# signalled NAME SIGNAL -- the join is sent SIGNAL while its command runs; $status
signalled() {
  LOG="$W/$1.log"
  rm -f "$W/started"
  "$PY" -I "$REPO_ROOT/tests/helpers/join_trace.py" "$LOG" sim "$JOIN" "$TARGET" -- \
    sh -c "echo \$\$ >$W/started; exec sleep 1000" </dev/null >"$W/$1.out" 2>&1 3>&- & # wait-ok: the command lives until the signal ends it
  JP=$!
  wait_until -m "the joined command started" test -s "$W/started"
  kill -s "$2" "$JP"
  status=0
  wait "$JP" || status=$?
  JP=""
}

@test "the join sent SIGTERM or SIGHUP while its command runs: passed on, 128 + the signal; nothing imported but join.py's own" {
  signalled sig-term TERM
  [ "$status" -eq 143 ]
  run after_setns_imports
  [ "$output" = "" ]
  signalled sig-hup HUP
  [ "$status" -eq 129 ]
  run after_setns_imports
  [ "$output" = "" ]
}

@test "the check itself: a join.py that relies on a module it does not import is caught, whatever the Python loaded early" {
  # join.py without its `import warnings`: what a 3.15 join failed on. Caught on any
  # Python, also where the module happens to be loaded already (3.13's ctypes loads it).
  sed '/^import warnings/d' "$JOIN" >"$W/join-unfixed.py"
  JOIN="$W/join-unfixed.py"
  trace unfixed sim "$TARGET" -- true
  run after_setns_imports
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = warnings ] # the first one join.py did not import (a traceback may add more)
}
