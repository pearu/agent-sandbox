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
# what a launch has for it in profile.py (docs/profiles.md): this script says nothing.
