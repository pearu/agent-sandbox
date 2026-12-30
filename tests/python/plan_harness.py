"""A host for the tests of what a launch decides (agent_sandbox/launch/plan.py, base.py, check.py's table): a home and a project, a profile with a channel of each kind, a second role's store, and the plan of a line's words."""

import os
import pathlib

from agent_sandbox.core import contract, line, policy, stores
from agent_sandbox.core.connect import Of
from agent_sandbox.core.protected import Guard
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import base, check, given, plan

PROFILE = """[agent]
base = ~/.pr
base-env = PR_HOME
account-paths = .login
hide = scratch tmp/deep
project-keys = hide
[channel:docs]
{base}/docs/ = links:yes
{base}/NOTE.md = links:yes
[channel:inner]
{base}/docs/in/
[channel:conf]
{base}/conf.json = outside:~/.conf.json start:{profile}/conf.json
[channel:far]
{base}/far/ = outside:~/far-src
[channel:hist]
{base}/cache/hist.md
[channel:made]
create = yes
~/.made/
"""
DIRS = (".pr/docs", "d/in", "o/in", "far-src", "../proj/sub", "../ext/d")
FILES = (".pr/NOTE.md", ".conf.json", "f", "o/f", "../ext/f", "../proj/g")


class World:
    def __init__(self, top, dirs=DIRS, files=FILES):
        self.top = pathlib.Path(os.path.realpath(top))
        self.home, self.project = self.top / "home", self.top / "proj"
        self.state = self.home / ".local/state/agent-sandbox"
        for d in (self.home, self.project):
            d.mkdir(parents=True)
        for d in dirs:
            (self.home / d).mkdir(parents=True, exist_ok=True)
        for f in files:
            (self.home / f).parent.mkdir(parents=True, exist_ok=True)
            (self.home / f).write_text("the user's")
        self.profile()
        self.store, self.other = (stores.Store.of(str(self.state), "pr", stores.slug(str(self.project)), r) for r in "ab")
        self.account = base.Account("w", str(self.state / "pr/accounts/w"))

    def profile(self, more="", without="", **environ):
        """The profile, with MORE lines, or WITHOUT one."""
        self.contract = contract.read("pr", "/profile", PROFILE.replace(without, "") + more, "", str(self.home), environ)
        assert not self.contract.refused and not self.contract.said, (self.contract.refused, self.contract.said)
        return self

    @property
    def of(self):
        guard = Guard(str(self.home), str(self.state), str(self.home / "conda"), self.contract.base.path, self.contract.accounts.files)
        return Of(self.contract, guard, str(self.project), "a", lambda path: "slug")

    def path(self, text):
        """~ is the home, ./ the project, @a/ and @b/ the roles' directories."""
        for word, to in (("~", self.home), (".", self.project), ("@a", self.store.path), ("@b", self.other.path)):
            if text == word or text.startswith(word + "/"):
                return str(to) + text[len(word):]
        return text

    def said(self, text):
        """TEXT, by the same words."""
        for to, word in ((self.store.path, "@a"), (self.other.path, "@b"), (self.home, "~"), (self.project, ".")):
            text = str(text).replace(str(to), word)
        return text

    def link(self, at, to):
        at = pathlib.Path(self.path(at))
        at.parent.mkdir(parents=True, exist_ok=True)
        at.symlink_to(self.path(to))
        return str(at)

    def of_b(self, *rows):
        """The other role's record: (CHANNEL, MODE, PATH, where it is)."""
        pathlib.Path(self.other.path).mkdir(parents=True, exist_ok=True)
        (pathlib.Path(self.other.path) / "record.tsv").write_text("".join("\t".join(map(self.path, r)) + "\n" for r in rows))

    def given(self, *lines, preset="shared", overlay="auto"):
        """What each key is given by LINES of [connect], said one after the other."""
        x = line.read(["--preset", preset, "--overlay", overlay, *(w for t in lines for w in ("--connect", t)), "pr"], line.Host("asb", {}, lambda w: True, lambda f: True, list))
        return given.given(x, None, given.Host(self.of, {"HOME": str(self.home)}))

    def role(self, c):
        sources = {self.path("~/.pr/conf.json"): self.path("~/.conf.json"), self.path("~/.pr/far"): self.path("~/far-src")}
        return plan.Role(self.store, str(self.state), str(self.home), str(self.project), str(self.top / "session"), c.overlay.value != "off", c.preset.value == "native", sources)

    def places(self, c):
        return plan.asked(c, self.of, self.role(c).sources, plan.hidden(self.contract, None, "a")[0])

    def plan(self, *lines, account=False, **more):
        """The PLACES of a launch alone, with nothing of the base's."""
        c = self.given(*lines, **more)
        p = plan.Plan(Ways())
        plan.planned(p, self.places(c), self.role(c), self.contract.base.path if account else "")
        return p

    def at(self, key, *lines, **more):
        """What a line's place KEY has: its row of the plan, and its mounts, without that of a channel whose path it is too."""
        p, at = self.plan(*lines, **more), self.path(key)
        under_it = [x for x in p.each if x.asked.at == at and x.asked.whose and x.what is plan.What.HOSTS]
        return next(x for x in p.each if x.asked.at == at and x.asked.whose == ""), [m for m in p.mounts if m.at == at][len(under_it):], p

    def based(self, *lines, account=False, **more):
        c = self.given(*lines, **more)
        p = plan.Plan(Ways())
        return p, base.based(p, self.of, self.account if account else None, self.places(c), c.preset.value == "native")

    def table(self, *lines, account=None, file=None, verbose=False, **more):
        """--check's rows, each a (name, mode, what); the last line; and what is said."""
        c = self.given(*lines, **more)
        text, said = check.binds(c, self.of, None if file is None else policy.read(file, ("pr",)), account, self.store, verbose)
        blank, head, *rows, empty, end, last = text.split("\n")
        assert (blank, head, empty, last) == ("", "Binds, outer first:", "", ""), text
        out, held = [], ""
        for r in rows:
            assert r.startswith("  "), r
            name, rest = (held, r[2:]) if held else (r[2:46].rstrip(), r[47:])
            if len(r) > 46 and r[46] != " " and not held or not rest:
                held = r[2:]
                continue
            mode, _, what = rest.strip().partition(" ")
            out.append((self.said(name), mode, self.said(what.strip())))
            held = ""
        return out, end, said

    def tree(self):
        """All that is there: each path, its mode, and its text."""
        out = {}
        for d, ds, fs in os.walk(self.top):
            for p in (os.path.join(d, x) for x in ds + fs):
                s = os.lstat(p)
                out[p] = (s.st_mode, s.st_mtime_ns, os.readlink(p) if os.path.islink(p) else pathlib.Path(p).read_text() if os.path.isfile(p) else "")
        return out
