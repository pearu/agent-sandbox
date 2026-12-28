"""The one act of a launch that the bash that remains asks for (#504, Stage 3c): the install of an agent that is not there is offered, once nothing else refuses the launch.
Transitional, until Stage 5a: a launch that is Python calls the installer itself.

An answer is its fields on stdout, each ended by a NUL, with status 0; what is refused is said, and
has the refusal's status."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

from .. import core, install
from ..core import Refused, profiles
from ..core.which import NotInstalled, binary, version_said


def which(argv: list[str], environ: Mapping[str, str]) -> int:
    """`which PROFILES INVOKED ENGINE TOOLS PROFILE WORD WHOSE HOW`: the binary that WORD names (core.which.binary), and its version's
    directory, or empty, and how that version is said, as launch/names.py has it. HOW, where it is not installed: `offer`, the
    install is offered at this terminal, and then it is there or refused; empty, refused."""
    directory, invoked, engine, tools, name, word, whose, how = argv
    c = profiles.contract_of(directory, name, environ)
    try:
        try:
            agent = binary(word, c, whose, engine, invoked, environ)
        except NotInstalled as e:
            if not (e.absent and how):
                raise
            install.offer(directory, invoked, tools, name, environ)
            agent = binary(word, c, whose, engine, invoked, environ)
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        return e.status
    v = os.path.basename(agent.directory)
    said, why = version_said(c, v) if v else ("", "")
    return _answer(agent.path, agent.directory, "%s\t%s\t%s" % (v, why, said))


def _answer(*fields: str) -> int:
    sys.stdout.buffer.write("".join(x + "\0" for x in fields).encode(core.ENC, core.ERRS))
    return 0
