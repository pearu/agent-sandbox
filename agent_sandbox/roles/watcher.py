"""The host's side of a session of `asb --roles` (#329, #416, #482): it takes the two markers that the Supervisor writes for a role in the project's
.asb/coord/to/, ROLE.reset and ROLE.restart, and acts in the role's pane.

IT IS A COPY OF THE PROCESS THAT OPENED THE SESSION, made once the session is there, with every module that it can need. So it goes by the code, the
profiles and the line of that time, and an install that comes later changes nothing in it. When a marker is taken it reads the project's file and its approval, the
account's directory and its login, the keeper and tmux, as they are then.

THE SUPERVISOR IS IN A SANDBOX. It can ask for a reset, for a restart, and for an account that the user approved for the role; nothing else that a marker
says is done, or typed, or read as a path."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import errno
import os
import stat
import subprocess
import sys
import time
from collections.abc import Mapping

from .. import core
from ..core import ENC, ERRS, Refused, accounts, agent, approval, files, keeper, logins
from ..core.external import process
from ..core.external.tmux import Tmux
from ..core.policy import Policy, account_name_ok
from ..core.stores import stores
from ..core.terminal import printed
from .session import Pane, Session

INBOX, MOST = ".asb/coord/to", 4096  # bytes of a marker
FORM = "write account=NAME, one line"
WAIT = 30  # seconds for a relaunched role to run
TRUST = "(review it on the host: %s --trust)"


@dataclasses.dataclass(frozen=True, slots=True)
class Request:
    """A restart that a marker asks for: on ACCOUNT, `-` for the base, "" for the one that the role is on. BAD: why it can be none."""

    account: str = ""
    bad: str = ""


class Inbox:
    """The directory of PROJECT's markers, held open: each level of it is the project's own, and no link."""

    def __init__(self, project: str) -> None:
        self.fd = os.open(project, os.O_DIRECTORY)
        for d in INBOX.split("/"):
            above = self.fd
            try:
                self.fd = os.open(d, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=above)
            finally:
                os.close(above)

    def __enter__(self) -> Inbox:
        return self

    def __exit__(self, *_: object) -> None:
        os.close(self.fd)

    def has(self, name: str) -> bool:
        with contextlib.suppress(FileNotFoundError):
            os.lstat(name, dir_fd=self.fd)
            return True
        return False

    def request(self, name: str) -> Request | None:
        """What the marker NAME asks for; None: it is not there, or it is an answer. OSError: it is no regular file, or cannot be read."""
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        except FileNotFoundError:
            return None
        except OSError as e:
            if e.errno == errno.ELOOP:  # a link, which is never followed
                return Request()
            raise
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL, "not a regular file")
            with os.fdopen(fd, "rb", closefd=False) as fh:
                said = fh.read(MOST + 1)
        finally:
            os.close(fd)  # here for each: fdopen closes no directory
        if not said:
            return Request()
        if not said.startswith(b"account="):
            return None
        account = said.decode(ENC, "replace").removeprefix("account=").removesuffix("\n")
        wrong = "longer than 4 KiB" if len(said) > MOST else "more than one line" if "\n" in account else "" if account.isprintable() else "not printable text"
        if wrong:
            return Request(bad="the marker's account=... is %s; %s" % (wrong, FORM))
        if not account:
            return Request(bad="the marker's account= names no account; %s, or account=- for the base" % FORM)
        if account != "-" and not account_name_ok(account):
            return Request(bad="the marker's account=%s is not an account name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters -- nor '-', the base"
                           % printed(account if len(account) <= 200 else account[:40] + "..."))
        return Request(account)

    def answer(self, name: str, text: str) -> None:
        """TEXT, a line, takes the marker's place; not where it has gone meanwhile."""
        if not self.has(name):
            return
        new = ".%s.%d" % (name, time.monotonic_ns())
        fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666, dir_fd=self.fd)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write((text.replace("\n", " ") + "\n").encode(ENC, ERRS))
            os.rename(new, name, src_dir_fd=self.fd, dst_dir_fd=self.fd)
        except OSError:
            os.unlink(new, dir_fd=self.fd)
            raise

    def remove(self, name: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name, dir_fd=self.fd)


class Watcher:
    """That of the session S, which T shows. STATE, asb's state directory; ENV, the environment that the session was opened with."""

    def __init__(self, s: Session, t: Tmux, state: str, env: Mapping[str, str]) -> None:
        self.s, self.t, self.state, self.env = s, t, state, env
        self.on = {p.role: p.account for p in s.panes}  # the account that each role's line names now
        self.taken: set[str] = set()  # the markers acted on that were not yet seen gone, or answered
        self.failed: dict[str, str] = {}  # what the last look at a role's markers failed of, "" for the session's

    def run(self) -> None:
        """A look a second, as long as the session is there."""
        while True:
            try:
                if not self.t.there():
                    break
                self.look()
                self.failed.pop("", None)
            except Exception as e:
                self._failed("", e)
            time.sleep(1)
        log("tmux session '%s' is gone; no more resets taken" % self.t.name)

    def look(self) -> None:
        with contextlib.suppress(FileNotFoundError, NotADirectoryError):  # none is there, or none of the project's own
            with Inbox(self.s.project) as box:
                for p in self.s.panes:
                    try:
                        if not self._restart(p, box):
                            self._reset(p, box)
                        self.failed.pop(p.role, None)
                    except Exception as e:
                        self._failed(p.role, e)

    def _failed(self, role: str, e: Exception) -> None:
        """A look failed in a way that nobody foresaw: it is said once, and the watcher goes on."""
        why = "%s: %s" % (type(e).__name__, e)
        if self.failed.get(role) != why:
            log("%sa look failed, %s; the watcher goes on" % ("role '%s': " % role if role else "", printed(why)))
        self.failed[role] = why

    def _restart(self, p: Pane, box: Inbox) -> bool:
        """Was a marker of P's for it taken?"""
        name = p.role + ".restart"
        try:
            asked = box.request(name)
        except OSError:
            return False  # what cannot be read asks for nothing, and is left
        if asked is None:
            self.taken.discard(name)
            return False
        pane = "" if name in self.taken else self.t.pane(p.role)
        if not pane:
            return False
        self.taken.add(name)
        lead = "role '%s': a restart marker -- " % p.role
        try:
            done = self._restarted(p, pane, asked, lead)
        except Refused as e:
            why = " ".join(e.messages)
            log(lead + why)
            self._settled(box, name, "answered", why)
            return True
        gone = self._settled(box, name, "removed")
        log(lead + done + (", and removed the marker" if gone else ""))
        return True

    def _reset(self, p: Pane, box: Inbox) -> None:
        name = p.role + ".reset"
        if self.s.served or not p.c.clear:
            return
        if not box.has(name):
            self.taken.discard(name)
            return
        pane = "" if name in self.taken else self.t.pane(p.role)
        if not pane:
            return
        self.taken.add(name)
        lead = "role '%s': a reset marker -- " % p.role
        if not self.t.type(pane, p.c.clear):
            log(lead + "tmux could not type %s in pane %s" % (p.c.clear, pane))
            return
        gone = self._settled(box, name, "removed")  # after the keys: what the Supervisor writes once it is gone does not come before them
        log(lead + "typed %s in pane %s" % (p.c.clear, pane) + (", and removed the marker" if gone else ""))

    def _settled(self, box: Inbox, name: str, how: str, why: str = "") -> bool:
        """The marker NAME is ANSWERED, with WHY, or REMOVED; one that could not be is said, and not taken again until it was."""
        try:
            box.answer(name, why) if why else box.remove(name)
        except OSError as e:
            log("%s/%s could not be %s (%s); it is not taken again until it has gone" % (INBOX, name, how, e.strerror or e))
            return False
        self.taken.discard(name)
        return True

    def _restarted(self, p: Pane, pane: str, asked: Request, lead: str) -> str:
        """P is ended, and run again in PANE as it was ASKED: what is said of it. Refused: why not, and how P is left. NOTHING ENDS BEFORE EVERY CONDITION HOLDS."""
        try:
            if asked.bad:
                raise Refused(1, asked.bad)
            if not self.s.served and not p.c.resume:
                raise Refused(1, "its agent's profile says nothing of how to resume a session ([agent] resume), so its pane would start a new one")
            try:
                policy = approval.in_force(self.s.project, self.env["HOME"])
            except Refused as e:
                raise Refused(1, "%s %s" % (" ".join(e.messages), TRUST % self.s.invoked)) from e
            due = self._may_move(p, asked.account, policy) if asked.account else ""
        except Refused as e:
            raise Refused(1, "not restarted: %s; it runs on as it was" % " ".join(e.messages)) from e
        if due:
            log(lead + due)
        account = asked.account or self.on[p.role]
        ended = process.status(process.run([self.s.asb, "--profile", p.c.name, "--role", p.role, "--shutdown"], self.env, cwd=self.s.project, stdin=subprocess.DEVNULL))
        if ended:
            raise Refused(1, "not relaunched: its shutdown failed (status %d; see the log), so its pane was left as it was" % ended)
        self._let_finish(pane)
        log("role '%s': the last screen of pane %s, before its relaunch:" % (p.role, pane))
        for x in self.t.screen(pane).splitlines():  # which the relaunch clears
            _write(printed(x) + "\n")
        if not self.t.respawn(pane, self.s.project, self.s.line(p, account, again=True)):
            raise Refused(1, "ended, and not relaunched: tmux could not respawn its pane %s; relaunch it there yourself" % pane)
        self.on[p.role] = account
        asked_for = self.env.get("AGENT_SANDBOX_RESTART_WAIT", "")
        wait = int(asked_for) if asked_for.isascii() and asked_for.isdecimal() else WAIT
        end = time.monotonic() + wait
        while not self._runs(p.role):
            if time.monotonic() > end:
                raise Refused(1, "relaunched in pane %s, but no keeper of it was running within %d s; see that pane" % (pane, wait))
            time.sleep(0.1)
        now = account or agent.of_role(p.role, (), policy).account.value or "-"  # with none on its line, the file's
        return "ended it, relaunched it in pane %s on %s, its keeper is live" % (pane, "the base" if now == "-" else "the account '%s'" % now)

    def _runs(self, role: str) -> bool:
        """Under any profile: the file may name another agent for it now."""
        return any(s.role == role and keeper.live(s.path) for s in stores(self.state, files.listed(self.state), self.s.slug))

    def _let_finish(self, pane: str) -> None:
        """The launch in PANE has ended, or had 5 seconds for it."""
        pid = self.t.pid(pane)
        for _ in range(50):
            try:
                with open("/proc/%s/task/%s/children" % (pid, pid)) as fh:
                    if not fh.read():
                        return
            except OSError:
                return
            time.sleep(0.1)

    def _may_move(self, p: Pane, account: str, policy: Policy | None) -> str:
        """That P may run on ACCOUNT, by POLICY, the approved file's; what is to be said of its login, or "". Refused: why it may not."""
        who = "the base, the user's own login" if account == "-" else "the account '%s'" % account
        if account != p.launch:
            listed = agent.of_role(p.role, (), policy).accounts
            if account not in listed.value.split():
                raise Refused(1, "%s is not one .agent-sandbox lists for role '%s' (%s), nor its launch account (%s); the user allows it on the host: %s --apply '%s' 'accounts = %s'" % (
                    who, p.role, "%s accounts = %s" % (listed.where, listed.value) if listed.value else "no [agent] accounts line", "the base" if p.launch == "-" else "'%s'" % p.launch,
                    self.s.invoked, listed.where or "[agent]", (listed.value + " " + account).strip()))
        name = account.removeprefix("-")
        if name and not p.c.account_paths:
            raise Refused(1, "%s: profile '%s' says nothing of which of its agent's files are an account's ([agent] account-paths), so it has no accounts; account=- runs it on its base" % (who, p.c.name))
        if name and self.s.preset in ("native", "none"):
            raise Refused(1, "%s: its line's --preset %s binds no account's directory; account=- runs it on the base" % (who, self.s.preset))
        d = accounts.directory(p.c, name, self.state, "a restart marker", self.s.invoked) if name else p.c.base
        if not p.c.account_paths or not d:
            return ""
        renew = logins.renewal(p.c, name, self.s.invoked)
        how = "; " + renew if renew else ""
        file = os.path.join(d, p.c.account_paths[0])
        if os.path.islink(file) or not os.path.isfile(file):
            shown = os.path.join(self.state, accounts.place(p.c.name, name)) if name else d
            raise Refused(1, "%s is not logged in: its login file %s is not a file in %s%s" % (who, p.c.account_paths[0], core.tilde(shown, self.env["HOME"]), how))
        login = logins.of(p.c, name, self.state)
        if login and login.state == "expired":
            raise Refused(1, "the login of %s expired on %s%s" % (who, login.day, how))
        if login and login.state == "due":
            return "the login of %s is due on %s (in %d day%s)%s" % (who, login.day, login.left, "" if login.left == 1 else "s", how)
        return ""


def log(text: str) -> None:
    _write("agent-sandbox: %s %s\n" % (datetime.datetime.now().astimezone().isoformat(timespec="seconds"), text))


def _write(text: str) -> None:
    """TEXT in the log, or, on a full disk, nowhere: that ends nothing, and a marker is answered all the same. Not by Python's stderr, which
    keeps what it could not write, and fails of it again before each program that is run."""
    with contextlib.suppress(OSError):
        os.write(2, text.encode(ENC, ERRS))


def start(s: Session, t: Tmux, state: str, env: Mapping[str, str]) -> str:
    """The watcher of S begins, a copy of this process that outlives it, and its terminal; where its log is. OSError: it does not, and why."""
    wrong = files.not_own(s.project, INBOX)
    if wrong:
        raise OSError(errno.ENOTDIR, wrong)
    path = os.path.join(state, ".roles-resets", s.slug + ".log")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    out = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o666)
    core.sha256_text("")  # loads what core loads only when it is wanted: once an install has come, there is nothing to load it from
    t.hold()  # by its name alone, one closed and opened again within a second would have two watchers, and a marker be taken twice
    sys.stdout.flush()
    if os.fork():
        os.close(out)
        return path
    try:
        os.setsid()
        for fd, to in ((os.open(os.devnull, os.O_RDONLY), 0), (out, 1), (out, 2)):
            os.dup2(fd, to)
        for fd in map(int, os.listdir("/proc/self/fd")):
            if fd > 2:
                with contextlib.suppress(OSError):  # that of the listing itself
                    os.close(fd)
        Watcher(s, t, state, env).run()
    finally:
        os._exit(0)
