"""A launch's one question (#504, Stage 5a): what its role is given, all that bwrap is told, decided, judged, approved, on record, fixed, and then made.

IN ORDER. The world of the sandbox (world.py), what each place is given (plan.py, base.py), its session at the proxy and its ssh (session.py, broker.py), its variables (environment.py); the links on the way of what was declared; then
the view on record, which a refusal leaves for the review that it names; then the gate, and the view again where an answer changed it; then the pins; then what is made and read on the host (made.py); then the answer. A launch that is
refused before the gate leaves nothing, and one that is refused after it its view alone. UNDER NATIVE nothing is judged, asked, pinned, or on record for a review: what was decided is made.

IT IS ASKED AND ANSWERS BY A FILE of groups, each a NAME, a number, and that many items, a NUL behind each, so that no character of a path parts it. bwrap's words go to a file of their own, for the program that becomes bwrap
(start.py).

`--check` ASKS THE SAME (`looked`): what a launch would decide, by the same functions, as far as the first link that it would ask about, with nothing asked, made or on record."""

from __future__ import annotations

import contextlib
import dataclasses
import os
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import NamedTuple, Protocol

from ..core import ENC, ERRS, Refused, files, msg, state_dir, tilde
from ..core.connect import PROJECT, Of, filled
from ..core.external import bwrap
from ..core.links import DIR, FILE, Link, Record
from ..core.module import module
from ..core.mounts import HOSTS, How, Mount, Place
from ..core.opened import BELOW, plain
from ..core.questions import Change
from ..core.questions import Launch as Added, Words
from ..core.stores import Store
from ..core.values import under
from ..core.ways import Ways
from ..core.which import Agent, in_an_install
from . import base, briefs, broker, environment, layers, links, made, network, pins, plan, prepared, reach, session as at_proxy, start, words, world
from .briefs import Briefs
from .given import Handed
from .links import OF_ANOTHER, Account, Told
from .plan import LOWER, Join, Make, Reading
from .reads import Reads
from .rows import Row, row, said as words_of
from .ssh_files import Asked
from .told import INSIDE

KEPT = "/keeper/seccomp.bpf"  # in the role's directory, the keeper's copy of the filter, which the sandbox runs on (_as_keeper_start)


class Gate(Protocol):
    """What of the review a launch asks (trust.Trust)."""

    def fault(self, x: Link) -> str: ...
    def needs(self, leading: Iterable[Link]) -> list[Link]: ...
    def unmet(self, x: Link) -> str: ...
    def gate(self, leading: Iterable[Link], declined: Collection[str]) -> None: ...


Groups = dict[str, list[str]]


class Refusals:
    """What refuses a launch. A launch ends at the first, which is raised; --check GOES ON, and has EACH, with its place, "" for none."""

    def __init__(self, goes_on: bool = False) -> None:
        self.goes_on = goes_on
        self.each: list[tuple[str, Refused]] = []

    def of[T](self, take: Callable[[], T], instead: T, place: str = "") -> T:
        """What TAKE gives; INSTEAD, where it refuses and this goes on."""
        try:
            return take()
        except Refused as e:
            if not self.goes_on:
                raise
            self.each.append((e.place or place, e))
            return instead


def read(path: str) -> Groups:
    """The groups in the file PATH."""
    with open(path, encoding=ENC, errors=ERRS, newline="") as fh:
        items = fh.read().split("\0")[:-1]
    out: Groups = {}
    n = 0
    while n < len(items):
        count = int(items[n + 1])
        out[items[n]] = items[n + 2:n + 2 + count]
        n += 2 + count
    return out


def written(groups: Mapping[str, Sequence[str]]) -> str:
    return "".join("%s\0%d\0%s" % (name, len(items), "".join(x + "\0" for x in items)) for name, items in groups.items())


class Decided(NamedTuple):
    """What a launch is judged by: its LIST; the PLACES declared, and those of the profile's paths, each a channel's by its name; and once it stands, what is to be MADE, in an account's directory AGAIN, READ, and on RECORD;
    the JOINS. The profile's sources ELSEWHERE, and its paths THROUGH which a link may lead. The ACCOUNT. The role's directory, at ROLE; and its NETWORK, by which it is started. By WAYS. Its SSH; and its session at the PROXY. The paths of the host's that are the WORLD's, each bound
    by its name, as no role and no user writes on its way. What the profile's module ADDED; and the CHANGES of files in stores of the role's. bwrap's words that are no mount, APART; the VARIABLES inside; and the home that is made read-only once all is mounted in it, the LOCKED, "" for none."""

    list: Sequence[Row]
    places: Mapping[str, Place]
    ways: Ways
    role: str
    network: network.Network
    reads: Sequence[Reading] = ()
    makes: Sequence[Make] = ()
    again: base.Again = base.Again()
    record: Sequence[tuple[str, str, str, str]] = ()
    joins: Sequence[Join] = ()
    elsewhere: frozenset[str] = frozenset()
    through: frozenset[str] = frozenset()
    account: Account | None = None
    ssh: broker.Broker | None = None
    proxy: at_proxy.Session | None = None
    world: frozenset[str] = frozenset()
    added: Added = Added()
    changes: Sequence[tuple[str, Change]] = ()
    apart: Sequence[str] = ()
    variables: Mapping[str, str] = {}
    locked: str = ""


class Points(NamedTuple):
    """Of the places at which something is mounted: those that asb MAKES, as bwrap cannot; each file among all that are missing, which goes again at the session's end while it is empty; and each file that is THERE, which another launch
    may have made."""

    makes: list[Make]
    files: list[str]
    there: list[str]


class Judged:
    """Of the role that OF has, in SESSION, the session's directory: D, what was decided, as the links leave it, the pins fix it and bwrap makes its places. GATE is the review's. Nothing is made here, nobody is asked, and nothing is on record."""

    def __init__(self, of: Of, session: str, d: Decided, gate: Gate, environ: Mapping[str, str]) -> None:
        self.of, self.session, self.d, self.gate, self.environ = of, session, d, gate, environ
        self.record, self.ways = Record(of.project, environ["HOME"]), d.ways
        own = [state_dir(environ), session, d.role]
        self.told = Told(environ["HOME"], of.project, tuple(dict.fromkeys([*own, *(self.ways(x).target for x in own)])), d.places, {p.at: p.channel for p in d.places.values() if p.channel}, d.elsewhere, d.through, of.contract.base.path,
                         d.account, tuple((real, top) for top in (environ["HOME"], of.project) if (real := self.ways(top).target) != top), of.guard.users_alone)
        self.joins: Sequence[Join] = d.joins
        self.stand_ins: list[Make] = []
        self.moved: Mapping[str, str] = {}  # once asked: each place whose mount a link moved, and where it is; "" for one that has none for it

    def linked(self) -> links.Linked:
        """What the links make of the list. Refused: one may not be there."""
        rows = list(self.d.list)
        no_word_of_the_starts(rows, self.d.variables)
        return links.linked(rows, self.told, self.ways, self.gate.fault, [q.read for q in self.d.reads])

    def fixed(self, rows: Iterable[Row], left: links.Linked) -> pins.Pinned:
        """ROWS, once every link of LEFT is approved, with what stands in for a store, and the pins."""
        p = pins.pinned([self.stood_in(r, left.reads) for r in self.joined(rows)], self.told, self.ways)
        no_word_of_the_starts(p.rows, {})  # a link's text, say, that is made again
        return p

    def asks(self) -> list[Link]:
        """The links that a launch would ask about, where it goes no further. Refused: it would be."""
        if not self.d.locked:  # under `native` none is judged
            self.points(self.d.list, {}, self.ways)
            return []
        left = self.linked()
        self.moved = {**dict.fromkeys({r.line for r in self.d.list} - {r.line for r in left.rows}, ""), **{r.line: r.at for r in left.rows if r.at != r.line}}
        if need := self.gate.needs(left.out):
            return need
        p = self.fixed(self.whole(self.d.list, left.rows), left)
        self.points(p.rows, p.cover, p.ways)
        return []

    def points(self, rows: Sequence[Row], cover: Collection[str], ways: Ways) -> Points:
        """The places on the host at which bwrap mounts, by ROWS. One that is missing it makes itself, where the mount above shows the host read-write; where that shows it read-only it cannot, and so asb does. Refused: something else
        stands on its way; it would be made for a link that nobody approved, which another role may have put there; or in another role's store, where nothing is written, nor a link of that role's covered. None is made for what is bound
        onto itself, nor for what is there in the system's own. What lies in the session's directory goes with that: it is made below an empty place, which shows read-only, and none below one that stands in for each session that joins."""
        v = self.told.shown(rows)
        out = Points([], [], [])
        for r in rows:
            m, over = r.mount, v.at(os.path.dirname(r.at))
            if m is None or v.at(r.at) is not m or over is None or over.how not in HOSTS:
                continue
            spot, kind = self.told.spot(v, r.at), DIR if m.directory else FILE
            way = ways(spot)
            shows = next((self.d.places[x.line] for x in rows if x.mount is over and x.line in self.d.places), None)
            if over.how is How.READ_ONLY and shows and shows.mode == OF_ANOTHER and (spot in cover or way.target and plan.lacks(ways, spot, kind, self.told.home)):
                home = self.told.home
                raise Refused(1, "connect: %s has its place in %s, which shows another role's store, and that store has %s at %s. asb writes nothing in another role's store. Make the %s there from that role, or change the line. Refusing to launch" % (
                    tilde(r.line, home), tilde(shows.at, home), "a symbolic link" if spot in cover else "no such %s" % plan.NAMED[kind], tilde(spot, home), plan.NAMED[kind]), place=r.line)
            if spot in cover or not way.target or m.source == way.target or way.kind and over.how is How.READ_ONLY and over.source in self.d.world:
                continue
            if under(way.target, self.ways(self.session).target):
                if over.at not in {j.at for j in self.d.joins} and plan.lacks(ways, spot, kind, self.told.home, r.line):
                    out.makes.append(Make(way.target, kind))
                continue
            if way.kind == FILE == kind:
                out.there.append(spot)
            elif plan.lacks(ways, spot, kind, self.told.home, r.line):
                if over.how is How.READ_ONLY:
                    if r.at != r.line and not over.brought:
                        raise Refused(1, "connect: %s leads through a symbolic link to %s, which is not there, in a directory that this role is given read-only; nothing is made there through a link that nobody approved. Remove the link, or make "
                                         "the place. Refusing to launch" % (tilde(r.line, self.told.home), tilde(way.target, self.told.home)), place=r.line)
                    out.makes.append(Make(way.target, kind))
                if kind == FILE:
                    out.files.append(spot)
        return out

    def whole(self, rows: Sequence[Row], new: Sequence[Row]) -> list[Row]:
        """NEW, what the links make of ROWS, with what those that are approved now bring."""
        return links.put_in(new, links.brought(rows, self.told, self.ways, self.gate.fault, self.record.lines()))

    def joined(self, rows: Iterable[Row]) -> Iterator[Row]:
        """ROWS, with what each session that joins reads, from where the way of its source led: a layer's, which is bound here for it; and a seed's, on record for it."""
        lower: dict[str, str] = {}
        joins: list[Join] = []
        for j in self.d.joins:
            p = self.told.places.get(j.at)
            led = self.ways(p.source or j.at).target if p and p.mode != OF_ANOTHER else ""
            if j.number:
                lower[LOWER + j.number] = led
            joins.append(j._replace(seed=led) if j.seed and led else j)
        self.joins = joins
        for r in rows:
            to = lower.get(r.at, "")
            yield r.put(source=to) if to and r.mount and not self.told.asbs(r.source) else r

    def stood_in(self, r: Row, ran: Sequence[str | None]) -> Row:
        """R; where it binds a store whose read does not run, as another mount shows there, and which was never made: with an empty one of the session's for it."""
        for q, where in zip(self.d.reads, ran, strict=True):
            if where is None and r.mount and r.at == q.read.at and r.source == q.read.store and not os.path.lexists(q.read.store):
                path = "%s/connect/@hidden/%d" % (os.path.realpath(self.session), len(self.stand_ins))
                self.stand_ins.append(Make(path, q.kind))
                return r.put(source=path)
        return r


class Launch(Judged):
    """The launch itself. MAKER does it on the host. DECLINED: the links that were, before in this launch. INSIDE a sandbox there is no review, so nothing is on record for one and nobody is asked: a launch there only narrows what the outer one has.
    BRIEFS tells the session what it has, None where nothing does. The directories PINNED, once it is done."""

    def __init__(self, of: Of, session: str, d: Decided, gate: Gate, by: Callable[[tuple[str, ...]], made.Of], environ: Mapping[str, str], declined: Collection[str] = (), inside: bool = False, briefs: Briefs | None = None) -> None:
        super().__init__(of, session, d, gate, environ)
        self.declined, self.inside, self.briefs = declined, inside, briefs
        self.pinned: Sequence[str] = ()
        self.view = self.record.view(of.contract.name, os.path.basename(d.role))
        self.maker = made.Maker(by((self.told.home, *self.told.own)))

    def mounts(self, native: bool = False) -> Groups:
        """The answer; and bwrap's words, in the session's directory. Refused: why there is no launch."""
        rows = list(self.d.list)
        if native:
            return self.done(self.with_keys(rows), [made.Runs(q, q.read.source) for q in self.d.reads], None)
        left = self.linked()
        whole = self.whole(rows, left.rows)
        self.leave(whole, left)
        if left.out and not self.inside:
            self.gate.gate(left.out, self.declined)
            if (after := self.whole(rows, left.rows)) != whole:
                whole = after
                self.leave(whole, left)
        p = self.fixed(self.with_keys(whole), left)
        for text in pins.names_of_one(self.told.shown(p.rows)):
            msg(text)
        return self.done(p.rows, [made.Runs(q, q.read.source if self.marked(q.read.source) else at) for q, at in zip(self.d.reads, left.reads, strict=True) if at is not None], p)

    def with_keys(self, rows: list[Row]) -> list[Row]:
        """ROWS, with the public half of each key that the session's agent is to hold, now that nothing is left to be asked: ssh says which key is for which host."""
        return [*rows, *(row(m, self.ways) for m in self.d.ssh.resolves(self.d.places))] if self.d.ssh else rows

    def done(self, rows: list[Row], runs: list[made.Runs], p: pins.Pinned | None) -> Groups:
        """All that the launch makes on the host, for ROWS as they are in the end; and the answer. P: with their pins; None: none is judged."""
        cover = p.cover if p else {}
        points = self.points(rows, cover, p.ways if p else self.ways)
        self.pinned = p.pinned if p else ()
        with contextlib.closing(Reads(p is None, self.environ)) as r:
            made.opens(r, runs)
            if self.briefs:
                self.briefs.makes(rows, self.told, self.joins, p)
            if self.d.proxy:
                self.d.proxy.makes()
            self.d.network.makes(self.d.ssh.opens if self.d.ssh else ())
            with self.d.ssh.running(r) if self.d.ssh else contextlib.nullcontext():  # before anything of the role's is made: a wrong passphrase leaves nothing
                self.makes(rows, runs, p, points, r)
        return {"list": words_of(rows), "joins": [x for j in self.joins for x in (j.kind, j.name, j.at, j.seed or "-", j.number)],
                "files": [*(link for link, kind in cover.items() if kind == FILE), *points.files], "maybe": points.there, "proxy": [self.d.proxy.program, self.d.proxy.port] if self.d.proxy else [], "ca": [self.d.proxy.record] if self.d.proxy else [],
                "launch": self.d.network.command(self.told.home), "tied": ["1"] * self.d.network.strict}

    def makes(self, rows: list[Row], runs: list[made.Runs], p: pins.Pinned | None, points: Points, r: Reads) -> None:
        """What the role is given, once every source is open, in R; and bwrap's words."""
        prepared.makes(self.d.added, self.maker, self.of.contract.name, self.environ)
        self.maker.cover(p.cover if p else {}, self.ways)
        self.maker.again(self.d.again.stale, self.d.again.links)
        for m in (*self.d.makes, *self.stand_ins):
            self.maker.make(m)
        made.read(r, runs, self.maker)
        for store, change in self.d.changes:
            prepared.changed(store, change)
        with self.maker.places(points.makes):  # in directories of the user's: once nothing is left to be read that could refuse
            self.maker.pins(p.made if p else [])
            made.recorded(self.d.role, self.d.record)
            self.start(rows, judged=p is not None)

    def leave(self, rows: Sequence[Row], left: links.Linked) -> None:
        """What ROWS show is on record, and what the links of LEFT give, for the review: under an account its directory as the base, whose links the account shows, and each of the account's own files as nobody's."""
        if self.inside:
            return
        v, a = self.told.shown(rows), self.told.account
        ms: list[Mount] = []
        for m in v.mounts:
            ms.append(m._replace(mode=links.plain(v, m, self.told) or "-", source="" if m.how is How.NOTHING or m.how is How.LAYER and m.brought else m.source))  # a layer that a link brought shows none of the host's own
            if a and m.source == a.directory and m.at == self.told.base:
                ms += [Mount(self.told.base + "/" + f.rstrip("/"), How.NOTHING, "") for f in self.of.contract.accounts.files]
        asked = {x.path for x in left.links}
        with contextlib.suppress(OSError):  # one that cannot be left is not: a review finds less, and nothing is bound for it
            files.put(self.view, dataclasses.replace(v, mounts=tuple(ms), places=tuple(x for x in v.places if not x.conda or x.at in asked), found={(x.path, x.target): x in left.out for x in left.links}).lines({a.directory: a.base} if a else {}))

    def start(self, rows: Sequence[Row], judged: bool) -> None:
        """All that bwrap is told, in a file for the program that becomes it. What was JUDGED here is said by that program's options: every source but the world's."""
        out = [*self.d.apart, *environment.words(self.d.variables)]
        over: list[str] = []
        v = self.told.shown(rows)
        for r in rows:
            m = r.mount
            own, source = (start.OWN, self.written(r.source)) if self.told.asbs(r.source) else (start.JUDGED, r.source)
            if judged and m and m.how is How.LAYER:  # a blank, until the layer is mounted
                out += ["--tmpfs", r.at]
                if v.at(r.at) is m:
                    over += [r.at, own, source, m.upper, m.work]
            elif judged and m and m.how in HOSTS and not m.by and r.source not in self.d.world:
                option, _, at = r.words
                out += ["%s-%s" % (option, own), source, at]
            else:
                out += r.words
        if self.d.locked:
            out += ["--remount-ro", self.d.locked]
        if over:
            self.file("layers", over)
            out += ["--dir", layers.MARK, start.WAIT, self.session + "/layers.go"]
        self.file("bwrap.args", out)

    def written(self, path: str) -> str:
        """PATH, asb's own, `plain`, as the engine may have it with what a variable of the user's has in it; but one that the plan marked."""
        return path if self.marked(path) else plain(path)

    def marked(self, path: str) -> bool:
        """Did the plan mark PATH, below a store (core/opened.py)? The one question about the mark, as a path of the user's may have such a part by itself: what is before it is in the state directory, which is written `plain`."""
        return BELOW in path and under(path.partition(BELOW)[0], self.told.own[0])

    def file(self, name: str, items: Iterable[str]) -> None:
        """ITEMS in the file NAME of the session's, a NUL behind each."""
        files.own(self.session + "/" + name, "".join(x + "\0" for x in items).encode(ENC, ERRS))


def no_word_of_the_starts(rows: Iterable[Row], variables: Mapping[str, str]) -> None:
    """Refused: a link's text of ROWS, or one of VARIABLES, reads as an option of the program that becomes bwrap, which would take it for that."""
    ours = start.ours()
    for option, value in (*(("--symlink", r.text) for r in rows), *(("--setenv", name) for name in variables), *(("--setenv " + name, value) for name, value in variables.items())):
        if value in ours:
            raise Refused(1, "bwrap's %s is to have the value %s, a word that asb keeps for itself there. Give it another value. Refusing to launch" % (option, value))


def named(pinned: Iterable[str], told: Told, slug: str) -> str:
    """The directories PINNED, as a person has them: the project's from there, the agent's name for it as {slug}."""
    def one(p: str) -> str:
        if p == told.project or p.startswith(told.project + "/"):
            return "." + p[len(told.project):]
        return tilde(re.sub("/%s(?=/|$)" % re.escape(slug), "/{slug}", p) if slug else p, told.home)
    return "pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): " + ", ".join(map(one, pinned))


class Goes(NamedTuple):
    """What a launch goes by: what its lines are read beside, OF; its SESSION's directory; what bash SAID; what is HANDED on of the line's answer; the caller's ENVIRONment; whose launch it is, the ROLE, and its ACCOUNT; what the profile's module ADDS; the WORDS that the agent is started with, None for a launch of no session of its; what it has of CONDA's; its SSH and its session at the PROXY, each None
    for none; its NETWORK, None where that was refused; what SAYs a sentence: always, or with --verbose alone; and its REFUSALS."""

    of: Of
    session: str
    said: Groups
    handed: Handed
    environ: Mapping[str, str]
    role: plan.Role
    account: base.Account | None
    added: Added
    words: Words | None
    conda: plan.Conda
    ssh: broker.Broker | None
    proxy: at_proxy.Session | None
    network: network.Network | None
    say: Callable[[bool, str], None]
    refusals: Refusals

    @classmethod
    def read(cls, of: Of, session: str, said: Groups, environ: Mapping[str, str], say: Callable[[bool, str], None], refusals: Refusals) -> Goes:
        """Refused, with nothing made and no program run: the profile's module has it so; a program that the network's mode needs is not here, nor a filter that was asked for; ssh's files are not to be gone by; or its proxy or its conda cannot be."""
        handed, (store, name, directory, *_), home = Handed.read(said["given"][0]), said["role"], of.guard.home
        r, c = handed.reach, handed.channels
        role = plan.Role(Store.of(state_dir(environ), of.contract.name, os.path.basename(os.path.dirname(store)), os.path.basename(store)), state_dir(environ), home, of.project, session, c.overlay.value != "off", c.preset.value == "native", plan.sources(of))
        added = refusals.of(lambda: prepared.asked(of, role, handed, environ), Added())
        for text in added.said:
            say(True, text)
        speaks = refusals.of(lambda: _words(of, role, handed, said["session"], say), None) if "session" in said else None
        refusals.of(lambda: world.filtered(r, environ, of.project, say), None)
        asked = Asked(tuple(host for host, _ in r.ssh), r.unrestricted, handed.key, handed.timeout, r.net.value)
        ssh = refusals.of(lambda: broker.Broker(asked, of.guard, of.project, session, environ, say), None) if r.broker else None
        proxy = refusals.of(lambda: at_proxy.Session(at_proxy.Asked.of(r, handed.port), of.contract, session, environ, say, Ways()), None) if r.net.value in at_proxy.FILTERS else None
        net = refusals.of(lambda: network.Network(r, session, proxy.port if proxy else "", environ, say), None)
        has = refusals.of(lambda: world.conda(r, home, of.project), plan.Conda("", "", "", "", ""))
        return cls(of, session, said, handed, environment.exported(environ, said["locale"]), role, base.Account(name, directory) if name else None, added, speaks, has, ssh, proxy, net, say, refusals)


def decided(g: Goes) -> tuple[plan.Plan, Mapping[str, str], Decided | None]:
    """All that a launch gives its role by G: what its places are given, its variables, and what it is judged by, None where it is refused already. What is said of it is said."""
    of, no, native, home, r = g.of, g.refusals, g.role.native, g.of.guard.home, g.handed.reach
    p = plan.Plan(Ways())
    if p.ways(of.project).links:  # it was a real path when the launch began
        raise _turned(of.project, home)
    tree = reach.working(p.ways(of.project).target, of.guard)
    p.mounts += world.world(p.ways, home, r.nodes, native)
    worlds = frozenset(m.source for m in p.mounts if m.source)
    again = _given(p, g, tree)
    none: dict[str, str] = {}
    variables = no.of(lambda: _variables(g), none)
    for x in r.absent:
        g.say(True, "gpu: %s is not on this host; not passed in" % x)
    if not tree and not native:
        g.say(True, "CWD is $HOME, which is not bound: of the home the sandbox has the agent's own state, what [connect] declares and the active conda environment")
    for always, text in (*((True, x) for x in g.handed.said), *p.said):
        g.say(always, text)
    if no.each or not g.network:
        return p, variables, None
    rows = [*(row(m, p.ways) for m in p.mounts), *(() if native else world.names(g.said["agent"][1], g.handed.tools))]
    through = frozenset(at for ch in of.contract.channels for x in ch.paths if any(k == "links" for k, _ in x.says) for at in [filled(x.path, of)])
    account = Account(g.account.directory, p.ways(of.contract.base.path).target, again.names) if g.account else None
    return p, variables, Decided(rows, p.places, p.ways, g.said["role"][0], g.network, p.reads, p.makes, again, p.record, p.joins, frozenset(g.role.sources.values()), through, account, g.ssh, g.proxy, worlds, g.added,
                                 prepared.of_stores((*prepared.another(of, g.role, g.account.name if g.account else "", g.environ), *(g.words.changes if g.words else ())), of, {x.asked.at: x.store for x in p.each}),
                                 world.told(of.project if tree else home, r.net.value != "none", r.filter and g.said["role"][0] + KEPT), variables, "" if native else home)


def _words(of: Of, role: plan.Role, h: Handed, arguments: Sequence[str], say: Callable[[bool, str], None]) -> Words | None:
    """What the agent of ROLE is started with for its own ARGUMENTS. Refused: it is not to be."""
    inside = INSIDE if h.reach.briefing.value != "off" else ""
    return words.given(of.contract, words.session(of, role.store.role, h, arguments, role.native, inside, inside), h.starts.levels, words.OFF, say)


class Looked(NamedTuple):
    """What a launch would do: its PLAN and the VARIABLES inside; what REFUSES it, each with its place, "" for none; and what it would ASK about first, each a place and the sentence of its link. Each place
    whose mount a link MOVED, and where it is, "" where nothing is mounted for it."""

    plan: plan.Plan
    variables: Mapping[str, str]
    refuses: Sequence[tuple[str, Refused]]
    asks: Sequence[tuple[str, str]]
    moved: Mapping[str, str]


def looked(of: Of, session: str, said: Groups, environ: Mapping[str, str], gate: Gate) -> Looked:
    """For --check: that of the launch for which bash would have SAID so. SESSION is a name for the directory that it would have. What stops it at a place of the plan is there (plan.At); of its links, its pins and its places on the host the first is
    found, at which a launch stops."""
    no = Refusals(goes_on=True)
    no.of(lambda: bwrap.checked(environ), "")
    g = Goes.read(of, session, said, environ, lambda always, text: None, no)
    p, variables, d = decided(g)
    if d is None:
        return Looked(p, variables, no.each, (), {})
    none_: list[Link] = []
    judged = Judged(of, session, d, gate, environ)
    asks = no.of(judged.asks, none_)
    return Looked(p, variables, no.each, [(x.path, gate.unmet(x)) for x in asks], judged.moved)


def _is_here(project: str) -> bool:
    """Is PROJECT the directory in which this process stands, where the launch began? A shell looks for that by the name that it had, and may hand down another."""
    try:
        return os.path.samefile(project, ".")
    except OSError:  # nothing is there
        return False


def _turned(project: str, home: str) -> Refused:
    return Refused(1, "the directory in which this launch began was moved or replaced while it started: what is at '%s' is not it. Refusing to launch" % tilde(project, home))


def _given(p: plan.Plan, g: Goes, tree: bool) -> base.Again:
    """In P, over the world, what the role is given, from the outer to the inner, as what comes later covers; is the TREE it works in bound? Refused: a place is, or the base, or the project."""
    of, no, role, home, c = g.of, g.refusals, g.role, g.of.guard.home, g.handed.channels
    places = plan.asked(c, of, role.sources, g.handed.hide)
    again = no.of(lambda: base.based(p, of, g.account, places, role.native), base.Again(), of.contract.base.path)
    prepared.planned(p, g.added, home)
    no.of(lambda: base.shown(p, of, role, g.added.shown), None)
    if g.said["agent"][0]:
        p.mounts += no.of(lambda: _agent(g), [])
    if tree:
        no.of(lambda: plan.project(p, c.each[PROJECT].mode, c.each[PROJECT].where, of.project, role), None, of.project)
    if g.conda.cache:
        no.of(lambda: plan.conda(p, g.conda, of.guard, role), None)
        no.of(lambda: plan.cache(p, g.conda.cache, of.guard, role, of.project), None)
    p.mounts += world.tools(g.handed.tools, p.ways)
    plan.planned(p, places, role, of.contract.base.path if g.account else "")
    p.mounts += g.ssh.mounts() if g.ssh else []
    if g.handed.reach.briefing.value != "off":
        p.mounts += no.of(lambda: briefs.mounts(p, g.session, g.said["role"][0], home), [])
    p.mounts += g.proxy.mounts() if g.proxy else []
    for x in p.each:
        no.of(x.stands, None, x.asked.at)
    return again


def _agent(g: Goes) -> list[Mount]:
    """The mounts of the agent. Refused: it was named by its path, and is where that led."""
    a, home, native = Agent(*g.said["agent"]), g.of.guard.home, g.role.native
    if not (native or in_an_install(a.path, g.role.state)) and (why := g.of.guard.source(a.path, "read-only")):
        raise Refused(1, "refusing '%s' as the agent%s" % (tilde(a.path, home), why))
    return list(world.agent(a, home, native))


def _variables(g: Goes) -> dict[str, str]:
    """Those inside. Conda's, ssh's and the proxy's are over the others."""
    r = g.handed.reach
    path = environment.with_tools(r.conda.path, g.handed.tools, g.say)
    return {**environment.variables(g.of, g.added.variables, r, g.role.native, path, g.environ, lambda text: g.say(True, text)), **environment.of_conda(g.conda, r, g.environ), **(g.ssh.variables if g.ssh else {}), **(g.proxy.variables() if g.proxy else {})}


def main(argv: list[str], environ: Mapping[str, str], judge: Callable[..., tuple[Of, Gate]]) -> int:
    """`launch PROJECT PROFILES INVOKED PROFILE SESSION QUIET INSIDE`, a launch's (_as_launch_question): what bash said is in SESSION/question, and the answer goes there."""
    project, directory, invoked, name, session, quiet, inside = argv
    project, said = plain(project), read(session + "/question")  # a shell keeps the two slashes of `cd //home/me`
    _, _, _, component, itself = said["role"]
    of, gate = judge(project, directory, invoked, name, environ)
    of = of._replace(slug=lambda path: module(of.contract).slug(path))

    def by(tops: tuple[str, ...]) -> made.Of:
        return made.Of(environ["HOME"], tops, native, session, component, lambda key: "%s --reset %s %s" % (invoked, key, itself), lambda name, source: module(of.contract).view(name, source, project))
    try:
        if not _is_here(project):
            raise _turned(project, environ["HOME"])
        g = Goes.read(of, session, said, environ, broker.aloud(quiet != "1"), Refusals())
        _, _, d = decided(g)
        assert d  # else it was refused
        native = g.role.native
        if not native:
            world.no_author(project, environ)
        ends = "%s --role %s --shutdown %s" % (invoked, g.role.store.role, itself)
        tells = Briefs(of, g.handed, session, g.role.store, g.account.name if g.account else "", g.conda, ends, environ, g.words or Words()) if g.handed.reach.briefing.value != "off" else None
        launch = Launch(of, session, d, gate, by, environ, said["declined"], inside != "", tells)
        got = {**launch.mounts(native), **({"words": [*g.words.before, *g.words.own, *g.words.behind]} if g.words else {}), "end": []}
    except Refused as e:
        for text in e.messages:
            msg(text)
        return e.status
    with open(session + "/question", "w", encoding=ENC, errors=ERRS, newline="") as fh:
        fh.write(written(got))
    if launch.pinned and quiet != "1":
        msg(named(launch.pinned, launch.told, of.slug(project)))
    if tells:
        tells.recorded()
    return 0
