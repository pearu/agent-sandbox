"""What the claude profile says as code: of a project, of a role, and of Claude Code's own
file formats. The functions of the first part are docs/profiles.md's, asked by asb's
package, which loads this file.

What a launch makes on the host is still in profile.sh, which runs this file as its helper
for the formats, one subcommand each:

    profile.py trust-recorded FILE DIR...
    profile.py mark-trust FILE DIR...
    profile.py merge-settings --ours JSON --user VALUE --out FILE
    profile.py serve-result FILE

What a session is started with is said twice, there and by session() here, which nothing asks
until a launch and a join take their words from it.

Each does one thing and exits nonzero, saying why on stderr, when it cannot; what a launch
then does -- refuse, or keep the user's own settings -- is the hook's. Run so it has no
package beside it, and imports none.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable, Iterator
from shlex import quote
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from agent_sandbox.core.questions import Change, Session, Told, Words


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def slug(directory: str) -> str:
    """What Claude Code calls the project at DIRECTORY, under ~/.claude/projects/: each
    UTF-16 unit of the path that is no ASCII letter, digit or `-` is a `-`, one for one
    (/home/u/pro.j is -home-u-pro-j). Of more than 200 units it is the first 200, a `-` and
    a hash of the whole path. It must be Claude Code's own name, or the transcripts and the
    memory channels ({slug}) bind a directory that it never uses, silently.

    Measured, as the scheme is not documented but for the 200
    (https://code.claude.com/docs/en/sessions): probes/slug-probe.sh for the characters;
    probes/config-dir-check.sh --matrix for the hash; and for the units, paths with an
    accent and with an emoji, which is two, short and long. Run them again if a release
    seems to have moved it. Two paths that differ in such a character alone (~/x.y, ~/x-y)
    have one name, and so one memory: that is Claude Code's. In a directory whose path is no
    UTF-8 it does not start; each such byte is a `-` here."""
    raw = directory.encode("utf-16-le", "surrogatepass")
    units = [raw[i] | raw[i + 1] << 8 for i in range(0, len(raw), 2)]
    name = "".join(chr(u) if u < 128 and (chr(u).isalnum() or u == 45) else "-" for u in units)
    return name if len(name) <= 200 else name[:200] + "-" + _path_hash(units)


def _path_hash(units: list[int]) -> str:
    """The 32-bit h = 31 h + unit, signed; its absolute value in base 36, 1 to 6 characters."""
    h = 0
    for u in units:
        h = (31 * h + u) & 0xFFFFFFFF
    h, out = min(h, 2**32 - h), ""
    while h or not out:
        h, digit = divmod(h, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[digit] + out
    return out


# The hosts that Claude Code reaches on its own, not for the user's command (#276), in the
# allowlist's syntax. The proxy still refuses them; refusal-hook.sh leaves a refusal of one
# out of its note: a flush that falls inside a Bash call is not the command's, and reported
# beside its result the model took it for a blocked action, every turn of a headless loop.
# Feature flags go to api.anthropic.com, which a session needs, so no host of theirs here.
TELEMETRY = (
    # seen in a session's refused.log (http-intake.logs.us5.datadoghq.com), and listed for
    # telemetry events at https://code.claude.com/docs/en/network-config
    ".datadoghq.com",
    # error reports, the same page; a domain of its own (the hyphen), not under .datadoghq.com
    "browser-intake-us5-datadoghq.com",
)

# The levels of a session that it can be given: `--effort LEVEL`, and a key of its settings
# (#438). profile_effort_args and profile_auto_compact_args of profile.sh give them, until
# the session's words are this module's: tests/python/test_profile_claude.py holds the two
# together.
LEVELS = ("effort", "auto-compact")


def notes(told: Told) -> Iterator[str]:
    """What the Stop hook does about what the role is watched by (profile_briefing_args)."""
    if told.inbox:
        yield f"watcher: a turn does not end while {told.inbox} has no watcher running (the Stop hook refuses once)"
    if told.summary:
        yield "summary: a turn does not end while the session's summary line is missing or empty (the Stop hook refuses once)"
    if told.context:
        yield f"context: the status line and the Stop hook keep {told.context} current, and --serve after each turn"
    if told.asking:
        yield f"asking: the state hooks keep {told.asking} there from when the role asks the user something in its pane to its next hook event after the answer (at a terminal, not in a print run)"


_NO_JSON = (ValueError, RecursionError)  # of a text, or its bytes, that is none


def config_view(source: bytes, project: str) -> bytes:
    """The config file a seeding mode reads: every top-level key and, of the
    per-project entries, only PROJECT's: the whole would hand this project every other's
    (leak study row 10). A SOURCE that is no object of JSON is an empty config, as a missing
    one is, so a seed from it still parses."""
    try:
        native = json.loads(source.decode("utf-8"))
    except _NO_JSON:
        native = {}
    if not isinstance(native, dict):
        native = {}
    projects = native.get("projects")
    mine = {project: projects[project]} if isinstance(projects, dict) and project in projects else {}
    return json.dumps({**{k: v for k, v in native.items() if k != "projects"}, "projects": mine}).encode()


def history_view(source: bytes, project: str) -> bytes:
    """The prompt history a seeding mode reads: the records of PROJECT only, each line as it is.

    MATCH THE FIELD, NOT THE BYTES. This was a fixed-string grep, and `grep -F` matches
    the path ANYWHERE on a line, in any field, at any nesting depth: a record of
    another project reached this one as soon as it quoted or nested the target path
    (leak study row 4, #73). A line that does not parse is dropped, not passed: too few
    lines is the safe direction."""
    def mine(line: bytes) -> bool:
        try:
            record = json.loads(line.decode("utf-8"))
        except _NO_JSON:
            return False
        return isinstance(record, dict) and record.get("project") == project
    return b"".join(line + b"\n" for line in source.split(b"\n") if mine(line))


VIEWS: dict[str, Callable[[bytes, str], bytes]] = {"config": config_view, "history": history_view}  # by the names that `filter:` has in the profile's own file


def _object(text: bytes) -> dict[str, Any]:
    """Claude Code's config file, whose TEXT it is. ValueError: it is no object of JSON."""
    try:
        data = json.loads(text.decode("utf-8"))
    except _NO_JSON as e:
        raise ValueError(f"not JSON: {e}") from None
    if not isinstance(data, dict):
        raise ValueError("its top level is not an object")
    return data


def other_account() -> Change:
    """The role's config file forgets when Claude Code last asked for the account's profile,
    the organisation that /status names (#355): it caches that in the oauthAccount block,
    stamped profileFetchedAt (epoch ms), and asks again only after 12 to 24 h (measured
    2026-11-07); 0 there makes it ask at its next run. A block that is not there, or has no
    such key, is none to change; a key of that name at the top is not Claude Code's."""
    from agent_sandbox.core.questions import Change  # not at the top: this file is a program too, which has no package beside it

    def to(text: bytes) -> bytes | None:
        data = _object(text)
        account = data.get("oauthAccount")
        if not isinstance(account, dict) or account.get("profileFetchedAt", 0) == 0:
            return None
        account["profileFetchedAt"] = 0
        return json.dumps(data).encode()
    return Change(".claude.json", to, lambda at, why: f"config: could not reset oauthAccount.profileFetchedAt in {at} ({why}); /status may name the previous account's organisation until Claude Code refetches it")


# ---- a session: the words that Claude Code is started with, and its settings ----

# What its hooks run inside, and read, each copied beside the settings: a session goes by the copies for as long as it runs.
COPIES = ("refusal-hook.sh", "state-hook.sh", "statusline.sh", "context.sh", "rm-hint.md", "rm-hint.subagent.json")
STATE = "/tmp/agent-sandbox-state"  # state-hook.sh's, which the status line reads
COMPACTION = {"off": {"autoCompactEnabled": False}, "idle-off": {"idleCompaction": False}}  # by a role's auto-compact (#438): every compaction that it starts on its own, or the idle one alone; `on` writes neither


def session(asked: Session) -> Words:
    """A session of Claude Code's, which is told by hooks of its settings what its sandbox is: they run at every start, resume and compaction, so nothing that it is told is older than the launch. A text in the system prompt would be kept with the
    conversation, and say the old policy.

    THE ORDER OF THE WORDS. The settings and the level stand before the agent's own, as a subcommand refuses them behind it, and of two `--effort` the last holds, which is the user's. `--add-dir` takes several values: it is the first, so that no word of the
    user's can be one of them. The first turn stands behind a `--`; a prompt of the user's own comes before it, and is the one that runs (each measured, 2.1.311 and 2.1.358)."""
    from agent_sandbox.core.questions import Words  # as above
    line, effort = _read(asked.arguments), ("--effort", asked.effort) if asked.effort else ()
    turn = ("--", asked.start) if asked.start and line.starts else ()
    if not asked.briefing:
        return Words(effort, asked.arguments, turn, changes=_trusted(asked, line))
    background, said = _background(asked.section)
    settings = _settings(asked, line, background)
    if line.settings:
        try:
            settings, notes = _merged(_theirs(line.settings, asked), settings, asked)
        except ValueError as e:
            lost = f" (and the role's auto-compact {asked.auto_compact} is not applied)" if asked.auto_compact else ""
            lost += " (and /auto-mode-setup is not turned off)" if asked.role != "default" else ""
            no = f"briefing: keeping your --settings unchanged ({e}); the briefing's hooks were not installed{lost}. {asked.briefing}/briefing.md is bound read-only either way."
            return Words(effort, asked.arguments, turn, said=(*said, no), changes=_trusted(asked, line))
        said = (*said, *notes)
    files, start = {"settings.json": json.dumps(settings, indent=2).encode() + b"\n"}, ()
    if turn:  # `/start`, for a turn after a `/clear`: a command of a directory that is added, as the project and ~/.claude/commands are the user's
        files[".claude/commands/start.md"] = f"---\ndescription: The start text of role {asked.role}, as a turn (after /clear)\ndisable-model-invocation: true\n---\n\n{asked.start}\n".encode("utf-8", "surrogateescape")
        start = ("--add-dir", asked.directory)
    return Words((*start, "--settings", asked.directory + "/settings.json", *effort), line.rest, turn, files, COPIES, said, _trusted(asked, line, asked.briefing if turn else ""))


class _Line(NamedTuple):
    """What the words of a line make of Claude Code: a run that PRINTS one turn and ends; a session in the BACKGROUND; a session that STARTS at the terminal, which may be given its first turn. The user's own SETTINGS, "" for none, and the REST of the words: with theirs left in, it would be the last, and asb's nothing."""

    prints: bool
    background: bool
    starts: bool
    settings: str
    rest: tuple[str, ...]


def _read(words: tuple[str, ...]) -> _Line:
    """WORDS as Claude Code reads them, up to a `--`: what stands behind it is a prompt, or another command's (`claude mcp add NAME -- CMD`).

    Of more than one `--settings` it goes by the last, whatever that is: to take up an earlier one would bring back what was overridden; an empty one is none. ONLY THE WORD `-p` OR `--print` MAKES A PRINT RUN: joined with other letters, as in `-cp` or `-pnx`, the session is
    at the terminal all the same (measured, 2.1.311 and 2.1.358)."""
    settings, rest, i = "", [], 0
    while i < len(words) and words[i] != "--":
        word, i = words[i], i + 1
        if word == "--settings" and i < len(words):
            settings, i = words[i], i + 1  # a `--` too
        elif word.startswith("--settings="):
            settings = word.removeprefix("--settings=")
        else:
            rest.append(word)
    prints, background = (not {*names}.isdisjoint(rest) for names in (("-p", "--print"), ("--bg", "--background")))
    command = words[:1] != () and words[0][:1] not in ("", "-")  # or a prompt
    starts = not (prints or background or command or words[i:]) and {"-h", "--help", "-v", "--version"}.isdisjoint(rest)
    return _Line(prints, background, starts, settings, (*rest, *words[i:]))


def _background(section: tuple[tuple[str, str], ...]) -> tuple[str, tuple[str, ...]]:
    """Is the terminal's background to follow the state (#287), `on` or `off`, by the last line of the SECTION that says it; and what is said of one that says neither."""
    value = {"state-background": "off", **dict(section)}["state-background"]
    return (value, ()) if value in ("on", "off") else ("off", (f".agent-sandbox: [claude] state-background '{value}' unknown (on|off); keeping off",))


def _settings(asked: Session, line: _Line, background: str) -> dict[str, Any]:
    """asb's own. A path in a command is one word to the shell that runs it.

    WHAT IS LEFT OUT OF A PRINT RUN: the watcher and the summary line, as its turn is the run and a watcher would end with it, and the asking file, as it has no pane to ask in. A turn of --serve is one. The context file is kept there too."""
    told, here = asked.told, asked.directory

    def runs(script: str, *words: str, **variables: str) -> dict[str, str]:
        return _command(*(f"{name}={quote(value)}" for name, value in variables.items()), "bash", quote(f"{here}/{script}"), *map(quote, words))

    def reads(path: str) -> dict[str, str]:
        return _command("cat", quote(path))

    def state(event: str, **variables: str) -> dict[str, str]:
        return runs("state-hook.sh", event, background, **variables, **asking)

    asking, watch, summary = ({name: path} if path and not line.prints else {} for name, path in (("AGENT_SANDBOX_ASKING", told.asking), ("AGENT_SANDBOX_WATCH", told.inbox), ("AGENT_SANDBOX_SUMMARY", told.summary)))
    levels = (told.context, asked.plan or "-", asked.rescue or "-") if told.context else ()
    context = dict(zip(("AGENT_SANDBOX_CONTEXT", "AGENT_SANDBOX_CONTEXT_PLAN", "AGENT_SANDBOX_CONTEXT_RESCUE"), levels, strict=False)) | ({"AGENT_SANDBOX_CONTEXT_SERVED": "1"} if levels and asked.served else {})
    hooks: dict[str, list[dict[str, Any]]] = {
        "SessionStart": [{"hooks": [reads(asked.briefing + "/hook-SessionStart.json"), state("SessionStart"), reads(here + "/rm-hint.md")]}],
        "SubagentStart": [{"hooks": [reads(asked.briefing + "/hook-SubagentStart.json"), reads(here + "/rm-hint.subagent.json")]}]}
    for event in "PostToolUse", "PostToolUseFailure":  # a command that a refusal broke ends with an error, mostly; and after any tool the turn is at work again, which a question had stopped
        hooks[event] = [{"matcher": "Bash", "hooks": [runs("refusal-hook.sh", event)]}, {"hooks": [state(event)]}]
    for event, more in {"UserPromptSubmit": context, "Stop": context | watch | summary, "PermissionRequest": {}, "Notification": {}, **({"SessionEnd": {}} if background == "on" or asking else {})}.items():
        hooks[event] = [{"hooks": [state(event, **more)]}]
    return {
        "hooks": hooks,
        # drawn again each second: else only an answer of the model's draws it, and never a Notification
        "statusLine": {**runs("statusline.sh", asked.role, *((STATE, *levels) if levels else ()), **summary), "refreshInterval": 1},
        "permissions": {"allow": [*_rules(asked), *asked.rules]},
        **COMPACTION.get(asked.auto_compact, {}),
        # its dialog would hold a role that nobody watches, and its result goes to the account's own settings, past the file that was reviewed
        **({"skillOverrides": {"auto-mode-setup": "off"}} if asked.role != "default" else {})}


def _command(*words: str) -> dict[str, str]:
    return {"type": "command", "command": " ".join(words)}


def _rules(asked: Session) -> Iterator[str]:
    """What a session does unasked: it reads its briefing, writes its summary line, and has the sandbox's own ~/.cache and /tmp, which under `native` are the host's. A path from the root has one `/` more in a rule, and Edit is Write too."""
    yield f"Read(/{asked.briefing}/**)"
    if asked.told.summary:
        yield f"Edit(/{asked.told.summary})"
    for directory in () if asked.native else (asked.home + "/.cache", "/tmp"):
        yield from (f"{tool}(/{directory}/**)" for tool in ("Read", "Edit"))


def _theirs(value: str, asked: Session) -> dict[str, Any]:
    """The user's own settings: the VALUE of their --settings, JSON or the path of a file, from the project. ValueError: why they cannot be merged. Refused: the file is not one to read for a sandbox."""
    from agent_sandbox.core.questions import Linked, Refused
    text = value.strip()
    path = text if text.startswith("/") else asked.home + text[1:] if text == "~" or text.startswith("~/") else f"{asked.project}/{text}"
    try:
        theirs = json.loads(text if text[:1] == "{" else asked.content(path).decode("utf-8"))
    except Linked as e:
        raise Refused(1, f"briefing: your --settings {text} is reached through a symbolic link ({e.link} -> {e.to}) that stands where a sandbox can be given to write, or in the sandbox's own control plane, so asb does not take it for yours. "
                         "Remove the link, or name where it leads. Refusing to launch") from None
    except (OSError, *_NO_JSON) as e:
        raise ValueError(f"cannot read it: {e.strerror if isinstance(e, OSError) and e.strerror else e}") from None
    if not isinstance(theirs, dict):
        raise ValueError("its top level is not an object")
    return theirs


def _merged(theirs: dict[str, Any], ours: dict[str, Any], asked: Session) -> tuple[dict[str, Any], tuple[str, ...]]:
    """THEIRS with OURS, and what is said of it. Claude Code goes by one --settings alone. WHAT IS THEIRS IS LEFT AS IT IS, AND DECIDES: hooks and rules of ours stand behind theirs, and their `deny` and `ask` rank over any rule; a status line, a key of
    compaction, an entry for /auto-mode-setup is ours where they have none. ValueError: their hooks have a shape that is not known, and nothing is made of them."""
    hooks = theirs.get("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("its hooks is not an object")
    for event in ours["hooks"]:
        if not isinstance(hooks.get(event, []), list):
            raise ValueError(f"its hooks.{event} is not an array")
    out = {**theirs, "hooks": {**hooks, **{event: hooks.get(event, []) + entries for event, entries in ours["hooks"].items()}}, "statusLine": theirs.get("statusLine", ours["statusLine"])}
    said = ["briefing: merged your --settings with the briefing's session hooks"]
    if theirs.get("disableAllHooks"):
        said.append(f"briefing: your settings set disableAllHooks, so the briefing will NOT be injected into the session; {asked.briefing}/briefing.md is bound read-only and can be read on request")
    permissions = theirs.get("permissions", {})
    allow = permissions.get("allow", []) if isinstance(permissions, dict) else None
    if isinstance(allow, list):
        out["permissions"] = {**permissions, "allow": allow + [r for r in ours["permissions"]["allow"] if r not in allow]}
    else:
        said.append("briefing: your --settings has a permissions value that is not an object (or allow that is not an array); the engine's and [permissions] rules were not added, so the agent will ask")
    if key := COMPACTION.get(asked.auto_compact):
        if {"autoCompactEnabled", "idleCompaction"}.isdisjoint(theirs):
            out.update(key)
        else:
            said.append(f"briefing: your --settings sets autoCompactEnabled or idleCompaction, so it decides how the session compacts; the role's auto-compact {asked.auto_compact} is not added")
    if off := ours.get("skillOverrides"):
        skills = theirs.get("skillOverrides", {})
        if not isinstance(skills, dict):
            said.append('briefing: your --settings has a skillOverrides value that is not an object; it is left as it is, and the role\'s "auto-mode-setup": "off" is not added, so Claude Code may offer /auto-mode-setup')
        else:
            out["skillOverrides"] = {**off, **skills}
            if "auto-mode-setup" in skills:
                said.append('briefing: your --settings sets skillOverrides "auto-mode-setup", so it decides whether /auto-mode-setup is offered; the role\'s "off" is not added')
    return out, tuple(said)


def _trusted(asked: Session, line: _Line, added: str = "") -> tuple[Change, ...]:
    """What Claude Code need not ask about in the role's own config file, by a consent that was given. THE PROJECT: for a role whose .agent-sandbox is approved, as to approve it and to start the role here is that consent (#448), while whoever starts a plain session
    is there to answer; and for a session in the background, which cannot ask. And asb's own directory, where it is ADDED: Claude Code asks of each that is not on record, and a yes holds for that session alone (measured, 2.1.358). The
    record is of what is below it too, so that a session that joins leaves no entry of its own."""
    from agent_sandbox.core.questions import Change
    why = "its .agent-sandbox is approved" if asked.role != "default" and asked.approved else "a --bg cannot ask" if line.background else ""
    project = Change(".claude.json", _trusts(asked.project), lambda at, _: f"could not record workspace trust for '{asked.project}' in {at}", f"recorded workspace trust for {asked.project} in role '{asked.role}' ({why})")
    own = Change(".claude.json", _trusts(added), lambda at, _: f"could not record asb's briefing directory, {added}, as trusted in {at}; Claude Code may ask about it",
                 f"recorded asb's briefing directory, {added}, as trusted by Claude Code in role '{asked.role}' (it holds /start)")
    return ((project,) if why else ()) + ((own,) if added else ())


def _trusts(directory: str) -> Callable[[bytes], bytes | None]:
    def to(text: bytes) -> bytes | None:
        """Nothing of another shape is replaced: it may be a file that is being written, with the login in it."""
        data = _object(text)
        projects = data.setdefault("projects", {})
        entry = projects.setdefault(directory, {}) if isinstance(projects, dict) else None
        if not isinstance(entry, dict):
            raise ValueError("its projects, or the entry of this one, is not an object")
        if entry.get("hasTrustDialogAccepted"):
            return None
        entry["hasTrustDialogAccepted"] = True
        return json.dumps(data).encode()
    return to


def trust_recorded(path, dirs):
    """Exit 0 when the config FILE records each of DIRS as trusted, else 1, printing
    `yes` or `no` for each, a line each, in order. An unreadable FILE records none."""
    try:
        data = _load_json(path)
    except (OSError, ValueError):
        data = None
    projects = data.get("projects") if isinstance(data, dict) else None
    entries = [projects.get(d) if isinstance(projects, dict) else None for d in dirs]
    recorded = [isinstance(e, dict) and bool(e.get("hasTrustDialogAccepted")) for e in entries]
    if all(recorded):
        return 0
    print("\n".join("yes" if r else "no" for r in recorded))
    return 1


def mark_trust(path, dirs):
    """Record each of DIRS as trusted in the config FILE, in one write, IN PLACE: the
    file is bind-mounted into a running launch, and a rename would leave the launch on
    the old one."""
    try:
        data = _load_json(path)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    projects = data.setdefault("projects", {})
    if not isinstance(projects, dict):
        projects = data["projects"] = {}
    for d in dirs:
        entry = projects.setdefault(d, {})
        if not isinstance(entry, dict):
            entry = projects[d] = {}
        entry["hasTrustDialogAccepted"] = True
    with open(path, "r+", encoding="utf-8") as fh:
        fh.seek(0)
        json.dump(data, fh)
        fh.truncate()
    return 0


# Claude Code's settings keys for automatic compaction (#438): all of it, or only idle.
_COMPACT_KEYS = ("autoCompactEnabled", "idleCompaction")


def merge_settings(ours, user, out):
    """The user's --settings (a path or inline JSON) with OUR hook entries appended,
    written to OUT.

    There is nothing to resolve: our contribution is hook entries, appended per event
    after theirs -- hook entries merge across settings levels, so a per-event union is
    what Claude Code itself does with two sources -- and the engine's own two
    permission rules (reading the briefing directory, writing the summary line) and
    the dot-file's [permissions] rules, permissions.allow entries, appended after
    theirs the same way (their deny and ask rules stand: Claude Code ranks them over
    allow) -- and our statusLine only when theirs has none: a status line of their own
    wins (#287) -- and our compaction key (a role's auto-compact, #438:
    autoCompactEnabled or idleCompaction) only when theirs sets neither of the two: a
    user who passes their own autoCompactEnabled or idleCompaction still decides how the
    session compacts, whichever of the two ours would have been -- and our skillOverrides
    entries (a role's `"auto-mode-setup": "off"`) into their skillOverrides object, per
    key: their other overrides are kept, an entry of theirs for the same key decides it
    (`auto-mode-setup-kept` is printed), and a skillOverrides that is not an object is
    left as it is with none of ours added (`skills-skipped`). Nothing else of theirs
    is read, rewritten or merged. A hooks shape we
    do not recognise is refused rather than coerced (list() of a dict would replace
    their data with its keys). A permissions that is not an object, or an allow that
    is not an array, is left exactly as it is and none of our rules is added: the
    hooks still go in, and `permissions-skipped` is printed so the shell can say the
    agent will ask. Prints `hooks-disabled` when their settings switch every hook
    off, so the hook can say the briefing will not arrive, and `compact-kept` when
    ours carried a compaction key that theirs displaced, so the shell can say the
    role's auto-compact is not added."""
    try:
        text = user.strip()
        if text.startswith("{"):
            theirs = json.loads(text)
        else:
            theirs = _load_json(os.path.expanduser(text))
        mine = json.loads(ours)
    except (OSError, ValueError) as exc:
        print(f"cannot read --settings: {exc}", file=sys.stderr)
        return 1
    if not isinstance(theirs, dict):
        print("refusing to merge --settings, leaving yours untouched: top level is not an object", file=sys.stderr)
        return 1
    hooks = theirs.get("hooks", {})
    if not isinstance(hooks, dict):
        print("refusing to merge --settings, leaving yours untouched: hooks is not an object", file=sys.stderr)
        return 1
    hooks = dict(hooks)
    for event, entries in mine["hooks"].items():
        existing = hooks.get(event, [])
        if not isinstance(existing, list):
            print(f"refusing to merge --settings, leaving yours untouched: hooks.{event} is not an array", file=sys.stderr)
            return 1
        # Order is cosmetic, not precedence: matching hooks run in parallel and these
        # events are context-only. Theirs reads first because it is theirs.
        hooks[event] = existing + entries
    merged = dict(theirs)
    merged["hooks"] = hooks
    if "statusLine" in mine and "statusLine" not in theirs:
        merged["statusLine"] = mine["statusLine"]
    compact_kept = any(k in theirs for k in _COMPACT_KEYS) and any(k in mine for k in _COMPACT_KEYS)
    if not any(k in theirs for k in _COMPACT_KEYS):
        merged.update((k, mine[k]) for k in _COMPACT_KEYS if k in mine)
    skills_kept = skills_skipped = False
    our_skills = mine.get("skillOverrides", {})
    if our_skills:
        their_skills = theirs.get("skillOverrides", {})
        if not isinstance(their_skills, dict):
            # Theirs stays as it was, as a permissions that is not an object does.
            skills_skipped = True
        else:
            # Per key, into their object: their other overrides are kept, and an entry
            # of theirs for one of our keys decides it.
            skills_kept = any(k in their_skills for k in our_skills)
            merged["skillOverrides"] = {**their_skills, **{k: v for k, v in our_skills.items() if k not in their_skills}}
    rules = mine.get("permissions", {}).get("allow", [])
    skipped = False
    if rules:
        perms = theirs.get("permissions", {})
        allow = perms.get("allow", []) if isinstance(perms, dict) else None
        if not isinstance(allow, list):
            # Not ours to coerce, and not worth the briefing: their value stays as it
            # was, no rule of ours is added, and the shell says the agent will ask.
            skipped = True
        else:
            perms = dict(perms)
            perms["allow"] = allow + [r for r in rules if r not in allow]
            merged["permissions"] = perms
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=2)
    if merged.get("disableAllHooks"):
        print("hooks-disabled")
    if skipped:
        print("permissions-skipped")
    if compact_kept:
        print("compact-kept")
    if skills_kept:
        print("auto-mode-setup-kept")
    if skills_skipped:
        print("skills-skipped")
    return 0


def serve_result(path):
    """A turn of --serve, from its output FILE (`-p --output-format json`, #456): a
    first line of what the result says of the context -- `window=N` (the main model's
    contextWindow: of the models in modelUsage, the one with the most input), `maxout=N`
    (its maxOutputTokens) and `reason=WORD` (terminal_reason), each only when the result
    has it -- then the result's text, what a text-format turn would have printed. Exits
    1 when FILE is not such a result, which the hook then prints as it is."""
    with open(path, "rb") as fh:
        raw = fh.read(16 * 1024 * 1024)
    try:
        res = json.loads(raw.decode("utf-8"))
    except ValueError:
        print("serve-result: not a JSON result", file=sys.stderr)
        return 1
    if not isinstance(res, dict) or "result" not in res and "terminal_reason" not in res:
        print("serve-result: not a JSON result", file=sys.stderr)
        return 1

    def num(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and 0 < v < 10**15 else None

    words, best, most = [], None, -1
    usage = res.get("modelUsage")
    if isinstance(usage, dict):
        for model in usage.values():
            if not isinstance(model, dict):
                continue
            n = sum(num(model.get(k)) or 0 for k in ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"))
            if num(model.get("contextWindow")) and n > most:
                best, most = model, n
    if best is not None:
        words.append(f"window={best['contextWindow']}")
        if num(best.get("maxOutputTokens")):
            words.append(f"maxout={best['maxOutputTokens']}")
    reason = res.get("terminal_reason")
    if isinstance(reason, str) and reason.replace("_", "").isalnum() and len(reason) <= 64:
        words.append(f"reason={reason}")
    text = res.get("result")
    print(" ".join(words))
    if isinstance(text, str) and text:
        print(text)
    return 0


def _opts(argv, names):
    """`--name VALUE` pairs among ARGV, and the positional rest."""
    opts, rest, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--") and a[2:] in names and i + 1 < len(argv):
            opts[a[2:]] = argv[i + 1]
            i += 2
        else:
            rest.append(a)
            i += 1
    return opts, rest


USAGE = (__doc__ or "").split("\n\n")[2]


def main(argv):
    if not argv:
        print(USAGE, file=sys.stderr)
        return 2
    cmd, args = argv[0], argv[1:]
    opts, rest = _opts(args, {"ours", "user", "out"})
    try:
        if cmd in ("trust-recorded", "mark-trust") and len(rest) >= 2 and not opts:
            fn = trust_recorded if cmd == "trust-recorded" else mark_trust
            return fn(rest[0], rest[1:])
        if cmd == "serve-result" and len(rest) == 1 and not opts:
            return serve_result(rest[0])
        if cmd == "merge-settings" and not rest and {"ours", "user", "out"} <= opts.keys():
            return merge_settings(opts["ours"], opts["user"], opts["out"])
    except OSError as exc:
        print(f"{cmd}: {exc}", file=sys.stderr)
        return 1
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
