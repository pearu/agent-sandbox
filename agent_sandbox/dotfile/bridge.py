"""Transitional (#504, Stages 4a to 5a): what a dot-file says, as steps for the bash that
remains: the names it knows the file's values by, its _df_* variables, and how each value is
packed in one. Deleted with that bash at Stage 5a, so no rule of the file is here: which
lines apply, in what order and what they mean together is core/policy.py's, and no branch
below asks for a section or a key (tests/python/test_policy.py).

THE QUESTION (`dotfile` in __main__.py; the engine's _as_dotfile_ask): on stdin, OWN and TEXT
of each file, each NUL-ended, OWN the profile's directory for a profile's own file, whose
versions table is read there, and empty for a project's; the empty text is asked about too: it
is what holds where no file is read. And in words, what the invocation will want beside what the
files say (asked.py). One start answers for all that an invocation reads.

THE ANSWER: for each file, in order, its steps, three NUL-ended fields each, then the step
`-`, `end`, ``. The fields: WHEN the step is played, `-` as the file is parsed, `:GLOB` as a
role that GLOB matches is applied, `@NAME` as the file is parsed for the profile NAME; WHAT,
an act and its variable, or `!` for a notice of the file's faults; the VALUE. A file that is
refused has one step, `-`, `refused` and why. A profile's own file has its contract's steps
(contract_steps.py), in the same three fields; a project's has those of the agent of each role
asked about after its own, so that a role's agent is found by the text it is from. After every
file, the line's forms: `form`, FLAG<TAB>GLOB<TAB>VALUE and the form as typed, or `fault`, the
flag, and why it is none."""

from __future__ import annotations

import enum
from collections.abc import Iterable, Iterator, Mapping
from typing import NamedTuple

from ..core import ENC, ERRS, Refused, contract, policy, read_text
from ..core.contract import Contract
from ..core.policy import LIST, Entry, Header, Policy
from . import contract_steps
from .asked import Asked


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

# A section -> what its header alone gives, where it says something (Header.says).
HEADERS: dict[str, tuple[tuple[Do, str, str], ...]] = {
    "share-memory": ((Do.SET, "_df_share_set", "1"),),
    "remote": _array("_df_remote", "{glob}\t"),
    "briefing": _array("_df_briefing_globs", "{glob}"),
}


def of_header(x: Header) -> Iterator[Step]:
    """What a header that is taken gives bash."""
    if x.names_roles:
        yield Step(Do.ADD, "_df_role_globs", x.glob)
    if x.says:
        for do, name, form in HEADERS[x.name]:
            yield Step(do, name, form.format(glob=x.glob))


def of_entry(e: Entry, home: str) -> Iterator[Step]:
    """What a line of an engine's section gives bash, HOME the home."""
    for cleared in policy.SECTIONS[e.section].keys[e.key].clears:
        for do, name, _ in NAMES[e.section, cleared]:
            yield Step(do, name, "")
    for do, name, form in NAMES[e.section, e.key]:
        yield Step(do, name, form.format(glob=e.glob, key=e.key, value=policy.resolved(e, home)))


def of_profile(e: Entry) -> Iterator[Step]:
    """What a line of a profile's own section gives the review; to a launch of that profile
    it is _df_profile_kv's too (answer)."""
    yield Step(Do.ADD, "_df_profile_pairs", "%s\t%s" % (e.section, e.key))
    yield Step(Do.ADD, "_df_profile_vals", "%s\t%s=%s" % (e.section, e.key, e.value))


def answer(p: Policy, home: str) -> Iterator[str]:
    """P's steps, in the file's order, as the fields the engine plays."""
    for x in p.lines:
        when, glob = "-", p.aside(x)
        if glob is not None:
            when = ":" + glob
            yield from ("-", "+_df_role_lines", "%s\t%s\t%s" % (glob, policy.section_of(x), x.line.norm))
        steps: Iterable[Step] = ()
        if isinstance(x, Header):
            steps = of_header(x)
        elif isinstance(x, Entry) and x.section in p.profiles:
            yield from ("@" + x.section, "+_df_profile_kv", "%s=%s" % (x.key, x.value))
            steps = of_profile(x)
        elif isinstance(x, Entry):
            steps = of_entry(x, home)
        for do, name, value in steps:
            yield from (when, do.value + name, value)
        for text in x.said:
            yield from (when, "!", ".agent-sandbox: " + text)


type Read = list[tuple[str, Policy | Contract | Refused]]


def ask(asked: bytes, profiles: list[str], home: str, environ: Mapping[str, str]) -> Read:
    """The files the engine ASKED about, read: (OWN, what the file says, or why it is
    refused) of each. PROFILES: the installed ones' names."""
    fields = asked.decode(ENC, ERRS).split("\0")[:-1]
    out: Read = []
    for own, text in zip(fields[::2], fields[1::2], strict=True):
        try:
            out.append((own, _contract(own, text, home, environ) if own else policy.read(text, profiles)))
        except Refused as e:
            out.append((own, e))
    return out


def _contract(directory: str, text: str, home: str, environ: Mapping[str, str]) -> Contract:
    try:
        versions = read_text(directory + "/versions")
    except OSError:
        versions = ""  # none, or none that can be read: no version is asb's to install
    return contract.read(directory.rpartition("/")[2], directory, text, versions, home, environ)


def fields(read: Read, home: str, asked: Asked) -> Iterator[str]:
    """The answer for the files READ, and for what else is ASKED."""
    for _, p in read:
        if isinstance(p, Refused):
            yield from ("-", "refused", p.messages[0])
        elif isinstance(p, Contract):
            for step in (*contract_steps.of_contract(p), *contract_steps.of_versions(p)):
                yield from step
        else:
            yield from answer(p, home)
            for step in (*contract_steps.of_levels(p), *(x for a in asked.agents(p) for x in contract_steps.of_role(a))):
                yield from step
        yield from ("-", "end", "")
    for f in asked.forms:
        yield from ("fault", f.flag, f.bad) if f.bad else ("form", "%s\t%s\t%s" % (f.flag, f.glob, f.value), f.text)
