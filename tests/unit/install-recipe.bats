#!/usr/bin/env bats
# The install recipe as profile data (#6): the facts _as_profile_facts emits of [agent] install
# and of the versions table. What each may say: tests/python/test_contract.py. The engine
# sources itself and reads a scratch profile, "other"; no launch.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  source_engine
  P="$BATS_TEST_TMPDIR/profiles/other"
  mkdir -p "$P"
  printf ':\n' >"$P/profile.sh"
  # shellcheck disable=SC2034 # the profile the engine's messages name
  profile=other
}

@test "_as_profile_facts emits install, version and pin lines; a profile with neither emits none" {
  printf '[agent]\ninstall = tar pkg/bin/other\n' >"$P/agent-sandbox"
  printf '1.0.0\n1.1.0 pinned\nbad line here\n' >"$P/versions"
  _as_profile_facts "$P/profile.sh" >"$BATS_TEST_TMPDIR/facts"
  [ "$(grep -E '^(install|version|pin)\b' "$BATS_TEST_TMPDIR/facts")" = "$(printf 'install\tother\ttar\tpkg/bin/other\nversion\tother\t1.0.0\nversion\tother\t1.1.0\npin\tother\t1.1.0')" ]
  printf '[agent]\ninstall = file\n' >"$P/agent-sandbox"
  _as_profile_facts "$P/profile.sh" >"$BATS_TEST_TMPDIR/facts"
  grep -qxF "$(printf 'install\tother\tfile')" "$BATS_TEST_TMPDIR/facts"
  rm "$P/agent-sandbox" "$P/versions"
  _as_profile_facts "$P/profile.sh" >"$BATS_TEST_TMPDIR/facts"
  grep -qx 'command.other.other' "$BATS_TEST_TMPDIR/facts" # its facts are read: the profile's name
  run ! grep -qE '^(install|version|pin)\b' "$BATS_TEST_TMPDIR/facts"
}
