#!/usr/bin/env bats
# The ssh broker, by whole launches with a stub toolchain: what of ~/.ssh shows inside, what strict opens in the firewall,
# whose files ssh goes by, and the agent's pid on record. What ssh says of a host is the test's to say: a file named after
# it in $SAY, as `ssh -G` prints it. Which key is loaded, for which hosts, and each refusal: tests/python/test_broker.py.
# shellcheck disable=SC2016,SC2088 # the stubs' own $s; and ssh writes a `~` as it is

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  make_ssh_stubs
  PROJ="$(cd "$H/proj" && pwd -P)"
  S="$H/home/.ssh" SAY="$H/say" LOG="$H/ssh-add.log"
  mkdir -p "$SAY"
  printf '#!/usr/bin/env bash\nset +x\necho "$*" >>"%s/ssh.log"\ncat "%s/${2:-}" 2>/dev/null\n' "$H" "$SAY" >"$H/bin/ssh"
  # each ssh-add on one line of the log
  printf '#!/usr/bin/env bash\nset +x\necho "$*" >>"%s"\n' "$LOG" >"$H/bin/ssh-add"
  says one.example "$(id -un)" 22 '~/.ssh/id_ed25519'
}

# says HOST USER PORT KEY... -- what ssh says of HOST
says() {
  local host="$1" user="$2" port="$3" k
  shift 3
  {
    printf 'host %s\nuser %s\nhostname %s\nport %s\n' "$host" "$user" "$host" "$port"
    for k in "$@"; do printf 'identityfile %s\n' "$k"; done
  } >"$SAY/$host"
}

# held -- the session's directory is copied to $H/held while the session is joined
held() {
  cat >"$H/bin/join-stub.py" <<'X'
import glob, os, shutil, sys
h = os.path.dirname(os.environ["JOIN_DUMP"])
shutil.copytree(glob.glob(h + "/base/session.*")[0], h + "/held", dirs_exist_ok=True)
open(os.environ["JOIN_DUMP"], "w").writelines(a + "\n" for a in sys.argv[1:])
X
}

trust() {
  mkdir -p "$H/home/.config/agent-sandbox/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 >"$H/home/.config/agent-sandbox/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

# strict_host -- strict_stubs; and a getent that has each name at the addresses in $SAY/addresses, one to a line
strict_host() {
  strict_stubs
  cat >"$H/bin/getent" <<X
#!/usr/bin/env bash
set +x
[[ "\$1 \$2" != "passwd 0" ]] || { echo "root:x:0:0:root:/root:/bin/bash"; exit 0; }
[[ "\$1" == ahostsv4 && -s "$SAY/addresses" ]] || exit 2
while read -r a; do printf '%s STREAM %s\n%s DGRAM\n' "\$a" "\$2" "\$a"; done <"$SAY/addresses"
X
  chmod +x "$H/bin/getent"
  make_fake_ca "$H/ca.pem"
  STRICT=(AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem")
}

# refused TEXT -- the launch ended in 1 with TEXT as its last line, no sandbox was started, and no session is left
refused() {
  [ "$status" -eq 1 ]
  [[ "${lines[-1]}" == *"$1" ]]
  [ ! -s "$H/argv" ]
  [ -z "$(find "$H/base" -mindepth 1 -name 'session.*')" ]
}

@test "with no ssh-agent on the host a launch with an ssh host is refused, and says what to install" {
  without ssh-agent
  run_engine "$LACKS" -- asb --ssh one.example claude --version
  refused "ssh-agent/ssh-add/ssh-keygen not found (install openssh-client)"
}

@test "the agent's pid is on record in the session's directory" {
  held
  run_engine -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$H/held/agent.pid")" = 99999 ]
}

@test "known_hosts, and a config where there is one, show in the home and in that of uid 0" {
  local root f
  root="$(getent passwd 0 | cut -d: -f6)"
  run_engine -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$S/known_hosts" "$S/known_hosts"
  argv_has --ro-bind "$S/known_hosts" "$root/.ssh/known_hosts"
  run ! argv_has "$root/.ssh/config"
  echo 'Host one.example' >"$S/config"
  run_engine -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  for f in known_hosts config; do
    argv_has --ro-bind "$S/$f" "$S/$f"
    argv_has --ro-bind "$S/$f" "$root/.ssh/$f"
  done
}

@test "strict: each address of a host is opened on its port, and its name stands in the hosts' file behind the host's own lines" {
  strict_host
  held
  says two.example you 2222 '~/.ssh/id_ed25519'
  printf '192.0.2.8\n192.0.2.7\n' >"$SAY/addresses"
  run_engine "${STRICT[@]}" -- asb --ssh two.example claude --version
  [ "$status" -eq 0 ]
  [ "$(grep 'dport 2222' "$H/nft.rules")" = "$(printf '  ip daddr 192.0.2.7 tcp dport 2222 accept\n  ip daddr 192.0.2.8 tcp dport 2222 accept')" ]
  tail -n 1 "$H/nft.rules" | grep -qx '}'
  [ "$(cat "$H/held/etc-hosts")" = "$(cat /etc/hosts && printf '192.0.2.7 two.example\n192.0.2.8 two.example')" ]
  [[ " ${ARGV[*]} " == *" --ro-bind $H/base/session."*"/etc-hosts /etc/hosts "* ]]
  [[ "$output" == *"strict --ssh: two.example reachable at 192.0.2.7 192.0.2.8 on port 2222 (direct, outside the proxy)"* ]]
}

@test "ssh's configuration is taken from where no sandbox can be given to write; else a launch and --check say so, and no program of ssh's has run" {
  local says="ssh: ~/dot/more (included by ~/.ssh/config, line 1) is read from ~/dot/more, which a sandbox can be given to write, and a launch with an ssh host goes by no such file. Keep it in ~/.ssh. Refusing to launch" how
  mkdir "$H/home/dot"
  : >"$H/home/dot/more"
  echo 'Include ~/dot/more' >"$S/config"
  cp "$SAY/one.example" "$SAY/agent-sandbox.invalid"
  for how in "--ssh one.example" --ssh-unrestricted; do
    # shellcheck disable=SC2086 # the words of the line
    run_engine -- asb $how claude --version
    refused "$says"
  done
  run_engine -- asb claude --version # which asks for no ssh host
  [ "$status" -eq 0 ]
  printf '[ssh]\none.example\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude --version
  refused "$says"
  run_engine -- asb --check claude
  [ "$status" -eq 1 ]
  [[ "$output" == *"$says"* ]]
  [ ! -e "$H/ssh.log" ]
  [ ! -s "$LOG" ]
  # in ~/.ssh it is taken
  mv "$H/home/dot/more" "$S/more"
  echo 'Include more' >"$S/config"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/ssh.log" ]
}

@test "a session that joins a running role reads nothing of ssh's, and is not refused for it" {
  engine_bg -- asb --ssh one.example claude --version
  rm "$H/ssh.log"
  mkdir "$H/home/dot"
  : >"$H/home/dot/config"
  ln -s "$H/home/dot/config" "$S/config"
  run_engine -- asb --ssh one.example claude --version
  release_bg
  [ "$status" -eq 0 ]
  [ -s "$H/join" ]
  [ ! -e "$H/ssh.log" ]
}

@test "a Match exec of ssh's configuration: the launch and --check each say once that its command is not run, and ssh has a shell that fails" {
  local says="agent-sandbox: ssh: a Match exec (~/.ssh/config, line 1): asb does not run its command on this host, and takes each host as if it had failed"
  printf '#!/usr/bin/env bash\nset +x\necho "$SHELL" >>"%s/shells"\ncat "%s/${2:-}"\n' "$H" "$SAY" >"$H/bin/ssh"
  echo 'Match exec "true"' >"$S/config"
  run_engine AGENT_SANDBOX_VERBOSE=off SHELL=/bin/bash -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  [ "$(grep -cxF -- "$says" <<<"$output")" -eq 1 ]
  [[ "$(cat "$H/shells")" == */false ]]
  run_engine -- asb --ssh one.example --check claude
  [ "$status" -eq 0 ]
  [ "$(grep -cxF -- "$says" <<<"$output")" -eq 1 ]
}
