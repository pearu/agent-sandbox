"""Which profiles asb can run, which is the default and why there is none (agent_sandbox/core/runnable.py, T105),
`asb --set-default-agent`, and what the engine asks for a verb with no agent (agent_sandbox/profile/default.py)."""

import errno
import os
import signal
import subprocess
import sys

import pytest

from conftest import ROOT
from install_harness import Host

from agent_sandbox.core import files
from agent_sandbox.core.runnable import runnable
from agent_sandbox.profile import default

WHERE = "~/.config/agent-sandbox/default-agent"
SET_IT = "asb --set-default-agent AGENT"


class Agents(Host):
    """A home whose profiles are made here: none yet."""

    def __init__(self, tmp, capfd):
        super().__init__(tmp, capfd)
        for f in (self.profiles / "fake").iterdir():
            f.unlink()
        (self.profiles / "fake").rmdir()
        self.file = self.home / ".config/agent-sandbox/default-agent"

    def add(self, name, agent="install = file\n", script=":\n"):
        self.profile(name, agent)
        (self.profiles / name / "profile.sh").write_text(script)

    def set(self, raw):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_bytes(raw)

    def ask(self, verb, *words):
        """(status, stdout, stderr) of VERB; the engine's own file is not one of these."""
        lead = {"set-default-agent": ["asb", "/engine"], "default": ["/engine"], "to-check": ["asb", "/engine"]}[verb]
        status = default.VERBS[verb]([str(self.profiles), *lead, *words], self.environ)
        out, err = self.capfd.readouterr()
        return status, out, self.neutral(err).replace("| ", "")

    def runs(self):
        r = runnable(str(self.profiles), "/engine", self.environ)
        return r.can, r.others, r.broken


@pytest.fixture
def h(tmp_path, capfd):
    return Agents(tmp_path, capfd)


# --- what asb can run ---

def test_installable_or_there_counts_and_by_name_only_does_not(h):
    h.add("claude", "command = nowhere\ninstall = file\n")  # installed or not
    h.add("b-path", "command = tool\n")
    h.add("a-file", "command = {profile}/x\n")
    h.program(h.profiles / "a-file/x", "")
    h.add("gone", "command = nosuch\n")
    h.add("gone2", "command = {profile}/nosuch\n")
    h.add("named", "command = tool\nby-name-only = yes\n")
    h.add("empty", "command =\n")
    h.add("tool", "")  # its name is its command
    h.program(h.bin / "tool", "")
    assert h.runs() == (("a-file", "b-path", "claude", "tool"), ("empty", "gone", "gone2"), ())


def test_a_command_is_looked_up_as_a_launch_looks_it_up(h, monkeypatch):
    h.add("tool", "")
    (h.tmp / "project").mkdir()
    h.program(h.tmp / "project/tool", "")
    monkeypatch.chdir(h.tmp / "project")
    h.environ["PATH"] = ".:" + h.environ["PATH"]
    assert h.runs() == ((), ("tool",), ())  # the project's own file is none
    h.program(h.bin / "agent-sandbox", "agent_sandbox() (\n")
    h.add("other", "command = agent-sandbox\n")
    assert h.runs() == ((), ("other", "tool"), ())  # nor is asb itself
    assert h.capfd.readouterr() == ("", "")  # looked for, not run: nothing is said


BROKEN = [("install = file\n", "if then\n", "profile.sh is not bash"),
          ("install = file\nby-name-only = no\n", ":\n", "file is refused: PROFILES/bad/agent-sandbox: [agent] by-name-only = 'no' is not yes")]


@pytest.mark.parametrize("agent, script, found", BROKEN, ids=["script", "file"])
def test_a_broken_profile_is_none_and_what_was_found_is_said(h, agent, script, found):
    h.add("bad", agent, script)
    h.add("good")
    found = found.replace("PROFILES", str(h.profiles))
    assert h.runs() == (("good",), (), (("bad", found),))
    found = found.replace(str(h.tmp), "T")
    status, out, err = h.ask("to-check")
    assert (status, h.neutral(out), err) == (0, "--check: skipped bad, whose %s\0good\0" % found, "")
    h.add("other")
    status, out, _ = h.ask("default", "asb --status")
    assert (status, h.neutral(out)) == (0, "\0there are several agents asb can run (good other; broken: bad, whose %s) and no default is set: "
                                        "set it, %s, or name one, asb --status AGENT or --profile NAME\0" % (found, SET_IT))


def test_a_script_that_turns_extended_globs_on_is_bash(h):
    h.add("a", script="shopt -s extglob\ncase ab in\n@(ab|c)) : ;;\nesac\n")
    h.add("b", script="if !(false); then :; fi\n")
    h.add("c", script="if !(case x in x) false ;; esac); then :; fi\n")  # and this is none with them
    h.add("bad", script="shopt -s extglob\nif then\n")
    assert h.runs() == (("a", "b", "c"), (), (("bad", "profile.sh is not bash"),))


def test_a_profile_whose_command_is_a_relative_path_is_a_broken_one(h, monkeypatch):
    """Neither the project's file of that name nor one below a directory of PATH is its agent."""
    h.add("tool", "command = sub/tool\n")
    for d in (h.bin, h.tmp):
        (d / "sub").mkdir()
        h.program(d / "sub/tool", "")
    monkeypatch.chdir(h.tmp)
    can, others, ((name, found),) = h.runs()
    assert (can, others, name) == ((), (), "tool")
    assert found.startswith("file is refused: ") and "/tool/agent-sandbox: [agent] command = 'sub/tool' is neither a name nor an absolute path: write " in found


def test_no_script_is_run_to_find_out(h):
    mark = h.tmp / "ran"
    for name, script in (("a", "touch %s\n" % mark), ("b", "exit 3\n"), ("c", "false\n")):
        h.add(name, script=script)
    assert h.runs() == (("a", "b", "c"), (), ()) and not mark.exists()


# --- the default ---

def test_the_only_one_whatever_is_set(h):
    h.add("one")
    h.add("gone", "command = nosuch\n")
    for raw in (None, b"gone\n", b"nosuch\n"):
        if raw:
            h.set(raw)
        assert h.ask("default", "asb --status") == (0, "one\0\0", "")


@pytest.mark.parametrize("raw, name", [(b"two\n", "two"), (b"two", "two"), (b"two\r\n", "two"), (b" \t two  # why\nthree\n", "two"), (b"one two\n", "one"),
                                       (b"", ""), (b"\n", ""), (b"\ntwo\n", ""), (b"# two\n", "#"), (b"two\0\n", "two\0"), (b"Two\n", "Two"), (b"\xff\n", "\udcff")])
def test_of_several_the_first_word_that_is_set(h, raw, name):
    h.add("one")
    h.add("two")
    h.set(raw)
    r = runnable(str(h.profiles), "/engine", h.environ)
    assert r.set == name and r.default == (name if name in ("one", "two") else "")


def why(h, lead="asb --status", named=""):
    if named:  # as --login asks, which is Python's
        return h.neutral(runnable(str(h.profiles), "/engine", h.environ).none_because(lead, named))
    status, out, err = h.ask("default", lead)
    name, text, end = out.split("\0")
    assert (status, name, end, err) == (0, "", "", "")
    return h.neutral(text)


def test_why_there_is_none(h):
    assert why(h, "asb --shutdown") == "none installed is picked by its command (only ones chosen by --profile alone, if any): name one, asb --shutdown --profile NAME"
    assert why(h, "asb --login", "asb --agent AGENT") == "there is no agent asb can run here (installed: none): install one, or name one, asb --agent AGENT"
    h.add("gone", "command = nosuch\n")
    assert why(h) == ("none installed has an agent asb installs or its command on PATH (installed: gone): install the agent, or name its binary by path: "
                      "asb --status /path/to/AGENT (with --profile NAME before a path whose name is not a profile's)")
    assert why(h, "asb --login", "asb --agent AGENT") == "there is no agent asb can run here (installed: gone): install one, or name one, asb --agent AGENT"
    h.add("a")
    h.add("b")
    assert why(h, "asb --reset config") == "there are several agents asb can run (a b) and no default is set: set it, %s, or name one, asb --reset config AGENT or --profile NAME" % SET_IT
    assert why(h, "zz --login", "zz --agent AGENT").endswith("set it, zz --set-default-agent AGENT, or name one, zz --agent AGENT")
    h.set(b"gone\n")
    assert why(h) == "the default agent 'gone' (%s) is not one asb can run here (a b): set another, %s, or name one, asb --status AGENT or --profile NAME" % (WHERE, SET_IT)


def unreadable(h, how):
    h.set(b"a\n")
    if how == "Permission denied":
        if os.geteuid() == 0:
            pytest.skip("root reads every file")
        h.file.chmod(0)
        return
    h.file.unlink()
    h.file.mkdir() if how == "a directory" else os.mkfifo(h.file) if how == "a FIFO" else h.file.symlink_to("nowhere")


@pytest.mark.parametrize("how", ["Permission denied", "a directory", "a FIFO", "a dangling link"])
def test_a_file_that_cannot_be_read_is_not_one_that_sets_none(h, how):
    h.add("a")
    unreadable(h, how)
    text = how if how == "Permission denied" else "it is not a file"
    assert h.ask("default", "asb --status") == (0, "a\0\0", "")  # it is not needed
    assert h.ask("set-default-agent") == (1, "", "--set-default-agent: cannot read %s: %s\n" % (WHERE, text))
    h.add("b")
    assert why(h) == "the default agent cannot be read (%s: %s), of those asb can run (a b): set it again, %s, or name one, asb --status AGENT or --profile NAME" % (WHERE, text, SET_IT)


# --- --set-default-agent ---

def test_set_and_said_and_changed(h):
    h.add("a")
    h.add("b")
    assert h.ask("set-default-agent") == (0, "", "--set-default-agent: none is set (%s); agents asb can run here: a b. Set one: %s\n" % (WHERE, SET_IT))
    for name in ("b", "a", "a"):
        assert h.ask("set-default-agent", name) == (0, "", "--set-default-agent: the default agent is now %s (%s)\n" % (name, WHERE))
        assert h.file.read_bytes() == name.encode() + b"\n" and os.listdir(h.file.parent) == ["default-agent"]
        assert h.ask("set-default-agent") == (0, name + "\n", "")
        assert h.ask("default", "asb --status") == (0, name + "\0\0", "")


def test_what_holds_with_none_set(h):
    assert h.ask("set-default-agent")[2] == "--set-default-agent: none is set (%s); agents asb can run here: none. Set one: %s\n" % (WHERE, SET_IT)
    h.add("a")
    assert h.ask("set-default-agent") == (0, "", "--set-default-agent: none is set (%s); the default is a, the only agent asb can run here\n" % WHERE)


def test_one_that_is_set_and_is_none_is_said_with_it(h):
    h.add("a")
    h.set(b"gone\n")
    assert h.ask("set-default-agent") == (0, "gone\n", "--set-default-agent: 'gone' (%s) is not one asb can run here (installed or installable: a); set another, %s\n" % (WHERE, SET_IT))


@pytest.mark.parametrize("name", ["named", "gone", "bad", "nosuch", "../profiles/a", "x/a", "a ", "", "A", "agent", "a\n"])
def test_what_asb_cannot_run_is_refused_and_nothing_changes(h, name):
    h.add("a")
    h.add("b")
    h.add("agent")
    h.add("named", "command = sh\nby-name-only = yes\n")
    h.add("gone", "command = nosuch\n")
    h.add("bad", script="if then\n")
    h.set(b"b\n")
    assert h.ask("set-default-agent", name) == (2, "", "--set-default-agent: '%s' is not an agent asb can run here; the ones it can (installed or installable): a b\n" % name)
    assert h.file.read_bytes() == b"b\n"


@pytest.mark.parametrize("how, text", [("a directory", "Is a directory"), ("a file above it", "File exists"), ("no leave", "Permission denied")])
def test_set_is_said_only_where_the_file_holds_it(h, how, text):
    h.add("a")
    (h.home / ".config").mkdir()
    if how == "a directory":
        h.file.mkdir(parents=True)
    elif how == "a file above it":
        h.file.parent.write_text("")
    elif os.geteuid() == 0:
        pytest.skip("root writes everywhere")
    else:
        h.set(b"b\n")
        h.file.parent.chmod(0o555)
    before = h.tree(h.home / ".config")
    status, out, said = h.ask("set-default-agent", "a")
    after = h.tree(h.home / ".config")
    if how == "no leave":
        h.file.parent.chmod(0o755)
    assert (status, out) == (1, "") and said == "--set-default-agent: cannot write T/home/.config/agent-sandbox/default-agent: %s\n" % text
    assert after == before


def test_a_full_disk_leaves_the_one_that_was_set(h, monkeypatch):
    h.add("a")
    h.set(b"b\n")

    def full(*a):  # a stub
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
    monkeypatch.setattr(files.os, "rename", full)
    assert h.ask("set-default-agent", "a")[::2] == (1, "--set-default-agent: cannot write T/home/.config/agent-sandbox/default-agent: No space left on device\n")
    assert h.tree(h.file.parent) == {"default-agent": "%o" % (h.file.stat().st_mode & 0o777)} and h.file.read_bytes() == b"b\n"


@pytest.mark.parametrize("how", ["no byte may be written", "a Ctrl-C at the rename"])
def test_a_write_that_ends_early_leaves_the_one_that_was_set_and_nothing_beside_it(h, how):
    """In a process of its own: the limit is of every file it writes, and the signal ends it."""
    h.add("a")
    h.set(b"b\n")
    code = """if True:
        import os, resource, signal, sys
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        sys.path.insert(0, %r)
        from agent_sandbox.profile import default
        if sys.argv.pop(1) == "a Ctrl-C at the rename":
            os.rename = lambda *a: signal.raise_signal(signal.SIGINT)
        else:
            resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
        sys.exit(default.main(sys.argv[1:], os.environ))""" % ROOT
    p = subprocess.run([sys.executable, "-c", code, how, str(h.profiles), "asb", "/engine", "a"], env=h.environ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if "Ctrl-C" in how:
        assert (p.returncode, p.stdout) == (-signal.SIGINT, b"")
    else:
        assert p.returncode == 1 and p.stdout.endswith(b"/default-agent: File too large\n")
    assert os.listdir(h.file.parent) == ["default-agent"] and h.file.read_bytes() == b"b\n"


def test_a_link_there_is_read_and_replaced_not_written_through(h):
    h.add("a")
    h.add("b")
    (h.tmp / "elsewhere").write_text("b\n")
    h.file.parent.mkdir(parents=True)
    h.file.symlink_to(h.tmp / "elsewhere")
    assert h.ask("set-default-agent") == (0, "b\n", "")
    assert h.ask("set-default-agent", "a")[0] == 0
    assert (h.tmp / "elsewhere").read_text() == "b\n" and not h.file.is_symlink() and h.file.read_text() == "a\n"


# --- what --check goes through ---

def test_each_that_asb_can_run_is_checked_and_what_is_skipped_is_said(h):
    none = "--check: no policy or mount plan shown: "
    assert h.ask("to-check") == (0, none + "no profile installed is picked by its command; check one: asb --check --profile NAME\0", "")
    h.add("gone", "command = nosuch\n")
    h.add("gone2", "command = nosuch\n")
    how = "; check one anyway: asb --check AGENT or --profile NAME\0"
    assert h.ask("to-check") == (0, none + "skipped gone gone2, whose command is not on PATH" + how, "")
    h.add("bad", script="if then\n")
    assert h.ask("to-check") == (0, none + "skipped gone gone2, whose command is not on PATH; bad, whose profile.sh is not bash" + how, "")
    h.set(b"b\n")
    h.add("a")
    h.add("b")
    assert h.ask("to-check") == (0, "--check: skipped bad, whose profile.sh is not bash\0a\0b\0", "")
