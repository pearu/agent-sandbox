#!/usr/bin/env bats
# The ssh broker, by whole launches with a stub toolchain: what each host resolves to, whose key is loaded and for which
# hosts, what of ~/.ssh shows inside, what strict opens in the firewall, and each refusal. What ssh says of a host is
# the test's to say: a file named after it in $SAY, as `ssh -G` prints it; a host with none is one that ssh does not resolve.
# shellcheck disable=SC2016,SC2088 # the stubs' own $s; and ssh writes a `~` as it is

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  make_ssh_stubs
  PROJ="$(cd "$H/proj" && pwd -P)"
  S="$H/home/.ssh" SAY="$H/say" LOG="$H/ssh-add.log"
  mkdir -p "$SAY"
  printf '#!/usr/bin/env bash\nset +x\necho "$*" >>"%s/ssh.log"\ncat "%s/${2:-}" 2>/dev/null\n' "$H" "$SAY" >"$H/bin/ssh"
  # each ssh-add on one line of the log, and which host keys are on record: all, but for a name in $SAY/unknown
  printf '#!/usr/bin/env bash\nset +x\necho "$*" >>"%s"\n[[ ! -e "%s/no-add" ]]\n' "$LOG" "$SAY" >"$H/bin/ssh-add"
  printf '#!/usr/bin/env bash\nset +x\n! grep -qsxF -- "$2" "%s/unknown"\n' "$SAY" >"$H/bin/ssh-keygen"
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

# without PROGRAM -- a PATH with the harness's programs and the system's, but for this one
without() {
  mkdir -p "$H/sys"
  ln -s /usr/bin/* "$H/sys/"
  rm -f "$H/sys/$1" "$H/bin/$1"
  LACKS="PATH=$H/bin:$H/sys"
}

# strict_stubs -- pasta, ip and nft for strict, the ruleset in $H/nft.rules; and getent: each name at the addresses in $SAY/addresses, one to a line
strict_stubs() {
  printf '#!/usr/bin/env bash\nset +x\nwhile [ "$#" -gt 0 ] && [ "$1" != -- ]; do shift; done\nshift\nexec "$@"\n' >"$H/bin/pasta"
  printf '#!/usr/bin/env bash\necho "default via 192.0.2.1 dev eth0"\n' >"$H/bin/ip"
  printf '#!/usr/bin/env bash\ncat >"%s/nft.rules"\n' "$H" >"$H/bin/nft"
  cat >"$H/bin/getent" <<X
#!/usr/bin/env bash
set +x
[[ "\$1 \$2" != "passwd 0" ]] || { echo "root:x:0:0:root:/root:/bin/bash"; exit 0; }
[[ "\$1" == ahostsv4 && -s "$SAY/addresses" ]] || exit 2
while read -r a; do printf '%s STREAM %s\n%s DGRAM\n' "\$a" "\$2" "\$a"; done <"$SAY/addresses"
X
  chmod +x "$H/bin/pasta" "$H/bin/ip" "$H/bin/nft" "$H/bin/getent"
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

@test "with no known_hosts a launch with an ssh host is refused" {
  rm "$S/known_hosts"
  run_engine -- asb --ssh one.example claude --version
  refused "$S/known_hosts not readable; --ssh needs pre-trusted host keys there"
}

@test "a host that ssh does not resolve refuses the launch" {
  run_engine -- asb --ssh nowhere.example claude --version
  refused "cannot resolve 'nowhere.example' (ssh -G failed)"
  [ ! -s "$LOG" ]
}

@test "another port than 22 is part of the name that is looked up, and of the key's limit" {
  says two.example you 2222 '~/.ssh/id_ed25519'
  run_engine -- asb --ssh two.example claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$LOG")" = "-h you@[two.example]:2222 -H $S/known_hosts $S/id_ed25519" ]
  echo '[two.example]:2222' >"$SAY/unknown"
  run_engine -- asb --ssh two.example claude --version
  refused "no trusted host key for '[two.example]:2222' (--ssh two.example) in $S/known_hosts. Connect once from a HOST shell to record it: ssh two.example"
}

@test "a host with no key on record refuses the launch, with the command that records one" {
  echo one.example >"$SAY/unknown"
  run_engine -- asb --ssh one.example claude --version
  refused "no trusted host key for 'one.example' (--ssh one.example) in $S/known_hosts. Connect once from a HOST shell to record it: ssh one.example"
}

@test "with no key that can be read the launch is refused, for a host and for --ssh-unrestricted" {
  rm "$S/id_ed25519"
  run_engine -- asb --ssh one.example claude --version
  refused "no readable private key for 'one.example'; pass --ssh-key PATH"
  cp "$SAY/one.example" "$SAY/agent-sandbox.invalid"
  run_engine -- asb --ssh-unrestricted claude --version
  refused "no readable private key found under ~/.ssh; pass --ssh-key PATH"
}

@test "of the keys that ssh would try the first that can be read is loaded, and a FIDO key is passed over" {
  : >"$S/id_ed25519_sk"
  says one.example "$(id -un)" 22 '~/.ssh/id_rsa' '~/.ssh/id_ed25519_sk' '~/.ssh/id_ed25519'
  run_engine -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$LOG")" = "-h one.example -H $S/known_hosts $S/id_ed25519" ]
}

@test "two hosts with a key each: each key is loaded once, for its own host alone" {
  : >"$S/second"
  says two.example you 22 '~/.ssh/second'
  says three.example "$(id -un)" 22 '~/.ssh/second'
  run_engine -- asb --ssh one.example --ssh two.example --ssh three.example claude --version
  [ "$status" -eq 0 ]
  [ "$(sort "$LOG")" = "$(printf -- '-h one.example -H %s/known_hosts %s/id_ed25519\n-h you@two.example -h three.example -H %s/known_hosts %s/second' "$S" "$S" "$S" "$S")" ]
}

@test "the agent's pid is on record in the session's directory" {
  held
  run_engine -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$H/held/agent.pid")" = 99999 ]
}

@test "a key with no limit is said without --verbose; one with its limits is not" {
  cp "$SAY/one.example" "$SAY/agent-sandbox.invalid"
  run_engine AGENT_SANDBOX_VERBOSE=off -- asb --ssh-unrestricted --ssh-timeout 30m claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session agent: $S/id_ed25519 UNRESTRICTED  (lifetime 30m)"* ]]
  [ "$(cat "$LOG")" = "-t 30m $S/id_ed25519" ]
  run_engine AGENT_SANDBOX_VERBOSE=off -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"session agent"* ]]
}

@test "a key that ssh-add does not take refuses the launch" {
  : >"$SAY/no-add"
  run_engine -- asb --ssh one.example claude --version
  refused "ssh-add failed for $S/id_ed25519"
}

@test "a relative --ssh-key is the project's, and so is its public half inside" {
  : >"$PROJ/k"
  : >"$PROJ/k.pub"
  run_engine -- asb --ssh one.example --ssh-key k claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$PROJ/k.pub" "$PROJ/k.pub"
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

@test "each file of /etc/ssh/ssh_config.d shows as the session's copy, at the place where it leads" {
  local f to n=0
  held
  run_engine -- asb --ssh one.example claude --version
  [ "$status" -eq 0 ]
  for f in /etc/ssh/ssh_config.d/*; do
    [[ -f "$f" && -r "$f" ]] || continue
    n=$((n + 1)) to="$(readlink -f "$f")"
    [[ " ${ARGV[*]} " == *" --ro-bind $H/base/session."*"/ssh_config.d/${f##*/} $to "* ]]
    cmp "$H/held/ssh_config.d/${f##*/}" "$to"
  done
  ((n)) || skip "this host has no file there"
}

@test "strict: each address of a host is opened on its port, and its name stands in the hosts' file behind the host's own lines" {
  strict_stubs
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

@test "strict: a host with no IPv4 address refuses the launch, and so does a host that lacks getent" {
  strict_stubs
  run_engine "${STRICT[@]}" -- asb --ssh one.example claude --version
  refused "strict --ssh: cannot resolve 'one.example' to an IPv4 address to pin the firewall (IPv6-only is not supported yet)."
  without getent
  run_engine "${STRICT[@]}" "$LACKS" -- asb --ssh one.example claude --version
  refused "strict --ssh needs 'getent' to resolve hosts and pin the firewall; not found."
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
