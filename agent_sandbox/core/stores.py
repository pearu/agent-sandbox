"""The stores of the roles, <state>/PROFILE/PROJECT'S SLUG/ROLE/, and what is on record there of each. The launch writes the records,
outside the sandbox: an earlier asb's or a later one's too."""

from __future__ import annotations

import dataclasses
import os
import re
from collections.abc import Callable, Iterable, Iterator
from typing import NamedTuple

from . import ENC, ERRS, files, sha256_text
from .contract import VERSION
from .opened import plain
from .policy import account_name_ok
from .values import under

# what a role keeps for a path, by its mode: a store that begins empty, one that was seeded, a copy; the hashes of the source as the copy last had it; a layer's two directories, and the hashes of what it lies over
OWN, SEEDED, COPY, BASE, UPPER, WORK, SEEN = "own", "seed-only", "copy", "base", "upper", "work", "seen"
_HASHES = (BASE, SEEN)
NOT_ONE = "-"  # on record for a path that has no one store: a layer, or a store for each session
LINKED = "connect: the store %s is a symbolic link, which asb never makes there: remove the link, and the next launch makes the store anew. Refusing to launch"
_ROLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}")


def role_name_ok(name: str) -> bool:
    """Is NAME a role's, in every locale: a letter or a digit of ASCII, then those, `.`, `_` and `-`, 200 characters at most?"""
    return _ROLE.fullmatch(name) is not None


def slug(project: str) -> str:
    """The name in the state directory of the PROJECT at a path: a long one is cut, and has a part of its digest."""
    plain = re.sub("[^A-Za-z0-9-]", "-", project)
    return plain if len(plain) <= 200 else "%s-%s" % (plain[:200], sha256_text(project)[:16])


def flat(path: str) -> str:
    """The name that what is kept for PATH has, one name of a file: a long one is cut, and has a part of its digest."""
    name = path.replace("/", "_").removeprefix("_")
    return name if len(name) <= 200 else "%s-%s" % (name[:200], sha256_text(path)[:16])


def flat_by_bytes(path: str) -> str:
    """The name that bash gave it where the locale is not UTF-8: 200 bytes and not 200 characters of it, which may end within one."""
    name = path.replace("/", "_").removeprefix("_").encode(ENC, ERRS)
    return name.decode(ENC, ERRS) if len(name) <= 200 else "%s-%s" % (name[:200].decode(ENC, ERRS), sha256_text(path)[:16])


@dataclasses.dataclass(frozen=True, slots=True)
class On:
    """What a role runs on, or ran on last: its ACCOUNT, "" for the base, None where the store does not say; the VERSION of its agent that asb
    installed, or ""."""

    account: str | None
    version: str


class Held(NamedTuple):
    """What a role's last launch had at a path: by its record, the CHANNEL and its MODE; the STORE of the longest of its paths at or above that one, "" for nothing, NOT_ONE for no one place; and the REST of the path, below it. No
    channel: no path of its record is there."""

    channel: str = ""
    mode: str = ""
    store: str = ""
    rest: str = ""


@dataclasses.dataclass(frozen=True, slots=True)
class Store:
    """That of ROLE, in the project SLUG, under PROFILE; at PATH."""

    path: str
    profile: str
    slug: str
    role: str

    @classmethod
    def of(cls, state: str, profile: str, slug: str, role: str) -> Store:
        """Where that is, in the state directory STATE; there or not."""
        return cls(os.path.join(state, profile, slug, role), profile, slug, role)

    def slot(self, whose: str, kind: str, path: str, scope: str = "", name: Callable[[str], str] = flat) -> str:
        """Where the role keeps a KIND of thing for PATH, there or not: WHOSE, a channel's by its name, or "" for a path that a line declares. By the SCOPE it is the role's, or one run's. Nothing else names such a place."""
        return "%s%s/%s/%s/%s%s" % (self.path, "/@run" if scope == "run-scoped" else "", whose or "@paths", kind, name(path), ".json" if kind in _HASHES else "")

    def _lines(self, record: str) -> list[str]:
        return files.read_if_regular(self.path + "/" + record, 1 << 16).decode(ENC, ERRS).split("\n")

    @property
    def project(self) -> str:
        """The project's path, or ""."""
        return self._lines("project")[0]

    @property
    def agent(self) -> tuple[str, str] | None:
        """Where the agent of its last launch was named, `line` or `dotfile:[SECTION]`, and the agent with its fixed arguments."""
        where, command = [*self._lines("agent"), ""][:2]
        return (where, command) if where and command else None

    def held(self, path: str) -> Held | None:
        """What it had at PATH. None: it was never launched, and so it has the user's own."""
        if not os.path.isfile(self.path + "/record.tsv"):
            return None
        rows = [x.split("\t") for x in self._lines("record.tsv")]  # CHANNEL, MODE, PATH and where it is
        channel, mode, at, place = max((r for r in rows if len(r) == 4 and r[2] and under(path, r[2])), key=lambda r: len(r[2]), default=("", "", "", ""))
        return Held(channel, mode, plain(place) if place.startswith("/") else place, path[len(at):] if at else "")

    def has(self, path: str, native: str) -> str:
        """Where that is which the role's last launch had at PATH; "": it had nothing there, or no one place, as an overlay. A role that was never launched has the user's own, at NATIVE."""
        h = self.held(path)
        return native if h is None else "" if h.store in ("", NOT_ONE) else h.store + h.rest

    @property
    def policy(self) -> dict[str, str]:
        """What the sandbox that runs was started under, by its keeper's record: each thing by its name."""
        return dict(x.split("\t")[:2] for x in self._lines("keeper/policy") if "\t" in x)

    def on(self, running: bool) -> On:
        """The policy of its keeper says it while one is RUNNING, and else the records of its last launch."""
        if running:
            said = self.policy
            of, _, account = said.get("account", "").partition("/")
            return self._on(self.profile if of == "-" else of, account, self.profile, said.get("version", ""))
        of, _, account = self._lines("account")[0].partition("\t")
        if not os.path.lexists(self.path + "/account"):  # an asb from before the record had the base alone
            of = self.profile
        by, _, version = self._lines("version")[0].partition("\t")
        return self._on(of, account, by, version)

    def _on(self, of: str, account: str, by: str, version: str) -> On:
        """ACCOUNT is one of the profile OF, and VERSION one of BY's: what is said of another, or is none, is not said."""
        return On(account if of == self.profile and (not account or account_name_ok(account)) else None,
                  version if by == self.profile and VERSION.fullmatch(version) else "")


def stores(state: str, profiles: Iterable[str], slug: str = "") -> Iterator[Store]:
    """Every role's under PROFILES, in the state directory STATE; with SLUG, those of that project."""
    for p in profiles:
        for s in [slug] if slug else files.listed(os.path.join(state, p)):
            for r in files.listed(os.path.join(state, p, s)) if s.startswith("-") else ():  # any other name is no project's
                if role_name_ok(r) and not files.not_own(state, os.path.join(p, s, r)):
                    yield Store.of(state, p, s, r)
