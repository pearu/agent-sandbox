"""What each channel and path is given (agent_sandbox/launch/given.py, #504, Stage 5a): so far the lines of [connect] that change nothing, which --check says."""

import pytest

from agent_sandbox.core import line, policy
from agent_sandbox.core.contract import Channel, Path
from agent_sandbox.launch import given
from test_connect import Place


@pytest.fixture(scope="module")
def idle(tmp_path_factory):
    """idle(FILE): what is said of its lines, for the role a, under a preset that moves channel `one` alone by the profile's word."""
    place = Place(tmp_path_factory.mktemp("given"))
    c = place.contract
    moved = tuple(Channel(x.name, x.paths, modes=(("inherit", "own"),)) if x.name == "one" else x for x in c.channels)
    of = place.of._replace(contract=type(c)(c.name, c.directory, base=c.base, accounts=c.accounts, channels=(*moved, Channel("projects", (Path("dir", "/p", "/p"),)))))

    def ask(text, preset="inherit"):
        return list(given.idle(policy.read(text), of, preset))
    return ask


def test_a_line_that_a_later_one_of_its_section_replaces(idle):
    """For whichever role; a path by its place, and a channel however it is written."""
    assert idle("[connect]\ntwo = own\ntwo = copy\n") == ["[connect] two: set twice; the earlier 'two = own' never applies"]
    assert idle("[connect:b]\n~/d/ = own\n[connect]\n~/d = own\n[connect:b]\n~/x/../d = read-only  native\n[connect:b]\n~/d = read-only\n") == ["[connect:b] ~/d: set twice; the earlier '~/d/ = own' never applies"]
    assert idle("[connect]\nt wo = own\ntwo = read-only outside:~/o\ntwo=copy\ntwo = own run-scoped\n") == ["[connect] two: set twice; the earlier 'two = own' never applies", "[connect] two: set twice; the earlier 'two = copy' never applies"]
    assert idle("[connect]\ntwo = own\n[connect:a]\ntwo = copy\n") == []


def test_a_line_that_says_what_the_preset_gives(idle):
    said = "%s %s = %s: already preset %s's rung for %s; the line does nothing"
    assert idle("[connect:a]\ntwo = copy-on-write\none = own\n") == [said % ("[connect:a]", "two", "copy-on-write", "inherit", "two"), said % ("[connect:a]", "one", "own", "inherit", "one")]
    assert idle("[connect:b]\ntwo = own\n[connect:a]\ntwo = copy-on-write\n") == [said % ("[connect:a]", "two", "copy-on-write", "inherit", "two")]  # the other is not this role's
    assert idle("[connect]\none = own\n", "isolated") == [said % ("[connect]", "one", "own", "isolated", "one")] and idle("[connect]\none = own\n", "shared") == []


@pytest.mark.parametrize("text", ["[connect]\ntwo = own\n", "[connect:b]\ntwo = copy-on-write\n", "[connect:b]\ntwo = copy-on-write\n[connect:a]\ntwo = own\n", "[connect]\ntwo = own\n[connect:a]\ntwo = copy-on-write\n", "[connect]\ntwo = copy-on-write run-scoped\n", "[connect]\nmine = copy-on-write outside:~/o\n",
                                  "[connect]\nproject = copy-on-write\n~/d = copy-on-write\n", "[connect]\nprojects = copy-on-write\n[share-memory]\nall\n", "[connect]\nnosuch = own\n", ""])
def test_a_line_that_changes_something(idle, text):
    """Another mode than the preset's, a scope or a source; another role's; one that takes the place of an earlier line, or of what [share-memory] says; and what has no preset."""
    assert idle(text) == []


def test_the_preset_that_holds():
    x = lambda *words: line.read([*words, "claude"], line.Host("asb", {}, lambda w: True, lambda f: True, list))  # noqa: E731
    view = policy.read("[sandbox]\npreset = shared\n[sandbox:a]\npreset = isolated\n[sandbox:b]\npreset =\n")
    env = {"AGENT_SANDBOX_PRESET": "native"}
    got = [given.preset(x("--preset", "inherit"), view.for_role("a"), env), given.preset(x(), view.for_role("a"), env), given.preset(x(), view.for_role("a"), {"AGENT_SANDBOX_PRESET": ""}), given.preset(x(), view.for_role("c"), {}),
           given.preset(x(), view.for_role("b"), {}), given.preset(x(), None, {})]
    assert got == ["inherit", "native", "isolated", "shared", "inherit", "inherit"]
