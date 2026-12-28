"""What the bash that remains asks of the agent it is to run (#504, Stage 3c): its binary, how a version of it is
said, and the directory of an account of it.
Transitional, until Stage 5a: a launch that is Python calls core/which.py, and the installer, itself.

An answer is its fields on stdout, each ended by a NUL, with status 0; what is refused is said, and
has the refusal's status. Neither is ABSENT, nor is a Python that failed."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

from .. import core, install
from ..core import Refused, accounts, profiles
from ..core.which import NotInstalled, binary, version_said

ABSENT = 4  # asb installs the agent and has not: a launch goes on, and offers it once nothing else refuses


def which(argv: list[str], environ: Mapping[str, str]) -> int:
    """`which PROFILES INVOKED ENGINE TOOLS PROFILE WORD WHOSE HOW`: the binary that WORD names (core.which.binary), and its version's
    directory, or empty, and how that version is said, as launch/names.py has it. HOW, where it is not installed: `later`, ABSENT, and nothing said; `offer`, the
    install is offered at this terminal, and then it is there or refused; empty, refused."""
    directory, invoked, engine, tools, name, word, whose, how = argv
    c = profiles.contract_of(directory, name, environ)
    try:
        try:
            agent = binary(word, c, whose, engine, invoked, environ)
        except NotInstalled as e:
            if not (e.absent and how):
                raise
            if how == "later":
                return ABSENT
            install.offer(directory, invoked, tools, name, environ)
            agent = binary(word, c, whose, engine, invoked, environ)
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        return e.status
    v = os.path.basename(agent.directory)
    said, why = version_said(c, v) if v else ("", "")
    return _answer(agent.path, agent.directory, "%s\t%s\t%s" % (v, why, said))


def version(argv: list[str], environ: Mapping[str, str]) -> int:
    """`version PROFILES PROFILE VERSION`: core.which.version_said's two."""
    directory, name, asked = argv
    return _answer(*version_said(profiles.contract_of(directory, name, environ), asked))


def account(argv: list[str], environ: Mapping[str, str]) -> int:
    """`account PROFILES INVOKED PROFILE NAME WHENCE`: the directory of the account NAME (core.accounts.directory)."""
    directory, invoked, name, asked, whence = argv
    try:
        return _answer(accounts.directory(profiles.contract_of(directory, name, environ), asked, core.state_dir(environ), whence, invoked))
    except Refused as e:
        core.msg(e.messages[0])
        return e.status


def _answer(*fields: str) -> int:
    sys.stdout.buffer.write("".join(x + "\0" for x in fields).encode(core.ENC, core.ERRS))
    return 0
