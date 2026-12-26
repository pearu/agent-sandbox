"""Remote hosts (#344). Transitional, until Stage 3b: a [remote:NAME] section (core/remote.py) as
fields for the bash that remains, --setup-remote's, --check's and the review's (_as_remote_eval)."""

from __future__ import annotations

import sys

from ..core import ENC, ERRS, Refused, policy, read_text, remote


def main(argv: list[str]) -> int:
    """`remote FILE NAME`: on stdout, each NUL-ended, what the .agent-sandbox at FILE says of the
    remote NAME: `usable` or `unusable`; the host, its sshd's port, the account, the port, the
    scratch; the GPU nodes, `off` for none, empty for all; the hosts allowed; the environment, a
    NAME=VALUE line each; then of each line, `info` or `warning`, and the text. 1: it says nothing
    of NAME, or cannot be read."""
    path, name = argv
    try:
        r = {x.name: x for x in remote.read(policy.read(read_text(path)))}[name]
    except (OSError, Refused, KeyError):
        return 1
    gpu = "" if r.gpu is None else " ".join(r.gpu) or "off"
    out = ["usable" if r.usable else "unusable", r.host, r.ssh_port, r.account, r.port, r.scratch, gpu,
           " ".join(r.allow), "".join("%s=%s\n" % x for x in r.env), *(f for x in r.said for f in x)]
    sys.stdout.buffer.write("".join(x + "\0" for x in out).encode(ENC, ERRS))
    return 0
