"""Transitional (#504, Stages 4b to 5a): a profile's contract (core/contract.py) and a role's
agent (core/agent.py) as steps for the bash that remains: the names it knows the values by and
how each is packed, and no rule. Beside bridge.py, which has a project's file so.

A STEP: WHEN, WHAT, VALUE. WHEN: `-`, as the profile's file is read; `v`, as its versions table
is; `%ROLE`, as ROLE's agent is asked; `%%`, as a level is held against what its key takes
(WHAT the key, VALUE one of the file's that it does not take, a tab, and what it takes). WHAT, an act and its variable:
    =NAME   the scalar's value            +NAME   one more element of the array
    0NAME   the array, emptied: the file's replace what the profile's script set
    ~NAME   +NAME, once the value's slugs are filled in; `&NAME`, those before its first tab;
            `$NAME`, those after its first `=`
or, with no variable: `!`, a notice of the file's lines; `,`, a message; `base`, the base, which
bash holds against the protected paths before it takes it or anything after it; `refused`, and
why, the last."""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

from ..core import agent
from ..core.agent import RoleAgent, Said
from ..core.contract import Contract, Path
from ..core.policy import Policy


class Step(NamedTuple):
    when: str
    what: str
    value: str


# A contract's fields by bash's names. The words, an element each; and the plain scalars.
WORDS = {
    "verbs": "profile_verbs", "verbs_observe": "profile_verbs_observe", "daemon": "profile_daemon_argv",
    "status": "profile_status_argv", "serve_new": "profile_serve_new", "serve_resume": "profile_serve_resume",
    "resume": "profile_resume", "account_paths": "profile_account_paths", "hide": "profile_hide", "visible": "profile_visible",
    "project_keys": "profile_dotfile_keys"}
SCALARS = {
    "command": "profile_command", "clear": "profile_clear", "login_renew": "profile_login_renew",
    "base_env": "profile_base_env", "base_from": "profile_base_from"}
# Those that say yes: 1, or as they stand, 0.
FLAGS = {"self_contained": "profile_self_contained", "project_env_set": "profile_project_env_set", "by_name_only": "profile_by_name_only"}
# What a channel's path says of itself, but `vendor`, which bash has by the channel.
SAYS = {"outside": "profile_channel_sources", "filter": "profile_channel_filters", "start": "profile_channel_start", "links": "profile_channel_links"}
# A role's agent's, each with its `_from` and `_bad`.
AGENT = ("command", "account", "accounts", "effort", "auto_compact", "context_plan", "context_rescue")


def of_contract(c: Contract) -> Iterator[Step]:
    """What the profile's own file leaves, in the order bash's reader left it."""
    for text in c.notices:
        yield Step("-", "!", ".agent-sandbox: " + text)
    for text in c.said:
        yield Step("-", ",", text)
    for field, name in WORDS.items():
        yield from _list(name, getattr(c, field))
    for field, name in SCALARS.items():
        if getattr(c, field) is not None:
            yield Step("-", "=" + name, getattr(c, field))
    for field, name in FLAGS.items():
        if getattr(c, field):
            yield Step("-", "=" + name, "1")
    if c.login is not None:
        yield Step("-", "=profile_login_set", "1")
        yield from _list("profile_login", c.login, anew=True)
    if c.account_expiry is not None:
        yield from _list("profile_account_expiry", c.account_expiry, anew=True)
    if c.install:
        yield from _list("profile_install", c.install, anew=True)
    if c.base:
        yield Step("-", "base", c.base)
    yield from _list("profile_env_pass", c.env_pass)
    for n, v in c.env_set:
        yield _filled("$", "profile_env_set", "%s=%s" % (n, v))
    yield from _channels(c)
    if c.refused:
        yield Step("-", "refused", c.refused)
        return
    yield from _list("profile_env_refuse", c.env_refuse)
    for text in c.said_after:
        yield Step("-", ",", text)
    yield from _list("_profile_allow_hosts", c.allow)


def _list(name: str, values: tuple[str, ...], anew: bool = False) -> Iterator[Step]:
    if anew:
        yield Step("-", "0" + name, "")
    for v in values:
        yield Step("-", "+" + name, v)


def _filled(act: str, name: str, value: str) -> Step:
    return Step("-", (act if "{slug" in value else "+") + name, value)


def _channels(c: Contract) -> Iterator[Step]:
    yield from _list("profile_channel_reach", tuple("\t".join(x) for x in c.reach))
    yield from _list("profile_channel_env", tuple("\t".join(x) for x in c.channel_env))
    yield from _list("profile_channel_create", c.create)
    yield from _list("profile_channel_login", tuple("\t".join(x) for x in c.channel_login))
    for p in c.paths:
        yield Step("-", ("&" if "{slug" in p.path else "+") + "profile_channel_templates", "%s\t%s" % (p.path, p.written))
        for k, v in p.says:
            if k in SAYS:  # a filter is a function's name, as written
                yield _filled("&" if k == "filter" else "~", SAYS[k], p.path if k == "links" else "%s\t%s" % (p.path, v))
    if not c.channels_read:
        return
    for name in c.channels:
        mine: list[Path] = [p for p in c.paths if p.channel == name]
        yield _filled("~", "profile_channels", "\t".join([name, *("%s:%s" % (p.kind, p.path) for p in mine)]))
        if vendor := [v for p in mine for k, v in p.says if k == "vendor"]:
            yield Step("-", "+profile_channel_vendor", "%s\t%s" % (name, " ".join(vendor)))
    for name in dict.fromkeys(x[0] for x in c.presets):
        yield Step("-", "+profile_channel_presets", "%s\t%s" % (name, " ".join("%s=%s" % x[1:] for x in c.presets if x[0] == name)))


def of_versions(c: Contract) -> Iterator[Step]:
    """What its versions table leaves."""
    for v in c.versions:
        yield Step("v", "+profile_versions", v)
    if c.pin:
        yield Step("v", "=profile_version_pin", c.pin)
    for text in c.versions_said:
        yield Step("v", ",", text)


def of_levels(p: Policy) -> Iterator[Step]:
    """The levels in the file P that are none of their keys'."""
    bad = {(e.key, e.value) for e in p.everyone().entries if e.section == "agent" and e.key in agent.LEVELS and not agent.takes(e.key, e.value)}
    for key, value in sorted(bad):
        yield Step("%%", key, "%s\t%s" % (value, agent.LEVELS[key]))


def of_role(a: RoleAgent) -> Iterator[Step]:
    """What a role's agent is, by the words of AGENT, each with its `_from` and `_bad`; `=role`
    last, so that bash knows that it was there."""
    for name in AGENT:
        said: Said = getattr(a, name)
        # a section as bash has it, in a role's record on disk too (<sb>/agent)
        where = "dotfile:" + said.where if said.where[:1] == "[" else said.where
        for part, v in (("", said.value), ("_from", where), ("_bad", said.bad)):
            if v:
                yield Step("%" + a.role, "=" + name + part, v)
    yield Step("%" + a.role, "=role", a.role)
