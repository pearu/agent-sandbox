"""The host's proxy, as a launch and `--status` find it (#335; #504, Stage 5a): the port at which it listens on 127.0.0.1."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Mapping
from typing import NamedTuple

from . import Refused, read_text

USUAL = "8888"
KNOB = "AGENT_SANDBOX_PROXY_PORT"


class Port(NamedTuple):
    """The NUMBER; and what is SAID, "" for nothing: install.sh's record of it is none."""

    number: str
    said: str = ""


def port(environ: Mapping[str, str]) -> Port:
    """The variable's; else the one that install.sh recorded, as another account may hold the usual one; else that one. Refused: the variable's is none."""
    if given := environ.get(KNOB, ""):
        if not _is_one(given):
            raise Refused(2, "%s=%s: expected a port, 1024-65535" % (KNOB, given))
        return Port(given)
    path = environ["HOME"] + "/.config/agent-sandbox/proxy-port"
    with contextlib.suppress(OSError):
        recorded = "".join(read_text(path).split())
        return Port(recorded) if _is_one(recorded) else Port(USUAL, "%s: '%s' is not a port (1024-65535); using 8888 (re-run install.sh to record one)" % (path, recorded))
    return Port(USUAL)


def _is_one(text: str) -> bool:
    return re.fullmatch("[1-9][0-9]{3,4}", text) is not None and 1024 <= int(text) <= 65535
