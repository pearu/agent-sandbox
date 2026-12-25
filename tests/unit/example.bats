#!/usr/bin/env bats
# The shipped template docs/agent-sandbox.example must stay in lockstep with the
# parser: it must use only sections/keys the engine recognizes (nothing stale),
# and it must show every one the engine supports (nothing missing).

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  CFG="$H/home/.config/agent-sandbox"
  EX="$REPO_ROOT/docs/agent-sandbox.example"
}

trust() {
  mkdir -p "$CFG/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 \
    >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

@test "every section/key in the example is one the engine recognizes (nothing stale)" {
  # Uncomment the config lines ('#' immediately followed by a non-space);
  # leave the prose comments ('# ...') as comments.
  sed -E 's/^#([^[:space:]].*)$/\1/' "$EX" >"$PROJ/.agent-sandbox"
  trust
  # The example's [net] mode is strict and its [seccomp] mode is on; pin both
  # from the shell (which wins) so this stays a parser check and never needs
  # pasta or a compiled filter. Its [ssh] hosts reach a stubbed broker, for the same reason.
  make_ssh_stubs
  # Its [conda] base is sandbox: agent-sandbox's micromamba, as install.sh leaves it.
  mkdir -p "$H/home/.local/share/agent-sandbox/micromamba/bin"
  printf '#!/bin/sh\n' >"$H/home/.local/share/agent-sandbox/micromamba/bin/micromamba"
  chmod +x "$H/home/.local/share/agent-sandbox/micromamba/bin/micromamba"
  # Its [agent] account is work: the account's directory, which a launch requires.
  mkdir -p "$H/home/.local/state/agent-sandbox/claude/accounts/work"
  run_engine AGENT_SANDBOX_NET=proxy AGENT_SANDBOX_SECCOMP=off -- asb claude --version
  [ "$status" -eq 0 ]
  # Any unrecognized section or key would produce one of these:
  [[ "$output" != *"ignoring unknown section"* ]]
  [[ "$output" != *"unknown [conda] key"* ]]
  [[ "$output" != *"unknown [net] key"* ]]
  [[ "$output" != *"unknown [seccomp] key"* ]]
  [[ "$output" != *"is not allowed here"* ]]
  [[ "$output" != *"is not supported yet"* ]]
  [[ "$output" != *"before any [section]"* ]]
  [[ "$output" != *"expects 'key = value'"* ]]
}

@test "the example shows every section and every [conda]/[net]/[seccomp] key the engine supports (nothing missing)" {
  # the table the file is read by is the source of truth
  local s k n=0
  while IFS=$'\t' read -r s k; do
    n=$((n + 1))
    [[ "$s" != channel && "$s" != preset ]] || continue # of a profile's own file
    grep -qE "^#?\\[$s(:[^]]*)?\\]" "$EX" || {
      echo "section [$s] is read and absent from the example" >&2
      false
    }
    [[ " conda net seccomp " != *" $s "* ]] || grep -qE "^#?${k}[[:space:]]*=" "$EX" || {
      echo "[$s] key '$k' is read and absent from the example" >&2
      false
    }
  done < <(dotfile_grammar)
  [ "$n" -gt 30 ]
}
