"""`asb [--agent AGENT] --account NAME --login` (#355; #504, Stage 3c): an account's login, in a sandbox.

The agent's own login runs on the account's directory, as the role `account-login` of a scratch project that has
no .agent-sandbox, under `isolated` and the default network mode: so no project's policy, nor the shell's, stands
between the login and its token exchange, and only the profile's own hosts are allowed. The role's stores
there are removed before and after it: under `isolated` they have a copy of the agent's configuration, which would
carry one account's into the next login.

THE LOGIN IS NOT READ: whether its file is there is all that is said of it."""

from __future__ import annotations

import os
import shutil
import signal
import stat
from collections.abc import Mapping, Sequence

from .. import core
from ..core import Engine, Refused, agent, files, profiles, tilde
from ..core.accounts import OWN, place
from ..core.contract import Contract
from ..core.external import bwrap, process
from ..core.runnable import broken, runnable
from ..core.text import quote
from ..core.which import NotInstalled, installed
from . import Installer

ROLE = "account-login"


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`login ENGINE INVOKED PROFILES TOOLS SELF SCRATCH SLUG LC_ALL FORM...`: SELF, asb as it was started; SCRATCH, the scratch project's place; SLUG, its
    name in the state directory, by the engine, which makes the stores; LC_ALL, as asb was called with it, where the package may have another (_as_package); each FORM, `--agent=X` or `--account=X`, of the line. The login's status; 1, there is no login after it, or no bubblewrap for it, which is 127 where this host has none; 2, refused, with nothing made."""
    path, invoked, directory, tools, self, scratch, slug, lc_all, *forms = argv
    engine = Engine(path, invoked, environ)
    try:
        bwrap.checked(environ)  # the login's own launch would be refused, with the account's directory made
        return Login(engine, directory, tools, self, os.path.abspath(scratch), slug, lc_all, environ).run(forms)
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        return e.status
    except OSError as e:
        core.msg("--login: %s: %s" % (e.filename2 or e.filename or "a write", e.strerror or e))
        return 1


def _say(text: str) -> None:
    core.msg("--login: " + text)


class Login:
    """One run of it."""

    def __init__(self, engine: Engine, directory: str, tools: str, self_: str, scratch: str, slug: str, lc_all: str, environ: Mapping[str, str]) -> None:
        self.engine, self.directory, self.tools, self.self, self.scratch, self.slug, self.lc_all, self.environ = engine, directory, tools, self_, scratch, slug, lc_all, environ
        self.state, self.invoked = core.state_dir(environ), engine.invoked

    def run(self, forms: Sequence[str]) -> int:
        word, name = self._named(forms)
        c = self._contract(word)
        wrong = files.not_own(self.state, place(c.name, name))
        if wrong:
            raise Refused(2, "--login: " + OWN % wrong)
        project = self._project()
        # what a run that was killed left is taken away first; a login that is still running there is not ended
        role = "%s/%s/%s" % (c.name, self.slug, ROLE)
        if not self._removed(role, c):
            raise Refused(2, "--login: something still runs in the login's role (%s of %s); finish it, or end it with: cd %s && %s --role %s --shutdown %s" % (
                ROLE, project, quote(project), self.invoked, ROLE, c.name))
        self._install(c)
        account = os.path.join(self.state, place(c.name, name))
        if not os.path.isdir(account):
            os.makedirs(os.path.dirname(account), exist_ok=True)
            os.mkdir(account, 0o700)
            _say("made %s, the account '%s' of %s" % (self._shown(account), name, c.name))
        os.makedirs(project, exist_ok=True)
        _say("if it asks for a code, paste it and press Enter; the code is not shown as you paste it.")
        status = self._logged_in(project, name, word, c, role)
        if status:
            _say("the login ended with status %d" % status)
        login = os.path.join(account, c.accounts.files[0])
        if os.path.isfile(login):
            _say("the account '%s' of %s has its login: %s" % (name, c.name, self._shown(login)))
            return status
        _say("the account '%s' of %s has no login: there is no %s" % (name, c.name, self._shown(login)))
        return status or 1

    def _shown(self, path: str) -> str:
        return tilde(path, self.environ["HOME"])

    def _named(self, forms: Sequence[str]) -> tuple[str, str]:
        """The agent's word and the account's name, by the line's FORMS; an agent that it does not name is the default one."""
        said = {"--agent": "", "--account": ""}
        for text in forms:
            f = agent.form(*text.split("=", 1))
            if f.bad:
                raise Refused(2, f.bad)
            if f.glob:
                raise Refused(2, "--login: %s %s names a role's %s, and a login has no role: %s %s" % (
                    f.flag, f.text, f.flag[2:], f.flag, "AGENT" if f.flag == "--agent" else "NAME"))
            said[f.flag] = f.value
        word, name = said["--agent"], said["--account"]
        # the base is refused for now: it is the user's own directory, not asb's (#6, step 2)
        if name in ("", "-"):
            raise Refused(2, "--login: the base is still the agent's own native directory, your own login, and asb does not log it in; "
                             "log in an account: %s --agent %s --account NAME --login" % (self.invoked, word or "AGENT"))
        if not word:
            r = runnable(self.directory, self.engine.path, self.environ)
            word = r.default
            if not word:
                raise Refused(2, "--login: no agent named, and " + r.none_because(self.invoked + " --login", "%s --agent AGENT --account %s --login" % (self.invoked, name)))
        return word, name

    def _contract(self, word: str) -> Contract:
        """What the profile that WORD names says, which has accounts and a login."""
        name = profiles.named(self.directory, word)
        if name is None:
            raise Refused(2, "--login: '%s' names no profile. Profiles available in %s: %s" % (word, self.directory, " ".join(profiles.names(self.directory)) or "(none)"))
        c = profiles.contract_of(self.directory, name, self.environ)
        found = broken(c, self.environ)
        if found:
            raise Refused(2, "--login: profile '%s' is broken: its %s" % (name, found))
        if not c.accounts.files:
            raise Refused(2, "--login: profile '%s' says nothing of which of its agent's files are an account's ([agent] account-paths), so it has no accounts to log in" % name)
        if c.login is None:
            raise Refused(2, "--login: profile '%s' does not say what starts its agent's login ([agent] login = ARGS, possibly empty)" % name)
        return c

    def _project(self) -> str:
        """The scratch project, resolved: a directory of its own, or not there yet, with no .agent-sandbox, so that no policy applies to
        the login."""
        wrong = files.not_own(os.path.dirname(self.scratch), os.path.basename(self.scratch))
        if wrong:
            raise Refused(2, "--login: %s; the scratch project a login runs from is a directory of its own. Remove it, then run this again" % wrong)
        project = os.path.realpath(self.scratch)
        if os.path.lexists(project + "/.agent-sandbox"):
            raise Refused(2, "--login: %s/.agent-sandbox is there; the scratch project a login runs from has no dot-file, so that no project's policy applies to it. "
                             "Remove it, then run this again" % project)
        return project

    def _install(self, c: Contract) -> None:
        """The agent first: one that asb installs, and has not, is installed now, its pin, before anything of the account is made. The
        login is the user's word, so nothing is asked. An install that is there and broken is refused, not mended."""
        if not c.recipe.kind:
            return
        try:
            installed(c, self.invoked, self.environ)
        except NotInstalled as e:
            if not e.absent:
                raise Refused(2, *e.messages) from e
            _say("%s is not installed for agent-sandbox; installing its pinned version first" % c.name)

            def say(text: str) -> None:
                core.msg("--install: " + text)
            try:
                with core.tidied():
                    Installer(self.directory, self.invoked, self.tools, self.environ, say).install(c.name)
            except Refused as why:
                raise Refused(why.status, *("--install: " + m for m in why.messages)) from why

    def _logged_in(self, project: str, name: str, word: str, c: Contract, role: str) -> int:
        """The status of the agent's login, run by this same asb on the account NAME, in the terminal's foreground; its stores are gone after it. A
        Ctrl-C is the login's, which has it at its default; here it is passed over until all is removed. Stores that cannot be are said, and
        take nothing from what the login did."""
        env = {k: v for k, v in self.environ.items() if k not in ("AGENT_SANDBOX_NET", "AGENT_SANDBOX_CONNECT", "LC_ALL")}
        if self.lc_all:
            env["LC_ALL"] = self.lc_all
        was = signal.signal(signal.SIGINT, lambda *_: None)  # a handler, which no program that is run inherits
        signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGINT])
        try:
            status = process.status(process.run([self.self, "--role", ROLE, "--preset", "isolated", "--account", name, word, *(c.login or ())], env, cwd=project))
            signal.signal(signal.SIGINT, signal.SIG_IGN)  # for the engine's answer too, which ends what is removed
            try:
                if not self._removed(role, c):
                    _say("the login role's stores are still at %s/%s, as something still runs there; once it has ended, the next login removes them" % (self.state, role))
            except Refused as e:  # the next run is refused for it too, unless it is mended
                core.msg(e.messages[0])
            except OSError as e:
                _say("could not remove %s/%s: %s" % (self.state, role, e.strerror or e))
        finally:
            signal.signal(signal.SIGINT, was)
        return status

    def _removed(self, role: str, c: Contract) -> bool:
        """Are the stores of ROLE, a path in the state directory, gone, with the project's directory where that leaves it empty? Not where
        something is joined in its keeper, or a daemon of the agent's runs there; an idle one is ended. What is no directory of its own is refused, and
        nothing on another file system is taken."""
        stores = os.path.join(self.state, role)
        if not os.path.lexists(stores):
            return True
        wrong = files.not_own(self.state, role)
        if wrong:
            raise Refused(2, "--login: not removing the login role's stores: " + wrong)
        if self.engine.ask("keeper-stop-idle", stores, *c.daemon)[0]:
            return False
        try:
            _writable(stores, os.lstat(stores).st_dev)
            shutil.rmtree(stores)
        except (OSError, RecursionError) as e:
            raise Refused(1, "--login: could not remove all of %s: %s" % (stores, getattr(e, "strerror", None) or e)) from e
        files.rmdir_quiet(os.path.dirname(stores))
        return True


def _writable(d: str, device: int) -> None:
    """D and each directory in it made its owner's to write, so that what is in them can go; all on DEVICE, or OSError."""
    s = os.lstat(d)
    if s.st_dev != device:
        raise OSError(None, "%s is on another file system" % d)
    os.chmod(d, stat.S_IMODE(s.st_mode) | 0o700)
    for e in os.scandir(d):
        if e.is_dir(follow_symlinks=False):
            _writable(e.path, device)
