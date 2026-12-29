"""One line of [connect], KEY = MODE [SOURCE] [SCOPE], and what it declares (#504, Stage 5a): for the review, for --init, and for a launch, whose own reader the engine still has.

THE KEY ends at the first `=`. With a `/` in it it is a path; else a channel of the profile's, or `project`, the working tree. THE SOURCE is what the key follows outside: the agent's own
install, or the same path; `outside:PATH`; or `sandbox:[PROJECT][@ROLE]`, another role's store, which is read and never written. THE SCOPE is whose the storage is: the role's, a run's or a join's.

`declared` is the one reader: what a line declares, or Bad, why a launch refuses it. What several lines declare together is the launch's to say."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from typing import NamedTuple

from . import Refused, tilde
from .contract import MODES, SLUG, Contract
from .document import squash
from .files import no_controls
from .policy import PRESETS, read
from .protected import COMMANDS, Guard, agents_own
from .stores import role_name_ok
from .text import BLANKS, awk_fields, realpath_s
from .values import under

PROJECT = "project"
# why no line has the sandbox write what the role's own policy is made of: the project's file, and what the role is briefed from
OWN_FILE = "the sandbox's own policy file is never the agent's to write (#143). Any other mode keeps its writes inside; 'copy' gives it a copy of its own"
OWN_PURPOSE = "a role's purpose file and its addenda are part of its approved policy (#222, #353). Any other mode keeps its writes inside"
_SCOPES = ("run-scoped", "join-scoped")
_PLACEHOLDER = re.compile(r"\{[a-z][a-z0-9_:-]*\}")


class Bad(Exception):
    """A line that a launch refuses, and why: what it says after where the line stands."""


class Lacks(Bad):
    """The profile has not what the line names: another may."""


class Outside(NamedTuple):
    path: str


class Store(NamedTuple):
    """That of ROLE in the PROJECT at a path, as WRITTEN."""

    project: str
    role: str
    written: str


class Declared(NamedTuple):
    """Of KEY, a channel, PROJECT, or the place of a path, by its name: the MODE, the SOURCE, None for the key's own, and the SCOPE, "" for the role's. The key as WRITTEN; is it said to be a DIRECTORY?"""

    key: str
    mode: str
    source: Outside | Store | None = None
    scope: str = ""
    written: str = ""
    directory: bool = False


class Of(NamedTuple):
    """What a line is read beside: the profile's CONTRACT; what is protected, the GUARD's to say; the PROJECT, and the ROLE, "" where it is not known; and the SLUG of the project at a path, its name in
    the agent's own state, "" where the profile's script gives none."""

    contract: Contract
    guard: Guard
    project: str
    role: str
    slug: Callable[[str], str]


def preset_fault(word: str) -> str:
    """Why WORD is no preset that the environment or a project's file may name; "" where it is one, or is empty, which names none."""
    if not word or word in PRESETS:
        return ""
    return {"native": "'native' turns this sandbox's state isolation off entirely, so it is only accepted as the --preset flag -- not from the environment or a project file, which could set it for every "
                      "launch without you noticing",
            "none": "'none' runs the agent with no sandbox at all -- no network policy, no syscall filter -- so it is only accepted as the --preset flag, not from the environment or a project file"}.get(
        word, "unknown preset '%s' (isolated|inherit|shared|native|none); refusing rather than guessing which channels you meant to move" % word)


def place(text: str, project: str, home: str) -> str:
    """The place that TEXT names, by its name alone: `~` is the HOME, and a relative path the PROJECT's."""
    return realpath_s(project, at_home(text, home))


def at_home(x: str, home: str) -> str:
    return home + x[1:] if x == "~" or x.startswith("~/") else x


def of_another(x: str) -> bool:
    """Is X under another user's home, as a shell reads it?"""
    return x.startswith("~") and x != "~" and not x.startswith("~/")


def filled(text: str, of: Of) -> str:
    """TEXT with {profile}, {base}, {slug} and {slug:PATH} filled in. Bad: it names another, or a project by no path; Lacks: the profile has none."""
    out, base = text.replace("{profile}", of.contract.directory), of.contract.base.path
    if "{base}" in out:
        if not base:
            raise Lacks("'%s': {base} needs a profile with an [agent] base; profile '%s' has none" % (out, of.contract.name))
        out = out.replace("{base}", base)
    for m in SLUG.finditer(out):
        path = at_home(m[1], of.guard.home) if m[1] else of.project
        if not path.startswith("/"):
            raise Bad("'%s': %s names a project by an absolute path or one under '~'" % (text, m[0]))
        path = os.path.realpath(path)
        name = of.slug(path)
        if not name or "/" in name:
            raise Lacks("'%s': profile '%s' gave no usable slug for %s" % (text, of.contract.name, path))
        out = out.replace(m[0], name)
    if m := _PLACEHOLDER.search(out):
        raise Bad("'%s': unknown placeholder %s (only {base}, {profile}, {slug} and {slug:PATH} are known)" % (text, m[0]))
    return out


def declared(text: str, of: Of) -> Declared:
    """What the line TEXT declares, one that has an `=`."""
    text = text.strip(BLANKS)
    key, eq, rest = text.partition("=")
    if not eq:
        raise Bad("expected 'channel = mode [source] [scope]', got '%s'" % text)
    is_path = "/" in key
    key = key.strip(BLANKS) if is_path else squash(key)
    mode, *words = awk_fields(rest) or [""]
    scopes, sources = [w for w in words if w.endswith("-scoped")], [w for w in words if not w.endswith("-scoped")]
    if words[2:]:
        raise Bad("trailing '%s' in '%s'; a spec is 'channel = mode [source] [scope]' and nothing more" % (" ".join(words[2:]), text))
    for what, found in ("scopes", scopes), ("sources", sources):
        if found[1:]:
            raise Bad("two %s in '%s' ('%s' and '%s'); a spec carries one" % (what, text, *found))
    scope, source = (scopes or [""])[0], (sources or [""])[0]
    if key == PROJECT:
        return _project(text, mode, source or scope)
    channel = next((c for c in of.contract.channels if c.name == key and c.paths), None)
    if not is_path and channel is None:
        raise Lacks("profile '%s' has no channel '%s'. It carries: %s" % (of.contract.name, key, ", ".join(c.name for c in of.contract.channels if c.paths) or "none"))
    if mode not in MODES:
        raise Bad("unknown mode '%s' for '%s' (%s)" % (mode, key, "|".join(MODES)))
    kind, colon, named = source.partition(":")
    if source not in ("", "native") and not (colon and (kind == "sandbox" or kind == "outside" and named)) or is_path and source == "native":
        raise Bad("'%s' is a path; its source is the same path outside, another written 'outside:<path>', or a sandbox's store, 'sandbox:[PROJECT]@ROLE'. '%s' is none of these." % (key, source) if is_path else
                  "source '%s' is not one this engine knows: 'native', 'outside:<path>' (a channel of one path), or a sandbox's store, 'sandbox:[PROJECT][@ROLE]'" % source)
    if kind == "outside" and channel and len(channel.paths) != 1:
        raise Bad("'%s' has %d paths; an outside source names one, so it is for a channel of one path." % (key, len(channel.paths)))
    store = _store(named, key, mode, scope, of) if kind == "sandbox" else None
    if mode == "read-write" and scope:
        raise Bad("'%s = read-write %s' does not mean anything -- at read-write the sandbox writes the source itself, so there is no sandbox-side storage for a scope to apply to. Drop the scope, or pick "
                  "a mode that keeps the sandbox's writes its own." % (key, scope))
    if scope and scope not in _SCOPES:
        raise Bad("unknown scope '%s' for '%s' (%s; nothing written means the role)." % (scope, key, "|".join(_SCOPES)))
    if scope == "join-scoped" and channel and mode in ("copy", "seed-only", "copy-on-write") and any(k in ("filter", "outside") for p in channel.paths for k, _ in p.says):
        raise Bad("'%s join-scoped' is refused for '%s': its seed is a filtered view of your file, made per launch, not a plain copy. Use '%s' for the role, or 'own join-scoped'." % (mode, key, mode))
    where = placed(key, mode, of) if is_path else key
    return kept(Declared(where, mode, store or (_outside(key, mode, named, is_path, of) if kind == "outside" else None), scope, key, is_path and key.endswith("/")))


def kept(d: Declared) -> Declared:
    """D, whose place and source can stand in a record of what a launch binds: a line for each, parted at its tabs. Bad: one has a tab or a line break in it, which the home's name or a project's can bring too."""
    for path in d.key, d.source.path if isinstance(d.source, Outside) else d.source.project if d.source else "":
        if "\t" in path or "\n" in path:
            raise Bad("refusing '%s': '%s' has a tab or a line break in it, and asb cannot keep such a path on record. Rename it." % (d.written, path))
    return d


def reading(path: str, of: Of) -> str:
    """The line that gives the directory PATH `read-only`; "" where the file's reader takes that line for anything else, or refuses it: a name may have in it what ends a key, begins a comment, or is filled in."""
    line = tilde(path, of.guard.home) + "/ = read-only"
    try:
        no_controls("", line + "\n", 1)
        lines = [declared(e.value, of) for e in read("[connect]\n%s\n" % line).everyone().many("connect")]
    except (Bad, Refused):
        return ""
    return line if [d._replace(written="") for d in lines] == [Declared(path, "read-only", directory=True)] else ""


def _project(text: str, mode: str, more: str) -> Declared:
    """The working tree, which is always the directory that the session opened."""
    if mode not in ("read-only", "read-write", "copy-on-write"):
        raise Bad("'project = %s' is refused: the project is 'read-write' (the default), 'read-only' or 'copy-on-write'. For a writable part of a read-only project, declare it: './sub/ = read-write'." % mode)
    if more:
        raise Bad("'project' takes a mode and nothing else, got '%s': it is always the directory the session opened." % text)
    return Declared(PROJECT, mode, written=PROJECT)


def placed(key: str, mode: str, of: Of) -> str:
    """The place of KEY, judged by its name and by where it leads: a declaration is bound after the project, and over the home."""
    path = filled(key, of)
    if of_another(path):
        raise Bad("'%s': only '~' and '~/' are expanded, not another user's home" % key)
    return judged(place(path, of.project, of.guard.home), key, mode, of)


def judged(path: str, key: str, mode: str, of: Of) -> str:
    """PATH, an absolute one, which was written as KEY. Bad: it may be no declaration's in MODE."""
    for c in (path, os.path.realpath(path)):
        if of.guard.whole(c):
            raise Bad("refusing '%s' (it would cover all of '%s': / , $HOME or a parent of it)." % (key, c))
        if under(of.project, c):
            raise Bad("refusing '%s' ('%s' is the project or a parent of it, and a declaration over it would cover the project). Declare a directory inside it instead, or the project's own mode: "
                      "'project = read-only'." % (key, c))
        if found := of.guard.protected(c, mode, declared=True):
            every = "in every mode" + (" but read-only" if found.path == os.path.join(of.guard.home, COMMANDS) and found.how != "contains" else "")
            raise Bad("refusing '%s' ('%s' %s), %s%s." % (key, c, found, every, _moved(c, of)))
    if why := agents_own(path, of.guard.base, of.guard.logins):
        raise Bad("refusing '%s': %s." % (key, why))
    return path


def writes(file: str, key: str, mode: str, source: Outside | Store | None, of: Of, why: str) -> str:
    """Why nobody is given KEY in MODE from SOURCE: the sandbox would write FILE, which it may not, WHY, at its place or at another that shows it; "" where it would not.
    A directory that holds it, at its own place, is no such: there the file is `read-only` in it."""
    if mode != "read-write":
        return ""
    if key == file:
        return why
    real = os.path.realpath(file)
    for at, shows in _shown(key, source, of):
        held = os.path.realpath(shows)
        if under(real, held) and os.path.normpath(os.path.join(at, os.path.relpath(real, held))) != file:
            leads = "it shows '%s'" % file if shows == held else "'%s' leads to '%s'" % (shows, held) + ("" if held == file else ", which %s '%s'" % ("is" if held == real else "holds", file))
            return "%s, and %s" % (leads, why)
    return ""


def _shown(key: str, source: Outside | Store | None, of: Of) -> Iterator[tuple[str, str]]:
    """Each place that KEY is, a path or the paths of a channel, and what of the user's own is shown there."""
    if "/" in key:
        yield key, source.path if isinstance(source, Outside) else key
    for p in next((c.paths for c in of.contract.channels if c.name == key), ()):
        at = filled(p.path, of)
        yield at, source.path if isinstance(source, Outside) else filled(dict(p.says).get("outside", at), of)


def _moved(path: str, of: Of) -> str:
    """Where an environment is now that asb once kept at PATH, right under its root's envs/."""
    from . import conda

    if os.path.dirname(path) != of.guard.root + "/envs":
        return ""
    name = os.path.basename(path)
    return (" -- that is where agent-sandbox once kept a conda environment; this project's %s is now %s: change the lines naming the old path to it (the prefix too), build or move the environment there, "
            "and approve the file again (asb --trust)" % (name, conda.own_env(of.guard.root, name, of.project)))


def _outside(key: str, mode: str, written: str, is_path: bool, of: Of) -> Outside:
    """The source that is WRITTEN after `outside:`."""
    if mode == "own":
        raise Bad("'%s = own outside:%s' -- own is the sandbox's own storage and takes nothing from outside; drop the source, or pick a mode that reads it." % (key, written))
    path = at_home(filled(written, of), of.guard.home)
    if not path.startswith("/"):
        raise Bad("'outside:%s' is relative; an outside source is absolute or under '~' (there is no project outside to be relative to)." % written)
    path = realpath_s("/", path)
    if why := of.guard.source(path, mode, is_path):
        raise Bad("refusing 'outside:%s'%s" % (written, why))
    return Outside(path)


def _store(written: str, key: str, mode: str, scope: str, of: Of) -> Store:
    """Another role's store: WRITTEN is [PROJECT][@ROLE]."""
    project, at, role = written.partition("@")
    role = role if at else "default"
    if not role_name_ok(role):
        raise Bad("'sandbox:%s': '%s' is not a role name -- a letter or digit, then letters, digits, '.', '_' or '-'" % (written, role))
    project = at_home(project, of.guard.home) or of.project
    if not project.startswith("/"):
        raise Bad("'sandbox:%s': the project is absolute or under '~', or empty for this one ('sandbox:@%s'); never relative" % (written, role))
    if mode == "read-write":
        raise Bad("'%s = read-write sandbox:%s' is refused: the store is that role's own, and two writers in one store is what a role's single launch exists to prevent. 'read-only' reads it; 'copy' or "
                  "'seed-only' gives this sandbox its own copy." % (key, written))
    if mode == "copy-on-write":
        raise Bad("'%s = copy-on-write sandbox:%s' is not implemented in this engine (#200): that role's store may be an overlay itself, mounted while it runs. 'copy' gives this sandbox its own copy." % (key, written))
    if mode == "own":
        raise Bad("'%s = own sandbox:%s' -- own is the sandbox's own storage and takes nothing from a source; drop the source, or pick a mode that reads it." % (key, written))
    if scope == "join-scoped":
        raise Bad("'sandbox:%s' with join-scoped is not implemented; a sandbox source is for the role, or run-scoped" % written)
    project = os.path.realpath(project)
    if (project, role) == (of.project, of.role):
        raise Bad("'sandbox:%s' names this very role; its store is already what it has" % written)
    return Store(project, role, "sandbox:" + written)
