#!/usr/bin/env bats
# scripts/launch-probe.sh (#504): its arguments, refused with a reason when wrong, and the
# shape of what it prints: a line per preset, numbers where numbers are measured, and
# the commands a traced launch started.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  P="$REPO_ROOT/scripts/launch-probe.sh"
  t=$'\t' n='[0-9]+' c='[1-9][0-9]*'
}

# cmd_line PRESET COMMAND -- the `cmd` line counting COMMAND in $output, if any
cmd_line() {
  printf '%s\n' "$output" | grep -E "^cmd${t}$1${t}${c}${t}$2\$"
}

@test "launch-probe: --help prints its usage" {
  run "$P" --help
  [ "$status" -eq 0 ]
  [[ "${lines[0]}" == "scripts/launch-probe.sh [-n RUNS] [--presets \"P...\"] [--no-strace] [--whole] [--tsv]"* ]]
}

@test "launch-probe: a count of runs that is not 1 or more, an unknown preset or argument, a missing engine, each refused" {
  run "$P" -n 0
  [ "$status" -eq 2 ]
  [ "$output" = "launch-probe: -n needs a count of runs, 1 or more" ]
  run "$P" --presets "shared bogus"
  [ "$status" -eq 2 ]
  [ "$output" = "launch-probe: unknown preset: bogus (shared, inherit, default)" ]
  run "$P" --fast
  [ "$status" -eq 2 ]
  [ "$output" = "launch-probe: unknown argument: --fast (--help)" ]
  run "$P" --engine "$BATS_TEST_TMPDIR/none"
  [ "$status" -eq 2 ]
  [ "$output" = "launch-probe: --engine needs the engine's file" ]
}

@test "launch-probe: --tsv with no strace: one line per preset, its times in ms, no counts, the launch's status" {
  run "$P" -n 1 --presets "shared default" --no-strace --tsv
  [ "$status" -eq 0 ]
  [ "${#lines[@]}" -eq 2 ]
  [[ "${lines[0]}" =~ ^shared${t}1${t}${n}${t}${n}${t}${n}${t}-${t}-${t}-${t}0$ ]]
  [[ "${lines[1]}" =~ ^default${t}1${t}${n}${t}${n}${t}${n}${t}-${t}-${t}-${t}0$ ]]
}

@test "launch-probe: --tsv under strace: the processes, the forks and the python3 counted, and the commands by count" {
  command -v strace >/dev/null || skip "no strace"
  [[ -z "${AGENT_SANDBOX_KCOV:-}" ]] || skip "kcov traces the launch itself; strace under it counts kcov's work"
  run "$P" -n 1 --presets shared --tsv
  [ "$status" -eq 0 ]
  [[ "${lines[0]}" =~ ^shared${t}1${t}${n}${t}${n}${t}${n}${t}${c}${t}${c}${t}${c}${t}0$ ]]
  # every launch canonicalises its paths, and runs the stub bwrap
  cmd_line shared realpath
  cmd_line shared bwrap
}

@test "launch-probe: the table for a person: a header, a line per preset with its median in ms" {
  run "$P" -n 1 --presets inherit --no-strace
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "preset    runs   median    min    max  execve  forks python3 status" ]
  [[ "${lines[1]}" =~ ^inherit\ +1\ +[0-9]+\ ms\ +[0-9]+\ +[0-9]+\ +-\ +-\ +-\ +0$ ]]
}
