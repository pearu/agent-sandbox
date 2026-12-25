#!/usr/bin/env bats
# asb --init MODEL [ROLE=N ...] [--env NAME] (#225): a project's .agent-sandbox, .asb/,
# purpose files, coord index and clones, written from a development model. Real git;
# conda is a stub that records what it was asked and makes the prefix.
# This file: a re-run of --init on a file from an older model, one of the few tests of the
# whole asb kept for --init; the others of a re-run are tests/python/test_init_rerun.py (T94).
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
  cat >"$H/bin/conda-stub" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"${CONDA_LOG:?}"
while [[ $# -gt 0 ]]; do [[ "$1" == -p ]] && { mkdir -p "$2/conda-meta"; break; }; shift; done
STUB
  chmod +x "$H/bin/conda-stub"
}

# a test that takes write permission away gives it back, so bats can clean up; the
# processes a faked running sandbox stood on (running, below) end
teardown() {
  [[ -z "${H:-}" ]] || chmod -R u+w "$H" 2>/dev/null || true
  local pid
  if [[ -n "${H:-}" && -f "$H/shm" ]]; then
    rm -rf -- "$(cat "$H/shm")"
  fi
  if [[ -n "${H:-}" && -f "$H/sleeps" ]]; then
    while read -r pid; do kill "$pid" 2>/dev/null || true; done <"$H/sleeps"
  fi
  return 0
}

@test "run again on a file from an older model: the lines the model gained that an existing section lacks, one --apply per section, loud" {
  init -- roles
  [ "$status" -eq 0 ]
  [[ "$output" != *"your .agent-sandbox lacks"* && "$output" != *"--apply line"* ]] # a fresh file: nothing
  dot_view "$PROJ/.agent-sandbox" | grep -qxF 'Bash(gh pr comment:*)'
  # the file as an older model wrote it: no start line for the Gate, one rule fewer
  sed -i -e '/^\[briefing:gate\]/,/^\[/{/^[[:space:]]*start = /d}' -e '/^[[:space:]]*Bash(gh pr comment:\*)$/d' "$PROJ/.agent-sandbox" # T83: items indented
  run ! grep -q '^start = .asb/start/gate.md' <(dot_view "$PROJ/.agent-sandbox")
  cp "$PROJ/.agent-sandbox" "$H/before"
  init -- roles
  [ "$status" -eq 0 ]
  cmp "$H/before" "$PROJ/.agent-sandbox" # an existing section is never changed
  [[ "$output" == *"agent-sandbox: --init: 2 lines model 'roles' has now that your .agent-sandbox lacks -- --init does not write into an existing file; add them with:"* ]]
  [ "$(grep -c '^    agent-sandbox --apply ' <<<"$output")" -eq 2 ]
  grep -qxF "    agent-sandbox --apply '[permissions:gate]' 'Bash(gh pr comment:*)'" <<<"$output"
  grep -qxF "    agent-sandbox --apply '[briefing:gate]' 'start = .asb/start/gate.md'" <<<"$output"
  # before the summary, which points at it
  [ "$(grep -n 'lacks -- --init does not write' <<<"$output" | cut -d: -f1)" -lt "$(grep -n '^Next, yours:' <<<"$output" | cut -d: -f1)" ]
  [[ "$output" == *"  - the --apply lines above: what model 'roles' gained that your existing sections lack"* ]]
}
