"""The plan of changes: what this --init writes into the dot-file and makes beside it.

Walking the template's sections gives, per instance: the sections new to the file (`new`),
those the file has already as the template renders them now (`chk`, for the lines the
model gained since: report.py), the clones (`#@ clone = TREE GITDIR BRANCH`), inboxes
(`#@ inbox = PATH`), the environment's place in each clone ([conda:...] prefix), the
per-turn prompts of --serve ([serve:...] prompt), and the instances themselves, each
`(INSTANCE, HANDLE, ROLE, N)`. A run of consecutive sections of one numbered role is
written per instance, so each instance's sections stay together."""

from __future__ import annotations

import os
import posixpath
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..core import Refused, syntax, text as T
from .rerun import RmFile

if TYPE_CHECKING:
    from . import Run
    from .template import Template


@dataclass
class Plan:
    new: str = ""
    chk: list[tuple[str, str]] = field(default_factory=list)  # (HEADER, RENDERED)
    clones: list[tuple[str, str]] = field(default_factory=list)  # (INSTANCE, `TREE GITDIR BRANCH`)
    inboxes: list[tuple[str, str]] = field(default_factory=list)  # (INSTANCE, PATH)
    prefixes: list[tuple[str, str]] = field(default_factory=list)  # (INSTANCE, PREFIX)
    prompts: list[tuple[str, str, str, str, str]] = field(default_factory=list)  # (INSTANCE, HANDLE, ROLE, N, PATH)
    insts: list[tuple[str, str, str, str]] = field(default_factory=list)  # (INSTANCE, HANDLE, ROLE, N)
    starts: list[tuple[str, str]] = field(default_factory=list)  # (ROLE, PATH)
    gfiles: list[tuple[str, str]] = field(default_factory=list)  # (ROLE, PATH)
    rminsts: list[tuple[str, str, str, str]] = field(default_factory=list)  # (INSTANCE, HANDLE, ROLE, N)
    rmfiles: list[RmFile] = field(default_factory=list)
    rmleft: list[str] = field(default_factory=list)


def role_patterns(tpl: Template) -> list[str]:
    """The template TPL's role patterns (#267), in its order: `name-*` for a numbered role
    or one named at launch, `name` for a single one. TPL is parsed; its counts need not be."""
    return [rn if tpl.kind[rn] == "single" else rn + "-*" for rn in tpl.roles]


def patterns(tpl: Template) -> tuple[list[str], list[str]]:
    """(PATTERNS, SCOPED): the template TPL's role patterns (role_patterns); and under
    `#@ scope = roles`, the broadest of those with an instance, which get the common block."""
    mpats = role_patterns(tpl)
    scoped: list[str] = []
    if tpl.scope_at < 0:
        return mpats, scoped
    for pt in mpats:
        if tpl.count[pt[:-2] if pt.endswith("-*") else pt] <= 0:
            continue
        covered = any(q != pt and T.fnmatch(pt, q) and tpl.count[q[:-2] if q.endswith("-*") else q] > 0
                      for q in mpats)
        if not covered:
            scoped.append(pt)
    return mpats, scoped


def _names(rn: str, n: int) -> tuple[str, str, str]:
    """(INSTANCE, HANDLE, N) of a numbered role's instance N."""
    return "%s-%d" % (rn, n), rn[0].upper() + str(n), str(n)


def walk(run: Run, scoped: list[str]) -> None:
    """The plan of the template's sections, per instance (SCOPED: the role patterns that
    get the scoped common block, patterns())."""
    tpl, r, plan, ex = run.tpl, run.render, run.plan, run.existing
    heads, bodies, leads = tpl.heads, tpl.bodies, tpl.leads
    has = run.has
    own = _section_keys(heads, bodies)
    i = 0
    while i < len(heads):
        rn, rk = syntax.role_of(heads[i])
        # The scoped common block: its run of unsuffixed sections, per role pattern, each
        # line as the template has it; the comments before them with the first pattern's.
        # A key the role's own section of the same header sets is left out of the copy.
        if not rn and tpl.scope_at >= 0 and i >= tpl.scope_at:
            j = i
            while j + 1 < len(heads) and not syntax.role_of(heads[j + 1])[0]:
                j += 1
            for hd, body, lead in _scoped_copies(heads[i:j + 1], bodies[i:j + 1], leads[i:j + 1], scoped, own):
                a = r.kept(hd, body, "", "", "", lead)
                if has(hd):
                    plan.chk.append((hd, a))
                    run.completion.pairs(hd, body, "", "", "")
                else:
                    plan.new += a + "\n"
            # a role set to 0 by a re-run: its copy goes, as a first --init with 0 has none
            # (the lead stays with the block, before the next pattern's copy)
            for rn2 in T.bash_order(ex.rezero):
                for k in range(i, j + 1):
                    hd = heads[k].partition("]")[0] + ":" + rn2 + "-*]"
                    run.drop.add(r.kept(hd, bodies[k]), "")
            i = j + 1
            continue
        if rk == "multi":
            assert rn is not None  # role_of gives a name and a kind, or neither
            j = i
            while j + 1 < len(heads) and syntax.role_of(heads[j + 1]) == (rn, "multi"):
                j += 1
            for n in ex.insts_of[rn]:
                inst, h, ns = _names(rn, n)
                plan.insts.append((inst, h, rn, ns))
                for k in range(i, j + 1):
                    lead = leads[k] if n == 1 else ""
                    a = r.kept(heads[k], bodies[k], inst, ns, h, lead)
                    hd = r.header(heads[k], inst, ns, h)
                    if has(hd):
                        plan.chk.append((hd, a))
                        run.completion.pairs(heads[k], bodies[k], inst, ns, h)
                    else:
                        plan.new += a + "\n"
                    _collect(run, heads[k], bodies[k], inst, ns, h, rn)
            # the instances a re-run's count removes: their sections, inboxes (left: the
            # instructions to it are data) and per-turn prompts (removed as purpose files are)
            for n in ex.rm_of.get(rn, []):
                inst, h, ns = _names(rn, n)
                plan.rminsts.append((inst, h, rn, ns))
                for k in range(i, j + 1):
                    lead = leads[k] if n == 1 else ""
                    run.drop.add(r.kept(heads[k], bodies[k], inst, ns, h, lead), lead)
                    v = syntax.hash_value(bodies[k], "inbox")
                    if v is not None:
                        plan.rmleft.append(r.value(v, inst, ns, h))
                    v = syntax.key_value(bodies[k], "prompt")
                    if heads[k].startswith("[serve:") and os.path.isfile("%s/serve/%s.md" % (run.mdir, rn)) and v is not None:
                        plan.rmfiles.append(RmFile("%s/serve/%s.md" % (run.mdir, rn), r.value(v, inst, ns, h), inst, ns, h))
                if os.path.isfile("%s/roles/%s.md" % (run.mdir, rn)):
                    plan.rmfiles.append(RmFile("%s/roles/%s.md" % (run.mdir, rn), ".asb/roles/%s.md" % inst, inst, ns, h, "%s %s" % (rn, inst)))
            i = j + 1
            continue
        args = ("", "", "")
        if rn == "default":
            a = r.kept(heads[i], bodies[i], "", "", "", leads[i])
            hd = r.header(heads[i])
        elif rn:
            if tpl.count[rn] <= 0:
                # a role set to 0 by a re-run: its glob sections and the start file one
                # names go, as a first --init with 0 writes neither
                if rn in ex.rezero:
                    run.drop.add(r.kept(heads[i], bodies[i], rn, "", "", leads[i]), leads[i])
                    v = syntax.first_value(bodies[i], "start")
                    if heads[i].startswith("[briefing:") and v and os.path.isfile("%s/start/%s.md" % (run.mdir, rn)):
                        plan.rmfiles.append(RmFile("%s/start/%s.md" % (run.mdir, rn), r.value(v, rn), rn))
                i += 1
                continue
            h = rn if rn == tpl.setup else rn[0].upper()  # the setup role: called by its name
            if rk == "single":
                plan.insts.append((rn, h, rn, ""))
            v = syntax.hash_value(bodies[i], "inbox")
            if v is not None:
                plan.inboxes.append((rn, r.value(v, rn, "", h)))
            if heads[i].startswith("[serve:"):
                v = syntax.key_value(bodies[i], "prompt")
                if v is not None:
                    plan.prompts.append((rn, h, rn, "", r.value(v, rn, "", h)))
            args = (rn, "", h)
            a = r.kept(heads[i], bodies[i], *args, leads[i])
            hd = r.header(heads[i], *args)
        else:
            a = r.kept(heads[i], bodies[i], "", "", "", leads[i])
            hd = r.header(heads[i])
            # the common sections are written once, with the file; to an existing file the
            # lines it lacks are said (report.py), and not written
            if ex.heads:
                plan.chk.append((hd, a))
                a = ""
        if has(hd):
            run.completion.pairs(heads[i], bodies[i], *args)
            if a and rn and rn != "default":
                plan.chk.append((hd, a))
        elif a:
            plan.new += a + "\n"
        i += 1
    _gpu(run)
    by_inst: dict[str, tuple[str, str, str, str]] = {}
    for x in plan.insts:  # single roles are listed once even when their sections are several
        by_inst.setdefault(x[0], x)
    plan.insts = list(by_inst.values())
    _starts(run)


def outputs(plan: Plan, mdir: str, model: str) -> None:
    """Every path the model MODEL (its directory MDIR) gives this run's PLAN to write to,
    or to remove, as rendered (#522,
    T76): refused, nothing written, when one leaves the project -- an absolute path, or
    one with a `..` component -- or when two targets render to one path, naming the path
    and where the model gives it. An environment's prefix is one only in a role that
    clones the project (`#@ clone`), where --init makes the environment; elsewhere it is
    the environment's own, and no path of the model's."""
    role = {inst: rn for inst, _h, rn, _n in plan.insts}
    clones = dict(plan.clones)
    out: list[tuple[str, str, str]] = []  # (PATH, WHAT, ROLE: "" for the model's own files)
    for inst, _h, rn, _n in plan.insts:
        if os.path.isfile("%s/roles/%s.md" % (mdir, rn)):
            out.append((".asb/roles/%s.md" % inst, "%s's purpose file" % inst, rn))
    for inst, _h, rn, _n, p in plan.prompts:
        if p and os.path.isfile("%s/serve/%s.md" % (mdir, rn)):
            out.append((p, "%s's per-turn prompt ([serve:...] prompt)" % inst, rn))
    out += [(p, "%s's first turn ([briefing:...] start)" % rn, rn) for rn, p in plan.starts]
    out += [(p, "%s's purpose file ([briefing:%s-*] file)" % (rn, rn), rn) for rn, p in plan.gfiles]
    for inst, words in plan.clones:
        tpath, gdir, _ = syntax.clone_words(words)
        out += [(tpath, "%s's clone (#@ clone TREE)" % inst, role.get(inst, inst)),
                (gdir, "%s's clone history (#@ clone GITDIR)" % inst, role.get(inst, inst))]
    out += [(p, "%s's environment in its clone ([conda:...] prefix)" % inst, role.get(inst, inst))
            for inst, p in plan.prefixes if inst in clones]
    out += [(p, "%s's inbox (#@ inbox)" % inst, role.get(inst, inst)) for inst, p in plan.inboxes]
    # a removed instance's (its role's: the name before its number), or a role set to 0's
    out += [(f.rel, "%s's file from the model's %s, removed" % (f.inst, f.src.removeprefix(mdir + "/")),
             f.inst.rsplit("-", 1)[0] if f.n else f.inst) for f in plan.rmfiles]
    out += [(".asb/bin/" + os.path.basename(f), "the model's bin/" + os.path.basename(f), "")
            for f in T.glob(mdir + "/bin/*") if os.path.isfile(f)]
    if os.path.isfile(mdir + "/tests"):
        out.append((".asb/tests", "the model's tests", ""))
    if os.path.isfile(mdir + "/coord/COORDINATION.md"):
        out.append((".asb/coord/COORDINATION.md", "the model's coord index", ""))
    for p, what, _ in out:
        if p.startswith("/"):
            raise Refused(1, "--init: model '%s' writes outside the project: %s is %s, an absolute path; a model's paths are the project's, relative and with no '..'; nothing was written" % (model, what, p))
        if ".." in p.split("/"):
            raise Refused(1, "--init: model '%s' writes outside the project: %s is %s, which has a '..' component; a model's paths are the project's, relative and with no '..'; nothing was written" % (model, what, p))
    seen: dict[str, tuple[str, str]] = {}
    for p, what, rn in out:
        k = posixpath.normpath(p)
        if k in seen:
            what0, rn0 = seen[k]
            hint = "; a numbered role's per-instance file needs {role} or {n} in its path" if rn and rn == rn0 else ""
            raise Refused(1, "--init: model '%s' gives two targets one path, %s: %s and %s%s; nothing was written" % (model, p, what0, what, hint))
        seen[k] = (what, rn)


def _section_keys(heads: list[str], bodies: list[str]) -> dict[str, set[str]]:
    """Each section name's keys, over every section of that name ("[conda:supervisor" ->
    {"prefix", ...}), for the scoped copies."""
    own: dict[str, set[str]] = {}
    for hq, bq in zip(heads, bodies):
        own.setdefault(hq.partition("]")[0], set()).update(map(syntax.key, bq.split("\n")))
    return own


def _scoped_copies(heads: list[str], bodies: list[str], leads: list[str], scoped: list[str],
                   own: dict[str, set[str]]) -> list[tuple[str, str, str]]:
    """(HEADER, BODY, LEAD) of each copy of the scoped common block's sections (HEADS,
    BODIES, LEADS), per role pattern of SCOPED, in that order: each line as the template
    has it, but a key the role's own section of the same name sets (OWN); the comments
    before the block with the first pattern's copy; a copy with nothing left, none."""
    out = []
    first = True
    for pt in scoped:
        for k in range(len(heads)):
            sec, _, a = heads[k].partition("]")
            m = re.match(r"^(%s+)(#.*)$" % T.S, a, re.S)
            if m and len(m.group(1)) > len(pt) + 2:
                a = m.group(1)[len(pt) + 1:] + m.group(2)
            hd = sec + ":" + pt + "]" + a
            lead = leads[k] if first else ""
            keys = own.get(sec + ":" + pt, ())
            body = ""
            for line in bodies[k].removesuffix("\n").split("\n"):
                key = syntax.key(line)
                if not key or key not in keys:
                    body += line + "\n"
            if not re.search(r"^%s*[^#%s]" % (T.S, T.SPACE), body, re.M):
                continue  # nothing left
            out.append((hd, body, lead))
        first = False
    return out


def _collect(run: Run, head: str, body: str, inst: str, n: str, h: str, rn: str) -> None:
    """A numbered instance's clone, inbox, environment place and per-turn prompt."""
    r, plan = run.render, run.plan
    v = syntax.hash_value(body, "clone")
    if v is not None:
        plan.clones.append((inst, r.value(v, inst, n, h)))
    v = syntax.hash_value(body, "inbox")
    if v is not None:
        plan.inboxes.append((inst, r.value(v, inst, n, h)))
    if head.startswith("[conda:"):
        v = syntax.key_value(body, "prefix")
        if v is not None:
            plan.prefixes.append((inst, r.value(v, inst, n, h)))
    if head.startswith("[serve:"):
        v = syntax.key_value(body, "prompt")
        if v is not None:
            plan.prompts.append((inst, h, rn, n, r.value(v, inst, n, h)))


def _gpu(run: Run) -> None:
    """--enable-gpu / --disable-gpu: a `[gpu:PATTERN] mode` line for each of the model's
    roles, the broadest patterns only (gh-* covers gh-fix-*)."""
    if not run.h.gpu:
        return
    pats = []
    for head in run.tpl.heads:
        rn, rk = syntax.role_of(head)
        if not rn or rn == "default":
            continue
        pt = rn if rk == "single" else rn + "-*"
        if pt not in pats:
            pats.append(pt)
    for pt in pats:
        if any(q != pt and T.fnmatch(pt, q) for q in pats):
            continue
        a = "[gpu:%s]\nmode = %s\n" % (pt, "on" if run.h.gpu == "enable" else "off")
        # one card per role instead of every one (#335): the nodes CUDA needs, and the card
        if run.h.gpu == "enable":
            a += "#devices = /dev/nvidiactl /dev/nvidia-uvm /dev/nvidia-uvm-tools /dev/nvidia0\n"
        if not run.has("[gpu:%s]" % pt):
            run.plan.new += a


def _starts(run: Run) -> None:
    """The first turn of each role's start (`[briefing:...] start = PATH`), from the
    model's start/<role>.md, for a role with an instance; and the one purpose file of a
    role with no numbered instances (`[briefing:name-*]` with its own `file = PATH`), from
    the model's roles/<name>.md."""
    tpl, plan = run.tpl, run.plan
    for head, body in zip(tpl.heads, tpl.bodies):
        if not head.startswith("[briefing:"):
            continue
        rn, _ = syntax.role_of(head)
        if not rn or tpl.count.get(rn, 0) <= 0:
            continue
        gl = syntax.first_value(body, "start")
        if gl and os.path.isfile("%s/start/%s.md" % (run.mdir, rn)):
            plan.starts.append((rn, run.render.value(gl, rn)))
    for head, body in zip(tpl.heads, tpl.bodies):
        m = re.match(r"^\[briefing:([a-z][a-z0-9-]*)-\*\]", head)
        if not m:
            continue
        rn = m.group(1)
        gl = syntax.first_value(body, "file")
        if gl and "{role}" not in gl and os.path.isfile("%s/roles/%s.md" % (run.mdir, rn)):
            plan.gfiles.append((rn, gl))
