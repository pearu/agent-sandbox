"""Remote hosts (#344). Transitional, until Stage 3b: a [remote:NAME] section (core/remote.py) as
fields, and the names of all, for the bash that remains, --setup-remote's and --check's."""

from __future__ import annotations

import sys

from ..core import ENC, ERRS, Refused, policy, read_text, remote
from ..core.policy import Entry


def main(argv: list[str]) -> int:
    """`remote FILE NAME`: on stdout, each NUL-ended, what the .agent-sandbox at FILE says of the
    remote NAME: `usable` or `unusable`; the host, its sshd's port, the account, the port, the
    scratch; the GPU nodes, `off` for none, empty for all; the hosts allowed; the environment, a
    NAME=VALUE line each; the globs of the roles whose [ssh] lines name it, a line each, `*` for every role's; and what each [net] host-port line gives, GLOB<TAB>VALUE. 1: it says nothing of
    NAME, or cannot be read."""
    path, name = argv
    try:
        p = policy.read(read_text(path))
        r = {x.name: x for x in remote.read(p)}[name]
    except (OSError, Refused, KeyError):
        return 1
    # those for every role first, as they were said before a role's own
    lines = sorted((x for x in p.lines if isinstance(x, Entry)), key=lambda x: p.aside(x) is not None)
    gpu = "" if r.gpu is None else " ".join(r.gpu) or "off"
    out = ["usable" if r.usable else "unusable", r.host, r.ssh_port, r.account, r.port, r.scratch, gpu,
           " ".join(r.allow), "".join("%s=%s\n" % x for x in r.env),
           "".join(x.glob + "\n" for x in lines if x.section == "ssh" and x.value == name), "".join("%s\t%s\n" % (x.glob, x.value) for x in lines if (x.section, x.key) == ("net", "host-port"))]
    sys.stdout.buffer.write("".join(x + "\0" for x in out).encode(ENC, ERRS))
    return 0


def names(argv: list[str]) -> int:
    """`remotes FILE [twice]`: on stdout, a line each, the names of the remotes of the .agent-sandbox at FILE, in the order of their first headers; or those alone that have more than one. 1: it
    cannot be read, or gives no policy."""
    path, *twice = argv
    try:
        all_of_it = remote.read(policy.read(read_text(path)))
    except (OSError, Refused):
        return 1
    print("".join(r.name + "\n" for r in all_of_it if r.twice or not twice), end="", flush=True)
    return 0
