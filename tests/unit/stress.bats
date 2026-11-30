#!/usr/bin/env bats
# scripts/stress.sh (#502): its arguments, and that a failing test fails it and is named
# with its runs. Its two modes against the real suites run where integration does (CI's
# scheduled job, the test account); here it runs a small suite of its own.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  S="$REPO_ROOT/scripts/stress.sh"
  P="$BATS_TEST_TMPDIR/probe"
  mkdir -p "$P"
}

# probe NAME BODY -- a one-test suite $P/NAME.bats
probe() {
  printf '@test "%s" {\n%s\n}\n' "$1" "$2" >"$P/$1.bats"
}

# stress ARGS... -- `run` scripts/stress.sh ARGS, with no per-test timeout (bats 1.14
# leaves a failed test's countdown running, which would outlive this test), and not as
# a run that an outer stress.sh pinned already
stress() {
  run env -u AGENT_SANDBOX_TEST_WAIT_FACTOR -u BATS_TEST_TIMEOUT -u STRESS_PINNED STRESS_TEST_TIMEOUT= \
    TMPDIR="$BATS_TEST_TMPDIR" \
    "$S" "$@"
}

@test "stress.sh: no mode, or a mode it doesn't know, is a usage error" {
  stress
  [ "$status" -eq 2 ]
  [[ "${lines[0]}" == "scripts/stress.sh MODE "* ]]
  stress fast "$P"
  [ "$status" -eq 2 ]
}

@test "stress.sh: -k, -f and -j take a positive integer, -l a number" {
  stress crowded -k 0 "$P"
  [ "$status" -eq 2 ]
  [ "$output" = "stress: '0' is not a positive integer" ]
  stress crowded -f 1.5 "$P"
  [ "$output" = "stress: '1.5' is not a positive integer" ]
  stress crowded -j x "$P"
  [ "$output" = "stress: 'x' is not a positive integer" ]
  stress crowded -l -1 "$P"
  [ "$output" = "stress: -l needs a number, not '-1'" ]
  stress crowded -k
  [ "$status" -eq 2 ]
}

@test "stress.sh: slow mode needs kcov" {
  # PATH without any directory that has a kcov (coverage's CI jobs have one)
  local d p=""
  local IFS=:
  for d in $PATH; do
    [[ -x "$d/kcov" ]] || p+="${p:+:}$d"
  done
  run env -u STRESS_PINNED PATH="$p" "$S" slow -l 0 "$P"
  [ "$status" -eq 2 ]
  [[ "$output" == *"stress: slow mode needs kcov on PATH (scripts/install-kcov.sh)" ]]
}

@test "stress.sh: K passing runs exit 0, each run counted, the factor passed to the tests" {
  # shellcheck disable=SC2016 # the probe's own
  probe fine '[ "$AGENT_SANDBOX_TEST_WAIT_FACTOR" = 7 ]'
  stress crowded -k 2 -j 2 -l 0 -f 7 "$P"
  [ "$status" -eq 0 ]
  [[ "${lines[0]}" == "stress: crowded, 2 run(s), CPUs all ("*"), 2 tests at a time, 0 busy, factor 7; $P; out "* ]]
  [ "${lines[1]}" = "stress: run 1: ${lines[1]#stress: run 1: }" ]
  [[ "${lines[1]}" == *" s, 1 ok, 0 failed" ]]
  [[ "${lines[2]}" == *" s, 1 ok, 0 failed" ]]
  [ "${lines[3]}" = "stress: all 2 run(s) passed" ]
}

@test "stress.sh: a test that fails in some runs fails it, named with those runs" {
  probe fine 'true'
  # fails in the first two runs, passes in the third: $BATS_TEST_TMPDIR/n counts the runs
  probe flaky "echo x >>\"$BATS_TEST_TMPDIR/n\"; [ \"\$(wc -l <\"$BATS_TEST_TMPDIR/n\")\" -gt 2 ]"
  stress crowded -k 3 -j 2 -l 0 "$P"
  [ "$status" -eq 1 ]
  [[ "$output" == *"stress: run 1: "*" s, 1 ok, 1 failed"* ]]
  [[ "$output" == *"stress: run 3: "*" s, 2 ok, 0 failed"* ]]
  [[ "$output" == *"stress: FAILED, the tests with their runs"* ]]
  [ "${lines[-1]}" = "  flaky  (runs 1,2)" ]
}

@test "stress.sh: -F runs only the tests that match" {
  probe fine 'true'
  probe broken 'false'
  stress crowded -k 1 -j 2 -l 0 -F fine "$P"
  [ "$status" -eq 0 ]
}

@test "stress.sh: -o keeps each run's TAP" {
  probe fine 'true'
  stress crowded -k 2 -j 2 -l 0 -o "$BATS_TEST_TMPDIR/out" "$P"
  [ "$status" -eq 0 ]
  grep -qx 'ok 1 fine.*' "$BATS_TEST_TMPDIR/out/run-2.tap"
}

@test "stress.sh: -c pins the run, and its CPUs are what the tests see" {
  command -v taskset >/dev/null || skip "no taskset"
  # shellcheck disable=SC2016 # the probe's own
  probe pinned '[ "$(nproc)" -eq 1 ]'
  stress crowded -k 1 -j 2 -l 1 -c 0 "$P"
  [ "$status" -eq 0 ]
  [[ "${lines[0]}" == "stress: crowded, 1 run(s), CPUs 0 (1), 2 tests at a time, 1 busy, factor 1; "* ]]
}
