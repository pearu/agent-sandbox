"""What a re-run reads from the file an earlier --init wrote.

A numbered role given no count keeps the instances the file has of it, by their sections'
names; one given N is set to 1..N, as a first --init writes it: the missing added, those above N removed
(`drop`). A section the file has -- or has commented out, which is the user's to
uncomment -- is never written again. Models compose in one file (#267): a model whose
role patterns meet another's there is refused, and so is a scoped model's common block an
older --init wrote unsuffixed. With an environment, a re-run completes the lines an
--init without one wrote commented out (`completion`), and nothing else that exists is
touched."""

from __future__ import annotations

import dataclasses
import os
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, syntax, text as T
from ..core.document import GAP, Document, Kind, Line, Section
from . import legacy

if TYPE_CHECKING:
    from . import Run
    from .envs import Resolved
    from .record import Record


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

    # the file (read_file): its headers, every one, commented out or not; the names of its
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
    """The file DOC as read (Run._read): its headers, every one, commented out or not (a
    commented-out one as --init reads it, `# [NAME]`, until A.4); its active sections'
    names; the role suffixes of its headers, an extended glob refused; and its marks'
    models (legacy). inmodel is in_model's."""
    ex = Existing()
    heads = [x.name for x in legacy.numbered(doc) if x.kind is Kind.HEADER or x.shadowed]
    ex.heads = ["[%s]" % n for n in heads]
    ex.names = {s.name for s in doc.sections if s.header is not None}
    sufs = []
    for n in heads:
        _, sep, x = n.partition(":")
        if sep:
            syntax.no_extglob(x, ".agent-sandbox, section [%s]" % n)
            sufs.append(x)
    # the role suffixes the file has, but `default` (the unnamed role's) and `*` (the user's)
    ex.sufs = T.collated([x for x in sufs if x not in ("default", "*")], unique=True)
    ex.marks = legacy.marked(doc)
    return ex


def in_model(model: str, ex: Existing, record: Record, from_before_marks: bool) -> bool:
    """Has model MODEL run in this project before (T81)? The record names it; or, until
    A.4, a mark does; or, with neither a record nor a mark, the file is one from before the
    marks that is its own (FROM_BEFORE_MARKS, legacy's heuristic)."""
    mb = T.basename(model)
    if record.has(model) or any(T.basename(q) == mb for q in ex.marks if q):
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
    its role patterns."""
    ex = run.existing
    if not ex.sufs:
        return
    cands = [run.tpl_path] + T.collated([d + "/agent-sandbox" for d in T.glob(run.h.models_dir + "/*")])
    for mt in cands:
        if not os.path.isfile(mt):
            continue
        pats, blk = _template_blocks(core.read_lines(mt))
        old = ["%s block at line %s" % (hd, q) for q, hd in _blocks_in_lines(blk, [(x.number, x.text) for x in legacy.numbered(run.doc)])]
        if old and any(owns(q, pats) for q in ex.sufs):
            raise Refused(1, "--init: this .agent-sandbox has model '%s''s common sections unsuffixed, written by an earlier --init, so they reach every role of every model: remove its unsuffixed %s (or start from a fresh file) and run --init again, which writes them per role pattern of the model" % (
                T.basename(T.dirname(mt)), T.and_list(old)))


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


def overlap(model: str, mpats: list[str], ex: Existing, record: Record) -> None:
    """Two models' role patterns must not overlap: the same pattern, or one glob matching
    the other (MODEL's: MPATS, its template's with the setup role, shared=False). Each
    role suffix of the file: the model's own sections, from an earlier --init of it
    (ex.inmodel), are no collision -- a suffix the model owns that no other recorded model
    owns. And each other model the record names (T81): one whose pattern overlaps is
    refused even with none of its sections left; its line removed lifts it."""
    others = record.others(model)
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


class Completion:
    """The environment's lines an --init of the model wrote commented out without an
    environment, and how this one renders them (_init_envpairs): per section the file
    has, the [conda] sections' lines and those naming {envpath} or {env}."""

    run: Run
    # each by (SECTION, the line as written without an environment)
    r1: dict[tuple[str, str], str]  # the line as this --init renders it
    rs: dict[tuple[str, str], str]  # with the prefix's probe
    base: dict[tuple[str, str], str]  # the base line written after it (T57)
    do: set[tuple[str, str]]  # completed
    did: list[str]
    left: list[str]
    skip: set[tuple[str, str]]
    lines: list[str]  # the file's (plan()), each without the CR of a CRLF line end
    held: list[bool]
    text: str
    shared: set[str]
    cbdone: set[str]  # the sections given their base line here (write())
    env: Resolved | None

    def __init__(self, run: Run) -> None:
        self.run = run
        self.r1, self.rs, self.base = {}, {}, {}  # r1 in the order the pairs were found
        self.do, self.did, self.left, self.skip = set(), [], [], set()
        self.lines, self.held, self.text = [], [], ""
        self.shared, self.cbdone = set(), set()
        self.env = run.env  # the environment resolved (None: none, and no pairs)
        if run.env is not None and run.env.given.shared:
            self.shared = {x.removeprefix("#@shared ") for x in core.read_lines(run.tpl_path) if x.startswith("#@shared ")}

    def pairs(self, hdr: str, body: str, inst: str, n: str, h: str) -> None:
        r, e = self.run.render, self.env
        if e is None:
            return
        # as written without an environment; and with a probe for where the prefix goes
        none, probe = r.with_env(None, None), r.with_env(r.env, "@@ENVPATH@@")
        conda = hdr.startswith(("[conda]", "[conda:"))
        ls = [hdr] + body.removesuffix("\n").split("\n")
        sec = r.header(hdr, inst, n, h).split("]", 1)[0] + "]"
        for idx, line in enumerate(ls):
            if not line.strip(T.SPACE) or line.startswith("#@") or "{editable}" in line:
                continue
            if not conda and "{envpath}" not in line and "{env}" not in line:
                continue
            if line in self.shared:
                continue
            rs = ""
            if idx == 0:
                r0 = none.header(hdr, inst, n, h)
                r1 = r.header(hdr, inst, n, h)
            else:
                r0 = none.line2(hdr, line, inst, n, h)
                r1 = r.line2(hdr, line, inst, n, h)
                if e.prefix and "{envpath}" in line:
                    rs = probe.line2(hdr, line, inst, n, h)
            if r0 == r1:
                continue
            k = (sec, r0)
            if k in self.r1:
                continue
            self.r1[k], self.rs[k] = r1, rs
            # the prefix line's base (T57), written after it where it is completed
            if conda and e.recorded_base and re.match(r"^%s*prefix%s*=%s*\{envpath\}" % (T.S, T.S, T.S), line):
                self.base[k] = "base = " + e.recorded_base

    def mine(self) -> bool:
        """Has the model run here (the record, a mark, or a file from before them: inmodel)?
        Completion finds the lines to complete in the sections the model owns by name (T83:
        --init writes no marks any more), commented out or not."""
        return self.run.existing.inmodel

    def _owns(self, head: str) -> bool:
        """Is the section HEAD (`[NAME]`, as written) one the model owns by name (rerun.owns
        with its role patterns)?"""
        _, sep, g = re.sub(T.S, "", head[1:-1]).partition(":")
        return bool(sep) and g not in ("*", "default") and owns(g, self.run.mpats)

    @property
    def _env(self) -> Resolved:
        """The environment: the pairs, and all that follows from them, are found only with
        one (pairs)."""
        assert self.env is not None  # pairs() finds none without an environment
        return self.env

    def plan(self) -> None:
        """Which pairs are completed; refused, before anything is written, where an active
        line names another environment where this one goes: --init never rewrites a
        prefix. A pair the file has neither as written then nor as rendered now was
        changed by hand: left, and said."""
        run = self.run
        if not (self.r1 and self.mine()):
            return
        # the file as read (Run._read), renamed as the rename leaves it (T83: no re-read)
        assert run.dftext is not None  # a mark of the model: there is a file
        text = run.dirs.rename(run.dftext) if run.dirs.renamed else run.dftext
        self.text = text
        act: dict[str, list[str]]
        has0: set[tuple[str, str]]
        reg, sec, hold, act, has0 = False, "", False, {}, set()
        for line in core.lines(text):
            line = line.removesuffix("\r")  # a CRLF line, read as its LF twin (#534)
            # a line as written, its edges' blanks aside: --init's layout indents a section's
            # lines, the commented-out ones too (T83)
            bare = line.strip(" \t")
            mh = re.match(r"^(# )?(\[[^]]*\])", bare)
            if mh and syntax.mark_model(bare) is None:
                sec, hold = mh.group(2), False
                reg = self._owns(sec)
                if reg and mh.group(1) and (sec, bare) not in self.r1:
                    hold = True
            self.lines.append(line)
            self.held.append(hold)
            if not reg or hold or bare.startswith("# ---- "):
                continue
            if (sec, bare) in self.r1:
                has0.add((sec, bare))
            x = syntax.norm(bare)
            if x:
                act.setdefault(sec, []).append(x)
        for k in self.r1:
            sec, x = k[0], syntax.norm(self.r1[k])
            if x and x in act.get(sec, []):
                continue  # active as this --init renders it already
            if k in has0:
                self.do.add(k)
                # a section with an active base line of its own takes none beside its prefix
                if k in self.base and any(re.match(r"^base%s*=" % T.S, y) for y in act.get(sec, [])):
                    del self.base[k]
                continue
            if self.rs[k]:
                k1 = syntax.key(syntax.norm(self.rs[k]))
                if k1 and "@@ENVPATH@@" not in k1:
                    for kk in act.get(sec, []):
                        if kk and syntax.key(kk) == k1:
                            raise Refused(1, "--init: .agent-sandbox's %s has '%s', another environment than --env %s (%s): --init never rewrites an environment's prefix -- change the environment's lines yourself, or run --init with that environment" % (
                                sec, kk, self._env.given.name, self._env.prefix))
            if not has0:
                continue  # written with an environment: report.missing says it
            self.left.append(sec if x == sec else sec + " " + x)
            self.skip.add((sec, x))
            if k in self.base:
                self.skip.add((sec, self.base[k]))

    def completed(self) -> list[str]:
        """The completed lines (for the paths they declare)."""
        return [self.r1[k] + "\n" for k in self.do]

    def apply(self) -> str:
        """The text as read (and renamed), with the pairs completed: a transform of the
        text before the one parse (T83, P1's ruling 466), which writes nothing; said by
        say_completed. Only where some pair is completed (do)."""
        out: list[str]
        out, reg, sec = [], False, ""
        nl = self.text == "" or self.text.endswith("\n")
        end = core.line_end(self.text)  # the file's kind of line end, every line's (#534)
        for li, line in enumerate(self.lines):
            bare = line.strip(" \t")
            mh = re.match(r"^(# )?(\[[^]]*\])", bare)
            if mh and syntax.mark_model(bare) is None:
                sec = mh.group(2)
                reg = self._owns(sec)
            if reg and not self.held[li] and (sec, bare) in self.do:
                k = (sec, bare)
                x, line = self.base.get(k, ""), self.r1[k]
                if x:
                    self.did += [sec + " " + syntax.norm(line), sec + " " + x]
                    line += "\n" + x
                    self.cbdone.add(sec)
                else:
                    y = syntax.norm(line)
                    self.did.append(sec if y == sec else sec + " " + (y or line))
            out.append(line.replace("\n", end) + (end if li + 1 < len(self.lines) or nl else ""))
        return "".join(out)

    def say_completed(self) -> None:
        """The completed lines, said."""
        n = len(self.did)
        core.msg("--init: completed in .agent-sandbox, for --env %s%s, the environment's line%s --init wrote commented out without an environment:" % (
            self._env.given.name, " (%s)" % self._env.prefix if self._env.prefix else "", "" if n == 1 else "s"))
        core.say("".join("    %s\n" % x for x in self.did))

    def report(self) -> None:
        """The lines left as the user has them, or, in a file with no mark of the model,
        the lines to complete by hand."""
        run = self.run
        if self.r1 and self.mine():
            n = len(self.left)
            if n:
                one = n == 1
                core.msg("--init: %d environment line%s not completed: your .agent-sandbox does not have %s as --init wrote %s without an environment (changed or removed since), so %s left as you have %s; model '%s''s line%s for --env %s:" % (
                    n, "" if one else "s", "it" if one else "them", "it" if one else "them", "it is" if one else "they are",
                    "it" if one else "them", run.model, "" if one else "s", self._env.given.name))
                core.say("".join("    %s\n" % x for x in self.left))
        elif self.r1:
            lns = core.lines(run.dftext or "")  # the file as read (T83: no re-read)
            hits = ["line %d:%s" % (no, x.replace("\r", "")) for no, x in enumerate(lns, 1) if re.search(r"^[ \t]*# \[conda|ENVPATH", x)]
            if hits:
                self.left = hits
                core.msg("--init: the environment's lines in .agent-sandbox could not be completed for --env %s: it has no '# ---- written by asb --init %s ----' line to find model '%s''s sections by; complete these by hand:" % (
                    self._env.given.name, T.basename(run.model), run.model))
                core.say("".join("    %s\n" % x for x in hits))


class Drop:
    """The sections a re-run's count removes (an instance above it, a role set to 0), each
    as the template renders it: the header, the lead written before it, the body, by which
    a section's own trailing comments are told from the next one's lead."""

    run: Run
    heads: list[str]
    leads: list[str]
    bodies: list[str]

    def __init__(self, run: Run) -> None:
        self.run = run
        self.heads, self.leads, self.bodies = [], [], []

    def add(self, rendered: str, lead: str) -> None:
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
        A commented-out one (`# [NAME]`, written without an environment; read so until Q3
        removes them) goes with the lines after it that are its own as rendered, and the
        items under it. (DOC, the headers removed, in the file's order; per removed
        section, the lines of it the model does not render, the user's, which went with it:
        said by the run.)"""
        if not self.heads:
            return doc, [], []
        order = [x for x in legacy.numbered(doc) if (x.kind is Kind.HEADER or x.shadowed) and "[%s]" % x.name in self.heads]
        yours: list[tuple[str, list[str]]] = []
        # the base --init records beside the environment's prefix (T57): its own line,
        # though the template renders none
        e = getattr(self.run, "env", None)
        envp = e.prefix if e is not None and e.prefix else None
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
        result = []
        for s in out:
            drop: list[Line] = []
            for part in (s.lead, s.body):
                at = None  # the commented-out header being removed, and its own lines
                for x in part:
                    if isinstance(x, Line) and x.shadowed and "[%s]" % x.name in self.heads:
                        at = {y.strip(T.SPACE) for y in self.bodies[self.heads.index("[%s]" % x.name)].split("\n")}
                        drop.append(x)
                    elif at is not None and isinstance(x, Line) and not x.shadowed and (x.kind is Kind.ITEM or x.edged in at):
                        drop.append(x)
                        if x.kind is Kind.ITEM:
                            yours.append(("[%s]" % next(y.name for y in reversed(drop) if y.shadowed), [x.edged]))
                    else:
                        at = None
            result.append(s.without_lines(drop) if drop else s)
        return Document(result, doc.crlf), ["[%s]" % x.name for x in order], yours
