"""WHAT THE SANDBOX MAY REACH, for a line of asb (#504, Stage 5a): the network and its ports, the hosts, ssh, conda, the GPU, the system calls; and what the agent is told and forwarded.

ONE RULE FOR A WORD OF A FEW, `_word`: the environment's variable, else the project's file, else the default. A variable with a value that is none is refused, before anything is made; a line of the file
with one is no line (core/policy.py). A LIST adds: the line's, the environment's, the file's for the role, each value once.

`reach` is asked by a line that may start or join a sandbox, and by --check, which it refuses as it does the launch (`needed`). It reads no file of the project's: the view of it is handed over. What a
sandbox is built from these is the engine's later phases' (Stage 5a, the build)."""

from __future__ import annotations

import contextlib
import dataclasses
import os
import re
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

from ..core import Refused, conda, tilde, values
from ..core.conda import Conda
from ..core.connect import at_home
from ..core.files import globbed
from ..core.line import Line
from ..core.policy import SECTIONS, Entry, View, resolved, spelled
from ..core.protected import Guard
from ..core.text import awk_fields, realpath_s

DEVICES = "/dev/nvidia* /dev/kfd /dev/dri"  # the GPUs' nodes where nobody names them: NVIDIA's, AMD's ROCm, the render nodes
CACHE = "/.cache/agent-sandbox/conda-pkgs"  # conda's packages where nobody says, below the home: every sandbox's
PORTS = (("--host-port", "AGENT_SANDBOX_HOST_PORTS", "host-port"), ("--agent-port", "AGENT_SANDBOX_AGENT_PORTS", "agent-port"))  # each direction: its flag, its variable and its key of [net]
_NEEDS_NONE = ("--status", "--shutdown", "--delete", "--reset")


class Word(NamedTuple):
    """A VALUE, and WHERE it was said: a variable's name, a section with its key, or "", the default."""

    value: str
    where: str = ""

    def said(self, key: str = "") -> str:
        """As it was said; by the KEY of the file's, where nobody did."""
        return "%s = %s, the default" % (key, self.value) if not self.where else ("%s=%s" if self.where.startswith("AGENT_SANDBOX_") else "%s = %s") % (self.where, self.value)


class Ports(NamedTuple):
    """Those of one direction, EACH in its one spelling; it is CLOSED, whatever else names one; and the line's OWN, with the environment's: a join is checked on them (until Stage 6)."""

    each: tuple[str, ...] = ()
    closed: bool = False
    own: tuple[str, ...] = ()


class Inside(NamedTuple):
    """What the sandbox is given of conda's. WHOSE it is, or None, where no conda is in play; the BASE that is bound; the environment that is active inside: its prefix, ENV, its NAME and the
    shell's LEVEL, each "" for none; and the PATH. And is it in PLAY, so that a launch binds it, and not looked for by --check alone?"""

    whose: Conda | None
    base: str
    env: str
    name: str
    level: str
    path: str
    play: bool = False


@dataclasses.dataclass(frozen=True, slots=True)
class Reach:
    net: Word
    seccomp: Word
    filter: str  # of system calls, the one that install.sh compiled for this host; "" where there is none, or none is wanted
    gpu: Word
    briefing: Word
    devices: Word  # which nodes are the GPUs', as globs
    nodes: tuple[str, ...]  # those of them that are on this host; none where the GPUs are off
    absent: tuple[str, ...]  # each glob that has none, of a list that somebody named
    write: Word  # may the active environment of conda's be written: `1` alone is yes
    pkgs: Word  # conda's package cache; "": asb's
    retrieve_only: bool
    public: bool  # every public host
    git: str  # of git over HTTPS: `fetch` alone, or `refuse`; "": all of it
    allow: tuple[str, ...]
    deny: tuple[str, ...]
    rules: tuple[Word, ...]  # permission rules, for the agent's settings
    forward: tuple[str, ...]
    forward_own: tuple[str, ...]  # the environment's own: a join is checked on them (until Stage 6)
    sets: tuple[tuple[str, str], ...]  # what the file gives a variable, for a profile that lets it
    ssh: tuple[tuple[str, tuple[str, ...]], ...]  # each host, with every place that names it
    unrestricted: bool  # the key goes to every host
    conda: Inside
    host_ports: Ports
    agent_ports: Ports
    said: tuple[tuple[bool, str], ...]  # each sentence, and is it said without --verbose?

    @property
    def broker(self) -> bool:
        return bool(self.ssh) or self.unrestricted

    @property
    def fields(self) -> dict[str, object]:
        """What it has but what is SAID, for the launch itself (given.Handed); `read` makes it of what json made of them."""
        return {f.name: getattr(self, f.name) for f in dataclasses.fields(self) if f.name != "said"}

    @classmethod
    def read(cls, fields: Mapping[str, Any]) -> Reach:
        def fixed(x: Any) -> Any:
            return tuple(map(fixed, x)) if isinstance(x, list) else x
        x = {name: fixed(value) for name, value in fields.items()}
        whose, *inside = x["conda"]
        made = {name: Word(*x[name]) for name in ("net", "seccomp", "gpu", "briefing", "devices", "write", "pkgs")}
        return cls(**{**x, **made, "rules": tuple(Word(*w) for w in x["rules"]), "conda": Inside(whose and Conda(*whose), *inside), "host_ports": Ports(*x["host_ports"]), "agent_ports": Ports(*x["agent_ports"])}, said=())


def needed(x: Line) -> bool:
    """Does the line X need any of it? Not one that looks at a role, ends it or undoes what it has, nor one with no sandbox."""
    return x.verb not in _NEEDS_NONE and x.last("--preset") != "none"


def reach(x: Line, view: View | None, environ: Mapping[str, str], project: str) -> Reach:
    """For the line X, by VIEW, the file in force for the role. Refused: why the launch is."""
    r = _Reader(x, view, environ, project)
    net = r.word("net", "mode", "AGENT_SANDBOX_NET", "proxy")
    seccomp = r.word("seccomp", "mode", "AGENT_SANDBOX_SECCOMP", "on")
    gpu, devices = r.word("gpu", "mode", "AGENT_SANDBOX_GPU", "on"), r.word("gpu", "devices", "AGENT_SANDBOX_GPU_DEVICES", DEVICES)
    briefing = r.word("briefing", "mode", "AGENT_SANDBOX_BRIEFING", "on")
    write, pkgs = r.word("conda", "write", "AGENT_SANDBOX_CONDA_WRITE", ""), r.word("conda", "pkgs", "AGENT_SANDBOX_CONDA_PKGS", "")
    own = _names(environ.get("AGENT_SANDBOX_FORWARD", ""))
    forward, none = _split([*own, *(n for e in r.many("env", "forward") for n in _names(e.value))])
    if none:
        r.say("not forwarded, as it is no variable's name: " + " ".join(none))
    inside = r.conda()
    ssh, unrestricted = r.ssh()
    host_ports, agent_ports = (r.ports(*x) for x in PORTS)
    calls = filter_at(environ, project) if seccomp.value == "on" else ""
    nodes = {g: _nodes(g) for g in awk_fields(devices.value)} if gpu.value == "on" else {}
    return Reach(net, seccomp, calls if os.access(calls, os.R_OK) else "", gpu, briefing, devices, tuple(n for each in nodes.values() for n in each), tuple(g for g, each in nodes.items() if not each and devices.where), write, pkgs, r.flag("retrieve-only") == "on", r.flag("hosts") == "public", {"allow": ""}.get(git := r.flag("git"), git),
                 _once([*x.each("--allow"), *(e.value for e in r.many("allow"))]), _once(e.value for e in r.many("deny")),
                 tuple(Word(v, next(_at(e) for e in r.many("permissions") if e.value == v)) for v in _once(e.value for e in r.many("permissions"))), forward, _split(own)[0], tuple((n.strip(), v.strip()) for n, _, v in (e.value.partition("=") for e in r.many("env", "set"))), ssh, unrestricted, inside, host_ports, agent_ports, tuple(r.said))


def filter_at(environ: Mapping[str, str], project: str) -> str:
    """Where install.sh puts the filter of system calls for this machine."""
    return "%s/%s.bpf" % (realpath_s(project, environ.get("AGENT_SANDBOX_SECCOMP_DIR") or environ["HOME"] + "/.local/share/agent-sandbox/seccomp"), os.uname().machine)


def judged(r: Reach, view: View | None, guard: Guard, project: str, native: bool) -> None:
    """Refused: conda's base, its environment, its configuration or its package cache, as R has them, is given to no sandbox, by its name or by where it leads, as a line of [connect] for it is refused. What is written, by a key or the variable, is judged whether conda is in
    play or not; what nobody wrote where it is, but not under NATIVE, where the home is there whole. (plan.conda judges where each leads by the launch's own reading.)"""
    write = "read-write" if r.write.value == "1" else "read-only"
    prefix, home = view.one("conda", "prefix") if view else None, guard.home
    found = []
    if prefix and prefix.value and not conda.whole(at := realpath_s(project, at_home(prefix.value, home)), home):  # such a one is passed over, which is said
        found.append(("%s prefix = %s" % (_at(prefix), prefix.value), at, write))
    if r.pkgs.value:
        found.append(("%s = %s" % (r.pkgs.where, tilde(r.pkgs.value, home)), realpath_s(project, r.pkgs.value), "read-write"))
    if not native:
        if r.conda.env and os.path.isdir(r.conda.env):
            name = view.one("conda", "name") if view else None
            by = "%s name = %s" % (_at(name), name.value) if name and name.value and r.conda.whose and r.conda.env == r.conda.whose.env(name.value, project) else "conda's environment %s" % tilde(r.conda.env, home)
            found.append((by, r.conda.env, write))
        if r.conda.play and os.path.isdir(r.conda.base) and os.path.realpath(r.conda.base) != os.path.realpath(guard.root):  # asb's own root is asb's
            found.append(("conda's base", r.conda.base, "read-only"))
        if r.conda.play:
            found += [("conda's configuration", home + "/" + x, "read-only") for x in (".condarc", ".mambarc") if os.path.isfile(home + "/" + x)]
        if r.conda.play and not r.pkgs.value:
            found.append(("conda's package cache", home + CACHE, "read-write"))
    for what, path, mode in found:
        if why := guard.source(path, mode):
            old = os.path.dirname(path) == guard.root + "/envs"
            raise Refused(1, "%s: refusing '%s'%s%s" % (what, tilde(path, home), why, " A project's environments are now in a directory of its own: %s" % conda.own_env(guard.root, os.path.basename(path), project) if old else ""))


def working(directory: str, guard: Guard) -> bool:
    """Is the working DIRECTORY, a real path, bound as the project? The home is not, whatever name HOME has for it. Refused: it is given to no sandbox, by a protected place's name or by where that leads."""
    if directory == os.path.realpath(guard.home):
        return False
    if guard.whole(directory):
        raise Refused(1, "refusing to bind '%s' as CWD (it contains $HOME). Run from a project directory." % directory)
    if place := guard.protected(directory):
        raise Refused(1, "refusing to bind '%s' as CWD: it %s. Run from a project directory." % (directory, place))
    return True


class _Reader:
    def __init__(self, x: Line, view: View | None, environ: Mapping[str, str], project: str) -> None:
        self.x, self.view, self.environ, self.project, self.home = x, view, environ, project, environ["HOME"]
        self.said: list[tuple[bool, str]] = []

    def say(self, text: str, always: bool = True) -> None:
        if (always, text) not in self.said:
            self.said.append((always, text))

    def one(self, section: str, key: str) -> Entry | None:
        return self.view.one(section, key) if self.view else None

    def many(self, section: str, key: str = "") -> tuple[Entry, ...]:
        return self.view.many(section, key) if self.view else ()

    def flag(self, key: str) -> str:
        """A key of [net]'s that the file alone has."""
        e = self.one("net", key)
        return spelled(e.value) if e else ""

    def word(self, section: str, key: str, variable: str, default: str) -> Word:
        """The one rule: the VARIABLE's word, else the file's, else the DEFAULT."""
        words, e = SECTIONS[section].keys[key].words, self.one(section, key)
        by = spelled(self.environ.get(variable, "")) if words else self.environ.get(variable, "")
        if by and words and by not in words:
            raise Refused(2, "%s='%s' is none of %s" % (variable, self.environ[variable], ", ".join(words)))
        # a list of devices may be empty, and is one; an empty word is none
        file = None if e is None or not (e.value or key == "devices") else spelled(e.value) if words else resolved(e, self.home)
        where = "%s %s" % (_at(e), key) if e else ""
        if by:
            if file is not None and file != by:
                self.say("%s=%s is used, and not %s = %s of .agent-sandbox" % (variable, by, where, file))
            return Word(by, variable)
        if file is None:
            return Word(default)
        self.say("using %s = %s from .agent-sandbox" % (where, file), always=False)
        return Word(file, where)

    def ssh(self) -> tuple[tuple[tuple[str, tuple[str, ...]], ...], bool]:
        """The hosts, each with where it is named, the file first; and is the key to go to every one?"""
        line, file, unrestricted = self.x.each("--ssh"), self.many("ssh"), self.x.has("--ssh-unrestricted")
        if unrestricted and file:
            self.say("--ssh-unrestricted: the key is loaded without a constraint, so the .agent-sandbox [ssh] hosts (%s) are reachable with the rest" % " ".join(_once(e.value for e in file)))
        hosts = _once(line if unrestricted else [*line, *(e.value for e in file)])
        if not hosts and not unrestricted and (self.x.has("--ssh-key") or self.x.has("--ssh-timeout")):
            raise Refused(2, "--ssh-key / --ssh-timeout need --ssh HOST, --ssh-unrestricted, or an .agent-sandbox [ssh] host for this role")
        return tuple((h, _once([*(".agent-sandbox " + _at(e) for e in file if e.value == h), *(["--ssh"] if h in line else [])])) for h in hosts), unrestricted

    def ports(self, flag: str, variable: str, key: str) -> Ports:
        """FLAG's, the VARIABLE's and the file's KEY's. Refused: one is no port, or one port has two addresses."""
        def port(token: str) -> str:
            why = values.agent_port_fault(token) if key == "agent-port" else (w := values.host_port_fault(token)) and ": " + w
            if why:
                raise Refused(1, flag + why)
            return "none" if token == "none" else (values.agent_port(token) or token) if key == "agent-port" else str(int(token))
        own = _once(port(t) for t in [*self.x.each(flag), *re.findall("[^, \t\n]+", self.environ.get(variable, ""))])
        every = _once([*own, *(port(e.value) for e in self.many("net", key) if e.value)])
        each = tuple(p for p in every if p != "none")
        at: dict[str, str] = {}
        for p in each:
            number = p.rpartition(":")[2]
            if at.setdefault(number, p) != p:
                raise Refused(1, "%s: port %s is named twice, as %s and %s; one address per port" % (flag, number, at[number], p))
        return Ports((), True, own) if "none" in every else Ports(each, False, own)

    # ---- conda ----

    def conda(self) -> Inside:
        """The environment that the file names takes the place of the shell's; and the PATH is as `conda activate` would have it."""
        env = self.environ
        conda.asked(env)  # a word that is none is refused whatever is in play
        shell, path = env.get("CONDA_PREFIX", ""), env.get("PATH", "")
        over = shell != "" and conda.whole(shell, self.home) != ""  # none, and conda is in play as with any other
        given = Inside(None, "", *(("", "", "") if over else (shell, env.get("CONDA_DEFAULT_ENV", ""), env.get("CONDA_SHLVL", ""))), path)
        name, prefix, base = (e.value if (e := self.one("conda", k)) else "" for k in ("name", "prefix", "base"))
        play = bool(name or prefix or over or conda.active(env))
        if not play and self.x.verb != "--check":
            return given
        c = conda.whose(env, base)
        for text in (*([conda.passed_over(shell, self.home)] if over and not c.own else []), *c.said):
            self.say(text)
        given = given._replace(whose=c, base=c.base, play=play)
        dirs = [d for d in path.split(":") if d]
        left = c.own and shell != "" and not shell.startswith(c.root + "/")
        if left:
            self.say("the active conda env %s is the host's: not bound; conda base = sandbox (%s)" % (shell, c.why), always=False)
            given = given._replace(env="", name="")
        if c.own:
            given = given._replace(level="")  # the shell's, of the host's conda
        there = bool(conda.active(env)) and not left
        at = self._named(c, name, there) if name else self._at(c, prefix, there) if prefix else ""
        if at and at != shell:
            old, new = shell + "/bin", at.rstrip("/") + "/bin"
            dirs = [new if d == old else d for d in dirs if d != new] if shell and old in dirs else [new, *(d for d in dirs if d != new)]
        elif not at and not there and not c.own and c.base and (name or prefix) and os.path.isdir(c.base + "/condabin") and c.base + "/condabin" not in dirs:
            dirs = [c.base + "/condabin", *dirs]  # so that conda runs inside, and can make it
        if at:
            given = given._replace(env=at, name=name or at)
        if c.own and play:
            dirs = [c.tool, *(d for d in dirs if d not in (c.tool, *([shell + "/bin"] if left else []), *([c.host + "/condabin", c.host + "/bin"] if c.host else [])))]
        changed = dirs != [d for d in path.split(":") if d]
        return given._replace(path=":".join(dirs) if changed else path)

    def _named(self, c: Conda, name: str, there: bool) -> str:
        """The prefix of the file's `name`, where it is an environment; else "", and why is said."""
        at = c.env(name, self.project)
        if at:
            conda.fits(at, ".agent-sandbox: [conda] name = " + name)
        if at and self._whole(at):
            return ""
        if self._is_one(at, name):
            return at
        said = ".agent-sandbox: conda env '%s' " % name
        if not at:
            self.say(said + "not found: " + _no_base(c, there))
        elif os.path.isdir(at):
            self.say(said + "is not a conda env yet (no conda-meta/ in %s): %s" % (at, _runs(c)))
        else:
            self.say(said + "not found under %s: %s (%s/envs is not writable here)" % (os.path.dirname(at), _runs(c), c.base))
        old = "%s/envs/%s" % (c.root, name)
        if c.own and os.path.isdir(old + "/conda-meta"):
            self.say(".agent-sandbox: %s is where agent-sandbox once kept it; a project's environments are now in a directory of its own: rebuild it at %s, or move it there "
                     "(a moved environment's scripts still name the old path)" % (old, at))
        return ""

    def _at(self, c: Conda, prefix: str, there: bool) -> str:
        """The same of the file's `prefix`: a path of the project's, under `~`, or absolute."""
        at = realpath_s(self.project, self.home + prefix[1:] if prefix == "~" or prefix.startswith("~/") else prefix)
        conda.fits(at, ".agent-sandbox: [conda] prefix = " + prefix)
        if self._whole(at):
            return ""
        if self._is_one(at, prefix):
            return at
        self.say(".agent-sandbox: conda prefix '%s' is not a conda env yet%s" % (
            prefix, " (no conda-meta/ in %s): %s, so it can be created there" % (at, _runs(c).partition(", so")[0]) if c.base else ": " + _no_base(c, there)))
        return ""

    def _whole(self, at: str) -> bool:
        """Is AT no environment, as it is the root, the home or what holds it? It is said, always."""
        over = conda.whole(at, self.home) != ""
        if over:
            self.say(conda.passed_over(at, self.home))
        return over

    def _is_one(self, at: str, written: str) -> bool:
        if not (at and os.path.isdir(at + "/conda-meta")):
            return False
        self.say("using conda env '%s' from .agent-sandbox" % written, always=False)
        return True


def _nodes(glob: str) -> list[str]:
    """What GLOB, an absolute path of globs, matches on this host."""
    with contextlib.suppress(OSError):
        return [n for n in globbed(glob.split("/")[1:]) if os.path.exists(n)] if glob[:1] == "/" else []
    return []


def _runs(c: Conda) -> str:
    return ("agent-sandbox's conda root %s is bound read-only, so micromamba runs" if c.own else "the conda base %s is bound read-only, so conda runs") % c.base


def _no_base(c: Conda, there: bool) -> str:
    return ("the host's conda base is not bound" if c.over else "no conda base was found on this host") + (", only the active env" if there else "")


def _at(e: Entry) -> str:
    """The section that E is written in."""
    return "[%s]" % e.section if e.glob == "*" else "[%s:%s]" % (e.section, e.glob)


def _once(xs: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(xs))


def _names(text: str) -> list[str]:
    return re.findall("[^:, \t\n]+", text)


def _split(names: Iterable[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The NAMES that a variable may have, and the others."""
    every = _once(names)
    good = tuple(n for n in every if values.VARIABLE.fullmatch(n))
    return good, tuple(n for n in every if n not in good)
