"""What the tests of --install share (#504, T105): a home, a profile `fake` whose resolver reads a fake
release source by file://, and the installer run in this process, or in one of its own, to be ended."""

import hashlib
import io
import os
import pathlib
import re
import stat
import subprocess
import sys
import tarfile
import textwrap

from conftest import ROOT

from agent_sandbox import install
from system_path import a_bwrap

PLATFORM = os.uname().machine + "-gnu"
BINARY = b"#!/bin/sh\necho v\n"

# VERSION's answer, from SRC/VERSION/{sum,size}, or `printed` as it is; how it was called, beside it
RESOLVER = r"""#!/usr/bin/env bash
d="${3#file://}/$1"
printf '%s\n' "$@" >"${3#file://}/called"
command -v gpg >"${3#file://}/gpg"
[[ -f "$d/sum" ]] || { echo "fake resolve.sh: no release $1" >&2; exit 7; }
if [[ -f "$d/printed" ]]; then cat "$d/printed"; exit 0; fi
printf 'file://%s/asset\t%s\t%s\n' "$d" "$(cat "$d/sum")" "$(cat "$d/size" 2>/dev/null)"
"""


class Host:
    """A user's home under TMP, and asb's calls in it."""

    def __init__(self, tmp, capfd):
        self.tmp, self.capfd = tmp, capfd
        self.home, self.source, self.profiles, self.bin = (tmp / x for x in ("home", "source", "profiles", "bin"))
        for d in (self.home, self.source, self.bin):
            d.mkdir()
        self.state = self.home / ".local/state/agent-sandbox"
        self.root = self.state / "fake/install"
        self.environ = {"HOME": str(self.home), "PATH": "%s:/usr/bin:/bin" % self.bin, "AGENT_SANDBOX_INSTALL_BASE": str(self.source)}
        a_bwrap(self.bin)
        self.profile("fake", "command = fakeagent\ninstall = file\n", "1.0.0\n1.1.0 pinned\n")
        self.tools = ""
        self.answer = None  # what a person says to the question; None: --install, which asks nothing

    def profile(self, name, agent, versions=None, resolver=RESOLVER):
        d = self.profiles / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "profile.sh").write_text("exit 9\n")  # never run
        (d / "agent-sandbox").write_text("[agent]\n" + agent)
        if versions is not None:
            (d / "versions").write_text(versions)
        self.program(d / "resolve.sh", resolver)
        return d

    def program(self, path, text):
        path.write_text(text)
        path.chmod(0o755)

    def release(self, version, data=BINARY, size=True):
        d = self.source / version
        d.mkdir(exist_ok=True)
        (d / "asset").write_bytes(data)
        (d / "sum").write_text(hashlib.sha256(data).hexdigest() + "\n")
        (d / "size").write_text(str(len(data)) if size else "")
        return d

    def words(self, *words):
        return ["install", str(self.profiles), "asb", self.tools, *map(str, words)]

    def offer(self):
        """The same of a launch's offer of `fake`."""
        status = install.offer(str(self.profiles), "asb", self.tools, "fake", self.environ)
        return status, self.neutral(self.capfd.readouterr().err)

    def install(self, *words):
        """(status, what was said), the test's directory as T and the message's lead away."""
        status = install.main(self.words(*words), self.environ)
        out, err = self.capfd.readouterr()
        assert out == ""
        return status, self.neutral(err)

    def neutral(self, text):
        text = re.sub("(?m)^agent-sandbox: (?!--install: )", "| ", text.replace(str(self.tmp), "T"))
        return text.replace("agent-sandbox: --install: ", "")

    def process(self, *words, before="", **kw):
        """The same in a process of its own, a new session's; BEFORE, Python run ahead of it."""
        code = textwrap.dedent("""
            import os, signal, sys
            signal.signal(signal.SIGINT, signal.default_int_handler)  # ignored, where the tests are a background job
            sys.path.insert(0, %r)
            from agent_sandbox import core, install
            core.streams()
        """ % ROOT) + textwrap.dedent(before) + "\nsys.exit(install.main(sys.argv[1:], os.environ))\n"
        return subprocess.Popen([sys.executable, "-c", code, *self.words(*words)], env={**self.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                                start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)

    def tree(self, top=None):
        """What is under TOP (the versions' directory), by path: a link's target, a file's mode, `/` for a directory."""
        top = pathlib.Path(top or self.root)
        out = {}
        for p in sorted(top.rglob("*")):
            m = p.lstat()
            out[str(p.relative_to(top))] = "-> " + os.readlink(p) if p.is_symlink() else "/" if p.is_dir() else "%o" % stat.S_IMODE(m.st_mode)
        return out


def member(spec):
    """(TarInfo, data) of SPEC, `KIND NAME [TARGET or MODE]`: f a file, d a directory, l a symlink, h a hard link, p a FIFO, c a device."""
    kind, name, *rest = spec.split(" ")
    m = tarfile.TarInfo(name)
    m.mode = int(rest[0], 8) if rest and kind in "fd" else 0o755
    m.type = {"f": tarfile.REGTYPE, "d": tarfile.DIRTYPE, "l": tarfile.SYMTYPE, "h": tarfile.LNKTYPE, "p": tarfile.FIFOTYPE, "c": tarfile.CHRTYPE}[kind]
    if kind in "lh":
        m.linkname = rest[0]
    if kind == "f":
        m.size = len(BINARY)
    return m, io.BytesIO(BINARY) if kind == "f" else None


def tarball(*specs, mode="w:gz"):
    """The bytes of a tarball of SPECS, in order."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode=mode) as t:
        for s in specs:
            t.addfile(*member(s))
    return out.getvalue()
