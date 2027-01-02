"""WHO RUNS, for a line of asb (#504, Stage 5a): the role's agent and its arguments, its profile, its binary, its account and its levels; or why the line is refused.

`who_runs` is the order in which a user meets it. What the line alone says is judged first: a word that names no profile asks nothing. Then the review of the project's file, if one is
due. Then what the role's agent is by the line and the file in force; what runs, and whether the line goes by its keeper's file; the gate; the levels and the account.

WHAT A LINE NEEDS, AND NO MORE. One that runs nothing, --status, --shutdown, --delete, --reset and --check, asks for no binary. A verb of the agent's own (`verbs` in its profile's file)
joins what runs: it has no account and no level. An account's directory is wanted by a start alone, and only the engine's keeper knows that it is one: `Account.wrong` is said there.

It reads nothing of the project's: the file is file.Live.

FIVE SHAPES ARE THE SEAM'S, and no clause's; each goes with the bash that it is for. `Review`, as the links' questions are the engine's to ask (Stage 5a, the links). `Host.one_of`, as --check runs the
engine again for each profile (Stage 5a, the connections and the network). `Who.before` and `after`, two halves of the agent's arguments, as the typed ones do not travel; and the sentence for a level
that a profile has no hook for (names.py), as only its script can tell (Stage 5a, the hooks). `Account.wrong`, as only the keeper's phase knows that a start is cold (Stage 6)."""

from __future__ import annotations

import dataclasses
import os
import re
from collections.abc import Mapping
from typing import NamedTuple

from ..core import Refused, accounts, agent, keeper, profiles
from ..core.agent import LINE, Levels, Named
from ..core.contract import Contract
from ..core.line import LAUNCH, Line
from ..core.policy import Policy
from ..core.runnable import runnable
from ..core.stores import Store, stores
from ..core.which import EVERY_ROLE, Agent, NotInstalled, binary
from . import file
from .file import Ends, Live

LOOKS = ("--status", "--shutdown")  # at what runs, or stop it: they go on where another line is refused
RUNS_NOTHING = (*LOOKS, "--delete", "--reset", "--check")
OF_THE_ROLE = (LAUNCH, "--serve", "--summarize")  # which run the role's agent, and so ask first about the file that may name it


class Host(NamedTuple):
    """What a line is judged beside: the PROFILES' directory; asb's own file, the ENGINE, and the name it was INVOKED by; the STATE directory, and the PROJECT's name in it; the user's
    ENVIRONment; is there a TERMINAL to ask at; may one be asked there whether to INSTALL an agent, as on the host, and for no turn that asb started of itself; and is this --check's own call for
    ONE_OF several profiles?"""

    profiles: str
    engine: str
    invoked: str
    state: str
    project: str
    environ: Mapping[str, str]
    terminal: bool = False
    installs: bool = False
    one_of: bool = False


class Review(NamedTuple):
    """The review of the project's file comes first; and then the line is judged anew."""


class Account(NamedTuple):
    """NAME, "" for the base, and WHENCE, for a sentence; its DIRECTORY, or why it can be none's: WRONG."""

    name: str = ""
    whence: str = ""
    directory: str = ""
    wrong: str = ""


@dataclasses.dataclass(frozen=True, slots=True)
class Who:
    """The profile's CONTRACT; what NAMED the agent, its first word, where anything did; the arguments that stand BEFORE and AFTER those typed on the line; its BINARY, None where the line runs
    none, or where it is not installed: its offer, which is made to no role that runs, is the engine's act; the agent's own VERB that is run, "" for a session, and does it only LOOK. Then the
    ROLE and WHERE it was said; does the line go by the running KEEPER's file; what that one says, or the project's, the POLICY; the ACCOUNT; the LEVELS, by the live file: of the context's two, a
    line goes by POLICY's, and not by these. WHOSE agent it is, for a sentence, is which.binary's word. And what is SAID, that ends nothing: of the profile's file, whose faults are said each time, as
    it is not reviewed, and of the line."""

    contract: Contract
    named: Named = Named()
    whose: str = ""
    before: tuple[str, ...] = ()
    after: tuple[str, ...] = ()
    binary: Agent | None = None
    verb: str = ""
    looks: bool = False
    role: str = ""
    where: str = ""
    keeper: bool = False
    policy: Policy | None = None
    account: Account = Account()
    levels: Levels | None = None
    said: tuple[str, ...] = ()

    @property
    def of_session(self) -> Levels:
        """The levels that its session goes by, each of the file that it is of."""
        of_role = agent.levels_of(self.role or "default", self.policy)
        return of_role._replace(effort=self.levels.effort, auto_compact=self.levels.auto_compact) if self.levels else of_role


class Check(NamedTuple):
    """--check of each of these PROFILES, by its own line; and what is SAID of those that are passed over. Or of none, where the project's file is why a launch would be refused: it is shown,
    then that is SAID, and the line ENDS with a status."""

    profiles: tuple[str, ...]
    said: tuple[str, ...]
    ends: int = 0


def who_runs(x: Line, live: Live, h: Host, reviewed: bool = False) -> Who | Review | Ends | Check:
    """For the line X, by LIVE, the project's file. REVIEWED: the review was asked for already. Refused: why nothing runs."""
    who = _of_the_line(x, h)
    due = live.to_review and h.terminal and not reviewed
    no_sandbox = x.last("--preset") == "none"
    if due and x.verb not in LOOKS and (who is None or not (who.verb or no_sandbox)):
        return Review()
    formed = next((f for f in x.forms if f.glob), None)
    if not live.role.name and formed:
        raise Refused(2, "%s %s: %s, so it cannot say which role is meant: name it with --role" % (formed.flag, formed.text, live.names_no_role))
    if who is None:
        found = _of_the_role(x, live, h)
        if isinstance(found, Check):
            return found
        who = found
    if no_sandbox:
        who = dataclasses.replace(who, role=live.role.name or "default", where=live.role.where)
        return _with_no_sandbox(x, who, live.policy)
    joins = x.verb in LOOKS or who.verb != ""
    what_runs = _what_runs(x, who, live, h, joins)
    if isinstance(what_runs, Ends):
        return what_runs
    who = what_runs
    if not who.keeper:
        if joins and live.not_needed:
            who = _says(who, live.not_needed)
        elif live.refusal and x.verb != "--check":  # whose review says it
            raise Refused(1, live.refusal)
        if live.no_role:
            if x.verb == "--check":
                return Check((), (live.no_role,), 1)
            raise Refused(1, live.no_role)
    who = dataclasses.replace(who, policy=_goes_by(who, live, h, joins))
    if x.verb == LAUNCH and not who.verb or x.verb == "--check":
        who = dataclasses.replace(who, levels=_levels(x, who.role, live.policy))
    return dataclasses.replace(who, account=_account(x, who, None if who.keeper else live.policy, h))


# ---- the agent, and its profile ----

def _of_the_line(x: Line, h: Host) -> Who | None:
    """By the line's command, or by its --profile alone; None: the role's agent is meant."""
    profile = x.last("--profile")
    if x.command and x.verb != "--exec":
        word = x.command[0]
        return _who(x, h, profile or _profile_of(word, h), Named((word,), LINE), typed=x.command[1:])
    if profile and not x.has("--agent") and not h.one_of:
        return _who(x, h, profile)
    if x.verb == "--exec":
        raise Refused(2, "--exec needs the profile whose sandbox it runs in: %s --profile NAME --exec %s" % (h.invoked, x.command[0]), _available(h))
    return None


def _of_the_role(x: Line, live: Live, h: Host) -> Who | Check:
    """By --agent's forms and the file in force."""
    role, profile = live.role.name, x.last("--profile")
    named = agent.agent_of(role or "default", x.forms, live.policy)
    whose = EVERY_ROLE if role in ("", "default") and not x.has("--role") else role
    if named.words:
        if x.verb == "--check" and named.where != LINE and not profile and profiles.named(h.profiles, named.words[0]) is None:
            return _to_check(x, h, named)  # the file may be another host's
        if x.verb == "--check" and named.where != LINE:
            try:
                return _who(x, h, profile or _profile_of(named.words[0], h), named, whose)
            except Refused as e:
                return Check((), e.messages, e.status)
        return _who(x, h, profile or _profile_of(named.words[0], h), named, whose, before=named.words[1:] if x.verb in OF_THE_ROLE else ())
    if profile:
        return _who(x, h, profile)
    if x.verb == "--check":
        return _to_check(x, h, named)
    if x.verb in (LAUNCH, "--serve"):
        raise Refused(2, *_no_agent(role or "default", live, h))
    return _who(x, h, _running(x, live, h) if x.verb in LOOKS else _default(x, h))


def _profile_of(word: str, h: Host) -> str:
    name = profiles.named(h.profiles, word)
    if name is None:
        raise Refused(2, "'%s' names no profile. Say which one runs it: %s --profile NAME %s" % (word, h.invoked, word), _available(h))
    return name


def _available(h: Host) -> str:
    return "profiles available in %s: %s" % (h.profiles, " ".join(profiles.names(h.profiles)) or "(none)")


def _no_agent(role: str, live: Live, h: Host) -> list[str]:
    """Why a launch of ROLE has none, and how to name one."""
    example = runnable(h.profiles, h.engine, h.environ).default or "AGENT"
    out = ["no agent for role '%s'. Name it on the line, %s --agent AGENT, or a command: %s [ENGINE FLAGS] CMD [AGENT ARGS] (e.g. %s claude); or in .agent-sandbox, [agent:%s] command = AGENT, "
           "or for every role: %s --apply '[agent]' 'command = %s'" % (role, h.invoked, h.invoked, h.invoked, role, h.invoked, example)]
    if live.there and live.content is None:
        if any(s.role == role and os.path.isfile(s.path + "/keeper/dotfile.copy") and keeper.live(s.path) for s in stores(h.state, profiles.names(h.profiles), h.project)):
            out.append("role %s is running; .agent-sandbox changed since you approved it: re-approve with %s --trust, or type the command" % (role, h.invoked))
        else:
            out.append(".agent-sandbox is not approved, so it was not read: %s --trust" % h.invoked)
    return [*out, _available(h)]


def _default(x: Line, h: Host) -> str:
    """The default agent's profile, for a verb with no agent."""
    r, verb = runnable(h.profiles, h.engine, h.environ), " ".join(filter(None, (x.verb, x.last("--reset"))))
    name = r.looked_at if x.verb in LOOKS else r.default
    if not name:
        raise Refused(2, "%s acts on one profile's stores, and %s" % (verb, r.none_because("%s %s" % (h.invoked, verb))), _available(h))
    return name


def _running(x: Line, live: Live, h: Host) -> str:
    """The profile under which the role that is meant runs, for a line that looks at it, or stops it, and names no agent; the default agent's, where it runs under none."""
    role = live.role.name
    runs = [s for s in stores(h.state, profiles.names(h.profiles), h.project) if (s.role == role if role else True) and keeper.live(s.path)]
    if len({s.profile for s in runs}) > 1:
        raise Refused(1, "nothing says which agent is meant, and %d are running (%s): name one, %s %s --profile NAME" % (len(runs), " ".join("%s under %s" % (s.role, s.profile) for s in runs), h.invoked, x.verb))
    return runs[0].profile if runs else _default(x, h)


def _to_check(x: Line, h: Host, named: Named) -> Who | Check:
    """Each profile whose agent asb can run."""
    r = runnable(h.profiles, h.engine, h.environ)
    said = ""
    if r.can and r.broken:
        said = "--check: skipped " + r.found_broken
    elif not r.can:
        skipped = "; ".join(filter(None, (" ".join(r.others) + ", whose command is not on PATH" if r.others else "", r.found_broken)))
        said = "--check: no policy or mount plan shown: " + (
            "skipped %s; check one anyway: %s --check AGENT or --profile NAME" % (skipped, h.invoked) if skipped else
            "no profile installed is picked by its command; check one: %s --check --profile NAME" % h.invoked)
    if len(r.can) != 1:
        return Check(r.can, (said,) if said else ())
    who = _who(x, h, r.can[0], named)
    return _says(who, said) if said else who


_NAME = re.compile("[a-z][a-z0-9_-]*")
NOBODY = Named()


def _who(x: Line, h: Host, profile: str, named: Named = NOBODY, whose: str = "", before: tuple[str, ...] = (), typed: tuple[str, ...] = ()) -> Who:
    """The agent that is NAMED, or else the one of PROFILE's own command, under PROFILE. WHOSE, for a refusal: which.binary's. Its arguments: BEFORE and TYPED."""
    if not _NAME.fullmatch(profile):
        raise Refused(2, "bad profile name '%s'" % profile)
    if profile == "agent":
        raise Refused(2, "the profile name 'agent' is reserved: a project's [agent] section names a role's agent, and would be read as this profile's section. Rename %s/agent" % h.profiles)
    if profiles.named(h.profiles, profile) is None:
        raise Refused(2, "no profile '%s' (%s/%s/profile.sh not found). %s" % (profile, h.profiles, profile, _available(h).replace("profiles available in %s" % h.profiles, "Available")))
    c = profiles.contract_of(h.profiles, profile, h.environ)
    if c.refused and x.verb not in LOOKS:
        raise Refused(1, c.refused)
    if x.has("--resume") and not c.resume:
        raise Refused(2, "--resume: profile '%s' says nothing of how to resume a session ([agent] resume)" % profile)
    first = [*before, *typed][:1]
    verb = first[0] if first and first[0] in c.verbs else ""
    if verb and x.verb == "--serve":
        raise Refused(2, "--serve runs the agent's session; '%s' is a verb, not a session" % verb)
    who = Who(c, named, whose, before, c.resume if x.has("--resume") else (), verb=verb, looks=verb in c.observes, said=(*c.said, *filter(None, (c.refused,))))
    if x.verb not in RUNS_NOTHING:
        try:
            who = dataclasses.replace(who, binary=binary(named.words[0] if named.words else c.command, c, whose, h.engine, h.invoked, h.environ))
        except NotInstalled as e:
            if not (e.absent and h.installs and x.verb == LAUNCH and not verb):  # which is offered it, once nothing else refuses
                raise
    if verb and x.has("--resume"):
        raise Refused(2, "--resume resumes the agent's last session at a launch; it is not combined with the verb '%s'" % verb)
    return who


def _says(who: Who, text: str) -> Who:
    return dataclasses.replace(who, said=(*who.said, text))


# ---- the role, its account and its levels ----

def _what_runs(x: Line, who: Who, live: Live, h: Host, joins: bool) -> Who | Ends:
    """WHO, for the role that is meant, by what runs of it; or the line ends, as nothing does. JOINS: it looks at what runs, stops it, or is a verb of the agent's."""
    name, where = live.role
    if x.verb == "--check" or not (joins or name):
        return dataclasses.replace(who, role=name, where=where)
    held = file.held(h.state, who.contract.name, h.project, name, (who.verb or "shut down") if joins else "", who.looks or x.verb == "--status", live.names_no_role)
    if isinstance(held, Ends):
        return held
    return dataclasses.replace(who, role=held.role, where=where or "the one that runs", keeper=held.keeper)


def _goes_by(who: Who, live: Live, h: Host, joins: bool) -> Policy | None:
    """What the file says that the line goes by, once the role is known: its keeper's, or the project's."""
    if not who.keeper:
        return live.policy
    try:
        return file.kept(Store.of(h.state, who.contract.name, h.project, who.role).path, profiles.names(h.profiles))
    except Refused:
        if joins:  # what looks at what runs, or stops it, needs none
            return None
        raise


def _with_no_sandbox(x: Line, who: Who, policy: Policy | None) -> Who:
    account = agent.account_of(who.role, x.forms, policy)
    if account.account:
        raise Refused(2, "the account '%s' (%s): --preset none runs the agent with no sandbox, so no account's directory can be its state directory; run it on the base with --account -, or in a sandbox" % (
            account.account, _whence(account)))
    return dataclasses.replace(who, account=Account("", _whence(account)), levels=None if who.verb or x.verb == "--exec" else _levels(x, who.role, policy))


def _whence(x: Named) -> str:
    """Where the account X was named, for a sentence."""
    return "" if not x.where else "--account" if x.where == LINE else ".agent-sandbox %s account" % x.where


def _account(x: Line, who: Who, policy: Policy | None, h: Host) -> Account:
    """That of WHO's role, by the line and POLICY. Its directory is looked at for a line that may start a sandbox, and for --check."""
    named = agent.account_of(who.role, x.forms, policy)
    name, whence = named.account, _whence(named)
    if not name or who.verb or x.verb not in (LAUNCH, "--exec", "--check"):
        return Account(name, whence)
    if x.last("--preset") == "native":
        return Account(name, whence, wrong="the account '%s' (%s): preset native binds the agent's own base, natively, so no account's directory can be its state directory; "
                       "run it on the base with --account -, or under another preset" % (name, whence))
    try:
        return Account(name, whence, accounts.directory(who.contract, name, h.state, whence, h.invoked))
    except Refused as e:
        return Account(name, whence, wrong=e.messages[0])


def _levels(x: Line, role: str, policy: Policy | None) -> Levels:
    """Those of a session of ROLE's. Refused: one that its key does not take, but by --check, which says it."""
    levels = agent.levels_of(role, policy)
    for key, level, what in (("effort", levels.effort, "an effort level"), ("auto-compact", levels.auto_compact, "a value"), ("context-plan", levels.context_plan, "a value"), ("context-rescue", levels.context_rescue, "a value")):
        if level.takes and x.verb != "--check":
            raise Refused(2, "role '%s': .agent-sandbox %s %s = %s is not %s (%s); refusing the launch" % (role, level.where, key, level.value, what, level.takes))
    return levels
