#!/usr/bin/env bats
# The keeper (#121, #129 step 9): one launch per role, and every app joins it. The stub
# bwrap plays the launch (it runs the keeper's payload on the host) and the stub join
# records what it was asked to run; tests/integration/keeper.bats does the same under
# the real bwrap and join.
#
# What is pinned here is the engine's side of the decisions of 2026-09-28 (#121):
#   - a join may REPEAT the running policy, not change it: only the knobs this
#     invocation set are compared; a bare join always joins
#   - a changed dot-file warns and joins
#   - a join's environment is the keeper's, except the terminal's variables
#   - per-launch state (the session directory, its briefing) is per keeper

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  SBOX="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/default"
  CFG="$H/home/.config/agent-sandbox"
  BIN="$H/home/.local/state/agent-sandbox/claude/install/2.1.300/claude"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  return 0
}

trust() {
  mkdir -p "$CFG/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 \
    >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

@test "a launch is a keeper: bwrap runs the marked payload, and the agent is joined into it" {
  run_engine -- asb claude -p hi
  [ "$status" -eq 0 ]
  local i
  i="$(argv_index --)"
  [ "${ARGV[*]:i+1}" = "bash -c unset PWD OLDPWD; exec -a \"\$0\" sleep infinity agent-sandbox-keeper" ]
  [ "${JOINV[0]}" = "$BIN" ]
  join_has -p hi
}

@test "the join names the payload by its host pid, applies no filter it was not given, and drops SHLVL" {
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  local pid
  pid="$(grep -B1 -m1 '^--$' "$H/join" | head -1)"
  [[ "$pid" =~ ^[0-9]+$ ]]
  run ! grep -qx -- --seccomp "$H/join" # the harness has no compiled filter
  grep -qx -- 'SHLVL' "$H/join"
}

@test "with a filter compiled, the join is given the same file bwrap is" {
  mkdir -p "$H/sc"
  printf '\0\0\0\0\0\0\0\0' >"$H/sc/$(uname -m).bpf"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$H/sc" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --seccomp 10
  # the keeper's own copy of the installed filter (tests/unit/seccomp.bats)
  grep -A1 -x -- --seccomp "$H/join" | tail -1 | grep -qx "$SBOX/keeper/seccomp.bpf"
}

@test "the terminal's variables are the join's own: set where they are set, unset where not" {
  run_engine TERM=vt100 LC_ALL=C.UTF-8 -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qx 'TERM=vt100' "$H/join"
  grep -qx 'LC_ALL=C.UTF-8' "$H/join"
  grep -qx 'LANG=C.UTF-8' "$H/join" # the harness sets LANG
  grep -A1 -x -- --unset "$H/join" | grep -qx COLORTERM
  # nothing else is passed in: everything else is the keeper's
  run ! grep -q '^HOME=' "$H/join"
  run ! grep -q '^PATH=' "$H/join"
}

@test "a second invocation joins the running keeper and builds nothing" {
  engine_bg -- asb claude --version
  run_engine -- asb claude -p again
  [ "$status" -eq 0 ]
  [ ! -s "$H/argv" ]
  join_has "$BIN" -p again
  release_bg
  [ "$BG_STATUS" -eq 0 ]
}

@test "a join runs no bwrap, so an old bubblewrap does not refuse it; the next cold start is refused" {
  engine_bg -- asb claude --version
  run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb claude -p again
  [ "$status" -eq 0 ]
  [[ "$output" != *"below 0.12.0"* ]]
  [ ! -s "$H/argv" ]
  join_has "$BIN" -p again
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb claude -p again
  [ "$status" -eq 1 ]
  [[ "$output" == *"bubblewrap 0.11.1 ($H/bin/bwrap) is below 0.12.0"* ]]
  [ ! -s "$H/argv" ]
}

@test "a bare join always joins, whatever the keeper was started with" {
  engine_bg -- asb --preset isolated --connect 'skills=read-only native' --allow pypi.org claude --version
  # TEST_PRESET empty: the harness otherwise sets AGENT_SANDBOX_PRESET, which is a knob set
  TEST_PRESET="" run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/join" ]
  release_bg
}

@test "a join that repeats the keeper's knobs joins" {
  engine_bg AGENT_SANDBOX_NET=none -- asb --preset isolated --connect 'skills=read-only native' --allow pypi.org claude --version
  run_engine AGENT_SANDBOX_NET=none -- asb --preset isolated --connect 'skills=read-only native' --allow pypi.org claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/join" ]
  release_bg
}

@test "a join that changes a knob is refused, naming it, and joins nothing" {
  engine_bg -- asb --preset isolated claude --version
  local spec
  for spec in "--preset inherit" "--connect skills=own" "--overlay off"; do
    # shellcheck disable=SC2086 # the spec is flag and value
    run_engine -- asb $spec claude --version
    [ "$status" -eq 2 ]
    [[ "$output" == *"role 'default' is running"*"cannot change: exit what is joined into it (or \`asb --role default --shutdown claude\` from any terminal, when its own is out of reach), then launch again."* ]]
    [ ! -s "$H/join" ]
  done
  TEST_PRESET="" run_engine AGENT_SANDBOX_NET=none -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"net = proxy"*"AGENT_SANDBOX_NET asks for 'none'"* ]]
  TEST_PRESET="" run_engine AGENT_SANDBOX_SECCOMP=off -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"seccomp = on"* ]]
  release_bg
}

@test "an IDLE keeper whose policy differs is replaced, not refused: nothing is joined to keep it for" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=600 -- asb --preset isolated claude --version # wait-ok: a margin, never waited out; the test ends the keeper itself
  release_bg
  local spid
  read -r spid _ <"$SBOX/keeper/id" # still there, in its grace
  run_engine -- asb --preset inherit claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ] # a launch of its own
  [[ "$output" != *"cannot change"* ]]
  [ ! -d "/proc/$spid" ] # the idle one was ended
}

@test "an idle keeper of another policy is not stopped for a launch a bubblewrap below 0.12.0 refuses" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=600 -- asb --preset isolated claude --version # wait-ok: a margin, never waited out; the test ends the keeper itself
  release_bg
  local spid
  read -r spid _ <"$SBOX/keeper/id" # still there, in its grace
  run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb --preset inherit claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"bubblewrap 0.11.1 ($H/bin/bwrap) is below 0.12.0"* ]]
  [ ! -s "$H/argv" ]
  [ -d "/proc/$spid" ] # the idle one runs on
  [ ! -e "$SBOX/keeper/stop" ]
  run_engine -- asb --shutdown claude
  [ "$status" -eq 0 ]
}

# The agent binary is part of a running role's policy: the keeper binds the one it
# launched with, and another does not exist inside (measured by tests/live/seccomp.bats:
# a join found nothing at its binary's path, exit 127).
other_agent() { # a second claude, as an update or another install would give
  mkdir -p "$H/other"
  printf '#!/usr/bin/env bash\necho other-agent\n' >"$H/other/claude"
  chmod +x "$H/other/claude"
}

@test "a join that runs another agent binary than its busy keeper's is refused, naming both" {
  other_agent
  engine_bg -- asb claude --version
  run_engine -- asb "$H/other/claude" --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"running with agent = $BIN, and this launch's agent asks for '$H/other/claude'"* ]]
  [ ! -s "$H/join" ]
  release_bg
}

@test "a BUSY keeper refuses a launch by name after asb --install moved current (#6): it runs the version it started with" {
  other_agent
  engine_bg -- asb claude --version
  local new="${STUB_AGENT_DIR%/*}/2.1.301"
  mkdir -p "$new"
  cp "$H/other/claude" "$new/claude"
  ln -sfn 2.1.301 "${STUB_AGENT_DIR%/*}/current"
  run_engine -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"running with agent = $BIN (claude 2.1.300), and this launch's agent asks for '$new/claude' (claude 2.1.301)"* ]]
  [ ! -s "$H/join" ]
  release_bg
}

@test "an IDLE keeper is replaced by a launch with another agent binary: an update just works" {
  other_agent
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=600 -- asb claude --version # wait-ok: a margin, never waited out; the test ends the keeper itself
  release_bg
  local spid
  read -r spid _ <"$SBOX/keeper/id"
  # `asb --install claude@2.1.301` moved current (#6)
  local new="${STUB_AGENT_DIR%/*}/2.1.301"
  mkdir -p "$new"
  cp "$H/other/claude" "$new/claude"
  ln -sfn 2.1.301 "${STUB_AGENT_DIR%/*}/current"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ] # a launch of its own
  argv_has --ro-bind "$new" "$new"
  [ "${JOINV[0]}" = "$new/claude" ]
  [ ! -d "/proc/$spid" ]
}

@test "--exec is not compared on the agent binary: it runs a command of its own" {
  other_agent
  engine_bg -- asb claude --version
  run_engine PATH="$H/other:$H/bin:/usr/bin:/bin" -- asb --profile claude --exec true
  [ "$status" -eq 0 ]
  [ -s "$H/join" ] # joined
  release_bg
}

@test "an IDLE keeper started under a different dot-file is replaced too, without a warning" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=600 -- asb claude --version # wait-ok: a margin, never waited out; the test ends the keeper itself
  release_bg
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ]
  [[ "$output" != *"has changed"* ]]
}

@test "an IDLE keeper with the same policy is joined within its grace" {
  engine_bg AGENT_SANDBOX_KEEPER_GRACE=600 -- asb claude --version # wait-ok: a margin, never waited out; the test ends the keeper itself
  release_bg
  local spid
  read -r spid _ <"$SBOX/keeper/id"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ ! -s "$H/argv" ] # joined, nothing built
  # End it as a reset would, rather than leave it waiting out its grace. (Killing the
  # supervisor would orphan the stub's payload: only the real bwrap dies with it.)
  : >"$SBOX/keeper/stop"
  kill -USR1 "$spid"
  wait_until -m "the supervisor ended" test ! -d "/proc/$spid"
  [ ! -d "/proc/$spid" ]
}

@test "a listed grant the keeper does not have is refused; one it has joins" {
  engine_bg AGENT_SANDBOX_FORWARD="ONE TWO" -- asb --allow pypi.org --allow .example.org claude --version
  run_engine AGENT_SANDBOX_FORWARD=ONE -- asb --allow pypi.org claude --version
  [ "$status" -eq 0 ]
  run_engine AGENT_SANDBOX_FORWARD="ONE THREE" -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"AGENT_SANDBOX_FORWARD THREE is not part of its policy (forward: "*"ONE"* ]]
  run_engine -- asb --allow evil.example claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"--allow evil.example is not part of its policy (allow: "*"pypi.org"*"(or \`asb --role default --shutdown claude\` from any terminal"* ]]
  release_bg
}

@test "an agent port's address is in the keeper's policy: a join naming the port with another address is refused, the same token joins (#335)" {
  engine_bg -- asb --agent-port 0.0.0.0:2222 --agent-port 8000 claude --version
  grep -qx $'+agent-port\t0.0.0.0:2222\t--agent-port' "$SBOX/keeper/policy"
  grep -qx $'+agent-port\t8000\t--agent-port' "$SBOX/keeper/policy"
  run_engine -- asb --agent-port 0.0.0.0:2222 claude --version
  [ "$status" -eq 0 ]
  run_engine -- asb --agent-port 127.0.0.1:8000 claude --version # the bare port's other spelling
  [ "$status" -eq 0 ]
  run_engine -- asb --agent-port 2222 claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"--agent-port/AGENT_SANDBOX_AGENT_PORTS 2222 is not part of its policy (agent-port: 0.0.0.0:2222, 8000)"* ]]
  run_engine AGENT_SANDBOX_AGENT_PORTS=192.0.2.153:2222 -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"192.0.2.153:2222 is not part of its policy"* ]]
  release_bg
}

@test "the policy a join is checked against is the keeper's own record of it" {
  engine_bg -- asb --preset isolated claude --version
  grep -qx $'preset\tisolated\t--preset' "$SBOX/keeper/policy"
  grep -q $'^connect:skills\town\t' "$SBOX/keeper/policy"
  grep -qx -- '-' "$SBOX/keeper/dotfile" # no approved dot-file
  release_bg
  [ ! -e "$SBOX/keeper" ] # and it is gone with the keeper
}

@test "a changed dot-file warns and joins; the running keeper's policy stands" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb claude --version
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: role 'default': .agent-sandbox has changed since this role's keeper started. Joining it under the policy it started with (1 other session of it still joined); the change applies at the next keeper, once nothing is joined. To apply it now, end the role from any terminal: asb --role default --shutdown claude, then launch it again."* ]]
  [ -s "$H/join" ]
  release_bg
}

@test "a join named by --role reads the keeper's copy of the dot-file: an unapproved edit does not refuse it" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  cp "$PROJ/.agent-sandbox" "$H/approved"
  engine_bg -- asb --role r claude --version
  local rsb="${SBOX%/default}/r"
  cmp "$rsb/keeper/dotfile.copy" "$H/approved"
  printf '[connect]\nskills = own native\n[net]\nmode = none\n' >"$PROJ/.agent-sandbox" # not approved
  TEST_PRESET="" run_engine -- asb --role r claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'r': .agent-sandbox, or a purpose file it names, is not approved as it is now. Joining it under the policy it started with"* ]]
  [[ "$output" != *"Refusing to launch"* ]]
  [ -s "$H/join" ]
  release_bg
}

@test "without --role, an unapproved edit still refuses a join: the role would come from that file" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb claude --version
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"changed since you approved it"* ]]
  [ ! -s "$H/join" ]
  release_bg
}

@test "once the keeper has ended, the unapproved edit refuses a launch named by --role too" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb --role r claude --version
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox"
  release_bg
  run_engine -- asb --role r claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"changed since you approved it"* ]]
  [ ! -s "$H/argv" ]
}

@test "a keeper started with no approved dot-file keeps no copy, and its joins read none" {
  engine_bg -- asb --role r claude --version
  [ ! -e "${SBOX%/default}/r/keeper/dotfile.copy" ]
  printf '[connect]\nskills = own native\n' >"$PROJ/.agent-sandbox" # present, never approved
  run_engine -- asb --role r claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/join" ]
  release_bg
}

@test "an unchanged dot-file says nothing" {
  printf '[connect]\nskills = read-only native\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb claude --version
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"has changed"* ]]
  release_bg
}

@test "a join's own --settings get their own file beside the keeper's briefing, removed afterwards" {
  engine_bg -- asb claude --version
  local sess
  sess="$(cat "$SBOX/keeper/session")"
  [ -d "$sess/briefing" ]
  # A join stub that snapshots its own settings file while joined.
  cat >"$H/bin/join-stub.py" <<'STUB'
import glob, os, shutil, sys
with open(os.environ["JOIN_DUMP"], "w") as fh:
    for a in sys.argv[1:]:
        fh.write(a + "\n")
for f in glob.glob(os.environ["SESS"] + "/briefing/join.*/settings.json"):
    shutil.copy(f, os.environ["SNAP"])
STUB
  run_engine SESS="$sess" SNAP="$H/snap.json" -- asb claude --settings '{"x":1}' --version
  [ "$status" -eq 0 ]
  [[ "${JOINB[1]}" == /run/agent-sandbox/join.*/settings.json ]]
  [ "${JOINV[*]:1}" = --version ] # theirs merged into it, and off the line
  grep -q '"x": 1' "$H/snap.json"
  grep -q 'hook-SessionStart.json' "$H/snap.json"
  [ -z "$(find "$sess/briefing" -name 'join.*')" ]
  release_bg
}

@test "keeper start makes the role's summary directory; a join's Stop hook has the summary rule only where its keeper bound that directory (#314)" {
  engine_bg -- asb claude --version
  [ -d "$SBOX/summary" ]
  local sess
  sess="$(cat "$SBOX/keeper/session")"
  [ -d "$sess/briefing/summary" ]
  cat >"$H/bin/join-stub.py" <<'STUB'
import glob, os, shutil, sys
for f in glob.glob(os.environ["SESS"] + "/briefing/join.*/settings.json"):
    shutil.copy(f, os.environ["SNAP"])
STUB
  run_engine SESS="$sess" SNAP="$H/snap.json" -- asb claude --continue
  [ "$status" -eq 0 ]
  grep -qE '"AGENT_SANDBOX_SUMMARY=/run/agent-sandbox/summary/line bash /run/agent-sandbox/join\.[0-9]+/state-hook\.sh Stop off"' "$H/snap.json"
  # a keeper started without the bind (an older engine's): no rule for its joins
  rmdir "$sess/briefing/summary"
  rm -f "$H/snap.json"
  run_engine SESS="$sess" SNAP="$H/snap.json" -- asb claude --continue
  [ "$status" -eq 0 ]
  grep -q 'state-hook.sh Stop' "$H/snap.json"
  run ! grep -q AGENT_SANDBOX_SUMMARY "$H/snap.json"
  release_bg
}

@test "different roles are different keepers" {
  engine_bg -- asb --role one claude --version
  run_engine -- asb --role two --preset isolated claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ] # a launch of its own, not a join refused for its preset
  release_bg
}

@test "the session directory is the keeper's: its owner is the supervisor, not the engine that made it" {
  engine_bg -- asb claude --version
  local sess pid spid
  sess="$(cat "$SBOX/keeper/session")"
  read -r pid _ <"$sess/owner.id"
  read -r spid _ <"$SBOX/keeper/id"
  [ "$pid" = "$spid" ]
  release_bg
  [ ! -e "$sess" ] # cleaned up when the keeper ended
}

@test "a launch that cannot start reports the launch's own status and leaves no record" {
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
exit 3
STUB
  run_engine -- asb claude --version
  [ "$status" -eq 3 ]
  [[ "$output" == *"the sandbox did not start (exit 3)"* ]]
  [ ! -e "$SBOX/keeper" ]
  [[ "$output" != *"without the sandbox"* ]] # 3 is not bwrap missing
}

@test "the keeper lock is not left held: a second launch after a failed one starts" {
  cp "$H/bin/bwrap" "$H/bwrap.working"
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
exit 3
STUB
  run_engine -- asb claude --version
  [ "$status" -eq 3 ]
  cp "$H/bwrap.working" "$H/bin/bwrap"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
}

# The proxy CA's bind is one file, and a host that replaces that file by a rename (a
# ca-certificates upgrade) detaches it under a running role (_as_ca_check). The stub
# keeper runs where the suite runs, and a recorded bundle path nothing is mounted at is
# what a role whose bind was detached looks like from outside.
@test "a join into a role whose CA bind is gone says so, loud, with the --shutdown that fixes it, and joins" {
  make_fake_ca "$H/ca.pem"
  engine_bg AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  local bundle
  bundle="$(cut -f1 "$SBOX/keeper/ca")" # the system bundle the bind is over
  [ "$(grep -A1 -xE -- "$H/base/session\.[A-Za-z0-9]+/ca-bundle.crt" "$H/argv.bg" | tail -1)" = "$bundle" ]
  [ "$(cut -f2 "$SBOX/keeper/ca")" = "$(sha256sum "$bundle" | cut -d' ' -f1)" ]
  # Inside a sandbox -- a role running this suite -- the bundle's path IS a mount, that
  # sandbox's own CA bind, which the stub keeper shares. So the record is pointed at a
  # copy of the bundle that no namespace mounts: the bind gone, wherever the suite runs.
  local gone="$H/ca-certificates.crt"
  cp -- "$bundle" "$gone"
  printf '%s\t%s\n' "$gone" "$(cut -f2 "$SBOX/keeper/ca")" >"$SBOX/keeper/ca"
  run_engine AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: warning — role 'default': the host replaced $gone (at "*") and the sandbox lost the proxy's CA -- HTTPS fails until the role is restarted: asb --role default --shutdown claude"* ]]
  [ -s "$H/join" ] # joined all the same
  release_bg
}

@test "a launch the proxy CA was not bound for records no CA bind, and its joins say nothing of one" {
  make_fake_ca "$H/ca.pem"
  TEST_PRESET="" engine_bg AGENT_SANDBOX_NET=none AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ ! -e "$SBOX/keeper/ca" ]
  TEST_PRESET="" run_engine AGENT_SANDBOX_NET=none AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"proxy's CA"* ]]
  release_bg
  engine_bg -- asb claude --version # proxy, but no proxy CA: nothing bound
  [ ! -e "$SBOX/keeper/ca" ]
  run_engine -- asb claude --version
  [[ "$output" != *"the host replaced"* ]]
  release_bg
}

@test "the GPU device list is the keeper's policy: a join whose AGENT_SANDBOX_GPU_DEVICES changes it is refused, one that repeats it joins (#335)" {
  printf '[gpu]\ndevices = /dev/null\n' >"$PROJ/.agent-sandbox"
  trust
  engine_bg -- asb claude --version
  grep -qxF $'gpu-devices\t/dev/null\t[gpu] devices' "$SBOX/keeper/policy"
  run_engine AGENT_SANDBOX_GPU_DEVICES=/dev/zero -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"role 'default' is running with gpu-devices = /dev/null, and AGENT_SANDBOX_GPU_DEVICES asks for '/dev/zero'. A running role's policy cannot change"* ]]
  [ ! -s "$H/join" ]
  run_engine AGENT_SANDBOX_GPU_DEVICES=/dev/null -- asb claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/join" ]
  release_bg
}

@test "a keeper without a GPU list records the default one, and a join naming another is refused (#335)" {
  engine_bg -- asb claude --version
  grep -qxF $'gpu-devices\t/dev/nvidia* /dev/kfd /dev/dri\tdefault' "$SBOX/keeper/policy"
  run_engine AGENT_SANDBOX_GPU_DEVICES=/dev/nvidia1 -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"running with gpu-devices = /dev/nvidia* /dev/kfd /dev/dri, and AGENT_SANDBOX_GPU_DEVICES asks for '/dev/nvidia1'"* ]]
  release_bg
}
