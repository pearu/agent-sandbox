"""--init: a project's files from a development model (#225).

A model is data (models/README.md): a dot-file template whose role-suffixed sections
declare the roles, a purpose file per role, and a coord index. --init renders them for
this project with the counts given (one of each by default), makes a clone per instance
whose section says `#@ clone = TREE GITDIR BRANCH` (and an environment cloned from --env at
its `prefix`), creates every path the written file declares under .asb/, and keeps .asb/
out of git. Run again, a numbered role given no count keeps the instances the file has,
and one given N is set to 1..N: the missing added, those above N removed (never a clone or
a role's data). It adds a missing single role, updates a purpose file it wrote that nobody
changed since, and, with an environment, completes the environment's lines an --init
without one wrote commented out; nothing else that exists is touched. It approves nothing,
but through the review it runs after adding the environment's base lines to a file's
sections (T57). Models compose in one file (#267).

The engine parses the flags (cli) and hands them over as explicit arguments (handover);
a rule a bash module still owns is asked of the engine (core.Engine). go() is the run."""

from __future__ import annotations

import errno
import os
import pathlib
import re
import time
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, files, syntax, text as T
from ..core.document import Document
from ..core.external import git
from . import checks, envs, legacy, noenv, plan, purpose, report, rerun, writes
from .record import PATH as RECORD, Record, name_of, run_dir
from .handover import Handover
from .render import EnvDirs, Renderer
from .template import Template
from .writer import Writer

if TYPE_CHECKING:
    from .plan import Plan
    from .purpose import Purpose
    from .rerun import Drop, EnvLines, Existing

# what main() takes for the time a backup is named by: time.gmtime's form
type Clock = Callable[[], time.struct_time]


class Run:
    """One --init: the hand-over, the project, and what each phase finds. A value one
    module alone needs is that module's (a local, or its own object's field); a value
    the others give is computed where it is read (the properties)."""

    # the invocation (here): the hand-over, the process's environment, the project, the
    # home its paths are said under, the engine asked, and every write's one writer
    h: Handover
    environ: dict[str, str]
    proj: pathlib.Path  # the project: str() of it where its text is shown or handed on
    home: str
    engine: core.Engine
    writer: Writer
    # the model (_model, _template): its directory as given, and its template
    mdir: str
    tpl: Template
    # the project's .agent-sandbox, read once (_model): its text (None: no file), what
    # every phase before the writes reads of it; and its document (T68), for A.3
    dftext: str | None
    doc: Document
    # the record of the models --init has run here (record.py), read beside it (_model);
    # the model's role patterns, the setup role included (_composition); and the record
    # this run writes, if it writes (filled from the marks until A.4)
    record: Record
    mpats: list[str]
    record_after: Record
    untold: list[str]  # models the marks name whose patterns nothing tells (legacy.fill)
    # the environment (envs), in stages: as given (_env_given), then resolved
    # (_env_resolved), which carries the given one -- None: no environment; nothing reads
    # `given` after _env_resolved. The clones' environment directories (_template), the
    # template's and the file's, with an environment or without one. The renderer, made
    # once the environment is resolved
    given: envs.Given | None
    env: envs.Resolved | None
    # --no-env on a file whose model's sections hold an environment: the one it removes
    # (noenv, T78); None: none, or no --no-env
    unenv: noenv.Held | None
    dirs: EnvDirs
    render: Renderer
    # the plan (_plan_changes): the file as an earlier --init left it (rerun), the
    # environment's lines its sections lack (T83(b)), the plan of changes, the sections removed
    existing: Existing
    envlines: EnvLines
    plan: Plan
    drop: Drop
    composed: writes.Composed  # the run's edits of the file, as one document (T83)
    # the checks (_checks): the purpose files, and the paths the file declares under .asb/
    # (read from the file before anything is written, made after it is)
    purpose: Purpose
    decls: list[str]

    def __init__(self, h: Handover, environ: dict[str, str], cwd: str) -> None:
        self.h, self.environ = h, environ
        self.proj = pathlib.Path(cwd)
        self.home = environ.get("HOME", "")
        self.engine = core.Engine(h.engine, h.invoked, environ)
        self.writer = Writer(self.proj, environ)
        self.decls = []

    # derived: from the hand-over, the project and the model's directory

    @property
    def model(self) -> str:
        return self.h.model

    @property
    def here(self) -> str:
        """The run's directory as the shell names it (record.run_dir): a model's path is
        named against it (record.name_of)."""
        return run_dir(self.environ, str(self.proj))

    @property
    def invoked(self) -> str:
        return self.h.invoked

    @property
    def df(self) -> pathlib.Path:
        """The project's .agent-sandbox."""
        return self.proj / ".agent-sandbox"

    @property
    def mroot(self) -> pathlib.Path:
        """The model's directory, for a lookup (mdir: as given, for a path said)."""
        return pathlib.Path(self.mdir)

    @property
    def tpl_path(self) -> str:
        """The model's template, as given."""
        return self.mdir + "/agent-sandbox"

    def tilde(self, path: str) -> str:
        return core.tilde(path, self.home)

    def has(self, line: str) -> bool:
        """Has the file the section LINE heads (_init_has; a commented-out one is none,
        T83(b))? A section the file has is never written again: compared by its header
        alone."""
        hd = syntax.header(line)
        heads = self.existing.heads
        return bool(heads and hd and hd in heads)

    def trusted_now(self) -> bool:
        """Is the file as it is now the approved one (dotfile's rule, asked)?"""
        return self.engine.ask("trusted", str(self.proj))[0] == 0

    # The phases of the run, in go()'s order: each reads what the ones before it set.

    def _model(self) -> None:
        """The model: which template, and the dot-file, read once and validated."""
        h = self.h
        self._read()
        self.record = self._read_record()
        self.mdir = h.model if "/" in h.model else h.models_dir + "/" + h.model
        if not os.path.isfile(self.tpl_path):
            raise Refused(1, "--init: no model '%s' (%s not found). Shipped: %s" % (h.model, self.tpl_path, _models(self)))

    def _read(self) -> None:
        """.agent-sandbox, read once (A.2a, #523 part 3): everything the phases before the
        writes read of it is this text. A link, a file that is no regular file and one
        that cannot be read are refused, nothing written; so is one with a control
        character a launch and the review refuse (the engine's rule, asked of the text
        read); the problems of a file edited by hand (Document.problems) are said, and the
        run goes on: a launch reads the file the same way, and the review is the gate."""
        try:
            text = files.read_regular(self.df)
        except FileNotFoundError:
            self.dftext, self.doc = None, Document.new()
            return
        except files.NotRegular as e:
            raise Refused(2, "--init: .agent-sandbox is not a regular file (it is %s): replace it with one, or remove it, and run --init again; nothing was written" % e.what)
        except OSError as e:
            # A sandbox with the project read-write can make .agent-sandbox a link (to
            # ~/.bashrc, say) where there was none: asb never writes the policy through one.
            if e.errno == errno.ELOOP:
                raise Refused(2, "--init: .agent-sandbox is a symbolic link, and asb does not write through one: replace it with a regular file and run --init again")
            raise Refused(2, "--init: .agent-sandbox could not be read: %s; nothing was written" % (e.strerror or e))
        st, _ = self.engine.ask("clean", stdin=text)
        if st:
            raise Refused(2)
        self.dftext, self.doc = text, Document.parse(text)
        for p in self.doc.problems():
            core.msg("warning — .agent-sandbox, line %d: %s" % (p.line.number, p.what))

    def _read_record(self) -> Record:
        """.asb/init.models, read once beside .agent-sandbox, as it is (T81): none, an empty
        record; a link, a file that is no regular file, one that cannot be read and a line
        that is no model's are refused (2), nothing written."""
        try:
            text = files.read_regular(self.proj / RECORD)
        except FileNotFoundError:
            return Record()
        except files.NotRegular as e:
            raise Refused(2, "--init: %s is not a regular file (it is %s): replace it with one, or remove it, and run --init again; nothing was written" % (RECORD, e.what))
        except OSError as e:
            if e.errno == errno.ELOOP:
                raise Refused(2, "--init: %s is a symbolic link, and --init does not read or write through one: replace it with a regular file, or remove it, and run --init again; nothing was written" % RECORD)
            raise Refused(2, "--init: %s could not be read: %s; nothing was written" % (RECORD, e.strerror or e))
        return Record.parse(text)

    def _composition(self) -> None:
        """The file's composition, checked before the environment is asked for (T81): what
        an earlier --init left (read_file), whether this model ran here (the record, the
        marks, a file from before them), an old --init's unsuffixed block, and two models'
        role patterns (overlap); and the record this run writes, if it writes."""
        tpl = Template(self.model, self.tpl_path, False)  # shared=False: the setup role is the model's
        tpl.parse()
        self.mpats = [p for p in plan.role_patterns(tpl) if p != "default"]
        self.existing = ex = rerun.read_file(self.doc)
        # no environment yet: a header, as run.has compares it (no comment), names none; a
        # placeholder one, so a [conda] section's header is rendered too (T83(b): with none,
        # a [conda] section is none)
        r = Renderer(self.proj.name, self.home, "ENV", "ENVPATH")
        before = legacy.from_before_marks(tpl, ex.sufs, ex.marks, self.has, r.header)
        here = self.here
        mname = name_of(self.model, here)
        self.record = self.record.resolving(self.model, mname)  # a `.` or `..` line from before T88
        ex.inmodel = rerun.in_model(mname, here, ex, self.record, before)
        rerun.old_blocks(self)
        rerun.overlap(self.model, mname, self.mpats, ex, self.record)
        after, self.untold = self.record, []
        for name, pats, told in legacy.fill(self.doc, self.h.models_dir, here):
            if after.has(name):
                continue
            if name == mname:
                pats, told = tuple(self.mpats), True  # this run's patterns, in the marks' order
            after = after.adding(name, pats)
            if not told:
                self.untold.append(name)
        self.record_after = after.adding(mname, self.mpats)

    def _env_given(self) -> None:
        """The environment as the flags and the file give it, before conda is asked; with
        --no-env, the one the file holds, which the run removes (T78)."""
        self.unenv = noenv.held(self.engine, self.proj, self.model, self.here, self.tpl_path, self.doc) if self.h.no_env else None
        self.given = envs.given(self)

    def _template(self) -> None:
        """The template, read and checked against the project, and each clone's
        environment directory."""
        h, proj = self.h, str(self.proj)
        shared = self.given is not None and self.given.shared
        self.tpl = tpl = Template(h.model, self.tpl_path, shared)
        # A model that clones the project needs it to be a git repository, at its top; one
        # that does not runs in any directory, a repository's subdirectory included.
        top = git.toplevel(proj, self.environ)
        if top != proj and re.search(r"^#@ clone", tpl.text, re.M):
            if top:
                raise Refused(1, "--init: model '%s' clones the project, so it runs at the top of a git repository; %s is inside the one at %s -- run it there." % (h.model, proj, top))
            raise Refused(1, "--init: model '%s' clones the project, so it runs at the top of a git repository; %s is not in one." % (h.model, proj))
        self.dirs = envs.env_dirs(self, self.doc, shared)
        tpl.parse()
        tpl.counts(h.counts)

    def _env_resolved(self) -> None:
        """The environment resolved: its conda base and its prefix; then the renderer,
        which has it."""
        g, name = self.given, self.proj.name
        if g is None:
            self.env = None
            self.render = Renderer(name, self.home, None, None, "", [], self.dirs)
            return
        icb_base, call = ("", []) if self.dftext is None else envs.conda_base(self, g, self.doc, self.dftext)
        c = envs.conda(self.engine, self.proj, g, icb_base)
        recorded = envs.record_base(self.tpl.text, name_of(self.model, self.here), self.invoked, g, c, call, self.doc)
        self.env = e = envs.resolve(self, g, c, recorded)
        self.render = Renderer(name, self.home, g.name, e.prefix, recorded, list(e.editable), self.dirs)

    def _plan_changes(self) -> None:
        """The plan of changes: what this --init writes into the dot-file and beside it."""
        self.envlines = rerun.EnvLines(self)
        rerun.instances(self)
        _, scoped = plan.patterns(self.tpl)
        self.plan = plan.Plan()
        self.drop = rerun.Drop(self)
        plan.walk(self, scoped)
        plan.outputs(self.plan, self.mdir, self.model)
        self.composed = writes.compose(self)

    def _checks(self) -> None:
        """The refusals that come before anything is written."""
        self.purpose = purpose.Purpose(self)
        checks.paths(self)
        # the files a purpose file's fate reads, hashed once, after paths refused what is
        # not a file there and before running simulates the writes
        self.purpose.collect()
        self.purpose.read([*self.purpose.targets, *(f.rel for f in self.plan.rmfiles)])
        # and the model's texts rendered: a source that cannot be read ends the run here
        self.purpose.render(self.plan.rmfiles)
        checks.running(self)

    def _writes(self, clock: Clock) -> None:
        """The writes, and what is left to the user, said."""
        left = writes.write(self, clock)
        report.next_steps(self, report.missing(self, left.doc), left)


def main(argv: list[str], environ: Mapping[str, str], cwd: str, clock: Clock = time.gmtime) -> int:
    """--init with the engine's hand-over ARGV; its status. CLOCK gives the time a backup
    is named by (a test fixes it). An OSError no step made a refusal is the one handler's:
    one line, status 1 (T85); any other exception is a bug, its traceback kept."""
    run = Run(Handover.parse(argv), dict(environ), cwd)
    try:
        go(run, clock)
        return 0
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        if e.body:
            core.say(e.body)
        return e.status
    except OSError as e:
        _failed(e, run.writer.changed)
        return 1


def _failed(e: OSError, changed: bool) -> None:
    """The one handler's line: the file E names (and the second, a rename's), the error,
    and what the run left -- nothing, or (CHANGED) what it wrote, kept. If stderr itself
    fails (a closed pipe), the line is dropped and stderr goes to /dev/null, so that
    Python's flush at exit fails no more (status 120): the Python docs' idiom for EPIPE."""
    what = e.strerror or str(e)
    if e.filename is not None:
        where = _name(e.filename) if e.filename2 is None else "%s -> %s" % (_name(e.filename), _name(e.filename2))
        what = "%s: %s" % (where, what)
    left = ("--init stopped partway, and what it wrote is kept -- put that right and run --init again, which finishes the job"
            if changed else "nothing was written -- put that right and run --init again")
    try:
        core.msg("--init: %s; %s" % (what, left))
    except OSError:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 2)
        os.close(null)


def _name(f: object) -> str:
    """An OSError's filename as text: a path's bytes kept (surrogateescape), a descriptor
    as its number."""
    return os.fsdecode(f) if isinstance(f, (str, bytes, os.PathLike)) else str(f)


def go(run: Run, clock: Clock) -> None:
    """The run: its phases, in order."""
    run._model()
    run._composition()
    run._env_given()
    run._template()
    run._env_resolved()
    run._plan_changes()
    run._checks()
    run._writes(clock)


def _models(run: Run) -> str:
    """The shipped models' names, space-separated, as the engine's _as_models_list lists
    them (cli says them too): each directory of the models' directory with an
    `agent-sandbox` file, its dot-names not among them, in the order bash's glob
    `DIR/*/agent-sandbox` sorts its matches -- the whole path in the locale's collation,
    not the name alone (`a b`, `a-` and `a` sort so in C)."""
    d = run.h.models_dir
    try:
        names = [n for n in os.listdir(d) if not n.startswith(".")]
    except OSError:
        return ""
    found = T.collated(f for f in ("%s/%s/agent-sandbox" % (d, n) for n in names) if os.path.isfile(f))
    return " ".join(f.split("/")[-2] for f in found)
