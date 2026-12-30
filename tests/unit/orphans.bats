#!/usr/bin/env bats
# probes/orphans.sh (#127): a keeper payload whose parent is gone is found, and killed
# only with --kill; one that still has its parent is never listed. So is a strict keeper
# whose supervisor is gone (#430): an orphaned pasta with a keeper payload below it, and
# an orphaned watcher.

# Not in parallel within this file: `orphans.sh --kill` ends every orphaned keeper
# payload on the machine, a sibling test's included (measured under bats --jobs 18).
#
# Host only, the whole file: the orphans that these tests make have the host's pid 1, or a
# systemd, as their new parent. Inside a sandbox that is bwrap, the parent of the role's own
# keeper payload too, so the tool lists none there (tests/integration/orphans.bats holds
# that). Until it knew, a run inside a role killed the role, its agent with it (measured on
# hostb). Skipped in setup_file, before any test can start.
setup_file() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  require_host "probes/orphans.sh acts on every process it can see, and inside a sandbox no orphan can be told from what bwrap started"
  export BATS_NO_PARALLELIZE_WITHIN_FILE=true
}

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  O="$REPO_ROOT/probes/orphans.sh"
}

teardown() {
  [[ -n "${KID:-}" ]] && kill -KILL "$KID" 2>/dev/null
  [[ -n "${LIVE:-}" ]] && kill -KILL "$LIVE" 2>/dev/null
  [[ -n "${PASTA:-}" ]] && kill -KILL "$PASTA" 2>/dev/null
  [[ -n "${TIE:-}" ]] && kill -KILL "$TIE" 2>/dev/null
  return 0
}

# cmdline PID -- PID's arguments, each followed by a space
cmdline() { tr '\0' ' ' <"/proc/$1/cmdline" 2>/dev/null; }

# is_payload PID -- PID has exec'd as a keeper payload
is_payload() { [[ "$(cmdline "$1")" == "agent-sandbox-keeper 300 " ]]; }

# is_tie PID -- PID has exec'd as the watcher's stand-in
is_tie() { [[ "$(cmdline "$1")" == *" agent-sandbox-tie 1 2 3 " ]]; }

# ended PID... -- no PID is there to signal
ended() {
  local p
  for p in "$@"; do
    if kill -0 "$p" 2>/dev/null; then return 1; fi
  done
}

# an orphaned keeper payload: started through a parent that exits at once, so it is
# reparented, as one is when whatever launched it was killed
orphan_keeper() {
  local f="$BATS_TEST_TMPDIR/kid"
  (
    setsid bash -c 'exec -a agent-sandbox-keeper sleep 300' </dev/null >/dev/null 2>&1 & # wait-ok: a process that only has to live
    echo $! >"$f"
  )
  KID="$(cat "$f")"
  wait_until -m "the payload exec'd" is_payload "$KID"
}

@test "an orphaned keeper payload is listed, and left running without --kill" {
  orphan_keeper
  run "$O"
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid $KID: keeper payload"* ]]
  kill -0 "$KID"
}

@test "--kill ends it" {
  orphan_keeper
  run "$O" --kill
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid $KID: keeper payload"*"killed"* ]]
  wait_until -m "the payload ended" ended "$KID"
  run ! kill -0 "$KID"
}

@test "a keeper payload that still has its parent is not an orphan" {
  bash -c 'exec -a agent-sandbox-keeper sleep 300' & # wait-ok: a process that only has to live
  LIVE=$!
  # a payload, so that its absence from the list is the parent's doing
  wait_until -m "the payload exec'd" is_payload "$LIVE"
  run "$O"
  [ "$status" -eq 0 ]
  [[ "$output" != *"pid $LIVE:"* ]]
}

@test "an unknown argument is refused" {
  run "$O" --bogus
  [ "$status" -eq 2 ]
}

# A stand-in for strict's pasta: a script named pasta (its name is the process's comm)
# that starts a keeper payload and waits, as pasta waits for bwrap.
fake_pasta() {
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/bash\nbash -c "exec -a agent-sandbox-keeper sleep 300; :" &\nwait\n' >"$BATS_TEST_TMPDIR/bin/pasta" # wait-ok: a process that only has to live
  chmod +x "$BATS_TEST_TMPDIR/bin/pasta"
}

# has_payload PID -- set KID to PID's child that is a keeper payload, if there is one
has_payload() {
  local c f
  local -a k
  for f in /proc/"$1"/task/*/children; do
    k=()
    { read -r -a k <"$f"; } 2>/dev/null || :
    for c in ${k[@]+"${k[@]}"}; do
      is_payload "$c" && KID="$c" && return 0
    done
  done
  return 1
}

# payload_below PID -- set KID to PID's child that is a keeper payload, once it is there
payload_below() { wait_until -m "a keeper payload below $1" has_payload "$1"; }

# orphan_strict -- a strict keeper whose supervisor is gone: the pasta reparented, the
# payload below it still its child. Sets PASTA and KID.
orphan_strict() {
  fake_pasta
  local f="$BATS_TEST_TMPDIR/pasta.pid"
  (
    setsid "$BATS_TEST_TMPDIR/bin/pasta" </dev/null >/dev/null 2>&1 &
    echo $! >"$f"
  )
  PASTA="$(cat "$f")"
  payload_below "$PASTA"
}

@test "a strict keeper whose supervisor is gone is listed: an orphaned pasta, a keeper payload below it (#430)" {
  orphan_strict
  run "$O"
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid $KID: strict keeper payload, its supervisor gone (pasta $PASTA orphaned)"* ]]
  kill -0 "$PASTA"
  kill -0 "$KID"
}

@test "--kill ends its pasta and the payload" {
  orphan_strict
  run "$O" --kill
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid $KID: strict keeper payload"*"killed"* ]]
  wait_until -m "the pasta and the payload ended" ended "$PASTA" "$KID"
  run ! kill -0 "$PASTA"
  run ! kill -0 "$KID"
}

@test "a strict keeper whose pasta still has its parent (a live supervisor) is not listed" {
  fake_pasta
  "$BATS_TEST_TMPDIR/bin/pasta" 3>&- &
  PASTA=$!
  payload_below "$PASTA"
  run "$O"
  [ "$status" -eq 0 ]
  [[ "$output" != *"pid $KID:"* ]]
}

@test "a strict keeper's watcher whose supervisor is gone is listed, and --kill ends it; one with its parent is not" {
  local f="$BATS_TEST_TMPDIR/tie.pid"
  (
    setsid bash -c 'sleep 300; :' agent-sandbox-tie 1 2 3 </dev/null >/dev/null 2>&1 & # wait-ok: a process that only has to live
    echo $! >"$f"
  )
  TIE="$(cat "$f")"
  bash -c 'sleep 300; :' agent-sandbox-tie 1 2 3 3>&- & # wait-ok: a process that only has to live
  LIVE=$!
  wait_until -m "the orphaned stand-in exec'd" is_tie "$TIE"
  # the one with its parent too, so that its absence from the list is the parent's doing
  wait_until -m "the stand-in with its parent exec'd" is_tie "$LIVE"
  run "$O"
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid $TIE: strict keeper's watcher, its supervisor gone"* ]]
  [[ "$output" != *"pid $LIVE:"* ]]
  run "$O" --kill
  [[ "$output" == *"pid $TIE: strict keeper's watcher"*"killed"* ]]
  wait_until -m "the watcher's stand-in ended" ended "$TIE"
  run ! kill -0 "$TIE"
  kill -0 "$LIVE"
}
