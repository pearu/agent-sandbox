"""The pins of a launch (agent_sandbox/launch/pins.py, #504, Stage 5a), by the clauses of its spec: P1, which directories; P2, where each stands; P3, a file with two names; what is fixed, and what is made. By hand; and over
trees and lists drawn at random: what the role could move is pinned, and a pin changes nothing of what shows."""

import os
import random

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.launch import pins
from agent_sandbox.launch.pins import Make
from mounts_harness import Case, binds, has
from test_launch_links import UNSETTLED, drawn


@pytest.fixture
def case(tmp_path):
    return Case(tmp_path)


def pinned(case, **how):
    case.go(**how)
    return [p.replace(str(case.project), "%J").replace(str(case.home), "%H").replace(str(case.ext), "%X") for p in case.pinned.pinned]


# ---- P1, which ----

def test_each_directory_between_a_mount_and_the_one_it_lies_in_is_pinned(case):
    case.declare("%J/sub/in/x", "own")
    assert pinned(case) == ["%J/sub", "%J/sub/in"]
    d = case.path("%J/sub")
    assert ("--bind", d, d) in binds(case.pinned.rows) and [r.words for r in case.pinned.rows if r.at == d + "/in"] == [("--bind", d + "/in", d + "/in")]


@pytest.mark.parametrize("words", [["--ro-bind", "%J", "%J"], ["--tmpfs", "%J"], ["--bind", "%J", "%J", "--remount-ro", "%J"]])
def test_what_the_role_cannot_write_is_not_pinned(case, words):
    p = case.declare("%J/sub/in/x", "own")
    assert pinned(case, words_=[*map(case.path, words), "--bind", case.store(p), p]) == [] and not case.pinned.fixed


def test_a_mounts_place_is_no_pin_and_what_is_above_it_in_its_own_mount_is(case):
    case.declare("%J/sub", "read-write")
    case.declare("%J/sub/in/x", "own")
    assert pinned(case) == ["%J/sub/in"]


def test_a_device_directory_is_pinned_as_one(case):
    p = case.declare("%X/d/in/x", "own")
    pinned(case, words_=["--dev-bind", str(case.ext), str(case.ext), "--bind", case.store(p), p])
    assert [x[0] for x in binds(case.pinned.rows)] == ["--dev-bind", "--dev-bind", "--dev-bind", "--bind"]


@pytest.mark.parametrize("mode", ["read-only", "copy", "copy-on-write"])
def test_a_source_that_the_role_has_read_write_is_pinned_and_what_is_above_it(case, mode):
    case.declare("%J/f", "own")
    case.declare("%H/w", mode, "%J/sub/in")
    assert pinned(case) == ["%J/sub", "%J/sub/in"]


def test_a_file_that_is_a_source_is_pinned_and_no_other_file(case):
    case.declare("%H/w", "read-only", "%J/sub/g")
    assert pinned(case) == ["%J/sub", "%J/sub/g"]
    g = case.path("%J/sub/g")
    assert ("--bind", g, g) in binds(case.pinned.rows)


def test_a_source_that_is_not_there_is_no_pin(case):
    case.declare("%H/w", "copy", "%J/sub/none")
    assert pinned(case) == []


def test_the_way_of_a_source_is_pinned_and_no_link_nor_what_lies_below_one(case):
    case.link("%J/sub/l", "%J/sub/in")
    case.declare("%H/w", "read-only", "%J/sub/l")
    assert pinned(case) == ["%J/sub", "%J/sub/in"]
    case.declared.clear()
    case.link("%J/k", "sub")
    p = case.declare("%J/k/in/x", "own")
    assert pinned(case, words_=["--bind", str(case.project), str(case.project), "--bind", case.store(p), case.path("%J/k/in/x")]) == ["%J/sub", "%J/sub/in"]  # the mount has gone where the link leads


def test_a_place_below_one_that_a_link_moved_is_pinned_where_it_is(case):
    """The mount above it has gone where the link leads, and it with that one."""
    case.link("%J/sub/k", "in")
    case.declare("%J/sub/k", "own")
    os.makedirs(case.store(case.path("%J/sub/k")) + "/x")
    case.declare("%J/sub/k/x/y", "own")
    assert pinned(case) == ["%J/sub", "%J/sub/in/x"]


@pytest.mark.parametrize("linked", [False, True])
def test_what_takes_the_place_of_a_link_that_is_covered_is_pinned(tmp_path, linked):
    """By the host as it is once the link is gone: a directory, on the way of a place below. In a home that is a link itself too."""
    (tmp_path / "disk").mkdir()
    (tmp_path / "t").mkdir()
    if linked:
        (tmp_path / "t/home").symlink_to(tmp_path / "disk")
    case = Case(tmp_path / "t")
    case.more = {"own": (str(case.state), str(case.session), os.path.realpath(case.state))}
    case.declare("%J/sub", "own")
    case.declare("%J/sub/l/x", "own")
    os.symlink("/usr", case.store(case.path("%J/sub")) + "/l")
    assert pinned(case) == ["%J/sub/l"] and case.pinned.made == [] and list(case.cover) == [os.path.realpath(case.store(case.path("%J/sub"))) + "/l"]


def test_a_pin_does_not_cover_a_place_below_one_that_a_link_moved(case):
    """A directory of the project, shown over a link, brings its own subdirectories to where the link leads; the role's own among them stays."""
    case.link("%J/sub/l", "%X/d")
    (case.project / "sub/k/m").mkdir(parents=True)
    case.declare("%J/sub/l", "read-write", "%J/sub")
    p = case.declare("%J/sub/l/k/m", "own")
    pinned(case)
    assert [x for x in binds(case.pinned.rows) if (case.path("%X/d/k/m") + "/").startswith(x[2] + "/")][-1] == ("--bind", case.store(p), case.path("%X/d/k/m"))


def test_a_line_below_a_link_in_a_project_that_is_a_layer_shows_where_the_link_leads(case):
    case.link("%J/n", "%X/e")
    (case.ext / "e/a").mkdir(parents=True)
    p, q = case.declare("%J/n/a", "copy"), case.declare("%J/n/a/b", "read-only", "%X/d")
    upper = str(case.state / "upper-of-the-project")
    os.makedirs(upper)
    j = str(case.project)
    pinned(case, words_=["--overlay-src", j, "--overlay", upper, upper + ".work", j, "--bind", case.store(p), p, "--ro-bind", case.path("%X/d"), q])
    assert binds(case.pinned.rows)[1:] == [("--bind", case.store(p), case.path("%X/e/a")), ("--ro-bind", case.path("%X/d"), case.path("%X/e/a/b"))] and case.pinned.made == []


def test_a_source_is_pinned_where_a_link_moved_its_mount(case):
    """And the directories above each link on its way."""
    case.link("%J/l", "%X/d")
    (case.project / "sub/in/deep").mkdir()
    case.declare("%J/l", "read-only", "%J/sub/in/deep")
    assert pinned(case) == ["%J/sub", "%J/sub/in", "%J/sub/in/deep"]


def test_what_is_above_each_link_on_a_sources_way_is_pinned(case):
    for d in "a", "b":
        (case.project / d).mkdir()
    case.link("%J/a/l", "%J/b/m")
    case.link("%J/b/m", "%X/d")
    case.declare("%H/w", "read-only", "%J/a/l")
    assert pinned(case) == ["%J/a", "%J/b"]


def test_no_link_is_pinned_nor_what_lies_below_one(tmp_path):
    """A home that lies elsewhere, by a link in a directory that the role has read-write."""
    (tmp_path / "disk").mkdir()
    (tmp_path / "t").mkdir()
    (tmp_path / "t/home").symlink_to(tmp_path / "disk")
    case = Case(tmp_path / "t")
    p = case.declare("%H/w/x", "own")
    assert pinned(case, words_=["--bind", str(case.top), str(case.top), "--bind", case.store(p), p]) == []


def test_in_a_layer_what_the_layer_alone_has_is_pinned(case):
    """What it lies over is not the role's to move there: a rename copies it."""
    case.declare("%J/sub", "copy-on-write")
    case.declare("%J/sub/in/x", "own")
    p = case.declare("%J/sub/own/x", "own")
    case.words()
    upper = str(case.state / "upper" / case.path("%J/sub").strip("/").replace("/", "_"))
    os.makedirs(upper + "/own")
    assert pinned(case) == ["%J/sub/own"] and ("--bind", upper + "/own", os.path.dirname(p)) in binds(case.pinned.rows)


def test_in_a_layer_a_directory_is_made_below_those_that_what_it_lies_over_has(case):
    """The role's own directory of it has none of them, until something is written there; what is there already is not made."""
    case.declare("%J/sub", "copy-on-write")
    os.makedirs(case.path("%J/sub/in/deep"))
    case.declare("%J/sub/in/deep/new/more/x", "own")
    case.words()
    upper = str(case.state / "upper" / case.path("%J/sub").strip("/").replace("/", "_"))
    assert pinned(case) == ["%J/sub/in/deep/new", "%J/sub/in/deep/new/more"]
    assert case.pinned.made == [Make(upper + x, 0o700) for x in ("/in", "/in/deep", "/in/deep/new", "/in/deep/new/more")]
    os.makedirs(upper + "/in/deep")
    assert pinned(case) and [m.directory for m in case.pinned.made] == [upper + "/in/deep/new", upper + "/in/deep/new/more"]


def test_under_a_home_that_is_a_link_the_pins_are_the_same(tmp_path):
    """By the names that the user has for them: what lies below the home, in the project and in the agent's directory, what is there, what is not yet, and what a line has as its source."""
    def of(top, linked):
        (top / "disk").mkdir(parents=True)
        (top / "t").mkdir()
        if linked:
            (top / "t/home").symlink_to(top / "disk")
        case = Case(top / "t")
        (case.home / ".agent/cache").mkdir(parents=True)
        (case.project / "from/here").mkdir(parents=True)
        case.declare("%J/sub/in/f", "read-only", "%X/f")
        case.declare("%J/no/such/x", "own")
        case.declare("%H/w", "read-only", "%J/from/here")
        case.declare("%H/.agent", "read-write")
        case.declare("%H/.agent/cache/log", "copy")
        case.declare("%H/.agent/new/log", "copy")
        return pinned(case), [(m.directory.replace(os.path.realpath(case.home), "%H").replace(str(case.home), "%H"), m.mode) for m in case.pinned.made], case.pinned.fixed

    plain = of(tmp_path / "a", False)
    assert of(tmp_path / "b", True) == plain
    assert sorted(plain[0]) == ["%H/.agent/cache", "%H/.agent/new", "%J/from", "%J/from/here", "%J/no", "%J/no/such", "%J/sub", "%J/sub/in"] and plain[1:] == ([("%H/.agent/new", 0o700), ("%H/proj/no", 0o700), ("%H/proj/no/such", 0o700)], True)


def test_a_directory_that_the_host_lacks_is_named_and_made_by_nobody_yet(case):
    case.declare("%J/n/o/x", "own")
    case.declare("%J/blank/x", "hide")
    case.declare("%H/w/y", "read-only", "%X/d")
    assert pinned(case) == ["%J/blank", "%J/n", "%J/n/o"]
    assert case.pinned.made == [Make(case.path("%J/blank"), 0o755), Make(case.path("%J/n"), 0o700), Make(case.path("%J/n/o"), 0o700)] and not (case.project / "n").exists()


# ---- what is fixed ----

def test_a_place_is_fixed_where_the_role_has_the_directory_above_it(case):
    case.declare("%H/w", "read-only", "%X/d")
    assert pinned(case) == [] and not case.pinned.fixed  # the home is a blank
    case.declare("%J/f", "own")
    assert pinned(case) == [] and case.pinned.fixed


# ---- P2, where a pin stands ----

def test_a_pin_stands_behind_its_mount_and_before_all_that_is_at_it_or_below(case):
    case.declare("%J/f", "own")
    case.declare("%H/w", "read-only", "%J/sub/in")
    x = case.declare("%J/sub/in/x", "own")
    pinned(case)
    places = [r.at.replace(str(case.project), "%J").replace(str(case.home), "%H") for r in case.pinned.rows if r.at]
    assert places == ["/usr", "%H", "%J", "%H/w", "%J/f", "%J/sub", "%J/sub/in", "%J/sub/in/x", "%H"], x
    symlink = ["--symlink", "in", case.path("%J/sub/new")]
    pinned(case, words_=[*case.words()[:-2], *symlink])
    at = [r.at for r in case.pinned.rows]
    assert at.index(case.path("%J/sub")) < at.index(symlink[2]) and len(at) == len(case.pinned.rows)


def test_the_pinned_are_named_as_they_stand(case):
    case.declare("%J/sub/in/x", "own")
    case.declare("%H/w/z", "read-only", "%J/f")
    (case.project / "a").mkdir()
    case.declare("%J/a/deep/er/x", "own")
    assert pinned(case) == ["%J/sub", "%J/sub/in", "%J/a", "%J/a/deep", "%J/a/deep/er", "%J/f"]


def test_a_pin_that_would_hide_a_mount_refuses_the_launch(case, monkeypatch):
    case.declare("%J/sub/in/x", "own")
    monkeypatch.setattr(pins, "put_in", lambda rows, new: [*rows, *new])
    with pytest.raises(Refused) as e:
        case.go()
    assert e.value.messages == ("pins: a pinned directory would hide a mount: this is a bug in agent-sandbox, and the launch is refused",)


# ---- P3, a file with two names ----

def test_a_read_only_file_with_another_name_that_is_written_is_said(case):
    os.link(case.project / "sub/g", case.ext / "h")
    p, q = case.declare("%J/sub/g", "read-only"), case.declare("%H/h", "read-write", "%X/h")
    case.declare("%H/i", "read-only", "%X/h")
    case.go()
    warned = list(pins.names_of_one(case.told.shown(case.pinned.rows)))
    assert warned == ["connect: warning: %s (read-only at %s) is another name (a hard link) of %s, which this launch shows read-write at %s: writing one changes the other" % (p, p, case.ext / "h", q)]
    case.declare("%J/sub/g", "read-only", "%X/f")  # two files, and each has one name here
    case.go()
    assert list(pins.names_of_one(case.told.shown(case.pinned.rows))) == []
    case.declare("%J/sub/g", "read-only")
    case.declare("%H/h", "read-only", "%X/h")
    case.go()
    assert list(pins.names_of_one(case.told.shown(case.pinned.rows))) == []


# ---- over trees and lists at random ----

def test_at_random_what_the_role_could_move_is_pinned_and_what_shows_is_the_same(tmp_path):
    moved = whole = 0
    for seed in range(1500):
        case = drawn(tmp_path, random.Random(seed))
        try:
            case.go()
        except Refused as e:
            assert "does not resolve" in e.messages[0] or UNSETTLED in e.messages[0]
            continue
        rows, final = [r for r in case.all if r.mount], [r for r in case.pinned.rows if r.mount]
        tree = {str(p) for top in (case.home, case.ext) for d, ds, fs in os.walk(top) for p in [d, *(d + "/" + x for x in ds + fs)] if "/.local" not in str(p)} | {r.at for r in rows}
        before, after = has(rows, tree), has(final, tree)
        # each path shows what it showed, may be written where it was, and each mount of the list still shows
        assert {p: x for p, x in before.items() if not os.path.islink(p)} == {p: x for p, x in after.items() if not os.path.islink(p)}, seed
        places = {r.at for r in final}
        sources = [s for p in case.declared.values() if p.mode != "own" and any(r.line == p.at for r in rows) and os.path.exists(s := os.path.realpath(p.source or p.at))]
        for r in rows:
            if [x for x in rows if x.at == r.at][-1] is not r or any(r.at.startswith(x.at + "/") for x in rows[rows.index(r) + 1:]):
                continue  # another shows there
            for d in above(r.at):
                if os.path.islink(before.get(d, ("", False))[0]):
                    break  # no link is pinned, nor what lies below one
                assert not (before.get(d, ("", False))[1] and os.path.isdir(before[d][0]) and d not in places), (seed, d)
            whole += 1
        for s in sources:  # wherever the role has a source by its own path, read-write from the host
            if before.get(s) == (s, True):
                assert s in places and not [d for d in above(s) if before.get(d) == (d, True) and d not in places], (seed, s)
        moved += len(case.pinned.pinned)
    assert moved > 500 and whole > 4000, (moved, whole)


def above(path):
    parts = path.split("/")
    return ["/".join(parts[:n]) for n in range(2, len(parts))]
