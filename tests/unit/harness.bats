#!/usr/bin/env bats
# The test harness itself. A broken assertion is worse than a missing one: it
# reports a guarantee nobody is checking, and the suite stays green while the
# thing it claims to protect rots.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
}

@test "run ! fails the test when the command succeeds, and passes when it fails" {
  # The suite's every negative assertion is `run ! cmd`. On bats < 1.5.0 the
  # `!` is not a flag but a command, which does not exist, so `run` records
  # status 127 and returns 0 -- and the test passes without checking anything.
  # bats_require_minimum_version in the helper refuses such a bats; this proves
  # the idiom is live on the bats actually running, by running it and reading
  # the report rather than trusting the version string.
  local t="$BATS_TEST_TMPDIR/probe.bats"
  cat >"$t" <<BATS
setup() { load "$BATS_TEST_DIRNAME/../helpers/common"; }
@test "negative assertion that should fail" { run ! true; }
@test "negative assertion that should pass" { run ! false; }
BATS
  # without scripts/coverage.sh's per-test timeout: bats 1.14 waits out a failed test's
  # countdown when it runs one test at a time, 600 s here under kcov (#462)
  run env -u BATS_TEST_TIMEOUT bats "$t"
  [ "$status" -ne 0 ]
  [[ "$output" == *"not ok 1 negative assertion that should fail"* ]]
  [[ "$output" == *"ok 2 negative assertion that should pass"* ]]
  [[ "$output" != *"BW02"* ]] # the version floor is declared, so no warning either
}

# ----- the engine's Python components under AGENT_SANDBOX_TEST_PYTHON -------------
# scripts/coverage.sh measures join.py and connect-sync.py by setting the override;
# a site that ran python3 itself would leave its component unmeasured, and silently.

@test "the engine runs no Python component with python3 itself: every one goes through _as_python" {
  # The engine runs no python3 of its own any more, its inline blocks included (#504;
  # tests/unit/python-env.bats); here, a component is a file, run as `python3 "$file"`
  # -- which must not appear.
  run grep -nE '(^|[^-_a-z])python3 +["$]' "$ENGINE"
  [ "$status" -eq 1 ]
  [ -z "$output" ]
  # shellcheck disable=SC2016 # the engine's text, $ and all
  grep -qE '^ *_as_python "\$join" ' "$ENGINE"
}

# recording -- AGENT_SANDBOX_TEST_PYTHON is an interpreter that writes its arguments to $H/rec-py.log, a line for each start, and runs the real one
recording() {
  # A recording interpreter: its arguments, one launch per line, then the real python3.
  cat >"$H/bin/rec-py" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "${*##*/}" >>"${0%/*}/../rec-py.log"
exec python3 "$@"
STUB
  chmod +x "$H/bin/rec-py"
  AGENT_SANDBOX_TEST_PYTHON="$H/bin/rec-py"
}

@test "AGENT_SANDBOX_TEST_PYTHON runs the join" {
  make_harness
  recording
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  grep -q 'join-stub.py ' "$H/rec-py.log" # _as_keeper_join
}

@test "the sync and the shadow check run in the launch's one question, by asb's Python, and are the component that AGENT_SANDBOX_CONNECT_SYNC names" {
  make_harness
  recording
  mkdir -p "$H/home/.claude/skills"
  printf 'V1\n' >"$H/home/.claude/skills/s.md"
  # a component that says that it was loaded, and then is the real one
  { cat "$REPO_ROOT/components/connect-sync.py" && printf 'open(%s, "a").write("loaded\\n")\n' "'$H/loaded'"; } | sed '/^if __name__/,/^    sys.exit/d' >"$H/named.py"
  local what
  for what in copy copy-on-write; do
    : >"$H/rec-py.log"
    rm -f "$H/loaded"
    run_engine AGENT_SANDBOX_CONNECT_SYNC="$H/named.py" -- asb --connect "skills=$what native" claude --version
    [ "$status" -eq 0 ]
    grep -q "__main__.py launch " "$H/rec-py.log"
    grep -qx loaded "$H/loaded"
  done
  grep -qF V1 "$H"/home/.local/state/agent-sandbox/claude/*/default/skills/copy/*/s.md
  # one that is not there refuses the launch, with the status of any refusal
  run_engine AGENT_SANDBOX_CONNECT_SYNC="$H/none.py" -- asb --connect "skills=copy native" claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"cannot find the sync helper at $H/none.py"* ]]
  [ ! -s "$H/argv" ]
}

@test "coverage_run.py runs a program given on stdin, as the engine's inline blocks give theirs (_as_python -)" {
  local d="$BATS_TEST_TMPDIR/cov"
  mkdir -p "$d"
  printf '[run]\ninclude = %s/components/*\ndisable_warnings = no-data-collected\n' "$REPO_ROOT" >"$d/rc"
  # scripts/coverage.sh's words, with the program on stdin and its arguments after the -
  run python3 -I "$REPO_ROOT/tests/helpers/coverage_run.py" "$d" "$d/rc" - a b <<<'import sys; print(sys.argv)'
  [ "$status" -eq 0 ]
  [ "$output" = "['-', 'a', 'b']" ]
}

@test "python_cmd: python3, or the override's words, as the engine splits them" {
  unset AGENT_SANDBOX_TEST_PYTHON
  python_cmd
  [ "${PYTHON_CMD[*]}" = python3 ]
  AGENT_SANDBOX_TEST_PYTHON="/x/python3 /y/coverage_run.py /data /rc"
  python_cmd
  [ "${#PYTHON_CMD[@]}" -eq 4 ] && [ "${PYTHON_CMD[1]}" = /y/coverage_run.py ]
  engine_cmd /e
  [ "${ENGINE_CMD[0]}" = "AGENT_SANDBOX_TEST_PYTHON=$AGENT_SANDBOX_TEST_PYTHON" ]
}
