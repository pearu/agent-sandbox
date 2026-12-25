"""What a re-run reads from the file an earlier --init wrote.

A numbered role given no count keeps the instances the file has of it, by their sections'
names; one given N is set to 1..N, as a first --init writes it: the missing added, those
above N removed (`Drop`). A section the file has is never written again (a commented-out
one is none: T83(b)). Models compose in one file (#267): a model whose role patterns meet
another's there is refused, and so is a scoped model's common block an older --init wrote
unsuffixed. With an environment, a re-run adds the environment's lines the model's
sections lack (`EnvLines`: an --init without one writes none of them), and nothing else
that exists is touched."""

from __future__ import annotations

import dataclasses
import os
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, files, syntax, text as T
from ..core.document import GAP, Document, Kind, Line, Section
from . import legacy
from .record import name_of

if TYPE_CHECKING:
    from . import Run
    from .envs import Resolved
    from .record import Record
    from .render import Renderer


@dataclasses.dataclass(eq=False)
class RmFile:
    """A file a re-run's count removes, as a purpose file is kept: SRC in the model, REL in
    the project, its placeholders, and the names its addenda may have."""

    src: str
    rel: str
    inst: str = ""
    n: str = ""
    handle: str = ""
    addenda: str = ""


@dataclasses.dataclass(eq=False)
class Existing:
    """What a re-run finds in the file an earlier --init wrote (read_file), and what it
    does with the numbered roles' instances there (instances); a first --init finds none."""

    # the file (read_file): its headers (T83(b): a commented-out one is none); the names of its
    # active sections; the role suffixes it has, but `default` and `*`; its marks' models
    # (legacy, until A.4); whether this model ran here before (in_model)
    heads: list[str] = dataclasses.field(default_factory=list)
    names: set[str] = dataclasses.field(default_factory=set)
    sufs: list[str] = dataclasses.field(default_factory=list)
    marks: list[str] = dataclasses.field(default_factory=list)
    inmodel: bool = False
    # the numbered roles' instances (instances): each role's kept; those its count
    # removes; those new to the file (a clone left there is stale); the roles set to 0
    insts_of: dict[str, list[int]] = dataclasses.field(default_factory=dict)
    rm_of: dict[str, list[int]] = dataclasses.field(default_factory=dict)
    readd: set[str] = dataclasses.field(default_factory=set)
    rezero: list[str] = dataclasses.field(default_factory=list)


def read_file(doc: Document) -> Existing:
    """The file DOC as read (Run._read): its headers -- a commented-out one is none, as to
    a launch (T83(b), Q3: --init writes none, and reads none); its active sections'
    names; the role suffixes of its headers, an extended glob refused; and its marks'
    models (legacy). inmodel is in_model's."""
    ex = Existing()
    heads = [x.name for x in legacy.numbered(doc) if x.kind is Kind.HEADER]
    ex.heads = ["[%s]" % n for n in heads]
    ex.names = {s.name for s in doc.sections if s.header is not None}
    sufs = []
    for n in heads:
        _, sep, x = n.partition(":")
        if sep:
            syntax.no_extglob(x, ".agent-sandbox, section [%s]" % n)
            sufs.append(x)
    # the role suffixes the file has, but `default` (the unnamed role's) and `*` (the user's),
    # once each, in the file's order (D2: the first said is the file's first)
    ex.sufs = list(dict.fromkeys(x for x in sufs if x not in ("default", "*")))
    ex.marks = legacy.marked(doc)
    return ex


def in_model(name: str, here: str, ex: Existing, record: Record, from_before_marks: bool) -> bool:
    """Has the model named NAME (record.name_of) run in this project before (T81)? The
    record names it; or, until A.4, a mark does (named against HERE, the run's directory);
    or, with neither a record nor a mark, the file is one from before the marks that is its
    own (FROM_BEFORE_MARKS, legacy's heuristic)."""
    if record.has(name) or any(name_of(q, here) == name for q in ex.marks if q):
        return True
    return not record.models and not ex.marks and from_before_marks


def instances(run: Run) -> None:
    """A numbered role's instances: 1..count on a first --init of the model. A re-run reads
    those the file has, by name: an instance whose header, as --init renders one of the
    role's numbered sections for it, names an active section, anywhere in the file (T81:
    a commented-out header counts no more). A role given no count keeps exactly those, and
    one given N is set to 1..N (every one missing added, a gap filled, and every one above
    N removed)."""
    tpl, r, ex = run.tpl, run.render, run.existing
    for rn in tpl.roles:
        if rn not in tpl.numbered:
            continue
        if not ex.inmodel:
            ns = list(range(1, tpl.count[rn] + 1))
        else:
            pat = re.compile(r"[a-z-]*:%s-([1-9][0-9]{0,5})" % re.escape(rn))
            multi = [hd for hd in tpl.heads if syntax.role_of(hd) == (rn, "multi")]
            found = sorted({int(m.group(1)) for x in ex.names if (m := pat.fullmatch(x))})
            ns = [q for q in found if any(syntax.header(r.header(head, "%s-%d" % (rn, q), str(q)))[1:-1] in ex.names for head in multi)]
            if rn in tpl.given:
                c = tpl.count[rn]
                # new to the file: a clone left there is stale
                ex.readd.update("%s-%d" % (rn, n) for n in range(1, c + 1) if n not in ns)
                # removed wherever its sections are: Drop removes them by name (T83; R1's F1
                # on T81 closes)
                if gone := [n for n in ns if n > c]:
                    ex.rm_of[rn] = gone
                if not c:
                    ex.rezero.append(rn)  # its glob sections and start go too
                ns = list(range(1, c + 1))
        ex.insts_of[rn] = ns
        tpl.count[rn] = len(ns)


def old_blocks(run: Run) -> None:
    """A file an old --init wrote has a scoped model's common block unsuffixed, where it
    reaches every role of every model: any model's --init refuses it. A scoped model is
    this one or a shipped one with `#@ scope`; its block is in the file when a section
    under one of the block's headers (commented out or not) has a line of the block's own
    section -- its placeholders matching any text -- beside a section suffixed for one of
    its role patterns.

    A model the record names is passed over (T98): only a run that this check let through
    writes the record, so that model's sections were per role from then on, and an
    unsuffixed one is the user's. Without a record nothing tells the two apart."""
    ex = run.existing
    if not ex.sufs:
        return
    cands = [run.tpl_path] + ["%s/%s/agent-sandbox" % (run.h.models_dir, n) for n in files.listed(run.h.models_dir)]
    for mt in cands:
        name = name_of(os.path.dirname(mt), run.here)
        if run.record.has(name) or not os.path.isfile(mt):
            continue
        pats, blk = _template_blocks(core.read_lines(mt))
        old = _blocks_in_lines(blk, [(x.number, x.text) for x in legacy.numbered(run.doc)])
        if old and any(owns(q, pats) for q in ex.sufs):
            raise Refused(1, "--init: this .agent-sandbox has unsuffixed what looks like model '%s''s common sections, as an old --init wrote them: %s. It reaches every role of every model. If an --init wrote it, remove it (or start from a fresh file) and run --init again, which writes it per role pattern of the model. If it is yours, move its lines under the roles they are for, such as %s:ROLE], and run --init again" % (
                name, T.and_list(["%s block at line %s" % (hd, q) for q, hd in old]), old[0][1][:-1]))


def owns(q: str, pats: Iterable[str]) -> bool:
    """Is the file's suffix Q one of the patterns PATS, or a name (no * or ?) one matches?"""
    return any(q == p or ("*" not in q and "?" not in q and T.fnmatch(q, p)) for p in pats)


_SCOPE = re.compile(r"^#@%s*scope%s*=" % (T.S, T.S))
_TEMPLATE_HEADER = re.compile(r"^\[[^]]+\]")  # a template's section header, whole


def _template_blocks(lines: Iterable[str]) -> tuple[list[str], dict[str, list[re.Pattern[str]]]]:
    """(PATTERNS, BLOCK) of a template's LINES, in one pass: its role patterns, and for each
    common header under `#@ scope` its lines as patterns -- the block an old --init wrote
    unsuffixed; BLOCK is empty for a template without `#@ scope`. A `#@shared` line is
    never one of an old --init's (_init_oldblocks), its `#@ scope` line included."""
    pats: dict[str, None]  # the role patterns, in order
    blk: dict[str, list[re.Pattern[str]]]
    on, pats, blk, cur = False, {}, {}, ""
    for line in lines:
        skip = re.match(r"^#@shared [^[]", line) is not None
        line = re.sub(r"^#@(own|shared) ", "", line)
        if _SCOPE.match(line):
            on = on or not skip
            continue
        if m := _TEMPLATE_HEADER.match(line):
            h = m.group(0)
            if ":" in h:
                pats.setdefault(re.sub(r"-\{n\}$", "-*", h.split(":", 1)[1][:-1]), None)
            cur = h if on and ":" not in h else ""
            continue
        if skip or not cur or line.startswith("#"):
            continue
        if x := _bnorm(line):
            blk.setdefault(cur, []).append(_like_re(x))
    pats.pop("default", None)
    return list(pats), blk


def _bnorm(x: str) -> str:
    x = re.sub(r"[ \t]+", " ", x.split("#", 1)[0]).strip(" ")
    return re.sub(r" ?= ?", " = ", x, count=1)


def _bhdr(x: str) -> str:
    x = x.removeprefix("# ").split("#", 1)[0].strip(" \t")
    return re.sub("[ \t]", "", x) if len(x) >= 2 and x[0] == "[" and x[-1] == "]" else ""


def _like_re(t: str) -> re.Pattern[str]:
    """T as a pattern: each {placeholder} at least a character."""
    return re.compile(".+".join(map(re.escape, re.split(r"\{[a-z]+\}", t))), re.S)


def _uncomment(x: str) -> str:
    """X with every `#` that begins it gone, and the blanks before each."""
    return re.sub(r"^(?:[ \t]*#)*", "", x)


def _blocks_in_lines(blk: dict[str, list[re.Pattern[str]]], lines: Iterable[tuple[int, str]]) -> list[tuple[int, str]]:
    """(LINE, HEADER) for each section of the file's LINES, (NUMBER, TEXT) in order, that is
    one of BLK's blocks: its header's line number. A line is compared as the parser reads
    it, the file's commented out or not, a CR at its end, a CRLF line's, read as none
    (#523)."""
    out: list[tuple[int, str]]
    out, sec, at, said = [], "", 0, False
    for no, line in lines:
        line = line.removesuffix("\r")
        if h := _bhdr(line):
            sec, at, said = (h if h in blk else ""), no, False
            continue
        if not sec or said:
            continue
        x = _bnorm(_uncomment(line))
        if sec == "[conda]" and x == "prefix = -":
            continue  # --no-env's record (T77), no old --init's line
        if x and any(p.fullmatch(x) for p in blk[sec]):
            out.append((at, sec))
            said = True
    return out


def overlap(model: str, name: str, mpats: list[str], ex: Existing, record: Record) -> None:
    """Two models' role patterns must not overlap: the same pattern, or one glob matching
    the other (MODEL's, as typed, named NAME: MPATS, its template's with the setup role,
    shared=False). Each
    role suffix of the file: the model's own sections, from an earlier --init of it
    (ex.inmodel), are no collision -- a suffix the model owns that no other recorded model
    owns. And each other model the record names (T81): one whose pattern overlaps is
    refused even with none of its sections left; its line removed lifts it."""
    others = record.others(name)
    for q in ex.sufs:
        if ex.inmodel and owns(q, mpats) and not any(owns(q, p) for _, p in others):
            continue
        for pt in mpats:
            if q == pt or T.fnmatch(q, pt) or T.fnmatch(pt, q):
                raise Refused(1, "--init: model '%s' uses role pattern %s, and this .agent-sandbox already has sections for %s (another model, or an earlier --init): two models need distinct role names" % (model, pt, q))
    for name, pats in others:
        for pt in mpats:
            for q in pats:
                if q == pt or T.fnmatch(q, pt) or T.fnmatch(pt, q):
                    raise Refused(1, "--init: model '%s' uses role pattern %s, and model '%s', which --init has run in this project (.asb/init.models), uses %s: two models need distinct role names -- if model '%s' is gone from this project, remove its line from .asb/init.models, then run --init again" % (
                        model, pt, name, q, name))


def path_key(name: str, key: str, home: str, proj: str) -> str:
    """KEY of the section NAME as the launch keys it: in a [connect...] section, a path's
    (a key with a `/`) is the path it resolves to (_as_connect_parse_path: `~` as HOME, a
    relative one under the project PROJ, lexically, no trailing slash), so `~/src/x/` and
    `$HOME/src/x` are one key; any other key as it is."""
    if not (name == "connect" or name.startswith("connect:")) or "/" not in key:
        return key
    if key == "~" or key.startswith("~/"):
        key = home + key[1:]
    elif not key.startswith("/"):
        key = os.path.join(proj, key)
    return os.path.normpath(key)


class EnvLines:
    """The environment's lines a section the file has already lacks (T83(b), T68's Q3 and
    Q-e), added when the run has an environment and the model's sections hold none yet:
    an --init without one writes none of them (no [conda] section, no line naming
    {envpath}), so a later --init --env adds, to each of the model's sections the file
    has, the lines of it that name the environment ({envpath}, {env}, and {editable}: one
    per source, as a first --init writes them, T84) and, in a [conda...] section, all of
    them -- each one the section lacks, by key (a `KEY = VALUE` line) or
    whole (a bare line), its commented-out copies not counted (Q-e: an old file's are
    stale, named, writes.compose). The [conda...] sections the file lacks are new sections
    (plan.new) as any other. Where a section of the model's already has a line of the
    environment's naming its prefix (R1's F1 on T83(b), the user's ruling), the
    environment is there: nothing is added, and the lines a section lacks are named with
    --apply lines (report.missing), as before -- a line the user removed is not written
    back. A section whose line keyed as the prefix's (`prefix = PATH`) names another
    environment refuses the run (1), either way: --init never rewrites a prefix. Replaces
    Completion, which uncommented the lines --init wrote commented out (the user's rule on
    replacing a feature, 365)."""

    run: Run
    env: Resolved | None
    want: dict[str, list[tuple[str, str]]]  # a section's name: (the line rendered, with a probe for the prefix)

    def __init__(self, run: Run) -> None:
        self.run, self.env, self.want = run, run.env, {}

    def pairs(self, hdr: str, body: str, inst: str, n: str, h: str) -> None:
        """The environment's lines of the template's section HDR (BODY), as rendered for the
        instance, kept for the file's section of that name (plan.walk: a section it has)."""
        r, e = self.run.render, self.env
        if e is None:
            return
        probe = r.with_env(r.env, "@@ENVPATH@@")
        conda = hdr.startswith(("[conda]", "[conda:"))
        name = Line.read(r.header(hdr, inst, n, h)).name
        for line in body.removesuffix("\n").split("\n"):
            if not line.strip(T.SPACE) or line.startswith("#"):
                continue
            if not conda and not any(x in line for x in ("{envpath}", "{env}", "{editable}")):
                continue
            r1s = self._rendered(r, hdr, line, inst, n, h)
            rss = self._rendered(probe, hdr, line, inst, n, h) if e.prefix and "{envpath}" in line else [""] * len(r1s)
            for r1, rs in zip(r1s, rss, strict=True):
                if Line.read(r1).norm:
                    self.want.setdefault(name, []).append((r1, rs))

    @staticmethod
    def _rendered(r: Renderer, hdr: str, line: str, inst: str, n: str, h: str) -> list[str]:
        """LINE of HDR's section as R renders it for the instance: one line, or, naming
        {editable}, one per source of the environment's editable installs (none: none), as
        a first --init writes them (T84)."""
        if "{editable}" in line:
            return core.lines(r.section(hdr, line, inst, n, h))[1:]
        return [r.line2(hdr, line, inst, n, h)]

    def edit(self, doc: Document) -> tuple[Document, list[tuple[str, str]]]:
        """DOC with the lines its sections lack added, each after the last item of the last
        section of its name, where no section of the model's holds the environment yet
        (_holds); ([NAME], LINE) of each added. Refused (1) where a section has the prefix's
        key with another environment's value."""
        found = [(name, secs, lines) for name, lines in self.want.items()
                 if (secs := [s for s in doc.sections if s.header is not None and s.name == name])]
        for name, secs, lines in found:
            self._refuse(name, secs, lines)
        if any(self._holds(secs, lines) for _, secs, lines in found):
            return doc, []
        added: list[tuple[str, str]] = []
        for name, secs, lines in found:
            keys = {self._path(name, x.key): x for s in secs for x in s.items() if x.key}
            norms = {x.norm for s in secs for x in s.items()}
            target = secs[-1]
            new = target
            for r1, _ in lines:
                y = Line.read(r1)
                if (y.key and self._path(name, y.key) in keys) or (not y.key and y.norm in norms):
                    continue
                new = new.adding(r1.strip(T.SPACE))
                keys[self._path(name, y.key)] = y
                norms.add(y.norm)
                added.append(("[%s]" % name, y.norm))
            if new is not target:
                doc = doc.replacing(target, new)
        return doc, added

    def _path(self, name: str, key: str) -> str:
        """KEY of the section NAME as the launch keys it (path_key): the same path again is
        an override, and an added line after the user's would replace the user's mode (R1's
        F1 on T84)."""
        return path_key(name, key, self.run.home, str(self.run.proj))

    def _refuse(self, name: str, secs: list[Section], lines: list[tuple[str, str]]) -> None:
        """Refused (1) where SECS (the file's sections NAME) have the prefix's key -- a line
        whose key names no environment, its value the prefix -- with another value."""
        keys = {x.key: x for s in secs for x in s.items() if x.key}
        for r1, rs in lines:
            y, k1 = Line.read(r1), Line.read(rs).key if rs else ""
            have = keys.get(y.key) if y.key else None
            if have is not None and have.norm != y.norm and k1 and "@@ENVPATH@@" not in k1:
                e, run = self.env, self.run
                assert e is not None  # pairs() keeps none without one
                # the way to this environment (T78): the file's removed, then this one added
                raise Refused(1, "--init: .agent-sandbox's [%s] has '%s', another environment than --env %s (%s): --init never rewrites an environment's prefix -- change the environment's lines yourself, or run --init with that environment, or move the project to this one in two runs: %s --init %s --no-env, then %s --init %s %s %s" % (
                    name, have.norm, e.given.name, e.prefix, run.invoked, run.model, run.invoked, run.model, "--shared-env" if e.given.shared else "--env", e.given.name))

    @staticmethod
    def _holds(secs: list[Section], lines: list[tuple[str, str]]) -> bool:
        """Do SECS hold the environment already: an item that is one of its lines naming its
        prefix ({envpath}), whole? (By key it adds nothing: a prefix's key with another value
        is refused first, _refuse.) A commented-out copy is none (Q-e)."""
        norms = {x.norm for s in secs for x in s.items()}
        return any(rs and Line.read(r1).norm in norms for r1, rs in lines)


class Drop:
    """The sections a re-run's count removes (an instance above it, a role set to 0), each
    as the template renders it: the header, the lead written before it, the body, by which
    a section's own trailing comments are told from the next one's lead. ENVP: the
    environment's prefix, beside which a `base` line is --init's (T57); None: the run's.
    --no-env's removal of an environment's [conda...] sections is one (noenv.edit, T78)."""

    run: Run
    heads: list[str]
    leads: list[str]
    bodies: list[str]
    envp: str | None

    def __init__(self, run: Run, envp: str | None = None) -> None:
        self.run, self.envp = run, envp
        self.heads, self.leads, self.bodies = [], [], []

    def add(self, rendered: str, lead: str) -> None:
        if not rendered:
            return  # a section rendered as none (a [conda] one with no environment, T83(b))
        r = rendered[len(lead):] if rendered.startswith(lead) else rendered
        first, sep, rest = r.partition("\n")
        self.heads.append(syntax.header(first))
        self.leads.append(lead)
        self.bodies.append(rest if sep else r)
        # the .asb/ paths it declared, left as they are: said
        for x in (rest if sep else r).split("\n"):
            m = re.match(r"^%s*(\.asb/[^=%s]*)%s*=" % (T.S, T.SPACE, T.S), x)
            if m and m.group(1) not in self.run.plan.rmleft:
                self.run.plan.rmleft.append(m.group(1))

    def remove(self, doc: Document) -> tuple[Document, list[str], list[tuple[str, list[str]]]]:
        """DOC without the sections removed (T83: by name, wherever they are -- R1's F1 on
        T81 closes; the user's rule of 468), each section whose header is one of HEADS, the
        user's lines in it included. Its lead goes with it when it is the template's (as
        rendered), else it stays, above the next section; so do the comment lines that end
        it which the template does not render (T68's F2: a comment of the user's after it).
        A commented-out one (`# [NAME]`, an older --init's without an environment) is no
        section (T83(b), Q3): its lines are comments, left as they are. (DOC, the headers
        removed, in the file's order; per removed
        section, the lines of it the model does not render, the user's, which went with it:
        said by the run.)"""
        if not self.heads:
            return doc, [], []
        order = [x for x in legacy.numbered(doc) if x.kind is Kind.HEADER and "[%s]" % x.name in self.heads]
        yours: list[tuple[str, list[str]]] = []
        # the base --init records beside the environment's prefix (T57): its own line,
        # though the template renders none
        e = getattr(self.run, "env", None)
        envp = self.envp if self.envp is not None else e.prefix if e is not None and e.prefix else None
        out: list[Section] = []
        held: tuple[Line, ...] = ()  # a removed section's lead and trailing comments, kept
        for s in doc.sections:
            hd = "[%s]" % s.name
            if s.header is None or hd not in self.heads:
                if held:
                    s = dataclasses.replace(s, lead=held + s.lead)
                    held = ()
                out.append(s)
                continue
            d = self.heads.index(hd)
            rendered = [y.strip(T.SPACE) for y in self.bodies[d].split("\n")]
            norms = {Line.read(y).norm for y in rendered} - {""}
            lead = [y for y in (x.strip(T.SPACE) for x in self.leads[d].split("\n")) if y]
            if [x.edged for x in s.lead] != lead:
                held += s.lead
            body = [x for x in s.body if isinstance(x, Line)]
            tail: list[Line] = []
            while body and body[-1].kind is Kind.COMMENT and body[-1].edged not in rendered:
                tail.insert(0, body.pop())
            held += tuple(tail)
            # beside: this section holds the environment's prefix, where T57 records the base
            beside = envp is not None and any(x.key == "prefix" and x.value == envp for x in body if x.kind is Kind.ITEM)
            mine = [x.edged for x in body if (x.norm not in norms and not (beside and x.key == "base" and x.value in ("host", "sandbox"))
                                              if x.kind is Kind.ITEM else x.edged not in rendered)]
            if mine:
                yours.append((hd, mine))
        if held:
            last = out[-1]
            out[-1] = dataclasses.replace(last, body=last.body + ((GAP,) if last.body else ()) + held)
        return Document(out, doc.crlf), ["[%s]" % x.name for x in order], yours
