#!/usr/bin/env bash
# tests/helpers/proxy-diagnosis.sh HOST CONFIG_DIR PROXY_PYTHON LOG -- why did the installed
# proxy give no answer for HOST, a host its allowlist has? For a check that has failed in CI
# (tests/e2e/install.bats, and ci.yml's e2e-real-systemd job): it prints what tells the two
# causes apart, changes nothing, and always exits 0. The verdict stays the check's.
#
# An allowed host gets no answer for one of these (components/allowlist_addon.py):
# (a) the addon refused it: server_connect refuses a host when ANY address its name resolves
#     to is not public, and writes a DEST line, with that address, in blocked.log;
# (b) the addon could not judge it, and refused: its lookup of the name failed (a DEST line), or
#     a list could not be read. The line ends in `not judged`, and the proxy's log has the cause;
# (c) the proxy could not connect: the connection or TLS failed. No DEST line;
#     the reason is in the proxy's own log.
# (d) the addon refused its name (a CONNECT line) or did not know the session (that line ends in
#     `no session`, as the line a check's own probe with no token leaves), or no proxy ran.
#
# CONFIG_DIR holds blocked.log. PROXY_PYTHON is the interpreter the proxy runs on: what
# ipaddress calls global differs between Python versions. LOG is the proxy's log as a file.
# The lookup and curl's result are of now, not of the failed request; a DEST line has the
# address the addon saw then.
#
# Nothing secret is printed: blocked.log holds no token, curl is given none and reads no
# ~/.curlrc, and what a URL or a header of the log could carry is masked.
set -uo pipefail

host="${1:?HOST}" config="${2:?CONFIG_DIR}" py="${3:?PROXY_PYTHON}" log="${4:?LOG}"

# mask -- stdin with a URL's user:password and an authorization header's value masked
mask() { sed -E 's#(://)[^/@[:space:]]+@#\1***@#g; s/(authorization["'\'']?[:=,]?[[:space:]]*).*/\1***/I'; }

echo "=== why the proxy gave no answer for $host ($(date '+%F %T %Z')) ==="

echo "--- $config/blocked.log, its lines for $host:"
lines=""
if [[ -r "$config/blocked.log" ]]; then
  lines="$(awk -F'\t' -v h="$host" '$2 == h' "$config/blocked.log" | tail -n 50 | mask)"
  printf '%s\n' "${lines:-(none)}"
else
  echo "(no such file: the proxy has refused nothing, or never ran)"
fi

echo "--- the addresses $host resolves to now, as the addon asks, by the proxy's Python:"
timeout 30 "$py" -I - "$host" <<'PY' 2>&1 || echo "(the lookup did not finish: status $?)"
import ipaddress, socket, sys

print("Python", sys.version.split()[0], sys.executable)
try:
    found = socket.getaddrinfo(sys.argv[1], None, proto=socket.IPPROTO_TCP)
except Exception as exc:
    print(f"getaddrinfo failed: {type(exc).__name__}: {exc}")
else:
    for ip in dict.fromkeys(ai[4][0] for ai in found):
        print(f"{ip}\tis_global={ipaddress.ip_address(ip).is_global}")
PY

echo "--- curl to https://$host/, past the proxy:"
curl -q -sS --noproxy '*' --max-time 20 -o /dev/null \
  -w 'HTTP %{http_code}, address %{remote_ip}, seconds: lookup %{time_namelookup}, connected %{time_connect}, TLS %{time_appconnect}\n' \
  "https://$host/" 2>&1 | mask

echo "--- the proxy's log (its last 200 lines):"
if [[ -s "$log" ]]; then
  tail -n 200 -- "$log" | mask
else
  echo "(empty, or no such file: $log)"
fi

if awk -F'\t' '$3 == "DEST" && $5 != "not judged" { found = 1 } END { exit !found }' <<<"$lines"; then
  echo "=== a DEST line: the addon refused $host for the non-public address on that line ==="
elif awk -F'\t' '$5 == "not judged" { found = 1 } END { exit !found }' <<<"$lines"; then
  echo "=== a line ending in 'not judged': the addon could not judge $host and refused it. Its lookup failed (a DEST line), or a list could not be read; the proxy's log has the cause ==="
elif awk -F'\t' 'NF && $5 != "no session" { found = 1 } END { exit !found }' <<<"$lines"; then
  echo "=== no DEST line, but the addon refused $host by name (its lines above): the allowlist or the session's rules, not the network ==="
else
  echo "=== no DEST line: the addon refused no address of $host. The connection or TLS failed (the proxy's log), or the proxy did not run or did not know the session ==="
fi
exit 0
