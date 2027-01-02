"""What a profile's own file SAYS (#504, Stage 5a): its contract, one value, from the lines that core.policy reads and the profile's versions table. The review, --install, --roles and a
launch need it, so it is core's. docs/profiles.md has each key.

IT LOOKS AT NO PATH: a function of the two texts, the profile's directory, the user's home and the environment. Two things are so not decided in it. Whether the base is a
place that a sandbox may be given is core/profiles.py's. And what a project is called in the agent's own state, `{slug}` and `{slug:PATH}`, only the profile's module knows: a value that has one is a TEMPLATE, as written but
for `{base}`, `{profile}` and `~`.

EACH LINE IS READ FOR ITSELF. One that the file may not have refuses the file, by the reason of the first (`refused`), and the others stand: a verb that looks at what runs, or stops
it, goes on by them, and so do a review's notes. One that is only passed over is `said`."""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any, NamedTuple

from . import Refused, lines, policy
from .document import squash
from .policy import Entry, Header, Policy
from .text import BLANKS, awk_fields, realpath_s
from .values import HOST, VARIABLE, under

# bash has these too (_as_hostre; connect's modes), until its own go: tests/python/test_contract.py
MODES = ("own", "seed-only", "copy", "copy-on-write", "read-only", "read-write")

REACHES = ("context", "searched", "pointed", "never")
_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_PART = r"[A-Za-z0-9_+][A-Za-z0-9._+-]*"
_INSIDE = re.compile(r"%s(/%s)*" % (_PART, _PART))
VERSION = re.compile(r"[0-9]+(\.[0-9]+)*([-+][0-9A-Za-z.]+)?")
SLUG = re.compile(r"\{slug(?::([^}]+))?\}")  # this project's name in the agent's state, or that of the one at a PATH
_PLACEHOLDER = re.compile(r"\{[a-z][a-z0-9_:-]*\}")

# a channel's lines that name no path
_B, _WORD = "[%s]*" % BLANKS, "[^%s]+" % BLANKS
_REACH = re.compile(rf"reach{_B}={_B}([a-z]+){_B}(?:--{_B}(.*))?", re.S)
_ENV = re.compile(rf"env{_B}={_B}({VARIABLE.pattern})")
_CREATE = re.compile(rf"create{_B}={_B}yes")
_LOGIN = re.compile(rf"login{_B}={_B}({_WORD})[{BLANKS}]+--{_B}(.*)", re.S)


class Recipe(NamedTuple):
    """How asb installs the agent (#6): what is downloaded is the binary, `file`, or a `tar` with it at PATH; KIND "": asb does not."""

    kind: str = ""
    path: str = ""


class Versions(NamedTuple):
    """The versions table (#6): the KNOWN ones, the PIN, "" for none, and what is wrong with it, which is --install's to say."""

    known: tuple[str, ...] = ()
    pin: str = ""
    said: tuple[str, ...] = ()


class Base(NamedTuple):
    """The agent's state directory (#175), PATH, "" for none; the VARIABLE that the agent itself reads to move it (#190); and has that MOVED it?"""

    path: str = ""
    variable: str = ""
    moved: bool = False


class Accounts(NamedTuple):
    """The FILES under the base that are an account's, its login first (#355), none: the agent has no accounts; and the login's end, FILE under the base or an account's directory, and the
    KEYPATH to it there."""

    files: tuple[str, ...] = ()
    expiry: tuple[str, str] | None = None


class Turns(NamedTuple):
    """The agent's arguments for one turn of --serve (#277), `{id}` the session's id: a session's FIRST, and every LATER one."""

    first: tuple[str, ...] = ()
    later: tuple[str, ...] = ()


class Env(NamedTuple):
    """The variables that a sandbox is PASSED from the shell, those that are SET there, each with a template, and those that it is REFUSED."""

    passed: tuple[str, ...] = ()
    set: tuple[tuple[str, str], ...] = ()
    refused: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class Path:
    """A path of a channel's: KIND, `dir` or `file`; the PATH, absolute, a template; WRITTEN, as the file has it; SAYS, what its line says of it, in order, each with its value: `outside`,
    the path it follows outside, but for one under a base that was moved, whose agent has it there itself; `filter`, the view of the profile's module that the seeding modes read of it; `start`, what it begins as; `vendor`, paths under it the agent itself
    rewrites, which a conflict's warning does not name; `links` (#401), it may be reached through a link."""

    kind: str
    path: str
    written: str
    says: tuple[tuple[str, str], ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class Channel:
    """A named part of the agent's state (#190)."""

    name: str
    paths: tuple[Path, ...] = ()
    reach: tuple[str, str] = ("", "")  # HOW what another session left there arrives, and a note: for --check
    variables: tuple[str, ...] = ()  # those that a tool reads the channel's path from (#88)
    create: bool = False  # its missing source is made on the host when it is connected
    logins: tuple[tuple[str, str], ...] = ()  # FILE, whose absence means that it carries nothing yet, and what to do then
    modes: tuple[tuple[str, str], ...] = ()  # PRESET (#191), and the mode under it that is not the ladder's


@dataclasses.dataclass(frozen=True, slots=True)
class Contract:
    """The profile NAME's, whose files are in DIRECTORY."""

    name: str
    directory: str

    # its agent
    command: str = ""  # a name, or an absolute path; the profile's name where the file does not say, and "" where it says that there is none
    recipe: Recipe = Recipe()
    versions: Versions = Versions()
    by_name_only: bool = False  # chosen by --profile alone, never a default (#335)
    verbs: tuple[str, ...] = ()  # the agent's own that join the role's launch (#123)
    observes: tuple[str, ...] = ()  # those of them that only ask
    daemon: tuple[str, ...] = ()  # the words that mark its background daemon
    sessions: tuple[str, ...] = ()  # what lists the daemon's sessions, for --status
    turns: Turns = Turns()
    resume: tuple[str, ...] = ()  # --resume's words (#355); none: --resume refuses
    clear: str = ""  # what --roles types for a fresh start (#329); "": it takes no resets
    login: tuple[str, ...] | None = None  # what starts a login (--login), possibly no word; None: --login refuses
    renew: str = ""  # what renews the base's login, said when it is due

    # its state
    base: Base = Base()
    accounts: Accounts = Accounts()
    hide: tuple[str, ...] = ()  # paths under the base blanked at every launch
    visible: tuple[str, ...] = ()  # paths under it left native on purpose, so that --check does not name them (#82)
    channels: tuple[Channel, ...] = ()

    # its sandbox
    self_contained: bool = False  # a proxy of its own for every launch, its sessions in the role's store (#335)
    env: Env = Env()
    allow: tuple[str, ...] = ()
    project_env: bool = False  # a project's [env] NAME = VALUE is set inside (#335)
    project_keys: tuple[str, ...] = ()  # the keys that a project's [NAME] section may have

    # what is wrong with the file: what is SAID of lines that are passed over; and why it is REFUSED ("": it is not)
    said: tuple[str, ...] = ()
    refused: str = ""

    @property
    def program(self) -> str:
        """The name of its agent's binary: its command's last component."""
        return (self.command or self.name).rpartition("/")[2]


# [agent]'s keys that are words, each line's after those before; and those that say yes, or are not there; each with its field
_WORDS = {"verbs": "verbs", "verbs-observe": "observes", "daemon": "daemon", "status": "sessions", "resume": "resume", "hide": "hide", "visible": "visible"}
_YES = {"self-contained": "self_contained", "project-env-set": "project_env", "by-name-only": "by_name_only"}


class _Bad(Exception):
    """A line that refuses the file, and why."""


def read(name: str, directory: str, text: str, versions: str, home: str, environ: Mapping[str, str]) -> Contract:
    """The contract of the profile NAME, in DIRECTORY, from its file's TEXT and its table's, VERSIONS ("" for one that is not there); HOME and ENVIRON, the user's."""
    where = "profile '%s': %s/" % (name, directory)
    r = _Reader(Contract(name, directory, command=name, versions=_table(versions, where + "versions")), where + "agent-sandbox: ", home, environ)
    try:
        r.file(policy.read_own(text))
    except Refused as e:  # no line of it is read: policy names a project's file
        r.has(refused=r.says + e.messages[0].removeprefix(".agent-sandbox, "))
    return r.c


class _Reader:
    """What was read so far: the contract C. SAYS begins what is said of the file."""

    def __init__(self, c: Contract, says: str, home: str, environ: Mapping[str, str]) -> None:
        self.c, self.says, self.home, self.environ = c, says, home, environ

    def has(self, **fields: Any) -> None:
        self.c = dataclasses.replace(self.c, **fields)

    def adds(self, **fields: tuple[Any, ...]) -> None:
        self.has(**{k: getattr(self.c, k) + v for k, v in fields.items()})

    def each[T](self, take: Callable[[T], None], lines: Iterable[T]) -> None:
        """TAKE each of LINES; the first that refuses the file says why."""
        for x in lines:
            try:
                take(x)
            except _Bad as e:
                self.has(refused=self.c.refused or str(e))

    def file(self, p: Policy) -> None:
        v = p.unsuffixed()
        own = v.of_profile("agent")
        self.adds(said=tuple(".agent-sandbox: " + x for x in v.notices))
        self.each(self.agent, own)
        self.each(self.base, [{e.key: e.value for e in own}])
        self.env(passed=tuple(w for e in v.many("env", "forward") for w in awk_fields(e.value)))
        self.each(self.sets, v.many("env", "set"))
        self.each(self.channel, v.many("channel"))
        self.each(self.preset, v.many("preset"))
        self.env(refused=tuple(e.value for e in v.many("env", "refuse")))
        for e in v.many("allow"):
            if HOST.fullmatch(e.value):
                self.adds(allow=(e.value,))
            else:
                self.adds(said=(self.says + "bad [allow] host '%s'; ignoring" % e.value,))
        if _more(p):
            self.adds(said=(self.says + "only [agent], [env], [allow], [channel:<name>] and [preset:<name>] are read from a profile's dot-file so far; ignoring the rest",))

    def env(self, **fields: Any) -> None:
        self.has(env=self.c.env._replace(**fields))

    def sets(self, e: Entry) -> None:
        name, _, x = e.value.partition("=")
        self.env(set=(*self.c.env.set, (name, self.filled(self.at_home(x)))))

    def agent(self, e: Entry) -> None:
        k, v, w, c = e.key, e.value, tuple(awk_fields(e.value)), self.c
        why = ""
        if k in _WORDS:
            self.adds(**{_WORDS[k]: w})
        elif k == "serve-new":
            self.has(turns=c.turns._replace(first=c.turns.first + w))
        elif k == "serve-resume":
            self.has(turns=c.turns._replace(later=c.turns.later + w))
        elif k == "account-paths":
            self.has(accounts=c.accounts._replace(files=c.accounts.files + w))
        elif k == "login":
            self.has(login=w)
        elif k == "clear":
            self.has(clear=v)
        # what a sandbox gets, or whose agent runs, hangs on these: a value that is none refuses the file
        elif k == "command":
            path = v.replace("{profile}", c.directory)
            if "/" in path and not v.startswith(("/", "{profile}")):  # it would be a file of whichever project asb is run in
                raise _Bad(self.says + "[agent] command = '%s' is neither a name nor an absolute path: write {profile}/PATH for a program that ships "
                           "with the profile, the absolute path of another, or a name, which PATH or asb's install answers" % v)
            self.has(command=path)
        elif k in _YES:
            if v != "yes":
                raise _Bad(self.says + "[agent] %s = '%s' is not yes" % (k, v))
            self.has(**{_YES[k]: True})
        elif k == "project-keys":
            for x in w:
                if not _KEY.fullmatch(x):
                    raise _Bad(self.says + "[agent] project-keys: '%s' is not a key's name" % x)
            self.adds(project_keys=w)
        elif k == "account-expiry":
            if len(w) == 2:
                self.has(accounts=c.accounts._replace(expiry=(w[0], w[1])))
            else:
                why = "[agent] account-expiry takes FILE KEYPATH, two words; ignoring"
        elif k == "login-renew":
            if "\t" in v:
                why = "[agent] login-renew is one line of text, without a tab; ignoring"
            else:
                self.has(renew=v)
        elif k == "install":
            if w == ("file",) or len(w) == 2 and w[0] == "tar" and _INSIDE.fullmatch(w[1]):
                self.has(recipe=Recipe(*w))
            else:
                why = "[agent] install takes 'file', or 'tar PATH' with PATH the binary's relative path inside the tarball; ignoring"
        elif k not in ("base", "base-env"):
            why = "[agent] key '%s' is not one the engine reads; ignoring" % k
        if why:
            self.adds(said=(self.says + why,))

    def base(self, given: Mapping[str, str]) -> None:
        """`base`, or what the variable that `base-env` names holds."""
        base, variable = given.get("base", ""), given.get("base-env", "")
        if variable and not VARIABLE.fullmatch(variable):
            raise _Bad(self.says + "[agent] base-env '%s' is not a variable name" % variable)
        moved = self.environ.get(variable, "") if variable else ""
        self.has(base=Base("", variable, moved != ""))
        path = self.at_home(moved or base)
        if path and not path.startswith("/"):
            raise _Bad(self.says + "[agent] base '%s'%s is relative; it is absolute or under '~'" % (moved or base, " (from %s)" % variable if moved else ""))
        self.has(base=Base(realpath_s("/", path) if path else "", variable, moved != ""))

    def channel(self, e: Entry) -> None:
        name, x, where = e.glob, e.value, self.says + "[channel:%s] " % e.glob
        c = next((c for c in self.c.channels if c.name == name), Channel(name))
        if m := _REACH.fullmatch(x):
            if m[1] not in REACHES:
                raise _Bad(where + "reach '%s' is not context, searched, pointed or never" % m[1])
            c = dataclasses.replace(c, reach=(m[1], m[2] or ""))
        elif m := _ENV.fullmatch(x):
            c = dataclasses.replace(c, variables=(*c.variables, m[1]))
        elif _CREATE.fullmatch(x):
            c = dataclasses.replace(c, create=True)
        elif m := _LOGIN.fullmatch(x):
            c = dataclasses.replace(c, logins=(*c.logins, (m[1], m[2])))
        else:
            key, _, words = x.partition("=")
            key = key.strip(BLANKS)
            written = key.removesuffix("/")
            path = self.filled(written)
            path = self.home + path[1:] if path.startswith("~/") else path
            if not path.startswith("/"):
                raise _Bad(where + "'%s' is not absolute (write it under {base}, ~ or /)" % path)
            moved = self.c.base.moved and under(path, self.c.base.path)
            says = tuple([x for x in (self.word(t, where) for t in awk_fields(words)) if not (moved and x[0] == "outside")])
            c = dataclasses.replace(c, paths=(*c.paths, Path("dir" if key.endswith("/") else "file", _plain(path), written, says)))
        self.put(c)

    def put(self, c: Channel) -> None:
        """C in the place of the channel of its name, or after the others."""
        self.has(channels=tuple({**{x.name: x for x in self.c.channels}, c.name: c}.values()))

    def word(self, t: str, where: str) -> tuple[str, str]:
        """What the word T of a channel path's line says."""
        k, _, v = t.partition(":")
        if v and k == "outside":
            return k, self.at_home(self.filled(v))
        if v and k == "start":
            return k, self.filled(v)
        if v and k in ("filter", "vendor") or t == "links:yes":
            return k, v
        raise _Bad(where + "'%s' is not outside:, filter:, vendor:, start: or links:yes" % t)

    def preset(self, e: Entry) -> None:
        where = self.says + "[preset:%s] " % e.glob
        k, sep, v = e.value.partition("=")
        k, v = squash(k), v.strip(BLANKS)
        if not sep:
            raise _Bad(where + "expects 'channel = mode': %s" % e.value)
        if v not in MODES:
            raise _Bad(where + "'%s = %s': not a mode" % (k, v))
        c = next((c for c in self.c.channels if c.name == k and c.paths), None)
        if c is None:
            raise _Bad(where + "'%s' is not one of its channels" % k)
        self.put(dataclasses.replace(c, modes=(*c.modes, (e.glob, v))))

    def at_home(self, x: str) -> str:
        return self.home + x[1:] if x == "~" or x.startswith("~/") else x

    def filled(self, x: str) -> str:
        """X with `{profile}` and `{base}` filled in; its slugs stay."""
        s = x.replace("{profile}", self.c.directory)
        if "{base}" in s:
            if not self.c.base.path:
                raise _Bad("'%s': {base} needs a profile with an [agent] base; profile '%s' has none" % (s, self.c.name))
            s = s.replace("{base}", self.c.base.path)
        for slug in SLUG.finditer(s):
            if slug[1] and not slug[1].startswith(("/", "~/")) and slug[1] != "~":
                raise _Bad("'%s': %s names a project by an absolute path or one under '~'" % (x, slug[0]))
        if m := _PLACEHOLDER.search(SLUG.sub("", s)):
            raise _Bad("'%s': unknown placeholder %s (only {base}, {profile}, {slug} and {slug:PATH} are known)" % (x, m[0]))
        return s


def _table(text: str, where: str) -> Versions:
    """What the versions table (#6), whose file is WHERE, says: a line is `VERSION` or `VERSION pinned`, a version exact."""
    known: list[str] = []
    pins: list[str] = []
    said: list[str] = []
    for n, x in enumerate(lines(text.replace("\0", "")), 1):
        w = awk_fields(x.split("#", 1)[0])
        if not w:
            continue
        if not VERSION.fullmatch(w[0]) or w[1:] not in ([], ["pinned"]):
            said.append("%s:%d: '%s' is not VERSION or VERSION pinned, with VERSION exact (1.2.3); ignoring" % (where, n, " ".join(w)))
        elif w[0] in known:
            said.append("%s:%d: %s is listed again; ignoring" % (where, n, w[0]))
        else:
            known.append(w[0])
            pins += w[:1] if w[1:] else []
    if len(pins) > 1:
        said.append("%s: more than one version is pinned (%s); none is the pin" % (where, " ".join(pins)))
    elif known and not pins:
        said.append("%s: no version is pinned" % where)
    return Versions(tuple(known), pins[0] if len(pins) == 1 else "", tuple(said))


def _plain(x: str) -> str:
    """X made plain, as `realpath -m -s`: a `/` in a {slug:PATH} is none of the path's."""
    slugs = [m[0] for m in SLUG.finditer(x)]
    at = iter(range(len(slugs)))
    # each a name of its own meanwhile, which no line of the file has: a `..` after one takes it away
    return re.sub("\0([0-9]+)\0", lambda m: slugs[int(m[1])], realpath_s("/", SLUG.sub(lambda _: "\0%d\0" % next(at), x)))


def _more(p: Policy) -> bool:
    """Does the file say something that is not read of a profile's own?"""
    v = p.unsuffixed()
    if any(isinstance(x, Entry) and x.section == "connect" or isinstance(x, Header) and x.name == "share-memory" and x.says for x in p.lines):
        return True
    return any((e := v.one(s, k)) is not None and e.value for s, k in (
        ("sandbox", "role"), ("net", "mode"), ("seccomp", "mode"), ("briefing", "mode"), ("overlay", "mode"), ("conda", "name")))
