# shellcheck shell=bash
# Load with:
#   load "$BATS_TEST_DIRNAME/../helpers/wait"
# tests/helpers/common.bash loads it for the suites that load that.

# WAITING. A test waits for the event (a sync point: a file, its content, a log line, a
# process's state or end), never for a time (#502). Under kcov or a loaded host every
# event comes later, and a fixed time is then too short for a positive wait (a false
# failure) and too short for a quiet period (a false pass).
#
#   wait_until [-t SECS] [-m MSG] CMD...   poll CMD until it succeeds; the event form
#   quiet_for SECS                         a quiet period, for a negative with no sync point
#   within SECS CMD...                     CMD must take no longer than SECS
#   scaled SECS                            SECS for an engine wait a test sets by environment
#
# Every time is scaled by AGENT_SANDBOX_TEST_WAIT_FACTOR, a positive integer (default 1)
# that the HARNESS sets -- scripts/coverage.sh for kcov, scripts/stress.sh -- and no test.
# An event wait leaves at its event, whatever the factor: only a failing wait's deadline
# and the counted fallbacks (quiet_for, scaled, within) feel it. scripts/check.sh refuses
# any other fixed wait in tests/ (a `sleep` with a number, a count-poll loop) unless its
# line says why: `# wait-ok: REASON`.
_wait_factor="${AGENT_SANDBOX_TEST_WAIT_FACTOR:-1}"
if [[ ! "$_wait_factor" =~ ^[1-9][0-9]*$ ]]; then
  echo "AGENT_SANDBOX_TEST_WAIT_FACTOR must be a positive integer, not '$_wait_factor'" >&2
  return 1
fi

# _wait_us SECS -- SECS (whole or decimal seconds, 0.5, 30) times the factor, in microseconds
_wait_us() {
  [[ "$1" =~ ^([0-9]+)(\.([0-9]{1,6}))?$ ]] || {
    echo "wait: '$1' is not a number of seconds" >&2
    return 2
  }
  local f="${BASH_REMATCH[3]}000000"
  echo $(((10#${BASH_REMATCH[1]} * 1000000 + 10#${f:0:6}) * _wait_factor))
}

# _wait_now -- the clock in microseconds: EPOCHREALTIME's digits, whatever the locale's point
_wait_now() { echo "${EPOCHREALTIME//[!0-9]/}"; }

# _wait_fmt US -- microseconds as seconds, to the millisecond
_wait_fmt() { printf '%d.%03d' $(($1 / 1000000)) $(($1 % 1000000 / 1000)); }

# scaled SECS -- SECS times the factor, as seconds, for an engine wait a test sets by
# environment and has to outlast (AGENT_SANDBOX_KEEPER_GRACE="$(scaled 2)")
scaled() {
  local us
  us="$(_wait_us "$1")" || return 2
  printf '%d.%06d\n' $((us / 1000000)) $((us % 1000000))
}

# wait_until [-t SECS] [-m MSG] CMD... -- run CMD (a command or a function, in this shell)
# every 0.05 s until it succeeds, and return 0. After SECS (default 30) times the factor,
# by the clock, return 1, saying MSG, CMD, the time waited and CMD's last output. CMD runs
# as an `if` condition, so its failures neither end a test (errexit) nor trip bats' ERR
# trap; its output goes to a file, kept for the message.
wait_until() {
  local secs=30 msg="" OPTIND=1 opt
  while getopts t:m: opt; do
    case "$opt" in
      t) secs="$OPTARG" ;;
      m) msg="$OPTARG" ;;
      *) return 2 ;;
    esac
  done
  shift $((OPTIND - 1))
  (($#)) || {
    echo "wait_until: no command" >&2
    return 2
  }
  local limit t0 now out
  limit="$(_wait_us "$secs")" || return 2
  out="$(mktemp "${BATS_TEST_TMPDIR:-${TMPDIR:-/tmp}}/wait_until.XXXXXX")"
  t0="$(_wait_now)"
  while :; do
    if "$@" >"$out" 2>&1; then
      rm -f -- "$out"
      return 0
    fi
    now="$(_wait_now)"
    ((now - t0 < limit)) || break
    sleep 0.05 # wait-ok: the helper's poll
  done
  {
    printf 'wait_until: %s: not after %s s (%s s x factor %s): %s\n' "${msg:-timed out}" \
      "$(_wait_fmt $((now - t0)))" "$secs" "$_wait_factor" "$*"
    if [[ -s "$out" ]]; then
      echo "wait_until: the last output of the command:"
      tail -n 20 -- "$out"
    fi
  } >&2
  rm -f -- "$out"
  return 1
}

# quiet_for SECS -- sleep SECS times the factor: a quiet period before a negative check,
# ONLY where the code under test offers no sync point; each use says why.
quiet_for() {
  local s
  s="$(scaled "$1")" || return 2
  sleep "$s" # wait-ok: the helper's quiet period
}

# within SECS CMD... -- run CMD (in this shell); 1 when it took longer than SECS times the
# factor, else CMD's status. For a rule that is itself about time. A lower bound ("it
# waited at least T") is compared unscaled in the test: the rule's own time is not the
# machine's.
within() {
  local secs="$1" limit t0 dt rc=0
  shift
  limit="$(_wait_us "$secs")" || return 2
  t0="$(_wait_now)"
  "$@" || rc=$?
  dt=$(($(_wait_now) - t0))
  if ((dt > limit)); then
    printf 'within: %s took %s s, more than %s s (%s s x factor %s)\n' "$*" "$(_wait_fmt "$dt")" \
      "$(_wait_fmt "$limit")" "$secs" "$_wait_factor" >&2
    return 1
  fi
  return "$rc"
}
