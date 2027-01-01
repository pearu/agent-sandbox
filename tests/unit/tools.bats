#!/usr/bin/env bats
# The tools env (install.sh's conda-forge CLI tools, gh and tmux by default): bound
# read-only, its bin/ on the sandbox's PATH after the conda env and before the system
# directories; no tools env, no change. Stub bwrap, so these assert on the argv.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  TOOLS="$H/home/.local/share/agent-sandbox/tools"
}

# a tools env as install.sh leaves it: slot a, current naming it, bin/gh a link into env/
fake_tools() {
  mkdir -p "$TOOLS/a/env/bin" "$TOOLS/a/bin"
  printf '#!/bin/sh\necho gh version 2.103.2\n' >"$TOOLS/a/env/bin/gh"
  chmod +x "$TOOLS/a/env/bin/gh"
  ln -s ../env/bin/gh "$TOOLS/a/bin/gh"
  ln -s a "$TOOLS/current"
}

@test "no tools env: PATH and the binds are what they were" {
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value PATH)" = "$H/bin:/usr/bin:/bin" ]
  run ! grep -qF "$TOOLS" "$H/argv"
  [[ "$output" != *"tools env"* ]]
  # a current that names no slot, or a slot without bin/: not used
  mkdir -p "$TOOLS/a"
  ln -s a "$TOOLS/current"
  run_engine -- asb claude --version
  [ "$(setenv_value PATH)" = "$H/bin:/usr/bin:/bin" ]
  rm "$TOOLS/current" && ln -s /etc "$TOOLS/current"
  run_engine -- asb claude --version
  [ "$(setenv_value PATH)" = "$H/bin:/usr/bin:/bin" ]
  run ! grep -qF "$TOOLS" "$H/argv"
}

@test "the tools env: its slot read-only, current naming it inside, bin/ before /usr/bin and after the rest" {
  fake_tools
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value PATH)" = "$H/bin:$TOOLS/a/bin:/usr/bin:/bin" ]
  [[ "$output" == *"tools env $TOOLS/a on PATH before the system directories: gh"* ]]
  argv_has --ro-bind "$TOOLS/a" "$TOOLS/a"
  argv_has --symlink a "$TOOLS/current"
  run ! argv_has --bind "$TOOLS/a" "$TOOLS/a"
  run ! argv_has --ro-bind "$TOOLS" "$TOOLS" # not the other slot, not the package cache
  # /usr/local/bin is a system directory too; the user's own directories stay ahead
  run_engine PATH="$H/bin:$H/home/.local/bin:/usr/local/bin:/usr/bin:/bin" -- asb claude --version
  [ "$(setenv_value PATH)" = "$H/bin:$H/home/.local/bin:$TOOLS/a/bin:/usr/local/bin:/usr/bin:/bin" ]
  # a launch from inside one (the outer's entry already on PATH): one copy, in place
  run_engine PATH="$TOOLS/a/bin:$H/bin:/usr/bin:/bin" -- asb claude --version
  [ "$(setenv_value PATH)" = "$H/bin:$TOOLS/a/bin:/usr/bin:/bin" ]
  # AGENT_SANDBOX_HOME relocates it, as it does micromamba
  mkdir -p "$H/elsewhere"
  mv "$TOOLS" "$H/elsewhere/tools"
  python_env_at "$H/elsewhere" # asb's Python environment is relocated with it (#504)
  run_engine AGENT_SANDBOX_HOME="$H/elsewhere" -- asb claude --version
  [ "$(setenv_value PATH)" = "$H/bin:$H/elsewhere/tools/a/bin:/usr/bin:/bin" ]
  argv_has --ro-bind "$H/elsewhere/tools/a" "$H/elsewhere/tools/a"
}
