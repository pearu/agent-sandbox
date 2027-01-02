#!/usr/bin/env bash
# A test profile: the "agent" is the command `probe`, which the integration
# harness puts on PATH (#151). The engine binds it read-only into the sandbox and
# runs it: a probe that writes a report into $CWD (bound read-write).
# What it says as data is its dot-file's (tests/helpers/probe-agent-sandbox), and as code
# its module's (probe-profile.py).
