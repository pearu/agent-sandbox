"""WHAT `--check` SAYS OF A ROLE, one text, which the engine prints (#504, Stage 5a). In its order: the policy, what a launch of the role would go by, and a row for each channel and path of it; the source trees
that the role's conda environment wants and it cannot read; the file's lines that change nothing for it; what crosses between its session and another; where the role can act as the user; what the agent's state
directory has that nobody has a word for; and last what a launch binds, a row for each of its places, from what a launch itself would decide (launch/mounted.py).

EACH SECTION IS A TEXT, "" where there is nothing to say. NOTHING IS WORKED OUT HERE: a sentence of the policy says a value of what a launch goes by (launch/who.py, reach.py, given.py, told.py). A NAME IS SHOWN, NEVER SENT:
whoever may write in the agent's state directory or in a conda environment chooses the names there, so of a character in one that does not print, a tab and a line break among them, its bytes are shown."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
from collections.abc import Iterable, Iterator, Mapping
from typing import NamedTuple

from ..core import Refused, agent, conda, files, questions, tilde
from ..core.agent import BASE, LINE, Level
from ..core.connect import PROJECT, Lacks, Of, Outside, Store, filled, reading
from ..core.links import DIR
from ..core.module import Module
from ..core.policy import Entry, Header, Policy
from ..core.terminal import shown
from ..core.text import awk_fields, quote, realpath_s
from ..core.values import project_path, published, under
from .base import Account
from .environment import TOOLS
from .given import Channels, Given, idle, source_of, unshared
from .mounted import Looked
from .plan import COW, JOINS, At, What
from .reach import Reach
from .session import FILTERS, Asked, lets
from .told import MISSING, NO_PATH, Told, first_turn
from .who import Who


def _section(head: str, rows: Iterable[str]) -> str:
    """The HEAD and the ROWS under it, or "" with none."""
    found = ["  " + shown(x) for x in rows]
    return "\n".join(["", shown(head), *found, ""]) if found else ""


def unread(prefix: str, p: Policy | None, of: Of, each: Mapping[str, Given], invoked: str) -> str:
    """The source trees of the active conda environment, at PREFIX, "" for none, that the role cannot read, by what EACH path is given; its imports of them fail inside. With the line for `INVOKED --apply` that
    declares one, in the role's own section where the file P has sections for roles."""
    home = of.guard.home
    own = of.role != "default" and p is not None and any(isinstance(x, Header) and x.names_roles for x in p.lines)
    section = "[connect:%s]" % of.role if own else "[connect]"

    def row(path: str) -> str:
        line = reading(path, of)
        how = "its path cannot be written as a line of [connect]" if not line else "to declare it: %s --apply %s %s" % (invoked, quote(section), quote(line)) if shown(line) == line else "its name does not print here, and so no line to declare it is shown"
        return "%s -- its imports fail inside; %s" % (tilde(path, home), how)

    # what the role has under its own name; an `own` place is empty, and one from `outside:` shows another's files
    has = [of.project, *(k for k, g in each.items() if "/" in k and g.mode != "own" and not isinstance(g.source, Outside))]
    sources = conda.sources(prefix) if prefix and os.path.isdir(prefix + "/conda-meta") else []
    return _section("The conda env %s imports from source trees this role cannot read (editable installs):" % tilde(prefix, home), (row(s) for s in sources if not any(under(s, d) for d in has)))


def unclassified(p: Policy | None, of: Of) -> str:
    """What is in the agent's state directory and the profile has no word for (#82): no channel's path, `hide` or `visible` line, nor an account's file, or one of the project's file P. It is the native one,
    read-write, and every project's; so it is said, to be decided. Of an entry that is named only in part, what is."""
    return _section("Unclassified in %s  (no channel, hide or visible line: the native path, read-write, and every project's)" % tilde(of.contract.base.path, of.guard.home), _entries(p, of))


def _entries(p: Policy | None, of: Of) -> Iterator[str]:
    c, base = of.contract, of.contract.base.path
    names: list[str] = []
    with contextlib.suppress(OSError):
        names = sorted(os.listdir(base) if base else (), key=lambda n: (n[0] == ".", n))
    own = (w for e in (p.for_role(of.role).of_profile(c.name) if p and c.name in p.profiles else ()) if e.key == "hide" for w in awk_fields(e.value))
    known = [filled(x.path, of) for ch in c.channels for x in ch.paths] + [realpath_s(base, x) for x in (*c.hide, *c.visible, *c.accounts.files, *own)]
    for n in names:
        at = base + "/" + n
        parts = [k[len(at) + 1:] for k in known if k.startswith(at + "/")]
        if at in known:
            continue
        yield "%s/ -- only %s is classified" % (n, ", ".join(parts)) if parts else n + "/" * (os.path.isdir(at) and not os.path.islink(at))


# ---- the policy ----

class Seen(NamedTuple):
    """What it is said of: WHO runs, what the sandbox may REACH, what each place is GIVEN, what the role is TOLD, and what the profile's MODULE says; what names stand beside, OF; and the name asb was INVOKED by."""

    who: Who
    reach: Reach
    given: Channels
    told: Told
    module: Module
    of: Of
    invoked: str


def text(s: Seen, x: Looked, account: Account | None, environ: Mapping[str, str], verbose: bool, waits: bool) -> str:
    """All of it, of S and of X, the launch that the role would have on the ACCOUNT, None for the base; see `binds` for VERBOSE and WAITS."""
    p = s.who.policy
    return "".join((policy(s), unread(s.reach.conda.env, p, s.of, s.given.each, s.invoked), unheeded(s), crosses(s, verbose), acts(s, x, environ), unclassified(p, s.of), binds(x, s.given, s.of, account, verbose, waits)))


def policy(s: Seen) -> str:
    """The head; a line for each thing that holds; and the rows."""
    head = "Policy: profile %s, role %s (%s), preset %s" % (s.who.contract.name, s.of.role, s.who.where.removeprefix(".agent-sandbox "), s.given.preset.value)
    return _section(head, [*_who(s), *_reach(s), *_briefed(s), *_told(s), *s.module.notes(questions.Told(s.told.inbox, s.told.summary, s.told.context.path, s.told.asking.path)), *_rows(s)])


def _rows(s: Seen) -> Iterator[str]:
    """Each channel, in the profile's order; the project; each path, in the order in which it was first said."""
    each = s.given.each

    def row(key: str, g: Given, own: str) -> tuple[str, str, str, str]:
        return g.written if "/" in key else key, " ".join(filter(None, (g.mode, g.scope))), source_of(g, s.of.guard.home) or own, g.where or "default"

    table = [("channel or path", "mode", "source", "set by"), *(row(k, g, "native") for k, g in each.items() if "/" not in k and k != PROJECT), row(PROJECT, each[PROJECT], "the working tree"),
             *(row(k, g, "the same path") for k, g in each.items() if "/" in k)]
    return ("%-28s %-15s %-24s %s" % r for r in table)


def _who(s: Seen) -> Iterator[str]:
    """The roles that the file names; and the agent, its account and its levels, with the file's lines of [agent] for the role."""
    w, c, a, home = s.who, s.who.contract, s.who.account, s.of.guard.home
    globs = sorted({x.glob for x in w.policy.lines if isinstance(x, Header) and x.names_roles}) if w.policy else []
    if globs:
        yield "roles in this file: %s; see another with: %s --check --role NAME" % (", ".join(globs), s.invoked)
    if w.named.words:
        yield "agent: %s -- %s" % (" ".join(w.named.words), "named on the line, over any line below" if w.named.where == LINE else ".agent-sandbox %s wins" % w.named.where)
    if a.name and a.directory:
        yield "account: %s -- %s; its directory %s is the state directory; the base's other entries bound one by one, never its login" % (a.name, a.whence, tilde(a.directory, home))
    elif a.name:
        at = tilde("%s/%s/accounts/%s" % (s.of.guard.state, c.name, a.name), home)
        yield "account: %s -- %s; its directory %s is NOT USABLE (above), so a launch refuses: log it in with %s --agent %s --account %s --login" % (a.name, a.whence, at, s.invoked, c.name, a.name)
    elif a.whence:
        yield "account: the base (-, %s)" % a.whence
    if w.levels:
        yield from _level(s, "effort", w.levels.effort, "profile_effort_args", "before the agent's arguments")
    for e in w.policy.for_role(s.of.role).entries if w.policy else ():
        if e.section == "agent":
            yield "agent: %s %s = %s" % ("[agent]" if e.glob == "*" else "[agent:%s]" % e.glob, e.key, e.value)
    if w.levels:
        yield from _level(s, "auto-compact", w.levels.auto_compact, "profile_auto_compact_args", "in the briefing's settings", s.reach.briefing.value == "off")


def _level(s: Seen, what: str, x: Level, hook: str, given: str, off: bool = False) -> Iterator[str]:
    """X, a level of the session's, which the profile's HOOK gives, if its module says that it can. It is GIVEN by a way that may be OFF. One that is no value never comes here: the review stops at such a file."""
    name = s.who.contract.name
    if x.value == BASE:
        yield "%s: none, the agent's own (-, %s)" % (what, x.whence)
    elif x.value:
        how = ("NOT APPLIED: profile %s has no way to give its agent one (%s)" % (name, hook) if what not in s.module.levels
               else "NOT APPLIED: profile %s gives it %s, and the briefing is off" % (name, given) if off
               else "given by profile %s (%s) %s" % (name, hook, given))
        yield "%s: %s -- %s; %s" % (what, x.value, x.whence, how)


def _reach(s: Seen) -> Iterator[str]:
    """The GPUs, conda, and the network."""
    r, c, home = s.reach, s.reach.conda, s.of.guard.home
    if r.gpu.value == "off":
        yield "gpu: off -- no GPU device in the sandbox"
    else:
        yield "gpu: on -- %s" % (" ".join(r.nodes) or "none on this host")
        if r.devices.where:
            yield "gpu devices: %s -- %s" % (r.devices.value or "none", r.devices.where)
    if c.whose and c.whose.own:
        there = os.access(c.whose.tool + "/micromamba", os.X_OK)
        yield "conda: agent-sandbox's micromamba, root %s%s -- %s" % (tilde(c.whose.root, home), "" if there else " (NOT INSTALLED: a launch with conda refuses; run install.sh)", c.whose.why)
    elif c.whose:
        yield "conda: the host's %s (conda) -- %s" % ("at " + tilde(c.base or c.env, home) if c.base or c.env else "is not bound", c.whose.why)
    listed = r.net.value in ("proxy", "strict") and not r.public  # does the allowlist apply?
    if r.git == "refuse":
        yield "git transport: refused -- git over HTTPS to any host"
    if r.git == "fetch":
        yield "git transport: fetch only -- a push over HTTPS is refused"
    if r.public:
        yield "network: every public host -- the allowlist does not apply; localhost, the LAN and [deny] stay refused"
    if r.net.value == "strict":
        yield from ("network: agent port %s published at %s" % (p.rpartition(":")[2], published(p)) for p in r.agent_ports.each)
    if s.module.telemetry and listed:
        yield "network: the agent's own telemetry is refused and not reported to it (%d hosts)" % len(s.module.telemetry)
    for tool, host, off in TOOLS:
        if s.given.preset.value != "native":  # whose variables are the shell's
            yield "telemetry: %s's usage telemetry is off (%s, DO_NOT_TRACK=1)%s" % (tool, off, " and %s is refused; opt in with an [allow] line" % host if listed else "")
        elif listed:
            yield "telemetry: %s's %s is refused and not reported; under native its usage telemetry is not turned off (%s and DO_NOT_TRACK are your shell's)" % (tool, host, off.partition("=")[0])
    if r.retrieve_only:
        yield "network: retrieve-only -- GET and HEAD only (a GraphQL query, not a mutation; git's fetch where [net] git allows it, not a push), but to the profile's own hosts"


def _briefed(s: Seen) -> Iterator[str]:
    """The role's purpose file, and its addenda."""
    if b := s.given.briefed:
        yield "briefed from: %s" % b.written
        yield from ("then this project's addendum: %s (it extends the purpose file, and wins where they differ)" % written for _, written in b.addenda)


def _told(s: Seen) -> Iterator[str]:
    """What the role is started and watched with, and its permission rules."""
    t, off = s.told, s.reach.briefing.value == "off"
    if f := t.start:
        yield ("first turn at every start: the text of " + f.written if f.text
               else "first turn: none -- the text of %s goes with the briefing, which is off" % f.written if not f.why
               else "first turn at every start: the text of %s -- MISSING: a launch refuses" % f.written if f.why == MISSING
               else "first turn: refused -- " + ("[briefing] start %s %s" % (f.written, NO_PATH) if f.why == NO_PATH else f.why))
    for what, k, there in (("context", t.context, _levels(s)), ("asking", t.asking, ", there from when the role asks the user something in its pane to its next hook event after the answer")):
        if k.written:
            yield "%s file: %s" % (what, "none -- " + k.why if k.why else k.written + (" -- NOT WRITTEN: its agent's profile writes it from the briefing's hooks, and the briefing is off" if off else there))
    if s.reach.rules:
        rules = ", ".join("%s (%s)" % r for r in s.reach.rules)
        yield "permission rules: NOT passed -- they travel with the briefing, which is off: " + rules if off else "permission rules the agent gets without asking: " + rules
    view = s.who.policy.for_role(s.of.role) if s.who.policy else None
    watch, prompt = (e.value if (e := view.one("serve", key)) else "" for key in ("watch", "prompt")) if view else ("", "")
    if project_path(watch) and not prompt:
        yield "--serve: watch only -- the watcher on %s is enforced, the role is not served" % watch
    elif project_path(watch) and project_path(prompt):
        why = first_turn(s.of.project, prompt).why
        yield "--serve: a turn of its session per change to %s, told the text of %s%s" % (watch, prompt, " -- MISSING: --serve refuses" if why == MISSING else " -- --serve refuses: " + why if why else "")
    elif watch or prompt:
        yield "--serve: refused -- [serve] needs watch and prompt, paths in the project (watch = %s, prompt = %s)" % (watch or "none", prompt or "none")


def _levels(s: Seen) -> str:
    """The context file's, by what the file in force says."""
    x = agent.levels_of(s.of.role, s.who.policy)
    plan = "never" if x.context_plan.value == BASE else "at %s of the stop" % x.context_plan.value
    rescue = "never" if x.context_rescue.value == BASE else "at %s tokens left" % x.context_rescue.value
    return " (and %s.level); levels: plan %s (%s), rescue %s (%s)" % (s.told.context.written, plan, x.context_plan.whence, rescue, x.context_rescue.whence)


# ---- the lines that change nothing ----

def unheeded(s: Seen) -> str:
    """The file's lines that change nothing for the role: each is a mistake of who wrote it, and a launch says nothing of it. Of [connect] and [share-memory], launch/given.py says which."""
    p = s.who.policy
    rows = [*idle(p, s.of, s.given.preset.value), *unshared(s.given.each, s.of), *_twice(p)] if p else []
    return _section("Lines with no effect for role %s:" % s.of.role, rows)


def _twice(p: Policy) -> Iterator[str]:
    """Each line of [agent] that a later one of its section replaces, for whichever role, as `idle` has those of [connect]. One of another section replaces none: that is for other roles."""
    before: dict[tuple[str, str], str] = {}
    for e in p.lines:
        if isinstance(e, Entry) and e.section == "agent":
            if (e.glob, e.key) in before:
                yield "%s %s: set twice; the earlier '%s' never applies" % ("[agent]" if e.glob == "*" else "[agent:%s]" % e.glob, e.key, before[e.glob, e.key])
            before[e.glob, e.key] = "%s = %s" % (e.key, e.value)


# ---- what crosses between sessions ----

UNMEASURED = ""  # of a channel whose `reach` the profile does not say
_ARRIVES = ("context", "searched", "pointed", UNMEASURED, "never")  # the ways in which it does, what every session has first
_COMES = {"read-write": "%s, read live; this session's writes reach it", "read-only": "%s, read live", "copy-on-write": "%s, read live; a write stays in this role", "copy": "a copy of %s, refreshed at each launch",
          "seed-only": "seeded once from %s; this role's since"}  # by a channel's mode, from whose it is


class _Crosses(NamedTuple):
    """HOW it arrives, one of _ARRIVES; the NAME of the channel or the path; and WHAT is there."""

    how: str
    name: str
    what: str


def crosses(s: Seen, verbose: bool) -> str:
    """What another session left that reaches this one, and what this one writes that another can read: a row for each channel and path that is not the role's own, by how it arrives and then by its name. One that `never` does has
    a row with VERBOSE alone, and a table that has no other says that there is such a one. And the channels that are its own, in one sentence. The role's own policy, which asb itself adds, is no session's."""
    of, each = s.of, s.given.each
    channels = [(c, each[c.name]) for c in of.contract.channels if c.paths]
    paths = [(key, g) for key, g in each.items() if "/" in key and g.mode != "own" and not g.where.startswith("built in")]
    into = [*(_Crosses(c.reach[0], c.name, " -- ".join(filter(None, (_COMES[g.mode] % _whose(g, of, "yours"), c.reach[1])))) for c, g in channels if g.mode != "own"),
            *(_Crosses(_arrives(key, of), _named(key, g, of), "%s, %s" % (g.mode, _whose(g, of, tilde(g.source.path, of.guard.home) if isinstance(g.source, Outside) else "the same path"))) for key, g in paths)]
    out = [*(_Crosses(c.reach[0], c.name, "read-write: what this session writes there lands in yours, for every other session") for c, g in channels if g.mode == "read-write"),
           *(_Crosses(_arrives(key, of), _place_name(key, of), "read-write: this session's writes land there") for key, g in paths if g.mode == "read-write")]
    own = [c.name for c, g in channels if g.mode == "own"]
    return (_table("Reaches this session  (what another session left, and how it arrives: context = in every session; searched = found when the agent looks; pointed = when someone goes there)", into, verbose)
            + _table("Leaves this session  (what this session writes that another can read)", out, verbose)
            + ("\n%s\n" % shown("This role's own, reaching no other session: " + ", ".join(own)) if own else ""))


def _table(head: str, rows: Iterable[_Crosses], verbose: bool) -> str:
    rows = sorted(rows, key=lambda r: (_ARRIVES.index(r.how), r.name))
    found = [r for r in rows if verbose or r.how != "never"]
    return _section(head, ["%-10s %-26s %s" % (r.how or "--", r.name, r.what + ("" if r.how else " -- reach UNMEASURED: no study row yet")) for r in found] or ["nothing" + " but what never arrives (--verbose names it)" * bool(rows)])


def _whose(g: Given, of: Of, else_: str) -> str:
    """Whose G is, where it is another role's, and ELSE_ where it is not."""
    if not isinstance(g.source, Store):
        return else_
    here, role = g.source.project == of.project, g.source.role
    return "from sandbox:%s%s" % ("" if here else tilde(g.source.project, of.guard.home), "@" + role if here or role != "default" else "")


def _arrives(key: str, of: Of) -> str:
    """How what is at the path KEY does: as its channel's, the innermost that holds it; and one that no channel holds when someone goes there."""
    holds = [(len(at), c.reach[0]) for c in of.contract.channels for p in c.paths if under(key, at := filled(p.path, of))]
    return max(holds, key=lambda x: x[0])[1] if holds else "pointed"


def _named(key: str, g: Given, of: Of) -> str:
    """The path KEY; where it is a channel's own for the project that G's store is of, as that channel of that project."""
    if isinstance(g.source, Store):
        there = of._replace(project=g.source.project)
        with contextlib.suppress(Lacks, Refused):  # the profile has no name for that project, or fails at it, so no channel's path is that project's
            for c in of.contract.channels:
                if any("{slug}" in p.path and filled(p.path, there) == key for p in c.paths):
                    return "%s of %s" % (c.name, tilde(g.source.project, of.guard.home))
    return _place_name(key, of)


# ---- where the role can act as the user ----

TOKENS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN")  # gh's own names
_SECRETS = re.compile("TOKEN|KEY|SECRET|PASSWORD|CREDENTIAL")


def acts(s: Seen, x: Looked, environ: Mapping[str, str]) -> str:
    """Each service outside that the role can reach, with a credential for it that it has, by X, the launch that it would have (#226). The agent's own login is always there: it is the identity that a sandbox runs as."""
    others = dict.fromkeys(n for n in s.reach.forward if n not in TOKENS and _SECRETS.search(n))
    rows = [("your agent's API", "yes -- your login, the identity every sandbox runs as"), ("GitHub", _github(s, x, environ)), ("SSH", _ssh(s)), *((n, "forwarded from your shell when set: acts wherever its service is reachable") for n in others)]
    return _section("Can act as you at  (an outside service this role can reach, and a credential for it)", ("%-20s %s" % r for r in rows))


def _github(s: Seen, x: Looked, environ: Mapping[str, str]) -> str:
    """By the credentials that the role has: a login of gh's, and a token in a variable; by what the proxy lets through; and by what it lets it do."""
    r, mode = s.reach, s.reach.net.value
    login, lacks = _login(s, x)
    has = "; ".join([*([login] if login else []), *("%s, %s" % (n, "forwarded" if n in r.forward else "from your shell" if n in environ else "set by [env]") for n in TOKENS if x.variables.get(n))])
    if not has:
        return "no -- " + lacks
    listed = mode in FILTERS
    if mode == "none" or listed and not any(lets(h, Asked.of(r, ""), s.of.contract, environ) for h in ("github.com", "api.github.com")):
        return "no -- a credential (%s), but no GitHub host is reachable" % has
    said = "read only -- %s; retrieve-only refuses every write and GraphQL mutation" % has if listed and r.retrieve_only else "YES -- %s, writes included" % has
    git = r.git if listed else ""
    said += {"refuse": "; git transport refused", "fetch": "; git fetches but cannot push"}.get(git, "; git transport allowed")
    return said + (" (proxy mode: binds the tools that use the proxy; strict binds every tool)" if mode == "proxy" and (r.retrieve_only or git) else "")


def _login(s: Seen, x: Looked) -> tuple[str, str]:
    """Of gh's: where the role has one, in words, "" for none; and then why it has not. It is in what the role is given at the channel's path: its own store, once that is begun, or what is read there; and, of a copy or a layer, what the role itself left in it."""
    at = next((y for y in x.plan.each if y.asked.whose == "gh"), None)
    none = "no GitHub credential here (gh is this role's own; no GH_TOKEN forwarded)"
    if at is None:
        return "", none
    a, native = at.asked, s.given.preset.value == "native"
    kept = at.store if at.what in (What.STORE, What.LAYER) and not a.scope and os.path.isdir(at.store) else ""
    its = bool(kept) and a.mode in ("own", "seed-only")
    where = "" if its or a.mode == "own" else at.source
    if not (where and os.path.isfile(where + "/hosts.yml")) and kept and _left(kept, at.since):
        where, its = kept, True
    if where and os.path.isfile(where + "/hosts.yml"):
        named = "this role's own store" if its else a.another.written if a.another else tilde(where, s.of.guard.home)
        return "your gh login (%s), native" % named if native and not a.another else "a gh login (%s, %s)" % (named, a.mode), ""
    if a.mode == "own" or native:
        return "", none
    if its or a.another:
        return "", "gh is connected to %s, which is not logged in" % ("this role's own store, seeded once" if its else a.another.written if a.another else "")
    return "", "gh is connected but not logged in: run `gh auth login` on the host; %s" % ("a running role sees it at once" if at.what in (What.HOSTS, What.LAYER) or at.layer else "the next launch has it")


def _left(store: str, since: str) -> bool:
    """Is a login in the role's STORE that the next launch leaves there? A copy's is taken away again where it is the one that the source had, by the record SINCE."""
    if not os.path.isfile(store + "/hosts.yml"):
        return False
    had = None
    with contextlib.suppress(ValueError, AttributeError):  # none, or none that can be read, as the sync has it
        had = json.loads(files.read_if_regular(since)).get("hosts.yml") if since else None
    return had is None or had != hashlib.sha256(files.read_if_regular(store + "/hosts.yml")).hexdigest()


def _ssh(s: Seen) -> str:
    """[net] git and retrieve-only are lines for HTTPS: a host by ssh is open in full (#293)."""
    if s.reach.net.value == "none":
        return "no -- no network"
    hosts = ", ".join("%s (%s)" % (h, ", ".join(by)) for h, by in s.reach.ssh)
    return hosts + (" -- through the broker; plus any host a launch names with --ssh; [net] git and retrieve-only do not reach into them: a push over SSH to a remote on them is possible where the account allows") if hosts else (
        "only the hosts a launch names with --ssh, through the broker")


# ---- what a launch binds ----

def binds(x: Looked, c: Channels, of: Of, account: Account | None, verbose: bool, waits: bool = False) -> str:
    """A row for each place of X, the launch that the role would have by C, the outer ones first, with what it is given there, or the sentence by which the launch is refused or by which it asks about a link; then each refusal of no place that has a
    row; and what becomes of the launch. An ACCOUNT, None for the base. WAITS: a launch asks about the project's file first."""
    home = of.guard.home
    rows: list[str] = []
    said = {place: " ".join(e.messages) for place, e in x.refuses if place} | dict(x.asks)

    def row(at: str, name: str, mode: str, what: str) -> None:
        what = said.pop(at, what)
        rows.extend([name, "%-44s %-15s %s" % ("", mode, what)] if len(name) > 44 else ["%-44s %-15s %s" % (name, mode, what)])

    if base := of.contract.base.path:
        what = "the agent's base" if not account else "account %s: %s (its state directory)" % (account.name, tilde(account.directory, home)) if account.directory else "account %s: not usable, a launch refuses" % account.name
        if account and not account.directory:
            said.pop(base, "")
        row(base, tilde(base, home), "read-write", what)
    g = c.each[PROJECT]
    row(of.project, tilde(of.project, home), g.mode, "the project")
    for at in x.plan.each:
        refused = " ".join(at.why.messages) if at.why else ""
        row("" if refused else at.asked.at, _place_name(at.asked.at, of), "tmpfs" if at.what is What.BLANK else at.asked.mode, refused or _given(at, home, verbose) + _moved(x.moved.get(at.asked.at), home))
    in_a_row = {at.asked.at for at in x.plan.each if at.why}
    rows += dict.fromkeys([*(" ".join(e.messages) for place, e in x.refuses if place not in in_a_row and (not place or place in said)), *(what for place, what in x.asks if place in said)])
    end = ("a launch would be refused, by what is said above" if x.refuses else "a launch would ask about what is said above first, and is refused where nobody can answer" if x.asks or waits
           else "a launch would apply the above")
    return "%s\ncheck: %s\n" % (_section("Binds, outer first:", rows), end)


def _moved(to: str | None, home: str) -> str:
    """Of a place with a link on its way, whose mount is where that leads, TO; "" for none that is mounted, None for any other place."""
    return "" if to is None else "; through a symbolic link, at %s" % tilde(to, home) if to else "; not bound: a symbolic link on its way leads to nothing in the sandbox"


def _place_name(path: str, of: Of) -> str:
    """`./` inside the project, `~` for the home, and {slug} for the project's name in the agent's own state: as a line of the file has them."""
    if under(path, of.project):
        return "." + path[len(of.project):]
    slug = of.slug(of.project)
    return tilde(re.sub("/%s(?=/|$)" % re.escape(slug), "/{slug}", path) if slug else path, of.guard.home)


_WHOSE = {"": ("this role's", "this role"), "run-scoped": ("this run's", "this run"), JOINS: ("each session's", "that session")}  # of a store, by its scope; and who has what is written


def _given(at: At, home: str, verbose: bool) -> str:
    """What a launch gives there, a channel's path or a line's."""
    a = at.asked
    if at.what is What.BLANK:
        return "blanked every launch"
    if a.another:
        where = "%s: %s" % (a.another.written, {What.ELSEWHERE: "not bound: --preset native moves nothing", What.EMPTY: "an empty one, read-only: nothing there"}.get(at.what) or (
            tilde(at.source, home) if at.source else "nothing there; " + ("this role's own store stays" if at.store else "skipped")))
        return ("%s: %s" % (a.whose, where) if a.whose else "declared, " + where) + _scoped(at)
    if a.whose:
        return "%s: %s" % (a.whose, _of_native(at, home, verbose))
    return "declared%s%s" % (", outside:" + tilde(a.source, home) if a.source else "", {
        What.NOTHING: "; does not exist, so skipped until it does", What.ELSEWHERE: "; not bound: --preset native moves nothing"}.get(at.what, "; %s own" % _WHOSE[a.scope][0] if a.mode == "own" else _scoped(at)))


def _scoped(at: At) -> str:
    """What the mode's word alone does not say of a store: that it is not the role's, but one run's or a session's; and that it is a copy, where a layer was asked for."""
    a = at.asked
    copy = "; a copy (copy-on-write as copy)" if a.mode == COW and (at.what is What.STORE or at.what is What.EACH and not at.layer) else ""
    return copy + ("; %s own" % _WHOSE[a.scope][0] if a.scope and at.what in (What.STORE, What.LAYER, What.EACH) else "")


def _of_native(at: At, home: str, verbose: bool) -> str:
    """Of a channel, whose source is the user's own, `native`."""
    a, (whose, who) = at.asked, _WHOSE[at.asked.scope]
    if at.what is What.EMPTY:
        return "an empty one, read-only: native has nothing there"
    if at.what is What.ELSEWHERE:
        return "native, %s, where the agent has it: --preset native moves nothing" % tilde(at.source, home)
    if a.mode == "read-only":
        return "native, read-only"
    if a.mode == "read-write":
        return "native" + (", " + tilde(at.source, home) if a.source else "") + ("" if at.what is not What.NOTHING and at.there or a.kind == DIR and at.what is What.HOSTS else "; nothing is there yet")
    if at.layer:
        return "an overlay%s: %s, writes in %s" % (" for each session" if a.scope == JOINS else "", "native read through" if at.there or not a.source else "over an empty one, as native has nothing there", who)
    what = {"own": "%s own", "seed-only": "%s, seeded once from native", "copy": "%s copy of native", COW: "%s copy of native (copy-on-write as copy)"}[a.mode] % whose
    return what + (": " + tilde(at.store, home) if verbose and at.store and a.mode != COW else "")
