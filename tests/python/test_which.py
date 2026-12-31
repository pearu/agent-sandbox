"""Which file is the agent that a word names (agent_sandbox/core/which.py, T105), how a version is said, and the
answers that the engine takes from both (install/launch.py). The bash that an asb inside a sandbox has in
place of it, _as_nested_bin, is held to the same."""

import os
import signal
import subprocess
import sys

import pytest

from conftest import ROOT
from install_harness import Host

from agent_sandbox import install
from agent_sandbox.core import contract, profiles, which
from agent_sandbox.install import launch

ENGINE = os.path.join(ROOT, "agent-sandbox")


class Place(Host):
    """And a project that asb is called from, with a program in it for every name; a profile `plain` with no recipe."""

    def __init__(self, tmp, capfd):
        super().__init__(tmp, capfd)
        self.engine = ENGINE
        self.project, self.real = tmp / "project", tmp / "real"
        for d in (self.project, self.project / "sub", self.real, self.home / "tb"):
            d.mkdir()
            for name in ("plain", "fake", "fakeagent"):
                self.program(d / name, "#!/bin/sh\n")
        self.profile("plain", "command = plain\n")
        self.path = "/usr/bin:/bin:%s" % self.real

    def version(self, name, binary="fakeagent"):
        d = self.root / name
        d.mkdir(parents=True)
        self.program(d / binary, "#!/bin/sh\n")
        return d

    def current(self, to):
        (self.root / "current").unlink(missing_ok=True)
        (self.root / "current").symlink_to(to)

    def ask(self, word, profile="plain", whose="", how=""):
        """(status, the answer's binary and directory, what was said). The third field, how that version is said, is held to version_said here, for every case."""
        status = launch.which([str(self.profiles), "asb", self.engine, "", profile, word, whose, how], {**self.environ, "PATH": self.path})
        out, err = self.capfd.readouterr()
        assert not out or out.endswith("\0")
        fields = out.split("\0")[:-1]
        if fields:
            v = os.path.basename(fields[1])
            said, why = which.version_said(profiles.contract_of(str(self.profiles), profile, self.environ), v) if v else ("", "")
            assert fields.pop() == "%s\t%s\t%s" % (v, why, said)
        return status, [self.neutral(x) for x in fields], self.neutral(err)

    def nested(self, word):
        """The same of _as_nested_bin, with the status, the binary and what was said."""
        script = 'source "$1"; engine="$5" invoked=asb profile_bin=; cd "$2"; PATH="$3"; rc=0; _as_nested_bin "$4" || rc=$?; printf "%s\\0" "$rc" "$profile_bin"'
        # its own tools (readlink, grep) are first on that PATH, where no agent is
        p = subprocess.run(["/bin/bash", "-c", script, "_", ENGINE, str(self.project), "/usr/bin:/bin:" + self.path, word, self.engine], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env={"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, text=True)
        status, found, _ = p.stdout.split("\0")
        return int(status), self.neutral(found), self.neutral(p.stderr)


@pytest.fixture
def p(tmp_path, capfd, monkeypatch):
    place = Place(tmp_path, capfd)
    monkeypatch.chdir(place.project)
    return place


INSTALL = "| fake is not installed for agent-sandbox%s: install it, asb --install fake\n"
CURRENT = "~/.local/state/agent-sandbox/fake/install/current"


# --- a path ---

@pytest.mark.parametrize("profile", ["plain", "fake"])
@pytest.mark.parametrize("word, found", [("T/real/plain", "T/real/plain"), ("./sub/plain", "T/project/sub/plain"), ("sub/../plain", "T/project/plain"), ("T/link", "T/real/plain")])
def test_a_path_is_what_it_names(p, profile, word, found):
    (p.tmp / "link").symlink_to(p.real / "plain")
    word = word.replace("T/", str(p.tmp) + "/")
    assert p.ask(word, profile) == (0, [found, ""], "")
    assert p.nested(word) == (0, found, "")


@pytest.mark.parametrize("word", ["./nowhere", "./sub", "./text"])
def test_a_path_that_is_no_executable_file(p, word):
    (p.project / "text").write_text("")
    assert p.ask(word) == (1, [], "| '%s' is not an executable file\n" % word)
    assert p.nested(word) == (1, "", "| '%s' is not an executable file\n" % word)


# --- a name, on PATH ---

@pytest.mark.parametrize("path", ["REAL", ".:REAL", "sub:REAL", "../project:REAL", ":REAL", "REAL:", "::REAL", "~/tb:REAL", "./:REAL", "/nl\n:REAL", "/nowhere:REAL:PROJECT", "/etc/hostname:REAL"])
def test_the_project_is_no_place_to_take_the_agent_from(p, path):
    """Only an entry that is an absolute path is looked in, whatever stands beside it; a newline is of its entry."""
    p.path = path.replace("REAL", str(p.real)).replace("PROJECT", str(p.project))
    assert p.ask("plain") == (0, ["T/real/plain", ""], "")
    assert p.nested("plain") == (0, "T/real/plain", "")


def test_the_first_that_can_run_is_taken_and_a_link_is_followed(p):
    for name, mode in (("a", None), ("b", 0o644), ("c", 0o755)):
        (p.tmp / name).mkdir()
        if mode is None:
            (p.tmp / name / "plain").mkdir()  # a directory of that name
        else:
            (p.tmp / name / "plain").write_text("")
            (p.tmp / name / "plain").chmod(mode)
    (p.tmp / "d").mkdir()
    (p.tmp / "d/plain").symlink_to(p.tmp / "c/plain")
    p.path = ":".join(str(p.tmp / x) for x in "abd") + ":" + str(p.real)
    assert p.ask("plain") == (0, ["T/c/plain", ""], "") and p.nested("plain") == (0, "T/c/plain", "")


def test_asb_itself_is_never_the_agent(p):
    """This engine under any name, and a copy of it, by its name and a line of it; a program of that name is not one."""
    for d in ("a", "b", "c"):
        (p.tmp / d).mkdir()
    (p.tmp / "a/agent-sandbox").symlink_to(ENGINE)
    p.program(p.tmp / "b/agent-sandbox", "#!/bin/bash\n# another copy\nagent_sandbox() {\n")
    p.path = "%s/a:%s/b" % (p.tmp, p.tmp)
    note = "| note: T/b/agent-sandbox is agent-sandbox itself, not the agent; passing over it\n"
    status, found, said = p.ask("agent-sandbox")
    assert (status, found) == (1, []) and said.startswith(note + "| no 'agent-sandbox' on PATH to run.")
    assert p.nested("agent-sandbox")[:2] == (1, "")
    p.program(p.tmp / "c/agent-sandbox", "#!/bin/sh\n# not agent_sandbox()\n agent_sandbox() { :; }\n")
    p.path += ":%s/c" % p.tmp
    assert p.ask("agent-sandbox") == (0, ["T/c/agent-sandbox", ""], note) and p.nested("agent-sandbox")[:2] == (0, "T/c/agent-sandbox")
    (p.tmp / "a/plain").symlink_to(ENGINE)
    p.path = "%s/a:%s" % (p.tmp, p.real)
    assert p.ask("plain")[:2] == (0, ["T/real/plain", ""]) and p.nested("plain")[:2] == (0, "T/real/plain")


def test_asb_is_known_by_its_file_whatever_its_name_and_a_program_not_by_a_line(p):
    p.engine = str(p.tmp / "renamed")
    p.program(p.tmp / "renamed", "#!/bin/sh\n")
    (p.tmp / "a").mkdir()
    (p.tmp / "a/plain").symlink_to("../renamed")
    p.program(p.real / "plain", "#!/bin/bash\nagent_sandbox() { :; }\n")
    p.path = "%s/a:%s" % (p.tmp, p.real)
    note = "| note: T/a/plain is agent-sandbox itself, not the agent; passing over it\n"
    assert p.ask("plain") == (0, ["T/real/plain", ""], note) and p.nested("plain") == (0, "T/real/plain", note)


@pytest.mark.parametrize("whose, how", [
    ("", "binary: asb --profile plain /path/to/nosuch"),
    ("*", "binary: --agent /path/to/nosuch, or in .agent-sandbox, [agent] command = /path/to/nosuch"),
    ("r1", "binary for role 'r1': --agent r1=/path/to/nosuch, or in .agent-sandbox, [agent:r1] command = /path/to/nosuch")])
def test_none_on_path_says_how_it_is_named_where_it_was_named(p, whose, how):
    assert p.ask("nosuch", whose=whose) == (1, [], "| no 'nosuch' on PATH to run. Install the agent, or name its %s\n" % how)
    assert p.nested("nosuch") == (1, "", "| no 'nosuch' on PATH to run. Install the agent, or name its binary: asb /path/to/nosuch\n")


def test_no_path_at_all_and_no_command(p):
    p.path = ""
    assert p.ask("plain")[0] == 1
    p.profile("plain", "command =\n")
    assert p.ask("") == (1, [], "| profile 'plain' names no command to run ([agent] command in T/profiles/plain/agent-sandbox); "
                                "name its agent's binary: asb --profile plain /path/to/AGENT\n")


# --- a name, of an agent that asb installs ---

@pytest.mark.parametrize("word", ["fake", "fakeagent"])
def test_the_version_that_is_current_whatever_path_has(p, word):
    p.version("1.0.0")
    p.version("1.1.0")
    for v in ("1.0.0", "1.1.0"):
        p.current(v)
        d = "T/home/.local/state/agent-sandbox/fake/install/" + v
        assert p.ask(word, "fake") == (0, [d + "/fakeagent", d], "")


def test_where_a_tarballs_binary_is(p):
    p.profile("fake", "command = fakeagent\ninstall = tar pkg/bin/x\n")
    (p.root / "1.1.0/pkg/bin").mkdir(parents=True)
    p.program(p.root / "1.1.0/pkg/x", "")
    (p.root / "1.1.0/pkg/bin/x").symlink_to("../x")
    p.current("1.1.0")
    d = "T/home/.local/state/agent-sandbox/fake/install/1.1.0"
    assert p.ask("fakeagent", "fake") == (0, [d + "/pkg/bin/x", d], "")


def test_another_name_is_not_looked_up_for_it(p):
    p.version("1.1.0")
    p.current("1.1.0")
    assert p.ask("plain", "fake") == (1, [], "| 'plain' is not profile fake's command, and fake runs the agent asb installs (asb --install fake), never one from PATH; "
                                            "run another binary by its path: asb --profile fake /path/to/plain\n")


def broken(p, how):
    """An install that is none, by HOW; every program that it could lead to is there."""
    p.version("1.1.0")
    p.program(p.root / "fakeagent", "")
    p.program(p.root.parent / "fakeagent", "")
    if how == "a directory":
        (p.root / "current").mkdir()
    elif how == "a version that is a link":
        (p.root / "2.0").symlink_to("..")
        p.current("2.0")
    elif how == "a version that is a file":
        (p.root / "2.0").write_text("")
        p.current("2.0")
    elif how in ("no binary", "not executable", "a binary elsewhere"):
        (p.root / "1.1.0/fakeagent").unlink()
        if how == "not executable":
            (p.root / "1.1.0/fakeagent").write_text("")
        if how == "a binary elsewhere":
            (p.root / "1.1.0/fakeagent").symlink_to("/bin/sh")
        p.current("1.1.0")
    else:
        p.current(how.replace("T/", str(p.tmp) + "/"))


NOT_A_VERSION = " (" + CURRENT + " points at '%s', which is not a version beside it)"
BROKEN = [
    *((x, NOT_A_VERSION % x.replace("\n", "^J")) for x in ("..", ".", "../install/1.1.0", "1.1.0/", "T/home/.local/state/agent-sandbox/fake/install/1.1.0", "1.1.0\n", "v1.1.0", "latest")),
    ("9.9", " (%s points at 9.9, which is not there as a directory)" % CURRENT),
    ("a version that is a link", " (%s points at 2.0, which is not there as a directory)" % CURRENT),
    ("a version that is a file", " (%s points at 2.0, which is not there as a directory)" % CURRENT),
    ("a directory", " (%s is not a symlink)" % CURRENT),
    *((x, " (~/.local/state/agent-sandbox/fake/install/1.1.0 has no executable fakeagent)") for x in ("no binary", "not executable", "a binary elsewhere"))]


@pytest.mark.parametrize("how", ["", "offer"])
@pytest.mark.parametrize("broke, why", BROKEN, ids=[repr(x[0]) for x in BROKEN])
def test_a_broken_install_is_refused_and_never_offered(p, monkeypatch, broke, why, how):
    broken(p, broke)
    monkeypatch.setattr(install, "confirmed", lambda q: pytest.fail("asked: " + q))
    before = p.tree()
    assert p.ask("fake", "fake", how=how) == (1, [], INSTALL % why) and p.tree() == before


def test_not_installed_is_refused_where_it_is_not_offered(p):
    assert p.ask("fake", "fake") == (1, [], INSTALL % "")


@pytest.mark.parametrize("yes", [True, False])
def test_the_offer_and_then_the_binary_or_the_refusal(p, monkeypatch, yes):
    p.release("1.1.0")
    asked = []
    monkeypatch.setattr(install, "confirmed", lambda q: asked.append(q) or yes)
    status, found, said = p.ask("fake", "fake", how="offer")
    d = "T/home/.local/state/agent-sandbox/fake/install/1.1.0"
    assert asked == ["install fake 1.1.0 (0 MB from file://%s/1.1.0/asset)?" % p.source]
    assert (status, found) == ((0, [d + "/fakeagent", d]) if yes else (1, []))
    assert yes or said.endswith(INSTALL % "") and p.tree() == {}
    asked.clear()
    if yes:  # there now, and offered no more
        assert p.ask("fake", "fake", how="offer") == (0, [d + "/fakeagent", d], "") and not asked


def test_an_offer_whose_install_fails_ends_in_the_refusal(p, monkeypatch):
    p.release("1.1.0", size=False)
    (p.source / "1.1.0/asset").write_text("tampered")
    monkeypatch.setattr(install, "confirmed", lambda q: True)
    status, found, said = p.ask("fake", "fake", how="offer")
    assert (status, found) == (1, []) and "its resolver gives; nothing installed\n" in said and said.endswith(INSTALL % "")


# --- inside a sandbox, with no Python: a name whose agent asb installed ---

def test_inside_the_version_that_a_launch_binds(p):
    p.version("1.1.0", "fake")
    p.current("1.1.0")
    assert p.nested("fake") == (0, "T/home/.local/state/agent-sandbox/fake/install/1.1.0/fake", "")


# Two that Python refuses are taken inside, and are left out here: `current` with a newline after its version, and a
# binary that is a link out of its version. What there is inside is what the outer launch bound, and that launch refused both.
@pytest.mark.parametrize("broke", [x[0] for x in BROKEN if x[0] not in ("a binary elsewhere", "1.1.0\n")])
def test_inside_a_broken_one_is_none_and_path_is_read(p, broke):
    p.profile("fake", "install = file\n")
    broken(p, broke)
    for f in p.root.parent.rglob("fakeagent"):
        f.rename(f.with_name("fake"))
    assert p.ask("fake", "fake")[0] == 1
    assert p.nested("fake") == (0, "T/real/fake", "")


def test_a_ctrl_c_while_it_is_asked_ends_it_with_nothing_said(p):
    words = ["which", str(p.profiles), "asb", ENGINE, "", "fake", "fake", "", ""]
    """At any launch: the profile's file is a FIFO here, so that the question waits as it reads it."""
    (p.profiles / "fake/agent-sandbox").unlink()
    os.mkfifo(p.profiles / "fake/agent-sandbox")
    q = subprocess.Popen([sys.executable, "-I", "-S", os.path.join(ROOT, "agent_sandbox/__main__.py"), *words],
                         env=p.environ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    with open(p.profiles / "fake/agent-sandbox", "wb"):  # opened once it is read
        q.send_signal(signal.SIGINT)
        assert q.communicate(timeout=20) == (b"", None) and q.returncode == -signal.SIGINT


# --- how a version is said ---

@pytest.mark.parametrize("table, version, said", [
    ("1.0\n1.1 pinned\n", "1.1", ("fake 1.1", "")),
    ("1.0\n1.1 pinned\n", "1.0", ("fake, running 1.0, pinned 1.1", "older")),
    ("1.0\n1.1 pinned\n", "0.9", ("fake, running 0.9 (untested with asb), pinned 1.1", "older")),
    ("1.9 pinned\n1.10\n", "1.10", ("fake 1.10, tested with asb (the pin is 1.9)", "")),  # by the numbers, not by the letters
    ("1.9\n1.10 pinned\n", "1.9", ("fake, running 1.9, pinned 1.10", "older")),
    ("1.0\n1.1 pinned\n", "9.9", ("fake 9.9 (untested with asb; the pin is 1.1)", "untested")),
    ("1.1 pinned\n1.1-rc.1\n", "1.1-rc.1", ("fake 1.1-rc.1, tested with asb (the pin is 1.1)", "")),
    ("1.1 pinned\n", "1.1+x", ("fake 1.1+x (untested with asb; the pin is 1.1)", "untested")),
    ("1.0\n1.1\n", "1.0", ("fake 1.0", "")),
    ("1.0\n1.1\n", "9.9", ("fake 9.9 (untested with asb)", "untested")),
    ("1.0 pinned\n1.1 pinned\n", "1.0", ("fake 1.0", "")),
    ("", "1.0", ("fake 1.0 (untested with asb)", "untested")),
    ("1.0 1.1\n", "1.0", ("fake 1.0 (untested with asb)", "untested"))])
def test_how_a_version_is_said_and_why_always(table, version, said):
    assert which.version_said(contract.read("fake", "/x", "", table, "/h", {}), version) == said


def test_the_shipped_profile(p):
    c = profiles.contract_of(os.path.join(ROOT, "profiles"), "claude", p.environ)
    assert which.place(c) == "claude" and which.version_said(c, c.versions.pin) == ("claude " + c.versions.pin, "")


def test_what_asb_installed_is_known_by_its_path_wherever_its_state_is(tmp_path):
    (tmp_path / "disk").mkdir()
    (tmp_path / "state").symlink_to(tmp_path / "disk")
    top = str(tmp_path / "disk")
    assert [which.in_an_install(top + x, str(tmp_path / "state")) for x in ("/p/install/1/a", "/p/run/install/a", "/install/a", "")] == [True, False, False, False] and not which.in_an_install("/p/install/1/a", top)
