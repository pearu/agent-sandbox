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
from ..core.agent import RoleAgent
from ..core.contract import Contract
from ..core.logins import Login, ending, expiry
from ..core.stores import stores


def said(x: Login | None) -> str:
    """X, for bash: `STATE DATE DAYS`, or "" for none."""
    return "%s %s %d" % x if x else ""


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
        ran_on = [(s.profile, s.on(False).account) for s in stores(state, contracts, core.path_slug(cwd)) if s.role == agents[0].role]
        logins = [(p, x) for p, x in ran_on if x is not None]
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
