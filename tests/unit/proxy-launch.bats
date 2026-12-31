#!/usr/bin/env bats
# A launch's session at the proxy, by whole launches with a stub bwrap: its token, the lists that the proxy reads, the
# proxy's address inside, the bundle with the proxy's CA, and what is said of each. The session's files are looked at
# while it is joined, in $H/held.
# shellcheck disable=SC2088 # a line of [connect] has its `~` as it is

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  make_fake_ca "$H/ca.pem"
  BUNDLE=/etc/ssl/certs/ca-certificates.crt
  [ -r "$BUNDLE" ] || skip "this host has its bundle elsewhere"
  cat >"$H/bin/join-stub.py" <<'X'
import glob, os, shutil, sys
h = os.path.dirname(os.environ["JOIN_DUMP"])
shutil.copytree(glob.glob(os.environ["AGENT_SANDBOX_SESSION_BASE"] + "/session.*")[0], h + "/held", dirs_exist_ok=True)
open(os.environ["JOIN_DUMP"], "w").writelines(a + "\n" for a in sys.argv[1:])
X
}

# proxied [VAR=value ...] -- FLAGS... -- a launch under the proxy, with the CA of the test's
proxied() {
  local e=()
  while [[ "$1" != -- ]]; do e+=("$1") && shift; done
  shift
  rm -rf "$H/held"
  run_engine AGENT_SANDBOX_PROXY_CA="$H/ca.pem" "${e[@]}" -- asb "$@" claude --version
}

policy() { # LINES -- the project's file, approved
  printf '%b' "$1" >"$PROJ/.agent-sandbox"
  mkdir -p "$H/home/.config/agent-sandbox/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 >"$H/home/.config/agent-sandbox/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

OWN="api.anthropic.com" # one of the profile's own hosts

@test "the token is in a file that the user alone reads, and in the proxy's address by each of its four names" {
  local t v
  proxied --
  [ "$status" -eq 0 ]
  t="$(cat "$H/held/proxy.token")"
  [[ "$t" =~ ^[0-9a-f]{32}$ ]]
  [ "$(stat -c %a "$H/held/proxy.token")" = 600 ]
  for v in HTTP_PROXY HTTPS_PROXY http_proxy https_proxy; do
    [ "$(setenv_value "$v")" = "http://$t:x@127.0.0.1:8888" ]
  done
  for v in NO_PROXY no_proxy; do [ "$(setenv_value "$v")" = 127.0.0.1,localhost ]; done
  proxied --
  [ "$(cat "$H/held/proxy.token")" != "$t" ]
}

@test "allow.txt says what it is, then has the line's hosts, the file's and the profile's own" {
  policy '[allow]\nfile.example\n'
  proxied -- --allow line.example
  [ "$status" -eq 0 ]
  [[ "$(head -n 1 "$H/held/allow.txt")" =~ ^"# agent-sandbox --allow for session."[A-Za-z0-9]+". Honoured by the proxy addon only while"$ ]]
  [ "$(sed -n 2,3p "$H/held/allow.txt")" = "$(printf '# the process recorded in owner.id is alive. One host per line; a leading\n# dot matches the domain and its subdomains.')" ]
  run grep -v '^#' "$H/held/allow.txt"
  [[ " ${lines[*]} " == *" line.example "* && " ${lines[*]} " == *" file.example "* && " ${lines[*]} " == *" $OWN "* ]]
}

@test "deny.txt has the file's hosts but one that would take the profile's own, which is said" {
  policy "[deny]\none.example\n$OWN\n.two.example\n"
  proxied --
  [ "$status" -eq 0 ]
  [ "$(cat "$H/held/deny.txt")" = "$(printf 'one.example\n.two.example')" ]
  [[ "$output" == *"[deny] $OWN would take the profile's own host $OWN; not denied"* ]]
  [[ "$output" == *"denied this session: one.example .two.example"* ]]
}

@test "retrieve-only, every public host, and git refused or fetched alone: a file each, and a sentence" {
  policy '[net]\nretrieve-only = on\nhosts = public\ngit = refuse\n'
  proxied --
  [ "$status" -eq 0 ]
  grep -qxF "$OWN" "$H/held/retrieve-only.txt"
  [ -e "$H/held/hosts-public.txt" ] && [ -e "$H/held/git-refuse.txt" ] && [ ! -e "$H/held/git-push-refuse.txt" ]
  [[ "$output" == *"retrieve-only: GET and HEAD only, a GraphQL query, and git's fetch where [net] git allows it, but to the profile's own hosts"* ]]
  [[ "$output" == *"hosts: every public host (the allowlist does not apply to this session)"* ]]
  [[ "$output" == *"git transport: refused"* ]]
  policy '[net]\ngit = fetch\n'
  proxied --
  [ "$status" -eq 0 ]
  [ -e "$H/held/git-push-refuse.txt" ] && [ ! -e "$H/held/git-refuse.txt" ] && [ ! -e "$H/held/hosts-public.txt" ] && [ ! -e "$H/held/retrieve-only.txt" ]
  [[ "$output" == *"git transport: fetch only"* ]]
}

@test "the home is bound for no role, however it and the working directory are written: the launch starts there" {
  local h="$H/home" x
  for x in A=b PWD="/$h" HOME="$H/./home" HOME="/$h" HOME="$h/"; do
    RUN_CWD="$h" run_engine "$x" -- asb claude --version
    [ "$status" -eq 0 ]
    [[ "$output" == *"CWD is \$HOME, which is not bound"* ]]
    [ "$(mount_at "$(setenv_last HOME)")" = --tmpfs ]
    run ! grep -qxF -- "--bind" <(grep -B1 -xF -- "$h" "$H/argv" | head -n 1)
    argv_has --chdir "$(setenv_last HOME)"
  done
  # the home behind a link of the system's
  ln -s "$H" "$H/up"
  RUN_CWD="$h" run_engine HOME="$H/up/home" CLAUDE_CONFIG_DIR="$h/.claude" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --chdir "$H/up/home"
  [ "$(mount_at "$H/up/home")" = --tmpfs ]
  run ! mount_at "$h"
}

@test "where no proxy filters, each thing that was asked of it is named as it was said, and so is the mode" {
  local m="is ignored with AGENT_SANDBOX_NET=none (no egress proxy in that mode)"
  policy '[allow]\nfile.example\n[deny]\none.example\n[net]\nretrieve-only = on\nhosts = public\ngit = fetch\n'
  proxied AGENT_SANDBOX_NET=none -- --allow line.example
  [ "$status" -eq 0 ]
  for x in "--allow" "[allow]" "[deny]" "[net] retrieve-only" "[net] hosts = public" "[net] git = fetch"; do
    [ "$(grep -cxF "agent-sandbox: $x $m" <<<"$output")" -eq 1 ]
  done
  [ ! -e "$H/held/proxy.token" ]
  run ! setenv_value HTTPS_PROXY
  policy '[allow]\nfile.example\n[net]\nmode = open\n'
  proxied --
  [ "$status" -eq 0 ]
  [[ "$output" == *": [allow] is ignored with [net] mode = open (no egress proxy in that mode)"* && "$output" != *"--allow is ignored"* ]]
  proxied -- --allow file.example
  [[ "$output" == *": --allow is ignored with [net] mode = open "* && "$output" != *"[allow] is ignored"* ]]
}

@test "the bundle is the session's own: the system's with the CA's certificate behind it; with a CA that cannot be taken the launch says why, and binds none" {
  proxied --
  [ "$status" -eq 0 ]
  [[ " ${ARGV[*]} " == *" --ro-bind $H/base/session."*"/ca-bundle.crt $BUNDLE "* ]]
  cat "$BUNDLE" "$H/ca.pem" | cmp - "$H/held/ca-bundle.crt"
  mkdir "$H/dir"
  cp "$H/ca.pem.key" "$H/key"
  for x in "none:not found" "dir:is a directory" "key:has no certificate in it"; do
    run_engine AGENT_SANDBOX_PROXY_CA="$H/${x%%:*}" -- asb claude --version
    [ "$status" -eq 0 ]
    [[ "$output" == *"warning: proxy CA '$H/${x%%:*}' ${x#*:}: HTTPS through the proxy will fail (run install.sh, or set AGENT_SANDBOX_PROXY_CA)"* ]]
    run ! argv_has "$BUNDLE" "$BUNDLE"
    [[ " ${ARGV[*]} " != *"ca-bundle.crt"* ]]
    [ -z "$(ls -A "$H/base")" ]
  done
}

@test "the sessions' directory is given to no role: as its working directory, in it or above it, or by a line" {
  local d
  mkdir "$PROJ/base" "$H/home/rt"
  for d in "$PROJ" "$PROJ/base"; do
    RUN_CWD="$d" run_engine AGENT_SANDBOX_SESSION_BASE="$PROJ/base" -- asb claude --version
    [ "$status" -eq 1 ]
    [[ "${lines[-1]}" == *"refusing to bind '$d' as CWD: it "*"the sandbox's own control plane '$PROJ/base'. Run from a project directory." ]]
    RUN_CWD="$d" run_engine AGENT_SANDBOX_SESSION_BASE="$PROJ/base" -- asb --check claude
    [ "$status" -eq 1 ]
    [ -z "$(ls -A "$PROJ/base")" ]
  done
  run_engine AGENT_SANDBOX_SESSION_BASE="$H/home/rt/base" -- asb --connect '~/rt/=read-write' claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"the sandbox's own control plane '$H/home/rt/base'"* ]]
  run_engine AGENT_SANDBOX_SESSION_BASE="$H/home/other/base" -- asb --connect '~/rt/=read-write' claude --version
  [ "$status" -eq 0 ]
}
