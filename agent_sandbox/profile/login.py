"""When an agent's login ends (core/logins.py), for the bash that says it, until Stage 5a.

The engine asks for the dates it says. The first answer of an invocation (dotfile/bridge.py)
has those it is going to ask for, so that they cost no start of Python of their own. Which login
a launch runs on is settled when its role is (_as_account_resolve): a guess that is wrong here
costs a start, never a wrong date, since the engine asks by the file and finds none."""

from __future__ import annotations

import os
import time
from collections.abc import Mapping

from ..core import accounts
from ..core.agent import RoleAgent
from ..core.contract import Contract
from ..core.logins import Login, ending, expiry


def said(x: Login | None) -> str:
    """X, for bash: `STATE DATE DAYS`, or "" for none."""
    return "%s %s %d" % x if x else ""


def of_launch(state: str, profile: str, a: RoleAgent, contracts: Mapping[str, Contract]) -> tuple[str, str, str] | None:
    """The FILE, the KEYPATH and the word of the login that a launch of the role A runs on. STATE: asb's state directory; PROFILE: the line's, ""
    for none; CONTRACTS: the installed profiles', by name. None: the profile says nothing of a date, or of a base."""
    word = (a.command.value.split() or [""])[0]
    c, account = contracts.get(profile or os.path.basename(word)), a.account.value.removeprefix("-")
    if c is None or c.account_expiry is None:
        return None
    file, keypath = c.account_expiry
    d = os.path.realpath(os.path.join(state, accounts.place(c.name, account))) if account else c.base
    path = os.path.join(d, file)
    return (path, keypath, said(ending(expiry(path, keypath), time.time()))) if d else None


def main(argv: list[str]) -> int:
    """`login-expiry FILE KEYPATH...`: a line for each pair, its word, empty where there is no
    date."""
    now = time.time()
    for path, keypath in zip(argv[::2], argv[1::2], strict=True):
        print(said(ending(expiry(path, keypath), now)))
    return 0
