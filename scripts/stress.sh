#!/usr/bin/env bash
# scripts/stress.sh MODE [-k K] [-f FACTOR] [-j JOBS] [-l LOAD] [-c CPUS] [-F REGEX] [-o DIR] [FILE...]
# -- run the bats suites K times under load, and list every test that failed in any run,
# with its run numbers. Exits 1 when any run had a failure, 2 on a usage error.
#
# A test waits for the event, never for a time (#502, CONTRIBUTING.md). This is the check
# that it does: a fixed wait that holds on an idle machine fails, or passes falsely, once
# every event comes later. Two modes, as two kinds of flake show under two kinds of load:
#
#   crowded  many tests at once beside busy processes, plain bash, factor 1: the races
#            between a test and the processes it started, and between tests (a count
#            deadline that a loaded host outlasts). At factor 1 it shows that no test
#            leans on the factor: only the counted fallbacks (`quiet_for`, `scaled`)
#            may fail here.
#   slow     the engine under kcov, the run pinned to a few CPUs beside busy processes,
#            factor 10: each launch is several times slower (measured: 2.9x the plain
#            run's median, 8.6x its worst, #502). Every test must pass.
#
#   -k K       runs (default 3)
#   -f FACTOR  AGENT_SANDBOX_TEST_WAIT_FACTOR for the tests (crowded 1, slow 10)
#   -j JOBS    tests at a time (crowded: 2 per CPU; slow: 1 per pinned CPU)
#   -l LOAD    busy processes beside the suite (crowded: 1 per 2 CPUs; slow: 1 per pinned CPU)
#   -c CPUS    pin the whole run, suite and busy processes, to CPUS (taskset -c; slow: the
#              first 4 CPUs, or all of a smaller machine)
#   -F REGEX   only the tests whose name matches (bats --filter)
#   -o DIR     the runs' TAP files and timings (default: a new directory under TMPDIR)
#   FILE...    bats files or directories (default: tests/unit and tests/integration)
#
# STRESS_TEST_TIMEOUT: a test that runs longer fails (default 600 s; empty: no limit).
#
# The integration suites need bwrap and pasta (they skip without, and pass): run where
# they work, as CI or the test account. Slow mode needs kcov (scripts/install-kcov.sh).
# Each run is a tests/run.sh run of its own: a TMPDIR of its own, and its keeper-leak
# check.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

usage() {
  sed -n '2,3p' "${BASH_SOURCE[0]}" | sed 's/^# //' >&2
  exit 2
}

orig=("$@")
mode="${1:-}"
case "$mode" in
  crowded | slow) shift ;;
  *) usage ;;
esac
K=3 factor="" jobs="" load="" cpus="" filter="" out=""
while (($#)); do
  case "$1" in
    -k | -f | -j | -l | -c | -F | -o)
      (($# >= 2)) || usage
      case "$1" in
        -k) K="$2" ;;
        -f) factor="$2" ;;
        -j) jobs="$2" ;;
        -l) load="$2" ;;
        -c) cpus="$2" ;;
        -F) filter="$2" ;;
        -o) out="$2" ;;
      esac
      shift 2
      ;;
    --) shift && break ;;
    -*) usage ;;
    *) break ;;
  esac
done
(($#)) || set -- tests/unit tests/integration
for n in "$K" ${factor:+"$factor"} ${jobs:+"$jobs"}; do
  [[ "$n" =~ ^[1-9][0-9]*$ ]] || {
    echo "stress: '$n' is not a positive integer" >&2
    exit 2
  }
done
[[ -z "$load" || "$load" =~ ^[0-9]+$ ]] || {
  echo "stress: -l needs a number, not '$load'" >&2
  exit 2
}
[[ "$mode" != slow || -n "$cpus" ]] || cpus="0-$(($(nproc) < 4 ? $(nproc) - 1 : 3))"

# Pinned: the whole run again under taskset, where nproc counts the pinned CPUs.
if [[ -n "$cpus" && -z "${STRESS_PINNED:-}" ]]; then
  command -v taskset >/dev/null || {
    echo "stress: -c needs taskset (util-linux)" >&2
    exit 2
  }
  exec env STRESS_PINNED=1 taskset -c "$cpus" "$PWD/scripts/stress.sh" "${orig[@]}"
fi
cpu_n="$(nproc)"
if [[ "$mode" == crowded ]]; then
  : "${factor:=1}" "${jobs:=$((2 * cpu_n))}" "${load:=$(((cpu_n + 1) / 2))}"
else
  : "${factor:=10}" "${jobs:=$cpu_n}" "${load:=$cpu_n}"
fi
kenv=()
if [[ "$mode" == slow ]]; then
  command -v kcov >/dev/null || {
    echo "stress: slow mode needs kcov on PATH (scripts/install-kcov.sh)" >&2
    exit 2
  }
  # as scripts/coverage.sh's stages run the engine: kcov its innermost parent, with
  # AGENT_SANDBOX_KCOV_LIBS for kcov alone (tests/helpers/kcov-exec.sh)
  kenv=(AGENT_SANDBOX_KCOV="$(command -v kcov)"
  AGENT_SANDBOX_KCOV_LIBS="${LD_LIBRARY_PATH:-${CONDA_PREFIX:+$CONDA_PREFIX/lib}}")
fi
command -v bats >/dev/null || {
  echo "stress: bats not found (environment.yml)" >&2
  exit 2
}
command -v parallel >/dev/null || {
  echo "stress: GNU parallel not found (environment.yml): bats --jobs needs it" >&2
  exit 2
}
[[ -n "$out" ]] || out="$(mktemp -d "${TMPDIR:-/tmp}/stress.XXXXXX")"
mkdir -p -- "$out"
out="$(cd -- "$out" && pwd)"

busy=()
stop_busy() {
  ((${#busy[@]} == 0)) || kill "${busy[@]}" 2>/dev/null || :
  busy=()
}
trap stop_busy EXIT
for ((b = 0; b < load; b++)); do
  bash -c 'while :; do :; done' &
  busy+=("$!")
done

echo "stress: $mode, $K run(s), CPUs ${cpus:-all} ($cpu_n), $jobs tests at a time, $load busy, factor $factor; $*; out $out"
bad=0
for ((k = 1; k <= K; k++)); do
  scope="$(mktemp -d "${TMPDIR:-/tmp}/asb-run-XXXXXX")"
  runenv=(AGENT_SANDBOX_TEST_WAIT_FACTOR="$factor" TMPDIR="$scope")
  if ((${#kenv[@]})); then
    mkdir -p "$scope/kcov/py"
    runenv+=("${kenv[@]}" AGENT_SANDBOX_KCOV_DIR="$scope/kcov")
    if python3 -c 'import coverage' 2>/dev/null; then
      # the components and the package under coverage.py too, as the coverage stages run them
      # (scripts/coverage.sh's py_setup: its warnings would reach the tests' output)
      printf '[run]\ninclude =\n    %s/components/*\n    %s/agent_sandbox/*\ndisable_warnings = no-data-collected, module-not-measured, module-not-imported\n' \
        "$PWD" "$PWD" >"$scope/kcov/coveragerc"
      runenv+=(AGENT_SANDBOX_TEST_PYTHON="$(command -v python3) $PWD/tests/helpers/coverage_run.py $scope/kcov/py $scope/kcov/coveragerc")
    fi
  fi
  t0=$SECONDS rc=0
  # A hung test fails after STRESS_TEST_TIMEOUT seconds (600; empty: no limit) rather
  # than holding the run, as in scripts/coverage.sh. Not one test at a time: bats 1.14
  # leaves a failed test's countdown running, and a one-at-a-time run waits it out.
  [[ "$jobs" == 1 || -z "${STRESS_TEST_TIMEOUT-600}" ]] \
    || runenv+=(BATS_TEST_TIMEOUT="${STRESS_TEST_TIMEOUT-600}")
  env "${runenv[@]}" bats --recursive --timing --jobs "$jobs" ${filter:+--filter "$filter"} "$@" \
    >"$out/run-$k.tap" 2>&1 || rc=$?
  AGENT_SANDBOX_TEST_WAIT_FACTOR="$factor" AS_KEEPER_SCOPE="$scope" AS_RUN_START="$(date +%s)" \
    tests/helpers/keeper-leaks.sh check \
    >"$out/run-$k.leaks" 2>&1 || {
    rc=1
    echo "not ok - keeper leaks (run $k): see $out/run-$k.leaks" >>"$out/run-$k.tap"
  }
  rm -rf -- "$scope"
  n_ok="$(grep -c '^ok ' "$out/run-$k.tap" || :)"
  n_bad="$(grep -c '^not ok' "$out/run-$k.tap" || :)"
  echo "stress: run $k: $((SECONDS - t0)) s, $n_ok ok, $n_bad failed"
  ((rc == 0 && n_bad == 0)) || bad=1
done
stop_busy
if ((bad)); then
  echo "stress: FAILED, the tests with their runs (each run's TAP: $out/run-K.tap):"
  for ((k = 1; k <= K; k++)); do
    sed -nE "s/^not ok [0-9]+ (.*)$/\\1\\t$k/p" "$out/run-$k.tap"
  done | sed -E 's/ (# in [0-9]+ ms|in [0-9]+ms)(\t)/\2/' | sort -t$'\t' -k1,1 -k2,2n \
    | awk -F'\t' '{r[$1] = r[$1] (r[$1] == "" ? "" : ",") $2} END {for (t in r) printf "  %s  (runs %s)\n", t, r[t]}' | sort
  exit 1
fi
echo "stress: all $K run(s) passed"
