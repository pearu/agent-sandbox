#!/usr/bin/env bats
# probes/orphans.sh where pid 1 is not the host's, with the real bwrap: inside a sandbox the
# role's own keeper payload has bwrap, pid 1 there, as its live parent, and is no orphan. Each
# test acts in a pid namespace of its own, so --kill can end nothing else. The host's side is
# tests/unit/orphans.bats.
# shellcheck disable=SC2016 # the scripts' variables expand inside

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  # Sourced inside, with D a directory: a keeper payload, a strict one below its pasta and a
  # watcher, each of a parent that ends at once. Their numbers go to $D/payload, $D/pasta.pid
  # and $D/watcher. (The fourth shape, a holder's sleeper, takes a mount namespace that is not
  # pid 1's; it is asked about by the same function.)
  cat >"$BATS_TEST_TMPDIR/shapes" <<'SHAPES'
start() { (setsid "${@:2}" </dev/null >/dev/null 2>&1 & echo $! >"$D/$1"); }
there() { tr '\0' ' ' <"/proc/$1/cmdline" 2>/dev/null | grep -q "$2"; }
below() { there "$(tr -d ' ' <"/proc/$(<"$D/pasta.pid")/task/$(<"$D/pasta.pid")/children")" '^agent-sandbox-keeper '; }
until_so() { for _ in {1..1000}; do "$@" 2>/dev/null && return; sleep 0.02; done; echo "never so: $*"; } # wait-ok: polled, with an end
gone() { ! kill -0 "$1"; }
printf '#!/bin/bash\nbash -c "exec -a agent-sandbox-keeper sleep 300" &\nwait\n' >"$D/pasta" # wait-ok: a process that only has to live
chmod +x "$D/pasta"
start payload bash -c 'exec -a agent-sandbox-keeper sleep 300' # wait-ok: a process that only has to live
start pasta.pid "$D/pasta"
start watcher bash -c 'sleep 300; :' agent-sandbox-tie 1 2 3 # wait-ok: a process that only has to live
until_so there "$(<"$D/payload")" '^agent-sandbox-keeper '
until_so there "$(<"$D/watcher")" ' agent-sandbox-tie 1 2 3 '
until_so below
SHAPES
}

@test "inside a sandbox nothing is listed and --kill ends nothing: the role's own keeper payload has its parent, bwrap, as pid 1" {
  make_integration <<'PROBE'
#!/usr/bin/env bash
D="$PWD/d"
. "$PWD/shapes"
echo "pid 1 $(cat /proc/1/comm), pid 2 $(tr '\0' ' ' </proc/2/cmdline)of $(awk '/^PPid:/ {print $2}' /proc/2/status)"
"$PWD/orphans.sh"
env -u AGENT_SANDBOX "$PWD/orphans.sh" --kill
kill -0 2 "$(<"$D/payload")" "$(<"$D/pasta.pid")" "$(<"$D/watcher")" && echo "all there"
PROBE
  cp "$REPO_ROOT/probes/orphans.sh" "$BATS_TEST_TMPDIR/shapes" "$IWORK/"
  local mode
  for mode in none strict; do
    [[ "$mode" != strict ]] || command -v pasta >/dev/null || continue
    rm -rf "$IWORK/d" && mkdir "$IWORK/d"
    run_sandboxed AGENT_SANDBOX_NET="$mode" -- probe
    [ "$status" -eq 0 ]
    [[ "$output" == *"pid 1 bwrap, pid 2 agent-sandbox-keeper infinity of 1
no orphans
no orphans
all there" ]]
  done
}

@test "where pid 1 is no bwrap an orphan is listed, and --kill ends it; a payload with its parent, beside it, is neither" {
  local t="$BATS_TEST_TMPDIR"
  mkdir "$t/d"
  cat >"$t/inside" <<'INSIDE'
D="$1/d"
. "$1/shapes"
# its parent is a process of its own: a child of pid 1 is what an orphan is
bash -c 'bash -c "exec -a agent-sandbox-keeper sleep 300" & echo $! >"$1/live.new"; mv "$1/live.new" "$1/live"; wait' _ "$D" & # wait-ok: a process that only has to live
until_so test -s "$D/live"
until_so there "$(<"$D/live")" '^agent-sandbox-keeper '
"$2"
"$2" --kill
for x in payload pasta.pid watcher; do until_so gone "$(<"$D/$x")"; done
kill -0 "$(<"$D/live")" && echo "the live one is there"
INSIDE
  run timeout -k 5 60 bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --bind "$t" "$t" --ro-bind "$REPO_ROOT/probes" "$REPO_ROOT/probes" \
    --unshare-pid --as-pid-1 --die-with-parent -- bash "$t/inside" "$t" "$REPO_ROOT/probes/orphans.sh"
  echo "$output" # shown where the test fails
  [ "$status" -eq 0 ]
  [[ "$output" == *"pid $(<"$t/d/payload"): keeper payload"*"3 found; run with --kill to end them"*"killed 3"*"the live one is there" ]]
  [[ "$output" == *"strict keeper payload, its supervisor gone (pasta $(<"$t/d/pasta.pid") orphaned)"* ]]
  [[ "$output" == *"pid $(<"$t/d/watcher"): strict keeper's watcher, its supervisor gone"* ]]
  [[ "$output" != *"pid $(<"$t/d/live"):"* && "$output" != *"never so"* ]]
}
