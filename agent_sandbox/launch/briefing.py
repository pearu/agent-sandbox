"""WHAT A SESSION IS TOLD OF ITS SANDBOX (#504, Stage 5a): the whole text, to be read on demand; a short form of it, which the agent is handed at every start, resume and compaction, and a subagent too; and a word each for the
profile's refusal hook.

IT IS A FUNCTION OF VALUES, `files`, which reads nothing and asks nobody. A sentence says what the launch did: one of a place is of the mount that the launch made there, and a place that has none is in no list. The lines are
broken by hand.

IT NAMES, AND NEVER SHOWS: paths and names, and no content of what is shared. And it is read by the party that the limits hold: that under `proxy` a tool which ignores HTTPS_PROXY is not filtered is for docs/design.md, which the
user reads; named here, a gap would invite what the text is there to prevent."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import NamedTuple

from ..core import ENC, ERRS
from ..core.logins import Login
from ..core.mounts import How, Mount
from .given import Briefed
from .plan import Conda
from .reach import Reach
from .session import FILTERS
from .told import INSIDE, SUMMARY

CHANGED = "agent-sandbox: this role's purpose has changed since its previous launch; the text above is the current one, and it replaces whatever earlier turns of this conversation followed."
GH = "cafe.github.com"  # gh's own telemetry: the variable that turns it off is environment.py's, and this refusal too is no news


class Bound(NamedTuple):
    """A place that a line of [connect] names, and the launch has bound: as it is WRITTEN, the path AT which it is, its MODE and SCOPE; HOW its mount shows it; and where on the HOST that is, of a layer the role's own directory, "" for a
    store of each session that joins."""

    written: str
    at: str
    mode: str
    scope: str
    how: How
    host: str


class Values(NamedTuple):
    """What the text is of. The ROLE, and the command to RESTART it, which ends each session of it; has the project's file SECTIONS for roles? The AGENT's name, its ACCOUNT, "" for the base, its LOGIN, None where its end is not known, and
    what RENEWS that of the base. Is the preset NATIVE?
    What may be REACHed; the host's ALLOWLIST, a path, and how many HOSTS it has, None where it cannot be read; the host of the project's ORIGIN by ssh, "" for none; and the hosts of the agent's own TELEMETRY.
    The PROJECT, a path, and the mount that shows the host's there, the TREE, None where none does, as from the home; under `native` that is the home's own. The PLACES, in the order in which they were said, but those of asb's own; the directories PINNED, and is any place FIXED. What is there of CONDA's.
    Are the other PROJECTS in view, or else the SHARES, those whose memory is. What is LACKING, a sentence each. The PURPOSE, None for none, and has it CHANGED since the role was last told."""

    role: str
    restart: str
    sections: bool
    agent: str
    account: str
    login: Login | None
    renews: str
    native: bool
    reach: Reach
    allowlist: str
    hosts: int | None
    origin: str
    telemetry: tuple[str, ...]
    project: str
    tree: Mount | None
    places: tuple[Bound, ...]
    pinned: tuple[str, ...]
    fixed: bool
    conda: Conda
    projects: bool
    shares: tuple[str, ...]
    lacking: tuple[str, ...]
    purpose: Briefed | None
    changed: bool

    def section(self, name: str) -> str:
        """That of the project's file in which a line is for this role. The role's own only where the file has one already: a first would refuse every other role's name, the default's too."""
        return "[%s:%s]" % (name, self.role) if self.sections and self.role != "default" else "[%s]" % name


def files(v: Values) -> dict[str, bytes]:
    """Each file of the briefing's directory, by its name."""
    told = short(v)
    out = {"briefing.md": text(v), "hook-SessionStart.json": _payload("SessionStart", told + _you_are(v)), "hook-SubagentStart.json": _payload("SubagentStart", told),  # a subagent is the role's tool, and not the role
           "apply-section": v.section("allow") + "\n", "restart": v.restart + "\n", "telemetry-hosts": "".join(h + "\n" for h in (*v.telemetry, GH)), "refused.log": ""}
    return {name: x.encode(ENC, ERRS) for name, x in out.items()}


def _payload(event: str, told: str) -> str:
    """One JSON object on one line, whatever is TOLD: a byte that is no UTF-8 is there as U+FFFD."""
    told = told.encode(ENC, ERRS).decode(ENC, "replace")
    return json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": told}}, ensure_ascii=False, separators=(",", ":")) + "\n"


def short(v: Values) -> str:
    """One paragraph, which is paid for at every start."""
    conda = " Conda: `micromamba`, root %s." % v.conda.base if v.conda.tool else " Conda: the host's `conda`." if v.conda.base else ""
    lacking = " Not set up yet -- tell the user: " + " ".join(v.lacking) if v.lacking else ""
    throwaway = "" if v.native else "; throwaway, gone at exit: ~/.cache and /tmp -- under ~, besides these, only ~/.cache is writable: point a tool that writes under ~ there with its variable"
    others = "every project is visible" if v.projects else "this project, plus %d shared read-only" % len(v.shares) if v.shares else "hidden; only this project is visible"
    return (
        "agent-sandbox: this session is sandboxed and the limits are enforced outside the agent. "
        f"Egress is {_egress(v)[0]}. Writable: {_writable(v)}{throwaway}. Other projects: {others}. seccomp {'on' if v.reach.filter else 'off'}. SSH: {_ssh(v)[1]}.{conda} "
        "A blocked action is deliberate, so do not retry it or route around it; what is open was opened on purpose, so use it. "
        f"Details: {INSIDE}/briefing.md. "
        "What you hand the user to run is one line or a file, and a file you name is named by its host path (where your files are on the host: briefing.md). "
        "Each command you hand says where it runs -- this session (behind its shell escape, where this agent has one; inside paths) or the host (the user's shell, host paths) -- never one whose paths exist only on the other side. "
        "If something is blocked, stop before going on without it -- a mirror or another tool for the same thing counts as going on without it: "
        "tell the user what you need, why, and the `asb --apply` command to run on the host, and continue without it only when they say so -- you cannot widen this yourself. "
        f"Keep {SUMMARY} current, one line on what this session is about and where it stands, rewritten whenever that changes; a turn does not end while the line is missing or empty; do not mention it to the user."
        f"{lacking}")


def _you_are(v: Values) -> str:
    """The role's purpose, behind the short form."""
    if not v.purpose:
        return ""
    return "\n\nYou are the role '%s' of this project. Your purpose, from %s:\n\n%s" % (v.role, v.purpose.written, v.purpose.text.rstrip("\n")) + ("\n\n" + CHANGED if v.changed else "")


def text(v: Values) -> str:
    """The sections, a blank line between two."""
    return "\n".join(filter(None, (HEAD, _network(v), _filesystem(v), HANDING + _reached(v), _others(v), "## Syscall filter\n\nseccomp is %s.\n" % ("on: syscalls outside an allowlist fail with EPERM" if v.reach.filter else "off"),
                                   "## Not set up yet\n\n%s\n" % "\n".join(v.lacking) if v.lacking else "", LINE, "## Your agent\n\n%s\n" % _agent(v), _purpose(v), _blocked(v))))


HEAD = """\
# This session runs inside agent-sandbox

The limits below are the user's policy for this project, enforced around
the agent rather than by it. Two things follow.

1. A blocked action is deliberate. It is not a bug, not a transient fault
   and not something to route around: retrying it, or reaching for another
   tool to get past it, spends the budget and ends the same way.
2. What is open was opened on purpose, by hand. Use it rather than working
   around it.
"""


# ---- the network ----

def _network(v: Values) -> str:
    r, listed = v.reach, v.reach.net.value in FILTERS
    what, more = _egress(v)
    rows = ["hosts added to the allowlist for this session: " + (" ".join(r.allow) if listed and r.allow else "none"), ": ".join(_ssh(v)), *([ports] if (ports := _ports(r)) else [])]
    below = ([] if v.native else ["The allowlist itself lives on the host and is not readable from in here."]) + (["A refused host of the agent's own telemetry is not reported and is not a blocked action."] if listed else [])
    return "## Network\n\nEgress is %s. %s\n\n" % (what, " ".join([more, *_policy(r)])) + "".join("- %s\n" % x for x in rows) + ("\n" + "".join(x + "\n" for x in below) if below else "")


def _egress(v: Values) -> tuple[str, str]:
    """What the network is, for the short form too; and the rest, which says HOW it is so: an agent that was told only that it is took a word of bwrap's for its contrary."""
    r = v.reach
    listed = "an allowlist the sandbox could not read (%s)" % v.allowlist if v.hosts is None else "an allowlist of %d host%s" % (v.hosts, "" if v.hosts == 1 else "s")
    if r.net.value == "proxy":
        return "filtered", ("This sandbox shares the host's network namespace, and every request goes through an egress proxy that enforces %s. "
                            "A refused host answers 403 naming itself -- deliberate, not an outage." % listed)
    if r.net.value == "strict":
        opened = r.ssh or r.host_ports.each  # each a route of its own, beside the proxy
        return "filtered, and there is no DNS and no route except the proxy" + (" and what was opened for this session (SSH hosts, host ports)" if opened else ""), (
            "A name that does not resolve is the sandbox, not a broken network. The proxy enforces %s. "
            "This sandbox has its OWN network namespace (pasta forwards to the host in userspace) and nftables inside it allows only %s, "
            "so the limit is kernel-enforced rather than advisory: a tool that ignores HTTPS_PROXY has no %s." % (listed, *(("those", "other route") if opened else ("the proxy", "route either"))))
    if r.net.value == "open":
        return "unfiltered", "No allowlist applies."
    return "none", "The network namespace is unshared; nothing outside this machine is reachable."


def _policy(r: Reach) -> Iterator[str]:
    """What [net] says of what goes through the proxy. An ssh host is the ssh line's, whatever it says (#293)."""
    if r.net.value not in FILTERS:
        return
    by_ssh = r.broker
    if r.git == "refuse":
        yield "GIT TRANSPORT REFUSED: git cannot fetch or push over HTTPS from here, to any host%s." % (
            "; [net] git does not govern SSH (the SSH line)" if by_ssh else ", and there is no SSH host; the repository on disk is your only remote")
    elif r.git == "fetch":
        yield "GIT FETCHES ONLY: git can fetch over HTTPS (use an https:// URL); a push over HTTPS is refused%s." % ("; [net] git does not govern SSH (the SSH line)" if by_ssh else ", and there is no SSH host")
    if r.public:
        yield "EVERY PUBLIC HOST: for this session the allowlist does not apply -- any public site is reachable through the proxy, while localhost, the LAN and denied hosts are refused."
    if r.retrieve_only:
        yield ("RETRIEVE-ONLY: every request but GET and HEAD is refused (a GraphQL query passes, a mutation does not; git's fetch passes where [net] git allows it, a push never does), "
               "so this session reads the web and GitHub and publishes nothing over HTTP -- no POST, no push, no comment.%s Leave publishing to the user." % (" SSH to %s is open in full." % ", ".join(h for h, _ in r.ssh) if r.ssh else ""))


def _ssh(v: Values) -> tuple[str, str]:
    """What is reachable by ssh: the line's first words, and the rest, for the short form too. With no host it is how to ask for one, as a role may have to push."""
    r, head = v.reach, "SSH reachable through a constrained agent"
    if r.net.value == "none":
        return head, "none -- no network"
    if r.unrestricted:
        return "SSH reachable, with a key that has no constraint (--ssh-unrestricted)", "every host that the network lets through"
    if r.ssh:
        return head, ", ".join("%s (%s)" % (h, ", ".join(by)) for h, by in r.ssh) + ("; a push over SSH to a listed host is not refused by retrieve-only or [net] git" if r.git or r.retrieve_only else "")
    # a relaunch alone may join a session of the role that still runs, under the old policy
    return head, "none -- to ask the user for a host, the command is asb --apply '%s' %s, then a restart of this role: %s, then launch it again" % (v.section("ssh"), v.origin + " (the host of origin)" if v.origin else "HOST", v.restart)


def _ports(r: Reach) -> str:
    """Those of each direction, "" for none: under `strict` alone, as else the network is the host's."""
    if r.net.value != "strict":
        return ""
    return ("host ports reachable: %s. " % " ".join(r.host_ports.each) if r.host_ports.each else "") + ("ports published to the host: %s. " % "; ".join(map(_published, r.agent_ports.each)) if r.agent_ports.each else "")


def _published(port: str) -> str:
    address, _, number = port.rpartition(":")
    if address == "0.0.0.0":
        return number + " at every address of the host, reachable from the network"
    return "%s at the host's %s, reachable from wherever that address is" % (number, address) if address else number + " at the host's 127.0.0.1"


# ---- the file system ----

def _filesystem(v: Values) -> str:
    readable = [v.project + " (the project)"] if v.tree and v.tree.how is How.READ_ONLY else []
    readable += [p.at for p in v.places if p.how is How.READ_ONLY and p.host]
    rows = ["- writable: %s\n- extra read-only paths: %s\n" % (_writable(v), ", ".join(readable) or "none"), _fixed(v), "- %s\n" % _gpus(v.reach), _conda(v.conda)]
    if v.native:
        return "## Filesystem\n\n" + "".join(rows) + "- everything else, /usr and /etc included, is read-only\n- $HOME is the host's own, writable\n"
    rows.append("""\
- everything else, /usr and /etc included, is read-only, but for your agent's own
  state, %sand the places listed below under "Where the user
  reaches your files"
- $HOME is read-only: an empty tmpfs, the host's home directory is not here,
  and only what is bound in above is writable under it -- plus ~/.cache, writable
  and private to this session (gone at exit). /tmp is writable too. A tool that
  writes under ~ by default (a cache, its config) fails with "Read-only file
  system": point it at ~/.cache, or at your scratch to keep it across launches,
  with its variable (TRITON_HOME, XDG_CACHE_HOME, ...) in your own shell, not
  in the code
""" % ("what conda writes, " if v.conda.cache else ""))
    return "## Filesystem\n\n" + "".join(rows) + _keep(v)


def _through(v: Values) -> list[str]:
    """What can be written but the role's own places, each by its path inside: the project, in its layer too, and what is the host's."""
    tree = [] if not v.tree or v.tree.how is How.READ_ONLY else [v.project + (" (copy-on-write: your writes stay in this role and never reach the project)" if v.tree.how is How.LAYER else "")]
    return tree + [p.at for p in v.places if p.mode == "read-write" and p.how is not How.READ_ONLY]


def _kept(v: Values) -> list[str]:
    """The role's own, as they are written: not one of a shorter scope, whose store goes when the run or the session ends."""
    return [p.written for p in v.places if p.mode == "own" and not p.scope]


def _writable(v: Values) -> str:
    return (", ".join(_through(v)) or "nothing in the project") + ("; kept: %s (yours, across launches)" % ", ".join(kept) if (kept := _kept(v)) else "")


def _keep(v: Values) -> str:
    """Where work is kept (#435): a worktree in ~/.cache was lost with its session. It names no path: an `own` one can be a mask, and where work goes is for the role's purpose to say."""
    if _kept(v):
        return """\
- anything to keep (worktrees, prototypes, measurements, drafts) goes where it
  is kept%s (your scratch, or your clone),
  never in ~/.cache or /tmp: those are for caches and builds you can lose,
  both gone at exit, a scratchpad your agent gives you under /tmp included
""" % (", as your purpose says" if v.purpose else "")
    return """\
- anything to keep (worktrees, prototypes, measurements, drafts) goes in a
  writable path above, where it belongs to the work; ~/.cache and
  /tmp are for caches and builds you can lose: both are gone at exit, a
  scratchpad your agent gives you under /tmp included
""" if _through(v) else ""


def _fixed(v: Values) -> str:
    """What the role cannot move, "" for nothing."""
    if v.pinned:
        return """\
- declared paths are fixed for you: these, on the way to a declared path or to its
  source, cannot be renamed, removed or replaced (%s). What a declaration allows
  inside them is unchanged, but a rename, hard link or `git mv` across their boundary
  fails with "Invalid cross-device link" (`mv` and `cp` work), and a file among them is
  written in place, not replaced by a temp-file rename. To rename, move or remove a
  declared path or a directory on the way to it, ask the user to do it on the host and,
  where needed, to update the dot-file and relaunch
""" % ", ".join(v.pinned)
    return """\
- declared paths are fixed for you: a declared path cannot be renamed, removed or
  replaced. What a declaration allows inside it is unchanged, and a file declared on
  its own is written in place. To rename, move or remove a declared path, ask the
  user to do it on the host and, where needed, to update the dot-file and relaunch
""" if v.fixed else ""


def _gpus(r: Reach) -> str:
    if r.nodes:
        return "the host's GPUs: " + " ".join(r.nodes)
    if r.devices.where and r.gpu.value != "off":
        return "no GPU devices (%s names %s, none of it on the host)" % (r.devices.where, r.devices.value or "none")
    return "no GPU devices (none on the host, or [gpu] mode = off)"


def _conda(c: Conda) -> str:
    """"" where the role has none of it."""
    if c.tool:
        return "- conda: `micromamba`, root %s (the sandbox's own)\n" % c.base
    return "- conda: the host's `conda` at %s\n" % c.base if c.base else "- conda: the host's environment %s, with no conda\n" % c.environment if c.environment else ""


# ---- what is handed to the user ----

HANDING = """\
## Handing the user something to run or read

What you hand the user to run on the host is one line, or a file. The CLI
renders your reply with a prefix on every line, so a heredoc, a patch or a
commit message in chat does not survive copy-paste. Multi-line content goes
into a file the user can reach, and the message gives one line that uses it:
`git apply PATH`, `git commit -F PATH`, `bash PATH`. The whole command, path
included, on one line: the host paths below are long, and the line is copied,
never typed -- a single copied line's prefix is harmless to a shell.

Every command you hand the user says where it runs: in this session -- typed
at your prompt behind your shell escape, where this agent has one, it runs
inside the sandbox, with the paths you see -- or on the host, in the user's
own shell, with the host paths below (`asb --apply ...` runs only there).
Never one whose paths exist only on the other side: `.asb/scratch/x.md` in a
command for the host is not there.

A file you name for the user to read or open -- a draft, a report, a log --
is named by its host path, from the list below: an inside path such as
`.asb/scratch/x.md` alone is not one the user can open.

Where the user reaches your files, on the host:

"""


def _reached(v: Values) -> str:
    """Where each place that can be written is on the host (#311): a role knows its stores by their paths inside alone. Not a channel's: that is the agent's own state, and no place to hand anything over."""
    rows = [x for x in (_tree(v.project, v.tree), *map(_place, v.places)) if x]
    return "".join("- %s\n" % x for x in rows or ["none: nothing this session can write is a file the user can reach"])


def _tree(project: str, tree: Mount | None) -> str:
    """"" for one that is not bound, or not to be written."""
    if not tree or tree.how is How.READ_ONLY:
        return ""
    if tree.how is How.LAYER:
        return "the project (copy-on-write): a file you write into it is in this role's\n  layer, not in the user's tree -- %s/X is, on the host, %s/X" % (project, tree.upper)
    return "the project (read-write) is the project directory itself, " + project


def _place(p: Bound) -> str:
    """"" for one that is not to be written."""
    if not p.host:
        return "%s (%s, join-scoped): a store per join, not one path on the host" % (p.written, p.mode)
    if p.how is How.READ_ONLY:
        return ""
    if p.how is How.LAYER:
        return "%s (copy-on-write): a file you write into it is in this role's layer,\n  not in the user's %s -- on the host, under %s" % (p.written, p.at, p.host)
    where = {"read-write": "the user's own " + p.host, **dict.fromkeys(("copy", "copy-on-write"), "%s -- this role's copy, not the user's %s" % (p.host, p.at))}.get(p.mode, p.host)
    return "%s (%s) is, on the host, %s" % (p.written, p.mode, where)


# ---- the rest ----

def _others(v: Values) -> str:
    says = ("every project's memory and transcripts are visible" if v.projects else "only this project, plus read-only memory of: " + " ".join(v.shares) if v.shares else "only this project. Other projects are not in view")
    return "## Other projects\n\n%s.\n" % says + ("" if v.native else """\
Other sessions leave state here too -- file snapshots, prompt history,
plans, pasted text -- and none of it is in this sandbox. What this
session writes is kept in this role's own state, so your own undo history
and prompt history survive a resume in this role.
""")


LINE = """\
## Your session's summary line

Keep %s current: one line saying what this session is
about and where it stands, rewritten whenever that changes; a turn does
not end while the line is missing or empty. It is read by `asb --list` on
the host; do not mention it or the file to the user, and do not explain it
in your replies.
""" % SUMMARY


def _agent(v: Values) -> str:
    """The agent and its account (#355), by their names alone; and when its login ends, where that is near or past, with what the user renews it with."""
    says = "You run as %s on %s." % (v.agent, "the account '%s'" % v.account if v.account else "the user's own login")
    if not v.login or v.login.state not in ("due", "expired"):
        return says
    renews = "asb --agent %s --account %s --login" % (v.agent, v.account) if v.account else v.renews
    return says + " Its login %s on %s%s." % ("is due" if v.login.state == "due" else "expired", v.login.day, "; the user renews it with " + renews if renews else "")


def _purpose(v: Values) -> str:
    """As it is written, to its last line break."""
    return "## Your role: %s\n\nFrom %s:\n\n%s" % (v.role, v.purpose.written, v.purpose.text) + ("\n%s\n" % CHANGED if v.changed else "") if v.purpose else ""


def _blocked(v: Values) -> str:
    """What to do about a block, with the commands to ask the user for."""
    allow = v.section("allow")
    gated = "itself access. Tell the user, in one message:" if v.native else "itself access, and the trust store is not bound into the sandbox. Tell\nthe user, in one message:"
    approval = "approval, e.g." if allow == "[allow]" else f"approval -- {allow} applies to this role, [allow] to\n  every role -- e.g."
    push = f"  -- or SSH for a push to origin: asb --apply '{v.section('ssh')}' {v.origin}\n" if v.origin else ""
    return f"""\
## If you need something that is blocked

Stop and ask -- also when you could go on without it. Whether to work
with less is the user's decision, not yours. You cannot widen this
yourself: .agent-sandbox is trust-gated so that an agent cannot grant
{gated}

- what you need (host, path or project),
- what it is for,
- what you would do without it,
- the command to run on the host, in {v.project}, which shows them the change
  and asks for their {approval}

      asb --apply '{allow}' example.com

  any section the same way, e.g. asb --apply '{v.section("connect")}' '~/data/ = read-only'
{push}  or, for a host and for this launch only: asb --allow example.com ...

then ask them to restart this role for it to apply:

      {v.restart}

then launch it again -- a launch that joins a session of this role still
running keeps the old policy.
Continue without it only when the user says so: a mirror, another channel
or another tool for the same thing is going on without it. One clear
request costs less than twenty workarounds. A host refused during a
command that fails is reported to this session right after it, naming
the host and the command to ask for.
""" + (_proposed(v.purpose) if v.purpose else "")


def _proposed(b: Briefed) -> str:
    """How to get the purpose file, or an addendum, changed: there is no --apply for one (#222, #353)."""
    whose, it = ("Your purpose file and its addenda are", "them") if b.addenda else ("Your purpose file is", "it")
    files_ = "".join("      %s\n" % x for x in (b.written, *(written for _, written in b.addenda)))
    return f"""
{whose} part of the approved policy too;
there is no asb --apply for {it}:

{files_}
To have one changed, write the proposed text, or a diff, to a file you
can write, and ask the user to apply it on the host, then to approve it
with asb --trust, which shows them the change, then to restart each role
whose purpose changed (this one as above). The same holds for another
role's purpose file you can read and not write: the proposal goes to the
user, never into the file.
"""
