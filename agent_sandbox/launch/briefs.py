"""WHAT A LAUNCH TELLS ITS SESSION (#504, Stage 5a): the values that the text is of (briefing.py), by what was decided, judged and bound; its files; and the record of the purpose that the role was last told.

EACH FILE IS WRITTEN ONCE, with its final bytes, when the list of mounts is as it ends, and before anything of the role's is made: where one cannot be, the launch is refused. THE RECORD is the last that a launch's question does, as a
launch that is refused tells nobody.

The directory is bound whole, read-only, and not file by file: the sessions that join have files of their own in it, which come later."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator, Mapping, Sequence

from ..core import ENC, ERRS, Refused, files, msg
from ..core.connect import Of
from ..core.external import git
from ..core.links import DIR
from ..core.module import module
from ..core.mounts import HOSTS, How, Mount
from ..core.questions import Words
from ..core.stores import OWN, Store
from . import briefing, words
from .briefing import Bound
from .given import Handed
from .links import HIDE, Told
from .pins import Pinned
from .plan import Conda, Join, Plan
from .rows import Row
from .told import INSIDE

RECORD = "/purpose.sha256"  # in the role's directory, of which it is given no part but its stores


def mounts(p: Plan, session: str, store: str, home: str) -> list[Mount]:
    """Those of the briefing of SESSION, the launch's directory, for P: with what the proxy refuses of it, and the place of the role's summary line, in its STORE."""
    p.make(store + "/summary", DIR, home)
    return [Mount(INSIDE, How.READ_ONLY, session + "/briefing"), Mount(INSIDE + "/refused.log", How.READ_ONLY, session + "/refused.log"), Mount(INSIDE + "/summary", How.READ_WRITE, store + "/summary")]


class Briefs:
    """By OF, for its project and its profile, and by what is HANDED of the line's answer; in SESSION, the launch's directory; for the role that has STORE, on the ACCOUNT of that name, "" for the base. CONDA is what it has of that, and RESTART the command that ends the role. OWN is what the agent is started with, whose files go beside these."""

    def __init__(self, of: Of, handed: Handed, session: str, store: Store, account: str, conda: Conda, restart: str, environ: Mapping[str, str], own: Words) -> None:
        self.own = own
        self.of, self.handed, self.session, self.store, self.account, self.conda, self.restart, self.environ = of, handed, session, store, account, conda, restart, environ
        purpose = handed.channels.briefed
        self.digest = hashlib.sha256(purpose.text.encode(ENC, ERRS)).hexdigest() if purpose else ""
        before = files.read_if_regular(store.path + RECORD).decode(ENC, ERRS).partition("\n")[0]
        self.changed = before not in ("", self.digest)

    def makes(self, rows: Sequence[Row], told: Told, joins: Sequence[Join], pins: Pinned | None) -> None:
        """Each file, for ROWS as they are in the end. Refused: one cannot be written."""
        at = self.session + "/briefing/summary"  # a place for the mount, as bwrap makes none in a directory that is bound read-only
        new = {self.session + "/refused.log": b"", **{"%s/briefing/%s" % (self.session, name): text for name, text in briefing.files(self.values(rows, told, joins, pins)).items()}}
        try:
            os.makedirs(at)
            for at, text in new.items():
                files.own(at, text)
        except OSError as e:
            raise Refused(1, "briefing: %s could not be written: %s. Refusing to launch" % (at, e.strerror)) from e
        words.laid(self.own, self.of.contract, self.session + "/briefing")

    def values(self, rows: Sequence[Row], told: Told, joins: Sequence[Join], pins: Pinned | None) -> briefing.Values:
        of, h, c, native = self.of, self.handed, self.handed.channels, self.handed.channels.preset.value == "native"
        mine = {r.line: (r, m) for r in rows if (m := r.mount) and r.line in told.places}
        tree = next((m for r in rows if (m := r.mount) and r.at == of.project and m.how in (*HOSTS, How.LAYER)), None)  # and no blank, as the home's
        allowlist = self.environ["HOME"] + "/.config/agent-sandbox/allowlist.txt"
        others = c.each["projects"].mode != OWN if "projects" in c.each else native  # by what it is given: with nothing there yet it has no mount, and the base shows what comes
        return briefing.Values(
            self.store.role, self.restart, h.sections, of.contract.name, self.account, h.login, of.contract.renew, native, h.reach, allowlist, _hosts(allowlist), git.ssh_origin(of.project, self.environ),
            module(of.contract).telemetry, of.project, tree, tuple(self._bound(mine, told, {j.at for j in joins})),
            tuple(pins.pinned) if pins else (), pins is not None and pins.fixed, self.conda, others, tuple(dict.fromkeys(line for line, at in c.shares if at in mine)), c.lacking, c.briefed, self.changed)

    def _bound(self, mine: Mapping[str, tuple[Row, Mount]], told: Told, each: set[str]) -> Iterator[Bound]:
        """Each place of a line's that is bound, in the order in which they were said; and not what is there in its stead: a channel's path, conda's, or a blank. EACH: those of which each session that joins has its own."""
        for at, g in self.handed.channels.each.items():
            if at in mine and not g.where.startswith("built in"):
                (r, m), p = mine[at], told.places[at]
                if not p.channel and not p.conda and p.mode != HIDE:
                    yield Bound(g.written, at, g.mode, g.scope, m.how, "" if at in each else m.upper if m.how is How.LAYER else r.source)

    def recorded(self) -> None:
        """The purpose that the role is told is on record, where this is its own session; and it is said that it has changed. That it cannot be is said, and refuses nothing. Any other launch leaves the notice for the next session; its files have it too, for
        one that joins: so a role may be told twice."""
        if not self.digest or not self.handed.session:
            return
        try:
            files.put(self.store.path + RECORD, self.digest + "\n")
        except OSError:
            msg("briefing: could not record the purpose file's hash (%s); a change to it will not be noticed at the next launch" % (self.store.path + RECORD))
        if self.changed:
            msg("role '%s': its purpose changed since its previous launch (its purpose file or an addendum); the session is told" % self.store.role)


def _hosts(allowlist: str) -> int | None:
    """How many there are in the file ALLOWLIST, a line each, but for a comment; None where it cannot be read."""
    try:
        with open(allowlist, "rb") as fh:
            return sum(x.strip()[:1] not in (b"", b"#") for x in fh.read().split(b"\n"))
    except OSError:
        return None
