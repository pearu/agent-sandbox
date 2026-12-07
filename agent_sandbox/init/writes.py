"""The writes, in the engine's order, once every check has passed: a re-added instance's
old clone moved to a backup first (a move that fails leaves everything as it was); then
the file (renames, the environment's completion, the removals, the new sections); the
files beside it (purpose files, removed ones); the clones and their environments; the
declared paths, the inboxes, the scripts and tests; the coord index; .asb/.gitignore;
then what the environment needs said, and the base recorded through --apply's code and
the review (T57); last, at a run that writes .agent-sandbox, the record of the models
(.asb/init.models, T81). Every write goes through run.writer (no link followed)."""

from __future__ import annotations

import dataclasses
import errno
import os
import pathlib
import re
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, files, syntax, text as T
from ..core.document import Document
from ..core.external import conda, git
from . import envs
from .record import PATH as RECORD
from .writer import in_project

if TYPE_CHECKING:
    from . import Clock, Run
    from .plan import Plan
    from .writer import Writer


@dataclasses.dataclass(eq=False)
class Left:
    """What the writes leave to the user, for the report: the instances with nothing
    cloned for them, the environment not built yet; the setup role a shared environment
    leaves over ("": none); whether the review of the base lines added ran (T57)."""

    nbuilt: list[str] = dataclasses.field(default_factory=list)
    setup_left: str = ""
    cbrev: bool = False
    # .agent-sandbox as the writes left it (T82): read once after the run's own writes,
    # and once more after the engine's applies of base lines; the file as read where the
    # run wrote nothing to it
    doc: Document = dataclasses.field(default_factory=Document.new)


def write(run: Run, clock: Clock = time.gmtime) -> Left:
    """The writes, in order (above); what they leave to the user."""
    w, p, proj, left = run.writer, run.plan, run.proj, Left()
    # an instance new to the file over anything of an old clone: backed up, every time
    for inst, words in p.clones:
        tpath, gdir, _ = syntax.clone_words(words)
        if inst in run.existing.readd and any(os.path.lexists(in_project(proj, x.rstrip("/"))) for x in (tpath, gdir)):
            _stale_clone(run, inst, tpath, gdir, clock)
    if run.dirs.renamed:
        assert run.dftext is not None  # a rename is of the file's own lines (env_dirs)
        w.dotfile(run.dirs.rename(run.dftext))
        core.msg("--init: renamed in .agent-sandbox the environment's directory of %s to %s (--env-dir; none was built at the old name)" % (
            " ".join(sorted(run.dirs.renamed, key=_dash_key)), run.dirs.envdir))
    run.completion.write()
    run.completion.report()
    run.drop.write()
    if run.env is not None and envs.has_no_env_record(run.doc):
        _unrecord(w, run.df)
    record = envs.NO_ENV_RECORD if run.h.no_env and not envs.has_no_env_record(run.doc) else ""
    _write_sections(w, run.df, run.existing.heads, run.model, run.tpl.pre, p, record)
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
            os.chmod(f, 0o755)
    # the file as written, read once for every reader after the writes (T82)
    left.doc = doc = _written(run.df) if w.wrote else run.doc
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
            files.deprecated_mkdir_p(e.prefix)
            a = "created empty"
        core.msg("--init: environment %s is not built yet (%s at %s%s): %s --role %s claude builds it" % (
            e.given.name, a, e.prefix, ", under agent-sandbox's conda root" if e.conda.mode == "sandbox" else "", run.invoked, run.tpl.setup))
    _base(run, left, doc)
    if dotfile_changes(run):
        _record(w, proj, run.record_after.text(), run.untold)
    return left


def dotfile_changes(run: Run) -> bool:
    """Does this run write .agent-sandbox: write it first, rename in it, complete, remove,
    unrecord --no-env's record, or add sections or that record? The writes' own conditions
    (write, _write_sections), read before them: the record of the models is written at
    such a run only (T81: one that changes nothing writes none), and checks._change asks
    it of a running role's bind."""
    has_record = envs.has_no_env_record(run.doc)
    return bool(run.dftext is None or run.dirs.renamed or run.completion.do or run.drop.heads or run.plan.new
                or (run.env is not None and has_record) or (run.h.no_env and not has_record))


def _record(w: Writer, proj: pathlib.Path, text: str, untold: list[str]) -> None:
    """The record of the models --init has run here (.asb/init.models, T81), its TEXT
    written last, at a run that writes .agent-sandbox, when it changes: this model's line,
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


def _write_sections(w: Writer, df: pathlib.Path, existing: list[str], model: str, pre: list[str], p: Plan, record: str) -> None:
    """.agent-sandbox with the plan's new sections, said: the whole file from the model when
    there is none, else the sections appended under an `added by` mark; and RECORD, --no-env's
    (T77; "": none), after an empty line at the end, in the same write."""
    tail = "\n" + record if record else ""
    if not existing and not os.path.isfile(df):
        w.dotfile("# ---- written by asb --init %s ----\n%s%s%s" % (model, "".join(x + "\n" for x in pre) or "\n", p.new, tail))
        core.msg("wrote .agent-sandbox from model '%s' (%s)" % (model, " ".join(x[1] for x in p.insts)))
    elif p.new or record:
        a = files.deprecated_read_checked(df)
        if a is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing added to it")
        if p.new:
            w.dotfile("%s\n# ---- added by asb --init %s ----\n%s%s" % (a, model, p.new, tail))
            core.msg("added to .agent-sandbox: " + " ".join(m.group(1) for m in map(re.compile(r"^(\[[^]]*\])").match, core.lines(p.new)) if m))
        else:
            w.dotfile(a + (tail if a.endswith("\n") or not a else "\n" + tail))
            core.msg(".agent-sandbox already has every section for these roles")  # the record follows, said below
    else:
        core.msg(".agent-sandbox already has every section for these roles; nothing added to it")
    if record:
        core.msg("--init: recorded in .agent-sandbox that this project has no environment ([conda] prefix = -, --no-env): a later --init without --env keeps it so; --init --env NAME gives it one")


def _unrecord(w: Writer, df: pathlib.Path) -> None:
    """--no-env's record (T77) removed from the file DF, where this run gives the project an
    environment (--env, --shared-env, or the file's own): its comment, its [conda] header and
    its `prefix = -`, and the empty line before them, each only as --no-env wrote it. The
    environment's own lines are written as a first --init writes them."""
    a = files.deprecated_read_checked(df)
    if a is None:
        raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing written")
    L = core.lines(a)
    want = envs.NO_ENV_RECORD.rstrip("\n").split("\n")
    bare = [x.removesuffix("\r") for x in L]
    for i in range(len(L) - len(want), -1, -1):
        if bare[i:i + len(want)] == want:
            j = i - 1 if i > 0 and bare[i - 1] == "" else i
            del L[j:i + len(want)]
            break
    else:
        core.msg("--init: .agent-sandbox has --no-env's record, [conda] prefix = -, changed by hand: left as it is; remove it yourself, as this project now has an environment")
        return
    nl = a.endswith("\n")
    w.dotfile("".join(x + "\n" for x in L) if nl else "\n".join(L))
    core.msg("--init: removed from .agent-sandbox the record that this project has no environment ([conda] prefix = -, --no-env)")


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
    w.nolink(T.dirname(tp))
    w.nolink(T.dirname(gd))
    b = _backup_dir(w, proj, inst, clock)
    moved_tree = os.path.lexists(in_project(proj, tp))
    if moved_tree and not files.mv(str(in_project(proj, tp)), str(proj / b / "tree")):
        files.rmdir_quiet(str(proj / b))
        raise Refused(1, "--init: moving %s's old clone %s to %s/tree failed; nothing was written (.agent-sandbox unchanged): make it movable and run --init again" % (inst, tp, b))
    moved_git = os.path.lexists(in_project(proj, gd))
    if moved_git and not files.mv(str(in_project(proj, gd)), str(proj / b / "git")):
        # put the tree back where it was: the run changes nothing
        if moved_tree and not files.mv(str(proj / b / "tree"), str(in_project(proj, tp))):
            raise Refused(1, "--init: moving %s's old history %s to %s/git failed, and its tree could not be put back: it is in %s/tree; nothing else was written (.agent-sandbox unchanged)" % (inst, gd, b, b))
        files.rmdir_quiet(str(proj / b))
        raise Refused(1, "--init: moving %s's old history %s to %s/git failed; nothing was written (.agent-sandbox unchanged): make it movable and run --init again" % (inst, gd, b))
    _say_moved(w, proj, inst, b, gd, moved_tree, moved_git)


def _backup_dir(w: Writer, proj: pathlib.Path, inst: str, clock: Clock) -> str:
    """A new backup directory for INST's old clone, .asb/backup/INST-TIME[-N], made; its
    path in the project. Refused (1) when none can be made."""
    w.nolink(".asb/backup/")
    files.deprecated_mkdir_p(str(proj / ".asb/backup"))
    ts = time.strftime("%Y%m%dT%H%M%SZ", clock())
    b, s = ".asb/backup/%s-%s" % (inst, ts), 1
    # CHANGE PLANNED (the restructuring of init): only FileExistsError tries the next name;
    # any other OSError (not writable, no space) propagates to the one handler at the
    # entry point, in place of the "names taken, or it is not writable" refusal below
    while True:
        try:
            os.mkdir(proj / b)
            break
        except OSError:
            w.nolink(".asb/backup/")
            s += 1
            if s >= 100:
                raise Refused(1, "--init: no backup directory could be made for %s's old clone under .asb/backup/ (%s and 98 more names taken, or it is not writable); nothing was written -- make room there and run --init again" % (inst, b))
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
        files.deprecated_mkdir_p(str(in_project(proj, T.dirname(gd))))
        if not git.clone_shared(str(proj), str(in_project(proj, tp)), str(in_project(proj, gd)), br, environ):
            raise Refused(1, "--init: the clone for %s (%s) failed" % (inst, tp))
        # your git identity, into the clone's own config: inside, ~/.gitconfig is not there
        for k in ("user.name", "user.email"):
            if v := git.config_get(str(proj), k, environ):
                git.config_set(str(in_project(proj, tp)), k, v, environ)
        core.msg("cloned for %s: %s on branch %s, its history in %s" % (inst, tp, br, gd))


def _written(df: pathlib.Path) -> Document:
    """.agent-sandbox (DF) as the writes left it, read through the one checked open: a
    link or a file that is no regular file planted while --init ran stops the run (2)."""
    try:
        return Document.parse(files.read_regular(df))
    except files.NotRegular as e:
        why = "it is %s" % e.what
    except OSError as e:
        why = "a symbolic link" if e.errno == errno.ELOOP else (e.strerror or str(e))
    raise Refused(2, "--init: .agent-sandbox could not be read again after its writes (%s): it changed while --init ran; run --init again" % why)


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


def _base(run: Run, left: Left, doc: Document) -> None:
    """The base recorded (T57): where it came from, said; and beside a prefix the file had
    already, active, added through --apply's code, each line said added or already there,
    then --trust's review of the file, in this run. A no leaves the lines in the file,
    unapproved, as --apply leaves its own. That the review ran: in LEFT. Each head's
    section is read from DOC, the file as written, before any apply: an apply adds to its
    own head's section alone, and each head comes once (_base_heads). After an apply, the
    file is read once more, for the report (left.doc)."""
    e = run.env
    if e is None or not e.recorded_base:
        return
    rec = e.recorded_base
    src, suf = ("the default, --env %s --conda-base sandbox" % e.given.name, "") if e.given.default else _base_source(e.conda.mode_src, run.h.cbase_set)
    core.msg("--init: the environment's conda base is %s (from %s%s), recorded beside its prefix as 'base = %s': every launch takes it" % (rec, src, suf, rec))
    heads = _base_heads(run.plan.chk, rec, run.completion.cbdone)
    added = False
    for hd in heads:
        has, prefix, value = _conda_section(doc, hd)
        if not (has and prefix):
            continue
        if value is not None:
            if value == rec:
                core.msg("already in %s: base = %s" % (hd, rec))
            continue
        st = run.engine.ask("apply", str(run.proj), hd, "base = " + rec)[0]
        if st:
            raise Refused(st)
        added = True
    if added:
        left.cbrev = True
        st = run.engine.ask("review", str(run.proj))[0]
        if st:
            raise Refused(st)
        if not run.trusted_now():
            core.msg("the change stays in .agent-sandbox, unapproved, for you to look at: %s --trust reviews it again." % run.invoked)
        left.doc = _written(run.df)  # the one re-read after the engine's applies, for the report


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


def _base_heads(chk: list[tuple[str, str]], recorded: str, cbdone: set[str]) -> list[str]:
    """The [conda...] headers of the file's existing sections (CHK) whose rendering has
    `base = RECORDED`, each once, but those the completion gave it already (CBDONE)."""
    heads: list[str] = []
    for head, rendered in chk:
        hd = (head.split("]", 1)[0] + "]").removeprefix("# ")
        if not hd.startswith("[conda") or "base = " + recorded not in rendered.split("\n"):
            continue
        if hd in heads or hd in cbdone:
            continue
        heads.append(hd)
    return heads
