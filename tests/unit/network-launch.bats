#!/usr/bin/env bats
# How a launch carries out its network's mode and hands over to the sandbox, by whole launches with stand-ins for bwrap,
# pasta and nft: which bubblewrap may start one, what `strict` needs, what is refused, and what a refusal leaves.
# tests/unit/strict.bats has what pasta, the firewall and the role are given.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  strict_stubs
  make_fake_ca "$H/ca.pem"
  STRICT=(AGENT_SANDBOX_NET=strict AGENT_SANDBOX_PROXY_CA="$H/ca.pem")
}

# nothing_ran -- no sandbox was started, and no session is left
nothing_ran() { [ ! -s "$H/argv" ] && [ ! -s "$H/join" ] && [ -z "$(find "$H/base" -mindepth 1 -name 'session.*')" ]; }

@test "strict: a namespace with no gateway, and a firewall that does not load, refuse the launch before bwrap is started" {
  cp "$H/routes" "$H/all"
  sed -i 2d "$H/routes"
  run_engine "${STRICT[@]}" -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"agent-sandbox: strict mode found no IPv4 gateway inside the network namespace, so there is no route to the proxy; refusing to launch."* ]]
  [ ! -e "$H/nft.rules" ]
  nothing_ran
  mv "$H/all" "$H/routes"
  : >"$H/nft-fails"
  run_engine "${STRICT[@]}" -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"agent-sandbox: strict-mode egress firewall failed to load; refusing to launch"* ]]
  [ -s "$H/nft.rules" ]
  nothing_ran
}

@test "a hook of the profile's that refuses its arguments refuses the launch: the session's, and the first turn's" {
  local hook p="$H/profiles"
  for hook in profile_session_args profile_start_args; do
    rm -rf "$p" && mkdir -p "$p/x"
    ln -s "$REPO_ROOT/profiles/claude" "$p/claude"
    printf 'profile_command=x\n%s() { echo "no such arguments" >&2; return 1; }\n' "$hook" >"$p/x/profile.sh"
    printf '[agent]\nbase = ~/.x\n' >"$p/x/agent-sandbox"
    printf '#!/bin/sh\nexit 0\n' >"$H/bin/x"
    chmod +x "$H/bin/x"
    printf '[briefing]\nstart = start.md\n' >"$H/proj/.agent-sandbox"
    printf 'Begin.\n' >"$H/proj/start.md"
    mkdir -p "$H/home/.config/agent-sandbox/trust"
    sha256sum -- "$H/proj/.agent-sandbox" | cut -d' ' -f1 >"$H/home/.config/agent-sandbox/trust/$(printf '%s' "$(cd "$H/proj" && pwd -P)" | sha256sum | cut -d' ' -f1)"
    run_engine AGENT_SANDBOX_PROFILE_DIR="$p" -- asb x a
    [ "$status" -eq 1 ]
    [[ "$output" == *"no such arguments"* ]]
    nothing_ran
  done
}
