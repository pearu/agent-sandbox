"""The environment an --init writes into the file (#268, #389, #427, #432, T57): its name
(--env, --shared-env, or the file's), its prefix for {envpath}, the conda base it is
resolved under and recorded beside it, its directory in each Implementer's clone
({envdir}), and the sources of its editable installs ({editable}).

The conda rules are net's, in bash until Stage 5a: the base that applies, the host's
base, the conda root, a name's prefix under it, the prefix's length check and the editable
sources are asked of the engine (core.Engine), never decided here."""

from __future__ import annotations

import dataclasses
import os
import pathlib
import re
import types
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, StrPath, policy, syntax, text as T
from ..core.document import Document, Line, Section
from . import plan, rerun
from .render import EnvDirs
from .template import Template
from .writer import in_project
from .record import name_of, run_dir

if TYPE_CHECKING:
    from . import Run
    from .handover import Handover


@dataclasses.dataclass(frozen=True)
class Conda:
    """The conda base that applies, as the engine's `conda` query answers it
    (_as_conda_mode, _as_conda_root, _as_micromamba_bin, _as_sandbox_env_prefix): the mode
    (host or sandbox), what said so, the host's base; agent-sandbox's conda root, its
    micromamba's directory, and the name's prefix under the root."""

    mode: str
    mode_src: str
    hbase: str
    croot: str
    mmbin: str
    sbprefix: str


@dataclasses.dataclass(frozen=True)
class Given:
    """The environment as given (_env_given, envs.given): its NAME, --env's or
    --shared-env's NAME or PATH, or the file's; whether it is another project's (SHARED);
    the prefix the file has when the run took it from there (FILE_PREFIX; "": the flags
    gave it); the conda base given for it (BASE: host or sandbox, "": none), what gave it
    (BASE_SAID), and what the engine's queries take for it (QUERY_ENV, read-only); and
    whether it is the default of a first --init (DEFAULT, T77)."""

    name: str
    shared: bool
    file_prefix: str
    base: str
    base_said: str
    query_env: Mapping[str, str]
    default: bool = False


@dataclasses.dataclass(frozen=True)
class Resolved:
    """The environment resolved (_env_resolved, envs.resolve), whole: as GIVEN; the conda
    base that applies (CONDA); the base recorded beside its prefix (RECORDED_BASE, T57;
    "": none recorded); its PREFIX, for {envpath} -- None where the template names no
    {envpath}: a "none", not a "not yet"; and its EDITABLE installs' sources outside the
    project ({editable}, #268)."""

    given: Given
    conda: Conda
    recorded_base: str
    prefix: str | None
    editable: tuple[str, ...]


def instance_number(en: str) -> tuple[int, str, str]:
    """An instance's name ROLE-N in D2's order: by its number N, then N as written, then
    the name."""
    n = en.rsplit("-", 1)[1]
    return int(n), n, en


def _owned(doc: Document, mpats: list[str]) -> Iterator[Section]:
    """The sections of DOC that a model with the role patterns MPATS owns, by name (T68,
    the user's decision of 381/383): its role suffix is one of MPATS, or a name one of them
    matches (rerun.owns). An unsuffixed section, and `default` (the unnamed role's), belong
    to no model."""
    return (s for s in doc.sections if s.header is not None and s.glob not in ("*", "default") and rerun.owns(s.glob, mpats))


def _lines(doc: Document) -> Iterator[Line]:
    """Each item and comment line of DOC, in the file's order, whatever its section: no
    header, no @owner line. For the readers that read the file's lines whole, a comment
    included: env_dirs (the commented-out lines --init wrote without an environment, T68's
    L2), and _default's marks (T68's L1), until A.4."""
    for s in doc.sections:
        yield from s.lead
        yield from (x for x in s.body if isinstance(x, Line))


def _from_file(engine: core.Engine, proj: pathlib.Path, model: str, here: str, tpl_path: str, doc: Document) -> list[tuple[str, str, bool]]:
    """A re-run with neither --env nor --shared-env takes the environment, and its kind,
    from what the file declares in this model's sections (#427): the file is the policy the
    user approved, DOC as read (Run._read). [(NAME, PREFIX, SHARED)], or none. Read from
    the items of the sections the model owns (_owned, by name, with the template's role
    patterns):
      - the prefix: the absolute `prefix` of their [conda:GLOB] sections; none is no
        environment (an unsuffixed [conda], --no-env's record among them, is no model's);
      - the kind: the template's lines naming {envpath} or {envdir} that only `#@own`
        writes or only `#@shared` writes, as the items have them; with neither, own when
        no own line exists, shared when no shared line does;
      - the name: the value a line written with {env} has, when it names the prefix as
        --env would; else the prefix's basename when that names it; else the prefix.
    Two prefixes, both kinds, or no telling the kind: said, and 2 -- nothing is written.
    HERE: the run's directory, which names the model (record.name_of)."""
    mb = name_of(model, here)
    if not any(s.base == "conda" and s.glob not in ("*", "default") for s in doc.sections):
        return []  # no section of the kind a model owns, so no template to read for its patterns
    tpl = Template(model, tpl_path, False)
    tpl.parse()
    tilde: list[str]
    pfx: dict[str, list[str]]
    tilde, pfx = [], {}
    lines: list[tuple[int, str]]
    lall: list[str]
    lines, lall = [], []  # (no, an item as the parser reads it); every header and item squeezed, its comment kept
    for s in _owned(doc, plan.role_patterns(tpl)):
        assert s.header is not None  # _owned yields sections with a header
        lall.append(_squeezed(s.header.edged))
        for x in s.items():
            n = _squeezed(x.norm)
            lines.append((x.number, n))
            lall.append(_squeezed(x.edged))
            if s.base == "conda" and x.key == "prefix":
                v = x.value
                # --init writes {envpath} absolute and compares the prefix as written, so a `~`
                # is one it can neither read nor keep
                if v == "~" or v.startswith("~/"):
                    tilde.append("line %d: %s" % (x.number, n))
                elif v.startswith("/"):
                    pfx.setdefault(v.rstrip("/") or "/", []).append("line %d: %s" % (x.number, n))
    if tilde:
        raise Refused(2, "--init: .agent-sandbox's model '%s' lines spell the environment's prefix with '~', and --init writes and compares a prefix as the absolute path; nothing was written -- spell it as the absolute path, then run --init again:" % mb,
                      body=T.indented(tilde))
    if not pfx:
        return []
    if len(pfx) > 1:
        found = sorted((x for v in pfx.values() for x in v), key=lambda x: int(x.split(" ", 2)[1][:-1]))
        raise Refused(2, "--init: .agent-sandbox's model '%s' lines name %d environments, and --init cannot tell which is this project's; nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's):" % (mb, len(pfx)),
                      body=T.indented(found))
    (p,) = pfx
    traw = core.read_lines(tpl_path)
    shared = _is_shared(traw, lines, p, mb)
    # the name --env was given: as a line written with {env} has it, when that names it;
    # else the prefix's basename, when that does; else the prefix
    cands = []
    for line in traw:
        line = line.removeprefix("#@own ").removeprefix("#@shared ")
        if "{env}" in line and not line.startswith("#@"):
            r = _pattern(line, p)
            cands += [m.group(1) for m in map(r.fullmatch, lall) if m]
    cands.append(pathlib.PurePath(p).name)
    env = _env_name(engine, proj, p, cands)
    core.msg("--init: the environment from .agent-sandbox's model '%s' lines: %s %s%s" % (
        mb, "--shared-env" if shared else "--env", env, "" if env == p else " (%s)" % p))
    return [(env, p, shared)]


def _env_name(engine: core.Engine, proj: pathlib.Path, p: str, cands: list[str]) -> str:
    """The first of CANDS that --env would resolve to the prefix P, else P: a path by its
    real path; a name under the host's conda base or agent-sandbox's conda root, each
    name's prefix asked of the engine once for all."""
    names = [c for c in cands if "/" not in c]
    st, f = engine.ask("conda-names", str(proj), *names)
    hb, under = ("", {}) if st != 0 or not f else (f[0], dict(zip(names, f[1:])))
    for c in cands:
        if "/" in c:
            if T.realpath_s(str(proj), c) == p:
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


def _squeezed(text: str) -> str:
    """TEXT's words joined by one space, its edges gone: split on the launch's blank (T.S),
    as the parser reads the file -- a no-break space or U+3000 stays inside a word, as in
    the path a file's line names (T88)."""
    return " ".join(w for w in re.split(T.S, text) if w)


def _norm(line: str) -> str:
    """A template's line as the parser would read it, its blanks squeezed: no comment, none
    around it."""
    return _squeezed(syntax.norm(line))


def _pattern(line: str, p: str) -> re.Pattern[str]:
    """A line of the template as a pattern: {envpath} P, {env} a word captured, {n}
    digits, any other placeholder a word without a slash (_ief_ere)."""
    out = []
    for i, part in enumerate(re.split(r"(\{[a-z]*\})", _squeezed(line))):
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


def given(run: Run) -> Given | None:
    """The environment as given (_env_given): --env or --shared-env, or with neither the
    file's own (#427, _from_file, from run.doc, the file as read); and the
    conda base given for it (T57): --conda-base X, as AGENT_SANDBOX_CONDA_BASE makes it, or
    that variable itself; with none of these, a first --init's default (T77, _default:
    --env <project>-dev --conda-base sandbox). None: no environment, and --conda-base with
    none is refused."""
    h, environ = run.h, run.environ
    if h.no_env:
        return None  # what the file holds is the removal's (noenv.held, T78)
    found = [(h.env, "", h.shared)] if h.env else _from_file(run.engine, run.proj, run.model, run.here, run.tpl_path, run.doc)
    if not found:
        default = _default(h, run.environ, run.doc, run.tpl_path, run.proj)
        if default:
            core.msg("--init: no environment given, and nothing names a conda base: the default, --env %s --conda-base sandbox (this project's own; --env NAME for another, --no-env for none)" % default)
            return Given(default, False, "", "sandbox", "the default", types.MappingProxyType({"AGENT_SANDBOX_CONDA_BASE": "sandbox"}), True)
    base, said, query = "", "", {}
    if h.cbase_set:
        if h.cbase not in ("host", "sandbox"):
            raise Refused(2, "--init: --conda-base '%s': the base is host or sandbox" % h.cbase)
        if not found:
            raise Refused(2, "--init: --conda-base %s: no environment for it to apply to -- give one with --env NAME or --shared-env NAME; nothing was written" % h.cbase)
        have = environ.get("AGENT_SANDBOX_CONDA_BASE", "")
        if have and have != h.cbase:
            raise Refused(2, "--init: --conda-base %s and AGENT_SANDBOX_CONDA_BASE=%s name two conda bases for one environment; nothing was written -- unset the variable, or give both the same base" % (h.cbase, have))
        base, said, query = h.cbase, "--conda-base " + h.cbase, {"AGENT_SANDBOX_CONDA_BASE": h.cbase}
    elif found and environ.get("AGENT_SANDBOX_CONDA_BASE", "") in ("host", "sandbox"):
        base = environ["AGENT_SANDBOX_CONDA_BASE"]
        said = "AGENT_SANDBOX_CONDA_BASE=" + base
    if not found:
        return None
    ((name, file_prefix, shared),) = found
    return Given(name, shared, file_prefix, base, said, types.MappingProxyType(query))


# --no-env's record (T77, the user's word of 351): the project chose no environment, `-` as
# the environment's prefix, read by a launch as none; the default's sign, as any active
# [conda] section is; an --init that gives an environment removes it (writes, rerun)
NO_ENV_RECORD = "# the project's environment: none (asb --init --no-env); asb --init --env NAME gives it one\n[conda]\nprefix = -\n"


def has_no_env_record(doc: Document) -> bool:
    """Has the file read (DOC) --no-env's record, an active [conda] `prefix = -`?"""
    return any(s.name == "conda" and any(x.key == "prefix" and x.value == "-" for x in s.items()) for s in doc.sections)


def _default(h: Handover, environ: Mapping[str, str], doc: Document, tpl_path: str, proj: pathlib.Path) -> str:
    """A first --init's default environment (T77, the user's rulings of 433, 435 and 445):
    its name, <project>-dev (default_name), when nothing this project's user specified
    gives or names one (the user's word, inbox 351: the command line, the variable, the
    dot-file) -- no --env, --shared-env, --conda-base or --no-env; no
    AGENT_SANDBOX_CONDA_BASE, at any value; no [conda] section in the file, any model's --
    for a model that names {envpath} and has a setup role to build it, on its first run in
    this file (no section it owns, _owned; and, until A.4 drops the marks (T68's Q-a), no
    mark naming it). The install's answer (~/.config/agent-sandbox/conda) is the machine's,
    not the project's: no sign. H: the hand-over; ENVIRON: the run's; DOC: the file as read
    (no file: an empty one); TPL_PATH: the model's template. "": no default."""
    if h.no_env or h.cbase_set or environ.get("AGENT_SANDBOX_CONDA_BASE", ""):
        return ""
    if any(s.header is not None and s.base == "conda" for s in doc.sections):
        return ""
    tpl = Template(h.model, tpl_path, False)
    tpl.parse()
    if "{envpath}" not in tpl.text or not tpl.setup:
        return ""
    if any(_owned(doc, plan.role_patterns(tpl))):
        return ""
    # the legacy half, until A.4 drops the marks (T68's Q-a): a mark naming the model
    here = run_dir(environ, str(proj))
    mb = name_of(h.model, here)
    if any((m := syntax.mark_model(x.text)) is not None and name_of(m, here) == mb for x in _lines(doc)):
        return ""
    return default_name(proj.name)


def default_name(basename: str) -> str:
    """The default environment's name for a project directory named BASENAME (T77's Q-4):
    its word characters, `.` and `-` kept, each run of any other one `-`, a `.` or `-` at
    its start and a `-` at its end gone, then `-dev`. Refused (2) when nothing is left."""
    x = re.sub(r"[^\w.-]+", "-", basename).lstrip(".-").rstrip("-")
    if not x:
        raise Refused(2, "--init: no default environment: the project's directory name, %r, has nothing an environment's name keeps; nothing was written -- give one with --env NAME, or --no-env" % basename)
    return x + "-dev"


def env_dirs(run: Run, doc: Document, shared: bool) -> EnvDirs:
    """{envdir} (#389): the environment's directory in each clone, per instance. A line the
    template names {envdir} in as `KEY = VALUE{envdir}`, in a numbered role's section with
    {n} in VALUE, records it for that instance in the file: the first active one, else the
    first commented out; a re-run keeps each one's. A new instance's texts take
    --env-dir's, else the lowest instance's, else .env; every other text the name all of
    them share, or ENVDIR when they differ. --env-dir DIR renames an instance's lines
    (commented out or not, and the template's comments naming it) where no environment is
    built at any name its lines have; one built there refuses the run: --init never moves
    an environment. DOC: the file as read (Run._read; no file: an empty one), each of its
    items and comment lines read whole, whatever its section (_lines); SHARED: the
    environment given is another project's. The clones' directories are the template's and
    the file's, with an environment or without one."""
    h = run.h
    r = EnvDirs()
    if h.envdir_set:
        _refuse_env_dir(h.envdir, shared)
    res, cres = _env_dir_lines(run.tpl.text)
    r.roles.update(role for _, role in res)
    if h.envdir_set and not res:
        raise Refused(2, "--init: --env-dir: model '%s' has no clone environments to name" % run.model)
    edn: dict[str, str]
    edall: dict[str, list[str]]
    edn, edall = {}, {}  # each instance's name; every name its lines have
    if res:
        act = set()
        named: dict[str, str] = {}  # an instance's name as a comment names it, for one with no line
        for x in _lines(doc):
            m, role = _first(res, x.text)
            if m:
                en = "%s-%s" % (role, m.group(4))
                edall.setdefault(en, []).append(m.group(3) + m.group(5))
                if not m.group(2) and en not in act:
                    edn[en] = m.group(5)
                    act.add(en)
                elif not edn.get(en):
                    edn[en] = m.group(5)
            elif (c := _first(cres, x.text))[0] is not None:
                # the comment naming it (`... # its clone's tree, with its .env`): the one
                # record of an instance's name in a file written without an environment,
                # which has no line of it since T83(b) (it had one commented out)
                cm, crole = c
                assert cm is not None and crole is not None
                en = "%s-%s" % (crole, cm.group(4))
                named.setdefault(en, cm.group(5))
        for en, name in named.items():
            if not edn.get(en):
                edn[en] = name
                edall.setdefault(en, []).append(name)
    if h.envdir_set:
        envdir = h.envdir
    elif edn:
        envdir = edn[min(edn, key=instance_number)]
    else:
        envdir = ".env"
    for en in sorted(edn, key=instance_number):
        r.of[en] = edn[en]
        if not h.envdir_set or edn[en] == envdir:
            # a name the file gives, kept: held to --env-dir's rule, as the file's (2), before
            # plan.outputs would call its `..` the model's (T76)
            if edn[en] in (".", "..", ".git"):
                raise Refused(2, "--init: .agent-sandbox gives %s's environment directory as '%s' (%s): a directory name, not '.', '..' or '.git'; nothing was written -- correct its lines, or run --init with --env-dir NAME, which renames them" % (
                    en, edn[en], " ".join(sorted(set(edall[en])))))
            continue
        for q in edall[en]:
            if _built(in_project(run.proj, q)):
                raise Refused(2, "--init: --env-dir %s: %s's environment is built at %s, a name .agent-sandbox has for it, and --init never moves an environment -- run it without --env-dir (each clone keeps its name), or move that environment and its lines yourself first" % (envdir, en, q))
        r.of[en] = envdir
        r.renamed.append(en)
    r.envdir = envdir
    r.common = "ENVDIR" if any(v != envdir for v in r.of.values()) else envdir
    r.pats = (tuple(res), tuple(cres))
    return r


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
                cres.append((re.compile("(%s*(# )?(%s))([^/%s#]+)(.*)" % (T.S, syntax.value_pattern(before), T.SPACE), re.S), edrole))
            continue
        if "=" not in before:
            continue
        k, v = before.split("=", 1)
        k, v = k.strip(T.SPACE), v.lstrip(T.SPACE)
        if "{" in k or v.count("{n}") != 1:
            continue
        # blanks allowed before a `# `: --init's layout indents a section's lines (T83)
        res.append((re.compile("(%s*(# )?%s*%s%s*=%s*(%s))([^/%s#]+)(.*)" % (T.S, T.S, re.escape(k), T.S, T.S, syntax.value_pattern(v), T.SPACE), re.S), edrole))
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


def conda_base(run: Run, g: Given, doc: Document, text: str) -> tuple[str, list[str]]:
    """The base that applies to a bare name (#432): the file's [conda] base as the launches
    of the model's roles take it, the role's own section's over the file's. The roles: each
    this --init writes a [conda...] section for, one instance of a numbered or globbed one,
    and every instance the file has a section of (but one a given count removes). Two bases
    for them refuse a bare name, 2, naming the lines; a path, or the file's own environment,
    takes the engine's default silently. (BASE, INSTANCES): the file's base for them, as
    written ("": none), and those instances. G: the environment given; DOC and TEXT: the
    file as read (Run._read), which exists."""
    call = _conda_instances(run.tpl, doc)
    p = policy.read(text)
    if not call:  # the file's own line, whatever a role's says
        own = [e.value for e in p.everyone().entries if (e.section, e.glob, e.key) == ("conda", "*", "base")]
        return (own[-1] if own else ""), call
    held = {r: p.for_role(r).one("conda", "base") for r in call}
    raw = {r: "" if e is None else e.value for r, e in held.items()}
    if len(set(raw.values())) == 1:
        return raw[call[0]], call
    # two spellings of one base (a name that is none, which the engine ignores) are one
    mode: dict[str, str] = {}
    for v in dict.fromkeys(raw.values()):
        st, f = run.engine.ask("conda", v, quiet=True)
        if st or not f:
            raise Refused(1)
        mode[v] = f[0]
    roles: dict[str, list[str]] = {}
    for r in call:
        roles.setdefault(mode[raw[r]], []).append(r)
    if len(roles) == 1:
        return raw[call[0]], call
    if "/" in g.name or g.file_prefix:
        return "", call
    flag = "--shared-env" if g.shared else "--env"
    raise Refused(2, "--init: %s %s: .agent-sandbox gives the roles of model '%s' two conda bases -- %s -- and one name cannot name one environment under both; nothing was written -- give the environment by its path, %s PATH, or make the base lines agree. The [conda] base lines:" % (
        flag, g.name, os.path.basename(run.model), ", ".join("%s for %s" % (m, " ".join(rs)) for m, rs in roles.items()), flag),
        body=T.indented([d for gl, _, d in _base_items(doc) if any(T.fnmatch(r, gl) for r in call)]))


def _conda_instances(tpl: Template, doc: Document) -> list[str]:
    """The instances the template TPL's [conda...] sections cover, for the base they launch
    with: one of each role with an instance (`NAME-1` of a numbered one), and each numbered
    instance the file DOC has a [conda:NAME-N] section of, but one a given count removes."""
    call: list[str] = []
    cglobs: list[str]
    cof, cglobs = False, []
    for head in tpl.heads:
        h = head.split("]", 1)[0]
        if h == "[conda":
            cof = True
        elif h.startswith("[conda:"):
            cglobs.append(h[7:].replace("{n}", "1"))
    for rn in tpl.roles:
        if tpl.count[rn] <= 0:
            continue
        ci = rn + "-1" if tpl.kind[rn] == "multi" else rn
        if not (cof or any(T.fnmatch(ci, g) for g in cglobs)):
            continue
        call.append(ci)
        if tpl.kind[rn] == "multi":
            inst = re.compile(r"%s-[0-9]+" % re.escape(rn))
            found = sorted({s.glob for s in doc.sections if s.base == "conda" and inst.fullmatch(s.glob)}, key=instance_number)
            for cn in found:
                if cn == ci or (rn in tpl.given and int(cn.rsplit("-", 1)[1]) > tpl.count[rn]):
                    continue
                call.append(cn)
    return call


def conda(engine: core.Engine, proj: pathlib.Path, g: Given, icb_base: str) -> Conda:
    """The conda base that applies to the environment G (_as_conda_mode, given ICB_BASE,
    the file's base for these roles) in the project PROJ, asked of the ENGINE, which says
    its own warnings."""
    name = g.name if "/" not in g.name else ""
    st, f = engine.ask("conda", icb_base, name, str(proj), env=g.query_env)
    if st != 0 or len(f) < 6:
        raise Refused(1)
    return Conda(*f[:6])


def record_base(tpl_text: str, name: str, invoked: str, g: Given, c: Conda, call: list[str], doc: Document) -> str:
    """The base recorded (T57): whenever this --init resolves a bare name, or is given a
    base, `base = X` goes beside the environment's prefix in each of the model's [conda...]
    sections that has one. Given a base, a base line of the file's for one of the model's
    roles (its instances CALL) with the other one refuses the run: --init never changes a
    base line. G: the environment given, C: the conda base that applies, TPL_TEXT: the
    template's, DOC: the file as read (Run._read; no file: an empty one). The base
    recorded, "" for none."""
    rec = ""
    if not (g.base or ("/" not in g.name and not g.file_prefix)):
        return rec
    inconda = False
    for x in tpl_text.split("\n"):
        if x.startswith("["):
            inconda = x.startswith(("[conda]", "[conda:"))
        if inconda and syntax.ENVPATH_PREFIX.match(x):
            rec = c.mode
            break
    if not (g.base and rec):
        return rec
    other = [d for gl, v, d in _base_items(doc) if v != rec and any(T.fnmatch(r, gl) for r in call)]
    if other:
        raise Refused(2, "--init: %s: .agent-sandbox has a base line that gives roles of model '%s' the other conda base, and --init never changes a base line; nothing was written -- edit it or remove it, then %s --trust, or run --init with that base. The line%s:" % (
            g.base_said, name, invoked, "s" if len(other) > 1 else ""), body=T.indented(other))
    return rec


def _base_items(doc: Document) -> list[tuple[str, str, str]]:
    """(GLOB, VALUE, `line N, in [S]: LINE`) of each `base` item of DOC's [conda] and
    [conda:GLOB] sections (GLOB `*` for [conda]), in order; a [conda:GLOB] whose glob has an
    extended pattern refused (syntax.no_extglob), at its header, as the file is read."""
    out = []
    for s in doc.sections:
        if s.base != "conda":
            continue
        if s.header is not None and ":" in s.name:
            syntax.no_extglob(s.glob, ".agent-sandbox, line %d, section [%s]" % (s.header.number, s.name))
        out += [(s.glob, x.value, "line %d, in [%s]: %s" % (x.number, s.name, x.norm)) for x in s.items() if x.key == "base"]
    return out


def _default_prefix_usable(p: str, name: str) -> None:
    """The default environment's prefix P is one --init can make an environment at (T77's
    Q-2): nothing there, a directory that is empty or a built environment. A file, a link
    or another directory there is refused (2) before anything is written."""
    what = ""
    if os.path.islink(p):
        what = "a symbolic link"
    elif os.path.lexists(p) and not os.path.isdir(p):
        what = "a file"
    elif os.path.isdir(p) and os.listdir(p) and not _built(p):
        what = "a directory that is no conda environment"
    if what:
        raise Refused(2, "--init: the default environment %s's prefix, %s, is %s, where --init cannot make one; nothing was written -- give one with --env NAME, or --no-env" % (name, p, what))


def resolve(run: Run, g: Given, c: Conda, recorded: str) -> Resolved:
    """The environment G resolved, under the conda base C, its base RECORDED beside the
    prefix: its prefix, for {envpath} -- a path as given; a name under the conda base that
    applies (the host's base, <base>/envs/NAME, or agent-sandbox's conda root, in this
    project's own directory there); the file's own (#427) as the file has it -- and its
    editable installs' sources. Refused: a shared name under the root (it cannot say
    whose), a prefix under the other base than the one recorded, one too long for conda,
    and an environment that is not there (but a setup role's, made empty below)."""
    env, envpath, base = g.name, None, "/"
    if "{envpath}" in run.tpl.text:
        if "/" in env:
            p = T.realpath_s(str(run.proj), env)
        else:
            base, p = c.hbase, c.hbase + "/envs/" + env
            if c.mode == "sandbox":
                base, p = c.croot, c.sbprefix
                if g.shared and not g.file_prefix:
                    raise Refused(1, "--init: --shared-env %s: under agent-sandbox's conda root each project's environments are its own, %s/envs/<project>-<hash>/<name> (%s is this project's %s), so a name cannot say whose: give the other project's environment by its path, --shared-env %s/envs/<project>-<hash>/%s" % (
                        env, run.tilde(base), run.tilde(p), env, run.tilde(base), env))
        if g.file_prefix:
            p, base = g.file_prefix, "/"
        if g.default:
            _default_prefix_usable(p, env)
        if recorded:
            cbo = ""
            if recorded == "host" and c.croot and p.startswith(c.croot + "/envs/"):
                cbo = "agent-sandbox's conda root, %s/envs/, where the sandbox base keeps its environments" % run.tilde(c.croot)
            elif recorded == "sandbox" and c.hbase and p.startswith(c.hbase + "/envs/"):
                cbo = "the host's conda base, %s/envs/" % run.tilde(c.hbase)
            if cbo:
                other = "sandbox" if recorded == "host" else "host"
                raise Refused(2, "--init: %s: the environment's prefix, %s, is under %s -- not an environment of the %s base, which every role would launch under; nothing was written -- run --init with --conda-base %s, or give an environment of the %s base" % (
                    g.base_said or "conda base " + recorded, run.tilde(p), cbo, recorded, other, recorded))
        if run.engine.ask("prefix", p, "--init: --env " + env)[0] != 0:
            raise Refused(1)
        built = _built(p)
        if g.shared and not built:
            raise Refused(1, "--init: --shared-env %s: no conda environment at %s -- an environment another project owns is built there, by that project, not here" % (env, p))
        if not built and (not run.tpl.setup or not base):
            raise Refused(1, "--init: --env %s: no conda environment at %s" % (env, p))
        envpath = p
    editable = editable_sources(run.engine, run.proj, envpath) if _built(envpath) else ()
    return Resolved(g, c, recorded, envpath, editable)


def editable_sources(engine: core.Engine, proj: pathlib.Path, envpath: str | None) -> tuple[str, ...]:
    """{editable} (#268): the sources of the editable installs of the environment built at
    ENVPATH, outside the project PROJ and the environment, asked of the ENGINE."""
    p = str(proj)
    _, sources = engine.ask("editable", envpath or "")  # none: "", as the engine was asked
    return tuple(s for s in sources if s and s != p and not s.startswith((os.path.join(p, ""), (envpath or "") + "/")))
