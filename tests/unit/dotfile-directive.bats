#!/usr/bin/env bats
# A section's directives (T69): a line `@owner [= MODEL]` speaks about its section and is
# never one of its entries. `@owner` is --init's mark of the model that wrote the section,
# for the review only: --apply counts it as none of the section's lines, and an approval
# removes it from the file. That a launch reads nothing from it, in every section kind, is
# tests/python/test_dotfile_reading.py's. Stub bwrap.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  CFG="$H/home/.config/agent-sandbox"
}

# Record approval of $PROJ/.agent-sandbox the way the engine's --trust would.
trust() {
  local t="$CFG/trust"
  mkdir -p "$t"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 \
    >"$t/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

# Run `--apply ARGS...` from inside the project, feeding $1 as the prompt answers.
run_apply() {
  local answers="$1"
  shift
  engine_cmd
  run bash -c '
    cd "$2" || exit 99
    h="$1" a="$3" n="$4"
    shift 4
    e=("${@:1:n}")
    shift "$n"
    env -i HOME="$h/home" PATH="$h/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$h/base" "${e[@]}" --profile claude --apply "$@" < <(printf "%b" "$a")
  ' _ "$H" "$PROJ" "$answers" "${#ENGINE_CMD[@]}" "${ENGINE_CMD[@]}" "$@"
}

@test "[connect] '@data/ = read-only': a line starting with @ whose name is no directive's is read as on main, a path relative to the project (T69)" {
  mkdir -p "$PROJ/@data"
  printf '[connect]\n@data/ = read-only\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$PROJ/@data" "$PROJ/@data"
  run_review
  [[ "$output" != *directive* ]]
  run_apply 'n\n' '[connect]' '@cache/ = own'
  [ "$status" -eq 0 ]
  [[ "$output" == *"added to [connect]: @cache/ = own"* ]]
}
