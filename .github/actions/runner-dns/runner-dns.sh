#!/bin/bash
# Point a GitHub-hosted runner back at its usual resolver when api.github.com resolves to the
# runner itself. ci.yml's two e2e jobs run this right before the install.
#
# Why: some hosted runners send api.github.com through an egress proxy of GitHub's own. Their
# /etc/resolv.conf names GitHub's resolver, 127.0.0.100, first, which answers 127.0.0.2, where
# that proxy listens. asb's proxy refuses an address that is not public, as designed
# (components/allowlist_addon.py), so the e2e jobs fail on such a runner.
# Which runner a job gets is chance: actions/runner-images#15583 and #15496. The mend is
# ddev's (ddev/ddev#9434): systemd-resolved's stub, a runner's resolver without the proxy.
#
# Not known: whether this was the cause of the red runs before #567, which printed none; whether
# every release's runners have the stub file; and that this works here, until a run shows it.
#
# Right before the install and not earlier, in case GitHub's agent writes resolv.conf again
# (not known).
#
# It never decides a result: what it cannot mend is left as it was, with a warning, and exit 0.
# The check after it then fails and prints why (tests/helpers/proxy-diagnosis.sh).
#
# REMOVE this directory, its two steps in ci.yml and tests/unit/runner-dns.bats when the
# `runner-dns` notices stop appearing on the runs.
set -uo pipefail

HOST=api.github.com
RESOLV_CONF=${RESOLV_CONF:-/etc/resolv.conf}
STUB=${STUB_RESOLV_CONF:-/run/systemd/resolve/stub-resolv.conf}

# addresses -- what HOST resolves to now, each address once, on one line; empty for no answer
addresses() { timeout 30 getent ahosts "$HOST" | awk '!seen[$1]++ { printf "%s%s", s, $1; s = " " }'; }
# loopback ADDRESSES -- one of them is the runner itself
loopback() { [[ " $1" =~ \ (127\.|::1( |$)) ]]; }
warn() {
  echo "::warning title=runner-dns::$HOST resolves to $before, this runner itself, and $*; asb's proxy will refuse it"
  exit 0
}

before=$(addresses)
echo "$HOST resolves to: ${before:-(no answer)}"
loopback "$before" || exit 0

[[ -r "$STUB" ]] || warn "there is no $STUB to use instead"
own=$RESOLV_CONF.runner-dns # the runner's own, a link kept as one
{ sudo cp -dpT "$RESOLV_CONF" "$own" && sudo ln -sf "$STUB" "$RESOLV_CONF"; } \
  || warn "$RESOLV_CONF could not be linked to $STUB"
sudo resolvectl flush-caches || true

after=$(addresses)
if [[ -z "$after" ]] || loopback "$after"; then
  # The runner's own again: with no answer at all, the install would stop at its downloads,
  # before the check that says why.
  back="its own $RESOLV_CONF is back"
  sudo mv -fT "$own" "$RESOLV_CONF" || back="its own $RESOLV_CONF could not be put back"
  sudo resolvectl flush-caches || true
  warn "to ${after:-nothing} with $STUB, so $back"
fi
echo "::notice title=runner-dns::$HOST resolved to $before, this runner itself; with $STUB it resolves to $after"
exit 0
