"""What a re-run reads from the file an earlier --init wrote.

A numbered role given no count keeps the instances the model's region has; one given N
is set to 1..N, as a first --init writes it: the missing added, those above N removed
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
from ..core import Refused, files, syntax, text as T

if TYPE_CHECKING:
    from . import Run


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

    # the file (read_file): its headers, every one, commented out or not; its lines; the
    # text of this model's region ("": none); the role suffixes it has, but `default`
    # and `*`; its marks' models; whether one of them is this model
    heads: list[str] = dataclasses.field(default_factory=list)
    dflines: list[str] = dataclasses.field(default_factory=list)
    regtxt: str = ""
    sufs: list[str] = dataclasses.field(default_factory=list)
    marks: list[str] = dataclasses.field(default_factory=list)
    inmodel: bool = False
    # the numbered roles' instances (instances): each role's kept; those its count
    # removes; those new to the file (a clone left there is stale); the roles set to 0
    insts_of: dict[str, list[int]] = dataclasses.field(default_factory=dict)
    rm_of: dict[str, list[int]] = dataclasses.field(default_factory=dict)
    readd: set[str] = dataclasses.field(default_factory=set)
    rezero: list[str] = dataclasses.field(default_factory=list)


def read_file(run: Run) -> Existing:
    """The file's lines, its headers (every one, commented out or not), its region of this
    model, its suffixes and its marks, and whether one of them names this model."""
    ex = Existing()
    if not os.path.isfile(run.df):
        return ex
    try:
        text = core.read_text(run.df)
    except OSError:
        # the engine's `existing="$(_init_hdrs <"$df")"` failed: bash's own error (not
        # said: ruling 6) and the end of the run, at 1
        raise Refused(1)
    ex.dflines = lns = core.lines(text)
    ex.heads = syntax.headers(lns)
    region: list[str]
    on, seen, region = False, False, []
    for line in lns:
        m = syntax.mark_model(line)
        if m is not None:
            on = m.rsplit("/", 1)[-1] == T.basename(run.model)
            seen = seen or on
            continue
        if on:
            region.append(line + "\n")
    ex.regtxt = "".join(region).rstrip("\n") if seen else ""
    # the role suffixes the file has, but `default` (the unnamed role's) and `*` (the user's)
    heads = [(h, m.group(1)) for h in ex.heads if (m := re.match(r"^\[[^]:]*:([^]]*)\]$", h))]
    for h, x in heads:
        syntax.no_extglob(x, ".agent-sandbox, section %s" % h)
    sufs = [x for _, x in heads]
    ex.sufs = T.collated([x for x in sufs if x not in ("default", "*")], unique=True)
    ex.marks = [m for x in lns if (m := syntax.mark_model(x)) is not None]
    ex.inmodel = any(q and T.basename(q) == T.basename(run.model) for q in ex.marks)
    return ex


def instances(run: Run) -> None:
    """A numbered role's instances: 1..count on a first --init. A re-run reads those the
    model's region has -- a header exactly as --init renders it for the instance,
    commented out or not: a role given no count keeps exactly those, and one given N is
    set to 1..N (every one missing added, a gap filled, and every one above N removed)."""
    tpl, r, ex = run.tpl, run.render, run.existing
    if ex.regtxt:
        regl = ex.regtxt.split("\n")
        regset, allhd, reghd = set(regl), syntax.headers(regl), set(syntax.headers(regl, active=True))
    for rn in tpl.roles:
        if rn not in tpl.numbered:
            continue
        if not ex.regtxt:
            ns = list(range(1, tpl.count[rn] + 1))
        else:
            pat = re.compile(r"\[[a-z-]*:%s-([1-9][0-9]{0,5})\]" % re.escape(rn))
            multi = [hd for hd in tpl.heads if syntax.role_of(hd) == (rn, "multi")]
            ns = []
            for rq in sorted({int(m.group(1)) for h in allhd if (m := pat.fullmatch(h))}):
                for head in multi:
                    hd = r.header(head, "%s-%d" % (rn, rq), str(rq))
                    bare = hd.removeprefix("# ")
                    if syntax.header(hd) in reghd or regset & {"# " + hd, bare, "# " + bare}:
                        ns.append(rq)
                        break
            if rn in tpl.given:
                c = tpl.count[rn]
                # new to the file: a clone left there is stale
                ex.readd.update("%s-%d" % (rn, n) for n in range(1, c + 1) if n not in ns)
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
        old = ["%s block at line %s" % (hd, q) for q, hd in _blocks_in_lines(blk, ex.dflines)]
        if old and any(_owns(q, pats) for q in ex.sufs):
            raise Refused(1, "--init: this .agent-sandbox has model '%s''s common sections unsuffixed, written by an earlier --init, so they reach every role of every model: remove its unsuffixed %s (or start from a fresh file) and run --init again, which writes them per role pattern of the model" % (
                T.basename(T.dirname(mt)), T.and_list(old)))


def _owns(q: str, pats: Iterable[str]) -> bool:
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


def _blocks_in_lines(blk: dict[str, list[re.Pattern[str]]], lines: Iterable[str]) -> list[tuple[int, str]]:
    """(LINE, HEADER) for each section of the file's LINES that is one of BLK's blocks: its
    header's line number. A line is compared as the parser reads it, the file's commented
    out or not, a CR at its end, a CRLF line's, read as none (#523)."""
    out: list[tuple[int, str]]
    out, sec, at, said = [], "", 0, False
    for no, line in enumerate(lines, 1):
        line = line.removesuffix("\r")
        if h := _bhdr(line):
            sec, at, said = (h if h in blk else ""), no, False
            continue
        if not sec or said:
            continue
        x = _bnorm(_uncomment(line))
        if x and any(p.fullmatch(x) for p in blk[sec]):
            out.append((at, sec))
            said = True
    return out


def overlap(run: Run, mpats: list[str]) -> None:
    """Two models' role patterns must not overlap: the same pattern, or one glob matching
    the other (the model's: MPATS). The model's own sections, from an earlier --init of it,
    are no collision: the file names it in a mark, or -- a file from before the marks --
    has none and a section of one of its single or launch-named roles."""
    tpl, r, model, ex = run.tpl, run.render, run.model, run.existing
    inmodel = ex.inmodel or (not ex.marks and bool(ex.sufs) and any(
        rn and rn != "default" and rk != "multi" and run.has(r.header(head, rn))
        for head in tpl.heads for rn, rk in [syntax.role_of(head)]))
    for q in ex.sufs:
        if inmodel and _owns(q, mpats):
            continue
        for pt in mpats:
            if q == pt or T.fnmatch(q, pt) or T.fnmatch(pt, q):
                raise Refused(1, "--init: model '%s' uses role pattern %s, and this .agent-sandbox already has sections for %s (another model, or an earlier --init): two models need distinct role names" % (model, pt, q))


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
    lines: list[str]  # the file's (plan())
    held: list[bool]
    text: str
    shared: set[str]
    cbdone: set[str]  # the sections given their base line here (write())

    def __init__(self, run: Run) -> None:
        self.run = run
        self.r1, self.rs, self.base = {}, {}, {}  # r1 in the order the pairs were found
        self.do, self.did, self.left, self.skip = set(), [], [], set()
        self.lines, self.held, self.text = [], [], ""
        self.shared, self.cbdone = set(), set()
        if run.environment.shared:
            self.shared = {x.removeprefix("#@shared ") for x in core.read_lines(run.tpl_path) if x.startswith("#@shared ")}

    def pairs(self, hdr: str, body: str, inst: str, n: str, h: str) -> None:
        run, r = self.run, self.run.render
        if not run.environment.env:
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
                if run.environment.envpath and "{envpath}" in line:
                    rs = probe.line2(hdr, line, inst, n, h)
            if r0 == r1:
                continue
            k = (sec, r0)
            if k in self.r1:
                continue
            self.r1[k], self.rs[k] = r1, rs
            # the prefix line's base (T57), written after it where it is completed
            if conda and run.environment.cbrec and re.match(r"^%s*prefix%s*=%s*\{envpath\}" % (T.S, T.S, T.S), line):
                self.base[k] = "base = " + run.environment.cbrec

    def mine(self) -> bool:
        return self.run.existing.inmodel

    def plan(self) -> None:
        """Which pairs are completed; refused, before anything is written, where an active
        line names another environment where this one goes: --init never rewrites a
        prefix. A pair the file has neither as written then nor as rendered now was
        changed by hand: left, and said."""
        run = self.run
        if not (self.r1 and self.mine()):
            return
        text = files.deprecated_read_checked(run.df)
        if text is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing written")
        if run.environment.edren:
            assert run.environment.edrentext is not None  # env_dirs sets it whenever it renames
            text = run.environment.edrentext
        self.text = text
        act: dict[str, list[str]]
        has0: set[tuple[str, str]]
        reg, sec, hold, act, has0 = False, "", False, {}, set()
        for line in core.lines(text):
            m = syntax.mark_model(line)
            mh = re.match(r"^(# )?(\[[^]]*\])", line)
            if m is not None:
                reg, hold = T.basename(m) == T.basename(run.model), False
            elif mh:
                sec, hold = mh.group(2), False
                if reg and mh.group(1) and (sec, line) not in self.r1:
                    hold = True
            self.lines.append(line)
            self.held.append(hold)
            if not reg or hold or line.startswith("# ---- "):
                continue
            if (sec, line) in self.r1:
                has0.add((sec, line))
            x = syntax.norm(line)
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
                                sec, kk, run.environment.env, run.environment.envpath))
            if not has0:
                continue  # written with an environment: report.missing says it
            self.left.append(sec if x == sec else sec + " " + x)
            self.skip.add((sec, x))
            if k in self.base:
                self.skip.add((sec, self.base[k]))

    def completed(self) -> list[str]:
        """The completed lines (for the paths they declare)."""
        return [self.r1[k] + "\n" for k in self.do]

    def write(self) -> None:
        """The file with the pairs completed, each said."""
        run = self.run
        if not self.do:
            return
        out: list[str]
        out, reg, sec = [], False, ""
        nl = self.text == "" or self.text.endswith("\n")
        for li, line in enumerate(self.lines):
            m = syntax.mark_model(line)
            mh = re.match(r"^(# )?(\[[^]]*\])", line)
            if m is not None:
                reg = T.basename(m) == T.basename(run.model)
            elif mh:
                sec = mh.group(2)
            if reg and not self.held[li] and (sec, line) in self.do:
                k = (sec, line)
                x, line = self.base.get(k, ""), self.r1[k]
                if x:
                    self.did += [sec + " " + syntax.norm(line), sec + " " + x]
                    line += "\n" + x
                    self.cbdone.add(sec)
                else:
                    y = syntax.norm(line)
                    self.did.append(sec if y == sec else sec + " " + (y or line))
            out.append(line + ("\n" if li + 1 < len(self.lines) or nl else ""))
        run.writer.dotfile("".join(out))
        n = len(self.did)
        core.msg("--init: completed in .agent-sandbox, for --env %s%s, the environment's line%s --init wrote commented out without an environment:" % (
            run.environment.env, " (%s)" % run.environment.envpath if run.environment.envpath else "", "" if n == 1 else "s"))
        core.say("".join("    %s\n" % x for x in self.did))

    def report(self) -> None:
        """The lines left as the user has them, or, in a file with no mark of the model,
        the lines to complete by hand."""
        run = self.run
        # a file with CRLF line ends: plan() matches none of the lines --init wrote there
        # without an environment, so it completes none (#534's part 2); they are named
        crlf = self.mine() and not self.do and any(x.endswith("\r") for x in run.existing.dflines)
        if self.r1 and self.mine() and not crlf:
            n = len(self.left)
            if n:
                one = n == 1
                core.msg("--init: %d environment line%s not completed: your .agent-sandbox does not have %s as --init wrote %s without an environment (changed or removed since), so %s left as you have %s; model '%s''s line%s for --env %s:" % (
                    n, "" if one else "s", "it" if one else "them", "it" if one else "them", "it is" if one else "they are",
                    "it" if one else "them", run.model, "" if one else "s", run.environment.env))
                core.say("".join("    %s\n" % x for x in self.left))
        elif self.r1:
            hits: list[str]
            hits, on = [], not crlf  # with the model's mark: its region's lines alone
            for no, x in enumerate(core.read_lines(run.df), 1):
                if crlf and (m := syntax.mark_model(x)) is not None:
                    on = T.basename(m) == T.basename(run.model)
                if on and re.search(r"^# \[conda|ENVPATH", x):
                    hits.append("line %d:%s" % (no, x.replace("\r", "")))
            if hits:
                self.left = hits
                if crlf:
                    why = "its lines end in CR LF, and --init completes only a file whose lines end in LF"
                else:
                    why = "it has no '# ---- written by asb --init %s ----' line to find model '%s''s sections by" % (T.basename(run.model), run.model)
                core.msg("--init: the environment's lines in .agent-sandbox could not be completed for --env %s: %s; complete these by hand:" % (
                    run.environment.env, why))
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

    def apply(self, text: str) -> str:
        """TEXT without the sections removed, in the model's marked regions, commented out
        or not, the user's lines in them included. A section ends at the next header or
        mark, less the comments and blank lines that end it which are not its own; its
        lead goes with it when the file has it exactly as written. An `added by` mark left
        with nothing under it goes too, with the blank line the append put before it."""
        model = T.basename(self.run.model)
        nl = text == "" or text.endswith("\n")
        L = core.lines(text)
        n_ = len(L)
        keep = [True] * n_
        H, MK, R = _line_kinds(L, model)
        _unkeep_sections(self, L, H, MK, R, keep)
        _unkeep_empty_marks(L, MK, R, keep)
        out = "".join(L[i] + "\n" for i in range(n_) if keep[i])
        if L and keep[-1] and not nl:
            out = out[:-1]
        return out

    def write(self) -> None:
        """The file with the sections removed, in one rewrite the review shows as any
        other change."""
        run = self.run
        if not self.heads:
            return
        a = files.deprecated_read_checked(run.df)
        if a is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing removed from it")
        v = self.apply(a)
        if v == a:
            return
        run.writer.dotfile(v)
        gone: list[str]
        gone, rest = [], syntax.headers(v.split("\n"))
        for h in syntax.headers(a.split("\n")):
            if rest and rest[0] == h:
                rest.pop(0)
            else:
                gone.append(h)
        core.msg("removed from .agent-sandbox: " + " ".join(gone))


def _line_kinds(L: list[str], model: str) -> tuple[list[str], list[str | None], list[bool]]:
    """(HEADERS, MARKS, REGION) of the file's lines L: each line's header ("": none), its
    mark's kind (written, added; None: no mark), and whether it is in model MODEL's
    region."""
    H: list[str]
    MK: list[str | None]
    R: list[bool]
    H, MK, R, reg = [], [], [], False
    for line in L:
        if m := syntax.MARK.match(line.removesuffix("\r")):  # a CRLF line's CR read as none (#534)
            reg = T.basename(m.group(2)) == model
        MK.append(m.group(1) if m else None)  # written, added, or None: no mark
        H.append("" if m else syntax.header(line))
        R.append(reg)
    return H, MK, R


def _unkeep_sections(drop: Drop, L: list[str], H: list[str], MK: list[str | None], R: list[bool], keep: list[bool]) -> None:
    """KEEP false for the lines of each section DROP removes, in the model's region (R): to
    the next header or mark (H, MK), less the comments and blank lines that end it which
    are not its own; and its lead, when the file has it exactly as written."""
    n_ = len(L)
    bound = [bool(H[i]) or MK[i] is not None for i in range(n_)]
    for i in range(n_):
        if not (R[i] and H[i]) or H[i] not in drop.heads:
            continue
        d = drop.heads.index(H[i])
        j = i + 1
        while j < n_ and not bound[j]:
            j += 1
        e = j - 1
        body = set(drop.bodies[d].split("\n"))
        while e > i and not (L[e].strip(T.SPACE) and not L[e].lstrip(T.SPACE).startswith("#")) and L[e] not in body:
            e -= 1
        keep[i:e + 1] = [False] * (e + 1 - i)
        lead = drop.leads[d]
        n = lead.count("\n")
        if lead and i >= n and "".join(x + "\n" for x in L[i - n:i]) == lead:
            keep[i - n:i] = [False] * n


def _unkeep_empty_marks(L: list[str], MK: list[str | None], R: list[bool], keep: list[bool]) -> None:
    """KEEP false for an `added by` mark of the model's region (R) under which the first
    pass removed lines and left none but blank ones: the mark and what is under it, with
    the blank line the append put before it."""
    n_ = len(L)
    for i in range(n_):
        if not (R[i] and MK[i] == "added"):
            continue
        j = i + 1
        while j < n_ and MK[j] is None:
            j += 1
        if any(not keep[k] for k in range(i + 1, j)) and not any(keep[k] and L[k].strip(T.SPACE) for k in range(i + 1, j)):
            keep[i:j] = [False] * (j - i)
            if i > 0 and keep[i - 1] and L[i - 1] == "":
                keep[i - 1] = False
