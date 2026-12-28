"""The notes of a .agent-sandbox (#504, Stage 4c): what the review says of the file beside its text.

A note is a function of the file's lines and of the FACTS. The notes of a file are those of its
lines, in the lines' order; a note of several lines stands where the first of them does. That is the
order of printing alone: which line holds is core.policy's."""

from __future__ import annotations

import dataclasses
import os
import re
from collections.abc import Callable, Iterator, Mapping

from ..core import agent, remote, tilde
from ..core.contract import HOST, Contract
from ..core.document import squash
from ..core.policy import Entry, Header, Policy
from ..core.text import BLANKS, awk_fields, fnmatch, realpath_s
from ..core.values import agent_port, denies, not_connected, permission_rule, project_path, ssh_host, under

INFO, WARNING, REFUSED = "info", "warning", "refused"

# the channels whose content an agent follows as its user's own
_INSTRUCTIONS = ("instructions", "settings", "skills", "agents", "workflows", "plugins")
# the keys that take one of a few words; `1` and `0` are `on` and `off`
_WORDS = {("net", "mode"): "proxy|strict|open|none", ("net", "hosts"): "allowlist|public", ("net", "retrieve-only"): "on|off",
          ("net", "git"): "allow|fetch|refuse", ("seccomp", "mode"): "on|off", ("briefing", "mode"): "on|off", ("gpu", "mode"): "on|off"}
_SLUG = re.compile(r"\{slug(?::([^}]+))?\}")


@dataclasses.dataclass(frozen=True, slots=True)
class Note:
    """STOPS: the file cannot be approved."""

    kind: str
    text: str
    stops: bool = False


@dataclasses.dataclass(frozen=True, slots=True)
class Facts:
    """What a note needs beside the file."""

    project: str
    home: str
    state: str  # asb's state directory
    contracts: Mapping[str, Contract]  # the installed profiles', by name
    script: Callable[..., str]  # core.external.profile.said, in the user's environment
    invoked: str = "asb"
    chosen: str = ""  # the profile that the line chose
    inside: bool = False  # inside a sandbox, where there is no gate and no record


def notes(p: Policy, facts: Facts) -> list[Note]:
    """P's, whose profiles are FACTS' contracts."""
    return list(_Notes(p, facts).all())


def _ours(kind: str, text: str, *values: object, stops: bool = False) -> Note:
    return Note(kind, ".agent-sandbox: " + text % values, stops)


def _in(e: Entry) -> str:
    """The section that E is written in."""
    return "[%s]" % e.section if e.glob == "*" else "[%s:%s]" % (e.section, e.glob)


def _whom(e: Entry) -> str:
    return "every role" if e.glob == "*" else "the roles " + e.glob


class _Notes:
    def __init__(self, p: Policy, facts: Facts) -> None:
        self.p, self.facts = p, facts
        self.entries = [x for x in p.lines if isinstance(x, Entry)]
        self.remotes = {r.name: r for r in remote.read(p)}
        self.channels: list[tuple[str, str, str]] | None = None

    def all(self) -> Iterator[Note]:
        of = {"allow": self.host, "deny": self.host, "ssh": self.ssh, "permissions": self.permission, "env": self.env, "net": self.word,
              "seccomp": self.word, "gpu": self.gpu, "briefing": self.briefing, "serve": self.serve, "agent": self.agent,
              "connect": self.connect, "preset": self.a_profiles, "channel": self.a_profiles}
        left = dict(self.remotes)
        for x in self.p.lines:
            for text in x.said:
                yield _ours(WARNING, "%s", text)
            if isinstance(x, Header) and x.name == "remote" and x.glob in left:
                yield from self.remote(left.pop(x.glob))
            elif isinstance(x, Entry) and x.section in self.p.profiles:
                yield from self.profile(x)
            elif isinstance(x, Entry) and x.section in of:
                yield from of[x.section](x)

    def like(self, e: Entry, *key: str) -> list[Entry]:
        """The lines of E's section, of the same glob; of KEY alone, if given."""
        return [x for x in self.entries if (x.section, x.glob) == (e.section, e.glob) and (not key or x.key in key)]

    # --- a line by itself ---

    def host(self, e: Entry) -> Iterator[Note]:
        if not HOST.fullmatch(e.value):
            yield Note(WARNING, ".agent-sandbox allow: bad host '%s'; ignoring" % e.value) if e.section == "allow" else \
                _ours(WARNING, "%s bad host '%s'; ignoring", _in(e), e.value)
        elif e.section == "allow":
            yield _ours(INFO, "%s %s: reachable for %s (this project's allowlist)", _in(e), e.value, _whom(e))
        else:
            but = ""
            for name, c in self.facts.contracts.items():
                if own := [h for h in c.allow if denies(e.value, h)]:
                    but += "; not under the profile %s, whose own %s %s it would take: a launch there leaves it out" % (
                        name, "hosts" if own[1:] else "host", ", ".join(own))
            yield _ours(INFO, "%s %s: refused for %s, whatever the allowlist and hosts = public%s", _in(e), e.value, _whom(e), but)

    def ssh(self, e: Entry) -> Iterator[Note]:
        if not ssh_host(e.value):
            yield _ours(WARNING, "%s bad host '%s' (a hostname, user@host, or ~/.ssh/config alias); ignoring", _in(e), e.value)
            return
        yield _ours(INFO, "%s %s: SSH to it as you, signed with your key through the broker, for %s; [net] git and retrieve-only do not reach into it: "
                    "a push over SSH to a remote on it is possible where the account allows%s", _in(e), e.value, _whom(e),
                    "; %s is the remote %s of this file, [remote:%s]" % ((e.value,) * 3) if e.value in self.remotes else "")

    def permission(self, e: Entry) -> Iterator[Note]:
        if permission_rule(e.value):
            yield _ours(INFO, "%s %s: a permission rule the agent gets without asking you, for %s", _in(e), e.value, _whom(e))
        else:
            yield _ours(WARNING, "%s bad rule '%s' (a tool name, or Tool(specifier), as the agent's settings take it); ignoring", _in(e), e.value)

    def env(self, e: Entry) -> Iterator[Note]:
        if e.key == "refuse":
            yield _ours(WARNING, "[env] -%s: a project's file only forwards; refusing a variable is a profile's. Ignoring", e.value)
        elif e.key == "set":
            name, _, value = e.value.partition("=")
            sets = [n for n, c in self.facts.contracts.items() if c.project_env]
            others = [n for n in self.facts.contracts if n not in sets]
            if not sets:
                yield _ours(WARNING, "[env] %s = ...: a project's file only forwards; setting a variable is a profile's. Ignoring", name)
            else:
                yield _ours(INFO, "%s %s = %s: sets %s inside, for %s, under the profile %s%s", _in(e), name, value, name, _whom(e), ", ".join(sets),
                            "; ignored under %s, where a project's file only forwards" % ", ".join(others) if others else "")

    def word(self, e: Entry) -> Iterator[Note]:
        if e.key == "agent-port":
            yield from self.port(e)
        if (e.section, e.key) not in _WORDS or not e.value or e.key != "hosts" and self.like(e, e.key)[-1] is not e:
            return  # the last: one that a later line of its section replaces holds for no role
        words, value = _WORDS[e.section, e.key], {"0": "off", "1": "on"}.get(e.value, e.value)
        if value not in words.split("|"):
            yield _ours(WARNING, "%s %s '%s' unknown (%s); ignoring", _in(e), e.key, e.value, words)
        elif value == "open":
            yield _ours(INFO, "%s mode = open: the egress allowlist is off, for %s", _in(e), _whom(e))
        elif value == "public":
            yield _ours(INFO, "%s hosts = public: every public host is reachable, for %s; the allowlist does not apply (localhost, the LAN and [deny] stay refused)", _in(e), _whom(e))
        elif e.section == "seccomp" and value == "off":
            yield _ours(INFO, "seccomp mode 'off': the default-deny syscall filter is off for this project")

    def port(self, e: Entry) -> Iterator[Note]:
        port = agent_port(e.value)
        if e.value == "none":
            return
        if port is None:
            yield _ours(REFUSED, "%s agent-port = %s: not a port (PORT, or ADDR:PORT with ADDR an IPv4 address of this host or 0.0.0.0 for every one; "
                        "the port 1024-65535; or none); a launch refuses it", _in(e), e.value)
            return
        where = "the host's 127.0.0.1:" + port
        if port.startswith("0.0.0.0:"):
            where = port + " -- every address of this host, reachable from the network (the host's firewall is yours)"
        elif ":" in port:
            where = port + " -- that address of this host, reachable from wherever it is (the host's firewall is yours)"
        yield _ours(INFO, "%s agent-port = %s: (strict) published, for %s, at %s", _in(e), e.value, _whom(e), where)

    def gpu(self, e: Entry) -> Iterator[Note]:
        if e.key != "devices":
            yield from self.word(e)
            return
        nodes = awk_fields(e.value)
        if nodes:
            yield _ours(INFO, "%s devices: only these GPU device nodes are passed in, for %s, in place of the default list: %s", _in(e), _whom(e), e.value)
        else:
            yield _ours(INFO, "%s devices: no GPU device node is passed in, for %s", _in(e), _whom(e))
        card = any(re.match("/dev/nvidia[0-9]", x) or any(fnmatch("/dev/nvidia%d" % n, x) for n in range(10)) for x in nodes)
        missing = [d for d in ("/dev/nvidiactl", "/dev/nvidia-uvm") if not any(fnmatch(d, x) for x in nodes)]
        if card and missing:
            yield _ours(INFO, "%s devices names an NVIDIA card without %s: CUDA needs /dev/nvidiactl and /dev/nvidia-uvm (and /dev/nvidia-uvm-tools) as well",
                        _in(e), " ".join(missing))

    def briefing(self, e: Entry) -> Iterator[Note]:
        v, whom, good = e.value, _whom(e), project_path(e.value)
        bad = "%s %s '%s' is not a path in the project (relative to it, no '..'); a launch of %s %s"
        if e.key == "mode":
            yield from self.word(e)
        elif e.key == "start":
            yield _ours(INFO, "%s start, for %s: its first turn at every start is the text of %s (not under --serve, --exec or a verb). It widens nothing", _in(e), whom, v) \
                if good else _ours(REFUSED, bad, _in(e), e.key, v, whom, "refuses")
        elif e.key == "context":
            yield _ours(INFO, "%s context, for %s: their agent's profile keeps %s (and %s.level) current with how full the role's context is, where it can write. It widens nothing",
                        _in(e), whom, v, v) if good else _ours(WARNING, bad, _in(e), e.key, v, whom, "writes no context file")
        elif e.key == "asking":
            yield _ours(INFO, "%s asking, for %s: their agent's profile keeps %s there from when the role asks the user something in its pane to its next hook event after the answer, "
                        "where it can write. It widens nothing", _in(e), whom, v) if good else _ours(WARNING, bad, _in(e), e.key, v, whom, "writes no asking file")

    # --- several lines together ---

    def serve(self, e: Entry) -> Iterator[Note]:
        if self.like(e)[0] is not e:
            return
        said = {x.key: x.value for x in self.like(e)}
        watch, prompt = said.get("watch", ""), said.get("prompt", "")
        for key, v in ("watch", watch), ("prompt", prompt):
            if key == "watch" and not v:
                yield _ours(REFUSED, "%s has no 'watch = PATH'; --serve refuses for %s until it has both watch and prompt", _in(e), _whom(e))
            elif v and not project_path(v):
                yield _ours(REFUSED, "%s %s '%s' is not a path in the project (relative to it, no '..'); --serve refuses for %s", _in(e), key, v, _whom(e))
        if project_path(watch) and not prompt:
            yield _ours(INFO, "%s, for %s: watch only -- the watcher on %s is enforced, the role is not served (no prompt: --serve refuses). It widens nothing", _in(e), _whom(e), watch)
        elif project_path(watch) and project_path(prompt):
            yield _ours(INFO, "%s, for %s: `asb --role ROLE --serve CMD` holds the role's launch on the host and, at each change to %s, runs one turn of the role's session in its sandbox, "
                        "told the text of %s; the role's session id goes to .asb/coord/ROLE/session. It widens nothing", _in(e), _whom(e), watch, prompt)

    def remote(self, r: remote.Remote) -> Iterator[Note]:
        if r.twice:
            yield _ours(REFUSED, "[remote:%s] is written more than once: the file is unusable, and cannot be approved, until one is renamed or removed", r.name, stops=True)
            return
        for kind, text in r.said:
            yield _ours(kind, "[remote:%s] %s", r.name, text)
        if not any(e.section == "ssh" and e.value == r.name for e in self.entries):
            yield _ours(INFO, "[remote:%s]: no [ssh] line names %s, so no role reaches it yet", r.name, r.name)
        if r.usable:
            yield _ours(INFO, "[remote:%s]: a sandboxed login on %s as %s, set up by %s --setup-remote %s", r.name,
                        r.host + (r.ssh_port and ":" + r.ssh_port), r.account or "the ssh user", self.facts.invoked, r.name)
        else:
            yield _ours(REFUSED, "[remote:%s]: unusable as written, for the reasons above; %s --setup-remote %s refuses it", r.name, self.facts.invoked, r.name)

    def a_profiles(self, e: Entry) -> Iterator[Note]:
        if self.like(e)[0] is e:
            yield _ours(WARNING, "[%s:%s] is a profile's%s, not a project's: ignoring (a project %smoves a channel with [connect])", e.section, e.glob,
                        *((" channel table", "") if e.section == "channel" else ("", "picks a preset with [sandbox] preset, and ")))

    def profile(self, e: Entry) -> Iterator[Note]:
        c = self.facts.contracts[e.section]
        if e.key not in c.project_keys:
            yield _ours(WARNING, "[%s] key '%s' is not one this profile reads; ignoring", e.section, e.key)
        if self.like(e)[0] is e:
            for x in self.facts.script(c.directory, "profile_trust_notes", self.facts.project, *("%s=%s" % (y.key, y.value) for y in self.like(e))).split("\n"):
                kind, tab, text = x.partition("\t")
                if x:
                    yield _ours(kind, "%s", text) if tab and kind in (WARNING, REFUSED) else _ours(INFO, "%s", x)

    # --- [agent] ---

    def agent(self, e: Entry) -> Iterator[Note]:
        at, whom, v = "%s %s = %s" % (_in(e), e.key, e.value), _whom(e), e.value
        if e.key in agent.LEVELS:
            if agent.takes(e.key, v):
                yield _ours(INFO, "%s: %s", at, _level(e.key, v, whom))
            else:
                yield _ours(REFUSED, "%s: not %s -- %s%s; a launch refuses it", at, "an effort level" if e.key == "effort" else "a value",
                            "" if e.key.startswith("context") else "one of ", agent.LEVELS[e.key], stops=True)
        elif e.key == "account" and v == "-":
            yield _ours(INFO, "%s: %s run on the agent's base, your own login, whatever a weaker line or the defaults say", at, whom)
        elif e.key == "account":
            yield _ours(INFO, "%s: %s run on the account '%s' -- its directory %s/AGENT/accounts/%s/ is the agent's state directory, holding its login, shared read-write by every role on that "
                        "account in every project; a launch is refused while it is missing (log it in with asb --agent AGENT --account %s --login)", at, whom, v,
                        tilde(self.facts.state, self.facts.home), v, v)
        elif e.key == "accounts":
            yield _ours(INFO, "%s: %s may be moved to %s by a restart marker of the Supervisor's (account=NAME), at the user's word, besides back to the account they were launched on; until the "
                        "next asb --roles, which starts from the line and the file again", at, whom, ", ".join("the base" if x == "-" else "'%s'" % x for x in v.split(" ")))
        else:
            yield from self.command(e, at)
        # among sections with a role the later line holds, also over the role's exact name
        same = [x for x in self.entries if (x.section, x.key) == ("agent", e.key) and x.glob != "*" and fnmatch(e.glob, x.glob)]
        if same and not _pattern(e.glob) and _pattern(same[-1].glob):
            x = same[-1]
            yield _ours(WARNING, "%s: role %s takes the later %s %s = %s instead (among suffixed sections the later line wins); put %s after it to keep its own",
                        at, e.glob, _in(x), x.key, x.value, _in(e))

    def command(self, e: Entry, at: str) -> Iterator[Note]:
        word, *args = awk_fields(e.value)
        name = word.rpartition("/")[2]
        yield _ours(INFO, "%s: the agent of %s is %s (%s), %s", at, _whom(e), word, "the profile %s, installed here" % name if name in self.facts.contracts
                    else "no profile %s is installed here; it may be where the roles run" % name,
                    "always given the native arguments: " + " ".join(args) if args else "with no fixed arguments")
        for flag in re.findall(r"(?<!\S)--(?:permission-mode[ =]bypassPermissions|dangerously-skip-permissions)(?!\S)", " ".join(args))[:1]:
            yield _ours(INFO, "%s command: %s turns off the agent's own permission prompts, for %s: inside the sandbox it does whatever the sandbox's policy allows without asking you",
                        _in(e), flag.replace("=", " "), _whom(e))

    # --- [connect] ---

    def connect(self, e: Entry) -> Iterator[Note]:
        home, project = self.facts.home, self.facts.project
        key, _, rest = e.value.partition("=")
        key, (mode, *source) = key.strip(BLANKS), awk_fields(rest)[:3] or [""]
        sandbox = next((x for x in reversed(source) if x.startswith("sandbox:")), "")
        follows = next((realpath_s(project, _at_home(x[8:], home)) for x in reversed(source) if x.startswith("outside:") and x[8:]), "")
        path = realpath_s(project, _at_home(key, home)) if "/" in key else ""
        for name, c in self.facts.contracts.items():
            for x in (path, follows):
                if x and c.base.path and self.facts.chosen in ("", name) and (why := not_connected(x, c.base.path, c.accounts.files)):
                    yield Note(REFUSED, "connect: '%s': %s (profile %s); a launch refuses the line." % (e.value, why, name))
        if not path:
            key = squash(key)  # a channel's name, as a launch takes it
            if sandbox and key in _INSTRUCTIONS:
                yield Note(INFO, "connect: '%s = %s %s': what that role's agent wrote into its %s becomes what this sandbox reads as yours -- loaded into every session, "
                           "trusted like your own configuration." % (key, mode, sandbox, key))
            return
        if self.channels is None:
            self.channels = list(self.channel_paths())
        inside = max((x for x in self.channels if under(path, x[2])), key=lambda x: len(x[2]), default=None)
        holds = ["'%s' (%s)" % x[1:] for x in self.channels if x[2] != path and under(x[2], path)]
        if inside:
            yield Note(INFO, "connect: '%s' overlaps the %s profile's channel '%s' ('%s'); the path declaration wins there, whatever the channel's mode." % (key, *inside))
            if sandbox and inside[1] in _INSTRUCTIONS:
                yield Note(INFO, "connect: '%s = %s %s': what that role's agent wrote there becomes what this sandbox reads as yours." % (key, mode, sandbox))
        if holds:
            yield Note(INFO, "connect: '%s' contains the channels %s; bound by depth, each keeps its own mode inside it. To move a channel, set its mode." % (key, ", ".join(holds)))
        if not inside and not holds and path != home and under(path, home) and not under(path, project):
            yield Note(INFO, "connect: '%s' is under your home directory, which is empty inside the sandbox: this %s" % (
                key, "is sandbox-only storage at '%s', and your real one stays hidden." % path if mode == "own" else
                "puts what %s has of it there, at %s." % (sandbox, mode) if sandbox and not follows else "puts your real '%s' there, at %s." % (follows or path, mode)))
        if follows:
            yield Note(INFO, "connect: '%s' follows '%s' outside, not the path of the same name; under --preset native it is not bound at all." % (key, follows))
        if not key.endswith("/") and os.path.isfile(follows or path):
            # a link that is the home, the project or above them is no way that a role can change
            links = not follows and any(os.path.islink(x) and not under(home, x) and not under(project, x) for x in _ways(path))
            yield Note(INFO, "connect: '%s' is a file%s%s" % (
                key, " reached through a symbolic link. The file it leads to is bound over, so that file cannot be deleted or renamed from inside the sandbox; "
                "a link on its way, in a directory the role can write, can be." if links else ". It is bound over, so it cannot be deleted or renamed from inside the sandbox.",
                " And copy-on-write on a file is copy: overlayfs cannot stack on a single file." if mode == "copy-on-write" else ""))

    def channel_paths(self) -> Iterator[tuple[str, str, str]]:
        """(PROFILE, CHANNEL, PATH) of each channel's paths, but those that a script gives no name for."""
        for name, c in self.facts.contracts.items():
            for channel, x in ((ch.name, x) for ch in c.channels for x in ch.paths):
                slugs = {m[0]: self.facts.script(c.directory, "profile_slug", os.path.realpath(_at_home(m[1], self.facts.home)) if m[1] else self.facts.project)
                         for m in _SLUG.finditer(x.path)}
                path = x.path
                for slug, s in slugs.items():
                    path = path.replace(slug, s)
                if all(s and "/" not in s for s in slugs.values()):
                    yield name, channel, path


def _level(key: str, v: str, whom: str) -> str:
    """What the value V of KEY, one of [agent]'s levels, means."""
    none = v == "-"
    if key == "effort":
        return whom + (" run at their agent's own effort level, whatever a weaker line says" if none else
                       " run at the effort level %s, given to their agent by its profile (profile_effort_args) before the agent's own arguments" % v)
    if key == "auto-compact":
        return whom + (" run with their agent's own default for compaction, whatever a weaker line says, and not the default for a role (off)" if none else
                       " run with auto-compact %s, given to their agent by its profile (profile_auto_compact_args) in the briefing's settings" % v)
    level = key.removeprefix("context-")
    if none:
        return "%s never reach the context level %s, whatever a weaker line or the default says" % (whom, level)
    return "the context file of %s says %s once %s" % (whom, level, v + " of the stop is used" if level == "plan" else v + " tokens or fewer are left before the stop")


def _pattern(glob: str) -> bool:
    return bool(set(glob) & set("*?["))


def _at_home(x: str, home: str) -> str:
    return home + x[1:] if x == "~" or x.startswith("~/") else x


def _ways(path: str) -> Iterator[str]:
    """PATH, and each directory above it but the root."""
    while path != "/":
        yield path
        path = os.path.dirname(path)
