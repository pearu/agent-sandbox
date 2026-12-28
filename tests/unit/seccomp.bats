#!/usr/bin/env bats
# AGENT_SANDBOX_SECCOMP=on: bwrap gets --seccomp 10 with fd 10 open on the
# compiled filter for this arch; off by default; refuses when the filter is
# missing or the value is unknown. The stub bwrap here also records what fd 10
# points at, and its bytes, so the fd plumbing (not just the flag) is under test.
#
# A SANDBOX RUNS ON ITS OWN COPY OF THE FILTER: its keeper copies the installed one into
# the keeper's directory before the exec, and fd 10 and every join read that copy, so no
# install.sh run changes what a running sandbox's joins get.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  cat >"$H/bin/bwrap" <<'S'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
: >"${BWRAP_DUMP:?}"
for a in "$@"; do printf '%s\n' "$a" >>"$BWRAP_DUMP"; done
readlink /proc/self/fd/10 >"$BWRAP_DUMP.fd10" 2>/dev/null || echo "(no fd 10)" >"$BWRAP_DUMP.fd10"
cat <&10 >"$BWRAP_DUMP.fd10.bytes" 2>/dev/null || :
. "${0%/*}/keeper-tail"
S
  chmod +x "$H/bin/bwrap"
  SC="$H/seccomp"
  mkdir -p "$SC"
  printf 'not-a-real-bpf' >"$SC/$(uname -m).bpf"
  PROJ="$(cd "$H/proj" && pwd -P)"
  SBOX="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/default"
  COPY="$SBOX/keeper/seccomp.bpf"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  return 0
}

@test "ON by default: no knob needed, --seccomp 10 with the arch's filter" {
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --seccomp 10
  # the keeper's copy of the arch's filter
  [ "$(cat "$H/argv.fd10")" = "$COPY" ]
  [ "$(cat "$H/argv.fd10.bytes")" = not-a-real-bpf ]
}

@test "on by default with no filter compiled: warns, runs anyway, no --seccomp" {
  # install.sh only warns when it cannot build the filter, so a machine can end
  # up without one. Refusing here would break a tool the user never asked to
  # change, for no gain over the previous default -- so it runs and says so.
  rm -f "$SC/$(uname -m).bpf"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$H/argv.fd10")" = /dev/null ] # and the launcher still opens fd 10
  [[ "$output" == *"runs WITHOUT one"* ]]
  [[ "$output" == *"re-run install.sh"* || "$output" == *"Re-run install.sh"* ]]
  # ...and why it is not merely defence in depth on an installed host
  [[ "$output" == *"user namespaces"* ]]
  run ! argv_has --seccomp
}

@test "explicitly on with no filter still refuses: asked for, so not silently weaker" {
  rm -f "$SC/$(uname -m).bpf"
  run_engine AGENT_SANDBOX_SECCOMP=on AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 1 ]
  [ ! -s "$H/argv" ]
}

@test "on: --seccomp 10 is passed and fd 10 is the keeper's copy of the arch's compiled filter" {
  run_engine AGENT_SANDBOX_SECCOMP=on AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --seccomp 10
  # not the installed file: the sandbox's own copy, in its keeper's directory, its bytes
  # the installed filter's at launch
  [ "$(cat "$H/argv.fd10")" = "$COPY" ]
  [ "$(cat "$H/argv.fd10.bytes")" = not-a-real-bpf ]
  # and the line names the installed filter, the one the user knows
  [[ "$output" == *"seccomp: default-deny syscall filter on ($SC/$(uname -m).bpf)"* ]]
}

@test "the keeper keeps its copy while it runs, records it as the filter its joins get, and its end removes it" {
  engine_bg AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$(cat "$H/argv.bg.fd10")" = "$COPY" ]
  [ "$(cat "$SBOX/keeper/seccomp")" = "$COPY" ]
  [ "$(cat "$COPY")" = not-a-real-bpf ]
  # the launch's own join is handed the copy
  [ "$(grep -A1 -x -- --seccomp "$H/join.bg" | tail -1)" = "$COPY" ]
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  [ ! -e "$COPY" ]
  [ ! -e "$SBOX/keeper" ]
}

# gets_launch_copy -- the join just run (run_engine) was handed the keeper's copy, whose
# bytes are still the launch's, and launched nothing
gets_launch_copy() {
  [ ! -s "$H/argv" ] # joined: nothing launched
  [ "$(grep -A1 -x -- --seccomp "$H/join" | tail -1)" = "$COPY" ]
  [ "$(cat "$COPY")" = not-a-real-bpf ]
}

@test "install.sh REPLACED the filter under a running sandbox: a join gets the launch's copy, not the new bytes" {
  engine_bg AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  printf 'a-newer-filter' >"$SC/$(uname -m).bpf"
  # with engine_bg's launch still joined, another join, which sees the same install
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'default'"* ]]
  gets_launch_copy
  release_bg
  # and the next launch takes the new one
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$H/argv.fd10.bytes")" = a-newer-filter ]
}

@test "install.sh REMOVED the filter under a running sandbox: a join gets the launch's copy" {
  engine_bg AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  rm -f "$SC/$(uname -m).bpf"
  # with engine_bg's launch still joined, another join, which sees the same install
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'default'"* ]]
  gets_launch_copy
  release_bg
}

@test "a copy that cannot be taken refuses the launch, says so, and starts nothing" {
  # cp fails for the keeper's copy only (a full disk, say); the engine's other copies work
  cat >"$H/bin/cp" <<'S'
#!/usr/bin/env bash
if [[ "${!#}" == */keeper/seccomp.bpf ]]; then
  echo "cp: error writing '${!#}': No space left on device" >&2
  exit 1
fi
PATH=/usr/bin:/bin exec cp "$@"
S
  chmod +x "$H/bin/cp"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 1 ]
  # the refusal is the launch's last word: no supervisor started, nothing in its log
  [[ "${lines[-1]}" == *"could not copy the seccomp filter $SC/$(uname -m).bpf to $COPY; refusing to launch" ]]
  [ ! -s "$SBOX/keeper.log" ]
  [ ! -s "$H/argv" ] # bwrap never ran
  [ ! -s "$H/join" ] # nothing joined
  [ ! -e "$SBOX/keeper" ]
}

@test "the keeper's copy is under no bind, in any preset but native, which binds the host's \$HOME whole" {
  local p
  for p in shared inherit isolated ""; do
    TEST_PRESET="$p" run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
    [ "$status" -eq 0 ]
    [ "$(cat "$H/argv.fd10")" = "$COPY" ]
    # neither the copy nor a directory above it
    run bound_over "$COPY"
    [ "$output" = "" ]
  done
  # native, the named exception: the copy is inside through the bind of the host's $HOME,
  # writable as the installed filter is there -- and through nothing else
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$H/argv.fd10")" = "$COPY" ]
  run bound_over "$COPY"
  local l home=0
  for l in "${lines[@]}"; do
    if [ "$l" = "$H/home" ]; then
      home=1
      continue
    fi
    # else only what native binds of the host above the harness's own directory (its
    # /tmp), which a real home is not under
    [[ "$H/" == "${l%/}/"* ]]
  done
  [ "$home" -eq 1 ]
}

@test "on with no compiled filter for this arch refuses to launch and says how to fix it" {
  rm -f "$SC/$(uname -m).bpf"
  run_engine AGENT_SANDBOX_SECCOMP=on AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"no seccomp filter for $(uname -m)"* && "$output" == *"re-run install.sh"* ]]
  [ ! -s "$H/argv" ] # bwrap never ran
}

@test "1 is on too; off and 0 turn it off; empty means the default, which is on" {
  local v
  for v in 1 ""; do
    run_engine AGENT_SANDBOX_SECCOMP="$v" AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
    [ "$status" -eq 0 ]
    argv_has --seccomp 10
  done
  for v in off 0; do
    run_engine AGENT_SANDBOX_SECCOMP="$v" AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
    [ "$status" -eq 0 ]
    run ! argv_has --seccomp
    [ "$(cat "$H/argv.fd10")" = /dev/null ]
  done
}

@test "an unknown value is refused -- including 'default', which no longer means on" {
  run_engine AGENT_SANDBOX_SECCOMP=strictest AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"AGENT_SANDBOX_SECCOMP='strictest' is none of on, off"* ]]
  # the value the knob used to take. Refused loudly rather than accepted as an
  # alias or ignored as unset: a stale AGENT_SANDBOX_SECCOMP=default in someone's
  # shell profile must not silently launch WITHOUT the filter they asked for.
  run_engine AGENT_SANDBOX_SECCOMP=default AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"AGENT_SANDBOX_SECCOMP='default' is none of on, off"* ]]
  [ ! -s "$H/argv" ]
}

# ---- the generator's kernel gate (issue found by review, F4) ---------------

@test "generator: a minKernel gate is judged against the host kernel, not a fixed floor" {
  python3 -c 'import pyseccomp' 2>/dev/null || skip "pyseccomp not importable"
  local gen="$REPO_ROOT/components/seccomp/gen-seccomp.py"

  # A profile with one allow rule gated above the old hard-coded floor (5.15).
  # Judged against the floor it is dropped; judged against a 6.8 host it applies.
  local prof="$BATS_TEST_TMPDIR/p.json"
  cat >"$prof" <<'JSON'
{ "defaultAction": "SCMP_ACT_ERRNO", "defaultErrnoRet": 1,
  "syscalls": [ { "names": ["listen"], "action": "SCMP_ACT_ALLOW",
                  "includes": { "minKernel": "6.0" } } ] }
JSON
  run python3 - "$gen" "$prof" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("gen", sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.HOST_KERNEL = (5, 15); floor = m.kernel_ok("6.0")
m.HOST_KERNEL = (6, 8);  host  = m.kernel_ok("6.0")
bad = m.kernel_ok("not-a-version")
print(f"floor={floor} host={host} unparseable={bad}")
PY
  [ "$status" -eq 0 ]
  [[ "$output" == *"floor=False"* ]]       # the old behaviour, now only for old hosts
  [[ "$output" == *"host=True"* ]]         # the bug: this used to be False on a 6.8 host
  [[ "$output" == *"unparseable=False"* ]] # a gate we cannot read stays denied
}

@test "generator: the kernel argument is optional and a bad one falls back, not crashes" {
  python3 -c 'import pyseccomp' 2>/dev/null || skip "pyseccomp not importable"
  local gen="$REPO_ROOT/components/seccomp/gen-seccomp.py"
  local prof="$REPO_ROOT/components/seccomp/moby-default.json"
  local arch
  arch="$(uname -m)"
  [[ "$arch" == x86_64 || "$arch" == aarch64 ]] || skip "unsupported arch $arch"

  run python3 "$gen" "$prof" "$arch" "$BATS_TEST_TMPDIR/a.bpf" # no kernel arg
  [ "$status" -eq 0 ] && [ -s "$BATS_TEST_TMPDIR/a.bpf" ]
  run python3 "$gen" "$prof" "$arch" "$BATS_TEST_TMPDIR/b.bpf" "$(uname -r)"
  [ "$status" -eq 0 ] && [ -s "$BATS_TEST_TMPDIR/b.bpf" ]
  run python3 "$gen" "$prof" "$arch" "$BATS_TEST_TMPDIR/c.bpf" "garbage"
  [ "$status" -eq 0 ] && [ -s "$BATS_TEST_TMPDIR/c.bpf" ] # falls back, still builds
  [[ "$output" == *"cannot parse kernel"* ]]
}
