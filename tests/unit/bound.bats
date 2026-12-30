#!/usr/bin/env bats
# What a launch binds, through the whole engine: what it makes on the host for its mounts, and when that goes again.
# The rules are the package's own tests' (tests/python); here is what only a launch shows: that each is carried out.
# shellcheck disable=SC2088 # a `~` in a [connect] line is the engine's to expand

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  C="$H/home/.claude"
  ST="$H/home/.local/state/agent-sandbox"
  PATHS="$ST/claude/${PROJ//[^A-Za-z0-9-]/-}/default/@paths"
  mkdir -p "$C" "$H/home/o" "$PROJ/sub"
  echo mine >"$H/home/o/f"
}

# store MODE PATH -- where the role keeps the project's PATH at MODE.
store() {
  local s="$PROJ/$2"
  s="${s#/}"
  printf '%s/%s/%s' "$PATHS" "$1" "${s//\//_}"
}

@test "a directory on the way of a path, in a store that this launch fills, is there once the store is, and the role cannot move it" {
  echo yours >"$PROJ/sub/a"
  run_engine -- asb --connect './sub/ = copy' --connect './sub/k/deep/ = read-only outside:~/o' claude --version
  [ "$status" -eq 0 ]
  local s
  s="$(store copy sub)"
  [ "$(<"$s/a")" = yours ]
  [ "$(stat -c '%F %a' "$s/k")" = "directory 700" ]
  argv_has --bind "$s/k" "$PROJ/sub/k"
  argv_has --ro-bind "$H/home/o" "$PROJ/sub/k/deep"
}

@test "an empty file that stands in a store for a link of the role's is gone when the session is" {
  run_engine -- asb --connect './sub/ = own' claude --version
  [ "$status" -eq 0 ]
  local s
  s="$(store own sub)"
  ln -s "$H/home/o/f" "$s/k"
  run_engine -- asb --connect './sub/ = own' --connect './sub/k = read-only outside:~/o/f' claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$H/home/o/f" "$PROJ/sub/k"
  [ ! -L "$s/k" ]
  [ ! -e "$s/k" ]
  [ "$(<"$H/home/o/f")" = mine ]
}

@test "under an account, an empty directory where the base has a link gives way to the link" {
  mkdir -p "$ST/claude/accounts/work/link"
  ln -s somewhere "$C/link"
  run_engine -- asb --account work claude --version
  [ "$status" -eq 0 ]
  [ "$(readlink "$ST/claude/accounts/work/link")" = somewhere ]
}
