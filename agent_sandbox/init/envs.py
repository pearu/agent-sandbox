"""The environment an --init writes into the file (#268, #389, #427, #432, T57): its name
(--env, --shared-env, or the file's), its prefix for {envpath}, the conda base it is
resolved under and recorded beside it, its directory in each Implementer's clone
({envdir}), and the sources of its editable installs ({editable}).

The conda rules are net's, in bash until Stage 5a: the base that applies, the host's
base, the conda root, a name's prefix under it, the prefix's length check, the editable
sources, and the one parse of the file's [conda] base (_as_init_conda_base) are asked of
the engine (core.Engine), never decided here."""

from __future__ import annotations

import dataclasses
import os
import re
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, StrPath, files, syntax, text as T
from .writer import in_project
from .render import EnvDirs

if TYPE_CHECKING:
    import pathlib

    from . import Run
    from .template import Template

# a section header at a line's start, its name captured; a prefix line, its value captured
_SECTION_NAME = re.compile(r"\[([^]]*)\]")
_PREFIX_VALUE = re.compile(r"prefix ?= ?([^%s]+)" % T.SPACE)


@dataclasses.dataclass(eq=False)
class Environment:
    """The environment this --init writes into the file, as the phases find it, in go()'s
    order: each group set by the function named, and read by the ones after it."""

    # given: the name (None: no environment), the prefix the file has ("": none), and
    # whether it is another project's -- the flags', or the file's (from_file)
    env: str | None
    envfile: str
    shared: bool
    # the conda base given (conda_base_flag): host or sandbox ("": none), what gave it, and
    # the variables the engine's queries take for it
    cbx: str = ""
    cbsay: str = ""
    query_env: dict[str, str] = dataclasses.field(default_factory=dict)
    # each clone's environment directory (env_dirs): the renderer's, the instances
    # --env-dir renames, and the file's text with their lines renamed (None: none)
    dirs: EnvDirs = dataclasses.field(default_factory=EnvDirs)
    edren: list[str] = dataclasses.field(default_factory=list)
    edrentext: str | None = None
    # the conda base that applies (conda): the mode, what said so, the host's base;
    # agent-sandbox's conda root, its micromamba's directory, the name's prefix under it
    mode: str = ""
    mode_src: str = ""
    hbase: str = ""
    croot: str = ""
    mmbin: str = ""
    sbprefix: str = ""
    # the base recorded beside the prefix (record_base; "": none); the prefix (prefix;
    # None: no environment) and its editable installs' sources outside the project
    cbrec: str = ""
    envpath: str | None = None
    editable: list[str] = dataclasses.field(default_factory=list)


def from_file(run: Run) -> None:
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
    e, df, mb = run.environment, run.df, T.basename(run.model)
    if not os.path.isfile(df) or os.path.islink(df):
        return
    try:
        raw = core.read_text(df)
    except OSError as err:  # the engine's awk said so, and the run went on with nothing read
        core.say("awk: fatal: cannot open file `%s' for reading: %s\n" % (df, os.strerror(err.errno)))  # type: ignore[arg-type]  # OSError.errno may be None
        return
    tilde: list[str]
    pfx: dict[str, list[str]]
    sec, tilde, pfx = "", [], {}
    lines: list[tuple[int, str]]
    lall: list[str]
    lines, lall = [], []  # (no, an active line as the parser reads it); every line squeezed
    on = False
    for no, line in enumerate(core.lines(raw), 1):
        line = line.removesuffix("\r")
        m = syntax.mark_model(line)
        if m is not None:
            on = m.rsplit("/", 1)[-1] == mb
        elif on:
            # a line of the model's regions; SEC carries over from one region to the next
            line = line.strip("\t")
            if m := _SECTION_NAME.match(line):
                sec = m.group(1)
                lall.append(T.squeeze(line))
                continue
            x = _norm(line)
            if not x:
                continue
            lines.append((no, x))
            lall.append(T.squeeze(line))
            m = _PREFIX_VALUE.fullmatch(x)
            if m and (sec == "conda" or sec.startswith("conda:")):
                v = m.group(1)
                # --init writes {envpath} absolute and compares the prefix as written, so a `~`
                # is one it can neither read nor keep
                if v == "~" or v.startswith("~/"):
                    tilde.append("line %d: %s" % (no, x))
                elif v.startswith("/"):
                    pfx.setdefault(v.rstrip("/") or "/", []).append("line %d: %s" % (no, x))
    if tilde:
        raise Refused(2, "--init: .agent-sandbox's model '%s' lines spell the environment's prefix with '~', and --init writes and compares a prefix as the absolute path; nothing was written -- spell it as the absolute path, then run --init again:" % mb,
                      body=T.indented(tilde))
    if not pfx:
        return
    if len(pfx) > 1:
        found = sorted((x for v in pfx.values() for x in v), key=lambda x: int(x.split(" ", 2)[1][:-1]))
        raise Refused(2, "--init: .agent-sandbox's model '%s' lines name %d environments, and --init cannot tell which is this project's; nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's):" % (mb, len(pfx)),
                      body=T.indented(found))
    (p,) = pfx
    traw = core.read_lines(run.tpl_path)
    shared = _is_shared(traw, lines, p, mb)
    # the name --env was given: as a line written with {env} has it, when that names it;
    # else the prefix's basename, when that does; else the prefix
    cands = []
    for line in traw:
        line = line.removeprefix("#@own ").removeprefix("#@shared ")
        if "{env}" in line and not line.startswith("#@"):
            r = _pattern(line, p)
            cands += [m.group(1) for m in map(r.fullmatch, lall) if m]
    cands.append(T.basename(p))
    env = _env_name(run, p, cands)
    e.env, e.envfile, e.shared = env, p, shared
    core.msg("--init: the environment from .agent-sandbox's model '%s' lines: %s %s%s" % (
        mb, "--shared-env" if shared else "--env", env, "" if env == p else " (%s)" % p))


def _env_name(run: Run, p: str, cands: list[str]) -> str:
    """The first of CANDS that --env would resolve to the prefix P, else P: a path by its
    real path; a name under the host's conda base or agent-sandbox's conda root, each
    name's prefix asked of the engine once for all."""
    names = [c for c in cands if "/" not in c]
    st, f = run.engine.ask("conda-names", str(run.proj), *names)
    hb, under = ("", {}) if st != 0 or not f else (f[0], dict(zip(names, f[1:])))
    for c in cands:
        if "/" in c:
            if T.realpath_s(str(run.proj), c) == p:
                return c
        elif (hb and hb + "/envs/" + c == p) or under.get(c) == p:
            return c
    return p


def _is_shared(traw: list[str], lines: list[tuple[int, str]], p: str, mb: str) -> bool:
    """Is the environment at P, which the file's model MB lines LINES name, another
    project's (shared), by the template's lines TRAW? Refused (2) when the lines show both
    kinds, or neither can be told."""
    # the kind: each tag's lines naming the environment, as the template has them
    tset: set[tuple[str, str]] = set()
    for line in traw:
        t = "c"
        if line.startswith("#@own "):
            t, line = "o", line[6:]
        elif line.startswith("#@shared "):
            t, line = "s", line[9:]
        elif line.startswith("#@"):
            continue
        if ("{envpath}" in line or "{envdir}" in line) and line.lstrip(T.SPACE)[:1] not in ("[", "#"):
            tset.add((t, _norm(line)))
    ores = [_pattern(x, p) for t, x in tset if t == "o" and ("s", x) not in tset and ("c", x) not in tset]
    sres = [_pattern(x, p) for t, x in tset if t == "s" and ("o", x) not in tset and ("c", x) not in tset]
    oev = ["line %d: %s" % (n, x) for n, x in lines if any(r.fullmatch(x) for r in ores)]
    sev = ["line %d: %s" % (n, x) for n, x in lines if any(r.fullmatch(x) for r in sres)]
    if oev and sev:
        raise Refused(2, "--init: .agent-sandbox's model '%s' lines have both an environment of the project's own and one another project owns, at %s, and --init cannot tell which this is; nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's). The project's own:" % (mb, p),
                      body=T.indented(oev) + "  another project's:\n" + T.indented(sev))
    if oev or (not sev and not ores):
        return False
    if sev or not sres:
        return True
    raise Refused(2, "--init: .agent-sandbox's model '%s' lines name the environment %s, and nothing in them tells whether it is the project's own or another project's; nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's)" % (mb, p))


def _norm(line: str) -> str:
    """A line as the parser reads it, its blanks squeezed: no comment, none around it."""
    return T.squeeze(syntax.norm(line))


def _pattern(line: str, p: str) -> re.Pattern[str]:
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


def conda_base_flag(run: Run) -> None:
    """--conda-base X (T57): the base this --init resolves the environment under, as
    AGENT_SANDBOX_CONDA_BASE makes it: the environment's cbx (the base given) and cbsay
    (what gave it)."""
    h, env, e = run.h, run.environ, run.environment
    e.cbx, e.cbsay = "", ""
    if h.cbase_set:
        if h.cbase not in ("host", "sandbox"):
            raise Refused(2, "--init: --conda-base '%s': the base is host or sandbox" % h.cbase)
        if not e.env:
            raise Refused(2, "--init: --conda-base %s: no environment for it to apply to -- give one with --env NAME or --shared-env NAME; nothing was written" % h.cbase)
        have = env.get("AGENT_SANDBOX_CONDA_BASE", "")
        if have and have != h.cbase:
            raise Refused(2, "--init: --conda-base %s and AGENT_SANDBOX_CONDA_BASE=%s name two conda bases for one environment; nothing was written -- unset the variable, or give both the same base" % (h.cbase, have))
        e.cbx, e.cbsay = h.cbase, "--conda-base " + h.cbase
        e.query_env["AGENT_SANDBOX_CONDA_BASE"] = h.cbase
    elif e.env and env.get("AGENT_SANDBOX_CONDA_BASE", "") in ("host", "sandbox"):
        e.cbx = env["AGENT_SANDBOX_CONDA_BASE"]
        e.cbsay = "AGENT_SANDBOX_CONDA_BASE=" + e.cbx


def env_dirs(run: Run) -> None:
    """{envdir} (#389): the environment's directory in each clone, per instance. A line the
    template names {envdir} in as `KEY = VALUE{envdir}`, in a numbered role's section with
    {n} in VALUE, records it for that instance in the file: the first active one, else the
    first commented out; a re-run keeps each one's. A new instance's texts take
    --env-dir's, else the lowest instance's, else .env; every other text the name all of
    them share, or ENVDIR when they differ. --env-dir DIR renames an instance's lines
    (commented out or not, and the template's comments naming it) where no environment is
    built at any name its lines have; one built there refuses the run: --init never moves
    an environment."""
    h, e = run.h, run.environment
    r = e.dirs
    if h.envdir_set:
        _refuse_env_dir(h.envdir, e.shared)
    res, cres = _env_dir_lines(run.tpl.text)
    r.roles.update(role for _, role in res)
    if h.envdir_set and not res:
        raise Refused(2, "--init: --env-dir: model '%s' has no clone environments to name" % run.model)
    edn: dict[str, str]
    edall: dict[str, list[str]]
    edn, edall = {}, {}  # each instance's name; every name its lines have
    edtext = None
    if res and os.path.isfile(run.df):
        edtext = files.deprecated_read_checked(run.df)
        if edtext is None:
            raise Refused(2, "--init: .agent-sandbox became a symbolic link while --init ran; nothing written")
        act = set()
        for line in core.lines(edtext):
            m, role = _first(res, line)
            if m:
                en = "%s-%s" % (role, m.group(4))
                edall.setdefault(en, []).append(m.group(3) + m.group(5))
                if not m.group(2) and en not in act:
                    edn[en] = m.group(5)
                    act.add(en)
                elif not edn.get(en):
                    edn[en] = m.group(5)
    if h.envdir_set:
        envdir = h.envdir
    elif edn:
        def number(en: str) -> tuple[int, str, str]:
            n = en.rsplit("-", 1)[1]
            return int(n), n, en
        envdir = edn[min(edn, key=number)]
    else:
        envdir = ".env"
    e.edren = []
    for en in T.bash_order(list(edn)):
        r.of[en] = edn[en]
        if not h.envdir_set or edn[en] == envdir:
            continue
        for q in edall[en]:
            if _built(in_project(run.proj, q)):
                raise Refused(2, "--init: --env-dir %s: %s's environment is built at %s, a name .agent-sandbox has for it, and --init never moves an environment -- run it without --env-dir (each clone keeps its name), or move that environment and its lines yourself first" % (envdir, en, q))
        r.of[en] = envdir
        e.edren.append(en)
    r.envdir = envdir
    r.common = "ENVDIR" if any(v != envdir for v in r.of.values()) else envdir
    # the file's text with the renamed instances' lines rewritten, written with the rest
    e.edrentext = None
    if e.edren:
        assert edtext is not None  # a renamed instance's lines were read from it

        def renamed(line: str) -> str:
            for pats in (res, cres):
                m, role = _first(pats, line)
                if m and "%s-%s" % (role, m.group(4)) in e.edren:
                    return m.group(1) + envdir + m.group(6)
            return line
        out = "\n".join(map(renamed, core.lines(edtext)))
        e.edrentext = out + "\n" if edtext.endswith("\n") else out


def _refuse_env_dir(envdir: str, shared: bool) -> None:
    """--env-dir ENVDIR refused (2) when it is not a plain directory name, or when the
    environment is SHARED (another project's, which is never cloned)."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", envdir) or envdir in (".", "..", ".git"):
        raise Refused(2, "--init: --env-dir '%s': a directory name -- letters, digits, '.', '_' and '-', not '.', '..' or '.git'" % envdir)
    if shared:
        raise Refused(2, "--init: --env-dir with --shared-env: a shared environment is not cloned, so the clones have no environment directory to name")


def _env_dir_lines(text: str) -> tuple[list[tuple[re.Pattern[str], str]], list[tuple[re.Pattern[str], str]]]:
    """(KEYS, COMMENTS): the template TEXT's lines naming {envdir} in a numbered role's
    section, as patterns of the file's lines, each with its role: a `KEY = VALUE{envdir}`
    line with one {n} in VALUE, and a comment with one {n} before {envdir}."""
    res: list[tuple[re.Pattern[str], str]]
    cres: list[tuple[re.Pattern[str], str]]
    res, cres, edrole = [], [], ""  # (pattern, role)
    for line in text.split("\n"):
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
                cres.append((re.compile("((# )?(%s))([^/%s#]+)(.*)" % (syntax.value_pattern(before), T.SPACE), re.S), edrole))
            continue
        if "=" not in before:
            continue
        k, v = before.split("=", 1)
        k, v = k.strip(T.SPACE), v.lstrip(T.SPACE)
        if "{" in k or v.count("{n}") != 1:
            continue
        res.append((re.compile("((# )?%s*%s%s*=%s*(%s))([^/%s#]+)(.*)" % (T.S, re.escape(k), T.S, T.S, syntax.value_pattern(v), T.SPACE), re.S), edrole))
    return res, cres


def _first(pats: list[tuple[re.Pattern[str], str]], line: str) -> tuple[re.Match[str], str] | tuple[None, None]:
    """The first of PATS, (pattern, role) pairs, LINE matches: (match, role); (None, None)."""
    for pat, role in pats:
        if m := pat.fullmatch(line):
            return m, role
    return None, None


def _built(path: StrPath | None) -> bool:
    """Is a conda environment built at PATH (a str or a Path)? None, no environment, reads
    /conda-meta, as the engine's `[[ -d "$envpath/conda-meta" ]]` read an empty one."""
    return os.path.isdir(f"{path or ''}/conda-meta")


def conda_base(run: Run) -> tuple[str, list[str]]:
    """The base that applies to a bare name (#432): the one the model's roles launch with,
    the file's [conda] base included, asked of the engine (_as_init_conda_base, with net's
    parse): each role this --init writes a [conda...] section for, one instance of a
    numbered or globbed one, and every instance the file has a section of (but one a
    given count removes). Two bases for them refuse a bare name; a path, or the file's
    own environment, takes the base silently. (BASE, INSTANCES): the file's base for them
    ("": none), and those instances."""
    e = run.environment
    if not e.env or not os.path.isfile(run.df):
        return "", []
    call = _conda_instances(run.tpl, run.df)
    quiet = "/" in e.env or bool(e.envfile)
    st, f = run.engine.ask("conda-base", "1" if e.shared else "0", str(run.df), run.model, e.env, *call, quiet=quiet)
    if st and not quiet:
        raise Refused(st)
    return (f[0] if f else ""), call


def _conda_instances(tpl: Template, df: pathlib.Path) -> list[str]:
    """The instances the template TPL's [conda...] sections cover, for the base they launch
    with: one of each role with an instance (`NAME-1` of a numbered one), and each numbered
    instance the file DF has a [conda:...] section of, but one a given count removes."""
    call: list[str] = []
    cglobs: list[str]
    cof, cglobs = False, []
    for head in tpl.heads:
        h = head.split("]", 1)[0]
        if h == "[conda":
            cof = True
        elif h.startswith("[conda:"):
            cglobs.append(h[7:].replace("{n}", "1"))
    try:
        dflines, unread = core.read_lines(df), None
    except OSError as err:  # each of the engine's sed reads said so, and found nothing
        dflines, unread = [], os.strerror(err.errno)  # type: ignore[arg-type]  # OSError.errno may be None
    for rn in tpl.roles:
        if tpl.count[rn] <= 0:
            continue
        ci = rn + "-1" if tpl.kind[rn] == "multi" else rn
        if not (cof or any(T.fnmatch(ci, g) for g in cglobs)):
            continue
        call.append(ci)
        if tpl.kind[rn] == "multi":
            if unread:
                core.say("sed: can't read %s: %s\n" % (df, unread))
            pat = re.compile(r"^%s*\[%s*conda%s*:%s*(%s-[0-9][0-9]*)%s*\]" % (T.S, T.S, T.S, T.S, re.escape(rn), T.S))
            found = T.collated([m.group(1) for m in map(pat.match, dflines) if m], unique=True)
            for cn in found:
                if cn == ci or (rn in tpl.given and int(cn.rsplit("-", 1)[1]) > tpl.count[rn]):
                    continue
                call.append(cn)
    return call


def conda(run: Run, icb_base: str) -> None:
    """The conda base that applies (_as_conda_mode, given ICB_BASE, the file's base for
    these roles), asked of the engine, which says its own warnings: the mode, what said
    so, the host's base; agent-sandbox's conda root, its micromamba's directory, and the
    name's prefix under the root."""
    e = run.environment
    name = e.env if e.env and "/" not in e.env else ""
    st, f = run.engine.ask("conda", icb_base, name, str(run.proj), env=e.query_env)
    if st != 0 or len(f) < 6:
        raise Refused(1)
    e.mode, e.mode_src, e.hbase, e.croot, e.mmbin, e.sbprefix = f[:6]


def record_base(run: Run, call: list[str]) -> None:
    """The base recorded (T57): whenever this --init resolves a bare name, or is given a
    base, `base = X` goes beside the environment's prefix in each of the model's [conda...]
    sections that has one. Given a base, a base line of the file's for one of the model's
    roles (its instances CALL) with the other one refuses the run: --init never changes a
    base line."""
    e = run.environment
    e.cbrec = ""
    if not e.env or not (e.cbx or ("/" not in e.env and not e.envfile)):
        return
    c = False
    for x in run.tpl.text.split("\n"):
        if x.startswith("["):
            c = x.startswith(("[conda]", "[conda:"))
        if c and syntax.ENVPATH_PREFIX.match(x):
            e.cbrec = e.mode
            break
    if not (e.cbx and e.cbrec and os.path.isfile(run.df)):
        return
    other = [d for g, (v, d) in syntax.section_lines(run.df, "base") if v != e.cbrec and any(T.fnmatch(r, g) for r in call)]
    if other:
        raise Refused(2, "--init: %s: .agent-sandbox has a base line that gives roles of model '%s' the other conda base, and --init never changes a base line; nothing was written -- edit it or remove it, then %s --trust, or run --init with that base. The line%s:" % (
            e.cbsay, T.basename(run.model), run.invoked, "s" if len(other) > 1 else ""), body=T.indented(other))


def prefix(run: Run) -> None:
    """The environment's prefix, for {envpath}: a path as given; a name under the conda
    base that applies (the host's base, <base>/envs/NAME, or agent-sandbox's conda root, in
    this project's own directory there); the file's own (#427) as the file has it. Refused:
    a shared name under the root (it cannot say whose), a prefix under the other base than
    the one recorded, one too long for conda, and an environment that is not there (but a
    setup role's, made empty below)."""
    e = run.environment
    env = e.env
    e.envpath, base = None, "/"
    if env and "{envpath}" in run.tpl.text:
        if "/" in env:
            e.envpath = T.realpath_s(str(run.proj), env)
        else:
            base, e.envpath = e.hbase, e.hbase + "/envs/" + env
            if e.mode == "sandbox":
                base, e.envpath = e.croot, e.sbprefix
                if e.shared and not e.envfile:
                    raise Refused(1, "--init: --shared-env %s: under agent-sandbox's conda root each project's environments are its own, %s/envs/<project>-<hash>/<name> (%s is this project's %s), so a name cannot say whose: give the other project's environment by its path, --shared-env %s/envs/<project>-<hash>/%s" % (
                        env, run.tilde(base), run.tilde(e.envpath), env, run.tilde(base), env))
        if e.envfile:
            e.envpath, base = e.envfile, "/"
        if e.cbrec:
            cbo = ""
            if e.cbrec == "host" and e.croot and e.envpath.startswith(e.croot + "/envs/"):
                cbo = "agent-sandbox's conda root, %s/envs/, where the sandbox base keeps its environments" % run.tilde(e.croot)
            elif e.cbrec == "sandbox" and e.hbase and e.envpath.startswith(e.hbase + "/envs/"):
                cbo = "the host's conda base, %s/envs/" % run.tilde(e.hbase)
            if cbo:
                other = "sandbox" if e.cbrec == "host" else "host"
                raise Refused(2, "--init: %s: the environment's prefix, %s, is under %s -- not an environment of the %s base, which every role would launch under; nothing was written -- run --init with --conda-base %s, or give an environment of the %s base" % (
                    e.cbsay or "conda base " + e.cbrec, run.tilde(e.envpath), cbo, e.cbrec, other, e.cbrec))
        if run.engine.ask("prefix", e.envpath, "--init: --env " + env)[0] != 0:
            raise Refused(1)
        built = _built(e.envpath)
        if e.shared and not built:
            raise Refused(1, "--init: --shared-env %s: no conda environment at %s -- an environment another project owns is built there, by that project, not here" % (env, e.envpath))
        if not built and (not run.tpl.setup or not base):
            raise Refused(1, "--init: --env %s: no conda environment at %s" % (env, e.envpath))
    # {editable} (#268): the sources of its editable installs outside this project
    e.editable = []
    if _built(e.envpath):
        proj = str(run.proj)
        _, sources = run.engine.ask("editable", e.envpath or "")  # none: "", as the engine was asked
        e.editable = [s for s in sources if s and s != proj and not s.startswith((os.path.join(proj, ""), (e.envpath or "") + "/"))]
