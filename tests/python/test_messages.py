"""What a message of the package's is (core.msg, core.say): one line, and what does not print in it is shown, whoever gave it. That it is so of every message of the whole suite is conftest.py's to look at."""

import ast
import os
import pathlib

import pytest

from agent_sandbox import core
from agent_sandbox.core import terminal, text
from agent_sandbox.install import agents
from agent_sandbox.launch import names
from agent_sandbox.launch.who import Check
from agent_sandbox.trust import review
from conftest import ROOT
from odd_names import NAMES, prints

ODD = "a\x1b[2K\nagent-sandbox: b\u202e"
SHOWN = "a^[[2K^Jagent-sandbox: bM-bM-^@M-."


@pytest.fixture(params=["C.UTF-8", "C"])
def said(request, monkeypatch, capfd):
    """said(FUNCTION, WORDS...): what it writes to stderr, in a locale."""
    monkeypatch.setenv("LC_ALL", request.param)

    def ask(function, *words):
        function(*words)
        out = capfd.readouterr()
        assert out.out == "" and (request.param != "C" or out.err.isascii())
        return out.err
    return ask


def test_a_message_of_what_prints_is_as_it_is_given(said):
    every = "".join(map(chr, range(32, 127)))
    assert said(core.msg, every) == "agent-sandbox: " + every + "\n" and said(core.say, every) == every


def test_a_message_is_one_line_and_has_only_what_prints(said):
    for name in NAMES:
        line = said(core.msg, "the file '%s' is not there" % name)
        assert line.startswith("agent-sandbox: the file '") and line.endswith("' is not there\n") and prints(line[:-1]), repr(name)


def test_a_block_has_its_own_lines_and_tabs_and_nothing_that_acts(said):
    assert said(core.say, "a\tb\n\n  c\r\x1b[2K\u202e\n") == "a\tb\n\n  c^M^[[2KM-bM-^@M-.\n"
    for name in NAMES:
        lines = said(core.say, text.indented(["one", name, "two"])).split("\n")
        assert len(lines) == 4 and lines[0] == "    one" and lines[2:] == ["    two", ""] and prints(lines[1]), repr(name)


def test_the_reviews_line_alone_says_that_it_is_asbs_own():
    """It has asb's colour, and has shown the rest."""
    calls = [(str(f.relative_to(ROOT)), n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")) for f in sorted(pathlib.Path(ROOT, "agent_sandbox").rglob("*.py")) for n in ast.walk(ast.parse(f.read_text(encoding="utf-8")))
             if isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) == "msg" and (n.keywords or len(n.args) > 1)]
    assert calls == [("agent_sandbox/trust/review.py", "msg")]


def test_nothing_else_of_the_package_writes_to_stderr():
    """But the self-check and the usage, whose words are their own, and the watcher's log."""
    def is_stderr(n):
        return "stderr" in ast.unparse(n) or ast.unparse(n) in ("err", "2")
    found = set()
    for f in pathlib.Path(ROOT, "agent_sandbox").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and (any(k.arg == "file" and is_stderr(k.value) for k in n.keywords) or ast.unparse(n.func).endswith((".write", ".writelines")) and is_stderr(n.args[0] if ast.unparse(n.func) == "os.write" else n.func)):
                found.add(str(f.relative_to(ROOT)))
    assert found == {"agent_sandbox/" + x for x in ("core/__init__.py", "__init__.py", "__main__.py", "roles/watcher.py")}


def test_a_question_is_one_line_too(said, monkeypatch):
    monkeypatch.setattr(terminal, "read_line", lambda: b"n")
    assert said(terminal.confirmed, ODD) == "agent-sandbox: %s [y/N] " % SHOWN
    assert said(review._by_option, ODD) == "agent-sandbox: %s [y/N] yes (--yes)\n" % SHOWN


# ---- a text that is handed for bash to say ----


@pytest.mark.parametrize("name", ["_acct_wrong", "_effort_lacks", "_auto_compact_lacks", "_login_lacks", "_join_not_compared", "_lf_unapproved", "_idle_lines", "_perm_said", "_ssh_said"])
def test_a_sentence_of_the_answer_is_shown(name):
    """And what is no sentence is handed as it is: a path, a text."""
    assert list(names.handed([("set", name, ODD), ("set", "_acct_dir", ODD), ("purpose", "/p", ODD)])) == [("set", name, SHOWN), ("set", "_acct_dir", ODD), ("purpose", "/p", ODD)]


def test_what_check_says_after_the_file_is_a_line_for_each_message():
    assert [v for _, n, v in names.handed(names.of_check(Check((), (ODD, "second"), 1))) if n == "_check_said"] == [SHOWN + "\nsecond"]


def test_the_sentence_of_a_version_is_shown():
    assert list(names.handed([("add", "_versions_said", "1.0\tpinned\t" + ODD)])) == [("add", "_versions_said", "1.0\tpinned\t" + SHOWN)]


def test_what_install_reports_of_an_agent_is_shown(monkeypatch, capfdbinary):
    monkeypatch.setattr(agents, "report", lambda *a: iter([("ok", ODD), ("warn", ODD), ("info", ODD), ("ask", "x"), ("named", "x\tasb\tx")]))
    assert agents.main(["", ""], os.environ) == 0
    fields = capfdbinary.readouterr().out.decode().split("\0")
    assert fields == ["ok", SHOWN, "warn", SHOWN, "info", SHOWN, "ask", "x", "named", "x\tasb\tx", "end", "", ""]
