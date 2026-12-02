"""The environment an --init writes into the file (#268, #389, #427, #432, T57): its name
(--env, --shared-env, or the file's), its prefix for {envpath}, the conda base it is
resolved under and recorded beside it, its directory in each Implementer's clone
({envdir}), and the sources of its editable installs ({editable}).

The conda rules are net's, in bash until Stage 5a: the base that applies, the host's
base, the conda root, a name's prefix under it, the prefix's length check, the editable
sources, and the one parse of the file's [conda] base (_as_init_conda_base) are asked of
the engine (core.Engine), never decided here."""

import os
import re

from .. import core
from ..core import Refused, files
from . import text as T


def from_file(run):
    """A re-run with neither --env nor --shared-env takes the environment, and its kind,
    from what the file declares in this model's lines (#427): the file is the policy the
    user approved. Read from the lines in the model's regions (every `# ---- written by` /
    `added by asb --init MODEL ----` one, by basename), active ones only, as the parser
    reads them:
      - the prefix: the absolute `prefix = ...` of their [conda] sections; none is no
        environment;
      - the kind: the template's lines naming {envpath} or {envdir} that only `#@own`
        writes or only `#@shared` writes, as the region has them; with neither, own when
        no own line exists, shared when no shared line does;
      - the name: the value a line written with {env} has, when it names the prefix as
        --env would; else the prefix's basename when that names it; else the prefix.
    Two prefixes, both kinds, or no telling the kind: said, and 2 -- nothing is written."""
    df, mb = run.df, T.basename(run.model)
    if not os.path.isfile(df) or os.path.islink(df):
        return
    try:
        raw = core.read_text(df)
    except OSError as e:  # the engine's awk said so, and the run went on with nothing read
        core.say("awk: fatal: cannot open file `%s' for reading: %s\n" % (df, os.strerror(e.errno)))
        return
    region, on = [], False
    for no, line in enumerate(T.lines(raw), 1):
        if line.endswith("\r"):
            line = line[:-1]
        m = T.mark_model(line)
        if m is not None:
            on = m.rsplit("/", 1)[-1] == mb
            continue
        if on:
            region.append((no, line.strip("\t")))
    sec, tl, pfx = "", "", {}
    lno, ltx, lall = [], [], []
    for no, line in region:
        m = re.match(r"^\[([^]]*)\]", line)
        if m:
            sec = m.group(1)
            lall.append(T.squeeze(line))
            continue
        x = _norm(line)
        if not x:
            continue
        lno.append(no)
        ltx.append(x)
        lall.append(T.squeeze(line))
        m = re.fullmatch(r"prefix ?= ?([^%s]+)" % T.SPACE, x)
        if (sec == "conda" or sec.startswith("conda:")) and m:
            v = m.group(1)
            # --init writes {envpath} absolute and compares the prefix as written, so a `~`
            # is one it can neither read nor keep
            if v == "~" or v.startswith("~/"):
                tl += "line %d: %s\n" % (no, x)
                continue
            if not v.startswith("/"):
                continue
            while v.endswith("/") and v != "/":
                v = v[:-1]
            pfx[v] = pfx.get(v, "") + "line %d: %s\n" % (no, x)
    if tl:
        core.msg("--init: .agent-sandbox's model '%s' lines spell the environment's prefix with '~', and --init writes and compares a prefix as the absolute path; nothing was written -- spell it as the absolute path, then run --init again:" % mb)
        core.say("".join("    " + x + "\n" for x in T.lines(tl)))
        raise Refused(2)
    if not pfx:
        return
    if len(pfx) > 1:
        core.msg("--init: .agent-sandbox's model '%s' lines name %d environments, and --init cannot tell which is this project's; nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's):" % (mb, len(pfx)))
        found = [x for v in pfx.values() for x in T.lines(v)]
        found.sort(key=lambda x: (int(x.split(" ")[1].rstrip(":")), x))
        core.say("".join("    " + x + "\n" for x in found))
        raise Refused(2)
    p = next(iter(pfx))
    with open(run.tpl_path, "rb") as fh:
        traw = T.lines(fh.read().decode(core.ENC, core.ERRS))
    # the kind: each tag's lines naming the environment, as the template has them
    tset = set()
    for line in traw:
        t = "c"
        if line.startswith("#@own "):
            t, line = "o", line[6:]
        elif line.startswith("#@shared "):
            t, line = "s", line[9:]
        elif line.startswith("#@"):
            continue
        if "{envpath}" not in line and "{envdir}" not in line:
            continue
        if re.match(r"^%s*(\[|#)" % T.S, line):
            continue
        tset.add((t, _norm(line)))
    ores = [_pattern(x, p) for t, x in tset if t == "o" and ("s", x) not in tset and ("c", x) not in tset]
    sres = [_pattern(x, p) for t, x in tset if t == "s" and ("o", x) not in tset and ("c", x) not in tset]
    oev = ["line %d: %s" % (n, x) for n, x in zip(lno, ltx) if any(r.fullmatch(x) for r in ores)]
    sev = ["line %d: %s" % (n, x) for n, x in zip(lno, ltx) if any(r.fullmatch(x) for r in sres)]
    if oev and sev:
        core.msg("--init: .agent-sandbox's model '%s' lines have both an environment of the project's own and one another project owns, at %s, and --init cannot tell which this is; nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's). The project's own:" % (mb, p))
        core.say("".join("    %s\n" % x for x in oev) + "  another project's:\n" + "".join("    %s\n" % x for x in sev))
        raise Refused(2)
    if oev or (not sev and not ores):
        shared = False
    elif sev or not sres:
        shared = True
    else:
        raise Refused(2, "--init: .agent-sandbox's model '%s' lines name the environment %s, and nothing in them tells whether it is the project's own or another project's; nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's)" % (mb, p))
    # the name --env was given: as a line written with {env} has it, when that names it
    cands = []
    for line in traw:
        if line.startswith("#@own "):
            line = line[6:]
        if line.startswith("#@shared "):
            line = line[9:]
        if "{env}" not in line or line.startswith("#@"):
            continue
        r = _pattern(line, p)
        for x in lall:
            m = r.fullmatch(x)
            if m:
                cands.append(m.group(1))
    cands.append(T.basename(p))
    hb, under = _names(run, [c for c in cands if "/" not in c])
    env = next((c for c in cands[:-1] if _is(run, c, p, hb, under)), None)
    if env is None:
        env = cands[-1] if _is(run, cands[-1], p, hb, under) else p
    run.env, run.envfile, run.shared = env, p, shared
    core.msg("--init: the environment from .agent-sandbox's model '%s' lines: %s %s%s" % (
        mb, "--shared-env" if shared else "--env", env, "" if env == p else " (%s)" % p))


def _names(run, names):
    """The host's conda base, and each name's prefix under agent-sandbox's conda root:
    asked of the engine once for all."""
    st, f = run.engine.ask("conda-names", run.proj, *names)
    if st != 0 or not f:
        return "", {}
    return f[0], dict(zip(names, f[1:]))


def _is(run, value, p, hb, under):
    """Does --env VALUE name the prefix P (a path, or a name under either base)?"""
    if "/" in value:
        return T.realpath_s(run.cwd, value) == p
    return bool(hb and hb + "/envs/" + value == p) or under.get(value) == p


def _norm(line):
    """A line as the parser reads it, its blanks squeezed: no comment, none around it."""
    y = T.squeeze(line.split("#", 1)[0])
    if y.startswith(" "):
        y = y[1:]
    return y[:-1] if y.endswith(" ") else y


def _pattern(line, p):
    """A line of the template as a pattern: {envpath} P, {env} a word captured, {n}
    digits, any other placeholder a word without a slash (_ief_ere)."""
    out = []
    for i, part in enumerate(re.split(r"(\{[a-z]*\})", T.squeeze(line))):
        if i % 2 == 0:
            out.append(re.escape(part))
        elif part == "{envpath}":
            out.append(re.escape(p))
        elif part == "{env}":
            out.append("([^%s]+)" % T.SPACE)
        elif part == "{n}":
            out.append("[0-9]+")
        else:
            out.append("[^/%s]+" % T.SPACE)
    return re.compile("".join(out), re.S)


def conda_base_flag(run):
    """--conda-base X (T57): the base this --init resolves the environment under, as
    AGENT_SANDBOX_CONDA_BASE makes it. Sets run.cbx (the base given) and run.cbsay (what
    gave it)."""
    h, env = run.h, run.environ
    run.cbx, run.cbsay = "", ""
    if h.cbase_set:
        if h.cbase not in ("host", "sandbox"):
            raise Refused(2, "--init: --conda-base '%s': the base is host or sandbox" % h.cbase)
        if not run.env:
            raise Refused(2, "--init: --conda-base %s: no environment for it to apply to -- give one with --env NAME or --shared-env NAME; nothing was written" % h.cbase)
        have = env.get("AGENT_SANDBOX_CONDA_BASE", "")
        if have and have != h.cbase:
            raise Refused(2, "--init: --conda-base %s and AGENT_SANDBOX_CONDA_BASE=%s name two conda bases for one environment; nothing was written -- unset the variable, or give both the same base" % (h.cbase, have))
        run.cbx, run.cbsay = h.cbase, "--conda-base " + h.cbase
        run.query_env["AGENT_SANDBOX_CONDA_BASE"] = h.cbase
    elif run.env and env.get("AGENT_SANDBOX_CONDA_BASE", "") in ("host", "sandbox"):
        run.cbx = env["AGENT_SANDBOX_CONDA_BASE"]
        run.cbsay = "AGENT_SANDBOX_CONDA_BASE=" + run.cbx


def env_dirs(run):
    """{envdir} (#389): the environment's directory in each clone, per instance. A line the
    template names {envdir} in as `KEY = VALUE{envdir}`, in a numbered role's section with
    {n} in VALUE, records it for that instance in the file: the first active one, else the
    first commented out; a re-run keeps each one's. A new instance's texts take
    --env-dir's, else the lowest instance's, else .env; every other text the name all of
    them share, or ENVDIR when they differ. --env-dir DIR renames an instance's lines
    (commented out or not, and the template's comments naming it) where no environment is
    built at any name its lines have; one built there refuses the run: --init never moves
    an environment."""
    h, r = run.h, run.render
    if h.envdir_set:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", h.envdir) or h.envdir in (".", "..", ".git"):
            raise Refused(2, "--init: --env-dir '%s': a directory name -- letters, digits, '.', '_' and '-', not '.', '..' or '.git'" % h.envdir)
        if run.shared:
            raise Refused(2, "--init: --env-dir with --shared-env: a shared environment is not cloned, so the clones have no environment directory to name")
    res, cres, edrole = [], [], ""  # (pattern, role)
    for line in T.herestring(run.tpl.text):
        m = re.match(r"^\[[a-z-]+:([a-z][a-z0-9-]*)-\{n\}\]", line)
        if m:
            edrole = m.group(1)
            continue
        if line.startswith("["):
            edrole = ""
            continue
        if not edrole or "{envdir}" not in line:
            continue
        before = line.split("{envdir}", 1)[0]
        if "#" in before:
            # a comment naming it (`... # its clone's tree, with its {envdir}`)
            if before.count("{n}") == 1:
                cres.append((re.compile("((# )?(%s))([^/%s#]+)(.*)" % (_value(before), T.SPACE), re.S), edrole))
            continue
        if "=" not in before:
            continue
        k, v = before.split("=", 1)
        k, v = k.strip(T.SPACE), v.lstrip(T.SPACE)
        if "{" in k or v.count("{n}") != 1:
            continue
        res.append((re.compile("((# )?%s*%s%s*=%s*(%s))([^/%s#]+)(.*)" % (T.S, re.escape(k), T.S, T.S, _value(v), T.SPACE), re.S), edrole))
        r.edroles.add(edrole)
    if h.envdir_set and not res:
        raise Refused(2, "--init: --env-dir: model '%s' has no clone environments to name" % run.model)
    edn, act, edall = {}, set(), {}
    run.edtext = None
    if res and os.path.isfile(run.df):
        run.edtext = files.read_checked(run.df)
        if run.edtext is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing written")
        for line in T.lines(run.edtext):
            for pat, role in res:
                m = pat.fullmatch(line)
                if not m:
                    continue
                en = "%s-%s" % (role, m.group(4))
                edall[en] = edall.get(en, "") + m.group(3) + m.group(5) + "\n"
                if not m.group(2) and en not in act:
                    edn[en] = m.group(5)
                    act.add(en)
                elif not edn.get(en):
                    edn[en] = m.group(5)
                break
    if h.envdir_set:
        envdir = h.envdir
    elif edn:
        envdir = edn[min(edn, key=lambda en: (int(en.rsplit("-", 1)[1]), "%s\t%s" % (en.rsplit("-", 1)[1], en)))]
    else:
        envdir = ".env"
    run.edren = []
    for en in T.bash_order(list(edn)):
        r.envdir_of[en] = edn[en]
        if not h.envdir_set or edn[en] == envdir:
            continue
        for q in T.herestring(edall[en]):
            if not q:
                continue
            path = q if q.startswith("/") else run.proj + "/" + q
            if os.path.isdir(path + "/conda-meta"):
                raise Refused(2, "--init: --env-dir %s: %s's environment is built at %s, a name .agent-sandbox has for it, and --init never moves an environment -- run it without --env-dir (each clone keeps its name), or move that environment and its lines yourself first" % (envdir, en, q))
        r.envdir_of[en] = envdir
        run.edren.append(en)
    r.envdir = envdir
    r.envcommon = "ENVDIR" if any(v != envdir for v in r.envdir_of.values()) else envdir
    # the file's text with the renamed instances' lines rewritten, written with the rest
    run.edrentext = None
    if run.edren:
        out = []
        for line in T.lines(run.edtext):
            done = False
            for pat, role in res:
                m = pat.fullmatch(line)
                if m:
                    if "%s-%s" % (role, m.group(4)) in run.edren:
                        line, done = m.group(1) + envdir + m.group(6), True
                    break
            if not done:
                for pat, role in cres:
                    m = pat.fullmatch(line)
                    if m:
                        if "%s-%s" % (role, m.group(4)) in run.edren:
                            line = m.group(1) + envdir + m.group(6)
                        break
            out.append(line + "\n")
        text = "".join(out)
        if run.edtext and not run.edtext.endswith("\n"):
            text = text[:-1]
        run.edrentext = text


def _value(text):
    """A value the template writes before {envdir}, as a pattern: {n} the instance's
    number, captured; {role} a role's name."""
    return re.escape(text).replace(re.escape("{n}"), "([0-9]+)").replace(re.escape("{role}"), "[a-z0-9-]+")


def conda_base(run):
    """The base that applies to a bare name (#432): the one the model's roles launch with,
    the file's [conda] base included, asked of the engine (_as_init_conda_base, with net's
    parse): each role this --init writes a [conda...] section for, one instance of a
    numbered or globbed one, and every instance the file has a section of (but one a
    given count removes). Two bases for them refuse a bare name; a path, or the file's
    own environment, takes the base silently."""
    tpl, run.icb_base, run.call = run.tpl, "", []
    if not run.env or not os.path.isfile(run.df):
        return
    cof, cglobs = False, []
    for head in tpl.heads:
        h = head.split("]", 1)[0]
        if h == "[conda":
            cof = True
        elif h.startswith("[conda:"):
            cglobs.append(h[7:].replace("{n}", "1"))
    try:
        dflines, unread = T.lines(core.read_text(run.df)), None
    except OSError as e:  # each of the engine's sed reads said so, and found nothing
        dflines, unread = [], os.strerror(e.errno)
    for rn in tpl.roles:
        if tpl.count[rn] <= 0:
            continue
        ci = rn + "-1" if tpl.kind[rn] == "multi" else rn
        if not (cof or any(T.fnmatch(ci, g) for g in cglobs)):
            continue
        run.call.append(ci)
        if tpl.kind[rn] == "multi":
            if unread:
                core.say("sed: can't read %s: %s\n" % (run.df, unread))
            pat = re.compile(r"^%s*\[%s*conda%s*:%s*(%s-[0-9][0-9]*)%s*\]" % (T.S, T.S, T.S, T.S, re.escape(rn), T.S))
            found = T.collated([m.group(1) for m in map(pat.match, dflines) if m], unique=True)
            for cn in found:
                if cn == ci or (rn in tpl.given and int(cn.rsplit("-", 1)[1]) > tpl.count[rn]):
                    continue
                run.call.append(cn)
    quiet = "/" in run.env or bool(run.envfile)
    st, f = run.engine.ask("conda-base", "1" if run.shared else "0", run.df, run.model, run.env, *run.call, quiet=quiet)
    if st and not quiet:
        raise Refused(st)
    run.icb_base = f[0] if f else ""


def conda(run):
    """The conda base that applies (_as_conda_mode, given the file's base for these roles),
    asked of the engine, which says its own warnings: the mode, what said so, the host's
    base; agent-sandbox's conda root, its micromamba's directory, and the name's prefix
    under the root."""
    name = run.env if run.env and "/" not in run.env else ""
    st, f = run.engine.ask("conda", run.icb_base, name, run.proj, env=run.query_env)
    if st != 0 or len(f) < 6:
        raise Refused(1)
    run.mode, run.mode_src, run.hbase, run.croot, run.mmbin, run.sbprefix = f[:6]


def record_base(run):
    """The base recorded (T57): whenever this --init resolves a bare name, or is given a
    base, `base = X` goes beside the environment's prefix in each of the model's [conda...]
    sections that has one. Given a base, a base line of the file's for one of the model's
    roles with the other one refuses the run: --init never changes a base line."""
    run.cbrec = ""
    if not run.env or not (run.cbx or ("/" not in run.env and not run.envfile)):
        return
    c = False
    for x in T.herestring(run.tpl.text):
        if x.startswith("["):
            c = bool(re.match(r"^\[conda(\]|:)", x))
        if c and re.match(r"^[ \t]*prefix[ \t]*=[ \t]*[{]envpath[}]", x):
            run.cbrec = run.mode
            break
    if not (run.cbx and run.cbrec and os.path.isfile(run.df)):
        return
    other = [d for g, (v, d) in section_lines(run.df, "base") if v != run.cbrec and any(T.fnmatch(r, g) for r in run.call)]
    if other:
        core.msg("--init: %s: .agent-sandbox has a base line that gives roles of model '%s' the other conda base, and --init never changes a base line; nothing was written -- edit it or remove it, then %s --trust, or run --init with that base. The line%s:" % (
            run.cbsay, T.basename(run.model), run.invoked, "s" if len(other) > 1 else ""))
        core.say("".join("    %s\n" % x for x in other))
        raise Refused(2)


def section_lines(df, key):
    """(GLOB, (VALUE, `line N, in [S]: LINE`)) for each KEY line of FILE's [conda] and
    [conda:GLOB] sections (GLOB `*` for [conda]), each line read as the parser reads it
    (_as_init_cbase_other's reading)."""
    with open(df, "rb") as fh:
        text = fh.read().decode(core.ENC, core.ERRS)
    out, s = [], ""
    for no, x in enumerate(T.lines(text), 1):
        if x.endswith("\r"):
            x = x[:-1]
        x = x.split("#", 1)[0].strip(" \t")
        if not x:
            continue
        if x.startswith("[") and x.endswith("]"):
            s = re.sub("[ \t]", "", x)[1:-1]
            if s.startswith("conda:"):
                T.no_extglob(s[6:], ".agent-sandbox, line %d, section [%s]" % (no, s))
            continue
        if (s == "conda" or s.startswith("conda:")) and re.match(r"^%s[ \t]*=" % key, x):
            v = re.sub(r"^%s[ \t]*=[ \t]*" % key, "", x)
            out.append(("*" if s == "conda" else s[6:], (v, "line %d, in [%s]: %s" % (no, s, x))))
    return out


def prefix(run):
    """The environment's prefix, for {envpath}: a path as given; a name under the conda
    base that applies (the host's base, <base>/envs/NAME, or agent-sandbox's conda root, in
    this project's own directory there); the file's own (#427) as the file has it. Refused:
    a shared name under the root (it cannot say whose), a prefix under the other base than
    the one recorded, one too long for conda, and an environment that is not there (but a
    setup role's, made empty below)."""
    env = run.env
    run.envpath, run.base = "", "/"
    if env and "{envpath}" in run.tpl.text:
        if "/" in env:
            run.envpath = T.realpath_s(run.cwd, env)
        else:
            run.base, run.envpath = run.hbase, run.hbase + "/envs/" + env
            if run.mode == "sandbox":
                run.base, run.envpath = run.croot, run.sbprefix
                if run.shared and not run.envfile:
                    raise Refused(1, "--init: --shared-env %s: under agent-sandbox's conda root each project's environments are its own, %s/envs/<project>-<hash>/<name> (%s is this project's %s), so a name cannot say whose: give the other project's environment by its path, --shared-env %s/envs/<project>-<hash>/%s" % (
                        env, run.tilde(run.base), run.tilde(run.envpath), env, run.tilde(run.base), env))
        if run.envfile:
            run.envpath, run.base = run.envfile, "/"
        if run.cbrec:
            cbo = ""
            if run.cbrec == "host" and run.croot and run.envpath.startswith(run.croot + "/envs/"):
                cbo = "agent-sandbox's conda root, %s/envs/, where the sandbox base keeps its environments" % run.tilde(run.croot)
            elif run.cbrec == "sandbox" and run.hbase and run.envpath.startswith(run.hbase + "/envs/"):
                cbo = "the host's conda base, %s/envs/" % run.tilde(run.hbase)
            if cbo:
                other = "sandbox" if run.cbrec == "host" else "host"
                raise Refused(2, "--init: %s: the environment's prefix, %s, is under %s -- not an environment of the %s base, which every role would launch under; nothing was written -- run --init with --conda-base %s, or give an environment of the %s base" % (
                    run.cbsay or "conda base " + run.cbrec, run.tilde(run.envpath), cbo, run.cbrec, other, run.cbrec))
        if run.engine.ask("prefix", run.envpath, "--init: --env " + env)[0] != 0:
            raise Refused(1)
        built = os.path.isdir(run.envpath + "/conda-meta")
        if run.shared and not built:
            raise Refused(1, "--init: --shared-env %s: no conda environment at %s -- an environment another project owns is built there, by that project, not here" % (env, run.envpath))
        if not built and (not run.tpl.setup or not run.base):
            raise Refused(1, "--init: --env %s: no conda environment at %s" % (env, run.envpath))
    # {editable} (#268): the sources of its editable installs outside this project
    run.render.editable = []
    if os.path.isdir(run.envpath + "/conda-meta"):
        proj = run.proj
        _, sources = run.engine.ask("editable", run.envpath)
        run.render.editable = [s for s in sources if s and s != proj and not s.startswith(proj + "/")
                               and not s.startswith(run.envpath + "/")]
