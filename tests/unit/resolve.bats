#!/usr/bin/env bats
# Which binary a launch runs (#6), by whole runs: for a profile with an install recipe
# (claude), the version `asb --install` made current, under every preset, never one on
# PATH, its directory bound read-only and alone; for a profile without one (`plain`,
# tests/helpers/common.bash), the name looked up on PATH, its file bound; a path always
# what it names. The harness installs the stub agent as claude 2.1.300. The rule itself, each
# broken install and each refusal: tests/python/test_which.py.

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

@test "a PATH entry that is not an absolute path is passed over: the project's own file of that name is never the agent" {
  plain_profiles
  local p
  mkdir "$H/proj/sub"
  for p in "$H/proj/plain" "$H/proj/sub/plain"; do
    printf '#!/bin/sh\necho the-projects-own\n' >"$p"
    chmod +x "$p"
  done
  for p in . sub ../proj ./sub/; do
    run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" PATH="$p:$H/bin:/usr/bin:/bin" -- asb plain --version
    [ "$status" -eq 0 ]
    [ "${JOINV[0]}" = "$PLAIN_BIN" ]
    run ! grep -q "$H/proj/.*plain" "$H/argv"
  done
  # nor is it found where nothing else is
  rm "$PLAIN_BIN"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" PATH=".:$H/bin:/usr/bin:/bin" -- asb plain --version
  [ "$status" -eq 1 ]
  [ "$output" = "agent-sandbox: no 'plain' on PATH to run. Install the agent, or name its binary: asb --profile plain /path/to/plain" ]
  [ ! -s "$H/argv" ]
}

@test "a profile's own command that is a relative path is refused: the project's file is never the agent" {
  plain_profiles
  local c how
  mkdir -p "$H/proj/bin" "$H/profiles/plain/bin"
  printf '#!/bin/sh\necho the-projects-own\n' >"$H/proj/bin/plain"
  printf '#!/bin/sh\necho the-profiles-own\n' >"$H/profiles/plain/bin/plain"
  chmod +x "$H/proj/bin/plain" "$H/profiles/plain/bin/plain"
  for c in bin/plain ./bin/plain \~/bin/plain; do
    printf '[agent]\ncommand = %s\n' "$c" >"$H/profiles/plain/agent-sandbox"
    for how in shared none; do
      run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --preset "$how" --profile plain
      [ "$status" -eq 1 ]
      [ "$output" = "agent-sandbox: profile 'plain': $H/profiles/plain/agent-sandbox: [agent] command = '$c' is neither a name nor an absolute path: write {profile}/PATH for a program that ships with the profile, the absolute path of another, or a name, which PATH or asb's install answers" ]
      [ ! -s "$H/argv" ]
    done
  done
  printf '[agent]\ncommand = {profile}/bin/plain\n' >"$H/profiles/plain/agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --preset none --profile plain
  [ "$status" -eq 0 ]
  [[ "$output" == *the-profiles-own* ]]
}

@test "an answer of the package's that is not whole is no binary: the launch is refused, and runs nothing" {
  local py how
  py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  # a Python that answers `which` by $H/how, and is itself for all else
  # shellcheck disable=SC2016 # the stand-in's own expansions
  printf '#!/bin/bash\nif [[ "$2" == which ]]; then . "%s/how"; else exec "%s" -I -S "$@"; fi\n' "$H" "$py" >"$H/py"
  chmod +x "$H/py"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash), which has coverage.sh's there else
  AGENT_SANDBOX_TEST_PYTHON="$H/py"
  : >"$H/text"
  # (the last: `not installed`, which only a launch that may be offered the install asks to be told)
  for how in 'exit 1' 'exit 0' 'exit 139' "printf '%s\\0' '$H/bin/claude'" "printf '%s\\0' '$H/bin/claude' ''; exit 1" "printf '%s\\0' '$H/bin/claude' '' x" \
    "printf '%s\\0' '$H/nowhere' ''" "printf '%s\\0' '$H/text' ''" "printf '%s\\0' '' ''" 'exit 4'; do
    printf '%s\n' "$how" >"$H/how"
    run_engine -- asb claude --version
    [ "$status" -eq 1 ] || {
      echo "$how: $status"
      false
    }
    [ ! -s "$H/argv" ]
    run_engine -- asb --preset none claude --version
    [ "$status" -eq 1 ]
    [[ "$output" != *"stub-agent argv"* ]]
  done
  # and a whole one is
  printf "printf '%%s\\\\0' '%s/claude' ''\n" "$STUB_AGENT_DIR" >"$H/how"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ "${JOINV[0]}" = "$STUB_AGENT_DIR/claude" ]
}

@test "a version of which the package says nothing is said all the same, with that" {
  local py how
  py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  # shellcheck disable=SC2016 # the stand-in's own expansions
  printf '#!/bin/bash\nif [[ "$2" == version ]]; then . "%s/how"; else exec "%s" -I -S "$@"; fi\n' "$H" "$py" >"$H/py"
  chmod +x "$H/py"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash), which has coverage.sh's there else
  AGENT_SANDBOX_TEST_PYTHON="$H/py"
  for how in 'exit 1' 'exit 0' "printf 'claude 2.1.300\\0\\0'; exit 1" "printf 'claude 2.1.300'"; do
    printf '%s\n' "$how" >"$H/how"
    run_engine AGENT_SANDBOX_VERBOSE=off -- asb claude
    [ "$status" -eq 0 ]
    [[ "$output" == *"agent-sandbox: agent: claude 2.1.300 (whether it is tested with asb, and the pin, could not be told)"* ]]
  done
}
