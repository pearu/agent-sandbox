"""When an agent's login expires (#355): the date the briefing, --status and --list give, from
the login's own file. The profile's dot-file says where it is ([agent] account-expiry = FILE
KEYPATH), and whose: the base's, the agent's state directory, or an account's, which has a
directory of its own in its place.

THE FILE IS THE LOGIN: of all it holds, only the number at KEYPATH ever leaves here. Nothing
else of it is printed, logged or kept.

The engine asks for the dates it says. The first answer of an invocation (dotfile/bridge.py)
has those it is going to ask for, so that they cost no start of Python of their own. Which login
a launch runs on is settled when its role is (_as_account_resolve): a guess that is wrong here
costs a start, never a wrong date, since the engine asks by the file and finds none."""

from __future__ import annotations

import json
import os
import stat
import time
from collections.abc import Iterator, Mapping, Sequence

from .. import core
from ..core import policy
from ..core.agent import RoleAgent
from ..core.contract import Contract


def expiry(path: str, keypath: str) -> str:
    """The number PATH holds at the dot-separated KEYPATH, as an integer; "" when the file is
    missing, is not a regular file (a link is not followed, a FIFO not waited on), is not
    JSON, or has no number there."""
    node = None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as fh:
            if stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                node = json.loads(fh.read(1 << 20))
    except (OSError, ValueError, RecursionError):
        node = None
    for key in keypath.split("."):
        node = node.get(key) if isinstance(node, dict) else None
    # node is now the value at KEYPATH alone; it is given only when it is a number
    if isinstance(node, (int, float)) and not isinstance(node, bool) and 0 <= node < 10**15:
        return str(int(node))
    return ""


def due(ms: str, now: float) -> str:
    """The word of a login whose expiry is MS (expiry's), at NOW: `STATE DATE DAYS`, STATE `valid`,
    `due` (within 7 days, D13) or `expired`, DATE the day it ends, here, and DAYS those left,
    rounded up; "" where MS is: nothing is said of what is not known."""
    if not ms:
        return ""
    s = int(ms) // 1000
    left = s - int(now)
    state = "expired" if left <= 0 else "due" if left <= 7 * 86400 else "valid"
    return "%s %s %d" % (state, time.strftime("%Y-%m-%d", time.localtime(s)), max(0, (left + 86399) // 86400))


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
    """(FILE, KEYPATH, due's word) of each login that an invocation will ask the date of, by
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
            yield path, keypath, due(expiry(path, keypath), now)


def main(argv: list[str]) -> int:
    """`login-expiry FILE KEYPATH...`: a line for each pair, due's word, empty where there is no
    date."""
    now = time.time()
    for path, keypath in zip(argv[::2], argv[1::2], strict=True):
        print(due(expiry(path, keypath), now))
    return 0
