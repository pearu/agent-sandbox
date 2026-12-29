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


def test_a_link_that_is_covered_is_an_empty_one_and_no_link(top):
    w = Ways()
    w(top + "/m")
    c = w.cover({top + "/l": DIR, top + "/n": FILE})
    both = w.cover({top + "/new": DIR, top + "/new/in": DIR, top + "/new/f": FILE})  # one in another, whichever is named first
    assert [both(top + "/new" + x).kind for x in ("", "/in", "/f", "/no")] == [DIR, DIR, FILE, ""]
    assert c(top + "/l") == Way((), top + "/l", DIR) and c(top + "/l/in") == Way((), top + "/l/in", "") and c(top + "/n") == Way((), top + "/n", FILE)
    assert c(top + "/m") == Way((Step(top + "/m", top + "/l/in"),), top + "/l/in", "") and w(top + "/l").links and c.text(top + "/l") is None
