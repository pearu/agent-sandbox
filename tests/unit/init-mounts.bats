#!/usr/bin/env bats
# asb --init MODEL [ROLE=N ...] [--env NAME] (#225): a project's .agent-sandbox, .asb/,
# purpose files, coord index and clones, written from a development model. Real git.
# This file: what a launch records of its mounts, for an --init of the project while it runs
# (#389). What --init makes of it is tests/python/test_init_running.py's.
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

# the directory a test makes outside its own (/dev/shm)
teardown() {
  [[ ! -f "${H:-/nonexistent}/shm" ]] || rm -rf -- "$(cat "$H/shm")"
}

# binds_of FILE -- a keeper/binds record as `DIR<TAB>PATH` lines
binds_of() {
  local dir mode self path
  while IFS= read -r -d '' dir && IFS= read -r -d '' mode && IFS= read -r -d '' self && IFS= read -r -d '' path; do
    printf '%s\t%s\t%s\t%s\n' "$dir" "$mode" "$self" "$path"
  done <"$1"
}

@test "a launch records the single-file mounts that sit on a host file: in a read-write project for one role, a read-only one for another (#389)" {
  init -- roles --no-env
  [ "$status" -eq 0 ]
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  local st="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}"
  engine_bg AGENT_SANDBOX_NET=none -- asb --role supervisor claude
  binds_of "$st/supervisor/keeper/binds" >"$H/b.sup"
  grep -qxF "rw"$'\t'"ro"$'\t'"y"$'\t'"$PROJ/.agent-sandbox" "$H/b.sup"
  grep -qxF "rw"$'\t'"ro"$'\t'"y"$'\t'"$PROJ/.asb/roles/supervisor.md" "$H/b.sup"
  release_bg
  engine_bg AGENT_SANDBOX_NET=none -- asb --role implementer-1 claude
  binds_of "$st/implementer-1/keeper/binds" >"$H/b.impl"
  grep -qxF "ro"$'\t'"ro"$'\t'"y"$'\t'"$PROJ/.agent-sandbox" "$H/b.impl"
  grep -qxF "ro"$'\t'"ro"$'\t'"y"$'\t'"$PROJ/.asb/roles/implementer-1.md" "$H/b.impl"
  release_bg
}

@test "--init and --apply know the project's own running roles, and a neighbour's for another's, where LANG names a locale that the host has not (T106)" {
  local st="$H/home/.local/state/agent-sandbox/claude" own other
  mv "$PROJ" "$H/pré"
  mkdir "$H/pr_" # its stores' name is what a shell that has the locale makes of the other's
  cp -r "$REPO_ROOT/models" "$H/models"
  # there WORDS... -- asb in the project, a yes to what it asks
  there() {
    engine_cmd "$H/bin/asb"
    run bash -c 'cd "$1" && printf "y\n" | env -i HOME="$2" PATH="$3" LANG=xx_XX.UTF-8 AGENT_SANDBOX_MODELS_DIR="$4" "${@:5}"' _ \
      "$H/pré" "$H/home" "$H/bin:/usr/bin:/bin" "$H/models" "${ENGINE_CMD[@]}" "$@"
  }
  there --init roles --no-env
  [ "$status" -eq 0 ]
  there --trust
  RUN_CWD="$H/pré" engine_bg LANG=xx_XX.UTF-8 AGENT_SANDBOX_NET=none -- asb --role supervisor claude
  own="$(ls -d "$st"/*/supervisor)"
  # the neighbour's role, which runs too: the same keeper, on its record
  other="$(cd "$H/pr_" && pwd -P)"
  mkdir "$st/${other//[^A-Za-z0-9-]/-}"
  cp -r "$own" "$st/${other//[^A-Za-z0-9-]/-}/reviewer-1"
  echo "$other" >"$st/${other//[^A-Za-z0-9-]/-}/reviewer-1/project"
  echo "NEW LINE" >>"$H/models/roles/roles/supervisor.md"
  there --init roles --no-env
  [ "$status" -eq 2 ]
  [[ "$output" == *"  role 'supervisor': .asb/roles/supervisor.md would "*" -- first: asb --role supervisor --shutdown claude"* ]]
  [[ "$output" == *"  role 'reviewer-1' of the project $other: "* ]]
  there --apply '[deny]' x.example
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'supervisor' is running: the change applies at the next keeper"* ]]
  [[ "$output" != *"role 'reviewer-1' is running"* ]]
  release_bg
}

@test "_as_keeper_binds: the mount point's host path, whatever the source; hidden by a later mount, none; under an overlay, none; --remount-ro; symbolic links resolved; a newline kept in one field (#389)" {
  source_engine
  local d="$BATS_TEST_TMPDIR/k"
  mkdir -p "$d/p/sub" "$d/q" "$d/n"$'\n'"l"
  printf 'x\n' >"$d/p/f"
  printf 'x\n' >"$d/p/sub/g"
  printf 'x\n' >"$d/q/h"
  printf 'x\n' >"$d/n"$'\n'"l/f"
  ln -s p "$d/plink"
  binds() { _as_keeper_binds "$@" | while IFS= read -r -d '' a && IFS= read -r -d '' b && IFS= read -r -d '' c && IFS= read -r -d '' e; do printf '%s|%s|%s|%s\n' "$a" "$b" "$c" "$e"; done; }
  run binds --setenv A --bind --bind "$d/p" "$d/p" --ro-bind "$d/p/f" "$d/p/f" --ro-bind "$d/p/sub/g" "$d/p/sub/g" \
    --tmpfs "$d/p/sub" --bind "$d/q/h" "$d/p/h2" --clearenv --overlay-src "$d/q" --overlay "$d/u" "$d/w" "$d/q" \
    --ro-bind "$d/q/h" "$d/q/h"
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "rw|ro|y|$d/p/f" ]
  [ "${lines[1]}" = "rw|rw|n|$d/p/h2" ] # another file's copy over p/h2: the mount sits on p/h2
  [ "${#lines[@]}" -eq 2 ]              # p/sub/g under the later tmpfs; q/h on the overlay
  # an overlay project: a read-write bind of a host file over itself is recorded (`-`),
  # a read-only one, or a copy, is not
  run binds --overlay-src "$d/p" --overlay "$d/u" "$d/w" "$d/p" --bind "$d/p/f" "$d/p/f" --ro-bind "$d/p/sub/g" "$d/p/sub/g" --bind "$d/q/h" "$d/p/h3"
  [ "$output" = "-|rw|y|$d/p/f" ]
  run binds --bind "$d/p" "$d/p" --ro-bind "$d/p/f" "$d/p/f2"
  [ "$output" = "rw|ro|n|$d/p/f2" ] # another name: its mount point, not its source
  run binds --bind "$d/p" "$d/p" --ro-bind "$d/p/f" "$d/p/f" --remount-ro "$d/p"
  [ "$output" = "ro|ro|y|$d/p/f" ]
  run binds --ro-bind "$d/p" "$d/p" --bind "$d/p/f" "$d/p/f"
  [ "$output" = "ro|rw|y|$d/p/f" ]
  run binds --ro-bind "$d/p" "$d/p" --bind "$d/p/f" "$d/p/f" --remount-ro "$d/p/f"
  [ "$output" = "ro|ro|y|$d/p/f" ]
  run binds --bind "$d/plink" "$d/plink" --ro-bind "$d/plink/f" "$d/plink/f"
  [ "$output" = "rw|ro|y|$d/p/f" ] # spelled through a link: the host's own path
  run binds --bind "$d" "$d" --ro-bind "$d/n"$'\n'"l/f" "$d/n"$'\n'"l/f"
  [ "$output" = "rw|ro|y|$d/n"$'\n'"l/f" ]
}

@test "_as_bwrap_options is bwrap's own list: every option of the installed bwrap's --help with its argument count, and (for 0.12, which it was written from) no other (#389)" {
  command -v bwrap >/dev/null || skip "bwrap not installed"
  source_engine
  local ver
  bwrap --help 2>&1 | awk '$1 ~ /^--/ { n = 0; for (i = 2; i <= NF && $i ~ /^[A-Z][A-Z0-9_]*$/; i++) n++; print $1, n }' | sort >"$BATS_TEST_TMPDIR/help"
  [ -s "$BATS_TEST_TMPDIR/help" ]
  _as_bwrap_options | awk '{ print $1, $2 }' | sort >"$BATS_TEST_TMPDIR/table"
  # every option bwrap has is in the table, with its count
  [ -z "$(comm -23 "$BATS_TEST_TMPDIR/help" "$BATS_TEST_TMPDIR/table")" ]
  ver="$(bwrap --version | awk '{ print $2 }')"
  if [[ "$(printf '%s\n' 0.12.0 "$ver" | sort -V | head -1)" == 0.12.0 ]]; then
    [ -z "$(comm -13 "$BATS_TEST_TMPDIR/help" "$BATS_TEST_TMPDIR/table")" ] # and nothing bwrap lacks
  fi
}

@test "_as_keeper_binds reads by the table: --dir mounts nothing, --bind-fd takes two arguments, --tmp-overlay covers what is under it; an option it does not know writes no record and says so (#389)" {
  source_engine
  local d="$BATS_TEST_TMPDIR/t"
  mkdir -p "$d/p"
  printf 'x\n' >"$d/p/f"
  [ "$(_as_keeper_binds --bind "$d/p" "$d/p" --dir "$d/p" --ro-bind "$d/p/f" "$d/p/f" --dir "$d/p/f" | tr '\0' '|')" = "rw|ro|y|$d/p/f|" ]
  [ "$(_as_keeper_binds --bind "$d/p" "$d/p" --bind-fd 7 /x --ro-bind "$d/p/f" "$d/p/f" | tr '\0' '|')" = "rw|ro|y|$d/p/f|" ]
  [ -z "$(_as_keeper_binds --bind "$d/p" "$d/p" --ro-bind "$d/p/f" "$d/p/f" --tmp-overlay "$d/p" | tr '\0' '|')" ]
  run _as_keeper_binds --bind "$d/p" "$d/p" --no-such-option --ro-bind "$d/p/f" "$d/p/f"
  [ "$status" -eq 1 ]
  [[ "$output" == *"bwrap option '--no-such-option' is not in the engine's table (_as_bwrap_options): this launch's single-file mounts are not recorded"* ]]
  [[ "$output" != *"$d/p/f"* ]]
}

@test "the hard-link warning's line searches the file's own filesystem from its mount point: on a filesystem that is not /'s it lists the other name (#389)" {
  [[ -d /dev/shm && -w /dev/shm && "$(stat -c %m /dev/shm 2>/dev/null)" == /dev/shm ]] \
    || skip "/dev/shm is not a separate, writable filesystem here: the printed line is run only there, never over /"
  source_engine
  local d cmd
  d="$(mktemp -d /dev/shm/asb-389.XXXXXX)"
  printf '%s\n' "$d" >"$H/shm" # removed in teardown, whatever happens here
  mkdir "$d/a dir"
  printf 'x\n' >"$d/a dir/.agent-sandbox"
  ln "$d/a dir/.agent-sandbox" "$d/other name"
  run _as_dotfile_link_note "$d/a dir/.agent-sandbox" 2
  cmd="${output#*this lists them: }"
  [ "$cmd" = "find /dev/shm -xdev -samefile $(printf '%q' "$d/a dir/.agent-sandbox") 2>/dev/null" ]
  run bash -c "$cmd"
  [[ "$output" == *"$d/other name"* ]]
}

@test "a launch whose bwrap options the table does not know: said, no record but binds.unread (#389)" {
  init -- roles --no-env
  [ "$status" -eq 0 ]
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  # the engine with a table that lacks an option it uses
  cat >"$H/bin/asb-short-table" <<EOF
#!/usr/bin/env bash
source "$ENGINE"
eval "_as_bwrap_options_real() \$(declare -f _as_bwrap_options | tail -n +2)"
_as_bwrap_options() { _as_bwrap_options_real | grep -v '^--unshare-all '; }
agent_sandbox "\$@"
EOF
  chmod +x "$H/bin/asb-short-table"
  local kd="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/supervisor/keeper"
  engine_bg AGENT_SANDBOX_NET=none -- "$H/bin/asb-short-table" --role supervisor claude
  grep -qF "bwrap option '--unshare-all' is not in the engine's table (_as_bwrap_options): this launch's single-file mounts are not recorded" "$H/bg.out"
  [ ! -e "$kd/binds" ]
  [ -e "$kd/binds.unread" ]
  # what --init reads in its place: the declarations, the role's purpose file among them
  grep -q "^connect:$PROJ/.asb/roles/supervisor.md"$'\tread-only\t' "$kd/policy"
  release_bg
}
