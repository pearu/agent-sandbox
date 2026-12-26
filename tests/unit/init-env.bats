#!/usr/bin/env bats
# asb --init MODEL [ROLE=N ...] [--env NAME] (#225): a project's .agent-sandbox, .asb/,
# purpose files, coord index and clones, written from a development model. Real git;
# conda is a stub that records what it was asked and makes the prefix.
# This file: a project that tracks .env, and --env-dir (#389); the rest of the environment is
# tests/python/test_init_env.py (T94).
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

@test "a project that tracks .env: --env refused, exit 2, nothing written; --env-dir names the clones' environment directory, kept by a re-run (#389)" {
  mkdir -p "$H/conda/envs/x-dev/conda-meta"
  local df="$PROJ/.agent-sandbox"
  printf 'SECRET=1\n' >"$PROJ/.env"
  git -C "$PROJ" add .env
  git -C "$PROJ" commit -q -m env
  tree_of "$PROJ" >"$H/before"
  init MAMBA_ROOT_PREFIX="$H/conda" CONDA_EXE="$H/bin/conda-stub" CONDA_LOG="$H/conda.log" -- roles --env x-dev
  [ "$status" -eq 2 ]
  [[ "$output" == *"--init: the project tracks .env, where --init makes implementer-1's environment (.asb/impl/1/.env): run --init again with --env-dir OTHER, a name the project does not track (e.g. --env-dir _env); nothing was written"* ]]
  tree_of "$PROJ" >"$H/after"
  cmp "$H/before" "$H/after"
  [ ! -e "$H/conda.log" ]
  # another name: the prefix lines, the clone's environment and the purpose files say it
  init MAMBA_ROOT_PREFIX="$H/conda" CONDA_EXE="$H/bin/conda-stub" CONDA_LOG="$H/conda.log" -- roles --env x-dev --env-dir _env
  [ "$status" -eq 0 ]
  dot_view "$df" | grep -qx 'prefix = \.asb/impl/1/_env'
  run ! grep -qF 'impl/1/.env' "$df"
  [ -d "$PROJ/.asb/impl/1/_env/conda-meta" ]
  [ -f "$PROJ/.asb/impl/1/.env" ] # the project's own, untouched
  grep -qF 'conda env update -p .asb/impl/1/_env -f environment.yml --prune' "$PROJ/.asb/roles/implementer-1.md"
  grep -qF '.asb/impl/N/_env/bin/...' "$PROJ/.asb/roles/reviewer-1.md"
  grep -qF "with its _env" "$df"
  # a re-run without --env-dir keeps the name the file records
  init MAMBA_ROOT_PREFIX="$H/conda" CONDA_EXE="$H/bin/conda-stub" CONDA_LOG="$H/conda.log" -- roles implementer=2 --env x-dev
  [ "$status" -eq 0 ]
  dot_view "$df" | grep -qx 'prefix = \.asb/impl/2/_env'
  [ -d "$PROJ/.asb/impl/2/_env/conda-meta" ]
  # another name, where the environments are built at this one: refused, --init never moves one
  cp "$df" "$H/df"
  init MAMBA_ROOT_PREFIX="$H/conda" -- roles --env x-dev --env-dir other
  [ "$status" -eq 2 ]
  [[ "$output" == *"--init: --env-dir other: implementer-"?"'s environment is built at .asb/impl/"?"/_env, a name .agent-sandbox has for it, and --init never moves an environment -- run it without --env-dir (each clone keeps its name), or move that environment and its lines yourself first"* ]]
  cmp "$df" "$H/df"
}
