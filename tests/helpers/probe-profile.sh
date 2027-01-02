#!/usr/bin/env bash
# A test profile: the "agent" is the command `probe`, which the integration
# harness puts on PATH (#151). The engine binds it read-only into the sandbox and
# runs it: a probe that writes a report into $CWD (bound read-write).
# What it says as data is its dot-file's (tests/helpers/probe-agent-sandbox).

# The first turn ([briefing] start): taken at every launch the engine offers it, after the
# probe's own arguments, so tests/integration/serve.bats can see which launches got it.
profile_start_args() {
  # shellcheck disable=SC2034 # engine contract
  profile_start_argv=(--start "$1")
}
