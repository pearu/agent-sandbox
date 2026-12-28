"""What the tests of --roles share (T106): a home, a project whose .agent-sandbox is approved, profiles and their agents, roles that run by their record, a tmux of the
test's own, real (its socket is in the test's directory) or one that writes down what it was asked, and the session as asb has it."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time

from conftest import ROOT
from path_slug import path_slug
from system_path import SYSTEM
from test_stores import started

from agent_sandbox.core import contract
from agent_sandbox.core.external.tmux import Tmux
from agent_sandbox.roles.session import Pane, Session

ENGINE = os.path.join(ROOT, "agent-sandbox")
TMUX = shutil.which("tmux")
PLAIN = "[agent]\nbase = ~/.plain\nclear = /clear\nresume = --resume\naccount-paths = login.json\naccount-expiry = login.json a.exp\nlogin-renew = /login\n"

# writes its words down, a line a call; its session is there while HOME/session is
STAND_IN = r"""#!%s -I
import json, os, sys
home = os.environ["HOME"]
with open(home + "/tmux.said", "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
if sys.argv[1] == "has-session":
    sys.exit(not os.path.exists(home + "/session"))
if os.path.exists(home + "/tmux.fails"):
    sys.exit(int(open(home + "/tmux.fails").read()))
""" % sys.executable


def until(what, seconds=20):
    """WHAT comes true."""
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "it did not come"
        time.sleep(0.01)  # wait-ok: an event wait


class Host:
    def __init__(self, tmp):
        self.tmp, self.home, self.project, self.profiles, self.bin = tmp, tmp / "home", tmp / "proj", tmp / "profiles", tmp / "bin"
        for d in (self.home / ".plain", self.project, self.profiles, self.bin, tmp / "sock"):
            d.mkdir(parents=True)
        self.state = self.home / ".local/state/agent-sandbox"
        self.slug = path_slug(str(self.project))
        self.env = {"HOME": str(self.home), "PATH": "%s:%s" % (self.bin, SYSTEM), "LANG": "C.UTF-8", "TMUX_TMPDIR": str(tmp / "sock"), "SHELL": "/bin/sh", "TERM": "xterm"}
        self.children = []
        self.profile("plain", PLAIN)

    def program(self, path, text):
        path.write_text(text)
        path.chmod(0o755)
        return path

    def profile(self, name, text, script="exit 1\n"):
        d = self.profiles / name
        d.mkdir(exist_ok=True)
        (d / "profile.sh").write_text(script)
        (d / "agent-sandbox").write_text(text)
        self.program(self.bin / name, "#!/bin/sh\n")

    def file(self, text, approved=True):
        """The project's .agent-sandbox is TEXT; None: there is none."""
        f, record = self.project / ".agent-sandbox", self.home / ".config/agent-sandbox/trust" / hashlib.sha256(str(self.project).encode()).hexdigest()
        if text is None:
            f.unlink(missing_ok=True)
            record.unlink(missing_ok=True)
            return
        f.write_text(text)
        if approved:
            record.parent.mkdir(parents=True, exist_ok=True)
            record.write_text(hashlib.sha256(text.encode()).hexdigest() + "\n")

    def child(self, *argv):
        self.children.append(subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL))
        return self.children[-1]

    def runs(self, role="a", profile="plain"):
        """ROLE has a keeper that runs, by its record."""
        p = self.child("sleep", "60")  # wait-ok: a process that only has to live
        k = self.state / profile / self.slug / role / "keeper"
        k.mkdir(parents=True, exist_ok=True)
        me = "%d %s" % (p.pid, started(p.pid))
        (k / "id.new").write_text("%s %s %s\n" % (me, me, me))
        (k / "id.new").rename(k / "id")
        return p

    def account(self, name, days=30, profile="plain"):
        """The account NAME of PROFILE, or its base for `-`, logged in for DAYS days; None: with no login."""
        d = self.home / ("." + profile) if name == "-" else self.state / profile / "accounts" / name
        d.mkdir(parents=True, exist_ok=True)
        if days is not None:
            (d / "login.json").write_text(json.dumps({"a": {"exp": int((time.time() + days * 86400) * 1000)}}))
        return d

    def contract(self, name="plain"):
        d = self.profiles / name
        return contract.read(name, str(d), (d / "agent-sandbox").read_text(), "", str(self.home), {})

    def pane(self, role="a", profile="plain", agent="", account="", launch="-"):
        return Pane(role, self.contract(profile), agent, account, launch)

    def session(self, *panes, words=(), preset="", asb=None):
        return Session(str(self.project), self.slug, asb or str(self.bin / "asb"), "asb", tuple(words), preset, panes or (self.pane(),))

    def tmux(self, name="proj", path=None):
        return Tmux(path or TMUX, name, self.env)

    def stand_in(self, there=False):
        """The tmux that writes its words down; THERE: its session is."""
        (self.home / "session").touch() if there else (self.home / "session").unlink(missing_ok=True)
        return self.program(self.bin / "tmux", STAND_IN)

    @property
    def said(self):
        """The words that the stand-in was called with, but to ask for the session; none: it was not called."""
        f = self.home / "tmux.said"
        return [w for x in (f.read_text().splitlines() if f.exists() else ()) if (w := json.loads(x))[0] != "has-session"]

    @property
    def inbox(self):
        d = self.project / ".asb/coord/to"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def end(self):
        if TMUX:
            subprocess.run([TMUX, "kill-server"], env=self.env, stderr=subprocess.DEVNULL)
        for p in self.children:
            p.kill()
            p.wait()
        for d, _, _ in os.walk(self.tmp):  # what a test took the modes of
            os.chmod(d, stat.S_IMODE(os.stat(d).st_mode) | 0o700)
