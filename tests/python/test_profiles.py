"""The installed profiles (agent_sandbox/core/profiles.py, T105): their names, which one a word names, what one's
files say. The engine has the names too, until Stage 5a, and is held to these."""

import os

import pytest


from agent_sandbox.core import profiles
from agent_sandbox.core.contract import Contract

GOOD = ["ab", "a-b", "a_c", "claude", "x9", "agents"]
BAD = ["agent", "Foo", "aB", "9x", "_a", "-a", "a.b", "a b", "\u00e9", "a\u00e9", "*", ".hidden"]


@pytest.fixture
def d(tmp_path):
    for n in GOOD + BAD:
        (tmp_path / n).mkdir()
        (tmp_path / n / "profile.sh").write_text("")
    (tmp_path / "empty").mkdir()
    (tmp_path / "file").write_text("")
    return tmp_path


def test_the_names_are_those_of_a_shape_with_a_script_by_code_point(d):
    assert profiles.names(str(d)) == sorted(GOOD)
    assert profiles.names(str(d / "nowhere")) == []


WORDS = [*GOOD, *BAD, "empty", "file", "nosuch", "/x/y/claude", "./claude", "x/claude/", "/", ".", "..", "claude/profile.sh"]


def test_a_word_names_a_profile_by_its_last_part(d):
    assert {w: profiles.named(str(d), w) for w in WORDS} == {
        **dict.fromkeys(WORDS), **{w: w for w in GOOD}, "/x/y/claude": "claude", "./claude": "claude", "x/claude/": "claude"}
    assert profiles.named(str(d), "claude\n") is None and profiles.named(str(d), "") is None


def test_a_script_that_cannot_be_read_is_no_profile(d):
    if os.geteuid() == 0:
        pytest.skip("root reads every file")
    (d / "x9/profile.sh").chmod(0)
    assert "x9" not in profiles.names(str(d)) and profiles.named(str(d), "x9") is None


def test_a_profiles_files_say_nothing_where_there_are_none(d):
    c = profiles.contract_of(str(d), "ab", {"HOME": "/h"})
    assert c == Contract("ab", str(d / "ab"), "ab")
    (d / "ab/agent-sandbox").write_text("[agent]\nbase = ~/.x\n")
    (d / "ab/versions").write_text("1.0 pinned\n")
    c = profiles.contract_of(str(d), "ab", {"HOME": "/h"})
    assert (c.base.path, c.versions.pin) == ("/h/.x", "1.0")
