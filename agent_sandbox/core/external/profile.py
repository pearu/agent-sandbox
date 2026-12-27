"""The profile's own programs. Its resolver, which says where a version of its agent is. And what only its
script knows, asked of it by itself (until Stage 5a): the agent's name for a project (profile_slug),
and what the review says of the profile's section (profile_trust_notes)."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping

from .. import ENC, ERRS
from . import process

_ASK = '_as_msg() { :; }; source "$1" >/dev/null && shift && declare -F "$1" >/dev/null && "$@"'


def said(env: Mapping[str, str], directory: str, function: str, *args: str) -> str:
    """What FUNCTION of the profile in DIRECTORY prints for ARGS; "" where its script has none."""
    p = process.run(["bash", "-c", _ASK, "_", directory + "/profile.sh", function, *args], env,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).rstrip("\n")


def resolved(env: Mapping[str, str], directory: str, version: str, platform: str, base: str) -> tuple[int, str]:
    """The exit status of the resolver of the profile in DIRECTORY, and what it printed, of VERSION for
    PLATFORM; from BASE in place of the vendor's source, where one is given. Its messages are said. Bash
    starts it, and so one with no `#!` line runs too."""
    p = process.run(["bash", "-c", 'exec "$@"', "_", directory + "/resolve.sh", version, platform, *([base] if base else [])],
                    env, stdout=subprocess.PIPE)
    return process.status(p), p.stdout.decode(ENC, ERRS)
