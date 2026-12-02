"""What a re-run reads from the file an earlier --init wrote.

A numbered role given no count keeps the instances the model's region has; one given N
is set to 1..N, as a first --init writes it: the missing added, those above N removed
(`drop`). A section the file has -- or has commented out, which is the user's to
uncomment -- is never written again. Models compose in one file (#267): a model whose
role patterns meet another's there is refused, and so is a scoped model's common block an
older --init wrote unsuffixed. With an environment, a re-run completes the lines an
--init without one wrote commented out (`completion`), and nothing else that exists is
touched."""

import os
import re

from .. import core
from ..core import Refused, files
from . import text as T


class RmFile:
    """A file a re-run's count removes, as a purpose file is kept: SRC in the model, REL in
    the project, its placeholders, and the names its addenda may have."""

    def __init__(self, src, rel, inst="", n="", handle="", addenda=""):
        self.src, self.rel, self.inst, self.n, self.handle, self.addenda = src, rel, inst, n, handle, addenda


def read_file(run):
    """The file's headers (every one, commented out or not), its region of this model,
    its suffixes and its marks."""
    run.existing, run.regtxt, run.sufs, run.marks = [], "", [], []
    if not os.path.isfile(run.df):
        return
    try:
        text = core.read_text(run.df)
    except OSError:
        # the engine's `existing="$(_init_hdrs <"$df")"` failed: bash's own error (not
        # said: ruling 6) and the end of the run, at 1
        raise Refused(1)
    lns = T.lines(text)
    run.existing = T.headers(lns)
    on, seen, region = False, False, []
    for line in lns:
        m = T.mark_model(line)
        if m is not None:
            on = m.rsplit("/", 1)[-1] == T.basename(run.model)
            seen = seen or on
            continue
        if on:
            region.append(line + "\n")
    run.regtxt = T.subst("".join(region)) if seen else ""
    # the role suffixes the file has, but `default` (the unnamed role's) and `*` (the user's)
    heads = [(h, m.group(1)) for h in run.existing if (m := re.match(r"^\[[^]:]*:([^]]*)\]$", h))]
    for h, x in heads:
        T.no_extglob(x, ".agent-sandbox, section %s" % h)
    sufs = [x for _, x in heads]
    run.sufs = T.collated([x for x in sufs if x not in ("default", "*")], unique=True)
    run.marks = [m.group(2) for m in map(T.MARK.match, lns) if m]


def instances(run):
    """A numbered role's instances: 1..count on a first --init. A re-run reads those the
    model's region has -- a header exactly as --init renders it for the instance,
    commented out or not: a role given no count keeps exactly those, and one given N is
    set to 1..N (every one missing added, a gap filled, and every one above N removed)."""
    tpl, r = run.tpl, run.render
    run.insts_of, run.rm_of, run.readd, run.rezero = {}, {}, set(), []
    reghd = None
    for rn in tpl.roles:
        if rn not in tpl.numbered:
            continue
        ns, top = [], 0
        if run.regtxt:
            if reghd is None:
                reghd = T.headers(T.herestring(run.regtxt), active=True)
            regl = T.herestring(run.regtxt)
            found = []
            for h in T.headers(T.herestring(run.regtxt)):
                m = re.fullmatch(r"\[[a-z-]*:%s-([1-9][0-9]{0,5})\]" % re.escape(rn), h)
                if m:
                    found.append(int(m.group(1)))
            for rq in sorted(set(found)):
                for head in tpl.heads:
                    if T.role_of(head) != (rn, "multi"):
                        continue
                    hd = r.header(head, "%s-%d" % (rn, rq), str(rq))
                    bare = hd[2:] if hd.startswith("# ") else hd
                    if T.header(hd) in reghd or any(x in ("# " + hd, bare, "# " + bare) for x in regl):
                        ns.append(rq)
                        top = rq
                        break
            if rn in tpl.given:
                a, ns = ns, list(range(1, tpl.count[rn] + 1))
                for n in ns:
                    if n not in a:
                        run.readd.add("%s-%d" % (rn, n))  # new to the file: a clone left there is stale
                gone = [n for n in a if n > tpl.count[rn]]
                if gone:
                    run.rm_of[rn] = gone
                if not tpl.count[rn]:
                    run.rezero.append(rn)  # its glob sections and start go too
            tpl.count[rn], top = 0, 0
        ns += list(range(top + 1, tpl.count[rn] + 1))
        run.insts_of[rn] = ns
        tpl.count[rn] = len(ns)


def old_blocks(run):
    """A file an old --init wrote has a scoped model's common block unsuffixed, where it
    reaches every role of every model: any model's --init refuses it. A scoped model is
    this one or a shipped one with `#@ scope`; its block is in the file when a section
    under one of the block's headers (commented out or not) has a line of the block's own
    section -- its placeholders matching any text -- beside a section suffixed for one of
    its role patterns."""
    if not run.sufs:
        return
    from . import models_dir
    cands = [run.tpl_path] + T.collated([d + "/agent-sandbox" for d in T.glob(models_dir(run) + "/*")])
    for mt in cands:
        if not os.path.isfile(mt):
            continue
        pats, block = scoped(mt)
        if not block:
            continue
        old = ["%s block at line %s" % (hd, q) for q, hd in blocks_in(mt, run.df)]
        if not old:
            continue
        if not any(q == pt or (not re.search(r"[*?]", q) and T.fnmatch(q, pt)) for q in run.sufs for pt in pats):
            continue
        v = old[0]
        for k in range(1, len(old)):
            v += (" and " if k + 1 == len(old) else ", ") + old[k]
        raise Refused(1, "--init: this .agent-sandbox has model '%s''s common sections unsuffixed, written by an earlier --init, so they reach every role of every model: remove its unsuffixed %s (or start from a fresh file) and run --init again, which writes them per role pattern of the model" % (
            T.basename(T.dirname(mt)), v))


def _read(path):
    with open(path, "rb") as fh:
        return T.lines(fh.read().decode(core.ENC, core.ERRS))


def scoped(template):
    """(PATTERNS, BLOCK HEADERS) of a template with `#@ scope` ([], [] without one)."""
    on, ps, bs = False, [], []
    for line in _read(template):
        line = re.sub(r"^#@(own|shared) ", "", line)
        if re.match(r"^#@%s*scope%s*=" % (T.S, T.S), line):
            on = True
            continue
        if re.match(r"^\[[^]]+\]", line):
            h = line.split("]", 1)[0] + "]"
            if ":" in h:
                x = re.sub(r"-\{n\}$", "-*", h.split(":", 1)[1][:-1])
                if x != "default" and x not in ps:
                    ps.append(x)
            elif on and h not in bs:
                bs.append(h)
    return (ps, bs) if on else ([], [])


def _bnorm(x):
    x = re.sub(r"[ \t]+", " ", x.split("#", 1)[0])
    x = x[1:] if x.startswith(" ") else x
    x = x[:-1] if x.endswith(" ") else x
    return re.sub(r" ?= ?", " = ", x, count=1)


def _bhdr(x):
    if x.startswith("# "):
        x = x[2:]
    x = x.split("#", 1)[0].strip(" \t")
    if not re.fullmatch(r"\[.*\]", x, re.S):
        return ""
    return re.sub("[ \t]", "", x)


def _like(x, t):
    """X is T, each {placeholder} at least a character."""
    p = re.split(r"\{[a-z]+\}", t)
    if len(p) == 1:
        return x == t
    if not x.startswith(p[0]):
        return False
    pos = len(p[0]) + 1
    for part in p[1:-1]:
        k = x[pos:].find(part) + 1
        if not k:
            return False
        pos += k + len(part)
    return len(x) - len(p[-1]) >= pos and x.endswith(p[-1])


def blocks_in(template, df):
    """(LINE, HEADER) for each of FILE's sections that is TEMPLATE's scoped block: its
    header's line number. A line is compared as the parser reads it, the file's commented
    out or not; a `#@shared` line is never one of an old --init's (_init_oldblocks)."""
    on, cur, t = False, "", {}
    for line in _read(template):
        if re.match(r"^#@shared [^[]", line):
            continue
        line = re.sub(r"^#@(own|shared) ", "", line)
        if re.match(r"^#@%s*scope%s*=" % (T.S, T.S), line):
            on = True
            continue
        if re.match(r"^\[[^]]+\]", line):
            h = line.split("]", 1)[0] + "]"
            cur = h if on and ":" not in h else ""
            continue
        if not cur or line.startswith("#"):
            continue
        x = _bnorm(line)
        if x:
            t.setdefault(cur, []).append(x)
    out, sec, at, said = [], "", 0, False
    for no, line in enumerate(_read(df), 1):
        h = _bhdr(line)
        if h:
            sec, at, said = (h if h in t else ""), no, False
            continue
        if not sec or said:
            continue
        x = line
        while re.match(r"^[ \t]*#", x):
            x = re.sub(r"^[ \t]*#", "", x, count=1)
        x = _bnorm(x)
        if x and any(_like(x, y) for y in t[sec]):
            out.append((at, sec))
            said = True
    return out


def overlap(run):
    """Two models' role patterns must not overlap: the same pattern, or one glob matching
    the other. The model's own sections, from an earlier --init of it, are no collision:
    the file names it in a mark, or -- a file from before the marks -- has none and a
    section of one of its single or launch-named roles."""
    tpl, r, model = run.tpl, run.render, run.model
    inmodel = any(q and T.basename(q) == T.basename(model) for q in run.marks)
    if not inmodel and not run.marks and run.sufs:
        for head in tpl.heads:
            rn, rk = T.role_of(head)
            if rn and rn != "default" and rk != "multi" and run.has(r.header(head, rn)):
                inmodel = True

    def own(q):
        return any(q == p or (not re.search(r"[*?]", q) and T.fnmatch(q, p)) for p in run.mpats)

    for q in run.sufs:
        if inmodel and own(q):
            continue
        for pt in run.mpats:
            if q == pt or T.fnmatch(q, pt) or T.fnmatch(pt, q):
                raise Refused(1, "--init: model '%s' uses role pattern %s, and this .agent-sandbox already has sections for %s (another model, or an earlier --init): two models need distinct role names" % (model, pt, q))


class Completion:
    """The environment's lines an --init of the model wrote commented out without an
    environment, and how this one renders them (_init_envpairs): per section the file
    has, the [conda] sections' lines and those naming {envpath} or {env}."""

    def __init__(self, run):
        self.run = run
        self.keys, self.r1, self.rs, self.base = [], {}, {}, {}
        self.do, self.did, self.left, self.skip = set(), [], [], set()
        self.lines, self.held, self.text = [], [], ""
        self.shared = []
        if run.shared:
            self.shared = [x[9:] for x in _read(run.tpl_path) if x.startswith("#@shared ")]

    def pairs(self, hdr, body, inst, n, h):
        run, r = self.run, self.run.render
        if not run.env:
            return
        conda = hdr.startswith("[conda]") or hdr.startswith("[conda:")
        ls = [hdr] + T.herestring(body[:-1] if body.endswith("\n") else body)
        sec = r.header(hdr, inst, n, h).split("]", 1)[0] + "]"
        for idx, line in enumerate(ls):
            if not line.strip(T.SPACE) or line.startswith("#@") or "{editable}" in line:
                continue
            if not conda and "{envpath}" not in line and "{env}" not in line:
                continue
            if line in self.shared:
                continue
            if idx == 0:
                r0 = r.header(hdr, inst, n, h, env="", envpath="")
                r1, rs = r.header(hdr, inst, n, h), ""
            else:
                r0 = r.line2(hdr, line, inst, n, h, env="", envpath="")
                r1, rs = r.line2(hdr, line, inst, n, h), ""
                if run.envpath and "{envpath}" in line:
                    rs = r.line2(hdr, line, inst, n, h, envpath="@@ENVPATH@@")
            if r0 == r1:
                continue
            k = (sec, r0)
            if k in self.r1:
                continue
            self.keys.append(k)
            self.r1[k], self.rs[k] = r1, rs
            # the prefix line's base (T57), written after it where it is completed
            if conda and run.cbrec and re.match(r"^%s*prefix%s*=%s*\{envpath\}" % (T.S, T.S, T.S), line):
                self.base[k] = "base = " + run.cbrec

    def mine(self):
        return any(q and T.basename(q) == T.basename(self.run.model) for q in self.run.marks)

    def plan(self):
        """Which pairs are completed; refused, before anything is written, where an active
        line names another environment where this one goes: --init never rewrites a
        prefix. A pair the file has neither as written then nor as rendered now was
        changed by hand: left, and said."""
        run = self.run
        if not (self.keys and self.mine()):
            return
        text = files.read_checked(run.df)
        if text is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing written")
        if run.edren:
            text = run.edrentext
        self.text = text
        reg, sec, hold, act, has0 = False, "", False, {}, set()
        for line in T.lines(text):
            m = T.mark_model(line)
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
            x = T.norm(line)
            if x:
                act.setdefault(sec, []).append(x)
        for k in self.keys:
            sec, x = k[0], T.norm(self.r1[k])
            if x and x in act.get(sec, []):
                continue  # active as this --init renders it already
            if k in has0:
                self.do.add(k)
                # a section with an active base line of its own takes none beside its prefix
                if k in self.base and any(re.match(r"^base%s*=" % T.S, y) for y in act.get(sec, [])):
                    del self.base[k]
                continue
            if self.rs[k]:
                k1 = T.key(T.norm(self.rs[k]))
                if k1 and "@@ENVPATH@@" not in k1:
                    for kk in act.get(sec, []):
                        if kk and T.key(kk) == k1:
                            raise Refused(1, "--init: .agent-sandbox's %s has '%s', another environment than --env %s (%s): --init never rewrites an environment's prefix -- change the environment's lines yourself, or run --init with that environment" % (
                                sec, kk, run.env, run.envpath))
            if not has0:
                continue  # written with an environment: report.missing says it
            self.left.append(sec if x == sec else sec + " " + x)
            self.skip.add((sec, x))
            if k in self.base:
                self.skip.add((sec, self.base[k]))

    def completed(self):
        """The completed lines (for the paths they declare)."""
        return [self.r1[k] + "\n" for k in self.do]

    def write(self):
        """The file with the pairs completed, each said."""
        run = self.run
        run.cbdone = set()
        if not self.do:
            return
        out, reg, sec = [], False, ""
        nl = self.text == "" or self.text.endswith("\n")
        for li, line in enumerate(self.lines):
            m = T.mark_model(line)
            mh = re.match(r"^(# )?(\[[^]]*\])", line)
            if m is not None:
                reg = T.basename(m) == T.basename(run.model)
            elif mh:
                sec = mh.group(2)
            if reg and not self.held[li] and (sec, line) in self.do:
                k = (sec, line)
                x, line = self.base.get(k, ""), self.r1[k]
                if x:
                    self.did += [sec + " " + T.norm(line), sec + " " + x]
                    line += "\n" + x
                    run.cbdone.add(sec)
                else:
                    y = T.norm(line)
                    self.did.append(sec if y == sec else sec + " " + (y or line))
            out.append(line + ("\n" if li + 1 < len(self.lines) or nl else ""))
        run.writer.dotfile("".join(out))
        n = len(self.did)
        core.msg("--init: completed in .agent-sandbox, for --env %s%s, the environment's line%s --init wrote commented out without an environment:" % (
            run.env, " (%s)" % run.envpath if run.envpath else "", "" if n == 1 else "s"))
        core.say("".join("    %s\n" % x for x in self.did))

    def report(self):
        """The lines left as the user has them, or, in a file with no mark of the model,
        the lines to complete by hand."""
        run = self.run
        if self.keys and self.mine():
            n = len(self.left)
            if n:
                one = n == 1
                core.msg("--init: %d environment line%s not completed: your .agent-sandbox does not have %s as --init wrote %s without an environment (changed or removed since), so %s left as you have %s; model '%s''s line%s for --env %s:" % (
                    n, "" if one else "s", "it" if one else "them", "it" if one else "them", "it is" if one else "they are",
                    "it" if one else "them", run.model, "" if one else "s", run.env))
                core.say("".join("    %s\n" % x for x in self.left))
        elif self.keys:
            lns = _read(run.df)
            hits = ["line %d:%s" % (no, x.replace("\r", "")) for no, x in enumerate(lns, 1) if re.search(r"^# \[conda|ENVPATH", x)]
            if hits:
                self.left = hits
                crlf = " (its lines end in CR LF)" if any("\r" in x for x in lns) else ""
                core.msg("--init: the environment's lines in .agent-sandbox could not be completed for --env %s: it has no '# ---- written by asb --init %s ----' line to find model '%s''s sections by%s; complete these by hand:" % (
                    run.env, T.basename(run.model), run.model, crlf))
                core.say("".join("    %s\n" % x for x in hits))


class Drop:
    """The sections a re-run's count removes (an instance above it, a role set to 0), each
    as the template renders it: the header, the lead written before it, the body, by which
    a section's own trailing comments are told from the next one's lead."""

    def __init__(self, run):
        self.run = run
        self.heads, self.leads, self.bodies = [], [], []

    def add(self, rendered, lead):
        r = rendered[len(lead):] if rendered.startswith(lead) else rendered
        first, sep, rest = r.partition("\n")
        self.heads.append(T.header(first))
        self.leads.append(lead)
        self.bodies.append(rest if sep else r)
        # the .asb/ paths it declared, left as they are: said
        for x in T.herestring(rest if sep else r):
            m = re.match(r"^%s*(\.asb/[^=%s]*)%s*=" % (T.S, T.SPACE, T.S), x)
            if m and m.group(1) not in self.run.plan.rmleft:
                self.run.plan.rmleft.append(m.group(1))

    def apply(self, text):
        """TEXT without the sections removed, in the model's marked regions, commented out
        or not, the user's lines in them included. A section ends at the next header or
        mark, less the comments and blank lines that end it which are not its own; its
        lead goes with it when the file has it exactly as written. An `added by` mark left
        with nothing under it goes too, with the blank line the append put before it."""
        model = T.basename(self.run.model)
        nl = text == "" or text.endswith("\n")
        L = T.lines(text)
        keep, H, R, reg = [True] * len(L), [], [], False
        for line in L:
            m = T.MARK.match(line)
            if m:
                reg = T.basename(m.group(2)) == model
                H.append(m.group(1) + "\n")
            else:
                H.append(T.header(line))
            R.append(reg)
        for i in range(len(L)):
            if not (R[i] and H[i] and not H[i].endswith("\n")):
                continue
            for d, hd in enumerate(self.heads):
                if H[i] != hd:
                    continue
                j = i + 1
                while j < len(L) and not H[j]:
                    j += 1
                e = j - 1
                body = T.herestring(self.bodies[d])
                while e > i:
                    line = L[e]
                    if line.strip(T.SPACE) and not re.match(r"^%s*#" % T.S, line):
                        break
                    if line in body:
                        break
                    e -= 1
                for j in range(i, e + 1):
                    keep[j] = False
                lead = self.leads[d]
                if lead:
                    n = lead.count("\n")
                    if i - n >= 0 and "".join(x + "\n" for x in L[i - n:i]) == lead:
                        for j in range(i - n, i):
                            keep[j] = False
                break
        for i in range(len(L)):
            if not (R[i] and H[i] == "added\n"):
                continue
            nonempty = dropped = False
            j = i + 1
            while j < len(L) and not H[j].endswith("\n"):
                dropped = dropped or not keep[j]
                nonempty = nonempty or (keep[j] and bool(L[j].strip(T.SPACE)))
                j += 1
            if not dropped or nonempty:
                continue
            for e in range(i, j):
                keep[e] = False
            if i > 0 and keep[i - 1] and L[i - 1] == "":
                keep[i - 1] = False
        out = "".join(L[i] + "\n" for i in range(len(L)) if keep[i])
        if not (nl or not L or not keep[-1]):
            out = out[:-1]
        return out

    def write(self):
        """The file with the sections removed, in one rewrite the review shows as any
        other change."""
        run = self.run
        if not self.heads:
            return
        a = files.read_checked(run.df)
        if a is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing removed from it")
        v = self.apply(a)
        if v == a:
            return
        run.writer.dotfile(v)
        gone, rest = [], T.headers(T.herestring(v))
        for h in T.headers(T.herestring(a)):
            if rest and rest[0] == h:
                rest.pop(0)
            else:
                gone.append(h)
        core.msg("removed from .agent-sandbox: " + " ".join(gone))
