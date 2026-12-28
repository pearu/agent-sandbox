#!/usr/bin/env bats
# The keeper (#121), under the REAL bwrap: one launch per role, and every app joins it.
#
# The unit suite plays the keeper with a stub bwrap and a stub join, so it pins what
# the engine asks for; this proves that what it asks for is what happens -- that a
# second invocation of a running role is a process INSIDE the first one's launch, as
# its equal, and that the launch ends when the last of them does. The acceptance of
# #121 is the list of @tests below.
#
# A held join is an `--exec` that writes a marker in the project (bound read-write)
# and then waits for a release file there. Per-join behaviour is given on the
# command line, never in the environment: a join's environment is the KEEPER's,
# except the terminal's variables, which is one of the things tested here.
# shellcheck disable=SC2016 # the --exec scripts expand inside the sandbox, not here

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  command -v python3 >/dev/null || skip "python3 not installed"
  command -v flock >/dev/null || skip "flock not installed (util-linux)"
  make_integration <<'PROBE'
#!/usr/bin/env bash
exit 0
PROBE
  SB="$IHOME/.local/state/agent-sandbox/probe/$(state_slug "$(cd "$IWORK" && pwd -P)")/default"
  printf 'YOURS\n' >"$IHOME/.probe/docs/a.md"
  BASE=(AGENT_SANDBOX_NET=none XDG_STATE_HOME="$IHOME/.local/state")
  # The keeper's grace in the grace tests, scaled: a counted fallback. Those tests are
  # about the grace's own end (the keeper ends on its own; a join is counted again at
  # its end), so it has to run out, and a second launch has to join before it does:
  # nothing but time orders that join before the grace's end. kcov's start-up outlasts
  # 2 s; coverage's factor covers it.
  G="$(scaled 2)"
  BGS=()
}

teardown() {
  local p f spid
  : >"$IWORK/release.all" 2>/dev/null
  # What a test found left behind after its supervisor was killed (a failing run): pasta
  # first, which nothing else here can end.
  for p in ${KILLS[@]+"${KILLS[@]}"}; do kill -KILL "$p" 2>/dev/null; done
  for p in ${BGS[@]+"${BGS[@]}"}; do kill "$p" 2>/dev/null; done
  # Only keepers this test started, by the supervisor pid their record names.
  for f in "$IHOME"/.local/state/agent-sandbox/probe/*/*/keeper/id; do
    [[ -r "$f" ]] || continue
    read -r spid _ <"$f" 2>/dev/null && [[ -n "$spid" ]] && kill "$spid" 2>/dev/null
  done
  return 0
}

# hold NAME -- a command line that marks NAME as joined, then waits to be released.
hold() {
  printf 'touch %s.in; until [ -e release.%s ] || [ -e release.all ]; do sleep 0.05; done' "$1" "$1" # wait-ok: a process that only has to live
}

# bg_sandboxed NAME [VAR=value ...] -- engine args: start a launch in the background
# and return once NAME's command is inside (the marker exists). Sets BG_PID.
bg_sandboxed() {
  local name="$1"
  shift
  local -a envs=()
  while [[ $# -gt 0 && "$1" != "--" ]]; do
    envs+=("$1")
    shift
  done
  [[ "${1:-}" == "--" ]] && shift
  engine_cmd
  (cd "$IWORK" && exec env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" TERM=xterm \
    AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" \
    AGENT_SANDBOX_SESSION_BASE="$I/base" AGENT_SANDBOX_KEEPER_GRACE="${KEEPER_GRACE:-0}" \
    AGENT_SANDBOX_PRESET="${TEST_PRESET-shared}" \
    ${AGENT_SANDBOX_PROXY_PORT:+AGENT_SANDBOX_PROXY_PORT="$AGENT_SANDBOX_PROXY_PORT"} \
    "${envs[@]}" "${ENGINE_CMD[@]}" "$@") \
    </dev/null >"$I/$name.out" 2>&1 3>&- &
  BG_PID=$!
  BGS+=("$BG_PID")
  wait_until -m "$name joined, or its launch ended" bg_settled "$name" && [[ -e "$IWORK/$name.in" ]] && return 0
  echo "bg_sandboxed $name: did not join:" >&2
  cat "$I/$name.out" >&2
  return 1
}

# bg_settled NAME -- NAME's command is inside (its marker), or bg_sandboxed's launch has ended
bg_settled() { [[ -e "$IWORK/$1.in" ]] || ! kill -0 "$BG_PID" 2>/dev/null; }

release() { : >"$IWORK/release.$1"; }

keeper_payload() {
  local t
  read -r _ _ t _ <"$SB/keeper/id" && printf '%s' "$t"
}

# child_of PID pasta|tie -- PID's child that is strict's pasta (by its name, pasta or
# pasta.avx2), or the keeper's watcher (the fourth word of its command line is
# agent-sandbox-tie, _as_keeper_tie)
child_of() {
  local f c n
  local -a k a
  for f in /proc/"$1"/task/*/children; do
    k=()
    { read -r -a k <"$f"; } 2>/dev/null || :
    for c in ${k[@]+"${k[@]}"}; do
      if [[ "$2" == pasta ]]; then
        n=""
        { read -r n <"/proc/$c/comm"; } 2>/dev/null || :
        [[ "$n" == pasta || "$n" == pasta.avx2 ]] && printf '%s\n' "$c" && return 0
      else
        a=()
        { mapfile -d '' -t a <"/proc/$c/cmdline"; } 2>/dev/null || :
        [[ "${a[3]:-}" == agent-sandbox-tie ]] && printf '%s\n' "$c" && return 0
      fi
    done
  done
  return 1
}

# live PID -- PID runs (a zombie does not)
live() {
  local st
  { read -r st <"/proc/$1/stat"; } 2>/dev/null || return 1
  st="${st##*) }"
  [[ "${st:0:1}" != Z ]]
}

# subtree PID -- PID and all its descendants, one "pid start comm" per line (R1's T11 probe)
subtree() {
  local -a todo=("$1") k
  local p f c st n
  while ((${#todo[@]})); do
    p=${todo[0]}
    todo=("${todo[@]:1}")
    st=""
    { read -r st <"/proc/$p/stat"; } 2>/dev/null || continue
    n=""
    { read -r n <"/proc/$p/comm"; } 2>/dev/null || :
    st="${st##*) }"
    read -r -a k <<<"$st"
    printf '%s %s %s\n' "$p" "${k[19]}" "$n"
    for f in /proc/"$p"/task/*/children; do
      k=()
      { read -r -a k <"$f"; } 2>/dev/null || :
      for c in ${k[@]+"${k[@]}"}; do todo+=("$c"); done
    done
  done
}

# alive_of "pid start comm"... -- those still the same process (same start time), not zombies
alive_of() {
  local l p s c st
  local -a f
  for l in "$@"; do
    read -r p s c <<<"$l"
    { read -r st <"/proc/$p/stat"; } 2>/dev/null || continue
    st="${st##*) }"
    read -r -a f <<<"$st"
    [[ "${f[19]}" == "$s" && "${f[0]}" != Z ]] && printf '%s\n' "$l"
  done
  return 0
}

# none_left_in SECS LINE... -- every process listed (subtree's lines) ends within SECS
none_left_in() {
  local secs=$1
  shift
  wait_until -t "$secs" -m "still running after ${secs} s" none_alive "$@"
}

# none_alive LINE... -- none of the processes listed (subtree's lines) is alive; else
# say which are
none_alive() {
  local still
  still="$(alive_of "$@")"
  [[ -z "$still" ]] && return 0
  printf '%s\n' "$still"
  return 1
}

# join_stores_are N -- the role has N join-scoped stores (@join/j*)
join_stores_are() { [ "$(compgen -G "$SB/@join/j*" | wc -l)" -eq "$1" ]; }

# bg_ended -- bg_sandboxed's launch has ended
bg_ended() { ! kill -0 "$BG_PID" 2>/dev/null; }

# ns_empty NS -- no live process (a zombie is not) is in the pid namespace NS (its
# readlink, pid:[N]); else the caller's array `left` names each, "PID(COMM, ppid PPID)"
ns_empty() {
  local q c st pp
  local -a f
  left=()
  for q in /proc/[0-9]*; do
    [[ "$(readlink "$q/ns/pid" 2>/dev/null)" == "$1" ]] || continue
    st=""
    { read -r st <"$q/stat"; } 2>/dev/null || continue
    st="${st##*) }"
    [[ "${st:0:1}" != Z ]] || continue
    c="" pp=""
    { read -r c <"$q/comm"; } 2>/dev/null || :
    read -r -a f <<<"$st"
    pp="${f[1]:-?}"
    left+=("${q#/proc/}($c, ppid $pp)")
  done
  ((${#left[@]} == 0))
}

# strict_here -- can this host run a strict launch (pasta and nft)?
strict_here() { { command -v pasta && { command -v nft || [ -x /usr/sbin/nft ]; }; } >/dev/null 2>&1; }

# killed_supervisor MODE -- a launch in MODE held by its join, with a long grace; its
# supervisor killed with -9. Sets WATCH to what has to end with it: the payload, and under
# strict pasta and the keeper's watcher; under strict TREE too, pasta's whole subtree
# taken just before the kill (subtree's lines); KILLS, for teardown.
killed_supervisor() {
  local mode="$1" spid p w
  KEEPER_GRACE=600 bg_sandboxed "k$mode" AGENT_SANDBOX_NET="$mode" XDG_STATE_HOME="$IHOME/.local/state" -- --profile probe --exec sh -c "$(hold "k$mode")" # wait-ok: a margin, never waited out; the test ends the keeper itself
  WATCH=("$(keeper_payload)")
  read -r spid _ <"$SB/keeper/id"
  TREE=()
  if [[ "$mode" == strict ]]; then
    p="$(child_of "$spid" pasta)"
    WATCH=("$p" "${WATCH[@]}")
    # the watcher is found by its argv, there once setpriv has exec'd its bash
    wait_until -m "the strict keeper's watcher" child_of "$spid" tie
    w="$(child_of "$spid" tie)" && WATCH+=("$w")
    mapfile -t TREE < <(subtree "$p")
  fi
  KILLS=("${WATCH[@]}")
  live "${WATCH[0]}"
  kill -KILL "$spid"
}

# gone_in_5 PID... -- every PID ends within 5 s; otherwise say which did not
gone_in_5() {
  wait_until -t 5 -m "still running 5 s after the supervisor's -9" none_live "$@"
}

# none_live PID... -- none of PIDs is live; else say which are
none_live() {
  local p still="" n
  for p in "$@"; do
    live "$p" || continue
    n=""
    { read -r n <"/proc/$p/comm"; } 2>/dev/null || : # it may end meanwhile
    still+=" $p ($n)"
  done
  [[ -z "$still" ]] && return 0
  printf 'still running:%s\n' "$still"
  return 1
}

wait_gone() { # wait_gone PID -- the process has ended
  wait_until -m "process $1 has not ended" test ! -d "/proc/$1"
}

# keeper_said DECISION -- the keeper's supervisor has said DECISION in its log, whatever
# ended its wait before it ("agent-sandbox: keeper: DECISION (WHY)")
# (a line that begins so: under kcov the supervisor's trace, in the same log, holds the text)
keeper_said() { awk -v p="agent-sandbox: keeper: $1 (" 'index($0, p) == 1 {f = 1} END {exit !f}' "$SB/keeper.log"; }

# listed STATE -- --list says STATE of the role, and that it runs or not as the keeper's own rule has it
listed() {
  local by_rule=stopped
  # shellcheck disable=SC2016 # the inner shell's own arguments
  if bash -c 'source "$1"; _as_keeper_live "$2"' _ "$ENGINE" "$SB"; then by_rule=running; fi
  run_sandboxed "${BASE[@]}" -- --list
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  default   $1   created "* && "${1%% *}" == "$by_rule" ]] || {
    printf 'want %s, by the rule %s:\n%s\n' "$1" "$by_rule" "$output"
    return 1
  }
}

@test "two launches of one role at once are ONE launch: one mount namespace, one overlay" {
  bg_sandboxed a "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- \
    --profile probe --exec sh -c "readlink /proc/self/ns/mnt >a.ns; awk -v m=\"\$HOME/.probe/docs\" '\$5 == m {print \$3}' /proc/self/mountinfo >a.dev; $(hold a)"
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- \
    --profile probe --exec sh -c "readlink /proc/self/ns/mnt >b.ns; awk -v m=\"\$HOME/.probe/docs\" '\$5 == m {print \$3}' /proc/self/mountinfo >b.dev"
  [ "$status" -eq 0 ]
  [ -s "$IWORK/a.dev" ]
  [ "$(cat "$IWORK/a.ns")" = "$(cat "$IWORK/b.ns")" ]
  [ "$(cat "$IWORK/a.dev")" = "$(cat "$IWORK/b.dev")" ]
  # and the payload is inside that same namespace
  [ "$(readlink "/proc/$(keeper_payload)/ns/mnt")" = "$(cat "$IWORK/a.ns")" ]
  release a
}

@test "a joined app is the keeper's equal: mounts, uid/gid, capabilities, no_new_privs, seccomp" {
  # With the real filter, where it can be compiled here: a join has to apply it itself
  # (a seccomp filter does not carry across setns), and equal status lines prove it did.
  local sc="$I/seccomp" have_filter=0
  # GPUs off: with them, /sys is bound, and its cgroup mount's root reads relative to
  # the reading process's cgroup, which a join does not share -- the same mount,
  # printed differently.
  local -a base=("${BASE[@]}" AGENT_SANDBOX_GPU=off)
  mkdir -p "$sc"
  if python3 -c 'import pyseccomp' 2>/dev/null \
    && python3 "$REPO_ROOT/components/seccomp/gen-seccomp.py" "$REPO_ROOT/components/seccomp/moby-default.json" \
      "$(uname -m)" "$sc/$(uname -m).bpf" 2>/dev/null; then
    have_filter=1
    base+=(AGENT_SANDBOX_SECCOMP_DIR="$sc")
  fi
  bg_sandboxed a "${base[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local t
  t="$(keeper_payload)"
  if ((have_filter)); then
    grep -q '^Seccomp:[[:space:]]*2$' "/proc/$t/status"
  fi
  run_sandboxed "${base[@]}" -- --profile probe --exec sh -c 'grep -E "^(Uid|Gid|Cap[A-Za-z]+|NoNewPrivs|Seccomp):" /proc/self/status >status.b; cat /proc/self/mountinfo >mounts.b; readlink /proc/self/ns/pid /proc/self/ns/net /proc/self/ns/uts /proc/self/ns/ipc /proc/self/ns/user >ns.b; unshare -U true 2>/dev/null && echo yes >unshare.b || echo no >unshare.b'
  [ "$status" -eq 0 ]
  diff <(grep -E "^(Uid|Gid|Cap[A-Za-z]+|NoNewPrivs|Seccomp):" "/proc/$t/status") "$IWORK/status.b"
  diff <(awk '{print $4, $5, $6, $9, $10}' "/proc/$t/mountinfo") <(awk '{print $4, $5, $6, $9, $10}' "$IWORK/mounts.b")
  diff <(readlink "/proc/$t/ns/pid" "/proc/$t/ns/net" "/proc/$t/ns/uts" "/proc/$t/ns/ipc" "/proc/$t/ns/user") "$IWORK/ns.b"
  # the filter is what refuses a new user namespace (see the engine's seccomp notes)
  if ((have_filter)); then
    [ "$(cat "$IWORK/unshare.b")" = no ]
  fi
  release a
}

# seccomp_install -- install.sh's seccomp step alone (AGENT_SANDBOX_INSTALL_STEP=seccomp),
# for real, in this test's home, with the proxy environment's python as the test made it
seccomp_install() {
  run env -i HOME="$IHOME" PATH="/usr/bin:/bin" AGENT_SANDBOX_INSTALL_STEP=seccomp "$REPO_ROOT/install.sh"
}

@test "a failed seccomp compile keeps the filter: a join into a running keeper still runs, under it" {
  # A compile that removed the filter cut the running sandbox off from new joins while
  # each join opened the installed file; a join now reads the keeper's own copy (below).
  python3 -c 'import pyseccomp' 2>/dev/null || skip "pyseccomp not installed"
  local st="$IHOME/.local/share/agent-sandbox" bpf
  bpf="$st/seccomp/$(uname -m).bpf"
  mkdir -p "$st/proxy-env/bin"
  printf '#!/bin/sh\nexit 0\n' >"$st/proxy-env/bin/pip"
  # the proxy environment's python: this one, with pyseccomp (installing it does nothing)
  printf '#!/bin/sh\n[ "$1" = -m ] && exit 0\nexec %q "$@"\n' "$(command -v python3)" >"$st/proxy-env/bin/python"
  chmod +x "$st/proxy-env/bin/pip" "$st/proxy-env/bin/python"
  seccomp_install
  [ "$status" -eq 0 ]
  [[ "$output" == *"[ok] compiled $bpf"* ]]
  bg_sandboxed a "${BASE[@]}" AGENT_SANDBOX_SECCOMP=on -- --profile probe --exec sh -c "$(hold a)"
  grep -q '^Seccomp:[[:space:]]*2$' "/proc/$(keeper_payload)/status"
  # now the compile fails, as without pyseccomp
  printf '#!/bin/sh\n[ "$1" = -m ] && exit 0\necho "ModuleNotFoundError: No module named pyseccomp" >&2\nexit 1\n' >"$st/proxy-env/bin/python"
  seccomp_install
  [ "$status" -eq 0 ]
  [[ "$output" == *"The previous one, $bpf of "*", is kept"* ]]
  # and a join still runs its command, under the filter (=on: no filter refuses)
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_SECCOMP=on -- --profile probe --exec sh -c 'grep "^Seccomp:" /proc/self/status >seccomp.b; unshare -U true 2>/dev/null && echo yes >unshare.b || echo no >unshare.b'
  [ "$status" -eq 0 ]
  grep -q '^Seccomp:[[:space:]]*2$' "$IWORK/seccomp.b"
  [ "$(cat "$IWORK/unshare.b")" = no ]
  release a
}

# ran_filtered -- the join just run (filtered_join) ran its command under the filter: its
# Seccomp mode is 2 and a new user namespace is refused
filtered_join=(--profile probe --exec sh -c 'grep "^Seccomp:" /proc/self/status >seccomp.b; unshare -U true 2>/dev/null && echo yes >unshare.b || echo no >unshare.b')
ran_filtered() {
  grep -q '^Seccomp:[[:space:]]*2$' "$IWORK/seccomp.b"
  [ "$(cat "$IWORK/unshare.b")" = no ]
  rm -f "$IWORK/seccomp.b" "$IWORK/unshare.b"
}

@test "a running sandbox keeps the filter it was launched with: with the installed one removed, then replaced, a join runs under it" {
  # The keeper copies the installed filter at its start, and every join reads that copy:
  # no install.sh run, failed or successful, changes what a running sandbox's joins get.
  python3 -c 'import pyseccomp' 2>/dev/null || skip "pyseccomp not importable"
  local sc="$I/seccomp" bpf
  bpf="$sc/$(uname -m).bpf"
  mkdir -p "$sc"
  python3 "$REPO_ROOT/components/seccomp/gen-seccomp.py" "$REPO_ROOT/components/seccomp/moby-default.json" \
    "$(uname -m)" "$bpf"
  cp "$bpf" "$I/launched.bpf"
  local -a base=("${BASE[@]}" AGENT_SANDBOX_SECCOMP=on AGENT_SANDBOX_SECCOMP_DIR="$sc")
  bg_sandboxed a "${base[@]}" -- --profile probe --exec sh -c "$(hold a)"
  grep -q '^Seccomp:[[:space:]]*2$' "/proc/$(keeper_payload)/status"
  # removed, as a failed compile did before T54
  rm -f "$bpf"
  run_sandboxed "${base[@]}" -- "${filtered_join[@]}"
  [ "$status" -eq 0 ]
  ran_filtered
  # replaced, by bytes no kernel takes as a filter
  printf 'not-a-filter' >"$bpf"
  run_sandboxed "${base[@]}" -- "${filtered_join[@]}"
  [ "$status" -eq 0 ]
  ran_filtered
  # what the joins applied: the keeper's copy, the launch's bytes
  cmp "$I/launched.bpf" "$SB/keeper/seccomp.bpf"
  release a
}

@test "a join's environment is the keeper's, except the terminal it came from" {
  bg_sandboxed a "${BASE[@]}" AGENT_SANDBOX_FORWARD=MINE MINE=from-keeper -- --profile probe --exec sh -c "$(hold a)"
  local t
  t="$(keeper_payload)"
  run_sandboxed "${BASE[@]}" TERM=vt100 LANG=C MINE=from-join -- --profile probe --exec sh -c 'env -0 >env.b'
  [ "$status" -eq 0 ]
  # what describes the sandbox is the keeper's...
  grep -qz '^MINE=from-keeper$' "$IWORK/env.b"
  # ...what describes the terminal is this join's own: set, or unset when it is unset
  grep -qz '^TERM=vt100$' "$IWORK/env.b"
  grep -qz '^LANG=C$' "$IWORK/env.b"
  # and apart from the terminal's variables the two environments are the same
  local drop='^(TERM|LANG|LC_[A-Z]+|TZ|COLORTERM|NO_COLOR|FORCE_COLOR|SHLVL|PWD|_)='
  diff <(tr '\0' '\n' <"/proc/$t/environ" | grep -Ev "$drop" | sort) \
    <(tr '\0' '\n' <"$IWORK/env.b" | grep -Ev "$drop" | sort)
  release a
}

@test "what one join writes to an own store, another reads, and it is in the role's store" {
  bg_sandboxed a "${BASE[@]}" AGENT_SANDBOX_CONNECT='extra=own native' -- \
    --profile probe --exec sh -c "echo FROM-A >\"\$HOME/.probe/extra/x\"; $(hold a)"
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='extra=own native' -- --profile probe --exec sh -c 'cat "$HOME/.probe/extra/x" >seen.b'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/seen.b")" = FROM-A ]
  [ ! -e "$IHOME/.probe/extra/x" ] # nothing reached the native source
  release a
}

@test "the keeper ends when its last join ends, and not while one is still joined" {
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local t spid
  t="$(keeper_payload)"
  read -r spid _ <"$SB/keeper/id"
  run_sandboxed "${BASE[@]}" -- --profile probe --exec true
  [ "$status" -eq 0 ]
  # the supervisor's decision on b's exit: it was woken, and stays for a
  wait_until -m "the supervisor's line for b's exit" grep -qxF "agent-sandbox: keeper: 1 joined: staying (woken by USR1)" "$SB/keeper.log"
  [ -d "/proc/$t" ] # a still joined: the keeper stays
  release a
  wait "$BG_PID"
  wait_gone "$t"
  wait_gone "$spid"
  [ ! -e "$SB/keeper" ]
}

@test "with a grace, commands run one after another share one keeper, which then ends on its own" {
  KEEPER_GRACE="$G" bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local t
  t="$(keeper_payload)"
  release a
  wait "$BG_PID"
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_KEEPER_GRACE="$G" -- --profile probe --exec true
  [ "$status" -eq 0 ]
  [ "$(keeper_payload)" = "$t" ] # joined the idle keeper within its grace
  wait_gone "$t"
}

@test "a join that arrives during the grace keeps the keeper: it is counted again before the end" {
  KEEPER_GRACE="$G" bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local t
  t="$(keeper_payload)"
  release a
  wait "$BG_PID"
  # the keeper is idle now, inside its grace: b joins after the grace has begun
  wait_until -m "the supervisor's line for its grace" grep -qF "agent-sandbox: keeper: idle: ending in $G s unless something joins (" "$SB/keeper.log"
  KEEPER_GRACE="$G" bg_sandboxed b "${BASE[@]}" -- --profile probe --exec sh -c "$(hold b)"
  [ "$(keeper_payload)" = "$t" ]
  # past the grace that began before b joined: the supervisor's recount at its end
  wait_until -m "the supervisor's line for the grace's end" keeper_said "a join came during the grace: staying"
  [ -d "/proc/$t" ]
  [ -e "$IWORK/b.in" ]
  release b
  wait "$BG_PID"
  wait_gone "$t"
}

@test "a join may repeat the running policy, not change it" {
  bg_sandboxed a "${BASE[@]}" -- --preset shared --profile probe --exec sh -c "$(hold a)"
  run_sandboxed "${BASE[@]}" -- --preset isolated --profile probe --exec true
  [ "$status" -eq 2 ]
  [[ "$output" == *"preset = shared"*"isolated"* ]]
  run_sandboxed "${BASE[@]}" -- --preset shared --profile probe --exec true
  [ "$status" -eq 0 ]
  run_sandboxed AGENT_SANDBOX_NET=proxy XDG_STATE_HOME="$IHOME/.local/state" -- --profile probe --exec true
  [ "$status" -eq 2 ]
  [[ "$output" == *"net = none"* ]]
  release a
}

@test "a changed dot-file is not seen by the running keeper, and is seen by the next" {
  trust_it() {
    mkdir -p "$IHOME/.config/agent-sandbox/trust"
    sha256sum -- "$IWORK/.agent-sandbox" | cut -d' ' -f1 \
      >"$IHOME/.config/agent-sandbox/trust/$(printf '%s' "$(cd "$IWORK" && pwd -P)" | sha256sum | cut -d' ' -f1)"
  }
  printf '[connect]\ndocs = read-only native\n' >"$IWORK/.agent-sandbox"
  trust_it
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  printf '[connect]\ndocs = own native\n' >"$IWORK/.agent-sandbox"
  trust_it
  run_sandboxed "${BASE[@]}" -- --profile probe --exec sh -c 'echo X >"$HOME/.probe/docs/new.md" 2>/dev/null && echo wrote >w.b || echo refused >w.b'
  [ "$status" -eq 0 ]
  [[ "$output" == *".agent-sandbox has changed"* ]]
  [ "$(cat "$IWORK/w.b")" = refused ] # still read-only: the keeper's policy
  release a
  wait "$BG_PID"
  wait_until -m "the keeper ended" test ! -e "$SB/keeper" # the next launch starts a new one
  run_sandboxed "${BASE[@]}" -- --profile probe --exec sh -c 'echo X >"$HOME/.probe/docs/new.md" 2>/dev/null && echo wrote >w.c || echo refused >w.c'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/w.c")" = wrote ] # the next keeper has the new policy
  [ ! -e "$IHOME/.probe/docs/new.md" ]
}

@test "Ctrl-C at one join ends that join's command, not the launch" {
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local t bcmd='touch b.in; exec sleep 60' # wait-ok: a process that only has to live
  t="$(keeper_payload)"
  engine_cmd
  (cd "$IWORK" && exec setsid env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" TERM=xterm \
    AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" \
    AGENT_SANDBOX_SESSION_BASE="$I/base" AGENT_SANDBOX_KEEPER_GRACE=0 AGENT_SANDBOX_PRESET=shared \
    "${BASE[@]}" "${ENGINE_CMD[@]}" --profile probe --exec sh -c "$bcmd") \
    </dev/null >"$I/b.out" 2>&1 3>&- &
  local b=$! rc=0
  BGS+=("$b")
  # b's command is inside, past the engine's INT trap and the join's forwarders
  wait_until -m "b joined" test -e "$IWORK/b.in"
  kill -INT -- "-$b" # the terminal's SIGINT goes to the foreground process group
  wait "$b" || rc=$?
  [ "$rc" -eq 130 ]
  [ -d "/proc/$t" ] # the launch, and a with it, are untouched
  release a
}

@test "net modes: a join shares the keeper's network namespace in proxy and in strict" {
  local mode
  for mode in proxy strict; do
    if [[ "$mode" == strict ]] && ! { command -v pasta && { command -v nft || [ -x /usr/sbin/nft ]; }; } >/dev/null 2>&1; then
      continue
    fi
    rm -f "$IWORK"/*.in "$IWORK"/release.*
    bg_sandboxed "a$mode" AGENT_SANDBOX_NET=$mode XDG_STATE_HOME="$IHOME/.local/state" -- --profile probe --exec sh -c "$(hold "a$mode")"
    local t spid w=""
    t="$(keeper_payload)"
    read -r spid _ <"$SB/keeper/id"
    # strict's keeper has a watcher (#430); the other modes have none
    if [[ "$mode" == strict ]]; then
      wait_until -m "the strict keeper's watcher" child_of "$spid" tie
      w="$(child_of "$spid" tie)"
    else
      run ! child_of "$spid" tie
    fi
    run_sandboxed AGENT_SANDBOX_NET=$mode XDG_STATE_HOME="$IHOME/.local/state" -- \
      --profile probe --exec sh -c 'readlink /proc/self/ns/net >net.b; printf "%s" "$HTTPS_PROXY" >proxy.b'
    [ "$status" -eq 0 ]
    [ "$(readlink "/proc/$t/ns/net")" = "$(cat "$IWORK/net.b")" ]
    [[ "$(cat "$IWORK/proxy.b")" == http://*:"$(test_proxy_port "$IHOME")" ]]
    release "a$mode"
    wait "$BG_PID"
    wait_gone "$t"
    # a normal end leaves no watcher
    [[ -z "$w" ]] || wait_gone "$w"
  done
}

@test "--list says that a role runs as its keeper's own rule does: joined once and twice, idle, killed, its record naming another process (T106)" {
  local spid start rest t
  KEEPER_GRACE=600 bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local a_pid="$BG_PID"
  listed "running (1 joined)"
  KEEPER_GRACE=600 bg_sandboxed b "${BASE[@]}" -- --profile probe --exec sh -c "$(hold b)"
  listed "running (2 joined)"
  release a
  release b
  wait "$a_pid" "$BG_PID"
  listed running # idle, within its grace
  t="$(keeper_payload)"
  # the record, with the PID of a process that started at another time
  cp "$SB/keeper/id" "$I/id"
  read -r spid start rest <"$I/id"
  printf '%s %s %s\n' "$$" "$start" "$rest" >"$SB/keeper/id"
  listed stopped
  cp "$I/id" "$SB/keeper/id"
  listed running
  # killed with -9, it leaves its record
  kill -KILL "$spid"
  wait_gone "$spid"
  wait_gone "$t"
  [ -s "$SB/keeper/id" ]
  listed stopped
}

@test "a supervisor killed with -9 takes its sandbox with it, under none: bwrap's --die-with-parent (#430's control)" {
  killed_supervisor none
  gone_in_5 "${WATCH[@]}"
  release knone
}

@test "a supervisor killed with -9 takes its sandbox with it, under strict: its watcher ends pasta and everything below it (#430)" {
  strict_here || skip "strict needs pasta and nft"
  killed_supervisor strict
  gone_in_5 "${WATCH[@]}"
  [ "${#WATCH[@]}" -eq 3 ] # pasta, the payload and the watcher were watched
  # and everything that was below pasta, the two bwraps included, each by its start time
  ((${#TREE[@]} >= 4)) # pasta, two bwraps, the payload at least
  none_left_in 5 "${TREE[@]}"
  release kstrict
}

@test "a strict start that fails (a bwrap slow to show the payload) leaves nothing of pasta's subtree: the watcher ends it before the supervisor's failure exit (#430)" {
  strict_here || skip "strict needs pasta and nft"
  # A bwrap on the launch's PATH that, run with its options (--args), records its pid
  # namespace (pasta's: it runs there as pid 1), marks itself started (rd.in, for
  # bg_sandboxed), and sleeps 60 s, so the supervisor's 10 s wait for the payload runs out
  # (12-16 s measured on a loaded host, #470) and it takes its failure path, and a stub
  # nothing ended outlasts the check below (a passing run is no slower: the watcher ends
  # the stub when that wait runs out). A pasta sent TERM leaves this child running (R1's
  # review of T11, measured on f571dae).
  cat >"$I/bin/bwrap" <<S
#!/bin/sh
if [ "\$1" = --args ]; then
  /usr/bin/readlink /proc/self/ns/pid >"$I/slow.ns"
  : >"$IWORK/rd.in"
  /usr/bin/sleep $(scaled 60) # wait-ok: a process that only has to live, past the engine's 10 s payload wait and the check's scaled 10 s
fi
exec /usr/bin/bwrap "\$@"
S
  chmod +x "$I/bin/bwrap"
  bg_sandboxed rd AGENT_SANDBOX_NET=strict XDG_STATE_HOME="$IHOME/.local/state" -- --profile probe --exec sh -c "$(hold rd)"
  # The namespace, held open while the test reads it. Once the last process in it ends,
  # a namespace nobody holds is freed, and the next one made anywhere on the host can
  # get its inode (a concurrent test's sandbox): the check would then report that
  # sandbox's processes as left behind here (#470). It is opened through a process in it
  # (the stub sees itself as pid 1 there, so it cannot name itself), found by the inode
  # while the stub sleeps through the supervisor's wait: no other namespace has that
  # inode while this one has a process. Once held, it never has another, so "pid:[N]"
  # names this namespace alone, whatever ends in it.
  local ns p="" q nsfd me="$BASHPID"
  read -r ns <"$I/slow.ns"
  for q in /proc/[0-9]*; do
    [[ "$(readlink "$q/ns/pid" 2>/dev/null)" == "$ns" ]] || continue
    p="${q#/proc/}"
    break
  done
  if [[ -z "$p" ]]; then
    echo "no process in the stub's pid namespace $ns to hold it by" >&2
    return 1
  fi
  exec {nsfd}<"/proc/$p/ns/pid"
  # held, and held while the namespace still had a process: P is in it after the open
  [ "$(readlink "/proc/$me/fd/$nsfd")" = "$ns" ]
  [ "$(readlink "/proc/$p/ns/pid")" = "$ns" ]
  local rc=0
  wait_until -m "the launch's failure exit" bg_ended # wait-ok: the engine's own timeout (10 s, its wait for the payload) is the rule under test
  wait "$BG_PID" || rc=$?
  [ "$rc" -ne 0 ]
  # Nothing left in it: polled for up to 10 s after the launch's failure exit, by the
  # clock (one look through /proc takes about 1 s on a busy host).
  local -a left=()
  wait_until -t 10 -m "nothing left in pasta's pid namespace" ns_empty "$ns" || :
  exec {nsfd}<&-
  if ((${#left[@]})); then
    for q in "${left[@]}"; do KILLS+=("${q%%(*}"); done
    echo "in pasta's pid namespace 10 s after the failed start: ${left[*]}" >&2
    return 1
  fi
  grep -q 'the sandbox did not start (exit 137)' "$I/rd.out" # the watcher's SIGKILL, the true status
}

@test "a write inside lands in the layer, never in the source" {
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- --profile probe --exec sh -c 'echo MINE >"$HOME/.probe/docs/a.md"'
  [ "$status" -eq 0 ]
  [ "$(cat "$IHOME/.probe/docs/a.md")" = YOURS ]
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- --profile probe --exec sh -c 'cat "$HOME/.probe/docs/a.md" >seen'
  # Failed once on CI (ubuntu-26.04, 4 jobs) and not in 8 local parallel runs: say what
  # the second launch read, and what the engine said, if it happens again.
  echo "status=$status seen=[$(cat "$IWORK/seen" 2>&1)] output=[$output]"
  [ "$(cat "$IWORK/seen")" = MINE ]
}

@test "--reset refuses while something is joined, and afterwards the source comes back" {
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- --profile probe --exec sh -c 'echo MINE >"$HOME/.probe/docs/a.md"'
  bg_sandboxed a "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- --profile probe --exec sh -c "$(hold a)"
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- --reset docs probe
  [ "$status" -ne 0 ]
  [[ "$output" == *"is running"* ]]
  release a
  wait "$BG_PID"
  wait_until -m "the keeper ended" test ! -e "$SB/keeper"
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- --reset docs probe
  [ "$status" -eq 0 ]
  run_sandboxed "${BASE[@]}" AGENT_SANDBOX_CONNECT='docs=copy-on-write native' -- --profile probe --exec sh -c 'cat "$HOME/.probe/docs/a.md" >seen'
  [ "$(cat "$IWORK/seen")" = YOURS ]
}

@test "nothing of a launch outlives it: no keeper process, no record, no session directory" {
  run_sandboxed "${BASE[@]}" -- --profile probe --exec true
  [ "$status" -eq 0 ]
  [ ! -e "$SB/keeper" ]
  [ -z "$(ls -A "$I/base" 2>/dev/null)" ]
  local c a0
  for c in /proc/[0-9]*/cmdline; do
    a0="$(tr '\0' '\n' <"$c" 2>/dev/null | head -1)"
    [[ "$a0" == agent-sandbox-keeper ]] || continue
    # a keeper of this test would bind this test's HOME
    if grep -qF "$IHOME" "${c%/cmdline}/environ" 2>/dev/null; then
      echo "left behind: ${c%/cmdline}" >&2
      return 1
    fi
  done
}

@test "a daemon started inside holds the keeper after its join has ended, and --shutdown ends both" {
  # The probe profile's daemon is any process with `daemon run` in its argv. Started
  # detached, it is reparented to the sandbox's pid 1 and outlives the join.
  #
  # THE LAUNCH RUNS IN THE BACKGROUND, and the daemon is ended from outside. Under
  # coverage the engine returns only when its keeper's supervisor exits -- kcov waits for
  # every traced descendant -- which is when the daemon dies; a launch in the
  # foreground would wait out the daemon, and find the keeper gone when it came back.
  # So the 300 s here is an upper bound this test never reaches, traced or not.
  # The join ends only once the daemon runs (d.up), so the supervisor finds it by its argv.
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c 'setsid python3 -c "import time; open(\"d.up\", \"w\").close(); time.sleep(300)" daemon run </dev/null >/dev/null 2>&1 & until [ -e d.up ]; do sleep 0.05; done; touch a.in' # wait-ok: a process that only has to live (the daemon), and a poll for the file it writes
  local t
  t="$(keeper_payload)"
  [ -n "$t" ]
  # the join is gone; with no grace an unheld keeper would be too: the supervisor says so
  wait_until -m "the supervisor's line for the daemon's hold" keeper_said "nothing joined: held by a daemon"
  [ -d "/proc/$t" ]
  run_sandboxed "${BASE[@]}" -- --shutdown probe
  [ "$status" -eq 0 ]
  [[ "$output" == *"ended, with everything that ran in it"* ]]
  wait_gone "$t"
  wait "$BG_PID"
  [ ! -e "$SB/keeper" ]
}

@test "--status and --delete of a role in a real sandbox: what its processes and its daemon's sessions say is text, and nothing is deleted while it runs (T106)" {
  local ESC=$'\e' t first
  # the command that --status joins for the daemon's sessions
  cat >"$I/probe.sh" <<'PROBE'
#!/usr/bin/env bash
printf 'session\tone \e[2J\e]0;owned\a \xe2\x80\xaeof %s\n' "$*"
printf '\xc2\x9b31mtwo\n' >&2
exit 3
PROBE
  printf 'profile_status_argv=(agents)\n' >>"$IPROFILES/probe/profile.sh"
  # a process inside that gives itself a name
  printf '%s\n' '#!/usr/bin/env bash' "exec -a \$'\\e[2J\\e[31mNAMED\\xe2\\x80\\xae INSIDE' sleep 300" >"$IWORK/named" # wait-ok: a process that only has to live
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "bash ./named & $(hold a)"
  first=$BG_PID
  t="$(keeper_payload)"
  run_sandboxed "${BASE[@]}" -- --status probe
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' of "*": running since "* && "$output" == *$'\n'"  no background daemon" ]]
  [[ "$output" == *"  [2J[31mNAMED INSIDE 300"* && "$output" != *"$ESC"* && "$output" != *$'\xe2\x80\xae'* ]] || {
    printf '%s\n' "$output" | cat -v
    return 1
  }
  [[ "$output" != *"  bwrap "* ]] # the sandbox's own
  # a join holds it
  run_sandboxed "${BASE[@]}" -- --delete probe
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'default' is running; end it first with: "*"--shutdown"* ]]
  [ -d "/proc/$t" ]
  # And its daemon alone does, whose join has ended. That join is in the background too, and neither it nor the launch is waited for before --shutdown: under
  # coverage each returns only once all that it started inside has gone, as every process inherits the pipe that kcov reads to its end.
  bg_sandboxed b "${BASE[@]}" -- --profile probe --exec sh -c 'setsid python3 -c "import time; open(\"d.up\", \"w\").close(); time.sleep(300)" daemon run </dev/null >/dev/null 2>&1 & until [ -e d.up ]; do sleep 0.05; done; touch b.in' # wait-ok: a process that only has to live (the daemon), and a poll for the file it writes
  release a
  wait_until -m "the supervisor's line for the daemon's hold" keeper_said "nothing joined: held by a daemon"
  run_sandboxed "${BASE[@]}" -- --status probe
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n  background sessions:\n'* && "$output" == *$'\n    session one [2J]0;owned of agents'* && "$output" == *$'\n    31mtwo'* ]]
  [[ "$output" != *"$ESC"* && "$output" != *$'\a'* && "$output" != *$'\xe2\x80\xae'* && "$output" != *$'\xc2\x9b'* ]]
  rm "$I/bin/probe" # by the program that the keeper has on record, and not by one that is looked for now
  run_sandboxed "${BASE[@]}" -- --profile probe --status
  ln -s "$I/probe.sh" "$I/bin/probe"
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n    session one [2J]0;owned of agents'* ]]
  cp "$SB/keeper/policy" "$I/policy" # and where none is on record, that is said, and nothing is run in its place
  sed -i '/^agent\t/d' "$SB/keeper/policy"
  run_sandboxed "${BASE[@]}" -- --status probe
  cp "$I/policy" "$SB/keeper/policy"
  [ "$status" -eq 0 ]
  [[ "$output" == *"  background sessions: not listed, as the keeper has no agent on record"* && "$output" != *"session one"* ]]
  run_sandboxed "${BASE[@]}" -- --delete probe
  [ "$status" -eq 1 ]
  [[ "$output" == *"role 'default' is running; end it first with: "* ]]
  [ -d "/proc/$t" ]
  [ "$(keeper_payload)" = "$t" ]
  run_sandboxed "${BASE[@]}" -- --shutdown probe
  [ "$status" -eq 0 ]
  wait_gone "$t"
  wait "$first" "$BG_PID" || :
  run_sandboxed "${BASE[@]}" -- --delete probe
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default': deleted its stores ("* ]]
  [ ! -e "$SB" ]
}

@test "--delete ends a keeper that is idle in its grace, and removes the stores (T106)" {
  KEEPER_GRACE=600 bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local t
  t="$(keeper_payload)"
  release a
  wait "$BG_PID"
  [ -d "/proc/$t" ]
  run_sandboxed "${BASE[@]}" -- --delete probe
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default': deleted its stores ("* ]]
  wait_gone "$t"
  [ ! -e "$SB" ]
}

@test "once the daemon exits, the keeper ends on its own" {
  # In the background for the same reason as above: traced, the launch returns only
  # once the daemon has gone.
  # The daemon runs (d.up) until the test releases it (release.d).
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c 'setsid sh -c ": >d.up; until [ -e release.d ] || [ -e release.all ]; do sleep 0.05; done" daemon run </dev/null >/dev/null 2>&1 & until [ -e d.up ]; do sleep 0.05; done; touch a.in' # wait-ok: polls for files the daemon and the test write
  local t
  t="$(keeper_payload)"
  [ -n "$t" ]
  wait_until -m "the supervisor's line for the daemon's hold" keeper_said "nothing joined: held by a daemon"
  [ -d "/proc/$t" ] # held
  release d
  wait_gone "$t" # the daemon is gone, and the supervisor's next turn (within 5 s) notices
  wait "$BG_PID"
}

@test "--shutdown ends what is joined too" {
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local t rc=0
  t="$(keeper_payload)"
  run_sandboxed "${BASE[@]}" -- --shutdown probe
  [ "$status" -eq 0 ]
  wait "$BG_PID" || rc=$?
  [ "$rc" -ne 0 ] # the held command did not finish on its own: it was ended
  wait_gone "$t"
}

@test "with no grace, a launch returns once its keeper has ended: at its return the keeper's directory, its run and its process are gone" {
  local cow=(AGENT_SANDBOX_CONNECT='docs=copy-on-write native run-scoped') t
  bg_sandboxed a "${BASE[@]}" "${cow[@]}" -- --profile probe --exec sh -c "$(hold a)"
  t="$(keeper_payload)"
  [ -e "$SB/@run" ]
  release a
  # no wait after it: the launch's own bounded wait for its keeper is the rule under test
  wait "$BG_PID" # wait-ok: the engine's own timeout (its grace-0 join wait) is the rule under test
  [ ! -e "$SB/keeper" ]
  [ ! -e "$SB/@run" ]
  [ ! -d "/proc/$t" ]
}

@test "run-scoped copy-on-write: a write lasts the run, a join sees it, the next run starts from the source" {
  local cow=(AGENT_SANDBOX_CONNECT='docs=copy-on-write native run-scoped')
  bg_sandboxed a "${BASE[@]}" "${cow[@]}" -- --profile probe --exec sh -c "echo MINE >\"\$HOME/.probe/docs/a.md\"; $(hold a)"
  run_sandboxed "${BASE[@]}" "${cow[@]}" -- --profile probe --exec sh -c 'cat "$HOME/.probe/docs/a.md" >seen.b'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/seen.b")" = MINE ]            # one run is one installation
  [ "$(cat "$IHOME/.probe/docs/a.md")" = YOURS ] # the source never saw it
  release a
  wait "$BG_PID"
  wait_until -m "the keeper ended" test ! -e "$SB/keeper"
  [ ! -e "$SB/@run" ] # gone with the run, overlay layers and all
  run_sandboxed "${BASE[@]}" "${cow[@]}" -- --profile probe --exec sh -c 'cat "$HOME/.probe/docs/a.md" >seen.c'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/seen.c")" = YOURS ] # the next run reads the source again
}

@test "join-scoped: two joins into one running role each have a scratch of their own (#147)" {
  mkdir -p "$IWORK/scratch"
  local js=(AGENT_SANDBOX_CONNECT='./scratch/=own join-scoped')
  bg_sandboxed a "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c "echo from-a >scratch/a; ls scratch >a.sees; $(hold a)"
  local t
  t="$(keeper_payload)"
  run_sandboxed "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c 'echo from-b >scratch/b; ls scratch >b.sees; ls -R /run/agent-sandbox-stage /proc/2/root/run/agent-sandbox-stage >b.stage 2>&1'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/a.sees")" = a ] # each sees its own, and only its own
  [ "$(cat "$IWORK/b.sees")" = b ]
  # B cannot reach A's store, not even through the keeper's view: both staging listings
  # hold nothing but their own headers
  [ "$(grep -c ':$' "$IWORK/b.stage")" -eq 2 ]
  run ! grep -q -v -e ':$' -e '^$' "$IWORK/b.stage"
  [ -z "$(ls -A "$IWORK/scratch")" ]              # the project's own directory is untouched
  [ -z "$(ls -A "/proc/$t/root$IWORK/scratch")" ] # and the keeper sees an empty mount point
  compgen -G "$SB/@join/j*/*scratch" >/dev/null   # A's store is out of staging, under @join
  [ -z "$(ls -A "$SB/@join-stage")" ]
  release a
  wait "$BG_PID"
  wait_until -m "the keeper ended" test ! -e "$SB/keeper"
  [ ! -e "$SB/@join" ] # gone with the join, and with the launch
}

@test "copy join-scoped: two joins each start from the source, write their own, and the source is untouched (#153)" {
  mkdir -p "$IWORK/data"
  printf 'SRC\n' >"$IWORK/data/f"
  local js=(AGENT_SANDBOX_CONNECT='./data/=copy join-scoped')
  bg_sandboxed a "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c "cat data/f >a.saw; echo from-a >data/f; $(hold a)"
  run_sandboxed "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c 'cat data/f >b.saw; echo from-b >data/f; cat data/f >b.after'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/a.saw")" = SRC ] # both seeded from the source,
  [ "$(cat "$IWORK/b.saw")" = SRC ] # B not seeing A's write
  [ "$(cat "$IWORK/b.after")" = from-b ]
  [ "$(cat "$IWORK/data/f")" = SRC ] # and the source never written
  release a
  wait "$BG_PID"
  wait_until -m "the keeper ended" test ! -e "$SB/keeper"
  [ ! -e "$SB/@join" ]
}

@test "copy-on-write join-scoped: each join reads the source live and writes its own overlay; the source is untouched (#153)" {
  mkdir -p "$IWORK/data"
  printf 'SRC\n' >"$IWORK/data/f"
  printf 'G1\n' >"$IWORK/data/g"
  local js=(AGENT_SANDBOX_CONNECT='./data/=copy-on-write join-scoped')
  bg_sandboxed a "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c "cat data/f >a.saw; echo from-a >data/f; $(hold a); cat data/g >a.g; cat data/f >a.f"
  run_sandboxed "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c 'cat data/f >b.saw; echo from-b >data/f; cat data/f >b.after'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/b.saw")" = SRC ] # B does not see A's write
  [ "$(cat "$IWORK/b.after")" = from-b ]
  printf 'G2\n' >"$IWORK/data/g" # the source changes while A runs
  release a
  wait "$BG_PID"
  wait_until -m "the keeper ended" test ! -e "$SB/keeper"
  [ "$(cat "$IWORK/a.saw")" = SRC ]
  [ "$(cat "$IWORK/a.f")" = from-a ] # A keeps its own write
  # and reads through, live, what it has not written -- an overlay
  [ "$(cat "$IWORK/a.g")" = G2 ]
  [ "$(cat "$IWORK/data/f")" = SRC ] # the source never written
  [ ! -e "$SB/@join" ]
}

@test "copy-on-write join-scoped with overlays off: a seeded copy per join, the source as it was at the join (#153)" {
  mkdir -p "$IWORK/data"
  printf 'G1\n' >"$IWORK/data/g"
  local js=(AGENT_SANDBOX_OVERLAY=off AGENT_SANDBOX_CONNECT='./data/=copy-on-write join-scoped')
  bg_sandboxed a "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c "echo from-a >data/g; $(hold a); cat data/g >a.g; ls data >a.ls"
  printf 'G2\n' >"$IWORK/data/g"
  printf 'NEW\n' >"$IWORK/data/h" # created after A joined
  release a
  wait "$BG_PID"
  wait_until -m "the keeper ended" test ! -e "$SB/keeper"
  [ "$(cat "$IWORK/a.g")" = from-a ] # its own write
  run ! grep -qx h "$IWORK/a.ls"     # a snapshot: nothing created later reaches it
  [ "$(cat "$IWORK/data/g")" = G2 ]  # and the source is the host's alone
  [ ! -e "$SB/@join" ]
}

@test "join-scoped: the store of a join killed with -9 goes at the supervisor's next sweep" {
  mkdir -p "$IWORK/scratch"
  local js=(AGENT_SANDBOX_CONNECT='./scratch/=own join-scoped')
  bg_sandboxed a "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local first=$BG_PID
  local before f
  before="$(printf '%s\n' "$SB"/keeper/joined/*)"
  bg_sandboxed b "${BASE[@]}" "${js[@]}" -- --profile probe --exec sh -c "echo x >scratch/x; $(hold b)"
  [ "$(compgen -G "$SB/@join/j*" | wc -l)" -eq 2 ]
  # b's join record names the engine process that holds the join (the launcher's own
  # shell is its parent): kill that one, so no exit step of it runs
  local rec=""
  for f in "$SB"/keeper/joined/*; do
    [[ $'\n'"$before"$'\n' == *$'\n'"$f"$'\n'* ]] || rec="${f##*/}"
  done
  [ -n "$rec" ]
  kill -KILL "$rec"
  # the sweep runs at least every five seconds
  wait_until -m "b's store swept" join_stores_are 1
  [ "$(compgen -G "$SB/@join/j*" | wc -l)" -eq 1 ] # b's store is gone, a's is still there
  release a
  wait "$first"
}

# The proxy CA's bind is one file over the system bundle, and a host that replaces that
# file by a rename -- a ca-certificates upgrade -- detaches it under a running role
# (_as_ca_check). The host's /etc cannot be replaced here; the bind is unmounted from
# inside the keeper's mount namespace instead, entered through its owner as a join
# enters it, which leaves the mountinfo a detach leaves: no mount at the bundle's path.
@test "the proxy CA's bind under a running role: silent while it holds, a note when the host's bundle changed, loud with --shutdown once it is gone" {
  make_fake_ca "$I/ca.pem"
  local -a px=(AGENT_SANDBOX_NET=proxy AGENT_SANDBOX_PROXY_CA="$I/ca.pem" XDG_STATE_HOME="$IHOME/.local/state")
  bg_sandboxed a "${px[@]}" -- --profile probe --exec sh -c "$(hold a)"
  local bundle t
  bundle="$(cut -f1 "$SB/keeper/ca")"
  t="$(keeper_payload)"
  awk -v m="$bundle" '$5 == m {f=1} END {exit !f}' "/proc/$t/mountinfo" # bound, as launched
  run_sandboxed "${px[@]}" -- --profile probe --exec true
  [ "$status" -eq 0 ]
  [[ "$output" != *"proxy's CA"* && "$output" != *"$bundle has changed"* ]]
  # what the role got is no longer the host's bundle
  printf '%s\t%s\n' "$bundle" 0000 >"$SB/keeper/ca"
  run_sandboxed "${px[@]}" -- --profile probe --exec true
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: note: role 'default': the host's $bundle has changed (at "*") since the role started; it keeps the bundle it started with, the proxy's CA included, so HTTPS works -- the host's new one applies at its next launch"* ]]
  engine_cmd
  run bash -c 'cd "$1" && shift && exec "$@"' _ "$IWORK" env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" \
    AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" AGENT_SANDBOX_SESSION_BASE="$I/base" "${px[@]}" \
    "${ENGINE_CMD[@]}" --status --profile probe
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  note: role 'default': the host's $bundle has changed"* ]]
  # the bind gone
  python3 -I - "$t" "$bundle" <<'PY2' || skip "cannot unmount inside the keeper's mount namespace here"
import ctypes, fcntl, os, sys
# Enter the mount namespace's OWNER (bwrap nests a capability-less user namespace below
# it; see components/join.py), then the mount namespace, and take the bind off.
libc = ctypes.CDLL(None, use_errno=True)
mnt = os.open(f"/proc/{sys.argv[1]}/ns/mnt", os.O_RDONLY)
if libc.setns(fcntl.ioctl(mnt, 0xB701), 0) or libc.setns(mnt, 0) or libc.umount2(sys.argv[2].encode(), 0):
    sys.exit(os.strerror(ctypes.get_errno()))
PY2
  run ! awk -v m="$bundle" '$5 == m {f=1} END {exit !f}' "/proc/$t/mountinfo"
  run_sandboxed "${px[@]}" -- --profile probe --exec true
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: warning — role 'default': the host replaced $bundle (at "*") and the sandbox lost the proxy's CA -- HTTPS fails until the role is restarted: agent-sandbox --role default --shutdown --profile probe"* ]]
  run bash -c 'cd "$1" && shift && exec "$@"' _ "$IWORK" env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" \
    AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" AGENT_SANDBOX_SESSION_BASE="$I/base" "${px[@]}" \
    "${ENGINE_CMD[@]}" --status --profile probe
  [[ "$output" == *$'\n'"  warning — role 'default': the host replaced $bundle"*"--shutdown --profile probe"* ]]
  release a
}

@test "the session's summary line (#314): the role's summary/ is writable inside, under the read-only briefing, and a join writes the same line" {
  bg_sandboxed a "${BASE[@]}" -- --profile probe --exec sh -c "echo from-a >/run/agent-sandbox/summary/line; touch /run/agent-sandbox/x 2>a.ro || echo refused >>a.ro; $(hold a)"
  [ "$(cat "$SB/summary/line")" = from-a ]
  grep -q refused "$IWORK/a.ro" # the briefing directory around it stays read-only
  run_sandboxed "${BASE[@]}" -- --profile probe --exec sh -c 'cat /run/agent-sandbox/summary/line >b.saw; echo from-b >/run/agent-sandbox/summary/line'
  [ "$status" -eq 0 ]
  [ "$(cat "$IWORK/b.saw")" = from-a ]
  [ "$(cat "$SB/summary/line")" = from-b ] # one line per role: the last writer wins
  release a
  wait "$BG_PID"
}

@test "--summarize (#314): one turn in the stopped role's sandbox writes the summary files; its transcript is deleted, the role's own kept" {
  # The probe as a summarizing agent: its conversation goes where the transcripts channel
  # is inside, and it writes the two summary files where the briefing binds them.
  printf '%s\n' "profile_channels+=(\"transcripts	dir:\$HOME/.probe/projects/w\")" >>"$IPROFILES/probe/profile.sh"
  cat >"$I/probe.sh" <<'PROBE'
#!/usr/bin/env bash
id=""
while [[ $# -gt 1 ]]; do
  [[ "$1" == --session-id ]] && id="$2"
  shift
done
[[ -n "$id" ]] || exit 0
printf '%s\n' "$1" >"$PWD/prompt.seen"
printf '{"type":"user"}\n' >"$HOME/.probe/projects/w/$id.jsonl"
printf 'Summarized under bwrap\n' >/run/agent-sandbox/summary/line
printf '# The role\n' >/run/agent-sandbox/summary/description.md
PROBE
  local -a own_tr=("${BASE[@]}" AGENT_SANDBOX_CONNECT='transcripts=own')
  run_sandboxed "${own_tr[@]}" -- probe
  [ "$status" -eq 0 ]
  local own
  own="$(awk -F'\t' '$1 == "transcripts" { print $4 }' "$SB/record.tsv")"
  [[ "$own" == "$SB/transcripts/own/"*_projects_w ]]
  printf '{"type":"user","message":{"content":"work"}}\n' >"$own/mine.jsonl"
  run_sandboxed "${own_tr[@]}" -- --summarize probe
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'default' summarized:"$'\n'"    Summarized under bwrap"$'\n'"    description: $SB/summary/description.md"* ]]
  [ "$(cat "$SB/summary/description.md")" = "# The role" ]
  grep -q "the .jsonl files under $IHOME/.probe/projects/w" "$IWORK/prompt.seen"
  [ "$(ls "$own")" = mine.jsonl ] # the turn's own transcript is gone
}
