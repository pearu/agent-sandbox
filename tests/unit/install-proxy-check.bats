#!/usr/bin/env bats
# install.sh's own check of the proxy it installed ("Smoke tests"), taken from install.sh and
# run as it is, with curl a stub: what it says when api.github.com gets no answer (T93). The
# stub answers as the proxy did with the real addon, each case measured once on mitmdump
# 12.3.2, and writes the session's refused.log as the addon does.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  T="$BATS_TEST_TMPDIR"
  mkdir -p "$T/bin" "$T/cfg" "$T/base"
  INSTALL="$REPO_ROOT/install.sh"
  # from the check's first variable to the end of its if
  sed -n '/^probe_token=""$/,/^fi$/p' "$INSTALL" >"$T/check.sh"
  grep -q '^proxy_no_answer() {$' "$T/check.sh"
  # curl: its -w format with the case's two codes; the request with no token gets $anon
  cat >"$T/bin/curl" <<X
#!/bin/bash
f="" url="\${!#}"
for ((i = 1; i <= \$#; i++)); do [[ "\${!i}" == -w ]] && { j=\$((i + 1)); f="\${!j}"; }; done
printf '%s\n' "\$*" >>"$T/curls"
source "$T/case"
if [[ "\$*" != *":x@"* ]]; then code=000 connect="\$anon"
elif [[ "\$url" == https://example.com/ ]]; then code="\$other" connect=403
else for s in "$T"/base/session.*/refused.log; do [[ -f "\$s" ]] && printf '%b' "\$refused" >>"\$s"; done
fi
f="\${f//%\{http_code\}/\$code}"
printf '%s' "\${f//%\{http_connect\}/\$connect}"
[[ "\$code" != 000 ]] || exit 7
X
  chmod +x "$T/bin/curl"
}
# answer CODE CONNECT [REFUSED [ANON]] -- what the proxy answers for api.github.com, the lines the
# addon writes in the session's refused.log, and the answer to a CONNECT with no token (407)
answer() { printf 'code=%q connect=%q refused=%q other=000 anon=%q\n' "$1" "$2" "${3:-}" "${4:-407}" >"$T/case"; }
blocked() { printf '2026-12-25T09:00:00\t%s\t%s\t%s\n' "$@" >>"$T/cfg/blocked.log"; }
# check -- the installer's code, under its own shell options and message functions
check() {
  # shellcheck disable=SC2016 # expanded by the inner bash
  run env -i PATH="$T/bin:/usr/bin:/bin" AGENT_SANDBOX_SESSION_BASE="$T/base" bash -c '
    set -euo pipefail
    ok() { echo "[ok] $*"; }; warn() { echo "[warn] $*"; }; info() { echo "$*"; }
    DRY_RUN=0 USER_MANAGER=1 PROXY_CA=/ca PROXY_PORT=8888 CONFIG_DIR="$1"
    source "$2"
    echo "the install goes on"
  ' _ "$T/cfg" "$T/check.sh"
}
# says LINE -- the one [warn] of the check, whole; the check goes on, its session gone
says() {
  [ "$status" -eq 0 ]
  [ "$(grep -F '[warn]' <<<"$output")" = "[warn] $1" ] || {
    printf 'said:   %s\nwanted: %s\n' "$output" "[warn] $1"
    false
  }
  [[ "$output" != *"[ok] proxy reaches"* ]]
  [[ "$output" == *"[ok] proxy refuses a client with no session token (407)"* ]]
  [ "${lines[-1]}" = "the install goes on" ]
  [ -z "$(ls -A "$T/base")" ]
}
DNS="The proxy's service and its allowlist are fine; look at what answers this machine's DNS (a filter, a local proxy, /etc/hosts)"
R() { printf '2026-12-25T09:00:00\\t%s\\t%s\\t%s\\n' "$@"; }

@test "an answer: the [ok] lines as they were, whatever the status" {
  local c
  for c in 200 403 429; do
    answer "$c" 200
    check
    [ "$status" -eq 0 ]
    [ "$output" = "[ok] proxy reaches an allowlisted host (api.github.com) -- HTTP $c
[ok] proxy refuses a non-allowlisted host (example.com blocked at CONNECT)
[ok] proxy refuses a client with no session token (407)
the install goes on" ]
  done
}

@test "the address refused: said with the address of the last DEST line, the service and the allowlist not blamed" {
  blocked api.github.com DEST '10.9.9.9 (from api.github.com)'
  blocked api.github.com DEST '127.0.0.2 (from api.github.com)'
  blocked api.github.com CONNECT -
  blocked xapi.github.com DEST '10.0.0.1 (from xapi.github.com)'
  answer 000 502 "$(R api.github.com DEST non-public)"
  check
  says "the proxy refused api.github.com: on this machine the name resolves to 127.0.0.2, not a public address, and the proxy connects no sandbox to one (docs/network.md). $DNS"
}

@test "the address refused, and no blocked.log or no DEST line of the host in it: said without the address" {
  answer 000 502 "$(R api.github.com DEST non-public)"
  check
  says "the proxy refused api.github.com: on this machine the name resolves to an address that is not public, and the proxy connects no sandbox to one (docs/network.md). $DNS"
  blocked api.github.com.example DEST '10.0.0.1 (from api.github.com.example)'
  check
  says "the proxy refused api.github.com: on this machine the name resolves to an address that is not public, and the proxy connects no sandbox to one (docs/network.md). $DNS"
}

@test "not on the allowlist: said, with the file" {
  answer 000 403 "$(R api.github.com CONNECT allowlist)"
  check
  says "the proxy refused api.github.com: it is not in $T/cfg/allowlist.txt, which a re-run keeps as it is. If you did not take it out on purpose, add it there"
}

@test "the probe session not known (407): said, with where it was made" {
  answer 000 407
  check
  says "the proxy did not know the installer's own probe session, made in $T/base, so it did not try api.github.com"
}

@test "502 and no refusal: the lookup or the connection, and where the reason is; another host's refusal is not this one's" {
  local l="the proxy could not connect to api.github.com: the name lookup or the connection failed. The reason is in the proxy's log, journalctl --user -u agent-sandbox-mitmproxy, but maybe only after the service restarts (it is written in blocks)"
  answer 000 502
  check
  says "$l"
  answer 000 502 "$(R xapi.github.com DEST non-public)$(R api.github.com.example CONNECT allowlist)"
  check
  says "$l"
}

@test "no answer at all: a proxy that does not run, or one still trying when curl gives up; neither is said to be the cause" {
  answer 000 000
  check
  says "no answer from the proxy within 15 s: it is not running (check 'systemctl --user status agent-sandbox-mitmproxy'), or it was still looking up or connecting to api.github.com (this machine's DNS, network or firewall)"
  grep -q -- '--max-time 15 ' "$T/curls" # the 15 s said
}

@test "the check with no token, and no answer to it: it shows nothing, and no SECURITY line" {
  answer 000 000 "" 000
  check
  [ "$status" -eq 0 ]
  [ "$output" = "[warn] no answer from the proxy within 15 s: it is not running (check 'systemctl --user status agent-sandbox-mitmproxy'), or it was still looking up or connecting to api.github.com (this machine's DNS, network or firewall)
[warn] whether the proxy refuses a client with no session token is not known: it gave that check no answer
the install goes on" ]
  answer 200 200 "" 000 # also when the first check got its answer
  check
  [ "$output" = "[ok] proxy reaches an allowlisted host (api.github.com) -- HTTP 200
[ok] proxy refuses a non-allowlisted host (example.com blocked at CONNECT)
[warn] whether the proxy refuses a client with no session token is not known: it gave that check no answer
the install goes on" ]
}

@test "the check with no token, any other answer than 407: the SECURITY line as it was" {
  local c
  for c in 200 403 502; do
    answer 200 200 "" "$c"
    check
    [ "$status" -eq 0 ]
    [ "$(grep -F '[warn]' <<<"$output")" = "[warn] SECURITY: a client with no session token got '$c' through the proxy, not 407 -- a session's [deny] and retrieve-only can be bypassed; check $T/cfg/allowlist_addon.py is loaded" ]
    [ "${lines[-1]}" = "the install goes on" ]
  done
}

@test "anything else: the old words, with the code" {
  answer 000 200
  check
  says "no answer through the proxy (its answer to CONNECT: 200); check 'systemctl --user status agent-sandbox-mitmproxy' and that api.github.com is in $T/cfg/allowlist.txt"
  answer 600 200
  check
  says "unexpected response from api.github.com via the proxy: '600'"
}

@test "proxy_no_answer takes the host: it is the one said, and the one looked up in both logs" {
  mkdir "$T/s"
  printf '%b' "$(R h.example DEST non-public)$(R other.example CONNECT allowlist)" >"$T/s/refused.log"
  blocked h.example DEST '192.168.0.10 (from h.example)'
  blocked other.example DEST '10.0.0.1 (from other.example)'
  # shellcheck disable=SC2016 # expanded by the inner bash
  run bash -euo pipefail -c 'warn() { echo "$*"; }; CONFIG_DIR="$1"; source <(sed -n "/^proxy_no_answer() {/,/^}/p" "$2"); proxy_no_answer h.example 000 502 "$3"' \
    _ "$T/cfg" "$INSTALL" "$T/s"
  [ "$status" -eq 0 ]
  [ "$output" = "the proxy refused h.example: on this machine the name resolves to 192.168.0.10, not a public address, and the proxy connects no sandbox to one (docs/network.md). $DNS" ]
}

@test "the request for api.github.com is the one it was, but for what curl writes" {
  answer 200 200
  check
  [ "$(head -n 1 "$T/curls" | sed -E 's#//[0-9a-f]{32}:#//TOKEN:#')" = "-sS --cacert /ca --proxy http://TOKEN:x@127.0.0.1:8888 --max-time 15 -o /dev/null -w %{http_code} %{http_connect} https://api.github.com/" ]
  [ "$(sed -n 2p "$T/curls" | sed -E 's#//[0-9a-f]{32}:#//TOKEN:#')" = "-sS --cacert /ca --proxy http://TOKEN:x@127.0.0.1:8888 --max-time 15 -o /dev/null -w %{http_code} https://example.com/" ]
  [ "$(wc -l <"$T/curls")" -eq 3 ]
}
