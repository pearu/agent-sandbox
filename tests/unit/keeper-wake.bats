#!/usr/bin/env bats
# The keeper's supervisor keeps a wake (#441): a USR1 that lands while it is not inside a
# `wait` -- between its keeper/id record and its first wait, or in its checks after a
# wake -- is acted on at once, not after its five-second poll or a whole grace.
#
# The supervisor is HELD where no wait is running, by a gate the test controls, so the
# window is hit every time: a stub `flock` stops at the supervisor's unlock after its
# count (`flock -u 8`, the lock released first, so a join can take it), and a stub `mv`
# at its replacing of the session's `keeper` file, the step after its record. Each
# holds once, when armed, until the test releases it; a wake sent meanwhile is pending
# in the supervisor and runs its handler once the gate returns.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  KD="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/default/keeper"
  G="$H/gate"
  mkdir -p "$G"
  local flock mv sleep
  flock="$(command -v flock)" mv="$(command -v mv)" sleep="$(command -v sleep)"
  # flock: the supervisor's `flock -u 8` is logged (each one is a turn's checks), and
  # held once when armed
  cat >"$H/bin/flock" <<S
#!/usr/bin/env bash
if [[ "\$*" == "-u 8" ]]; then
  printf '%s\n' "\$*" >>"$G/flock.log"
  if [[ -e "$G/flock.armed" ]]; then
    rm -f -- "$G/flock.armed"
    "$flock" -u 8
    : >"$G/flock.held"
    while [[ ! -e "$G/flock.release" ]]; do "$sleep" 0.01; done
    exit 0
  fi
fi
exec "$flock" "\$@"
S
  # mv: the supervisor's `mv -f -- SESSION/keeper.new SESSION/keeper`, held once when
  # armed, before it moves
  cat >"$H/bin/mv" <<S
#!/usr/bin/env bash
if [[ \$# == 4 && "\${3##*/}" == keeper.new && "\${4##*/}" == keeper && -e "$G/mv.armed" ]]; then
  rm -f -- "$G/mv.armed"
  : >"$G/mv.held"
  while [[ ! -e "$G/mv.release" ]]; do "$sleep" 0.01; done
fi
exec "$mv" "\$@"
S
  chmod +x "$H/bin/flock" "$H/bin/mv"
}

teardown() {
  : >"$G/flock.release"
  : >"$G/mv.release"
  rm -f "$H/hold"
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  # a keeper a failed test left, found by its record (a test can fail before it read
  # SUP): told to stop, woken until it is gone, then killed; and its payload, by the
  # record's pid and start time, when the supervisor died (or was killed here) without
  # ending it. A record the launch removed (a supervisor that died during the start)
  # leaves the payload to own_keepers.
  local p s="" ss="" t="" ts="" init="" is=""
  if { read -r s ss t ts init is <"$KD/id"; } 2>/dev/null; then
    : >"$KD/stop" 2>/dev/null || :
    : >"$KD/force" 2>/dev/null || :
    wait_until -m "the supervisor gone, woken" woken_gone "$s" "$ss" || kill -KILL "$s" 2>/dev/null
    if started "$t" "$ts"; then kill -KILL "$t" 2>/dev/null; fi
    if started "$init" "$is"; then kill -KILL "$init" 2>/dev/null; fi
  fi
  for p in $(own_keepers); do kill -KILL "$p" 2>/dev/null; done
  return 0
}

# woken_gone PID START -- PID (started at START) has ended; else it is woken once more
woken_gone() {
  started "$1" "$2" || return 0
  kill -USR1 "$1" 2>/dev/null
  return 1
}

# own_keepers -- this test's fake keepers still running (the stub bwrap's payload,
# argv[0] agent-sandbox-keeper, with this harness's HOME), one pid per line. For a
# supervisor that died during the start: the launch then removes the keeper directory,
# record and all, and leaves the payload running.
own_keepers() {
  local p
  local -a a
  for p in /proc/[0-9]*; do
    a=()
    { mapfile -d '' -t a <"$p/cmdline"; } 2>/dev/null || continue
    [[ "${a[0]:-}" == agent-sandbox-keeper ]] || continue
    { grep -qzxF "HOME=$H/home" "$p/environ"; } 2>/dev/null || continue
    printf '%s\n' "${p#/proc/}"
  done
}

# started PID START -- PID is still the process that started at START (field 22 of
# /proc/PID/stat), as the engine's _as_proc_is judges it
started() {
  local st
  local -a f
  [[ -n "$1" && -n "$2" ]] || return 1
  { read -r st <"/proc/$1/stat"; } 2>/dev/null || return 1
  st="${st##*) }"
  read -r -a f <<<"$st"
  [[ "${f[19]:-}" == "$2" ]]
}

# sup -- SUP, the supervisor's pid, from its record
sup() { wait_until -m "the keeper's record" sup_read; }
sup_read() { { read -r SUP _ <"$KD/id"; } 2>/dev/null && [[ -n "$SUP" ]]; }

# held NAME -- the NAME gate (flock, mv) holds the supervisor
held() { wait_until -m "the $1 gate reached" test -e "$G/$1.held"; }

# waiting PID SECS -- PID is blocked in a wait (State S in /proc/PID/stat) with a child
# `sleep SECS` (its poll: 5; its grace). Between the fork of that sleep and its `wait` it
# runs builtins only, so a blocked state there is the wait.
waiting() { wait_until -m "supervisor $1 waiting on a sleep $2" waits_on "$1" "$2"; }
waits_on() {
  local st c a
  st=""
  { read -r st <"/proc/$1/stat"; } 2>/dev/null || :
  st="${st##*) }"
  [[ "${st:0:1}" == S ]] || return 1
  for c in $(kids "$1"); do
    a=""
    { a="$(tr '\0' ' ' <"/proc/$c/cmdline")"; } 2>/dev/null || :
    [[ "$a" == *"sleep $2 " ]] && return 0
  done
  return 1
}

# kids PID -- PID's children, one per line
kids() {
  local f
  local -a k
  for f in /proc/"$1"/task/*/children; do
    k=()
    { read -r -a k <"$f"; } 2>/dev/null || :
    ((${#k[@]} == 0)) || printf '%s\n' "${k[@]}"
  done
  return 0
}

# sleeps PID SECS -- how many live `sleep SECS` children PID has (a killed one, a zombie,
# has no command line)
sleeps() {
  local c a n=0
  for c in $(kids "$1"); do
    a=""
    { a="$(tr '\0' ' ' <"/proc/$c/cmdline")"; } 2>/dev/null || :
    [[ "$a" == *"sleep $2 " ]] && n=$((n + 1))
  done
  printf '%s\n' "$n"
}

# ends_woken -- the keeper ends, told to stop, and what ended its last wait was a wake:
# its log says so (a lost wake would end it after its five-second turn, or its grace)
ends_woken() {
  wait_until -m "the keeper's end" decided "ending: nothing joined, and it was told to stop"
  logged "ending: nothing joined, and it was told to stop (woken by USR1)"
}

# checks -- how many times the supervisor has run its checks (its logged unlocks)
checks() {
  local n=0
  [[ -e "$G/flock.log" ]] && n="$(wc -l <"$G/flock.log")"
  printf '%s\n' "$n"
}

@test "a wake in the supervisor's checks is kept: a join that ends there, with a stop, ends the keeper at once (#441)" {
  # a grace, so the join's exit sends ONE USR1 (with none it wakes in a loop)
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  sup
  waiting "$SUP" 5
  # into its checks, which count the join and are held after the count
  : >"$G/flock.armed"
  kill -USR1 "$SUP"
  held flock
  # the join ends meanwhile: its record removed, one USR1; and a reset's stop
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  : >"$KD/stop"
  : >"$G/flock.release"
  ends_woken
}

@test "a wake between the supervisor's record and its first wait is kept (#441)" {
  : >"$G/mv.armed"
  # the supervisor held after its keeper/id record; the launch joins all the same
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  held mv
  sup
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  : >"$KD/stop"
  : >"$G/mv.release"
  ends_woken
}

@test "a wake in the checks before the grace's wait starts the grace over, and a stop then ends it (#441)" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  sup
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  # idle, in its grace
  waiting "$SUP" 37
  # a join that came and went interrupts the grace; the checks run again, and are held
  : >"$G/flock.armed"
  kill -USR1 "$SUP"
  held flock
  local n
  n="$(checks)"
  # another that came and went, while it is in those checks
  kill -USR1 "$SUP"
  : >"$G/flock.release"
  # the grace is interrupted at once and the checks run again (lost, it would run its
  # whole 37 s first, past this wait's deadline)
  wait_until -m "the checks run again" checks_past "$n"
  (($(checks) > n))
  waiting "$SUP" 37
  # and it stays there: no turn runs meanwhile (one that kept the flag would spin), and
  # the sleep of the wait it skipped is gone, so the one it waits on is its only one
  n="$(checks)"
  quiet_for 0.5 # wait-ok: a spin is measured over a window; nothing marks "settled" (ruled fallback)
  (($(checks) == n))
  [ "$(sleeps "$SUP" 37)" -eq 1 ]
  : >"$KD/stop"
  kill -USR1 "$SUP"
  ends_woken
}

# ----- the supervisor's log (#502) ------------------------------------------------------
# What the supervisor decided, one line per decision in keeper.log, with what ended its
# last wait: "agent-sandbox: keeper: DECISION (WHY)".

# said LINE -- how many lines of the keeper's log are "agent-sandbox: keeper: LINE"
said() { grep -cxF "agent-sandbox: keeper: $1" "${KD%/keeper}/keeper.log" || :; }

# logged LINE -- the keeper's log has the line "agent-sandbox: keeper: LINE"
logged() { grep -qxF "agent-sandbox: keeper: $1" "${KD%/keeper}/keeper.log"; }

# decided DECISION -- the keeper's log says DECISION, whatever ended the wait before it
decided() { (($(began "agent-sandbox: keeper: $1 (") > 0)); }

# began PREFIX -- how many lines of the keeper's log begin with PREFIX. Not a substring:
# under kcov the supervisor's trace goes to the same log, and a traced printf holds the text.
began() { awk -v p="$1" 'index($0, p) == 1 {n++} END {print n + 0}' "${KD%/keeper}/keeper.log"; }

# checks_past N -- the supervisor has run its checks more than N times
checks_past() { (($(checks) > $1)); }

@test "the keeper's log: a wake that finds a join says it stays, and a turn that changes nothing says nothing (#502)" {
  engine_bg -- asb claude --version
  sup
  waiting "$SUP" 5
  kill -USR1 "$SUP"
  wait_until -m "the wake's line" logged "1 joined: staying (woken by USR1)"
  # its next turn runs out (five seconds) with one joined still: no line
  local n turns
  turns="$(said "1 joined: staying (its 5 s turn ran out)")"
  n="$(checks)"
  wait_until -t 10 -m "a turn of the supervisor ran out" checks_past "$n"
  waiting "$SUP" 5 # the turn after it has begun: that one's line, if any, is written
  [ "$(said "1 joined: staying (its 5 s turn ran out)")" -eq "$turns" ]
  [ "$(said "1 joined: staying (woken by USR1)")" -eq 1 ]
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  wait_until -m "the keeper's end" decided "ending: nothing joined"
}

@test "the keeper's log: an idle keeper says when its grace ends it, and a stop then ends it (#502)" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  sup
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  wait_until -m "the grace's line" logged "idle: ending in 37 s unless something joins (woken by USR1)"
  : >"$KD/stop"
  kill -USR1 "$SUP"
  wait_until -m "the stop's line" logged "ending: nothing joined, and it was told to stop (woken by USR1)"
}

@test "the keeper's log: a join that came during the grace keeps the keeper, said once the grace ran out (#502)" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=1 -- asb claude --version
  sup
  # a fresh turn, its line written: five seconds before the next turn could run out
  kill -USR1 "$SUP"
  wait_until -m "the wake's line" logged "1 joined: staying (woken by USR1)"
  waiting "$SUP" 5
  # the join ends and wakes it; its checks find nothing joined and are held, before the grace
  : >"$G/flock.armed"
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  held flock
  # another joins meanwhile: it does not wake the supervisor, the grace's end finds it
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=1 -- asb claude --version
  : >"$G/flock.release"
  wait_until -m "the grace's line" logged "idle: ending in 1 s unless something joins (woken by USR1)"
  wait_until -m "the line of the grace's end" logged "a join came during the grace: staying (its grace ran out)"
  [ "$(said "a join came during the grace: staying (its grace ran out)")" -eq 1 ]
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  wait_until -m "the keeper's end" logged "ending: nothing joined (its grace ran out)"
}

# daemon_bwrap -- a bwrap whose sandbox has a daemon: the payload runs below it (it is
# the sandbox's init, the payload's parent), and once the test asks ($G/daemon.go), a
# process whose argv ends in the claude profile's `daemon run`, as one started inside and
# reparented there would. Both die with it. The daemon marks itself up ($G/daemon.up), and
# exits when the test says ($G/daemon.stop). The payload runs with the system's PATH: a
# stub a test puts on the engine's (a `sleep`) is not the sandbox's.
daemon_bwrap() {
  local sleep
  sleep="$(command -v sleep)"
  cat >"$H/bin/bwrap" <<S
#!/usr/bin/env bash
. "\${0%/*}/stub-env"
set +x
: >"\${BWRAP_DUMP:?}"
for a in "\$@"; do printf '%s\n' "\$a" >>"\$BWRAP_DUMP"; done
if [[ "\${!#}" == agent-sandbox-keeper ]]; then
  while [[ \$# -gt 0 && "\$1" != -- ]]; do shift; done
  shift
  PATH=/usr/bin:/bin setpriv --pdeathsig KILL -- "\$@" &
  until [[ -e "$G/daemon.go" ]]; do "$sleep" 0.01; done # wait-ok: a stub's poll for a file the test writes
  setpriv --pdeathsig KILL -- bash -c ': >"\$1"; until [ -e "\$2" ]; do sleep 0.05; done' daemon-stub "$G/daemon.up" "$G/daemon.stop" daemon run & # wait-ok: a stub's poll for a file the test writes
  wait
fi
exit 0
S
}

@test "the keeper's log: a daemon's hold is said once, and the turn after it exits ends the keeper (#502)" {
  command -v setpriv >/dev/null || skip "setpriv not installed (util-linux)"
  daemon_bwrap
  engine_bg -- asb claude --version
  sup
  : >"$G/daemon.go"
  wait_until -m "the daemon is up" test -e "$G/daemon.up"
  # the join's engine killed with -9: nothing wakes the supervisor, its turn sweeps the
  # record, finds nothing joined, and the daemon holding the keeper
  local f rec=""
  for f in "$KD"/joined/*; do rec="${f##*/}"; done
  [ -n "$rec" ]
  kill -KILL "$rec"
  wait_until -t 10 -m "the hold's line" logged "nothing joined: held by a daemon (its 5 s turn ran out)"
  # woken while held: said once, not again for the wake
  local n
  n="$(checks)"
  kill -USR1 "$SUP"
  wait_until -m "the wake's checks" checks_past "$n"
  waiting "$SUP" 5 # the turn after it has begun: that one's line, if any, is written
  # the log, shown when the test fails
  cat "${KD%/keeper}/keeper.log"
  [ "$(began "agent-sandbox: keeper: nothing joined: held by a daemon (")" -eq 1 ]
  # the daemon exits; nothing wakes the supervisor, its turn finds it gone
  : >"$G/daemon.stop"
  wait_until -m "the line of the keeper's end" logged "ending: nothing joined (its 5 s turn ran out)"
}

# ----- every path that prints, changes or suppresses a line (#502, R1's F7) -------------

# gone_sup -- the supervisor has ended (it writes its last line before its cleanup)
gone_sup() { wait_until -m "the supervisor's end" test ! -e "/proc/$SUP"; }

# sleep_kid PID SECS -- the pid of PID's live `sleep SECS` child, if it has one
sleep_kid() {
  local c a
  for c in $(kids "$1"); do
    a=""
    { a="$(tr '\0' ' ' <"/proc/$c/cmdline")"; } 2>/dev/null || :
    if [[ "$a" == *"sleep $2 " ]]; then
      printf '%s\n' "$c"
      return 0
    fi
  done
  return 1
}

# cut SECS LINE -- the supervisor's wait on its `sleep SECS` is cut short by the test (the
# sleep killed: not a wake, not its time), and its log then has LINE. Each sleep is killed
# once: the line is written before the next turn's sleep starts, so a sleep that ran out
# before the kill reached it is followed by another, which is killed in its turn.
cut() {
  local p
  if logged "$2"; then return 0; fi
  p="$(sleep_kid "$SUP" "$1")" || return 1
  [[ "$p" != "${CUT:-}" ]] || return 1
  CUT="$p"
  kill -TERM "$p" 2>/dev/null
  return 1
}

# held_turn -- a turn of the supervisor's, woken, is held in its checks (flock gate), its
# count of the joins done
held_turn() {
  : >"$G/flock.armed"
  kill -USR1 "$SUP"
  held flock
}

# idle_in_grace -- the launch's join ends and the keeper, with nothing joined, says its
# grace has begun (a grace of 37 s, which the test does not wait out)
idle_in_grace() {
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  wait_until -m "the grace's line" logged "idle: ending in 37 s unless something joins (woken by USR1)"
}

@test "the keeper's log: a sandbox that ended from inside ends the keeper, and says so (#502)" {
  engine_bg -- asb claude --version
  sup
  local t
  read -r _ _ t _ <"$KD/id"
  waiting "$SUP" 5
  held_turn
  # its payload ends (the sandbox's pid 1 gone), and a wake comes, kept for the next turn
  kill -KILL "$t"
  wait_until -m "the payload gone" test ! -e "/proc/$t"
  kill -USR1 "$SUP"
  : >"$G/flock.release"
  gone_sup
  logged "ending: the sandbox ended from inside (woken by USR1)"
}

@test "the keeper's log: --shutdown with a join running ends the keeper at its turn's first check, and says so (#502)" {
  engine_bg -- asb claude --version
  sup
  waiting "$SUP" 5
  held_turn
  # what --shutdown does (_as_keeper_shutdown): stop, force, a wake, kept for the next turn
  : >"$KD/stop"
  : >"$KD/force"
  kill -USR1 "$SUP"
  : >"$G/flock.release"
  gone_sup
  logged "ending: --shutdown (woken by USR1)"
}

@test "the keeper's log: --shutdown during the grace ends the keeper after it, and says so (#502)" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  sup
  idle_in_grace
  # what --shutdown does: stop, force, a wake. With the stop the grace is not started over:
  # the check after it ends the keeper
  : >"$KD/stop"
  : >"$KD/force"
  kill -USR1 "$SUP"
  gone_sup
  logged "ending: --shutdown (woken by USR1)"
}

@test "the keeper's log: a turn's wait cut short by something else than a wake says so (#502)" {
  engine_bg -- asb claude --version
  sup
  # a fresh turn, its line written
  kill -USR1 "$SUP"
  wait_until -m "the wake's line" logged "1 joined: staying (woken by USR1)"
  CUT=""
  wait_until -m "the cut turn's line" cut 5 "1 joined: staying (its wait was cut short)"
}

@test "the keeper's log: a grace cut short by something else than a wake starts over, and says so (#502)" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  sup
  idle_in_grace
  CUT=""
  wait_until -m "the new grace's line" cut 37 "idle: ending in 37 s unless something joins (its wait was cut short)"
}

@test "the keeper's log: a second wake that changes nothing writes no second line (#502)" {
  engine_bg -- asb claude --version
  sup
  kill -USR1 "$SUP"
  wait_until -m "the wake's line" logged "1 joined: staying (woken by USR1)"
  waiting "$SUP" 5
  # a second wake, held in its checks, and a third meanwhile, kept for the turn after
  held_turn
  local n
  n="$(checks)"
  kill -USR1 "$SUP"
  : >"$G/flock.release"
  # the third's turn has run its checks, and the turn after it has begun: its line, if
  # any, is written
  wait_until -m "the third wake's checks" checks_past "$n"
  waiting "$SUP" 5
  [ "$(said "1 joined: staying (woken by USR1)")" -eq 1 ]
}

# joined_in_cut_grace -- the launch's join ends, the keeper's grace begins, another launch
# joins (which does not wake the keeper), and a wake cuts the grace short: the turn that
# finds the join says it came during the grace
joined_in_cut_grace() {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  sup
  idle_in_grace
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  kill -USR1 "$SUP"
  wait_until -m "the join's line" logged "a join came during the grace: staying (woken by USR1)"
}

@test "the keeper's log: a join during a grace that a wake cut short is said to have come during the grace (#502)" {
  joined_in_cut_grace
}

@test "the keeper's log: after the turn's next wait, a wake that finds the join is not said to be during the grace (#502)" {
  joined_in_cut_grace
  # the next turn waits (5 s; one that runs out says nothing), and a wake ends it
  waiting "$SUP" 5
  kill -USR1 "$SUP"
  wait_until -m "the next wake's line" logged "1 joined: staying (woken by USR1)"
}

@test "the keeper's log: a daemon that came up during the grace holds the keeper once the grace runs out, said then (#502)" {
  command -v setpriv >/dev/null || skip "setpriv not installed (util-linux)"
  daemon_bwrap
  # The grace's time is the stub's: the supervisor's `sleep 37` (its grace; its turns are
  # `sleep 5`) starts the daemon, sees it up, and returns 0, a grace that ran out with a
  # daemon that came up during it. Not found by the turn's check before the grace, so the
  # check after it says it (a stop that cut the grace would say the same at the next turn's
  # check, which the kept wake runs at once).
  local sleep
  sleep="$(command -v sleep)"
  cat >"$H/bin/sleep" <<S
#!/usr/bin/env bash
if [[ \$# == 1 && "\$1" == 37 ]]; then
  : >"$G/daemon.go"
  until [[ -e "$G/daemon.up" ]]; do "$sleep" 0.01; done # wait-ok: a stub's poll for a file a stub writes
  exit 0
fi
exec "$sleep" "\$@"
S
  chmod +x "$H/bin/sleep"
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=37 -- asb claude --version
  sup
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  wait_until -m "the hold's line" logged "nothing joined: held by a daemon (its grace ran out)"
}
