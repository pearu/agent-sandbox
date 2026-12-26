"""A ROLE'S AGENT (#504, Stage 4b; #355): which agent it runs, on which account, at which levels,
each with where it was said. One rule for every reader: a launch, a role verb, --check, --roles,
a restart marker, and the login whose date an invocation asks for (profile/login.py).

THE ORDER: the line's forms, --agent X and --account X (ROLE=X that names the role, then one
whose glob matches it, then a bare X); then the file's [agent:GLOB] lines, the later first; then
[agent]'s; then the default. The levels and the accounts have no form.

WHETHER A FILE MAY BE READ for it, approved or under --check, is the caller's to have settled."""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Iterable, Sequence

from . import policy
from .policy import Policy, account_name_ok
from .text import BLANKS, fnmatch

# where a value was said, beside a section's own name, `[agent]` or `[agent:GLOB]`
LINE, ROLE, DEFAULT = "line", "role", "default"

# the levels a role gets with no line (#438, #456)
AUTO_COMPACT_OF_A_ROLE = "off"  # but of the role `default`: a plain session has its agent's own
CONTEXT_PLAN, CONTEXT_RESCUE = "85%", "25000"

_PLAN = re.compile(r"[1-9][0-9]?%|100%")
_RESCUE = re.compile(r"[1-9][0-9]{0,14}")
_GLOB = re.compile(r"[]A-Za-z0-9._*?[-]+")


@dataclasses.dataclass(frozen=True, slots=True)
class Form:
    """An --agent or an --account (FLAG) of the line, as TEXT: VALUE, for the roles GLOB matches
    ("": for every role). BAD: why it is none."""

    flag: str
    text: str
    glob: str
    value: str
    bad: str = ""


@dataclasses.dataclass(frozen=True, slots=True)
class Said:
    """A VALUE, as written, and WHERE it was said: LINE, a section, ROLE (the default of a role
    that is not `default`) or DEFAULT; both "" for one that nothing says. BAD: why the line's
    forms give none."""

    value: str = ""
    where: str = ""
    bad: str = ""


@dataclasses.dataclass(frozen=True, slots=True)
class RoleAgent:
    """ROLE's. COMMAND: the agent, and the fixed arguments the file gives it; ACCOUNT: `-` where
    the base is named; ACCOUNTS: those a restart marker may move it to; and its levels, `-` for
    none. A level is as written, not yet judged (takes)."""

    role: str
    command: Said
    account: Said
    accounts: Said
    effort: Said
    auto_compact: Said
    context_plan: Said
    context_rescue: Said


def form(flag: str, text: str) -> Form:
    """TEXT as FLAG, `--agent` or `--account`, takes it: X, or ROLE=X."""
    pre, sep, post = text.partition("=")
    if flag == "--agent":
        # a path may have a `=` in it: what stands before one is a role only where it can be one
        glob, v = (pre, post) if sep and _GLOB.fullmatch(pre) else ("", text)
        bad = "" if v and not set(v) & set(BLANKS) else (
            "--agent '%s': AGENT is one word, the agent's command (--agent AGENT, or --agent ROLE=AGENT); its fixed arguments go in .agent-sandbox, [agent:ROLE] command = AGENT ARGS" % text)
        return Form(flag, text, glob, v, bad)
    glob, v = (pre, post) if sep else ("", text)
    bad = ""
    if sep and not _GLOB.fullmatch(glob):
        bad = "--account '%s': '%s' is not a role or a glob of roles (--account NAME, or --account ROLE=NAME)" % (text, glob)
    elif v != "-" and not account_name_ok(v):
        bad = "--account '%s': '%s' is not an account name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters -- nor '-', the agent's base (your own login)" % (text, v)
    return Form(flag, text, glob, v, bad)


def forms_for(role: str, forms: Iterable[Form]) -> list[Form]:
    """Those of FORMS that ROLE, one of several (--roles'), takes: a form for others is none of
    its own, where in a launch of one role it is refused (of_role)."""
    return [f for f in forms if not f.glob or fnmatch(role, f.glob)]


def _of_the_line(flag: str, forms: Iterable[Form], role: str) -> Said:
    """What the FORMS of FLAG say for ROLE."""
    said: dict[str, Form] = {}  # the last of each kind; all of one kind agree
    noun = flag[2:]
    for f in forms:
        if f.flag != flag:
            continue
        if f.bad:
            return Said(bad=f.bad)
        if f.glob and not fnmatch(role, f.glob):
            return Said(bad="%s %s: '%s' matches no role of this launch (its role is '%s')" % (flag, f.text, f.glob, role))
        kind = "bare" if not f.glob else "glob" if set(f.glob) & set("*?[") else "exact"
        was = said.setdefault(kind, f)
        if was.value != f.value:
            who = {"bare": "two %ss for every role" % noun, "glob": "two globs give role '%s' two %ss" % (role, noun),
                   "exact": "role '%s' is given two %ss" % (role, noun)}[kind]
            return Said(bad="%s: %s, '%s' (%s %s) and '%s' (%s %s); name it once" % (flag, who, was.value, flag, was.text, f.value, flag, f.text))
        said[kind] = f
    for kind in ("exact", "glob", "bare"):
        if kind in said:
            return Said(said[kind].value, LINE)
    return Said()


def of_role(role: str, forms: Sequence[Form], project: Policy | None) -> RoleAgent:
    """ROLE's agent, by the line's FORMS and what the PROJECT's file says; None: no file, or one
    that is not to be read."""
    view = project.for_role(role) if project is not None else None

    def file(key: str, default: Said = Said()) -> Said:
        e = view.one("agent", key) if view is not None else None
        return default if e is None else Said(e.value, "[agent]" if e.glob == "*" else "[agent:%s]" % e.glob)

    def line(flag: str, key: str) -> Said:
        said = _of_the_line(flag, forms, role)
        return said if said.value or said.bad else file(key)

    return RoleAgent(
        role, line("--agent", "command"), line("--account", "account"), file("accounts"), file("effort"),
        file("auto-compact", Said(AUTO_COMPACT_OF_A_ROLE, ROLE) if role not in ("", "default") else Said()),
        file("context-plan", Said(CONTEXT_PLAN, DEFAULT)), file("context-rescue", Said(CONTEXT_RESCUE, DEFAULT)))


LEVELS = {"effort": policy.EFFORT_LEVELS, "auto-compact": policy.AUTO_COMPACT_VALUES,
          "context-plan": "a percent of the stop, 1% to 100%", "context-rescue": "tokens left before the stop, a number"}


def takes(key: str, value: str) -> bool:
    """Is VALUE one that KEY, one of [agent]'s LEVELS, takes: `-`, none, or one of its own?"""
    if value == "-":
        return True
    if key in ("effort", "auto-compact"):
        return value in LEVELS[key].split()
    return {"context-plan": _PLAN, "context-rescue": _RESCUE}[key].fullmatch(value) is not None
