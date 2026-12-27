#!/usr/bin/env bats
# Which binary a launch runs (#6, _as_resolve_bin): for a profile with an install recipe
# (claude), the version `asb --install` made current, under every preset, never one on
# PATH, its directory bound read-only and alone; for a profile without one (`plain`,
# tests/helpers/common.bash), the name looked up on PATH, its file bound; a path always
# what it names. The harness installs the stub agent as claude 2.1.300.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  I="${STUB_AGENT_DIR%/*}" # <state>/claude/install
  # a claude first on PATH that is not the installed one: never what runs
  mkdir -p "$H/pathbin"
  printf '#!/bin/sh\necho path-agent\n' >"$H/pathbin/claude"
  chmod +x "$H/pathbin/claude"
  LPATH="$H/pathbin:$H/bin:/usr/bin:/bin"
}

@test "a profile with an install recipe runs its installed current version under every preset, never the one on PATH" {
  local p
  for p in isolated inherit shared native; do
    run_engine PATH="$LPATH" -- asb --preset "$p" claude --version
    [ "$status" -eq 0 ]
    [ "${JOINV[0]}" = "$STUB_AGENT_DIR/claude" ]
    run ! grep -qxF -- "$H/pathbin/claude" "$H/argv"
  done
  # --agent and [agent] command name it the same way
  run_engine PATH="$LPATH" -- asb --agent claude
  [ "$status" -eq 0 ]
  [ "${JOINV[0]}" = "$STUB_AGENT_DIR/claude" ]
  # no sandbox at all: still the installed one, run directly
  run_engine PATH="$LPATH" -- asb --preset none claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: --version"* ]]
  [[ "$output" != *path-agent* ]]
}

@test "the installed version's directory is bound read-only and alone, under every preset; outside native, current names it" {
  local p
  for p in isolated inherit shared native; do
    run_engine -- asb --preset "$p" claude --version
    [ "$status" -eq 0 ]
    argv_has --ro-bind "$STUB_AGENT_DIR" "$STUB_AGENT_DIR"
    run ! argv_has --bind "$STUB_AGENT_DIR" "$STUB_AGENT_DIR"                  # never writable
    run ! argv_has --ro-bind "$STUB_AGENT_DIR/claude" "$STUB_AGENT_DIR/claude" # not the file alone
    run ! grep -qxF -- "$I" "$H/argv"                                          # nor the install/ of every version
    if [ "$p" = native ]; then
      run ! grep -qxF -- "$I/current" "$H/argv" # the host's own current is there
    else
      argv_has --symlink 2.1.300 "$I/current"
    fi
  done
}

@test "a path is what it names, its file bound alone, for a profile with an install recipe too" {
  run_engine PATH="$LPATH" -- asb --profile claude "$H/pathbin/claude" --version
  [ "$status" -eq 0 ]
  [ "${JOINV[0]}" = "$H/pathbin/claude" ]
  argv_has --ro-bind "$H/pathbin/claude" "$H/pathbin/claude"
  run ! grep -qxF -- "$STUB_AGENT_DIR" "$H/argv"
  run ! grep -qxF -- --symlink "$H/argv"
  # with nothing installed, a path still runs
  rm -rf "$I"
  run_engine -- asb --profile claude "$H/pathbin/claude" --version
  [ "$status" -eq 0 ]
  [ "${JOINV[0]}" = "$H/pathbin/claude" ]
}

@test "a profile with no install recipe is looked up on PATH, under every preset, its file bound" {
  plain_profiles
  local p
  for p in isolated inherit shared native; do
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --preset "$p" plain --version
    [ "$status" -eq 0 ]
    [ "${JOINV[0]}" = "$PLAIN_BIN" ]
    argv_has --ro-bind "$PLAIN_BIN" "$PLAIN_BIN" # outside $HOME: bound under native too
  done
}
