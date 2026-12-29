"""The approval of a project's .agent-sandbox, and of the links that lead out of what its launches were given, and their review (#504, Stage 4c and 5a)."""

from __future__ import annotations

import functools
import os
from collections.abc import Callable, Mapping
from typing import NamedTuple

from .. import core
from ..core import ENC, ERRS, Refused, conda, profiles
from ..core.approval import Standing, standing
from ..core.connect import Of
from ..core.external import profile
from ..core.links import Link, NotRecorded, followed
from ..core.mounts import Place, Shown
from ..core.protected import Guard
from . import review
from .links import Links, Waiting, at_a_terminal
from .notes import Facts

STANDS = (Standing.APPROVED, Standing.NONE)  # there is nothing to ask of the file


class Trust(NamedTuple):
    """The review of a project: what its file's needs beside it, FACTS; its LINKS; the ENVIRONment."""

    facts: Facts
    links: Links
    environ: Mapping[str, str]

    @classmethod
    def of(cls, project: str, directory: str, invoked: str, chosen: str, environ: Mapping[str, str]) -> Trust:
        """PROJECT's, by the profiles in DIRECTORY; or by the one that is CHOSEN, of those that there are."""
        home, state, root = environ["HOME"], core.state_dir(environ), conda.placed(environ)[0]
        contracts = {n: profiles.contract_of(directory, n, environ) for n in profiles.names(directory)}
        meant = [c for n, c in contracts.items() if chosen not in contracts or n == chosen]
        f = Facts(project, home, state, root, contracts, functools.partial(profile.said, environ), invoked, chosen if chosen in contracts else "")
        return cls(f, Links(project, home, state, root, tuple(Of(c, Guard(home, state, root, c.base.path, c.accounts.files), project, "", _no_slug) for c in meant)), environ)

    def asked(self, whole: bool = False, launching: bool = False, yes: bool = False, only: str | None = None, found: Waiting | None = None) -> tuple[int, list[Link]]:
        """The file's review, whole; then each link that waits. 0, or 1: there was nothing to review, or an answer could not be recorded; and the links that were declined. YES: --yes, for the file alone; ONLY, for the one
        content of that digest. LAUNCHING: a launch goes on to refuse after a no to the file. FOUND: what waits, where it was looked for already."""
        yes = yes or only is not None
        w, status = found or self.links.waiting(), 0
        if not w.links or standing(self.facts.project, self.facts.home) is not Standing.NONE:
            status = review.trust(self.facts, self.environ, whole, launching, yes and only is None, only)
        for text in w.said:
            core.msg(text)
        if w.links and (yes or not at_a_terminal()):
            self.links.show(w.links)
            core.msg("%d implied declaration(s) not approved: %s; %s --trust asks about each%s" % (
                len(w.links), "--yes answers for .agent-sandbox alone" if yes else "with no terminal no link is asked about", self.facts.invoked, "" if yes else " at one"))
            return status, []
        no, recorded = self.each(w)
        return status if recorded else 1, no

    def each(self, w: Waiting) -> tuple[list[Link], bool]:
        """Those of W that were declined; and were the others recorded? Once one cannot be, none is."""
        if not w.links:
            return [], True
        stands = standing(self.facts.project, self.facts.home) is Standing.APPROVED
        try:
            return self.links.ask(w.links, "the file's approval stands, and " if stands else ""), True
        except NotRecorded:
            return w.links, False

    def checked(self, whole: bool) -> int:
        """--check's: the same, with nothing asked. 1: a launch refuses the file."""
        status, w = review.check(self.facts, self.environ, whole), self.links.waiting()
        for text in w.said:
            core.msg(text)
        if w.links:
            self.links.show(w.links)
            core.msg("check: %d implied declaration(s) new or changed since approved: %s --trust asks about each" % (len(w.links), self.facts.invoked))
        return status

    def opens(self) -> None:
        """What --roles asks before it opens a pane, once, where every pane would ask it. A no to a link blocks nothing. Refused: nothing is opened."""
        f, w = self.facts, self.links.waiting()
        stands = standing(f.project, f.home) in STANDS
        if (w.links or not stands) and not at_a_terminal():
            raise Refused(1, "--roles: .agent-sandbox needs your review, and there is no terminal here to ask at: run %s --trust first" % f.invoked)
        if stands:
            self.each(w)
            return
        self.asked(launching=True, found=w)
        if standing(f.project, f.home) not in STANDS:
            raise Refused(1, "not approved; --roles opens no panes.")

    def gate(self, profile_: str, role: str, met: list[str], declined: list[str]) -> list[str]:
        """For a launch of ROLE under PROFILE, whose paths are reached through links, of which the binds' pass MET these lines: the line of each that leads out of its view, all approved or covered. One that is not is asked
        about, with all else that waits, but for those DECLINED before in this launch. Refused: one stays so."""
        x, no = self.links, "not approved; refusing to launch."
        v = x.launched(profile_, role)
        approved, read = x.record.lines(), x.on_the_way(v)  # each link is read once: what is judged is what was compared with the pass's
        out = set(x.unseen(v, read, approved))
        lead = [y for y in read if y in out or any(y.is_met(z) for z in met)]
        need = x.judged(lead, approved)
        if need.said:
            raise Refused(1, *need.said)
        if not all(any(y.is_met(z) for y in lead) for z in met):
            raise Refused(1, "connect: a symbolic link on the way of a declared path cannot be judged: it changed while this launch looked at it, or what the launch saw could not be written to %s. Refusing to launch" % os.path.dirname(x.record.path))
        if need.links and not at_a_terminal():
            raise Refused(1, *(x.unmet(y) for y in need.links), "Refusing to launch until it is reviewed: launch from a terminal to be asked, or review it with: %s --trust" % self.facts.invoked)
        if need.links:
            named = {y.line for y in need.links}
            if named & set(declined):
                raise Refused(1, no)
            asked = {*need.links, *x.waiting().links}
            self.each(Waiting(sorted((y for y in asked if y.line not in declined), key=lambda y: y.line.encode(ENC, ERRS)), []))
            if x.judged(need.links, x.record.lines()).links:  # what the launch goes on to bind is approved, whatever was answered
                raise Refused(1, no)
        return sorted({y.line for y in lead if y.recordable}.union(met))

    def source(self, key: str, path: str, view: str) -> str:
        """Where PATH leads, the source of KEY for a session that joins, whose way has a link: as a launch has it, resolved. Refused: no such link is approved, nor does the keeper's VIEW, a file, show what it leads to."""
        to = followed(path)
        x = self.links.declared(Place(key, path), to)
        way, place = to or ((), "")
        shown = Shown.read(view, self.links.state, self.links.moved) if view else None
        if place and "\n" not in place and (shown and shown.sees(x.target if x else place) or x and x.on(self.links.record.lines())):
            return place
        raise Refused(1, "connect: %s: its source is reached through a symbolic link (%s) to %s, new or changed since the launch this joins, and a join cannot ask. Refusing; review it with: %s --trust, then launch again" % (
            key, ", ".join(map(str, way)) or path, place or "nothing", self.facts.invoked))


def _no_slug(_: str) -> str:
    return ""  # a link's own path has no placeholder


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`review PROJECT PROFILES INVOKED CHOSEN WORD...`, --trust's: CHOSEN, the profile that the line chose, or empty; among the WORDs, `all`, the whole review, and `yes`, --yes."""
    project, directory, invoked, chosen, *words = argv
    return Trust.of(project, directory, invoked, chosen, environ).asked("all" in words, yes="yes" in words)[0]


def written(project: str, profiles: str, invoked: str, environ: Mapping[str, str], chosen: str = "", whole: bool = False, only: str | None = None) -> int:
    """--trust's review of PROJECT's file, which a verb has just written (core.approval.Review), by the profiles in the directory PROFILES: its status, 0 or 1. CHOSEN, the one that the line chose; WHOLE, --all's; ONLY, --yes's: the
    digest of the one content that it answers for, `-` for none, None with no --yes. However it ends, a Ctrl-C and one that breaks among the ways, it is said where the file is there and not approved."""
    home = environ["HOME"]
    try:
        return Trust.of(project, profiles, invoked, chosen, environ).asked(whole, only=only)[0]
    except KeyboardInterrupt:
        core.say("\n")  # the question's line has no end
        raise
    finally:
        if standing(project, home) in (Standing.NEW, Standing.CHANGED):
            core.msg("the change stays in .agent-sandbox, unapproved, for you to look at: %s --trust reviews it again." % invoked)


def gate(argv: list[str], environ: Mapping[str, str]) -> int:
    """`links PROJECT PROFILES INVOKED PROFILE ROLE LINE... -- LINE...`, for the binds' pass (_as_links_gate), until it is the package's (Stage 5a): the links that a launch met, and those that were declined before. The
    lines that it passed go to stdout."""
    project, directory, invoked, chosen, role, *rest = argv
    cut = rest.index("--")
    return _said(lambda: Trust.of(project, directory, invoked, chosen, environ).gate(chosen, role, rest[:cut], rest[cut + 1:]))


def source(argv: list[str], environ: Mapping[str, str]) -> int:
    """`source PROJECT PROFILES INVOKED KEY PATH VIEW`, for a join (_as_src_guard), until it is the package's (Stage 6): where PATH leads, on stdout."""
    project, directory, invoked, key, path, view = argv
    return _said(lambda: [Trust.of(project, directory, invoked, "", environ).source(key, path, view)])


def _said(does: Callable[[], list[str]]) -> int:
    """What it gives, a line each; or why it is refused, and the status."""
    try:
        print(*does(), sep="\n", flush=True)
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        return e.status
    return 0
