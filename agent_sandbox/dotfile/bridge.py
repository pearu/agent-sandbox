"""Transitional (#504, Stages 4a to 5a): the names the bash that remains knows a dot-file's
values by, its _df_* variables, and how each value is packed in one. Deleted with that bash
at Stage 5a, so no rule of the file is here: which lines apply, in what order and what they
mean together is core/policy.py's, and no branch below asks for a section or a key
(tests/python/test_policy.py)."""

from __future__ import annotations

import enum
from collections.abc import Iterable, Iterator
from typing import NamedTuple

from ..core import policy
from ..core.policy import LIST, Entry, Header


class Do(enum.Enum):
    """What a step does to its variable."""

    SET = "="  # a scalar's value
    ADD = "+"  # one more element of an array
    TEXT = "."  # more text at a scalar's end


class Step(NamedTuple):
    do: Do
    variable: str
    value: str


# A value's packing, from its section's GLOB, its KEY and the VALUE.
_PLAIN, _BY_GLOB, _BY_KEY = "{value}", "{glob}\t{value}", "{glob}\t{key}\t{value}"


def _scalar(name: str) -> tuple[tuple[Do, str, str], ...]:
    return ((Do.SET, name, _PLAIN),)


def _array(name: str, form: str = _PLAIN) -> tuple[tuple[Do, str, str], ...]:
    return ((Do.ADD, name, form),)


# (section, key) -> its variables
NAMES: dict[tuple[str, str], tuple[tuple[Do, str, str], ...]] = {
    ("sandbox", "preset"): _array("_df_preset_by", _BY_GLOB),
    ("sandbox", "role"): _scalar("_df_role"),
    ("connect", LIST): _array("_df_connect", _BY_GLOB),
    ("allow", LIST): _array("_df_allow"),
    ("deny", LIST): _array("_df_deny"),
    ("env", "forward"): _array("_df_forward"),
    ("env", "set"): _array("_df_env_set") + _array("_df_env_set_by", _BY_GLOB),
    ("env", "refuse"): _array("_df_env_refuse"),
    ("conda", "name"): _scalar("_df_conda_name"),
    ("conda", "prefix"): _scalar("_df_conda_prefix"),
    ("conda", "write"): _scalar("_df_conda_write"),
    ("conda", "pkgs"): _scalar("_df_conda_pkgs"),
    ("conda", "base"): _scalar("_df_conda_base"),
    ("net", "mode"): _scalar("_df_net_mode"),
    ("net", "retrieve-only"): _scalar("_df_net_retrieve_only"),
    ("net", "hosts"): _scalar("_df_net_hosts") + ((Do.TEXT, "_df_hosts_seen", " {value}"),),
    ("net", "git"): _scalar("_df_net_git"),
    ("net", "host-port"): _array("_df_net_host_port"),
    ("net", "agent-port"): _array("_df_net_agent_port"),
    ("gpu", "mode"): _scalar("_df_gpu_mode"),
    ("gpu", "devices"): _array("_df_gpu_devices", _BY_GLOB),
    ("ssh", LIST): _array("_df_ssh", _BY_GLOB),
    ("permissions", LIST): _array("_df_perm", _BY_GLOB),
    ("briefing", "mode"): _scalar("_df_briefing_mode"),
    ("briefing", "file"): _array("_df_briefing_files", _BY_GLOB),
    ("briefing", "start"): _array("_df_briefing_start", _BY_GLOB),
    ("briefing", "context"): _array("_df_briefing_context", _BY_GLOB),
    ("briefing", "asking"): _array("_df_briefing_asking", _BY_GLOB),
    ("serve", "watch"): _array("_df_serve", _BY_KEY),
    ("serve", "prompt"): _array("_df_serve", _BY_KEY),
    ("agent", "command"): _array("_df_agent", _BY_KEY),
    ("agent", "account"): _array("_df_agent", _BY_KEY),
    ("agent", "accounts"): _array("_df_agent", _BY_KEY),
    ("agent", "effort"): _array("_df_agent", _BY_KEY),
    ("agent", "auto-compact"): _array("_df_agent", _BY_KEY),
    ("agent", "context-plan"): _array("_df_agent", _BY_KEY),
    ("agent", "context-rescue"): _array("_df_agent", _BY_KEY),
    ("share-memory", LIST): _array("_df_share"),
    ("seccomp", "mode"): _scalar("_df_seccomp_mode"),
    ("overlay", "mode"): _scalar("_df_overlay_mode"),
    ("remote", LIST): _array("_df_remote", _BY_GLOB),
    ("channel", LIST): _array("_df_channel_lines", _BY_GLOB),
    ("preset", LIST): _array("_df_preset_lines", _BY_GLOB),
}

# A section -> what its header alone gives; SUFFIXES, only one with a suffix.
HEADERS: dict[str, tuple[tuple[Do, str, str], ...]] = {
    "share-memory": ((Do.SET, "_df_share_set", "1"),),
    "remote": _array("_df_remote", "{glob}\t"),
}
SUFFIXES: dict[str, tuple[tuple[Do, str, str], ...]] = {
    "briefing": _array("_df_briefing_globs", "{glob}"),
}


def of_header(x: Header) -> Iterator[Step]:
    """What a header that is taken gives bash."""
    if x.names_roles:
        yield Step(Do.ADD, "_df_role_globs", x.glob)
    for do, name, form in HEADERS.get(x.name, ()) + (() if x.suffix is None else SUFFIXES.get(x.name, ())):
        yield Step(do, name, form.format(glob=x.glob))


def of_entry(e: Entry, home: str) -> Iterator[Step]:
    """What a line of an engine's section gives bash, HOME the home."""
    for cleared in policy.SECTIONS[e.section].keys[e.key].clears:
        for do, name, _ in NAMES[e.section, cleared]:
            yield Step(do, name, "")
    for do, name, form in NAMES[e.section, e.key]:
        yield Step(do, name, form.format(glob=e.glob, key=e.key, value=policy.resolved(e, home)))


def of_profile(entries: Iterable[Entry], profile: str) -> Iterator[Step]:
    """What lines of profiles' own sections give bash; PROFILE, the one that launches ("":
    none, the review)."""
    for e in entries:
        pair = "%s=%s" % (e.key, e.value)
        if e.section == profile:
            yield Step(Do.ADD, "_df_profile_kv", pair)
        yield Step(Do.ADD, "_df_profile_pairs", "%s\t%s" % (e.section, e.key))
        yield Step(Do.ADD, "_df_profile_vals", "%s\t%s" % (e.section, pair))
