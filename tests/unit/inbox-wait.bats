#!/usr/bin/env bats
# models/roles/bin/inbox-wait (#274, #288): the watcher a role arms with the Bash tool in
# the background, written to .asb/bin/ by `asb --init roles`. A one-second poll on each
# FILE by path: exit 0 at the first change of any -- a write, or a rename over it as the
# Write tool does -- printing its path, and 1 after -t SECS without a change; -a ALIVE
# touched at every poll; -s STATE carries the baseline from one run to the next (#339).

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  IW="$REPO_ROOT/models/roles/bin/inbox-wait"
  T="$(mktemp -d "$BATS_TEST_TMPDIR/iw.XXXXXX")"
  : >"$T/inbox.md"
  gate_stub
}

# usec -- microseconds since the epoch, for a lower bound ("it waited at least T").
usec() { echo "${EPOCHREALTIME/./}"; }

# THE GATE: a `sleep` first in $T/gate/bin -- prefix a run with PATH="$T/gate/bin:$PATH";
# stream() always does -- that is inbox-wait's poll sleep, the only sleep it calls. Each
# call is a line in $T/gate/calls holding the run's pid, so `slept PID` counts the polls
# PID has finished (a poll ends at its sleep, unless it exits). While the gate is on
# (gate_on), the run's Nth sleep makes $T/gate/held.PID.N and blocks until release PID N
# or gate_off: a test then acts between two polls, and all it does lands in the next one.
gate_stub() {
  local real
  real="$(command -v sleep)"
  mkdir -p "$T/gate/bin"
  cat >"$T/gate/bin/sleep" <<EOF
#!/bin/sh
g='$T/gate'
echo "\$PPID" >>"\$g/calls"
if [ -e "\$g/on" ]; then
  n=\$(grep -cx "\$PPID" "\$g/calls")
  : >"\$g/held.\$PPID.\$n"
  while [ -e "\$g/on" ] && [ ! -e "\$g/go.\$PPID.\$n" ]; do '$real' 0.05; done # wait-ok: a stub's poll for a file the test makes or removes, no count
fi
exec '$real' "\$@"
EOF
  chmod +x "$T/gate/bin/sleep"
}
gate_on() { : >"$T/gate/on"; }
gate_off() { rm -f "$T/gate/on"; }
# held PID N -- wait until the run PID's Nth poll is done and its sleep holds at the gate.
held() { wait_until -m "the run's poll $2 held at the gate" [ -e "$T/gate/held.$1.$2" ]; }
# release PID N -- let the run PID's Nth sleep go, and so its next poll.
release() { : >"$T/gate/go.$1.$2"; }
# slept [PID] -- how many poll sleeps PID (any run without one) has begun under the gate.
slept() {
  [ -e "$T/gate/calls" ] || {
    echo 0
    return
  }
  if (($#)); then grep -cx "$1" "$T/gate/calls" || true; else wc -l <"$T/gate/calls"; fi
}
# _slept_ge PID N -- the run PID has begun at least N poll sleeps.
_slept_ge() { (($(slept "$1") >= $2)); }
# polled PID N -- wait until the run PID has finished N polls.
polled() { wait_until -m "the run's poll $2 done" _slept_ge "$1" "$2"; }

# polling ALIVE -- wait for a run started with -a ALIVE (not there before) to poll: it has
# taken its baseline, so a change made now is one.
polling() { wait_until -m "the run's first poll, its baseline taken" [ -e "$1" ]; }

# session_gone SID -- no process is left in the session SID.
session_gone() { ! pgrep -s "$1" >/dev/null; }

# touched FILE MTIME -- FILE's modification time (%y) is no longer MTIME.
touched() { [ "$(stat -c %y "$1")" != "$2" ]; }

# changed_in_a_run OPTS... -- a run of inbox-wait with OPTS on "$T/inbox.md" that a write
# during it ends (exit 0).
changed_in_a_run() {
  rm -f "$T/alive"
  "$IW" -t 10 -a "$T/alive" "$@" "$T/inbox.md" >/dev/null &
  local pid=$!
  polling "$T/alive"
  printf 'done 1\n' >>"$T/inbox.md"
  waited "$pid"
  [ "$st" -eq 0 ]
}

# mv_fails -- put an mv first in $T/bin that fails while $T/mvfail exists, as on a full
# disk; prefix a command with PATH="$T/bin:$PATH" to use it. A run then saves its
# baseline at start, and fails at the next save once the flag is made.
mv_fails() {
  local real
  real="$(command -v mv)"
  mkdir -p "$T/bin"
  printf '#!/bin/sh\n[ ! -e "%s" ] || exit 1\nexec "%s" "$@"\n' "$T/mvfail" "$real" >"$T/bin/mv"
  chmod +x "$T/bin/mv"
}

# ended PID -- PID has exited (it may not be reaped yet)
ended() { ! kill -0 "$1" 2>/dev/null; }

# waited PID -- its exit status in $st (`run wait` would run in a subshell, which has no
# such child).
waited() {
  st=0
  wait "$1" || st=$?
}

@test "inbox-wait: a write wakes it (exit 0), and so does a rename over the file" {
  "$IW" -t 10 -a "$T/alive" "$T/inbox.md" &
  local pid=$!
  polling "$T/alive"
  printf '## 1\nhello\n' >>"$T/inbox.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  rm "$T/alive"
  "$IW" -t 10 -a "$T/alive" "$T/inbox.md" &
  pid=$!
  polling "$T/alive"
  printf '## 1\nhello\n' >"$T/new" # the same size and, within the second, the same mtime
  mv -f "$T/new" "$T/inbox.md"
  waited "$pid"
  [ "$st" -eq 0 ]
}

@test "inbox-wait: of several files, the first that changes wakes it and its path is printed" {
  : >"$T/a.md"
  : >"$T/b.md"
  "$IW" -t 10 -a "$T/alive" "$T/a.md" "$T/inbox.md" "$T/b.md" >"$T/out" &
  local pid=$!
  polling "$T/alive"
  printf 'ack 1\n' >>"$T/b.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(cat "$T/out")" = "$T/b.md" ]
  rm "$T/alive"
  "$IW" -t 10 -a "$T/alive" "$T/a.md" "$T/inbox.md" "$T/b.md" >"$T/out" &
  pid=$!
  polling "$T/alive"
  printf 'ack 1\n' >>"$T/a.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(cat "$T/out")" = "$T/a.md" ]
}

@test "inbox-wait: no change for -t SECS exits 1, printing nothing; a file that appears is a change" {
  local t0
  t0="$(usec)"
  run "$IW" -t 2 "$T/inbox.md" "$T/other.md"
  [ "$status" -eq 1 ]
  [ -z "$output" ]
  (($(usec) - t0 >= 2000000)) # -t's own lower bound, unscaled
  "$IW" -t 10 -a "$T/alive" "$T/inbox.md" "$T/later.md" >"$T/out" &
  local pid=$!
  polling "$T/alive"
  : >"$T/later.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(cat "$T/out")" = "$T/later.md" ]
}

@test "inbox-wait: a file removed is a change -- the Supervisor waits so for a reset marker to be taken" {
  : >"$T/r.reset"
  "$IW" -t 10 -a "$T/alive" "$T/r.reset" >"$T/out" &
  local pid=$!
  polling "$T/alive"
  rm -f "$T/r.reset"
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(cat "$T/out")" = "$T/r.reset" ]
}

@test "inbox-wait: with no -t (or -t 0) it waits for ever" {
  PATH="$T/gate/bin:$PATH" "$IW" "$T/inbox.md" &
  local pid=$!
  PATH="$T/gate/bin:$PATH" "$IW" -t 0 "$T/inbox.md" &
  local pid0=$!
  # 3 polls done each: more than a small -t would have let either run
  polled "$pid" 3
  polled "$pid0" 3
  kill -0 "$pid" && kill -0 "$pid0"
  printf 'x\n' >>"$T/inbox.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  waited "$pid0"
  [ "$st" -eq 0 ]
}

@test "inbox-wait: -a ALIVE is touched at every poll while it waits, and not after it ends" {
  setsid "$IW" -t 4 -a "$T/alive" "$T/inbox.md" & # a session of its own: what it leaves running is in it
  local pid=$! a b
  wait_until -m "ALIVE made at the first poll" [ -f "$T/alive" ]
  a="$(stat -c %y "$T/alive")"
  wait_until -m "ALIVE touched again by the next poll" touched "$T/alive" "$a"
  waited "$pid"
  [ "$st" -eq 1 ]
  # the run has ended, and then whatever it left running: nothing is left to touch it
  a="$(stat -c %y "$T/alive")"
  wait_until -m "nothing left of the run's session" session_gone "$pid"
  [ "$(stat -c %y "$T/alive")" = "$a" ]
}

@test "inbox-wait: the old positional form, no FILE, or a bad option is refused with a usage line (exit 2)" {
  run "$IW" "$T/inbox.md" 0 "$T/alive"
  [ "$status" -eq 2 ]
  [[ "$output" == "usage: inbox-wait [-t SECS] [-a ALIVE] [-s STATE] FILE..." ]]
  [ ! -e "$T/alive" ]
  run "$IW" "$T/inbox.md" 2
  [ "$status" -eq 2 ]
  run "$IW"
  [ "$status" -eq 2 ]
  [[ "$output" == "usage: "* ]]
  run "$IW" -t soon "$T/inbox.md"
  [ "$status" -eq 2 ]
  run "$IW" -x "$T/inbox.md"
  [ "$status" -eq 2 ]
  [[ "$output" == *"usage: inbox-wait"* ]]
}

@test "inbox-wait -s: a change made between two runs is reported by the second at once; without -s it is missed (#339)" {
  changed_in_a_run -s "$T/st"
  printf 'done 2\n' >>"$T/inbox.md" # no watcher runs now
  PATH="$T/gate/bin:$PATH" run "$IW" -t 3 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "$T/inbox.md" ]
  [ "$(slept)" -eq 0 ] # by its first poll, before any sleep
  # and that change is now the baseline: the next run waits
  run "$IW" -t 1 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 1 ]
  # today's behaviour, kept without -s
  changed_in_a_run
  printf 'done 3\n' >>"$T/inbox.md"
  run "$IW" -t 2 "$T/inbox.md"
  [ "$status" -eq 1 ]
  [ -z "$output" ]
}

@test "inbox-wait -s: of two FILEs changed in one poll, one run reports each, the second at once; paths with a space and a tab" {
  local a="$T/a b.md" b="$T/c"$'\t'"d.md" n
  : >"$a"
  : >"$b"
  gate_on
  PATH="$T/gate/bin:$PATH" "$IW" -t 10 -s "$T/st" "$a" "$b" >"$T/out" &
  local pid=$!
  held "$pid" 1 # between two polls: both writes land in the next
  printf 'ack 1\n' >>"$a"
  printf 'ack 1\n' >>"$b"
  gate_off
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(cat "$T/out")" = "$a" ]
  n="$(slept)"
  PATH="$T/gate/bin:$PATH" run "$IW" -t 3 -s "$T/st" "$a" "$b"
  [ "$status" -eq 0 ]
  [ "$output" = "$b" ]
  [ "$(slept)" -eq "$n" ] # by its first poll, before any sleep
  run "$IW" -t 1 -s "$T/st" "$a" "$b"
  [ "$status" -eq 1 ]
  # one line per FILE, its state, a tab and its path; no temporary file left beside it
  [ "$(wc -l <"$T/st")" -eq 2 ]
  [ "$(cut -f2- "$T/st")" = "$(printf '%s\n' "$a" "$b")" ]
  [ "$(cut -f1 "$T/st" | sed -n 2p)" = "$(stat -c '%y %i %s' "$b")" ]
  [ "$(find "$T" -name 'st*' | wc -l)" -eq 1 ]
}

@test "inbox-wait -s: -t running out leaves STATE at the baseline the run started from" {
  changed_in_a_run -s "$T/st"
  local before
  before="$(grep -F "	$T/inbox.md" "$T/st")"
  run "$IW" -t 2 -s "$T/st" "$T/inbox.md" "$T/other.md"
  [ "$status" -eq 1 ]
  [ "$(grep -F "	$T/inbox.md" "$T/st")" = "$before" ] # its entry as it was
  grep -qxF "	$T/other.md" "$T/st"                    # a new FILE's: its state at start (none)
  [ "$(wc -l <"$T/st")" -eq 2 ]
}

@test "inbox-wait -s: a missing or empty STATE starts from now, and is written at start; an entry for a FILE no longer watched is kept" {
  printf 'x\n' >>"$T/inbox.md"
  run "$IW" -t 1 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 1 ]                                              # from now: x is no change
  [ "$(cut -f1 "$T/st")" = "$(stat -c '%y %i %s' "$T/inbox.md")" ] # the baseline, written at start
  : >"$T/st"
  printf 'x\n' >>"$T/inbox.md"
  run "$IW" -t 1 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 1 ]
  [ "$(cut -f1 "$T/st")" = "$(stat -c '%y %i %s' "$T/inbox.md")" ]
  : >"$T/b.md"
  "$IW" -t 10 -a "$T/alive" -s "$T/st" "$T/inbox.md" "$T/b.md" >/dev/null &
  local pid=$! line
  polling "$T/alive"
  printf 'y\n' >>"$T/b.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  line="$(grep -F "	$T/inbox.md" "$T/st")"
  # a run over b.md alone advances b.md and keeps inbox.md's entry as it is
  rm "$T/alive"
  "$IW" -t 10 -a "$T/alive" -s "$T/st" "$T/b.md" >/dev/null &
  pid=$!
  polling "$T/alive"
  printf 'z\n' >>"$T/b.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(grep -F "	$T/inbox.md" "$T/st")" = "$line" ]
  [ "$(grep -F "	$T/b.md" "$T/st" | cut -f1)" = "$(stat -c '%y %i %s' "$T/b.md")" ]
  [ "$(wc -l <"$T/st")" -eq 2 ]
  # an entry is a FILE's by its whole path as given: inbox.md's is not $T/inbox.md's
  { printf 'not a state\tinbox.md\n' && cat "$T/st"; } >"$T/st.new" # first, so a lookup meets it first
  mv -f "$T/st.new" "$T/st"
  run "$IW" -t 1 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 1 ]
  grep -qxF "not a state	inbox.md" "$T/st"
}

@test "inbox-wait -s: a run killed while it waits leaves STATE at its baseline, so the next run reports a change made meanwhile" {
  changed_in_a_run -s "$T/st"
  local before
  before="$(cat "$T/st")"
  rm "$T/alive"
  "$IW" -a "$T/alive" -s "$T/st" "$T/inbox.md" &
  local pid=$!
  polling "$T/alive" # after its save at start
  kill "$pid"
  waited "$pid"
  [ "$st" -ne 0 ]
  [ "$(cat "$T/st")" = "$before" ] # written again at start, the same
  printf 'done 2\n' >>"$T/inbox.md"
  PATH="$T/gate/bin:$PATH" run "$IW" -t 3 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "$T/inbox.md" ]
  [ "$(slept)" -eq 0 ] # by its first poll, before any sleep
}

@test "inbox-wait -s: refused at once (exit 2): STATE's directory missing or not writable, a FILE path with a newline, STATE among the FILEs, an empty STATE, STATE a directory or unreadable" {
  run "$IW" -t 5 -s "$T/no/st" "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s $T/no/st: its directory is missing or not writable" ]
  mkdir "$T/ro"
  chmod 555 "$T/ro"
  run "$IW" -t 5 -s "$T/ro/st" "$T/inbox.md"
  chmod 755 "$T/ro"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s $T/ro/st: its directory is missing or not writable" ]
  [ ! -e "$T/ro/st" ]
  run "$IW" -t 5 -s "$T/st" "$T/inbox.md" "$T/a"$'\n'"b"
  [ "$status" -eq 2 ]
  [[ "$output" == *"a FILE path holds a newline"* ]]
  run "$IW" -t 5 -s "$T/st" "$T/inbox.md" "$T/st"
  [ "$status" -eq 2 ]
  [[ "$output" == *"STATE is also a FILE"* ]]
  run "$IW" -t 5 -s '' "$T/inbox.md"
  [ "$status" -eq 2 ]
  [[ "$output" == "usage: "* ]]
  mkdir "$T/sd"
  run "$IW" -t 5 -s "$T/sd" "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s $T/sd: a directory" ]
  : >"$T/su"
  chmod 000 "$T/su"
  run "$IW" -t 5 -s "$T/su" "$T/inbox.md"
  chmod 644 "$T/su"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s $T/su: not readable" ]
  [ ! -e "$T/st" ]
}

@test "inbox-wait -s: STATE among the FILEs by another spelling is refused (exit 2) once STATE exists -- the first run makes it, the next is refused" {
  changed_in_a_run -s "$T/st"
  [ -f "$T/st" ]
  cd "$T"
  run "$IW" -t 5 -s st inbox.md ./st
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s st: STATE is also a FILE, so writing it would wake the next run" ]
  ln "$T/st" "$T/hard"
  run "$IW" -t 5 -s "$T/st" "$T/inbox.md" "$T/hard"
  [ "$status" -eq 2 ]
}

# The two stub tests below put a mktemp or an mv first on PATH. Under busybox sh they
# fail, because its applets run ahead of PATH: a property of the test, not the script,
# which ships as #!/bin/sh -- dash on the hosts and in CI.
@test "inbox-wait -s: at exit 0 the path is printed before STATE is written, from a temporary beside it, and the reported FILE's entry is the state its poll saw" {
  # a mktemp first on PATH runs as STATE is written: it records what the run has printed
  # by then and its own arguments, and writes to the inbox -- at the save at start too,
  # after the baseline, so that write is the change the first poll sees -- and again
  # after the poll that saw it
  local real pid
  real="$(command -v mktemp)"
  mkdir "$T/bin"
  printf '#!/bin/sh\ncat "%s" >"%s"\nprintf "%%s\\n" "$*" >"%s"\nprintf "late\\n" >>"%s"\nexec "%s" "$@"\n' \
    "$T/out" "$T/seen" "$T/args" "$T/inbox.md" "$real" >"$T/bin/mktemp"
  chmod +x "$T/bin/mktemp"
  PATH="$T/bin:$PATH" "$IW" -t 10 -s "$T/st" "$T/inbox.md" >"$T/out" &
  pid=$!
  waited "$pid"
  [ "$st" -eq 0 ]
  # printed first, so a kill while STATE is written leaves it behind, never ahead
  [ "$(cat "$T/seen")" = "$T/inbox.md" ]
  # the temporary is made in STATE's directory, so the rename over it is atomic
  [ "$(dirname "$(cat "$T/args")")" = "$T" ]
  # the late write is not in STATE: the next run reports it at once
  run "$IW" -t 3 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "$T/inbox.md" ]
}

@test "inbox-wait -s: STATE that cannot be written at exit 0: the path printed, exit 0, a line on stderr, no temporary left" {
  mv_fails
  PATH="$T/bin:$PATH" "$IW" -t 10 -s "$T/st" "$T/inbox.md" >"$T/out" 2>"$T/err" &
  local pid=$!
  wait_until -m "STATE saved at start" [ -s "$T/st" ] # its baseline saved, before the flag
  : >"$T/mvfail"
  printf 'done 1\n' >>"$T/inbox.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(cat "$T/out")" = "$T/inbox.md" ]
  [ "$(cat "$T/err")" = "inbox-wait: could not write $T/st; the next run reports this change again" ]
  [ -z "$(find "$T" -maxdepth 1 -name 'st.*')" ]
}

@test "inbox-wait -s: a STATE that cannot be written refuses the run at its start (exit 2), naming no FILE; once cleared, the change is reported once" {
  mv_fails
  run "$IW" -t 2 -s "$T/st" "$T/inbox.md" # a baseline
  [ "$status" -eq 1 ]
  : >"$T/mvfail"
  printf 'done 1\n' >>"$T/inbox.md"
  PATH="$T/bin:$PATH" run "$IW" -t 10 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s $T/st: could not write it, so nothing it reports could be saved" ]
  [ -z "$(find "$T" -maxdepth 1 -name 'st.*')" ]
  rm "$T/mvfail"
  PATH="$T/bin:$PATH" run "$IW" -t 3 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "$T/inbox.md" ]
  run "$IW" -t 1 -s "$T/st" "$T/inbox.md"
  [ "$status" -eq 1 ]
}

# ---- the stream (-f): the Supervisor's watch under a tool that takes each line as an
# event. Each test runs it in the background and asserts on its lines once it has polled
# what the test did (settle), or once -t or its event has ended it.

# stream ARGS... -- start inbox-wait -f -s "$T/st" ARGS in the background, its output in
# $T/out and its errors in $T/err; its pid in $spid; the gate's sleep first on its PATH,
# then IW_PATH's (a stub of the test's own) or PATH. It runs with -a ALIVE, the caller's
# own or $T/stream.alive, touched at every poll after the baseline and STATE's save at
# start. Returns once ALIVE exists (it has taken its baseline), stderr says why it did
# not get there, or it has ended; fails if none comes.
stream() {
  local prev="" a alive=""
  for a; do
    [ "$prev" != -a ] || alive="$a"
    prev="$a"
  done
  if [ -z "$alive" ]; then
    alive="$T/stream.alive"
    rm -f "$alive"
    set -- -a "$alive" "$@"
  fi
  PATH="$T/gate/bin:${IW_PATH:-$PATH}" "$IW" -f -s "$T/st" "$@" >"$T/out" 2>"$T/err" &
  spid=$!
  wait_until -m "the stream's first poll, a refusal, or its end" _started "$alive"
}
# _started ALIVE -- the stream has polled, said why not, or ended.
_started() { [ -e "$1" ] || [ -s "$T/err" ] || ! kill -0 "$spid" 2>/dev/null; }

# settle -- wait until the stream has polled all the test did before, and once more for
# any line printed again, then end it: two more polls end (the one under way may have
# missed it), then a third.
settle() {
  local n
  n="$(slept "$spid")"
  polled "$spid" $((n + 3))
  kill "$spid"
  waited "$spid"
}

# state_holds FILE -- STATE's entry for FILE holds FILE's size now: the poll that saw the
# change has saved (after any line it printed).
state_holds() { [ "$(grep -F "	$1" "$T/st" | cut -d' ' -f5 | cut -f1)" = "$(stat -c %s "$1")" ]; }

# line N -- line N of the stream's output.
line() { sed -n "${1}p" "$T/out"; }

# lines -- how many lines the stream has printed.
lines() { wc -l <"$T/out"; }

# printed N -- the stream has printed at least N lines.
printed() { (($(lines) >= $1)); }

teardown() {
  gate_off # a sleep held at the gate goes, and so ends
  [ -z "${spid:-}" ] || kill "$spid" 2>/dev/null || true
}

@test "inbox-wait -f: an 'ack N' append prints nothing and its baseline advances, so a later 'done N' is one line" {
  stream -i '^ack [0-9]+$' -t 30 "$T/inbox.md"
  printf 'ack 1\n' >>"$T/inbox.md"
  wait_until -m "the ack's poll saved" state_holds "$T/inbox.md" # after any line it printed
  [ "$(lines)" -eq 0 ]
  printf 'done 1\n' >>"$T/inbox.md"
  settle
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: a 'done' and an 'ack' in one append print one line, the 'done'; several -i are alternatives" {
  stream -i '^ack [0-9]+$' -i '^- note' -t 30 "$T/inbox.md"
  printf 'done 1\nack 2\n- note on 2\n' >>"$T/inbox.md"
  settle
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: without -i every append is an event, its last line shown" {
  stream -t 30 "$T/inbox.md"
  printf 'ack 1\nwork\n' >>"$T/inbox.md"
  settle
  [ "$(line 1)" = "$T/inbox.md: work" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: a rename over a FILE, a FILE appearing, vanishing and shrinking each print 'PATH changed'" {
  printf 'one\ntwo\n' >"$T/shrink.md"
  : >"$T/gone.md"
  gate_on
  stream -i '^ack [0-9]+$' -t 30 "$T/inbox.md" "$T/new.md" "$T/gone.md" "$T/shrink.md"
  # one change per poll: each held between two polls, so each poll sees one
  held "$spid" 1
  printf 'ack 1\n' >"$T/x"
  mv -f "$T/x" "$T/inbox.md"
  release "$spid" 1
  held "$spid" 2
  : >"$T/new.md"
  release "$spid" 2
  held "$spid" 3
  rm "$T/gone.md"
  release "$spid" 3
  held "$spid" 4
  printf 'one\n' >"$T/shrink.md"
  gate_off
  settle
  [ "$(line 1)" = "$T/inbox.md changed" ]
  [ "$(line 2)" = "$T/new.md changed" ]
  [ "$(line 3)" = "$T/gone.md changed" ]
  [ "$(line 4)" = "$T/shrink.md changed" ]
  [ "$(lines)" -eq 4 ]
}

@test "inbox-wait -f: two FILEs changed in one poll print two lines" {
  : >"$T/b.md"
  gate_on
  stream -t 30 "$T/inbox.md" "$T/b.md"
  held "$spid" 1 # between two polls: both appends land in the next
  printf 'done 1\n' >>"$T/b.md"
  printf 'done 2\n' >>"$T/inbox.md"
  gate_off
  settle
  [ "$(line 1)" = "$T/inbox.md: done 2" ]
  [ "$(line 2)" = "$T/b.md: done 1" ]
  [ "$(lines)" -eq 2 ]
}

@test "inbox-wait -f: control characters in an append are shown escaped, and make no second line" {
  stream -t 30 "$T/inbox.md"
  printf 'done 1\033]0;x\007 \033[2J\rforged: done 9\177\n' >>"$T/inbox.md"
  settle
  [ "$(line 1)" = "$T/inbox.md: done 1^[]0;x^G ^[[2J^Mforged: done 9^?" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: a NUL byte or a byte that is not UTF-8 in an append is no 'binary file' line: the text is shown" {
  LC_ALL=C.UTF-8 stream -i '^ack [0-9]+$' -t 30 "$T/inbox.md" # -i: through the filter
  printf 'done 1\000 x\n' >>"$T/inbox.md"
  wait_until -m "the first append's line" printed 1 # the next append is a later poll's
  printf 'done 2 \377 y\n' >>"$T/inbox.md"
  settle
  [ "$(line 1)" = "$T/inbox.md: done 1 x" ]
  [ "$(line 2)" = "$T/inbox.md: done 2 "$'\377'" y" ]
  [ "$(lines)" -eq 2 ]
}

@test "inbox-wait -f: a long line is cut at 160 bytes, back to a whole UTF-8 character, and marked" {
  local long
  long="$(printf '%0159d' 0)"
  stream -t 30 "$T/inbox.md"
  printf '%s—and more\n' "$long" >>"$T/inbox.md" # the dash's 3 bytes straddle byte 160
  settle
  [ "$(line 1)" = "$T/inbox.md: $long ..." ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: a change made while no stream ran is printed by the first poll (STATE)" {
  stream -t 2 "$T/inbox.md"
  waited "$spid"
  [ "$(lines)" -eq 0 ]
  printf 'done 1\n' >>"$T/inbox.md"
  stream -t 2 "$T/inbox.md"
  waited "$spid"
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: STATE not written after a print (killed between, or mv failing): the next run prints that change again, once" {
  mv_fails
  "$IW" -f -s "$T/st" -t 4 "$T/inbox.md" >/dev/null 2>&1 # STATE has a baseline
  IW_PATH="$T/bin:$PATH" stream -t 30 "$T/inbox.md"
  : >"$T/mvfail" # after its save at start
  printf 'done 1\n' >>"$T/inbox.md"
  settle
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ] # its own baseline advanced: printed once in this run
  grep -qxF "inbox-wait: could not write $T/st; the next run reports these changes again" "$T/err"
  rm "$T/mvfail"
  stream -t 3 "$T/inbox.md"
  waited "$spid"
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
  stream -t 2 "$T/inbox.md"
  waited "$spid"
  [ "$(lines)" -eq 0 ]
}

@test "inbox-wait -f: a STATE that cannot be written refuses the stream at its start (exit 2), printing no line; once cleared, the change is printed once" {
  mv_fails
  "$IW" -f -s "$T/st" -t 2 "$T/inbox.md" >/dev/null 2>&1 # STATE has a baseline
  : >"$T/mvfail"
  printf 'done 1\n' >>"$T/inbox.md"
  PATH="$T/bin:$PATH" run "$IW" -f -s "$T/st" -t 10 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s $T/st: could not write it, so nothing it reports could be saved" ]
  rm "$T/mvfail"
  stream -t 3 "$T/inbox.md"
  waited "$spid"
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: the line is printed before STATE is written" {
  local real
  real="$(command -v mktemp)"
  mkdir "$T/bin"
  # a mktemp first on PATH runs as STATE is written: it records what was printed by then,
  # in brackets, one pair per write
  printf '#!/bin/sh\n{ printf "["; cat "%s"; printf "]"; } >>"%s"\nexec "%s" "$@"\n' "$T/out" "$T/seen" "$real" >"$T/bin/mktemp"
  chmod +x "$T/bin/mktemp"
  "$IW" -f -s "$T/st" -t 4 "$T/inbox.md" >/dev/null # STATE has a baseline
  IW_PATH="$T/bin:$PATH" stream -t 30 "$T/inbox.md"
  printf 'done 1\n' >>"$T/inbox.md"
  settle
  # the write at start, before any line; then the one after the poll's line, and no other
  [ "$(cat "$T/seen")" = "[][$T/inbox.md: done 1"$'\n'"]" ]
}

@test "inbox-wait -f: a second stream on the same STATE prints that one runs, with its pid, and exits 0, printing no event" {
  stream -t 30 "$T/inbox.md"
  local first=$spid
  run "$IW" -f -s "$T/st" -t 30 "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "inbox-wait: a watcher already runs on $T/st (pid $first)" ]
  printf 'done 1\n' >>"$T/inbox.md"
  settle # the first
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: a stream that died holds nothing: the next one starts at once and reports" {
  gate_on
  stream -t 30 "$T/inbox.md"
  # killed while its poll's sleep is held at the gate: the sleep outlives it, and holds
  # nothing (it runs with the lock's descriptor closed), so the lock is free at once
  held "$spid" 1
  kill -9 "$spid"
  waited "$spid"
  flock -n "$T/st.lock" true
  gate_off
  printf 'done 1\n' >>"$T/inbox.md"
  run "$IW" -f -s "$T/st" -t 2 "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "$T/inbox.md: done 1" ]
}

@test "inbox-wait -f: -t ends it with status 0 and STATE saved; -a is touched while it runs" {
  "$IW" -f -s "$T/st" -t 1 "$T/inbox.md" # STATE has a baseline
  # made while no stream runs: the first poll prints it, whenever -t ends the run
  printf 'done 1\n' >>"$T/inbox.md"
  stream -t 4 -a "$T/alive" "$T/inbox.md"
  local a1
  a1="$(stat -c %y "$T/alive")"
  wait_until -m "ALIVE touched by a later poll" touched "$T/alive" "$a1"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(cut -f2 "$T/st")" = "$T/inbox.md" ]
  [ "$(cut -d' ' -f5 "$T/st" | cut -f1)" = "$(stat -c %s "$T/inbox.md")" ]
}

@test "inbox-wait -f: refused (exit 2): -f without -s, -i without -f, an -i that is no ERE" {
  run "$IW" -f -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [[ "$output" == "usage: "* ]]
  run "$IW" -i '^ack' -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [[ "$output" == "usage: "* ]]
  run "$IW" -f -s "$T/st" -i '(' -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -i (: not an extended regular expression" ]
  [ ! -e "$T/st.lock" ]
}

@test "inbox-wait -f: a blank line is never the event's line: a blank and an 'ack' print nothing, and a report that ends blank shows its last line" {
  stream -i '^ack [0-9]+$' -t 30 "$T/inbox.md"
  printf '\nack 1\n' >>"$T/inbox.md"
  wait_until -m "the ack's poll saved" state_holds "$T/inbox.md" # after any line it printed
  [ "$(lines)" -eq 0 ]
  printf '## To S\ndone 1\n\n \n' >>"$T/inbox.md"
  settle
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f: -t is seconds by the clock, not a count of polls" {
  mkdir "$T/bin"
  # each poll's sleep takes 2 s, a line in $T/calls each: by a count, -t 4 is 4 polls
  printf '#!/bin/sh\necho >>"%s"\nexec %s 2\n' "$T/calls" "$(command -v sleep)" >"$T/bin/sleep"
  chmod +x "$T/bin/sleep"
  PATH="$T/bin:$PATH" run "$IW" -f -s "$T/st" -t 4 "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$(wc -l <"$T/calls")" -le 2 ] # by the clock: 4 s is over after 2
}

# ---- one event (-f -1): the Supervisor's watch as a background command, whose end is
# the wake. The stream, ending after the first poll that printed a line.

@test "inbox-wait -f -1: the first event line ends it (exit 0), printed, with STATE saved" {
  stream -1 -i '^ack [0-9]+$' -t 300 "$T/inbox.md"
  printf 'done 1\n' >>"$T/inbox.md"
  within 10 waited "$spid" # at the event, not at -t
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
  [ "$(cut -d' ' -f5 "$T/st" | cut -f1)" = "$(stat -c %s "$T/inbox.md")" ]
}

@test "inbox-wait -f -1: two FILEs changed in one poll print both lines, then it ends" {
  : >"$T/b.md"
  gate_on
  stream -1 -t 30 "$T/inbox.md" "$T/b.md"
  held "$spid" 1 # between two polls: both appends land in the next
  printf 'done 1\n' >>"$T/b.md"
  printf 'done 2\n' >>"$T/inbox.md"
  gate_off
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 2" ]
  [ "$(line 2)" = "$T/b.md: done 1" ]
  [ "$(lines)" -eq 2 ]
  # both entries advanced: the next run has nothing to report
  stream -1 -t 2 "$T/inbox.md" "$T/b.md"
  waited "$spid"
  [ "$(lines)" -eq 0 ]
}

@test "inbox-wait -f -1: an 'ack N' append does not end it and its baseline advances; a later 'done N' ends it with one line" {
  stream -1 -i '^ack [0-9]+$' -t 30 "$T/inbox.md"
  printf '\nack 1\n' >>"$T/inbox.md"
  local n
  wait_until -m "the filtered poll saved its baseline" state_holds "$T/inbox.md"
  # one more poll done: past that poll's decision whether to end
  n="$(slept "$spid")"
  polled "$spid" $((n + 1))
  kill -0 "$spid" # still waiting
  [ "$(lines)" -eq 0 ]
  printf 'done 1\n' >>"$T/inbox.md"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f -1: a FILE renamed over ends it with 'PATH changed', and so does one that appears" {
  stream -1 -i '^ack [0-9]+$' -t 30 "$T/inbox.md" "$T/asking"
  printf 'ack 1\n' >"$T/x"
  mv -f "$T/x" "$T/inbox.md" # as the Write tool does: the content would be dropped
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md changed" ]
  [ "$(lines)" -eq 1 ]
  stream -1 -t 30 "$T/inbox.md" "$T/asking"
  printf 'since=2026-11-27T10:00:00Z\n' >"$T/asking"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/asking changed" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f -1: -t ends it with no line (exit 0); a change made before the next run is printed by its first poll" {
  stream -1 -t 2 "$T/inbox.md"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(lines)" -eq 0 ]
  printf 'done 1\n' >>"$T/inbox.md"
  stream -1 -t 30 "$T/inbox.md"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(slept "$spid")" -eq 0 ] # by its first poll, before any sleep
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f -1: a save that fails ends the run after its lines; the next run refuses at its start while it fails, and reports the lines once it is cleared" {
  local real
  real="$(command -v mv)"
  mkdir "$T/bin"
  # an mv that fails while $T/mvfail exists, as on a full disk
  printf '#!/bin/sh\n[ ! -e "%s" ] || exit 1\nexec "%s" "$@"\n' "$T/mvfail" "$real" >"$T/bin/mv"
  chmod +x "$T/bin/mv"
  IW_PATH="$T/bin:$PATH" stream -1 -t 300 "$T/inbox.md"
  : >"$T/mvfail"
  printf 'done 1\n' >>"$T/inbox.md"
  within 5 waited "$spid" # it ends at the event, not at -t
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
  grep -qxF "inbox-wait: could not write $T/st; the next run reports these changes again" "$T/err"
  # the failure persists: the next run refuses at its start, reporting nothing
  PATH="$T/bin:$PATH" run "$IW" -f -1 -s "$T/st" -t 30 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -s $T/st: could not write it, so nothing it reports could be saved" ]
  # cleared: the next run reports the lines, once
  rm "$T/mvfail"
  IW_PATH="$T/bin:$PATH" stream -1 -t 30 "$T/inbox.md"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
  stream -1 -t 2 "$T/inbox.md"
  waited "$spid"
  [ "$(lines)" -eq 0 ]
}

@test "inbox-wait -f -1: a second run on the same STATE prints that one runs, with its pid, and ends at once (exit 0); the first reports the event" {
  stream -1 -t 300 "$T/inbox.md"
  local first=$spid
  within 5 run "$IW" -f -1 -s "$T/st" -t 300 "$T/inbox.md" # the lock's 2 s wait, not -t
  [ "$status" -eq 0 ]
  [ "$output" = "inbox-wait: a watcher already runs on $T/st (pid $first)" ]
  printf 'done 1\n' >>"$T/inbox.md"
  waited "$first"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f -1: refused (exit 2) without -f, with a usage line that names it" {
  run "$IW" -1 -s "$T/st" -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "${lines[0]}" = "usage: inbox-wait [-t SECS] [-a ALIVE] [-s STATE] FILE..." ]
  [ "${lines[1]}" = "       inbox-wait -f [-1] -s STATE [-i PATTERN]... [-t SECS] [-a ALIVE] FILE..." ]
  [ ! -e "$T/st" ]
}

# THE WINDOW (-d SECS, T45): after the poll that printed the first line, SECS more polls,
# then the end; one run carries a burst.

@test "inbox-wait -f -1 -d: two changes 1 s apart under -d 2 print two lines in one run, which exits; STATE covers both" {
  : >"$T/b.md"
  gate_on
  stream -1 -d 2 -t 300 "$T/inbox.md" "$T/b.md"
  held "$spid" 1
  printf 'done 1\n' >>"$T/inbox.md"
  release "$spid" 1
  held "$spid" 2 # the first line's poll is done: the window is open
  printf 'done 2\n' >>"$T/b.md"
  gate_off
  within 10 waited "$spid" # at the window's end, not at -t
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(line 2)" = "$T/b.md: done 2" ]
  [ "$(lines)" -eq 2 ]
  # STATE covers both: the next run has nothing to report
  [ "$(grep -F "$T/inbox.md" "$T/st" | cut -d' ' -f5 | cut -f1)" = "$(stat -c %s "$T/inbox.md")" ]
  [ "$(grep -F "$T/b.md" "$T/st" | cut -d' ' -f5 | cut -f1)" = "$(stat -c %s "$T/b.md")" ]
  stream -1 -t 2 "$T/inbox.md" "$T/b.md"
  waited "$spid"
  [ "$(lines)" -eq 0 ]
}

@test "inbox-wait -f -1 -d: the window is SECS polls after the first line, fixed: appends that go on are the next run's" {
  gate_on
  stream -1 -d 2 -t 30 "$T/inbox.md"
  local t0 i
  t0="$(usec)"
  # an append before every poll, held at the gate: the first line's, then the window's two
  for i in 1 2 3; do
    held "$spid" "$i"
    printf 'done %s\n' "$i" >>"$T/inbox.md"
    release "$spid" "$i"
  done
  # with the gate still on, a run that polled once more than the window would hold
  # there for good: its end is waited for, by the clock, before the status is read
  wait_until -m "the run's end at the window's end" ended "$spid"
  waited "$spid"
  [ "$st" -eq 0 ]
  # at least the window's 2 s after the first line's poll
  (($(usec) - t0 >= 2000000))
  # a line per poll: the first, then one per poll of the window
  [ "$(lines)" -eq 3 ]
  local last
  last="$(line 3)"
  gate_off
  # appends that go on after the window
  seq 4 16 | sed 's/^/done /' >>"$T/inbox.md"
  # the appends after the window are the next run's: its first poll prints the last
  stream -1 -t 30 "$T/inbox.md"
  waited "$spid"
  [ "$(line 1)" = "$T/inbox.md: done 16" ]
  [ "$(lines)" -eq 1 ]
  [ "$last" != "$T/inbox.md: done 16" ]
}

@test "inbox-wait -f -1 -d 0: no window, the first line's poll is the last, as without -d" {
  : >"$T/b.md"
  stream -1 -d 0 -t 30 "$T/inbox.md" "$T/b.md"
  printf 'done 1\n' >>"$T/inbox.md"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
  # a change after it is the next run's
  printf 'done 2\n' >>"$T/b.md"
  stream -1 -d 0 -t 30 "$T/inbox.md" "$T/b.md"
  waited "$spid"
  [ "$(line 1)" = "$T/b.md: done 2" ]
  [ "$(lines)" -eq 1 ]
}

@test "inbox-wait -f -1 -d: a save that fails in the window ends the run at once, after its lines" {
  mv_fails
  IW_PATH="$T/bin:$PATH" stream -1 -d 300 -t 600 "$T/inbox.md"
  : >"$T/mvfail"
  printf 'done 1\n' >>"$T/inbox.md"
  within 6 waited "$spid" # not after the window's 300 polls
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
  grep -qxF "inbox-wait: could not write $T/st; the next run reports these changes again" "$T/err"
}

@test "inbox-wait -f -1 -d: a save that fails at a later poll of the window ends the run at that poll" {
  mv_fails
  IW_PATH="$T/bin:$PATH" stream -1 -d 300 -t 600 "$T/inbox.md"
  printf 'done 1\n' >>"$T/inbox.md"
  # the first line's poll has saved: STATE holds the file's size
  wait_until -m "the first line's poll saved" state_holds "$T/inbox.md"
  [ "$(lines)" -eq 1 ]
  : >"$T/mvfail"
  printf 'done 2\n' >>"$T/inbox.md"
  within 4 waited "$spid" # at the poll whose save failed, not after the window's 300
  [ "$st" -eq 0 ]
  [ "$(line 2)" = "$T/inbox.md: done 2" ]
  [ "$(lines)" -eq 2 ]
  grep -qxF "inbox-wait: could not write $T/st; the next run reports these changes again" "$T/err"
}

@test "inbox-wait -d: refused (exit 2) without -f -1, or not a count, with a usage line that names it" {
  run "$IW" -f -d 2 -s "$T/st" -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "${lines[2]}" = "       either form takes -n FILE TEXT, and -f -1 takes -d SECS" ]
  run "$IW" -d 2 -s "$T/st" -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "${lines[0]}" = "usage: inbox-wait [-t SECS] [-a ALIVE] [-s STATE] FILE..." ]
  run "$IW" -f -1 -d 2s -s "$T/st" -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [[ "$output" == "usage: "* ]]
  run "$IW" -f -1 -d '' -s "$T/st" -t 2 "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ ! -e "$T/st" ]
}

# THE SUMMARY LINE (-n FILE TEXT, T45): TEXT written as FILE's one line, by a rename,
# before the first poll; a failure is said and the watch goes on.

# noted FILE -- wait for FILE to hold a line.
noted() { wait_until -m "the summary line written" [ -s "$1" ]; }

@test "inbox-wait -n: FILE holds TEXT while the run waits, before any event; in the one-shot form too" {
  stream -1 -t 30 -n "$T/sum" 'S: routed 12 to R1; waiting' "$T/inbox.md"
  noted "$T/sum"
  [ "$(cat "$T/sum")" = 'S: routed 12 to R1; waiting' ]
  [ "$(wc -l <"$T/sum")" -eq 1 ]
  kill -0 "$spid" # still waiting
  [ "$(lines)" -eq 0 ]
  printf 'done 1\n' >>"$T/inbox.md"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  # the one-shot form
  "$IW" -t 10 -n "$T/sum1" 'watch re-armed 10:00' "$T/inbox.md" >"$T/out1" &
  local pid=$!
  noted "$T/sum1"
  [ "$(cat "$T/sum1")" = 'watch re-armed 10:00' ]
  kill -0 "$pid"
  printf 'done 2\n' >>"$T/inbox.md"
  waited "$pid"
  [ "$st" -eq 0 ]
  [ "$(cat "$T/out1")" = "$T/inbox.md" ]
}

@test "inbox-wait -n: written by a rename, never in place: a hard link to the old file keeps the old line" {
  printf 'old line\n' >"$T/sum"
  ln "$T/sum" "$T/sum.old"
  stream -1 -t 30 -n "$T/sum" 'new line' "$T/inbox.md"
  wait_until -m "the summary line written" grep -qxF 'new line' "$T/sum"
  [ "$(cat "$T/sum")" = 'new line' ]
  [ "$(cat "$T/sum.old")" = 'old line' ]
  [ "$(stat -c %h "$T/sum.old")" -eq 1 ]
  # no temporary file is left beside it
  [ "$(find "$T" -maxdepth 1 -name 'sum.?*' ! -name sum.old | wc -l)" -eq 0 ]
}

@test "inbox-wait -n: a FILE that is a symbolic link is replaced by the rename, never written through" {
  printf 'target\n' >"$T/target"
  mkdir "$T/dir"
  ln -s "$T/target" "$T/sum"
  ln -s "$T/dir" "$T/sumd"
  stream -1 -t 30 -n "$T/sum" 'new line' "$T/inbox.md"
  noted "$T/sum"
  wait_until -m "the link renamed over" [ ! -L "$T/sum" ]
  [ ! -L "$T/sum" ]
  [ "$(cat "$T/sum")" = 'new line' ]
  [ "$(cat "$T/target")" = 'target' ]
  kill "$spid"
  waited "$spid"
  # a link to a directory: replaced too, nothing moved into the directory
  stream -1 -t 30 -n "$T/sumd" 'new line' "$T/inbox.md"
  wait_until -m "the link renamed over" [ ! -L "$T/sumd" ]
  [ ! -L "$T/sumd" ]
  [ "$(cat "$T/sumd")" = 'new line' ]
  [ "$(find "$T/dir" -mindepth 1 | wc -l)" -eq 0 ]
}

@test "inbox-wait -n: an unwritable FILE is said on stderr, and the watch goes on" {
  stream -1 -t 30 -n "$T/nodir/sum" 'a line' "$T/inbox.md"
  wait_until -m "the -n failure said" [ -s "$T/err" ]
  [ "$(cat "$T/err")" = "inbox-wait: -n $T/nodir/sum: could not write it; the watch goes on" ]
  kill -0 "$spid"
  printf 'done 1\n' >>"$T/inbox.md"
  waited "$spid"
  [ "$st" -eq 0 ]
  [ "$(line 1)" = "$T/inbox.md: done 1" ]
  [ "$(lines)" -eq 1 ]
  [ ! -e "$T/nodir" ]
  # the temporary file made, the rename refused (a directory at FILE): said, and the
  # temporary file removed
  mkdir "$T/sumdir"
  stream -1 -t 30 -n "$T/sumdir" 'a line' "$T/inbox.md"
  wait_until -m "the -n failure said" [ -s "$T/err" ]
  [ "$(cat "$T/err")" = "inbox-wait: -n $T/sumdir: could not write it; the watch goes on" ]
  kill -0 "$spid"
  [ "$(find "$T" -maxdepth 1 -name 'sumdir.*' | wc -l)" -eq 0 ]
  [ "$(find "$T/sumdir" -mindepth 1 | wc -l)" -eq 0 ]
}

@test "inbox-wait -n: a newline in TEXT becomes a space: FILE holds one line" {
  stream -1 -t 30 -n "$T/sum" $'routed 12\nwaiting on R1' "$T/inbox.md"
  noted "$T/sum"
  [ "$(cat "$T/sum")" = 'routed 12 waiting on R1' ]
  [ "$(wc -l <"$T/sum")" -eq 1 ]
}

@test "inbox-wait -n: written when a watcher already runs, before it says so; not by a run refused at its start" {
  stream -1 -t 30 "$T/inbox.md"
  local first=$spid
  run "$IW" -f -1 -s "$T/st" -t 30 -n "$T/sum" 'S: re-armed' "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "inbox-wait: a watcher already runs on $T/st (pid $first)" ]
  [ "$(cat "$T/sum")" = 'S: re-armed' ]
  kill "$first"
  waited "$first"
  # refused at its start: STATE's directory is missing
  run "$IW" -f -1 -s "$T/nodir/st" -t 30 -n "$T/sum2" 'S: re-armed' "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ ! -e "$T/sum2" ]
}

@test "inbox-wait -n: written before the first poll, so a run whose first poll prints at once writes it too" {
  # the baseline, then a change made while no run waits: the next run's first poll ends it
  "$IW" -f -1 -s "$T/st" -t 1 "$T/inbox.md"
  printf 'done 1\n' >>"$T/inbox.md"
  run "$IW" -f -1 -s "$T/st" -t 30 -n "$T/sum" 'S: routed 1' "$T/inbox.md"
  [ "$status" -eq 0 ]
  [ "$output" = "$T/inbox.md: done 1" ]
  [ "$(cat "$T/sum")" = 'S: routed 1' ]
}

@test "inbox-wait -n: refused (exit 2), writing nothing: FILE among the FILEs or STATE, by any spelling; FILE or TEXT missing" {
  : >"$T/b.md"
  run "$IW" -f -1 -s "$T/st" -t 2 -n "$T/b.md" 'x' "$T/inbox.md" "$T/b.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -n $T/b.md: also a FILE or STATE, so writing it would wake the run that wrote it" ]
  [ ! -s "$T/b.md" ]
  ln "$T/b.md" "$T/b.link"
  run "$IW" -t 2 -n "$T/b.link" 'x' "$T/inbox.md" "$T/b.md"
  [ "$status" -eq 2 ]
  [ ! -s "$T/b.md" ]
  run "$IW" -f -1 -s "$T/st" -t 2 -n "$T/st" 'x' "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ "$output" = "inbox-wait: -n $T/st: also a FILE or STATE, so writing it would wake the run that wrote it" ]
  [ ! -e "$T/st" ]
  run "$IW" -t 2 -n "$T/sum"
  [ "$status" -eq 2 ]
  [ "${lines[1]}" = "       either form takes -n FILE TEXT, and -f -1 takes -d SECS" ]
  run "$IW" -t 2 -n '' 'x' "$T/inbox.md"
  [ "$status" -eq 2 ]
  [ ! -e "$T/sum" ]
}

# THE SUPERVISOR'S -i LIST (T45): a role's launch line is no event under the pattern the
# Supervisor's purpose file arms with, and is one without it.

@test "inbox-wait -f -1: each launch line the start texts write is dropped under the Supervisor's pattern, and is an event without it" {
  local pat start="$REPO_ROOT/models/roles/start/implementer.md"
  pat="$(grep -o "^  -i '^launched on [^']*'" "$REPO_ROOT/models/roles/roles/supervisor.md" | cut -d"'" -f2)"
  [ "$pat" = '^launched on the ' ]
  # the two launch lines, as the start texts write them
  grep -qF "\`launched on the account 'NAME'\`" "$start"
  grep -qF "\`launched on the user's own login\`" "$start"
  # under the pattern: each dropped, its run ending at -t with no line
  stream -1 -i '^ack [0-9]+$' -i "$pat" -t 30 "$T/inbox.md"
  printf "launched on the account 'x'\n" >>"$T/inbox.md"
  wait_until -m "the launch line's poll saved" state_holds "$T/inbox.md" # after any line it printed
  kill "$spid"
  waited "$spid"
  [ ! -s "$T/err" ]
  [ "$(lines)" -eq 0 ]
  stream -1 -i '^ack [0-9]+$' -i "$pat" -t 30 "$T/inbox.md"
  printf "launched on the user's own login\n" >>"$T/inbox.md"
  wait_until -m "the launch line's poll saved" state_holds "$T/inbox.md" # after any line it printed
  kill "$spid"
  waited "$spid"
  [ ! -s "$T/err" ]
  [ "$(lines)" -eq 0 ]
  # without it: each an event
  stream -1 -i '^ack [0-9]+$' -t 30 "$T/inbox.md"
  printf "launched on the account 'y'\n" >>"$T/inbox.md"
  waited "$spid"
  [ "$(line 1)" = "$T/inbox.md: launched on the account 'y'" ]
  stream -1 -i '^ack [0-9]+$' -t 30 "$T/inbox.md"
  printf "launched on the user's own login\n" >>"$T/inbox.md"
  waited "$spid"
  [ "$(line 1)" = "$T/inbox.md: launched on the user's own login" ]
}
