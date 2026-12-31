"""Transitional (#504, Stage 5a): who runs, what the sandbox may reach, and what the project's file and the profile's say of it, by the names that the engine's later phases have for them. No rule: a name, and its value.
Each goes with the Task that takes its readers.

An act, a name and a value: `set`, a scalar's; `add`, one more element of an array; `own`, the same of the profile's contract, a scalar's with a `=` before its name, which the engine plays once it has
sourced the profile's script, as a list there adds to the script's own; `env`, one of conda's variables in the engine's environment, or, with no value, that it has none, played then too, so that no
script moves it; and `key`, a channel's name or a path's place, of which each `of` after it says a value in one of the maps."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator

from ..core import Refused, msg
from ..core.agent import LINE, Level, Levels
from ..core.connect import PROJECT, Outside, Store
from ..core.contract import SLUG, Contract
from ..core.line import LAUNCH, Line
from ..core.logins import Login
from ..core.terminal import shown
from ..core.which import version_said
from .file import Live
from .given import Channels, Handed
from .reach import Reach
from .told import Told
from .who import OF_THE_ROLE, Check, Who

type Name = tuple[str, str, str]

# what the engine says as it is handed: a sentence, or a part of one
SENTENCES = ("_acct_wrong", "_effort_lacks", "_auto_compact_lacks", "_login_lacks", "_bwrap_lacks", "_join_not_compared", "_lf_unapproved", "_idle_lines", "_ssh_said")


def handed(records: Iterable[Name]) -> Iterator[Name]:
    """RECORDS with each sentence shown, as a message of the package's is (core.msg)."""
    for act, name, value in records:
        if name in SENTENCES:
            value = shown(value)
        elif name == "_check_said":  # a line for each message
            value = "\n".join(map(shown, value.split("\0")))
        elif name == "_versions_said":  # the version, why, and the sentence
            version, why, said = value.split("\t", 2)
            value = "\t".join((version, why, shown(said)))
        yield act, name, value


def of_who(w: Who, x: Line, login: Login | None, versions: Iterable[str]) -> Iterator[Name]:
    """W, for the line X. LOGIN, the one that it runs on, where a session is to be told; VERSIONS, those of its agent that may be said, the one to be started and the one that runs."""
    c, typed = w.contract, bool(x.command) and x.verb != "--exec"
    word = w.named.words[0] if w.named.words and (typed or x.verb in OF_THE_ROLE) else ""
    yield "set", "profile", c.name
    yield "set", "_role", w.role or "default"
    yield "set", "_lf_from", w.where
    yield from _given(_df_from_keeper=w.keeper, _cmd_typed=typed, _do_verb=w.verb != "", _verb_observe=w.looks)
    # the agent: its first word, where the line runs one; how a command to type names it; and all of its words, with where they were said, as a role's record on disk has it
    yield "set", "_cmd_word", word
    yield "set", "_self_cmd", word if word and not x.has("--profile") else "--profile " + c.name
    if w.named.words:
        yield from _each("_agent_cmd", w.named.words)
        yield "set", "_agent_cmd_from", w.named.where if w.named.where == LINE else "dotfile:" + w.named.where
    yield from _each("_args_before", w.before)
    yield from _each("_args_after", w.after)
    # its program, or that its install is to be offered, and whose it is
    if w.binary:
        yield "set", "profile_bin", w.binary.path
        yield "set", "profile_bin_dir", w.binary.directory
        yield "set", "_agent_version", os.path.basename(w.binary.directory)
    elif x.verb == LAUNCH:
        yield "set", "_install_pending", "1"
        yield "set", "_install_whose", w.whose
    for v in versions:
        said, why = version_said(c, v)
        yield "add", "_versions_said", "%s\t%s\t%s" % (v, why, said)
    yield "set", "_acct_name", w.account.name
    yield "set", "_acct_from", w.account.whence
    yield "set", "_acct_dir", w.account.directory
    yield "set", "_acct_wrong", w.account.wrong  # the seam's: only the keeper's phase knows that a start is cold (Stage 6), and a session that joins wants no directory
    if login:
        yield "set", "_login_state", login.state
        yield "set", "_login_day", login.day
    if w.levels:
        yield "set", "_effort", w.levels.effort.value
        yield "set", "_auto_compact", w.levels.auto_compact.value
        yield "set", "_auto_compact_from", w.levels.auto_compact.whence
        yield "set", "_effort_lacks", _lacks(w, "its effort level", w.levels.effort, "profile_effort_args")
        yield "set", "_auto_compact_lacks", _lacks(w, "its auto-compact value", w.levels.auto_compact, "profile_auto_compact_args")


def of_check(x: Check) -> Iterator[Name]:
    """What --check goes through, each profile by a call of its own, and what is said of the others, or of the project's file, and with which status it then ends."""
    yield "set", "_check_said", "\0".join(x.said)
    yield "set", "_check_ends", str(x.ends or "")
    yield from _each("_check_profiles", x.profiles)


def of_told(t: Told, levels: Levels) -> Iterator[Name]:
    """What the role is started and watched with, as the profile's hooks read it (docs/profiles.md); and the first of them --serve's loop."""
    for name, value in {"_context_path": t.context.path, "_context_plan": levels.context_plan.value.removesuffix("%"), "_context_rescue": levels.context_rescue.value, "_asking_path": t.asking.path,
                        "_watch_path": t.inbox, "_summary_line": t.summary, "_start_text": t.start.text if t.start else ""}.items():
        yield "set", name, value


def of_looks(policy: str, unread: str, acts: str, unclassified: str, binds: str) -> Iterator[Name]:
    """The sections of --check that the package makes (launch/check.py)."""
    yield "set", "_check_policy", policy
    yield "set", "_check_unread", unread
    yield "set", "_check_actas", acts
    yield "set", "_check_unclassified", unclassified
    yield "set", "_check_binds", binds


def of_file(x: Live) -> Iterator[Name]:
    """The project's file in force, for the keeper's record and a join."""
    yield "set", "_lf_text", "" if x.content is None else x.content.text
    yield "set", "_lf_sha", x.digest
    yield "set", "_lf_unapproved", x.not_in_force


def of_proxy(port: str) -> Iterator[Name]:
    """The port of the host's proxy, for a launch that goes by it."""
    yield "set", "_proxy_port", port


def of_bwrap(e: Refused, w: Who) -> Iterator[Name]:
    """Why this host's bubblewrap starts no sandbox, which the engine says where one is to be started, as it alone knows when (Stage 6). Where there is none, with the way to the agent W has: asb never touches it, and nothing shadows it (#151). No flag of asb's
    leads there: the way out is written down, and is no habit."""
    yield "set", "_bwrap_ends", str(e.status)
    yield from _each("_bwrap_lacks", e.messages)
    if e.status == 127:
        yield from _each("_bwrap_lacks", ("the sandbox did not start, so '%s' cannot run in it. The agent itself is not affected; to run it without the sandbox -- to fix this, for instance:" % w.contract.command,
                                          "  %s%s" % (w.contract.command, "    (%s)" % w.binary.path if w.binary else ""), "See docs/troubleshooting.md, section 'The sandbox will not start'."))


def of_reach(r: Reach) -> Iterator[Name]:
    """What the sandbox may reach. The last three lists are the seam's: what the line and the environment name, on which a join is checked (Stage 6)."""
    c, whose = r.conda, r.conda.whose
    for name, value in {"_knob_net": r.net.value, "_knob_seccomp": r.seccomp.value, "_seccomp_src": r.filter, "_knob_gpu": r.gpu.value, "_knob_gpu_devices": r.devices.value, "_gpu_devices_from": r.devices.where,
                        "_knob_briefing": r.briefing.value, "_knob_forward": " ".join(r.forward), "_knob_conda_write": r.write.value, "_knob_conda_pkgs": r.pkgs.value, "_conda_brief": _brief(r),
                        "_ssh_said": ", ".join("%s (%s)" % (h, ", ".join(by)) for h, by in r.ssh)}.items():
        yield "set", name, value
    if whose:
        yield "set", "_conda_mode", "sandbox" if whose.own else "host"
        yield "set", "_conda_root", whose.root
    yield from _given(_retrieve_only=r.retrieve_only, _hosts_public=r.public, _git_refuse=r.git == "refuse", _git_fetch_only=r.git == "fetch", _host_none=r.host_ports.closed, _agent_none=r.agent_ports.closed)
    for name, values in {"_allow_hosts": r.allow, "_permission_rules": [w.value for w in r.rules], "_ssh_hosts": [h for h, _ in r.ssh],
                         "_gpu_nodes": r.nodes,
                         "_host_ports": r.host_ports.each, "_agent_ports": r.agent_ports.each, "_keeper_join_host_ports": r.host_ports.own, "_keeper_join_agent_ports": r.agent_ports.own, "_keeper_join_forward": r.forward_own}.items():
        yield from _each(name, values)
    # the engine's own environment, which every later phase reads, and --preset native forwards whole: one with no value is unset
    for name, value in {"CONDA_PREFIX": c.env, "CONDA_DEFAULT_ENV": c.name, "CONDA_SHLVL": c.level}.items():
        yield "env", name, value


def _brief(r: Reach) -> str:
    """What the briefing says of conda, "" where the role has none of it."""
    c = r.conda
    at = c.base or (c.env if os.path.isdir(c.env) else "")
    return at and ("`micromamba`, root %s (the sandbox's own)" if c.whose and c.whose.own else "the host's `conda` at %s") % at


def of_given(c: Channels) -> Iterator[Name]:
    """What each channel and path is given, and what the role is briefed from."""
    yield "set", "_preset", c.preset.value
    yield "set", "_overlay_mode", c.overlay.value
    for key, g in c.each.items():
        if key == PROJECT:
            yield "set", "_connect_project_mode", g.mode
            continue
        yield "key", key, ""
        values = {"_connect_mode": g.mode, "_connect_where": g.where, "_connect_scope": g.scope}
        if isinstance(g.source, Outside):
            values["_connect_src"] = g.source.path
        elif isinstance(g.source, Store):
            values["_connect_sandbox"] = "\t".join(g.source)
        if "/" in key:
            yield "add", "_connect_paths", key
            values |= {"_connect_key": g.written}
        yield from (("of", name, v) for name, v in values.items())
    yield from _each("_login_lacks", c.lacking)
    yield "set", "_join_not_compared", c.compared  # the seam's: only the keeper's phase knows that a session joins (Stage 6)
    if c.briefed:
        yield "set", "_purpose_text", c.briefed.text
        yield "set", "_purpose_as", c.briefed.written
        yield from _each("_purpose_addenda_as", (written for _, written in c.briefed.addenda))


def of_handed(h: Handed) -> Iterator[Name]:
    yield "set", "_given", h.word


def of_kept(kept: Iterable[tuple[str, str]]) -> Iterator[Name]:
    """KEPT: of a channel's path, where the role has its one store, for the profile's script, which reaches into some (until the hooks' own Task, Stage 5a)."""
    for path, slot in kept:
        yield "key", path, ""
        yield "of", "_channel_at", slot


def _given(**names: bool) -> Iterator[Name]:
    return (("set", name, "1") for name, on in names.items() if on)


def _each(name: str, values: Iterable[str]) -> Iterator[Name]:
    return (("add", name, v) for v in values)


def _lacks(w: Who, what: str, x: Level, hook: str) -> str:
    """The sentence for a profile that has not the HOOK that X goes to. The seam's, as only the profile's script, which the engine sources, can tell (Stage 5a, the hooks)."""
    return "role '%s': %s %s (%s) is not applied: profile '%s' has no way to give its agent one (%s)" % (w.role or "default", what, x.value, x.whence, w.contract.name, hook)


def of_contract(c: Contract, slug: Callable[[str], str], goes_on: bool = False) -> Iterator[Name]:
    """What the profile's own file says, its templates filled in by SLUG: the name, in the agent's state, of the project at a path, "" for this one. Refused: it has none that can be used; but where the
    line GOES_ON, as one that looks at what runs or stops it does, that is said, once, and the template stays."""
    names: dict[str, str] = {}

    def filled(x: str) -> str:
        for m in SLUG.finditer(x):
            if m[0] not in names:
                names[m[0]] = slug(m[1] or "")
                if not names[m[0]] or "/" in names[m[0]]:
                    why = "'%s': profile '%s' gave no usable slug for %s" % (x, c.name, m[1] or os.getcwd())
                    if not goes_on:
                        raise Refused(1, why)
                    msg(why)
                    names[m[0]] = m[0]
            x = x.replace(m[0], names[m[0]])
        return x

    def each(name: str, values: Iterable[str]) -> Iterator[Name]:
        return (("own", name, v) for v in values)

    yield "own", "=profile_command", c.command
    for name, value in {"profile_login_renew": c.renew, "profile_base_from": c.base.variable if c.base.moved else "", "profile_self_contained": "1" if c.self_contained else ""}.items():
        if value:
            yield "own", "=" + name, value
    for name, values in {"profile_daemon_argv": c.daemon, "profile_status_argv": c.sessions, "profile_serve_new": c.turns.first, "profile_serve_resume": c.turns.later,
                         "profile_dotfile_keys": c.project_keys, "profile_env_pass": c.env.passed, "profile_env_refuse": c.env.refused, "_profile_allow_hosts": c.allow}.items():
        yield from each(name, values)
    yield from each("profile_env_set", ("%s=%s" % (n, filled(v)) for n, v in c.env.set))
    for ch in c.channels:
        if ch.reach[0]:
            yield "own", "profile_channel_reach", "\t".join((ch.name, *ch.reach))
        for p in ch.paths:
            path = filled(p.path)
            yield "own", "profile_channel_templates", "%s\t%s" % (path, p.written)
            for k, v in p.says:
                if k == "outside":
                    yield "own", "profile_channel_sources", "%s\t%s" % (path, filled(v))
        if ch.paths:
            yield "own", "profile_channels", "\t".join([ch.name, *("%s:%s" % (p.kind, filled(p.path)) for p in ch.paths)])
    if c.base.path:  # the last: the engine may refuse it, by what moved it, and that takes nothing from the others
        yield "own", "base", c.base.path
