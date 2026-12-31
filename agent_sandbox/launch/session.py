"""A LAUNCH'S SESSION AT THE PROXY (#504, Stage 5a): the token by which the proxy knows it, the lists by which it lets it out, the proxy's address inside, and the CA by which the proxy's answers are trusted there. And, for a profile
that runs a proxy of its own, which program that is and at which port.

All of it is decided first, the text of each file with it. The files are made once nothing is left to be asked, in the session's directory, which no sandbox is given (core/protected.py): the proxy reads the lists there at each request, by
the names that components/allowlist_addon.py has, and only while the session lives. THE BUNDLE is the system's with the proxy's CA behind it, whole or not at all, and is the session's own: none of another launch's is ever bound."""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple

from ..core import ENC, ERRS, Refused, files, proxy, read_text
from ..core.conda import home as asbs_home
from ..core.contract import Contract
from ..core.line import Line
from ..core.mounts import How, Mount
from ..core.values import denies
from ..core.ways import Ways
from . import strict
from .reach import Reach

BUNDLES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem")  # the system's own, by distribution
# what each tool with a store of its own reads its bundle from; libmamba reads the one of its own name alone
OF_A_BUNDLE = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "CONDA_SSL_VERIFY", "MAMBA_SSL_VERIFY", "PIP_CERT", "GIT_SSL_CAINFO", "NODE_EXTRA_CA_CERTS", "NPM_CONFIG_CAFILE", "CARGO_HTTP_CAINFO")
FILTERS = ("proxy", "strict")  # the modes in which a proxy does
_CERTIFICATE = re.compile(b"-----BEGIN CERTIFICATE-----[^-]*-----END CERTIFICATE-----")  # its text has no `-`: so one that is cut off takes nothing of what follows it
_HEAD = """# agent-sandbox --allow for %s. Honoured by the proxy addon only while
# the process recorded in owner.id is alive. One host per line; a leading
# dot matches the domain and its subdomains.
"""


class Asked(NamedTuple):
    """The network's MODE, and the PORT of the host's proxy; the hosts that are ALLOWed beside the global list, and those that are DENIED. Is the session RETRIEVE-ONLY, may it reach every PUBLIC host, and what of GIT over HTTPS: `fetch` alone, or
    `refuse`, "" for all of it?"""

    mode: str
    port: str
    allow: tuple[str, ...]
    deny: tuple[str, ...]
    retrieve_only: bool
    public: bool
    git: str

    @classmethod
    def of(cls, r: Reach, port: str) -> Asked:
        return cls(r.net.value, port, r.allow, r.deny, r.retrieve_only, r.public, r.git)


def unheard(x: Line, r: Reach) -> list[str]:
    """A sentence for each thing that somebody asked of the proxy, for the line X or by the file, where none filters; each as it was said."""
    if r.net.value in FILTERS:
        return []
    line = x.each("--allow")
    said = [("--allow", bool(line)), ("[allow]", any(h not in line for h in r.allow)), ("[deny]", bool(r.deny)), ("[net] retrieve-only", r.retrieve_only), ("[net] hosts = public", r.public), ("[net] git = " + r.git, r.git != "")]
    return ["%s is ignored with %s (no egress proxy in that mode)" % (what, r.net.said()) for what, asked in said if asked]


class Session:
    """At the proxy, for what is ASKED under the profile C: in DIRECTORY, the session's. SAY says a sentence: always, or with --verbose alone. Refused, with nothing made: its proxy is to be one of its own, and cannot be."""

    def __init__(self, asked: Asked, c: Contract, directory: str, environ: Mapping[str, str], say: Callable[[bool, str], None], ways: Ways) -> None:
        self.asked, self.directory, self.environ, self.ways = asked, directory, environ, ways
        self.program, self.port = own_proxy(c, asked.port, environ, say) if c.self_contained else ("", asked.port)
        self.token = os.urandom(16).hex()
        self.files: dict[str, bytes] = {name: text.encode(ENC, ERRS) for name, text in lists(asked, c, os.path.basename(directory), say).items()}
        if self.port != proxy.USUAL:
            say(False, "proxy: port %s (install.sh's choice in ~/.config/agent-sandbox/proxy-port, or %s)" % (self.port, proxy.KNOB))
        self.system = next((x for x in BUNDLES if os.access(x, os.R_OK)), "")
        self.record = ""  # where the bundle is bound, and the hash of the system's part of it, for a look at the running role
        self._trusts(say)

    def _trusts(self, say: Callable[[bool, str], None]) -> None:
        if not self.system:
            say(True, "warning: no system CA bundle found; nothing inside the sandbox will trust the proxy's CA")
            return
        ca = self.environ.get("AGENT_SANDBOX_PROXY_CA") or self.environ["HOME"] + "/.mitmproxy/mitmproxy-ca-cert.pem"
        own, why = certificates(ca)
        if why:
            say(True, "warning: proxy CA '%s' %s: HTTPS through the proxy will fail (run install.sh, or set AGENT_SANDBOX_PROXY_CA)" % (ca, why))
            return
        with open(self.system, "rb") as fh:
            system = fh.read()
        self.files["ca-bundle.crt"] = system + (b"" if system.endswith(b"\n") else b"\n") + own
        self.record = "%s\t%s" % (self.ways(self.system).target, hashlib.sha256(system).hexdigest())

    def mounts(self) -> list[Mount]:
        return [Mount(self.ways(self.system).target, How.READ_ONLY, self.directory + "/ca-bundle.crt", directory=False)] if "ca-bundle.crt" in self.files else []

    def variables(self) -> dict[str, str]:
        """Those that the role has for it. What the caller set of a bundle's is the caller's, and forwarded as it is. Under `strict` the proxy's address is known inside the network's namespace alone, and set there (strict.py)."""
        out = strict.address(self.token, "127.0.0.1", self.port) if self.asked.mode == "proxy" else {}
        out |= dict.fromkeys(("NO_PROXY", "no_proxy"), "127.0.0.1,localhost")
        if self.system:
            out |= {**dict.fromkeys(OF_A_BUNDLE, self.system), "SSL_CERT_DIR": os.path.dirname(self.system)}
        return {name: value for name, value in out.items() if name not in (*OF_A_BUNDLE, "SSL_CERT_DIR") or name not in self.environ}

    def makes(self) -> None:
        """Its files, each the user's alone; the token last, by which the proxy takes the session for one."""
        for name, content in {**self.files, "proxy.token": self.token.encode() + b"\n"}.items():
            files.own(self.directory + "/" + name, content)


def lists(a: Asked, c: Contract, session: str, say: Callable[[bool, str], None]) -> dict[str, str]:
    """What the proxy reads of a SESSION, by its name, for what A asks under the profile C: each file's text."""
    denied = []
    for d in a.deny:
        if own := next((h for h in c.allow if denies(d, h)), ""):  # without which the agent cannot work
            say(True, "[deny] %s would take the profile's own host %s; not denied" % (d, own))
        else:
            denied.append(d)
    out = {"allow.txt": _HEAD % session + _lines([*a.allow, *c.allow]), "deny.txt": _lines(denied)}
    if denied:
        say(False, "denied this session: %s" % " ".join(denied))
    if a.retrieve_only:
        out["retrieve-only.txt"] = _lines(c.allow)
        say(False, "retrieve-only: GET and HEAD only, a GraphQL query, and git's fetch where [net] git allows it, but to the profile's own hosts")
    if a.public:
        out["hosts-public.txt"] = ""
        say(False, "hosts: every public host (the allowlist does not apply to this session)")
    if a.git:
        out["git-refuse.txt" if a.git == "refuse" else "git-push-refuse.txt"] = ""
        say(False, "git transport: %s" % ("refused" if a.git == "refuse" else "fetch only"))
    if a.allow:
        say(False, "session allowlist: %s (this session only, on top of the global allowlist)" % " ".join(a.allow))
    if c.allow:
        say(False, "profile '%s' allows: %s (its dot-file's [allow], every launch)" % (c.name, " ".join(c.allow)))
    return out


def lets(host: str, a: Asked, c: Contract, environ: Mapping[str, str]) -> bool:
    """Does the proxy let HOST through to a session that asks for A under C? By the session's lists and the account's own, as components/allowlist_addon.py goes by them, for a host by its plain name."""
    has, account = lists(a, c, "", lambda *_: None), environ["HOME"] + "/.config/agent-sandbox/allowlist.txt"

    def folded(name: str) -> str:
        with contextlib.suppress(UnicodeError):
            name = name[:name.startswith(".")] + name.removeprefix(".").encode("idna").decode("ascii")
        return name.lower().removesuffix(".")

    def on(text: str) -> bool:
        return any(x.removeprefix(".") == host or x[:1] == "." and host.endswith(x) for x in (folded(y.partition("#")[0].strip()) for y in text.splitlines()))
    return not on(has["deny.txt"]) and (a.public or on(has["allow.txt"]) or on(read_text(account) if os.access(account, os.R_OK) else ""))


def _lines(xs: Sequence[str]) -> str:
    return "".join(x + "\n" for x in xs)


def certificates(path: str) -> tuple[bytes, str]:
    """Those in the file PATH, and nothing else of it, as a CA's own key may stand there too; or why there are none."""
    try:
        with open(path, "rb") as fh:
            found = _CERTIFICATE.findall(fh.read())
    except FileNotFoundError:
        return b"", "not found"
    except IsADirectoryError:
        return b"", "is a directory"
    except OSError as e:
        return b"", "cannot be read (%s)" % e.strerror
    return b"".join(x + b"\n" for x in found), "" if found else "has no certificate in it"


def own_proxy(c: Contract, port: str, environ: Mapping[str, str], say: Callable[[bool, str], None]) -> tuple[str, str]:
    """The program of a proxy that is C's own, and its port: the account's, PORT, or the next above it that nobody listens at. The keeper's supervisor starts it (_as_own_proxy_start). Refused: something that it needs is not there."""
    lead, given, conf = "profile '%s' runs a proxy of its own, and " % c.name, environ.get("AGENT_SANDBOX_MITMDUMP", ""), environ["HOME"] + "/.config/agent-sandbox"
    program = given or asbs_home(environ) + "/proxy-env/bin/mitmdump"
    if not (os.path.isfile(program) and os.access(program, os.X_OK)):
        raise Refused(1, lead + ("AGENT_SANDBOX_MITMDUMP=%s is not an executable file" % given if given else "there is no mitmdump in %s/proxy-env: run install.sh, which builds it, or set AGENT_SANDBOX_MITMDUMP" % asbs_home(environ)))
    if not os.access(conf + "/allowlist_addon.py", os.R_OK):
        raise Refused(1, lead + "its addon %s/allowlist_addon.py is missing: run install.sh" % conf)
    if not os.access(conf + "/mitmproxy/mitmproxy-ca.pem", os.R_OK):
        raise Refused(1, lead + "%s/mitmproxy/mitmproxy-ca.pem, the link to the proxy's CA, is missing or leads nowhere: run install.sh" % conf)
    taken = listening()
    free = next((n for n in range(int(port), 65536) if n not in taken), 0)
    if not free:
        raise Refused(1, lead + "no port above %s is free for it" % port)
    say(True, "%s: proxy of its own at 127.0.0.1:%d%s" % (c.name, free, "" if str(free) == port else " (the account's port, %s, is in use)" % port))
    return program, str(free)


def listening() -> set[int]:
    """The TCP ports at which something listens on this host, at whatever address."""
    out = set()
    for table in "/proc/net/tcp", "/proc/net/tcp6":
        if os.path.exists(table):
            with open(table, encoding=ENC) as fh:
                out |= {int(row[1].rpartition(":")[2], 16) for row in map(str.split, fh) if row[3] == "0A"}
    return out
