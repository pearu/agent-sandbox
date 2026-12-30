"""`--reset KEY`: what a role keeps at one channel, or at one declared path, is taken away, whatever its mode is now, so that the next launch starts from the source again (#126; #504, Stage 5a).

It destroys the role's work there, and nothing else: each thing goes as what it is, a link as a link. So it says what went; and what could not go, which is a failure. A run's stores are not looked at: they go with the run."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import NamedTuple

from ..core import Refused, msg, tilde
from ..core.connect import Of, filled, placed
from ..core.stores import BASE, COPY, OWN, SEEDED, SEEN, UPPER, WORK, Store, flat, flat_by_bytes
from . import reads

# what a role may keep of one path, more than one of them where its mode was changed: what each is made of, and what is said once it has gone. {} is how one of its own starts
KEPT = (((SEEDED,), "its seeded copy discarded, the next launch seeds it from yours again"), ((OWN,), "its own store discarded, the next launch starts it {}"),
        ((UPPER, WORK, SEEN), "its layer discarded, yours shows through again"), ((COPY, BASE), "its copy discarded, the next launch copies it from yours again"))


class Place(NamedTuple):
    """A PATH of KEY's: WHOSE, the channel by its name, "" for a path that a line declares; and does a store of its own START from the profile's template?"""

    whose: str
    path: str
    start: str = ""


def places(key: str, of: Of) -> Iterator[Place]:
    """Those of KEY. Refused: it is no channel's name, and no path. connect.Bad: it is a path that may not be declared."""
    if "/" in key:
        yield Place("", placed(key, "own", of))
        return
    channels = [c for c in of.contract.channels if c.paths]
    paths = next((c.paths for c in channels if c.name == key), None)
    if paths is None:
        raise Refused(1, "connect: profile '%s' has no channel '%s', and it is not a path (a path has a '/'). It carries: %s" % (of.contract.name, key, ", ".join(c.name for c in channels) or "none"))
    for p in paths:
        yield Place(key, filled(p.path, of), "start" if any(k == "start" for k, _ in p.says) else "")


def reset(store: Store, key: str, at: Iterable[Place], home: str) -> tuple[list[str], bool]:
    """What is said, and is all of it gone?"""
    said: list[str] = []
    whole = True
    for p in at:
        went, stays = False, False
        for kinds, says in KEPT:
            had, left = False, False
            for slot in dict.fromkeys(store.slot(p.whose, kind, p.path, name=name) for kind in kinds for name in (flat, flat_by_bytes)):  # by either name: a launch in another locale may have made it
                try:
                    had = reads.removed(slot) or had
                except OSError as e:
                    left = True
                    said.append("connect: '%s' at %s: %s could not be removed: %s" % (key, p.path, tilde(slot, home), e.strerror))
            if had and not left and p.whose:
                said.append("connect: reset '%s' at %s: %s" % (key, p.path, says.format("from the profile's template" if p.start else "empty")))
            went, stays = went or had, stays or left
        if not p.whose and not stays:
            said.append("connect: reset '%s' (%s); the next launch starts it from the source again" % (key, p.path) if went else "connect: role '%s' holds nothing at '%s' (%s)" % (store.role, key, p.path))
        whole = whole and not stays
    return said, whole


def main(argv: Sequence[str], environ: Mapping[str, str]) -> int:
    """`reset STORE ROLE KEY` and a Place's three words for each, once nothing runs in the role (_as_connect_reset)."""
    path, role, key, *words = argv
    said, whole = reset(Store(path, "", "", role), key, (Place(*w) for w in zip(*[iter(words)] * 3, strict=True)), environ["HOME"])
    for text in said:
        msg(text)
    return 0 if whole else 1
