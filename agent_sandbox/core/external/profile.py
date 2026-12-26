"""What only a profile's own script knows, asked of it by itself (until Stage 5a): the agent's name
for a project (profile_slug), and what the review says of the profile's section (profile_trust_notes)."""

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
