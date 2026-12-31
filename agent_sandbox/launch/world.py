"""THE WORLD OF A SANDBOX, what is there beside what a line gives (#504, Stage 5a): the host's system, read-only; blank places to write in, the home one of them, or, under `native`, the host's own; the GPUs' nodes; the agent, and asb's tools."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Mapping, Sequence

from ..core import Refused, msg, say
from ..core.external import git
from ..core.links import DIR
from ..core.mounts import How, Mount
from ..core.text import quote, realpath_s
from ..core.values import under
from ..core.which import Agent
from ..core.ways import Ways
from . import start
from .plan import Conda
from .reach import CACHE, Reach, filter_at
from .rows import Row

SYSTEM = ("/usr", "/etc", "/opt", "/lib", "/lib64", "/bin", "/sbin")
CURRENT = "current"  # beside an agent's version, or the tools' environment in use: the link that names it


def world(ways: Ways, home: str, nodes: Sequence[str], native: bool) -> Iterator[Mount]:
    """What is there before anything is given. A place below another comes after it, as the HOME may lie in /tmp."""
    yield from (_shown(d, ways) for d in SYSTEM if ways(d).kind)
    yield Mount("/proc", How.NOTHING, "", by="--proc")
    yield Mount("/dev", How.NOTHING, "", by="--dev")  # a small one, with no device of the host's
    if native:  # /run is root's, and asb has a place of its own there: of it the user's alone
        yield from (Mount(d, How.READ_WRITE, d) for d in ("/tmp", "/var/tmp") if ways(d).kind)
        yield Mount("/run", How.NOTHING, "")
        yield Mount(home, How.READ_WRITE, home)
        if ways(own := "/run/user/%d" % os.getuid()).kind:
            yield Mount(own, How.READ_WRITE, own)
    else:
        yield from (Mount(d, How.NOTHING, "") for d in ("/tmp", "/var/tmp", "/run", home, home + "/.cache"))
    yield from (Mount(n, How.READ_WRITE, n, by="--dev-bind") for n in nodes)
    if nodes:
        yield _shown("/sys", ways)  # where the driver's library reads what each device is
    # where a link of the system's leads out of what is shown: another disk for /usr/local, and the resolver's file, in /run
    if ways.text("/usr/local") is not None and ways("/usr/local").kind == DIR:
        yield _shown(ways("/usr/local").target, ways)
    if ways.text("/etc/resolv.conf") is not None and ways("/etc/resolv.conf").kind and not under(ways("/etc/resolv.conf").target, "/etc"):
        yield _shown(ways("/etc/resolv.conf").target, ways)


def _shown(path: str, ways: Ways) -> Mount:
    return Mount(path, How.READ_ONLY, ways(path).target)


def agent(a: Agent, home: str, native: bool) -> Iterator[Mount]:
    """A's version, the whole of its directory and nothing beside it, read-only under `native` too; or its file alone, but where `native` has it there with the HOME."""
    if a.directory or not (native and under(a.path, home)):
        yield Mount(a.directory or a.path, How.READ_ONLY, a.directory or a.path)


def tools(slot: str, ways: Ways) -> Iterator[Mount]:
    """The tools' environment in use, at SLOT, "" for none."""
    if slot:
        yield _shown(slot, ways)


def conda(r: Reach, home: str, project: str) -> Conda:
    """What the role has of conda's, by R; nothing of it, where conda is not in play. Refused: it is to be asb's own, and that is not installed."""
    c, active = r.conda, r.conda.env if os.path.isdir(r.conda.env) else ""
    if not c.play or not (c.base or active):
        return Conda("", "", "", "", "")
    tool = c.whose.tool if c.whose and c.whose.own else ""
    if c.whose and tool and not os.access(tool + "/micromamba", os.X_OK):
        raise Refused(1, "conda base = sandbox (%s), but agent-sandbox's micromamba is not installed (%s/micromamba): run install.sh, which installs it -- or set [conda] base = host to use the host's conda" % (c.whose.why, tool))
    return Conda(c.base, tool, active, "read-write" if r.write.value == "1" else "read-only", realpath_s(project, r.pkgs.value or home + CACHE))


def names(*directories: str) -> Iterator[Row]:
    """The link that names each of DIRECTORIES, "" for none, as the one in use, so that an asb that runs inside finds the same. Under `native` the host's own is there."""
    yield from (Row(os.path.join(os.path.dirname(d), CURRENT), text=os.path.basename(d)) for d in directories if d)


# bwrap's words that are no mount: nothing of the host's is shared but the network, where the mode says so; the role is the user, and has no capability; and it has no variable but what it is told
APART = ("--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv")


def told(directory: str, network: bool, calls: str) -> list[str]:
    """Those words, for a sandbox that starts in DIRECTORY, shares the host's NETWORK, or pasta's, and has its system calls filtered by the file CALLS, "" for none."""
    return [*APART, "--uid", str(os.getuid()), "--gid", str(os.getgid()), "--chdir", directory, *(["--share-net"] if network else []), *([start.FILTER, calls] if calls else [])]


def filtered(r: Reach, environ: Mapping[str, str], project: str, tell: Callable[[bool, str], None]) -> None:
    """What is said of R's filter of system calls. Refused: somebody asked for one, and this host has none; by default a launch goes on without it, and says so each time."""
    if r.seccomp.value != "on":
        return
    if r.filter:
        tell(False, "seccomp: default-deny syscall filter on (%s)" % r.filter)
        return
    lacks = "no seccomp filter for %s at %s" % (os.uname().machine, filter_at(environ, project))
    if r.seccomp.where:
        raise Refused(1, "%s: %s; re-run install.sh (needs libseccomp and pyseccomp), or set AGENT_SANDBOX_SECCOMP=off." % (r.seccomp.said(), lacks))
    tell(True, "WARNING: %s, so this session runs WITHOUT one." % lacks)
    tell(True, "  Re-run install.sh to compile it (needs libseccomp and pyseccomp), or set AGENT_SANDBOX_SECCOMP=off to stop asking.")
    tell(True, "  It matters here: the AppArmor profile install.sh installs for bwrap permits user namespaces to everything under it, so seccomp is what stops the agent making one and regaining capabilities.")


def no_author(project: str, environ: Mapping[str, str]) -> None:
    """A repository at PROJECT that names no author by itself is said, with how to name one, as the user's own ~/.gitconfig is not in the sandbox."""
    try:
        top = git.toplevel(project, environ)
        named = not top or git.identity(project, environ)
    except OSError:  # no git on this host
        return
    if not named:
        msg("no repo-local git identity; commits inside the sandbox will fail")
        say("               (~/.gitconfig is not bound in). Set it once, from a HOST shell:\n" + "".join("                 git -C %s config user.%s \"$(git config --global user.%s)\"\n" % (quote(top), x.ljust(5), x) for x in ("name", "email")))
