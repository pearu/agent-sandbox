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

import os
import pathlib
import re
import time
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from .. import core
from ..core import Refused, syntax, text as T
from ..core.external import git
from . import checks, envs, plan, purpose, report, rerun, writes
from .handover import Handover
from .render import Renderer
from .template import Template
from .writer import Writer

if TYPE_CHECKING:
    from .plan import Plan
    from .purpose import Purpose
    from .rerun import Completion, Drop

# what main() takes for the time a backup is named by: time.gmtime's form
type Clock = Callable[[], time.struct_time]


class Run:
    """One --init: the hand-over, the project, and what each phase finds."""

    # set here
    h: Handover
    environ: dict[str, str]
    cwd: str
    proj: str  # the project's path, as messages show it
    root: pathlib.Path
    home: str
    model: str
    invoked: str
    env: str | None  # None: no environment
    envfile: str  # the prefix the file has (envs.from_file); "": none
    shared: bool
    engine: core.Engine
    query_env: dict[str, str]
    df: pathlib.Path
    writer: Writer
    mode: str
    mode_src: str
    hbase: str
    croot: str
    mmbin: str
    sbprefix: str
    cbrec: str
    envpath: str | None  # None: no environment
    edren: list[str]
    edrentext: str | None
    cbdone: set[str]
    decls: list[str]
    exroots: list[str]
    nbuilt: list[str]
    globs: list[str]
    setup_left: str
    cbrev: bool
    nmiss: int
    # set by go()
    project: str
    mdir: str
    mroot: pathlib.Path
    tpl_path: str
    tpl: Template
    render: Renderer
    completion: Completion
    plan: Plan
    drop: Drop
    purpose: Purpose
    # set by envs
    cbx: str
    cbsay: str
    edtext: str | None
    icb_base: str
    call: list[str]
    base: str
    # set by rerun
    existing: list[str]
    regtxt: str
    sufs: list[str]
    marks: list[str]
    dflines: list[str]
    inmodel: bool
    insts_of: dict[str, list[int]]
    rm_of: dict[str, list[int]]
    readd: set[str]
    rezero: list[str]
    # set by plan.patterns
    mpats: list[str]
    scoped: list[str]

    def __init__(self, h: Handover, environ: dict[str, str], cwd: str) -> None:
        self.h, self.environ = h, environ
        self.cwd = self.proj = cwd
        self.root = pathlib.Path(cwd)  # the project, a path (proj: its text, as messages show it)
        self.home = environ.get("HOME", "")
        self.model, self.invoked = h.model, h.invoked
        self.env, self.envfile, self.shared = h.env or None, "", h.shared  # None: no environment
        self.engine = core.Engine(h.engine, h.invoked, environ)
        self.query_env = {}
        self.df = self.root / ".agent-sandbox"
        self.writer = Writer(self.proj, environ)
        self.mode = self.mode_src = self.hbase = self.croot = self.mmbin = self.sbprefix = ""
        self.cbrec, self.envpath = "", None
        self.edren, self.edrentext, self.cbdone, self.decls, self.exroots = [], None, set(), [], []
        self.nbuilt, self.globs = [], []
        self.setup_left, self.cbrev, self.nmiss = "", False, 0

    def tilde(self, path: str) -> str:
        return core.tilde(path, self.home)

    def has(self, line: str) -> bool:
        """Has the file the section LINE heads, active or commented out (_init_has)? A
        section the file has is never written again: compared by its header alone."""
        hd = syntax.header(line)
        return bool(self.existing and hd and hd in self.existing)

    def trusted_now(self) -> bool:
        """Is the file as it is now the approved one (dotfile's rule, asked)?"""
        return self.engine.ask("trusted", self.proj)[0] == 0

    # The phases of the run, in go()'s order: each reads what the ones before it set.

    def _model(self) -> None:
        """The model: which template, and a dot-file that is safe to write."""
        h = self.h
        # A sandbox with the project read-write can make .agent-sandbox a link (to ~/.bashrc,
        # say) where there was none: asb never writes the policy through one.
        if os.path.islink(self.df):
            raise Refused(2, "--init: .agent-sandbox is a symbolic link, and asb does not write through one: replace it with a regular file and run --init again")
        self.mdir = h.model if "/" in h.model else h.models_dir + "/" + h.model
        self.mroot = pathlib.Path(self.mdir)  # the model's directory, for a lookup (mdir: as given)
        self.tpl_path = self.mdir + "/agent-sandbox"
        if not os.path.isfile(self.tpl_path):
            raise Refused(1, "--init: no model '%s' (%s not found). Shipped: %s" % (h.model, self.tpl_path, models(self)))

    def _env_given(self) -> None:
        """The environment as the flags and the file give it, before conda is asked."""
        if not self.env:
            envs.from_file(self)
        envs.conda_base_flag(self)

    def _template(self) -> None:
        """The template, read and checked against the project, and its renderer."""
        h, proj = self.h, self.proj
        self.project = T.basename(proj)
        self.tpl = tpl = Template(h.model, self.tpl_path, self.shared)
        self.render = Renderer(self.project, self.home)
        self.render.env = self.env
        # A model that clones the project needs it to be a git repository, at its top; one
        # that does not runs in any directory, a repository's subdirectory included.
        top = git_top(self)
        if top != proj and re.search(r"^#@ clone", tpl.text, re.M):
            if top:
                raise Refused(1, "--init: model '%s' clones the project, so it runs at the top of a git repository; %s is inside the one at %s -- run it there." % (h.model, proj, top))
            raise Refused(1, "--init: model '%s' clones the project, so it runs at the top of a git repository; %s is not in one." % (h.model, proj))
        envs.env_dirs(self)
        tpl.parse()
        tpl.counts(h.counts)

    def _env_resolved(self) -> None:
        """The environment resolved: its conda base and its prefix, given to the renderer."""
        envs.conda_base(self)
        if self.env:
            envs.conda(self)
        envs.record_base(self)
        self.render.cbrec = self.cbrec
        envs.prefix(self)
        self.render.envpath = self.envpath

    def _plan_changes(self) -> None:
        """The plan of changes: what this --init writes into the dot-file and beside it."""
        rerun.read_file(self)
        self.completion = rerun.Completion(self)
        rerun.instances(self)
        plan.patterns(self)
        rerun.old_blocks(self)
        rerun.overlap(self)
        self.plan = plan.Plan()
        self.drop = rerun.Drop(self)
        plan.walk(self)
        self.completion.plan()

    def _checks(self) -> None:
        """The refusals that come before anything is written."""
        self.purpose = purpose.Purpose(self)
        checks.paths(self)
        checks.running(self)

    def _writes(self, clock: Clock) -> None:
        """The writes, and what is left to the user, said."""
        writes.write(self, clock)
        report.missing(self)
        report.next_steps(self)


# CHANGE PLANNED (the restructuring of init): main gets the one handler for an OSError that
# no helper turned into a Refused -- one line and status 1, not a traceback -- and the
# helpers then let theirs propagate (no coreutils-style line per call).
def main(argv: list[str], environ: Mapping[str, str], cwd: str, clock: Clock = time.gmtime) -> int:
    """--init with the engine's hand-over ARGV; its status. CLOCK gives the time a backup
    is named by (a test fixes it)."""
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


# CHANGE PLANNED (the restructuring of init): .agent-sandbox read once, in Run._model, after
# the link refusal -- opened O_NOFOLLOW | O_NONBLOCK, S_ISREG on the descriptor, a directory
# or FIFO refused -- into run.dftext; from_file, conda_base, env_dirs, section_lines,
# rerun.read_file, checks.decls and the report take that text, and their own reads,
# isfile checks and None sentinels go.
def go(run: Run, clock: Clock) -> None:
    """The run: its phases, in order."""
    run._model()
    run._env_given()
    run._template()
    run._env_resolved()
    run._plan_changes()
    run._checks()
    run._writes(clock)


def models(run: Run) -> str:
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


def git_top(run: Run) -> str:
    return git.toplevel(run.proj, run.environ)
