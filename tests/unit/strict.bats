#!/usr/bin/env bats
# strict net mode wiring. The engine drives pasta (isolated netns + userspace
# forward) with an nftables rule allowing only the proxy on the gateway, and
# bwrap shares that netns. A stub pasta on PATH captures what the engine invokes;
# real pasta is never run, so the gateway (which the wrapper reads INSIDE the
# netns) is never resolved here -- the tests assert on the wrapper script the
# engine hands pasta, not a concrete gateway. The missing-tool error paths are
# not unit-tested, since a host with passt installed cannot hide the real
# binaries; docs/network.md and the integration test cover the rest.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  # A stub pasta that records what it was given and then runs the wrapper, as pasta
  # does: the launch is a keeper, which has to come up behind it for the engine to
  # join. A stub `ip` feeds the wrapper the gateway it reads inside the netns.
  cat >"$H/bin/pasta" <<'S'
#!/usr/bin/env bash
set +x
# `pasta --help`: the engine reads it for --hostname, which a 2026 passt has
# (PASTA_HELP_HOSTNAME=1 says this stub does) and a 2024 one does not.
if [ "$1" = --help ]; then
  echo "Usage: pasta [OPTION]... [COMMAND] [ARGS]..."
  [ -n "${PASTA_HELP_HOSTNAME:-}" ] && echo "  -H, --hostname NAME 	Hostname to configure client with"
  # PASTA_HELP_MORE: the rest of the help in later writes, as a long help goes out in
  # more than one; a reader that stops at the match has gone before they are all in, and
  # they die of SIGPIPE. 4 MiB is more than a pipe holds (64 KiB, 1 MiB on 64 KiB pages)
  # plus what a reader takes in its reads up to the match, so that race is lost every
  # time, however slow the host: no pause.
  if [ -n "${PASTA_HELP_MORE:-}" ]; then
    printf '%065536d\n' {1..64}
  fi
  exit 0
fi
if [ -n "${PASTA_DUMP:-}" ]; then
  : >"$PASTA_DUMP"
  for a in "$@"; do printf '%s\n' "$a" >>"$PASTA_DUMP"; done
fi
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done
shift
exec "$@"
S
  cat >"$H/bin/ip" <<'S'
#!/usr/bin/env bash
set +x
[ "$1 $2 $3 $4" = "-4 route show default" ] && echo "default via 10.9.9.1 dev eth0"
exit 0
S
  printf '#!/usr/bin/env bash\nexit 0\n' >"$H/bin/nft"
  chmod +x "$H/bin/pasta" "$H/bin/nft" "$H/bin/ip"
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

@test "strict: pasta owns the netns, the wrapper derives the gateway inside it and builds the nft rule + proxy env there, bwrap shares the net, CA bound, port forwarding off both ways" {
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  local -a P
  mapfile -t P <"$H/pasta_argv"
  has() { printf '%s\n' "${P[@]}" | grep -qxF -- "$1"; }
  grepd() { printf '%s\n' "${P[@]}" | grep -q -- "$1"; }
  has --config-net # pasta owns the netns
  local joined=" ${P[*]} "
  [[ "$joined" == *" -T none "* && "$joined" == *" -U none "* ]] # no host port is mirrored into the netns
  [[ "$joined" == *" -t none "* && "$joined" == *" -u none "* ]] # no sandbox listener is published on the host
  has bwrap                                                      # bwrap is the command pasta execs
  run ! has --share-net                                          # but its options are not on pasta's command line:
  run ! has /etc/ssl/certs/ca-certificates.crt                   # they reach bwrap through a file (--args)
  grep -qx args-fd "$H/argv.via"
  grep -qx -- --share-net "$H/argv"                     # bwrap shares pasta's netns (not the host's)
  grep -qx /etc/ssl/certs/ca-certificates.crt "$H/argv" # CA bound as in proxy mode
  grepd -- '-4 route show default'                      # the gateway is read INSIDE the netns
  grepd 'policy drop'                                   # the firewall drops by default
  grepd 'ip daddr %s tcp dport %s accept'               # allows only the gateway proxy (filled in from $gw, $pport)
  # shellcheck disable=SC2016 # literal \$: these are patterns for the wrapper's own text
  grepd 'pxy="http://\${auth:+\$auth@}\$gw:\$pport"' # proxy URL built inside, gateway + optional per-session token
  # shellcheck disable=SC2016
  grepd 'setenv HTTPS_PROXY "\$pxy"' # proxy env points at that URL
  run ! grepd '10\.9\.9\.1'          # no gateway is baked in on the host side
  run ! grepd '10.0.2.2'             # not the old slirp gateway
  # the CA variables point at the bound bundle as in proxy mode, libmamba's too
  [ "$(setenv_value MAMBA_SSL_VERIFY)" = /etc/ssl/certs/ca-certificates.crt ]
  # loopback is dialled directly, the namespace's own (#6): the proxy refuses it
  [ "$(setenv_value NO_PROXY)" = "127.0.0.1,localhost" ]
  [ "$(setenv_value no_proxy)" = "127.0.0.1,localhost" ]
}

@test "strict: bwrap runs with no environment of its own, though pasta and the wrapper keep theirs" {
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" SECRETISH=1 -- asb claude --version
  [ "$status" -eq 0 ]
  [ -f "$H/argv.env" ]
  [ ! -s "$H/argv.env" ]
  grep -A1 -x HTTPS_PROXY "$H/argv" | grep -qE '^http://([^@]*@)?10.9.9.1:8888$' # the wrapper's own work still reaches it
}

@test "strict: the --allow token reaches bwrap's proxy URL but never pasta's command line, which the host lists" {
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    -- asb --allow pypi.org claude --version
  [ "$status" -eq 0 ]
  local url
  url="$(grep -A1 -x HTTPS_PROXY "$H/argv" | tail -1)"
  [[ "$url" =~ ^http://[0-9a-f]{32}:x@10\.9\.9\.1:8888$ ]]
  local tok="${url#http://}"
  tok="${tok%%:*}"
  run ! grep -qF -- "$tok" "$H/pasta_argv"
}

@test "strict: --host-port/--agent-port, the knobs and a trusted [net] section open exactly those TCP ports in pasta; none closes a direction" {
  printf '[net]\nhost-port = 11434\nagent-port = 3000   # vite\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_HOST_PORTS="5432, 11434" -- asb --host-port 5432 --agent-port 8000 claude --version
  [ "$status" -eq 0 ]
  pasta_argv
  [[ "$JOINED" == *" -T 5432,11434 "* ]]                         # flags, knob, dot-file: a union, deduplicated
  [[ "$JOINED" == *" -t 127.0.0.1/8000,3000 "* ]]                # published on the host's loopback only
  [[ "$JOINED" == *" -U none "* && "$JOINED" == *" -u none "* ]] # UDP stays off
  [[ "$output" == *"host ports the sandbox may reach at 127.0.0.1: 5432 11434"* ]]
  [[ "$output" == *"agent ports published at the host's 127.0.0.1: 8000 3000"* ]]
  # none anywhere closes that direction for the session, whatever the others list
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_AGENT_PORTS=none -- asb --host-port none --agent-port 8000 claude --version
  [ "$status" -eq 0 ]
  pasta_argv
  [[ "$JOINED" == *" -T none "* && "$JOINED" == *" -t none "* ]]
  [[ "$output" == *"host ports: none this session"* ]]
  [[ "$output" == *"agent ports: none this session"* ]]
}

@test "strict: the host's routes no longer gate the launch; the gateway is resolved inside the netns (with an in-netns refusal if none)" {
  # No `ip` on the host at all: the engine must still reach pasta (it used to
  # refuse here on a host-side gateway guess). The refusal for a gateway-less
  # netns now lives in the wrapper the engine hands pasta.
  rm -f "$H/bin/ip"
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/pasta_argv" ]                                                 # pasta WAS invoked
  grep -q 'no IPv4 gateway inside the network namespace' "$H/pasta_argv" # the wrapper refuses if the netns has none
}

@test "strict: --ssh-unrestricted is refused (the firewall must pin named hosts), before any agent starts" {
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_SESSION_BASE="$H/base" -- asb --ssh-unrestricted claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"--ssh-unrestricted is not supported in strict mode"* ]]
  [ -z "$(find "$H/base" -name agent.sock 2>/dev/null)" ] # no agent socket created
  [ ! -e "$H/pasta_argv" ] || [ ! -s "$H/pasta_argv" ]    # pasta never invoked
}

@test "strict: --ssh HOST opens a firewall pinhole to the host's resolved IPv4(s) and binds an /etc/hosts mapping" {
  # Stub the ssh toolchain and name resolution so _as_ssh_setup succeeds without
  # a real agent or a trusted key; the engine's pasta argv is the contract.
  cat >"$H/bin/ssh" <<'X'
#!/usr/bin/env bash
set +x
[[ "$1" == -G ]] && { printf 'hostname %s
user tester
port 22
' "${2:-h}"; exit 0; }
exit 0
X
  printf '#!/usr/bin/env bash
exit 0
' >"$H/bin/ssh-keygen" # ssh-keygen -F: host key "found"
  printf '#!/usr/bin/env bash
exit 0
' >"$H/bin/ssh-add"
  cat >"$H/bin/ssh-agent" <<'X'
#!/usr/bin/env bash
set +x
sock=""; while [[ $# -gt 0 ]]; do [[ "$1" == -a ]] && sock="$2"; shift; done
: >"$sock" 2>/dev/null
echo "SSH_AGENT_PID=99999; export SSH_AGENT_PID;"
X
  cat >"$H/bin/getent" <<'X'
#!/usr/bin/env bash
set +x
[[ "$1" == ahostsv4 ]] && { printf '10.20.30.40 STREAM %s
10.20.30.41 STREAM %s
' "$2" "$2"; exit 0; }
[[ "$1 $2" == "passwd 0" ]] && { echo "root:x:0:0:root:/root:/bin/bash"; exit 0; }
exit 2
X
  chmod +x "$H/bin/ssh" "$H/bin/ssh-keygen" "$H/bin/ssh-add" "$H/bin/ssh-agent" "$H/bin/getent"
  mkdir -p "$H/home/.ssh"
  : >"$H/home/.ssh/known_hosts"
  : >"$H/key"
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_SESSION_BASE="$H/base" -- asb --ssh git.example --ssh-key "$H/key" claude --version
  [ "$status" -eq 0 ]
  # bwrap's options reach it through a file, not pasta's command line
  mapfile -t P <"$H/argv"
  JOINED=" ${P[*]} "
  # both resolved IPs pinned on port 22, spliced into the ruleset
  grep -q 'ip daddr 10.20.30.40 tcp dport 22 accept' "$H/pasta_argv"
  grep -q 'ip daddr 10.20.30.41 tcp dport 22 accept' "$H/pasta_argv"
  [[ "$JOINED" == *" --ro-bind "*"/etc-hosts /etc/hosts "* ]] # /etc/hosts injected
  [[ "$JOINED" == *" SSH_AUTH_SOCK "* ]]                      # the agent socket is still bound
  # known_hosts is bound both at $HOME/.ssh and at uid 0's home, because in strict
  # the agent is uid 0 and ssh resolves ~ to root's home, not $HOME
  [[ "$JOINED" == *" --ro-bind $H/home/.ssh/known_hosts $H/home/.ssh/known_hosts "* ]]
  [[ "$JOINED" == *" --ro-bind $H/home/.ssh/known_hosts /root/.ssh/known_hosts "* ]]
  # both resolved IPs reported for the name (the /etc-hosts file is torn down
  # with the session dir; the bind above and these lines prove it)
  [[ "$output" == *"git.example reachable at 10.20.30.40 10.20.30.41 on port 22"* ]]
}

@test "strict: an .agent-sandbox [ssh] host gets the pinhole and the /etc/hosts line an --ssh host gets" {
  make_ssh_stubs
  cat >"$H/bin/getent" <<'X'
#!/usr/bin/env bash
set +x
[[ "$1" == ahostsv4 ]] && { printf '10.20.30.40 STREAM %s\n' "$2"; exit 0; }
[[ "$1 $2" == "passwd 0" ]] && { echo "root:x:0:0:root:/root:/bin/bash"; exit 0; }
exit 2
X
  chmod +x "$H/bin/getent"
  printf '[ssh]\ngit.example\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_SESSION_BASE="$H/base" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -q 'ip daddr 10.20.30.40 tcp dport 22 accept' "$H/pasta_argv"
  mapfile -t P <"$H/argv"
  [[ " ${P[*]} " == *" --ro-bind "*"/etc-hosts /etc/hosts "* ]]
  [[ "$output" == *"git.example reachable at 10.20.30.40 on port 22"* ]]
}

@test "strict: the proxy env survives --clearenv (set after it), so the agent gets HTTPS_PROXY" {
  # The stubs above only record pasta's argv; here pasta actually runs the wrapper
  # body so we see the argv bwrap really receives. A stub 'ip' feeds the gateway
  # the wrapper reads inside the netns; the harness stub bwrap records that argv.
  cat >"$H/bin/pasta" <<'S'
#!/usr/bin/env bash
set +x
# Skip pasta's own options up to the first '--', then run the wrapper it was given.
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done
shift
exec "$@"
S
  cat >"$H/bin/ip" <<'S'
#!/usr/bin/env bash
set +x
# Enough for the wrapper's `ip -4 route show default`.
[ "$1 $2 $3 $4" = "-4 route show default" ] && echo "default via 10.9.9.1 dev eth0"
exit 0
S
  chmod +x "$H/bin/pasta" "$H/bin/ip"

  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  local -a ARGV
  mapfile -t ARGV <"$H/argv" # what the real bwrap would have received
  argv_has --clearenv
  argv_has --setenv # the proxy env made it into bwrap's argv
  local ci hi
  ci="$(argv_index --clearenv)"
  # index of the HTTPS_PROXY value (the token '--setenv' then 'HTTPS_PROXY' then URL)
  hi=""
  for ((i = 0; i < ${#ARGV[@]}; i++)); do
    [[ "${ARGV[i]}" == HTTPS_PROXY ]] && hi=$i && break
  done
  [ -n "$hi" ]                                     # HTTPS_PROXY is present at all
  [ "$hi" -gt "$ci" ]                              # ...and AFTER --clearenv, so it is not wiped
  [[ "${ARGV[hi + 1]}" == http://*10.9.9.1:8888 ]] # points at the gateway proxy
}

@test "strict: the wrapper opens the seccomp filter on fd 10 for bwrap when AGENT_SANDBOX_SECCOMP=on" {
  cat >"$H/bin/pasta" <<'S'
#!/usr/bin/env bash
set +x
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done
shift
exec "$@"
S
  cat >"$H/bin/ip" <<'S'
#!/usr/bin/env bash
set +x
[ "$1 $2 $3 $4" = "-4 route show default" ] && echo "default via 10.9.9.1 dev eth0"
exit 0
S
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
  chmod +x "$H/bin/pasta" "$H/bin/ip" "$H/bin/bwrap"
  mkdir -p "$H/seccomp"
  printf 'not-a-real-bpf' >"$H/seccomp/$(uname -m).bpf"
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_SECCOMP=on AGENT_SANDBOX_SECCOMP_DIR="$H/seccomp" -- asb claude --version
  [ "$status" -eq 0 ]
  local -a ARGV
  mapfile -t ARGV <"$H/argv"
  argv_has --seccomp 10 # the flag reached bwrap through pasta
  # and the wrapper opened the filter on fd 10: the keeper's copy of it (seccomp.bats)
  local proj
  proj="$(cd "$H/proj" && pwd -P)"
  [ "$(cat "$H/argv.fd10")" = "$H/home/.local/state/agent-sandbox/claude/${proj//[^A-Za-z0-9-]/-}/default/keeper/seccomp.bpf" ]
  [ "$(cat "$H/argv.fd10.bytes")" = not-a-real-bpf ]
}

@test "strict: the nft rule and the proxy URL carry the proxy's port: 8888, install.sh's recorded one, the knob's (#335)" {
  # an nft that keeps the ruleset it is given
  printf '#!/usr/bin/env bash\ncat >"%s/nft.rules"\n' "$H" >"$H/bin/nft"
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qx '  ip daddr 10.9.9.1 tcp dport 8888 accept' "$H/nft.rules"
  [[ "$(grep -A1 -x HTTPS_PROXY "$H/argv" | tail -1)" =~ ^http://[0-9a-f]{32}:x@10\.9\.9\.1:8888$ ]]
  mkdir -p "$H/home/.config/agent-sandbox"
  printf '8890\n' >"$H/home/.config/agent-sandbox/proxy-port"
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qx '  ip daddr 10.9.9.1 tcp dport 8890 accept' "$H/nft.rules"
  run ! grep -q 8888 "$H/nft.rules"
  [[ "$(grep -A1 -x HTTPS_PROXY "$H/argv" | tail -1)" =~ ^http://[0-9a-f]{32}:x@10\.9\.9\.1:8890$ ]]
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_PROXY_PORT=9123 -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qx '  ip daddr 10.9.9.1 tcp dport 9123 accept' "$H/nft.rules"
  [[ "$(grep -A1 -x HTTPS_PROXY "$H/argv" | tail -1)" =~ ^http://[0-9a-f]{32}:x@10\.9\.9\.1:9123$ ]]
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_PROXY_PORT=x -- asb claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"AGENT_SANDBOX_PROXY_PORT=x: expected a port, 1024-65535"* ]]
}

@test "strict: --agent-port ADDR:PORT publishes at that address, one pasta -t per address; the chain lets out replies on those ports only; said per port (#335)" {
  # an nft that keeps the ruleset it is given
  printf '#!/usr/bin/env bash\ncat >"%s/nft.rules"\n' "$H" >"$H/bin/nft"
  printf '[net]\nagent-port = 0.0.0.0:2222\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    AGENT_SANDBOX_AGENT_PORTS="192.168.7.9:4000" -- asb --agent-port 8000 --agent-port 127.0.0.1:3000 --agent-port 0.0.0.0:2223 claude --version
  [ "$status" -eq 0 ]
  mapfile -t P <"$H/pasta_argv"
  [[ " ${P[*]} " == *" -t 127.0.0.1/8000,3000 -t 0.0.0.0/2223,2222 -t 192.168.7.9/4000 -u none "* ]]
  [[ "$output" == *"agent ports published at the host's 127.0.0.1: 8000 3000"* ]]
  [[ "$output" == *"strict: agent port 2222 published at 0.0.0.0:2222 -- every address of this host, reachable from the network (the host's firewall is yours)"* ]]
  [[ "$output" == *"strict: agent port 2223 published at 0.0.0.0:2223 -- every address of this host"* ]]
  [[ "$output" == *"strict: agent port 4000 published at 192.168.7.9:4000 -- that address of this host, reachable from wherever it is (the host's firewall is yours)"* ]]
  # replies on the ports published at an address, and only what is established on them
  grep -qx '  tcp sport { 2223, 4000, 2222 } ct state established accept' "$H/nft.rules"
  [ "$(grep -c 'sport' "$H/nft.rules")" -eq 1 ]
  # bare ports only: the chain and the -t spec are today's
  printf '[net]\nagent-port = 8000\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" \
    -- asb --agent-port 8000 claude --version
  [ "$status" -eq 0 ]
  mapfile -t P <"$H/pasta_argv"
  [[ " ${P[*]} " == *" -U none -t 127.0.0.1/8000 -u none "* ]]
  run ! grep -q sport "$H/nft.rules"
  [[ "$output" != *"reachable from"* ]]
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

@test "strict: a pasta that knows --hostname is told the host's name, so the namespace is not renamed pasta-<host> as a 2026 passt does by default" {
  run_engine PASTA_DUMP="$H/pasta_argv" PASTA_HELP_HOSTNAME=1 AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  local -a P
  mapfile -t P <"$H/pasta_argv"
  local joined=" ${P[*]} "
  [[ "$joined" == *" --hostname $(uname -n) -- "* ]]
}

@test "strict: --hostname early in a pasta help written in two writes is still seen: the help is read whole, not stopped at the match" {
  run_engine PASTA_DUMP="$H/pasta_argv" PASTA_HELP_HOSTNAME=1 PASTA_HELP_MORE=1 AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  local -a P
  mapfile -t P <"$H/pasta_argv"
  local joined=" ${P[*]} "
  [[ "$joined" == *" --hostname $(uname -n) -- "* ]]
}

@test "strict: a pasta without --hostname (the 2024 passt) is given no such option" {
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb claude --version
  [ "$status" -eq 0 ]
  run ! grep -qx -- --hostname "$H/pasta_argv"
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
