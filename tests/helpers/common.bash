# shellcheck shell=bash
# Shared harness for the bats suites. Load with:
#   load "$BATS_TEST_DIRNAME/../helpers/common"
#
# The standard harness is a stub `bwrap` that records the argv it receives:
# the argv the engine produces for a given input is the contract under test.

# From this file's own place, so a suite in a subdirectory (tests/<layer>/profile-<name>/)
# loads it as one beside it does.
REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
# AGENT_SANDBOX_TEST_ENGINE lets a mutated copy of the engine be tested (mutation checks).
ENGINE="${AGENT_SANDBOX_TEST_ENGINE:-$REPO_ROOT/agent-sandbox}"
export REPO_ROOT ENGINE

# Waiting: wait_until, quiet_for, within, scaled, and the factor that scales them
# (tests/helpers/wait.bash, which a suite that does not load this file loads alone).
# shellcheck source=tests/helpers/wait.bash
source "$(dirname -- "${BASH_SOURCE[0]}")/wait.bash" || return 1
# asb's Python environment in a fake home (#504): python_env_in.
# shellcheck source=tests/helpers/python-env.bash
source "$(dirname -- "${BASH_SOURCE[0]}")/python-env.bash" || return 1
# engine_copy and dotfile_grammar.
# shellcheck source=tests/helpers/engine-files.bash
source "$(dirname -- "${BASH_SOURCE[0]}")/engine-files.bash" || return 1

# engine_cmd [CMD] -- set ENGINE_CMD to the words that start the engine (CMD, default
# $ENGINE) inside a test's own `env -i`, the one definition of how a launch is traced:
#
#   engine_cmd
#   env -i HOME="$H/home" PATH="..." "${ENGINE_CMD[@]}" --init roles
#
# Normally that is just CMD. Under coverage (AGENT_SANDBOX_KCOV, set by
# scripts/coverage.sh) it is kcov wrapping CMD, with AGENT_SANDBOX_KCOV_LIBS as kcov's own
# LD_LIBRARY_PATH so that a conda-built kcov finds its libraries (the engine does not get
# it: kcov-exec.sh): kcov must be the engine's DIRECT parent, INSIDE
# env -i -- env -i severs kcov's collection when kcov is outside it, but it works when
# kcov is the innermost wrapper. So the words go where the engine's path went, after
# env's NAME=value list (they start with one); a launch that execs them from a shell
# execs `env "${ENGINE_CMD[@]}"`. Each call names a fresh kcov dir under
# $AGENT_SANDBOX_KCOV_DIR, one per launch; coverage.sh merges them. Call it once per
# launch. A launch that does not go through it is not measured. kcov runs inside
# tests/helpers/kcov-exec.sh, which keeps kcov's own stdout and stderr (its relay, which
# can hang, and its trace leaks) from the test: the engine writes to the test's
# descriptors, and kcov's stderr goes to $AGENT_SANDBOX_KCOV_DIR/kcov.log (#462).
#
# The engine's Python components (join.py, connect-sync.py) are measured the same way:
# when AGENT_SANDBOX_TEST_PYTHON is set (coverage_run.py, by scripts/coverage.sh), it
# leads the words, so the engine inside env -i runs each component through it
# (_as_python in the engine).
engine_cmd() {
  local cmd="${1:-$ENGINE}"
  local -a pyenv=()
  [[ -n "${AGENT_SANDBOX_TEST_PYTHON:-}" ]] && pyenv=(AGENT_SANDBOX_TEST_PYTHON="$AGENT_SANDBOX_TEST_PYTHON")
  ENGINE_CMD=(${pyenv[@]+"${pyenv[@]}"} "$cmd")
  [[ -n "${AGENT_SANDBOX_KCOV:-}" ]] || return 0
  local kx="$REPO_ROOT/tests/helpers/kcov-exec.sh"
  ENGINE_CMD=(${pyenv[@]+"${pyenv[@]}"}
    "$kx" "$AGENT_SANDBOX_KCOV_DIR/kcov.log" "${AGENT_SANDBOX_KCOV_LIBS:-}"
    "$AGENT_SANDBOX_KCOV" --include-path="$ENGINE" --bash-dont-parse-binary-dir "$AGENT_SANDBOX_KCOV_DIR/r.$$.$RANDOM"
    "$kx" --inner "$cmd")
}

# python_cmd -- set PYTHON_CMD to the words that run one of the engine's Python
# components in a test that runs it directly: python3, or AGENT_SANDBOX_TEST_PYTHON's
# words when set -- the engine's own rule (_as_python), so the component is measured
# under coverage here too:
#
#   python_cmd
#   run "${PYTHON_CMD[@]}" "$REPO_ROOT/components/connect-sync.py" sync ...
python_cmd() {
  # shellcheck disable=SC2206,SC2034 # words, split as the engine splits them; read by the suites
  PYTHON_CMD=(${AGENT_SANDBOX_TEST_PYTHON:-python3})
}

# Source the engine. When sourced it only defines its functions (the run guard
# compares BASH_SOURCE to $0), so helpers can be called directly. What they ask of asb's
# Python is run by the suites' own, in this shell alone: an engine a test launches has the
# environment of its fake home (python_env_in).
source_engine() {
  # shellcheck disable=SC1090
  source "$ENGINE"
  : "${AGENT_SANDBOX_TEST_PYTHON:=$(command -v python3) -I}"
  export -n AGENT_SANDBOX_TEST_PYTHON
}

# require_host REASON -- skip the test, saying "runs only on the host: REASON", when the
# suite runs inside an agent-sandbox sandbox (a role developing asb runs its tests
# there). For a test of what the engine does on the host only -- --login, --install,
# --set-default-agent, the dot-file gate, a probe that acts on the whole machine -- which
# inside a sandbox the engine refuses, or which would end the sandbox itself. The
# detection is the engine's own, _as_maybe_inside (the AGENT_SANDBOX marker, or pid 1
# being bubblewrap), from the checkout's engine -- never a mutated copy's -- sourced in a
# subshell. It cannot be switched off from a test: neither sign is the test's to change.
# In setup_file, it skips every test of the file. Such a test still runs on the host and
# in CI, so a change to a host-only path needs a run there.
require_host() {
  if inside_sandbox; then
    skip "runs only on the host: ${1:?require_host: a reason}"
  fi
}

# inside_sandbox -- is the suite running inside an agent-sandbox sandbox? require_host's
# test, for a harness step that has a host-only form (asb --install) and another inside.
inside_sandbox() {
  # shellcheck disable=SC1091
  (source "$REPO_ROOT/agent-sandbox" && _as_maybe_inside)
}

# A fake HOME with a stub Claude install, a stub agent binary, a project dir,
# and a stub bwrap on PATH. The stub agent is installed as `asb --install claude`
# installs it (#6): <state>/claude/install/2.1.300/claude, `current` naming 2.1.300,
# which is what `asb claude` runs; $H/bin/claude links to it, for the tests that name
# the agent by path. The engine is `asb` and `agent-sandbox` (#151). Sets H, and
# STUB_AGENT_DIR, the installed version's directory.
make_harness() {
  H="$BATS_TEST_TMPDIR/h"
  STUB_AGENT_DIR="$H/home/.local/state/agent-sandbox/claude/install/2.1.300"
  mkdir -p "$H/bin" "$STUB_AGENT_DIR" "$H/proj" "$H/base"
  ln -s 2.1.300 "${STUB_AGENT_DIR%/*}/current"
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
# Not measured, so not traced: under coverage kcov traces every bash process the
# engine starts, and a stub's trace only slows it and pollutes what it captures.
set +x
# Stub bwrap: record argv, one token per line, then exit 0 (never sandboxes). Its
# --version is stub-env's (below).
: >"${BWRAP_DUMP:?}"
for a in "$@"; do printf '%s\n' "$a" >>"$BWRAP_DUMP"; done
. "${0%/*}/keeper-tail"
STUB
  chmod +x "$H/bin/bwrap"
  # The end of every stub bwrap, this one and the ones suites write for themselves: a
  # keeper's launch (its payload is marked in its last argument) is played by running
  # that payload here, on the host -- something has to stay alive for the engine to
  # find and for the join to name. Any other launch, a wrapped worker, ends at once.
  # Sourced, with the stub's own "$@".
  cat >"$H/bin/keeper-tail" <<'STUB'
if [[ "${!#}" == agent-sandbox-keeper ]]; then
  while [[ $# -gt 0 && "$1" != -- ]]; do shift; done
  shift
  exec "$@"
fi
exit 0
STUB
  # The start of every stub bwrap, sourced first: the engine runs bwrap with no
  # environment of its own, so a stub takes back the one of its nearest ancestor that
  # has one -- the engine's -- to find the dump path and the rest of its test's knobs.
  # What it was given itself goes to $BWRAP_DUMP.env, one name per line, for the tests
  # that pin that it was nothing. It answers `--version`, which a launch asks before it
  # starts anything (_as_bwrap_check): `bubblewrap 0.12.0`, or the version in
  # AGENT_SANDBOX_TEST_BWRAP_VERSION (empty: a line with no version). It also reads back
  # the options the engine passes through `--args` (below).
  cat >"$H/bin/stub-env" <<'STUB'
_stub_given=()
while IFS= read -r -d '' _kv; do _stub_given+=("${_kv%%=*}"); done </proc/$$/environ
_stub_p=$PPID
while [[ -z "${HOME:-}" && "${_stub_p:-1}" -gt 1 ]]; do
  { while IFS= read -r -d '' _kv; do export "${_kv?}" 2>/dev/null; done <"/proc/$_stub_p/environ"; } 2>/dev/null
  _stub_n=""
  { while IFS=$' \t' read -r _k _v; do [[ "$_k" == PPid: ]] && _stub_n="$_v"; done <"/proc/$_stub_p/status"; } 2>/dev/null
  _stub_p="$_stub_n"
done
if [[ "${1:-}" == --version ]]; then
  printf 'bubblewrap %s\n' "${AGENT_SANDBOX_TEST_BWRAP_VERSION-0.12.0}"
  exit 0
fi
if [[ -n "${BWRAP_DUMP:-}" ]]; then
  : >"$BWRAP_DUMP.env"
  for _kv in ${_stub_given[@]+"${_stub_given[@]}"}; do printf '%s\n' "$_kv" >>"$BWRAP_DUMP.env"; done
fi
# The engine hands bwrap its options as `--args FD`, NUL-separated, and keeps only the
# command on the command line. Put them back in "$@" (sourced without arguments, this
# sets the stub's own), so a dump records what bwrap was told, as it always has; and
# note that they came that way, in $BWRAP_DUMP.via.
if [[ "${1:-}" == --args ]]; then
  _stub_fd="$2"
  shift 2
  _stub_opts=()
  while IFS= read -r -d '' _kv; do _stub_opts+=("$_kv"); done <&"$_stub_fd"
  # What the launch judged comes as an opening (agent_sandbox/launch/start.py): the dump has the path that was opened.
  for _kv in "${!_stub_opts[@]}"; do
    case "${_stub_opts[_kv]}" in
      --bind-fd | --ro-bind-fd)
        [[ "${_stub_opts[_kv + 1]:-}" =~ ^[0-9]+$ ]] || continue
        [[ -z "${BWRAP_WORDS:-}" ]] || printf '%s %s\n' "${_stub_opts[_kv]}" "${_stub_opts[_kv + 2]}" >>"$BWRAP_WORDS"
        _stub_opts[_kv]="${_stub_opts[_kv]%-fd}"
        # waited for, as a process substitution is not: the supervisor follows the one child of each process
        _stub_p="$(readlink -n "/proc/self/fd/${_stub_opts[_kv + 1]}" && printf .)"
        _stub_opts[_kv + 1]="${_stub_p%.}"
        ;;
      # the filter of system calls, an opening too: its path, and its bytes in $BWRAP_DUMP.filter
      --seccomp)
        [[ "${_stub_opts[_kv + 1]:-}" =~ ^[0-9]+$ ]] || continue
        [[ -z "${BWRAP_DUMP:-}" ]] || cat <&"${_stub_opts[_kv + 1]}" >"$BWRAP_DUMP.filter"
        _stub_p="$(readlink -n "/proc/self/fd/${_stub_opts[_kv + 1]}" && printf .)"
        _stub_opts[_kv + 1]="${_stub_p%.}"
        ;;
    esac
  done
  # A layer is a blank until it is mounted (agent_sandbox/launch/layers.py), which nobody does here, as nobody joins: the dump
  # has it by the words that bwrap has for one.
  _stub_p="$(readlink -n "/proc/self/fd/$_stub_fd" && printf .)"
  _stub_p="${_stub_p%/*}/layers"
  if [[ -e "$_stub_p" ]]; then
    _stub_l=() _stub_in=("${_stub_opts[@]}") _stub_opts=()
    while IFS= read -r -d '' _kv; do _stub_l+=("$_kv"); done <"$_stub_p"
    for ((_stub_n = 0; _stub_n < ${#_stub_in[@]}; _stub_n++)); do
      case "${_stub_in[_stub_n]}" in
        --block-fd) _stub_n=$((_stub_n + 1)) && continue ;;
        --dir) [[ "${_stub_in[_stub_n + 1]}" != /run/agent-sandbox-layers ]] || { _stub_n=$((_stub_n + 1)) && continue; } ;;
        --tmpfs)
          for ((_kv = 0; _kv < ${#_stub_l[@]}; _kv += 5)); do
            [[ "${_stub_l[_kv]}" == "${_stub_in[_stub_n + 1]}" ]] || continue
            _stub_opts+=(--overlay-src "${_stub_l[_kv + 2]}" --overlay "${_stub_l[_kv + 3]}" "${_stub_l[_kv + 4]}" "${_stub_l[_kv]}")
            _stub_n=$((_stub_n + 1)) && continue 2
          done
          ;;
      esac
      _stub_opts+=("${_stub_in[_stub_n]}")
    done
  fi
  set -- ${_stub_opts[@]+"${_stub_opts[@]}"} "$@"
  [[ -n "${BWRAP_DUMP:-}" ]] && printf 'args-fd\n' >"$BWRAP_DUMP.via"
fi
STUB
  # Stub join (AGENT_SANDBOX_JOIN): record its argv, one token per line, and run
  # nothing -- as the stub bwrap never ran the agent, this never runs the command. It
  # exits with $JOIN_EXIT, which stands for the joined command's exit status, and
  # while the file $JOIN_HOLD exists it stays joined (see engine_bg).
  cat >"$H/bin/join-stub.py" <<'STUB'
import os, sys
with open(os.environ["JOIN_DUMP"], "w") as fh:
    for a in sys.argv[1:]:
        fh.write(a + "\n")
hold = os.environ.get("JOIN_HOLD")
while hold and os.path.exists(hold):
    import time
    time.sleep(0.02)  # wait-ok: an event wait on a file the test removes (release_bg)
sys.exit(int(os.environ.get("JOIN_EXIT", "0")))
STUB
  printf '#!/usr/bin/env bash\necho "stub-agent argv: $*"\n' >"$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude"
  chmod +x "$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude"
  ln -s "$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude" "$H/bin/claude"
  ln -s "$ENGINE" "$H/bin/asb"
  ln -s "$ENGINE" "$H/bin/agent-sandbox"
  # asb's Python environment, as install.sh leaves it, pointing at the development Python
  python_env_in "$H/home"
  export H STUB_AGENT_DIR
}

# strict_stubs -- what a launch under `strict` starts, on PATH: a pasta that runs its command, as pasta does, its words
# in $H/pasta_argv, one a line, and the names of its environment in $H/pasta_env, where the program inside (agent_sandbox/launch/strict.py) reads the routes in $H/routes
# for the kernel's: a gateway, 10.9.9.1; and an nft that leaves the rules it is given in $H/nft.rules, and fails while
# $H/nft-fails is there. pasta's --help has --hostname and --host-lo-to-ns-lo where PASTA_HELP_2026 is set, as a passt of 2026, and goes on
# in later writes where PASTA_HELP_MORE is: 4 MiB, more than a pipe holds, so that a reader that stops at the match has
# always gone before the last one.
strict_stubs() {
  cat >"$H/bin/pasta" <<'S'
#!/usr/bin/env bash
set +x
if [ "${1:-}" = --help ]; then
  echo "Usage: pasta [OPTION]... [COMMAND] [ARGS]..."
  [ -n "${PASTA_HELP_2026:-}" ] && printf '%s\n' "  -H, --hostname NAME 	Hostname to configure client with" "  --host-lo-to-ns-lo	Translate host-loopback forwards to"
  [ -n "${PASTA_HELP_MORE:-}" ] && printf '%065536d\n' {1..64}
  exit 0
fi
printf '%s\n' "$@" >"${0%/*}/../pasta_argv"
tr '\0' '\n' <"/proc/$$/environ" | cut -d= -f1 >"${0%/*}/../pasta_env"
while [ "$#" -gt 0 ] && [ "$1" != -- ]; do shift; done
shift
words=()
for a in "$@"; do
  [[ "$a" != */launch/strict.py ]] || words+=("${0%/*}/strict-here.py")
  words+=("$a")
done
exec "${words[@]}"
S
  cat >"$H/bin/strict-here.py" <<'S'
import importlib.util
import os
import sys

spec = importlib.util.spec_from_file_location("strict", sys.argv[1])
strict = importlib.util.module_from_spec(spec)
spec.loader.exec_module(strict)
strict.ROUTES = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/routes"
strict.main(sys.argv[2:])
S
  printf 'Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\neth0\t00000000\t0109090A\t0003\t0\t0\t100\t00000000\t0\t0\t0\n' >"$H/routes"
  printf '#!/usr/bin/env bash\nset +x\ncat >"%s/nft.rules"\n[ ! -e "%s/nft-fails" ]\n' "$H" "$H" >"$H/bin/nft"
  chmod +x "$H/bin/pasta" "$H/bin/nft"
}

# without PROGRAM -- LACKS is a PATH with the harness's programs and the system's, but for this one
without() {
  mkdir -p "$H/sys"
  ln -s /usr/bin/* "$H/sys/"
  rm -f "$H/sys/$1" "$H/bin/$1"
  # shellcheck disable=SC2034 # read by the suites
  LACKS="PATH=$H/bin:$H/sys"
}

# install_stub_as NAME -- the harness's installed stub agent installed for profile NAME
# too (a copy of claude's, whose command it shares): <state>/NAME/install/2.1.300/claude.
install_stub_as() {
  mkdir -p "$H/home/.local/state/agent-sandbox/$1"
  cp -a "${STUB_AGENT_DIR%/*}" "$H/home/.local/state/agent-sandbox/$1/install"
}

# plain_profiles -- $H/profiles: the claude profile, and `plain`, a profile with no
# install recipe, whose agent a name finds on PATH (#6): `plain` in $H/bin, a copy of
# the stub agent, PLAIN_BIN. For the tests of PATH resolution, which claude, whose agent
# asb installs, no longer does. Launch with AGENT_SANDBOX_PROFILE_DIR="$H/profiles".
plain_profiles() {
  mkdir -p "$H/profiles/plain"
  ln -sfn "$REPO_ROOT/profiles/claude" "$H/profiles/claude"
  printf 'profile_command=plain\n' >"$H/profiles/plain/profile.sh"
  PLAIN_BIN="$H/bin/plain"
  cp "$STUB_AGENT_DIR/claude" "$PLAIN_BIN"
}

# run_engine [VAR=value ...] -- CMD ARGS...
# Runs CMD (asb | agent-sandbox | a path) from $H/proj with a clean
# environment plus the given variables, the stub bwrap first on PATH, and the
# argv recorded in $H/argv. Uses bats' `run`, so $status and $output are set.
# The test's own TZ, when set, is passed on, so a time the engine shows the user is
# in the zone the test computes it in (a VAR given here still wins). The user's rule:
# TZ=UTC only for a time that never reaches a user; a shown time is tested in local
# time, the way the user sees it, and a run under any TZ shows it.
# RUN_EXPECT=N (`RUN_EXPECT=127 run_engine -- ...`) hands bats `run -N`: the test
# expects that exit code, and bats stops warning BW01 for a 127.
run_engine() {
  local -a envs=() expect=()
  [[ -n "${RUN_EXPECT:-}" ]] && expect=("-$RUN_EXPECT")
  while [[ $# -gt 0 && "$1" != "--" ]]; do
    envs+=("$1")
    shift
  done
  [[ "${1:-}" == "--" ]] && shift
  local cmd=$1
  shift
  [[ "$cmd" == */* ]] || cmd="$H/bin/$cmd"
  : >"$H/argv"
  : >"$H/join"
  pushd "${RUN_CWD:-$H/proj}" >/dev/null || return 1
  engine_cmd "$cmd" # traced under coverage
  # seccomp is ON by default in the engine. The harness points its filter
  # directory at an empty one rather than forcing AGENT_SANDBOX_SECCOMP=off:
  # setting the knob would override the .agent-sandbox value that the dot-file
  # tests exist to check. With no filter present the engine warns and runs on,
  # so every other suite sees the argv it saw before, plus that warning.
  run "${expect[@]}" env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm LANG=C.UTF-8 \
    BWRAP_DUMP="$H/argv" JOIN_DUMP="$H/join" AGENT_SANDBOX_JOIN="$H/bin/join-stub.py" AGENT_SANDBOX_KEEPER_GRACE=0 \
    AGENT_SANDBOX_SESSION_BASE="$H/base" AGENT_SANDBOX_SECCOMP_DIR="$H/no-such-seccomp" \
    AGENT_SANDBOX_PRESET="${TEST_PRESET-shared}" AGENT_SANDBOX_VERBOSE=on ${TZ+"TZ=$TZ"} "${envs[@]}" "${ENGINE_CMD[@]}" "$@"
  popd >/dev/null || return 1
  mapfile -t ARGV <"$H/argv"
  # What was joined into the keeper: JOIN is the join's whole argv, JOINV the command
  # after its `--` (what bwrap's argv used to end with).
  mapfile -t JOIN <"$H/join"
  # shellcheck disable=SC2034 # JOINB is read by the suites
  JOINV=() JOINB=()
  local _i
  for ((_i = 0; _i < ${#JOIN[@]}; _i++)); do
    [[ "${JOIN[_i]}" == -- ]] && {
      JOINV=("${JOIN[@]:_i+1}")
      break
    }
  done
  # The briefing's own arguments come first, before the agent's (a subcommand refuses
  # them after it): JOINB holds them, and JOINV is the agent and its own arguments, as
  # typed -- what every test that is not about the briefing means by it.
  if [[ "${JOINV[1]:-}" == --settings && "${JOINV[2]:-}" == /run/agent-sandbox/*settings.json ]]; then
    # shellcheck disable=SC2034 # read by the suites
    JOINB=("${JOINV[@]:1:2}")
    JOINV=("${JOINV[0]}" "${JOINV[@]:3}")
    # the /start command's directory, for a role with a [briefing] start (claude)
    if [[ "${JOINV[1]:-}" == --add-dir && "${JOINV[2]:-}" == /run/agent-sandbox* ]]; then
      JOINB+=("${JOINV[@]:1:2}")
      JOINV=("${JOINV[0]}" "${JOINV[@]:3}")
    fi
  fi
}

# effort_hook_profiles -- a profile directory whose claude profile records each call of
# its profile_effort_args, the level one line per call, in $H/effort.calls, and of its
# profile_auto_compact_args, the value, in $H/auto-compact.calls, then does what the
# claude profile does. A launch takes it with "$PE" before its `--`; a test empties the
# record before the invocation it counts (effort_calls, auto_compact_calls).
effort_hook_profiles() {
  mkdir -p "$H/profiles-e"
  cp -r "$REPO_ROOT/profiles/claude" "$H/profiles-e/claude"
  cat >>"$H/profiles-e/claude/profile.sh" <<HOOK
eval "_t_\$(declare -f profile_effort_args)"
profile_effort_args() { printf '%s\\n' "\$*" >>"$H/effort.calls"; _t_profile_effort_args "\$@"; }
eval "_t_\$(declare -f profile_auto_compact_args)"
profile_auto_compact_args() { printf '%s\\n' "\$*" >>"$H/auto-compact.calls"; _t_profile_auto_compact_args "\$@"; }
HOOK
  # shellcheck disable=SC2034 # read by the suites
  PE="AGENT_SANDBOX_PROFILE_DIR=$H/profiles-e"
  : >"$H/effort.calls"
  : >"$H/auto-compact.calls"
}

# auto_compact_calls -- the values profile_auto_compact_args was called with since the
# record was emptied, space-separated, and empties it.
auto_compact_calls() {
  paste -sd' ' "$H/auto-compact.calls"
  : >"$H/auto-compact.calls"
}

# effort_calls -- the levels profile_effort_args was called with since the record was
# emptied, space-separated, and empties it.
effort_calls() {
  paste -sd' ' "$H/effort.calls"
  : >"$H/effort.calls"
}

# trust_racing CMD... -- `--trust` in $PROJ (else $H/proj), run in the background with its answers through
# a FIFO; once it asks, CMD runs (in this shell), then a yes goes in (and a no, for a
# git-ignore offer). Sets $output and $status as `run` does.
trust_racing() {
  local dir="${PROJ:-$H/proj}"
  engine_cmd
  mkfifo "$H/answers"
  (
    cd "$dir" || exit 99
    rc=0
    env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester AGENT_SANDBOX_SESSION_BASE="$H/base" \
      "${ENGINE_CMD[@]}" --profile claude --trust <"$H/answers" >"$H/trust.out" 2>&1 || rc=$?
    echo "$rc" >"$H/trust.rc"
  ) &
  local ans
  exec {ans}>"$H/answers"
  wait_until grep -q 'approve this .agent-sandbox' "$H/trust.out"
  "$@"
  printf 'y\nn\n' >&"$ans"
  exec {ans}>&-
  wait_until test -s "$H/trust.rc"
  # shellcheck disable=SC2034 # read by the suites, as run's
  output="$(cat "$H/trust.out")" status="$(cat "$H/trust.rc")"
}

# run_review [DIR [FLAG...]] -- the dot-file review of DIR ($PROJ, else $H/proj), as `--trust`
# runs it, answered no: sets $output to what it says before the question. Records
# nothing. What follows from the file's text alone is said here, not at a launch. FLAGs
# follow --trust (--all: the whole review, #491).
run_review() {
  local dir="${1:-${PROJ:-$H/proj}}"
  (($# == 0)) || shift
  engine_cmd
  run bash -c 'n="$4"; cd "$1" && printf "n\n" | env -i HOME="$2" PATH="$3" "${@:5:n}" --trust "${@:5+n}" 2>&1' _ \
    "$dir" "$H/home" "$H/bin:/usr/bin:/bin" "${#ENGINE_CMD[@]}" "${ENGINE_CMD[@]}" "$@"
}

# run_engine_tty ANSWERS [VAR=value ...] -- CMD ARGS... -- run_engine, but at a terminal:
# the engine's stdin and stderr are a pty (script(1)), and ANSWERS (printf %b) is what is
# typed into it. For the reviews a launch runs only when someone can answer (#143).
run_engine_tty() {
  local answers="$1"
  shift
  local -a envs=()
  while [[ $# -gt 0 && "$1" != "--" ]]; do
    envs+=("$1")
    shift
  done
  [[ "${1:-}" == "--" ]] && shift
  local cmd=$1
  shift
  [[ "$cmd" == */* ]] || cmd="$H/bin/$cmd"
  : >"$H/argv"
  : >"$H/join"
  engine_cmd "$cmd"
  local -a line=(env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm LANG=C.UTF-8
    BWRAP_DUMP="$H/argv" JOIN_DUMP="$H/join" AGENT_SANDBOX_JOIN="$H/bin/join-stub.py" AGENT_SANDBOX_KEEPER_GRACE=0
    AGENT_SANDBOX_SESSION_BASE="$H/base" AGENT_SANDBOX_SECCOMP_DIR="$H/no-such-seccomp"
    AGENT_SANDBOX_PRESET="${TEST_PRESET-shared}" AGENT_SANDBOX_VERBOSE=on "${envs[@]}" "${ENGINE_CMD[@]}" "$@")
  printf 'cd %q && exec' "${RUN_CWD:-$H/proj}" >"$H/tty.sh"
  printf ' %q' "${line[@]}" >>"$H/tty.sh"
  run bash -c 'printf "%b" "$1" | script -qec "bash $2" /dev/null' _ "$answers" "$H/tty.sh"
  mapfile -t ARGV <"$H/argv"
}

# engine_bg [VAR=value ...] -- CMD ARGS... -- start the engine in the background as
# run_engine would, joined into its keeper and HELD there until release_bg, so that a
# test can act while a role is running. Returns once the join is on the record; sets
# BG_PID. Its argv goes to $H/argv.bg, its join to $H/join.bg, its output to $H/bg.out.
engine_bg() {
  local -a envs=()
  while [[ $# -gt 0 && "$1" != "--" ]]; do
    envs+=("$1")
    shift
  done
  [[ "${1:-}" == "--" ]] && shift
  local cmd=$1
  shift
  [[ "$cmd" == */* ]] || cmd="$H/bin/$cmd"
  : >"$H/hold"
  rm -f "$H/join.bg"
  engine_cmd "$cmd"
  (
    cd "${RUN_CWD:-$H/proj}" || exit 1
    exec env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm LANG=C.UTF-8 \
      BWRAP_DUMP="$H/argv.bg" JOIN_DUMP="$H/join.bg" JOIN_HOLD="$H/hold" AGENT_SANDBOX_JOIN="$H/bin/join-stub.py" \
      AGENT_SANDBOX_KEEPER_GRACE=0 AGENT_SANDBOX_SESSION_BASE="$H/base" AGENT_SANDBOX_SECCOMP_DIR="$H/no-such-seccomp" \
      AGENT_SANDBOX_PRESET="${TEST_PRESET-shared}" AGENT_SANDBOX_VERBOSE=on ${TZ+"TZ=$TZ"} "${envs[@]}" "${ENGINE_CMD[@]}" "$@"
  ) </dev/null >"$H/bg.out" 2>&1 3>&- &
  # shellcheck disable=SC2031 # the line above's: the subshell's own is another, in the engine it follows
  BG_PID=$!
  # the join on the record, or the launch's end before it
  wait_until -m "the background launch joined, or ended" _engine_bg_settled && [[ -s "$H/join.bg" ]] && return 0
  echo "engine_bg: the background launch did not join:" >&2
  cat "$H/bg.out" >&2
  return 1
}

# _engine_bg_settled -- engine_bg's launch has joined, or has ended without
_engine_bg_settled() { [[ -s "$H/join.bg" ]] || ! kill -0 "$BG_PID" 2>/dev/null; }

# release_bg -- let the engine_bg launch's join end, and wait for it; sets BG_STATUS.
# shellcheck disable=SC2034 # BG_STATUS is for the suites
release_bg() {
  rm -f "$H/hold"
  BG_STATUS=0
  wait "$BG_PID" || BG_STATUS=$?
}

# EVERY RUN IS VERBOSE: the suites assert on the routine status lines (the session
# allowlist, what the dot-file applied), which a launch prints only with --verbose. A
# test of the quiet default passes AGENT_SANDBOX_VERBOSE= (empty: the default).
#
# WHY EVERY RUN PINS A PRESET. The engine's default preset puts the declared
# channels at `copy-on-write`, so without this every launch in every suite would be
# measuring the sandbox with overlays layered over its state. The suites that are not about
# connections should see what they always saw, which is `shared`; the ones that
# are set TEST_PRESET or pass the knob themselves. A test that wants the engine's
# real default must say so, which is the right way round: a default that changes
# should not silently change what every other test is measuring.
#
# `${TEST_PRESET-shared}` and not `:-`: a test that sets TEST_PRESET to the EMPTY
# string is asking for the engine's own default, and `:-` would have quietly
# handed it `shared` instead -- so the two tests that exist to pin that default
# would have been testing the pin.

# `run ! cmd` is how this suite asserts that a command fails. A bare `! cmd`
# cannot: bash suppresses errexit -- and the ERR trap bats fails on -- for a
# negated command, so a test body of `! true` is reported ok (measured, bats
# 1.14.0; ShellCheck reports it as SC2314). `run !` needs bats 1.5.0, and
# declaring that here, in the helper every suite loads, is what makes bats
# honour the `!` flag instead of warning BW02 and running `!` as a command. 1.11.0 is
# for bats_test_function, which the shared suites register their tests with
# (tests/helpers/adapters.bash declares it too, at the top level where they do).
# Mind that `run` replaces $status and $output: check a message BEFORE the
# `run !` line that follows it, not after.
bats_require_minimum_version 1.11.0

# test_proxy_port: the proxy's port the engine under test resolves (#335).
load "$REPO_ROOT/tests/helpers/proxy-port"

# True if the tokens appear consecutively in ARGV.
argv_has() {
  local -a want=("$@")
  local i j n=${#want[@]}
  for ((i = 0; i + n <= ${#ARGV[@]}; i++)); do
    for ((j = 0; j < n; j++)); do
      [[ "${ARGV[i + j]}" == "${want[j]}" ]] || break
    done
    ((j == n)) && return 0
  done
  return 1
}

# True if the tokens appear consecutively in JOINV, the command joined into the keeper.
join_has() {
  local -a want=("$@")
  local i j n=${#want[@]}
  for ((i = 0; i + n <= ${#JOINV[@]}; i++)); do
    for ((j = 0; j < n; j++)); do
      [[ "${JOINV[i + j]}" == "${want[j]}" ]] || break
    done
    ((j == n)) && return 0
  done
  return 1
}

# setenv_last NAME, setenv_count NAME -- the value that bwrap gives NAME, the last of its --setenv pairs in ARGV, "" for none;
# and how many there are
setenv_last() {
  local i v=""
  for ((i = 0; i + 2 < ${#ARGV[@]}; i++)); do [[ "${ARGV[i]}" == --setenv && "${ARGV[i + 1]}" == "$1" ]] && v="${ARGV[i + 2]}"; done
  printf '%s' "$v"
}
setenv_count() {
  local i n=0
  for ((i = 0; i + 2 < ${#ARGV[@]}; i++)); do [[ "${ARGV[i]}" == --setenv && "${ARGV[i + 1]}" == "$1" ]] && n=$((n + 1)); done
  printf '%s' "$n"
}

# mount_index PLACE -- where in ARGV the last mount at PLACE stands; fail if there is none
mount_index() {
  local i at=""
  for ((i = 0; i + 1 < ${#ARGV[@]}; i++)); do
    case "${ARGV[i]}" in
      --bind | --ro-bind | --dev-bind) [[ "${ARGV[i + 2]:-}" == "$1" ]] && at=$i ;;
      --tmpfs | --proc | --dev) [[ "${ARGV[i + 1]}" == "$1" ]] && at=$i ;;
      --overlay-src) [[ "${ARGV[i + 5]:-}" == "$1" ]] && at=$i ;;
    esac
  done
  printf '%s' "$at"
  [[ -n "$at" ]]
}

# mount_at PLACE -- what the last mount at PLACE gives: its option, and where its source leads; fail if there is none
mount_at() {
  local i
  i="$(mount_index "$1")" || return 1
  case "${ARGV[i]}" in
    *bind*) printf '%s %s' "${ARGV[i]}" "$(readlink -m -- "${ARGV[i + 1]}")" ;;
    *) printf '%s' "${ARGV[i]}" ;;
  esac
}

# Print the value of `--setenv NAME` in ARGV; fail if absent.
setenv_value() {
  local i
  for ((i = 0; i + 2 < ${#ARGV[@]}; i++)); do
    if [[ "${ARGV[i]}" == "--setenv" && "${ARGV[i + 1]}" == "$1" ]]; then
      printf '%s' "${ARGV[i + 2]}"
      return 0
    fi
  done
  return 1
}

# bound_over DIR... -- the sources of $H/argv's binds that are one of DIR, inside one, or a
# directory that holds one, one per line: what would put DIR inside the sandbox
bound_over() {
  local -a a
  local i src d
  mapfile -t a <"$H/argv"
  for ((i = 0; i + 1 < ${#a[@]}; i++)); do
    case "${a[i]}" in
      --bind | --bind-try | --dev-bind | --dev-bind-try | --ro-bind | --ro-bind-try | --overlay-src) ;;
      *) continue ;;
    esac
    src="${a[i + 1]%/}/"
    for d in "$@"; do
      [[ "$d/" == "$src"* || "$src" == "$d/"* ]] && printf '%s\n' "${a[i + 1]}"
    done
  done
  return 0
}

# 0-based index of the first occurrence of a token (for ordering assertions).
argv_index() {
  local i
  for ((i = 0; i < ${#ARGV[@]}; i++)); do
    [[ "${ARGV[i]}" == "$1" ]] && {
      printf '%s' "$i"
      return 0
    }
  done
  return 1
}

# project_env_dir PROJECT -- the project's directory under agent-sandbox's conda root's
# envs/, as agent_sandbox/core/conda.py names it: its basename made safe and cut to
# 32 characters, a -, and the first 12 hex digits of the SHA-256 of its path.
project_env_dir() {
  local b
  b="$(printf '%s' "${1##*/}" | tr -c 'A-Za-z0-9._-' '-')"
  printf '%s-%s' "${b:0:32}" "$(printf '%s' "$1" | sha256sum | cut -c1-12)"
}

# A short session base: unix socket paths are limited to ~108 bytes and
# BATS_TEST_TMPDIR can be long. Sets SHORT_BASE; remove it in teardown.
make_short_base() {
  SHORT_BASE="$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/as-test.XXXXXX")"
  export SHORT_BASE
}

# Write a self-signed CA certificate (PEM) to $1, for CA-bundle tests.
make_fake_ca() {
  openssl req -x509 -newkey ed25519 -nodes -subj '/CN=agent-sandbox test CA' \
    -keyout "$1.key" -out "$1" -days 1 >/dev/null 2>&1
}

# bash52 -- set BASH52 to a bash 5.2, for a test of what bash 5.2 does to a signal
# handler (#423): AGENT_SANDBOX_TEST_BASH52, or else the system's bash (/usr/bin/bash) when
# it is a 5.2 (ubuntu-24.04's 5.2.21). Skips the test, saying why, when it is not.
bash52() {
  local b="${AGENT_SANDBOX_TEST_BASH52:-/usr/bin/bash}" v
  # shellcheck disable=SC2016 # the version is the other bash's
  v="$("$b" -c 'echo "${BASH_VERSINFO[0]}.${BASH_VERSINFO[1]}"' 2>/dev/null)" || v=""
  [[ "$v" == 5.2 ]] || skip "needs a bash 5.2 (#423): $b is ${v:-not a bash}; set AGENT_SANDBOX_TEST_BASH52 to one"
  # shellcheck disable=SC2034 # BASH52 is for the suites
  BASH52="$b"
}

# make_ssh_stubs -- an ssh toolchain that lets the ssh broker run without a real agent or
# a trusted key: `ssh -G` resolves any spec (user@host pins the user; else it is yours,
# which the engine does not pin), every host key is "found", ~/.ssh/id_ed25519 is the
# key picked, the agent only creates its socket path, and ssh-add appends its arguments,
# one per line, to $H/ssh-add.log: the broker's destination constraints are its `-h`s.
make_ssh_stubs() {
  cat >"$H/bin/ssh" <<'X'
#!/usr/bin/env bash
set +x
[[ "$1" == -G ]] || exit 0
s="${2:-h}" u="$(id -un)"
[[ "$s" == *@* ]] && u="${s%@*}" s="${s#*@}"
printf 'hostname %s\nuser %s\nport 22\nidentityfile ~/.ssh/id_ed25519\n' "$s" "$u"
X
  printf '#!/usr/bin/env bash\nexit 0\n' >"$H/bin/ssh-keygen"
  printf '#!/usr/bin/env bash\nset +x\nprintf "%%s\\n" "$@" >>"%s/ssh-add.log"\n' "$H" >"$H/bin/ssh-add"
  cat >"$H/bin/ssh-agent" <<'X'
#!/usr/bin/env bash
set +x
sock=""; while [[ $# -gt 0 ]]; do [[ "$1" == -a ]] && sock="$2"; shift; done
: >"$sock" 2>/dev/null
echo "SSH_AGENT_PID=99999; export SSH_AGENT_PID;"
X
  chmod +x "$H/bin/ssh" "$H/bin/ssh-keygen" "$H/bin/ssh-add" "$H/bin/ssh-agent"
  mkdir -p "$H/home/.ssh"
  : >"$H/home/.ssh/known_hosts"
  : >"$H/home/.ssh/id_ed25519"
  : >"$H/ssh-add.log"
}
