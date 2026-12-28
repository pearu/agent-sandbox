"""Transitional (#504, Stages 4a to 5a): what a dot-file says, by the names that the bash that remains has for its lines, its _df_* variables, and how each value is packed in one. It is a part of the
answer that every line begins with (agent_sandbox/entry.py). Deleted with that bash at Stage 5a, so no rule of the file is here: which
lines apply, in what order and what they mean together is core/policy.py's, and no branch
below asks for a section or a key (tests/python/test_policy.py)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

from ..core import policy
from ..core.policy import LIST, Entry, Header, Policy
from ..core.text import fnmatch


class Step(NamedTuple):
    """One more element, a VALUE, of an array, the VARIABLE."""

    variable: str
    value: str


# A value's packing, from its section's GLOB, its KEY and the VALUE.
_PLAIN, _BY_GLOB, _BY_KEY = "{value}", "{glob}\t{value}", "{glob}\t{key}\t{value}"


# (section, key) -> its variables; none, where no bash reads it any more
NAMES: dict[tuple[str, str], tuple[tuple[str, str], ...]] = {
    ("sandbox", "preset"): (),
    ("sandbox", "role"): (),
    ("connect", LIST): (),
    ("allow", LIST): (),
    ("deny", LIST): (),
    ("env", "forward"): (),
    ("env", "set"): (("_df_env_set", _PLAIN),),
    ("env", "refuse"): (),
    ("conda", "name"): (),
    ("conda", "prefix"): (),
    ("conda", "write"): (),
    ("conda", "pkgs"): (),
    ("conda", "base"): (),
    ("net", "mode"): (),
    ("net", "retrieve-only"): (),
    ("net", "hosts"): (),
    ("net", "git"): (),
    ("net", "host-port"): (),
    ("net", "agent-port"): (),
    ("gpu", "mode"): (),
    ("gpu", "devices"): (),
    ("ssh", LIST): (),
    ("permissions", LIST): (),
    ("briefing", "mode"): (),
    ("briefing", "file"): (),
    ("briefing", "start"): (("_df_briefing_start", _BY_GLOB),),
    ("briefing", "context"): (("_df_briefing_context", _BY_GLOB),),
    ("briefing", "asking"): (("_df_briefing_asking", _BY_GLOB),),
    ("serve", "watch"): (("_df_serve", _BY_KEY),),
    ("serve", "prompt"): (("_df_serve", _BY_KEY),),
    ("agent", "command"): (("_df_agent", _BY_KEY),),
    ("agent", "account"): (("_df_agent", _BY_KEY),),
    ("agent", "accounts"): (("_df_agent", _BY_KEY),),
    ("agent", "effort"): (("_df_agent", _BY_KEY),),
    ("agent", "auto-compact"): (("_df_agent", _BY_KEY),),
    ("agent", "context-plan"): (("_df_agent", _BY_KEY),),
    ("agent", "context-rescue"): (("_df_agent", _BY_KEY),),
    ("share-memory", LIST): (("_df_share", _PLAIN),),
    ("seccomp", "mode"): (),
    ("overlay", "mode"): (),
    ("remote", LIST): (),
    ("channel", LIST): (),
    ("preset", LIST): (),
}


def of_header(x: Header) -> Iterator[Step]:
    """What a header that is taken gives bash."""
    if x.names_roles:
        yield Step("_df_role_globs", x.glob)


def of_entry(e: Entry, home: str) -> Iterator[Step]:
    """What a line of an engine's section gives bash, HOME the home."""
    for name, form in NAMES[e.section, e.key]:
        yield Step(name, form.format(glob=e.glob, key=e.key, value=policy.resolved(e, home)))


def steps(p: Policy, home: str) -> Iterator[tuple[str, Step]]:
    """P's, in the file's order, HOME the home, each with WHEN it counts: `-`, always; `:GLOB`, for a role that GLOB matches; `@NAME`, under the profile NAME."""
    for x in p.lines:
        when, glob = "-", p.aside(x)
        if glob is not None:
            when = ":" + glob
        if isinstance(x, Header):
            yield from ((when, step) for step in of_header(x))
        elif isinstance(x, Entry) and x.section in p.profiles:
            yield "@" + x.section, Step("_df_profile_kv", "%s=%s" % (x.key, x.value))
        elif isinstance(x, Entry):
            yield from ((when, step) for step in of_entry(x, home))


def played(p: Policy, home: str, role: str, profile: str) -> Iterator[tuple[str, str, str]]:
    """What P says for ROLE under PROFILE, each step as `add`, its variable and its value: the lines of a section for some roles after every other."""
    said = list(steps(p, home))
    of_all = [step for when, step in said if when in ("-", "@" + profile)]
    of_some = [step for when, step in said if when[:1] == ":" and fnmatch(role, when[1:])]
    for name, value in (*of_all, *of_some):
        yield "add", name, value
