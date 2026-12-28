"""What a .agent-sandbox SAYS (#504, Stage 4a): each line of core.document's given its
meaning, once. The engine asks it (dotfile/bridge.py); --init reads a file by it itself.

THE GRAMMAR is one table, SECTIONS: what a section's suffix is, how a line of it splits,
which keys it takes, and for each key whether a later line replaces an earlier one or adds
to it, and what its value must be. What lines mean TOGETHER is in it too (Key.clears, .none,
.home), so that no reader of a policy has a rule of its own.

A POLICY IS TOTAL: every line of the file that says something is in Policy.lines once, in
file order, as a Header, an Entry, or an Unread line; blank lines, comments and @owner lines
(the document's) are not in it. An approval can so be over all the file says, what this
version does not know included.

A VIEW is what applies to one role (Policy.for_role) or to the review (Policy.everyone), in
the order it applies.

A LINE WHOSE VALUE IS NONE OF ITS KEY'S IS NO LINE: it is Unread, the review says why, and what
stood before it holds. So whoever asks a view meets no such value. A port that is none stays a
line, which a launch refuses; `[conda] write` takes any word, of which `1` alone is yes."""

from __future__ import annotations

import dataclasses
import enum
import re
from collections.abc import Callable, Iterable, Mapping

from . import Refused
from .document import Document, Line, squash
from .syntax import extglob
from .text import and_list, awk_fields, fnmatch
from .values import HOST, VARIABLE, not_a_node, permission_rule, ssh_host

LIST = ""  # the key of a list's entries: the line is the value

PRESETS = ("isolated", "inherit", "shared")
# the words of two of [agent]'s levels (core/agent.py)
EFFORT_LEVELS = "low medium high xhigh max"
AUTO_COMPACT_VALUES = "on off idle-off"

REMOTE = re.compile(r"[A-Za-z0-9._-]+")
_CHANNEL = re.compile(r"[a-z][a-z0-9_-]*")


class _Bad(Exception):
    """A line, or a header, that is none, and why: in the review's words."""


class _Unknown(_Bad):
    """A line whose value is no word of its key's."""


class Suffix(enum.Enum):
    """What the part after the `:` is to a section, and the order its lines apply in."""

    NONE = "takes none"
    OVER = "a role glob: its lines apply after every unsuffixed one, whatever the file's order"
    KEPT = "a role glob: its lines apply in the file's order, among the unsuffixed ones"
    NAME = "no role glob but the section's own name, which it must have"


class Take(enum.Enum):
    ONE = "a later line replaces an earlier one"
    MANY = "each line adds"


# A value, and the section it stands in (as [NAME] or [NAME:GLOB]), to the value kept and
# what to say of it all the same; _Bad for none.
type Check = Callable[[str, str], tuple[str, tuple[str, ...]]]


@dataclasses.dataclass(frozen=True, slots=True)
class Key:
    take: Take
    check: Check | None = None
    words: tuple[str, ...] = ()  # those that it takes, where they are a few
    judge: Check | None = None  # the same, but of a project's file alone: what a profile's own says is its contract's to judge (core/contract.py)
    clears: tuple[str, ...] = ()  # the section's keys whose earlier lines hold no more
    none: str | None = None  # the value that says "none", as if no line gave the key
    home: bool = False  # a leading `~` is the home


@dataclasses.dataclass(frozen=True, slots=True)
class Grammar:
    """A section's. SPLIT: a line of [NAME] as (KEY, VALUE)."""

    suffix: Suffix
    keys: Mapping[str, Key]
    split: Callable[[str, Line], tuple[str, str]]
    bare: bool = False  # its header says something with no line under it (Header.says)
    profiles_own: bool = False  # a profile's own file has it, a project's does not
    # Transitional, until Stage 5a: bash keeps this section's role lines aside and reads
    # them for the launch's role alone, so what is wrong with one is said then, last.
    aside: bool = False


def _whole(name: str, x: Line) -> tuple[str, str]:
    return LIST, x.norm


def _pair(name: str, x: Line, says: str = "key = value") -> tuple[str, str]:
    if "=" not in x.norm:
        raise _Bad("[%s] expects '%s', ignoring: %s" % (name, says, x.norm))
    return x.key, x.value


def _connect(name: str, x: Line) -> tuple[str, str]:
    _pair(name, x, "channel = mode [source] [scope]")
    return LIST, x.norm


def _env(name: str, x: Line) -> tuple[str, str]:
    """`-NAME` refuses a variable, `NAME = VALUE` sets it, any other line forwards."""
    if x.norm[0] == "-":
        v = squash(x.norm[1:])
        if not VARIABLE.fullmatch(v):
            raise _Bad("[env] '%s' does not name a variable; ignoring" % x.norm)
        return "refuse", v
    if "=" in x.norm:
        if not VARIABLE.fullmatch(x.key):
            raise _Bad("[env] '%s' is not a variable name; ignoring: %s" % (x.key, x.norm))
        return "set", "%s=%s" % (x.key, x.value)
    return "forward", x.norm


def account_name_ok(v: str) -> bool:
    """Is V an account's name: a letter or digit of any alphabet, in every locale, then
    those, `.`, `_` and `-`, 200 characters at most? (Every other name is ASCII.)"""
    return v[:1].isalnum() and all(c.isalnum() or c in "._-" for c in v) and len(v) <= 200


_ACCOUNT = "not an account name (a letter or digit, then letters, digits, '.', '_' or '-'), nor '-', the base; ignoring"


def _account(v: str, where: str) -> tuple[str, tuple[str, ...]]:
    if v != "-" and not account_name_ok(v):
        raise _Bad("[agent] account = %s: %s" % (v, _ACCOUNT))
    return v, ()


def _accounts(v: str, where: str) -> tuple[str, tuple[str, ...]]:
    names = awk_fields(v)
    if not names:
        raise _Bad("[agent] accounts names no account (accounts = NAME..., - for the base); ignoring")
    bad = ", ".join("'%s'" % x for x in names if x != "-" and not account_name_ok(x))
    if bad:
        raise _Bad("[agent] accounts = %s: %s %s the line" % (v, bad, _ACCOUNT))
    return " ".join(names), ()


def _devices(v: str, where: str) -> tuple[str, tuple[str, ...]]:
    """The nodes under /dev/; any other word is said and left out, the rest stand."""
    kept, said = [], []
    for x in awk_fields(v):
        if why := not_a_node(x):
            said.append("%s devices '%s': %s; ignoring it" % (where, x, why[1]))
        else:
            kept.append(x)
    return " ".join(kept), tuple(said)


def _some(key: str, what: str, form: str) -> Check:
    """A value that is there; FORM, what one looks like."""
    def check(v: str, where: str) -> tuple[str, tuple[str, ...]]:
        if not v:
            raise _Bad("[agent] %s names no %s (%s = %s); ignoring" % (key, what, key, form))
        return v, ()
    return check


def _unsuffixed(name: str, key: str, what: str) -> Check:
    """KEY is of [NAME] alone, for every role."""
    def check(v: str, where: str) -> tuple[str, tuple[str, ...]]:
        if where != "[%s]" % name:
            raise _Bad("%s %s -- %s is a key of the unsuffixed [%s] only; ignoring" % (where, key, what, name))
        return v, ()
    return check


def spelled(v: str) -> str:
    """The word that V stands for: `1` and `0` are `on` and `off`."""
    return {"1": "on", "0": "off"}.get(v, v)


def _word(key: str, words: str) -> Check:
    """KEY takes one of WORDS. With no value it is the default, as if it had no line at all."""
    def judge(v: str, where: str) -> tuple[str, tuple[str, ...]]:
        if v and spelled(v) not in words.split("|"):
            raise _Unknown("%s %s '%s' unknown (%s); ignoring" % (where, key, v, words))
        return v, ()
    return judge


def _each(good: Callable[[str], object], says: str) -> Check:
    """A list's line is a value that is GOOD; else SAYS, of the section and the line, why it is none."""
    def judge(v: str, where: str) -> tuple[str, tuple[str, ...]]:
        if not good(v):
            raise _Bad(says.format(where=where, v=v))
        return v, ()
    return judge


def _env_name(v: str, where: str) -> tuple[str, tuple[str, ...]]:
    if "/" in v or v in (".", ".."):
        raise _Bad("%s name '%s' is not the name of an environment (one by its path: prefix = PATH); ignoring" % (where, v))
    return v, ()


_ONE, _MANY = Key(Take.ONE), Key(Take.MANY)
_LINES = {LIST: _MANY}


def _one_of(key: str, words: str, check: Check | None = None) -> Key:
    return Key(Take.ONE, check, tuple(words.split("|")), _word(key, words))


def _list_of(good: Callable[[str], object], says: str) -> dict[str, Key]:
    return {LIST: Key(Take.MANY, judge=_each(good, says))}


SECTIONS: dict[str, Grammar] = {
    "sandbox": Grammar(Suffix.KEPT, {
        "preset": _ONE, "role": Key(Take.ONE, _unsuffixed("sandbox", "role", "the default role"))}, _pair),
    "connect": Grammar(Suffix.KEPT, _LINES, _connect),
    "allow": Grammar(Suffix.OVER, _list_of(HOST.fullmatch, "allow: bad host '{v}'; ignoring"), _whole, aside=True),
    "deny": Grammar(Suffix.OVER, _list_of(HOST.fullmatch, "{where} bad host '{v}'; ignoring"), _whole, aside=True),
    "env": Grammar(Suffix.OVER, {"forward": _MANY, "set": _MANY, "refuse": _MANY}, _env, aside=True),
    "conda": Grammar(Suffix.OVER, {
        # one environment, by its name or by its prefix: the later line, of either
        "name": Key(Take.ONE, judge=_env_name, clears=("prefix",)),
        "prefix": Key(Take.ONE, clears=("name",), none="-"),
        "write": _ONE, "pkgs": Key(Take.ONE, home=True), "base": _one_of("base", "host|sandbox")}, _pair, aside=True),
    "net": Grammar(Suffix.OVER, {
        "mode": _one_of("mode", "proxy|strict|open|none"), "retrieve-only": _one_of("retrieve-only", "on|off"), "hosts": _one_of("hosts", "allowlist|public"), "git": _one_of("git", "allow|fetch|refuse"),
        # a port that is none stays a line: a launch refuses it
        "host-port": _MANY, "agent-port": _MANY}, _pair, aside=True),
    "gpu": Grammar(Suffix.OVER, {"mode": _one_of("mode", "on|off"), "devices": Key(Take.ONE, _devices)}, _pair, aside=True),
    "ssh": Grammar(Suffix.OVER, _list_of(ssh_host, "{where} bad host '{v}' (a hostname, user@host, or ~/.ssh/config alias); ignoring"), _whole, aside=True),
    "permissions": Grammar(Suffix.OVER, _list_of(permission_rule, "{where} bad rule '{v}' (a tool name, or Tool(specifier), as the agent's settings take it); ignoring"), _whole, aside=True),
    "briefing": Grammar(Suffix.KEPT, {
        "mode": _one_of("mode", "on|off", _unsuffixed("briefing", "mode", "the briefing's mode")),
        "file": _ONE, "start": _ONE, "context": _ONE, "asking": _ONE}, _pair, bare=True),
    "serve": Grammar(Suffix.KEPT, {"watch": _ONE, "prompt": _ONE}, _pair),
    "agent": Grammar(Suffix.OVER, {
        "command": Key(Take.ONE, _some("command", "agent", "AGENT [ARGS]")),
        "account": Key(Take.ONE, _account), "accounts": Key(Take.ONE, _accounts),
        "effort": Key(Take.ONE, _some("effort", "level", EFFORT_LEVELS + ", or - for none")),
        "auto-compact": Key(Take.ONE, _some("auto-compact", "value", AUTO_COMPACT_VALUES + ", or - for none")),
        "context-plan": Key(Take.ONE, _some("context-plan", "value", "PERCENT%, or - for none")),
        "context-rescue": Key(Take.ONE, _some("context-rescue", "value", "TOKENS, or - for none"))}, _pair),
    "share-memory": Grammar(Suffix.NONE, {LIST: Key(Take.MANY, home=True)}, _whole, bare=True),
    "seccomp": Grammar(Suffix.NONE, {"mode": _one_of("mode", "on|off")}, _pair),
    "overlay": Grammar(Suffix.NONE, {"mode": _ONE}, _pair),
    "remote": Grammar(Suffix.NAME, _LINES, _whole, bare=True),
    "channel": Grammar(Suffix.NAME, _LINES, _whole, profiles_own=True),
    "preset": Grammar(Suffix.NAME, _LINES, _whole, profiles_own=True),
}
ROLE_SECTIONS = [n for n, g in SECTIONS.items() if g.suffix in (Suffix.OVER, Suffix.KEPT)]
_NOT_IN_A_FILE = ("proxy-ca", "profile-dir", "session-base")  # a flag or a variable only


@dataclasses.dataclass(frozen=True, slots=True)
class Header:
    """A header: [NAME] (SUFFIX None) or [NAME:SUFFIX], blanks gone. SAID: why it is
    refused, its section then not read; empty for one that is taken."""

    name: str
    suffix: str | None
    line: Line
    said: tuple[str, ...] = ()

    @property
    def glob(self) -> str:
        return "*" if self.suffix is None else self.suffix

    @property
    def names_roles(self) -> bool:
        """Is it taken, with a role glob?"""
        return not self.said and self.suffix is not None and SECTIONS[self.name].suffix is not Suffix.NAME

    @property
    def says(self) -> bool:
        """Does the header alone say something: `[share-memory]` that nothing is shared,
        `[remote:x]` that x is one, `[briefing:x]` that x is briefed? Of a section that
        takes a suffix, only a header that has one."""
        g = SECTIONS.get(self.name)
        return not self.said and g is not None and g.bare and (self.suffix is not None or g.suffix is Suffix.NONE)


@dataclasses.dataclass(frozen=True, slots=True)
class Entry:
    """A line that says something: [SECTION]'s or [SECTION:GLOB]'s KEY (LIST for a list's
    line) is VALUE. SAID: what is wrong with a part of it, left out of VALUE."""

    section: str
    glob: str  # `*` for no suffix; a [remote:...], [channel:...] or [preset:...]'s name
    key: str
    value: str
    line: Line
    said: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class Unread:
    """A line that is no entry, and WHY. SECTION: its header's name with its suffix, blanks
    gone ("": above every header, or under `[]`). SAID: empty in a section that is not
    read, where the header has said it. UNKNOWN: its value is no word of its key's."""

    section: str
    line: Line
    why: str
    said: tuple[str, ...] = ()
    unknown: bool = False


type Item = Header | Entry | Unread


@dataclasses.dataclass(frozen=True, slots=True)
class View:
    """What of a file applies to a role, in the order it applies: its LINES, the headers
    taken (an empty section's too: `[briefing:x]` alone briefs x) and the entries; and the
    NOTICES, what is said of the file's faults."""

    lines: tuple[Header | Entry, ...]
    notices: tuple[str, ...]
    profiles: frozenset[str]

    @property
    def headers(self) -> tuple[Header, ...]:
        return tuple(x for x in self.lines if isinstance(x, Header))

    @property
    def entries(self) -> tuple[Entry, ...]:
        return tuple(x for x in self.lines if isinstance(x, Entry))

    def one(self, section: str, key: str) -> Entry | None:
        """The line that holds for KEY, one a later line replaces; None when none does."""
        self._key(section, key, Take.ONE)
        for e in reversed(self.entries):
            if e.section == section:
                k = SECTIONS[section].keys[e.key]
                if e.key == key:
                    return None if e.value == k.none else e
                if key in k.clears:
                    return None
        return None

    def many(self, section: str, key: str = LIST) -> tuple[Entry, ...]:
        """Every line of KEY, one each line of which adds."""
        self._key(section, key, Take.MANY)
        return self._each(section, key)

    def of_profile(self, name: str) -> tuple[Entry, ...]:
        """The lines of the profile NAME's own section, any key: the profile knows them."""
        if name not in self.profiles:
            raise KeyError("no profile's section was read as [%s]" % name)
        return tuple(e for e in self.entries if e.section == name)

    def _each(self, section: str, key: str) -> tuple[Entry, ...]:
        return tuple(e for e in self.entries if e.section == section and e.key == key)

    def _key(self, section: str, key: str, take: Take) -> None:
        if section in self.profiles or section not in SECTIONS or key not in SECTIONS[section].keys:
            raise KeyError("no key %r of a section [%s]" % (key, section))
        if SECTIONS[section].keys[key].take is not take:
            raise KeyError("[%s] %r: %s" % (section, key, SECTIONS[section].keys[key].take.value))


def hosts_asked(v: View) -> tuple[Entry, ...]:
    """Every `[net] hosts` line of V, the replaced ones too: the review names each, so that
    a later line does not hide one that opens the network to every host."""
    return v._each("net", "hosts")


def resolved(e: Entry, home: str) -> str:
    """E's value as it is used: a leading `~` HOME where its key is a path of the host's, and
    empty for its key's word for none."""
    k = SECTIONS[e.section].keys[e.key]
    if e.value == k.none:
        return ""
    return home + e.value[1:] if k.home and e.value[:1] == "~" else e.value


@dataclasses.dataclass(frozen=True, slots=True)
class Policy:
    """A file: its LINES, all of them, in order; PROFILES, the names whose sections in it
    are a profile's own."""

    lines: tuple[Item, ...]
    profiles: frozenset[str]

    @property
    def role_globs(self) -> tuple[str, ...]:
        """The role suffixes, in file order: a launch's role must match one, if any is."""
        return tuple(x.glob for x in self.lines if isinstance(x, Header) and x.names_roles)

    def aside(self, x: Item) -> str | None:
        """The role glob of X, a line the bash that remains applies for the launch's role
        alone, after every other (Grammar.aside); None for any other line."""
        section, glob = place(x)
        kept = glob != "*" and not isinstance(x, Header) and self._is(section, Suffix.OVER) and SECTIONS[section].aside
        return glob if kept else None

    def for_role(self, role: str) -> View:
        return self._view(lambda glob: glob == "*" or fnmatch(role, glob))

    def unsuffixed(self) -> View:
        """A profile's own file's: a line under a role glob is read, and is none of it."""
        return self._view(lambda glob: glob == "*")

    def everyone(self) -> View:
        """The review's: every role's lines, as if one role matched all of them."""
        return self._view(lambda glob: True)

    def _is(self, section: str, *suffix: Suffix) -> bool:
        return section not in self.profiles and section in SECTIONS and SECTIONS[section].suffix in suffix

    def _view(self, matches: Callable[[str], bool]) -> View:
        lines: tuple[list[Header | Entry], list[Header | Entry]] = [], []
        said: tuple[list[str], list[str]] = [], []
        for x in self.lines:
            section, glob = place(x)
            applies = not self._is(section, Suffix.OVER, Suffix.KEPT) or matches(glob)
            over = glob != "*" and self._is(section, Suffix.OVER)
            if applies and (isinstance(x, Entry) or isinstance(x, Header) and not x.said):
                lines[over and isinstance(x, Entry)].append(x)
            aside = over and SECTIONS[section].aside
            if applies or not aside:
                said[aside].extend(x.said)
        return View(tuple(lines[0] + lines[1]), tuple(said[0] + said[1]), self.profiles)


def place(x: Item) -> tuple[str, str]:
    """X's section and its glob."""
    if isinstance(x, Header):
        return x.name, x.glob
    if isinstance(x, Entry):
        return x.section, x.glob
    name, sep, glob = x.section.partition(":")
    return name, glob if sep else "*"


def read(text: str, profiles: Iterable[str] = ()) -> Policy:
    """A project's file. Refused (1) where a header's role glob has an extended pattern:
    bash matched one and this reader does not, so a [deny] under it would be lost, and with
    a warning alone too (the user's ruling, T95). PROFILES: whose sections are read, as KEY = VALUE lines; one named
    as a section of the engine's is not (the engine's is)."""
    return _read(text, frozenset(profiles) - SECTIONS.keys())


def read_own(text: str) -> Policy:
    """A profile's own file, whose [agent] is the profile's."""
    return _read(text, frozenset(("agent",)), own=True)


def _read(text: str, profiles: frozenset[str], own: bool = False) -> Policy:
    out: list[Item] = []
    for s in Document.parse(text).sections:
        if s.name in profiles:
            name, suffix = s.name, None
        else:
            name, sep, rest = s.name.partition(":")
            suffix = rest if sep else None
        taken = s.header is not None
        if s.header is not None:
            try:
                _take(name, suffix, profiles)
                h = Header(name, suffix, s.header)
                if h.names_roles and (why := extglob(h.glob, ".agent-sandbox, line %d, section [%s]" % (s.header.number, s.name), "asb")):
                    raise Refused(1, why)
                out.append(h)
            except _Bad as e:
                taken = False
                out.append(Header(name, suffix, s.header, (str(e),)))
        for x in s.items():
            if not s.name:
                why = "ignoring '%s' before any [section]" % x.norm
                out.append(Unread(s.name, x, why, (why,)))
            elif not taken:
                out.append(Unread(s.name, x, "its section is not read"))
            else:
                try:
                    out.append(_entry(name, "*" if suffix is None else suffix, x, profiles, own))
                except _Bad as e:
                    out.append(Unread(s.name, x, str(e), (str(e),), isinstance(e, _Unknown)))
    return Policy(tuple(out), profiles)


def _take(name: str, suffix: str | None, profiles: frozenset[str]) -> None:
    """Take the header [NAME:SUFFIX]; _Bad for one that is refused."""
    g = None if name in profiles else SECTIONS.get(name)
    if suffix is None:
        if name in profiles:
            return
        if name in _NOT_IN_A_FILE:
            raise _Bad("[%s] is not allowed here; it is a command-line/environment knob only" % name)
        if g is None:
            raise _Bad("ignoring unknown section [%s]" % name)
        if g.suffix is Suffix.NAME:
            raise _Bad("[%s] needs a name, [%s:<name>]; ignoring the section" % (name, name))
        return
    if name == "agent" and name in profiles:
        raise _Bad("[agent:%s] -- a profile's [agent] section does not take a role suffix; ignoring the section" % suffix)
    if name == "preset" and suffix not in PRESETS:
        raise _Bad("[preset:%s] -- a preset section is one of %s; ignoring the section" % (suffix, ", ".join(PRESETS)))
    if name == "remote" and not REMOTE.fullmatch(suffix):
        raise _Bad("[remote:%s] -- a remote's name is letters, digits, '-', '_' and '.' (it takes no role suffix); ignoring the section" % suffix)
    if name == "channel" and not _CHANNEL.fullmatch(suffix):
        raise _Bad("[channel:%s] -- a channel name is a lowercase word; ignoring the section" % suffix)
    if g is None or g.suffix is Suffix.NONE:
        raise _Bad("[%s:%s] -- [%s] does not take a role suffix (%s do); ignoring the section" % (name, suffix, name, and_list(ROLE_SECTIONS)))


def _entry(name: str, glob: str, x: Line, profiles: frozenset[str], own: bool) -> Entry:
    """X, a line of a section that is read; _Bad for one that is no entry. OWN: the file is a profile's."""
    if name in profiles:
        return Entry(name, glob, *_pair(name, x), x)
    g = SECTIONS[name]
    key, value = g.split(name, x)
    if key not in g.keys:
        raise _Bad("ignoring unknown [%s] key '%s'" % (name, key))
    said: tuple[str, ...] = ()
    for check in (g.keys[key].check, None if own else g.keys[key].judge):
        if check is not None:
            value, more = check(value, "[%s]" % name if glob == "*" else "[%s:%s]" % (name, glob))
            said += more
    return Entry(name, glob, key, value, x, said)
