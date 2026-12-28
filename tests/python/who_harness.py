"""A host on disk for test_who.py: profiles of each sort, their programs, installs and accounts, a project with a file that is approved or not, and roles that run, whose keeper is this very process."""

import hashlib
import os
import pathlib

from agent_sandbox.core import Refused, line, profiles
from agent_sandbox.launch import file, who
from conftest import ROOT
from system_path import SYSTEM

# what each profile's own file says, and the programs that are on PATH: no recipe, no account and nothing to resume; a command that is not the profile's name; one that is nowhere; a file that is refused
PROFILES = {
    "plain": "[agent]\ncommand = plain\n",
    "other": "[agent]\ncommand = otherbin\nbase = ~/.other\naccount-paths = login.json\nresume = --again\nverbs = look halt\nverbs-observe = look\n",
    "away": "[agent]\ncommand = awaybin\n",
    "bad": "[agent]\nself-contained = no\ndaemon = d\n",
    "fake": "[agent]\ncommand = fakebin\nbase = ~/.fake\naccount-paths = login.json\ninstall = file\nresume = --continue\nverbs = agents stop\nverbs-observe = agents\n",  # asb installs its agent
    "named": "[agent]\ncommand = {profile}/run\nby-name-only = yes\n",
}
PROGRAMS = ("plain", "otherbin", "xyz", "named-elsewhere")


def _program(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)


def _me():
    with open("/proc/self/stat", "rb") as fh:
        return "%d %s" % (os.getpid(), fh.read().rpartition(b")")[2].split()[19].decode())


class Place:
    def __init__(self, tmp, says=PROFILES, default="", installed=True, programs=PROGRAMS, of="fake", binary="fakebin"):
        """SAYS: the profiles, each with its own file's text. OF: the one whose agent, BINARY, asb installs."""
        self.of, self.binary = of, binary
        self.tmp, self.home, self.bin, self.profiles, self.project = tmp, tmp / "home", tmp / "bin", tmp / "profiles", tmp / "proj"
        self.state, self.slug = self.home / ".local/state/agent-sandbox", "-proj"
        for d in (self.home, self.bin, self.profiles, self.project):
            d.mkdir(parents=True)
        for p in programs:
            _program(self.bin / p)
        for n, text in says.items():
            (self.profiles / n).mkdir()
            (self.profiles / n / "profile.sh").write_text(":\n")
            (self.profiles / n / "agent-sandbox").write_text(text)
        if "named" in says:
            _program(self.profiles / "named/run")
        if installed:
            self.install()
        for p, a in ((of, "x"), (of, "z"), ("other", "x"), ("other", "z")):
            (self.state / p / "accounts" / a).mkdir(parents=True)
        if default:
            (self.home / ".config/agent-sandbox").mkdir(parents=True)
            (self.home / ".config/agent-sandbox/default-agent").write_text(default + "\n")

    def install(self, how="ok"):
        """asb's install of that agent: ok, absent, or broken in one way: `current` no link, or one that leads outside, to no version, or to one with no binary."""
        d = self.state / self.of / "install"
        if how == "absent":
            return
        _program(d / "2.1.300" / self.binary)
        if how == "nobin":
            (d / "2.1.300" / self.binary).unlink()
        if how == "nolink":
            (d / "current").mkdir()
        else:
            (d / "current").symlink_to({"outside": "../../x", "notversion": "latest"}.get(how, "2.1.300"))

    def file(self, text, state="approved"):
        """The project's file is TEXT, in STATE: approved, new, changed or gone; None: there is none."""
        f, record = self.project / ".agent-sandbox", self.home / ".config/agent-sandbox/trust" / hashlib.sha256(str(self.project).encode()).hexdigest()
        f.unlink(missing_ok=True)
        record.unlink(missing_ok=True)
        if text is None:
            return self
        text = text.replace("BIN/", str(self.bin) + "/")
        if state != "gone":
            f.write_text(text)
        if state != "new":
            record.parent.mkdir(parents=True, exist_ok=True)
            record.write_text(hashlib.sha256((text + "#" * (state == "changed")).encode()).hexdigest() + "\n")
        return self

    def runs(self, role, profile="fake", joined=True, copy=False):
        k = self.state / profile / self.slug / role / "keeper"
        (k / "joined").mkdir(parents=True)
        (k / "id").write_text("%s %s %s\n" % (_me(), _me(), _me()))
        if joined:
            (k / "joined/1").write_text(_me() + "\n")
        if copy:
            (k / "dotfile.copy").write_text("")
        (k / "dotfile").write_text("%s\n" % (hashlib.sha256(b"").hexdigest() if copy else "-"))
        return self

    def words(self, words):
        return [w.replace("BIN/", str(self.bin) + "/") for w in (words.split() if isinstance(words, str) else words)]

    def who(self, words, terminal=False, reviewed=False, turn=False, one_of=False, **environ):
        """What who_runs says of a line of WORDS; Refused is raised, by the reader too."""
        environ = {"HOME": str(self.home), "PATH": "%s:%s" % (self.bin, SYSTEM), **environ}
        x = line.read(self.words(words), line.Host("asb", environ, lambda w: profiles.named(str(self.profiles), w) is not None, lambda f: True))
        live = file.read(str(self.project), str(self.home), file.Line(x.last("--role") if x.has("--role") else None, environ.get("AGENT_SANDBOX_ROLE", ""), "asb", x.verb != "--check"), profiles.names(str(self.profiles)))
        return who.who_runs(x, live, who.Host(str(self.profiles), os.path.join(ROOT, "agent-sandbox"), "asb", str(self.state), self.slug, environ, terminal, terminal and not turn, one_of), reviewed)

    def outcome(self, words, **kw):
        """The same, or the refusal's status and its words, with this place's own directory as T."""
        try:
            return self.who(words, **kw)
        except Refused as e:
            return e.status, self.short("\n".join(e.messages))

    def short(self, text):
        return text.replace(str(self.tmp), "T")

    def program(self, w):
        """What W runs, by its name; "" where the line runs nothing, or where that is yet to be installed."""
        return pathlib.Path(w.binary.path).name if w.binary else ""
