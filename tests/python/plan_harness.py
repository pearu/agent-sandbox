"""A host for the tests of what a launch decides (agent_sandbox/launch/plan.py, base.py, check.py's table): a home and a project, a profile with a channel of each kind, a second role's store, and the plan of a line's words."""

import contextlib
import dataclasses
import os
import pathlib
import shutil
import stat

import agent_sandbox.trust as trust
from agent_sandbox.core import contract, line, module, policy, stores
from agent_sandbox.core.conda import Conda
from agent_sandbox.core.connect import Of
from agent_sandbox.core.links import Link, Record, followed, kind
from agent_sandbox.core.protected import Guard
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import base, check, given, mounted, plan, reach
from conftest import ROOT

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
TRUE = os.path.realpath("/bin/true")  # an agent, where it leads, as a launch has it
FILES = (".pr/NOTE.md", ".conf.json", "f", "o/f", "../ext/f", "../proj/g")


class World:
    root = "~/conda"  # asb's conda root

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
        self.programs = self.top / "programs"  # a bwrap, which the question looks for and does not run
        self.programs.mkdir()
        (self.programs / "bwrap").write_text("#!/bin/sh\necho bubblewrap 0.12.0\n")  # --check asks it for its version
        (self.programs / "bwrap").chmod(0o755)
        self.ca = self.top / "ca.pem"
        self.ca.write_text("-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n")
        self.store, self.other = (stores.Store.of(str(self.state), "pr", stores.slug(str(self.project)), r) for r in "ab")
        self.account = base.Account("w", str(self.state / "pr/accounts/w"))

    def profile(self, more="", without="", **environ):
        """The profile, with MORE lines, or WITHOUT one."""
        self.contract = contract.read("pr", "/profile", PROFILE.replace(without, "") + more, "", str(self.home), environ)
        assert not self.contract.refused and not self.contract.said, (self.contract.refused, self.contract.said)
        return self

    @property
    def of(self):
        guard = Guard(str(self.home), str(self.state), self.path(self.root), self.contract.base.path, self.contract.accounts.files)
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
        return plan.Role(self.store, str(self.state), str(self.home), str(self.project), str(self.top / "session"), c.overlay.value != "off", c.preset.value == "native", plan.sources(self.of))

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

    def looked(self, *lines, **more):
        """What a launch would do, as --check finds it (mounted.looked), for the words of `ask`."""
        groups, env, _ = self.words(*lines, **more)
        with contextlib.chdir(self.project):
            of, gate = trust.judge(str(self.project), str(self.top / "profiles"), "asb", "pr", env)
            return mounted.looked(of._replace(slug=lambda path: "slug", role="a"), str(self.top / "sessions/check"), groups, env, gate)

    def table(self, *lines, account=None, file=None, verbose=False, **more):
        """--check's rows, each a (name, mode, what); the lines below them; the last line; and what is said of the FILE's hidden names."""
        c = self.given(*lines, **{k: v for k, v in more.items() if k in ("preset", "overlay")})
        hide = plan.hidden(self.contract, None if file is None else policy.read(file, ("pr",)), "a")
        text = check.binds(self.looked(*lines, account=account, hide=hide, **more), c, self.of, account, verbose)
        blank, head, *rows, empty, end, last = text.split("\n")
        assert (blank, head, empty, last) == ("", "Binds, outer first:", "", ""), text
        out, held, self.below = [], "", []
        for r in rows:
            assert r.startswith("  "), r
            name, rest = (held, r[2:]) if held else (r[2:46].rstrip(), r[47:])
            if not held and " " in r[2:46].strip() and r[46:47] != " ":  # a sentence of no place
                self.below.append(self.said(r[2:]))
                continue
            if len(r) > 46 and r[46] != " " and not held or not rest:
                held = r[2:]
                continue
            mode, _, what = rest.strip().partition(" ")
            out.append((self.said(name), mode, self.said(what.strip())))
            held = ""
        return out, end, hide[1]

    def on_disk(self, more="", code=""):
        """The profile as a launch reads it, with MORE lines, and more CODE in its module."""
        d = self.top / "profiles/pr"
        d.mkdir(parents=True, exist_ok=True)
        (d / "agent-sandbox").write_text(PROFILE + more)
        (d / "profile.sh").write_text("")
        (d / "profile.py").write_text("def slug(directory):\n    return 'slug'\n" + code)
        module._loaded.cache_clear()  # it may be another by now
        (d / "conf.json").write_text('{"from": "template"}\n')

    def adds(self, more="", **has):
        """The profile, with MORE lines, whose module adds to a launch what HAS it (questions.Launch)."""
        self.on_disk(more, "from agent_sandbox.core.questions import Launch\ndef launch(asked):\n    return Launch(**%r)\n" % has)

    def speaks(self, text, code="", more=""):
        """The profile, with MORE lines, whose module's `session` gives Words(TEXT), by what was ASKED; and more CODE. It keeps what it was asked with (`asked`)."""
        self.on_disk(more, "from agent_sandbox.core.questions import Change, Launch, Refused, Words\nLEVELS = ('effort', 'auto-compact')\nheard = []\ndef session(asked):\n    heard.append(asked)\n    return Words(%s)\n%s" % (text, code))

    @property
    def asked(self):
        """All that the module was asked for a session with, since it was written."""
        return module._loaded("pr", str(self.top / "profiles/pr")).has["heard"]

    def reach(self, conda=("", "read-only", ""), base="", tool="", ssh=(), proxy=(), allow=(), deny=(), **more):
        """What the line's answer has for the sandbox to reach: nothing, but what is said. CONDA: its environment, the mode of that, and its package cache, each "" for none; its BASE, and the directory of asb's micromamba, the TOOL. SSH: is its key
        unrestricted, the key, how long it is held, the network's mode, and the hosts. PROXY: that mode, the port, and `1` for each of retrieve-only, public, git refused, git's fetch alone; with the hosts to ALLOW and to DENY."""
        word, env = reach.Word, self.path(conda[0])
        base = self.path(base) or ("/no/base" if conda[2] and not env else "")  # a cache by itself: conda is in play, and there is no base to bind
        inside = reach.Inside(Conda(bool(tool), "[conda] base", "", base, self.path(tool)), base, env, env and "e", env and "1", "/usr/bin:/bin", True)
        has = {"net": word((proxy or (*ssh[3:4], ""))[0].replace("proxy", "proxy" if proxy else "open") or "none"), "seccomp": word("off"), "filter": "", "gpu": word("on"), "briefing": word("on"), "devices": word(""), "nodes": (), "absent": (), "write": word("1" if conda[1] == "read-write" else ""),
               "pkgs": word(self.path(conda[2] or "~/.pkgs")), "retrieve_only": proxy[2:3] == ("1",), "public": proxy[3:4] == ("1",), "git": "refuse" if proxy[4:5] == ("1",) else "fetch" if proxy[5:] == ("1",) else "", "allow": tuple(allow), "deny": tuple(deny), "rules": (),
               "forward": (), "forward_own": (), "sets": (), "ssh": tuple((h, ()) for h in dict.fromkeys(ssh[4:])), "unrestricted": ssh[:1] == ("1",), "conda": inside, "host_ports": reach.Ports(), "agent_ports": reach.Ports(), "said": ()}
        return reach.Reach(**{**has, **more})

    def words(self, *lines, role="a", account=None, declined=(), conda=("", "read-only", ""), base="", tool="", ssh=(), programs="", proxy=(), allow=(), deny=(), ca="", reached=None, tools="",
              agent=(TRUE, ""), locale=(), briefing=False, environ=None, hide=None, briefed=None, login=None, sections=False, own=True, section=(), itself="pr", session=None, starts=None, **more):
        """What the engine hands a launch for LINES, by its groups; its environment; and whose launch it is. What the sandbox may reach is by `reach`, with what REACHED has; with PROGRAMS, a directory of them, before the system's; and the proxy's
        CA. The TOOLS' environment; the AGENT, its program and its directory; the caller's LC_ALL, the LOCALE; is there a BRIEFING, with what the role is BRIEFED from, its LOGIN, and whether the file has SECTIONS for roles, and the session is the role's OWN; the SECTION of the file that has the profile's name; the agent's own words in a SESSION of its, None for a launch of none, and what the line has for it, STARTS; how a command names the agent, ITSELF; and what the caller's ENVIRONment has beside a home and a PATH."""
        if not (self.top / "profiles").exists():
            self.on_disk()
        store = os.path.dirname(self.store.path) + "/" + role
        names, said = hide or plan.hidden(self.contract, None, role)
        r = dataclasses.replace(self.reach(conda, base, tool, ssh, proxy, allow, deny), **{"briefing": reach.Word("on" if briefing else "off"), **(reached or {})})
        c = dataclasses.replace(self.given(*lines, **more), briefed=briefed)
        handed = given.Handed(c, r, tuple(names), tuple(said), *(ssh[1:3] or ("", "")), *proxy[1:2] or ("8888",), self.path(tools), login, sections, own, tuple(section), starts or given.Starts())
        groups = {"given": [handed.word], "agent": agent, "locale": locale,
                  "role": [store, account.name if account else "", account.directory if account else "", ROOT + "/components/connect-sync.py", itself], "declined": declined, **({} if session is None else {"session": session})}
        env = {"HOME": str(self.home), "PATH": "%s%s:/usr/bin:/bin" % (programs and programs + ":", self.programs), "AGENT_SANDBOX_PROXY_CA": ca or str(self.ca), **(environ or {})}
        return groups, env, role

    def ask(self, *lines, inside="", quiet="", by="", briefing=False, began="", invoked="asb", **more):
        """The launch's one question, as the engine asks it, by `words`: the status, the answer, and bwrap's words, but for the VARIABLES, which it leaves by their names. On the way, the session's directory is new. BY: the path that the engine has of it, "" for its own. INVOKED: the name by which asb was."""
        session = self.top / "session"
        shutil.rmtree(session, ignore_errors=True)
        session.mkdir()
        groups, env, _ = self.words(*lines, briefing=briefing, **more)
        (session / "question").write_text(mounted.written(groups), encoding="utf-8", errors="surrogateescape")
        with contextlib.chdir(began or self.project):
            status = mounted.main([str(self.project), str(self.top / "profiles"), invoked, "pr", by or str(session), quiet, inside], env, trust.judge)
        got = mounted.read(str(session / "question")) if status == 0 else {}
        args = (session / "bwrap.args").read_text(errors="surrogateescape").split("\0")[:-1] if (session / "bwrap.args").exists() else None
        self.variables = {}
        while args and "--setenv" in args:
            n = args.index("--setenv")
            self.variables[args[n + 1]] = args[n + 2]
            del args[n:n + 3]
        return status, got, args

    @property
    def view(self):
        """The one on record for the review, of the role a."""
        return Record(str(self.project), str(self.home)).view("pr", "a")

    def approve(self, path, mode):
        """The user says yes to the link at PATH."""
        path = self.path(path)
        Record(str(self.project), str(self.home)).add(Link(path, *followed(path), kind(os.path.realpath(path)), mode))

    def tree_modes(self):
        """What a launch may not change, by path, mode and text; without the times of directories, the launch's own, and the view."""
        out = {}
        for d, ds, fs in os.walk(self.top):
            for x in (os.path.join(d, x) for x in ds + fs):
                if not x.startswith((str(self.top / "session"), str(self.home / ".config"))):
                    s = os.lstat(x)
                    readable = stat.S_ISREG(s.st_mode) and s.st_mode & 0o400
                    out[x] = (s.st_mode, os.readlink(x) if stat.S_ISLNK(s.st_mode) else pathlib.Path(x).read_bytes() if readable else "")
        return out

    def tree(self):
        """All that is there: each path, its mode, and its text."""
        out = {}
        for d, ds, fs in os.walk(self.top):
            for p in (os.path.join(d, x) for x in ds + fs):
                s = os.lstat(p)
                out[p] = (s.st_mode, s.st_mtime_ns, os.readlink(p) if os.path.islink(p) else pathlib.Path(p).read_text() if os.path.isfile(p) else "")
        return out
