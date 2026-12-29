"""What a symbolic link on the way of a declared path makes of a launch's mounts (agent_sandbox/launch/links.py, #504, Stage 5a), by the clauses of its spec: L2, what is refused; L3, a source; L4, a place; L5, what has to be
approved; L6, what an approved link brings; and the reads. By hand; and over trees and lists drawn at random, beside what the kernel makes of each path."""

import collections
import errno
import os
import random
import shutil

import pytest

from agent_sandbox.core import Refused, links as core_links
from agent_sandbox.core.links import DIR, FILE
from agent_sandbox.core.mounts import How
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import pins, words
from agent_sandbox.launch.links import PLAIN, Account, Read, plain, put_in
from mounts_harness import Case, binds, has

MODES = ("read-only", "read-write", "copy", "seed-only", "copy-on-write", "own")


@pytest.fixture
def case(tmp_path):
    return Case(tmp_path)


def refused(case, says, **how):
    with pytest.raises(Refused) as e:
        case.go(**how)
    assert e.value.status == 1 and len(e.value.messages) == 1
    text = e.value.messages[0].replace(str(case.project), "%J").replace(str(case.home), "%H").replace(str(case.ext), "%X")
    assert text == says or says.endswith("...") and text.startswith(says[:-3]), text


def at(case, path):
    """What is mounted at PATH in the end, but for pins: (option, source, place)."""
    return [x for x in binds(case.all) if x[2] == case.path(path)]


# ---- L2, refused outright ----

UNSUPPORTED = " is reached through the symbolic link %s -> %s, and this location is not supported through a symbolic link. Refusing to launch. Replace the link with what it points to, or ask for the feature at https://github.com/pearu/agent-sandbox/issues"


@pytest.mark.parametrize("mode", MODES)
def test_l2_a_loop(case, mode):
    case.link("%J/l", "l")
    p = case.declare("%J/l", mode)
    if mode in ("own", "copy", "seed-only"):
        refused(case, "connect: %J/l: %J/l does not resolve (40 symbolic links: a loop?), so it cannot be bound. Refusing to launch")
    else:
        refused(case, "connect: %J/l: %J/l does not resolve...", words_=["--bind", str(case.project), str(case.project), "--bind", p, p])


def test_l2_a_channel_through_a_link_only_where_the_profile_says_so(case):
    case.link("%H/.a/c", "%X/d")
    p = case.declare("%H/.a/c", "read-only", channel="docs")
    case.declare("%H/.a", "read-write")
    case.more = {"channels": {p: "docs"}}
    refused(case, "connect: ~/.a/c (the docs channel)" + UNSUPPORTED % ("~/.a/c", "%X/d"))
    case.more = {"channels": {p: "docs"}, "through": frozenset({p})}
    assert [x.path for x in case.go().out] == [p]


def test_l2_a_channel_names_the_link_by_what_it_is(case):
    case.link("%H/.b", "%X/d")
    p, q = case.declare("%H/.b/in", "read-only", channel="docs"), case.declare("%H/.c", "read-only", "%H/.b", channel="far")
    case.more = {"channels": {p: "docs", q: "far"}, "sources": frozenset({case.path("%H/.b")})}
    w = ["--bind", str(case.home), str(case.home), "--ro-bind", str(case.ext / "d"), p]
    refused(case, "connect: ~/.b (the docs channel's source)" + UNSUPPORTED % ("~/.b", "%X/d"), words_=w)
    case.more["sources"] = frozenset()
    refused(case, "connect: ~/.b, on the way of ~/.b/in (the docs channel)" + UNSUPPORTED % ("~/.b", "%X/d"), words_=w)


def test_l2_a_hidden_path_and_the_projects_file(case):
    case.link("%J/h", "sub")
    case.declare("%J/h", "hide")
    refused(case, "connect: ~/proj/h (a hidden path)" + UNSUPPORTED % ("~/proj/h", "sub"))
    case.declared.clear()
    case.link("%J/.agent-sandbox", "f")
    case.declare("%J/.agent-sandbox", "read-only")
    refused(case, "connect: ~/proj/.agent-sandbox (the project's dot-file)" + UNSUPPORTED % ("~/proj/.agent-sandbox", "f"))


def test_l2_what_no_line_may_declare(case):
    case.link("%J/l", "%X/d")
    case.declare("%J/l", "read-only")
    case.faults[str(case.ext / "d")] = "no line may"
    refused(case, "no line may")
    case.declared.clear()
    case.declare("%J/l", "own")  # which gives nothing of it
    assert case.go().out == []


def test_l2_a_source_that_is_to_be_made_over_a_link(case):
    case.link("%J/l", "%X/no")
    p = case.declare("%J/l", "copy")
    refused(case, "connect: %J/l: its source ~/proj/l is missing, and its way goes through a symbolic link (%J/l -> %X/no); nothing is made through a link. Make the source on the host, or remove the link. Refusing to launch",
            reads=[Read(p, p, case.store(p), makes=True)])
    assert case.go(reads=[Read(p, p, case.store(p))]).reads == [str(case.ext / "no")]


# ---- L3, a source ----

@pytest.mark.parametrize("mode", ["read-only", "read-write", "copy-on-write"])
def test_l3_what_is_bound_is_where_the_declared_source_leads_whatever_the_list_has(case, mode):
    case.link("%X/l", "d")
    p = case.declare("%J/sub", mode, "%X/l")
    other = case.ext / "other"
    other.mkdir()
    case.go(words_=[str(other) if x == str(case.ext / "d") else x for x in case.words()])
    (_, source, place), = at(case, "%J/sub")
    assert (source, place) == (str(case.ext / "d"), p) and [x.source for x in (r.mount for r in case.all) if x and x.at == p] == [str(case.ext / "d")]


def test_l3_what_stands_in_for_a_source_is_left(case):
    """An empty file or directory of the session's, and a store: they are asb's own."""
    case.link("%X/l", "d")
    p, q = case.declare("%J/sub", "read-only", "%X/l"), case.declare("%J/f", "copy", "%X/f")
    empty = str(case.session / "empty")
    os.mkdir(empty)
    case.go(words_=["--bind", str(case.project), str(case.project), "--ro-bind", empty, p, "--bind", case.store(q, False), q])
    assert at(case, p) == [("--ro-bind", empty, p)] and at(case, q) == [("--bind", case.store(q), q)]
    assert [x.path for x in case.linked.out] == [p]  # what is read for it is asked about


@pytest.mark.parametrize("moved_", ["home/.local/state/asb", "home/.local", "home/.local/state/asb/stores"])
def test_l3_a_store_is_asbs_own_wherever_the_user_has_moved_it(case, moved_):
    """By a link, to another disk: what is bound is the store, and never the source that it is a copy of."""
    case.link("%J/l", "%X/d")
    p = case.declare("%J/l", "copy")
    store = case.store(p)
    at_ = case.top / moved_
    os.rename(at_, case.top / "disk")
    at_.symlink_to(case.top / "disk")
    case.more = {"own": (str(case.state), str(case.session), os.path.realpath(case.state), os.path.realpath(case.state / "stores"))}
    case.go()
    assert at(case, "%X/d") == [("--bind", store, str(case.ext / "d"))] and [x.path for x in case.linked.out] == [p]


# ---- L4, a place ----

def test_l4_the_mount_goes_where_the_link_leads_and_the_links_behind_the_first_are_made_again(case):
    case.link("%J/a", "%H/b")
    case.link("%H/b", "%X/c")
    case.link("%X/c", "d")
    case.declare("%J/a", "read-only")
    case.go()
    assert at(case, "%X/d") == [("--ro-bind", str(case.ext / "d"), str(case.ext / "d"))] and at(case, "%J/a") == []
    made = [r.words for r in case.all if r.words[0] == "--symlink"]
    assert made == [("--symlink", str(case.ext / "c"), str(case.home / "b")), ("--symlink", "d", str(case.ext / "c"))]
    assert [r.words[0] for r in case.all][-4:] == ["--symlink", "--remount-ro", "--ro-bind", "--symlink"]  # the link in the home before what makes that read-only
    moved = next(r.mount for r in case.all if r.at == str(case.ext / "d"))
    assert moved.brought and moved.how is How.READ_ONLY


def test_l4_a_link_that_the_role_sees_is_not_made_again(case):
    case.link("%J/a", "b")
    case.link("%J/b", "sub")
    case.declare("%J/a", "read-only")
    case.go()
    assert at(case, "%J/sub") and not [r for r in case.all if r.words[0] == "--symlink"] and case.linked.out == []
    assert not next(r.mount for r in case.all if r.at == case.path("%J/sub")).brought


def test_l4_the_first_link_is_where_the_mount_was_declared_and_is_not_made_at_its_own_place(case):
    """The role has the directory that it lies in from elsewhere."""
    case.link("%X/d/l", "%X/f")
    p = case.declare("%H/w/l", "read-only", "%X/f")
    case.go(words_=["--tmpfs", str(case.home), "--bind", str(case.ext / "d"), case.path("%H/w"), "--ro-bind", str(case.ext / "f"), p])
    assert at(case, "%X/f") and not [r for r in case.all if r.words[0] == "--symlink"] and case.linked.out == []


def test_l4_what_is_hidden_at_a_place_over_a_link_is_left_out_and_nowhere_else(case):
    case.link("%J/a", "sub")
    p, q = case.declare("%J/a", "own"), case.declare("%J/f", "own")
    w = ["--bind", str(case.project), str(case.project), *(x for y in (p, q) for x in ("--ro-bind", "/usr", y, "--bind", case.store(y), y))]
    case.go(words_=w)
    assert [x[2] for x in binds(case.linked.rows)] == [str(case.project), q, q, case.path("%J/sub")]


@pytest.mark.parametrize("to, stays", [("%X/no", True), ("%X/no/such", False)])
def test_l4_a_link_that_leads_to_nothing(case, to, stays):
    """In no directory, nothing of the host's can be mounted there; a store can."""
    case.link("%J/a", to)
    p = case.declare("%J/a", "read-write")
    w = ["--bind", str(case.project), str(case.project)]
    case.go(words_=[*w, "--bind", "/usr", p])
    assert [x[2] for x in binds(case.linked.rows)][1:] == ([case.path(to)] if stays else []) and case.linked.out == []
    case.declared.clear()
    case.declare("%J/a", "own")
    case.go(words_=[*w, "--bind", case.store(p), p])
    assert [x[2] for x in binds(case.linked.rows)][1:] == [case.path(to)]


@pytest.mark.parametrize("below, directory, what", [("", True, DIR), ("", False, FILE), ("/x", True, DIR), ("/x", False, DIR)])
def test_l4_a_link_in_a_store_is_covered_and_its_mount_stays(case, below, directory, what):
    case.declare("%J/sub", "own")
    store = case.store(case.path("%J/sub"))
    os.symlink(str(case.ext / "d"), store + "/l")
    p = case.declare("%J/sub/l" + below, "own")
    case.store(p, directory)
    case.go()
    assert case.cover == {store + "/l": what} and at(case, p) == [("--bind", case.store(p), p)] and case.linked.out == []


@pytest.mark.parametrize("below, what", [("", DIR), ("/x", DIR)])
def test_l4_a_link_in_a_layer_is_covered(case, below, what):
    case.declare("%J/sub", "copy-on-write")
    case.words()
    upper = str(case.state / "upper" / case.path("%J/sub").strip("/").replace("/", "_"))
    os.symlink("/usr", upper + "/in")
    p = case.declare("%J/sub/in" + below, "own")
    case.go()
    assert case.cover == {upper + "/in": what} and at(case, p)


def test_l4_the_accounts_copy_of_a_link_of_the_bases_is_the_bases(case):
    """It is followed and approved as that; any other link in the account's directory is asb's to cover."""
    base, account = case.home / ".a", case.state / "acct"
    account.mkdir()
    for d in base, account:
        (d / "l").symlink_to(case.ext / "d") if d.mkdir(exist_ok=True) is None else None
    (account / "m").symlink_to("/usr")
    p, q = case.declare("%H/.a/l", "read-only"), case.declare("%H/.a/m", "own")
    case.more = {"base": str(base), "account": Account(str(account), str(base), ("l",))}
    case.go(words_=["--tmpfs", str(case.home), "--bind", str(account), str(base), "--ro-bind", str(case.ext / "d"), p, "--bind", case.store(q), q])
    assert [x.path for x in case.linked.out] == [p] and at(case, "%X/d") and case.cover == {str(account / "m"): DIR}


def test_l4_a_mount_below_a_moved_place_goes_with_it(case):
    """As the kernel follows the same link; one that has a link of its own on its way, where that leads."""
    case.link("%J/l", "%X/d")
    case.link("%X/d/k", "%X/e")
    (case.ext / "e").mkdir()
    p, q, k, y = (case.declare("%J/l" + x, m) for x, m in (("", "read-write"), ("/in", "own"), ("/k", "copy"), ("/k/y", "own")))
    case.go()
    d, e = str(case.ext / "d"), str(case.ext / "e")
    assert [x for x in binds(case.all) if x[2].startswith(str(case.ext))] == [("--bind", d, d), ("--bind", case.store(q), d + "/in"), ("--bind", case.store(k), e), ("--bind", case.store(y), e + "/y")]
    assert not [x for x in binds(case.all) if x[2].startswith(p)]


def test_l4_a_place_below_a_store_that_a_link_moved_goes_with_the_store(case):
    """Nothing of the host's shows there, so no link of the host's is on its way."""
    case.link("%J/sub/l", "in")
    p, q = case.declare("%J/sub/l", "own"), case.declare("%J/sub/l/no/x", "own")
    case.go()
    assert at(case, "%J/sub/in") == [("--bind", case.store(p), case.path("%J/sub/in"))] and at(case, "%J/sub/in/no/x") == [("--bind", case.store(q), case.path("%J/sub/in/no/x"))]


# ---- where such a mount stands ----

DEEP = "%J/a/b/c/d/l"  # deeper than any line at what it leads to, or below


def approved(case, link, mode="read-write"):
    """The record of a user who approved LINK."""
    to = core_links.followed(link, core_links.text_of)
    return [core_links.Link(link, to[0], to[1], core_links.kind(to[1]), mode).line]


def shown(case, *paths):
    """What shows at each of PATHS in the end: (option, source)."""
    return [next((x[:2] for x in reversed(binds(case.all)) if (case.path(p) + "/").startswith(x[2].rstrip("/") + "/")), None) for p in paths]


def by_a_line(case, at_, mode):
    """What a line for the path AT_ shows there."""
    p = case.path(at_)
    return {"read-only": ("--ro-bind", p), "read-write": ("--bind", p), "hide": ("--tmpfs", ""), "copy-on-write": ("--overlay", p)}.get(mode, ("--bind", case.store(p)))


@pytest.mark.parametrize("how", ["found", "higher", "deeper"])
@pytest.mark.parametrize("line", [*MODES, "hide"])
@pytest.mark.parametrize("where", ["%X/d", "%X/d/in"])
def test_a_line_governs_its_own_place_and_what_is_below_it_whatever_a_link_leads_to(case, where, line, how):
    """Where a mount stands that no link brought, there is none for the link, and nothing to ask; below it, that mount shows still."""
    link = case.link(DEEP if how == "deeper" else "%J/l", "%X/d")
    case.declare(where, line)
    if how != "found":
        case.declare(link, "read-write")
    out = case.go(approved(case, link)).out
    assert shown(case, where) == [by_a_line(case, where, line)]
    if where == "%X/d":
        assert out == [] and len(at(case, "%X/d")) == 1
    else:
        assert shown(case, "%X/d") == [("--bind", str(case.ext / "d"))] and [x.path for x in out] == [link] * (how != "found")


def test_a_place_through_an_approved_link_keeps_its_own(case):
    """One line alone: its mount goes below what the link brings, and shows there."""
    link = case.link("%J/n", "%X/d")
    p = case.declare("%J/n/in", "copy")
    case.go(approved(case, link))
    assert shown(case, "%X/d", "%X/d/in") == [("--bind", str(case.ext / "d")), ("--bind", case.store(p))]


def test_nothing_is_read_for_a_mount_that_is_left_out(case):
    case.link("%J/l", "%X/d")
    p, q = case.declare("%J/l", "copy"), case.declare("%X/d", "own")
    reads = [Read(p, p, case.store(p))]
    assert case.go(reads=reads).reads == [None] and case.linked.out == []
    del case.declared[q]
    assert case.go(reads=reads).reads == [q] and [x.path for x in case.linked.out] == [p]


def test_of_two_that_links_bring_to_one_place_the_later_shows_and_a_deeper_one_shows_too(case):
    for name, to, mode in ("a", "%X/d/in", "own"), ("b", "%X/d", "own"), ("c", "%X/d", "read-write"):
        case.link("%J/" + name, to)
        case.declare("%J/" + name, mode)
    case.go()
    a, b, d = case.store(case.path("%J/a")), case.store(case.path("%J/b")), str(case.ext / "d")
    assert [(x, y) for _, x, y in binds(case.all) if y.startswith(str(case.ext))] == [(b, d), (d, d), (a, d + "/in")]


def test_one_stands_behind_the_mount_in_which_its_place_lies():
    """The last that holds it: what an earlier one had there is hidden by that."""
    rows = words.rows(["--tmpfs", "/", "--tmpfs", "/a/b/c", "--tmpfs", "/a", "--dir", "/a/b/d"], Ways())
    new, = words.rows(["--tmpfs", "/a/b"], Ways())
    assert [r.at for r in put_in(rows, [new])] == ["/", "/a/b/c", "/a", "/a/b", "/a/b/d"]


def test_a_link_that_is_made_again_stands_behind_what_is_below_it():
    """bwrap refuses it there, and would follow it for a mount behind it."""
    rows = words.rows(["--tmpfs", "/", "--dir", "/a/b", "--remount-ro", "/"], Ways())
    assert [r.words[0] for r in put_in(rows, [words.linked("elsewhere", "/a")])] == ["--tmpfs", "--dir", "--symlink", "--remount-ro"]


def test_one_stands_before_what_makes_the_mount_that_it_lies_in_read_only(case):
    case.link("%J/l", "%H/w")
    (case.home / "w").mkdir()
    case.declare("%J/l", "read-only")
    case.declare("%H/v", "own")
    case.go()
    assert [r.words[r.option] for r in case.all if r.at in (str(case.home), case.path("%H/w"), case.path("%H/v"))] == ["--tmpfs", "--bind", "--ro-bind", "--remount-ro"]


# ---- a link that the role left ----

def left(case, at_, name, to):
    """A link of NAME that the role has made in its own directory for the place AT_: in the store there, or over what a layer lies over."""
    at_ = case.path(at_)
    where = str(case.state / "upper" / at_.strip("/").replace("/", "_")) if case.declared[at_].mode == "copy-on-write" else case.store(at_)
    os.makedirs(os.path.dirname(where + "/" + name), exist_ok=True)
    os.symlink(case.path(to), where + "/" + name)
    return where + "/" + name


@pytest.mark.parametrize("line", ["%H/w", "%H/w/x/y/z"])
@pytest.mark.parametrize("deep", ["%J/l", "%J/m/n/o/p/q/l"])
@pytest.mark.parametrize("outer", ["copy-on-write", "own", "copy"])
@pytest.mark.parametrize("mode", ["own", "copy", "read-only"])
def test_a_link_that_a_role_left_where_the_users_link_leads_is_covered(case, mode, outer, deep, line):
    """In a session before the line was there. Its mount stays in the role's own directory, and another line's place has what that gives it."""
    (case.project / "d/c/e").mkdir(parents=True)
    (case.home / line[3:]).mkdir(parents=True)
    case.declare("%J/d", outer)
    case.link(deep, "%J/d/c/e")
    p, q = case.declare(deep, mode), case.declare(line, "read-only")
    case.words()
    link = left(case, "%J/d", "c", os.path.dirname(line))
    case.go()
    assert case.cover == {link: DIR} and at(case, "%J/d/c/e") != [] and at(case, p) == [] and at(case, q) == [("--ro-bind", q, q)]


@pytest.mark.parametrize("name, directory, what", [("c", True, DIR), ("c", False, DIR), ("c/e", True, DIR), ("c/e", False, FILE)])
def test_a_cover_is_of_the_kind_that_the_mount_needs(case, name, directory, what):
    (case.project / "d/c").mkdir(parents=True)
    (case.project / "d/c/e").mkdir() if directory else (case.project / "d/c/e").write_text("x")
    case.declare("%J/d", "copy-on-write")
    case.link("%J/l", "%J/d/c/e")
    case.declare("%J/l", "copy")
    case.words()
    link = left(case, "%J/d", name, "/usr")
    case.go()
    assert case.cover == {link: what}


@pytest.mark.parametrize("mode", ["own", "copy", "read-only", "hide"])
@pytest.mark.parametrize("to", ["l", "none", "%X/d", "%S/x"])
@pytest.mark.parametrize("below", ["", "/x"])
def test_a_role_stops_no_launch_by_a_link_that_it_leaves(case, mode, to, below):
    """To itself, to nothing, to anything; and where no link may be on a place's way."""
    case.declare("%J/sub", "own")
    link = left(case, "%J/sub", "l", "%J" + to if to == "none" else to)
    p = case.declare("%J/sub/l" + below, mode, "%X/d" if mode == "read-only" else "")
    case.go()
    assert case.cover == {link: DIR} and len(at(case, p)) == 1


def test_a_link_that_a_role_left_below_a_place_that_moved_is_covered(case):
    case.link("%J/l", "sub")
    case.declare("%J/l", "own")
    p = case.declare("%J/l/k/x", "own")
    link = left(case, "%J/l", "k", "/usr")
    case.go()
    assert case.cover == {link: DIR} and at(case, "%J/sub/k/x") == [("--bind", case.store(p), case.path("%J/sub/k/x"))]


def test_in_a_layer_the_roles_own_link_goes_before_one_of_what_it_lies_over(case):
    """That shows over it, so there is no other on the way once it is covered."""
    case.link("%J/a", "%H/e")
    case.link("%H/e/q", "%X/d")
    case.declare("%J/a", "copy-on-write")
    case.declare("%H/e/q/z", "own")
    case.words()
    link = left(case, "%J/a", "q", "/usr")
    case.go()
    assert case.cover == {link: DIR}


def test_in_a_layer_a_link_behind_the_roles_own_refuses_as_it_does_without_that(case):
    """What takes the place of the role's own is a directory, and what the layer lies over shows in it."""
    case.link("%J/a", "%H/e")
    case.link("%H/e/c/q", "%X/d")
    case.declare("%J/a", "copy-on-write")
    case.declare("%H/e/c/q/z", "own")
    case.words()
    refused(case, lands_through("~/e/c/q/z", "~/e/c/q", "%X/d"))
    left(case, "%J/a", "c", "/usr")
    refused(case, lands_through("~/e/c/q/z", "~/e/c/q", "%X/d"))


def test_a_link_that_a_role_left_on_the_way_of_a_mount_of_asbs_own_is_covered(case):
    case.declare("%J/sub", "own")
    link, f = left(case, "%J/sub", "k", "/usr"), case.path("%J/sub/k/f")
    case.go(words_=[*case.words()[:-2], "--ro-bind", str(case.ext / "f"), f])
    assert case.cover == {link: DIR} and at(case, f) == [("--ro-bind", str(case.ext / "f"), f)]


# ---- a link that another link's mount brings ----

def lands_through(place, link, to):
    return "connect: " + place + UNSUPPORTED % (link, to)


@pytest.mark.parametrize("below", ["", "/x"])
def test_a_place_with_a_link_on_its_way_that_an_approved_link_brings_is_refused(case, below):
    """Until then nothing of the host's shows above the place, so there is no such link, and the list has the mount at its own path."""
    link, inner = case.link("%J/n", "%H/e"), case.link("%H/e/l", "%X/d")
    p = case.declare("%H/e/l" + below, "own")
    assert case.go().out == [] and at(case, p) == [("--bind", case.store(p), p)]
    refused(case, lands_through("~/e/l" + below, "~/e/l", "%X/d"), approved=approved(case, link))
    os.unlink(inner)
    case.go(approved(case, link))
    assert at(case, p) == [("--bind", case.store(p), p)]


def test_a_place_with_a_link_on_its_way_that_a_declared_link_brings_is_refused(case):
    case.link("%J/a", "%H/e")
    case.link("%H/e/q", "%X/d")
    case.declare("%J/a", "read-write")
    case.declare("%H/e/q", "own")
    refused(case, lands_through("~/e/q", "~/e/q", "%X/d"))


def test_a_place_below_a_link_that_is_made_again_is_refused(case):
    """One line has a chain over ~/m, and another a place below ~/m."""
    case.link("%J/a", "%H/m")
    case.link("%H/m", "%X/d")
    case.declare("%J/a/p", "own")
    case.go()
    case.declare("%H/m/z", "own")
    refused(case, lands_through("~/m/z", "~/m", "%X/d"))


def test_a_link_that_a_role_left_at_one_that_is_made_again_changes_no_refusal(case):
    case.link("%J/sub/c", "%H/e")
    case.link("%J/m", "%J/sub/c/q")
    for p, mode in ("%J/sub", "own"), ("%J/sub/c", "read-only"), ("%J/m", "own"):
        case.declare(p, mode)
    (case.home / "e/q").mkdir(parents=True)
    case.words()
    refused(case, lands_through("~/proj/sub/c", "~/proj/sub/c", "%H/e"))
    left(case, "%J/sub", "c", "/usr")
    refused(case, lands_through("~/proj/sub/c", "~/proj/sub/c", "%H/e"))


@pytest.mark.parametrize("name", ["q", "q/w"])
def test_what_an_approved_link_brings_goes_through_no_link_either(case, name):
    """Of another line's source. In a store the role's own is covered."""
    (case.home / "e/q/w").mkdir(parents=True)
    link = case.link("%J/l", "%H/e/q/w")
    case.declare("%H/e", "read-write", "%X/d")
    case.link("%X/d/" + name, "%H/cfg")
    refused(case, lands_through("~/e/q/w", "%X/d/" + name, "%H/cfg"), approved=approved(case, link))
    case.declare("%H/e", "own")
    kept = left(case, "%H/e", name, "%H/cfg")
    case.go(approved(case, link))
    assert case.cover == {kept: DIR} and at(case, "%H/e/q/w") == [("--bind", case.path("%H/e/q/w"), case.path("%H/e/q/w"))]


def test_a_link_that_is_covered_or_places_the_home_is_on_no_places_way(tmp_path):
    (tmp_path / "disk").mkdir()
    (tmp_path / "t").mkdir()
    (tmp_path / "t/home").symlink_to(tmp_path / "disk")
    case = Case(tmp_path / "t")
    case.more = {"own": (str(case.state), str(case.session), os.path.realpath(case.state))}
    case.declare("%J/sub", "own")
    os.symlink(str(case.ext / "d"), case.store(case.path("%J/sub")) + "/l")
    p = case.declare("%J/sub/l/x", "own")
    case.go()
    assert at(case, p) == [("--bind", case.store(p), p)]


def test_a_mount_of_the_sandboxs_own_is_none_of_this(case):
    """The system's have their places by themselves, as bwrap has it: a link of the host's there is no line's."""
    case.link("%X/etc", "d")
    etc = case.path("%X/etc")
    words_ = ["--ro-bind", str(case.ext), str(case.ext), "--ro-bind", str(case.ext / "f"), etc]
    case.go(words_=words_)
    assert at(case, etc) == [("--ro-bind", str(case.ext / "f"), etc)]


# ---- L5, what has to be approved ----

@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("to, new", [("%X/d", True), ("%X/f", True), ("%X/no", False), ("%J/sub", False), ("%J/f", False), ("%S/x", True), ("%H", False), ("/usr", False), ("/usr/bin", "read-write")])
def test_l5_a_link_asks_where_it_gives_what_the_role_has_not(case, mode, to, new):
    """NEW: does it, in every mode, in that one alone, or in none? What is mounted at the home and at /usr stands there, whatever leads to them."""
    (case.state / "x").mkdir()
    case.link("%J/l", to)
    p = case.declare("%J/l", mode)
    case.go()
    assert [(x.path, x.target, x.mode) for x in case.linked.out] == ([(p, case.path(to), mode)] if new in (True, mode) and mode != "own" else [])


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("top", ["", "read-only", "read-write", "own"])
def test_l5_a_link_asks_unless_the_role_has_it_in_a_mode_that_is_enough(case, mode, top):
    """By a line TOP for a place above, "" for none. After a yes the mount shows there in its own mode."""
    p = case.link("%J/l", "%X/d")
    case.declare(p, mode)
    if top:
        case.declare("%X", top)
    case.go()
    enough = mode == "own" or top == "read-write" or top == "read-only" and mode != "read-write"
    assert [(x.path, x.target, x.mode) for x in case.linked.out] == ([] if enough else [(p, case.path("%X/d"), mode)])
    r, = [x for x in case.all if x.mount and x.at == case.path("%X/d")]
    assert r.words[r.option] == {"read-only": "--ro-bind", "copy-on-write": "--overlay"}.get(mode, "--bind")
    assert r.mount.brought is (mode not in PLAIN or not enough)


@pytest.mark.parametrize("to", ["%J/sub", "%X/d"])
def test_l5_a_link_to_what_a_project_shows_read_only_asks_to_write_there(case, to):
    p = case.link("%J/l", to)
    case.declare(p, "read-write")
    assert [x.path for x in case.go(words_=case.words("--ro-bind")).out] == [p]
    case.declare(p, "read-only")
    assert [x.path for x in case.go(words_=case.words("--ro-bind")).out] == ([p] if to == "%X/d" else [])


@pytest.mark.parametrize("mode", MODES[:-1])
@pytest.mark.parametrize("top", ["read-only", "read-write"])
@pytest.mark.parametrize("below", ["", *MODES, "hide"])
@pytest.mark.parametrize("target, inner", [("%X/d", "%X/d/in"), ("%J", "%J/sub")])
def test_l5_a_source_over_a_link_asks_too_where_a_line_below_keeps_something_back(case, mode, top, below, target, inner):
    """All of the target shows at another place, where no line below the target governs. The project is a target as any other."""
    (case.home / "x").mkdir()
    case.link("%H/l", target)
    p = case.declare("%H/x", mode, "%H/l")
    if target != "%J":
        case.declare(target, top)
    if below:
        case.declare(inner, below)
    case.go(words_=case.words("--ro-bind" if (target, top) == ("%J", "read-only") else "--bind"))
    writes = mode == "read-write"
    enough = (top == "read-write" or not writes) and (below in ("", "read-write") or below == "read-only" and not writes)
    assert [(x.path, x.target, x.mode) for x in case.linked.out] == ([] if enough else [(p, case.path(target), mode)])


@pytest.mark.parametrize("below", [*MODES, "hide"])
def test_l5_a_place_over_a_link_asks_nothing_for_a_line_below_which_governs_there_still(case, below):
    case.link(DEEP, "%X/d")
    for at_, mode in ("%X", "read-write"), ("%X/d/in", below), (DEEP, "read-write"):
        case.declare(at_, mode)
    assert case.go().out == [] and shown(case, "%X/d", "%X/d/in") == [("--bind", str(case.ext / "d")), by_a_line(case, "%X/d/in", below)]


def test_l5_what_another_link_keeps_back_below_is_kept_back_too(case):
    """By the list as the links leave it, and not as it was."""
    (case.home / "x").mkdir()
    case.link("%H/l", "%X/d")
    case.link("%J/k", "%X/d/in")
    case.declare("%X/d", "read-only")
    p = case.declare("%H/x", "read-only", "%H/l")
    assert case.go().out == []
    case.declare("%J/k", "own")
    assert [x.path for x in case.go().out] == [p]


@pytest.mark.parametrize("mode", ["read-only", "read-write"])
def test_l5_no_link_vouches_for_another(case, mode):
    """Two that lead to one place, which the role has by neither line: both ask."""
    ps = []
    for name in "ab":
        case.link("%J/" + name, "%X/d")
        ps.append(case.declare("%J/" + name, mode))
    assert [x.path for x in case.go().out] == ps


@pytest.mark.parametrize("mode, asks", [("read-write", False), ("read-only", True)])
def test_l5_a_line_that_names_the_target_gives_it_wherever_its_own_place_leads(case, mode, asks):
    """./l is a link, and its line says what it leads to: that is the user's word, and no link's. A path below, by way of the link, is of what the line gives, in a mode that is enough."""
    case.link("%J/l", "%X/d")
    case.declare("%J/l", mode, "%X/d")
    p = case.declare("%J/l/in", "read-write")
    assert [x.path for x in case.go().out] == [p] * asks
    assert not next(r.mount for r in case.all if r.at == case.path("%X/d")).brought


def test_l5_what_another_link_puts_at_the_target_itself_counts(case):
    """A line for a place above gives it, but another link's store stands there: this link's mount would show the host's own again."""
    for name, mode in ("k", "own"), ("l", "read-write"):
        case.link("%J/" + name, "%X/d")
        case.declare("%J/" + name, mode)
    case.declare("%X", "read-write")
    assert [x.path for x in case.go().out] == [case.path("%J/l")]


def test_l5_what_another_link_puts_above_the_target_counts(case):
    (case.project / "d/a").mkdir(parents=True)
    case.link("%J/c/d", "../d")
    case.declare("%J/c/d", "own")
    case.link("%J/k", "d/a")
    p = case.declare("%J/x", "read-write", "%J/k")
    assert [x.path for x in case.go().out] == [p]


def test_l5_a_line_that_has_the_very_source_asks_of_the_source_alone(case):
    case.link("%J/l", "%X/d")
    p = case.declare("%J/l", "read-only", "%X/d")
    assert case.go().out == [] and at(case, "%X/d")
    case.declared.clear()
    case.link("%X/m", "d")
    case.declare("%J/l", "read-only", "%X/m")
    assert [(x.path, x.way[0].link) for x in case.go().out] == [(p, str(case.ext / "m"))]


def test_l5_a_path_below_one_that_is_a_link_asks_by_itself(case):
    """With its own mode, and by the whole of its way: the gate says whether the other's approval grants it."""
    case.link("%J/l", "%X/d")
    case.link("%X/d/m", "in")
    p, q, r = case.declare("%J/l", "read-only"), case.declare("%J/l/in", "read-write"), case.declare("%J/l/m", "copy")
    case.go()
    assert {(x.path, x.target, x.mode, len(x.way)) for x in case.linked.out} == {(p, case.path("%X/d"), "read-only", 1), (q, case.path("%X/d/in"), "read-write", 1), (r, case.path("%X/d/in"), "copy", 2)}


@pytest.mark.parametrize("name, link", [("a\tb", "l"), ("a\nb", "l"), ("a ; b", "l"), ("d", "l -> x")])
def test_l5_a_link_that_cannot_be_on_record_asks_as_any_other(case, name, link):
    """An approved parent may cover it; where none does, the gate says that it cannot be approved."""
    (case.ext / name).mkdir(exist_ok=True)
    case.link("%J/" + link, str(case.ext / name))
    p = case.declare("%J/" + link, "read-only")
    assert [(x.path, x.recordable) for x in case.go().out] == [(p, False)]


def test_l5_a_source_that_leads_back_to_the_place_asks_nothing(case):
    case.link("%X/back", "%H/w")
    (case.home / "w").mkdir()
    case.declare("%H/w", "read-only", "%X/back")
    w = ["--bind", str(case.top), str(case.top), "--tmpfs", case.path("%H/w"), "--ro-bind", case.path("%H/w"), case.path("%H/w")]
    assert case.go(words_=w).out == []


def test_l5_a_home_that_is_a_link_is_on_no_way(tmp_path):
    (tmp_path / "disk").mkdir()
    (tmp_path / "t").mkdir()
    (tmp_path / "t/home").symlink_to(tmp_path / "disk")
    case = Case(tmp_path / "t")
    case.link("%J/l", "%X/d")
    p, q = case.declare("%J/l", "read-only"), case.declare("%J/sub", "read-only")
    case.go()
    assert [x.path for x in case.linked.out] == [p] and [s.link for s in case.linked.out[0].way] == [str(tmp_path / "disk/proj/l")]
    assert at(case, "%J/sub") == [("--ro-bind", str(tmp_path / "disk/proj/sub"), q)] and at(case, "%X/d")


# ---- L6, what an approved link brings ----

@pytest.fixture
def found(case):
    """A link in the project, which no line declares, and its line on record."""
    p = case.link("%J/l", "%X/d")
    case.lines = ["\t".join((p, "%s -> %s" % (p, case.ext / "d"), str(case.ext / "d"), "dir", "read-write"))]
    return case


@pytest.mark.parametrize("project, word, option", [("--bind", "read-write", "--bind"), ("--ro-bind", "read-only", "--ro-bind")])
def test_l6_its_target_is_bound_in_the_mode_of_the_directory(found, project, word, option):
    d = str(found.ext / "d")
    found.go([x.replace("read-write", word) for x in found.lines], words_=found.words(project))
    assert at(found, d) == [(option, d, d)] and next(r.mount for r in found.all if r.at == d).brought
    found.go([x.replace("read-write", "read-only" if word == "read-write" else "read-write") for x in found.lines], words_=found.words(project))
    assert at(found, d) == []


def test_l6_not_where_the_link_reads_otherwise(found):
    os.unlink(found.project / "l")
    for to in "%X/d/in", "%X/f", None:
        if to:
            found.link("%J/l", to)
        found.go(found.lines)
        assert [x[2] for x in binds(found.all) if x[2].startswith(str(found.ext))] == []
        if to:
            os.unlink(found.project / "l")


def test_l6_not_what_no_line_may_declare_whatever_the_record_has(found):
    found.faults[str(found.ext)] = "no line may"
    assert found.go(found.lines).out == [] and at(found, "%X/d") == []


def test_l6_not_what_the_role_has_already_nor_a_declared_place(found):
    found.declare("%X/d", "read-only")
    found.go(found.lines)
    assert at(found, "%X/d") == [("--ro-bind", str(found.ext / "d"), str(found.ext / "d"))]
    found.declared.clear()
    found.declare("%J/l", "own")
    found.go(found.lines)
    assert at(found, "%X/d") == [("--bind", found.store(found.path("%J/l")), str(found.ext / "d"))]


@pytest.mark.parametrize("above_", ["read-only", "read-write"])
def test_l6_not_what_shows_by_a_line_above_in_whatever_mode(found, above_):
    found.declare("%X", above_)
    found.go(found.lines)
    assert at(found, "%X/d") == []


def test_l6_not_where_the_role_has_not_the_hosts_path_at_the_links_own(case):
    """An account's directory in the place of the base's: a link of the base's is there only where it was made again."""
    base, account = case.home / ".a", case.state / "acct"
    account.mkdir()
    link, d = case.link("%H/.a/m", "%X/d"), str(case.ext / "d")
    w = ["--tmpfs", str(case.home), "--bind", str(account), str(base)]
    case.more = {"base": str(base), "account": Account(str(account), str(base))}
    case.go(approved(case, link), words_=w)
    assert at(case, d) == []
    case.more = {"base": str(base), "account": Account(str(account), str(base), ("m",))}
    case.go(approved(case, link), words_=w)
    assert at(case, d) == [("--bind", d, d)]


def test_l6_not_in_a_directory_that_is_not_the_hosts_own_there(found):
    d, other = str(found.ext / "d"), str(found.top / "other")
    os.mkdir(other)
    for w in (["--bind", other, str(found.project)], ["--tmpfs", str(found.project)], ["--overlay-src", str(found.project), "--overlay", "/u", "/w", str(found.project)]):
        found.go(found.lines, words_=w)
        assert at(found, d) == []


def test_l6_each_link_behind_the_first_is_made_again_and_one_target_is_bound_once(case):
    a, b = case.link("%J/a", "%H/b"), case.link("%H/b", "%X/d")
    c, d = case.link("%J/c", "%X/d"), str(case.ext / "d")
    lines = ["\t".join((a, "%s -> %s ; %s -> %s" % (a, b, b, d), d, "dir", "read-write")), "\t".join((c, "%s -> %s" % (c, d), d, "dir", "read-write"))]
    case.go(lines)
    assert at(case, d) == [("--bind", d, d)] and [r.words for r in case.all if r.words[0] == "--symlink"] == [("--symlink", d, b)]


def test_l6_a_link_of_the_bases_behind_another_is_not_made_again_for_an_account(case):
    """The account's directory has its copy; bubblewrap before 0.9.0 ends at a link that stands there already."""
    base, account = case.home / ".a", case.state / "acct"
    account.mkdir()
    link, d = case.link("%H/.a/l", "m"), str(case.ext / "d")
    case.link("%H/.a/m", "%X/d")
    for x, to in ("l", "m"), ("m", d):
        (account / x).symlink_to(to)
    case.more = {"base": str(base), "account": Account(str(account), str(base), ("l", "m"))}
    case.go(approved(case, link), words_=["--tmpfs", str(case.home), "--bind", str(account), str(base)])
    assert at(case, d) == [("--bind", d, d)] and [r.words for r in case.all if r.words[0] == "--symlink"] == []


def test_l6_the_home_that_is_a_link_is_not_made_again(tmp_path):
    """It is on the way of a chain that goes by it as the user writes it, and stands there already."""
    (tmp_path / "disk").mkdir()
    (tmp_path / "t").mkdir()
    (tmp_path / "t/home").symlink_to(tmp_path / "disk")
    case = Case(tmp_path / "t")
    link, d = case.link("%J/l", "%H/m"), str(case.ext / "d")
    case.link("%H/m", d)
    p = case.declare("%H/w", "own")
    case.go(approved(case, link))
    assert [r.words for r in case.all if r.words[0] == "--symlink"] == [("--symlink", d, case.path("%H/m"))] and at(case, d) == [("--bind", d, d)] and at(case, p)


def test_l6_in_a_home_that_is_a_link_a_target_is_brought_where_the_role_has_the_home(tmp_path):
    """There the link leads; and where a line's own mount stands there, there is nothing for the link."""
    (tmp_path / "disk/e").mkdir(parents=True)
    (tmp_path / "t").mkdir()
    (tmp_path / "t/home").symlink_to(tmp_path / "disk")
    case = Case(tmp_path / "t")
    link, e = case.link("%J/l", "%H/e"), case.path("%H/e")
    case.go(approved(case, link))
    assert at(case, e) == [("--bind", str(tmp_path / "disk/e"), e)]
    case.declare("%H/e", "own")
    case.go(approved(case, link))
    assert at(case, e) == [("--bind", case.store(e), e)] and at(case, str(tmp_path / "disk/e")) == []
    inner = case.link("%J/m", "%H/w/in")
    (tmp_path / "disk/w/in").mkdir(parents=True)
    case.declare("%H/w", "read-write")
    case.go(approved(case, inner))
    assert at(case, "%H/w/in") == []  # the role has it by the line above


@pytest.mark.parametrize("line", ["", "x", "\t\t\t\t", "relative\tx -> y\tz\tdir\tread-only", "/\tx\ty\tdir\tread-write", " ; \t ; \t\t\t"])
def test_l6_a_record_of_any_text_brings_nothing_and_ends(case, line):
    case.go([line, "%s/l\t%s" % (case.project, " ; " * 50)])
    assert case.all == case.linked.rows


def test_which_directories_are_bound_plainly(case):
    """The project, the agent's state, an account's in its place with each entry of the base's, and a path declared `read-only` or `read-write` at its own place; by the mode of the line."""
    base, account = case.home / ".a", case.state / "acct"
    for d in base / "e", account, case.home / "w", case.home / "v":
        d.mkdir(parents=True)
    ro, own, moved_ = case.declare("%H/w", "read-only"), case.declare("%J/sub", "own"), case.declare("%H/v", "read-write", "%X/d")
    case.more = {"base": str(base), "account": Account(str(account), str(base))}
    binds_ = [("--ro-bind", "/usr", "/usr"), ("--bind", case.project, case.project), ("--bind", account, base), ("--ro-bind", base / "e", base / "e"), ("--ro-bind", ro, ro), ("--bind", case.store(own), own),
              ("--bind", case.ext / "d", moved_), ("--bind", case.project / "f", case.project / "f")]
    case.go(words_=[str(x) for b in binds_ for x in b])
    v = case.told.shown(case.rows)
    assert [plain(v, m, case.told) for m in v.mounts] == ["", "read-write", "read-write", "read-only", "read-only", "", "", ""]
    case.more = {"base": str(base)}
    assert [plain(v, m, case.told) for m in v.mounts] == ["", "read-write", "", "", "read-only", "", "", ""]


# ---- the reads ----

def test_a_read_runs_where_its_store_shows_and_from_where_its_way_led(case):
    case.link("%X/l", "d")
    p, q = case.declare("%J/sub", "copy", "%X/l"), case.declare("%J/f", "copy")
    reads = [Read(p, case.path("%X/l"), case.store(p)), Read(q, q, case.store(q, False)), Read(q, q, case.store(q + "2", False)), Read(case.path("%J/no"), q, case.store(q))]
    assert case.go(reads=reads).reads == [str(case.ext / "d"), q, None, None]


# ---- over trees and lists at random ----

DIRS = ("%J/a", "%J/a/b", "%H/w", "%H/w/v", "%X/d", "%X/d/in", "%X/e")
LINKS = ("%J/k", "%J/a/l", "%H/m", "%H/w/n", "%X/o")
ELSE = ("", "", "/in", "/b", "/no")


def drawn(top, draw, places=DIRS[:4], **how):
    """A host with links, and lines for some of its PLACES and links, in a directory of TOP's that has nothing of the last one."""
    shutil.rmtree(top / "host", ignore_errors=True)
    case = Case(top / "host", **how)
    for d in DIRS:
        os.makedirs(case.path(d), exist_ok=True)
    for x in draw.sample(LINKS, draw.randrange(1, 5)):
        to = draw.choice([*DIRS, *LINKS, "%X/f", "%J/f", "%X/none/such"])
        case.link(x, to if draw.random() < 0.7 else os.path.relpath(case.path(to), os.path.dirname(case.path(x))))
    for x in draw.sample([*places, *LINKS, *LINKS], draw.randrange(1, 5)):
        at_ = x + draw.choice(ELSE if x in LINKS else ("",))
        case.declare(at_, draw.choice(MODES), draw.choice(["", "", "%X/d", "%X/f", "%X/o", "%H/m/in"]))
    return case


def counting(read, real=os.readlink):
    """readlink, each path that it is asked of counted in READ."""
    def one(path, **how):
        read[path] += 1
        return real(path, **how)
    return one


UNSETTLED = "this location is not supported through a symbolic link"  # what test_over_trees_at_random_in_the_list_as_it_ends_... is about


def loops(path):
    try:
        os.stat(path)
    except OSError as e:
        return e.errno == errno.ELOOP
    return False


def enough(have, path, mode):
    """Is it the host's own that shows at PATH, by what `has` says, in MODE?"""
    return have[path][0] == path and (have[path][1] or mode != "read-write")


def lands(case, path):
    """Where a mount at PATH is in the end, by the kernel's own following: a link of the host's that shows at it or above leads elsewhere; and what is below a place that has gone elsewhere goes with it."""
    above_ = has(case.rows, {os.path.dirname(path)})[os.path.dirname(path)][0]
    host = above_ + "/" + os.path.basename(path)
    if above_ and not above_.startswith(str(case.state)) and os.path.realpath(host) != host:
        return os.path.realpath(host)
    over = [p for p in case.declared if path.startswith(p + "/") and lands(case, p) != p and any(r.at == p for r in case.rows)]
    return lands(case, over := max(over, key=len)) + path[len(over):] if over else path


def own_row(case, p):
    """The row of the final list that is for the line P, None where its mount was left out."""
    at_ = lands(case, p.at)
    r = next((r for r in reversed(case.linked.rows) if r.mount and r.line == p.at), None)
    if at_ != p.at and any(x.at == at_ and x.mount and x.line == at_ for x in case.linked.rows) and showing([x for x in case.linked.rows if x.at == x.line], at_).at == at_:
        assert r is None, p  # another line's stands there
    else:
        assert r is None and not os.path.isdir(os.path.dirname(at_)) or r.at == at_, (p, r, at_)
    return r


def had_without(case, p, real, own):
    """Has the role REAL in P's mode by every row but its OWN; and where that shows it elsewhere, each place below it too at which another is mounted?"""
    rest = [r for r in case.linked.rows if r is not own]
    below = {r.at for r in rest if r.mount and r.at.startswith(real + "/")} if own.at != real else set()
    have = has(rest, {real} | below)
    return all(enough(have, x, p.mode) for x in (real, *below))


def test_over_trees_at_random_what_is_bound_asked_and_read_is_what_the_kernel_makes_of_each_path(tmp_path, monkeypatch):
    seen = collections.Counter()
    for seed in range(1500):
        draw = random.Random(seed)
        case = drawn(tmp_path, draw)
        w, read = case.words(), collections.Counter()
        with monkeypatch.context() as m:
            m.setattr(core_links.os, "readlink", counting(read))
            try:
                case.go(words_=w)
            except Refused as e:
                if UNSETTLED not in e.messages[0]:
                    assert "does not resolve" in e.messages[0] and any(loops(x) for p in case.declared.values() for x in (p.at, p.source or p.at)), (seed, e.messages)
                    seen["a loop"] += 1
                continue
        assert set(read.values()) <= {1}, (seed, read.most_common(3))  # each part of each path, once
        shows = {}
        for p in case.declared.values():
            last = [r for r in case.rows if r.at == p.at and r.mount]
            if not last:
                continue
            source = p.source or p.at
            shows[p.at] = (p, os.path.realpath(source))
        through = {a for a, (p, real) in shows.items() if p.mode != "own" and real != (p.source or p.at)}  # what no link gives: the lines alone
        have = has([r for r in case.linked.rows if r.line not in through], {real for _, real in shows.values()})
        asked = {x.path: x for x in case.linked.out}
        for a, (p, real) in shows.items():
            gives = p.mode != "own" and os.path.exists(real) and real != (p.source or p.at) and real != a and (own := own_row(case, p)) is not None and not (enough(have, real, p.mode) and had_without(case, p, real, own))
            assert (a in asked) == gives, (seed, a, p, w)
            seen["asked" if gives else "not asked"] += 1
            if gives:
                assert (asked[a].target, asked[a].kind) == (real, DIR if os.path.isdir(real) else FILE), (seed, a)
        for r in case.all:
            if not r.mount or r.at in (str(case.home), str(case.project), "/usr"):
                continue
            host = has([x for x in case.all if x.mount], {os.path.dirname(r.at)})[os.path.dirname(r.at)][0]
            assert not host or not os.path.islink(host + "/" + os.path.basename(r.at)) or host + "/" + os.path.basename(r.at) in case.cover, (seed, r)  # nothing is mounted on a link
            if r.mount.how is not How.NOTHING and not r.source.startswith(str(case.state)):
                assert r.source == os.path.realpath(r.source) and r.source in {real for _, real in shows.values()}, (seed, r)  # and a source is where a declared one leads
                seen["bound"] += 1
    assert seen["asked"] > 150 and seen["bound"] > 800 and seen["a loop"] > 20, seen


def lines_of(case):
    """The record of a user who approved each link that a line does not declare, in either mode."""
    ways = [(at_, core_links.followed(at_, core_links.text_of)) for at_ in map(case.path, LINKS) if at_ not in case.declared and os.path.islink(at_)]
    return [core_links.Link(at_, to[0], to[1], core_links.kind(to[1]), mode).line for at_, to in ways if to and to[1] and core_links.kind(to[1]) for mode in ("read-only", "read-write")]


def showing(rows, path):
    """The row whose mount shows at PATH once each is mounted in turn, None for none."""
    return next((r for r in reversed(rows) if r.mount and (path + "/").startswith(r.at.rstrip("/") + "/")), None)


def test_over_trees_at_random_a_mount_that_no_link_brought_shows_where_it_did(tmp_path):
    """But below the place of one that a link moved or brought, deeper than its own. And each of these shows at its place, but for a later one there."""
    seen = collections.Counter()
    for seed in range(1500):
        draw = random.Random(seed)
        case = drawn(tmp_path, draw, DIRS)
        try:
            case.go(lines_of(case))
        except Refused as e:
            assert "does not resolve" in e.messages[0] or UNSETTLED in e.messages[0], (seed, e.messages)
            continue
        mounts, before = [x for x in case.all if x.mount], [r for r in case.rows if r.mount]
        stay = [x for x in mounts if x in before]
        for p in {*map(case.path, DIRS), *(x.at for x in mounts), *(x.at + "/z" for x in mounts)}:
            was, now = showing(stay, p), showing(mounts, p)
            assert now is was or was is None or now not in stay and now.at.startswith(was.at + "/"), (seed, p, was, now)
            seen["the same" if now is was else "a link's"] += 1
        for n, x in enumerate(mounts):
            if x not in stay:
                there = showing(mounts, x.at)
                assert there.at == x.at and there not in stay and mounts.index(there) >= n, (seed, x)
                seen["moved, below it another" if any(y.at.startswith(x.at + "/") for y in stay) else "moved"] += 1
        seen["left out"] += len({x.line for x in before} - {x.line for x in mounts})
    assert min(seen.values()) > 20 and seen["moved"] > 1000, seen


def gets(case, rows, path):
    """What of the host's the role reads at PATH once each of ROWS is mounted, a copy's or a layer's source too: (the host's path, may it be written there), None for nothing."""
    r = showing(rows, path)
    if r is None or r.words[r.option] == "--tmpfs":
        return None
    sources = {case.store(p.at): os.path.realpath(p.source or p.at) for p in case.declared.values() if p.mode in ("copy", "seed-only")}
    source = r.mount.source if r.mount.how is How.LAYER else sources.get(r.source, r.source)
    return None if source.startswith(str(case.state)) else (source + path[len(r.at.rstrip("/")):], r.mount.how in (How.READ_WRITE, How.FILE) and r.source not in sources)


def test_over_trees_at_random_a_link_that_is_not_asked_about_gives_nothing_that_the_role_has_not(tmp_path):
    """At no place is there more of the host with its mount than without it, in no higher mode: what shows there showed there, or shows at its own place."""
    seen = collections.Counter()
    for seed in range(4000):
        draw = random.Random(seed)
        case = drawn(tmp_path, draw, DIRS)
        try:
            case.go(words_=case.words(draw.choice(["--bind", "--ro-bind"])))
        except Refused as e:
            assert "does not resolve" in e.messages[0] or UNSETTLED in e.messages[0], (seed, e.messages)
            continue
        asked = {x.path for x in case.linked.out}
        for p in case.declared.values():
            real = os.path.realpath(p.source or p.at)
            if p.at in asked or p.mode == "own" or real in (p.at, p.source or p.at) or not os.path.exists(real) or showing(case.rows, p.at).at != p.at:
                continue
            own = own_row(case, p)
            if own is None:
                continue
            rest = [r for r in case.linked.rows if r is not own]
            for d, _, files in os.walk(real):
                for x in (d, *(d + "/" + f for f in files)):
                    q = own.at + x[len(real):]
                    now = gets(case, case.linked.rows, q)
                    if now is None or now == gets(case, rest, q):
                        continue
                    there = gets(case, rest, now[0])
                    r = showing(rest, now[0])
                    assert there and r.mount.how is not How.LAYER and not r.source.startswith(str(case.state)) and there[0] == now[0] and there[1] >= now[1], (seed, p, q, now, there)
                    seen[p.mode] += 1
    assert len(seen) == 5 and min(seen.values()) > 10, seen


def test_over_trees_at_random_in_the_list_as_it_ends_no_place_has_a_link_on_its_way(tmp_path, monkeypatch):
    """By what every other mount has there, and each link that is made again; and the role has left links in its stores and its layers. One of these is covered, and stops no launch; for any other the launch is refused, and for
    nothing else."""
    seen = collections.Counter()
    for seed in range(3000):
        draw = random.Random(seed)
        case = drawn(tmp_path, draw, DIRS)
        lines, w = lines_of(case), case.words()
        for p in case.declared.values():
            if p.mode in ("own", "copy", "seed-only", "copy-on-write") and os.path.isdir(os.path.realpath(p.source or p.at)):
                for name in sorted({x[len(p.at) + 1:].split("/")[0] for x in (*map(case.path, (*DIRS, *LINKS)), *case.declared) if x.startswith(p.at + "/")}):
                    if draw.random() < 0.5:
                        left(case, p.at, name, draw.choice([*DIRS, "/usr", "%X/none"]))
        with monkeypatch.context() as m:
            m.setattr(pins, "settled", lambda *_: {})
            try:
                case.go(lines, words_=w)
            except Refused:
                continue
        again = [x.at for x in case.all if x.words[0] == "--symlink"]
        its, off = {}, set()
        for x in case.all:
            if x.mount and (x.line in case.declared or x.mount.brought):
                parts = [q for q in ["/".join(x.at.split("/")[:n]) for n in range(2, x.at.count("/") + 2)] if showing(case.all, os.path.dirname(q)) is showing(case.all, os.path.dirname(x.at))]
                o = showing(case.all, os.path.dirname(x.at))
                below = [q[len(o.at.rstrip("/")):] for q in parts if q != o.at] if o else []
                mine = [str(o.mount.upper) + q for q in below] if o and o.mount.how is How.LAYER else []
                host = [o.mount.source.rstrip("/") + q for q in below] if o and o.mount.source else []
                n = next((n for n, q in enumerate(mine) if os.path.islink(q)), -1)  # what takes the place of the role's own is a directory, in which what the layer lies over shows
                for link in [*mine[n:n + 1], *[q for q in host[n + 1:] if os.path.islink(q)][:1]] if mine else [q for q in host if os.path.islink(q)][:1]:
                    if link.startswith(str(case.state)):
                        its[link] = its.get(link, False) or link != (mine or host)[-1] or x.mount.directory
                    else:
                        off.add(x.line)
                if any((x.at + "/").startswith(y + "/") for y in again):
                    off.add(x.line)
        try:
            case.go(lines, words_=w)
            assert not off and its.keys() <= case.cover.keys() and all(case.cover[k] == DIR for k, d in its.items() if d), (seed, off, its, case.cover)
            seen["covered" if case.cover else "nothing to do"] += 1
        except Refused as e:
            assert UNSETTLED in e.messages[0] and off, (seed, e.messages)
            seen["refused"] += 1
    assert seen["refused"] > 20 and seen["covered"] > 50 and seen["nothing to do"] > 1500, seen
