"""`asb --list [WORD]` and `--list-all [WORD]` (#314): the roles whose session can be resumed, by project, the newest first. It reads the
state directory alone; it writes nothing and takes no lock."""

from __future__ import annotations

import dataclasses
import os
import stat
import time
from collections.abc import Mapping, Sequence

from .. import core
from ..core import files, keeper, logins, profiles
from ..core.contract import Contract
from ..core.stores import Store, stores
from ..core.terminal import printed
from . import transcripts

SHOWN = 5  # lines of a description


@dataclasses.dataclass(frozen=True, slots=True)
class Entry:
    """A role as it is listed: since when, and when it was last ACTIVE; its SUMMARY, "" for no conversation. FOUND: WORD is in it."""

    store: Store
    created: float
    active: float
    summary: str
    found: bool


def entry(s: Store, word: str) -> Entry:
    """That of S. FileNotFoundError: S has gone since it was found."""
    made = os.stat(s.path).st_mtime
    said = ""
    found, times = word in s.role.casefold(), []
    talks = transcripts.conversations(s.path)
    for _, f in talks:
        text = transcripts.text(f)
        times.append(transcripts.began(text))
        said = said or transcripts.summary(text)
        found = found or word in text.casefold()
    if said:
        own = files.read_if_regular(s.path + "/summary/line", 4096).decode(core.ENC, "replace").split("\n")[0]
        line = " ".join(own.split())
        found = found or word in (line or said).casefold()
        said = next(filter(None, (" ".join(printed(x).split()) for x in (line, said))), transcripts.NO_PROMPT)
    return Entry(s, min((t for t in times if t is not None), default=made), talks[0][0] if talks else made, said, found)


def state_of(s: Store, running: bool) -> str:
    n = keeper.joined(s.path) if running else 0
    return "running (%d joined)" % n if n else "running" if running else "stopped"


def runs_on(s: Store, running: bool, c: Contract, state: str, invoked: str) -> str:
    """The agent of S, its version and account; and its login, where that ends within 7 days, or has ended."""
    on = s.on(running)
    if on.account is None:
        return ""
    out = "%s%s, %s" % (c.name, on.version and " " + on.version, "account " + printed(on.account) if on.account else "base")
    login = logins.of(c, on.account, state)
    if login and login.state == "due":
        out += ", login due in %d day%s" % (login.left, "" if login.left == 1 else "s")
    elif login and login.state == "expired":
        out += ", login expired" + "".join(": " + x for x in [printed(logins.renewal(c, on.account, invoked))] if x)
    return out


def description(s: Store, every: bool) -> list[str]:
    """What --summarize wrote of S: its first lines, and its path where there are more; with EVERY project's, its path alone."""
    path = s.path + "/summary/description.md"
    if every:
        return ["description: " + printed(path)] if _regular(path) else []
    text = files.read_if_regular(path, 1 << 16).decode(core.ENC, "replace")
    lines = [x for x in (printed(x.replace("\t", " ")).rstrip() for x in text.splitlines()) if x.strip()]
    return lines[:SHOWN] + (["full description: " + printed(path)] if len(lines) > SHOWN else [])


def _regular(path: str) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _time(t: float) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
    except (ValueError, OverflowError, OSError):  # a file's time is a sandbox's to set, to one that no calendar has
        return "at no known time"


def main(argv: Sequence[str], environ: Mapping[str, str]) -> int:
    """`list PROFILES INVOKED SCRATCH HERE WORD`: the roles of the project HERE, or with "" of every one, with WORD in them. Both are
    projects' names in the state directory, by the engine, which makes the stores; SCRATCH, --login's own, holds no session of the user's."""
    directory, invoked, scratch, here, word = argv
    every, state = not here, core.state_dir(environ)
    verb = "%s --list%s: " % (invoked, "-all" if every else "")
    contracts = {n: profiles.contract_of(directory, n, environ) for n in profiles.names(directory)}
    found = [s for s in stores(state, contracts, here) if s.slug != scratch]
    if not found:
        print(verb + ("no role has stores (nothing under %s)" % state if every else "no role of this project has stores"))
        return 0
    projects: dict[str, list[Entry]] = {}
    for s in found:
        try:
            e = entry(s, word.casefold())
        except FileNotFoundError:
            continue
        if e.found:
            projects.setdefault(s.slug, []).append(e)
    if not projects:
        print("%sno role of %s mentions '%s'" % (verb, "any project" if every else "this project", word))
        return 0
    bold, cyan, plain = ("\033[1m", "\033[36m", "\033[0m") if os.isatty(1) and not environ.get("NO_COLOR") else ("", "", "")
    needs: dict[str, set[str]] = {}  # the agent that a line which resumes a role has to name, or "", and the roles
    for slug, roles in sorted(projects.items(), key=lambda x: (-max(e.active for e in x[1]), x[0])):
        paths = (printed(of(e.store)) for of in (lambda s: s.project, lambda s: transcripts.project(s.path)) for e in roles)  # each record first
        print(bold + (next(filter(None, paths), "") or slug + "  (the path is not recorded; this is the store's slug)") + plain)
        rows = []
        for e in sorted(roles, key=lambda e: (-e.active, e.store.role, e.store.profile)):
            s, running = e.store, keeper.live(e.store.path) is not None
            where, agent = s.agent or ("line", s.profile)
            needs.setdefault(printed(agent) if where == "line" else "", set()).add(s.role)
            rows.append((e, state_of(s, running), runs_on(s, running, contracts[s.profile], state, invoked)))
        names, states = max(len(e.store.role) for e, *_ in rows), max(len(x) for _, x, _ in rows)
        for e, now, on in rows:
            s = e.store
            print("  %s%s%s%s   %s   created %s   active %s%s" % (cyan, s.role, plain, " " * (names - len(s.role)), now.ljust(states),
                                                                  _time(e.created), _time(e.active), on and "   " + on))
            for x in (e.summary or "no conversation", *description(s, every)):
                print("    " + x)
    one = next(iter(needs)) if len(needs) == 1 else ""
    print("To resume: %s%s --role ROLE%s --resume" % ("cd PROJECT_DIR && " if every else "", invoked, one and " --agent " + one))
    for agent in sorted(filter(None, needs)) if len(needs) > 1 else ():
        print("  add --agent %s for: %s" % (agent, ", ".join(sorted(needs[agent]))))
    return 0
