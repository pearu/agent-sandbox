"""When an agent's login expires (#355): the date the briefing, --status and --list give, from
the login's own file. The profile's dot-file says where it is ([agent] account-expiry = FILE
KEYPATH), and whose: the base's, the agent's state directory, or an account's, which has a
directory of its own in its place.

THE FILE IS THE LOGIN: of all it holds, only the number at KEYPATH ever leaves here. Nothing
else of it is printed, logged or kept.

The engine asks for the dates it says. The first answer of an invocation (__main__.py's
`dotfile`) has those it is going to ask for, so that they cost no start of Python of their own:
`launch`, the one login of the launch's role; `list`, those the stores' records name. Which one
a launch runs on is the engine's to say (_as_account_resolve): a guess that is wrong here costs
a start, never a wrong date, since the engine asks by the file and finds none."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from .. import core
from ..core import policy
from ..core.policy import Policy


class Asked(NamedTuple):
    """What an invocation will ask the dates of: WHOSE, `launch`, `here` or `all` (--list's
    and --list-all's), or "" for none; and of a launch, what its line says: the ROLE, the
    PROFILE and the ACCOUNT, "" for each that it does not name."""

    whose: str
    role: str
    profile: str
    account: str


class Where(NamedTuple):
    """Where a profile's logins are: its BASE ("" for none), and FILE and KEYPATH in it."""

    base: str
    file: str
    keypath: str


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


def where(own: Policy, home: str, environ: Mapping[str, str]) -> Where | None:
    """What the profile's own file OWN says of its logins; None when it does not."""
    says = {e.key: e.value for e in own.everyone().of_profile("agent")}
    words = says.get("account-expiry", "").split()
    if len(words) != 2:
        return None
    base = environ.get(says.get("base-env", ""), "") or says.get("base", "")
    if base == "~" or base.startswith("~/"):
        base = home + base[1:]
    return Where(os.path.normpath(base) if base.startswith("/") else "", words[0], words[1])


def _of_a_launch(asked: Asked, project: Policy | None) -> tuple[str, str]:
    """(PROFILE, ACCOUNT) of the launch ASKED, by its line, then by the PROJECT's file."""
    role, profile, account = asked.role, asked.profile, asked.account
    if project is not None:
        if not role and (e := project.for_role("").one("sandbox", "role")) is not None:
            role = e.value
        view = project.for_role(role or "default")
        if not profile and (e := view.one("agent", "command")) is not None:
            profile = os.path.basename((e.value.split() or [""])[0])
        if not account and (e := view.one("agent", "account")) is not None:
            account = e.value
    return profile, "" if account == "-" else account


def _of_the_stores(state: str, profile: str, only: str) -> Iterator[str]:
    """The accounts that the records of PROFILE's role stores name, "" for the base, each
    once; ONLY, the slug of one project ("": every one)."""
    seen = set()
    try:
        projects = [only] if only else [x for x in os.listdir(os.path.join(state, profile)) if x.startswith("-")]
        stores = [os.path.join(state, profile, p, r) for p in projects for r in os.listdir(os.path.join(state, profile, p))]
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


def first(asked: Asked, state: str, home: str, cwd: str, environ: Mapping[str, str],
          project: Policy | None, own: Mapping[str, Policy]) -> Iterator[tuple[str, str, str]]:
    """(FILE, KEYPATH, date) of each login the invocation ASKED will ask the date of. STATE:
    asb's state directory; PROJECT: what the project's file says (None: none, or refused);
    OWN: what each profile's own file says."""
    if asked.whose == "launch":
        profile, account = _of_a_launch(asked, project)
        logins = [(profile, account)]
    elif asked.whose:
        only = core.path_slug(cwd) if asked.whose == "here" else ""
        logins = [(p, a) for p in own for a in _of_the_stores(state, p, only)]
    else:
        return
    for profile, account in logins:
        w = where(own[profile], home, environ) if profile in own else None
        if w is None:
            continue
        d = os.path.join(state, profile, "accounts", account) if account else w.base
        if d:
            path = os.path.join(os.path.realpath(d) if account and asked.whose == "launch" else d, w.file)
            yield path, w.keypath, expiry(path, w.keypath)


def main(argv: list[str]) -> int:
    """`login-expiry FILE KEYPATH...`: a line for each pair, empty where there is no date."""
    for path, keypath in zip(argv[::2], argv[1::2], strict=True):
        print(expiry(path, keypath))
    return 0
