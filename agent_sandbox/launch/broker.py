"""A LAUNCH'S SSH (#504, Stage 5a): an agent of the session's own, which holds each key for just the hosts that it is for, and what the role is shown beside it: the agent's socket, and ssh's public files. A private key never goes in.

IN ORDER. ssh's files are judged (launch/ssh_files.py) before any program of ssh's runs; so much is decided with the launch's other mounts. Once nothing is left to be asked, ssh says what each host's name stands for, and each has to have
its key on record. Then, before any store is made, the agent is started and given the keys; where what comes after it fails, it is ended. Under `strict` the hosts are what the firewall opens beside the proxy, by their addresses, and the
only names that the role can resolve.

A KEY THAT LIES WHERE A SANDBOX CAN BE GIVEN TO WRITE is loaded from the opening of what was judged; any other by its path, with the certificate beside it."""

from __future__ import annotations

import contextlib
import os
import pwd
from collections.abc import Callable, Collection, Iterator, Mapping
from typing import NamedTuple

from ..core import ENC, ERRS, Refused, files, msg
from ..core.external import ssh
from ..core.links import FILE
from ..core.mounts import How, Mount
from ..core.protected import Guard
from ..core.text import realpath_s
from ..core.values import under
from ..core.ways import Ways
from .reads import Reads
from .ssh_files import SYSTEMS, Asked, Files, Judge, Key, judged, not_run


HOSTS = "/etc/hosts"


class Load(NamedTuple):
    """A KEY, and the hosts that it is for, its LIMITS, each once, by ssh-add's words; none for a key with no limit."""

    key: Key
    limits: dict[str, None]


class Broker:
    """What is ASKED for, in SESSION, the session's directory. SAY says a sentence: always, or with --verbose alone. Refused, and nothing is made or run: a file of ssh's is not to be gone by, or a program is missing."""

    def __init__(self, asked: Asked, guard: Guard, project: str, session: str, environ: Mapping[str, str], say: Callable[[bool, str], None]) -> None:
        self.asked, self.project, self.session, self.environ, self.say = asked, project, session, environ, say
        self.home, ways = guard.home, Ways()
        self.judge = Judge(guard, project, ways)
        self.files: Files = judged(asked, self.judge)
        if text := not_run(self.files):
            say(True, text)
        if ssh.lacking(environ):
            raise Refused(1, "ssh-agent/ssh-add/ssh-keygen not found (install openssh-client)")
        self.known_hosts = guard.home + "/.ssh/known_hosts"
        if not self.files.hosts:
            raise Refused(1, "%s not readable; --ssh needs pre-trusted host keys there" % self.known_hosts)
        self.socket = session + "/agent.sock"
        self.variable = ("--setenv", "SSH_AUTH_SOCK", self.socket)
        self.shows = {"/.ssh/" + name: path for name, path in (("known_hosts", self.files.hosts), ("config", self.files.config)) if path}
        # ssh takes an included file of the system's only from root or from the user, and inside root is neither: so the role has copies that are the user's
        d = SYSTEMS + "/ssh_config.d"
        self.copies = {name: path for name in (files.listed(d) if os.path.isdir(d) else []) if (path := self.judge.place(d + "/" + name)) and ways(path).kind == FILE and os.access(path, os.R_OK)}
        self.opened: set[str] = set()  # the places at which what was judged is bound by its opening
        self.loads: dict[str, Load] = {}  # by where each key really is
        self.firewall: list[str] = []
        self.names: list[str] = []

    @property
    def pinned(self) -> bool:
        return self.asked.mode == "strict" and self.asked.hosts != ()

    def mounts(self) -> list[Mount]:
        """What the role is shown, but for the public half of each key, which is known once ssh was asked."""
        root = pwd.getpwuid(0).pw_dir  # by which ssh would go, were the role ever mapped to it
        at = {realpath_s("/", home + name): path for home in dict.fromkeys((self.home, root)) for name, path in self.shows.items()}
        self.opened |= at.keys()
        return [Mount(self.socket, How.FILE, self.socket, directory=False), *(Mount(x, How.READ_ONLY, path, directory=False) for x, path in at.items()),
                *(Mount(path, How.READ_ONLY, "%s/ssh_config.d/%s" % (self.session, name), directory=False) for name, path in self.copies.items()),
                *([Mount("/etc/hosts", How.READ_ONLY, self.session + "/etc-hosts", directory=False)] if self.pinned else [])]

    def resolves(self, places: Collection[str]) -> list[Mount]:
        """Each host is resolved, and which key is for it; the public half of each key, at its place, but where one of PLACES, those that a line gives something, has that place in it. Refused: a host cannot be reached so."""
        login = pwd.getpwuid(os.getuid()).pw_name
        keys: dict[Key, None] = {}

        def loads(names: tuple[str, ...], lacks: str, limit: str = "") -> None:
            key = self.files.key or next((self.judge.key(x) for x in map(self._at_home, names) if x != "none" and not x.endswith("_sk") and self._readable(x)), None)
            if key is None:
                raise Refused(1, lacks + "; pass --ssh-key PATH")
            keys[key] = None
            load = self.loads.setdefault(key.path, Load(key, {}))
            if limit:
                load.limits[limit] = None
        for spec in self.asked.hosts:
            h = ssh.resolved(spec, self.environ)
            if h is None:
                raise Refused(1, "cannot resolve '%s' (ssh -G failed)" % spec)
            name = h.name if h.port == "22" else "[%s]:%s" % (h.name, h.port)
            if not ssh.on_record(name, self.known_hosts, self.environ):
                raise Refused(1, "no trusted host key for '%s' (--ssh %s) in %s. Connect once from a HOST shell to record it: ssh %s" % (name, spec, self.known_hosts, spec))
            # a limit has the user only where one was asked for: on the line, or by ssh's configuration
            loads(h.keys, "no readable private key for '%s'" % spec, ("%s@" % h.user if "@" in spec or h.user != login else "") + name)
            if self.pinned:
                self._opens(h)
        if self.asked.unrestricted:
            h = None if self.files.key else ssh.resolved("agent-sandbox.invalid", self.environ)
            loads(h.keys if h else (), "no readable private key found under ~/.ssh")
        out = [Mount(k.at, How.READ_ONLY, k.public, directory=False) for k in keys if k.public and not any(under(k.at, x) for x in places)]
        self.opened |= {m.at for m in out}
        for k in keys:
            if not k.public:
                self.say(False, "session agent: no readable %s.pub; inside the sandbox ssh offers this key only where the config does not say IdentitiesOnly yes" % k.named)
        return out

    def _at_home(self, key: str) -> str:
        return self.home + key[1:] if key.startswith("~/") else key

    def _readable(self, key: str) -> bool:
        path = os.path.join(self.project, key)
        return os.path.isfile(path) and os.access(path, os.R_OK)

    def _opens(self, h: ssh.Host) -> None:
        """The firewall lets the role reach H on its port, and it has its name there. Nothing but addresses and numbers goes into the firewall's text."""
        at = ssh.addresses(h.name, self.environ)
        if at is None:
            raise Refused(1, "strict --ssh needs 'getent' to resolve hosts and pin the firewall; not found.")
        if not at:
            raise Refused(1, "strict --ssh: cannot resolve '%s' to an IPv4 address to pin the firewall (IPv6-only is not supported yet)." % h.name)
        rules, names = (["  ip daddr %s tcp dport %d accept" % (x, int(h.port)) for x in at], ["%s %s" % (x, h.name) for x in at])
        if rules[0] not in self.firewall:
            self.firewall += rules
        if names[0] not in self.names:
            self.names += names
        self.say(True, "strict --ssh: %s reachable at %s on port %s (direct, outside the proxy)" % (h.name, " ".join(at), h.port))

    @contextlib.contextmanager
    def running(self, r: Reads) -> Iterator[None]:
        """The session's files are there, and its agent runs, with its keys, each read by R. Where it cannot, or what is done meanwhile fails, the agent is ended."""
        self._writes()
        pid = ssh.agent(self.socket, self.environ)
        if not pid:
            raise Refused(1, "ssh-agent failed to start")
        try:
            self._put("agent.pid", b"%d\n" % pid)  # at once: whoever ends the session goes by it, a signal's handler too
            for load in self.loads.values():
                self._add(load, r)
            yield
        except BaseException:
            ssh.ends(pid)
            raise

    def _add(self, load: Load, r: Reads) -> None:
        key, life = load.key, "  (lifetime %s)" % self.asked.timeout if self.asked.timeout else ""
        if load.limits:  # said always for one that is loaded by its opening, as that is what a prompt names
            self.say(not key.alone, "session agent: %s constrained to: %s%s" % (key.named, " ".join(load.limits), life))
        else:
            self.say(True, "session agent: %s UNRESTRICTED%s" % (key.named, life))
        opening = None
        if not key.alone:
            if os.path.lexists(key.path + "-cert.pub"):
                self.say(True, "session agent: %s-cert.pub is not loaded, as %s lies where a sandbox can be given to write" % (key.named, key.named))
            opening = r.source(key.path, FILE)
        try:
            gone = opening is None and not key.alone
            if gone or not ssh.add(os.path.join(self.project, key.named), opening, load.limits, self.known_hosts, self.asked.timeout, self.socket, self.environ):
                raise Refused(1, "ssh-add failed for %s" % key.named)
        finally:
            if opening is not None:
                os.close(opening)

    def _writes(self) -> None:
        """The session's own: the copies of the system's files; and under `strict` the hosts' file, the host's own with the names behind it, and the firewall's lines (_as_launch_pasta)."""
        if self.copies:
            os.mkdir(self.session + "/ssh_config.d", 0o700)
        for name, path in self.copies.items():
            try:
                with open(path, "rb") as fh:
                    self._put("ssh_config.d/" + name, fh.read())
            except OSError as e:
                raise Refused(1, "cannot copy %s/ssh_config.d/%s for the sandbox's ssh: %s" % (SYSTEMS, name, e.strerror)) from e
        if self.pinned:
            try:
                self._put("etc-hosts", files.read_if_regular(os.path.realpath(HOSTS)) + _lines(self.names))
                self._put("ssh.nft", _lines(self.firewall))
            except OSError as e:
                raise Refused(1, "strict --ssh: cannot write in %s: %s" % (self.session, e.strerror)) from e

    def _put(self, name: str, content: bytes) -> None:
        with open(os.open(self.session + "/" + name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as fh:
            fh.write(content)


def _lines(xs: list[str]) -> bytes:
    return "".join(x + "\n" for x in xs).encode(ENC, ERRS)


def read(said: list[str]) -> Asked:
    """What the engine SAID of the line's ssh: is it unrestricted, its key and for how long, the network's mode, and the hosts."""
    unrestricted, key, timeout, mode, *hosts = said
    return Asked(tuple(dict.fromkeys(hosts)), unrestricted == "1", key, timeout, mode)


def aloud(loud: bool) -> Callable[[bool, str], None]:
    def say(always: bool, text: str) -> None:
        if always or loud:
            msg(text)
    return say
