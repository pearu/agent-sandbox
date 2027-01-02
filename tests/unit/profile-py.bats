#!/usr/bin/env bats
# profiles/claude/profile.py as the helper of profile.sh: the result of a turn of --serve, its
# refusals, and the exit codes that profile_serve_result goes by. What the file says as a
# module, which asb's package asks, is tested by tests/python/test_profile_claude.py and
# test_profile_claude_session.py.
#
# AGENT_SANDBOX_TEST_PYTHON may wrap the interpreter, e.g. "coverage run -a ..." for the
# coverage stage.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  PY="$REPO_ROOT/profiles/claude/profile.py"
}
py() { ${AGENT_SANDBOX_TEST_PYTHON:-python3} "$PY" "$@"; }

@test "a call it does not understand is a usage error, exit 2" {
  run py
  [ "$status" -eq 2 ]
  run py serve-result
  [ "$status" -eq 2 ]
  [[ "$output" == *"profile.py serve-result FILE"* ]]
  run py bogus "$BATS_TEST_TMPDIR"
  [ "$status" -eq 2 ]
  run py serve-result "$BATS_TEST_TMPDIR/none"
  [ "$status" -eq 1 ]
  [[ "$output" == "serve-result: "*"No such file or directory"* ]]
}
