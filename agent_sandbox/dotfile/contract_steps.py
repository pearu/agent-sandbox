"""Transitional (#504, Stages 4b to 5a): a profile's contract (core/contract.py) and a role's
agent (core/agent.py) as steps for the bash that remains: the names it knows the values by and
how each is packed, and no rule. Beside bridge.py, which has a project's file so.

A STEP: WHEN, WHAT, VALUE. WHEN: `-`, as the profile's file is read; `%ROLE`, as ROLE's agent is asked; `%%`, as a level is held against what its key takes
(WHAT the key, VALUE one of the file's that it does not take, a tab, and what it takes). WHAT, an act and its variable:
    =NAME   the scalar's value            +NAME   one more element of the array
    0NAME   the array, emptied: the file's replace what the profile's script set
    ~NAME   +NAME, once the value's slugs are filled in; `&NAME`, those before its first tab;
            `$NAME`, those after its first `=`
or, with no variable: `!`, a notice of the file's lines, `,`, another message; `base`, the base, which bash holds against the protected paths before it takes it or anything after it; `refused`, and
why, the last."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import NamedTuple

from ..core import Refused, agent
from ..core.agent import Form, Named
from ..core.contract import Contract
from ..core.policy import Policy


class Step(NamedTuple):
    when: str
    what: str
    value: str


_NOTICE = ".agent-sandbox: "
# What a channel's path says of itself, but `vendor`, which bash has by the channel.
_SAYS = {"outside": "profile_channel_sources", "filter": "profile_channel_filters", "start": "profile_channel_start", "links": "profile_channel_links"}


def of_contract(c: Contract) -> Iterator[Step]:
    """C, by bash's names. The words, an element each, then the scalars, those that say yes, and what replaces the script's own."""
    for text in c.said:
        yield Step("-", "!" if text.startswith(_NOTICE) else ",", text)
    for name, words in {
        "profile_verbs": c.verbs, "profile_verbs_observe": c.observes, "profile_daemon_argv": c.daemon, "profile_status_argv": c.sessions, "profile_serve_new": c.turns.first,
        "profile_serve_resume": c.turns.later, "profile_resume": c.resume, "profile_account_paths": c.accounts.files, "profile_hide": c.hide, "profile_visible": c.visible, "profile_dotfile_keys": c.project_keys,
    }.items():
        yield from _list(name, words)
    if c.command != c.name:  # which bash has where nothing is said
        yield Step("-", "=profile_command", c.command)
    for name, value in {
        "profile_clear": c.clear, "profile_login_renew": c.renew, "profile_base_env": c.base.variable, "profile_base_from": c.base.variable if c.base.moved else "",
        "profile_self_contained": "1" if c.self_contained else "", "profile_project_env_set": "1" if c.project_env else "", "profile_by_name_only": "1" if c.by_name_only else "",
        "profile_login_set": "" if c.login is None else "1",
    }.items():
        if value:
            yield Step("-", "=" + name, value)
    for name, anew in {"profile_login": c.login, "profile_account_expiry": c.accounts.expiry, "profile_install": tuple(x for x in c.recipe if x) or None}.items():
        if anew is not None:
            yield Step("-", "0" + name, "")
            yield from _list(name, anew)
    if c.base.path:
        yield Step("-", "base", c.base.path)
    yield from _list("profile_env_pass", c.env.passed)
    for n, v in c.env.set:
        yield _filled("$", "profile_env_set", "%s=%s" % (n, v))
    yield from _channels(c)
    yield from _list("profile_env_refuse", c.env.refused)
    yield from _list("_profile_allow_hosts", c.allow)
    if c.refused:
        yield Step("-", "refused", c.refused)


def _list(name: str, values: Iterable[str]) -> Iterator[Step]:
    return (Step("-", "+" + name, v) for v in values)


def _filled(act: str, name: str, value: str) -> Step:
    return Step("-", (act if "{slug" in value else "+") + name, value)


def _channels(c: Contract) -> Iterator[Step]:
    for ch in c.channels:
        if ch.reach[0]:
            yield Step("-", "+profile_channel_reach", "\t".join((ch.name, *ch.reach)))
        yield from _list("profile_channel_env", ("%s\t%s" % (ch.name, v) for v in ch.variables))
        if ch.create:
            yield Step("-", "+profile_channel_create", ch.name)
        yield from _list("profile_channel_login", ("\t".join((ch.name, *x)) for x in ch.logins))
        if ch.modes:
            yield Step("-", "+profile_channel_presets", "%s\t%s" % (ch.name, " ".join("%s=%s" % x for x in ch.modes)))
        for p in ch.paths:
            yield Step("-", ("&" if "{slug" in p.path else "+") + "profile_channel_templates", "%s\t%s" % (p.path, p.written))
            for k, v in p.says:
                if k in _SAYS:  # a filter is a function's name, as written
                    yield _filled("&" if k == "filter" else "~", _SAYS[k], p.path if k == "links" else "%s\t%s" % (p.path, v))
        if ch.paths:
            yield _filled("~", "profile_channels", "\t".join([ch.name, *("%s:%s" % (p.kind, p.path) for p in ch.paths)]))
        if vendor := [v for p in ch.paths for k, v in p.says if k == "vendor"]:
            yield Step("-", "+profile_channel_vendor", "%s\t%s" % (ch.name, " ".join(vendor)))


def of_levels(p: Policy) -> Iterator[Step]:
    """The levels in the file P that are none of their keys'."""
    bad = {(e.key, e.value) for e in p.everyone().entries if e.section == "agent" and e.key in agent.LEVELS and not agent.takes(e.key, e.value)}
    for key, value in sorted(bad):
        yield Step("%%", key, "%s\t%s" % (value, agent.LEVELS[key]))


def of_role(role: str, forms: Sequence[Form], p: Policy) -> Iterator[Step]:
    """What the agent of ROLE is, by the line's FORMS and the file P, word by word, each with its `_from` and `_bad`; `=role`
    last, so that bash knows that it was there."""
    def named(name: str, of: Callable[[str, Sequence[Form], Policy], Named]) -> Iterator[tuple[str, str]]:
        try:
            yield from said(name, *of(role, forms, p))
        except Refused as e:
            yield name + "_bad", e.messages[0]

    def said(name: str, value: str | tuple[str, ...], where: str) -> Iterator[tuple[str, str]]:
        yield name, value if isinstance(value, str) else " ".join(value)
        # a section as bash has it, in a role's record on disk too (<sb>/agent)
        yield name + "_from", "dotfile:" + where if where[:1] == "[" else where

    levels = agent.levels_of(role, p)._asdict()
    for part, v in (*named("command", agent.agent_of), *named("account", agent.account_of), *said("accounts", *agent.may_move_to(role, p)), *(x for name, level in levels.items() for x in said(name, *level[:2]))):
        if v:
            yield Step("%" + role, "=" + part, v)
    yield Step("%" + role, "=role", role)
