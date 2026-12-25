#!/usr/bin/env bats
# tests/helpers/proxy-diagnosis.sh: what CI prints when the installed proxy gave no answer for
# an allowed host. curl is a stub here, and the names looked up need no network.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  D="$REPO_ROOT/tests/helpers/proxy-diagnosis.sh"
  T="$BATS_TEST_TMPDIR"
  mkdir -p "$T/bin" "$T/cfg"
  printf '#!/bin/sh\nprintf "%%s\\n" "$@" >"%s"\necho "curl: (6) http://user:hunter2@h/ said no" >&2\nexit 6\n' "$T/curl.args" >"$T/bin/curl"
  chmod +x "$T/bin/curl"
  printf '%s\n' 'Loading script' '[127.0.0.1:1] error establishing server connection: [Errno -3] no name' \
    'GET http://tok3n:x@127.0.0.1:8888/' 'Proxy-Authorization: Basic c2VjcmV0' >"$T/log"
}
diagnose() { PATH="$T/bin:$PATH" run "$D" "$1" "$T/cfg" "$(command -v python3)" "$T/log"; }
line() { printf '2026-12-25T00:00:00\t%s\t%s\t%s\n' "$@"; }

@test "a DEST line for the host: the addon's refusal, with the address, whatever is refused of other hosts" {
  {
    line other.example DEST '10.0.0.1 (from other.example)'
    line localhost CONNECT -
    line localhost DEST '127.0.0.1 (from localhost)'
  } >"$T/cfg/blocked.log"
  diagnose localhost
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\tlocalhost\tDEST\t127.0.0.1 (from localhost)\n'* ]]
  [[ "$output" == *$'\tlocalhost\tCONNECT\t-\n'* ]]
  [[ "$output" != *other.example* ]]
  [[ "$output" == *$'127.0.0.1\tis_global=False'* ]]
  [[ "$output" == *"Python $(python3 -c 'import platform; print(platform.python_version())') "* ]]
  [[ "${lines[-1]}" == "=== a DEST line: the addon refused localhost for the non-public address on that line ===" ]]
}

@test "no DEST line for the host: the connection or TLS, with each one's own words" {
  {
    line other.example DEST '10.0.0.1 (from other.example)'
    line nosuch.invalid CONNECT $'-\tno session' # a check's probe with no token
    line xnosuch.invalid DEST '10.0.0.1 (from xnosuch.invalid)'
  } >"$T/cfg/blocked.log"
  diagnose nosuch.invalid
  [ "$status" -eq 0 ]
  [[ "$output" != *"(from "* ]]
  [[ "$output" == *"getaddrinfo failed: gaierror: "* ]]
  [[ "$output" == *"curl: (6) "* ]]
  [[ "$output" == *"error establishing server connection: [Errno -3] no name"* ]]
  [[ "${lines[-1]}" == "=== no DEST line: the addon refused no address of nosuch.invalid. The connection or TLS failed "*", or the proxy did not run or did not know the session ===" ]]
}

@test "a line that ends in 'not judged': the addon's own refusal, no address or rule blamed" {
  {
    line nosuch.invalid CONNECT $'-\tno session'
    line nosuch.invalid DEST $'-\tnot judged'
  } >"$T/cfg/blocked.log"
  diagnose nosuch.invalid
  [ "$status" -eq 0 ]
  [[ "${lines[-1]}" == "=== a line ending in 'not judged': the addon could not judge nosuch.invalid and refused it. Its lookup failed "* ]]
  line nosuch.invalid DEST '10.0.0.1 (from nosuch.invalid)' >>"$T/cfg/blocked.log" # and one that names an address
  diagnose nosuch.invalid
  [[ "${lines[-1]}" == "=== a DEST line: the addon refused nosuch.invalid for the non-public address on that line ===" ]]
}

@test "the host refused by name: said so, and the network is not blamed" {
  {
    line nosuch.invalid CONNECT $'-\tno session'
    line nosuch.invalid CONNECT -
  } >"$T/cfg/blocked.log"
  diagnose nosuch.invalid
  [ "$status" -eq 0 ]
  [[ "${lines[-1]}" == "=== no DEST line, but the addon refused nosuch.invalid by name "* ]]
}

@test "nothing secret is printed, and curl goes past the proxy with no ~/.curlrc" {
  line nosuch.invalid GET 'http://u:hunter3@h/' >"$T/cfg/blocked.log"
  diagnose nosuch.invalid
  [ "$status" -eq 0 ]
  local s
  for s in hunter2 hunter3 tok3n c2VjcmV0; do
    [[ "$output" != *"$s"* ]] || {
      echo "printed: $s"
      false
    }
  done
  [[ "$output" == *'http://***@127.0.0.1:8888/'* ]]
  [ "$(head -n 1 "$T/curl.args")" = -q ] # curl takes -q only as its first argument
  grep -qx -- '--noproxy' "$T/curl.args"
  grep -qx 'https://nosuch.invalid/' "$T/curl.args"
}

@test "with nothing to read it says so, and still exits 0" {
  PATH="$T/bin:$PATH" run "$D" nosuch.invalid "$T/none" "$T/none/python3" "$T/none.log"
  [ "$status" -eq 0 ]
  [[ "$output" == *"(no such file: the proxy has refused nothing, or never ran)"* ]]
  [[ "$output" == *"(the lookup did not finish: status 127)"* ]]
  [[ "$output" == *"(empty, or no such file: $T/none.log)"* ]]
  [[ "${lines[-1]}" == "=== no DEST line: the addon refused no address of nosuch.invalid. "* ]]
}

@test "ci.yml: the systemd job prints the diagnosis when its proxy check fails, after stopping the service, and the check itself still fails the job" {
  python3 - "$REPO_ROOT/.github/workflows/ci.yml" <<'PY'
import sys, yaml
steps = yaml.safe_load(open(sys.argv[1]))["jobs"]["e2e-real-systemd"]["steps"]
names = [s.get("name") for s in steps]
check, why = names.index("The installed proxy enforces the allowlist"), names.index("Why the proxy check failed")
assert why == check + 1, names
assert steps[check]["id"] == "proxy" and "continue-on-error" not in steps[check], steps[check]
assert steps[why]["if"] == "failure() && steps.proxy.outcome == 'failure'", steps[why]
run = steps[why]["run"]
assert 0 <= run.index("systemctl --user stop") < run.index("journalctl --sync || true") < run.index("journalctl --no-pager") < run.index("tests/helpers/proxy-diagnosis.sh api.github.com"), run
PY
}
