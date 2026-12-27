#!/usr/bin/env bats
# components/allowlist_addon.py: parsing, allow semantics, session liveness,
# the CONNECT-stage and request-stage refusals, response streaming. Runs with
# a stub `mitmproxy` module, so no mitmproxy install is needed.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  ADDON="${AGENT_SANDBOX_TEST_ADDON:-$REPO_ROOT/components/allowlist_addon.py}"
  CFG="$BATS_TEST_TMPDIR/cfg"
  BASE="$BATS_TEST_TMPDIR/base"
  mkdir -p "$CFG" "$BASE" "$BATS_TEST_TMPDIR/stub/mitmproxy"
  cp "$BATS_TEST_DIRNAME/../helpers/mitmproxy_stub.py" "$BATS_TEST_TMPDIR/stub/mitmproxy/http.py"
  : >"$BATS_TEST_TMPDIR/stub/mitmproxy/__init__.py"
  echo 'options = None  # the driver gives them' >"$BATS_TEST_TMPDIR/stub/mitmproxy/ctx.py"
  export ADDON_STUB_DIR="$BATS_TEST_TMPDIR/stub" AGENT_SANDBOX_SESSION_BASE="$BASE"
  printf '# comment\napi.github.com   # trailing\n\n.example.org\n' >"$CFG/allowlist.txt"
  # The proxy serves live sessions only: the plain scenarios speak for this one, owned
  # by the test itself; DRIVE_TOKEN= makes a client anonymous.
  mkdir -p "$BASE/session.live"
  printf '%s %s\n' "$$" "$(awk '{print $22}' "/proc/$$/stat")" >"$BASE/session.live/owner.id"
  echo LIVE >"$BASE/session.live/proxy.token"
  : >"$BASE/session.live/allow.txt"
  export DRIVE_TOKEN=LIVE
}

# AGENT_SANDBOX_TEST_PYTHON may wrap the interpreter, e.g. "python3 -m trace --count ..." for coverage.
# shellcheck disable=SC2086
drive() { ${AGENT_SANDBOX_TEST_PYTHON:-python3} "$BATS_TEST_DIRNAME/../helpers/addon_driver.py" "$ADDON" "$CFG" "$@"; }

@test "the allowlist parses comments and whitespace; a leading dot means the domain and its subdomains" {
  run drive parse
  [ "$status" -eq 0 ]
  [[ "$output" == *"exact=api.github.com,example.org"* ]]
  [[ "$output" == *"suffix=.example.org"* ]]
  run drive allowed api.github.com example.org www.example.org notexample.org github.com
  [[ "$output" == *"api.github.com=True"* ]]
  [[ "$output" == *"example.org=True"* ]]
  [[ "$output" == *"www.example.org=True"* ]]
  [[ "$output" == *"notexample.org=False"* ]]
  [[ "$output" == *"github.com=False"* ]]
}

@test "a session's --allow counts only with that session's token, only while its owner is alive; a recycled pid never counts" {
  sleep 300 & # wait-ok: a process that only has to live
  local live=$!
  local st
  st=$(awk '{print $22}' "/proc/$live/stat")
  mkdir -p "$BASE/session.a" "$BASE/session.dead" "$BASE/session.recycled" "$BASE/session.noowner"
  printf '%s %s\n' "$live" "$st" >"$BASE/session.a/owner.id"
  printf '# header\npypi.org\n' >"$BASE/session.a/allow.txt"
  echo "tokenA" >"$BASE/session.a/proxy.token"
  echo "999999 1" >"$BASE/session.dead/owner.id"
  echo "dead.example" >"$BASE/session.dead/allow.txt"
  echo "tokenD" >"$BASE/session.dead/proxy.token"
  printf '%s %s\n' "$live" "1" >"$BASE/session.recycled/owner.id"
  echo "recycled.example" >"$BASE/session.recycled/allow.txt"
  echo "tokenR" >"$BASE/session.recycled/proxy.token"
  echo "noowner.example" >"$BASE/session.noowner/allow.txt"
  echo "tokenN" >"$BASE/session.noowner/proxy.token"
  # session.a's pypi.org is reachable ONLY with tokenA and while alive
  run drive allowed_tok tokenA pypi.org
  [[ "$output" == *"pypi.org=True"* ]]
  run drive allowed_tok tokenA dead.example recycled.example noowner.example
  [[ "$output" == *"dead.example=False"* ]]     # dead owner: never
  [[ "$output" == *"recycled.example=False"* ]] # recycled pid (start-time differs): never
  [[ "$output" == *"noowner.example=False"* ]]  # unstamped: never
  # the global list is always allowed, token or not; an unknown/absent token gets global only
  run drive allowed_tok tokenA api.github.com
  [[ "$output" == *"api.github.com=True"* ]]
  run drive allowed_tok "" pypi.org api.github.com
  [[ "$output" == *"pypi.org=False"* ]]      # no token: session --allow invisible
  [[ "$output" == *"api.github.com=True"* ]] # but the global list still applies
  run drive allowed_tok wrongtoken pypi.org
  [[ "$output" == *"pypi.org=False"* ]] # a non-matching token gets nothing extra
  kill "$live"
  wait "$live" 2>/dev/null || true
  run drive allowed_tok tokenA pypi.org
  [[ "$output" == *"pypi.org=False"* ]] # owner gone: the grant lapses even with the token
}

@test "--allow is isolated between concurrent sessions; the token rides CONNECT and inner tunnel requests inherit it" {
  sleep 300 & # wait-ok: a process that only has to live
  local live=$!
  local st
  st=$(awk '{print $22}' "/proc/$live/stat")
  mkdir -p "$BASE/session.a" "$BASE/session.b"
  printf '%s %s\n' "$live" "$st" >"$BASE/session.a/owner.id"
  echo "AAA" >"$BASE/session.a/proxy.token"
  echo "a.example" >"$BASE/session.a/allow.txt"
  printf '%s %s\n' "$live" "$st" >"$BASE/session.b/owner.id"
  echo "BBB" >"$BASE/session.b/proxy.token"
  echo "b.example" >"$BASE/session.b/allow.txt"
  # CONNECT: A reaches a.example with A's token; B (or no token) cannot
  run drive connect_tok AAA a.example
  [[ "$output" == *"blocked=False"* ]]
  run drive connect_tok BBB a.example
  [[ "$output" == *"blocked=True"* ]]
  run drive connect_tok none a.example
  [[ "$output" == *"blocked=True"* ]]
  run drive connect_tok BBB b.example
  [[ "$output" == *"blocked=False"* ]]
  # HTTPS tunnel: the CONNECT carries the token, the inner request (no header) inherits it
  run drive tunnel_tok AAA a.example a.example
  [[ "$output" == *"connect_blocked=False"* && "$output" == *"request_blocked=False"* ]]
  # after the client disconnects, the tunnel's remembered token is dropped
  run drive disconnect_tok AAA a.example
  [[ "$output" == *"after_disconnect_blocked=True"* ]]
  # a malformed Proxy-Authorization is no token: anonymous, refused even for a global host
  run drive connect_badauth a.example
  [[ "$output" == *"blocked=True"* ]]
  run drive connect_badauth api.github.com
  [[ "$output" == *"blocked=True"* ]]
  kill "$live"
  wait "$live" 2>/dev/null || true
}

@test "a session's [deny] takes hosts out of the global list and its own grant, for that session only (#221)" {
  sleep 300 & # wait-ok: a process that only has to live
  local live=$!
  local st
  st=$(awk '{print $22}' "/proc/$live/stat")
  mkdir -p "$BASE/session.a" "$BASE/session.b"
  printf '%s %s\n' "$live" "$st" | tee "$BASE/session.a/owner.id" >"$BASE/session.b/owner.id"
  echo "AAA" >"$BASE/session.a/proxy.token"
  echo "BBB" >"$BASE/session.b/proxy.token"
  printf 'a.example\n' >"$BASE/session.a/allow.txt"
  printf 'api.github.com\n.example.org\n' >"$BASE/session.a/deny.txt"
  : >"$BASE/session.b/allow.txt"
  run drive connect_tok AAA api.github.com # in the global list, denied here
  [[ "$output" == *"blocked=True"* ]]
  run drive connect_tok AAA www.example.org # a suffix line denies the subdomains too
  [[ "$output" == *"blocked=True"* ]]
  run drive connect_tok AAA a.example # its own grant, not denied
  [[ "$output" == *"blocked=False"* ]]
  run drive request_tok AAA api.github.com
  [[ "$output" == *"blocked=True"* && "$output" == *"denied for this session"* ]]
  run drive connect_tok BBB api.github.com # another session: the global list still applies
  [[ "$output" == *"blocked=False"* ]]
  run drive connect api.github.com # a session without the line: likewise
  [[ "$output" == *"blocked=False"* ]]
  kill "$live"
  wait "$live" 2>/dev/null || true
}

@test "a retrieve-only session: GET and HEAD pass, every other method is refused, but to the profile's own hosts (#223)" {
  sleep 300 & # wait-ok: a process that only has to live
  local live=$!
  local st
  st=$(awk '{print $22}' "/proc/$live/stat")
  mkdir -p "$BASE/session.a" "$BASE/session.b"
  printf '%s %s\n' "$live" "$st" | tee "$BASE/session.a/owner.id" >"$BASE/session.b/owner.id"
  echo "AAA" >"$BASE/session.a/proxy.token"
  echo "BBB" >"$BASE/session.b/proxy.token"
  printf 'api.anthropic.com\n' >"$BASE/session.a/allow.txt"
  printf 'api.anthropic.com\n' >"$BASE/session.a/retrieve-only.txt"
  : >"$BASE/session.b/allow.txt"
  run drive request_body AAA api.github.com GET /repos/x/y/issues
  [[ "$output" == *"blocked=False"* ]]
  run drive request_body AAA api.github.com HEAD /
  [[ "$output" == *"blocked=False"* ]]
  run drive request_body AAA api.github.com POST /repos/x/y/issues '{"title":"t"}'
  [[ "$output" == *"blocked=True"* && "$output" == *"POST (this session is retrieve-only"* ]]
  run drive request_body AAA api.github.com PATCH /repos/x/y/issues/1 '{}'
  [[ "$output" == *"blocked=True"* ]]
  run drive request_body AAA api.anthropic.com POST /v1/messages '{}' # the profile's own
  [[ "$output" == *"blocked=False"* ]]
  run drive request_body BBB api.github.com POST /repos/x/y/issues '{}' # another session
  [[ "$output" == *"blocked=False"* ]]
  grep -q $'\tapi.github.com\tPOST\t/repos/x/y/issues$' "$CFG/blocked.log"
  kill "$live"
  wait "$live" 2>/dev/null || true
}

@test "a retrieve-only session: a GraphQL query to api.github.com passes, a mutation is refused, by the body (#223)" {
  sleep 300 & # wait-ok: a process that only has to live
  local live=$!
  local st
  st=$(awk '{print $22}' "/proc/$live/stat")
  mkdir -p "$BASE/session.a"
  printf '%s %s\n' "$live" "$st" >"$BASE/session.a/owner.id"
  echo "AAA" >"$BASE/session.a/proxy.token"
  : >"$BASE/session.a/allow.txt"
  : >"$BASE/session.a/retrieve-only.txt"
  run drive request_body AAA api.github.com POST /graphql '{"query":"query { repository(owner:\"x\", name:\"y\") { issue(number: 1) { title } } }"}'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_body AAA api.github.com POST /graphql '{"query":"{ search(query: \"mutation\", type: ISSUE) { issueCount } }"}' # a string is not syntax
  [[ "$output" == *"blocked=False"* ]]
  run drive request_body AAA api.github.com POST /graphql '{"query":"mutation { addComment(input: {subjectId: \"x\", body: \"y\"}) { clientMutationId } }"}'
  [[ "$output" == *"blocked=True"* && "$output" == *"a GraphQL mutation"* ]]
  run drive request_body AAA api.github.com POST /graphql '{"query":"query A { a } mutation B { b }","operationName":"A"}' # any mutation in the document
  [[ "$output" == *"blocked=True"* ]]
  run drive request_body AAA api.github.com POST /graphql '[{"query":"{ a }"},{"query":"mutation { b }"}]' # a batch
  [[ "$output" == *"blocked=True"* ]]
  run drive request_body AAA api.github.com POST /graphql 'not json'
  [[ "$output" == *"blocked=True"* ]]
  run drive request_body AAA example.org POST /graphql '{"query":"{ a }"}' # only GitHub's endpoint is GraphQL-aware
  [[ "$output" == *"blocked=True"* ]]
  kill "$live"
  wait "$live" 2>/dev/null || true
}

@test "a request that belongs to no live session gets 407 with a Basic challenge, on CONNECT and plain HTTP alike, even for a global host" {
  # Measured on mitmproxy 12.2.2: before this, a client without the token (git, whose
  # libcurl waits for a challenge, or an agent that dropped it from HTTPS_PROXY) got the
  # global list and none of its session's [deny], retrieve-only or git refusal.
  DRIVE_TOKEN='' run drive connect api.github.com
  [[ "$output" == *"blocked=True"* && "$output" == *"status=407"* ]]
  [[ "$output" == *'challenge=Basic realm="agent-sandbox"'* ]]
  DRIVE_TOKEN='' run drive request api.github.com GET /zen
  [[ "$output" == *"status=407"* && "$output" == *"no live session's token"* ]]
  grep -q $'\tapi.github.com\tCONNECT\t-\tno session$' "$CFG/blocked.log"
  DRIVE_TOKEN=nosuch run drive connect api.github.com # a token no live session has
  [[ "$output" == *"status=407"* ]]
  run drive connect api.github.com # the session's own token
  [[ "$output" == *"blocked=False"* ]]
}

@test "a session with git = refuse: git's smart-HTTP transport is refused to any host, everything else passes (#224)" {
  sleep 300 & # wait-ok: a process that only has to live
  local live=$!
  local st
  st=$(awk '{print $22}' "/proc/$live/stat")
  mkdir -p "$BASE/session.a" "$BASE/session.b"
  printf '%s %s\n' "$live" "$st" | tee "$BASE/session.a/owner.id" >"$BASE/session.b/owner.id"
  echo "AAA" >"$BASE/session.a/proxy.token"
  echo "BBB" >"$BASE/session.b/proxy.token"
  : >"$BASE/session.a/allow.txt"
  : >"$BASE/session.b/allow.txt"
  : >"$BASE/session.a/git-refuse.txt"
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  run drive request_ua AAA github.com GET '/x/y.git/info/refs?service=git-upload-pack' ''
  [[ "$output" == *"blocked=True"* && "$output" == *"git's transport"* ]]
  run drive request_ua AAA github.com GET '/x/y.git/info/refs?service=git-receive-pack' ''
  [[ "$output" == *"blocked=True"* ]]
  run drive request_ua AAA github.com POST /x/y.git/git-receive-pack ''
  [[ "$output" == *"blocked=True"* ]]
  run drive request_ua AAA api.github.com GET /zen 'git/2.43.0' # git's own user agent, any path
  [[ "$output" == *"blocked=True"* ]]
  run drive request_ua AAA github.com GET /x/y 'Mozilla/5.0' # a page
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua AAA github.com GET /x/y/info/refs '' # not git's service query
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua BBB github.com GET '/x/y.git/info/refs?service=git-upload-pack' 'git/2.43.0' # another session
  [[ "$output" == *"blocked=False"* ]]
  kill "$live"
  wait "$live" 2>/dev/null || true
}

@test "a session with git = fetch: git's fetch passes, its push is refused (#github)" {
  mkdir -p "$BASE/session.f"
  printf '%s %s\n' "$$" "$(awk '{print $22}' "/proc/$$/stat")" >"$BASE/session.f/owner.id"
  echo FFF >"$BASE/session.f/proxy.token"
  : >"$BASE/session.f/allow.txt"
  : >"$BASE/session.f/git-push-refuse.txt"
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  run drive request_ua FFF github.com GET '/x/y.git/info/refs?service=git-upload-pack' 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua FFF github.com POST /x/y.git/git-upload-pack 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua FFF github.com GET '/x/y.git/info/refs?service=git-receive-pack' 'git/2.43.0'
  [[ "$output" == *"blocked=True"* && "$output" == *"git = fetch"* ]]
  run drive request_ua FFF github.com POST /x/y.git/git-receive-pack 'git/2.43.0'
  [[ "$output" == *"blocked=True"* ]]
}

@test "a retrieve-only session fetches with git where [net] git permits it, and never pushes (#280)" {
  # git's fetch is a POST to git-upload-pack: it reads, as a GraphQL query does.
  local R="$BASE/session.live/refused.log" adv='/x/y.git/info/refs?service=git-upload-pack'
  local radv='/x/y.git/info/refs?service=git-receive-pack'
  : >"$R"
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  : >"$BASE/session.live/retrieve-only.txt"
  # git = fetch: upload-pack passes, receive-pack is refused as a push
  : >"$BASE/session.live/git-push-refuse.txt"
  run drive request_ua LIVE github.com GET "$adv" 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua LIVE github.com POST /x/y.git/git-upload-pack 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua LIVE github.com GET "$radv" 'git/2.43.0'
  [[ "$output" == *"blocked=True"* && "$output" == *"git = fetch"* ]]
  run drive request_ua LIVE github.com POST /x/y.git/git-receive-pack 'git/2.43.0'
  [[ "$output" == *"blocked=True"* && "$output" == *"git = fetch"* ]]
  run drive request_ua LIVE github.com POST /x/y/issues 'git/2.43.0' # git's user agent is not a fetch
  [[ "$output" == *"blocked=True"* && "$output" == *"retrieve-only"* ]]
  rm "$BASE/session.live/git-push-refuse.txt"
  # git = allow: upload-pack passes, receive-pack is refused all the same
  run drive request_ua LIVE github.com POST /x/y.git/git-upload-pack 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua LIVE github.com GET "$radv" 'git/2.43.0'
  [[ "$output" == *"blocked=True"* && "$output" == *"retrieve-only"* ]]
  run drive request_ua LIVE github.com POST /x/y.git/git-receive-pack 'git/2.43.0'
  [[ "$output" == *"blocked=True"* && "$output" == *"retrieve-only"* ]]
  # git = refuse: upload-pack is refused as git's transport
  : >"$BASE/session.live/git-refuse.txt"
  run drive request_ua LIVE github.com GET "$adv" 'git/2.43.0'
  [[ "$output" == *"blocked=True"* && "$output" == *"git's transport"* ]]
  run drive request_ua LIVE github.com POST /x/y.git/git-upload-pack 'git/2.43.0'
  [[ "$output" == *"blocked=True"* && "$output" == *"git's transport"* ]]
  run cut -f2- "$R"
  [ "$output" = $'github.com\tGET\tgit push\ngithub.com\tPOST\tgit push\ngithub.com\tPOST\tretrieve-only\ngithub.com\tGET\tretrieve-only\ngithub.com\tPOST\tretrieve-only\ngithub.com\tGET\tgit refuse\ngithub.com\tPOST\tgit refuse' ]
}

@test "without retrieve-only, git = allow: git's fetch and push both pass (#280 leaves it)" {
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  run drive request_ua LIVE github.com POST /x/y.git/git-upload-pack 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua LIVE github.com GET '/x/y.git/info/refs?service=git-receive-pack' 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
  run drive request_ua LIVE github.com POST /x/y.git/git-receive-pack 'git/2.43.0'
  [[ "$output" == *"blocked=False"* ]]
}

@test "a session with hosts = public: any host passes CONNECT and requests, POST too; [deny] and other sessions keep the allowlist" {
  mkdir -p "$BASE/session.p"
  printf '%s %s\n' "$$" "$(awk '{print $22}' "/proc/$$/stat")" >"$BASE/session.p/owner.id"
  echo PPP >"$BASE/session.p/proxy.token"
  : >"$BASE/session.p/allow.txt"
  : >"$BASE/session.p/hosts-public.txt"
  printf 'shop.example\n' >"$BASE/session.p/deny.txt"
  run drive connect_tok PPP store.example.net # on no list
  [[ "$output" == *"blocked=False"* ]]
  run drive request_body PPP store.example.net POST /search 'q=laptop'
  [[ "$output" == *"blocked=False"* ]]
  run drive connect_tok PPP shop.example # denied for this session, public or not
  [[ "$output" == *"blocked=True"* ]]
  run drive request_tok PPP shop.example
  [[ "$output" == *"blocked=True"* && "$output" == *"denied for this session"* ]]
  run drive connect_tok LIVE store.example.net # another session: the allowlist applies
  [[ "$output" == *"blocked=True"* ]]
  rm "$BASE/session.p/owner.id" # a session no longer live: refused like any anonymous client
  run drive connect_tok PPP store.example.net
  [[ "$output" == *"blocked=True"* && "$output" == *"status=407"* ]]
}

@test "a non-allowed request gets a 403 with the allowlist message and is logged; an allowed one passes" {
  run drive request blocked.invalid POST /v1/x
  [[ "$output" == *"blocked=True"* ]]
  [[ "$output" == *"status=403"* ]]
  [[ "$output" == *"body=agent-sandbox: host 'blocked.invalid' is not in the allowlist."* ]]
  grep -q $'\tblocked.invalid\tPOST\t/v1/x$' "$CFG/blocked.log"
  run drive request api.github.com
  [[ "$output" == *"blocked=False"* ]]
  [ "$(wc -l <"$CFG/blocked.log")" -eq 1 ]
}

@test "a non-allowed CONNECT is refused with 403 and logged as CONNECT; an allowed one passes" {
  run drive connect example.com
  [[ "$output" == *"blocked=True"* ]]
  [[ "$output" == *"status=403"* ]]
  grep -q $'\texample.com\tCONNECT\t-$' "$CFG/blocked.log"
  run drive connect sub.example.org
  [[ "$output" == *"blocked=False"* ]]
}

@test "responses are streamed" {
  run drive responseheaders text/event-stream
  [[ "$output" == "stream=True" ]]
  run drive responseheaders application/octet-stream
  [[ "$output" == "stream=True" ]]
}

@test "the destination gate uses the request-line host, not a spoofable Host header (F1)" {
  # `GET http://<dest>/` with `Host: <allowlisted>` must be judged on <dest>,
  # the address mitmproxy actually dials, not the Host header. api.github.com is
  # allowlisted (see setup); evil.example is not.
  run drive request_spoof evil.example api.github.com
  [ "$status" -eq 0 ]
  [[ "$output" == *"blocked=True"* ]] # judged on the real destination
  run drive request_spoof api.github.com evil.example
  [[ "$output" == *"blocked=True"* ]] # and a header that names another host than it is refused
  run drive request_spoof api.github.com api.github.com
  [[ "$output" == *"blocked=False"* ]]
}

@test "_addr_is_public: public routable yes; loopback, private, link-local, ULA no" {
  run drive public 93.184.216.34 8.8.8.8 2606:4700:4700::1111
  [[ "$output" == *"93.184.216.34=True"* ]]
  [[ "$output" == *"8.8.8.8=True"* ]]
  [[ "$output" == *"2606:4700:4700::1111=True"* ]]
  run drive public 127.0.0.1 10.0.0.1 192.168.0.10 169.254.169.254 ::1 fd00::1 0.0.0.0
  local ip
  for ip in 127.0.0.1 10.0.0.1 192.168.0.10 169.254.169.254 ::1 fd00::1 0.0.0.0; do
    [[ "$output" == *"$ip=False"* ]]
  done
}

@test "server_connect refuses a non-public destination and passes a public one (F1)" {
  # literal IPs: no DNS needed
  run drive server_connect 127.0.0.1 9099
  [[ "$output" == *"aborted=True"* ]]
  run drive server_connect 169.254.169.254 80 # cloud metadata
  [[ "$output" == *"aborted=True"* ]]
  run drive server_connect 93.184.216.34 443 # public
  [[ "$output" == *"aborted=False"* ]]
}

@test "server_connect refuses an allowlisted NAME that resolves to a private address (DNS rebinding)" {
  # the name gate would allow it; the destination gate resolves and refuses.
  run drive server_connect_resolve rebind.example 127.0.0.1
  [[ "$output" == *"aborted=True"* ]]
  run drive server_connect_resolve legit.example 93.184.216.34
  [[ "$output" == *"aborted=False"* ]]
  # a name resolving to BOTH public and private is refused (any bad answer loses)
  run drive server_connect_resolve mixed.example 93.184.216.34 127.0.0.1
  [[ "$output" == *"aborted=True"* ]]
}

@test "a session's refusal is also appended to its own refused.log, with the reason; nothing reaches another session's" {
  mkdir -p "$BASE/session.o"
  printf '%s %s\n' "$$" "$(awk '{print $22}' "/proc/$$/stat")" >"$BASE/session.o/owner.id"
  echo OTHER >"$BASE/session.o/proxy.token"
  : >"$BASE/session.o/allow.txt"
  : >"$BASE/session.o/refused.log"
  local R="$BASE/session.live/refused.log"
  : >"$R"
  printf 'denied.example\n' >"$BASE/session.live/deny.txt"
  printf 'denied.example\n' >>"$CFG/allowlist.txt"
  run drive connect prefix.dev # not on the allowlist
  [[ "$output" == *"status=403"* ]]
  run drive request blocked.invalid POST /v1/x
  [[ "$output" == *"status=403"* ]]
  run drive connect denied.example
  [[ "$output" == *"status=403"* ]]
  run drive connect api.github.com # allowed: no line
  [[ "$output" == *"blocked=False"* ]]
  [ "$(wc -l <"$R")" -eq 3 ]
  local ts='[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
  grep -qE "^$ts"$'\tprefix\\.dev\tCONNECT\tallowlist$' "$R"
  grep -qE "^$ts"$'\tblocked\\.invalid\tPOST\tallowlist$' "$R"
  grep -qE "^$ts"$'\tdenied\\.example\tCONNECT\t\\[deny\\]$' "$R"
  [ ! -s "$BASE/session.o/refused.log" ]   # another live session learns nothing of it
  [ "$(wc -l <"$CFG/blocked.log")" -eq 3 ] # the host-wide log still has every one
}

@test "a policy refusal names its reason in refused.log: retrieve-only, git refuse, git push, a non-public dial" {
  local R="$BASE/session.live/refused.log"
  : >"$R"
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  : >"$BASE/session.live/retrieve-only.txt"
  run drive request_body LIVE api.github.com POST /repos/x/issues '{}'
  [[ "$output" == *"blocked=True"* ]]
  rm "$BASE/session.live/retrieve-only.txt"
  : >"$BASE/session.live/git-push-refuse.txt"
  run drive request_ua LIVE github.com POST /x/y.git/git-receive-pack 'git/2.43.0'
  [[ "$output" == *"blocked=True"* ]]
  : >"$BASE/session.live/git-refuse.txt"
  run drive request_ua LIVE github.com GET '/x/y.git/info/refs?service=git-upload-pack' 'git/2.43.0'
  [[ "$output" == *"blocked=True"* ]]
  printf '127.0.0.1\n' >>"$CFG/allowlist.txt"
  run drive tunnel_dest LIVE 127.0.0.1 # allowlisted by name, refused at the dial
  [[ "$output" == *"connect_blocked=False"* && "$output" == *"aborted=True"* ]]
  run cut -f2- "$R"
  [ "$output" = $'api.github.com\tPOST\tretrieve-only\ngithub.com\tPOST\tgit push\ngithub.com\tGET\tgit refuse\n127.0.0.1\tDEST\tnon-public' ]
}

@test "a refusal with no session goes to blocked.log only; an unwritable refused.log still gets the 403" {
  local R="$BASE/session.live/refused.log"
  : >"$R"
  DRIVE_TOKEN='' run drive connect prefix.dev
  [[ "$output" == *"status=407"* ]]
  grep -q $'\tprefix.dev\tCONNECT\t-\tno session$' "$CFG/blocked.log"
  [ ! -s "$R" ]
  # no refused.log (the session's briefing is off): none is created
  rm "$R"
  run drive connect prefix.dev
  [[ "$output" == *"status=403"* ]]
  [ ! -e "$R" ]
  # a write that fails changes nothing about the response
  : >"$R"
  chmod 0444 "$R"
  chmod 0555 "$BASE/session.live"
  run drive connect prefix.dev
  chmod 0755 "$BASE/session.live"
  [ "$status" -eq 0 ]
  [[ "$output" == *"blocked=True"* && "$output" == *"status=403"* ]]
  [ ! -s "$R" ]
  [ "$(grep -c $'\tprefix.dev\tCONNECT\t-$' "$CFG/blocked.log")" -eq 2 ]
}

@test "the session's token never goes upstream: it is taken off a CONNECT and a request that pass" {
  run drive upstream_headers LIVE api.github.com
  [ "$output" = $'blocked=False\nconnect=\nrequest=Accept' ]
}

# What the proxy cannot judge, it refuses. The driver runs a hook as mitmproxy does: an
# exception is logged and the request goes on, so a hook that fails shows as blocked=False.

@test "every hook that decides carries the guard; a new hook has to be named here" {
  run drive hooks
  [ "$status" -eq 0 ]
  # the four without it decide nothing: one forgets a closed connection's token, one streams
  # the response of a request that was judged, one refuses all it is asked, and until
  # configure is done the others refuse
  [ "$output" = $'client_disconnected=False\nconfigure=False\ndns_request=False\nhttp_connect=True\nrequest=True\nresponseheaders=False\nserver_connect=True' ]
}

# faults_refused REACHED HOOK HOST [METHOD PATH] -- with each of the addon's own functions
# failing in turn, the hook refuses, no log comes before the refusal, and the hook did call
# each function of REACHED.
faults_refused() {
  local fn out want="$1"
  shift
  out="$(drive faults "$@" 2>&1)" || return 1
  [[ "$out" == *$'\nopen=\nearly=' ]] || {
    echo "$*: $out"
    return 1
  }
  for fn in $want; do
    [[ "$out" =~ (reached=|,)$fn(,|$'\n') ]] || {
      echo "$*: not reached: $fn"
      return 1
    }
  done
}

@test "a hook refuses whichever of the addon's own functions fails, and logs only what it has refused" {
  # an allowed host, in a session whose lists refuse the request in the end
  : >"$BASE/session.live/retrieve-only.txt"
  : >"$BASE/session.live/refused.log"
  printf 'denied.example\n' >"$BASE/session.live/deny.txt"
  faults_refused "_token_from _strip_proxy_auth _session_dir _owner_alive _is_denied _load_allowlist _read_lines _parse
    _is_allowed _is_git_transport _session_has _is_git_push _retrieve_refusal _answer _log_blocked _log_refused" \
    request api.github.com POST /x/y.git/git-receive-pack
  faults_refused "_is_git_fetch _graphql_reads_only _graphql_strip" request api.github.com POST /graphql
  faults_refused "_answer _log_blocked _log_refused" request blocked.invalid
  faults_refused "_answer _log_blocked _log_refused" request denied.example
  DRIVE_TOKEN='' faults_refused "_refuse_anonymous _log_blocked" request api.github.com
  faults_refused "_session_dir _is_denied _load_allowlist _session_has _log_blocked _log_refused" http_connect blocked.invalid
  DRIVE_TOKEN='' faults_refused "_refuse_anonymous _log_blocked" http_connect api.github.com
  faults_refused "_forbidden_destination _addr_is_public _log_blocked _log_refused" server_connect 127.0.0.1
}

@test "a request whose method or path is not UTF-8 is refused like any other, and logged with its bytes shown" {
  local R="$BASE/session.live/refused.log"
  : >"$R"
  printf 'denied.example\n' | tee "$BASE/session.live/deny.txt" >>"$CFG/allowlist.txt"
  run drive request blocked.invalid $'G\xffT' /x
  [[ "$output" == *"status=403"* && "$output" == *"body=agent-sandbox: host 'blocked.invalid' is not in the allowlist."* ]]
  run drive request blocked.invalid GET $'/\xff'
  [[ "$output" == *"status=403"* && "$output" == *"is not in the allowlist."* ]]
  run drive request denied.example $'P\xe9ST' /
  [[ "$output" == *"status=403"* && "$output" == *"is denied for this session"* ]]
  DRIVE_TOKEN='' run drive request api.github.com GET $'/\xff'
  [[ "$output" == *"status=407"* ]]
  run cut -f2- "$CFG/blocked.log"
  [ "$output" = $'blocked.invalid\tG\\xffT\t/x\nblocked.invalid\tGET\t/\\xff\ndenied.example\tP\\xe9ST\t/\napi.github.com\tGET\t/\\xff\tno session' ]
  run cut -f2- "$R"
  [ "$output" = $'blocked.invalid\tG\\xffT\tallowlist\nblocked.invalid\tGET\tallowlist\ndenied.example\tP\\xe9ST\t[deny]' ]
}

@test "retrieve-only and the git refusals hold for a path or a method that is not UTF-8" {
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  : >"$BASE/session.live/retrieve-only.txt"
  run drive request api.github.com POST $'/repos/x/issues?\xff'
  [[ "$output" == *"status=403"* && "$output" == *"POST (this session is retrieve-only"* ]]
  run drive request api.github.com $'P\xffST' /repos/x/issues
  [[ "$output" == *"status=403"* && "$output" == *'P\xffST (this session is retrieve-only'* ]]
  rm "$BASE/session.live/retrieve-only.txt"
  : >"$BASE/session.live/git-push-refuse.txt"
  run drive request github.com POST $'/x/y.git/git-receive-pack?\xff'
  [[ "$output" == *"status=403"* && "$output" == *"git = fetch"* ]]
  : >"$BASE/session.live/git-refuse.txt"
  run drive request github.com POST $'/x/y.git/git-upload-pack?\xff'
  [[ "$output" == *"status=403"* && "$output" == *"git's transport"* ]]
}

@test "a retrieve-only session's GraphQL body that cannot be read is refused" {
  : >"$BASE/session.live/retrieve-only.txt"
  run drive request_undecodable LIVE api.github.com POST /graphql # its Content-Encoding is unknown
  [[ "$output" == *"status=403"* ]]
  grep -q $'\tapi.github.com\tPOST\t/graphql\tnot judged$' "$CFG/blocked.log"
  run drive request_body LIVE api.github.com POST /graphql "$(printf '%0100000d' 0 | tr 0 '[')" # nested too deep to parse
  [[ "$output" == *"blocked=True"* ]]
}

@test "a blocked.log that cannot be written changes no refusal, and the proxy's own log has the line" {
  # A directory in its place. Never a link to /dev/full: a read of that has no end. The
  # limit is for a mistake there.
  ulimit -v 4000000
  mkdir "$CFG/blocked.log"
  run drive request blocked.invalid POST /v1/x
  [[ "$output" == *"status=403"* && "$output" == *"body=agent-sandbox: host 'blocked.invalid' is not in the allowlist."* ]]
  [[ "$output" == *"blocked.log cannot be written"*"refused: blocked.invalid POST /v1/x"* ]]
  run drive connect blocked.invalid
  [[ "$output" == *"status=403"* ]]
  DRIVE_TOKEN='' run drive request api.github.com
  [[ "$output" == *"status=407"* ]]
  DRIVE_TOKEN='' run drive connect api.github.com
  [[ "$output" == *"status=407"* ]]
  run drive server_connect 127.0.0.1 9099
  [[ "$output" == *"aborted=True"* && "$output" == *"error=agent-sandbox: refused connection to a non-public address (127.0.0.1)."* ]]
  printf 'denied.example\n' | tee "$BASE/session.live/deny.txt" >>"$CFG/allowlist.txt"
  run drive request denied.example
  [[ "$output" == *"status=403"* && "$output" == *"is denied for this session"* ]]
  : >"$BASE/session.live/retrieve-only.txt"
  run drive request api.github.com POST /repos/x/issues
  [[ "$output" == *"status=403"* && "$output" == *"retrieve-only"* ]]
}

@test "a byte that is not UTF-8 in allowlist.txt spoils its own line and no other" {
  printf '# caf\xe9\nev\xe9.example\nlast.example\n' >>"$CFG/allowlist.txt"
  run drive request blocked.invalid
  [[ "$output" == *"status=403"* && "$output" == *"is not in the allowlist."* ]]
  run drive connect blocked.invalid
  [[ "$output" == *"status=403"* ]]
  run drive request api.github.com # a line before it
  [[ "$output" == *"blocked=False"* && "$output" != *"Addon error"* ]]
  run drive connect last.example # and one after it
  [[ "$output" == *"blocked=False"* && "$output" != *"Addon error"* ]]
  run drive connect ev.example
  [[ "$output" == *"status=403"* ]]
}

@test "an allowlist.txt that cannot be read refuses, and the 403 and the proxy's log say so; none at all is an empty one" {
  rm "$CFG/allowlist.txt"
  run drive request api.github.com
  [[ "$output" == *"status=403"* && "$output" == *"is not in the allowlist."* ]]
  mkdir "$CFG/allowlist.txt"
  run drive request api.github.com
  [[ "$output" == *"status=403"* ]]
  [[ "$output" == *"body=agent-sandbox: the proxy could not judge this request, so it is refused: allowlist.txt cannot be read (Is a directory)."* ]]
  [[ "$output" == *"could not judge GET to api.github.com, refused: allowlist.txt cannot be read (Is a directory)"* ]]
  run drive connect api.github.com
  [[ "$output" == *"status=403"* ]]
  grep -q $'\tapi.github.com\tGET\t/\tnot judged$' "$CFG/blocked.log"
}

@test "a session's list that is there and cannot be read refuses, never lost in silence" {
  local f
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  run drive request github.com POST /x/y.git/git-receive-pack
  [[ "$output" == *"blocked=False"* ]] # with none of them
  for f in deny.txt git-refuse.txt git-push-refuse.txt retrieve-only.txt; do
    mkdir "$BASE/session.live/$f"
    run drive request github.com POST /x/y.git/git-receive-pack
    [[ "$output" == *"status=403"* && "$output" == *"$f cannot be read (Is a directory)"* ]] || {
      echo "$f: $output"
      false
    }
    rmdir "$BASE/session.live/$f"
  done
  mkdir "$BASE/session.live/deny.txt"
  run drive connect github.com
  [[ "$output" == *"status=403"* ]]
}

@test "server_connect refuses a destination it cannot look up as a name" {
  # a label longer than a name can have: the lookup raises UnicodeError, not OSError
  run drive server_connect "$(printf 'a%.0s' {1..70}).example.org"
  [[ "$output" == *"aborted=True"* && "$output" == *"could not judge this connection"* ]]
  run drive server_connect_resolve unknown.example # and one that raises OSError
  [[ "$output" == *"aborted=True"* && "$output" == *"unknown.example cannot be looked up (Temporary failure in name resolution)"* ]]
  grep -q $'\tunknown.example\tDEST\t-\tnot judged$' "$CFG/blocked.log"
}

@test "the proxy passes HTTP only: each option for raw bytes is set off as the addon is loaded, and again when it is set" {
  run drive http_only
  [ "$output" = $'rawtcp=False\ntcp_hosts=[]\nignore_hosts=[]\nallow_hosts=[]\nstream_large_bodies=None\nvalidate_inbound_headers=True\nrawtcp_again=False\ntcp_hosts_again=[]\nignore_hosts_again=[]\nallow_hosts_again=[]\nstream_large_bodies_again=None\nvalidate_inbound_headers_again=True' ]
  RAWTCP=off run drive request api.github.com
  [[ "$output" == *"blocked=False"* ]]
}

@test "a DNS message in a tunnel is refused, and logged" {
  run drive dns
  [ "$output" = "killed=True" ]
  grep -q $'\tapi.github.com\tDNS\t-\tnot HTTP$' "$CFG/blocked.log"
}

@test "a proxy that cannot be held to HTTP refuses everything, and says why" {
  local how
  for how in stuck none; do
    RAWTCP="$how" run drive request api.github.com
    [[ "$output" == *"status=403"* && "$output" == *"it is refused: the proxy could not be held to HTTP."* ]]
    RAWTCP="$how" run drive connect api.github.com
    [[ "$output" == *"status=403"* ]]
    RAWTCP="$how" run drive server_connect 93.184.216.34 443
    [[ "$output" == *"aborted=True"* ]]
  done
}

# A request is compared as a server takes it: what refuses reads loosely, what allows exactly.

@test "a host is the same host in capitals, with a final dot, in full-width letters, with a soft hyphen, or as xn--" {
  local h
  printf '.up.example\nCAPS.Example\nbücher.example\n.straße.example\n' >>"$CFG/allowlist.txt"
  printf 'gist.up.example\nCAPITAL.up.example\n.bücher.up.example\n' >"$BASE/session.live/deny.txt"
  for h in gist.up.example GIST.up.example gist.up.example. gist.UP.example ｇｉｓｔ.up.example $'gi\u00adst.up.example' \
    'gist.up.example。' capital.up.example xn--bcher-kva.up.example a.XN--BCHER-KVA.up.example a.bücher.up.example; do
    run drive request "$h"
    [[ "$output" == *"status=403"* && "$output" == *"is denied for this session"* ]] || {
      echo "request to $h: $output"
      false
    }
    run drive connect "$h"
    [[ "$output" == *"status=403"* ]]
  done
  for h in ok.up.example caps.example caps.example. xn--bcher-kva.example bücher.example a.strasse.example API.github.com; do
    run drive connect "$h"
    [[ "$output" == *"blocked=False"* ]] || {
      echo "CONNECT $h: $output"
      false
    }
  done
  # none of the lines, the last no name that a lookup takes
  for h in upxexample notcaps.example a.bücher.example "$(printf 'a%.0s' {1..70}).example"; do
    run drive connect "$h"
    [[ "$output" == *"status=403"* ]]
  done
}

@test "a push is refused however its path is written; a page that names the service passes" {
  local p
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  : >"$BASE/session.live/git-push-refuse.txt"
  for p in /r.git/git-receive-pack /r.git/git%2Dreceive-pack /r.git/git%252Dreceive-pack /r.git/%25252525252567it-receive-pack /r.git/%2525252525252525252525252567it-receive-pack \
    /r.git/%67it-receive-pack?x "/r.git/git-receive-pack;a=1" /r.git/GIT-RECEIVE-PACK /r.git/git-receive-pack/ /r.git//git-receive-pack \
    /r.git/git-receive-pack/. /r.git/git-receive-pack/y/.. /r.git/git-receive-pack%20 /r.git/git-receive-pack. "/r.git/git-receive-pack#y" \
    /r.git/git-receive-pack%23y /r.git/git-receive-pack%3Fy /a%3Fb/git-receive-pack /a%23b/git-receive-pack '/r.git\git-receive-pack' \
    /r.git/git-receive-pack%00 "/r.git/info/refs?service=git-receive-pack" "/r.git/info/refs?service=git%2Dreceive-pack" \
    "/r.git/info//refs?service=git-receive-pack" "/r.git/INFO/refs/?a=b&service=GIT-receive-pack" /r.git/info/refs%3Fservice=git-receive-pack; do
    run drive request_ua LIVE github.com POST "$p" ''
    [[ "$output" == *"blocked=True"* && "$output" == *"git = fetch"* ]] || {
      echo "$p: $output"
      false
    }
  done
  for p in /docs/git-receive-pack.txt /docs/git-receive-pack/ja /search?q=git-receive-pack /r.git/git-upload-pack /x%20y/z \
    "/r.git/info/refs?service=git-upload-pack" /; do
    run drive request_ua LIVE github.com POST "$p" ''
    [[ "$output" == *"blocked=False"* ]] || {
      echo "$p: $output"
      false
    }
  done
  # git = refuse: the fetch too, as loosely
  : >"$BASE/session.live/git-refuse.txt"
  run drive request_ua LIVE github.com POST /r.git/git%2Dupload-pack/ ''
  [[ "$output" == *"git's transport"* ]]
}

@test "retrieve-only lets a POST pass as git's fetch only at the path git writes" {
  local p
  printf 'github.com\n' >>"$CFG/allowlist.txt"
  : >"$BASE/session.live/retrieve-only.txt"
  for p in /x/y.git/git-upload-pack /my%20project/_git/y/git-upload-pack /~me/y/git-upload-pack; do
    run drive request_ua LIVE github.com POST "$p" 'git/2.43.0'
    [[ "$output" == *"blocked=False"* ]] || {
      echo "$p: $output"
      false
    }
  done
  for p in "/issues#/git-upload-pack" "/issues;/git-upload-pack" /issues%3B/git-upload-pack /issues%23/git-upload-pack /issues%3F/git-upload-pack /issues%253F/git-upload-pack \
    /a/../issues/git-upload-pack /a/%2e%2e/git-upload-pack '/issues\git-upload-pack/git-upload-pack' /x.git/git%2Dupload-pack \
    /x.git/GIT-upload-pack /x.git/git-upload-pack/; do
    run drive request_ua LIVE github.com POST "$p" 'git/2.43.0'
    [[ "$output" == *"blocked=True"* && "$output" == *"retrieve-only"* ]] || {
      echo "$p: $output"
      false
    }
  done
  for p in PUT PATCH DELETE; do # a file of that name, say
    run drive request_ua LIVE github.com "$p" /repos/o/r/contents/git-upload-pack ''
    [[ "$output" == *"blocked=True"* && "$output" == *"$p (this session is retrieve-only"* ]]
  done
}

@test "retrieve-only takes for git's fetch the one request that git sends, not every request to a path of that name" {
  local git='Content-Type: application/x-git-upload-pack-request' json='Content-Type: application/json' m p h
  printf 'git.example\n' >>"$CFG/allowlist.txt"
  : >"$BASE/session.live/retrieve-only.txt"
  run drive request_with LIVE git.example POST /x/y.git/git-upload-pack 0000 "$git"
  [[ "$output" == *"status=None"* ]]
  while IFS='|' read -r m p h; do
    run drive request_with LIVE git.example "$m" "$p" '{}' "$h"
    [[ "$output" == *"status=403"* && "$output" == *"$m (this session is retrieve-only: GET and HEAD only)"* ]] || {
      echo "$m $p $h: $output"
      false
    }
  done <<X
PUT|/repos/o/r/contents/git-upload-pack|$json
PUT|/repos/o/r/contents/git-upload-pack|$git
DELETE|/repos/o/r/contents/git-upload-pack|$git
PATCH|/repos/o/r/labels/git-upload-pack|$json
POST|/api/v4/projects/1/repository/files/git-upload-pack|$json
POST|/files/git-upload-pack?content=x|$git
POST|/issues?title=/git-upload-pack|$git
POST|/x/y.git/info/refs?service=git-upload-pack|$git
POST|/x/y.git/git-upload-pack|X-Other: none
X
}

@test "retrieve-only refuses a GET or a HEAD that has a body, and says why; without a body, or in another session, it passes" {
  local m
  : >"$BASE/session.live/retrieve-only.txt"
  for m in GET HEAD; do
    run drive request_with LIVE api.github.com "$m" /x '{}' 'Content-Length: 2'
    [[ "$output" == *"status=403"* && "$output" == *"$m with a body (this session is retrieve-only: a read has none)"* ]]
    run drive request_with LIVE api.github.com "$m" /x '' 'Transfer-Encoding: chunked' # of no bytes even
    [[ "$output" == *"status=403"* ]]
    run drive request_with LIVE api.github.com "$m" /x '' 'Content-Length: 0'
    [[ "$output" == *"status=None"* ]]
    run drive request_with LIVE api.github.com "$m" /x ''
    [[ "$output" == *"status=None"* ]]
  done
  echo api.github.com >"$BASE/session.live/retrieve-only.txt" # the profile's own host
  run drive request_with LIVE api.github.com GET /x '{}' 'Content-Length: 2'
  [[ "$output" == *"status=None"* ]]
  rm "$BASE/session.live/retrieve-only.txt"
  run drive request_with LIVE api.github.com GET /x '{}' 'Content-Length: 2'
  [[ "$output" == *"status=None"* ]]
}

@test "a GraphQL document is read by its own rules for strings and comments" {
  local out
  # one JSON string to a line: those that write, then those that only read
  out="$(
    drive reads_only <<'X'
"mutation { a }"
"query Q { a(x: \"\"\" \\\"\"\" \"\"\") } mutation M { b }"
"#x\rmutation M { b }"
"#x\nsubscription { b }"
"{ a(x: 1\"\"mutation: 2) }"
"{ a(x: \"\\\\\") } mutation { b }"
"{ a(x: \"\"\"\"\"\") } mutation { b }"
"{ a }"
"{ a(x: \"mutation\") }"
"{ a(x: \"\"\" mutation \\\"\"\" mutation \"\"\") }"
"{ a } # mutation"
"{ a # mutation \" \n }"
"{ mutations }"
"{ a(x: \"\\\" mutation\") }"
X
  )"
  [ "$out" = "$(printf 'False\n%.0s' {1..7} && printf 'True\n%.0s' {1..7})" ]
  # a key that comes twice: one server takes the first, another the last
  : >"$BASE/session.live/retrieve-only.txt"
  run drive request_body LIVE api.github.com POST /graphql '{"query":"mutation { a }","query":"{ a }"}'
  [[ "$output" == *"blocked=True"* ]]
  run drive request_body LIVE API.github.com POST /graphql '{"query":"{ a }","variables":{"a":{"b":1},"c":{"b":1},"A":2}}'
  [[ "$output" == *"blocked=False"* ]]
}

@test "a GraphQL request that a server may read otherwise than the proxy does not pass as a query" {
  local q='{"query":"{ a }"}' how
  : >"$BASE/session.live/retrieve-only.txt"
  for how in "" "Content-Encoding gzip" "Content-Encoding Identity" "Content-Type application/x-www-form-urlencoded"; do
    # shellcheck disable=SC2086 # a name and a value, or nothing
    run drive request_body LIVE api.github.com POST /graphql "$q" $how
    [[ "$output" == *"blocked=False"* ]] || {
      echo "$how: $output"
      false
    }
  done
  # and what a search may have in its text
  for how in 'b&c=query; d' 'parse & query & plan' 'a; query; b' 'https://x.example/?a=1&query=foo'; do
    # shellcheck disable=SC2016 # GraphQL's own $
    run drive request_body LIVE api.github.com POST /graphql '{"query":"query S($query: String!) { a(x: $query) }","variables":{"query":"'"$how"'"}}'
    [[ "$output" == *"blocked=False"* ]] || {
      echo "$how: $output"
      false
    }
  done
  for how in quopri br deflate "gzip, gzip"; do
    run drive request_body LIVE api.github.com POST /graphql "$q" Content-Encoding "$how"
    [[ "$output" == *"blocked=True"* && "$output" == *"retrieve-only"* ]] || {
      echo "$how: $output"
      false
    }
  done
  run drive request_body LIVE api.github.com POST '/graphql?query=mutation%7Ba%7D' "$q"
  [[ "$output" == *"blocked=True"* ]]
  for how in '{"query":"{ a }","Query":"mutation { a }"}' '{"query":"{ a }","x":"&query=mutation { a }&y="}' '{"query":"{ a }","x":"&%71uery=mutation { a }&y="}' \
    '{"query":"{ a }","x":";query=mutation { a };y="}' '{"query":"{ a }","x":"&+query=mutation { a }&y="}' \
    '{"query":"{ a }","x":"&query={a(x:%22;%22)}%6Dutation{b}&y="}'; do
    run drive request_body LIVE api.github.com POST /graphql "$how"
    [[ "$output" == *"blocked=True"* ]] || {
      echo "$how: $output"
      false
    }
  done
}

@test "retrieve-only refuses a request with a header that names another method, whatever passes without it" {
  local git='Content-Type: application/x-git-upload-pack-request' h
  printf 'git.example\n' >>"$CFG/allowlist.txt"
  : >"$BASE/session.live/retrieve-only.txt"
  for h in X-HTTP-Method-Override X-HTTP-Method X-Method-Override x-http-method-override X_HTTP_Method_Override; do
    run drive request_with LIVE git.example GET /x '' "$h: DELETE"
    [[ "$output" == *"status=403"* && "$output" == *"a request whose $h header names another method (this session is retrieve-only: it reads)"* ]] || {
      echo "$h: $output"
      false
    }
  done
  run drive request_with LIVE git.example HEAD /x '' 'X-HTTP-Method: GET' # no value is looked at
  [[ "$output" == *"status=403"* ]]
  run drive request_with LIVE git.example POST /x/y.git/git-upload-pack 0000 "$git" 'X-HTTP-Method-Override: PUT'
  [[ "$output" == *"status=403"* && "$output" == *"names another method"* ]]
  run drive request_with LIVE api.github.com POST /graphql '{"query":"{ a }"}' 'X-HTTP-Method-Override: PUT'
  [[ "$output" == *"status=403"* && "$output" == *"names another method"* ]]
  run drive request_with LIVE git.example GET /x '' 'X-HTTP-Methods: DELETE' # another header
  [[ "$output" == *"status=None"* ]]
  rm "$BASE/session.live/retrieve-only.txt"
  run drive request_with LIVE git.example GET /x '' 'X-HTTP-Method-Override: DELETE'
  [[ "$output" == *"status=None"* ]]
}

@test "a GraphQL body passes as a query only as UTF-8, by its header and by its bytes" {
  local q='{"query":"{ a }"}' h
  : >"$BASE/session.live/retrieve-only.txt"
  for h in application/json 'application/json; charset=utf-8' 'application/json;charset="UTF-8"' 'application/json; charset = utf-8'; do
    run drive request_body LIVE api.github.com POST /graphql "$q" Content-Type "$h"
    [[ "$output" == *"blocked=False"* ]] || {
      echo "$h: $output"
      false
    }
  done
  for h in 'application/json; charset=utf-7' 'application/json; charset=utf-16' "application/json; charset*=UTF-8''utf-7" 'application/json; charset=' \
    'application/json; charset=utf-8; charset=utf-7' 'application/json; charset=utf-8x' "application/json; charset='utf-8'"; do
    run drive request_body LIVE api.github.com POST /graphql "$q" Content-Type "$h"
    [[ "$output" == *"blocked=True"* && "$output" == *"retrieve-only"* ]] || {
      echo "$h: $output"
      false
    }
  done
  run drive graphql_bytes
  [ "$output" = $'utf-8=True\nutf-8-sig=False\nutf-16=False\nutf-16-le=False\nutf-32-be=False\nlatin-1=False\nempty=False' ]
}

@test "a request with a line end or a NUL in a header's value is refused; a folded line passes" {
  local v
  for v in $'a\rHost: evil.example' $'a\nHost: evil.example' $'a\r\nHost: evil.example' $'\r' 'a\0Host: evil.example'; do
    run drive request_body LIVE api.github.com GET / '' X-A "$v"
    [[ "$output" == *"blocked=True"* && "$output" == *"its header X-A has a line end or a NUL in it"* ]] || {
      echo "${v@Q}: $output"
      false
    }
  done
  run drive request_body LIVE api.github.com GET / '' X-A $'a\r\n b\tc'
  [[ "$output" == *"blocked=False"* ]]
}

@test "a host's name of more than 255 characters is refused, in a session that may reach every public host too; a list's line may be of any length" {
  : >"$BASE/session.live/hosts-public.txt"
  printf 'gist.example\n' >"$BASE/session.live/deny.txt"
  run drive folding gist.example 200 # as a lookup takes it, the denied name
  [[ "$output" == *"request=403"*"denied for this session"*"http_connect=403"*"denied for this session"* && "$output" == *"named=403"* ]]
  run drive folding gist.example 60000 # longer than a name can be
  [[ "$output" == *"request=403"*"a host's name of more than 255 characters."*"http_connect=403"*"more than 255 characters."* && "$output" == *"named=403"* ]]
  run drive folding other.example 300 # denied by no line
  [[ "$output" == *"request=403"*"http_connect=403"* ]]
  printf 'g%0400dist.example\n' 0 | sed $'s/0/\u00ad/g' >"$BASE/session.live/deny.txt"
  run drive folding gist.example 0
  [[ "$output" == *"request=403"*"denied for this session"*"http_connect=403"*"denied for this session"* ]]
}

@test "a request that names another host than the one it is sent to is refused, and both are named" {
  local R="$BASE/session.live/refused.log" h
  : >"$R"
  printf '2606:4700::1111\n' >>"$CFG/allowlist.txt"
  for h in - api.github.com api.github.com:443 api.github.com:8080 API.GitHub.com api.github.com. api.github.com:; do
    run drive names_host api.github.com "$h"
    [[ "$output" == *"status=None"* ]] || {
      echo "$h: $output"
      false
    }
  done
  run drive names_host 2606:4700::1111 '[2606:4700::1111]:443'
  [[ "$output" == *"status=None"* ]]
  run drive names_host api.github.com api.github.com "api.github.com:443" api.github.com # all three, and all the same
  [[ "$output" == *"status=None"* ]]
  [ ! -s "$R" ]
  run drive names_host api.github.com evil.example
  [[ "$output" == *"status=403"* && "$output" == *"body=agent-sandbox: a request to 'api.github.com' that names another host, 'evil.example', is refused."* ]]
  for h in 'api.github.com, api.github.com' 'api.github.com, evil.example' $'api.github.com\r\n evil.example' '' gist.github.com \
    '[api.github.com' 'api.github.com:80:80' 'x@api.github.com' api.github.com/ '[2606:4700::1111]'; do
    run drive names_host api.github.com "$h"
    [[ "$output" == *"status=403"* && "$output" == *"names another host"* ]] || {
      echo "$h: $output"
      false
    }
  done
  run drive names_host api.github.com api.github.com evil.example:443 # the target a whole URL
  [[ "$output" == *"status=403"* && "$output" == *"'evil.example:443'"* ]]
  run drive names_host api.github.com api.github.com '' evil.example # the TLS server name
  [[ "$output" == *"status=403"* && "$output" == *"'evil.example'"* ]]
  grep -q $'\tapi.github.com\tGET\t/\tHost: evil.example$' "$CFG/blocked.log"
  [ "$(cut -f2- "$R" | sort -u)" = $'api.github.com\tGET\tHost header' ]
}

@test "a control character of a request is written as its number, in each log, and a field stays a field" {
  local R="$BASE/session.live/refused.log"
  : >"$R"
  run drive request blocked.invalid $'G\e[2JT' $'/a\tb\nc\x7f\u009bd\u00e9'
  [[ "$output" == *"status=403"* ]]
  [ "$(cut -f2- "$CFG/blocked.log")" = $'blocked.invalid\tG\\x1b[2JT\t/a\\x09b\\x0ac\\x7f\\x9bdé' ]
  [ "$(cut -f2- "$R")" = $'blocked.invalid\tG\\x1b[2JT\tallowlist' ]
  rm "$CFG/blocked.log"
  mkdir "$CFG/blocked.log" # and the proxy's own log, which has the line then
  run drive request blocked.invalid $'G\e[2JT' /
  [[ "$output" == *'refused: blocked.invalid G\x1b[2JT /'* && "$output" != *$'\e'* ]]
}
