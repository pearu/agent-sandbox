"""When a login ends (agent_sandbox/core/logins.py, #355, T95, T106): the number and nothing else of
the login's file, what is said of it, and what renews it."""

import os
import time

import pytest

from agent_sandbox.core import contract, logins
from agent_sandbox.core.logins import Login

# ---- the number -------------------------------------------------------------------------


@pytest.mark.parametrize("text, key, want", [
    ('{"a": {"b": 1700000000000}, "secret": "s"}', "a.b", 1700000000000),
    ('{"a": {"b": 12.9}}', "a.b", 12), ('{"a": {"b": 0}}', "a.b", 0),
    ('{"a": {"b": true}}', "a.b", None), ('{"a": {"b": "17"}}', "a.b", None), ('{"a": {"b": -1}}', "a.b", None),
    ('{"a": {"b": 1e15}}', "a.b", None), ('{"a": {"b": NaN}}', "a.b", None), ('{"a": [1]}', "a.0", None), ('{"a": 1}', "a.b", None),
    ("not json", "a", None), ("[" * 100000, "a", None), ("", "a", None),
])
def test_a_number_at_the_key_path_or_nothing(tmp_path, text, key, want):
    p = tmp_path / "c.json"
    p.write_text(text)
    assert logins.expiry(str(p), key) == want


def test_a_link_a_fifo_a_directory_and_no_file_have_no_date(tmp_path):
    (tmp_path / "f").write_text('{"a": 1}')
    (tmp_path / "link").symlink_to("f")
    os.mkfifo(tmp_path / "fifo")
    (tmp_path / "d").mkdir()
    assert [logins.expiry(str(tmp_path / n), "a") for n in ("f", "link", "fifo", "d", "none")] == [1, None, None, None, None]


DAY = 86400


@pytest.mark.parametrize("left, state, days", [
    (-1, "expired", 0), (0, "expired", 0), (1, "due", 1), (DAY, "due", 1), (DAY + 1, "due", 2), (7 * DAY, "due", 7), (7 * DAY + 1, "valid", 8), (300 * DAY, "valid", 300)])
def test_how_a_login_ends(monkeypatch, left, state, days):
    # (#355, D13: due within 7 days); the day is the one here
    monkeypatch.setenv("TZ", "Pacific/Kiritimati")  # 14 hours ahead: another day than UTC's
    time.tzset()
    now = 1790000000
    try:
        assert logins.ending((now + left) * 1000 + 999, now + .9) == Login(state, time.strftime("%Y-%m-%d", time.gmtime(now + left + 14 * 3600)), days)
        assert logins.ending(None, now) is None
    finally:
        monkeypatch.undo()
        time.tzset()


OWN = "[agent]\nbase = ~/.claude\naccount-expiry = c.json a.b\nlogin-renew = /login\n"


def of(text, home):
    return contract.read("claude", "/p/claude", text, "", str(home), {})


def test_whose_it_is(tmp_path):
    for d, left in (("home/.claude", 1), ("state/claude/accounts/work", 30)):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "c.json").write_text('{"a": {"b": %d}}' % ((time.time() + left * DAY - 3600) * 1000))
    c, state = of(OWN, tmp_path / "home"), str(tmp_path / "state")
    assert [(x.state, x.left) for x in (logins.of(c, "", state), logins.of(c, "work", state))] == [("due", 1), ("valid", 30)]
    assert logins.of(c, "none", state) is None
    assert logins.of(of("[agent]\nbase = ~/.claude\n", tmp_path / "home"), "", state) is None  # the profile says nothing of a date
    assert logins.of(of("[agent]\naccount-expiry = c.json a.b\n", tmp_path / "home"), "", state) is None  # nor of a base


def test_what_renews_it():
    c = of(OWN, "/h")
    assert [logins.renewal(c, a, "asb") for a in ("", "work")] == ["run /login", "asb --agent claude --account work --login"]
    assert logins.renewal(of("[agent]\nbase = ~/.claude\n", "/h"), "", "asb") == ""
