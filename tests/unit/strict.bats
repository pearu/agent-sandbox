#!/usr/bin/env bats
# strict net mode, by whole launches: what pasta is given (an isolated network namespace, forwarded in userspace), what
# the firewall lets out there, and that bwrap shares that namespace with the proxy at its gateway. pasta, nft and bwrap
# are stand-ins (strict_stubs), so nothing here shows that the real ones do as they are told:
# tests/integration/strict.bats does. What refuses such a launch is in network-launch.bats.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  strict_stubs
  make_fake_ca "$H/ca.pem"
  PROJ="$(cd "$H/proj" && pwd -P)"
}

# Record approval of the project's .agent-sandbox the way --trust would.
trust() {
  local t="$H/home/.config/agent-sandbox/trust"
  mkdir -p "$t"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 >"$t/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

pasta_argv() {
  mapfile -t P <"$H/pasta_argv"
  JOINED=" ${P[*]} "
}

@test "strict: pasta owns the netns and forwards no port either way; the firewall inside drops all but the proxy at the gateway; bwrap shares the net, with the proxy's address there and its CA" {
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  pasta_argv
  [[ "$JOINED" == " --config-net --quiet -T none -U none -t none -u none -- /bin/sh -c exec \"\$@\" sh "* ]]
  # bwrap's options are not on pasta's command line, which the host lists: they reach it through a file
  [[ "$JOINED" != *" --share-net "* && "$JOINED" != *ca-certificates.crt* ]]
  grep -qx args-fd "$H/argv.via"
  grep -qx -- --share-net "$H/argv"                     # bwrap shares pasta's netns (not the host's)
  grep -qx /etc/ssl/certs/ca-certificates.crt "$H/argv" # CA bound as in proxy mode
  # no gateway is baked in on the host side: it is the namespace's
  [[ "$JOINED" != *10.9.9.1* ]]
  diff - "$H/nft.rules" <<'R'
define gateway = 10.9.9.1
table inet agent_sandbox {
 chain output {
  type filter hook output priority 0; policy drop
  oifname "lo" accept
  ip daddr $gateway tcp dport 8888 accept
 }
}
R
  local v
  for v in HTTP_PROXY HTTPS_PROXY http_proxy https_proxy; do [[ "$(setenv_value $v)" =~ ^http://[0-9a-f]{32}:x@10\.9\.9\.1:8888$ ]]; done
  # the CA variables point at the bound bundle as in proxy mode, libmamba's too
  [ "$(setenv_value MAMBA_SSL_VERIFY)" = /etc/ssl/certs/ca-certificates.crt ]
  # loopback is dialled directly, the namespace's own (#6): the proxy refuses it
  [ "$(setenv_value NO_PROXY)" = "127.0.0.1,localhost" ]
  [ "$(setenv_value no_proxy)" = "127.0.0.1,localhost" ]
}

@test "strict: neither pasta nor bwrap has anything of the caller's environment" {
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" SECRETISH=1 -- asb claude --version
  [ "$status" -eq 0 ]
  [ -f "$H/argv.env" ]
  [ ! -s "$H/argv.env" ]
  run ! grep -vxE 'PWD|SHLVL|_' "$H/pasta_env"
  grep -A1 -x HTTPS_PROXY "$H/argv" | grep -qE '^http://([^@]*@)?10.9.9.1:8888$'
}

@test "strict: --host-port/--agent-port, the knobs and a trusted [net] section open exactly those TCP ports in pasta; none closes a direction" {
  printf '[net]\nhost-port = 11434\nagent-port = 3000   # vite\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_HOST_PORTS="5432, 11434" -- asb --host-port 5432 --agent-port 8000 claude --version
  [ "$status" -eq 0 ]
  pasta_argv
  [[ "$JOINED" == *" -T 5432,11434 "* ]]                         # flags, knob, dot-file: a union, deduplicated
  [[ "$JOINED" == *" -t 127.0.0.1/8000,3000 "* ]]                # published on the host's loopback only
  [[ "$JOINED" == *" -U none "* && "$JOINED" == *" -u none "* ]] # UDP stays off
  [[ "$output" == *"host ports the sandbox may reach at 127.0.0.1: 5432 11434"* ]]
  [[ "$output" == *"agent ports published at the host's 127.0.0.1: 8000 3000"* ]]
  # none anywhere closes that direction for the session, whatever the others list
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_AGENT_PORTS=none -- asb --host-port none --agent-port 8000 claude --version
  [ "$status" -eq 0 ]
  pasta_argv
  [[ "$JOINED" == *" -T none "* && "$JOINED" == *" -t none "* ]]
  [[ "$output" == *"host ports: none this session"* ]]
  [[ "$output" == *"agent ports: none this session"* ]]
}

@test "strict: bwrap reads the keeper's copy of the seccomp filter, through pasta" {
  mkdir -p "$H/seccomp"
  printf 'not-a-real-bpf' >"$H/seccomp/$(uname -m).bpf"
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_SECCOMP=on AGENT_SANDBOX_SECCOMP_DIR="$H/seccomp" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --seccomp "$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/default/keeper/seccomp.bpf"
  [ "$(cat "$H/argv.filter")" = not-a-real-bpf ]
}

@test "strict: the briefing names where each agent port is published, an address as reachable beyond the host (#335)" {
  # a stub bwrap that copies the session directory out, as briefing.bats's does
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
: >"${BWRAP_DUMP:?}"
for a in "$@"; do printf '%s\n' "$a" >>"$BWRAP_DUMP"; done
mkdir -p "$BWRAP_COPY"
cp -r "$AGENT_SANDBOX_SESSION_BASE"/session.*/. "$BWRAP_COPY"/.. 2>/dev/null || true
. "${0%/*}/keeper-tail"
STUB
  chmod +x "$H/bin/bwrap"
  run_engine BWRAP_COPY="$H/copied/briefing" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    -- asb --agent-port 8000 --agent-port 0.0.0.0:2222 --agent-port 192.168.7.9:2223 claude --version
  [ "$status" -eq 0 ]
  grep -qF "ports published to the host: 8000 at the host's 127.0.0.1; 2222 at every address of the host, reachable from the network; 2223 at the host's 192.168.7.9, reachable from wherever that address is." "$H/copied/briefing/briefing.md"
}

# The keeper's watcher (#430, _as_keeper_tie). Here the stub pasta execs the wrapper,
# which execs the stub bwrap, which execs the payload: the launch is one process, the
# supervisor's child, and nothing but the watcher ends it when the supervisor is killed.

teardown() {
  rm -f "$H/hold" 2>/dev/null
  local p
  for p in ${LEFT[@]+"${LEFT[@]}"}; do kill -KILL "$p" 2>/dev/null; done
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  return 0
}

keeper_id() { printf '%s/home/.local/state/agent-sandbox/claude/%s/default/keeper/id' "$H" "${PROJ//[^A-Za-z0-9-]/-}"; }

# live PID -- PID runs (a zombie does not)
live() {
  local st
  { read -r st <"/proc/$1/stat"; } 2>/dev/null || return 1
  st="${st##*) }"
  [[ "${st:0:1}" != Z ]]
}

# gone PID... -- wait until every PID has ended
gone() { wait_until -m "every one ended" none_live "$@"; }

# none_live PID... -- no PID runs; else says which do
none_live() {
  local p left=""
  for p in "$@"; do live "$p" && left+=" $p"; done
  [[ -z "$left" ]] || echo "still running:$left"
  [[ -z "$left" ]]
}

# tie_of PID -- the watcher among PID's children: the fourth word of its command line is
# agent-sandbox-tie
tie_of() {
  local f c
  local -a k a
  for f in /proc/"$1"/task/*/children; do
    k=()
    { read -r -a k <"$f"; } 2>/dev/null || :
    for c in ${k[@]+"${k[@]}"}; do
      a=()
      { mapfile -d '' -t a <"/proc/$c/cmdline"; } 2>/dev/null || :
      [[ "${a[3]:-}" == agent-sandbox-tie ]] && printf '%s\n' "$c" && return 0
    done
  done
  return 1
}

@test "strict: the supervisor killed with -9 takes the launch with it, through its watcher (#430)" {
  LEFT=()
  engine_bg AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_KEEPER_GRACE=600 -- asb claude --version # wait-ok: a margin, never waited out; the test ends the keeper itself
  local spid t w
  read -r spid _ t _ <"$(keeper_id)"
  LEFT+=("$t")
  w="$(tie_of "$spid")"
  LEFT+=("$w")
  live "$t"
  kill -KILL "$spid"
  gone "$t" "$w"
}

@test "strict: a normal end leaves no watcher; the other network modes start none" {
  LEFT=()
  engine_bg AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  local spid t w
  read -r spid _ t _ <"$(keeper_id)"
  w="$(tie_of "$spid")"
  LEFT+=("$t" "$w")
  release_bg
  [ "$BG_STATUS" -eq 0 ]
  gone "$spid" "$t" "$w"
  local mode
  for mode in proxy none; do
    engine_bg AGENT_SANDBOX_NET=$mode AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
    read -r spid _ t _ <"$(keeper_id)"
    LEFT+=("$t")
    run ! tie_of "$spid"
    release_bg
    gone "$spid" "$t"
  done
}
