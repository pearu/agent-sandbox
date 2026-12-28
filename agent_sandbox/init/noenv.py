"""--no-env on a file whose model's sections hold an environment (T78, the user's answers of
485 and 486): the environment's lines go, and the file is what a first `--init MODEL
--no-env` writes, --no-env's record with it; a later `--init MODEL --env OTHER` (or
--shared-env) adds OTHER's (rerun.EnvLines). So a project's environment is renamed from
NAME to OTHER in two runs.

- The environment is the file's (envs._from_file): NAME, its prefix, its kind; two
  environments, or no telling the kind, refused as a re-run refuses them.
- The environment's lines are those a model renders only because there is one (Q1): every
  [conda...] section of the model, whole, by name, the user's lines in it said (Drop); and
  in the model's other sections each item whose key is NAME's prefix or one of its
  editable sources, as resolved now (rerun.path_key: the path it resolves to), named when
  it differs from what --init writes there for NAME (changed by hand).
- A file-wide [conda] naming an environment refuses the run (F-c: the record after it
  would cancel it for every role); a section of the user's own (one no model owns)
  naming it is left, and named (Q4).
- Only this project's own .agent-sandbox lines change, and in the own kind each
  Implementer's environment directory, `.asb/impl/N/<envdir>` as the template and the
  file name it, moves to a backup of its own (Q3): never a path outside the project, the
  environment at NAME's prefix, or a shared environment (Q2)."""

from __future__ import annotations

import dataclasses
import functools
import os
import pathlib
import re
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, files, syntax, text as T
from ..core.document import Document, Line, Section
from . import envs, plan
from .render import EnvDirs, Renderer
from .rerun import Drop, path_key
from .template import Template

if TYPE_CHECKING:
    from .writer import Writer


# what an edit says, when the writes run
type Say = Callable[[], None]


@dataclasses.dataclass(frozen=True)
class Held:
    """The environment the file's model sections hold, which --no-env removes: its NAME as
    --env would be given it, its PREFIX, whether it is another project's (SHARED), and its
    EDITABLE installs' sources as resolved now (None: none can be told, nothing at the
    prefix)."""

    name: str
    prefix: str
    shared: bool
    editable: tuple[str, ...] | None


@dataclasses.dataclass(frozen=True)
class Move:
    """An Implementer's environment directory the run moves (Q3): the instance, and the
    prefix, relative to the project, as the file and the template name it."""

    inst: str
    prefix: str


def held(engine: core.Engine, environ: Mapping[str, str], proj: pathlib.Path, model: str, here: str, tpl_path: str, doc: Document) -> Held | None:
    """The environment --no-env removes from the file DOC (envs._from_file, its refusals
    included); None: none. Refused (1) first where a file-wide [conda] names one (F-c)."""
    wide = ["line %d: [%s] %s" % (x.number, s.name, x.norm) for s in doc.sections if s.header is not None and s.name == "conda"
            for x in s.items() if x.key in ("prefix", "name") and x.value != "-"]
    if wide:
        raise Refused(1, "--init: --no-env, and .agent-sandbox names an environment: --init never rewrites an environment's lines -- remove them yourself, or run --init without --no-env; nothing was written. The lines:",
                      body=T.indented(wide))
    found = envs._from_file(environ, proj, model, here, tpl_path, doc)
    if not found:
        return None
    ((name, prefix, shared),) = found
    editable = envs.editable_sources(engine, proj, prefix) if envs._built(prefix) else None
    return Held(name, prefix, shared, editable)


def _rendered(tpl: Template, r: Renderer, doc: Document) -> dict[str, list[tuple[str, str]]]:
    """Each section name of the model's template TPL as R renders it for the instances the
    file DOC has (plan.walk's way: a numbered role's from DOC's section names, the scoped
    common block per role pattern): name -> [(RENDERED, LEAD)], in the template's order."""
    heads, bodies, leads = tpl.heads, tpl.bodies, tpl.leads
    out: dict[str, list[tuple[str, str]]] = {}

    def put(text: str, lead: str) -> None:
        if text:  # none: a section rendered as none
            out.setdefault(Line.read(text[len(lead):].split("\n", 1)[0]).name, []).append((text, lead))

    _, scoped = plan.patterns(tpl)
    own = plan._section_keys(heads, bodies)
    i = 0
    while i < len(heads):
        rn, rk = syntax.role_of(heads[i])
        if not rn:
            # a common section is no model's; the scoped common block is, per role pattern
            j = i
            if tpl.scope_at >= 0 and i >= tpl.scope_at:
                while j + 1 < len(heads) and not syntax.role_of(heads[j + 1])[0]:
                    j += 1
                for hd, body, lead in plan._scoped_copies(heads[i:j + 1], bodies[i:j + 1], leads[i:j + 1], scoped, own):
                    put(r.section(hd, body, "", "", "", lead), lead)
            i = j + 1
            continue
        if rk == "multi":
            num = re.compile(r"[^:]+:%s-([0-9]+)" % re.escape(rn))
            for k in sorted({int(m.group(1)) for s in doc.sections if (m := num.fullmatch(s.name))}):
                inst, h, n = plan._names(rn, k)
                lead = leads[i] if k == 1 else ""
                put(r.section(heads[i], bodies[i], inst, n, h, lead), lead)
        elif rn != "default":
            h = rn if rn == tpl.setup else rn[0].upper()
            put(r.section(heads[i], bodies[i], rn, "", h, leads[i]), leads[i])
        i += 1
    return out


def _moves(tpl: Template, r: Renderer, doc: Document, conda: list[Section]) -> tuple[list[Move], list[str]]:
    """(MOVES, LEFT): each of the [conda...] sections CONDA the run removes whose `prefix`
    is the instance's environment directory as the template renders it, by the file's
    name for it (EnvDirs), inside the instance's clone tree (`#@ clone = TREE ...`) --
    `.asb/impl/{n}/{envdir}` -- is moved; one naming another path, or the template's
    outside the clone tree, is left, and said (LEFT)."""
    want: dict[str, tuple[str, str, bool]] = {}  # section name -> (instance, its prefix, inside its tree)
    for i, head in enumerate(tpl.heads):
        rn, rk = syntax.role_of(head)
        if rk != "multi" or not Line.read(head).name.startswith("conda:"):
            continue
        assert rn is not None
        # the role's clone tree, as its sections' `#@ clone` line names it
        tree = next((syntax.clone_words(w)[0] for k, hk in enumerate(tpl.heads) if syntax.role_of(hk) == (rn, "multi")
                     if (w := syntax.hash_value(tpl.bodies[k], "clone"))), "")
        for line in tpl.bodies[i].split("\n"):
            if syntax.key(line) != "prefix" or "{envdir}" not in line:
                continue
            num = re.compile(r"conda:%s-([0-9]+)" % re.escape(rn))
            for s in doc.sections:
                if m := num.fullmatch(s.name):
                    inst, h, n = plan._names(rn, int(m.group(1)))
                    v = Line.read(r.line2(head, line, inst, n, h)).value.rstrip("/")
                    t = r.value(tree, inst, n, h).rstrip("/") if tree else ""
                    inside = bool(t) and v.startswith(t + "/") and ".." not in v.split("/") and not v.startswith("/")
                    want[s.name] = (inst, v, inside)
    moves: list[Move] = []
    left: list[str] = []
    for s in conda:
        if s.name not in want:
            continue
        inst, v, inside = want[s.name]
        for x in s.items():
            if x.key != "prefix":
                continue
            if inside and x.value.rstrip("/") == v:
                if Move(inst, v) not in moves:
                    moves.append(Move(inst, v))
            else:
                left.append("[%s] %s" % (s.name, x.norm))
    return moves, left


def edit(doc: Document, h: Held, model: str, tpl_path: str, mpats: list[str], home: str, proj: pathlib.Path, dirs: EnvDirs,
         drop: Drop) -> tuple[Document, Say, list[tuple[str, list[str]]], list[Move]]:
    """DOC without the environment H's lines (above), DROP removing the model's [conda...]
    sections; (DOC, what the edit says, the user's lines that went with a removed section --
    each section's, writes._said_yours --, the Implementers' environment directories to
    move).
    MODEL, TPL_PATH: the model and its template; MPATS: its role patterns, the setup role's
    among them; HOME, PROJ: the user's home and the project; DIRS: the clones' environment
    directories (envs.env_dirs)."""
    tpl = Template(model, tpl_path, h.shared)
    tpl.parse()
    r = Renderer(proj.name, home, h.name, h.prefix, "", list(h.editable or ()), dirs)
    rendered = _rendered(tpl, r, doc)
    owned = list(envs._owned(doc, mpats))
    conda = [s for s in owned if s.base == "conda"]
    # the [conda...] sections, whole, by name: the rendered lines of every section of a name
    for name in dict.fromkeys(s.name for s in conda):
        rs = rendered.get(name, [])
        lead = rs[0][1] if rs else ""
        text = "[%s]\n" % name + "".join(t[len(lc):].partition("\n")[2] for t, lc in rs)
        drop.add(lead + text, lead)
    moves, left = ([], []) if h.shared else _moves(tpl, r, doc, conda)
    doc, gone, yours = drop.remove(doc)
    # the other sections' items by key: NAME's prefix, and, in the shared kind, its
    # editable sources -- the own kind's template writes no line for one (`#@shared`), so
    # a source's line there is the user's (R1's F2 on T78)
    keys = {path_key("connect", p + "/", home, str(proj)) for p in (h.prefix, *((h.editable or ()) if h.shared else ()))}
    removed: list[str] = []
    changed: list[str] = []
    for s in list(doc.sections):
        if s.header is None or s.base == "conda" or s not in owned:
            continue
        hit = [x for x in s.items() if x.key and path_key(s.name, x.key, home, str(proj)) in keys]
        if not hit:
            continue
        norms = {Line.read(y).norm for t, _ in rendered.get(s.name, []) for y in t.split("\n")}
        for x in hit:
            removed.append("[%s] %s" % (s.name, x.norm))
            if x.norm not in norms:
                changed.append("[%s] %s" % (s.name, x.norm))
        doc = doc.replacing(s, s.without_lines(hit))
    # the user's own sections: left, named
    theirs = ["[%s] %s" % (s.name, x.norm) for s in doc.sections if s.header is not None and s not in owned and s.name != "conda"
              for x in s.items() if (s.base == "conda" and x.key in ("prefix", "name") and x.value != "-")
              or (x.key and path_key(s.name, x.key, home, str(proj)) in keys)]
    # in the model's sections, a line whose path is another built conda environment: left,
    # named (ruling 7, by the test the run applies to NAME, envs._built; R1's F4 on T78)
    onames = {s.name for s in owned}
    pk = path_key("connect", h.prefix + "/", home, str(proj))
    others = ["[%s] %s" % (s.name, x.norm) for s in doc.sections if s.header is not None and s.name in onames and s.base != "conda"
              for x in s.items() if x.key and "/" in x.key and (k := path_key("connect", x.key, home, str(proj))) != pk and envs._built(k)]
    return doc, functools.partial(_said, h, gone, removed, changed, theirs, left, others, home), yours, moves


def _said(h: Held, gone: list[str], removed: list[str], changed: list[str], theirs: list[str], left: list[str], others: list[str],
          home: str) -> None:
    """What the removal did and left, said."""
    kind = "--shared-env" if h.shared else "--env"
    core.msg("--init: --no-env: removed from .agent-sandbox the environment %s %s (%s), as a first --init --no-env writes none of its lines:" % (kind, h.name, h.prefix))
    core.say("".join("    %s\n" % x for x in [*dict.fromkeys(gone), *removed]))
    if changed:
        core.msg("--init: of those, these differed from what --init writes for %s (changed by hand), and went too:" % h.name)
        core.say("".join("    %s\n" % x for x in changed))
    if left:
        core.msg("--init: not moved, as each names no environment directory --init made inside its Implementer's clone tree: what is there is left as it is")
        core.say("".join("    %s\n" % x for x in left))
    if others:
        core.msg("--init: left in the model's sections, as each names another conda environment than %s: yours to keep or remove" % h.name)
        core.say("".join("    %s\n" % x for x in others))
    said_theirs(theirs)
    if h.shared and h.editable is None:
        core.msg("--init: no environment at %s, so --init cannot tell %s's editable sources: a `SRC/ = read-only` line of the model's [connect:...] sections for one is left, yours to remove" % (h.prefix, h.name))
    if h.shared:
        core.msg("--init: %s is another project's environment (%s): untouched" % (h.name, core.tilde(h.prefix, home)))
    else:
        core.msg("--init: %s is left at %s, untouched: --init never removes an environment; if it is this project's own, remove it yourself when no longer wanted" % (h.name, core.tilde(h.prefix, home)))


def said_theirs(theirs: list[str]) -> None:
    """The user's own sections naming an environment, left (Q4), said."""
    if theirs:
        core.msg("--init: left as they are, in your own sections, which no model owns: a launch of their roles still takes what they name; yours to remove")
        core.say("".join("    %s\n" % x for x in theirs))


def theirs(doc: Document, mpats: list[str]) -> list[str]:
    """--no-env where the model's sections hold no environment (no removal): the items of
    each section of the user's own (one no model owns; not the file-wide [conda], which
    refuses) naming one, left, and said as beside a removal (said_theirs; Q4, R1's F3 on
    T78)."""
    owned = list(envs._owned(doc, mpats))
    return ["[%s] %s" % (s.name, x.norm) for s in doc.sections if s.header is not None and s not in owned and s.base == "conda"
            and s.name != "conda" for x in s.items() if x.key in ("prefix", "name") and x.value != "-"]


def roots(moves: list[Move]) -> list[str]:
    """The paths MOVES move, for the refusal of a running role whose sandbox holds one
    (checks.running): the Implementer's, or one binding a directory above it, the roles
    model's Supervisor's `.asb/impl/` among them (R1's F1 on T78, the user's word)."""
    return [m.prefix for m in moves]


def move(w: Writer, proj: pathlib.Path, moves: list[Move], backup: Callable[[str], str]) -> list[tuple[str, str]]:
    """MOVES made, each Implementer's environment directory to `BACKUP(inst)/env`, before
    anything is written: a link at it, or one on its path, is left, never followed, and
    said; nothing there, nothing to move. A move that fails, or a backup directory that
    cannot be made, puts back those made, and refuses (1), nothing written. (SRC, DST) of
    each move, for what is said."""
    done: list[tuple[str, str, str]] = []  # (prefix, backup dir, dst)
    for m in moves:
        p = str(proj / m.prefix)
        if not os.path.lexists(p):
            continue
        if (via := files.first_link(str(proj), m.prefix)) is not None:
            core.msg("--init: %s's environment directory %s is %s: left as it is, never followed or moved -- yours to remove" % (
                m.inst, m.prefix, "a symbolic link" if via.rstrip("/") == m.prefix.rstrip("/") else "reached through the symbolic link %s" % via))
            continue
        try:
            b = backup(m.inst)
        except BaseException:
            # any failure of the move step puts back the moves made (ruling 5 of T78), so a
            # refusal's "nothing was written" is true: the backup directory's own (B1, T87)
            put_back(w, proj, [(src, d) for src, _, d in done])
            raise
        dst = b + "/env"
        try:
            os.rename(p, proj / dst)
        except OSError as e:
            files.rmdir_quiet(str(proj / b))
            put_back(w, proj, [(src, d) for src, _, d in done])  # a failed move back is said
            raise Refused(1, "--init: moving %s's environment %s to %s failed (%s); nothing was written (.agent-sandbox unchanged): make it movable and run --init again" % (
                m.inst, m.prefix, dst, e.strerror or e)) from e
        done.append((m.prefix, b, dst))
    return [(src, d) for src, _, d in done]


def put_back(w: Writer, proj: pathlib.Path, moved: list[tuple[str, str]]) -> None:
    """The moves MOVED (SRC, DST), undone, when a later step refuses the run: it changes
    nothing. A move back that fails is said, with where the environment is, and is a
    change that stays (W.changed)."""
    for src, dst in reversed(moved):
        try:
            os.rename(proj / dst, proj / src)
        except OSError as e:
            w.changed = True
            core.msg("--init: %s could not be put back (%s): it is in %s" % (src, e.strerror or e, dst))
            continue
        files.rmdir_quiet(str(proj / dst.rsplit("/", 1)[0]))


def said_moved(moved: list[tuple[str, str]], name: str) -> None:
    """The Implementers' environment directories moved, said."""
    if moved:
        core.msg("--init: moved each Implementer's environment, a clone of %s, out of the way -- --init never deletes one -- so a later --init --env OTHER clones OTHER there; what becomes of each is yours:" % name)
        core.say("".join("    %s -> %s\n" % (s, d) for s, d in moved))
