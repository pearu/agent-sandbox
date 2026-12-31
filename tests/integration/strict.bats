#!/usr/bin/env bats
# strict net mode end to end with the REAL pasta + bwrap + nftables. Something
# must answer TCP on the host's loopback proxy port -- this account's, as
# test_proxy_port reads it (8888 unless install.sh chose another), handed to the
# engine -- the installed proxy if this host has one, else a fake started here;
# a host-only listener sits on 8899. A probe
# inside the sandbox checks the proxy at the gateway, the same
# two ports at 127.0.0.1, and raw egress; meanwhile the test checks from the host
# whether a listener the probe starts inside (8877) is published, and answers. Two scenarios:
# the closed default (nothing but the proxy), and --host-port/--agent-port
# opening exactly the two probe ports. Skips unless pasta can create a namespace
# here (needs passt + its AppArmor profile, or the userns sysctl relaxed) and
# 8899 and 8877 are free. A third publishes 8877 at 0.0.0.0 and fetches it over HTTP
# at the host's own non-loopback address (#335).

# Not in parallel within this file: its tests bind fixed host ports (8877, 8899) and one
# checks that 8877 is NOT published while another publishes it (measured under bats
# --jobs 18).
setup_file() { export BATS_NO_PARALLELIZE_WITHIN_FILE=true; }

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  command -v pasta >/dev/null || skip "pasta (passt) not installed"
  command -v nft >/dev/null || skip "nft (nftables) not installed"
  GW=$(ip route show default 2>/dev/null | sed -n 's/.*via \([0-9.]*\).*/\1/p' | head -1)
  [ -n "$GW" ] || skip "no default-route gateway"
  # Confirm pasta can create a namespace here. When blocked it can leave a stray
  # forwarder; closing fd 3 (bats's pipe) for the probe keeps such a stray from
  # holding the suite open, and the timeout bounds a hang.
  if ! timeout -k 1 "$(scaled 8)" pasta --config-net --quiet -- true >/dev/null 2>&1 3>&-; then
    skip "pasta cannot create a namespace here (needs passt + its AppArmor profile, or the userns sysctl relaxed)"
  fi
  local p
  for p in 8899 8877; do
    (echo >"/dev/tcp/127.0.0.1/$p") 2>/dev/null && skip "port $p already in use"
  done
  make_integration <<'PROBE'
#!/usr/bin/env bash
R="$PWD/report"; : >"$R"; say() { printf '%s=%s\n' "$1" "$2" >>"$R"; }
conn() { python3 -c 'import socket,sys
try:
    s=socket.create_connection((sys.argv[1], int(sys.argv[2])), 4); s.close(); print("REACHED")
except Exception as e:
    print("blocked")' "$1" "$2"; }
word() { python3 -c 'import socket,sys
try:
    print(socket.create_connection((sys.argv[1], int(sys.argv[2])), 4).recv(20).decode() or "none")
except Exception as e:
    print("none")' "$1" "$2"; }
# pasta's default -T auto (the regression guarded against) rescans the host's
# listening ports every second; give it time to show. Nothing marks a rescan, so this is
# a counted fallback: quiet_for's quiet period, scaled on the host (launch_strict's
# RESCAN_QUIET), since the helpers do not load in here.
sleep "${RESCAN_QUIET:-1.5}"
# strict runs bwrap inside pasta's user namespace, where the caller is mapped to
# root; the sandbox must still present the invoking user, as every other mode does
say uid "$(id -u)"
say https_proxy "${HTTPS_PROXY:-<unset>}"   # must be set, or the agent has no route to the API
say proxy_via_gw "$(conn "$GW" "$PP")"
say proxy_via_lo "$(conn 127.0.0.1 "$PP")"
say host_loopback "$(conn 127.0.0.1 8899)"
say host_word "$(word 127.0.0.1 8899)"
say raw_external "$(conn 1.1.1.1 443)"
say net_ifaces "$(ip -brief addr show 2>/dev/null | awk '{printf "%s ", $1}')"
# Listen inside (on PROBE_BIND), tell the test, and hold the sandbox open while
# the test looks for the port on the host; it releases us by creating $PWD/done.
python3 -m http.server 8877 --bind "${PROBE_BIND:-0.0.0.0}" >/dev/null 2>&1 &
# its readiness: until it accepts, by the clock (DEADLINE s, scaled on the host); each
# try is a python start, which paces the poll
end=$((SECONDS + DEADLINE))
while r="$(conn 127.0.0.1 8877)" && [ "$r" != REACHED ] && [ "$SECONDS" -lt "$end" ]; do :; done
say inside_listener "$r"
: >"$PWD/listening"
until [ -e "$PWD/done" ]; do sleep 0.2; done # wait-ok: a process that only has to live
PROBE
  # Host side. The probe only ever TCP-connects to the proxy's port, so the
  # installed proxy serves when this host has one; otherwise a fake that accepts
  # and closes stands in (CI). Plus a listener on 8899 that only the host knows
  # about. The port is this account's (the real HOME's record, or the variable),
  # and launch_strict hands it to the engine, which runs under a throwaway HOME.
  PP="$(test_proxy_port "$HOME")"
  export PP
  PROXY_PID=""
  if ! (echo >"/dev/tcp/127.0.0.1/$PP") 2>/dev/null; then
    python3 -c 'import socketserver,sys
class H(socketserver.BaseRequestHandler):
    def handle(self): pass
socketserver.ThreadingTCPServer.allow_reuse_address=True
socketserver.ThreadingTCPServer(("127.0.0.1",int(sys.argv[1])),H).serve_forever()' "$PP" &
    PROXY_PID=$!
  fi
  python3 -c 'import socketserver
class H(socketserver.BaseRequestHandler):
    def handle(self): self.request.sendall(b"host-only")
socketserver.ThreadingTCPServer.allow_reuse_address=True
socketserver.ThreadingTCPServer(("127.0.0.1",8899),H).serve_forever()' &
  HOSTONLY_PID=$!
  wait_until -m "the proxy's port and 8899 accepting" host_listeners
}

teardown() {
  : >"$IWORK/done" 2>/dev/null
  [ -n "${PROXY_PID:-}" ] && kill "$PROXY_PID" 2>/dev/null
  [ -n "${HOSTONLY_PID:-}" ] && kill "$HOSTONLY_PID" 2>/dev/null
  return 0
}

# host_listeners -- the proxy's port and the host-only 8899 both accept a connect
host_listeners() { (echo >"/dev/tcp/127.0.0.1/$PP") 2>/dev/null && (echo >/dev/tcp/127.0.0.1/8899) 2>/dev/null; }

# listening_or_ended PID -- the probe is listening inside, or the launch (PID) has ended
listening_or_ended() { [ -e "$IWORK/listening" ] || ! kill -0 "$1" 2>/dev/null; }

# conn_host HOST PORT: a TCP connect from the host side -> REACHED | blocked
conn_host() {
  python3 -c 'import socket,sys
try:
    s=socket.create_connection((sys.argv[1], int(sys.argv[2])), 4); s.close(); print("REACHED")
except Exception:
    print("blocked")' "$1" "$2"
}

# http_host HOST PORT: an HTTP GET from the host side -> the status code | blocked. A
# TCP connect is not enough for a published port: pasta accepts on the host by itself,
# whether or not anything inside is reached, so only an answer shows that it is.
http_host() {
  python3 -c 'import sys,urllib.request
try:
    print(urllib.request.urlopen("http://%s:%s/" % (sys.argv[1], sys.argv[2]), timeout=5).status)
except Exception:
    print("blocked")' "$1" "$2"
}

# launch_strict [ENGINE FLAGS...]: run the engine in strict mode with the probe,
# in the background rather than with bats' run so the host side can look for
# the published port while the sandbox is alive. Sets RC (engine exit code),
# PUBLISHED (host 127.0.0.1:8877 -> REACHED | blocked), ANSWERED (an HTTP GET of the
# same, http_host) and REPORT. fd 3 is
# closed so a stray pasta cannot hold bats open; the engine's output is echoed
# (bats shows it only when the test fails). PROBE_BIND (default 0.0.0.0) is the
# address the probe's server binds inside. With HTTP_ADDR set, HTTP_PUBLISHED is an
# HTTP GET of HTTP_ADDR:8877 from the host (http_host).
launch_strict() {
  rm -f "$IWORK/report" "$IWORK/listening" "$IWORK/done"
  local quiet deadline
  quiet="$(scaled 1.5)"
  deadline="$(scaled 30)"
  engine_cmd
  (
    cd "$IWORK" && exec env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" TERM=xterm AGENT_SANDBOX_KEEPER_GRACE=0 \
      AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" \
      AGENT_SANDBOX_SESSION_BASE="$I/base" AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_PORT="$PP" \
      AGENT_SANDBOX_FORWARD="GW PROBE_BIND PP RESCAN_QUIET DEADLINE" GW="$GW" PROBE_BIND="${PROBE_BIND:-0.0.0.0}" PP="$PP" \
      RESCAN_QUIET="$quiet" DEADLINE="${deadline%.*}" \
      "${ENGINE_CMD[@]}" "$@" probe run
  ) >"$I/engine.out" 2>&1 3>&- &
  local pid=$!
  # the probe's own waits come first: the rescan quiet and its listener's readiness
  if ! wait_until -t 60 -m "the probe listening inside, or the launch's end" listening_or_ended "$pid"; then
    echo "engine output so far: $(cat "$I/engine.out")"
    return 1
  fi
  # pasta's default -t auto (the other half of the regression) publishes a port
  # bound inside within a second; wait that long so it would show. Only where no agent
  # port is published and PUBLISHED is to be blocked: an explicit -t is in place from
  # pasta's start. Nothing marks a pasta scan, so a counted fallback.
  [[ " $* " == *" --agent-port "* ]] || quiet_for 1.5
  PUBLISHED=$(conn_host 127.0.0.1 8877)
  ANSWERED=$(http_host 127.0.0.1 8877)
  # shellcheck disable=SC2034 # read by the test that sets HTTP_ADDR
  [ -n "${HTTP_ADDR:-}" ] && HTTP_PUBLISHED=$(http_host "$HTTP_ADDR" 8877)
  : >"$IWORK/done"
  RC=0
  wait "$pid" || RC=$?
  echo "engine output: $(cat "$I/engine.out")"
  # shellcheck disable=SC2034 # one of launch_strict's documented outputs; not every test reads it
  declare -gA REPORT=()
  local k v
  # shellcheck disable=SC2034 # (same: filled for callers that want it)
  while IFS='=' read -r k v; do [ -n "$k" ] && REPORT["$k"]="$v"; done <"$IWORK/report" 2>/dev/null || true
  [ -e "$IWORK/listening" ] # the probe ran far enough to listen inside
}

@test "strict: the proxy is reachable at the gateway only; raw egress, host loopback services and publishing sandbox listeners are blocked" {
  launch_strict
  [ "$RC" -eq 0 ]
  [ "$(report uid)" = "$(id -u)" ]                # not 0: pasta's root mapping must not show through
  [ "$(report proxy_via_gw)" = REACHED ]          # gateway:PP -> host proxy, allowed by nft
  [[ "$(report https_proxy)" == http://*:"$PP" ]] # the agent env carries the gateway proxy (survives --clearenv)
  [ "$(report proxy_via_lo)" = blocked ]          # the proxy is reached at the gateway only
  [ "$(report host_loopback)" = blocked ]         # the host-only 127.0.0.1:8899 is not mirrored into the netns
  [ "$(report raw_external)" = blocked ]          # 1.1.1.1:443 dropped by the firewall
  [ "$(report inside_listener)" = REACHED ]       # the sandbox's own loopback works
  [ "$PUBLISHED" = blocked ]                      # the sandbox's 8877 is not published on the host
  [ "$ANSWERED" = blocked ]
  [[ "$(report net_ifaces)" != "lo " ]] # pasta gave the netns a real interface
}

@test "strict: --host-port and --agent-port open exactly those ports; everything else stays blocked" {
  # The server inside binds 127.0.0.1, the common dev-server default.
  PROBE_BIND=127.0.0.1 launch_strict --host-port 8899 --agent-port 8877
  [ "$RC" -eq 0 ]
  [[ "$(cat "$I/engine.out")" == *"host ports the sandbox may reach at 127.0.0.1: 8899"* ]]
  [[ "$(cat "$I/engine.out")" == *"agent ports published at the host's 127.0.0.1: 8877"* ]]
  [ "$(report host_loopback)" = REACHED ] # the opened host port
  [ "$(report host_word)" = host-only ]   # and it is the host's listener that speaks
  [ "$PUBLISHED" = REACHED ]              # the opened agent port, from the host
  [ "$ANSWERED" = 200 ]                   # and it is the server inside that answers
  [ "$(report proxy_via_gw)" = REACHED ]
  [ "$(report proxy_via_lo)" = blocked ] # the proxy's port was not opened
  [ "$(report raw_external)" = blocked ]
}

@test "strict: --agent-port PORT is answered by a server that listens at every address inside, too" {
  PROBE_BIND=0.0.0.0 launch_strict --agent-port 8877
  [ "$RC" -eq 0 ]
  [ "$ANSWERED" = 200 ]
  [ "$(report host_loopback)" = blocked ]
}

@test "strict: --agent-port 0.0.0.0:PORT is reached at the host's own non-loopback address, its answer let out by the chain (#335)" {
  local addr
  addr="$(ip -4 -o addr show scope global 2>/dev/null | awk '{sub(/\/.*/, "", $4); print $4; exit}')"
  [ -n "$addr" ] || skip "this host has no non-loopback IPv4 address"
  HTTP_ADDR="$addr" launch_strict --agent-port 0.0.0.0:8877
  [ "$RC" -eq 0 ]
  [[ "$(cat "$I/engine.out")" == *"agent port 8877 published at 0.0.0.0:8877 -- every address of this host"* ]]
  [ "$HTTP_PUBLISHED" = 200 ]            # an answer from inside, through the host's $addr
  [ "$ANSWERED" = 200 ]                  # 0.0.0.0 covers the loopback too
  [ "$(report raw_external)" = blocked ] # the reply rule opens nothing outward
  [ "$(report host_loopback)" = blocked ]
}
