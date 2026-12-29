"""A launch's one question about its mounts (#504, Stage 5a): what its role is given, judged, approved, on record and fixed, before anything is read or bound.

IN ORDER. The links on the way of what was declared; then the view on record, which a refusal leaves for the review that it names; then the gate, and the view again where an answer changed it; then the pins; then what is made on
the host, below openings of what was judged; then the answer. A launch that is refused before the gate leaves nothing, and one that is refused there its view alone.

IT IS ASKED AND ANSWERS BY A FILE of groups, each a NAME, a number, and that many items, a NUL behind each, so that no character of a path parts it. bwrap's words go to a file of their own, for the program that becomes bwrap
(start.py). bash makes the list of mounts and does the reads, until they are the package's too."""

from __future__ import annotations

import contextlib
import dataclasses
import os
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import Protocol

from ..core import ENC, ERRS, Refused, files, msg, state_dir, tilde
from ..core.connect import Of
from ..core.links import DIR, Link, Record
from ..core.mounts import HOSTS, How, Mount, Place
from ..core.opened import IsLink, opened
from ..core.values import under
from ..core.ways import Ways
from . import layers, links, pins, reads, start, words
from .links import OF_ANOTHER, Account, Read, Told
from .words import Row

LOWER = "/run/agent-sandbox-lower/"  # where the source of each session's own layer is, inside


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


def _by(items: Sequence[str], n: int) -> Iterator[tuple[str, ...]]:
    return zip(*[iter(items)] * n, strict=True)


def _pairs(items: Sequence[str]) -> dict[str, str]:
    return dict(zip(items[::2], items[1::2], strict=True))


class Launch:
    """Of the role that OF has, in SESSION, the session's directory: what bash SAID of it. GATE is the review's. INSIDE a sandbox there is no review, so nothing is on record for one and nobody is asked: a launch there only
    narrows what the outer one has."""

    def __init__(self, of: Of, role: str, session: str, said: Groups, gate: Gate, environ: Mapping[str, str], inside: bool = False) -> None:
        self.of, self.session, self.said, self.gate, self.inside = of, session, said, gate, inside
        self.record, self.ways = Record(of.project, environ["HOME"]), Ways()
        self.view = self.record.view(of.contract.name, role)
        of_channel, sources, others = _pairs(said["channels"]), _pairs(said["sources"]), set(said["stores"])
        places = {at: Place(at, sources.get(at, ""), OF_ANOTHER if at in others else mode, of_channel.get(at, "")) for at, mode in _by(said["modes"], 2)}
        account, real, *again = said["account"]
        own = [state_dir(environ), session, said["role"][0]]
        self.told = Told(environ["HOME"], of.project, tuple(dict.fromkeys([*own, *(self.ways(x).target for x in own)])), places, of_channel, frozenset(said["elsewhere"]), frozenset(said["through"]), of.contract.base.path,
                         Account(account, real, tuple(again)) if account else None, tuple((real, top) for top in (environ["HOME"], of.project) if (real := self.ways(top).target) != top))
        self.reads = [(Read(at, source, store, makes == "makes"), what) for at, source, store, what, makes in _by(said["reads"], 5)]
        # what the reads will have made is there for every clause: a store that is filled for the first time, and a source of the profile's
        new: dict[str, str] = {}
        for q, what in self.reads:
            for path in (q.store, q.source) if q.makes else (q.store,):
                way = self.ways(path)
                if not way.kind and way.target and not self.told.of_the_way(way):
                    new[way.target] = what
        self.new, self.ways = new, self.ways.cover(new)

    def mounts(self) -> Groups:
        """The answer; and bwrap's words, in the session's directory. Refused: why there is no launch."""
        t, w = self.told, self.ways
        rows = words.rows(self.said["list"], w)
        no_word_of_the_starts(rows)
        left = links.linked(rows, t, w, self.gate.fault, [q for q, _ in self.reads])
        whole = self.whole(rows, left.rows)
        self.leave(whole, left)
        if left.out and not self.inside:
            self.gate.gate(left.out, self.said["declined"])
            if (after := self.whole(rows, left.rows)) != whole:
                whole = after
                self.leave(whole, left)
        whole = [self.stood_in(r, left.reads) for r in self.joined(whole)]
        p = pins.pinned(whole, t, w)
        for text in pins.names_of_one(t.shown(p.rows)):
            msg(text)
        made = self.made(p.cover, p.made)
        self.start(p.rows, {r.at for r in p.rows if r.mount and r.at in p.pinned})
        return {"list": words.said(p.rows), "reads": [x or "" for x in left.reads], "joins": self.joins, "pinned": p.pinned, "fixed": ["1"] * p.fixed, "files": made, "after": [x for d, mode in p.made if self.is_new(d) for x in ("%o" % mode, d)], "end": []}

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
        with contextlib.suppress(OSError):  # one that cannot be left is not: a review finds less, and nothing is bound for it
            files.put(self.view, dataclasses.replace(v, mounts=tuple(ms), found={(x.path, x.target): x in left.out for x in left.links}).lines({a.directory: a.base} if a else {}))

    def joined(self, rows: Iterable[Row]) -> Iterator[Row]:
        """ROWS, with what each session that joins reads, from where the way of its source led: a layer's, which is bound here for it; and a seed's, on record for it."""
        self.joins: list[str] = []
        lower: dict[str, str] = {}
        for kind_, name, at, seed, number in _by(self.said["joins"], 5):
            p = self.told.places.get(at)
            led = self.ways(p.source or at).target if p and p.mode != OF_ANOTHER else ""
            if number:
                lower[LOWER + number] = led
            self.joins += [kind_, name, at, led if seed != "-" and led else seed, number]
        for r in rows:
            to = lower.get(r.at, "")
            yield r.put(source=to) if to and r.mount and not self.told.asbs(r.source) else r

    def stood_in(self, r: Row, ran: Sequence[str | None]) -> Row:
        """R; where it binds a store whose read does not run, as another mount shows there, and which was never made: with an empty one of the session's for it."""
        for (q, what), where in zip(self.reads, ran, strict=True):
            if where is None and r.mount and r.at == q.at and r.source == q.store and not os.path.lexists(q.store):
                top = self.session + "/connect/@hidden"
                os.makedirs(top, exist_ok=True)
                name = str(len(os.listdir(top)))
                with self.below(top + "/" + name) as at:
                    reads.empty(what, name, at)
                return r.put(source=top + "/" + name)
        return r

    def made(self, cover: Mapping[str, str], lacks: Iterable[pins.Make]) -> list[str]:
        """What is made on the host, below an opening of what was judged: each link to COVER is taken away for an empty one of its kind, and each directory that a pin LACKS is there, but in a store that a read has still to make. The
        files of them, which the session's end takes away."""
        for link, what in cover.items():
            with self.below(link) as at:
                name = os.path.basename(link)
                try:
                    same = os.readlink(name, dir_fd=at) == self.ways.text(link)
                except OSError:
                    same = False
                if not same:
                    raise Refused(1, "connect: %s is not the symbolic link that this launch looked at. Refusing to launch" % tilde(link, self.told.home))
                os.unlink(name, dir_fd=at)
                reads.empty(what, name, at)
        for d, mode in (x for x in lacks if not self.is_new(x.directory)):
            with self.below(d) as at, contextlib.suppress(FileExistsError):
                os.mkdir(os.path.basename(d), mode, dir_fd=at)
        return [link for link, what in cover.items() if what != DIR]

    def is_new(self, path: str) -> bool:
        """Is PATH in what a read has still to make? What it copies may have it, and has no link: a role was never there."""
        return any(under(path, d) for d in self.new)

    @contextlib.contextmanager
    def below(self, path: str) -> Iterator[int]:
        """The directory of PATH, open."""
        above = os.path.dirname(path)
        fd = None
        try:
            fd = opened(above, (self.told.home, self.told.project, *self.told.own))
            if fd is None:
                raise Refused(1, "connect: %s is gone since this launch looked at it. Refusing to launch" % tilde(above, self.told.home))
            yield fd
        except IsLink as e:
            raise Refused(1, "connect: %s became a symbolic link while this launch looked at it. Refusing to launch" % tilde(e.at, self.told.home)) from None
        except OSError as e:
            raise Refused(1, "connect: %s could not be made: %s. Refusing to launch" % (tilde(path, self.told.home), e.strerror)) from e
        finally:
            if fd is not None:
                os.close(fd)

    def start(self, rows: Iterable[Row], pinned: Collection[str]) -> None:
        """bwrap's words, in a file for the program that becomes it: of what was judged here, by its options."""
        out: list[str] = []
        over: list[str] = []
        rows = list(rows)
        no_word_of_the_starts(rows)  # a link's text, say, that is made again
        v = self.told.shown(rows)
        for r in rows:
            name, m = r.words[r.option], r.mount
            own = start.OWN if self.told.asbs(r.source) else start.JUDGED
            if m and m.how is How.LAYER:  # a blank, until the layer is mounted
                out += ["--tmpfs", r.at]
                if v.at(r.at) is m:
                    over += [r.at, own, r.source, *r.words[r.option + 1:r.option + 3]]
            elif m and m.how in HOSTS and name in ("--bind", "--ro-bind") and self.judged(r, m, pinned):
                out += [*r.words[:r.option], "%s-%s" % (name, own), r.source, r.at]
            else:
                out += r.words
        if over:
            self.file("layers", over)
            out += ["--dir", layers.MARK, start.WAIT, self.session + "/layers.go"]
        self.file("bwrap.args", out)

    def file(self, name: str, items: Iterable[str]) -> None:
        """ITEMS in the file NAME of the session's, a NUL behind each."""
        with open(os.open(self.session + "/" + name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding=ENC, errors=ERRS, newline="") as fh:
            fh.write("".join(x + "\0" for x in items))

    def judged(self, r: Row, m: Mount, pinned: Collection[str]) -> bool:
        """Is what R binds the launch's, and not of the lines that have the world of the sandbox: the system, conda, the agent?"""
        t = self.told
        return (m.brought or r.at in pinned or r.line in t.places or r.at in (t.project, t.base) or t.asbs(r.source) or r.at.startswith(LOWER) or t.account is not None and os.path.dirname(r.at) == t.base)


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


def main(argv: list[str], environ: Mapping[str, str], judge: Callable[..., tuple[Of, Gate]], slug: Callable[[], str]) -> int:
    """`mounts PROJECT PROFILES INVOKED PROFILE ROLE SESSION QUIET INSIDE`, a launch's (_as_mounts), until the engine makes no mount: what bash said is in SESSION/mounts, and the answer goes there."""
    project, directory, invoked, profile, role, session, quiet, inside = argv
    of, gate = judge(project, directory, invoked, profile, environ)
    launch = Launch(of, role, session, read(session + "/mounts"), gate, environ, inside != "")
    try:
        got = launch.mounts()
    except Refused as e:
        for text in e.messages:
            msg(text)
        return e.status
    with open(session + "/mounts", "w", encoding=ENC, errors=ERRS, newline="") as fh:
        fh.write(written(got))
    if got["pinned"] and quiet != "1":
        msg(named(got["pinned"], launch.told, slug()))
    return 0
