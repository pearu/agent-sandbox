#!/usr/bin/env bats
# The wait helpers of tests/helpers/common.bash (#502): wait_until, quiet_for, within,
# scaled, and the factor AGENT_SANDBOX_TEST_WAIT_FACTOR. A test that names a factor here
# loads the harness again with it: the helpers read it once, at load. Every time bound
# below is a lower bound, or a count that load can only make smaller, so this file holds
# under kcov and a loaded host too.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
}

# with_factor N -- the harness loaded again with factor N
with_factor() {
  AGENT_SANDBOX_TEST_WAIT_FACTOR="$1" load "$BATS_TEST_DIRNAME/../helpers/common"
}

# usec -- the clock in microseconds
usec() { echo "${EPOCHREALTIME//[!0-9]/}"; }

@test "wait_until returns at the event: CMD runs until it first succeeds, and no more" {
  n=0
  third() {
    n=$((n + 1))
    ((n >= 3))
  }
  wait_until -t 600 third
  [ "$n" -eq 3 ]
}

@test "wait_until: a failing CMD ends no test, under bats' errexit and ERR trap" {
  n=0
  fails_twice() {
    n=$((n + 1))
    false
    ((n >= 3))
  }
  wait_until fails_twice
  [ "$n" -eq 3 ]
}

@test "wait_until times out by the clock, not by a count of polls" {
  with_factor 1
  n=0
  slow() {
    n=$((n + 1))
    sleep 0.4 # wait-ok: a slow command, the stimulus
    return 1
  }
  local t0 st=0
  t0="$(usec)"
  wait_until -t 1 slow 2>/dev/null || st=$? # not `run`: its subshell would keep n
  [ "$st" -eq 1 ]
  (($(usec) - t0 >= 1000000))
  # a deadline of 20 polls would have run it 20 times
  ((n <= 4))
}

@test "wait_until's timeout says MSG, how long it waited, the deadline and factor, the command, and its last output" {
  with_factor 1
  said() {
    echo "looked: nothing yet"
    return 1
  }
  run wait_until -t 0.2 -m "the marker" said x
  [ "$status" -eq 1 ]
  [[ "${lines[0]}" =~ ^wait_until:\ the\ marker:\ not\ after\ 0\.[0-9]{3}\ s\ \(0\.2\ s\ x\ factor\ 1\):\ said\ x$ ]]
  [ "${lines[1]}" = "wait_until: the last output of the command:" ]
  [ "${lines[2]}" = "looked: nothing yet" ]
}

@test "wait_until with no MSG says it timed out" {
  run wait_until -t 0.1 false
  [[ "${lines[0]}" == "wait_until: timed out: not after "* ]]
}

@test "a factor of 3 triples wait_until's deadline" {
  with_factor 3
  local t0
  t0="$(usec)"
  run wait_until -t 0.4 false
  [ "$status" -eq 1 ]
  (($(usec) - t0 >= 1200000))
  [[ "${lines[0]}" == *"(0.4 s x factor 3): false" ]]
}

@test "scaled multiplies by the factor, decimals included" {
  with_factor 3
  [ "$(scaled 0.4)" = "1.200000" ]
  [ "$(scaled 2)" = "6.000000" ]
  with_factor 1
  [ "$(scaled 0.05)" = "0.050000" ]
}

@test "quiet_for sleeps SECS times the factor" {
  with_factor 2
  local t0
  t0="$(usec)"
  quiet_for 0.3
  (($(usec) - t0 >= 600000))
}

@test "within fails a CMD that took longer than SECS times the factor, saying so" {
  with_factor 1
  run within 0.1 sleep 0.3 # wait-ok: the slow command within measures
  [ "$status" -eq 1 ]
  [[ "$output" =~ ^within:\ sleep\ 0\.3\ took\ [0-9]+\.[0-9]{3}\ s,\ more\ than\ 0\.100\ s\ \(0\.1\ s\ x\ factor\ 1\)$ ]]
}

@test "within scales: the same CMD is within a bound a large factor makes long" {
  with_factor 100
  within 0.1 sleep 0.3 # wait-ok: the slow command within measures
}

@test "within returns CMD's own status when it was quick enough" {
  with_factor 100
  run within 1 sh -c 'exit 7'
  [ "$status" -eq 7 ]
}

@test "a factor that is not a positive integer is refused when the harness loads" {
  local src="$BATS_TEST_DIRNAME/../helpers/common.bash"
  run env AGENT_SANDBOX_TEST_WAIT_FACTOR=1.5 bash -c "source '$src'"
  [ "$status" -eq 1 ]
  [ "$output" = "AGENT_SANDBOX_TEST_WAIT_FACTOR must be a positive integer, not '1.5'" ]
  run env AGENT_SANDBOX_TEST_WAIT_FACTOR=0 bash -c "source '$src'"
  [ "$status" -eq 1 ]
}

@test "a time that is not a number is refused" {
  run wait_until -t soon true
  [ "$status" -eq 2 ]
  [ "$output" = "wait: 'soon' is not a number of seconds" ]
  run scaled 1e3
  [ "$status" -eq 2 ]
}
