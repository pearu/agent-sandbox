"""The refusals that come before anything is written.

What --init makes under .asb/ is static (#389): a role with the project read-write can
replace a path --init makes there with a symbolic link (to a directory or a file outside,
or dangling), and --init runs on the host. Every path it would write, or write under, is
checked first: one that is a link, or is not what --init makes there, refuses the run.

A running sandbox of this project is not broken by the run (#389): a host rename or
removal of a file a running sandbox has under a single-file mount detaches the mount. A
replace in a directory the role has read-write, or a removal in one it sees from the host,
refuses the run; what each running sandbox has so is its keeper's record."""

from __future__ import annotations

import glob
import itertools
import os
import pathlib
import re
import stat
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, syntax, text as T
from ..core.document import Document
from ..core.external import git
from . import noenv, purpose, writes
from .record import PATH as RECORD
from .writer import in_project

if TYPE_CHECKING:
    from . import Run
    from .rerun import RmFile


_LINK_ANY = "--init: %s is a symbolic link, a path .agent-sandbox declares under .asb/, and --init never writes through a link there (a role with the project read-write can leave one; one you made is refused too). Remove the link (rm removes the link, not what it points to), put what you want there -- or nothing, and --init makes an empty file -- and run --init again; nothing was written"
_LINK = "--init: %s is a symbolic link, where --init makes a %s: what --init makes under .asb/ stays as it made it, and is never written through a link (a role with the project read-write can leave one; one you made is refused too). Remove the link (rm removes the link, not what it points to) and run --init again, which makes the %s anew; nothing was written"
_NOT_KIND = "--init: %s is not a %s, which --init makes there: what --init makes under .asb/ stays as it made it. Move it away and run --init again; nothing was written"


def _static(proj: pathlib.Path, kind: str, rel: str) -> None:
    """KIND (d, f or a: any) at PROJ/REL is, or can be made, what --init makes there."""
    # REL's components; "/" alone is one, empty: the project itself, never followed if a link
    parts = [""] if rel == "/" else rel.rstrip("/").split("/") if rel.rstrip("/") else []
    for i, sub in enumerate(itertools.accumulate(parts, lambda a, b: a + "/" + b)):
        k = {"f": "file", "a": "any"}.get(kind, "directory") if i == len(parts) - 1 else "directory"
        try:
            st = os.lstat(in_project(proj, sub))
        except (OSError, ValueError):
            return
        if stat.S_ISLNK(st.st_mode):
            raise Refused(2, _LINK_ANY % sub if k == "any" else _LINK % (sub, k, k))
        if (k == "directory" and not stat.S_ISDIR(st.st_mode)) or (k == "file" and not stat.S_ISREG(st.st_mode)):
            raise Refused(2, _NOT_KIND % (sub, k))


_ROLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# what a replace of a file bound into a running sandbox does to it, by its bind (DIR, then
# SELF, then MODE: keeper/binds' fields)
_REPLACED = {
    ("?",): "%s may become writable for it",
    ("rw", "n"): "its own copy over %s would be replaced by the host's new file, writable for it",
    ("ro", "n"): "its own copy over %s would be replaced by the host's new file",
    ("rw", "y", "ro"): "%s would become writable for it",
    ("ro", "y", "rw"): "its read-write mount of %s would be replaced by the host's new file, read-only for it",
    ("-", "y", "rw"): "its writes to %s would stop reaching the project's file (its mount keeps the file the host replaced)",
}


def _decls(doc: Document) -> list[str]:
    """The paths the file as written declares under .asb/ (an item `.asb/X = ...` in any
    section, its key as the parser reads it), each made below; one with `..` among its
    components is refused. DOC: the file as the run leaves it (writes.compose)."""
    xs = [x for _, x in doc.items() if x.key.startswith(".asb/")]
    for x in xs:
        if ".." in x.key.split("/"):
            raise Refused(2, "--init: .agent-sandbox declares a path under .asb/ with '..' in it: '%s'. --init makes the paths the file declares under .asb/, and only there: remove the line, or write the path without '..', and run --init again; nothing was written" % x.norm)
    return T.collated([x.key for x in xs], unique=True)


def paths(run: Run) -> None:
    """Every path this run writes, or writes under (_init_static over the run's list)."""
    plan, mdir, proj = run.plan, run.mdir, run.proj
    sp = [("d", ".asb"), ("d", ".asb/roles"), ("f", ".asb/init.sums"), ("f", RECORD), ("f", ".asb/.gitignore")]
    for inst, _h, rn, _n in plan.insts:
        if os.path.isfile("%s/roles/%s.md" % (mdir, rn)):
            sp += [("f", ".asb/roles/%s.md" % inst), ("f", ".asb/migrate/%s.md" % inst)]
    if run.existing.readd:
        sp.append(("d", ".asb/backup"))
    for f in plan.rmfiles:
        sp.append(("f", f.rel))
        if f.addenda:
            sp.append(("f", ".asb/migrate/" + os.path.basename(f.rel)))
    for _inst, _h, rn, _n, sk in plan.prompts:
        if os.path.isfile("%s/serve/%s.md" % (mdir, rn)) and sk:
            sp.append(("f", sk))
    for _rn, gl in plan.starts:
        sp.append(("f", gl))
    for _rn, gl in plan.gfiles:
        sp += [("f", gl), ("f", ".asb/migrate/" + os.path.basename(gl))]
    for f in T.glob(mdir + "/bin/*"):
        if os.path.isfile(f):
            sp.append(("f", ".asb/bin/" + os.path.basename(f)))
    if os.path.isfile(run.mroot / "tests"):
        sp.append(("f", ".asb/tests"))
    for _inst, words in plan.clones:
        tpath, gdir, _ = syntax.clone_words(words)
        sp += [("d", tpath), ("f", tpath.rstrip("/") + "/.git"), ("d", gdir)]
    # an environment prefix in a clone, only when this --init would make one there
    e = run.env
    if e is not None and not e.given.shared:
        sp += [("d", p) for _, p in plan.prefixes]
        # a clone has what the project tracks: a file there named as a clone's
        # environment directory is the project's, not the environment's
        if "{envdir}" in run.tpl.text:
            for inst, p in plan.prefixes:
                sk = p.rstrip("/").rsplit("/", 1)[-1]
                if not _tracked(run, sk):
                    continue
                alts = ("_env", ".env-asb", "_conda-env", "_env2", "_env3")
                alt = next((a for a in alts if not _tracked(run, a)), alts[-1])
                raise Refused(2, "--init: the project tracks %s, where --init makes %s's environment (%s): run --init again with --env-dir OTHER, a name the project does not track (e.g. --env-dir %s); nothing was written" % (sk, inst, p, alt))
    if e is not None and e.prefix and e.prefix.startswith(str(proj / ".asb") + "/") and not os.path.isdir(e.prefix + "/conda-meta"):
        sp.append(("d", str(pathlib.PurePath(e.prefix).relative_to(proj))))
    sp += [("f", f) for _, f in plan.inboxes]
    if os.path.isfile(run.mroot / "coord/COORDINATION.md") or os.path.lexists(run.proj / ".asb/coord/COORDINATION.md"):
        sp.append(("f", ".asb/coord/COORDINATION.md"))
    # the file as read, or with none the template's preamble the first write begins with
    run.decls = _decls(run.composed.doc)
    sp += [("d", k) if k.endswith("/") else ("a", k) for k in run.decls]
    # a re-added instance's old clone is moved to a backup, not made anew in place: a path
    # at or under it is checked only for the directories above it
    _static_each(run.proj, sp, [r for r, _, _ in _readd_roots(run)])


def _static_each(proj: pathlib.Path, sp: list[tuple[str, str]], exroots: list[str]) -> None:
    """_static() over each (KIND, PATH) of SP, in order; a path at or under one of EXROOTS
    (an old clone moved to a backup) checked only for the directories above it."""
    for kind, rel in sp:
        sk = rel.rstrip("/")
        for f in exroots:
            if sk == f or sk.startswith(f + "/"):
                kind, rel = "d", os.path.dirname(f)
                break
        _static(proj, kind, rel)


def _readd_roots(run: Run) -> list[tuple[str, str, bool]]:
    """(PATH, WHY, UNDER) of each path the run moves to a backup: a re-added instance's old
    clone, its tree and its git directory; and each Implementer's environment directory
    --no-env moves (T78), which a sandbox has inside a path it binds (INSIDE): the
    Implementer's tree, or a directory above it -- the roles model's Supervisor's
    read-only `.asb/impl/` among them (R1's F1, the user's word: refused too)."""
    out = []
    why = "an instance added again; its old clone goes to .asb/backup/"
    for inst, words in run.plan.clones:
        if inst in run.existing.readd:
            tpath, gdir, _ = syntax.clone_words(words)
            out += [(tpath.rstrip("/"), why, False), (gdir.rstrip("/"), why, False)]
    return out + [(r, "--no-env: its environment goes to .asb/backup/", True) for r in noenv.roots(list(run.composed.moves))]


def _tracked(run: Run, name: str) -> bool:
    return git.tracked(str(run.proj), name, run.environ)


def running(run: Run) -> None:
    """Refused (2) when the run would replace or remove a file bound into a running
    sandbox, every running sandbox of this user's, of any project: one can have this
    project's directory, and a file of it, declared.

    The keeper's records, read here as the keeper writes them, and described there once:
    keeper/binds, `DIR MODE SELF PATH` per bind, NUL-terminated (the engine's
    _as_keeper_binds, "THE RECORD"); keeper/policy, `key<TAB>value<TAB>where` lines
    (_as_keeper_policy); project, the project's path and a newline (the keeper's start).
    Whether a keeper runs is the keeper's rule, asked (keeper-live)."""
    proj, sd = run.proj, core.state_dir(run.environ)
    under = os.path.join(str(proj), "")  # a path in the project starts so: "/" for the root
    readds = _readd_roots(run)
    # one glob, STATE/*/-*/*/, sorted whole as the shell sorts it
    cands = [sb for sb in (x[:-1] for x in T.collated(glob.glob(glob.escape(sd) + "/*/-*/*/")))
             if not os.path.islink(sb) and _ROLE.fullmatch(os.path.basename(sb))]
    if not cands:
        return
    st, live = run.engine.ask("keeper-live", *cands)
    live = set(live)
    seen, hits = set(), []
    for sb in cands:
        if sb not in live:
            continue
        prof, slug, role = sb.rsplit("/", 3)[-3:]
        keeper = pathlib.Path(sb, "keeper")  # sb itself stays text: the engine's answer is compared with it
        recs, old = [], ""
        if os.path.isfile(keeper / "binds"):
            f = core.read_text(keeper / "binds").split("\0")
            it = iter(f[:-1])
            recs = list(zip(it, it, it, it))
        else:
            if os.path.lexists(keeper / "binds.unread"):
                old = " (its mounts could not be recorded at its launch: its declared files taken as bound)"
            else:
                old = " (started by an older asb, which records no binds: its declared files taken as bound)"
            recs = [("?", "?", "?", key[8:]) for key in _policy_keys(sb) if key.startswith("connect:/") and os.path.isfile(key[8:])]
        why = []
        for d, mode, self_, path in recs:
            if not path.startswith(under) or path == str(proj / ".agent-sandbox") or (sb, path) in seen:
                continue
            seen.add((sb, path))
            ic = _change(run, path[len(under):])
            pt = path[len(under):]
            if ic == "remove":
                if d in ("rw", "ro", "?"):
                    why.append("%s would disappear for it" % pt)
                if (d, self_, mode) == ("-", "y", "rw"):
                    why.append("its writes to %s would stop reaching the project's file (its mount keeps the file the host removed)" % pt)
            elif ic == "replace":
                say = _REPLACED.get((d,)) or _REPLACED.get((d, self_)) or _REPLACED.get((d, self_, mode))
                if say:
                    why.append(say % pt)
        # a re-added instance's old clone moved from under a live sandbox's mount
        a = ""
        if os.path.isfile(pathlib.Path(sb, "project")):
            a = core.read_text(pathlib.Path(sb, "project")).removesuffix("\n")
        for r, what, inside in readds:
            path = str(in_project(proj, r))
            if not os.path.lexists(path):
                continue
            if a and (a == path or a.startswith(path + "/")):
                why.append("%s would be moved from under it (its project; %s)" % (r, what.replace("; ", ", ", 1)))
                continue
            for key in _policy_keys(sb):
                # its own path, a path in it, or (UNDER) one it is in: an Implementer's tree
                # holds its environment
                if key == "connect:" + path or key.startswith("connect:" + path + "/") or (
                        inside and key.startswith("connect:/") and path.startswith(key[len("connect:"):].rstrip("/") + "/")):
                    why.append("%s would be moved from under it (%s)" % (r, what))
                    break
        if not why:
            continue
        who, cmd = "role '%s'" % role, "%s --role %s --shutdown %s" % (run.invoked, role, prof)
        if slug != core.path_slug(str(proj), run.environ):
            if a:
                who += " of the project " + core.deprecated_shell_quote(a, run.environ)
                cmd = "cd %s && %s" % (core.deprecated_shell_quote(a, run.environ), cmd)
            else:
                who += " of the project " + slug
        hits.append("  %s: %s%s -- first: %s" % (who, ", ".join(why), old, cmd))
    if hits:
        core.msg("--init: nothing was written: this run would replace or remove a file bound into a running sandbox, which a host write breaks for it. End each role below, then run --init again:")
        core.say("".join(x + "\n" for x in hits))
        raise Refused(2)


def _policy_keys(sb: str) -> list[str]:
    """The keys of a keeper's policy record (keeper/policy, a `KEY<TAB>VALUE<TAB>WHERE`
    line each, as _as_keeper_policy writes it); none when it cannot be read."""
    try:
        text = core.read_text(pathlib.Path(sb, "keeper/policy"))
    except OSError:
        return []
    return [x.split("\t", 1)[0] for x in core.lines(text)]


def _change(run: Run, rel: str) -> str:
    """What this run does to the existing file PROJ/REL: replace (a rename over it of
    other text), remove, or "" -- as the writes below do it (_init_change)."""
    proj, plan, pur = run.proj, run.plan, run.purpose
    p = in_project(proj, rel)
    if not os.path.isfile(p) or os.path.islink(p):
        return ""
    pur.collect()
    for f in plan.rmfiles:
        if f.rel == rel or (f.addenda and rel == ".asb/migrate/" + os.path.basename(f.rel)):
            return "remove" if pur.gone(f) else ""
    for f, _, _ in _readd_roots(run):
        if rel.startswith(f + "/"):
            return "remove"
    if rel in pur.targets:
        return "replace" if pur.fate(rel)[0] == "update" else ""
    if rel.startswith(".asb/migrate/"):
        for t in pur.order1:
            if os.path.basename(t) == os.path.basename(rel) and pur.targets[t].addenda:
                fate, s = pur.fate(t)
                if fate in ("new", "same", "update"):
                    return "remove"
                if fate != "keptmig":
                    return ""
                # --init's own copy (the model's text, offered), replaced whatever it holds:
                # one that cannot be read is replaced too, as it is (T85, ruling 6(b))
                try:
                    return "replace" if core.sha256_file(p) != s else ""
                except PermissionError:
                    return "replace"
        return ""
    if rel == ".asb/init.sums":
        raw = core.read_text(p)
        return "" if raw == _sums_after(raw, pur, plan.rmfiles) else "replace"
    if rel == RECORD:
        # written at a run that writes .agent-sandbox, when its text changes (writes._record)
        return "replace" if writes.dotfile_changes(run) and core.read_text(p) != run.record_after.text() else ""
    if rel == ".asb/coord/COORDINATION.md":
        # a row added for an instance it lacks, a removed instance's row taken out; an
        # empty one written whole
        if os.path.getsize(p) == 0:
            return "replace" if os.path.isfile(run.mroot / "coord/COORDINATION.md") else ""
        rows = core.read_lines(p)
        for _inst, h, rn, _n in plan.insts:
            if rn == run.tpl.setup:
                continue
            if not any(x.startswith("| %s |" % h) for x in rows):
                return "replace"
        for inst, h, _rn, _n in plan.rminsts:
            if any(x.startswith("| %s | %s |" % (h, inst)) for x in rows):
                return "replace"
    return ""


def _sums_after(raw: str, pur: purpose.Purpose, rmfiles: list[RmFile]) -> str:
    """.asb/init.sums's text RAW as the writes leave it, by the writer's own functions: each
    file written or found the model's with its hash, in its place or appended; each one
    removed (of RMFILES) dropped."""
    sl = core.lines(raw)
    for t in pur.order1:
        fate, s = pur.fate(t)
        if fate in ("new", "same", "update"):
            sl = core.lines(purpose.sums_put(sl, t, s))
    for f in rmfiles:
        if pur.gone(f):
            sl = core.lines(purpose.sums_drop(sl, f.rel))
    for t in pur.order2:
        fate, s = pur.fate(t)
        if fate in ("new", "same", "update"):
            sl = core.lines(purpose.sums_put(sl, t, s))
    return "".join(x + "\n" for x in sl)
