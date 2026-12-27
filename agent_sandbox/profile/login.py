"""When an agent's login ends (core/logins.py), for the bash that says it, until Stage 5a.

The engine asks for the dates it says. The first answer of an invocation (dotfile/bridge.py)
has those it is going to ask for, so that they cost no start of Python of their own. Which login
a launch runs on is settled when its role is (_as_account_resolve): a guess that is wrong here
costs a start, never a wrong date, since the engine asks by the file and finds none."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator, Mapping, Sequence

from .. import core
from ..core import policy
from ..core.agent import RoleAgent
from ..core.contract import Contract
from ..core.logins import Login, ending, expiry


def said(x: Login | None) -> str:
    """X, for bash: `STATE DATE DAYS`, or "" for none."""
    return "%s %s %d" % x if x else ""


def _of_the_stores(state: str, profile: str, only: str, role: str = "") -> Iterator[str]:
    """The accounts that the records of PROFILE's role stores name, "" for the base, each
    once; ONLY, the slug of one project ("": every one), and ROLE, of one role there."""
    seen = set()
    try:
        projects = [only] if only else [x for x in os.listdir(os.path.join(state, profile)) if x.startswith("-")]
        stores = [os.path.join(state, profile, p, r) for p in projects for r in os.listdir(os.path.join(state, profile, p)) if role in ("", r)]
    except OSError:
        return
    for sb in sorted(stores):
        record = os.path.join(sb, "account")
        of, account = profile, ""  # a store from before the record is on the base
        if os.path.lexists(record):
            try:
                with open(record, encoding=core.ENC, errors=core.ERRS) as fh:
                    of, _, account = fh.readline().rstrip("\n").partition("\t")
            except OSError:
                continue
        if of == profile and account not in seen and (not account or policy.account_name_ok(account)):
            seen.add(account)
            yield account


def first(whose: str, state: str, cwd: str, profile: str, agents: Sequence[RoleAgent],
          contracts: Mapping[str, Contract]) -> Iterator[tuple[str, str, str]]:
    """(FILE, KEYPATH, its word) of each login that an invocation will ask the date of, by
    WHOSE they are (dotfile/asked.py). STATE: asb's state directory; PROFILE: the
    line's, "" for none; AGENTS: the launch's role's; CONTRACTS: the installed profiles', by
    name."""
    if whose == "launch":
        a = agents[0]
        word = (a.command.value.split() or [""])[0]
        logins = [(profile or os.path.basename(word), a.account.value.removeprefix("-"))]
    elif whose == "status":
        logins = [(p, x) for p in contracts for x in _of_the_stores(state, p, core.path_slug(cwd), agents[0].role)]
    elif whose in ("here", "all"):
        only = core.path_slug(cwd) if whose == "here" else ""
        logins = [(p, x) for p in contracts for x in _of_the_stores(state, p, only)]
    else:
        return
    now = time.time()
    for profile, account in logins:
        c = contracts.get(profile)
        if c is None or c.account_expiry is None:
            continue
        file, keypath = c.account_expiry
        d = os.path.join(state, profile, "accounts", account) if account else c.base
        if d:
            path = os.path.join(os.path.realpath(d) if account and whose == "launch" else d, file)
            yield path, keypath, said(ending(expiry(path, keypath), now))


def main(argv: list[str]) -> int:
    """`login-expiry FILE KEYPATH...`: a line for each pair, its word, empty where there is no
    date."""
    now = time.time()
    for path, keypath in zip(argv[::2], argv[1::2], strict=True):
        print(said(ending(expiry(path, keypath), now)))
    return 0
