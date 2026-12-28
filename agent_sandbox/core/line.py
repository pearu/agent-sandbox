"""What a line of asb says: `asb [ENGINE FLAGS] CMD [AGENT ARGS]`, or a verb (#504, Stage 5a).

`read` reads the words, from the left, by FLAGS, a row for each flag, and VERBS, a row for each verb; `refusals` has what cannot stand on one line, and what a
value may be, in the order in which a line that breaks two is refused. A reader of one flag finds its row, and by its name the rules that it is in. What a verb
does, and what a flag's value means, are the features'.

A word that asb does not read is the command's, or the line is refused. Taken and not used: a flag that the verb has no use for, as `--ssh` beside `--status`;
what a later word takes the place of, the value of a flag whose last one counts and the first of the two lists; and all that stands after a call for the usage."""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import NamedTuple

from . import Refused, agent, values
from .agent import Form
from .stores import role_name_ok

HELP = ("-h", "--help", "--engine-help")  # where a word of asb's is due: the usage, and nothing else
BASE = "-"                                # --account's: the agent's own state directory

type Words = tuple[str, ...]


class Flag(NamedTuple):
    """VALUE: what its value is, as it is asked for where there is none; "": it takes none. EACH: given again, does each value count, or the last?"""

    value: str = ""
    each: bool = False


FLAGS = {
    "--profile": Flag("a name"),
    "--allow": Flag("a host (hostname, or .domain for a domain and its subdomains)", each=True),
    "--host-port": Flag("a port (1024-65535), or none", each=True),
    "--agent-port": Flag("a port (1024-65535, or ADDR:PORT), or none", each=True),
    "--ssh": Flag("a host (hostname, user@host, or ~/.ssh/config alias)", each=True),
    "--ssh-unrestricted": Flag(),
    "--ssh-key": Flag("a path"),
    "--ssh-timeout": Flag("a lifetime (seconds, or e.g. 30m)"),
    "--connect": Flag("a spec, e.g. --connect 'instructions=read-only native'", each=True),
    "--overlay": Flag("a value (auto or off)"),
    "--role": Flag("a name"),
    "--agent": Flag("an agent: --agent AGENT, or --agent ROLE=AGENT", each=True),
    "--account": Flag("an account: --account NAME, or --account ROLE=NAME (NAME '-': the base)", each=True),
    "--preset": Flag("a name (isolated, inherit or shared)"),
    "--verbose": Flag(),
    "--all": Flag(),
    "--yes": Flag(),
    "--resume": Flag(),
    "--reset": Flag("a channel name or a declared path"),  # a verb too, whose own word has a flag's two forms
}


class Host(NamedTuple):
    """What a line is read beside: the name asb was INVOKED by, its ENVIRONMENT, whether a word NAMES A PROFILE that is installed, whether a file CAN BE READ, and
    the names of the shipped MODELS, asked for where they are said."""

    invoked: str
    environ: Mapping[str, str]
    names_a_profile: Callable[[str], bool]
    can_be_read: Callable[[str], bool]
    models: Callable[[], str] = lambda: ""


class _Usage(Exception):
    """A word of HELP stands where one of asb's is due."""


def _refuse(text: str) -> Refused:
    return Refused(2, text)


def _due(words: Words, text: str, beside: str = "") -> str:
    """The first of WORDS, which has to be there: not empty, and none that begins with `-` but BESIDE. TEXT: why the line is refused where it is not."""
    w = words[0] if words else ""
    if w in HELP:
        raise _Usage
    if not w or w.startswith("-") and w != beside:
        raise _refuse(text)
    return w


def _last(words: Words, text: str) -> None:
    """Nothing stands after a verb whose own words end the line, but what asks for the usage."""
    if words and words[0] in HELP:
        raise _Usage
    if words:
        raise _refuse(text)


# ---- the verbs' own words: each takes the WORDS after the verb, and says how many are its own, and what they are ----

type Own = tuple[int, Words]


def _none(words: Words, host: Host) -> Own:
    return 0, ()


def _roles(words: Words, host: Host) -> Own:
    own = words[:next((i for i, w in enumerate(words) if w.startswith("-")), len(words))]
    for w in own:
        if host.names_a_profile(w):
            raise _refuse("'%s' names an agent, not a role: --agent %s, or [agent:<glob>] command" % (w, w))
    return len(own), own


def _list(words: Words, host: Host) -> Own:
    own = words[:1] if words and not words[0].startswith("-") else ()
    if own and host.names_a_profile(own[0]):
        raise _refuse("'%s' names an agent, and what --list and --list-all read is a word to look for, in the roles of every agent" % own[0])
    return len(own), own


def _apply(words: Words, host: Host) -> Own:
    text = "--apply needs a section and a line: --apply '[SECTION]' LINE... (e.g. --apply '[allow]' example.com)"
    _due(words, text)
    if len(words) < 2:
        raise _refuse(text)
    return len(words), words


def _setup_remote(words: Words, host: Host) -> Own:
    text = ("--setup-remote takes a [remote:ALIAS] section of this project's .agent-sandbox, or a destination, and nothing after it but --port, or --status or --shutdown after an ALIAS: "
            "--setup-remote ALIAS [--status | --shutdown], or --setup-remote [ACCOUNT@]HOST[:SSHPORT] [--port [ADDR:]PORT]")
    own = (_due(words, text),)
    if words[1:2] == ("--port",):
        own += ("--port", _due(words[2:], text))
    elif words[1:2] in (("--status",), ("--shutdown",)):
        own += words[1:2]
    _last(words[len(own):], text)
    return len(own), own


def _install(words: Words, host: Host) -> Own:
    text = "--install takes an agent, optionally @VERSION, and nothing else on the line but --from FILE, then optionally --sha256 SUM: %s --install AGENT[@VERSION] [--from FILE [--sha256 SUM]]" % host.invoked
    if "--sha256" in words and "--from" not in words:
        text = "--install: --sha256 checks a local file, so it needs --from FILE: %s --install AGENT[@VERSION] --from FILE --sha256 SUM" % host.invoked
    own = (_due(words, text),)
    for option in "--from", "--sha256":
        if words[len(own):][:1] != (option,):
            break
        own += (option, _due(words[len(own) + 1:], text))
    _last(words[len(own):], text)
    return len(own), own


def _set_default_agent(words: Words, host: Host) -> Own:
    text = "--set-default-agent takes an agent, or nothing to print the one set, and nothing else on the line: %s --set-default-agent [AGENT]" % host.invoked
    own = (_due(words, text),) if words else ()
    _last(words[1:], text)
    return len(own), own


INIT = {"--env": "a conda environment's name", "--shared-env": "a conda environment's name or path", "--env-dir": "a directory name, e.g. --env-dir _env", "--conda-base": "a base: host or sandbox",
        "--no-env": "", "--enable-gpu": "", "--disable-gpu": ""}  # --init's own flags, as FLAGS has asb's
_COUNT = re.compile("[a-z][^=]*=")                                # ROLE=N


def _init(words: Words, host: Host) -> Own:
    """MODEL, then each `ROLE=N`, and each option as `--env=NAME` or `--no-env`."""
    own = (_due(words, "--init needs a model: --init MODEL [ROLE=N ...] [--env NAME | --shared-env NAME] (shipped: %s)" % host.models()),)
    n = 1
    while n < len(words):
        name, sep, value = words[n].partition("=")
        if INIT.get(name):
            value, used = _value(words[n:], "--init: %s needs %s" % (name, INIT[name]))
            n, own = n + used, (*own, "%s=%s" % (name, value))
        elif (name in INIT and not sep) or _COUNT.match(words[n]):
            n, own = n + 1, (*own, words[n])
        else:
            break
    return n, own


def _value(words: Words, text: str, beside: str = "") -> tuple[str, int]:
    """The value of the flag that is the first of WORDS, after its `=` or as the next word, and how many words the two are. TEXT: why the line is refused where there is none."""
    _, sep, value = words[0].partition("=")
    if not sep:
        return _due(words[1:], text, beside), 2
    if not value:
        raise _refuse(text)
    return value, 1


# ---- the verbs ----

class Verb(NamedTuple):
    """OWN: the reader of its own words. READS: how many words of the command it reads: none, the first, which names the agent, or all (-1). FORM: how it is typed."""

    form: str = ""
    own: Callable[[Words, Host], Own] = _none
    reads: int = 0


LAUNCH, ALL = "", -1
VERBS = {
    LAUNCH: Verb("[ENGINE FLAGS] CMD [AGENT ARGS]", reads=ALL),
    "--exec": Verb("--profile NAME --exec CMD [ARGS]", reads=ALL),
    "--serve": Verb("--role NAME --serve CMD [AGENT ARGS]", reads=ALL),
    "--roles": Verb("--roles ROLE... [ENGINE FLAGS], each role's agent by --agent AGENT or [agent:<glob>] command", _roles),
    "--status": Verb("--status [AGENT]", reads=1),
    "--shutdown": Verb("--shutdown [AGENT]", reads=1),
    "--delete": Verb("--delete [AGENT]", reads=1),
    "--reset": Verb("--reset CHANNEL|PATH [AGENT]", reads=1),
    "--summarize": Verb("--summarize [AGENT]", reads=1),
    "--check": Verb("--check [AGENT]", reads=1),
    "--trust": Verb("--trust [--yes] [--all]"),
    "--apply": Verb("[--yes] [--all] --apply '[SECTION]' LINE...", _apply),
    "--init": Verb("--init MODEL [ROLE=N ...] [--env NAME | --shared-env NAME | --no-env] [--env-dir DIR] [--conda-base host|sandbox]", _init),
    "--list": Verb("--list [WORD]", _list),
    "--list-all": Verb("--list-all [WORD]", _list),
    "--setup-remote": Verb("--setup-remote ALIAS|DEST", _setup_remote),
    "--install": Verb("--install AGENT[@VERSION] [--from FILE [--sha256 SUM]]", _install),
    "--set-default-agent": Verb("--set-default-agent [AGENT]", _set_default_agent),
    "--login": Verb("[--agent AGENT] --account NAME --login"),
    "--version": Verb("--version"),
}
USAGE = "--help"  # the verb of a line that asks for the usage
_LISTS = ("--list", "--list-all")

_OF_A_ROLE = (LAUNCH, "--roles", "--login", "--status", "--shutdown", "--delete", "--reset", "--check", "--summarize", "--serve")
_GOES_WITH = {  # a flag that goes with some verbs alone: which, and what is said beside another
    "--all": (("--trust", "--check", "--apply"), "--all shows the whole review of the .agent-sandbox; it goes with --trust, --check or --apply (before --apply's words), not on its own or with another verb: {invoked} --trust --all"),
    "--yes": (("--trust", "--apply"), "--yes answers yes to the review's question about the .agent-sandbox, and beside --apply for the lines that it adds alone; it goes with --trust or --apply (before --apply's words), not on its own or with another verb: {invoked} --trust --yes"),
    "--resume": ((LAUNCH, "--roles"), "--resume resumes the agent's last session at a launch; it is not combined with {verb}"),
    "--agent": (_OF_A_ROLE, "--agent names a role's agent for a launch, a role verb or --check; it is not combined with {verb}"),
    "--account": ((*_OF_A_ROLE, "--exec"), "--account names a role's account for a launch, a role verb or --check; it is not combined with {verb}"),
}


# ---- a line ----

@dataclasses.dataclass(frozen=True, slots=True)
class Line:
    """The VERBS that are on it, each as often as it is given, or USAGE; those WORDS; the VALUES of each flag that is given, none for one that takes
    none; the COMMAND and its words, untouched; how many words are asb's OWN; and the role of the ENVIRONMENT, or ""."""

    verbs: Words
    words: Words = ()
    values: Mapping[str, Words] = dataclasses.field(default_factory=dict)
    command: Words = ()
    own: int = 0
    environment: str = ""

    @property
    def verb(self) -> str:
        """What the line does: LAUNCH, USAGE, or one of VERBS. A pane of --roles can hold a role that --serve serves."""
        return next((v for v in self.verbs if v != "--serve"), "--serve" if self.verbs else LAUNCH)

    def has(self, flag: str) -> bool:
        return flag in self.values

    def each(self, flag: str) -> Words:
        return self.values.get(flag, ())

    def last(self, flag: str) -> str:
        """Its value that counts; "" where it is not given: none that is given is empty."""
        return self.each(flag)[-1] if self.each(flag) else ""

    @property
    def role(self) -> tuple[str, str]:
        """The role that the line acts on, and where it was said; both "" where the line names none."""
        if self.verb == "--roles":
            return "", ""
        if self.has("--role"):
            return self.last("--role"), "--role"
        return (self.environment, "AGENT_SANDBOX_ROLE") if self.environment else ("", "")

    @property
    def forms(self) -> list[Form]:
        """What --agent and --account say."""
        return [agent.form(flag, v) for flag in ("--agent", "--account") for v in self.each(flag)]


def read(words: Iterable[str], host: Host) -> Line:
    """What WORDS say. Refused: the first that is broken, or what the line cannot say (refusals)."""
    line = _parsed(tuple(words), host)
    if line.verb != USAGE:
        for text in refusals(line, host):
            raise _refuse(text)
    return line


def _parsed(words: Words, host: Host) -> Line:
    given: dict[str, Words] = {}
    verbs: list[str] = []
    own: Words = ()
    n, environment = 0, host.environ.get("AGENT_SANDBOX_ROLE", "")
    try:
        while n < len(words) and "--exec" not in verbs:
            name, sep, _ = words[n].partition("=")
            if words[n] in HELP:
                raise _Usage
            if name in FLAGS and (FLAGS[name].value or not sep):
                flag, value, used = FLAGS[name], (), 1
                if flag.value:
                    said, used = _value(words[n:], "%s needs %s" % (name, flag.value), BASE if name == "--account" else "")
                    value = (*(given.get(name, ()) if flag.each else ()), said)
                given[name] = value
                n += used
                if name in VERBS:
                    verbs.append(name)
            elif words[n] in VERBS and words[n]:
                if name in _LISTS:  # the last of the two counts
                    verbs, own = [v for v in verbs if v not in _LISTS], ()
                verbs.append(name)
                while name == "--apply" and words[n + 1:n + 2] in (("--all",), ("--yes",)):  # before its words, on either side of it
                    given[words[n + 1]], n = (), n + 1
                used, its = VERBS[name].own(words[n + 1:], host)
                own, n = its or own, n + 1 + used
            elif words[n].startswith("-"):
                raise _refuse("'%s' is not an option of agent-sandbox. Its options come before the command, and the agent's after it: %s [ENGINE FLAGS] CMD [AGENT ARGS], e.g. %s --role reviewer claude -r"
                              % (words[n], host.invoked, host.invoked))
            else:
                break
    except _Usage:
        return Line((USAGE,), environment=environment)
    return Line(tuple(verbs), own, given, words[n:], n, environment)


# ---- what a line cannot say ----

def refusals(line: Line, host: Host) -> Iterator[str]:
    """Why LINE is refused, each reason that there is, the first first."""
    verb, verbs, command = line.verb, line.verbs, line.command
    for v in verbs:
        if verbs.count(v) > 1:
            yield "%s is given once" % v + (", with every role after it" if v == "--roles" else "")
    if len(set(verbs)) > 1 and set(verbs) != {"--roles", "--serve"}:
        yield "%s and %s are two verbs, and a line does one: run them on their own" % tuple(dict.fromkeys(verbs))[:2]
    yield from _alone(line, host)
    reads = VERBS[verb].reads
    if reads != ALL and len(command) > reads:
        yield "'%s' is nothing that %s reads: %s %s" % (command[reads], verb, host.invoked, VERBS[verb].form)
    for flag, (goes_with, text) in _GOES_WITH.items():
        beside = [v for v in verbs or (LAUNCH,) if v not in goes_with]
        if line.has(flag) and beside:
            yield text.format(invoked=host.invoked, verb=beside[0])
    beside = [v for v in verbs if v not in ("--exec", "--roles")]
    if line.last("--preset") == "none" and beside:
        yield "--preset none runs the agent, or --exec's command, with no sandbox; it is not combined with %s" % beside[0]
    yield from (f.bad for f in line.forms if f.bad)
    yield from _roles_named(line, host)
    yield from _command(line, host)
    if verb == "--init":
        yield from _environments(line.words)
    yield from _forms(line, host)


def _alone(line: Line, host: Host) -> Iterator[str]:
    """A verb that is the whole line, but for what it names."""
    if line.verb == "--login" and (line.values.keys() - {"--agent", "--account"} or any(len(v) > 1 for v in line.values.values())):
        yield "--login takes --agent AGENT and --account NAME, each at most once, and nothing else on the line: %s [--agent AGENT] --account NAME --login" % host.invoked
    if line.verb in ("--install", "--set-default-agent") and line.values:
        yield "%s takes nothing else on the line: %s %s" % (line.verb, host.invoked, VERBS[line.verb].form)


def _roles_named(line: Line, host: Host) -> Iterator[str]:
    if line.verb == "--roles":
        for i, r in enumerate(line.words):
            if not role_name_ok(r):
                yield "--roles: '%s' is not a role name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters" % r
            if r in line.words[:i]:
                yield "--roles: role '%s' is listed twice; a role runs in one pane" % r
        if line.has("--role"):
            yield "--roles opens a pane per role, each with its own --role; it is not combined with --role"
        if line.has("--profile"):
            yield "--roles takes no --profile: each role's agent names its profile, --agent AGENT or [agent:<glob>] command = AGENT"
    elif line.verb == "--serve" and not line.role[0]:
        yield "--serve needs the role it serves: %s --role NAME --serve CMD (its [serve:NAME] section says what to wait on and what to say)" % host.invoked


def _command(line: Line, host: Host) -> Iterator[str]:
    if line.has("--agent") and line.command:
        yield ("the agent is named once: --agent %s or the command '%s', not both. Its arguments go after the command, %s [ENGINE FLAGS] CMD [AGENT ARGS], or in .agent-sandbox, [agent:ROLE] command = AGENT ARGS"
               % (line.each("--agent")[0], line.command[0], host.invoked))
    if line.command[:1] == ("",):
        yield "the command is empty, as an unset variable leaves it: %s %s" % (host.invoked, VERBS[line.verb].form)
    if line.verb == "--exec" and not line.command:
        yield "--exec needs a command, e.g. --exec bash -l"


def _environments(words: Words) -> Iterator[str]:
    """Of --init's own."""
    named = [w for w in words[1:] if w.startswith(("--env=", "--shared-env="))]
    if len(named) > 1:
        yield "--init: one environment: --env NAME (this project's own) or --shared-env NAME (another project's), once"
    if "--no-env" in words and (named or any(w.startswith("--conda-base=") for w in words)):
        yield "--init: --no-env asks for no environment, and --env, --shared-env or --conda-base gives one: one or the other"


_LIFETIME = re.compile("[0-9]+[smhdwSMHDW]?")


def _forms(line: Line, host: Host) -> Iterator[str]:
    """What the values may be, of the line and of the environment that is read with it."""
    if line.has("--ssh-unrestricted") and line.has("--ssh"):
        yield "--ssh-unrestricted and --ssh HOST are mutually exclusive"
    life, key = line.last("--ssh-timeout"), line.last("--ssh-key")
    if life and not _LIFETIME.fullmatch(life):
        yield "--ssh-timeout: bad lifetime '%s' (seconds, or e.g. 30m, 2h)" % life
    if key and not host.can_be_read(key):
        yield "--ssh-key: cannot read '%s'" % key
    yield from ("--allow: bad host '%s' (expected a hostname, or .domain)" % h for h in line.each("--allow") if not values.HOST.fullmatch(h))
    yield from ("--host-port: " + bad for p in line.each("--host-port") if (bad := values.host_port_fault(p)))
    yield from ("--agent-port" + bad for p in line.each("--agent-port") if (bad := values.agent_port_fault(p)))
    verbose, profiles = host.environ.get("AGENT_SANDBOX_VERBOSE", ""), host.environ.get("AGENT_SANDBOX_PROFILE_DIR", "")
    if verbose not in ("", "on", "1", "off", "0"):
        yield "AGENT_SANDBOX_VERBOSE='%s' is not recognised (use 'on' or 'off')" % verbose
    if profiles and not profiles.startswith("/"):
        yield "AGENT_SANDBOX_PROFILE_DIR='%s' is not an absolute path: the profiles would be those of the directory that asb is run in" % profiles
