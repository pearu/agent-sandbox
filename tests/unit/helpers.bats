#!/usr/bin/env bats
# Engine helper functions, called directly after sourcing the engine.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  source_engine
}

@test "_as_split splits on the given separators and does not glob" {
  local -a out=()
  _as_split out ':' '/a:/b*::/c'
  [ "${#out[@]}" -eq 4 ]
  [ "${out[0]}" = '/a' ]
  [ "${out[1]}" = '/b*' ]
  [ "${out[2]}" = '' ]
  [ "${out[3]}" = '/c' ]
  local -a e=()
  _as_split e $': \t\n' 'FOO BAR:BAZ'
  [ "${e[*]}" = 'FOO BAR BAZ' ]
}

@test "_as_placeholder_register: an existing path that is gone by the time the list is locked is the launch's own" {
  HOME="$BATS_TEST_TMPDIR/home"
  unset XDG_STATE_HOME
  mkdir -p "$HOME/.claude" "$BATS_TEST_TMPDIR/session"
  local p="$HOME/.claude/.claude.json" state="$HOME/.local/state/agent-sandbox"
  _session_dir="$BATS_TEST_TMPDIR/session"
  _as_placeholder_files=()
  _as_placeholder_maybe=("$p") # existed when the binds were built; absent and unlisted now
  _as_placeholder_register
  grep -qxF "$p" "$state/placeholders"
  [ "${_as_placeholder_files[*]}" = "$p" ]
  grep -qxF "$p" "$_session_dir/placeholders"
  [ "${#_as_placeholder_maybe[@]}" -eq 0 ]
}

@test "_as_path_protected: secret stores, the control plane and directories containing them; siblings pass" {
  HOME="$BATS_TEST_TMPDIR/home"
  mkdir -p "$HOME/.ssh" "$HOME/.gnupg/sub" "$HOME/.config/gcloud" "$HOME/.kube" "$HOME/.config/gh" \
    "$HOME/.local/share/keyrings" "$HOME/.config/agent-sandbox/trust" "$HOME/.mitmproxy" \
    "$HOME/.local/share/agent-sandbox" "$HOME/.local/bin" "$HOME/.config/systemd/user" \
    "$HOME/.local/state/agent-sandbox/claude" \
    "$HOME/.config/nvim" "$HOME/.local/share/fonts" "$HOME/.cargo" "$HOME/.sshfoo" "$HOME/.local/state/other"
  : >"$HOME/.netrc"
  local p _prot_what _prot_path _prot_how
  for p in "$HOME/.ssh" "$HOME/.gnupg/sub" "$HOME/.config/gcloud" "$HOME/.kube" "$HOME/.config/gh" \
    "$HOME/.local/share/keyrings" "$HOME/.netrc" "$HOME/.git-credentials"; do
    _as_path_protected "$p"
    [ "$_prot_what" = "the secret store" ]
  done
  for p in "$HOME/.config/agent-sandbox/trust" "$HOME/.mitmproxy" "$HOME/.local/share/agent-sandbox" \
    "$HOME/.local/bin" "$HOME/.config/systemd/user" "$HOME/.local/state/agent-sandbox/claude"; do
    _as_path_protected "$p"
    [ "$_prot_what" = "the sandbox's own control plane" ]
  done
  # a directory that contains a protected path exposes it
  for p in "$HOME/.config" "$HOME/.local" "$HOME/.local/share"; do
    _as_path_protected "$p"
    [ "$_prot_how" = contains ]
  done
  # ~/.local/bin, and what is in it, is not protected read-only; what contains it still is
  run ! _as_path_protected "$HOME/.local/bin" read-only
  run ! _as_path_protected "$HOME/.local/bin/claude" read-only
  _as_path_protected "$HOME/.local/bin" copy
  _as_path_protected "$HOME/.local" read-only
  # siblings and look-alikes are fine: the match is exact or by path component
  for p in "$HOME/.config/nvim" "$HOME/.local/share/fonts" "$HOME/.cargo" "$HOME/.sshfoo" "$HOME/.local/state/other"; do
    run ! _as_path_protected "$p"
  done
}

@test "_as_session_base honours the override, else XDG_RUNTIME_DIR, else /tmp" {
  AGENT_SANDBOX_SESSION_BASE="/x/y" run _as_session_base
  [ "$output" = "/x/y" ]
  unset AGENT_SANDBOX_SESSION_BASE
  XDG_RUNTIME_DIR="$BATS_TEST_TMPDIR" run _as_session_base
  [ "$output" = "$BATS_TEST_TMPDIR/agent-sandbox.$(id -u)" ]
  XDG_RUNTIME_DIR="/nonexistent/dir" run _as_session_base
  [ "$output" = "/tmp/agent-sandbox.$(id -u)" ]
}

@test "_as_session_begin stamps the owner's own pid and its real start time" {
  # Regression: $BASHPID inside a $(...) is the substitution's subshell, so the
  # recorded start time used to belong to the wrong process and every liveness
  # check saw the owner as dead.
  # shellcheck disable=SC2030 # each @test is its own subshell; this export is for this test only
  export AGENT_SANDBOX_SESSION_BASE="$BATS_TEST_TMPDIR/base"
  (
    _session_dir=""
    _as_session_begin
    read -r pid start <"$_session_dir/owner.id"
    real="$(awk '{print $22}' "/proc/$pid/stat")"
    [ "$pid" = "$BASHPID" ]
    [ "$start" = "$real" ]
    [ -n "$start" ] && [ "$start" != 0 ]
    trap - EXIT # leave the dir for the check below
  )
  [ -d "$BATS_TEST_TMPDIR/base" ]
  compgen -G "$BATS_TEST_TMPDIR/base/session.*" >/dev/null
}

@test "_as_session_sweep reaps dead and recycled-pid dirs, keeps live and unstamped" {
  local base="$BATS_TEST_TMPDIR/base"
  mkdir -p "$base/session.dead" "$base/session.live" "$base/session.unstamped" "$base/session.recycled"
  sleep 300 & # wait-ok: a process that only has to live
  local live=$!
  echo "999999 1" >"$base/session.dead/owner.id"
  printf '%s %s\n' "$live" "$(awk '{print $22}' "/proc/$live/stat")" >"$base/session.live/owner.id"
  printf '%s %s\n' "$live" "1" >"$base/session.recycled/owner.id"
  _as_session_sweep "$base"
  kill "$live" 2>/dev/null
  [ ! -d "$base/session.dead" ]
  [ ! -d "$base/session.recycled" ]
  [ -d "$base/session.live" ]
  [ -d "$base/session.unstamped" ]
}

# ca_check_fixture -- a keeper directory whose CA record names a bundle of the test's
# own, and two mountinfo files: one with a mount at that path, one without. The
# bundle's mtime is an instant, T (2026-10-21 06:00:12 UTC): a date string given to
# `touch -d` is read as UTC by some coreutils and as local time by others. The engine
# shows that time to the user in local time, so WHEN is T in the test's own zone.
ca_check_fixture() {
  SB="$BATS_TEST_TMPDIR/sb"
  B="$BATS_TEST_TMPDIR/etc ssl/ca-certificates.crt" # a space: mountinfo escapes it
  T=1792562412
  WHEN="$(date -d "@$T" '+%F %T')"
  mkdir -p "$SB/keeper" "${B%/*}"
  printf 'CERTS\n' >"$B"
  touch -m -d "@$T" "$B"
  printf '%s\t%s\n' "$B" "$(sha256sum "$B" | cut -d' ' -f1)" >"$SB/keeper/ca"
  printf '1 0 0:1 / / rw - tmpfs tmpfs rw\n2 1 0:2 /x %s ro - ext4 /dev/x ro\n' \
    "${B// /\\040}" >"$BATS_TEST_TMPDIR/mi.bound"
  printf '1 0 0:1 / / rw - tmpfs tmpfs rw\n3 1 0:3 /x %s ro - ext4 /dev/x ro\n' \
    "${B%/*}" >"$BATS_TEST_TMPDIR/mi.lost"
  # shellcheck disable=SC2034 # read by the engine's functions, by dynamic scope
  invoked=asb profile=claude _self_cmd=claude _role=gate
}

@test "_as_ca_check: the bind gone from the keeper's mountinfo is a loud line naming when, and the --shutdown" {
  ca_check_fixture
  _as_ca_check "$SB" "$BATS_TEST_TMPDIR/mi.lost"
  [ "$_ca_note" = "warning — role 'gate': the host replaced $B (at $WHEN) and the sandbox lost the proxy's CA -- HTTPS fails until the role is restarted: asb --role gate --shutdown claude" ]
  # the profile as it was chosen
  _self_cmd="--profile claude"
  _as_ca_check "$SB" "$BATS_TEST_TMPDIR/mi.lost"
  [[ "$_ca_note" == *": asb --role gate --shutdown --profile claude" ]]
}

@test "_as_ca_check: the bind there but the host's bundle changed since is a note" {
  ca_check_fixture
  printf 'CERTS\nNEW\n' >"$B"
  touch -m -d "@$T" "$B"
  _as_ca_check "$SB" "$BATS_TEST_TMPDIR/mi.bound"
  [ "$_ca_note" = "note: role 'gate': the host's $B has changed (at $WHEN) since the role started; it keeps the bundle it started with, the proxy's CA included, so HTTPS works -- the host's new one applies at its next launch" ]
}

@test "_as_ca_check: silent with the bind there and the bundle unchanged, with no record, and with no mountinfo to read" {
  ca_check_fixture
  _ca_note=x
  _as_ca_check "$SB" "$BATS_TEST_TMPDIR/mi.bound"
  [ -z "$_ca_note" ]
  _as_ca_check "$SB" "$BATS_TEST_TMPDIR/no-such-mountinfo" # cannot be read: no alarm
  [ -z "$_ca_note" ]
  : >"$BATS_TEST_TMPDIR/mi.empty"
  _as_ca_check "$SB" "$BATS_TEST_TMPDIR/mi.empty"
  [ -z "$_ca_note" ]
  rm -f "$SB/keeper/ca" # not a proxy mode, or no CA was bound
  _as_ca_check "$SB" "$BATS_TEST_TMPDIR/mi.lost"
  [ -z "$_ca_note" ]
}
