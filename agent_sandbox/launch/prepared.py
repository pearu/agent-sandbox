"""WHAT A PROFILE ADDS TO A LAUNCH by its module, and what that changes on the host (#504, Stage 5a): files in the role's own directory, which its server reads; and the role's own config file, where the account is another.

It is ASKED before anything is made, so that what it refuses leaves nothing, and by --check too; what it gives is MADE once nobody is left to be asked. Neither `launch()` nor `other_account()` of a module opens a file, or writes one, by itself."""

from __future__ import annotations

import contextlib
import errno
import os
import pwd
import stat
import subprocess
from collections.abc import Iterable, Mapping, Sequence

from ..core import ENC, ERRS, Refused, msg
from ..core.connect import Of
from ..core.external import process
from ..core.links import FILE, text_of
from ..core.module import module
from ..core.opened import IsLink, asbs, opened
from ..core.protected import Guard
from ..core.questions import Asked, Change, Launch, Linked
from ..core.ways import Ways
from .given import Handed
from .made import Maker
from .plan import Plan, Role


def asked(of: Of, role: Role, handed: Handed, environ: Mapping[str, str]) -> Launch:
    """What the profile of OF adds for ROLE. Refused: it starts nothing."""
    def program(name: str, directories: Sequence[str], on_path: bool) -> str:
        return next((os.path.realpath(x) for d in (environ.get("PATH", "") if on_path else "", *directories) for x in process.places(name, d)), "")
    return module(of.contract).launch(Asked(role.store.role, of.project, of.guard.home, role.store.path, handed.reach.net.value, tuple(handed.reach.agent_ports.each), handed.section, _account(), program, lambda path: content(path, of.guard)))


def _account() -> tuple[str, ...]:
    try:
        return tuple(map(str, pwd.getpwuid(os.getuid())))
    except KeyError:
        return ()


def content(path: str, guard: Guard) -> bytes:
    """What is in the file at PATH, of the user's or the system's: its way is judged, and what that leads to is opened once, part by part, through no link. Linked: a link on its way is not the user's own; OSError: it cannot be read, or is no file."""
    way = Ways()(path)
    if s := next((s for s in way.links if not guard.users_own(s.link)), None):
        raise Linked(s.link, s.text)
    try:
        place = opened(way.target) if way.target else None
    except IsLink as e:
        raise Linked(e.at, text_of(e.at) or "") from None  # put there since
    if place is None:
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), path)
    try:
        if not stat.S_ISREG(os.fstat(place).st_mode):
            raise OSError("no regular file")
        with open("/proc/self/fd/%d" % place, "rb") as fh:  # the same one, by no name of it
            return fh.read()
    finally:
        os.close(place)


def planned(p: Plan, x: Launch, home: str) -> None:
    """The files of X are there, for what comes after in P."""
    for path in x.files:
        p.will_be(path, FILE, home)


def makes(x: Launch, maker: Maker, name: str, environ: Mapping[str, str]) -> None:
    """The files of X, for the profile NAME, each whole and the user's alone, and then what it runs. Refused: one cannot be written, or a program fails."""
    for path, data in x.files.items():
        try:
            at = maker.directory(os.path.dirname(path), 0o700)
            try:
                _put(os.path.basename(path), data, at)
            finally:
                os.close(at)
        except (IsLink, OSError) as e:
            raise Refused(1, "profile '%s': %s could not be written: %s. Refusing to launch" % (name, path, "%s is a symbolic link" % e.at if isinstance(e, IsLink) else e.strerror)) from e
    for r in x.runs:
        if r.makes and os.path.exists(r.makes):
            continue
        try:
            p = process.run(r.argv, environ, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            failed, said = process.status(p) != 0, p.stdout.decode(ENC, ERRS).strip()
        except OSError as e:
            failed, said = True, e.strerror or str(e)
        if failed:
            raise Refused(1, r.refuses(said))


def _put(name: str, data: bytes, at: int) -> None:
    """A file of DATA in the directory open AT, in the place of what had the NAME, by one rename."""
    new = "%s.new.%d" % (name, os.getpid())
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=at), "wb") as fh:
            fh.write(data)
        os.rename(new, name, src_dir_fd=at, dst_dir_fd=at)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(new, dir_fd=at)
        raise


def another(of: Of, role: Role, account: str, environ: Mapping[str, str]) -> tuple[Change, ...]:
    """What the agent is to forget of the account that ROLE last ran on, where ACCOUNT, "" for the base, is another (#355). A turn of --serve is no launch of its own, and leaves the record."""
    return () if environ.get("AGENT_SANDBOX_SERVE_TURN") or role.store.on(False).account == account else (module(of.contract).other_account(),)


def of_stores(changes: Iterable[Change], of: Of, stores: Mapping[str, str]) -> list[tuple[str, Change]]:
    """Each of CHANGES with the store that has its file, by the role's own STORES, each by the path that it is of. Of a file that is none of them nothing is changed: it is the user's own."""
    return [(store, c) for c in changes if (store := stores.get(of.contract.base.path + "/" + c.file))]


def changed(store: str, c: Change) -> None:
    """The role's own file, in its STORE, is changed in place as C has it, by one opening through no link: a role that runs has it bound. That it is, or cannot be, is said, and refuses nothing."""
    try:
        place = opened(store, (asbs(store),))  # the way to it is the user's
        if place is None:
            return
        try:
            with open("/proc/self/fd/%d" % place, "r+b") as fh:
                if (after := c.to(fh.read())) is not None:
                    fh.seek(0)
                    fh.write(after)
                    fh.truncate()
        finally:
            os.close(place)
        if after is not None and c.done:
            msg(c.done)
    except IsLink:
        _lacks(c, store, "it is a symbolic link")
    except (Exception, SystemExit) as e:  # the profile's own too: no launch ends for it
        _lacks(c, store, e.strerror if isinstance(e, OSError) and e.strerror else str(e))


def _lacks(c: Change, store: str, why: str) -> None:
    try:
        msg(c.lacks(store, why))
    except Refused as e:  # the sentence itself failed
        for text in e.messages:
            msg(text)
