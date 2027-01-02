#!/usr/bin/env bash
# profiles/sshd/profile.sh -- agent-sandbox profile whose agent is an OpenSSH server (#335).
#
#   asb --profile sshd --role NAME
#
# run in a project directory gives other machines a sandboxed ssh login to this account:
# command sessions, `bash -s`, sftp, rsync, detached jobs and pty sessions, each inside
# the role's sandbox, its egress through the sandbox's allowlist proxy, its policy the
# project's .agent-sandbox. The launch runs sshd in the foreground (`sshd -D -e`; its log
# goes to the launch's stderr): background it yourself (nohup, tmux); `asb --profile
# sshd --role NAME --shutdown` ends it and every job in it.
#
# Sourced by the engine on the HOST, before the sandbox exists, under `set -euo
# pipefail`. The agent and what the profile is are in agent-sandbox beside this file, and
# what a launch has for it in profile.py (docs/profiles.md).

# A launch of a running role joins it, and a second sshd could not listen on its port:
# refused, naming the way to end the first. The launch that starts the role has its
# keeper's command by then (_launch, _as_launch_question), and passes.
# shellcheck disable=SC2154
profile_before_join() {
  ((${#_launch[@]})) && return 0
  _as_msg "role '${_role:-default}' is running already, and profile sshd starts sshd only when it starts the role. End it first: asb --profile sshd --role ${_role:-default} --shutdown"
  return 1
}
