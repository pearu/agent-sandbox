"""The files --init renders from the model beside the dot-file: each role's purpose file
(roles/<role>.md), its --serve prompt (serve/<role>.md), its first turn (start/<role>.md),
the model's scripts (bin/) and the project's test commands (tests).

A file is the model's until the user changes it: .asb/init.sums records the hash of what
--init last wrote at each path, and a file that still has it is replaced by the model's
current text; one changed since (or older than the record) is kept. A role's purpose file
kept so, with no addendum (#353), gets the migration offer: the model's text in
.asb/migrate/, and the steps said once the files are done."""

from __future__ import annotations

import contextlib
import dataclasses
import os
from collections.abc import Iterable
from typing import TYPE_CHECKING

from .. import core
from ..core import text as T
from . import template
from .writer import in_project

if TYPE_CHECKING:
    from . import Run
    from .rerun import RmFile


@dataclasses.dataclass(frozen=True)
class _Target:
    """A file --init renders: SRC in the model, INST N HANDLE for its placeholders, and
    ADDENDA, the names its addenda may have (a role's purpose file only)."""

    src: str
    inst: str = ""
    n: str = ""
    handle: str = ""
    addenda: str = ""


class Purpose:
    run: Run
    targets: dict[str, _Target]  # by the path written
    order1: list[str]
    order2: list[str]
    migrate: list[tuple[str, str]]  # (PATH, ADDENDA)
    current: dict[str, str]  # the hash of each file there is, by its path (read)
    _sums: dict[tuple[str, str, str, str], str]

    def __init__(self, run: Run) -> None:
        self.run = run
        self.targets, self.order1, self.order2 = {}, [], []
        self.migrate = []
        self.current = {}
        self._sums = {}

    def read(self, rels: Iterable[str]) -> None:
        """The hash of each file of RELS there is, read once, before anything is written
        (Run._checks): fate, gone and unwrite compare it with the record and the model's
        text. One that cannot be read refuses the run (2), as checks.paths refuses a
        directory there: --init cannot tell whether the user changed it (T85; it passed
        as "changed since", kept)."""
        for rel in rels:
            p = in_project(self.run.proj, rel)
            if not os.path.isfile(p):
                continue
            try:
                self.current[rel] = core.sha256_file(p)
            except OSError as e:
                raise core.Refused(2, "--init: %s cannot be read (%s), so --init cannot tell whether you changed it; nothing was written -- make it readable, or remove it, and run --init again" % (rel, e.strerror))

    def render(self, rmfiles: Iterable[RmFile]) -> None:
        """The model's text of each target, and of each file of RMFILES that is there (the
        ones unwrite compares), rendered now, in Run._checks (sum keeps each): a source
        that cannot be read ends the run before anything is written, not partway (T85)."""
        for t in self.targets.values():
            self.sum(t)
        for f in rmfiles:
            if f.rel in self.current:
                self.sum(_Target(f.src, f.inst, f.n, f.handle))

    def text(self, t: _Target) -> str:
        """The text written from T's source (_init_purpose's rendering). A source that
        cannot be read ends the run at 1, as the engine's sed did under errexit (the file
        at its path kept)."""
        try:
            raw = core.read_text(t.src)
        except OSError as e:
            core.say("sed: can't read %s: %s\n" % (t.src, os.strerror(e.errno)))  # type: ignore[arg-type]  # OSError.errno may be None
            raise core.Refused(1)
        src = "".join(template.own_shared(core.lines(raw), self.run.tpl.keep, self.run.tpl.drop))
        return self.run.render.file(src, t.inst, t.n, t.handle)

    def sum(self, t: _Target) -> str:
        """The hash of the text written from T, rendered once per source and placeholders."""
        k = (t.src, t.inst, t.n, t.handle)
        if k not in self._sums:
            self._sums[k] = core.sha256_text(self.text(t))
        return self._sums[k]

    # CHANGE PLANNED (the restructuring of init): one Sums object -- .asb/init.sums read
    # once, exactly and by awk's fields, with get(rel), put(rel, h), drop(rel) and text() --
    # serves recorded, sums_lines, sums_put, sums_drop and checks._change's simulation, and
    # an unreadable init.sums is refused up front, not read as "".
    def recorded(self, rel: str) -> str:
        """The hash .asb/init.sums records for REL (its last line naming it), or ""."""
        try:
            lns = core.read_lines(self.run.proj / ".asb/init.sums")
        except OSError:
            return ""
        # awk '$2 == p { s = $1 } END { print s }'
        return next((f[0] for f in map(T.awk_fields, reversed(lns)) if len(f) >= 2 and f[1] == rel), "")

    def collect(self) -> None:
        """Every file --init renders, by its path: those before the removals, then the
        scripts and the tests (_init_targets)."""
        if self.order1 or self.order2:
            return
        run, mdir = self.run, self.run.mdir
        for inst, h, rn, n in run.plan.insts:
            if not os.path.isfile("%s/roles/%s.md" % (mdir, rn)):
                continue
            rel = ".asb/roles/%s.md" % inst
            self.targets[rel] = _Target("%s/roles/%s.md" % (mdir, rn), inst, n, h, rn if inst == rn else "%s %s" % (rn, inst))
            self.order1.append(rel)
        for inst, h, rn, n, sk in run.plan.prompts:
            if not os.path.isfile("%s/serve/%s.md" % (mdir, rn)) or not sk:
                continue
            self.targets[sk] = _Target("%s/serve/%s.md" % (mdir, rn), inst, n, h)
            self.order1.append(sk)
        for rn, gl in run.plan.starts:
            self.targets[gl] = _Target("%s/start/%s.md" % (mdir, rn), rn)
            self.order1.append(gl)
        for rn, gl in run.plan.gfiles:
            self.targets[gl] = _Target("%s/roles/%s.md" % (mdir, rn), rn, "", "", rn)
            self.order1.append(gl)
        for f in T.glob(mdir + "/bin/*"):
            if os.path.isfile(f):
                rel = ".asb/bin/" + os.path.basename(f)
                self.targets[rel] = _Target(f)
                self.order2.append(rel)
        if os.path.isfile(run.mroot / "tests"):
            self.targets[".asb/tests"] = _Target(mdir + "/tests")
            self.order2.append(".asb/tests")

    def fate(self, rel: str) -> tuple[str, str]:
        """What write() does with REL: new, same (the model's text already), update
        (replaced), kept (changed by you), keptmig (kept, the model's text to its migration
        copy); and the model's text's hash (_init_fate)."""
        t, proj = self.targets[rel], self.run.proj
        s = self.sum(t)
        if rel not in self.current:
            return "new", s
        cur, rec = self.current[rel], self.recorded(rel)
        if cur == s:
            return "same", s
        if rec and cur == rec:
            return "update", s
        if t.addenda and not any(os.path.isfile(in_project(proj, os.path.dirname(rel)) / (a + ".addendum.md")) for a in t.addenda.split()):
            return "keptmig", s
        return "kept", s

    def write(self, rel: str, t: _Target) -> None:
        """REL from T (its target), kept as fate() says (_init_purpose)."""
        run, w = self.run, self.run.writer
        mig = ".asb/migrate/" + os.path.basename(rel)
        w.nolink(rel)
        fate, s = self.fate(rel)
        if fate == "new":
            w.put(rel, self.text(t))
            core.msg("wrote " + rel)
        elif fate == "update":
            w.put(rel, self.text(t))
            w.wrote = True
            core.msg("updated %s from model '%s'" % (rel, run.model))
        elif fate == "keptmig":
            w.put(mig, self.text(t))
            self.migrate.append((rel, t.addenda))
            core.msg("kept %s: changed since --init wrote it, and model '%s' has another text (to receive it, move your part into an addendum: below)" % (rel, run.model))
            return
        elif fate == "kept":
            core.msg("kept %s: changed since --init wrote it, and model '%s' has another text (remove the file and run --init again for the model's)" % (rel, run.model))
            return
        if t.addenda:
            w.nolink(mig)
            # a migration copy's removal is unchecked, as the engine's `rm -f` was: one that
            # cannot be removed is left, and the run goes on
            with contextlib.suppress(OSError):
                w.rm(mig)
        w.nolink(".asb/init.sums")
        # its record replaced where it is, else appended: a record that did not change
        # leaves the file's text as it was, and put() then writes nothing (#389)
        w.put(".asb/init.sums", sums_put(self.sums_lines(), rel, s))

    def sums_lines(self) -> list[str] | None:
        try:
            return core.read_lines(self.run.proj / ".asb/init.sums")
        except FileNotFoundError:
            return None

    def gone(self, f: RmFile) -> bool:
        """Does unwrite() remove the file F (an RmFile)? One --init wrote and nobody
        changed since: its record in .asb/init.sums, or the model's text now (_init_gone)."""
        if f.rel not in self.current or os.path.islink(in_project(self.run.proj, f.rel)):
            return False
        cur = self.current[f.rel]
        return cur == self.recorded(f.rel) or cur == self.sum(_Target(f.src, f.inst, f.n, f.handle))

    def unwrite(self, f: RmFile) -> None:
        """A file of an instance a re-run's count removes (an RmFile), kept as a purpose
        file is: one --init wrote and nobody changed since is removed with its record, and
        a purpose file's migration copy; one changed since is kept, and said
        (_init_unpurpose)."""
        w, proj = self.run.writer, self.run.proj
        w.nolink(f.rel)
        if f.rel not in self.current:
            return
        # the model's text rendered first, as the engine's sed did, whatever the record says
        s = self.sum(_Target(f.src, f.inst, f.n, f.handle))
        cur, rec = self.current[f.rel], self.recorded(f.rel)
        if cur != s and cur != rec:
            core.msg("kept %s: changed since --init wrote it, and %s is removed, so no role reads it now -- yours to remove (an instance added again later has it kept, as a changed purpose file is)" % (f.rel, f.inst))
            return
        w.rm(f.rel)
        w.wrote = True
        core.msg("removed " + f.rel)
        if f.addenda:
            mig = ".asb/migrate/" + os.path.basename(f.rel)
            w.nolink(mig)
            if os.path.lexists(in_project(proj, mig)):
                with contextlib.suppress(OSError):  # unchecked, as above
                    w.rm(mig)
        lns = self.sums_lines()
        if lns is None:
            return
        w.nolink(".asb/init.sums")
        w.put(".asb/init.sums", sums_drop(lns, f.rel))

    def offer(self) -> None:
        """The migration offer (#353): the steps, once, for every purpose file kept."""
        if not self.migrate:
            return
        run = self.run
        core.msg("--init: to keep receiving model '%s''s text for a purpose file you changed, move this project's part of it into an addendum, which --init never writes: a role reads it after the purpose file, and it wins where they differ." % run.model)
        for rel, names in self.migrate:
            rn, _, inst = names.partition(" ")
            inst = inst.strip()
            mlist = "%s/%s.addendum.md" % (os.path.dirname(rel), rn)
            if inst:
                mlist += " (every %s) or %s/%s.addendum.md (this one)" % (rn, os.path.dirname(rel), inst)
            core.say("  %s: the model's current text is in .asb/migrate/%s; the addendum: %s\n" % (rel, os.path.basename(rel), mlist))
        core.say("  1. write in the addendum what this project adds or changes -- not a copy of the model's text; diff -u .asb/migrate/NAME.md .asb/roles/NAME.md shows where your file differs, the model's own changes included, so this is a step for you or an agent, not a patch\n")
        core.say("  2. remove the purpose file and run this --init again: it takes the model's text\n")
        core.say("  3. %s --trust: the review shows the addendum, new, and the purpose file's change\n" % run.invoked)


def sums_put(lns: list[str] | None, rel: str, s: str) -> str:
    """.asb/init.sums's text with REL's record S replaced where it is, else appended (the
    engine's awk; LNS None: no file yet)."""
    out, done = [], False
    for line in lns or ():
        f = T.awk_fields(line)
        if len(f) >= 2 and f[1] == rel:
            if not done:
                out.append("%s  %s" % (s, rel))
            done = True
            continue
        out.append(line)
    if not done:
        out.append("%s  %s" % (s, rel))
    return "".join(x + "\n" for x in out)


def sums_drop(lns: list[str], rel: str) -> str:
    """.asb/init.sums's text without REL's records (the engine's `awk '$2 != p'`)."""
    return "".join(x + "\n" for x in lns if (T.awk_fields(x) + ["", ""])[1] != rel)
