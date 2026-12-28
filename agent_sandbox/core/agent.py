"""A ROLE'S AGENT (#504, Stage 5a; #355): which agent it runs, on which account, at which levels, each with where it was said. One rule for every reader: a launch, a role verb, --check,
--roles, a restart marker.

THE ORDER: the line's forms, --agent X and --account X (ROLE=X that names the role, then one whose glob matches it, then a bare X); then the file's [agent:GLOB] lines, the later first;
then [agent]'s. The levels and the accounts have no form; a level that no line says has its default.

WHETHER A FILE MAY BE READ for it, approved or under --check, is the caller's to have settled."""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from . import Refused, policy
from .policy import Policy, account_name_ok
from .text import BLANKS, awk_fields, fnmatch

# where a value was said, beside a section's own name, `[agent]` or `[agent:GLOB]`
LINE, ROLE, DEFAULT = "line", "role", "default"

BASE = "-"  # an account that is none: the agent's own state directory; and a level that is none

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


class Named(NamedTuple):
    """What names an agent, its command and the arguments that the file gives it, or an account, BASE among them, or the accounts that a role may move to: the WORDS; and WHERE. With no
    words, nothing does."""

    words: tuple[str, ...] = ()
    where: str = ""

    @property
    def account(self) -> str:
        """The account's name, which the base has none of."""
        return "".join(w for w in self.words if w != BASE)


class Level(NamedTuple):
    """A level's VALUE as written, BASE for none, and WHERE it was said; both "": no line says it, and there is no default. TAKES: "", or what its key takes, where VALUE is none of it."""

    value: str = ""
    where: str = ""
    takes: str = ""

    @property
    def whence(self) -> str:
        """WHERE, for a sentence."""
        return {ROLE: "the default for a role", DEFAULT: "the default", "": ""}.get(self.where, ".agent-sandbox " + self.where)


class Levels(NamedTuple):
    effort: Level
    auto_compact: Level
    context_plan: Level
    context_rescue: Level


@dataclasses.dataclass(frozen=True, slots=True)
class RoleAgent:
    """ROLE's: its AGENT and its ACCOUNT; the accounts that a restart marker MAY MOVE it TO; and its LEVELS."""

    role: str
    agent: Named
    account: Named
    may_move_to: Named
    levels: Levels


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
    elif v != BASE and not account_name_ok(v):
        bad = "--account '%s': '%s' is not an account name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters -- nor '-', the agent's base (your own login)" % (text, v)
    return Form(flag, text, glob, v, bad)


def forms_for(role: str, forms: Iterable[Form]) -> list[Form]:
    """Those of FORMS that ROLE, one of several (--roles'), takes: a form for others is none of
    its own, where in a launch of one role it is refused (named)."""
    return [f for f in forms if not f.glob or fnmatch(role, f.glob)]


def _of_the_line(flag: str, forms: Iterable[Form], role: str) -> str:
    """What the FORMS of FLAG say for ROLE; "": nothing. Refused: they say none, or do not agree."""
    said: dict[str, Form] = {}  # the last of each kind; all of one kind agree
    noun = flag[2:]
    for f in forms:
        if f.flag != flag:
            continue
        if f.bad:
            raise Refused(2, f.bad)
        if f.glob and not fnmatch(role, f.glob):
            raise Refused(2, "%s %s: '%s' matches no role of this launch (its role is '%s')" % (flag, f.text, f.glob, role))
        kind = "bare" if not f.glob else "glob" if set(f.glob) & set("*?[") else "exact"
        was = said.setdefault(kind, f)
        if was.value != f.value:
            who = {"bare": "two %ss for every role" % noun, "glob": "two globs give role '%s' two %ss" % (role, noun),
                   "exact": "role '%s' is given two %ss" % (role, noun)}[kind]
            raise Refused(2, "%s: %s, '%s' (%s %s) and '%s' (%s %s); name it once" % (flag, who, was.value, flag, was.text, f.value, flag, f.text))
        said[kind] = f
    return next((said[k].value for k in ("exact", "glob", "bare") if k in said), "")


def _of_the_file(key: str, role: str, project: Policy | None) -> Named:
    """The words of KEY for ROLE in the PROJECT's file, and the section that says them."""
    e = project.for_role(role).one("agent", key) if project is not None else None
    return Named() if e is None else Named(tuple(awk_fields(e.value)), "[agent]" if e.glob == "*" else "[agent:%s]" % e.glob)


def agent_of(role: str, forms: Iterable[Form], project: Policy | None) -> Named:
    """Which agent ROLE runs, by the line's FORMS and what the PROJECT's file says; None: no file, or one that is not to be read. Refused, 2: the FORMS of --agent."""
    line = _of_the_line("--agent", forms, role)
    return Named((line,), LINE) if line else _of_the_file("command", role, project)


def account_of(role: str, forms: Iterable[Form], project: Policy | None) -> Named:
    """On which account, by the same. Refused, 2: the FORMS of --account."""
    line = _of_the_line("--account", forms, role)
    return Named((line,), LINE) if line else _of_the_file("account", role, project)


def may_move_to(role: str, project: Policy | None) -> Named:
    """The accounts that a restart marker may move ROLE to, beside the one of its launch."""
    return _of_the_file("accounts", role, project)


def levels_of(role: str, project: Policy | None) -> Levels:
    """Those of ROLE, each as the PROJECT's file says it, or its default."""
    def level(key: str, default: Level) -> Level:
        x = _of_the_file(key, role, project)
        value = " ".join(x.words)
        return Level(value, x.where, "" if takes(key, value) else LEVELS[key]) if x.words else default

    return Levels(level("effort", Level()), level("auto-compact", Level(AUTO_COMPACT_OF_A_ROLE, ROLE) if role not in ("", "default") else Level()),
                  level("context-plan", Level(CONTEXT_PLAN, DEFAULT)), level("context-rescue", Level(CONTEXT_RESCUE, DEFAULT)))


def of_role(role: str, forms: Sequence[Form], project: Policy | None) -> RoleAgent:
    """All of ROLE's. Refused, 2: the FORMS, --agent's first."""
    return RoleAgent(role, agent_of(role, forms, project), account_of(role, forms, project), may_move_to(role, project), levels_of(role, project))


LEVELS = {"effort": policy.EFFORT_LEVELS, "auto-compact": policy.AUTO_COMPACT_VALUES,
          "context-plan": "a percent of the stop, 1% to 100%", "context-rescue": "tokens left before the stop, a number"}


def takes(key: str, value: str) -> bool:
    """Is VALUE one that KEY, one of [agent]'s LEVELS, takes: BASE, none, or one of its own?"""
    if value == BASE:
        return True
    if key in ("effort", "auto-compact"):
        return value in LEVELS[key].split()
    return {"context-plan": _PLAN, "context-rescue": _RESCUE}[key].fullmatch(value) is not None
