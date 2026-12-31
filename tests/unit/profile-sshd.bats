#!/usr/bin/env bats
# The sshd profile (#335) and the engine declarations it brought: the generated sshd
# configuration, its refusals, the group file and the read-only binds, a project's
# [env] NAME = VALUE, the [sshd] review lines, the proxy of its own and the session base
# under the role's store. The stub bwrap and pasta of the unit harness; a stub sshd and
# ssh-keygen (a host without openssh-server runs these too), and a stub mitmdump that
# records how it was started and listens where it was told.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  # pasta, ip and nft as tests/unit/strict.bats has them: pasta runs its wrapper, which
  # reads the gateway from `ip` and loads the rule with a stub nft.
  cat >"$H/bin/pasta" <<'S'
#!/usr/bin/env bash
set +x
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
  # sshd: `-t -f CFG` checks a configuration; the stub accepts it (the real one is
  # asked below, where there is one).
  # shellcheck disable=SC2016 # the stub's own $1
  printf '#!/usr/bin/env bash\nset +x\n[ "$1" = -t ] && exit 0\nexit 1\n' >"$H/bin/sshd"
  # ssh-keygen: writes the two files of a key pair, the private one a fresh random line.
  cat >"$H/bin/ssh-keygen" <<'S'
#!/usr/bin/env bash
set +x
f=""
while [ "$#" -gt 0 ]; do [ "$1" = -f ] && f="$2"; shift; done
head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n' >"$f"
echo "ssh-ed25519 AAAA test" >"$f.pub"
S
  # mitmdump: the engine starts it with no environment but HOME, USER, PATH, the session
  # base and PYTHONUNBUFFERED, so the stub reads its mode from a file beside it: listen
  # (default), `exit` (fails at once), `sleep` (never listens: it writes its pid and start
  # time to mitm.pid beside it, then becomes `sleep 60`). It writes its argv and
  # environment beside itself.
  cat >"$H/bin/fake-mitmdump" <<'S'
#!/usr/bin/env bash
set +x
d="${0%/*}"
printf '%s\n' "$@" >"$d/../mitm.argv"
env >"$d/../mitm.env"
mode="$(cat "$d/mitm.mode" 2>/dev/null || echo listen)"
port=""
while [ "$#" -gt 0 ]; do [ "$1" = --listen-port ] && port="$2"; shift; done
case "$mode" in
  exit) echo "fake-mitmdump: failing" >&2; exit 1 ;;
  sleep)
    s="$(cat /proc/$$/stat)" && s="${s##*) }" && set -- $s
    echo "$$ ${20}" >"$d/mitm.pid"
    exec sleep 60 # wait-ok: a process that only has to live
    ;;
esac
exec python3 -c '
import socket, sys
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[1]))); s.listen(8)
while True:
    c, _ = s.accept(); c.close()
' "$port"
S
  chmod +x "$H/bin/pasta" "$H/bin/nft" "$H/bin/ip" "$H/bin/sshd" "$H/bin/ssh-keygen" "$H/bin/fake-mitmdump"
  make_fake_ca "$H/ca.pem"
  mkdir -p "$H/home/.config/agent-sandbox/mitmproxy" "$H/home/.mitmproxy"
  : >"$H/home/.config/agent-sandbox/allowlist_addon.py"
  : >"$H/home/.mitmproxy/mitmproxy-ca.pem"
  ln -s "$H/home/.mitmproxy/mitmproxy-ca.pem" "$H/home/.config/agent-sandbox/mitmproxy/mitmproxy-ca.pem"
  PROJ="$(cd "$H/proj" && pwd -P)"
  printf 'ssh-ed25519 AAAAkey1 someone@there\n' >"$H/keys"
  PORT="$(free_port)"
}

teardown() {
  [[ -n "${LISTENER:-}" ]] && kill "$LISTENER" 2>/dev/null
  true
}

# A TCP port nothing listens on now, nor on the one above it: drawn below the kernel's
# ephemeral range (ip_local_port_range). Never from it: a connection anywhere on the
# machine takes its source port from that range, and a port bound that way is not
# listening, so the engine takes it for free and the proxy then cannot bind it. A port
# from bind(0) is odd and connect() prefers the even ones, so the port above it, the
# one the proxy takes when the account's port is in use, was the likeliest to be held.
free_port() {
  python3 -c '
import random, socket
lo = int(open("/proc/sys/net/ipv4/ip_local_port_range").read().split()[0])
for _ in range(1000):
    p = random.randrange(10000, lo - 1) if lo > 10002 else 0
    try:
        a = socket.socket(); a.bind(("127.0.0.1", p)); p = a.getsockname()[1]
        b = socket.socket(); b.bind(("127.0.0.1", p + 1))
    except OSError:
        continue
    print(p)
    break'
}

# Record approval of the project's .agent-sandbox the way --trust would.
trust() {
  local t="$H/home/.config/agent-sandbox/trust"
  mkdir -p "$t"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 >"$t/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

# policy [EXTRA LINES...] -- a trusted .agent-sandbox for the profile: strict, the keys
# file outside the project, and the lines given (printf %b).
policy() {
  printf '[net]\nmode = strict\n\n[sshd]\nauthorized-keys = %s\n' "$H/keys" >"$PROJ/.agent-sandbox"
  local l
  for l in "$@"; do printf '%b\n' "$l" >>"$PROJ/.agent-sandbox"; done
  trust
}

# The role's store and its sshd directory.
role_dir() {
  local slug
  slug="$(printf '%s' "$PROJ" | sed 's/[^A-Za-z0-9-]/-/g')"
  printf '%s/home/.local/state/agent-sandbox/sshd/%s/%s' "$H" "$slug" "${1:-default}"
}

# sshd_launch [VAR=value ...] -- [ENGINE FLAGS] -- the profile's launch, through the stub
# mitmdump, with the session base the engine picks (the harness's is cleared).
sshd_launch() {
  local -a envs=()
  while [[ $# -gt 0 && "$1" != "--" ]]; do
    envs+=("$1")
    shift
  done
  [[ "${1:-}" == "--" ]] && shift
  run_engine PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_MITMDUMP="$H/bin/fake-mitmdump" \
    AGENT_SANDBOX_PROXY_PORT="$PORT" AGENT_SANDBOX_SESSION_BASE= ${envs[@]+"${envs[@]}"} -- asb --profile sshd "$@"
}

@test "sshd: the generated configuration, line by line; Port from --agent-port, ListenAddress 0.0.0.0; the keys copied; the group file without tty; bound read-only" {
  policy
  sshd_launch -- --agent-port 40123
  [ "$status" -eq 0 ]
  local d cfg
  d="$(role_dir)/sshd"
  cfg="$d/sshd_config"
  [ -f "$cfg" ]
  grep -v '^#' "$cfg" >"$H/cfg.lines"
  local sftp=internal-sftp c
  for c in /usr/lib/openssh/sftp-server /usr/libexec/openssh/sftp-server /usr/lib/ssh/sftp-server \
    /usr/libexec/ssh/sftp-server /usr/libexec/sftp-server /usr/lib/sftp-server; do
    [[ -x "$c" ]] && sftp="$c" && break
  done
  cat >"$H/cfg.want" <<EOF
Port 40123
ListenAddress 0.0.0.0
HostKey "$d/ssh_host_ed25519_key"
AuthorizedKeysFile "$d/authorized_keys"
PidFile none
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitUserEnvironment no
PermitUserRC no
DisableForwarding yes
PermitTunnel no
StrictModes no
Subsystem sftp $sftp
LogLevel VERBOSE
EOF
  diff "$H/cfg.want" "$H/cfg.lines"
  # the keys are a copy, taken at launch, only the owner's to read
  cmp -s "$H/keys" "$d/authorized_keys"
  [ "$(stat -c %a "$d/authorized_keys")" = 600 ]
  [ -s "$d/ssh_host_ed25519_key" ]
  # /etc/group without the tty line, everything else as it is
  run ! grep -q '^tty:' "$d/group"
  diff <(grep -v '^tty:' /etc/group) "$d/group"
  # the declaration's binds, after /etc and $HOME, and the agent's two variables
  argv_has --ro-bind "$d" "$d"
  argv_has --ro-bind "$d/group" /etc/group
  local etc grp
  etc="$(argv_index /etc)" grp="$(argv_index "$d/group")"
  ((etc < grp))
  [ "$(setenv_value AGENT_SANDBOX_SSHD_CONFIG)" = "$cfg" ]
  [ "$(setenv_value AGENT_SANDBOX_SSHD)" = "$H/bin/sshd" ]
  # the agent is the profile's sshd-agent.sh, by its path
  [ "${JOINV[0]}" = "$(readlink -f -- "$(dirname -- "$ENGINE")/profiles/sshd/sshd-agent.sh")" ]
  [ "${#JOINV[@]}" -eq 1 ]
}

@test "sshd: Port from AGENT_SANDBOX_AGENT_PORTS and from [net] agent-port, ListenAddress 0.0.0.0 whatever the token's address; the host key is kept across launches" {
  policy
  sshd_launch AGENT_SANDBOX_AGENT_PORTS=0.0.0.0:40124 --
  [ "$status" -eq 0 ]
  local cfg
  cfg="$(role_dir)/sshd/sshd_config"
  grep -qx 'Port 40124' "$cfg"
  grep -qx 'ListenAddress 0.0.0.0' "$cfg"
  local key1
  key1="$(cat "$(role_dir)/sshd/ssh_host_ed25519_key")"
  printf '[net]\nmode = strict\nagent-port = 192.168.7.7:40125\n\n[sshd]\nauthorized-keys = %s\n' "$H/keys" >"$PROJ/.agent-sandbox"
  trust
  sshd_launch --
  [ "$status" -eq 0 ]
  grep -qx 'Port 40125' "$cfg"
  grep -qx 'ListenAddress 0.0.0.0' "$cfg" # not the token's 192.168.7.7
  [ "$(cat "$(role_dir)/sshd/ssh_host_ed25519_key")" = "$key1" ]
}

@test "sshd: refused without an agent port, with two, outside strict, and without a usable [sshd] authorized-keys" {
  policy
  sshd_launch --
  [ "$status" -ne 0 ]
  [[ "$output" == *"profile sshd needs exactly one agent port, the one sshd listens on (--agent-port [ADDR:]PORT, AGENT_SANDBOX_AGENT_PORTS or [net] agent-port); this launch has 0. Refusing to launch"* ]]
  sshd_launch -- --agent-port 40123 --agent-port 40124
  [ "$status" -ne 0 ]
  [[ "$output" == *"this launch has 2: 40123 40124. Refusing to launch"* ]]
  sshd_launch AGENT_SANDBOX_AGENT_PORTS=none -- --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"this launch has 0"* ]]
  printf '[sshd]\nauthorized-keys = %s\n' "$H/keys" >"$PROJ/.agent-sandbox"
  trust
  sshd_launch -- --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"profile sshd needs the strict network mode ([net] mode = strict, or AGENT_SANDBOX_NET=strict)"* ]]
  printf '[net]\nmode = strict\n' >"$PROJ/.agent-sandbox"
  trust
  sshd_launch -- --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"profile sshd needs [sshd] authorized-keys = PATH in this project's .agent-sandbox"* ]]
  printf '[net]\nmode = strict\n[sshd]\nauthorized-keys = keys\n' >"$PROJ/.agent-sandbox"
  trust
  sshd_launch -- --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"[sshd] authorized-keys = keys is a relative path"* ]]
  printf '[net]\nmode = strict\n[sshd]\nauthorized-keys = %s\n' "$H/no-such-keys" >"$PROJ/.agent-sandbox"
  trust
  sshd_launch -- --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"[sshd] authorized-keys = $H/no-such-keys is not a readable file"* ]]
  policy
  chmod 000 "$H/keys"
  if [[ ! -r "$H/keys" ]]; then # (root reads it anyway)
    sshd_launch -- --agent-port 40123
    [ "$status" -ne 0 ]
    [[ "$output" == *"is not a readable file"* ]]
  fi
  chmod 600 "$H/keys"
  # nothing was started for any of them
  [ ! -e "$H/mitm.argv" ]
}

@test "sshd: a command or arguments are refused; a running role refuses a second launch, naming --shutdown" {
  policy
  sshd_launch -- --agent-port 40123 /usr/sbin/sshd
  [ "$status" -ne 0 ]
  [[ "$output" == *"profile sshd runs sshd itself, with no command and no arguments"* ]]
  engine_bg PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_MITMDUMP="$H/bin/fake-mitmdump" \
    AGENT_SANDBOX_PROXY_PORT="$PORT" -- asb --profile sshd --agent-port 40123
  run_engine AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_MITMDUMP="$H/bin/fake-mitmdump" \
    AGENT_SANDBOX_PROXY_PORT="$PORT" -- asb --profile sshd --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"role 'default' is running already, its sshd with it, and a second sshd cannot listen on its port. End it first: asb --profile sshd --role default --shutdown"* ]]
  [ ! -s "$H/join" ] # nothing was joined
  # --status names the proxy of its own
  run_engine AGENT_SANDBOX_PROXY_PORT="$PORT" -- asb --profile sshd --status
  [ "$status" -eq 0 ]
  [[ "$output" == *"proxy: its own, at 127.0.0.1:$PORT"* ]]
  release_bg
}

@test "sshd: a proxy of its own on the account's port when it is free: the unit's options, the installed addon, the role's session base; the strict chain and the proxy URL use it" {
  policy
  sshd_launch -- --agent-port 40123
  [ "$status" -eq 0 ]
  [[ "$output" == *"sshd: proxy of its own at 127.0.0.1:$PORT"* ]]
  [[ "$output" != *"is in use"* ]]
  mapfile -t M <"$H/mitm.argv"
  [ "${M[*]}" = "--listen-host 127.0.0.1 --listen-port $PORT --set block_global=false --set termlog_verbosity=info --set flow_detail=0 --set http2=false --set confdir=$H/home/.config/agent-sandbox/mitmproxy -s $H/home/.config/agent-sandbox/allowlist_addon.py" ]
  grep -qx "AGENT_SANDBOX_SESSION_BASE=$(role_dir)/sessions" "$H/mitm.env"
  grep -qx "HOME=$H/home" "$H/mitm.env"
  run ! grep -q '^BWRAP_DUMP=' "$H/mitm.env" # nothing else of the launching shell's
  grep -A1 -x HTTPS_PROXY "$H/argv" | tail -1 | grep -qE "^http://[0-9a-f]{32}:x@10\.9\.9\.1:$PORT\$"
  grep -qx -- "$PORT" "$H/pasta_argv" # the wrapper's port argument, which the nft rule takes
  # its log is the keeper's, and it ended with the keeper
  grep -q "proxy of its own: $H/bin/fake-mitmdump on 127.0.0.1:$PORT" "$(role_dir)/keeper.log"
  wait_until -m "the proxy's port closed" _closed "$PORT"
  run ! _listening "$PORT"
}

_listening() { (echo >"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
_closed() { ! _listening "$1"; }

# _proc_is PID START -- is PID still the process that started at START (field 22 of
# /proc/PID/stat)? A pid that is gone, or reused by another process, is not.
_proc_is() {
  local s
  s="$(cat "/proc/$1/stat" 2>/dev/null)" || return 1
  s="${s##*) }"
  # shellcheck disable=SC2086 # split into the stat fields
  set -- "$2" $s
  [[ "${21}" == "$1" ]]
}

@test "sshd: the account's port in use -- the proxy of its own takes the next free one, and the launch line says why" {
  policy
  python3 -c '
import socket, sys, time
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[1]))); s.listen(1); time.sleep(600)' "$PORT" & # wait-ok: a process that only has to live
  LISTENER=$!
  wait_until -m "the listener on the account's port" _listening "$PORT"
  sshd_launch -- --agent-port 40123
  [ "$status" -eq 0 ]
  local got
  got="$(sed -n '/^--listen-port$/{n;p}' "$H/mitm.argv")"
  [ "$got" -gt "$PORT" ]
  [[ "$output" == *"sshd: proxy of its own at 127.0.0.1:$got (the account's port, $PORT, is in use)"* ]]
  grep -A1 -x HTTPS_PROXY "$H/argv" | tail -1 | grep -qE ":$got\$"
}

@test "sshd: no proxy of its own without the link to the CA, or with one that leads nowhere: refused, naming install.sh" {
  policy
  local ca="$H/home/.config/agent-sandbox/mitmproxy/mitmproxy-ca.pem" how
  for how in "$H/home/.mitmproxy/mitmproxy-ca.pem" "$ca"; do # the CA gone, then the link too
    rm "$how"
    sshd_launch -- --agent-port 40123
    [ "$status" -ne 0 ]
    [[ "$output" == *"$ca, the link to the proxy's CA, is missing or leads nowhere: run install.sh"* ]]
    [ ! -e "$H/mitm.argv" ]
  done
}

@test "sshd: a proxy of its own that does not come up refuses the launch, naming the keeper's log" {
  policy
  echo exit >"$H/bin/mitm.mode"
  sshd_launch -- --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"role 'default': its proxy of its own did not come up on 127.0.0.1:$PORT; refusing to launch. Its output is in $(role_dir)/keeper.log"* ]]
  grep -q 'fake-mitmdump: failing' "$(role_dir)/keeper.log"
  [ ! -s "$H/join" ]
  # one that runs and never listens: refused once the wait is over
  echo sleep >"$H/bin/mitm.mode"
  sshd_launch -- --agent-port 40123 # wait-ok: the engine's own timeout (10 s) is the rule under test; the launch returns at its outcome
  [ "$status" -ne 0 ]
  [[ "$output" == *"its proxy of its own did not come up on 127.0.0.1:$PORT"* ]]
  # ...and ended: that one process, by its pid and start time. Never by its name: a
  # `pgrep -f "^sleep 60$"` matches every `sleep 60` the account can see, another
  # test's or another user's.
  local pid start
  read -r pid start <"$H/bin/mitm.pid"
  [[ -n "$start" ]]
  run ! _proc_is "$pid" "$start"
}

@test "sshd: the session base is the role's store; an explicit AGENT_SANDBOX_SESSION_BASE still wins; claude keeps the runtime one" {
  policy
  sshd_launch -- --agent-port 40123
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$(role_dir)/sessions/ca-bundle.crt" /etc/ssl/certs/ca-certificates.crt
  sshd_launch AGENT_SANDBOX_SESSION_BASE="$H/base" -- --agent-port 40123
  [ "$status" -eq 0 ]
  grep -qx "AGENT_SANDBOX_SESSION_BASE=$H/base" "$H/mitm.env"
  argv_has --ro-bind "$H/base/ca-bundle.crt" /etc/ssl/certs/ca-certificates.crt
  # claude is not self-contained: no proxy of its own, the session base as before
  rm -f "$H/mitm.argv"
  mkdir -p "$H/run"
  run_engine AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_MITMDUMP="$H/bin/fake-mitmdump" \
    AGENT_SANDBOX_SESSION_BASE= XDG_RUNTIME_DIR="$H/run" -- asb claude --version
  [ "$status" -eq 0 ]
  [ ! -e "$H/mitm.argv" ]
  argv_has --ro-bind "$H/run/agent-sandbox.$(id -u)/ca-bundle.crt" /etc/ssl/certs/ca-certificates.crt
}

@test "sshd: a project's [env] NAME = VALUE is set under the profile, per role, never over the profile's own pins; under claude it is still dropped" {
  policy '[env]\nTMPDIR = ~/scratch-tmp\nAGENT_SANDBOX_SSHD_CONFIG = /elsewhere\nHOME = /x\n[env:probe]\nCACHE = for-probe\n[env:other]\nCACHE = for-other'
  sshd_launch -- --role probe --agent-port 40123
  [ "$status" -eq 0 ]
  [ "$(setenv_value TMPDIR)" = "$H/home/scratch-tmp" ]
  [ "$(setenv_value CACHE)" = for-probe ]
  [[ "$output" == *"not setting AGENT_SANDBOX_SSHD_CONFIG from .agent-sandbox [env]: profile 'sshd' or the engine sets it inside the sandbox"* ]]
  [[ "$output" == *"not setting HOME from .agent-sandbox [env]"* ]]
  [ "$(setenv_value AGENT_SANDBOX_SSHD_CONFIG)" = "$(role_dir probe)/sshd/sshd_config" ]
  [ "$(grep -c -x -- --setenv "$H/argv")" -gt 0 ]
  [ "$(awk 'p { print; p = 0 } $0 == "--setenv" { getline n; if (n == "HOME") p = 1 }' "$H/argv" | sort -u)" = "$H/home" ]
  # claude: a project's file only forwards
  run_engine AGENT_SANDBOX_PROXY_CA="$H/ca.pem" -- asb --role probe claude --version
  [ "$status" -eq 0 ]
  run ! setenv_value TMPDIR
  run ! setenv_value CACHE
}

@test "sshd: the review says what a project's [env] NAME = VALUE sets, for which roles and under which profiles; and of [sshd] authorized-keys" {
  printf '[env]\nTMPDIR = /p/tmp\n[env:probe]\nCACHE = /p/c\n[sshd]\nauthorized-keys = %s\nport = 22\n' "$H/keys" >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *".agent-sandbox: [env] TMPDIR = /p/tmp: sets TMPDIR inside, for every role, under the profile sshd; ignored under claude, where a project's file only forwards"* ]]
  [[ "$output" == *".agent-sandbox: [env:probe] CACHE = /p/c: sets CACHE inside, for the roles probe, under the profile sshd; ignored under claude"* ]]
  [[ "$output" != *"setting a variable is a profile's. Ignoring"* ]]
  [[ "$output" == *".agent-sandbox: [sshd] authorized-keys = $H/keys: whoever holds a key listed there logs in to this project's sshd roles, in their sandbox; the file is copied at each launch"* ]]
  [[ "$output" == *".agent-sandbox: [sshd] key 'port' is not one this profile reads; ignoring"* ]]
  [[ "$output" != *"inside the project directory"* ]]
  printf '[sshd]\nauthorized-keys = %s/keys\n' "$PROJ" >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"warning — .agent-sandbox: [sshd] authorized-keys = $PROJ/keys is inside the project directory, which every session can write: a session could add a key that the next launch lets in. Keep it outside the project"* ]]
  printf '[sshd]\nauthorized-keys = keys\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"refused — .agent-sandbox: [sshd] authorized-keys = keys: a relative path; a launch refuses it (an absolute path, or under ~)"* ]]
}

@test "sshd: [sshd] home = project -- the account's passwd entry, inside, names the project, the rest of /etc/passwd as it is, bound over it; without the line no passwd file; another value refused; the review says it (#344)" {
  local me d
  me="$(id -un)"
  d="$(role_dir)/sshd"
  policy 'home = project'
  sshd_launch -- --agent-port 40123
  [ "$status" -eq 0 ]
  # the account's line with the project as its home, every other field and line unchanged
  diff <(awk -F: -v OFS=: -v u="$me" -v p="$PROJ" '$1 == u {$6 = p} {print}' /etc/passwd) "$d/passwd"
  grep -q "^$me:[^:]*:[^:]*:[^:]*:[^:]*:$PROJ:" "$d/passwd"
  argv_has --ro-bind "$d/passwd" /etc/passwd
  local etc pw
  etc="$(argv_index /etc)" pw="$(argv_index "$d/passwd")"
  ((etc < pw))
  # without the line: no passwd file, no bind (the account's home as /etc/passwd says it)
  policy
  sshd_launch -- --agent-port 40123
  [ "$status" -eq 0 ]
  [ ! -e "$d/passwd" ]
  run ! argv_has --ro-bind "$d/passwd" /etc/passwd
  # another value: refused, nothing started
  rm -f "$H/mitm.argv"
  policy 'home = ~/x'
  sshd_launch -- --agent-port 40123
  [ "$status" -ne 0 ]
  [[ "$output" == *"profile sshd: [sshd] home = ~/x is not a value it takes (project: the sessions' HOME is the project directory). Refusing to launch"* ]]
  [ ! -e "$H/mitm.argv" ]
  # the review
  printf '[sshd]\nauthorized-keys = %s\nhome = project\n' "$H/keys" >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *".agent-sandbox: [sshd] home = project: the sessions' HOME is the project directory $PROJ, and every session starts there; dot-files a session's tools write go into the project"* ]]
  [[ "$output" != *"key 'home' is not one this profile reads"* ]]
  printf '[sshd]\nauthorized-keys = %s\nhome = /srv\n' "$H/keys" >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"refused — .agent-sandbox: [sshd] home = /srv: not a value it takes (project); a launch refuses it"* ]]
}

@test "sshd: never the default profile -- a verb with no command still acts on claude, the only other one" {
  run_engine -- asb --status
  [ "$status" -eq 0 ]
  [[ "$output" != *"there are several"* ]]
  run_engine -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" != *"there are several"* ]]
}

@test "sshd: the real sshd accepts the generated configuration and the agent's SetEnv line, quoting included" {
  local real=""
  for real in /usr/sbin/sshd /sbin/sshd; do [[ -x "$real" ]] && break; done
  [[ -x "$real" ]] || skip "no sshd on this host"
  command -v ssh-keygen >/dev/null || skip "no ssh-keygen on this host"
  rm -f "$H/bin/sshd" "$H/bin/ssh-keygen"
  ln -s "$real" "$H/bin/sshd"
  policy
  sshd_launch -- --agent-port 40123
  [ "$status" -eq 0 ]
  local cfg
  cfg="$(role_dir)/sshd/sshd_config"
  # What sshd-agent.sh writes inside, from an environment with awkward values.
  mkdir -p "$H/inside"
  # shellcheck disable=SC2016 # literal values, and the inner shell's own $1 and $2
  env -i AGENT_SANDBOX_SSHD="$real" AGENT_SANDBOX_SSHD_CONFIG="$cfg" HOME=/h USER=u TERM=t SSH_X=1 \
    "A=one two" 'B=x"y' 'C=back\slash' 'D=#hash' "E=it's" 'F=$HOME' "G=" "NL=a
b" PATH=/usr/bin:/bin bash -c '
      sed -e "s|exec \"\$sshd\" -D -e -f|cp -- \"\$dir/sshd_config\" \"$1/cfg\"; exit 0; :|" "$2" >"$1/agent"
      bash "$1/agent"' _ "$H/inside" "$(dirname -- "$ENGINE")/profiles/sshd/sshd-agent.sh" 2>"$H/inside/err"
  grep -q 'not passed to sessions, a value with a line break that sshd_config cannot hold: NL' "$H/inside/err"
  run "$real" -T -f "$H/inside/cfg"
  [ "$status" -eq 0 ]
  local want
  # shellcheck disable=SC2016 # literal values
  for want in "setenv A=one two" 'setenv B=x"y' 'setenv C=back\slash' 'setenv D=#hash' "setenv E=it's" 'setenv F=$HOME' "setenv G=" \
    "setenv PATH=/usr/bin:/bin" "port 40123" "listenaddress 0.0.0.0:40123" "permituserenvironment no" "disableforwarding yes"; do
    printf '%s\n' "$output" | grep -qixF -- "$want" || {
      echo "missing: $want"
      false
    }
  done
  # what sshd sets per session itself, and the agent's own, are not passed
  run ! grep -qE '"(HOME|USER|TERM|SSH_X|AGENT_SANDBOX_SSHD|AGENT_SANDBOX_SSHD_CONFIG)=' "$H/inside/cfg"
}

@test "sshd: a proxy of its own that cannot be: no program, by the variable or in asb's home, or no addon; each refuses and says what to do" {
  local c="$H/home/.config/agent-sandbox" e=(PASTA_DUMP="$H/pasta_argv" AGENT_SANDBOX_PROXY_CA="$H/ca.pem" AGENT_SANDBOX_PROXY_PORT="$PORT" AGENT_SANDBOX_SESSION_BASE=)
  policy
  run_engine "${e[@]}" AGENT_SANDBOX_MITMDUMP="$H/none" -- asb --profile sshd --agent-port 40123
  [ "$status" -eq 1 ]
  [[ "${lines[-1]}" == *"profile 'sshd' runs a proxy of its own, and AGENT_SANDBOX_MITMDUMP=$H/none is not an executable file" ]]
  run_engine "${e[@]}" -- asb --profile sshd --agent-port 40123
  [ "$status" -eq 1 ]
  [[ "${lines[-1]}" == *"profile 'sshd' runs a proxy of its own, and there is no mitmdump in $H/home/.local/share/agent-sandbox/proxy-env: run install.sh, which builds it, or set AGENT_SANDBOX_MITMDUMP" ]]
  mkdir -p "$H/home/.local/share/agent-sandbox/proxy-env/bin"
  cp "$H/bin/fake-mitmdump" "$H/home/.local/share/agent-sandbox/proxy-env/bin/mitmdump"
  mv "$c/allowlist_addon.py" "$c/moved"
  run_engine "${e[@]}" -- asb --profile sshd --agent-port 40123
  [ "$status" -eq 1 ]
  [[ "${lines[-1]}" == *"profile 'sshd' runs a proxy of its own, and its addon $c/allowlist_addon.py is missing: run install.sh" ]]
  mv "$c/moved" "$c/allowlist_addon.py"
  run_engine "${e[@]}" -- asb --profile sshd --agent-port 40123 # by asb's own
  [ "$status" -eq 0 ]
  [[ "$output" == *"sshd: proxy of its own at 127.0.0.1:$PORT"* ]]
}
