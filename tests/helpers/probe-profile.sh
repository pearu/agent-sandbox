#!/usr/bin/env bash
# A test profile: the "agent" is the command `probe`, which the integration
# harness puts on PATH (#151). The engine binds it read-only into the sandbox and
# runs it: a probe that writes a report into $CWD (bound read-write).
# shellcheck disable=SC2034  # the profile contract: read by the engine
# A state directory; what is in it by channel, so that the connections have something to act on under
# the real bwrap, its dot-file says (tests/helpers/probe-agent-sandbox).
profile_config_binds=("$HOME/.probe")

# A background daemon, for the keeper's hold (tests/integration/keeper.bats): a
# process with these argv tokens, inside the launch, keeps the role running.
# shellcheck disable=SC2034 # engine contract
profile_daemon_argv=(daemon run)

# One turn of --serve (#277), as the claude profile's [agent] serve-new and serve-resume
# say it: tests/integration/serve.bats checks the probe receives these.
# shellcheck disable=SC2034 # engine contract
profile_serve_new=(-p --session-id '{id}' --permission-mode bypassPermissions)
# shellcheck disable=SC2034
profile_serve_resume=(-p --resume '{id}' --permission-mode bypassPermissions)

# The first turn ([briefing] start): taken at every launch the engine offers it, after the
# probe's own arguments, so tests/integration/serve.bats can see which launches got it.
profile_start_args() {
  # shellcheck disable=SC2034 # engine contract
  profile_start_argv=(--start "$1")
}
