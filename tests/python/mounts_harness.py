"""A launch's list of mounts over a host of its own, for the tests of what the links and the pins make of it (#504, Stage 5a): a home, a project in it, what is outside, and asb's state; the words of bwrap as the engine writes
them for the paths that a test declares; and what of the host each path of the sandbox has once every mount in turn is put over the tree, told by the kernel's own following and by nothing of the package's."""

import os
import pathlib

from agent_sandbox.core.mounts import How, Mount, Place, moved
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import links, pins
from agent_sandbox.launch.rows import Row, row

READS = ("copy", "seed-only")
ARGS = {"--unshare-all": 0, **dict.fromkeys(("--perms", "--tmpfs", "--proc", "--dev", "--remount-ro"), 1), **dict.fromkeys(("--setenv", "--symlink", "--bind", "--ro-bind", "--dev-bind"), 2), "--overlay-src": 5}


def mounting(word):
    """Is WORD an option of bwrap's by which something of the host's is mounted? A path may have `bind` in it too."""
    return word.startswith("--") and "bind" in word


def rows(words, ways):
    """The list of a launch, by bwrap's words for its mounts and links, in which a test writes it."""
    out, n = [], 0
    while n < len(words):
        option, args = words[n], words[n + 1:n + 1 + ARGS[words[n]]]
        n += 1 + len(args)
        if option == "--symlink":
            out.append(Row(args[1], text=args[0]))
        elif option == "--overlay-src":  # SOURCE --overlay UPPER WORK AT
            out.append(row(Mount(args[4], How.LAYER, args[0], upper=args[2], work=args[3]), ways))
        elif option in ("--tmpfs", "--proc", "--dev"):
            out.append(row(Mount(args[0], How.NOTHING, "", by="" if option == "--tmpfs" else option), ways))
        elif mounting(option):
            out.append(row(Mount(args[1], How.READ_ONLY if option == "--ro-bind" else How.READ_WRITE, args[0], by=option if option == "--dev-bind" else ""), ways))
    return out


class Case:
    def __init__(self, top: pathlib.Path, state: str = "home/.local/state/asb"):
        self.top = pathlib.Path(os.path.realpath(top))
        self.home, self.project, self.ext, self.state, self.session = (self.top / x for x in ("home", "home/proj", "ext", state, "run/s"))
        for d in self.project / "sub/in", self.ext / "d/in", self.state, self.session:
            d.mkdir(parents=True)
        for f in self.project / "f", self.project / "sub/g", self.ext / "f", self.ext / "d/in/x":
            f.write_text("x")
        self.declared: dict[str, Place] = {}
        self.how: list[tuple[str, str]] = []  # what each of them is given in bwrap's words: (path, mode)
        self.more = {}
        self.faults: dict[str, str] = {}  # a target that no line may declare, and why

    def link(self, at, to):
        path = pathlib.Path(self.path(at))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(self.path(to) if str(to).startswith(("%", "/")) else to)
        return str(path)

    def path(self, x):
        for a, b in ("%H", self.home), ("%J", self.project), ("%X", self.ext), ("%S", self.state):
            x = str(x).replace(a, str(b))
        return x

    def declare(self, at, mode, source="", channel=""):
        at = self.path(at)
        self.declared[at] = Place(at, self.path(source), mode, channel)
        return at

    def store(self, at, directory=True):
        """The role's own at a place, as asb has made it."""
        s = self.state / "stores" / at.strip("/").replace("/", "_")
        s.parent.mkdir(exist_ok=True)
        if not s.exists():
            s.mkdir() if directory else s.write_text("")
        return str(s)

    def words(self, project="--bind"):
        """As the engine has them: the system, a blank home, the PROJECT by that option, then each declared path by its depth."""
        own, bound = str(self.state / "upper/project"), [project, str(self.project), str(self.project)]
        if project == "--overlay":
            os.makedirs(own, exist_ok=True)
            bound = ["--overlay-src", str(self.project), project, own, own + ".work", str(self.project)]
        w = ["--unshare-all", "--ro-bind", "/usr", "/usr", "--perms", "700", "--tmpfs", str(self.home), "--setenv", "A", "b", *bound]
        for at, p in sorted(self.declared.items(), key=lambda x: x[0].count("/")):
            source = os.path.realpath(p.source or at)
            if p.mode == "hide":
                w += ["--tmpfs", at]
            elif p.mode in ("own", *READS):
                w += ["--bind", self.store(at, not os.path.isfile(source)), at]
            elif os.path.exists(source):
                if p.mode == "copy-on-write" and os.path.isdir(source):
                    upper = self.state / "upper" / at.strip("/").replace("/", "_")
                    upper.mkdir(parents=True, exist_ok=True)
                    w += ["--overlay-src", source, "--overlay", str(upper), str(upper) + ".work", at]
                else:
                    w += ["--ro-bind" if p.mode == "read-only" else "--bind", source, at]
        return [*w, "--remount-ro", str(self.home)]

    @property
    def told(self):
        more = {"own": (str(self.state), str(self.session)), "moved": moved(str(self.home), str(self.project)), **self.more}
        return links.Told(str(self.home), str(self.project), more.pop("own"), self.declared, **more)

    def fault(self, x):
        return next((why for target, why in self.faults.items() if (x.target + "/").startswith(target + "/")), "")

    def go(self, approved=(), reads=(), words_=None, ways=None):
        """The links and the pins of a launch; what of it was approved, and the same table for every path."""
        self.ways = ways or Ways()
        self.rows = rows(words_ or self.words(), self.ways)
        self.linked = links.linked(self.rows, self.told, self.ways, self.fault, reads)
        found = links.brought(self.rows, self.told, self.ways, self.fault, approved)
        self.all = links.put_in(self.linked.rows, found)
        self.pinned = pins.pinned(self.all, self.told, self.ways)
        self.cover = self.pinned.cover
        return self.linked


def option(r):
    return "--overlay" if r.mount and r.mount.how is How.LAYER else r.words[0]


def binds(listed):
    """(option, source, place) of each row that mounts, in their order."""
    return [(option(r), r.source, r.at) for r in listed if r.mount]


def has(listed, paths):
    """What each of PATHS shows once every mount in turn is put over the tree: (the host's path, by its real one, or of a layer the one that the role's own directory has or would have, "" for nothing of the host's; may it be written there)."""
    out = dict.fromkeys(paths, ("", False))
    for r in listed:
        name = option(r)
        for p in paths if r.mount else ():
            if p == r.at or p.startswith(r.at.rstrip("/") + "/"):
                below = p[len(r.at.rstrip("/")):]
                out[p] = (os.path.realpath(r.source) + below, "ro" not in name) if mounting(name) else (r.mount.upper + below, True) if name == "--overlay" else ("", False)
    return out
