#!/usr/bin/env bats
# asb --init MODEL [ROLE=N ...] [--env NAME] (#225): a project's .agent-sandbox, .asb/,
# purpose files, coord index and clones, written from a development model. Real git.
# This file: a linked .agent-sandbox, and --init inside a sandbox, by the whole asb. The other
# paths --init refuses to write through are tests/python/test_init_links.py's (#389).
# The helpers several of the init-*.bats files use: tests/helpers/init.bash.
load "$BATS_TEST_DIRNAME/../helpers/init"

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  git -C "$PROJ" init -q
  git -C "$PROJ" config user.name tester
  git -C "$PROJ" config user.email tester@example.org
  git -C "$PROJ" commit -q --allow-empty -m init
}

@test "--init and --apply refuse a symbolically linked .agent-sandbox, dangling or not: nothing written through it" {
  local df="$PROJ/.agent-sandbox"
  # a link to a file outside, as a sandbox with the project read-write could leave
  printf 'mine\n' >"$H/outside"
  ln -s "$H/outside" "$df"
  init -- github
  [ "$status" -eq 2 ]
  [[ "$output" == *"--init: .agent-sandbox is a symbolic link, and asb does not write through one: replace it with a regular file and run --init again"* ]]
  [ "$(cat "$H/outside")" = mine ]
  [ ! -e "$PROJ/.asb" ]
  engine_cmd
  run bash -c 'cd "$1" && printf "y\n" | env -i HOME="$2" PATH="$3" "${@:4}" --profile claude --apply "[allow]" example.org 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 2 ]
  [[ "$output" == *"--apply: .agent-sandbox is a symbolic link, and asb does not write through one"* ]]
  [ "$(cat "$H/outside")" = mine ]
  # a dangling one: its target is not made
  rm -f "$df"
  ln -s "$H/nowhere" "$df"
  init -- github
  [ "$status" -eq 2 ]
  [ ! -e "$H/nowhere" ]
  engine_cmd
  run bash -c 'cd "$1" && printf "y\n" | env -i HOME="$2" PATH="$3" "${@:4}" --profile claude --apply "[allow]" example.org 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 2 ]
  [ ! -e "$H/nowhere" ]
}

@test "--init runs on the host: inside a sandbox it is refused, exit 2, and nothing is written" {
  # Inside is pid 1 being bubblewrap (_as_inside_sandbox), which a unit test cannot
  # arrange; the engine is sourced and that one test answered yes.
  # shellcheck disable=SC2016 # expanded by the inner bash
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c '
    cd "$1" && source "$2" && _as_inside_sandbox() { return 0; } && agent_sandbox --init roles
  ' _ "$PROJ" "$ENGINE" </dev/null
  [ "$status" -eq 2 ]
  [[ "$output" == "agent-sandbox: inside a sandbox asb runs a command as it is, "* && "${#lines[@]}" -eq 1 ]]
  [ "$(ls -A "$PROJ")" = .git ]
}
