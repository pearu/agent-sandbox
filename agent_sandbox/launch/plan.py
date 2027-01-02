"""WHAT A LAUNCH GIVES ITS ROLE at each channel's path, at each path that a line declares and at each that is hidden, decided before anything of it is done (#504, Stage 5a).

`gives` is the one clause of a mode, whoever asks for it: a channel's path and a line's have the same, but where the source is not there. `planned` goes through the places, the outer ones first, so that the deeper line governs
what is below it. A PLAN is all that comes out: the mounts, what is to be made and to be read for them, what is on record, what is said, and of each place what it is given.

NOTHING IS MADE HERE, and the host is asked by one table of ways alone (core/ways.py). What is to be made is there for every place that comes after it."""

from __future__ import annotations

import dataclasses
import enum
import os
from collections.abc import Iterable, Mapping, Sequence
from typing import NamedTuple

from ..core import Refused, stores, tilde
from ..core.connect import Bad, Of, Outside, filled
from ..core.connect import Store as Another
from ..core.contract import Contract
from ..core.links import DIR, FILE
from ..core.mounts import How, Mount, Place
from ..core.opened import BELOW
from ..core.policy import Policy
from ..core.protected import Guard
from ..core.stores import BASE, COPY, LINKED, NOT_ONE, OWN, SEEDED, SEEN, UPPER, WORK, Store, flat
from ..core.text import awk_fields, realpath_s
from ..core.values import under
from ..core.ways import Ways
from .given import Channels
from .links import HIDE, OF_ANOTHER, Read

COW, JOINS = "copy-on-write", "join-scoped"
STAGE, LOWER = "/run/agent-sandbox-stage", "/run/agent-sandbox-lower/"  # inside: where the sessions that join have their stores made, and where the source of each one's layer is
NO_OVERLAY = "connect: %s: copy-on-write is using copy here -- the overlay is turned off. Across launches the two behave the same; a source edit reaches a file this sandbox has not written at the NEXT launch rather than during a running one."
SKIPPED = "connect: %s does not exist, so its declaration is skipped this launch; it takes effect at the first launch after the path exists."


class Asked(NamedTuple):
    """What is asked for AT a path: its MODE, `hide` for a blank, and its SCOPE. WHOSE it is, a channel's by its name, "" for a line's. Its KIND, "" where a line does not say. The SOURCE, elsewhere on the host, "" for the path itself;
    or the store of ANOTHER role. The KEY, as it was written; and is its missing source to be CREATEd? Of a path of the profile's: the
    template that a file of the role's own STARTS as; the script's function that makes the view of it that is read, its FILTER; and what the names of the VENDOR's own files in it begin with."""

    at: str
    mode: str
    scope: str = ""
    whose: str = ""
    kind: str = ""
    source: str = ""
    another: Another | None = None
    key: str = ""
    create: bool = False
    starts: str = ""
    filter: str = ""
    vendor: tuple[str, ...] = ()


class What(enum.Enum):
    """What a place is given: a mount of the HOST'S own, a BLANK, a STORE of the role's or a LAYER, or one for EACH session that joins; or an EMPTY one, read-only, for want of a source. Or no mount: the home SHOWS it as it is, or the
    agent has it ELSEWHERE, as `native` moves nothing; NOTHING is there to give; or the launch is REFUSED."""

    HOSTS = enum.auto()
    BLANK = enum.auto()
    STORE = enum.auto()
    LAYER = enum.auto()
    EACH = enum.auto()
    EMPTY = enum.auto()
    SHOWS = enum.auto()
    ELSEWHERE = enum.auto()
    NOTHING = enum.auto()
    REFUSED = enum.auto()


class At(NamedTuple):
    """Of what was ASKED at a place, WHAT is given; the host's path that it is of, its SOURCE, "" for none; is that THERE; the role's STORE; is it a LAYER, the role's or each session's; WHY it is refused; and of a copy, the record of what the source had, SINCE."""

    asked: Asked
    what: What
    source: str = ""
    there: bool = True
    store: str = ""
    layer: bool = False
    why: Refused | None = None
    since: str = ""

    def stands(self) -> None:
        """Refused: it does not."""
        if self.why:
            raise self.why

    @property
    def record(self) -> tuple[str, str, str, str]:
        """Of a channel's: its name, its mode, its path, and the one place that has it, "" for nothing."""
        a = self.asked
        mode = "read-write" if self.what is What.ELSEWHERE else COPY if self.what is What.STORE and a.mode == COW else a.mode  # what the agent reads there; what the store is
        return a.whose, mode, a.at, {What.STORE: self.store, What.LAYER: NOT_ONE, What.EACH: NOT_ONE, What.EMPTY: ""}.get(self.what, self.source)


class Make(NamedTuple):
    """What asb makes at PATH, a real one: a KIND, and if it is a file with a TEXT, or as the file that it STARTS as."""

    path: str
    kind: str
    text: str = ""
    starts: str = ""


class Does(enum.Enum):
    """What is done with a source, once its links are approved: it is MADE, as it is missing; copied into a store ONCE, or at each launch, SYNCED; or LOOKED at, for what a layer hides."""

    MADE = enum.auto()
    ONCE = enum.auto()
    SYNCED = enum.auto()
    LOOKED = enum.auto()


class Reading(NamedTuple):
    """What is done, HOW, for a READ, of what was ASKED: a source of a KIND. BESIDE the store: the hashes that go with it; and of a layer the role's own directory, its UPPER. Is a source that is made for the user ALONE to enter?"""

    read: Read
    how: Does
    kind: str
    asked: Asked
    beside: str = ""
    upper: str = ""
    alone: bool = False


class Join(NamedTuple):
    """For each session that joins, at the place AT one of its own, of a KIND, by its NAME in the stage: begun from the SEED, "" for an empty one; or a layer over what is bound for it by a NUMBER, "" for none."""

    kind: str
    name: str
    at: str
    seed: str = ""
    number: str = ""


class Role(NamedTuple):
    """Whose launch it is: the role's STORE, asb's STATE directory, the HOME, the PROJECT, the launch's own directory, its SESSION; is there an OVERLAY; is it NATIVE; and the SOURCES of the profile's paths that lie elsewhere (`sources`)."""

    store: Store
    state: str
    home: str
    project: str
    session: str
    overlay: bool
    native: bool
    sources: Mapping[str, str]


@dataclasses.dataclass(slots=True)
class Plan:
    """What a launch would do, and nothing of it done. WAYS: where paths lead once it is."""

    ways: Ways
    each: list[At] = dataclasses.field(default_factory=list)
    mounts: list[Mount] = dataclasses.field(default_factory=list)
    places: dict[str, Place] = dataclasses.field(default_factory=dict)
    makes: list[Make] = dataclasses.field(default_factory=list)
    reads: list[Reading] = dataclasses.field(default_factory=list)
    joins: list[Join] = dataclasses.field(default_factory=list)
    said: list[tuple[bool, str]] = dataclasses.field(default_factory=list)  # is it said without --verbose?

    @property
    def record(self) -> list[tuple[str, str, str, str]]:
        """Of a launch that nothing refuses."""
        return [x.record for x in self.each if x.asked.whose and not x.why]

    def make(self, path: str, kind: str, home: str, text: str = "", starts: str = "") -> None:
        """PATH is there, one of KIND, before anything is mounted. Refused, with nothing made: something else is, at it or on its way."""
        if self.will_be(path, kind, home):
            self.makes.append(Make(self.ways(path).target, kind, text, starts))

    def will_be(self, path: str, kind: str, home: str) -> bool:
        """PATH is there for what comes after; False: it is already."""
        if not lacks(self.ways, path, kind, home):
            return False
        self.ways = self.ways.with_made(self.ways(path).target, kind)
        return True


NAMED = {DIR: "directory", FILE: "file"}


def lacks(ways: Ways, path: str, kind: str, home: str, place: str = "") -> bool:
    """Is nothing at PATH, where one of KIND is wanted, for a PLACE of the launch's? Refused: something else is, at it or on its way."""
    way = ways(path)
    at = way.target
    if way.kind == kind or not at:  # a loop is said by its links (launch/links.py)
        return False
    while not ways(at).kind:
        at = os.path.dirname(at)
    found = ways(at).kind
    if at == way.target or found == FILE:
        raise Refused(1, "connect: %s cannot be made: %s is a %s, where a %s is wanted. Refusing to launch" % (tilde(path, home), tilde(at, home), NAMED[found], NAMED[kind if at == way.target else DIR]), place=place)
    return True


# ---- what is asked for ----

def hidden(c: Contract, file: Policy | None, role: str) -> tuple[list[str], list[str]]:
    """The paths under the profile's base that are blank at every launch: the profile's, and those that the project's FILE names for the ROLE, where the profile lets it. And what is said of a name of the file's that is passed over."""
    names, said = list(c.hide), []
    own = file.for_role(role).of_profile(c.name) if file and c.name in file.profiles and "hide" in c.project_keys else ()
    for name in (w for e in own if e.key == "hide" for w in awk_fields(e.value)):
        if name.startswith("/") or ".." in name:
            said.append('.agent-sandbox: [%s] hide: ignoring "%s" (must be a relative path under the state dir)' % (c.name, name))
        else:
            names.append(name)
    return [realpath_s(c.base.path, x) for x in names] if c.base.path else [], said if c.base.path else []


def sources(of: Of) -> dict[str, str]:
    """Of each of the profile's paths that lies elsewhere on the host, where that is. Refused: one names a project for which the profile has no name."""
    try:
        return {filled(p.path, of): filled(v, of) for ch in of.contract.channels for p in ch.paths for k, v in p.says if k == "outside"}
    except Bad as e:
        raise Refused(1, str(e)) from None


def asked(c: Channels, of: Of, sources: Mapping[str, str], hide: Iterable[str]) -> list[Asked]:
    """Every place of a launch, the outer ones first; at one depth a channel's, a line's, a hidden one, each as it was said. SOURCES: of the profile's paths that lie elsewhere."""
    found: list[tuple[int, Asked]] = []
    for ch in (x for x in of.contract.channels if x.paths):
        g = c.each[ch.name]
        for p in ch.paths:
            at = filled(p.path, of)
            source = "" if isinstance(g.source, Another) else g.source.path if g.source else sources.get(at, "")
            says = dict(p.says)
            found.append((0, Asked(at, g.mode, g.scope, ch.name, p.kind, source if source != at else "", g.source if isinstance(g.source, Another) else None, ch.name, ch.create and p.kind == DIR, filled(says.get("start", ""), of), says.get("filter", ""),
                                   tuple(v for q in ch.paths for k, v in q.says if k == "vendor"))))
    for at, g in c.each.items():
        if "/" in at:
            source = g.source.path if isinstance(g.source, Outside) else ""
            found.append((1, Asked(at, g.mode, g.scope, "", DIR if g.directory else "", source if source != at else "", g.source if isinstance(g.source, Another) else None, g.written)))
    if c.preset.value != "native":
        found += ((2, Asked(at, HIDE)) for at in hide)
    return [a for _, a in sorted(found, key=lambda x: (x[1].at.count("/"), x[0]))]


def project(p: Plan, mode: str, where: str, path: str, role: Role) -> None:
    """The working tree at PATH, in the MODE that was said WHERE. Refused: it is to be a layer, and there is none: nobody wants a copy of the whole of it."""
    says = "connect (%s): 'project = copy-on-write' " % where
    if mode == COW and role.native:
        raise Refused(1, says + "is refused under --preset native, which layers nothing.")
    if mode == COW and not role.overlay:
        raise Refused(1, says + "needs an overlay, and the overlay is turned off; refusing rather than copying the whole project.")
    source = p.ways(path).target
    if mode != COW:
        p.mounts.append(Mount(path, How.READ_ONLY if mode == "read-only" else How.READ_WRITE, source))
        return
    upper, work = (role.store.path + "/@project/" + x for x in (UPPER, WORK))
    for x in upper, work:
        p.make(x, DIR, role.home)
    p.mounts.append(Mount(path, How.LAYER, source, upper=upper, work=work))


class Conda(NamedTuple):
    """What a launch has of conda's, each a path, "" for none: its BASE, and the directory of asb's micromamba, the TOOL; the ENVIRONMENT that is active, and the MODE in which it is given; and the package CACHE."""

    base: str
    tool: str
    environment: str
    mode: str
    cache: str


CONFIGURATION = (".condarc", ".mambarc")  # conda's own, in the home


def conda(p: Plan, has: Conda, guard: Guard, role: Role) -> None:
    """What conda HAS but its cache, in P, each read-only but the environment, which lies in the base as a rule, and so comes after it. asb's own root and its micromamba are asb's, by their place, and not asked about."""
    asbs = {p.ways(x).target for x in (guard.root, has.tool) if x}
    if has.tool:
        p.make(has.base, DIR, role.home)
    if has.base and realpath_s("/", has.base) != realpath_s("/", has.environment or "/"):  # else the environment is the base itself
        _of_conda(p, "base", has.base, "read-only", DIR, guard, role, p.ways(has.base).target in asbs)
    if has.tool:
        _of_conda(p, "micromamba", has.tool, "read-only", DIR, guard, role, True)
    if has.environment:
        _of_conda(p, "environment", has.environment, has.mode, DIR, guard, role)
    for name in CONFIGURATION:
        _of_conda(p, "configuration", role.home.rstrip("/") + "/" + name, "read-only", FILE, guard, role)
    if not role.native:
        p.mounts.append(Mount(role.home + "/.conda", How.NOTHING, ""))  # where conda keeps what it knows of its environments


def cache(p: Plan, path: str, guard: Guard, role: Role, project: str) -> None:
    """Conda's package cache, at PATH, which is made where it is missing. Refused: it cannot be."""
    way = p.ways(path)
    asks = not all(guard.users_alone(os.path.dirname(s.link)) for s in way.links if not under(role.home, s.link) and not under(project, s.link))
    if way.target and (role.native or not asks):
        try:
            p.make(path, DIR, role.home)
        except Refused:
            raise Refused(1, "cannot create the sandbox conda package cache '%s' (set AGENT_SANDBOX_CONDA_PKGS): something other than a directory is there, or on its way" % path) from None
    _of_conda(p, "package cache", path, "read-write", "", guard, role)


def _of_conda(p: Plan, what: str, path: str, mode: str, kind: str, guard: Guard, role: Role, asbs: bool = False) -> None:
    """One of conda's at PATH, WHAT it is, as if a line had declared it in MODE; nothing, where it is none of its KIND, "" for any. A link on its way that the user alone can have made is followed; for any other the launch asks, or refuses
    (launch/links.py), and nothing is made through it. Refused: what it leads to is given to no sandbox, but it is ASB'S own. Under `native` it is there already where the home has it, and is judged nowhere."""
    way = p.ways(path)
    if kind and way.kind != kind:
        return
    if way.target and not role.native and not asbs and (why := guard.source(way.target, mode)):
        raise Refused(1, "conda's %s: refusing '%s'%s" % (what, tilde(path, role.home), why))
    at = path
    if role.native and under(path, role.home):
        if under(way.target, role.home):
            return
        at = way.target
    p.mounts.append(Mount(at, How.READ_ONLY if mode == "read-only" else How.READ_WRITE, way.target or path))
    place = realpath_s("/", at)  # as each mount is known; the shell may spell it otherwise, and has it by that name inside
    p.places[place] = Place(place, "" if place == at else at, mode, conda=True)


# ---- the pass ----

def planned(p: Plan, places: Sequence[Asked], role: Role, below: str = "") -> None:
    """For each of PLACES, in their order, what the ROLE is given, in P. BELOW: the profile's base, where an account's directory is bound at it, "" where none is. What is refused is so at its place, and the others stand."""
    over = [below] if below else []
    for a in places:
        n = len(p.mounts)
        try:
            p.each.append(_at(a, role, p, any(under(a.at, x) and a.at != x for x in over)))
        except Refused as e:
            p.each.append(At(a, What.REFUSED, why=e))
        if len(p.mounts) > n:  # what binds nothing covers nothing
            over.append(a.at)
    if copied := dict.fromkeys(x.asked.whose for x in p.each if x.asked.whose and x.asked.mode == COW and x.asked.kind == DIR and x.what is What.STORE):  # one sentence for all of them, as a launch may have many
        p.said.append((True, NO_OVERLAY % " ".join(copied)))


def _at(a: Asked, role: Role, p: Plan, covered: bool) -> At:
    """COVERED: something is bound over a directory above it."""
    if a.mode == HIDE:
        p.mounts.append(Mount(a.at, How.NOTHING, ""))
        p.places[a.at] = Place(a.at, "", HIDE)
        return At(a, What.BLANK)
    asbs = ""
    if a.another:
        has = _of_another(a, a.another, role, p)
        if isinstance(has, Lacks):
            at, so = _without(a, role, p)
            p.said.append((has.loud, "%s; %s this launch" % (has.says, so)))
            return at
        source, asbs = has
        a = a._replace(source=source if source != a.at else "")
    if role.native and a.source and (a.whose or not a.another):
        if not a.whose:
            p.said.append((False, "connect: '%s' follows 'outside:%s', and --preset native relocates nothing; not bound" % (a.key, a.source)))
        return At(a, What.ELSEWHERE, a.source)
    if role.native and a.whose and a.mode == "read-write" and not covered:
        return At(a, What.SHOWS, a.at, p.ways(a.at).kind != "")
    return gives(a, asbs, role, p, covered)


def _without(a: Asked, role: Role, p: Plan) -> tuple[At, str]:
    """What A has where the other role has nothing for it, and how that is said: a channel has the store that the role made of it before, else an empty place, and never what lies below; no store is made, so that the other role's is
    taken once it has one. A line has no mount; nor has a channel under `native`, which moves none."""
    if not a.whose or role.native:
        return At(a, What.NOTHING, there=False), "skipped"  # and no source: there is none to name
    if a.mode != "read-only" and not a.scope:  # what one run had goes with it
        store = _slot(a, a.mode, role, p)
        if kind := p.ways(store).kind:
            p.mounts.append(Mount(a.at, How.READ_WRITE if kind == DIR else How.FILE, store, directory=kind == DIR))
            p.places[a.at] = Place(a.at, "", OWN, a.whose)
            return At(a, What.STORE, there=False, store=store), "this role's own store stays"
    return _empty(a, a.kind, OWN, role, p), "the place is empty and read-only"


def _empty(a: Asked, kind: str, recorded: str, role: Role, p: Plan) -> At:
    """An empty one, of a KIND, at a channel's path: the launch's own, read-only. RECORDED: the mode by which its links are judged, `own` where nothing of the user's is the source."""
    path = "%s/connect/%s/%s" % (role.session, a.whose, flat(a.at))
    p.make(path, kind, role.home)
    p.mounts.append(Mount(a.at, How.READ_ONLY, path, directory=kind == DIR))
    p.places[a.at] = Place(a.at, a.source, recorded, a.whose)
    return At(a, What.EMPTY, "" if a.another else a.source or a.at, False)


def _slot(a: Asked, of: str, role: Role, p: Plan) -> str:
    """Where the role keeps what is OF a mode for A. Refused: a link is there."""
    path = role.store.slot(a.whose, of, a.at, a.scope)
    if not role.native and p.ways.text(path) is not None:
        raise Refused(1, LINKED % tilde(path, role.home))
    return path


def gives(a: Asked, asbs: str, role: Role, p: Plan, covered: bool) -> At:
    """What the mode of A gives. ASBS: its source where that is in another role's store, as it is opened (core/opened.py), "" for any other."""
    source, itself, kind = a.source or a.at, not a.source, a.kind or p.ways(a.source or a.at).kind or FILE
    there = p.ways(source).kind != ""
    if not a.whose and a.kind == DIR and p.ways(source).kind == FILE:
        raise Refused(1, "connect: %s ends in '/' but '%s' is not a directory. Refusing rather than guessing which was meant." % (_named(a), source))
    mode = COPY if a.mode == COW and (kind == FILE or not role.overlay) else a.mode
    if not (a.whose or there or mode == OWN):  # nothing is made for a line's
        p.said.append((True, SKIPPED % _named(a)))
        return At(a, What.NOTHING, source, False)

    def bind(mount: Mount, recorded: str) -> None:
        p.mounts.append(mount)
        p.places[a.at] = Place(a.at, "" if asbs or a.mode == OWN else a.source, OF_ANOTHER if asbs else recorded if a.whose else a.mode, a.whose)

    def of_the_host(at: str, path: str) -> Mount:
        way = p.ways(path)
        return Mount(at, How.READ_ONLY if mode == "read-only" else How.READ_WRITE if way.kind == DIR else How.FILE, asbs or way.target or path, directory=way.kind == DIR)

    def instead(name: str) -> str:
        """An empty one of the launch's own."""
        path = "%s/connect/%s/%s%s" % (role.session, "@join" if a.scope == JOINS else a.whose or "@paths", name, flat(a.at))
        p.make(path, kind, role.home)
        return path

    def made(at: str) -> None:
        """The source is made where it is missing, if what is bound AT there shows. Through a link nothing is made, which is the links' to say (launch/links.py): so it is not there."""
        if not there:
            if not any(not under(role.home, s.link) and not under(role.project, s.link) for s in p.ways(source).links):
                p.will_be(source, DIR, role.home)
            p.reads.append(Reading(Read(at, source, source, True), Does.MADE, DIR, a, alone=mode == "read-only"))

    def slot(of: str) -> str:
        return _slot(a, of, role, p)

    if a.scope == JOINS and mode != "read-only":
        lower = ""
        if mode == COW:
            lower = source if there or itself else instead("lower-")
        stand_in = instead("")
        bind(Mount(a.at, How.READ_ONLY, stand_in, directory=kind == DIR), a.mode)
        if not p.joins:
            for x in ("@join-stage", "@join"):
                p.make(role.store.path + "/" + x, DIR, role.home)
            p.mounts.append(Mount(STAGE, How.READ_WRITE, role.store.path + "/@join-stage"))
        number = str(len(p.joins)) if lower else ""
        if lower:
            if itself:
                made(LOWER + number)
            p.mounts.append(Mount(LOWER + number, How.READ_ONLY, p.ways(lower).target or lower))
        p.joins.append(Join(kind, flat(a.at), a.at, "" if mode in (OWN, COW) else source, number))
        return At(a, What.EACH, source, there, layer=mode == COW)
    if mode == "read-write":
        if not there and itself and kind == DIR and covered:
            made(a.at)
        elif not there:
            return At(a, What.NOTHING, source, False)
        bind(of_the_host(a.at, source), mode)
        return At(a, What.HOSTS, source, there)
    if mode == "read-only":
        if there or a.create:
            made(a.at)
            bind(of_the_host(a.at, source), mode)
            return At(a, What.HOSTS, source, there)
        return _empty(a, kind, mode, role, p)
    if mode == COW:
        lower = source if there or itself else instead("lower-")
        upper, work, seen = slot(UPPER), slot(WORK), slot(SEEN)
        if itself:
            made(a.at)
        for x in upper, work:
            p.make(x, DIR, role.home)
        p.reads.append(Reading(Read(a.at, source, lower), Does.LOOKED, DIR, a, seen, upper))
        bind(Mount(a.at, How.LAYER, p.ways(lower).target or lower, upper=upper, work=work), mode)
        return At(a, What.LAYER, source, there, upper, layer=True)
    if a.mode == COW and kind == DIR and not a.whose:
        p.said.append((True, NO_OVERLAY % ("'%s'" % a.key)))
    store = slot(mode)
    had = p.ways(store).kind
    if mode == OWN:
        kind = DIR if had == DIR else kind  # what the role has stays a directory, whatever the user's is by now
        p.make(store, kind, role.home, starts=a.starts)
    else:
        assert mode in (SEEDED, COPY)  # the six modes
        if a.whose and kind == FILE and p.ways(source).kind == DIR and not (mode == SEEDED and had):
            raise Refused(1, "connect: %s is a directory, where a file is wanted. Refusing to launch" % tilde(source, role.home))
        p.reads.append(Reading(Read(a.at, asbs or source, store), Does.ONCE if mode == SEEDED else Does.SYNCED, kind, a, slot(BASE) if mode == COPY else ""))
        if mode == SEEDED:  # it stays what it was seeded as
            kind = had or p.ways(source).kind or kind
        elif had == DIR:
            kind = DIR
        p.will_be(store, kind, role.home)
    bind(Mount(a.at, How.READ_WRITE if kind == DIR else How.FILE, store, directory=kind == DIR), mode)
    return At(a, What.STORE, source, there, store, since=slot(BASE) if mode == COPY else "")


def _named(a: Asked) -> str:
    """A line's key, and its source, as a sentence has them."""
    return "'%s'" % a.key + (" (%s)" % a.another.written if a.another else " (outside:%s)" % a.source if a.source else "")


class Lacks(NamedTuple):
    """Another role has nothing at a path: what SAYS so, before what comes of it; and is it LOUD, said without --verbose?"""

    loud: bool
    says: str


def _of_another(a: Asked, of: Another, role: Role, p: Plan) -> tuple[str, str] | Lacks:
    """Where what the other role has at A's path is; and where that is in a store of asb's, and not the user's own path, the same as it is opened. Refused: it is no one place; or a link is on its way below the store, which that role
    writes: nobody was asked for what it leads to."""
    store = Store.of(role.state, role.store.profile, stores.slug(of.project), of.role)
    held, asbs = store.held(a.at), ""
    if held is None:
        path = role.sources.get(a.at, a.at)
    elif not held.channel:
        return Lacks(True, "connect: '%s' has no store at '%s' (not among the paths its last launch bound)" % (of.written, a.at))
    elif not held.store:
        return Lacks(False, "connect: '%s' had nothing at '%s' at its last launch" % (of.written, a.at))
    elif held.store == NOT_ONE:
        raise Refused(1, "connect: '%s' keeps '%s' at %s, which is not one store to read (an overlay, or a store per join). Refusing rather than reading something else; 'sandbox:' reads a role's own, seed-only, copy, read-only or "
                         "read-write channel (#200)." % (of.written, held.channel, held.mode))
    else:
        path = held.store + held.rest
        if under(held.store, role.state):
            _no_link_below(held.store, held.rest, a, of, role, p.ways)
            asbs = held.store + (BELOW + held.rest.lstrip("/") if held.rest else "")
    if not p.ways(path).kind:
        return Lacks(False, "connect: '%s' has nothing at '%s' yet" % (of.written, a.at))
    return path, asbs


def _no_link_below(store: str, rest: str, a: Asked, of: Another, role: Role, ways: Ways) -> None:
    if ways.text(store) is not None:
        raise Refused(1, LINKED % tilde(store, role.home))
    at = store
    for part in filter(None, rest.split("/")):
        at += "/" + part
        if (text := ways.text(at)) is not None:
            raise Refused(1, "connect: '%s' (%s): %s, in that role's store, is a symbolic link (-> %s), and nothing is read through a link there. Remove the link, or change the line. Refusing to launch" % (a.key, of.written, tilde(at, role.home), text))
