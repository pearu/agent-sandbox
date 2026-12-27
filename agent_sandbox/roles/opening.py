"""`asb --roles [ROLE...] [WORDS]` (#317, #320, #355): a tmux session with a pane for each role, in each of which this same asb launches the role. Nothing here is policy:
every pane's launch enforces it. Each check comes before tmux is asked to open anything, so that what a launch would refuse is said once, here."""

from __future__ import annotations

import os
import re
import shutil
import signal
import sys
from collections.abc import Mapping, Sequence

from .. import core
from ..core import Engine, Refused, accounts, agent, approval, keeper, profiles
from ..core.agent import LINE, Said
from ..core.external.tmux import Tmux
from ..core.policy import Policy
from ..core.runnable import runnable
from ..core.stores import Store
from ..core.text import fnmatch, quote
from ..core.which import binary
from . import watcher
from .session import Pane, Session

_OWN = re.compile(r"(supervisor|gate)|(planner|implementer|reviewer)-([0-9]+)")
_ORDER = ("supervisor", "planner", "implementer", "reviewer", "gate")
SETUP = "setup"
NOTHING = "nothing was opened"
NO_TMUX = ("--roles opens its panes with tmux, and there is none: not on PATH, nor in the tools env. install.sh installs it there (tmux is in its default list; "
           "a ~/.config/agent-sandbox/tools.txt of your own needs a tmux line): run install.sh again, or install tmux")


def main(argv: Sequence[str], environ: Mapping[str, str]) -> int:
    """`roles PROFILES INVOKED ENGINE ASB SLUG TOOLS LC_ALL PRESET ROLE... -- FORM... -- WORD...`: ASB, this program as it was started; SLUG, the project's name in the
    state directory, by the engine, which makes the stores; TOOLS, the tools env, or ""; LC_ALL, as asb was called with it, where the package may have another
    (_as_package); PRESET, the line's, or ""; the ROLEs named; each FORM, `--agent=X` or `--account=X`; the WORDs that every pane gets."""
    try:
        return Opening(argv, environ).run()
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        return e.status


class Opening:
    def __init__(self, argv: Sequence[str], environ: Mapping[str, str]) -> None:
        self.directory, self.invoked, engine, self.asb, self.slug, self.tools, lc_all, self.preset, *rest = argv
        cut = rest.index("--")
        self.roles, rest = rest[:cut], rest[cut + 1:]
        cut = rest.index("--")
        self.forms, self.words = [agent.form(*x.split("=", 1)) for x in rest[:cut]], tuple(rest[cut + 1:])
        # what the panes have, and all that is run here: the environment that asb was called in
        self.env = {k: v for k, v in environ.items() if k != "LC_ALL"} | ({"LC_ALL": lc_all} if lc_all else {})
        self.engine, self.home = Engine(engine, self.invoked, self.env), environ["HOME"]
        self.project, self.state = os.getcwd(), core.state_dir(environ)

    def run(self) -> int:
        try:
            p = approval.in_force(self.project, self.home)
        except Refused as e:  # the engine has asked, and it was approved: it is another since
            raise Refused(1, *e.messages, "not approved; --roles opens no panes.") from e
        globs = sorted(set(p.role_globs)) if p else []
        roles = self.roles or self._own(p, globs)
        for r in roles if globs else ():
            if not any(fnmatch(r, g) for g in globs):
                raise Refused(2, "--roles: role '%s' matches no role section of .agent-sandbox (it has: %s); add [connect:*] if every name should be accepted. Nothing was opened" % (r, " ".join(globs)))
        # with none named, the same line holds before the setup's launch and after it
        known = roles if self.roles or SETUP not in globs else [*roles, SETUP]
        for f in self.forms:
            if f.glob and not any(fnmatch(r, f.glob) for r in known):
                raise Refused(2, "%s %s: '%s' matches none of the roles --roles opens (%s); %s" % (f.flag, f.text, f.glob, " ".join(roles), NOTHING))
        s = Session(self.project, self.slug, self.asb, self.invoked, self.words, self.preset, tuple(self._pane(r, p) for r in roles))
        cold = [x.role for x in s.panes if not keeper.live(Store.of(self.state, x.c.name, self.slug, x.role).path)]
        if cold and self.engine.ask("bwrap")[0]:  # which says why
            raise Refused(1, "--roles: %s would start a sandbox; %s" % (" ".join(cold), NOTHING))
        t = self._tmux()
        status = t.open(self.project, [(x.role, s.line(x, x.account)) for x in s.panes])
        if status:
            return status
        self._watched(s, t)
        if os.isatty(0) and os.isatty(1):
            return t.attach()
        core.msg("tmux session '%s': a pane per role (%s). To attach to it: tmux attach -t %s" % (t.name, " ".join(roles), quote(t.name)))
        return 0

    def _own(self, p: Policy | None, globs: Sequence[str]) -> list[str]:
        """The project's own roles, which the line leaves to its file. Where the environment that its setup role makes is not there yet, that role is
        launched here, in the place of this process."""
        env = self._setups(p) if p and SETUP in globs else ""
        if env and not os.path.isdir(env + "/conda-meta"):  # which conda makes as it makes the environment
            core.msg("--roles: the setup role has not built the environment at %s yet: running %s --role %s" % (core.tilde(env, self.home), self.invoked, SETUP))
            forms = [w for f in self.forms if not f.glob or fnmatch(SETUP, f.glob) for w in (f.flag, f.text)]
            sys.stdout.flush()
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # which Python ignores, and what it becomes would too
            os.execve(self.asb, [self.asb, "--role", SETUP, *self.words, *forms], self.env)
        found = sorted((_ORDER.index(m[1] or m[2]), int(m[3] or 0), g) for g in globs if (m := _OWN.fullmatch(g)))
        if not found:
            raise Refused(2, "--roles: .agent-sandbox names no supervisor, planner, implementer, reviewer or gate role to open; name the roles: %s --roles ROLE... [ENGINE FLAGS]" % self.invoked)
        return [g for *_, g in found]

    def _setups(self, p: Policy) -> str:
        """The environment that the setup role makes; "": none, or one of the host's conda, which there is none of."""
        v = p.for_role(SETUP)
        prefix, name, base = v.one("conda", "prefix"), v.one("conda", "name"), v.one("conda", "base")
        if prefix:
            return re.sub("^~", lambda _: self.home, prefix.value)
        if not name:
            return ""
        status, f = self.engine.ask("conda", base.value if base else "", name.value, self.project)
        if status or len(f) != 6:
            raise Refused(1, "--roles: which environment the setup role makes could not be told; " + NOTHING)
        mode, _, host, *_, own = f
        return own if mode == "sandbox" else host and "%s/envs/%s" % (host, name.value)

    def _pane(self, role: str, p: Policy | None) -> Pane:
        """That of ROLE, as its launch will have it. Refused: why that could not start."""
        a, lead = agent.of_role(role, agent.forms_for(role, self.forms), p), "--roles: role '%s': " % role
        for said in (a.command, a.account):
            if said.bad:
                raise Refused(2, said.bad)
        if not a.command.value.split():
            example = runnable(self.directory, self.engine.path, self.env).default or "AGENT"
            raise Refused(2, "--roles: no agent for role '%s'. Name it on the line, --agent %s=AGENT (or --agent AGENT for every role), or in .agent-sandbox, [agent:%s] command = AGENT, "
                          "or for every role: %s --apply '[agent]' 'command = %s'; %s" % (role, role, role, self.invoked, example, NOTHING))
        word = a.command.value.split()[0]
        name = profiles.named(self.directory, word)
        if not name:
            raise Refused(2, lead + "its agent '%s' (%s) names no profile installed here; profiles available in %s: %s. Nothing was opened" % (
                word, _where(a.command, "named on the line"), self.directory, " ".join(profiles.names(self.directory)) or "(none)"))
        c = profiles.contract_of(self.directory, name, self.env)
        cannot = "--roles: role '%s' cannot start; %s" % (role, NOTHING)
        if c.refused:
            raise Refused(2, c.refused, cannot)
        try:
            binary(word, c, role, self.engine.path, self.invoked, self.env)
        except Refused as e:
            raise Refused(1, *e.messages, cannot) from e
        if "--resume" in self.words and not c.resume:
            raise Refused(2, lead + "--resume: profile '%s' says nothing of how to resume a session ([agent] resume); %s" % (name, NOTHING))
        account = a.account.value.removeprefix("-")
        if account:
            where = _where(a.account, "--account", " account")
            if self.preset in ("native", "none"):
                raise Refused(2, lead + "the account '%s' (%s): --preset %s binds no account's directory; --account %s=- runs it on the base. Nothing was opened" % (account, where, self.preset, role))
            try:
                accounts.directory(c, account, self.state, where, self.invoked)
            except Refused as e:
                raise Refused(2, *e.messages, cannot) from e
        return Pane(role, c, word if a.command.where == LINE else "", a.account.value if a.account.where == LINE else "", account or "-")

    def _tmux(self) -> Tmux:
        """The session that is to be opened, named after the project's directory. Refused: it is open already, or there is no tmux."""
        path = shutil.which("tmux", path=self.env.get("PATH", "")) or (shutil.which("tmux", path=self.tools + "/bin") if self.tools else None)
        if not path:
            raise Refused(1, NO_TMUX)
        t = Tmux(path, re.sub("[.:]", "_", os.path.basename(self.project)), self.env)  # which tmux refuses in a name
        if t.there():
            raise Refused(1, "a tmux session named '%s' is already open. To return to it: tmux attach -t %s" % (t.name, quote(t.name)),
                          "to end it, and every launch in it: tmux kill-session -t %s" % quote(t.name))
        return t

    def _watched(self, s: Session, t: Tmux) -> None:
        """In a project whose Supervisor has where to write its markers, the watcher starts, and what it takes is said."""
        if not os.path.isdir(os.path.join(s.project, watcher.INBOX)):
            return
        typed = {} if s.served else {p.role: p.c.clear for p in s.panes}
        none, keys = [r for r, k in typed.items() if not k], ", ".join(dict.fromkeys(k for k in typed.values() if k))
        if none:
            core.msg("no reset taken for %s: their agent's profile says nothing of a fresh start ([agent] clear); a fresh start there is yours to give" % " ".join(none))
        try:
            log = watcher.start(s, t, self.state, self.env)
        except OSError as e:
            why = "%s%s" % (e.filename + ": " if e.filename else "", e.strerror or e)
            if keys:
                core.msg("could not start the watcher that takes resets (%s); a fresh start is the role's (%s) typed in its pane by you" % (why, keys))
            core.msg("could not start the watcher that takes restarts (%s); a restart is yours: end the role and launch it again in its pane" % why)
            return
        if keys:
            core.msg("the host takes resets: an empty .asb/coord/to/ROLE.reset types the role's fresh start (%s) in that role's pane, then goes (log: %s)" % (keys, log))
        core.msg("the host takes restarts: an empty .asb/coord/to/ROLE.restart ends the role and runs its pane's line again, resumed, under the approved .agent-sandbox, then goes; "
                 "one holding account=NAME does it on the account NAME (- the base), its launch account or one .agent-sandbox's [agent] accounts lists for it; "
                 "on a failure its reason is written into it (log: %s)" % log)


def _where(said: Said, line: str, key: str = "") -> str:
    """Where it was SAID, for a refusal: LINE's word, or the file's section, with KEY."""
    return line if said.where == LINE else ".agent-sandbox %s%s" % (said.where, key)
