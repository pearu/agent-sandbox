"""What a profile's own file SAYS (#504, Stage 4b): the profile's contract, one value, from the
lines core.policy reads and the profile's versions table. The review, --install, --roles and
the launch need it, so it is core's, as the policy is: `core` holds what the files say, a
feature what a verb does.

IT LOOKS AT NO PATH: a function of the two texts, the profile's directory, the user's home and
the environment. So two things are not decided in it. Whether the base may be one is connect's
rule, asked where the base is taken. And what a project is called in the agent's own state,
`{slug}` and `{slug:PATH}`, the profile's script knows: a value that has one is a TEMPLATE, as
written but for `{base}`, `{profile}` and `~`, and a launch fills it in.

A FILE THAT IS REFUSED leaves what stood before the refusal (Contract.refused): the verbs that
look at what runs, or stop it, go on with that."""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Mapping
from typing import Any

from . import Refused, lines, policy
from .document import squash
from .policy import Entry, Header, Policy
from .text import BLANKS, awk_fields, realpath_s
from .values import VARIABLE

# bash has these too (_as_hostre; connect's modes), until its own go: tests/python/test_contract.py
HOST = re.compile(r"\.?([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\.)*[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?")
MODES = ("own", "seed-only", "copy", "copy-on-write", "read-only", "read-write")

REACHES = ("context", "searched", "pointed", "never")
_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_PART = r"[A-Za-z0-9_+][A-Za-z0-9._+-]*"
_INSIDE = re.compile(r"%s(/%s)*" % (_PART, _PART))
VERSION = re.compile(r"[0-9]+(\.[0-9]+)*([-+][0-9A-Za-z.]+)?")
_SLUG = re.compile(r"\{slug(:[^}]+)?\}")
_PLACEHOLDER = re.compile(r"\{[a-z][a-z0-9_:-]*\}")

# a channel's lines that name no path
_B, _WORD = "[%s]*" % BLANKS, "[^%s]+" % BLANKS
_REACH = re.compile(rf"reach{_B}={_B}([a-z]+){_B}(?:--{_B}(.*))?", re.S)
_ENV = re.compile(rf"env{_B}={_B}({VARIABLE.pattern})")
_CREATE = re.compile(rf"create{_B}={_B}yes")
_LOGIN = re.compile(rf"login{_B}={_B}({_WORD})[{BLANKS}]+--{_B}(.*)", re.S)


@dataclasses.dataclass(frozen=True, slots=True)
class Path:
    """A path of a CHANNEL's: KIND, `dir` or `file`; the PATH, absolute, a template; WRITTEN, as
    the file has it; SAYS, what its line says of it, in order, each with its value: `outside`,
    the path it follows outside; `filter`, the script's function that writes the seeding modes'
    view of it; `start`, what it begins as; `vendor`, paths under it the agent itself rewrites,
    which a conflict's warning does not name; `links` (#401), it may be reached through a link."""

    channel: str
    kind: str
    path: str
    written: str
    says: tuple[tuple[str, str], ...]


@dataclasses.dataclass(frozen=True, slots=True)
class Contract:
    """The profile NAME's, whose files are in DIRECTORY. None: the file does not say."""

    name: str
    directory: str

    # [agent], each key as docs/profiles.md has it
    command: str | None = None  # a name or an absolute path, `{profile}` in it DIRECTORY; none: the profile's name
    self_contained: bool = False  # a proxy of its own for every launch, its sessions in the role's store (#335)
    project_env_set: bool = False  # a project's [env] NAME = VALUE is set inside (#335)
    by_name_only: bool = False  # chosen by --profile alone, never a default (#335)
    project_keys: tuple[str, ...] = ()  # the keys that a project's [NAME] section may have
    verbs: tuple[str, ...] = ()  # those that join the role's launch (#123)
    verbs_observe: tuple[str, ...] = ()  # those of them that only ask
    daemon: tuple[str, ...] = ()  # the words that mark its background daemon
    status: tuple[str, ...] = ()  # what --status joins to list the daemon's sessions
    serve_new: tuple[str, ...] = ()  # one turn of --serve (#277), a session's first: `{id}` its id
    serve_resume: tuple[str, ...] = ()  # and every later one
    clear: str | None = None  # what --roles types for a fresh start (#329); none: it takes no resets
    resume: tuple[str, ...] = ()  # --resume's words (#355); none: --resume refuses
    account_paths: tuple[str, ...] = ()  # the files under the base that are an account's, its login first (#355); none: no accounts
    login: tuple[str, ...] | None = None  # what starts a login (--login), possibly no word; None: --login refuses
    login_renew: str | None = None  # what renews the base's login, said when it is due
    account_expiry: tuple[str, str] | None = None  # FILE under the base or an account's directory, KEYPATH to the login's end in it
    install: tuple[str, ...] = ()  # how asb installs the agent (#6): `file`, or `tar` and the path inside; none: it does not
    hide: tuple[str, ...] = ()  # paths under the base blanked at every launch
    visible: tuple[str, ...] = ()  # paths under it left native on purpose, so that --check does not name them (#82)
    base: str = ""  # the agent's state directory, bound read-write before anything else (#175)
    base_env: str | None = None  # the variable the agent itself reads to move it (#190)
    base_from: str | None = None  # the same, when it did

    # [env], [allow]
    env_pass: tuple[str, ...] = ()
    env_set: tuple[tuple[str, str], ...] = ()  # NAME, a template
    env_refuse: tuple[str, ...] = ()
    allow: tuple[str, ...] = ()

    # [channel:...] (#190), [preset:...] (#191): each with its channel first
    paths: tuple[Path, ...] = ()
    reach: tuple[tuple[str, str, str], ...] = ()  # HOW what another session left there arrives, NOTE: for --check
    channel_env: tuple[tuple[str, str], ...] = ()  # the variable a tool reads the channel's path from (#88)
    create: tuple[str, ...] = ()  # whose missing source is made on the host when it is connected
    channel_login: tuple[tuple[str, str, str], ...] = ()  # FILE, whose absence means it carries nothing yet; NOTE, what to do
    presets: tuple[tuple[str, str, str], ...] = ()  # PRESET, and the MODE under it that is not the ladder's

    # the versions table
    versions: tuple[str, ...] = ()
    pin: str = ""
    versions_said: tuple[str, ...] = ()  # what is wrong with it: --install's to say

    # what is wrong with the file: the reader's NOTICES of its lines, what is SAID of the values
    # and gone on from, and why it is REFUSED ("": it is not)
    notices: tuple[str, ...] = ()
    said: tuple[str, ...] = ()
    refused: str = ""

    # Transitional, until Stage 5a: bash's order, and nothing else. What is said once the whole
    # file is read, after a refusal of the base; and whether the channels were read to their
    # end, since bash has none of them where one is refused.
    said_after: tuple[str, ...] = ()
    channels_read: bool = False

    @property
    def channels(self) -> tuple[str, ...]:
        """The channels that have a path, in the file's order."""
        return tuple(dict.fromkeys(p.channel for p in self.paths))


# [agent]'s keys that are words, each line's after those before
_YES = ("self-contained", "project-env-set", "by-name-only")  # each says yes, or is not there
_WORDS = ("verbs", "verbs-observe", "daemon", "status", "serve-new", "serve-resume", "resume", "account-paths", "hide", "visible")


class _Bad(Exception):
    """The file is refused here, and why."""


def read(name: str, directory: str, text: str, versions: str, home: str, environ: Mapping[str, str]) -> Contract:
    """The contract of the profile NAME, in DIRECTORY, from its file's TEXT and its table's,
    VERSIONS ("" for one that is not there); HOME and ENVIRON, the user's."""
    r = _Reader(name, directory, home, environ)
    r.table(versions)
    try:
        r.file(policy.read_own(text))
    except _Bad as e:
        r.add(refused=str(e))
    except Refused as e:
        r.add(refused=r.says + e.messages[0].removeprefix(".agent-sandbox, "))  # policy names a project's file
    return Contract(name, directory, **r.got)


class _Reader:
    """What was read so far, by the contract's fields."""

    def __init__(self, name: str, directory: str, home: str, environ: Mapping[str, str]) -> None:
        self.name, self.directory, self.home, self.environ = name, directory, home, environ
        self.where = "profile '%s': %s/" % (name, directory)
        self.says = self.where + "agent-sandbox: "
        self.base = ""
        self.got: dict[str, Any] = {}

    def add(self, **fields: object) -> None:
        """A tuple goes after what its field has, any other value in its place."""
        for k, v in fields.items():
            self.got[k] = self.got.get(k, ()) + v if isinstance(v, tuple) else v

    def file(self, p: Policy) -> None:
        v = p.unsuffixed()
        self.add(notices=v.notices)
        for e in v.of_profile("agent"):
            self.agent(e.key, e.value)
        self.the_base({e.key: e.value for e in v.of_profile("agent")})
        self.add(env_pass=tuple(w for e in v.many("env", "forward") for w in awk_fields(e.value)))
        for e in v.many("env", "set"):
            n, _, x = e.value.partition("=")
            self.add(env_set=((n, self.filled(self.at_home(x))),))
        for e in v.many("channel"):
            self.channel(e.glob, e.value)
        self.add(channels_read=True)
        self.add(presets=tuple([self.preset(e) for e in v.many("preset")]))
        self.add(env_refuse=tuple(e.value for e in v.many("env", "refuse")))
        for e in v.many("allow"):
            if HOST.fullmatch(e.value):
                self.add(allow=(e.value,))
            else:
                self.add(said_after=(self.says + "bad [allow] host '%s'; ignoring" % e.value,))
        if _more(p):
            self.add(said_after=(self.says + "only [agent], [env], [allow], [channel:<name>] and [preset:<name>] are read from a profile's dot-file so far; ignoring the rest",))

    def agent(self, k: str, v: str) -> None:
        w = tuple(awk_fields(v))
        why = ""
        if k in _WORDS:
            self.add(**{k.replace("-", "_"): w})
        elif k == "login":
            self.got["login"] = w
        elif k == "clear":
            self.add(clear=v)
        # what a sandbox gets, or whose agent runs, hangs on these: a value that is none refuses the file
        elif k == "command":
            path = v.replace("{profile}", self.directory)
            if "/" in path and not v.startswith(("/", "{profile}")):  # it would be a file of whichever project asb is run in
                raise _Bad(self.says + "[agent] command = '%s' is neither a name nor an absolute path: write {profile}/PATH for a program that ships "
                           "with the profile, the absolute path of another, or a name, which PATH or asb's install answers" % v)
            self.add(command=path)
        elif k in _YES:
            if v != "yes":
                raise _Bad(self.says + "[agent] %s = '%s' is not yes" % (k, v))
            self.add(**{k.replace("-", "_"): True})
        elif k == "project-keys":
            for x in w:
                if not _KEY.fullmatch(x):
                    raise _Bad(self.says + "[agent] project-keys: '%s' is not a key's name" % x)
            self.add(project_keys=w)
        elif k == "account-expiry":
            if len(w) == 2:
                self.got["account_expiry"] = w
            else:
                why = "[agent] account-expiry takes FILE KEYPATH, two words; ignoring"
        elif k == "login-renew":
            if "\t" in v:
                why = "[agent] login-renew is one line of text, without a tab; ignoring"
            else:
                self.add(login_renew=v)
        elif k == "install":
            if w == ("file",) or len(w) == 2 and w[0] == "tar" and _INSIDE.fullmatch(w[1]):
                self.got["install"] = w
            else:
                why = "[agent] install takes 'file', or 'tar PATH' with PATH the binary's relative path inside the tarball; ignoring"
        elif k not in ("base", "base-env"):
            why = "[agent] key '%s' is not one the engine reads; ignoring" % k
        if why:
            self.add(said=(self.says + why,))

    def the_base(self, given: Mapping[str, str]) -> None:
        """The agent's state directory: `base`, or what the variable `base-env` names holds."""
        base, var, moved = given.get("base", ""), given.get("base-env", ""), ""
        if var:
            if not VARIABLE.fullmatch(var):
                raise _Bad(self.says + "[agent] base-env '%s' is not a variable name" % var)
            if self.environ.get(var):
                base, moved = self.environ[var], " (from %s)" % var
                self.add(base_from=var)
            self.add(base_env=var)
        if not base:
            return
        path = self.at_home(base)
        if not path.startswith("/"):
            raise _Bad(self.says + "[agent] base '%s'%s is relative; it is absolute or under '~'" % (base, moved))
        self.base = realpath_s("/", path)
        self.add(base=self.base)

    def channel(self, name: str, x: str) -> None:
        """X, a line of [channel:NAME]."""
        where = self.says + "[channel:%s] " % name
        if m := _REACH.fullmatch(x):
            if m[1] not in REACHES:
                raise _Bad(where + "reach '%s' is not context, searched, pointed or never" % m[1])
            self.add(reach=((name, m[1], m[2] or ""),))
        elif m := _ENV.fullmatch(x):
            self.add(channel_env=((name, m[1]),))
        elif _CREATE.fullmatch(x):
            self.add(create=(name,))
        elif m := _LOGIN.fullmatch(x):
            self.add(channel_login=((name, m[1], m[2]),))
        else:
            key, _, words = x.partition("=")
            key = key.strip(BLANKS)
            written = key.removesuffix("/")
            path = self.filled(written)
            path = self.home + path[1:] if path.startswith("~/") else path
            if not path.startswith("/"):
                raise _Bad(where + "'%s' is not absolute (write it under {base}, ~ or /)" % path)
            says: list[tuple[str, str]] = []
            try:
                for t in awk_fields(words):
                    says.append(self.word(t, where))
            finally:  # refused at a word: the path, and the words before it, were read
                self.add(paths=(Path(name, "dir" if key.endswith("/") else "file", _plain(path), written, tuple(says)),))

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

    def preset(self, e: Entry) -> tuple[str, str, str]:
        where = self.says + "[preset:%s] " % e.glob
        k, sep, v = e.value.partition("=")
        k, v = squash(k), v.strip(BLANKS)
        if not sep:
            raise _Bad(where + "expects 'channel = mode': %s" % e.value)
        if v not in MODES:
            raise _Bad(where + "'%s = %s': not a mode" % (k, v))
        if k not in {p.channel for p in self.got.get("paths", ())}:
            raise _Bad(where + "'%s' is not one of its channels" % k)
        return k, e.glob, v

    def at_home(self, x: str) -> str:
        return self.home + x[1:] if x == "~" or x.startswith("~/") else x

    def filled(self, x: str) -> str:
        """X with `{profile}` and `{base}` filled in; its slugs stay."""
        s = x.replace("{profile}", self.directory)
        if "{base}" in s:
            if not self.base:
                raise _Bad("'%s': {base} needs a profile with an [agent] base; profile '%s' has none" % (s, self.name))
            s = s.replace("{base}", self.base)
        for slug in _SLUG.finditer(s):
            if slug[1] and not slug[1].startswith((":/", ":~/")) and slug[1] != ":~":
                raise _Bad("'%s': %s names a project by an absolute path or one under '~'" % (x, slug[0]))
        if m := _PLACEHOLDER.search(_SLUG.sub("", s)):
            raise _Bad("'%s': unknown placeholder %s (only {base}, {profile}, {slug} and {slug:PATH} are known)" % (x, m[0]))
        return s

    def table(self, text: str) -> None:
        """The versions table (#6): a line is `VERSION` or `VERSION pinned`, a version exact."""
        where = self.where + "versions"
        versions: list[str] = []
        pins: list[str] = []
        said: list[str] = []
        for n, x in enumerate(lines(text.replace("\0", "")), 1):
            w = awk_fields(x.split("#", 1)[0])
            if not w:
                continue
            if not VERSION.fullmatch(w[0]) or w[1:] not in ([], ["pinned"]):
                said.append("%s:%d: '%s' is not VERSION or VERSION pinned, with VERSION exact (1.2.3); ignoring" % (where, n, " ".join(w)))
            elif w[0] in versions:
                said.append("%s:%d: %s is listed again; ignoring" % (where, n, w[0]))
            else:
                versions.append(w[0])
                pins += w[:1] if w[1:] else []
        if len(pins) > 1:
            said.append("%s: more than one version is pinned (%s); none is the pin" % (where, " ".join(pins)))
        elif versions and not pins:
            said.append("%s: no version is pinned" % where)
        self.add(versions=tuple(versions), pin=pins[0] if len(pins) == 1 else "", versions_said=tuple(said))


def _plain(x: str) -> str:
    """X made plain, as `realpath -m -s`: a `/` in a {slug:PATH} is none of the path's."""
    slugs = [m[0] for m in _SLUG.finditer(x)]
    at = iter(range(len(slugs)))
    # each a name of its own meanwhile, which no line of the file has: a `..` after one takes it away
    return re.sub("\0([0-9]+)\0", lambda m: slugs[int(m[1])], realpath_s("/", _SLUG.sub(lambda _: "\0%d\0" % next(at), x)))


def _more(p: Policy) -> bool:
    """Does the file say something that is not read of a profile's own?"""
    v = p.unsuffixed()
    if any(isinstance(x, Entry) and x.section == "connect" or isinstance(x, Header) and x.name == "share-memory" and x.says for x in p.lines):
        return True
    return any((e := v.one(s, k)) is not None and e.value for s, k in (
        ("sandbox", "role"), ("net", "mode"), ("seccomp", "mode"), ("briefing", "mode"), ("overlay", "mode"), ("conda", "name")))
