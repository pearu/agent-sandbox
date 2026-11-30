#!/usr/bin/env bats
# --serve (#277), under the REAL bwrap: a role with no terminal. The loop holds the
# role's launch, and each change to the file its [serve:ROLE] section names is one turn
# of the role's session, joined into that launch. The agent is the probe, which appends
# its argv -- the turn's arguments and the prompt -- to $PWD/turns, inside the sandbox
# (the project is bound read-write). The probe profile's turn arguments are the claude
# profile's (tests/helpers/probe-profile.sh).

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  command -v python3 >/dev/null || skip "python3 not installed"
  command -v flock >/dev/null || skip "flock not installed (util-linux)"
  make_integration <<'PROBE'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"$PWD/turns"
# a turn that fails: the last message asks for it
[ "$(tail -n 1 "$PWD/inbox.md")" != FAIL ] || exit 3
# a turn still running when the launch ends: it holds until --shutdown ends it (or teardown)
[ "$(tail -n 1 "$PWD/inbox.md")" != SLOW ] || until [ -e "$PWD/release" ]; do sleep 0.1; done # wait-ok: a process that only has to live
PROBE
  W="$(cd "$IWORK" && pwd -P)"
  SB="$IHOME/.local/state/agent-sandbox/probe/$(state_slug "$W")/worker"
  printf '[serve:worker]\nwatch = inbox.md\nprompt = prompt.md\n' >"$W/.agent-sandbox"
  printf 'Read your inbox and act on it.\n' >"$W/prompt.md"
  : >"$W/inbox.md"
  # approved, the way --trust records it
  engine_cmd
  (cd "$W" && printf 'y\nn\n' | env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  BGS=()
}

teardown() {
  local p f spid
  : >"$W/release" 2>/dev/null
  for p in ${BGS[@]+"${BGS[@]}"}; do kill "$p" 2>/dev/null; done
  for f in "$IHOME"/.local/state/agent-sandbox/probe/*/*/keeper/id; do
    [[ -r "$f" ]] || continue
    read -r spid _ <"$f" 2>/dev/null && [[ -n "$spid" ]] && kill "$spid" 2>/dev/null
  done
  return 0
}

# engine NAME ENGINE-ARGS... -- run the engine from the project as the suites do, in the
# background, its output in $I/NAME.out; sets BG_PID.
engine() {
  local name="$1"
  shift
  engine_cmd
  (cd "$W" && exec env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" TERM=xterm \
    AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" AGENT_SANDBOX_SESSION_BASE="$I/base" AGENT_SANDBOX_KEEPER_GRACE=0 \
    AGENT_SANDBOX_PRESET=shared AGENT_SANDBOX_NET=none XDG_STATE_HOME="$IHOME/.local/state" \
    "${ENGINE_CMD[@]}" "$@") </dev/null >"$I/$name.out" 2>&1 3>&- &
  BG_PID=$!
  BGS+=("$BG_PID")
}

# serve [-] -- start `--role worker --serve probe` (with `-`: no command, the role's agent);
# return once it serves. Sets SERVE_PID.
serve() {
  if [[ "${1:-}" == - ]]; then set --; else set -- probe; fi
  engine serve --role worker --serve "$@"
  SERVE_PID=$BG_PID
  if wait_until -m "--serve neither served nor ended" serving_or_ended && grep -q "serving --" "$I/serve.out"; then
    return 0
  fi
  echo "serve: did not start serving:" >&2
  cat "$I/serve.out" >&2
  return 1
}

serving_or_ended() { # the loop's line, or the loop gone
  grep -q "serving --" "$I/serve.out" 2>/dev/null || ! kill -0 "$SERVE_PID" 2>/dev/null
}

# turns N -- wait until the probe has run N turns.
turns() {
  wait_until -m "the probe did not run $1 turns" has_turns "$1" && return 0
  cat "$W/turns" >&2 2>/dev/null
  cat "$I/serve.out" >&2
  return 1
}
has_turns() { [ "$(cat "$W/turns" 2>/dev/null | wc -l)" -ge "$1" ]; }

# recorded -- wait for the session file the first turn writes after it ends.
recorded() {
  wait_until -m "no session recorded" [ -s "$W/.asb/coord/worker/session" ]
}

# stopped PID -- wait for PID (a child of this shell) to exit; its status in $STOPPED.
stopped() {
  wait_until -m "pid $1 did not exit" exited "$1"
  STOPPED=0
  wait "$1" || STOPPED=$?
}
exited() { ! kill -0 "$1" 2>/dev/null; }

# ended -- TERM the loop (the pid its record names) and wait for --serve to end. The loop
# notes a TERM and ends between turns, so the iteration of a turn that has returned has
# run to its end, the line it adds to the role's messages included.
ended() {
  local me
  read -r me _ <"$SB/serve"
  kill -TERM "$me"
  stopped "$SERVE_PID"
}

status_of() { # --status of the role, in $output
  engine_cmd
  run bash -c 'cd "$1" && shift && exec "$@"' _ "$W" env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" \
    AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" AGENT_SANDBOX_SESSION_BASE="$I/base" XDG_STATE_HOME="$IHOME/.local/state" \
    "${ENGINE_CMD[@]}" --role worker "$@" probe
}

@test "--serve: a turn per write -- the first makes the session by id, the next resumes it, under bypassPermissions, told the prompt; --status shows it; --shutdown ends it" {
  serve
  printf '## 1\nwrite a.txt\n' >>"$W/inbox.md"
  turns 1
  local id
  id="$(sed -n 's/^-p --session-id \([0-9a-f-]*\) .*/\1/p' "$W/turns")"
  [[ "$id" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]
  [ "$(sed -n 1p "$W/turns")" = "-p --session-id $id --permission-mode bypassPermissions Read your inbox and act on it." ]
  # the id, where the role, the Supervisor and the user find it
  recorded
  [ "$(cat "$W/.asb/coord/worker/session")" = "$id" ]
  [ -f "$W/.asb/coord/worker/alive" ]
  printf '## 2\nwhat did message 1 ask?\n' >>"$W/inbox.md"
  turns 2
  [ "$(sed -n 2p "$W/turns")" = "-p --resume $id --permission-mode bypassPermissions Read your inbox and act on it." ]
  status_of --status
  [ "$status" -eq 0 ]
  [[ "$output" == *"serving: pid "*", a turn of session $id per change to inbox.md"* ]]
  status_of --shutdown
  [ "$status" -eq 0 ]
  stopped "$SERVE_PID"
  [ "$STOPPED" -eq 0 ]
  [[ "$(cat "$I/serve.out")" == *"its launch has ended; --serve ends with it"* ]]
  [ ! -e "$SB/keeper/id" ]
  [ ! -e "$SB/serve" ]
  [ "$(wc -l <"$W/turns")" -eq 2 ] # nothing else ran
}

@test "--serve with no command: the role's [agent:worker] command, its fixed arguments in every turn; the launch records the dot-file as where it was named (#355)" {
  printf '[serve:worker]\nwatch = inbox.md\nprompt = prompt.md\n[agent:worker]\ncommand = probe -x\n' >"$W/.agent-sandbox"
  engine_cmd
  (cd "$W" && printf 'y\nn\n' | env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  serve -
  printf '## 1\nfirst\n' >>"$W/inbox.md"
  turns 1
  [[ "$(sed -n 1p "$W/turns")" == "-x -p --session-id "* ]]
  # the holder ran the user's words, so the record is the dot-file's, not the line's
  [ "$(cat "$SB/agent")" = $'dotfile:[agent:worker]\nprobe -x' ]
  status_of --shutdown
  stopped "$SERVE_PID"
}

@test "--serve: a later loop resumes the session it recorded, and a change made while none ran is a turn at once" {
  serve
  printf '## 1\nfirst\n' >>"$W/inbox.md"
  turns 1
  recorded
  local id
  id="$(cat "$W/.asb/coord/worker/session")"
  status_of --shutdown
  stopped "$SERVE_PID"
  printf '## 2\nwhile nobody served\n' >>"$W/inbox.md"
  serve
  turns 2
  [ "$(sed -n 2p "$W/turns")" = "-p --resume $id --permission-mode bypassPermissions Read your inbox and act on it." ]
}

@test "--serve: a turn waits while something else is joined into the role's launch, then runs" {
  serve
  # a terminal, played by an --exec joined into the same launch until released
  engine term --role worker --profile probe --exec bash -c 'touch term.in; until [ -e release ]; do sleep 0.05; done' # wait-ok: a process that only has to live
  wait_until -m "the terminal's command did not start" [ -e "$W/term.in" ]
  printf '## 1\nwhile a terminal is on\n' >>"$W/inbox.md"
  # the loop says it once it has seen the change, and before any turn can start: from
  # then on the turn waits for the terminal
  wait_until -m "the loop did not see the terminal" grep -qF "something else is joined (pid " "$I/serve.out"
  [ ! -s "$W/turns" ] # held back
  [[ "$(cat "$I/serve.out")" == *"something else is joined (pid "*"the turn waits until it has gone"* ]]
  : >"$W/release"
  turns 1
}

@test "--serve: a TERM to the loop ends the role's launch with it" {
  serve
  [ -e "$SB/keeper/id" ]
  kill -TERM "$SERVE_PID"
  # the loop removes its record last, once the launch it shut down has ended
  wait_until -m "the loop did not end after the TERM" [ ! -e "$SB/serve" ]
  [ ! -e "$SB/keeper/id" ]
  [ ! -e "$SB/serve" ]
}

@test "--serve: a turn that fails is one line in the role's messages, and the loop waits for the next message" {
  mkdir -p "$W/.asb/coord/worker"
  printf 'ack 0\n' >"$W/.asb/coord/worker/messages.md"
  serve
  printf '## 1\nFAIL\n' >>"$W/inbox.md"
  turns 1
  wait_until -m "no failed turn in the messages" grep -q '^turn failed' "$W/.asb/coord/worker/messages.md"
  [ "$(sed -n 1p "$W/.asb/coord/worker/messages.md")" = "ack 0" ] # what was there stays
  [[ "$(sed -n 2p "$W/.asb/coord/worker/messages.md")" =~ ^turn\ failed\ \(exit\ 3\)\ for\ a\ change\ to\ inbox\.md\ at\ [0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]+[-+][0-9:]+\;\ the\ loop\ waits\ for\ the\ next\ message$ ]]
  [ ! -s "$W/.asb/coord/worker/session" ] # no session made: the next turn starts one
  printf '## 2\nagain\n' >>"$W/inbox.md"
  turns 2
  [[ "$(sed -n 2p "$W/turns")" == "-p --session-id "* ]]
  # the second turn has returned (it made the session) and its iteration has ended: only
  # then is a missing second line not one still to come
  recorded
  ended
  [ "$STOPPED" -eq 0 ]
  [ "$(grep -c '^turn failed' "$W/.asb/coord/worker/messages.md")" -eq 1 ]
}

@test "--serve: a turn ended by --shutdown is not a failed turn" {
  serve
  printf '## 1\nSLOW\n' >>"$W/inbox.md"
  turns 1
  status_of --shutdown
  [ "$status" -eq 0 ]
  stopped "$SERVE_PID"
  [ "$STOPPED" -eq 0 ]
  run ! grep -q 'turn failed' "$W/.asb/coord/worker/messages.md"
}

@test "--serve: a turn is not given the role's [briefing] start; a launch of the role at a terminal is" {
  printf '[briefing]\nstart = start.md\n[serve:worker]\nwatch = inbox.md\nprompt = prompt.md\n' >"$W/.agent-sandbox"
  printf 'Arm the watcher.\n' >"$W/start.md"
  engine_cmd
  (cd "$W" && printf 'y\nn\n' | env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  serve
  printf '## 1\nwrite a.txt\n' >>"$W/inbox.md"
  turns 1
  recorded
  [[ "$(sed -n 1p "$W/turns")" == "-p --session-id "*" --permission-mode bypassPermissions Read your inbox and act on it." ]]
  status_of --shutdown
  stopped "$SERVE_PID"
  engine plain --role worker probe
  stopped "$BG_PID"
  [ "$STOPPED" -eq 0 ]
  [ "$(sed -n 2p "$W/turns")" = "--start Arm the watcher." ]
}

@test "--serve: a reset marker is taken on sight, before any message, and makes the next turn a new session, told the prompt; the new id is recorded, and later turns resume it" {
  # The role has a [briefing] start; a reset turn is not told it (it would arm a watcher).
  printf '[briefing]\nstart = start.md\n[serve:worker]\nwatch = inbox.md\nprompt = prompt.md\n' >"$W/.agent-sandbox"
  printf 'Arm the watcher.\n' >"$W/start.md"
  engine_cmd
  (cd "$W" && printf 'y\nn\n' | env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  serve
  printf '## 1\nfirst\n' >>"$W/inbox.md"
  turns 1
  recorded
  local old new
  old="$(cat "$W/.asb/coord/worker/session")"
  mkdir -p "$W/.asb/coord/to"
  : >"$I/before-reset"
  : >"$W/.asb/coord/to/worker.reset"
  # taken on sight, with no message: the Supervisor waits for it to go. The loop says so
  # once it has removed it.
  wait_until -m "the reset marker was not taken" grep -qF "a reset marker -- the next turn starts a new session" "$I/serve.out"
  [ ! -e "$W/.asb/coord/to/worker.reset" ]
  [[ "$(cat "$I/serve.out")" == *"a reset marker -- the next turn starts a new session; the last one, $old, stays on disk, resumable by its id"* ]]
  # a marker alone is no turn: two more looks after the line (the loop touches alive as
  # each look starts, and every half second while a turn runs), and no turn started since
  # the marker (the loop writes serve.seen just before it starts one)
  local m
  for m in 1 2; do
    : >"$I/look.$m"
    wait_until -m "the loop did not look again after the reset" [ "$W/.asb/coord/worker/alive" -nt "$I/look.$m" ]
  done
  [ ! "$SB/serve.seen" -nt "$I/before-reset" ]
  [ "$(wc -l <"$W/turns")" -eq 1 ]
  printf '## 2\nsecond\n' >>"$W/inbox.md"
  turns 2
  new="$(sed -n 's/^-p --session-id \([0-9a-f-]*\) .*/\1/p' "$W/turns" | sed -n 2p)"
  [[ "$new" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ && "$new" != "$old" ]]
  [ "$(sed -n 2p "$W/turns")" = "-p --session-id $new --permission-mode bypassPermissions Read your inbox and act on it." ]
  wait_until -m "the new session was not recorded" grep -qxF "$new" "$W/.asb/coord/worker/session"
  [ "$(cat "$W/.asb/coord/worker/session")" = "$new" ]
  [ "$(grep -c 'a reset marker' "$I/serve.out")" -eq 1 ] # said once
  # no marker: the next turn resumes the new session
  printf '## 3\nthird\n' >>"$W/inbox.md"
  turns 3
  [ "$(sed -n 3p "$W/turns")" = "-p --resume $new --permission-mode bypassPermissions Read your inbox and act on it." ]
  # a marker and a message at once: that turn is a new session
  : >"$W/.asb/coord/to/worker.reset"
  printf '## 4\nfourth\n' >>"$W/inbox.md"
  turns 4
  [[ "$(sed -n 4p "$W/turns")" =~ ^-p\ --session-id\ ([0-9a-f-]{36})\  && "${BASH_REMATCH[1]}" != "$new" ]]
  [ ! -e "$W/.asb/coord/to/worker.reset" ]
}
