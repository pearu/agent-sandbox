"""When an agent's login ends (#355): the date that the briefing, --status and --list give, from the login's own file. The
profile's dot-file says where it is ([agent] account-expiry = FILE KEYPATH), and whose: the base's, the agent's state directory,
or an account's, which has a directory of its own in its place.

THE FILE IS THE LOGIN: of all it holds, only the number at KEYPATH ever leaves here. Nothing
else of it is printed, logged or kept."""

from __future__ import annotations

import json
import os
import time
from typing import NamedTuple

from . import accounts, files
from .contract import Contract


class Login(NamedTuple):
    """One whose end is known: its STATE, `valid`, `due` (within 7 days, D13) or `expired`; the DAY it ends, here; and the days LEFT, rounded up."""

    state: str
    day: str
    left: int


def expiry(path: str, keypath: str) -> int | None:
    """The number PATH holds at the dot-separated KEYPATH, as an integer; None when the file is
    missing, is not a regular file (a link is not followed, a FIFO not waited on), is not
    JSON, or has no number there."""
    try:
        node = json.loads(files.read_if_regular(path, 1 << 20))
    except (ValueError, RecursionError):
        return None
    for key in keypath.split("."):
        node = node.get(key) if isinstance(node, dict) else None
    # node is now the value at KEYPATH alone; it is given only when it is a number
    return int(node) if isinstance(node, (int, float)) and not isinstance(node, bool) and 0 <= node < 10**15 else None


def ending(ms: int | None, now: float) -> Login | None:
    """The login whose end is MS (expiry's), at NOW; None where MS is: nothing is said of what is not known."""
    if ms is None:
        return None
    s = ms // 1000
    left = s - int(now)
    state = "expired" if left <= 0 else "due" if left <= 7 * 86400 else "valid"
    return Login(state, time.strftime("%Y-%m-%d", time.localtime(s)), max(0, (left + 86399) // 86400))


def of(c: Contract, account: str, state: str) -> Login | None:
    """That of the ACCOUNT of C's agent, "" for its base, now."""
    d = os.path.join(state, accounts.place(c.name, account)) if account else c.base
    if not d or c.account_expiry is None:
        return None
    file, keypath = c.account_expiry
    return ending(expiry(os.path.join(d, file), keypath), time.time())


def renewal(c: Contract, account: str, invoked: str) -> str:
    """What renews it; "" for a base of which the profile does not say."""
    if account:
        return "%s --agent %s --account %s --login" % (invoked, c.name, account)
    return "run " + c.login_renew if c.login_renew else ""
