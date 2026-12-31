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

@test "of a bwrap whose --version has more than one line the first says the version" {
  run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION=$'0.12.0\nbuilt with 0.1' -- asb claude --version
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ]
  run_engine AGENT_SANDBOX_TEST_BWRAP_VERSION=$'0.11.1\nbuilt with 0.12.0' -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"bubblewrap 0.11.1 ($H/bin/bwrap) is below 0.12.0"* ]]
  nothing_ran
}

@test "strict with no pasta on the host is refused, and says what to install; every other mode starts" {
  local mode
  without pasta
  run_engine "${STRICT[@]}" "$LACKS" -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "${lines[-1]}" == *"strict mode needs pasta (the 'passt' package): 'sudo apt install passt', then re-run install.sh so it adds pasta's AppArmor profile." ]]
  nothing_ran
  for mode in proxy open none; do
    run_engine AGENT_SANDBOX_NET=$mode AGENT_SANDBOX_PROXY_CA="$H/ca.pem" "$LACKS" -- asb claude --version
    [ "$status" -eq 0 ]
  done
}

@test "strict: ports that are published at an address alone leave the host's loopback with none" {
  run_engine "${STRICT[@]}" -- asb --agent-port 192.0.2.9:4000 --agent-port 192.0.2.9:4001 claude --version
  [ "$status" -eq 0 ]
  [[ " $(paste -sd' ' "$H/pasta_argv") " == *" -U none -t 192.0.2.9/4000,4001 -u none "* ]]
  [[ "$output" != *"published at the host's 127.0.0.1"* ]]
  grep -qx '  tcp sport { 4000, 4001 } ct state established accept' "$H/nft.rules"
}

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
