#!/usr/bin/env bash
# scripts/launch-probe.sh [-n RUNS] [--presets "P..."] [--no-strace] [--whole] [--tsv]
# [--engine FILE] -- what a cold launch costs (docs/engine-refactor.md): its time, the
# processes it starts, and how many of them are python3, per preset.
#
# By default it times the engine's own work: `asb claude --version` through the unit
# harness (tests/helpers/common.bash: make_harness, run_engine), whose stub bwrap
# records its arguments and runs nothing. So it runs inside a role's sandbox, and
# anywhere the unit suites run. Each run has a fresh harness (a cold launch: no state of
# an earlier one), made outside the time measured. After one warm-up run, it reports the
# median of RUNS (default 9) runs, and their least and greatest. Then one more run under
# `strace -f`, when strace is on PATH (--no-strace: none): the execve calls that
# succeeded (the processes started), the forks (clone, clone3, fork, vfork: subshells
# and command substitutions count, as each is a process; a thread, CLONE_THREAD, does
# not), the python3 among the execs, and the commands by count. Each process is traced
# to its own file (-ff), so that no call is split across two lines by another's.
#
# --whole times the whole launch instead, #411's reproducer: a stub agent under the real
# bwrap, in a scratch HOME, `asb AGENT @@ true` with AGENT_SANDBOX_NET=none, median of
# RUNS after a warm-up. It needs a host where bwrap can make a sandbox (the test
# account; not inside a role's sandbox). No strace there: the stub harness's counts are
# the engine's.
#
# PRESETS: shared, inherit, default (the engine's own: AGENT_SANDBOX_PRESET empty). The
# default: all three. --tsv prints, per preset, one line
#   preset  runs  median_ms  min_ms  max_ms  execve  forks  python3  status
# (execve, forks and python3 are "-" with no strace and under --whole; status is the
# timed runs' last exit status), and, per preset traced, `cmd` lines:
#   cmd  preset  count  command
# shellcheck disable=SC2031 # run() runs any command in a subshell: no variable is set there
set -euo pipefail

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
runs=9 presets="shared inherit default" strace=1 whole=0 tsv=0
engine="$here/agent-sandbox"

usage() { sed -n '2,3p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
die() {
  echo "launch-probe: $*" >&2
  exit 2
}

while (($#)); do
  case "$1" in
    -n)
      [[ "${2:-}" =~ ^[1-9][0-9]*$ ]] || die "-n needs a count of runs, 1 or more"
      runs=$2
      shift 2
      ;;
    --presets)
      [[ -n "${2:-}" ]] || die "--presets needs the presets, e.g. \"shared inherit\""
      presets=$2
      shift 2
      ;;
    --engine)
      [[ -f "${2:-}" ]] || die "--engine needs the engine's file"
      engine=$(cd -- "$(dirname -- "$2")" && pwd)/$(basename -- "$2")
      shift 2
      ;;
    --no-strace) strace=0 && shift ;;
    --whole) whole=1 && shift ;;
    --tsv) tsv=1 && shift ;;
    -h | --help) usage && exit 0 ;;
    *) die "unknown argument: $1 (--help)" ;;
  esac
done
for p in $presets; do
  case "$p" in
    shared | inherit | default) ;;
    *) die "unknown preset: $p (shared, inherit, default)" ;;
  esac
done
((strace)) && ! command -v strace >/dev/null && strace=0 && echo "launch-probe: no strace on PATH: no process counts" >&2
((whole)) && strace=0

tmp=$(mktemp -d "${TMPDIR:-/tmp}/launch-probe.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT

# median MS... -- the middle one (the lower middle of an even count)
median() { printf '%s\n' "$@" | sort -n | sed -n "$((($# + 1) / 2))p"; }
ms_since() { echo $(((${EPOCHREALTIME/./} - $1) / 1000)); }

# ---- the engine's own work, in the unit harness ----

# bats's `run` and `bats_require_minimum_version`, which the harness uses: $status and
# $output
bats_require_minimum_version() { :; }
# shellcheck disable=SC1090 # the harness names its helpers
load() { source "$1.bash"; }
run() {
  local rc=0
  # shellcheck disable=SC2034 # bats's name, read by no one here
  output=$("$@" 2>&1) || rc=$?
  status=$rc
}

harness() {
  rm -rf -- "$tmp/t"
  mkdir -p "$tmp/t"
  BATS_TEST_TMPDIR="$tmp/t"
  make_harness
}

# stub_launch PRESET -- one launch in a fresh harness, timed; sets took and status
stub_launch() {
  harness
  local s=${EPOCHREALTIME/./} pre=$1
  [[ "$pre" == default ]] && pre=""
  TEST_PRESET="$pre" run_engine -- asb claude --version
  took=$(ms_since "$s")
}

# stub_trace PRESET -- one launch under strace -f, into $tmp/st.PRESET
stub_trace() {
  harness
  local pre=$1
  [[ "$pre" == default ]] && pre=""
  printf '#!/bin/bash\nexec %q -ff -qq -e trace=execve,clone,clone3,fork,vfork -o %q %q "$@"\n' \
    "$(command -v strace)" "$tmp/st.$1" "$H/bin/asb" >"$H/bin/asb-traced"
  chmod +x "$H/bin/asb-traced"
  TEST_PRESET="$pre" run_engine -- asb-traced claude --version
}

# ---- the whole launch, #411's reproducer ----

whole_setup() {
  W="$tmp/w"
  rm -rf -- "$W"
  mkdir -p "$W/home/.claude" "$W/work"
  A="$W/home/.local/share/claude/versions/9.9.9/claude"
  mkdir -p "${A%/*}"
  # shellcheck disable=SC2016 # the stub's own words
  printf '#!/bin/bash\nwhile [ $# -gt 0 ] && [ "$1" != "@@" ]; do shift; done; shift; exec "$@"\n' >"$A"
  chmod +x "$A"
  echo '{}' >"$W/home/.claude/settings.json"
  echo '{}' >"$W/home/.claude.json"
  echo FAKE >"$W/home/.claude/.credentials.json"
  # asb's Python environment (#504): the one install.sh built for this account, else one
  # pointing at the development Python, as the test harness makes it
  local pe="${AGENT_SANDBOX_HOME:-$HOME/.local/share/agent-sandbox}/python-env"
  if [[ -e "$pe/current" ]]; then
    mkdir -p "$W/home/.local/share/agent-sandbox"
    ln -s "$pe" "$W/home/.local/share/agent-sandbox/python-env"
  else
    # shellcheck source=tests/helpers/python-env.bash
    source "$here/tests/helpers/python-env.bash"
    python_env_in "$W/home"
  fi
}

# whole_launch PRESET -- one launch, timed; sets took and status
whole_launch() {
  local pre=$1 s rc=0
  [[ "$pre" == default ]] && pre=""
  s=${EPOCHREALTIME/./}
  (cd "$W/work" && HOME="$W/home" AGENT_SANDBOX_NET=none AGENT_SANDBOX_SESSION_BASE="$W/base" \
    AGENT_SANDBOX_KEEPER_GRACE=0 AGENT_SANDBOX_PRESET="$pre" "$engine" "$A" @@ true </dev/null >/dev/null 2>&1) || rc=$?
  took=$(ms_since "$s")
  status=$rc
}

if ((whole)); then
  whole_setup
  launch=whole_launch
else
  ENGINE="$engine"
  # shellcheck source=tests/helpers/common.bash
  source "$here/tests/helpers/common.bash"
  ENGINE="$engine"
  launch=stub_launch
fi

((tsv)) || printf '%-8s %5s %8s %6s %6s %7s %6s %7s %6s\n' preset runs median min max execve forks python3 status
for p in $presets; do
  "$launch" "$p" # the warm-up
  tms=()
  for ((i = 0; i < runs; i++)); do
    "$launch" "$p"
    tms+=("$took")
  done
  med=$(median "${tms[@]}")
  lo=$(printf '%s\n' "${tms[@]}" | sort -n | head -1)
  hi=$(printf '%s\n' "${tms[@]}" | sort -n | tail -1)
  ex=- fk=- py=-
  if ((strace)); then
    stub_trace "$p"
    cat "$tmp/st.$p".* >"$tmp/st.$p"
    st="$tmp/st.$p"
    ex=$(grep -cE '^execve\(.*\) = 0$' "$st" || true)
    fk=$(grep -E '^(clone|clone3|fork|vfork)\(' "$st" | grep -cv CLONE_THREAD || true)
    sed -nE 's/^execve\("([^"]*)".* = 0$/\1/p' "$st" | sed 's,.*/,,' | sort | uniq -c | sort -k1,1nr -k2 >"$tmp/cmds.$p"
    py=$(awk '$2 ~ /^python3(\.[0-9]+)?$/ {n += $1} END {print n + 0}' "$tmp/cmds.$p")
  fi
  if ((tsv)); then
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$p" "$runs" "$med" "$lo" "$hi" "$ex" "$fk" "$py" "$status"
  else
    printf '%-8s %5s %6s ms %6s %6s %7s %6s %7s %6s\n' "$p" "$runs" "$med" "$lo" "$hi" "$ex" "$fk" "$py" "$status"
  fi
done
if ((strace)); then
  for p in $presets; do
    if ((tsv)); then
      awk -v p="$p" '{printf "cmd\t%s\t%s\t%s\n", p, $1, $2}' "$tmp/cmds.$p"
    else
      printf '\n%s: the commands started, by count\n' "$p"
      head -15 "$tmp/cmds.$p" | awk '{printf "  %5d %s\n", $1, $2}'
    fi
  done
fi
