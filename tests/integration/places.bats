#!/usr/bin/env bats
# What a launch gives at a place, under the real bwrap (#504, Stage 5a): a place that is missing in what
# the role has read-only, what lies below another role's store, and what stands for one that is not there.
# The rest of it is held by the package's own tests (tests/python/test_plan.py, test_base.py, test_made.py)
# and, mode by mode, by connect-paths.bats.
# shellcheck disable=SC2016,SC2088 # what the probe runs; and a `~` of asb's

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  make_integration <<'PROBE'
#!/usr/bin/env bash
bash -c "$1" >"$PROBE_OUT" 2>&1
PROBE
  W="$(cd "$IWORK" && pwd -P)"
  OUT="$IHOME/out"
  mkdir -p "$OUT" "$IHOME/ref/in"
  printf 'of the user\n' >"$IHOME/ref/in/what"
}

# asks SCRIPT LINE... -- the launch of a role whose agent runs SCRIPT, with LINEs of [connect]; what it said is in $OUT/said
asks() {
  local script="$1" l
  local -a lines=(--connect '~/out/ = read-write')
  shift
  for l; do lines+=(--connect "$l"); done
  rm -f "$OUT/said"
  run_sandboxed AGENT_SANDBOX_NET=none AGENT_SANDBOX_FORWARD=PROBE_OUT PROBE_OUT="$OUT/said" -- --role "${ROLE:-a}" "${lines[@]}" probe "$script"
}

# approved LINK MODE -- the user has said yes to LINK, to a directory: its line in the record
approved() {
  local d="$IHOME/.config/agent-sandbox/trust"
  mkdir -p "$d"
  printf '%s\t%s -> %s\t%s\tdir\t%s\n' "$1" "$1" "$(readlink "$1")" "$(readlink -f "$1")" "$2" >>"$d/$(printf '%s' "$W" | sha256sum | cut -d' ' -f1).links"
}

@test "a place that is missing below what the role has read-only is there: a directory stays, a file goes with the session" {
  local top line at key
  ln -s "$IHOME/ref" "$W/approved"
  approved "$W/approved" read-only
  for top in project line source link; do
    case "$top" in
      project) line='project = read-only' at="$W" key=. ;;
      line) line='~/ref/ = read-only' at="$IHOME/ref" key='~/ref' ;;
      source) line="~/other/ = read-only outside:$IHOME/ref" at="$IHOME/other" key='~/other' ;;
      link) line='./approved/ = read-only' at="$W/approved" key=./approved ;;
    esac
    ROLE="$top" asks "echo mine >'$at/new/d/f' && echo mine >'$at/new/x' && cat '$at/new/d/f' '$at/new/x'; touch '$at/new/y' && echo WRITTEN; true" "$line" "$key/new/d/ = own" "$key/new/x = own"
    [ "$status" -eq 0 ]
    [[ "$(<"$OUT/said")" == mine$'\n'mine* && "$(<"$OUT/said")" != *WRITTEN* ]]
    [[ "$top" != source ]] || at="$IHOME/ref"
    [ -d "$at/new/d" ]
    [ -z "$(ls -A "$at/new/d")" ]
    [ ! -e "$at/new/x" ]
    rm -rf -- "$at/new"
  done
}

@test "a missing place behind a link that nobody approved, in what the role has read-only, refuses the launch, and nothing is made" {
  ln -s in "$IHOME/ref/l"
  asks 'echo mine >~/ref/l/new/f && cat ~/ref/l/new/f' '~/ref/ = read-only' '~/ref/l/new/ = own'
  [ "$status" -eq 1 ]
  [ ! -e "$OUT/said" ]
  [[ "$output" == *"connect: ~/ref/l/new leads through a symbolic link to ~/ref/in/new, which is not there"*"Refusing to launch"* ]]
  [ "$(ls -A "$IHOME/ref/in")" = what ]
  mkdir "$IHOME/ref/in/new" # where the place is there, nothing is to be made
  asks 'echo mine >~/ref/l/new/f && cat ~/ref/l/new/f' '~/ref/ = read-only' '~/ref/l/new/ = own'
  [[ "$status" -eq 0 && "$(<"$OUT/said")" == mine ]]
  [ -z "$(ls -A "$IHOME/ref/in/new")" ]
}

# plants WHAT -- role b, from inside its own sandbox, does WHAT in its store of the channel docs, $D
plants() {
  rm -rf -- "$IHOME/.local/state/agent-sandbox/probe"
  ROLE=b asks "D=\"\$HOME/.probe/docs\"; mkdir -p \"\$D/s/in\" \"\$D/else\"; echo of-b | tee \"\$D/s/in/what\" >\"\$D/else/what\"; $1; echo planted" 'docs = own'
  [[ "$(<"$OUT/said")" == planted ]]
}

@test "a link that another role left in its store, at a key that this one has from there or above it, refuses the launch wherever it leads" {
  local mode what where key to
  plants true
  for mode in read-only copy seed-only; do
    ROLE="$mode" asks 'cat ~/.probe/docs/s/in/what' "~/.probe/docs/s/in/ = $mode sandbox:@b"
    [[ "$status" -eq 0 && "$(<"$OUT/said")" == of-b ]]
  done
  for where in 's/in s/in/' 's s/in/' 's/in/what s/in/what'; do
    read -r what key <<<"$where"
    for to in "$IHOME/ref/in" /none "$IHOME/.probe/docs/else"; do
      [[ "$what" == *what ]] && to+=/what
      plants "rm -rf \"\$D/$what\"; ln -s '$to' \"\$D/$what\""
      for mode in read-only copy seed-only; do
        ROLE=a asks "cat ~/.probe/docs/$key ~/.probe/docs/$key/what" "~/.probe/docs/$key = $mode sandbox:@b"
        [ "$status" -eq 1 ]
        [ ! -e "$OUT/said" ]
        [[ "$output" == *"'~/.probe/docs/$key' (sandbox:@b): ~/.local/state/agent-sandbox/probe/"*"/$what, in that role's store, is a symbolic link (-> $to)"*"Refusing to launch"* ]]
        run ! grep -rqx 'of the user' "$IHOME/.local/state/agent-sandbox/probe"
      done
    done
  done
}

@test "a place that is missing in another role's store refuses the launch, and nothing of that store is changed" {
  local what key has before
  while IFS='|' read -r what key has; do
    plants "$what"
    before="$(find "$IHOME/.local/state/agent-sandbox/probe/"*/b -printf '%P %y %i %l\n' | sort)"
    asks 'ls ~/.probe/docs' '~/.probe/docs/ = read-only sandbox:@b' "~/.probe/docs/$key = own"
    [ "$status" -eq 1 ]
    [ ! -e "$OUT/said" ]
    [[ "$output" == *"connect: ~/.probe/docs/${key%/} has its place in ~/.probe/docs, which shows another role's store, and that store has $has at "*"/${key%/}. asb writes nothing in another role's store."*"Refusing to launch"* ]]
    [ "$before" = "$(find "$IHOME/.local/state/agent-sandbox/probe/"*/b -printf '%P %y %i %l\n' | sort)" ]
  done <<'CASES'
true|s/new/|no such directory
true|s/new/x|no such file
ln -s ../else "$D/s/l"|s/l/|a symbolic link
ln -s /none "$D/s/l"|s/l/|a symbolic link
CASES
  plants 'mkdir "$D/s/new"'
  asks 'echo mine >~/.probe/docs/s/new/f && cat ~/.probe/docs/s/new/f ~/.probe/docs/s/in/what' '~/.probe/docs/ = read-only sandbox:@b' '~/.probe/docs/s/new/ = own'
  [[ "$status" -eq 0 && "$(<"$OUT/said")" == mine$'\n'of-b ]]
}

@test "a channel has an empty place, read-only, where the role that its line names has nothing, and keeps a store of its own" {
  local mode b="$IHOME/.local/state/agent-sandbox/probe"
  local looks='ls -A ~/.probe/docs; cat ~/.probe/docs/* 2>&1; echo mine >~/.probe/docs/mine && echo WRITTEN; true'
  mkdir -p "$IHOME/.probe/docs"
  printf 'of the user\n' >"$IHOME/.probe/docs/users"
  plants true
  ROLE=keeps asks 'cat ~/.probe/docs/s/in/what && echo mine >~/.probe/docs/mine' 'docs = seed-only sandbox:@b'
  [[ "$status" -eq 0 && "$(<"$OUT/said")" == of-b ]]
  rm -rf -- "$b"/*/b/docs
  for mode in read-only copy seed-only; do
    ROLE="$mode" asks "$looks" "docs = $mode sandbox:@b"
    [ "$status" -eq 0 ]
    [[ "$(<"$OUT/said")" == *"Read-only file system"* && "$(<"$OUT/said")" != *WRITTEN* && "$(<"$OUT/said")" != *user* ]]
    [ "$(ls -A "$IHOME/.probe/docs")" = users ]
    ROLE="$mode" asks 'echo mine >~/.probe/docs/new/d/f && cat ~/.probe/docs/new/d/f; echo mine >~/.probe/docs/new/f' "docs = $mode sandbox:@b" '~/.probe/docs/new/d/ = own' # a place below it
    [[ "$(<"$OUT/said")" == mine$'\n'*"Read-only file system"* && "$(ls -A "$IHOME/.probe/docs")" == users ]]
  done
  ROLE=keeps asks 'cat ~/.probe/docs/mine ~/.probe/docs/s/in/what; ls ~/.probe/docs/users; echo more >>~/.probe/docs/mine && echo WRITTEN' 'docs = seed-only sandbox:@b'
  [[ "$status" -eq 0 && "$(<"$OUT/said")" == mine$'\n'of-b$'\n'*WRITTEN ]]
  [[ "$(ls -A "$IHOME/.probe/docs")" == users && "$(<"$IHOME/.probe/docs/users")" == 'of the user' ]]
}
