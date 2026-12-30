"""Where paths lead, each part of each read once (agent_sandbox/core/ways.py, #504, Stage 5a)."""

import collections
import itertools
import os

import pytest

from agent_sandbox.core import links
from agent_sandbox.core.links import DIR, FILE, Step
from agent_sandbox.core.ways import Way, Ways


@pytest.fixture
def top(tmp_path):
    t = str(os.path.realpath(tmp_path))
    os.makedirs(t + "/d/in")
    open(t + "/d/in/f", "w").close()
    os.symlink("d", t + "/l")
    os.symlink(t + "/l/in", t + "/m")
    os.symlink("no", t + "/n")
    os.symlink("o", t + "/o")
    return t


def test_a_way_has_its_links_its_target_and_what_is_there(top):
    w = Ways()
    assert w(top + "/m/f") == Way((Step(top + "/m", top + "/l/in"), Step(top + "/l", "d")), top + "/d/in/f", FILE)
    assert w(top + "/d") == Way((), top + "/d", DIR) and w(top + "/n/x") == Way((Step(top + "/n", "no"),), top + "/no/x", "") and w(top + "/o") == Way((), "", "")


def test_no_part_is_read_twice(top, monkeypatch):
    read = collections.Counter()
    monkeypatch.setattr(links.os, "readlink", lambda p, real=os.readlink, **k: (read.update([p]), real(p, **k))[1])
    w = Ways()
    for a, b in itertools.product(("d", "l", "m", "n", "o", "no"), ("", "/in", "/in/f", "/x")):
        w(top + "/" + a + b)
        w(top + "/" + a + b)
        w.text(top + "/" + a)
    assert set(read.values()) == {1} and top + "/l" in read


def test_what_was_read_stands_whatever_becomes_of_the_host(top):
    w = Ways()
    before = w(top + "/l/in/f"), w.text(top + "/m")
    os.unlink(top + "/l")
    os.symlink("elsewhere", top + "/l")
    assert (w(top + "/l/in/f"), w.text(top + "/m")) == before and w(top + "/m").target == top + "/d/in"


def test_what_is_there_is_asked_once(top):
    """A way is kept, and not followed again: what a path is, as a link's text, is of the one moment for all that is judged by it."""
    w = Ways()
    before = w(top + "/d/in/f"), w(top + "/no")
    os.unlink(top + "/d/in/f")
    os.mkdir(top + "/no")
    assert (w(top + "/d/in/f"), w(top + "/no")) == before == (Way((), top + "/d/in/f", FILE), Way((), top + "/no", ""))


def test_what_is_to_be_made_is_there_with_all_that_is_on_its_way_and_nothing_below(top):
    w = Ways().with_made(top + "/new/a/b", FILE)
    assert [w(top + x).kind for x in ("/new", "/new/a", "/new/a/b", "/new/x", "/d/in/f")] == [DIR, DIR, FILE, "", FILE]
    assert w.names(top + "/new") == ["a"] and w.names(top + "/new/a") == ["b"] and w.names(top + "/new/a/b") == [] and not os.path.exists(top + "/new")


def test_a_link_that_is_to_be_made_leads_where_its_text_says(top):
    w = Ways()
    assert w(top + "/new").kind == "" and w(top + "/d/in").kind == DIR
    w = w.with_links({top + "/new": "d", top + "/d/in": top + "/no"})
    assert w(top + "/new/in/f") == Way((Step(top + "/new", "d"), Step(top + "/d/in", top + "/no")), top + "/no/f", "") and w.text(top + "/d/in") == top + "/no"


def test_the_names_in_a_directory_with_what_is_to_be_made_there(top):
    for n in ".h", "Z", "a":
        os.mkdir(top + "/d/" + n)
    w = Ways().with_made(top + "/d/b/x", DIR).with_made(top + "/d/.k", FILE)
    assert w.names(top + "/d") == ["Z", "a", "b", "in", ".h", ".k"] and w.names(top + "/none") == [] and w.names(top + "/d/in/f") == []
    assert w.cover({top + "/d/in": DIR}).names(top + "/d/in") == []  # an empty one takes its place


def test_a_link_that_is_covered_is_an_empty_one_and_no_link(top):
    w = Ways()
    w(top + "/m")
    c = w.cover({top + "/l": DIR, top + "/n": FILE})
    both = w.cover({top + "/new": DIR, top + "/new/in": DIR, top + "/new/f": FILE})  # one in another, whichever is named first
    assert [both(top + "/new" + x).kind for x in ("", "/in", "/f", "/no")] == [DIR, DIR, FILE, ""]
    assert c(top + "/l") == Way((), top + "/l", DIR) and c(top + "/l/in") == Way((), top + "/l/in", "") and c(top + "/n") == Way((), top + "/n", FILE)
    assert c(top + "/m") == Way((Step(top + "/m", top + "/l/in"),), top + "/l/in", "") and w(top + "/l").links and c.text(top + "/l") is None
