"""The plan of changes: what this --init writes into the dot-file and makes beside it.

Walking the template's sections gives, per instance: the sections new to the file (`new`),
those the file has already as the template renders them now (`chk`, for the lines the
model gained since: report.py), the clones (`#@ clone = TREE GITDIR BRANCH`), inboxes
(`#@ inbox = PATH`), the environment's place in each clone ([conda:...] prefix), the
per-turn prompts of --serve ([serve:...] prompt), and the instances themselves, each
`(INSTANCE, HANDLE, ROLE, N)`. A run of consecutive sections of one numbered role is
written per instance, so each instance's sections stay together."""

import os
import re
from dataclasses import dataclass, field

from . import text as T
from .rerun import RmFile


_HS = "[ \t\v\f\r]"  # [[:space:]] within one line


@dataclass
class Plan:
    new: str = ""
    chk: list = field(default_factory=list)  # (HEADER, RENDERED)
    clones: list = field(default_factory=list)
    inboxes: list = field(default_factory=list)
    prefixes: list = field(default_factory=list)
    prompts: list = field(default_factory=list)
    insts: list = field(default_factory=list)
    starts: list = field(default_factory=list)
    gfiles: list = field(default_factory=list)
    drops: list = field(default_factory=list)
    rminsts: list = field(default_factory=list)
    rmfiles: list = field(default_factory=list)
    rmleft: list = field(default_factory=list)


def patterns(run):
    """The model's role patterns (#267): `name-*` for a numbered role or one named at
    launch, `name` for a single one; under `#@ scope = roles`, the broadest of those with
    an instance get the common block."""
    tpl = run.tpl
    run.mpats = [rn if tpl.kind[rn] == "single" else rn + "-*" for rn in tpl.roles]
    run.scoped = []
    if tpl.scope_at < 0:
        return
    for pt in run.mpats:
        if tpl.count[pt[:-2] if pt.endswith("-*") else pt] <= 0:
            continue
        covered = any(q != pt and T.fnmatch(pt, q) and tpl.count[q[:-2] if q.endswith("-*") else q] > 0
                      for q in run.mpats)
        if not covered:
            run.scoped.append(pt)


def _names(rn, n):
    """(INSTANCE, HANDLE, N) of a numbered role's instance N."""
    return "%s-%d" % (rn, n), rn[0].upper() + str(n), str(n)


def walk(run):
    tpl, r, plan = run.tpl, run.render, run.plan
    heads, bodies, leads = tpl.heads, tpl.bodies, tpl.leads
    has = run.has
    # each section name's keys ("[conda:supervisor" -> {"prefix", ...}), for the copies
    own = {}
    for hq, bq in zip(heads, bodies):
        own.setdefault(hq.partition("]")[0], set()).update(map(T.key, bq.split("\n")))
    i = 0
    while i < len(heads):
        rn, rk = T.role_of(heads[i])
        # The scoped common block: its run of unsuffixed sections, per role pattern, each
        # line as the template has it; the comments before them with the first pattern's.
        # A key the role's own section of the same header sets is left out of the copy.
        if not rn and tpl.scope_at >= 0 and i >= tpl.scope_at:
            j = i
            while j + 1 < len(heads) and not T.role_of(heads[j + 1])[0]:
                j += 1
            first = True
            for pt in run.scoped:
                for k in range(i, j + 1):
                    sec, _, a = heads[k].partition("]")
                    m = re.match(r"^(%s+)(#.*)$" % T.S, a, re.S)
                    if m and len(m.group(1)) > len(pt) + 2:
                        a = m.group(1)[len(pt) + 1:] + m.group(2)
                    hd = sec + ":" + pt + "]" + a
                    lead = leads[k] if first else ""
                    keys = own.get(sec + ":" + pt, ())
                    body = ""
                    for line in bodies[k].removesuffix("\n").split("\n"):
                        key = T.key(line)
                        if not key or key not in keys:
                            body += line + "\n"
                    if not re.search(r"^%s*[^#%s]" % (T.S, T.SPACE), body, re.M):
                        continue  # nothing left
                    a = r.kept(hd, body, "", "", "", lead)
                    if has(hd):
                        plan.chk.append((hd, a))
                        run.completion.pairs(hd, body, "", "", "")
                    else:
                        plan.new += a + "\n"
                first = False
            # a role set to 0 by a re-run: its copy goes, as a first --init with 0 has none
            # (the lead stays with the block, before the next pattern's copy)
            for rn2 in T.bash_order(run.rezero):
                for k in range(i, j + 1):
                    hd = heads[k].partition("]")[0] + ":" + rn2 + "-*]"
                    run.drop.add(r.kept(hd, bodies[k]), "")
            i = j + 1
            continue
        if rk == "multi":
            j = i
            while j + 1 < len(heads) and T.role_of(heads[j + 1]) == (rn, "multi"):
                j += 1
            for n in run.insts_of[rn]:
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
                    collect(run, heads[k], bodies[k], inst, ns, h, rn)
            # the instances a re-run's count removes: their sections, inboxes (left: the
            # instructions to it are data) and per-turn prompts (removed as purpose files are)
            for n in run.rm_of.get(rn, []):
                inst, h, ns = _names(rn, n)
                plan.rminsts.append((inst, h, rn, ns))
                for k in range(i, j + 1):
                    lead = leads[k] if n == 1 else ""
                    run.drop.add(r.kept(heads[k], bodies[k], inst, ns, h, lead), lead)
                    v = hash_value(bodies[k], "inbox")
                    if v is not None:
                        plan.rmleft.append(r.value(v, inst, ns, h))
                    v = key_value(bodies[k], "prompt")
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
                if rn in run.rezero:
                    run.drop.add(r.kept(heads[i], bodies[i], rn, "", "", leads[i]), leads[i])
                    v = first_value(bodies[i], "start")
                    if heads[i].startswith("[briefing:") and v and os.path.isfile("%s/start/%s.md" % (run.mdir, rn)):
                        plan.rmfiles.append(RmFile("%s/start/%s.md" % (run.mdir, rn), r.value(v, rn), rn))
                i += 1
                continue
            h = rn if rn == tpl.setup else rn[0].upper()  # the setup role: called by its name
            if rk == "single":
                plan.insts.append((rn, h, rn, ""))
            v = hash_value(bodies[i], "inbox")
            if v is not None:
                plan.inboxes.append(r.value(v, rn, "", h))
            if heads[i].startswith("[serve:"):
                v = key_value(bodies[i], "prompt")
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
            if run.existing:
                plan.chk.append((hd, a))
                a = ""
        if has(hd):
            run.completion.pairs(heads[i], bodies[i], *args)
            if a and rn and rn != "default":
                plan.chk.append((hd, a))
        elif a:
            plan.new += a + "\n"
        i += 1
    gpu(run)
    first = {}
    for x in plan.insts:  # single roles are listed once even when their sections are several
        first.setdefault(x[0], x)
    plan.insts = list(first.values())
    starts(run)


def collect(run, head, body, inst, n, h, rn):
    """A numbered instance's clone, inbox, environment place and per-turn prompt."""
    r, plan = run.render, run.plan
    v = hash_value(body, "clone")
    if v is not None:
        plan.clones.append((inst, r.value(v, inst, n, h)))
    v = hash_value(body, "inbox")
    if v is not None:
        plan.inboxes.append(r.value(v, inst, n, h))
    if head.startswith("[conda:"):
        v = key_value(body, "prefix")
        if v is not None:
            plan.prefixes.append((inst, r.value(v, inst, n, h)))
    if head.startswith("[serve:"):
        v = key_value(body, "prompt")
        if v is not None:
            plan.prompts.append((inst, h, rn, n, r.value(v, inst, n, h)))


# CHANGE PLANNED (the restructuring of init): hash_value, key_value and first_value become
# one line-bound reader, value(body, name, hashed=False): no reader crosses a line (today
# `#@ inbox =` then a newline reads the next line), a value may be indented and ends at a
# blank, and an empty `NAME =` is absent in every one. No shipped model reads otherwise.
def hash_value(body, name):
    """BODY's first `#@ NAME = VALUE` line's VALUE, or None."""
    m = re.search(r"^#@%s*%s%s*=%s*(.*)" % (T.S, name, T.S, T.S), body, re.M)
    return m.group(1) if m else None


def key_value(body, name):
    """BODY's first `NAME = VALUE` line's VALUE (a word, at the line's start), or None."""
    m = re.search(r"^%s%s*=%s*([^%s#]+)" % (name, T.S, T.S, T.SPACE), body, re.M)
    return m.group(1) if m else None


def gpu(run):
    """--enable-gpu / --disable-gpu: a `[gpu:PATTERN] mode` line for each of the model's
    roles, the broadest patterns only (gh-* covers gh-fix-*)."""
    if not run.h.gpu:
        return
    pats = []
    for head in run.tpl.heads:
        rn, rk = T.role_of(head)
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


def first_value(body, name):
    """`sed -n 's/^[[:space:]]*NAME[[:space:]]*=[[:space:]]*\\([^ #]*\\).*/\\1/p' | head -1`."""
    m = re.search(r"^%s*%s%s*=%s*([^ #\n]*)" % (_HS, name, _HS, _HS), body, re.M)
    return m.group(1) if m else ""


def starts(run):
    """The first turn of each role's start (`[briefing:...] start = PATH`), from the
    model's start/<role>.md, for a role with an instance; and the one purpose file of a
    role with no numbered instances (`[briefing:name-*]` with its own `file = PATH`), from
    the model's roles/<name>.md."""
    tpl, plan = run.tpl, run.plan
    for head, body in zip(tpl.heads, tpl.bodies):
        if not head.startswith("[briefing:"):
            continue
        rn, _ = T.role_of(head)
        if not rn or tpl.count.get(rn, 0) <= 0:
            continue
        gl = first_value(body, "start")
        if gl and os.path.isfile("%s/start/%s.md" % (run.mdir, rn)):
            plan.starts.append((rn, run.render.value(gl, rn)))
    for head, body in zip(tpl.heads, tpl.bodies):
        m = re.match(r"^\[briefing:([a-z][a-z0-9-]*)-\*\]", head)
        if not m:
            continue
        rn = m.group(1)
        gl = first_value(body, "file")
        if gl and "{role}" not in gl and os.path.isfile("%s/roles/%s.md" % (run.mdir, rn)):
            plan.gfiles.append((rn, gl))
