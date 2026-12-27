"""`asb --set-default-agent [AGENT]` (#6; #504, Stage 3c), and what the bash that remains asks of the default agent
(core/runnable.py): transitional, until Stage 5a."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping, Sequence

from .. import core
from ..core import Refused, files, tilde
from ..core.runnable import Runnable, default_file, runnable


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`set-default-agent PROFILES INVOKED ENGINE [AGENT]`: AGENT set, or the one that is set said, on stdout. Refused, 2: it is
    none that asb can run. 1: the file cannot be written, or read."""
    directory, invoked, engine, *asked = argv
    r = runnable(directory, engine, environ)
    try:
        with core.tidied():
            core.msg("--set-default-agent: " + _set(r, asked[0], environ)) if asked else _say(r, invoked)
    except Refused as e:
        core.msg("--set-default-agent: " + e.messages[0])
        return e.status
    return 0


def _set(r: Runnable, name: str, environ: Mapping[str, str]) -> str:
    if name not in r.can:
        raise Refused(2, "'%s' is not an agent asb can run here; the ones it can (installed or installable): %s" % (name, _those(r.can)))
    file = default_file(environ)
    try:
        files.put(file, name + "\n")
    except OSError as e:
        raise Refused(1, "cannot write %s: %s" % (file, e.strerror)) from e
    return "the default agent is now %s (%s)" % (name, tilde(file, environ["HOME"]))


def _say(r: Runnable, invoked: str) -> None:
    set_it = invoked + " --set-default-agent AGENT"
    if r.unread:
        raise Refused(1, "cannot read %s: %s" % (r.file, r.unread))
    if r.set:
        print(r.set, flush=True)
        if r.set not in r.can:
            core.msg("--set-default-agent: '%s' (%s) is not one asb can run here (installed or installable: %s); set another, %s" % (r.set, r.file, _those(r.can), set_it))
    elif r.default:
        core.msg("--set-default-agent: none is set (%s); the default is %s, the only agent asb can run here" % (r.file, r.default))
    else:
        core.msg("--set-default-agent: none is set (%s); agents asb can run here: %s. Set one: %s" % (r.file, _those(r.can), set_it))


def _those(names: Sequence[str]) -> str:
    return " ".join(names) or "none"


def default(argv: list[str], environ: Mapping[str, str]) -> int:
    """`default PROFILES ENGINE LEAD NAMED`, for a verb with no agent on its line: two fields on stdout, each ended by a NUL, the default agent, and
    why there is none (Runnable.none_because's LEAD and NAMED)."""
    directory, engine, lead, named = argv
    r = runnable(directory, engine, environ)
    return _answer(r.default, "" if r.default else r.none_because(lead, named))


def to_check(argv: list[str], environ: Mapping[str, str]) -> int:
    """`to-check PROFILES INVOKED ENGINE`, for `--check` with no agent on its line: fields on stdout, each ended by a NUL: what is to be said of
    those that are skipped, the broken ones, and where there is none to check, all; and the profiles to check, those that asb can run."""
    directory, invoked, engine = argv
    r = runnable(directory, engine, environ)
    said = ""
    if r.can and r.broken:
        said = "--check: skipped " + r.found_broken
    elif not r.can:
        skipped = "; ".join(x for x in (" ".join(r.others) + ", whose command is not on PATH" if r.others else "", r.found_broken) if x)
        said = "--check: no policy or mount plan shown: " + (
            "skipped %s; check one anyway: %s --check AGENT or --profile NAME" % (skipped, invoked) if skipped else
            "no profile installed is picked by its command; check one: %s --check --profile NAME" % invoked)
    return _answer(said, *r.can)


def _answer(*fields: str) -> int:
    sys.stdout.buffer.write("".join(x + "\0" for x in fields).encode(core.ENC, core.ERRS))
    return 0


VERBS = {"set-default-agent": main, "default": default, "to-check": to_check}


def verb(argv: list[str]) -> int:
    return VERBS[argv[0]](argv[1:], os.environ)
