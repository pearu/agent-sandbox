"""What a symbolic link on the way of a declared path makes of the list of a launch's mounts (#401, #409; #504, Stage 5a).

Such a link stands for a declaration of its own (core/links.py). The mount goes to where the link leads, and binds what its source leads to; one that leads nowhere has nothing mounted on it. In the list as it ends no place
has a link on its way: one in a directory of asb's own is covered, any other is refused. Which links have to be approved is said here, over what the role has without them: whether they are is the gate's (trust). Every path is followed by one table (core/ways.py)."""

from __future__ import annotations

import os
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import NamedTuple

from ..core import Refused, tilde
from ..core.links import DIR, FILE, Link, Step
from ..core.mounts import HOSTS, How, Mount, Moved, Place, Shown, placed
from ..core.values import under
from ..core.ways import Way, Ways
from . import words
from .words import Row

HIDE, OF_ANOTHER = "hide", "-"  # the modes of a place that is a blank, and of one that has another role's store
PLAIN = ("read-only", "read-write")

type Fault = Callable[[Link], str]  # why no line may declare what a link stands for, a sentence, or ""


class Account(NamedTuple):
    """Its DIRECTORY, which is bound in the place of the BASE; and the LINKS of the base's that were made again in it, by their names there."""

    directory: str
    base: str
    links: tuple[str, ...] = ()


class Read(NamedTuple):
    """Of a SOURCE into a STORE, for what is bound AT a path. MAKES: the source is made where it is missing."""

    at: str
    source: str
    store: str
    makes: bool = False


def users_own(links: Iterable[Step], homes: Collection[str]) -> bool:
    """Does each of LINKS stand in the home, by any of its HOMES, or in a directory above it? Nobody but the user can have put it there, as no line gives a role that directory."""
    return all(any(under(h, os.path.dirname(s.link)) for h in homes) for s in links)


def nothing_through(at: str, source: str, links: Iterable[Step], home: str) -> Refused:
    return Refused(1, "connect: %s: its source %s is missing, and its way goes through a symbolic link (%s); nothing is made through a link. Make the source on the host, or remove the link. Refusing to launch" % (
        at, tilde(source, home), ", ".join(map(str, links))))


class Told(NamedTuple):
    """What a list of mounts is judged beside: the HOME, the PROJECT, and the directories that are ASB'S OWN, its state's first and the session's; each PLACE that was declared, by its path; the profile's CHANNELS, each path's
    name, and their SOURCES elsewhere; those paths THROUGH which a link may lead; the agent's BASE, "" for none; the ACCOUNT, None for the base's own; and MOVED, those of the home and the project that lie elsewhere, by a link."""

    home: str
    project: str
    own: tuple[str, ...]
    places: Mapping[str, Place]
    channels: Mapping[str, str] = {}
    sources: frozenset[str] = frozenset()
    through: frozenset[str] = frozenset()
    base: str = ""
    account: Account | None = None
    moved: Moved = ()

    def shown(self, rows: Iterable[Row]) -> Shown:
        return Shown(tuple(r.mount for r in rows if r.mount), tuple(self.places.values()), self.own[0], self.moved)

    def of_the_way(self, way: Way) -> tuple[Step, ...]:
        """WAY's links but those that are the home, or the project, or above one of them: they place what is there, and stand for nothing."""
        return tuple(s for s in way.links if not under(self.home, s.link) and not under(self.project, s.link))

    def first(self, path: str, ways: Ways) -> tuple[Step, str] | None:
        """The first link on the way of PATH that is none of those, wherever it leads, to itself too, and what of PATH is behind it. None for none."""
        path = next((real + path[len(top):] for real, top in self.moved if under(path, top)), path)
        return next(((Step(p, text), path[len(p):]) for p in (*above(path), path) if (text := ways.text(p)) is not None and not under(self.home, p) and not under(self.project, p)), None)

    def asked(self, p: Place, way: Way) -> tuple[Step, ...]:
        """Those links on WAY, of the place P, that the user is asked about: all of them, but none for one of conda's, where each is the user's own."""
        links = self.of_the_way(way)
        return () if p.conda and users_own(links, (self.home, *(real for real, top in self.moved if top == self.home))) else links

    def asbs(self, path: str) -> bool:
        return any(under(path, d) for d in self.own)

    def spot(self, v: Shown, at: str) -> str:
        """The host's path at the place AT, by the mount that shows the directory above it in V; "" where nothing of the host's does. A link of the base's that was made again in the account's directory is the base's."""
        above_ = v.hosted(os.path.dirname(at))
        path, a = above_.rstrip("/") + "/" + os.path.basename(at) if above_ else "", self.account
        if a and path.startswith(a.directory + "/") and any(under(name := path[len(a.directory) + 1:], x) for x in a.links):
            return a.base + "/" + name
        return path

    def source(self, r: Row) -> str:
        """What the mount of R shows, or what is read into the store there, as it was declared: another path that a line or the profile names, else the place itself. "" for none of the user's: a blank, a store that begins
        empty, another role's, and a mount of asb's own."""
        m, p = r.mount, self.places.get(r.line)
        if m is None or p and p.mode in (HIDE, "own"):
            return ""
        if p and p.mode != OF_ANOTHER:
            return p.source or p.at
        return r.source if m.source and not self.asbs(m.source) else ""


class Linked(NamedTuple):
    """What the links make of a list: the ROWS; the LINKS on the way of a source, and those of them that lead OUT of what the role has; and of each read, where it reads, None where it does not run."""

    rows: list[Row]
    links: list[Link]
    out: list[Link]
    reads: list[str | None]


def linked(rows: Sequence[Row], told: Told, ways: Ways, fault: Fault, reads: Sequence[Read] = ()) -> Linked:
    """ROWS, once each mount is where the links on its way lead. Refused: a link may not be there, or stands for what no line may declare; or a source is to be made through one."""
    j = _Judge(told.shown(rows), told, ways, fault)
    new = [x for r in rows if (x := j.row(r))]
    to = {x.line: x.at for x in new if x.at != x.line}
    new = [j.below(x, to) for x in new]
    stay, gone = [x for x in new if x.at == x.line], [x for x in new if x.at != x.line]
    there = told.shown(stay)
    whole = put_in(stay, [*(x for x in gone if not there.stands(x.at)), *j.made])
    return Linked(whole, j.links, j.out(whole), [j.read(q, whole) for q in reads])


class _Judge:
    """Of one list: V is what shows by it, before any link has moved a mount."""

    def __init__(self, v: Shown, told: Told, ways: Ways, fault: Fault) -> None:
        self.v, self.told, self.ways, self.fault = v, told, ways, fault
        self.links: list[Link] = []  # each on the way of a source
        self.made: list[Row] = []

    def row(self, r: Row) -> Row | None:
        """R, as the links leave it; None: its mount is left out."""
        m, p = r.mount, self.told.places.get(r.at)
        if m is None or p is None:
            return r
        spot = self.told.spot(self.v, r.at)
        if self.v.at(r.at) is not m:  # the one that shows there goes where the link leads, and nothing can be mounted on the link
            return None if spot and self.told.of_the_way(self.ways(spot)) else r
        source = self.told.source(r)
        leads = self.allowed(p, source) if source else Way((), "", "")
        met = self.told.first(spot, self.ways) if spot else None
        there = self.allowed(p, spot) if met and not self.told.asbs(met[0].link) else Way((), "", "")  # one of asb's own is covered (settled)
        if source and m.source and not self.told.asbs(m.source):  # whatever the list has there: what was judged is what is bound
            r = r.put(source=leads.target)
        if links := self.told.asked(p, leads):
            if p.conda and not leads.kind:
                raise nothing_through(p.at, source, links, self.told.home)
            self.links.append(Link(p.at, links, placed(leads.target, self.told.moved), leads.kind, p.mode))
        return self.moved(r, there)

    def moved(self, r: Row, there: Way) -> Row | None:
        """R, once its mount is where the links on the way of its place lead, THERE."""
        links, m = self.told.of_the_way(there), r.mount
        if not links or m is None:
            return r
        if not there.kind and m.how in HOSTS and not self.told.asbs(m.source) and self.ways(os.path.dirname(there.target)).kind != DIR:
            return None
        self.made += _again(links[1:], self.told, self.v)
        return self.lands(r, placed(there.target, self.told.moved))

    def below(self, r: Row, to: Mapping[str, str]) -> Row:
        """R; where its place lies below one that a link moved, by TO, what is mounted there goes with that one, as the kernel follows the same link."""
        p = max((p for p in to if r.mount and under(r.line, p)), key=len, default="")
        return self.lands(r, to[p] + r.line[len(p):]) if p and p != r.line else r

    def lands(self, r: Row, at: str) -> Row:
        """R, mounted AT another path. A link brought it there, but where it is the host's own, and its line names that very path with no link on the way, or the role has it so by V."""
        source, r = self.told.source(r), r.put(at=at)
        assert r.mount is not None
        its = self.v.its_own(r.mount) and (source and self.told.first(source, self.ways) is None or self.v.gives(at, r.mount.how is not How.READ_ONLY))
        return r if its else r._replace(mount=r.mount._replace(brought=True))

    def out(self, rows: Sequence[Row]) -> list[Link]:
        """Those links that give the role something, by ROWS, the list as they leave it. Refused: no line may declare it."""
        out: dict[str, Link] = {}
        given = {x.path for x in self.links}
        lines = self.told.shown(r for r in rows if r.line not in given)
        for x in self.links:
            r = _of(x.path, rows)
            if r and x.kind and x.target != x.path and not self.has(x, r, lines, self.told.shown(y for y in rows if y is not r)):
                if why := self.fault(x):
                    raise Refused(1, why)
                out[x.line] = x
        return list(out.values())

    def has(self, x: Link, r: Row, lines: Shown, rest: Shown) -> bool:
        """Has the role what X leads to without it, in the mode of X? Of the modes, `read-write` alone writes to the host. By the LINES alone, the list without the mount of any whose source has a link on its way, as no link vouches
        for another; and by the REST of the list, without R, the mount that X is for. Where R shows all of it at another place, the host's own has to show at each mount below it too: else X would give there what another line keeps
        back."""
        writes = x.mode == PLAIN[1]
        below = [m.at for m in rest.mounts if under(m.at, x.target)] if r.at != x.target else []
        return lines.gives(x.target, writes) and all(rest.gives(at, writes) for at in (x.target, *below))

    def read(self, q: Read, rows: Sequence[Row]) -> str | None:
        """Where Q reads, once its links are approved; None: another mount shows at its place, or by ROWS its own is left out, so it does not run."""
        m, way = self.v.at(q.at), self.ways(q.source)
        if m is None or m.at != q.at or m.source != self.ways(q.store).target or not _of(q.at, rows):
            return None
        if q.makes and not way.kind and (links := self.told.of_the_way(way)):
            raise nothing_through(q.at, q.source, links, self.told.home)
        return way.target

    def allowed(self, p: Place, path: str) -> Way:
        """The way of PATH, for the place P. Refused: it leads nowhere, or has a link where there may be none."""
        t, way = self.told, self.ways(path)
        links = t.of_the_way(way)
        if not way.target:
            raise Refused(1, "connect: %s: %s does not resolve (40 symbolic links: a loop?), so it cannot be bound. Refusing to launch" % (p.at, path))
        if links and (what := self._no_link_at(p, links[0].link)):
            raise _unsupported(what, links[0], t)
        return way

    def _no_link_at(self, p: Place, first: str) -> str:
        """What P is, where no link may be on its way, by the FIRST one that is; "" where one may."""
        t, link, at = self.told, tilde(first, self.told.home), tilde(p.at, self.told.home)
        if p.channel and p.at not in t.through:
            if first in t.channels:
                return "%s (the %s channel)" % (link, t.channels[first])
            return "%s (the %s channel's source)" % (link, p.channel) if first in t.sources else "%s, on the way of %s (the %s channel)" % (link, at, p.channel)
        return "%s (a hidden path)" % at if p.mode == HIDE else "%s (the project's dot-file)" % at if p.at == t.project + "/.agent-sandbox" else ""


def _unsupported(what: str, link: Step, told: Told) -> Refused:
    return Refused(1, "connect: %s is reached through the symbolic link %s -> %s, and this location is not supported through a symbolic link. Refusing to launch. Replace the link with what it points to, or ask for the feature at "
                      "https://github.com/pearu/agent-sandbox/issues" % (what, tilde(link.link, told.home), link.text))


def settled(rows: Sequence[Row], told: Told, ways: Ways) -> dict[str, str]:
    """The links to cover, each by the kind of what takes its place, so that by ROWS, the list in the end, no mount's place has a link on its way. One that lies in asb's own, a store, the role's own directory of a layer, or an
    account's: the role may have left it there, for any place to which a mount goes. Refused, for the mount of a line or of a link: any other. Another link's mount, or another line's source, brought it there, and the kernel would follow it to
    where the list has nothing."""
    v = told.shown(rows)
    again = [Step(r.at, r.words[1]) for r in rows if r.words[0] == words.LINK]
    cover: dict[str, str] = {}
    for r in rows:
        if r.mount:
            spot = told.spot(v, r.at)
            mine, found = _in_a_layer(v, r.at, ways), told.first(spot, ways) if spot else None
            if mine and found and len(found[1]) >= len(mine[1]):  # the role's own shows over it, and so does what takes its place; not over one that lies deeper
                found = None
            for link, behind in filter(None, (mine, found, next(((x, "") for x in again if under(r.at, x.link)), None))):
                if told.asbs(link.link):
                    cover[link.link] = DIR if r.mount.directory or behind else FILE
                elif r.line in told.places or r.mount.brought:
                    raise _unsupported(tilde(r.line, told.home), link, told)
    return cover


def _in_a_layer(v: Shown, at: str, ways: Ways) -> tuple[Step, str] | None:
    """The first link on the way of the place AT that lies in the role's own directory of a layer, which shows over what the layer lies over, and what of AT is behind it. None for none."""
    o = v.at(os.path.dirname(at))
    if o is None or o.how is not How.LAYER:
        return None
    return next(((Step(up, text), at[len(p):]) for p in (*above(at), at) if under(p, o.at) and p != o.at and (text := ways.text(up := o.upper + p[len(o.at):])) is not None), None)


def above(path: str) -> list[str]:
    """Each directory above PATH but the root, the outermost first."""
    parts = path.split("/")
    return ["/".join(parts[:n]) for n in range(2, len(parts))]


def _again(links: Iterable[Step], told: Told, v: Shown) -> Iterator[Row]:
    """The LINKS that the role would not see at their own places by V, made again there."""
    for s in links:
        if told.spot(v, s.link) != s.link:
            yield words.linked(s.text, placed(s.link, told.moved))


def _of(line: str, rows: Sequence[Row]) -> Row | None:
    """The mount of ROWS that is for the path LINE, wherever a link moved it, None for none."""
    return next((r for r in reversed(rows) if r.mount and r.line == line), None)


def put_in(rows: Sequence[Row], new: Iterable[Row]) -> list[Row]:
    """ROWS with each of NEW, a pin or what a link moved or brought, behind the mount in which its place lies, but before the first that is at its place or below: so each of ROWS shows what it showed, as the deeper line governs
    what is below it (#196). A link that is made again stands behind them all, where bwrap refuses one whose place has been taken. And each before what makes that mount read-only: nothing can be put there afterwards."""
    out = list(rows)
    for x in new:
        on = max((n for n, r in enumerate(out) if r.mount and under(x.at, r.at)), default=-1)
        over = out[on].at if on >= 0 else ""
        out.insert(next((n for n in range(on + 1, len(out)) if (r := out[n]).at and (x.mount and under(r.at, x.at) or r.words[0] == words.READ_ONLY and r.at == over)), len(out)), x)
    return out


def plain(v: Shown, m: Mount, told: Told) -> str:
    """The mode in which M, of V, shows a directory of the host's at its own place, whose links the role may follow; "" for no such."""
    if m.how not in (How.READ_ONLY, How.READ_WRITE) or not m.directory:
        return ""
    word, a = PLAIN[m.how is How.READ_WRITE], told.account
    if a and m.source == a.directory and m.at == told.base:
        return word
    if not v.its_own(m) or told.asbs(m.source):
        return ""
    p = told.places.get(m.at)
    if p and p.conda:  # an environment has links of its own by the hundred, and nothing is brought for one
        return ""
    if p and p.mode in PLAIN:
        return p.mode
    return word if m.at in (told.project, told.base) or a and os.path.dirname(m.at) == told.base else ""


def brought(rows: Sequence[Row], told: Told, ways: Ways, fault: Fault, approved: Sequence[str]) -> list[Row]:
    """What the links that are APPROVED, the record's lines, bring into a directory that ROWS bind plainly: each target at its own place, in that directory's mode. The record says where to look, and no more: the link is
    read from the host, and brings its target where the record has that very line, where a line may declare the target, and where the role has it not already, nor another mount at that very place."""
    v = told.shown(rows)
    out: list[Row] = []
    for at in dict.fromkeys(line.split("\t")[0] for line in approved):
        m = v.at(os.path.dirname(at)) if at.startswith("/") else None
        mode = plain(v, m, told) if m else ""
        if not mode or any(x.at == at for x in v.mounts) or told.spot(v, at) != at:
            continue
        way = ways(at)
        x = Link(at, way.links, way.target, way.kind, mode)
        there = placed(x.target, told.moved)
        if way.kind and x.line in approved and not v.sees(there) and not v.stands(there) and not fault(x):
            how = How.READ_ONLY if mode == PLAIN[0] else How.READ_WRITE if way.kind == DIR else How.FILE
            out += [words.bound(Mount(there, how, x.target, directory=way.kind == DIR, brought=True)), *_again(told.of_the_way(way)[1:], told, v)]
    return list(dict.fromkeys(out))
