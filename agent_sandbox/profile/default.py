"""`asb --set-default-agent [AGENT]` (#6; #504, Stage 3c)."""

from __future__ import annotations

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
