"""The writes, in the engine's order, once every check has passed: --no-env's moves of the
Implementers' environments (T78) and a re-added instance's old clone moved to a backup
first (a move that fails leaves everything as it was); then
the file (renames, the removals, the new sections, the environment's lines); the
files beside it (purpose files, removed ones); the clones and their environments; the
declared paths, the inboxes, the scripts and tests; the coord index; .asb/.gitignore;
then what the environment needs said, and the base recorded (T57: an edit of the one
document since T83(c)) and the review. The record of the models (.asb/init.models, T81)
right after the one write of .agent-sandbox. Every write goes through run.writer (no
link followed)."""

from __future__ import annotations

import dataclasses
import difflib
import functools
import os
import pathlib
import re
import time
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, files, syntax, text as T
from ..core.document import Document, Kind, Line, Section
from ..core.external import conda, git
from . import envs, legacy, noenv, rerun
from .record import PATH as RECORD, name_of
from .render import EnvDirs
from .writer import in_project

if TYPE_CHECKING:
    from . import Clock, Run
    from .writer import Writer


@dataclasses.dataclass(eq=False)
class Left:
    """What the writes leave to the user, for the report: the instances with nothing
    cloned for them, the environment not built yet; the setup role a shared environment
    leaves over ("": none); whether the review of the base lines added ran (T57)."""

    nbuilt: list[str] = dataclasses.field(default_factory=list)
    setup_left: str = ""
    cbrev: bool = False
    # .agent-sandbox as the writes left it: the run's composed document (T83), its base
    # lines included (T83(c)), read by no reader again
    doc: Document = dataclasses.field(default_factory=Document.new)


def write(run: Run, clock: Clock = time.gmtime) -> Left:
    """The writes, in order (above); what they leave to the user."""
    w, p, proj, left = run.writer, run.plan, run.proj, Left()
    c = run.composed
    # the one write's guard first, before anything is moved or said: a refused run has
    # written nothing (a stale clone's backup included) and said no edit as made
    if c.writes:
        _guard(run.df, run.dftext)
    # --no-env's removal (T78): each Implementer's environment directory, out of the way
    moved = noenv.move(w, proj, list(c.moves), lambda inst: _backup_dir(w, proj, inst, clock, "environment"))
    # an instance new to the file over anything of an old clone: backed up, every time
    try:
        for inst, words in p.clones:
            tpath, gdir, _ = syntax.clone_words(words)
            if inst in run.existing.readd and any(os.path.lexists(in_project(proj, x.rstrip("/"))) for x in (tpath, gdir)):
                _stale_clone(run, inst, tpath, gdir, clock)
    except BaseException:
        # any failure here puts back --no-env's moves, so the run changes nothing (T78's
        # ruling 5, T87): a refusal, or an OSError for the one handler (_backup_dir's, T85)
        noenv.put_back(w, proj, moved)
        raise
    for say in c.said:
        say()
    if run.unenv is not None:
        noenv.said_moved(moved, run.unenv.name)
    if c.writes:
        try:
            w.dotfile(c.doc.text())
        except (OSError, Refused):
            # the one write failed: the moves made for it are put back (ruling 5, P1's on
            # R1's N1): the file still names the environments, where they are again
            if moved:
                core.msg("--init: .agent-sandbox could not be written: the environments moved for it are put back")
                noenv.put_back(w, proj, moved)
            raise
        # the record of the models with the write that drops the marks (T68's Q-a: filled,
        # then the marks dropped): a run that fails after this write keeps the models known
        _record(w, proj, run.record_after.text(), run.untold)
        if c.layout:
            core.msg("--init: .agent-sandbox rewritten in --init's layout -- items indented, a blank line between sections, one kind of line end -- with no item changed (%d line%s differ in layout only); %s --trust shows the whole file changed, once" % (
                c.layout, "" if c.layout == 1 else "s", run.invoked))
        if c.marks:
            core.msg("--init: removed %d '# ---- written/added by asb --init MODEL ----' line%s from .agent-sandbox; the models they named are in %s" % (
                c.marks, "" if c.marks == 1 else "s", RECORD))
    w.mkdir(".asb/roles")
    pur = run.purpose
    pur.collect()
    for rel in pur.order1:
        pur.write(rel, pur.targets[rel])
    pur.offer()
    for f in p.rmfiles:
        pur.unwrite(f)
    for inst, words in p.clones:
        _clone(run, inst, words, left)
    _make_declared(w, proj, run.decls, [f for _, f in p.inboxes])
    # the model's scripts (bin/, #274), executable, and the project's tests (#301): kept as
    # the purpose files are
    for rel in pur.order2:
        pur.write(rel, pur.targets[rel])
        f = in_project(proj, rel)
        if rel.startswith(".asb/bin/") and not os.path.islink(f) and os.path.isfile(f) and not os.access(f, os.X_OK):
            w.chmod(rel, 0o755)
    # the file as the run left it, its document, for every reader after the writes (T83:
    # no re-read; the base lines are in it, T83(c))
    left.doc = doc = c.doc
    _index(run, doc)
    _removed(run, doc)
    if files.absent(run.proj / ".asb/.gitignore"):
        w.put(".asb/.gitignore", "*\n")
        core.msg("wrote .asb/.gitignore (.asb/ is never committed)")
    _shared(run, left, doc)
    e = run.env
    if e is not None and e.prefix and not os.path.isdir(e.prefix + "/conda-meta"):
        a = "empty"
        if e.prefix.startswith(str(proj / ".asb") + "/"):
            w.nolink(str(pathlib.PurePath(e.prefix).relative_to(proj)))
        if not os.path.isdir(e.prefix):
            w.makedirs(e.prefix)
            a = "created empty"
        core.msg("--init: environment %s is not built yet (%s at %s%s): %s --role %s claude builds it" % (
            e.given.name, a, e.prefix, ", under agent-sandbox's conda root" if e.conda.mode == "sandbox" else "", run.invoked, run.tpl.setup))
    _base(run, left, c)
    return left


def dotfile_changes(run: Run) -> bool:
    """Does this run write .agent-sandbox (compose: a change in its meaning)? The record of
    the models is written at such a run only (T81: one that changes nothing writes none),
    and checks._change asks it of a running role's bind."""
    return run.composed.writes


@dataclasses.dataclass(frozen=True)
class Composed:
    """The run's edits of .agent-sandbox, composed before anything is written (T83, A.4):
    DOC, the file as the run leaves it; WRITES, whether that changes the file's meaning
    (a run that changes nothing writes nothing, #389); SAID, what the edits say, in order,
    when the writes run; MARKS, the mark lines dropped; LAYOUT, the lines of the file as
    read that differ in layout only from --init's (Document.text), said at the write that
    converts it."""

    doc: Document
    writes: bool
    said: tuple[Callable[[], None], ...]
    marks: int
    layout: int
    # the base lines (T57), edits of the document since T83(c): what _base says of each
    # head, in order, and whether one was added (the review then runs)
    based: tuple[str, ...] = ()
    base_added: bool = False
    # --no-env's removal of an environment (T78): the Implementers' environment
    # directories it moves, before the write
    moves: tuple[noenv.Move, ...] = ()


def _sections_of(text: str, owner: str) -> list[Section]:
    """The sections of a rendered TEXT, each with its @owner line (T69): the comment lines
    above its first header its lead."""
    d = Document.parse(text)
    secs = [s.owned(owner) for s in d.sections[1:]]
    pre = [x for x in d.sections[0].body if isinstance(x, Line)]
    if pre and secs:
        assert all(x.kind is Kind.COMMENT for x in pre), "rendered text has an item before its first header"
        secs[0] = dataclasses.replace(secs[0], lead=tuple(pre) + secs[0].lead)
    return secs


def _without_marks(doc: Document) -> tuple[Document, int]:
    """DOC without its mark lines (syntax.MARK's form, a CR allowed): T68's Q-a, once the
    record has their models (legacy.fill). (DOC, how many)."""
    n, out = 0, []
    for s in doc.sections:
        marks = [x for x in s.lead + s.body if isinstance(x, Line) and x.kind is Kind.COMMENT and syntax.mark_model(x.text) is not None]
        n += len(marks)
        out.append(s.without_lines(marks) if marks else s)
    return Document(out, doc.crlf), n


def _layout_lines(text: str) -> int:
    """How many lines of TEXT, as read, differ from --init's layout of it (Document.text)."""
    canon = Document.parse(text).text()
    if canon == text:
        return 0
    sm = difflib.SequenceMatcher(None, text.split("\n"), canon.split("\n"), autojunk=False)
    return sum(i2 - i1 for op, i1, i2, _, _ in sm.get_opcodes() if op != "equal")


def compose(run: Run) -> Composed:
    """The run's edits of .agent-sandbox, as one document (T83, A.4; P1's ruling 466):
    - the --env-dir rename of the instances' items (Section.changing, T83(b));
    - the sections a lowered count removes (Drop.remove, by name);
    - with --no-env, the environment the file holds removed (noenv.edit, T78), and the
      Implementers' environment directories it moves (Composed.moves);
    - --no-env's record removed where the project now has an environment, as --no-env
      wrote it; added with --no-env;
    - the new sections, each with its @owner line (a new file: the template's preamble
      first);
    - the environment's lines the file's existing sections lack (EnvLines, T83(b)), and
      the base beside the prefix (_based, T83(c));
    - the mark lines dropped (the record has their models).
    It writes nothing: writes.write says SAID and writes DOC once, where WRITES."""
    p, said = run.plan, []
    text = run.dftext
    doc = Document.parse("".join(x + "\n" for x in run.tpl.pre)) if text is None else Document.parse(text)
    if run.dirs.renamed:
        doc = _renamed(doc, run.dirs)
        names = " ".join(sorted(run.dirs.renamed, key=_dash_key))
        said.append(lambda: core.msg("--init: renamed in .agent-sandbox the environment's directory of %s to %s (--env-dir; none was built at the old name)" % (names, run.dirs.envdir)))
    doc, gone, yours = run.drop.remove(doc)
    if gone:
        said.append(lambda: core.msg("removed from .agent-sandbox: " + " ".join(gone)))
    for hd, mine in yours:
        # the user's lines that went with a removed section, said so they can be put back
        said.append(functools.partial(_said_yours, hd, mine))
    moves: list[noenv.Move] = []
    if (u := run.unenv) is not None:
        doc, say, yours, moves = noenv.edit(doc, u, run.model, run.tpl_path, run.mpats, run.home, run.proj, run.dirs, rerun.Drop(run, u.prefix))
        said.append(say)
        said += [functools.partial(_said_yours, hd, mine) for hd, mine in yours]
    elif run.h.no_env and (theirs := noenv.theirs(doc, run.mpats)):
        said.append(functools.partial(noenv.said_theirs, theirs))  # the user's own sections naming an environment, none to remove (Q4)
    had_record = envs.has_no_env_record(run.doc)
    if run.env is not None and had_record:
        doc, ok = _unrecorded(doc)
        said.append(lambda: core.msg(
            "--init: removed from .agent-sandbox the record that this project has no environment ([conda] prefix = -, --no-env)" if ok
            else "--init: .agent-sandbox has --no-env's record, [conda] prefix = -, changed by hand: left as it is; remove it yourself, as this project now has an environment"))
    record = run.h.no_env and not had_record
    new = _sections_of(p.new, name_of(run.model, run.here)) if p.new else []
    if new:
        doc = doc.adding(*new)
    if text is None:
        said.append(lambda: core.msg("wrote .agent-sandbox from model '%s' (%s)" % (run.model, " ".join(x[1] for x in p.insts))))
    elif new:
        said.append(lambda: core.msg("added to .agent-sandbox: " + " ".join(s.header.edged.split("]", 1)[0] + "]" for s in new if s.header is not None)))
    elif record:
        said.append(lambda: core.msg(".agent-sandbox already has every section for these roles"))  # the record follows, said below
    else:
        said.append(lambda: core.msg(".agent-sandbox already has every section for these roles; nothing added to it"))
    if record:
        doc = doc.adding(Document.parse(envs.NO_ENV_RECORD).sections[1])
        said.append(lambda: core.msg("--init: recorded in .agent-sandbox that this project has no environment ([conda] prefix = -, --no-env): a later --init without --env keeps it so; --init --env NAME gives it one"))
    doc, lines = run.envlines.edit(doc)
    if lines:
        said.append(functools.partial(_said_env_lines, run.env, lines))
    if run.env is not None and (stale := legacy.stale_env_lines(doc)):
        said.append(functools.partial(_said_stale, stale))
    doc, based, base_added = _based(run.env, run.plan.chk, doc)
    doc, marks = _without_marks(doc)
    before = _without_marks(run.doc)[0] if text is not None else None
    writes = before is None or doc.text() != before.text()
    return Composed(doc, writes, tuple(said), marks if writes else 0, _layout_lines(run.dftext) if writes and run.dftext is not None else 0,
                    tuple(based), base_added, tuple(moves))


def _renamed(doc: Document, dirs: EnvDirs) -> Document:
    """DOC with the --env-dir rename of the instances' items (EnvDirs.rename_line: an item
    naming a renamed instance's environment directory, in its value or its comment), each
    an edit of its section (Section.changing, T83(b)); a comment line is left as it is."""
    out = []
    for s in doc.sections:
        for x in list(s.items()):  # each still in S after another's change (an edit keeps the rest)
            y = dirs.rename_line(x.edged)
            if y != x.edged:
                s = s.changing(x, y)
        out.append(s)
    return Document(out, doc.crlf)


def _said_env_lines(e: envs.Resolved | None, lines: list[tuple[str, str]]) -> None:
    """The environment's lines EnvLines added to the file's sections, said."""
    assert e is not None  # EnvLines keeps none without an environment
    n = len(lines)
    core.msg("--init: added to .agent-sandbox, for %s %s%s, the environment's line%s its sections lacked:" % (
        "--shared-env" if e.given.shared else "--env", e.given.name, " (%s)" % e.prefix if e.prefix else "", "" if n == 1 else "s"))
    core.say("".join("    %s %s\n" % (hd, x) for hd, x in lines))


def _said_stale(stale: list[tuple[int, str]]) -> None:
    """The environment's lines an older --init wrote commented out, named (Q-b): stale
    now, the file's own; nothing written on their account."""
    core.msg("--init: .agent-sandbox has the environment's lines an older --init wrote commented out without an environment: stale now that it has an environment; yours to remove:")
    core.say("".join("    line %d: %s\n" % (no, x) for no, x in stale))


def _based(e: envs.Resolved | None, chk: list[tuple[str, str]], doc: Document) -> tuple[Document, list[str], bool]:
    """DOC with the base recorded (T57) beside the environment's prefix in each of the
    model's [conda...] sections the file had already (_base_heads), as an edit of the
    document (T83(c): the engine's `apply` query is gone): `base = X` right after the last
    `prefix` item of the sections of that name, where they have a prefix and no base line.
    (DOC, what is said of each head -- added, or already there -- and whether one was
    added.) None of it where no base is recorded (E: the environment resolved; CHK: the
    file's existing sections, the plan's)."""
    if e is None or not e.recorded_base:
        return doc, [], False
    rec, said, added = e.recorded_base, [], False
    for hd in _base_heads(chk, rec):
        has, prefix, value = _conda_section(doc, hd)
        if not (has and prefix):
            continue
        if value is not None:
            if value == rec:
                said.append("already in %s: base = %s" % (hd, rec))
            continue
        # after the last prefix item of the sections of that name, as --apply's beside
        # placed it (_ap_beside, gone with the query)
        secs = [s for s in doc.sections if s.header is not None and "[%s]" % s.name == hd]
        sec, item = next((s, x) for s in reversed(secs) for x in reversed(list(s.items())) if x.key == "prefix")
        doc = doc.replacing(sec, sec.adding("base = " + rec, after=item))
        said.append("added to %s: base = %s" % (hd, rec))
        added = True
    return doc, said, added


def _said_yours(hd: str, mine: list[str]) -> None:
    """The lines a removed section HD held that the model does not render (MINE), said:
    the user's, gone with it, to put back where they still mean something (T83, 468)."""
    core.msg("--init: with %s went the line%s --init did not write there, yours: %s" % (hd, "" if len(mine) == 1 else "s", " | ".join(mine)))


def _unrecorded(doc: Document) -> tuple[Document, bool]:
    """DOC without --no-env's record (T77), where this run gives the project an environment:
    its [conda] section, `prefix = -` alone, with its comment as its lead, each as --no-env
    wrote it; (DOC, whether it was there so). The environment's own lines are written as a
    first --init writes them."""
    want = Document.parse(envs.NO_ENV_RECORD).sections[1]
    for s in doc.sections:
        if (s.name == "conda" and [x.edged for x in s.lead] == [x.edged for x in want.lead]
                and [x.edged for x in s.body if isinstance(x, Line)] == [x.edged for x in want.body if isinstance(x, Line)]):
            return doc.without(s), True
    return doc, False


def _guard(df: pathlib.Path, read: str | None) -> None:
    """The one write's guard (T83, P1's ruling 466): .agent-sandbox (DF) is still what the
    run read (READ, Run._read; None: no file), compared byte for byte through the one
    checked open; else refused (2), nothing written. A link, a file that is no regular file
    or one that cannot be read refuses too. THE WINDOW LEFT: an edit made between this
    compare, the first thing writes.write does, and the write's open
    (write_checked) -- a stale clone's move and the edits' messages come
    between -- is lost to the write, as T69's
    _as_trust_owner_drop names its own; one made after the write makes a file the review
    then shows."""
    try:
        now: str | None = files.read_regular(df)
    except FileNotFoundError:
        now = None
    except (files.NotRegular, OSError):
        now = "\0"  # no text a file read holds: refused below
    if now != read:
        raise Refused(2, "--init: .agent-sandbox changed while --init ran (by you, by an agent, or by a pull), so nothing was written: run --init again")


def _record(w: Writer, proj: pathlib.Path, text: str, untold: list[str]) -> None:
    """The record of the models --init has run here (.asb/init.models, T81), its TEXT
    written with the one write of .agent-sandbox, right after it, when it changes (T83: the
    write drops the marks, so the record holds their models first): this model's line,
    and until A.4 each model the marks name (legacy.fill); one whose patterns nothing tells
    (UNTOLD) is said."""
    p = in_project(proj, RECORD)
    if os.path.isfile(p) and core.read_text(p) == text:
        return
    new = not os.path.lexists(p)
    w.put(RECORD, text)
    if new:
        core.msg("wrote %s (the models --init has run in this project, for the refusal of two with one role pattern)" % RECORD)
    for name in untold:
        core.msg("--init: recorded model '%s' in %s with no role patterns: its template is not found and its sections have no role suffix" % (name, RECORD))


def _make_declared(w: Writer, proj: pathlib.Path, decls: list[str], inboxes: list[str]) -> None:
    """Every path the written file declares under .asb/ (DECLS), and every role's inbox,
    made where it is missing."""
    # every path the written file declares under .asb/ must exist: a missing read-only or
    # read-write path is skipped at launch; the keys checked up front, never the file again
    for k in decls:
        if k.endswith("/"):
            w.mkdir(k)
        elif files.absent(in_project(proj, k)):
            w.put(k, "")
    # a role's inbox (#274): an empty file for its watcher to wait on, never a declaration
    for f in inboxes:
        if files.absent(in_project(proj, f)):
            w.put(f, "")


def _dash_key(en: str) -> tuple[int, str]:
    """`sort -t- -k2 -n`'s order of an instance's name: by its number, then its name."""
    m = re.match(r"-?[0-9]+", en.partition("-")[2])
    return (int(m[0]) if m else 0, en)


def _stale_clone(run: Run, inst: str, tree: str, gdir: str, clock: Clock) -> None:
    """A clone left by an instance removed earlier, where a count adds it again: moved out
    of the way, whatever is in it, for a fresh clone -- first, so a move that fails leaves
    everything as it was and the next run tries again. Its Implementer had it read-write,
    so nothing of it is read: what is there of the tree and of the history (both, or either
    alone) is moved to a backup of its own under .asb/backup/ (never one there already),
    the entry itself, a link's target never followed. The tree's .git, a path --init made,
    is written anew to point at the moved history when it is a regular file; else left,
    and said (_init_stale_clone)."""
    w, proj = run.writer, run.proj
    tp, gd = tree.rstrip("/"), gdir.rstrip("/")
    w.nolink(str(pathlib.PurePath(tp).parent))
    w.nolink(str(pathlib.PurePath(gd).parent))
    b = _backup_dir(w, proj, inst, clock)
    # each move a rename; one that fails puts back what was moved and refuses in its own
    # words, the error's text in them (T85: no mv: line), from the OSError
    moved_tree = os.path.lexists(in_project(proj, tp))
    if moved_tree:
        try:
            os.rename(in_project(proj, tp), proj / b / "tree")
        except OSError as e:
            files.rmdir_quiet(str(proj / b))
            raise Refused(1, "--init: moving %s's old clone %s to %s/tree failed (%s); nothing was written (.agent-sandbox unchanged): make it movable and run --init again" % (
                inst, tp, b, e.strerror or e)) from e
    moved_git = os.path.lexists(in_project(proj, gd))
    if moved_git:
        try:
            os.rename(in_project(proj, gd), proj / b / "git")
        except OSError as e:
            # put the tree back where it was: the run changes nothing
            if moved_tree:
                try:
                    os.rename(proj / b / "tree", in_project(proj, tp))
                except OSError as e2:
                    raise Refused(1, "--init: moving %s's old history %s to %s/git failed (%s), and its tree could not be put back (%s): it is in %s/tree; nothing else was written (.agent-sandbox unchanged)" % (
                        inst, gd, b, e.strerror or e, e2.strerror or e2, b)) from e2
            files.rmdir_quiet(str(proj / b))
            raise Refused(1, "--init: moving %s's old history %s to %s/git failed (%s); nothing was written (.agent-sandbox unchanged): make it movable and run --init again" % (
                inst, gd, b, e.strerror or e)) from e
    w.changed = True  # the old clone moved: it stays where it went, whatever follows
    _say_moved(w, proj, inst, b, gd, moved_tree, moved_git)


def _backup_dir(w: Writer, proj: pathlib.Path, inst: str, clock: Clock, what: str = "old clone") -> str:
    """A new backup directory for INST's WHAT (an old clone, or --no-env's environment),
    .asb/backup/INST-TIME[-N], made; its path in the project. Refused (1) when its 99 names
    are taken, in words naming WHAT; any other failure (not writable, no space) raises its
    OSError, to the one handler (T85)."""
    w.nolink(".asb/backup/")
    os.makedirs(proj / ".asb/backup", exist_ok=True)
    ts = time.strftime("%Y%m%dT%H%M%SZ", clock())
    b, s = ".asb/backup/%s-%s" % (inst, ts), 1
    while True:
        try:
            os.mkdir(proj / b)
            break
        except FileExistsError:
            w.nolink(".asb/backup/")
            s += 1
            if s >= 100:
                raise Refused(1, "--init: no backup directory could be made for %s's %s under .asb/backup/ (%s and 98 more names taken); nothing was written -- make room there and run --init again" % (inst, what, b))
            b = ".asb/backup/%s-%s-%d" % (inst, ts, s)
    return b


def _say_moved(w: Writer, proj: pathlib.Path, inst: str, b: str, gd: str, moved_tree: bool, moved_git: bool) -> None:
    """What was moved to the backup B, said: the tree, the history, or what a role left at
    their places; the tree's .git written anew to point at the moved history (GD: where
    it was) when it is a file --init wrote."""
    note = ""
    bt, bg = str(proj / b / "tree"), str(proj / b / "git")

    def said(path: str, name: str, plain: str) -> tuple[str, bool]:
        """What was moved to PATH, said as it is: a plain tree or history, or what a role
        left there; and whether it is a directory of its own."""
        if os.path.islink(path) or (os.path.exists(path) and not os.path.isdir(path)):
            return "%s, where %s was, %s" % (name, plain, files.kind(path)), False
        return "%s/ %s" % (name, plain), os.path.isdir(path)

    parts: list[str]
    parts, istree, isgit = [], False, False
    if moved_tree:
        x, istree = said(bt, "tree", "its working tree")
        parts.append(x)
    if moved_git:
        x, isgit = said(bg, "git", "its history")
        parts.append(x)
    what = ", ".join(parts)
    if moved_tree and not moved_git:
        what += " (its history was gone)"
    if not moved_tree:
        what += " (its working tree was gone)"
    # the tree's .git, only in a tree that is a directory of its own (never through a link)
    dotgit = bt + "/.git"
    if istree and os.path.isfile(dotgit) and not os.path.islink(dotgit):
        w.put(b + "/tree/.git", "gitdir: %s\n" % bg)
        note = "; tree/.git points at git/" if isgit else "; tree/.git rewritten not to point at %s, the fresh clone's history" % gd
    elif istree and os.path.lexists(dotgit):
        note = "; tree/.git is %s, not a file --init wrote, and is left as it is" % files.kind(dotgit)
    core.msg("--init: %s is added again: the clone it had before it was removed is moved to %s/ -- %s%s. It may hold %s's work, and what becomes of it is yours (its git config and hooks were writable by the role: read them before you run git there); %s gets a fresh clone" % (
        inst, b, what, note, inst, inst))


def _clone(run: Run, inst: str, words: str, left: Left) -> None:
    """INST's clone of the project (a shared clone, its history apart, on its branch) and
    its environment, cloned from --env's at its prefix (none built yet: in LEFT)."""
    w, proj, e = run.writer, run.proj, run.env
    _clone_tree(w, proj, inst, words, run.environ)
    prefix = dict(run.plan.prefixes).get(inst, "")
    # checked only where an environment is cloned (--env, not --shared-env)
    if e is not None and prefix and not e.given.shared:
        w.nolink(prefix)
    if not (e is not None and prefix and not os.path.exists(in_project(proj, prefix))):
        return
    env = e.given.name
    if e.prefix and not os.path.isdir(e.prefix + "/conda-meta"):
        core.msg("--init: no environment for %s yet: %s is not built, so there is nothing to clone into %s; once %s --role %s claude has built it, run --init again and it clones it" % (
            inst, env, prefix, run.invoked, run.tpl.setup))
        left.nbuilt.append(inst)
        return
    if os.path.islink(in_project(proj, prefix)):
        return
    if run.engine.ask("prefix", str(in_project(proj, prefix)), "--init: %s's environment" % inst)[0] != 0:
        raise Refused(1)
    core.msg("cloning conda env '%s' into %s (for %s)" % (env, prefix, inst))
    sandbox: tuple[str, str] | None
    if e.conda.mode == "sandbox":
        # by its prefix: a name is this project's under the root
        src, sandbox = e.prefix or env, (e.conda.croot, e.conda.mmbin)
        if not e.prefix and "/" not in env:
            src = e.conda.sbprefix
        why = " (conda base = sandbox, %s)" % e.conda.mode_src
    else:
        # by the file's prefix when the run took it from there: its name may be read under
        # the sandbox base, and conda resolves a name under its own (#427)
        src, sandbox, why = e.given.file_prefix or env, None, ""
    w.changed = True  # a clone that fails may leave part of it
    if not conda.clone(src, str(in_project(proj, prefix)), run.environ, sandbox):
        raise Refused(1, "--init: '%s create --clone %s -p %s' failed%s" % (conda.tool(sandbox), src, prefix, why))


def _clone_tree(w: Writer, proj: pathlib.Path, inst: str, words: str, environ: Mapping[str, str]) -> None:
    """INST's clone of the project, by its `#@ clone = TREE GITDIR BRANCH` WORDS, where it
    has none yet: a shared clone, its history apart, on its branch, with your git identity
    in its own config."""
    tpath, gdir, br = syntax.clone_words(words)
    tp, gd = tpath.rstrip("/"), gdir.rstrip("/")
    w.nolink(tp + "/.git")
    w.nolink(gd + "/")
    if not os.path.lexists(in_project(proj, tp) / ".git"):
        w.makedirs(str(in_project(proj, str(pathlib.PurePath(gd).parent))))
        w.changed = True  # a clone that fails may leave part of it
        if not git.clone_shared(str(proj), str(in_project(proj, tp)), str(in_project(proj, gd)), br, environ):
            raise Refused(1, "--init: the clone for %s (%s) failed" % (inst, tp))
        # your git identity, into the clone's own config: inside, ~/.gitconfig is not there
        for k in ("user.name", "user.email"):
            if v := git.config_get(str(proj), k, environ):
                git.config_set(str(in_project(proj, tp)), k, v, environ)
        core.msg("cloned for %s: %s on branch %s, its history in %s" % (inst, tp, br, gd))


def _connect_rw(doc: Document, inst: str) -> list[str]:
    """The `.asb/... = read-write` keys of DOC's [connect:INST] sections, in order."""
    return [x.key for s in doc.sections if s.name == "connect:" + inst
            for x in s.items() if x.key.startswith(".asb/") and x.value == "read-write"]


def _index(run: Run, doc: Document) -> None:
    """The coord index: a row per instance, added for the ones it does not list yet; a
    model without one has none. DOC: the file as written."""
    w, p = run.writer, run.plan
    idx, model = run.proj / ".asb/coord/COORDINATION.md", run.mroot / "coord/COORDINATION.md"
    model_idx = os.path.isfile(model)
    have = None  # the index's rows: none, for no index or an empty one
    if os.path.isfile(idx) and os.path.getsize(idx) > 0:
        have = core.read_lines(idx)
    if not (model_idx or have is not None):
        return
    rows = ""
    for inst, h, rn, _n in p.insts:
        if rn == run.tpl.setup or any(x.startswith("| %s |" % h) for x in have or ()):
            continue
        rw = _connect_rw(doc, inst)
        coordf = next((x for x in rw if x.startswith(".asb/coord/")), "")
        dirs = ", ".join(x for x in rw if x != coordf)
        # a role's message store is a directory; the index names the file in it
        if coordf.endswith("/"):
            coordf += "messages.md"
        rows += "| %s | %s | %s | %s |\n" % (h, inst, coordf or "-", dirs or "-")
    if have is None:
        a = run.render.file(core.read_text(model)).rstrip("\n")
        w.put(".asb/coord/COORDINATION.md", a.replace("{instances}", rows.removesuffix("\n")) + "\n")
        core.msg("wrote .asb/coord/COORDINATION.md")
    elif rows:
        w.nolink(".asb/coord/COORDINATION.md")
        # read again after the link check: never a planted link's target's text
        w.put(".asb/coord/COORDINATION.md", core.read_text(idx) + rows)


def _removed(run: Run, doc: Document) -> None:
    """The removed instances: their rows out of the index, and what is left of them said
    -- the clones and the data, which --init never removes, but a path another item of
    DOC, the file as written, still declares."""
    w, proj, p = run.writer, run.proj, run.plan
    if not p.rminsts:
        return
    idx = run.proj / ".asb/coord/COORDINATION.md"
    if os.path.isfile(idx) and os.path.getsize(idx) > 0:
        w.nolink(".asb/coord/COORDINATION.md")
        a = core.read_text(idx)
        drop = tuple("| %s | %s |" % (h, inst) for inst, h, rn, n in p.rminsts)
        v = "".join(x + "\n" for x in core.lines(a) if not x.startswith(drop))
        if v != a:
            w.put(".asb/coord/COORDINATION.md", v)
            core.msg("removed from .asb/coord/COORDINATION.md: " + " ".join(x[1] for x in p.rminsts))
    keys = {x.key for _, x in doc.items()}
    # what is left, but a path another role still declares
    left = "".join(" " + f for f in p.rmleft if os.path.lexists(in_project(proj, f)) and f not in keys)
    core.msg("--init: removed %s%s" % (", ".join(x[0] for x in p.rminsts),
                                       "; left as they are, theirs and never removed by --init:" + left if left else ""))


def _shared(run: Run, left: Left, doc: Document) -> None:
    """An environment another project owns: said; the model's setup role a file from an
    earlier --init has (DOC: the file as written, its sections by their role suffix), left
    to the user (in LEFT); the editable installs' sources declared."""
    e = run.env
    if not (e is not None and e.given.shared and e.prefix):
        return
    core.msg("--init: %s is another project's environment (%s): activated read-only, never cloned or built here; the roles that install get a layer of their own over it" % (e.given.name, e.prefix))
    traw = core.read_lines(run.tpl_path)
    osetup = next((m.group(1) for m in (re.match(r"^#@own #@%s*setup%s*=%s*([^%s]*)" % (T.S, T.S, T.S, T.SPACE), x) for x in traw) if m), "")
    if osetup:
        osecs = " ".join("[%s]" % s.name for s in doc.sections if s.header is not None and ":" in s.name and s.glob == osetup)
        if osecs:
            purpose = " and its purpose file .asb/roles/%s.md" % osetup if os.path.exists(run.proj / (".asb/roles/%s.md" % osetup)) else ""
            core.msg("--init: .agent-sandbox has the setup role %s: a shared environment, built by the project that owns it, needs no setup role here. --init leaves it; to remove it, delete its sections from .agent-sandbox (%s)%s, then %s --trust; %s --role %s --delete claude removes its stores, if it was ever launched" % (
                osetup, osecs, purpose, run.invoked, run.invoked, osetup))
            left.setup_left = osetup
    if run.render.editable:
        core.msg("--init: it imports from %s (editable installs), declared read-only where the model asks for {editable}" % ", ".join(run.tilde(e) for e in run.render.editable))


def _conda_section(doc: Document, hd: str) -> tuple[bool, bool, str | None]:
    """(HAS, PREFIX, BASE) of DOC's section HD (`[NAME]`): there, with a `prefix` item, and
    its last `base` item's value (None: none, or empty)."""
    secs = [s for s in doc.sections if s.header is not None and "[%s]" % s.name == hd]
    items = [x for s in secs for x in s.items()]
    bases = [x.value for x in items if x.key == "base"]
    return bool(secs), any(x.key == "prefix" for x in items), (bases[-1] if bases else "") or None


def _base(run: Run, left: Left, c: Composed) -> None:
    """The base recorded (T57): where it came from, said; and beside a prefix the file had
    already, active, each line said added (an edit of the one document, compose: _based)
    or already there; then, where one was added, --trust's review of the file, in this
    run. A no leaves the lines in the file, unapproved, as --apply leaves its own. That
    the review ran: in LEFT."""
    e = run.env
    if e is None or not e.recorded_base:
        return
    rec = e.recorded_base
    src, suf = ("the default, --env %s --conda-base sandbox" % e.given.name, "") if e.given.default else _base_source(e.conda.mode_src, run.h.cbase_set)
    core.msg("--init: the environment's conda base is %s (from %s%s), recorded beside its prefix as 'base = %s': every launch takes it" % (rec, src, suf, rec))
    for x in c.based:
        core.msg(x)
    if c.base_added:
        left.cbrev = True
        st = run.engine.ask("review", str(run.proj))[0]
        if st:
            raise Refused(st)
        if not run.trusted_now():
            core.msg("the change stays in .agent-sandbox, unapproved, for you to look at: %s --trust reviews it again." % run.invoked)


def _base_source(mode_src: str, cbase_set: bool) -> tuple[str, str]:
    """(WHAT, SUFFIX): what set the conda base, as the engine names it in MODE_SRC, said for
    a reader; and its `, but no conda on this host` apart."""
    src, suf = mode_src, ""
    if src.endswith(", but no conda on this host"):
        suf, src = ", but no conda on this host", src.removesuffix(", but no conda on this host")
    if src == "AGENT_SANDBOX_CONDA_BASE":
        if cbase_set:
            src = "--conda-base"
    elif src == "[conda] base":
        src = ".agent-sandbox's [conda] base"
    elif src.startswith("default:"):
        src = "the default, " + src[len("default: "):]
    else:
        src += ", install.sh's answer"
    return src, suf


def _base_heads(chk: list[tuple[str, str]], recorded: str) -> list[str]:
    """The [conda...] headers of the file's existing sections (CHK) whose rendering has
    `base = RECORDED`, each once."""
    heads: list[str] = []
    for head, rendered in chk:
        hd = head.split("]", 1)[0] + "]"
        if not hd.startswith("[conda") or "base = " + recorded not in rendered.split("\n"):
            continue
        if hd in heads:
            continue
        heads.append(hd)
    return heads
