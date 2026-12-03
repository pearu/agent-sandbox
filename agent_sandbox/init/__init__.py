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

import os
import pathlib
import re
import time

from .. import core
from ..core import Refused
from ..core.external import git
from . import checks, envs, plan, purpose, report, rerun, writes
from . import text as T
from .handover import Handover
from .render import Renderer
from .template import Template
from .writer import Writer


class Run:
    """One --init: the hand-over, the project, and what each phase finds."""

    def __init__(self, h, environ, cwd):
        self.h, self.environ = h, environ
        self.cwd = self.proj = cwd
        self.root = pathlib.Path(cwd)  # the project, a path (proj: its text, as messages show it)
        self.home = environ.get("HOME", "")
        self.model, self.invoked = h.model, h.invoked
        self.env, self.envfile, self.shared = h.env, "", h.shared
        self.engine = core.Engine(h.engine, h.invoked, environ)
        self.query_env = {}
        self.df = self.root / ".agent-sandbox"
        self.writer = Writer(self.proj, environ)
        self.mode = self.mode_src = self.hbase = self.croot = self.mmbin = self.sbprefix = ""
        self.cbrec = self.envpath = ""
        self.edren, self.edrentext, self.cbdone, self.decls, self.exroots = [], None, set(), [], []
        self.nbuilt, self.globs = [], []
        self.setup_left, self.cbrev, self.nmiss = "", False, 0

    def tilde(self, path):
        return core.tilde(path, self.home)

    def has(self, line):
        """Has the file the section LINE heads, active or commented out (_init_has)? A
        section the file has is never written again: compared by its header alone."""
        hd = T.header(line)
        return bool(self.existing and hd and hd in self.existing)

    def trusted_now(self):
        """Is the file as it is now the approved one (dotfile's rule, asked)?"""
        return self.engine.ask("trusted", self.proj)[0] == 0


# CHANGE PLANNED (the restructuring of init): main gets the one handler for an OSError that
# no helper turned into a Refused -- one line and status 1, not a traceback -- and the
# helpers then let theirs propagate (no coreutils-style line per call).
def main(argv, environ=None, cwd=None, clock=time.gmtime):
    """--init with the engine's hand-over ARGV; its status. CLOCK gives the time a backup
    is named by (a test fixes it)."""
    environ = dict(os.environ if environ is None else environ)
    run = Run(Handover.parse(argv), environ, cwd or os.getcwd())
    try:
        go(run, clock)
        return 0
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        if e.body:
            core.say(e.body)
        return e.status


# CHANGE PLANNED (the restructuring of init): .agent-sandbox read once, here, after the
# link refusal -- opened O_NOFOLLOW | O_NONBLOCK, S_ISREG on the descriptor, a directory
# or FIFO refused -- into run.dftext; from_file, conda_base, env_dirs, section_lines,
# rerun.read_file, checks.decls and the report take that text, and their own reads,
# isfile checks and None sentinels go.
def go(run, clock):
    h, proj = run.h, run.proj
    run.project = T.basename(proj)
    # A sandbox with the project read-write can make .agent-sandbox a link (to ~/.bashrc,
    # say) where there was none: asb never writes the policy through one.
    if os.path.islink(run.df):
        raise Refused(2, "--init: .agent-sandbox is a symbolic link, and asb does not write through one: replace it with a regular file and run --init again")
    run.mdir = h.model if "/" in h.model else h.models_dir + "/" + h.model
    run.mroot = pathlib.Path(run.mdir)  # the model's directory, for a lookup (mdir: as given)
    run.tpl_path = run.mdir + "/agent-sandbox"
    if not os.path.isfile(run.tpl_path):
        raise Refused(1, "--init: no model '%s' (%s not found). Shipped: %s" % (h.model, run.tpl_path, models(run)))
    # the template
    if not run.env:
        envs.from_file(run)
    envs.conda_base_flag(run)
    run.tpl = tpl = Template(h.model, run.tpl_path, run.shared)
    run.render = r = Renderer(run.project, run.home)
    r.env = run.env
    # A model that clones the project needs it to be a git repository, at its top; one
    # that does not runs in any directory, a repository's subdirectory included.
    top = git_top(run)
    if top != proj and re.search(r"^#@ clone", tpl.text, re.M):
        if top:
            raise Refused(1, "--init: model '%s' clones the project, so it runs at the top of a git repository; %s is inside the one at %s -- run it there." % (h.model, proj, top))
        raise Refused(1, "--init: model '%s' clones the project, so it runs at the top of a git repository; %s is not in one." % (h.model, proj))
    envs.env_dirs(run)
    tpl.parse()
    tpl.counts(h.counts)
    # the environment
    envs.conda_base(run)
    if run.env:
        envs.conda(run)
    envs.record_base(run)
    r.cbrec = run.cbrec
    envs.prefix(run)
    r.envpath = run.envpath
    # the plan of changes
    rerun.read_file(run)
    run.completion = rerun.Completion(run)
    rerun.instances(run)
    plan.patterns(run)
    rerun.old_blocks(run)
    rerun.overlap(run)
    run.plan = plan.Plan()
    run.drop = rerun.Drop(run)
    plan.walk(run)
    run.completion.plan()
    # the checks before any write
    run.purpose = purpose.Purpose(run)
    checks.paths(run)
    checks.running(run)
    # the writes, and what is left to the user
    writes.write(run, clock)
    report.missing(run)
    report.next_steps(run)


def models(run):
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


def git_top(run):
    return git.toplevel(run.proj, run.environ)
