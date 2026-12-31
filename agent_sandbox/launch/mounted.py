"""A launch's one question about its mounts (#504, Stage 5a): what its role is given, decided, judged, approved, on record, fixed, and then made.

IN ORDER. What each place is given (plan.py, base.py), with bash's own mounts beside it; the links on the way of what was declared; then the view on record, which a refusal leaves for the review that it names; then the gate, and
the view again where an answer changed it; then the pins; then what is made and read on the host (made.py); then the answer. A launch that is refused before the gate leaves nothing, and one that is refused after it its view alone.
UNDER NATIVE nothing is judged, asked, pinned, or on record for a review: what was decided is made.

IT IS ASKED AND ANSWERS BY A FILE of groups, each a NAME, a number, and that many items, a NUL behind each, so that no character of a path parts it. bwrap's words go to a file of their own, for the program that becomes bwrap
(start.py). bash has the mounts of the system, of conda and of the agent, until they are the package's too: in its list a MARK stands where each part that is decided here goes."""

from __future__ import annotations

import contextlib
import dataclasses
import functools
import os
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import NamedTuple, Protocol

from ..core import ENC, ERRS, Refused, files, msg, state_dir, tilde
from ..core.connect import PROJECT, Of, filled
from ..core.external import profile
from ..core.links import DIR, FILE, Link, Record
from ..core.mounts import HOSTS, How, Mount, Place
from ..core.opened import BELOW, plain
from ..core.stores import Store
from ..core.values import under
from ..core.ways import Ways
from . import base, broker, layers, links, made, pins, plan, reach, session as at_proxy, start, words
from .given import Handed
from .links import OF_ANOTHER, Account, Told
from .plan import LOWER, Join, Make, Reading
from .reads import Reads
from .words import Row

MARKS = BASE, TREE, CONDA, CACHE, PLACES, SSH, PROXY = "--asb-base", "--asb-project", "--asb-conda", "--asb-conda-cache", "--asb-places", "--asb-ssh", "--asb-proxy"  # in bash's list; bwrap knows none of them, so one that slips past stops it


class Gate(Protocol):
    """What of the review a launch asks (trust.Trust)."""

    def fault(self, x: Link) -> str: ...
    def gate(self, leading: Iterable[Link], declined: Collection[str]) -> None: ...


Groups = dict[str, list[str]]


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
    """What a launch is judged by: its LIST, bwrap's words; the PLACES declared, and those of the profile's paths, each a channel's by its name; and once it stands, what is to be MADE, in an account's directory AGAIN, READ, and on RECORD;
    the JOINS. The profile's sources ELSEWHERE, and its paths THROUGH which a link may lead. The ACCOUNT. The role's directory, at ROLE. By WAYS. The profile's OWN binds, at these places. Its SSH; and its session at the PROXY."""

    list: Sequence[str]
    places: Mapping[str, Place]
    ways: Ways
    role: str
    reads: Sequence[Reading] = ()
    makes: Sequence[Make] = ()
    again: base.Again = base.Again()
    record: Sequence[tuple[str, str, str, str]] = ()
    joins: Sequence[Join] = ()
    elsewhere: frozenset[str] = frozenset()
    through: frozenset[str] = frozenset()
    account: Account | None = None
    own: frozenset[str] = frozenset()
    ssh: broker.Broker | None = None
    proxy: at_proxy.Session | None = None


class Points(NamedTuple):
    """Of the places at which something is mounted: those that asb MAKES, as bwrap cannot; each file among all that are missing, which goes again at the session's end while it is empty; and each file that is THERE, which another launch
    may have made."""

    makes: list[Make]
    files: list[str]
    there: list[str]


class Launch:
    """Of the role that OF has, in SESSION, the session's directory: D is what was decided. GATE is the review's. MAKER does it on the host. INSIDE a sandbox there is no review, so nothing is on record for one and nobody is asked: a
    launch there only narrows what the outer one has."""

    def __init__(self, of: Of, session: str, d: Decided, gate: Gate, by: Callable[[tuple[str, ...]], made.Of], environ: Mapping[str, str], declined: Collection[str] = (), inside: bool = False) -> None:
        self.of, self.session, self.d, self.gate, self.declined, self.inside, self.environ = of, session, d, gate, declined, inside, environ
        self.record, self.ways = Record(of.project, environ["HOME"]), d.ways
        self.view = self.record.view(of.contract.name, os.path.basename(d.role))
        own = [state_dir(environ), session, d.role]
        self.told = Told(environ["HOME"], of.project, tuple(dict.fromkeys([*own, *(self.ways(x).target for x in own)])), d.places, {p.at: p.channel for p in d.places.values() if p.channel}, d.elsewhere, d.through, of.contract.base.path,
                         d.account, tuple((real, top) for top in (environ["HOME"], of.project) if (real := self.ways(top).target) != top), of.guard.users_alone)
        self.joins: Sequence[Join] = d.joins
        self.stand_ins: list[Make] = []
        self.maker = made.Maker(by((self.told.home, of.project, *self.told.own)))

    def mounts(self, native: bool = False) -> Groups:
        """The answer; and bwrap's words, in the session's directory. Refused: why there is no launch."""
        rows = words.rows(self.d.list, self.ways)
        if native:
            return self.done(self.with_keys(rows), [made.Runs(q, q.read.source) for q in self.d.reads], None)
        t, w = self.told, self.ways
        no_word_of_the_starts(rows)
        left = links.linked(rows, t, w, self.gate.fault, [q.read for q in self.d.reads])
        whole = self.whole(rows, left.rows)
        self.leave(whole, left)
        if left.out and not self.inside:
            self.gate.gate(left.out, self.declined)
            if (after := self.whole(rows, left.rows)) != whole:
                whole = after
                self.leave(whole, left)
        whole = [self.stood_in(r, left.reads) for r in self.joined(self.with_keys(whole))]
        p = pins.pinned(whole, t, w)
        no_word_of_the_starts(p.rows)  # a link's text, say, that is made again
        for text in pins.names_of_one(t.shown(p.rows)):
            msg(text)
        return self.done(p.rows, [made.Runs(q, q.read.source if self.marked(q.read.source) else at) for q, at in zip(self.d.reads, left.reads, strict=True) if at is not None], p)

    def with_keys(self, rows: list[Row]) -> list[Row]:
        """ROWS, with the public half of each key that the session's agent is to hold, now that nothing is left to be asked: ssh says which key is for which host."""
        if self.d.ssh is None:
            return rows
        n = next(n for n, r in enumerate(rows) if r.words == self.d.ssh.variable) + 1
        return [*rows[:n], *map(words.bound, self.d.ssh.resolves(self.d.places)), *rows[n:]]

    def done(self, rows: list[Row], runs: list[made.Runs], p: pins.Pinned | None) -> Groups:
        """All that the launch makes on the host, for ROWS as they are in the end; and the answer. P: with their pins; None: none is judged."""
        cover = p.cover if p else {}
        points = self.points(rows, cover, p.ways if p else self.ways)
        with contextlib.closing(Reads(self.of.project, p is None, self.environ)) as r:
            made.opens(r, runs)
            if self.d.proxy:
                self.d.proxy.makes()
            with self.d.ssh.running(r) if self.d.ssh else contextlib.nullcontext():  # before anything of the role's is made: a wrong passphrase leaves nothing
                self.makes(rows, runs, p, points, r)
        return {"list": words.said(rows), "joins": [x for j in self.joins for x in (j.kind, j.name, j.at, j.seed or "-", j.number)], "pinned": p.pinned if p else [], "fixed": ["1"] * (p is not None and p.fixed),
                "files": [*(link for link, kind in cover.items() if kind == FILE), *points.files], "maybe": points.there, "hosts": [x for at in self.hosts(rows) for x in at], "proxy": [self.d.proxy.program, self.d.proxy.port] if self.d.proxy else [], "ca": [self.d.proxy.record] if self.d.proxy else [], "end": []}

    def makes(self, rows: list[Row], runs: list[made.Runs], p: pins.Pinned | None, points: Points, r: Reads) -> None:
        """What the role is given, once every source is open, in R; and bwrap's words."""
        self.maker.cover(p.cover if p else {}, self.ways)
        self.maker.again(self.d.again.stale, self.d.again.links)
        for m in (*self.d.makes, *self.stand_ins):
            self.maker.make(m)
        made.read(r, runs, self.maker)
        with self.maker.places(points.makes):  # in directories of the user's: once nothing is left to be read that could refuse
            self.maker.pins(p.made if p else [])
            made.recorded(self.d.role, self.d.record)
            if p:
                self.start(rows, {x.at for x in rows if x.mount and x.at in p.pinned})
            else:
                self.file("bwrap.args", words.said(rows))

    def points(self, rows: Sequence[Row], cover: Collection[str], ways: Ways) -> Points:
        """The places on the host at which bwrap mounts, by ROWS. One that is missing it makes itself, where the mount above shows the host read-write; where that shows it read-only it cannot, and so asb does. Refused: something else
        stands on its way; it would be made for a link that nobody approved, which another role may have put there; or in another role's store, where nothing is written, nor a link of that role's covered."""
        v = self.told.shown(rows)
        out = Points([], [], [])
        for r in rows:
            m, over = r.mount, v.at(os.path.dirname(r.at))
            if m is None or v.at(r.at) is not m or over is None or over.how not in HOSTS or not (r.at in self.d.own or r.line in self.d.places or m.brought):  # not those of bash's
                continue
            spot, kind = self.told.spot(v, r.at), DIR if m.directory else FILE
            way = ways(spot)
            shows = next((self.d.places[x.line] for x in rows if x.mount is over and x.line in self.d.places), None)
            if over.how is How.READ_ONLY and shows and shows.mode == OF_ANOTHER and (spot in cover or way.target and plan.lacks(ways, spot, kind, self.told.home)):
                home = self.told.home
                raise Refused(1, "connect: %s has its place in %s, which shows another role's store, and that store has %s at %s. asb writes nothing in another role's store. Make the %s there from that role, or change the line. Refusing to launch" % (
                    tilde(r.line, home), tilde(shows.at, home), "a symbolic link" if spot in cover else "no such %s" % plan.NAMED[kind], tilde(spot, home), plan.NAMED[kind]))
            if spot in cover or not way.target:
                continue
            if way.kind == FILE == kind and ways(r.source).target != way.target:
                out.there.append(spot)
            elif plan.lacks(ways, spot, kind, self.told.home):
                if over.how is How.READ_ONLY:
                    if r.at != r.line and not over.brought:
                        raise Refused(1, "connect: %s leads through a symbolic link to %s, which is not there, in a directory that this role is given read-only; nothing is made there through a link that nobody approved. Remove the link, or make "
                                         "the place. Refusing to launch" % (tilde(r.line, self.told.home), tilde(way.target, self.told.home)))
                    out.makes.append(Make(way.target, kind))
                if kind == FILE:
                    out.files.append(spot)
        return out

    def hosts(self, rows: Sequence[Row]) -> Iterator[tuple[str, str]]:
        """Of each line's place at which the role can write: where that is on the host, by ROWS; `layer:` and the role's own directory of a layer; `-` for a store for each session."""
        each = {j.at for j in self.joins}
        for r in rows:
            p = self.d.places.get(r.line)
            if r.mount and p and not p.channel and not p.conda and p.mode != links.HIDE:
                if r.line in each:
                    yield r.line, "-"
                elif r.mount.how is How.LAYER:
                    yield r.line, "layer:" + r.mount.upper
                elif r.mount.how is not How.READ_ONLY:
                    yield r.line, r.source

    def whole(self, rows: Sequence[Row], new: Sequence[Row]) -> list[Row]:
        """NEW, what the links make of ROWS, with what those that are approved now bring."""
        return links.put_in(new, links.brought(rows, self.told, self.ways, self.gate.fault, self.record.lines()))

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

    def start(self, rows: Iterable[Row], pinned: Collection[str]) -> None:
        """bwrap's words, in a file for the program that becomes it: of what was judged here, by its options."""
        out: list[str] = []
        over: list[str] = []
        rows = list(rows)
        v = self.told.shown(rows)
        for r in rows:
            name, m = r.words[r.option], r.mount
            own, source = (start.OWN, self.written(r.source)) if self.told.asbs(r.source) else (start.JUDGED, r.source)
            if m and m.how is How.LAYER:  # a blank, until the layer is mounted
                out += ["--tmpfs", r.at]
                if v.at(r.at) is m:
                    over += [r.at, own, source, *r.words[r.option + 1:r.option + 3]]
            elif m and m.how in HOSTS and name in ("--bind", "--ro-bind") and self.judged(r, m, pinned):
                out += [*r.words[:r.option], "%s-%s" % (name, own), source, r.words[r.option + 2]]
            else:
                out += r.words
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
        with open(os.open(self.session + "/" + name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding=ENC, errors=ERRS, newline="") as fh:
            fh.write("".join(x + "\0" for x in items))

    def judged(self, r: Row, m: Mount, pinned: Collection[str]) -> bool:
        """Is what R binds the launch's, and not of the lines that have the world of the sandbox: the system, conda, the agent?"""
        t = self.told
        return (m.brought or self.d.ssh is not None and r.at in self.d.ssh.opened or r.at in pinned or r.line in t.places or r.at in (t.project, t.base) or t.asbs(r.source) or r.at.startswith(LOWER) or t.account is not None and os.path.dirname(r.at) == t.base)


def no_word_of_the_starts(rows: Iterable[Row]) -> None:
    """Refused: a value of ROWS reads as an option of the program that becomes bwrap, which would take it for that."""
    ours = {*start.options(), start.WAIT}
    for r in rows:
        if taken := next((x for x in r.values if x in ours), ""):
            raise Refused(1, "bwrap's %s is to have the value %s, a word that asb keeps for itself there. Give it another value. Refusing to launch" % (" ".join(r.words[r.option:r.words.index(taken)]), taken))


def named(pinned: Iterable[str], told: Told, slug: str) -> str:
    """The directories PINNED, as a person has them: the project's from there, the agent's name for it as {slug}."""
    def one(p: str) -> str:
        if p == told.project or p.startswith(told.project + "/"):
            return "." + p[len(told.project):]
        return tilde(re.sub("/%s(?=/|$)" % re.escape(slug), "/{slug}", p) if slug else p, told.home)
    return "pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): " + ", ".join(map(one, pinned))


def decided(of: Of, session: str, said: Groups, environ: Mapping[str, str], loud: bool) -> tuple[Decided, bool]:
    """What bash SAID of a launch, with what its role is given, at each mark; is it NATIVE? What is said of it is said, LOUD or not. Refused: a place is refused, or the base, or the project."""
    ssh = broker.Broker(broker.read(said["ssh"]), of.guard, of.project, session, environ, broker.aloud(loud)) if SSH in said["list"] else None  # the first: no program of ssh's runs before its files are judged
    proxy = at_proxy.Session(at_proxy.read(said["proxy"], said["allow"], said["deny"]), of.contract, session, environ, broker.aloud(loud), Ways()) if PROXY in said["list"] else None
    home, (handed,), (role, name, directory, *_) = environ["HOME"], said["given"], said["role"]
    given = Handed.read(handed)
    if taken := next((m for m in MARKS if said["list"].count(m) > 1), ""):
        raise Refused(1, "a value among bwrap's words is %s, a word that asb keeps for itself there. Give it another value. Refusing to launch" % taken)
    c, native, base_ = given.channels, given.channels.preset.value == "native", of.contract.base.path
    account = base.Account(name, directory) if name else None
    sources = dict((a, b) for a, _, b in (x.partition("\t") for x in said["sources"]))
    who = plan.Role(Store.of(state_dir(environ), of.contract.name, os.path.basename(os.path.dirname(role)), os.path.basename(role)), state_dir(environ), home, of.project, session, c.overlay.value != "off", native, sources)
    p, places, parts = plan.Plan(Ways()), plan.asked(c, of, sources, given.hide), dict[str, list[str]]()

    def part(mark: str, take: Callable[[], object]) -> None:
        n = len(p.mounts)
        take()
        parts[mark] = [w for m in p.mounts[n:] for w in words.of(m)]
    again = base.Again()

    def the_base() -> None:
        nonlocal again
        again = base.based(p, of, account, places, native)
        base.binds(p, of.contract.name, said["binds"], said["ro-binds"])
    part(BASE, the_base)
    own = frozenset(m.at for m in p.mounts)
    if TREE in said["list"]:
        reach.working(p.ways(of.project).target, of.guard, bound=True)
        part(TREE, lambda: plan.project(p, c.each[PROJECT].mode, c.each[PROJECT].where, of.project, who))
    has = plan.Conda(*said["conda"])
    if CONDA in said["list"]:
        part(CONDA, lambda: plan.conda(p, has, of.guard, who, of.project))
    if CACHE in said["list"]:
        part(CACHE, lambda: plan.cache(p, has.cache, of.guard, who, of.project))
    part(PLACES, lambda: plan.planned(p, places, who, base_ if account else ""))
    if ssh:
        part(SSH, lambda: p.mounts.extend(ssh.mounts()))
        parts[SSH] += ssh.variable
    if proxy:
        part(PROXY, lambda: p.mounts.extend(proxy.mounts()))
        parts[PROXY] += [w for name, value in proxy.variables().items() for w in ("--setenv", name, value)]
    if why := next((x.why for x in p.each if x.why), None):
        raise why
    for always, text in (*((True, x) for x in given.said), *p.said):
        if always or loud:
            msg(text)
    links_ = frozenset(at for ch in of.contract.channels for x in ch.paths if any(k == "links" for k, _ in x.says) for at in [filled(x.path, of)])
    return Decided([y for w in said["list"] for y in (parts[w] if w in MARKS else [w])], p.places, p.ways, role, p.reads, p.makes, again, p.record, p.joins, frozenset(sources.values()), links_,
                   Account(directory, p.ways(base_).target, again.names) if account else None, own, ssh, proxy), native


def main(argv: list[str], environ: Mapping[str, str], judge: Callable[..., tuple[Of, Gate]], slug: Callable[[str], str]) -> int:
    """`mounts PROJECT PROFILES INVOKED PROFILE SESSION QUIET INSIDE`, a launch's (_as_mounts), until the engine makes no mount: what bash said is in SESSION/mounts, and the answer goes there."""
    project, directory, invoked, name, session, quiet, inside = argv
    said = read(session + "/mounts")
    _, _, _, component, itself = said["role"]
    of, gate = judge(project, directory, invoked, name, environ)
    of = of._replace(slug=functools.cache(slug))

    def by(tops: tuple[str, ...]) -> made.Of:
        return made.Of(environ["HOME"], tops, native, session, component, lambda key: "%s --reset %s %s" % (invoked, key, itself), lambda f, at, to: profile.viewed(environ, of.contract.directory, f, at, to, project))
    try:
        d, native = decided(of, session, said, environ, quiet != "1")
        launch = Launch(of, session, d, gate, by, environ, said["declined"], inside != "")
        got = launch.mounts(native)
    except Refused as e:
        for text in e.messages:
            msg(text)
        return e.status
    with open(session + "/mounts", "w", encoding=ENC, errors=ERRS, newline="") as fh:
        fh.write(written(got))
    if got["pinned"] and quiet != "1":
        msg(named(got["pinned"], launch.told, of.slug(project)))
    return 0
