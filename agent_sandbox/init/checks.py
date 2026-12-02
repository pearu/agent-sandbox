"""The refusals that come before anything is written.

What --init makes under .asb/ is static (#389): a role with the project read-write can
replace a path --init makes there with a symbolic link (to a directory or a file outside,
or dangling), and --init runs on the host. Every path it would write, or write under, is
checked first: one that is a link, or is not what --init makes there, refuses the run.

A running sandbox of this project is not broken by the run (#389): a host rename or
removal of a file a running sandbox has under a single-file mount detaches the mount. A
replace in a directory the role has read-write, or a removal in one it sees from the host,
refuses the run; what each running sandbox has so is its keeper's record."""

import os
import re
import subprocess

from .. import core
from . import text as T
from ..core import Refused


def static(run, kind, rel):
    """KIND (d, f or a: any) at PROJ/REL is, or can be made, what --init makes there."""
    proj = run.proj
    rel = rel.rstrip("/") if rel != "/" else rel
    p, rest = proj, rel
    while rest:
        part, _, rest = rest.partition("/")
        p += "/" + part
        k = "directory"
        if not rest and kind == "f":
            k = "file"
        if not rest and kind == "a":
            k = "any"
        shown = p[len(proj) + 1:]
        if os.path.islink(p) and k == "any":
            raise Refused(2, "--init: %s is a symbolic link, a path .agent-sandbox declares under .asb/, and --init never writes through a link there (a role with the project read-write can leave one; one you made is refused too). Remove the link (rm removes the link, not what it points to), put what you want there -- or nothing, and --init makes an empty file -- and run --init again; nothing was written" % shown)
        if os.path.islink(p):
            raise Refused(2, "--init: %s is a symbolic link, where --init makes a %s: what --init makes under .asb/ stays as it made it, and is never written through a link (a role with the project read-write can leave one; one you made is refused too). Remove the link (rm removes the link, not what it points to) and run --init again, which makes the %s anew; nothing was written" % (shown, k, k))
        if not os.path.exists(p):
            return
        if (k == "directory" and not os.path.isdir(p)) or (k == "file" and not os.path.isfile(p)):
            raise Refused(2, "--init: %s is not a %s, which --init makes there: what --init makes under .asb/ stays as it made it. Move it away and run --init again; nothing was written" % (shown, k))


DECL = re.compile(r"^%s*(\.asb/[^=%s]*)%s*=" % (T.S, T.SPACE, T.S))


def decls(run):
    """The lines of the file as written that declare a path under .asb/ (`.asb/X = ...`):
    each made below; one with `..` in it is refused."""
    plan = run.plan
    if os.path.isfile(run.df):
        with open(run.df, "rb") as fh:
            base = fh.read().decode(core.ENC, core.ERRS)
        if run.drop.heads:  # as it is once the removed instances' sections are gone
            base = run.drop.apply(base) + "\n"
    else:
        base = "".join(x + "\n" for x in run.tpl.pre) or "\n"
    text = base + plan.new + "\n" + "".join(run.completion.completed())
    out = [x for x in T.lines(text) if DECL.match(x)]
    for x in out:
        if re.match(r"^%s*\.asb/([^=%s]*/)?\.\.(/[^=%s]*)?%s*=" % (T.S, T.SPACE, T.SPACE, T.S), x):
            raise Refused(2, "--init: .agent-sandbox declares a path under .asb/ with '..' in it: '%s'. --init makes the paths the file declares under .asb/, and only there: remove the line, or write the path without '..', and run --init again; nothing was written" % T.norm(x))
    run.decls = T.collated([DECL.match(x).group(1) for x in out], unique=True)


def paths(run):
    """Every path this run writes, or writes under (_init_static over the run's list)."""
    plan, mdir, proj = run.plan, run.mdir, run.proj
    sp = [("d", ".asb"), ("d", ".asb/roles"), ("f", ".asb/init.sums"), ("f", ".asb/.gitignore")]
    for inst, h, rn, n in plan.insts:
        if os.path.isfile("%s/roles/%s.md" % (mdir, rn)):
            sp += [("f", ".asb/roles/%s.md" % inst), ("f", ".asb/migrate/%s.md" % inst)]
    if run.readd:
        sp.append(("d", ".asb/backup"))
    for f in plan.rmfiles:
        sp.append(("f", f.rel))
        if f.addenda:
            sp.append(("f", ".asb/migrate/" + os.path.basename(f.rel)))
    for inst, h, rn, n, sk in plan.prompts:
        if os.path.isfile("%s/serve/%s.md" % (mdir, rn)) and sk:
            sp.append(("f", sk))
    for rn, gl in plan.starts:
        sp.append(("f", gl))
    for rn, gl in plan.gfiles:
        sp += [("f", gl), ("f", ".asb/migrate/" + os.path.basename(gl))]
    for f in T.glob(mdir + "/bin/*"):
        if os.path.isfile(f):
            sp.append(("f", ".asb/bin/" + os.path.basename(f)))
    if os.path.isfile(mdir + "/tests"):
        sp.append(("f", ".asb/tests"))
    for inst, words in plan.clones:
        tpath, gdir, _ = clone_words(words)
        sp += [("d", tpath), ("f", tpath.rstrip("/") + "/.git"), ("d", gdir)]
    # an environment prefix in a clone, only when this --init would make one there
    if run.env and not run.shared:
        sp += [("d", p) for _, p in plan.prefixes]
        # a clone has what the project tracks: a file there named as a clone's
        # environment directory is the project's, not the environment's
        if "{envdir}" in run.tpl.text:
            for inst, p in plan.prefixes:
                sk = p.rstrip("/").rsplit("/", 1)[-1]
                if not tracked(run, sk):
                    continue
                for alt in ("_env", ".env-asb", "_conda-env", "_env2", "_env3"):
                    if not tracked(run, alt):
                        break
                raise Refused(2, "--init: the project tracks %s, where --init makes %s's environment (%s): run --init again with --env-dir OTHER, a name the project does not track (e.g. --env-dir %s); nothing was written" % (sk, inst, p, alt))
    if run.envpath and run.envpath.startswith(proj + "/.asb/") and not os.path.isdir(run.envpath + "/conda-meta"):
        sp.append(("d", run.envpath[len(proj) + 1:]))
    sp += [("f", f) for f in plan.inboxes]
    idx = proj + "/.asb/coord/COORDINATION.md"
    if os.path.isfile(mdir + "/coord/COORDINATION.md") or os.path.lexists(idx):
        sp.append(("f", ".asb/coord/COORDINATION.md"))
    decls(run)
    sp += [("d", k) if k.endswith("/") else ("a", k) for k in run.decls]
    # a re-added instance's old clone is moved to a backup, not made anew in place: a path
    # at or under it is checked only for the directories above it
    run.exroots = []
    for inst, words in plan.clones:
        if inst in run.readd:
            tpath, gdir, _ = clone_words(words)
            run.exroots += [tpath.rstrip("/"), gdir.rstrip("/")]
    for kind, rel in sp:
        sk = rel.rstrip("/")
        for f in run.exroots:
            if sk == f or sk.startswith(f + "/"):
                kind, rel = "d", os.path.dirname(f)
                break
        static(run, kind, rel)


def tracked(run, name):
    p = run.cmd(["git", "-C", run.proj, "ls-files", "--", ":(literal)" + name], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return bool(p.stdout.split(b"\n", 1)[0])


def clone_words(words):
    """`#@ clone = TREE GITDIR BRANCH` as `read -r tpath gdir br` reads it."""
    parts = words.strip(" \t").split(None, 2)
    parts += [""] * (3 - len(parts))
    return parts[0], parts[1], parts[2].rstrip(" \t")


def running(run):
    """Refused (2) when the run would replace or remove a file bound into a running
    sandbox, every running sandbox of this user's, of any project: one can have this
    project's directory, and a file of it, declared.

    The keeper's records, read here as the keeper writes them, and described there once:
    keeper/binds, `DIR MODE SELF PATH` per bind, NUL-terminated (the engine's
    _as_keeper_binds, "THE RECORD"); keeper/policy, `key<TAB>value<TAB>where` lines
    (_as_keeper_policy); project, the project's path and a newline (the keeper's start).
    Whether a keeper runs is the keeper's rule, asked (keeper-live)."""
    proj, sd = run.proj, core.state_dir(run.environ)
    readds = []
    for inst, words in run.plan.clones:
        if inst in run.readd:
            tpath, gdir, _ = clone_words(words)
            readds += [tpath.rstrip("/"), gdir.rstrip("/")]
    # one glob, STATE/*/-*/*/, sorted whole as the shell sorts it
    found = [sb + "/" for prof in T.glob(sd + "/*") for slug in T.glob(prof + "/-*") for sb in T.glob(slug + "/*")
             if os.path.isdir(sb)]
    cands = []
    for sb in T.collated(found):
        sb = sb[:-1]
        if not os.path.islink(sb) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", os.path.basename(sb)):
            cands.append(sb)
    if not cands:
        return
    st, live = run.engine.ask("keeper-live", *cands)
    live = set(live)
    seen, hits = set(), []
    for sb in cands:
        if sb not in live:
            continue
        role = os.path.basename(sb)
        prof = os.path.basename(os.path.dirname(os.path.dirname(sb)))
        recs, old = [], ""
        if os.path.isfile(sb + "/keeper/binds"):
            with open(sb + "/keeper/binds", "rb") as fh:
                f = fh.read().decode(core.ENC, core.ERRS).split("\0")
            for i in range(0, len(f) - 4, 4):
                recs.append(tuple(f[i:i + 4]))
        else:
            if os.path.lexists(sb + "/keeper/binds.unread"):
                old = " (its mounts could not be recorded at its launch: its declared files taken as bound)"
            else:
                old = " (started by an older asb, which records no binds: its declared files taken as bound)"
            for key, mode, _ in policy(sb):
                if key.startswith("connect:/") and os.path.isfile(key[8:]):
                    recs.append(("?", "?", "?", key[8:]))
        why = []
        for d, mode, self_, path in recs:
            if not path.startswith(proj + "/") or path == proj + "/.agent-sandbox" or (sb, path) in seen:
                continue
            seen.add((sb, path))
            ic = change(run, path[len(proj) + 1:])
            pt = path[len(proj) + 1:]
            if ic == "remove":
                if d in ("rw", "ro", "?"):
                    why.append("%s would disappear for it" % pt)
                if (d, self_, mode) == ("-", "y", "rw"):
                    why.append("its writes to %s would stop reaching the project's file (its mount keeps the file the host removed)" % pt)
            elif ic == "replace":
                say = {
                    ("rw", "y", "ro"): "%s would become writable for it",
                    ("ro", "y", "rw"): "its read-write mount of %s would be replaced by the host's new file, read-only for it",
                    ("-", "y", "rw"): "its writes to %s would stop reaching the project's file (its mount keeps the file the host replaced)",
                }.get((d, self_, mode))
                if d == "?":
                    say = "%s may become writable for it"
                elif d == "rw" and self_ == "n":
                    say = "its own copy over %s would be replaced by the host's new file, writable for it"
                elif d == "ro" and self_ == "n":
                    say = "its own copy over %s would be replaced by the host's new file"
                if say:
                    why.append(say % pt)
        # a re-added instance's old clone moved from under a live sandbox's mount
        a = ""
        if os.path.isfile(sb + "/project"):
            with open(sb + "/project", "rb") as fh:
                a = fh.read().decode(core.ENC, core.ERRS)
            if a.endswith("\n"):
                a = a[:-1]
        for r in readds:
            path = proj + "/" + r
            if not os.path.lexists(path):
                continue
            if a and (a == path or a.startswith(path + "/")):
                why.append("%s would be moved from under it (its project; an instance added again, its old clone goes to .asb/backup/)" % r)
                continue
            for key, _, _ in policy(sb):
                if key == "connect:" + path or key.startswith("connect:" + path + "/"):
                    why.append("%s would be moved from under it (an instance added again; its old clone goes to .asb/backup/)" % r)
                    break
        if not why:
            continue
        who, cmd = "role '%s'" % role, "%s --role %s --shutdown %s" % (run.invoked, role, prof)
        if os.path.basename(os.path.dirname(sb)) != core.path_slug(proj, run.environ):
            if a:
                who += " of the project " + core.shell_quote(a, run.environ)
                cmd = "cd %s && %s" % (core.shell_quote(a, run.environ), cmd)
            else:
                who += " of the project " + os.path.basename(os.path.dirname(sb))
        hits.append("  %s: %s%s -- first: %s" % (who, ", ".join(why), old, cmd))
    if hits:
        core.msg("--init: nothing was written: this run would replace or remove a file bound into a running sandbox, which a host write breaks for it. End each role below, then run --init again:")
        core.say("".join(x + "\n" for x in hits))
        raise Refused(2)


def policy(sb):
    """A keeper's policy record, (KEY, VALUE, WHERE) per line (keeper/policy, as
    _as_keeper_policy writes it)."""
    try:
        with open(sb + "/keeper/policy", "rb") as fh:
            text = fh.read().decode(core.ENC, core.ERRS)
    except OSError:
        return []
    out = []
    for line in T.lines(text):
        f = line.split("\t", 2)
        f += [""] * (3 - len(f))
        out.append(tuple(f))
    return out


def change(run, rel):
    """What this run does to the existing file PROJ/REL: replace (a rename over it of
    other text), remove, or "" -- as the writes below do it (_init_change)."""
    proj, plan, pur = run.proj, run.plan, run.purpose
    p = proj + "/" + rel
    if not os.path.isfile(p) or os.path.islink(p):
        return ""
    pur.collect()
    for f in plan.rmfiles:
        if f.rel == rel or (f.addenda and rel == ".asb/migrate/" + os.path.basename(f.rel)):
            return "remove" if pur.gone(f) else ""
    for f in run.exroots:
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
                if fate == "keptmig" and core.sha256_file(p) != s:
                    return "replace"
                return ""
        return ""
    if rel == ".asb/init.sums":
        # its lines as the writes leave them: each file written or found the model's with
        # its hash, in its place or appended; each removed one dropped
        with open(p, "rb") as fh:
            raw = fh.read()
        sl = T.lines(raw.decode(core.ENC, core.ERRS))

        def sim(op, path, h=""):
            nonlocal sl
            out, d = [], False
            for line in sl:
                parts = line.strip(" \t").split(None, 1)
                p2 = parts[1].rstrip(" \t") if len(parts) > 1 else ""
                if p2 != path:
                    out.append(line)
                elif op == "put" and not d:
                    out.append("%s  %s" % (h, path))
                    d = True
            if op == "put" and not d:
                out.append("%s  %s" % (h, path))
            sl = out
        for t in pur.order1:
            fate, s = pur.fate(t)
            if fate in ("new", "same", "update"):
                sim("put", t, s)
        for f in plan.rmfiles:
            if pur.gone(f):
                sim("drop", f.rel)
        for t in pur.order2:
            fate, s = pur.fate(t)
            if fate in ("new", "same", "update"):
                sim("put", t, s)
        if sl:
            return "" if raw == "".join(x + "\n" for x in sl).encode(core.ENC, core.ERRS) else "replace"
        return "replace" if raw else ""
    if rel == ".asb/coord/COORDINATION.md":
        # a row added for an instance it lacks, a removed instance's row taken out; an
        # empty one written whole
        if os.path.getsize(p) == 0:
            return "replace" if os.path.isfile(run.mdir + "/coord/COORDINATION.md") else ""
        with open(p, "rb") as fh:
            rows = T.lines(fh.read().decode(core.ENC, core.ERRS))
        for inst, h, rn, n in plan.insts:
            if rn == run.tpl.setup:
                continue
            if not any(x.startswith("| %s |" % h) for x in rows):
                return "replace"
        for inst, h, rn, n in plan.rminsts:
            if any(x.startswith("| %s | %s |" % (h, inst)) for x in rows):
                return "replace"
    return ""
