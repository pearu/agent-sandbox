"""What the agent is started with, by its profile's module and the levels of its role (agent_sandbox/launch/words.py, T125); and the user's own --settings file, as the package opens it for the claude profile. What that profile says: test_profile_claude_session.py."""

import json
import os

import pytest

from conftest import ROOT

from agent_sandbox.core import Refused, contract, module
from agent_sandbox.core.agent import BASE, DEFAULT, ROLE, Level, Levels
from agent_sandbox.core.questions import Session, Words
from agent_sandbox.launch import words
from agent_sandbox.launch.prepared import content
from plan_harness import World

NO = Level()


@pytest.fixture
def given(tmp_path):
    """What a session is started with under a profile whose module has LEVELS, and the session that it was asked of."""
    def one(levels, effort=NO, auto_compact=NO, why="", **more):
        (tmp_path / "profile.py").write_text("from agent_sandbox.core.questions import Words\nLEVELS = %r\nasked = []\ndef session(x): asked.append(x); return Words(('b',), x.arguments, said=('its own',))\n" % (levels,))
        module._loaded.cache_clear()
        c = contract.read("prof", str(tmp_path), "", "", "/h", {})
        x = words.words(c, Session(**{"role": "r", "project": "/p", "home": "/h", "arguments": ("x",), "content": str.encode, **more}), Levels(effort, auto_compact, NO, NO), why)
        assert (x.before, x.own) == (("b",), ("x",)) and x.said[-1] == "its own"
        asked, = module.module(c).has["asked"]
        return x.said[:-1], asked.effort, asked.auto_compact
    yield one
    module._loaded.cache_clear()


BOTH = ("effort", "auto-compact")
IN = {"briefing": "/b", "directory": "/b"}


def test_a_level_that_the_profile_takes_is_handed_on(given):
    assert given(BOTH, Level("high", "[agent:r]"), Level("off", ROLE), **IN) == ((), "high", "off")
    assert given(BOTH, **IN) == ((), "", "") == given(BOTH, Level(BASE, "[agent]"), Level(BASE, "[agent]"), **IN)
    assert given(BOTH, Level("max", "[agent]")) == ((), "max", "")  # it needs no briefing


def test_one_that_the_profile_does_not_take_is_said_where_somebody_wrote_it(given):
    assert given((), Level("high", "[agent:r]"), Level("idle-off", "[agent]"), **IN) == ((
        "role 'r': its effort level high (.agent-sandbox [agent:r]) is not applied: profile 'prof' has no way to give its agent one",
        "role 'r': its auto-compact value idle-off (.agent-sandbox [agent]) is not applied: profile 'prof' has no way to give its agent one"), "", "")
    for where in ROLE, DEFAULT:
        assert given((), auto_compact=Level("off", where)) == ((), "", "")
    assert given(("effort",), Level("low", "[agent]"), Level("off", "[agent]"), **IN)[1:] == ("low", "")


@pytest.mark.parametrize("why, text", [(words.NO_SANDBOX, "--preset none gives its agent no briefing"), (words.OFF, "the briefing is off"), (words.NONE_TO_JOIN, "the running role has no briefing to join")])
def test_one_that_travels_with_the_briefing_is_said_where_there_is_none(given, why, text):
    """The default too: such a role compacts by itself, against what the documents say of a role."""
    for where, said in (ROLE, "the default for a role"), ("[agent]", ".agent-sandbox [agent]"):
        assert given(BOTH, auto_compact=Level("off", where), why=why)[0] == ("role 'r': its auto-compact value off (%s) is not applied: profile 'prof' gives it in the briefing's settings, and %s" % (said, text),)


def test_the_rules_of_the_file_travel_with_it_too(given):
    assert given((), rules=("R",)) == ((".agent-sandbox [permissions]: not passed to the agent -- they travel with the briefing, which is off",), "", "") and given((), rules=("R",), **IN) == ((), "", "")
    assert given((), rules=("R",), why=words.NONE_TO_JOIN)[0] != () == given((), rules=("R",), why=words.NO_SANDBOX)[0]  # with no sandbox no rule of the file is asked of


# ---- the user's own --settings file ----

def test_a_settings_file_is_read_by_one_opening_through_no_link_but_the_users_own(tmp_path):
    """By the line, and by a role's own command: each is the agent's words. Under every preset, as nothing of it is asked."""
    w = World(tmp_path)
    claude = contract.read("claude", ROOT + "/profiles/claude", "", "", str(w.home), {})

    def started(*arguments):
        return words.words(claude, Session("r", str(w.project), str(w.home), arguments, lambda path: content(path, w.of.guard), native=True, **IN), Levels(NO, NO, NO, NO))
    (w.home / "o/mine.json").write_text('{"model": "m"}')
    (w.home / ".config/agent-sandbox").mkdir(parents=True)
    (w.project / "d").mkdir()
    for place in "./s.json", "./d/s.json", "~/s.json", "~/.config/agent-sandbox/s.json":
        os.link(w.home / "o/mine.json", w.path(place))
    w.link("~/l.json", "~/o/mine.json")
    w.link("~/.config/l.json", "~/o/mine.json")
    for value in "s.json", "./d/../s.json", "d/s.json", "~/s.json", "~/.config/agent-sandbox/s.json", "~/l.json", str(w.home / ".config/l.json"), "../home/o/mine.json":
        for arguments in ("--settings", value), ("--settings=" + value,):
            assert json.loads(started(*arguments).files["settings.json"])["model"] == "m", value
    w.link("./l.json", "~/o/mine.json")
    w.link("./up", "~/o")
    w.link("~/o/l.json", "./mine.json")
    w.link("~/.config/agent-sandbox/l.json", "~/o/mine.json")
    w.link("./away", "~/none")
    for value, link in {"l.json": "./l.json", "up/mine.json": "./up", "~/o/l.json": "~/o/l.json", "~/.config/agent-sandbox/l.json": "~/.config/agent-sandbox/l.json", "away": "./away", w.path("./l.json"): "./l.json"}.items():
        for arguments in ("-c", "--settings", value), ("--settings=" + value, "-p"):
            with pytest.raises(Refused) as e:
                started(*arguments)
            assert e.value.status == 1 and e.value.messages[0].startswith("briefing: your --settings %s is reached through a symbolic link (%s -> %s) that stands" % (value, w.path(link), os.readlink(w.path(link))))
    for value, why in {"none.json": "No such file or directory", "d": "no regular file", "s.json/x": "No such file or directory"}.items():
        x = started("--settings", value)
        assert x.said[0].startswith("briefing: keeping your --settings unchanged (cannot read it: %s);" % why) and x == Words((), ("--settings", value), said=x.said)
