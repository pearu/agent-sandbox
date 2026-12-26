"""When a login expires (agent_sandbox/profile/login.py, #355, T95): the number and nothing
else of the login's file, and whose dates come with an invocation's first answer. That the
engine finds the ones it asks for there: tests/unit/briefing.bats."""

import json
import os
import subprocess
import sys
import time

import pytest

from agent_sandbox.core import contract, path_slug, policy
from agent_sandbox.dotfile.asked import Asked
from agent_sandbox.profile import login
from conftest import ROOT

OWN = "[agent]\nbase = ~/.claude\nbase-env = CLAUDE_CONFIG_DIR\naccount-expiry = c.json a.b\n"


# ---- the number -------------------------------------------------------------------------


@pytest.mark.parametrize("text, key, want", [
    ('{"a": {"b": 1700000000000}, "secret": "s"}', "a.b", "1700000000000"),
    ('{"a": {"b": 12.9}}', "a.b", "12"), ('{"a": {"b": 0}}', "a.b", "0"),
    ('{"a": {"b": true}}', "a.b", ""), ('{"a": {"b": "17"}}', "a.b", ""), ('{"a": {"b": -1}}', "a.b", ""),
    ('{"a": {"b": 1e15}}', "a.b", ""), ('{"a": {"b": NaN}}', "a.b", ""), ('{"a": [1]}', "a.0", ""), ('{"a": 1}', "a.b", ""),
    ("not json", "a", ""), ("[" * 100000, "a", ""), ("", "a", ""),
])
def test_a_number_at_the_key_path_or_nothing(tmp_path, text, key, want):
    p = tmp_path / "c.json"
    p.write_text(text)
    assert login.expiry(str(p), key) == want


def test_a_link_a_fifo_a_directory_and_no_file_have_no_date(tmp_path):
    (tmp_path / "f").write_text('{"a": 1}')
    (tmp_path / "link").symlink_to("f")
    os.mkfifo(tmp_path / "fifo")
    (tmp_path / "d").mkdir()
    assert [login.expiry(str(tmp_path / n), "a") for n in ("f", "link", "fifo", "d", "none")] == ["1", "", "", "", ""]


def test_the_engines_own_question_has_a_line_for_each_pair(tmp_path):
    (tmp_path / "f").write_text('{"a": 1}')
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "agent_sandbox/__main__.py"), "login-expiry", str(tmp_path / "f"), "a",
                        str(tmp_path / "none"), "a", str(tmp_path / "f"), "b"], capture_output=True, text=True, check=True)
    assert p.stdout == "expired 1970-01-01 0\n\n\n"


DAY = 86400


@pytest.mark.parametrize("left, word", [
    (-1, "expired {} 0"), (0, "expired {} 0"), (1, "due {} 1"), (DAY, "due {} 1"), (DAY + 1, "due {} 2"), (7 * DAY, "due {} 7"), (7 * DAY + 1, "valid {} 8"), (300 * DAY, "valid {} 300")])
def test_the_word_of_a_login(monkeypatch, left, word):
    # (#355, D13: due within 7 days); the day is the one here
    monkeypatch.setenv("TZ", "Pacific/Kiritimati")  # 14 hours ahead: another day than UTC's
    time.tzset()
    now = 1790000000
    try:
        assert login.due("%d999" % (now + left), now + .9) == word.format(time.strftime("%Y-%m-%d", time.gmtime(now + left + 14 * 3600)))
        assert login.due("", now) == ""
    finally:
        monkeypatch.undo()
        time.tzset()


# ---- whose ------------------------------------------------------------------------------


@pytest.fixture
def at(tmp_path):
    """asked(WHOSE, ROLE, PROFILE, ACCOUNT, FILE='') -- the logins read, by their directory under
    the home; each has its own date."""
    home, state = tmp_path / "home", tmp_path / "home/state"
    for n, d in enumerate(["home/.claude", "home/moved", "home/state/claude/accounts/work", "home/state/claude/accounts/spare"]):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "c.json").write_text(json.dumps({"a": {"b": n + 1}}))

    def asked(whose, role="", profile="", account="", file=None, own=OWN, environ=None, cwd="/p"):
        words = ["whose=" + whose, *(["role=" + role] if role else []), *(["account=" + account] if account else [])]
        agents = Asked.read(words).agents(policy.read(file or "", ("claude",)))
        contracts = {n: contract.read(n, "/p/" + n, text, "", str(home), environ or {}) for n, text in (("claude", own), ("other", "[agent]\ncommand = other\n"))}
        got = list(login.first(whose, str(state), cwd, profile, agents, contracts))
        assert all(k == "a.b" and login.due(login.expiry(f, k), time.time()) == word != "" for f, k, word in got)
        return [os.path.relpath(os.path.dirname(f), home) for f, _, _ in got]

    asked.home, asked.state = home, state
    return asked


FILE = """[sandbox]
role = r
[agent]
command = claude --x
account = work
[agent:r]
account = spare
[agent:b*]
account = -
[agent:o]
command = /opt/other
"""


@pytest.mark.parametrize("line, want", [
    (("", "claude", ""), ["state/claude/accounts/spare"]),  # the file's role
    (("", "", ""), ["state/claude/accounts/spare"]),  # and its agent
    (("x", "claude", ""), ["state/claude/accounts/work"]),
    (("bob", "claude", ""), [".claude"]),  # `-`: the base
    (("x", "claude", "spare"), ["state/claude/accounts/spare"]),  # the line's over the file's
    (("x", "claude", "-"), [".claude"]),
    (("o", "", ""), []),  # a profile that says nothing of a date
    (("x", "nosuch", ""), []),
])
def test_a_launch_reads_the_one_login_it_runs_on(at, line, want):
    assert at("launch", *line, file=FILE) == want


def test_a_launch_with_no_file_is_the_lines_on_the_base_by_default(at):
    assert at("launch", "", "claude") == [".claude"]
    assert at("launch", "", "claude", "work") == ["state/claude/accounts/work"]
    assert at("launch") == []


def test_a_command_of_unicode_blanks_alone_names_no_agent(at):
    assert at("launch", file="[agent]\ncommand = \u00a0\n") == []  # a value to the reader, no word to str.split


def test_the_base_moves_with_the_agents_own_variable(at):
    assert at("launch", "", "claude", environ={"CLAUDE_CONFIG_DIR": str(at.home / "moved")}) == ["moved"]
    assert at("launch", "", "claude", environ={"CLAUDE_CONFIG_DIR": ""}) == [".claude"]
    assert at("launch", "", "claude", environ={"CLAUDE_CONFIG_DIR": "~/moved"}) == ["moved"]
    assert at("launch", "", "claude", environ={"CLAUDE_CONFIG_DIR": "relative"}) == []


def test_what_asks_for_no_date_reads_no_login(at, monkeypatch):
    monkeypatch.setattr(login, "expiry", None)
    assert list(at("", "r", "claude", "work", file=FILE)) == []


def test_a_listing_reads_the_logins_its_stores_name_each_once(at):
    here, there = path_slug("/p"), path_slug("/q")
    for project, role, record in ((here, "a", "claude\twork\n"), (here, "b", "claude\t\n"), (here, "c", None), (here, "d", "claude\twork\n"),
                                  (here, "e", "other\tspare\n"), (here, "f", "claude\t../x\n"), (there, "a", "claude\tspare\n")):
        sb = at.state / "claude" / project / role
        sb.mkdir(parents=True)
        if record is not None:
            (sb / "account").write_text(record)
    assert at("here") == ["state/claude/accounts/work", ".claude"]
    assert sorted(at("all")) == [".claude", "state/claude/accounts/spare", "state/claude/accounts/work"]
    assert at("here", cwd="/none") == []
    # --status reads that role's store alone, whatever the line's account is
    assert [at("status", r) for r in "abce"] == [["state/claude/accounts/work"], [".claude"], [".claude"], []]
    assert at("status", file="[sandbox]\nrole = b\n") == [".claude"] and at("status", "a", account="spare") == ["state/claude/accounts/work"]
