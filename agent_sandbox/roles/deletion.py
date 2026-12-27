"""`asb --role R --delete` (#126): every store of a role goes, and nothing else does. Never while something runs in the role: the
keeper says so, which bash has (the query keeper-stop-idle), and no answer of its is a no."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence

from .. import core
from ..core import Engine, Refused, files, keeper
from ..core.external import disk
from ..core.stores import Store
from ..core.terminal import printed


def main(argv: Sequence[str], environ: Mapping[str, str]) -> int:
    """`delete INVOKED ENGINE SLUG PROFILE ROLE END WORD...`: SLUG, the project's, by the engine that made the stores; END, the command line that ends the role; WORDs, what marks its agent's daemon."""
    invoked, engine, slug, name, role, end, *daemon = argv
    lead = "role '%s'" % role
    try:
        core.msg(lead + _deleted(Store.of(core.state_dir(environ), name, slug, role), daemon, Engine(engine, invoked, environ), end, environ))
    except Refused as e:
        core.msg(lead + e.messages[0])
        return e.status
    return 0


def _deleted(s: Store, daemon: Sequence[str], engine: Engine, end: str, environ: Mapping[str, str]) -> str:
    """What is said of S, gone. DAEMON, the words that mark its agent's daemon, which holds it as a join does. Refused, 1: it stays, or some of
    it does, and why."""
    if not os.path.lexists(s.path):
        return " has nothing stored"
    wrong = files.not_own(core.state_dir(environ), os.path.join(s.profile, s.slug, s.role))
    if wrong:
        raise Refused(1, ": not removing its stores: " + wrong)
    if engine.ask("keeper-stop-idle", s.path, *daemon)[0]:
        if keeper.live(s.path):
            raise Refused(1, " is running; end it first with: " + end)
        raise Refused(1, ": whether it is running could not be told, so its stores (%s) are left as they are" % s.path)
    disk.open_up(s.path, environ)
    size = disk.size(s.path, environ)
    why = disk.remove(s.path, environ)
    if why:
        raise Refused(1, ": could not remove all of %s: %s" % (s.path, printed(why)))
    return ": deleted its stores (%s, %s); the next launch starts from the source" % (size, s.path)
