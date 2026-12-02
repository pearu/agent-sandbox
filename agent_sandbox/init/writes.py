"""The writes, in the engine's order, once every check has passed: a re-added instance's
old clone moved to a backup first (a move that fails leaves everything as it was); then
the file (renames, the environment's completion, the removals, the new sections); the
files beside it (purpose files, removed ones); the clones and their environments; the
declared paths, the inboxes, the scripts and tests; the coord index; .asb/.gitignore;
then what the environment needs said, and the base recorded through --apply's code and
the review (T57). Every write goes through run.writer (no link followed)."""

import os
import re
import subprocess
import time

from .. import core
from ..core import Refused, files
from . import checks
from . import text as T


def write(run, clock=time.gmtime):
    w, p, proj = run.writer, run.plan, run.proj
    # an instance new to the file over anything of an old clone: backed up, every time
    for inst, words in p.clones:
        tpath, gdir, _ = checks.clone_words(words)
        if inst in run.readd and any(os.path.lexists(proj + "/" + x.rstrip("/")) for x in (tpath, gdir)):
            stale_clone(run, inst, tpath, gdir, clock)
    if run.edren:
        w.dotfile(run.edrentext)
        core.msg("--init: renamed in .agent-sandbox the environment's directory of %s to %s (--env-dir; none was built at the old name)" % (
            " ".join(sorted(run.edren, key=_dash_key)), run.render.envdir))
    run.completion.write()
    run.completion.report()
    run.drop.write()
    if not run.existing and not os.path.isfile(run.df):
        w.dotfile("# ---- written by asb --init %s ----\n%s%s" % (run.model, "".join(x + "\n" for x in run.tpl.pre) or "\n", p.new))
        core.msg("wrote .agent-sandbox from model '%s' (%s)" % (run.model, " ".join(x[1] for x in p.insts)))
    elif p.new:
        a = files.read_checked(run.df)
        if a is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing added to it")
        w.dotfile("%s\n# ---- added by asb --init %s ----\n%s" % (a, run.model, p.new))
        core.msg("added to .agent-sandbox: " + " ".join(m.group(1) for m in map(re.compile(r"^(\[[^]]*\])").match, T.lines(p.new)) if m))
    else:
        core.msg(".agent-sandbox already has every section for these roles; nothing added to it")
    w.mkdir(".asb/roles")
    pur = run.purpose
    pur.collect()
    for rel in pur.order1:
        pur.write(rel, pur.targets[rel])
    run.globs = [rn for rn, gl in p.gfiles]
    pur.offer()
    for f in p.rmfiles:
        pur.unwrite(f)
    run.nbuilt = []
    for inst, words in p.clones:
        clone(run, inst, words)
    # every path the written file declares under .asb/ must exist: a missing read-only or
    # read-write path is skipped at launch; the keys checked up front, never the file again
    for k in run.decls:
        if k.endswith("/"):
            w.mkdir(k)
        elif not (os.path.exists(proj + "/" + k) and not os.path.islink(proj + "/" + k)):
            w.put(k, "")
    # a role's inbox (#274): an empty file for its watcher to wait on, never a declaration
    for f in p.inboxes:
        if not (os.path.exists(proj + "/" + f) and not os.path.islink(proj + "/" + f)):
            w.put(f, "")
    # the model's scripts (bin/, #274), executable, and the project's tests (#301): kept as
    # the purpose files are
    for rel in pur.order2:
        pur.write(rel, pur.targets[rel])
        f = proj + "/" + rel
        if rel.startswith(".asb/bin/") and not os.path.islink(f) and os.path.isfile(f) and not os.access(f, os.X_OK):
            os.chmod(f, 0o755)
    index(run)
    removed(run)
    if not os.path.exists(proj + "/.asb/.gitignore") or os.path.islink(proj + "/.asb/.gitignore"):
        w.put(".asb/.gitignore", "*\n")
        core.msg("wrote .asb/.gitignore (.asb/ is never committed)")
    shared(run)
    if run.envpath and not os.path.isdir(run.envpath + "/conda-meta"):
        a = "empty"
        if run.envpath.startswith(proj + "/.asb/"):
            w.nolink(run.envpath[len(proj) + 1:])
        if not os.path.isdir(run.envpath):
            files.deprecated_mkdir_p(run.envpath)
            a = "created empty"
        core.msg("--init: environment %s is not built yet (%s at %s%s): %s --role %s claude builds it" % (
            run.env, a, run.envpath, ", under agent-sandbox's conda root" if run.mode == "sandbox" else "", run.invoked, run.tpl.setup))
    base(run)


def _dash_key(en):
    """`sort -t- -k2 -n`'s order of an instance's name."""
    m = re.match(r"-?[0-9]+", en.split("-", 1)[1] if "-" in en else "")
    return (int(m.group(0)) if m else 0, T.collated([en])[0])


def stale_clone(run, inst, tree, gdir, clock):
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
    w.nolink(".asb/backup/")
    files.deprecated_mkdir_p(proj + "/.asb/backup")
    ts = time.strftime("%Y%m%dT%H%M%SZ", clock())
    b, s = ".asb/backup/%s-%s" % (inst, ts), 1
    while True:
        try:
            os.mkdir(proj + "/" + b)
            break
        except OSError:
            w.nolink(".asb/backup/")
            s += 1
            if s >= 100:
                raise Refused(1, "--init: no backup directory could be made for %s's old clone under .asb/backup/ (%s and 98 more names taken, or it is not writable); nothing was written -- make room there and run --init again" % (inst, b))
            b = ".asb/backup/%s-%s-%d" % (inst, ts, s)
    what, note, istree, isgit = "", "", False, False
    if os.path.lexists(proj + "/" + tp):
        if not _mv(proj + "/" + tp, proj + "/" + b + "/tree"):
            _rmdir(proj + "/" + b)
            raise Refused(1, "--init: moving %s's old clone %s to %s/tree failed; nothing was written (.agent-sandbox unchanged): make it movable and run --init again" % (inst, tp, b))
        what = "tree/ its working tree"
    if os.path.lexists(proj + "/" + gd):
        if not _mv(proj + "/" + gd, proj + "/" + b + "/git"):
            # put the tree back where it was: the run changes nothing
            if what and not _mv(proj + "/" + b + "/tree", proj + "/" + tp):
                raise Refused(1, "--init: moving %s's old history %s to %s/git failed, and its tree could not be put back: it is in %s/tree; nothing else was written (.agent-sandbox unchanged)" % (inst, gd, b, b))
            _rmdir(proj + "/" + b)
            raise Refused(1, "--init: moving %s's old history %s to %s/git failed; nothing was written (.agent-sandbox unchanged): make it movable and run --init again" % (inst, gd, b))
        what += (", " if what else "") + "git/ its history"
    bt, bg = proj + "/" + b + "/tree", proj + "/" + b + "/git"
    # what was moved, said as it is: a plain tree and history, or what a role left there
    if os.path.islink(bt) or (os.path.exists(bt) and not os.path.isdir(bt)):
        what = what.replace("tree/ its working tree", "tree, where its working tree was, " + kind(bt), 1)
    elif os.path.isdir(bt):
        istree = True
    if os.path.islink(bg) or (os.path.exists(bg) and not os.path.isdir(bg)):
        what = what.replace("git/ its history", "git, where its history was, " + kind(bg), 1)
    elif os.path.isdir(bg):
        isgit = True
    if not os.path.lexists(bg) and what:
        what += " (its history was gone)"
    if not os.path.lexists(bt):
        what += " (its working tree was gone)"
    # the tree's .git, only in a tree that is a directory of its own (never through a link)
    dotgit = bt + "/.git"
    if istree and os.path.isfile(dotgit) and not os.path.islink(dotgit):
        w.put(b + "/tree/.git", "gitdir: %s\n" % bg)
        note = "; tree/.git points at git/" if isgit else "; tree/.git rewritten not to point at %s, the fresh clone's history" % gd
    elif istree and os.path.lexists(dotgit):
        note = "; tree/.git is %s, not a file --init wrote, and is left as it is" % kind(dotgit)
    core.msg("--init: %s is added again: the clone it had before it was removed is moved to %s/ -- %s%s. It may hold %s's work, and what becomes of it is yours (its git config and hooks were writable by the role: read them before you run git there); %s gets a fresh clone" % (
        inst, b, what, note, inst, inst))


def _mv(src, dst):
    """`mv -T SRC DST`: a rename, said as mv says a failure."""
    try:
        os.rename(src, dst)
        return True
    except OSError as e:
        core.say("mv: cannot move '%s' to '%s': %s\n" % (src, dst, os.strerror(e.errno)))
        return False


def _rmdir(path):
    try:
        os.rmdir(path)
    except OSError:
        pass


def kind(path):
    """A few words for what is at PATH, never following a link (_init_kind)."""
    if os.path.islink(path):
        return "a symbolic link (moved as it is; what it points to is untouched)"
    try:
        import stat
        if stat.S_ISFIFO(os.stat(path).st_mode):
            return "a FIFO"
    except OSError:
        pass
    if os.path.isdir(path):
        return "a directory"
    if os.path.isfile(path):
        return "a file"
    return "neither a file nor a directory"


def clone(run, inst, words):
    """INST's clone of the project (a shared clone, its history apart, on its branch) and
    its environment, cloned from --env's at its prefix."""
    w, proj, env = run.writer, run.proj, run.env
    tpath, gdir, br = checks.clone_words(words)
    tp, gd = tpath.rstrip("/"), gdir.rstrip("/")
    w.nolink(tp + "/.git")
    w.nolink(gd + "/")
    if not os.path.lexists(proj + "/" + tp + "/.git"):
        files.deprecated_mkdir_p(proj + "/" + T.dirname(gd))
        ok = run.cmd(["git", "-C", proj, "clone", "-q", "--shared", "--separate-git-dir=" + proj + "/" + gd, ".", proj + "/" + tp]).returncode == 0
        ok = ok and run.cmd(["git", "-C", proj + "/" + tp, "switch", "-q", "-c", br]).returncode == 0
        if not ok:
            raise Refused(1, "--init: the clone for %s (%s) failed" % (inst, tp))
        # your git identity, into the clone's own config: inside, ~/.gitconfig is not there
        for k in ("user.name", "user.email"):
            v = run.cmd(["git", "-C", proj, "config", k], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
            v = v.decode(core.ENC, core.ERRS).rstrip("\n")
            if v:
                run.cmd(["git", "-C", proj + "/" + tp, "config", k, v])
        core.msg("cloned for %s: %s on branch %s, its history in %s" % (inst, tp, br, gd))
    prefix = ""
    for i, pfx in run.plan.prefixes:
        if i == inst:
            prefix = pfx
    # checked only where an environment is cloned (--env, not --shared-env)
    if env and prefix and not run.shared:
        w.nolink(prefix)
    if not (env and prefix and not os.path.exists(proj + "/" + prefix)):
        return
    if run.envpath and not os.path.isdir(run.envpath + "/conda-meta"):
        core.msg("--init: no environment for %s yet: %s is not built, so there is nothing to clone into %s; once %s --role %s claude has built it, run --init again and it clones it" % (
            inst, env, prefix, run.invoked, run.tpl.setup))
        run.nbuilt.append(inst)
        return
    if os.path.islink(proj + "/" + prefix):
        return
    if run.engine.ask("prefix", proj + "/" + prefix, "--init: %s's environment" % inst)[0] != 0:
        raise Refused(1)
    core.msg("cloning conda env '%s' into %s (for %s)" % (env, prefix, inst))
    if run.mode == "sandbox":
        # by its prefix: a name is this project's under the root
        csrc = run.envpath or env
        if not run.envpath and "/" not in env:
            csrc = run.sbprefix
        if run.cmd([run.mmbin + "/micromamba", "create", "-q", "-y", "-r", run.croot, "--clone", csrc, "-p", proj + "/" + prefix],
                          stdout=subprocess.DEVNULL).returncode:
            raise Refused(1, "--init: 'micromamba create --clone %s -p %s' failed (conda base = sandbox, %s)" % (csrc, prefix, run.mode_src))
    else:
        # by the file's prefix when the run took it from there: its name may be read under
        # the sandbox base, and conda resolves a name under its own (#427)
        src = run.envfile or env
        if run.cmd([run.environ.get("CONDA_EXE") or "conda", "create", "-q", "-y", "--clone", src, "-p", proj + "/" + prefix],
                          stdout=subprocess.DEVNULL).returncode:
            raise Refused(1, "--init: 'conda create --clone %s -p %s' failed" % (src, prefix))


def index(run):
    """The coord index: a row per instance, added for the ones it does not list yet; a
    model without one has none."""
    w, proj, mdir, p = run.writer, run.proj, run.mdir, run.plan
    idx = proj + "/.asb/coord/COORDINATION.md"
    model_idx = os.path.isfile(mdir + "/coord/COORDINATION.md")

    def rows_now():
        if not (os.path.isfile(idx) and os.path.getsize(idx) > 0):
            return None
        with open(idx, "rb") as fh:
            return T.lines(fh.read().decode(core.ENC, core.ERRS))

    with open(run.df, "rb") as fh:
        dfl = T.lines(fh.read().decode(core.ENC, core.ERRS))
    rows = ""
    for inst, h, rn, n in p.insts:
        have = rows_now()
        if not (model_idx or have is not None):
            break
        if rn == run.tpl.setup:
            continue
        if have is not None and any(x.startswith("| %s |" % h) for x in have):
            continue
        rw = connect_rw(dfl, inst)
        coordf = next((x for x in rw if x.startswith(".asb/coord/")), "")
        dirs = ", ".join(x for x in rw if x != coordf)
        # a role's message store is a directory; the index names the file in it
        if coordf.endswith("/"):
            coordf += "messages.md"
        rows += "| %s | %s | %s | %s |\n" % (h, inst, coordf or "-", dirs or "-")
    if rows_now() is None and model_idx:
        with open(mdir + "/coord/COORDINATION.md", "rb") as fh:
            a = T.subst(run.render.file(fh.read().decode(core.ENC, core.ERRS)))
        w.put(".asb/coord/COORDINATION.md", a.replace("{instances}", rows[:-1] if rows.endswith("\n") else rows) + "\n")
        core.msg("wrote .asb/coord/COORDINATION.md")
    elif rows:
        w.nolink(".asb/coord/COORDINATION.md")
        with open(idx, "rb") as fh:
            w.put(".asb/coord/COORDINATION.md", fh.read().decode(core.ENC, core.ERRS) + rows)


def connect_rw(lns, inst):
    """The `.asb/... = read-write` keys of the file's [connect:INST] sections, in order
    (the engine's sed range: from the header to the next line starting with `[`, where no
    range starts again)."""
    out, on = [], False
    start = re.compile(r"^\[connect:%s\]" % re.escape(inst))
    for x in lns:
        if not on:
            if start.match(x):
                on = True
            continue
        if x.startswith("["):
            on = False
            continue
        m = re.match(r"^(\.asb/[^ =]*)%s*=%s*read-write" % (T.S, T.S), x)
        if m:
            out.append(m.group(1))
    return out


def removed(run):
    """The removed instances: their rows out of the index, and what is left of them said
    -- the clones and the data, which --init never removes."""
    w, proj, p = run.writer, run.proj, run.plan
    if not p.rminsts:
        return
    idx = proj + "/.asb/coord/COORDINATION.md"
    if os.path.isfile(idx) and os.path.getsize(idx) > 0:
        w.nolink(".asb/coord/COORDINATION.md")
        with open(idx, "rb") as fh:
            a = fh.read().decode(core.ENC, core.ERRS)
        v = a
        for inst, h, rn, n in p.rminsts:
            v = "".join(x + "\n" for x in T.lines(v) if not x.startswith("| %s | %s |" % (h, inst)))
        if v != a:
            w.put(".asb/coord/COORDINATION.md", v)
            core.msg("removed from .asb/coord/COORDINATION.md: " + " ".join(x[1] for x in p.rminsts))
    with open(run.df, "rb") as fh:
        dfl = T.lines(fh.read().decode(core.ENC, core.ERRS))
    left = ""
    for f in p.rmleft:
        if not os.path.lexists(proj + "/" + f):
            continue
        if any(re.match(r"^%s*%s%s*=" % (T.S, re.escape(f), T.S), x) for x in dfl):
            continue  # another role's still
        left += " " + f
    core.msg("--init: removed %s%s" % (", ".join(x[0] for x in p.rminsts),
                                       "; left as they are, theirs and never removed by --init:" + left if left else ""))


def shared(run):
    """An environment another project owns: said; the model's setup role a file from an
    earlier --init has, left to the user; the editable installs' sources declared."""
    if not (run.shared and run.envpath):
        return
    core.msg("--init: %s is another project's environment (%s): activated read-only, never cloned or built here; the roles that install get a layer of their own over it" % (run.env, run.envpath))
    with open(run.tpl_path, "rb") as fh:
        traw = T.lines(fh.read().decode(core.ENC, core.ERRS))
    osetup = next((m.group(1) for m in (re.match(r"^#@own #@%s*setup%s*=%s*([^%s]*)" % (T.S, T.S, T.S, T.SPACE), x) for x in traw) if m), "")
    if osetup:
        with open(run.df, "rb") as fh:
            dfl = T.lines(fh.read().decode(core.ENC, core.ERRS))
        osecs = " ".join(m.group(0) for m in (re.match(r"^\[[a-z-]+:%s\]" % re.escape(osetup), x) for x in dfl) if m)
        if osecs:
            purpose = " and its purpose file .asb/roles/%s.md" % osetup if os.path.exists("%s/.asb/roles/%s.md" % (run.proj, osetup)) else ""
            core.msg("--init: .agent-sandbox has the setup role %s: a shared environment, built by the project that owns it, needs no setup role here. --init leaves it; to remove it, delete its sections from .agent-sandbox (%s)%s, then %s --trust; %s --role %s --delete claude removes its stores, if it was ever launched" % (
                osetup, osecs, purpose, run.invoked, run.invoked, osetup))
            run.setup_left = osetup
    if run.render.editable:
        core.msg("--init: it imports from %s (editable installs), declared read-only where the model asks for {editable}" % ", ".join(run.tilde(e) for e in run.render.editable))


def base(run):
    """The base recorded (T57): where it came from, said; and beside a prefix the file had
    already, active, added through --apply's code, each line said added or already there,
    then --trust's review of the file, in this run. A no leaves the lines in the file,
    unapproved, as --apply leaves its own."""
    if not run.cbrec:
        return
    src, suf = run.mode_src, ""
    if src.endswith(", but no conda on this host"):
        suf, src = ", but no conda on this host", src[: -len(", but no conda on this host")]
    if src == "AGENT_SANDBOX_CONDA_BASE":
        if run.h.cbase_set:
            src = "--conda-base"
    elif src == "[conda] base":
        src = ".agent-sandbox's [conda] base"
    elif src.startswith("default:"):
        src = "the default, " + src[len("default: "):]
    else:
        src += ", install.sh's answer"
    core.msg("--init: the environment's conda base is %s (from %s%s), recorded beside its prefix as 'base = %s': every launch takes it" % (run.cbrec, src, suf, run.cbrec))
    heads = []
    for head, rendered in run.plan.chk:
        hd = head.split("]", 1)[0] + "]"
        hd = hd[2:] if hd.startswith("# ") else hd
        if not hd.startswith("[conda") or "base = " + run.cbrec not in T.herestring(rendered):
            continue
        if hd in heads or hd in run.cbdone:
            continue
        heads.append(hd)
    added = False
    for hd in heads:
        has, prefix, value = _section(run.df, hd)
        if not (has and prefix):
            continue
        if value is not None:
            if value == run.cbrec:
                core.msg("already in %s: base = %s" % (hd, run.cbrec))
            continue
        st = run.engine.ask("apply", run.proj, hd, "base = " + run.cbrec)[0]
        if st:
            raise Refused(st)
        added = True
    if added:
        run.cbrev = True
        st = run.engine.ask("review", run.proj)[0]
        if st:
            raise Refused(st)
        if not run.trusted_now():
            core.msg("the change stays in .agent-sandbox, unapproved, for you to look at: %s --trust reviews it again." % run.invoked)


def _section(df, want):
    """(HAS, PREFIX, BASE) of FILE's section WANT, as the parser reads it: there active,
    with an active prefix line, and its base line's value (None: none)."""
    with open(df, "rb") as fh:
        text = fh.read().decode(core.ENC, core.ERRS)
    has = prefix = False
    value, on = None, False
    for x in T.lines(text):
        if x.endswith("\r"):
            x = x[:-1]
        x = x.split("#", 1)[0].strip(" \t")
        if x.startswith("[") and x.endswith("]"):
            on = re.sub("[ \t]", "", x) == want
            has = has or on
            continue
        if on and re.match(r"^prefix[ \t]*=", x):
            prefix = True
        if on and re.match(r"^base[ \t]*=", x):
            value = re.sub(r"^base[ \t]*=[ \t]*", "", x)
    return has, prefix, value or None
