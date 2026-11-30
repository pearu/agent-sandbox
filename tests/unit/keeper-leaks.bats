#!/usr/bin/env bats
# The post-run keeper check (tests/helpers/keeper-leaks.sh), which tests/run.sh runs
# after the suites. Its predecessor, the holder check, exists because 128 orphaned
# overlay holders once accumulated in two days of running this suite without anything
# noticing; a keeper that outlives its joins is the same leak in the new shape.
#
# A fake keeper is a process whose argv[0] is `agent-sandbox-keeper` -- the same
# STRUCTURE the check matches on -- started with `exec -a` over sleep, with the HOME
# the check reads from its environment.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  KL="$REPO_ROOT/tests/helpers/keeper-leaks.sh"
  export AS_KEEPER_SETTLE=2
  export AS_REAL_HOME="$BATS_TEST_TMPDIR/realhome"
  # Only this test's fake keepers: other suites may be running keepers beside it.
  export AS_KEEPER_SCOPE="$BATS_TEST_TMPDIR"
  FAKES=()
}

teardown() {
  local p
  for p in ${FAKES[@]+"${FAKES[@]}"}; do kill -KILL "$p" 2>/dev/null; done
  return 0
}

# track PID -- kill PID in teardown (a test's own body does not append to FAKES: to
# ShellCheck, that is a change made in a subshell, and every later read is suspect)
track() { FAKES+=("$1"); }

# is_keeper PID -- PID's argv[0] is agent-sandbox-keeper: it has exec'd, and the check
# sees a keeper in it (keeper-leaks.sh matches argv[0])
is_keeper() {
  local a0=""
  { IFS= read -r -d '' a0 <"/proc/$1/cmdline"; } 2>/dev/null || :
  [[ "$a0" == agent-sandbox-keeper ]]
}

fake_keeper() { # fake_keeper SECONDS HOME
  (HOME="$2" exec -a agent-sandbox-keeper sleep "$1") </dev/null >/dev/null 2>&1 3>&- &
  FAKES+=("$!")
  disown "$!"
  wait_until -m "the fake keeper exec'd" is_keeper "${FAKES[-1]}"
}

# stub_sleep -- a `sleep` for the check's PATH that leaves $SLEPT, then sleeps: the check
# sleeps only in its settle window, so $SLEPT says it counted a new keeper and is waiting
stub_sleep() {
  local d="$BATS_TEST_TMPDIR/stub"
  SLEPT="$BATS_TEST_TMPDIR/slept"
  mkdir -p "$d"
  printf '#!/bin/sh\n: >"%s"\nexec %s "$@"\n' "$SLEPT" "$(command -v sleep)" >"$d/sleep"
  chmod +x "$d/sleep"
  STUB_PATH="$d:$PATH"
}

# grace_check KPID PID... -- the check (PID... the snapshot) with a settle window it never
# reaches, the keeper KPID ended by the test once the check is waiting in that window:
# a keeper that ends within the window, the window's length aside. Sets status and output,
# as `run` does.
grace_check() {
  local k="$1" o="$BATS_TEST_TMPDIR/grace"
  shift
  stub_sleep
  (
    rc=0
    AS_KEEPER_SETTLE=600 PATH="$STUB_PATH" "$KL" check "$@" >"$o.out" 2>&1 || rc=$? # wait-ok: a margin, never waited out; the test ends the keeper itself
    echo "$rc" >"$o.rc"
  ) 3>&- &
  wait_until -m "the check is in its settle window" [ -e "$SLEPT" ]
  kill -KILL "$k"
  wait_until -m "the check ended" [ -s "$o.rc" ]
  status="$(cat "$o.rc")"
  output="$(cat "$o.out")"
}

@test "a keeper the suite leaves running fails the check, is named, and is killed" {
  local before
  before="$("$KL" snapshot)"
  fake_keeper 60 "$BATS_TEST_TMPDIR/testhome"
  local pid="${FAKES[0]}"
  # shellcheck disable=SC2086 # a list of pids
  run "$KL" check $before
  [ "$status" -eq 1 ]
  [[ "$output" == *"pid $pid"* ]]
  [[ "$output" == *"testhome"* ]]
  wait_until -m "the leaked keeper ended" [ ! -d "/proc/$pid" ]
}

@test "a keeper that ends within the settle window passes: that is the grace working" {
  local before
  before="$("$KL" snapshot)"
  fake_keeper 60 "$BATS_TEST_TMPDIR/testhome"
  # shellcheck disable=SC2086
  grace_check "${FAKES[0]}" $before
  [ "$status" -eq 0 ]
}

@test "a keeper that was already running before the suite is not counted" {
  fake_keeper 60 "$BATS_TEST_TMPDIR/testhome"
  local before
  before="$("$KL" snapshot)"
  # shellcheck disable=SC2086
  run "$KL" check $before
  [ "$status" -eq 0 ]
  [ -d "/proc/${FAKES[0]}" ] # and it was left alone
}

@test "a REAL session's keeper started during the run is never counted or killed" {
  # Its HOME is the user's own, which no test uses.
  local before
  before="$("$KL" snapshot)"
  fake_keeper 60 "$AS_REAL_HOME"
  # shellcheck disable=SC2086
  run "$KL" check $before
  [ "$status" -eq 0 ]
  [ -d "/proc/${FAKES[0]}" ]
}

@test "nothing new running means no wait at all" {
  local before
  before="$("$KL" snapshot)"
  stub_sleep
  # shellcheck disable=SC2086
  PATH="$STUB_PATH" run "$KL" check $before
  [ "$status" -eq 0 ]
  [ ! -e "$SLEPT" ] # it never slept
}

# What a leak's report says of where it came from (keeper-leaks.sh describe).

start_of() { # start_of PID -- field 22 of its stat
  local st
  read -r st <"/proc/$1/stat"
  st="${st##*) }"
  # shellcheck disable=SC2086 # the fields
  set -- $st
  printf '%s' "${20}"
}

# fake_supervised SECONDS HOME DIR -- a fake keeper under a fake supervisor: a bash
# whose argv[0] is fake-supervisor, in DIR, with HOME and XDG_STATE_HOME=HOME/state,
# that starts the keeper and waits for it; its script has a newline, as pasta's has.
# Sets SUP and KPID.
fake_supervised() {
  rm -f "$BATS_TEST_TMPDIR/kpid"
  # shellcheck disable=SC2016 # expanded by the fake supervisor
  (cd "$3" && HOME="$2" XDG_STATE_HOME="$2/state" exec -a fake-supervisor \
    bash -c 'exec -a agent-sandbox-keeper sleep "$1" &
echo "$!" >"$2.new" && mv "$2.new" "$2"; wait' _ "$1" "$BATS_TEST_TMPDIR/kpid") \
    </dev/null >/dev/null 2>&1 3>&- &
  SUP=$!
  FAKES+=("$SUP")
  disown "$SUP"
  wait_until -m "the fake supervisor wrote kpid" [ -s "$BATS_TEST_TMPDIR/kpid" ]
  KPID="$(cat "$BATS_TEST_TMPDIR/kpid")"
  FAKES+=("$KPID")
  wait_until -m "the fake keeper exec'd" is_keeper "$KPID"
}

@test "a leak's report says when it started, under which processes, and where its record is" {
  local home="$BATS_TEST_TMPDIR/testhome" work="$BATS_TEST_TMPDIR/work" before rec
  mkdir -p "$home" "$work"
  work="$(cd "$work" && pwd -P)"
  before="$("$KL" snapshot)"
  fake_supervised 60 "$home" "$work"
  # Its record, as the engine writes it (SUPERVISOR START PAYLOAD START INIT START),
  # and one that names another process at the same pid, which is not its.
  rec="$home/state/agent-sandbox/probe/-work/default"
  mkdir -p "$rec/keeper" "$home/state/agent-sandbox/probe/-work/other/keeper"
  printf '%s %s %s %s 0 0\n' "$SUP" "$(start_of "$SUP")" "$KPID" "$(start_of "$KPID")" >"$rec/keeper/id"
  printf '%s %s %s %s 0 0\n' "$SUP" 1 "$KPID" 1 >"$home/state/agent-sandbox/probe/-work/other/keeper/id"
  # The run started 100 s before the keeper did, by the clock the report reads (the boot
  # time plus the keeper's start in clock ticks), so the report says exactly 100 s.
  local started
  started=$(($(awk '$1 == "btime" {print $2}' /proc/stat) + $(start_of "$KPID") / $(getconf CLK_TCK)))
  # shellcheck disable=SC2086 # a list of pids
  AS_RUN_START="$((started - 100))" run "$KL" check $before
  [ "$status" -eq 1 ]
  [[ "$output" == *"pid $KPID: HOME=$home"$'\n'* ]]
  [[ "$output" =~ started:\ [0-9]{4}-[0-9]{2}-[0-9]{2}\ [0-9]{2}:[0-9]{2}:[0-9]{2}[^,]*,\ 100\ s\ into\ the\ run ]]
  # one line each, its script's newline included
  [[ "$output" == *$'\n'"      $SUP fake-supervisor -c exec -a agent-sandbox-keeper sleep \"\$1\" & echo "* ]]
  [[ "$output" == *"supervisor: pid $SUP, the first above bwrap and pasta; cwd $work; HOME=$home; XDG_STATE_HOME=$home/state"* ]]
  [[ "$output" == *"keeper record: $rec"$'\n'* ]]
  [[ "$output" != *"/other"* ]]
  [[ "$output" == *"test: none of its mounts is from a bats test's directory"* ]] # no mounts of its own
  wait_until -m "the leaked keeper ended, killed as before" [ ! -d "/proc/$KPID" ]
}

# fake_chain HOME DIR [reaper] -- a fake keeper as a real one runs: under bwrap, under
# pasta, under a fake supervisor (argv[0] fake-supervisor, in DIR, with HOME). bwrap and
# pasta are bash run by those names, so those are their comms. With `reaper`, the
# supervisor is started by a subreaper (prctl PR_SET_CHILD_SUBREAPER) whose HOME is the
# real one, as systemd --user is. Sets SUP, KPID and REAPER.
fake_chain() {
  local d="$BATS_TEST_TMPDIR/chain"
  mkdir -p "$d"
  ln -sf "$(command -v bash)" "$d/bwrap"
  ln -sf "$(command -v bash)" "$d/pasta"
  rm -f "$d/sup" "$d/kpid"
  # shellcheck disable=SC2016 # expanded by the fakes
  {
    printf '%s\n' 'echo "$$" >"$CHAIN/sup"; "$CHAIN/pasta" "$CHAIN/pasta.sh" & wait' >"$d/sup.sh"
    printf '%s\n' '"$CHAIN/bwrap" "$CHAIN/bwrap.sh" & wait' >"$d/pasta.sh"
    printf '%s\n' 'exec -a agent-sandbox-keeper sleep 60 & echo "$!" >"$CHAIN/kpid"; wait' >"$d/bwrap.sh" # wait-ok: a process that only has to live
  }
  local start="cd \"\$1\" && HOME=\"\$2\" CHAIN=\"\$3\" exec -a fake-supervisor bash \"\$3/sup.sh\""
  REAPER=""
  if [[ "${3:-}" == reaper ]]; then
    (HOME="$AS_REAL_HOME" exec python3 -c '
import ctypes, subprocess, sys, time
ctypes.CDLL(None).prctl(36, 1, 0, 0, 0)  # PR_SET_CHILD_SUBREAPER
subprocess.Popen(["bash", "-c"] + sys.argv[1:], stdin=subprocess.DEVNULL)
import os
end = time.time() + 60
while time.time() < end:
    try:
        os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        pass
    time.sleep(0.1)  # wait-ok: a process that only has to live, reaping as it does
' "$start" _ "$2" "$1" "$d") </dev/null >/dev/null 2>&1 3>&- &
    REAPER=$!
    FAKES+=("$REAPER")
    disown "$REAPER"
  else
    bash -c "$start" _ "$2" "$1" "$d" </dev/null >/dev/null 2>&1 3>&- &
    disown "$!"
  fi
  wait_until -m "the fake supervisor wrote sup" [ -s "$d/sup" ]
  wait_until -m "the fake bwrap wrote kpid" [ -s "$d/kpid" ]
  SUP="$(cat "$d/sup")" KPID="$(cat "$d/kpid")"
  FAKES+=("$SUP" "$KPID")
  wait_until -m "the fake keeper exec'd" is_keeper "$KPID"
}

# ppid PID -- PID's parent
ppid() {
  local k v
  while read -r k v; do
    [[ "$k" == PPid: ]] && echo "$v" && return 0
  done <"/proc/$1/status"
  return 1
}

# parent_is PID PARENT -- PID's parent is PARENT
parent_is() { [ "$(ppid "$1")" = "$2" ]; }

@test "under bwrap and pasta, as a real keeper runs, the supervisor is the first process above them" {
  local home="$BATS_TEST_TMPDIR/testhome" work="$BATS_TEST_TMPDIR/work" before
  mkdir -p "$home" "$work"
  work="$(cd "$work" && pwd -P)"
  before="$("$KL" snapshot)"
  fake_chain "$home" "$work"
  # shellcheck disable=SC2086 # a list of pids
  run "$KL" check $before
  [ "$status" -eq 1 ]
  # the ancestry's first three lines, each a pid and its command line: the command, as the
  # report cuts a line at 160 characters, and the rest holds $BATS_TEST_TMPDIR again (#486)
  local -a anc
  mapfile -t anc < <(awk '$0 == "    ancestry, its parent first:" { f = 1; next } f && !/^      / { exit } f' <<<"$output")
  [[ "${anc[0]}" == "      "[0-9]*" $BATS_TEST_TMPDIR/chain/bwrap "* ]]
  [[ "${anc[1]}" == "      "[0-9]*" $BATS_TEST_TMPDIR/chain/pasta "* ]]
  [[ "${anc[2]}" == "      $SUP fake-supervisor "* ]]
  [[ "$output" == *"supervisor: pid $SUP, the first above bwrap and pasta; cwd $work; HOME=$home"* ]]
  [[ "$output" != *"supervisor is gone"* ]]
}

@test "a supervisor killed under a subreaper with the user's own HOME (systemd --user) is gone, not the reaper" {
  command -v python3 >/dev/null || skip "python3 not installed"
  local home="$BATS_TEST_TMPDIR/testhome" before
  mkdir -p "$home" "$AS_REAL_HOME"
  before="$("$KL" snapshot)"
  fake_chain "$home" "$BATS_TEST_TMPDIR" reaper
  local pasta
  pasta="$(ppid "$(ppid "$KPID")")" # the keeper's parent is bwrap, and bwrap's pasta
  kill -KILL "$SUP"
  wait_until -m "pasta is the reaper's" parent_is "$pasta" "$REAPER"
  # shellcheck disable=SC2086 # a list of pids
  run "$KL" check $before
  [ "$status" -eq 1 ]
  [[ "$output" == *"pid $KPID: HOME=$home"* ]]
  [[ "$output" == *$'\n'"      $REAPER python3 -c "* ]] # the ancestry shows it
  [[ "$output" == *"its supervisor is gone: pid $REAPER, with the user's own HOME, is the reaper that took the orphans"* ]]
  [[ "$output" != *"supervisor: pid"* ]]
  [[ "$output" != *"under $AS_REAL_HOME"* ]] # and no record is looked for under its HOME
}

@test "a leak whose HOME has gone says so instead of a record" {
  local home="$BATS_TEST_TMPDIR/gonehome" before
  mkdir -p "$home"
  before="$("$KL" snapshot)"
  fake_supervised 60 "$home" "$BATS_TEST_TMPDIR"
  rmdir "$home"
  # shellcheck disable=SC2086 # a list of pids
  run "$KL" check $before
  [ "$status" -eq 1 ]
  [[ "$output" == *"keeper record: its HOME is gone (bats removes a test's directory when the run ends)"* ]]
  [[ "$output" != *"into the run"* ]] # no run start given: the wall-clock time alone
  [[ "$output" == *"started: "* ]]
}

@test "a keeper whose environ cannot be read is still described, from what can be read" {
  command -v python3 >/dev/null || skip "python3 not installed"
  # Not dumpable: its environ (and cwd) are refused to its own user, as pasta's are.
  # The check cannot count it under a scope (its HOME is unreadable, and so is
  # outside every scope), so it is described directly; HOME=? is the check's line.
  local p ready="$BATS_TEST_TMPDIR/ready"
  # It says it is not dumpable by its ready file, written after the prctl.
  (HOME="$BATS_TEST_TMPDIR/testhome" exec -a agent-sandbox-keeper python3 -c \
    'import ctypes, sys, time; ctypes.CDLL(None).prctl(4, 0, 0, 0, 0); open(sys.argv[1], "w").close(); time.sleep(60)  # wait-ok: a process that only has to live' "$ready") \
    </dev/null >/dev/null 2>&1 3>&- &
  p=$!
  track "$p"
  disown "$p"
  wait_until -m "the fake is not dumpable" [ -e "$ready" ]
  run cat "/proc/$p/environ"
  [ "$status" -ne 0 ] || skip "a process that is not dumpable is readable here"
  AS_KEEPER_SCOPE="" run "$KL" snapshot
  [[ $'\n'"$output"$'\n' == *$'\n'"$p"$'\n'* ]] # it is a keeper to the check
  run "$KL" describe "$p"
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid $p:"$'\n'"    started: "* ]]
  # its parent is this test's shell, whose cwd and environ are readable
  [[ "$output" == *"ancestry, its parent first:"$'\n'"      $BASHPID "* ]]
  [[ "$output" == *"supervisor: pid $BASHPID, the first above bwrap and pasta; cwd $(pwd -P); HOME="* ]]
  [[ "$output" != *"denied"* && "$output" != *"No such"* ]] # markers, never errors
}

@test "with no leak the check prints nothing, the grace included" {
  local before
  before="$("$KL" snapshot)"
  fake_supervised 60 "$BATS_TEST_TMPDIR/testhome" "$BATS_TEST_TMPDIR"
  # shellcheck disable=SC2086 # a list of pids
  AS_RUN_START=1 grace_check "$KPID" $before
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "a keeper that has exited but is not yet reaped is said to have ended" {
  command -v python3 >/dev/null || skip "python3 not installed"
  run python3 -c '
import os, subprocess, sys
pid = os.fork()
if pid == 0:
    os.execvp("sleep", ["agent-sandbox-keeper", "0.1"])
os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT)  # it has exited; nothing reaps it yet
sys.stdout.flush()
subprocess.run([sys.argv[1], "describe", str(pid)])
os.waitpid(pid, 0)
' "$KL"
  [ "$status" -eq 0 ]
  [[ "$output" == "  pid "*":"$'\n'"    it has ended: a zombie, not yet reaped" ]]
}

@test "a keeper that ended before it was described is said to have ended" {
  run "$KL" describe 999999999
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid 999999999:"$'\n'"    it ended before it could be described" ]]
}

# Which keepers are the run's (#444): only its uid's, and only under its scope.

@test "a keeper of another uid is neither counted nor killed: it is not the run's (#444)" {
  local before
  before="$("$KL" snapshot)"
  fake_keeper 60 "$BATS_TEST_TMPDIR/testhome"
  # AS_KEEPER_UID stands for the run's uid; this keeper's real uid is then another's.
  # shellcheck disable=SC2086 # a list of pids
  AS_KEEPER_UID="$(($(id -u) + 1))" run "$KL" check $before
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ -d "/proc/${FAKES[0]}" ]
  # the same keeper, as the run's uid's: a leak
  # shellcheck disable=SC2086
  run "$KL" check $before
  [ "$status" -eq 1 ]
  [[ "$output" == *"pid ${FAKES[0]}: HOME=$BATS_TEST_TMPDIR/testhome"* ]]
}

@test "a keeper outside AS_KEEPER_SCOPE is neither counted nor killed, a sibling that shares its prefix included (#444)" {
  local before scope="$BATS_TEST_TMPDIR/run"
  before="$("$KL" snapshot)"
  fake_keeper 60 "$BATS_TEST_TMPDIR/elsewhere/home"
  fake_keeper 60 "$scope.other/home" # a concurrent run's directory beside this one's
  fake_keeper 60 "$scope/test/1/home"
  # shellcheck disable=SC2086 # a list of pids
  AS_KEEPER_SCOPE="$scope" run "$KL" check $before
  [ "$status" -eq 1 ]
  [[ "$output" == *"pid ${FAKES[2]}: HOME=$scope/test/1/home"* ]]
  [[ "$output" != *"pid ${FAKES[0]}"* && "$output" != *"pid ${FAKES[1]}"* ]]
  wait_until -m "the leaked keeper ended" [ ! -d "/proc/${FAKES[2]}" ]
  [ -d "/proc/${FAKES[0]}" ]
  [ -d "/proc/${FAKES[1]}" ]
}

# run_suite NAME BODY -- run tests/run.sh on a one-test bats file whose test is BODY,
# with TMPDIR=$BATS_TEST_TMPDIR/t, so the run's own directory is made there. The check's
# variables are the run's own: none is inherited from this test's setup.
run_suite() {
  mkdir -p "$BATS_TEST_TMPDIR/t" "$BATS_TEST_TMPDIR/inner"
  printf '@test "%s" {\n%s\n}\n' "$1" "$2" >"$BATS_TEST_TMPDIR/inner/$1.bats"
  run env -u AS_KEEPER_SCOPE -u AS_KEEPER_UID -u AS_REAL_HOME TMPDIR="$BATS_TEST_TMPDIR/t" \
    OUTER="$BATS_TEST_TMPDIR" "$REPO_ROOT/tests/run.sh" "$BATS_TEST_TMPDIR/inner/$1.bats"
}

# The inner test's keeper: HOME is its first argument, and its pid goes to $OUTER/kpid.
# Its parent is a shell that waits for it and outlives the inner test: an orphaned keeper
# (parent pid 1) is what orphans.bats' `probes/orphans.sh --kill` ends, on the host,
# while this file runs beside it under --jobs. The inner test ends once the keeper has
# exec'd, so the run's check finds it, and once its pid is in $OUTER/kpid.
# shellcheck disable=SC2016 # expanded by the inner test
INNER_KEEPER='load "$REPO_ROOT/tests/helpers/common"
started() {
  local p a0=""
  p="$(cat "$OUTER/kpid" 2>/dev/null)" && [ -n "$p" ] || return 1
  { IFS= read -r -d "" a0 <"/proc/$p/cmdline"; } 2>/dev/null || :
  [ "$a0" = agent-sandbox-keeper ]
}
HOME="$1" bash -c "exec -a agent-sandbox-keeper sleep 60 & echo \$! >\"\$OUTER/kpid\"; wait" </dev/null >/dev/null 2>&1 3>&- & # wait-ok: a process that only has to live
wait_until -m "the inner keeper started" started'

@test "tests/run.sh: a keeper its run leaves running fails the run, named under the run's own directory, which is then removed (#444)" {
  # shellcheck disable=SC2016 # expanded by the inner test
  run_suite leak "set -- \"\$BATS_TEST_TMPDIR/home\"
$INNER_KEEPER"
  track "$(cat "$BATS_TEST_TMPDIR/kpid")"
  [ "$status" -eq 1 ]
  [[ "$output" == *"ok 1 leak"* ]]
  # bats ran in the run's directory: the HOME is under it
  [[ "$output" =~ "pid ${FAKES[0]}: HOME=$BATS_TEST_TMPDIR/t/asb-run-"[^/]+/bats-run-[^/]+/test/1/home ]]
  wait_until -m "the leaked keeper ended" [ ! -d "/proc/${FAKES[0]}" ]
  [ -z "$(ls -A "$BATS_TEST_TMPDIR/t")" ] # the run's directory is gone
}

@test "tests/run.sh: a keeper started during the run under another run's directory does not fail it, and is left alone (#444)" {
  # shellcheck disable=SC2016 # expanded by the inner test
  run_suite other "set -- \"\$OUTER/t/asb-run-other/test/1/home\"
$INNER_KEEPER"
  track "$(cat "$BATS_TEST_TMPDIR/kpid")"
  [ "$status" -eq 0 ]
  [[ "$output" == *"ok 1 other"* ]]
  [[ "$output" != *"left role keepers running"* ]]
  [ -d "/proc/${FAKES[0]}" ]
  [ -z "$(ls -A "$BATS_TEST_TMPDIR/t")" ] # the run's directory is gone
}

@test "tests/run.sh --no-tempdir-cleanup: bats' directory, which it names, is kept with the run's (#444)" {
  mkdir -p "$BATS_TEST_TMPDIR/t" "$BATS_TEST_TMPDIR/inner"
  # shellcheck disable=SC2016 # expanded by the inner test
  printf '@test "keep" {\n  echo kept >"$BATS_TEST_TMPDIR/mark"\n}\n' >"$BATS_TEST_TMPDIR/inner/keep.bats"
  run env -u AS_KEEPER_SCOPE -u AS_KEEPER_UID -u AS_REAL_HOME TMPDIR="$BATS_TEST_TMPDIR/t" \
    "$REPO_ROOT/tests/run.sh" "$BATS_TEST_TMPDIR/inner/keep.bats" --no-tempdir-cleanup
  [ "$status" -eq 0 ]
  [[ "$output" =~ BATS_RUN_TMPDIR:\ ("$BATS_TEST_TMPDIR/t/asb-run-"[^/]+/bats-run-[^/[:space:]]+) ]]
  [ "$(cat "${BASH_REMATCH[1]}/test/1/mark")" = kept ]
}
