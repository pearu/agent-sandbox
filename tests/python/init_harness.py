"""A harness for --init's tests in-process (#504 Stage 3a): a git project and a home in a
temporary directory, and agent_sandbox.init.main run there with an injected clock, the
real engine answering its queries and the real git making the clones -- as
tests/unit/init-*.bats run `asb --init`, whose flags the engine parses (cli) and hands
over (here: Harness.init's own parse of the same words)."""

import os
import shlex
import subprocess
import sys
import time

from agent_sandbox import init, trust
from path_slug import path_slug
from system_path import SYSTEM

# the tree, as conftest has it; not imported from conftest, which imports pytest: the bats
# suites import this module through dotfile_corpus with a python3 that need not have it
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ENGINE = os.path.join(ROOT, "agent-sandbox")
FIXED = time.strptime("20260101T000000Z", "%Y%m%dT%H%M%SZ")


def clock():
    return FIXED


class Harness:
    def __init__(self, tmp_path, capfd):
        self.h = tmp_path / "h"
        self.home, self.proj, self.bin = self.h / "home", self.h / "proj", self.h / "bin"
        for d in (self.home, self.proj, self.bin):
            d.mkdir(parents=True)
        self.proj = self.proj.resolve()
        self.capfd = capfd
        # (the engine's queries ask what the file says: this Python answers)
        self.environ = {"HOME": str(self.home), "PATH": "%s:%s" % (self.bin, SYSTEM),
                        "AGENT_SANDBOX_TEST_PYTHON": os.environ.get("AGENT_SANDBOX_TEST_PYTHON") or sys.executable + " -I"}
        for args in (["init", "-q"], ["config", "user.name", "tester"], ["config", "user.email", "tester@example.org"],
                     ["commit", "-q", "--allow-empty", "-m", "init"]):
            subprocess.run(["git", "-C", str(self.proj), *args], check=True, env=self.environ)
        self.sleeps = []

    def p(self, rel):
        return self.proj / rel

    def init(self, words, extra_env=None, models=None, cwd=None):
        """`asb --init WORDS` in the project, or in CWD: (status, what it said on stdout and
        stderr). MODELS: the models' directory (AGENT_SANDBOX_MODELS_DIR), the shipped ones'
        by default."""
        argv = handover(shlex.split(words), models, path_slug(str(self.proj)))
        env = dict(self.environ, **(extra_env or {}))
        self.capfd.readouterr()
        status = init.main(argv, environ=env, cwd=str(cwd or self.proj), review=trust.written, clock=clock)
        out, err = self.capfd.readouterr()
        return status, out + err

    def running(self, role, policy=None, profile="claude", proj=None, binds=()):
        """A faked running sandbox of the project: its
        keeper's id names a live process of this test's as its supervisor and its payload,
        as the engine's _as_keeper_live checks them; POLICY, its keeper/policy. PROJ: another
        project's, by its path (a str); BINDS: its keeper's records, (D, MODE, SELF, PATH);
        None: it has none, as one an older asb started."""
        proj = str(self.proj) if proj is None else proj
        sb = self.home / ".local/state/agent-sandbox" / profile / path_slug(proj) / role
        (sb / "keeper").mkdir(parents=True, exist_ok=True)
        (sb / "project").write_bytes((proj + "\n").encode("utf-8", "surrogateescape"))
        p = subprocess.Popen(["sleep", "600"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.sleeps.append(p)
        with open("/proc/%d/stat" % p.pid) as fh:
            st = fh.read().rsplit(")", 1)[1].split()[19]
        (sb / "keeper/id").write_text("%d %s %d %s %d %s\n" % (p.pid, st, p.pid, st, p.pid, st))
        if policy is not None:
            (sb / "keeper/policy").write_text(policy)
        (sb / "keeper/binds").unlink(missing_ok=True)
        if binds is not None:
            (sb / "keeper/binds").write_bytes("".join(x + "\0" for b in binds for x in b).encode("utf-8", "surrogateescape"))
        return p

    def stop(self, *these):
        """The sandboxes of THESE, what running() gave, end; with none, every one."""
        for p in these or list(self.sleeps):
            p.kill()
            p.wait()
            self.sleeps.remove(p)

    def snap(self):
        """Every file of .agent-sandbox and .asb/ but the clones, with its content, and the
        dot-file's inode: what a refused --init leaves as it was."""
        out = {}
        for d, dirs, files in os.walk(self.proj / ".asb"):
            rel = os.path.relpath(d, self.proj)
            dirs[:] = [x for x in dirs if os.path.join(rel, x) not in (".asb/impl", ".asb/git")]
            for f in files:
                path = os.path.join(d, f)
                if os.path.isfile(path) and not os.path.islink(path):
                    with open(path, "rb") as fh:
                        out[os.path.join(rel, f)] = fh.read()
        out[".agent-sandbox"] = (self.p(".agent-sandbox").read_bytes(), self.p(".agent-sandbox").stat().st_ino)
        return out

    def branch(self, rel):
        return subprocess.run(["git", "-C", str(self.p(rel)), "branch", "--show-current"], stdout=subprocess.PIPE,
                              env=self.environ, check=True).stdout.decode().strip()


def handover(words, models=None, slug=""):
    """The engine's hand-over for `--init WORDS` (its flag parse, as cli does it), of the project whose stores are at SLUG."""
    h = {"--engine": ENGINE, "--invoked": "agent-sandbox", "--slug": slug, "--profiles": os.path.join(ROOT, "profiles"), "--models-dir": str(models or os.path.join(ROOT, "models")),
         "--model": words[0], "--env": "", "--shared": "0", "--gpu": "", "--env-dir": "", "--env-dir-set": "0",
         "--conda-base": "", "--conda-base-set": "0", "--no-env": "0"}
    counts, i = [], 1
    while i < len(words):
        w = words[i]
        if w in ("--env", "--shared-env"):
            h["--env"], i = words[i + 1], i + 2
            if w == "--shared-env":
                h["--shared"] = "1"
        elif w in ("--enable-gpu", "--disable-gpu"):
            h["--gpu"], i = w[2:-4], i + 1
        elif w == "--env-dir":
            h["--env-dir"], h["--env-dir-set"], i = words[i + 1], "1", i + 2
        elif w == "--conda-base":
            h["--conda-base"], h["--conda-base-set"], i = words[i + 1], "1", i + 2
        elif w == "--no-env":
            h["--no-env"], i = "1", i + 1
        else:
            counts.append(w)
            i += 1
    out = []
    for k, v in h.items():
        out += [k, v]
    return out + ["--"] + counts
