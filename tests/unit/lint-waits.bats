#!/usr/bin/env bats
# scripts/lint-waits.sh (#502): each fixed wait it refuses, each form it passes, and the
# tree's own tests passing it. A probe file per form, so the lint cannot pass falsely.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  L="$REPO_ROOT/scripts/lint-waits.sh"
  F="$BATS_TEST_TMPDIR/probe.bats"
}

# lint TEXT -- the lint run on a probe file holding TEXT
lint() {
  printf '%s\n' "$1" >"$F"
  run "$L" "$F"
}

@test "lint-waits: a sleep with a number is refused, named with its file and line" {
  lint $'@test "x" {\n  touch a\n  sleep 0.5\n}' # wait-ok: a probe of the lint
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "$F:3:   sleep 0.5" ] # wait-ok: a probe of the lint
  [[ "${lines[1]}" == "lint-waits: a fixed wait in the tests, above: "* ]]
}

@test "lint-waits: a whole-second sleep, one in a pipeline and one in the background are refused" {
  lint '  sleep 2' # wait-ok: a probe of the lint
  [ "$status" -eq 1 ]
  lint '  x && sleep 1.5; y' # wait-ok: a probe of the lint
  [ "$status" -eq 1 ]
  lint '  sleep 300 &' # wait-ok: a probe of the lint
  [ "$status" -eq 1 ]
}

@test "lint-waits: a number quoted, after --, after a tab or with no leading digit is refused" {
  local f
  for f in 'sleep "1"' "sleep '0.5'" $'sleep\t1' 'sleep -- 1' 'sleep .5'; do # wait-ok: a probe of the lint
    lint "  $f"
    [ "$status" -eq 1 ]
  done
}

@test "lint-waits: Python's time.sleep with a number is refused" {
  lint 'import time; time.sleep(0.2)' # wait-ok: a probe of the lint
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "$F:1: import time; time.sleep(0.2)" ] # wait-ok: a probe of the lint
}

@test "lint-waits: a count-poll is refused at its for line" {
  lint $'for ((i = 0; i < 60; i++)); do\n  [ -e f ] && break\n  sleep "$d"\ndone'
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "$F:1: for ((i = 0; i < 60; i++)); do" ]
  # shellcheck disable=SC2016 # the probe's own
  lint 'for ((i = 0; i < 60; i++)); do [ -e f ] && break; sleep "$d"; done'
  [ "$status" -eq 1 ]
}

@test "lint-waits: a for loop that does not sleep is no count-poll" {
  lint $'for ((i = 0; i < 3; i++)); do\n  echo "$i"\ndone'
  [ "$status" -eq 0 ]
}

@test "lint-waits: a line marked wait-ok with a reason passes, a bare mark does not" {
  lint '  sleep 300 & # wait-ok: a process that only has to live'
  [ "$status" -eq 0 ]
  lint '  sleep 300 & # wait-ok:' # wait-ok: a probe of the lint
  [ "$status" -eq 1 ]
}

@test "lint-waits: a count-poll marked on its for line or its sleep passes" {
  lint $'for ((i = 0; i < 9; i++)); do # wait-ok: a stimulus, nine signals apart\n  kill -USR1 "$p"\n  sleep "$d"\ndone'
  [ "$status" -eq 0 ]
  lint $'for ((i = 0; i < 9; i++)); do\n  kill -USR1 "$p"\n  sleep 0.01 # wait-ok: signals apart, the stimulus\ndone'
  [ "$status" -eq 0 ]
}

@test "lint-waits: the helpers pass, and sleep in a comment or a word passes" {
  lint $'wait_until -t 5 test -e f\nquiet_for 1.5\nwithin 2 cmd\nx="$(scaled 2)"'
  [ "$status" -eq 0 ]
  lint $'  # sleep 1 would race here\n  asleep 3\n  sleep_ms=4'
  [ "$status" -eq 0 ]
}

@test "lint-waits: the tree's tests pass it (scripts/check.sh runs it)" {
  run "$L"
  echo "$output"
  [ "$status" -eq 0 ]
}
