"""THE AGENT'S STATE DIRECTORY AS A LAUNCH GIVES IT, its base, or an account's in its place, decided before anything of it is done (#504, Stage 5a).

With no account it is bound as it is. UNDER AN ACCOUNT its directory is bound at the base's place, so that every path inside is what it is on the base; and the base's own entries at their places in it, one by one, but the
channels', the hidden ones, and those that are an account's: the base's login is in no account's role. An entry that is a link is made again there, and never followed: what it names is what is there inside.

Nothing is made here, as in launch/plan.py, whose plan it begins."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import NamedTuple

from ..core import Refused, tilde
from ..core.connect import Of, filled
from ..core.links import DIR, FILE
from ..core.mounts import How, Mount
from ..core.values import under
from .plan import Asked, Plan, Role

LINK = "symlink"


class Account(NamedTuple):
    """By its NAME, and its DIRECTORY, "" where that is not usable."""

    name: str
    directory: str


class Again(NamedTuple):
    """What is changed in an account's directory before anything is mounted: each path that is taken away, STALE, an earlier launch's link, or an empty directory that covered one; and the LINKS that are made there, each by its text.
    And the NAMES of all the base's links, those that are there already too."""

    stale: tuple[str, ...] = ()
    links: Mapping[str, str] = {}
    names: tuple[str, ...] = ()


def based(p: Plan, of: Of, account: Account | None, places: Sequence[Asked], native: bool) -> Again:
    """P begins with the base's mounts. PLACES are those of the launch. Refused: the base is no place to bind, or an entry of it cannot be put over the account's."""
    c, home = of.contract, of.guard.home
    base, says = c.base.path, "profile '%s': " % c.name
    if not base:
        return Again()
    way = p.ways(base)
    links = [s for s in way.links if not under(home, s.link) and not under(of.project, s.link)]
    if links and not native:
        hint = " For a base that lives elsewhere, set %s to it in the shell you launch from: %s=%s." % (c.base.variable, c.base.variable, way.target) if c.base.variable else ""
        raise Refused(1, says + "its base %s is reached through a symbolic link (%s), and a linked base is not supported.%s Or ask for the feature at https://github.com/pearu/agent-sandbox/issues. Refusing to launch" % (
            tilde(base, home), " ; ".join("%s -> %s" % (tilde(s.link, home), s.text.replace(home + "/", "~/")) for s in links), hint))
    if account and not account.directory:
        raise Refused(1, "the account '%s': its directory was not resolved; refusing to run the role on the base in its place" % account.name)
    if not way.target or of.guard.protected(way.target, "read-write"):  # which the home is, and what is above it: they hold such a place
        raise Refused(1, says + "refusing to bind its base '%s': it resolves to a protected path ('%s')" % (base, way.target))
    try:
        p.make(base, DIR, home)
    except Refused:
        raise Refused(1, says + "cannot create its base '%s'" % base) from None
    if not account:
        p.mounts.append(Mount(base, How.READ_WRITE, way.target))
        return Again()
    p.mounts.append(Mount(base, How.READ_WRITE, account.directory))
    _sources(p, base, places, {filled(x.path, of) for ch in c.channels for x in ch.paths if any(k == "start" for k, _ in x.says)}, home)
    return _entries(p, of, account, way.target, places)


def binds(p: Plan, of: Of, role: Role, writable: Sequence[str], read_only: Sequence[str]) -> None:
    """The profile's own (docs/profiles.md): each a path, at itself, or behind a tab at another. Refused: it is not there; or, but under `native`, a link that a role can have made is on its way, as no line shows it to a person who could be
    asked; or it leads to what no sandbox is given. What lies in the ROLE's own directory is asb's to give."""
    profile, guard, own = of.contract.name, of.guard, p.ways(role.store.path).target
    for how, what, each in (How.READ_WRITE, "state", writable), (How.READ_ONLY, "read-only", read_only):
        for source, at in ((a, b or a) for a, _, b in (x.partition("\t") for x in each)):
            kind = p.ways(source).kind
            if not kind:
                raise Refused(1, "profile '%s': %s path '%s' does not exist (create it in profile_prepare)" % (profile, what, source))
            if not role.native:
                if s := next((s for s in p.ways(source).links if not guard.users_own(s.link)), None):
                    raise Refused(1, "profile '%s': %s path '%s' is reached through a symbolic link that a sandbox may have made (%s -> %s). Remove the link, or have the profile name where it leads. Refusing to launch" % (profile, what, source, s.link, s.text))
                if not under(p.ways(source).target, own) and (why := guard.shown(p.ways(source).target, "read-write" if how is How.READ_WRITE else "read-only")):
                    raise Refused(1, "profile '%s': refusing the %s path '%s'%s" % (profile, what, source, why))
            p.mounts.append(Mount(at, How.FILE if how is How.READ_WRITE and kind != DIR else how, p.ways(source).target, directory=kind == DIR))


def _sources(p: Plan, base: str, places: Sequence[Asked], starts: Collection[str], home: str) -> None:
    """What a channel has read-write at its own place in the BASE is the base's, and so it is made there, where it is missing, before the entries are looked at: `{}` in a file of JSON. Not one that the profile's template begins: the
    agent makes it, in the account's directory. And nothing is made through a link, which may be a role's."""
    for a in places:
        if (a.whose and a.mode == "read-write" and not a.source and not a.another and under(a.at, base) and not p.ways(a.at).kind and not (a.kind == FILE and a.at in starts)
                and not any(under(s.link, base) for s in p.ways(a.at).links)):
            p.make(a.at, a.kind, home, "{}\n" if a.kind == FILE and a.at.endswith(".json") else "")


def _entries(p: Plan, of: Of, account: Account, real: str, places: Sequence[Asked]) -> Again:
    """The entries of the base, whose own place is REAL. Refused: the account's directory has another kind of thing by that name, over which nothing can be mounted."""
    base = of.contract.base.path
    not_these = {a.at for a in places if a.whose or a.mode == "hide"} | {base + "/" + f.split("/")[0] for f in of.contract.accounts.files}
    stale: list[str] = []
    links: dict[str, str] = {}
    over: dict[str, str] = {}
    again: list[str] = []
    for name in p.ways.names(real):
        if base + "/" + name in not_these:
            continue
        its, mine = real + "/" + name, account.directory + "/" + name
        text, was = p.ways.text(its), p.ways.text(mine)
        kind = LINK if text is not None else p.ways(its).kind
        there = LINK if was is not None else p.ways(mine).kind
        if there == DIR and kind == LINK and not p.ways.names(mine):  # an earlier launch covered the link with it
            there = LINK
        if there and there not in (LINK, kind):
            why = " If an earlier launch made it (a cover for the base's link, before #409's fix), what is in it is the agent's writes through that link, which a launch now never puts there." if (there, kind) == (DIR, LINK) else ""
            raise Refused(1, "the account '%s': '%s' is a %s where the base's '%s' is a %s, so the base's cannot be put over it; remove '%s' (the account's) to see the base's there, or '%s' (the base's) to keep the account's.%s "
                             "Nothing was started" % (account.name, mine, _NAMED[there], its, _NAMED[kind], mine, its, why))
        if there == LINK and was != text:
            stale.append(mine)
            if text is None:
                over[mine] = kind  # bwrap makes the place of its mount
        if text is None:
            p.mounts.append(Mount(base + "/" + name, How.READ_WRITE if kind == DIR else How.FILE, its, directory=kind == DIR))
            continue
        again.append(name)
        if was != text:
            links[mine] = text
    p.ways = p.ways.cover(over).with_links(links)
    return Again(tuple(stale), links, tuple(again))


_NAMED = {DIR: "directory", FILE: "file", LINK: "symlink"}
