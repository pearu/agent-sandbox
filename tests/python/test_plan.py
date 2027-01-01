"""What a launch gives its role at each place (agent_sandbox/launch/plan.py, #504, Stage 5a). By clause, by hand; by the table of modes; and over DRAWS hosts and lines, one host at a time at one place that is emptied before the next,
held to what is true of any of them. A failure says its seed. Each file has some ten bytes, and nothing is opened that does not end."""

import ast
import collections
import itertools
import os
import pathlib
import random
import shutil

import pytest

from agent_sandbox.core import Refused, links, stores
from agent_sandbox.core.contract import MODES
from agent_sandbox.core.links import DIR, FILE
from agent_sandbox.core.mounts import How, Shown
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import plan, reset
from agent_sandbox.launch.plan import Asked, Does, Join, Make, What
from conftest import ROOT
from plan_harness import World

DRAWS = 300


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def why(at):
    return " ".join(at.why.messages) if at.why else ""


# ---- the order ----

def test_the_places_are_by_depth_and_at_one_depth_a_channels_a_lines_and_a_hidden_one(w):
    p = w.plan("~/.pr/z/ = own", "~/d/ = read-only", "~/.pr/docs/in/x/ = own", "~/b/ = own")
    assert [(w.said(x.asked.at), x.asked.whose) for x in p.each] == [
        ("~/.made", "made"), ("~/d", ""), ("~/b", ""), ("~/.pr/docs", "docs"), ("~/.pr/NOTE.md", "docs"), ("~/.pr/conf.json", "conf"), ("~/.pr/far", "far"), ("~/.pr/z", ""), ("~/.pr/scratch", ""),
        ("~/.pr/docs/in", "inner"), ("~/.pr/cache/hist.md", "hist"), ("~/.pr/tmp/deep", ""), ("~/.pr/docs/in/x", "")]
    assert [w.said(m.at) for m in p.mounts] == [w.said(x.asked.at) for x in p.each if x.what not in (What.NOTHING, What.SHOWS)]


def test_a_line_at_a_channels_path_comes_after_it(w):
    p = w.plan("~/.pr/docs/ = own")
    assert [(x.asked.whose, x.what) for x in p.each if x.asked.at == w.path("~/.pr/docs")] == [("docs", What.HOSTS), ("", What.STORE)]
    assert p.places[w.path("~/.pr/docs")].channel == "" and p.record[1][:3] == ("docs", "read-write", w.path("~/.pr/docs"))


def test_nothing_is_hidden_under_native(w):
    assert not [x for x in w.plan(preset="native").each if x.what is What.BLANK] and len([x for x in w.plan().each if x.what is What.BLANK]) == 2


@pytest.mark.parametrize("name, kept", [("x", True), ("x/y", True), ("a/..", False), ("/x", False), ("..", False), ("a..b", False)])
def test_the_projects_file_may_hide_more_by_names_below_the_base(w, name, kept):
    from agent_sandbox.core import policy
    file = policy.read("[pr]\nhide = %s ok\n" % name, ("pr",))
    paths, said = plan.hidden(w.contract, file, "a")
    assert [w.said(x) for x in paths] == ["~/.pr/scratch", "~/.pr/tmp/deep", *(["~/.pr/" + name] if kept else []), "~/.pr/ok"]
    assert said == ([] if kept else ['.agent-sandbox: [pr] hide: ignoring "%s" (must be a relative path under the state dir)' % name])


def test_the_projects_file_hides_nothing_where_the_profile_does_not_let_it(w):
    from agent_sandbox.core import policy
    w.profile(without="project-keys = hide\n")
    assert plan.hidden(w.contract, policy.read("[pr]\nhide = x\n", ("pr",)), "a") == ([w.path("~/.pr/scratch"), w.path("~/.pr/tmp/deep")], [])


# ---- a mode by where it is asked and what is at the source ----

NATIVE = object()
# (a mode, is the source there): what is given, how it is mounted, what of the role's it is; for a directory and a file of a channel's and of a line's
TABLE = {
    ("own", True): (What.STORE, "rw", "own"), ("own", False): (What.STORE, "rw", "own"),
    ("seed-only", True): (What.STORE, "rw", "seed-only"), ("seed-only", False): (What.STORE, "rw", "seed-only"),
    ("copy", True): (What.STORE, "rw", "copy"), ("copy", False): (What.STORE, "rw", "copy"),
    ("copy-on-write", True): (What.LAYER, "layer", ""), ("copy-on-write", False): (What.LAYER, "layer", ""),
    ("read-only", True): (What.HOSTS, "ro", NATIVE), ("read-only", False): (What.EMPTY, "ro", ""),
    ("read-write", True): (What.HOSTS, "rw", NATIVE), ("read-write", False): (What.NOTHING, "", "")}
PLACES = {"channel, dir": ("docs", "~/.pr/docs", "~/o", DIR), "channel, file": ("docs", "~/.pr/NOTE.md", "~/f", FILE), "line, dir": ("~/x/", "~/x", "~/o", DIR), "line, file": ("~/x", "~/x", "~/f", FILE)}


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("there", [True, False])
@pytest.mark.parametrize("mode", MODES)
def test_a_mode_gives_a_channels_place_and_a_lines_the_same_but_where_the_source_is_not_there(w, mode, there, place):
    key, at, _, kind = PLACES[place]
    at = w.path(at)
    for p in (pathlib.Path(w.path("~/.pr/docs")), pathlib.Path(w.path("~/.pr/NOTE.md"))):
        p.rmdir() if p.is_dir() else p.unlink()
    if there:
        pathlib.Path(at).mkdir() if kind == DIR else pathlib.Path(at).write_text("x")
    p = w.plan("%s = %s" % (key, mode))
    x = next(x for x in p.each if x.asked.at == at)
    mounts = [m for m in p.mounts if m.at == at]
    if place.startswith("line") and not there and mode != "own":  # nothing is made for one
        assert x.what is What.NOTHING and mounts == [] and (True, "connect: '%s' does not exist, so its declaration is skipped this launch; it takes effect at the first launch after the path exists." % key) in p.said
        return
    what, how, of = TABLE["copy" if mode == "copy-on-write" and kind == FILE else mode, there]
    assert x.what is what and x.there == there
    if not how:
        assert mounts == []
        return
    [m] = mounts
    assert m.how is (How.LAYER if how == "layer" else How.READ_ONLY if how == "ro" else How.READ_WRITE if kind == DIR else How.FILE) and m.directory == (kind == DIR)
    if what is What.EMPTY:
        assert p.places[at] == (at, "", mode, "docs", False)  # a link at the user's path is judged for it
    if of is NATIVE:
        assert m.source == at
    elif of:
        assert m.source == x.store == w.store.slot(x.asked.whose, of, at)
        assert [(q.how, q.read.source, q.read.store) for q in p.reads if q.read.at == at] == ([] if of == "own" else [(Does.ONCE if of == "seed-only" else Does.SYNCED, at, x.store)])


def test_each_directory_of_a_channel_has_a_layer_of_its_own(w):
    w.profile("[channel:two]\n{base}/one/\n{base}/other/\n")
    at = [w.path("~/.pr/one"), w.path("~/.pr/other")]
    assert [(m.at, m.how, m.source, m.upper) for m in w.plan("two = copy-on-write").mounts if m.at in at] == [(x, How.LAYER, x, w.store.slot("two", "upper", x)) for x in at]


@pytest.mark.parametrize("preset", ["shared", "inherit", "isolated"])
def test_a_lines_place_has_the_mode_that_the_line_says_under_any_preset(w, preset):
    x, [m], _ = w.at("~/d", "~/d/ = read-only", preset=preset)
    assert x.what is What.HOSTS and (m.how, m.source) == (How.READ_ONLY, w.path("~/d"))


def test_a_line_that_is_skipped_is_said_with_its_source(w):
    assert w.plan("~/x/ = read-only outside:~/gone").said == [(True, plan.SKIPPED % ("'~/x/' (outside:%s)" % w.path("~/gone")))]


def test_what_is_read_for_each_mode(w):
    p = w.plan("~/o/ = copy", "~/f = copy", "~/d/ = seed-only", "~/.pr/docs/x = own", "~/o/in/ = copy-on-write", "docs = read-only", "far = copy-on-write", "inner = read-write")
    slot = w.store.slot
    assert [(q.how, q.kind, w.said(q.read.at), w.said(q.read.source), q.read.store, q.beside, q.upper) for q in p.reads if q.how is not Does.MADE] == [
        (Does.SYNCED, DIR, "~/o", "~/o", slot("", "copy", w.path("~/o")), slot("", "base", w.path("~/o")), ""),
        (Does.SYNCED, FILE, "~/f", "~/f", slot("", "copy", w.path("~/f")), slot("", "base", w.path("~/f")), ""),
        (Does.ONCE, DIR, "~/d", "~/d", slot("", "seed-only", w.path("~/d")), "", ""),
        (Does.LOOKED, DIR, "~/.pr/far", "~/far-src", w.path("~/far-src"), slot("far", "seen", w.path("~/.pr/far")), slot("far", "upper", w.path("~/.pr/far"))),
        (Does.LOOKED, DIR, "~/o/in", "~/o/in", w.path("~/o/in"), slot("", "seen", w.path("~/o/in")), slot("", "upper", w.path("~/o/in")))]
    assert {m.path for m in p.makes} == {slot("", "own", w.path("~/.pr/docs/x")), *(slot(c, k, w.path(a)) for c, a in (("far", "~/.pr/far"), ("", "~/o/in")) for k in ("upper", "work"))}  # a store that is read into has its name once it is whole


def test_what_a_launch_leaves_on_record_is_its_channels(w):
    p = w.plan("~/o/ = copy", "docs = copy", "far = copy-on-write", "hist = read-only", "inner = own run-scoped", "conf = own join-scoped")
    assert [tuple(map(w.said, r)) for r in p.record] == [
        ("made", "read-write", "~/.made", "~/.made"), ("docs", "copy", "~/.pr/docs", "@a/docs/copy/" + stores.flat(w.path("~/.pr/docs"))), ("docs", "copy", "~/.pr/NOTE.md", "@a/docs/copy/" + stores.flat(w.path("~/.pr/NOTE.md"))),
        ("conf", "own", "~/.pr/conf.json", "-"), ("far", "copy-on-write", "~/.pr/far", "-"), ("inner", "own", "~/.pr/docs/in", "@a/@run/inner/own/" + stores.flat(w.path("~/.pr/docs/in"))), ("hist", "read-only", "~/.pr/cache/hist.md", "")]


# ---- the sources that asb makes ----

def test_a_read_write_directory_that_something_covers_is_made_and_no_other(w):
    at = w.path("~/.pr/docs/in")
    assert not [q for q in w.plan().reads if q.read.at == w.path("~/.made")]  # nothing is above it
    for more in ({}, {"account": True}):  # docs is bound above it; and an account's directory is
        p = w.plan("docs = read-only" if more else "docs = own", **more)
        assert [(q.how, q.read) for q in p.reads if q.read.at == at] == [(Does.MADE, (at, at, at, True))] and [m.source for m in p.mounts if m.at == at] == [at]
    os.rmdir(w.path("~/.pr/docs"))
    docs = lambda **more: [m for m in w.plan(**more).mounts if m.at == w.path("~/.pr/docs")]  # noqa: E731
    assert docs() == [] and docs(account=True)
    hist = w.path("~/.pr/cache/hist.md")
    assert not [m for m in w.plan(account=True).mounts if m.at == hist]  # a file is not


def test_a_channel_that_creates_its_source_has_it_made_read_only(w):
    p = w.plan("made = read-only", "inner = read-only")
    made, inner = w.path("~/.made"), w.path("~/.pr/docs/in")
    assert [(q.how, q.read.source) for q in p.reads] == [(Does.MADE, made)] and [x.what for x in p.each if x.asked.at in (made, inner)] == [What.HOSTS, What.EMPTY]


def test_a_layer_lies_over_its_own_missing_place_which_is_made_and_over_an_empty_one_for_a_source_elsewhere(w):
    """Which is the user's to make: a channel that creates its source does so to show it read-only, and for no layer."""
    shutil.rmtree(w.path("~/far-src"))
    p = w.plan("inner = copy-on-write", "far = copy-on-write", "made = copy-on-write outside:~/gone")
    at = {m.at: m for m in p.mounts}
    assert at[w.path("~/.pr/docs/in")].source == w.path("~/.pr/docs/in") and at[w.path("~/.pr/far")].source == "%s/connect/far/lower-%s" % (w.top / "session", stores.flat(w.path("~/.pr/far")))
    assert [q.read.source for q in p.reads if q.how is Does.MADE] == [w.path("~/.pr/docs/in")]


def test_a_source_that_is_missing_through_a_link_is_left_to_the_links_rule(w):
    """Which refuses to make anything there: so it is not there for another place either."""
    pathlib.Path(w.path("~/.pr/docs")).rmdir()
    w.link("~/.pr/docs", "/none/x")
    w.link("~/.made", "/none/x")
    p = w.plan("docs = copy-on-write", "made = read-only")
    assert [w.said(q.read.source) for q in p.reads if q.how is Does.MADE] == ["~/.made", "~/.pr/docs", "~/.pr/docs/in"] and not any(x.why for x in p.each)
    assert next(x for x in w.plan("docs = read-only", "made = read-only").each if x.asked.at == w.path("~/.pr/docs")).what is What.EMPTY


def test_what_is_made_for_one_place_is_there_for_the_next(w):
    p = w.plan("docs = own", "inner = read-write", "~/.pr/docs/in/ = read-only")
    assert [x.what for x in p.each if x.asked.at == w.path("~/.pr/docs/in")] == [What.HOSTS, What.HOSTS] and not os.path.exists(w.path("~/.pr/docs/in"))


# ---- the scopes ----

def test_a_runs_stores_are_apart(w):
    for mode, kinds in (("own", ["own"]), ("copy", ["copy"]), ("seed-only", ["seed-only"]), ("copy-on-write", ["upper"])):
        _, [m], _ = w.at("~/o", "~/o/ = %s run-scoped" % mode)
        assert (m.upper or m.source) == w.store.slot("", kinds[0], w.path("~/o"), "run-scoped")


def test_for_each_session_an_empty_one_stands_in_and_what_it_begins_from_is_handed_on(w):
    p = w.plan("inner = read-only", "~/o/ = copy join-scoped", "~/f = own join-scoped", "~/d/ = copy-on-write join-scoped", "~/o/f = copy-on-write join-scoped")
    flat = {k: stores.flat(w.path(k)) for k in ("~/o", "~/f", "~/d", "~/o/f")}
    assert p.joins == [Join(DIR, flat["~/o"], w.path("~/o"), w.path("~/o")), Join(FILE, flat["~/f"], w.path("~/f")), Join(DIR, flat["~/d"], w.path("~/d"), "", "2"), Join(FILE, flat["~/o/f"], w.path("~/o/f"), w.path("~/o/f"))]
    assert [(m.at, m.source) for m in p.mounts if m.at.startswith("/run")] == [(plan.STAGE, w.store.path + "/@join-stage"), (plan.LOWER + "2", w.path("~/d"))]
    at = {w.path(k): "%s/session/connect/@join/%s" % (w.top, name) for k, name in flat.items()}
    assert {m.at: (m.how, m.source) for m in p.mounts if m.at in at} == {k: (How.READ_ONLY, x) for k, x in at.items()} and p.reads == []
    assert {m.path for m in p.makes} >= {w.store.path + "/@join-stage", w.store.path + "/@join"}


@pytest.mark.parametrize("mode", ["copy", "seed-only", "copy-on-write", "read-only"])
def test_a_line_for_each_session_with_nothing_at_its_source_is_skipped_as_the_roles_is(w, mode):
    """A `/` at its end changes nothing of it."""
    for scope in ("", " run-scoped", " join-scoped"):
        x, mounts, p = w.at("~/no", "~/no/ = %s%s" % (mode, scope))
        assert x.what is What.NOTHING and mounts == [] and p.joins == [] and "'~/no/' does not exist, so its declaration is skipped" in p.said[-1][1]


@pytest.mark.parametrize("scope", ["", " run-scoped", " join-scoped"])
@pytest.mark.parametrize("mode", [m for m in MODES if m != "read-write"])
def test_a_line_that_ends_in_a_slash_is_no_files_in_any_scope(w, mode, scope):
    x, mounts, _ = w.at("~/f", "~/f/ = %s%s" % (mode, scope))
    assert x.what is What.REFUSED and mounts == [] and why(x) == "connect: '~/f/' ends in '/' but '%s' is not a directory. Refusing rather than guessing which was meant." % w.path("~/f")


# ---- the overlay is off ----

def test_with_no_overlay_a_copy_is_made_and_it_is_said_once_for_the_channels_and_of_each_line(w):
    w.profile("[channel:two]\n{base}/one/\n{base}/other/\n")
    p = w.plan("docs = copy-on-write", "two = copy-on-write", "~/d/ = copy-on-write", "~/f = copy-on-write", overlay="off")
    says = "connect: %s: copy-on-write is using copy here -- the overlay is turned off. Across launches the two behave the same; a source edit reaches a file this sandbox has not written at the NEXT launch rather than during a running one."
    assert [t for _, t in p.said] == [says % "'~/d/'", says % "docs two"]
    assert not [m for m in p.mounts if m.how is How.LAYER] and [r[1] for r in p.record if r[0] == "docs"] == ["copy", "copy"]
    assert {q.how for q in p.reads} - {Does.MADE} == {Does.SYNCED}  # as a copy is, and so it follows the source


# ---- another role's store ----

def record(w, *, mode="own", at="~/.pr/docs", store="@b/docs/own/s"):
    os.makedirs(w.path(store) + "/s/in")
    pathlib.Path(w.path(store) + "/s/f").write_text("b's")
    w.of_b(("docs", mode, at, store))
    return w.path(store)


@pytest.mark.parametrize("mode", ["read-only", "copy", "seed-only"])
@pytest.mark.parametrize("key, rest", [("~/.pr/docs/", ""), ("~/.pr/docs/s/", "/s"), ("~/.pr/docs/s/f", "/s/f")])
def test_another_roles_store_is_that_of_its_longest_path_and_the_rest_below_it(w, mode, key, rest):
    store = record(w)
    w.of_b(("docs", "own", "~/.pr/docs", store), ("other", "own", "~/.pr", "/none"), ("later", "own", "~/.pr/docs/s2", "/none"))
    x, [m], p = w.at(key.rstrip("/"), "%s = %s sandbox:@b" % (key, mode))
    assert x.source == store + rest and p.places[m.at].mode == "-" and p.places[m.at].source == ""
    opened = store + ("/." + rest if rest else "")  # no part of the rest is followed
    assert m.source == (opened if mode == "read-only" else x.store) and [q.read.source for q in p.reads if q.read.at == m.at] == ([] if mode == "read-only" else [opened])


# where a link stands, by what a line asks for; and what it leads to
LINKED = {"at the key": ("~/.pr/docs/s/", "/s", "/s"), "above it": ("~/.pr/docs/s/in/", "/s", "/s"), "a file": ("~/.pr/docs/s/f", "/s/f", "/s/f"), "the store itself": ("~/.pr/docs/", "", "")}


@pytest.mark.parametrize("to", ["~/o", "~/f", "/none", "@b/docs/own/other"])
@pytest.mark.parametrize("where", LINKED)
@pytest.mark.parametrize("mode", ["read-only", "copy", "seed-only"])
def test_a_link_in_another_roles_store_refuses_the_launch_wherever_it_leads(w, mode, where, to):
    """To a place of the user's, to nothing, to another place of that role's. Nothing of what it leads to is bound, read or on record."""
    key, below, _ = LINKED[where]
    store = record(w)
    os.makedirs(w.path("@b/docs/own/other"))
    shutil.rmtree(store + below) if os.path.isdir(store + below) else os.unlink(store + below)
    w.link(store + below, to)
    x, mounts, p = w.at(key.rstrip("/"), "%s = %s sandbox:@b" % (key, mode))
    assert x.what is What.REFUSED and mounts == [] and w.path(to) not in [m.source for m in p.mounts] + [q.read.source for q in p.reads]
    named = w.said(store + below).replace("@b", "~" + w.other.path[len(str(w.home)):])
    if below:
        assert why(x) == "connect: '%s' (sandbox:@b): %s, in that role's store, is a symbolic link (-> %s), and nothing is read through a link there. Remove the link, or change the line. Refusing to launch" % (key, named, w.path(to))
    else:
        assert why(x) == stores.LINKED % named


@pytest.mark.parametrize("key", ["~/.pr/docs/", "~/.pr/docs/s/"])
def test_a_link_deeper_than_what_is_asked_for_is_no_ones_way(w, key):
    store = record(w)
    w.link(store + "/s/l", "~/o")
    assert w.at(key.rstrip("/"), key + " = read-only sandbox:@b")[0].what is What.HOSTS


def test_what_another_role_has_of_the_users_own_is_a_source_like_any_other(w):
    """A role that was never launched, and a path that it has from the user: its links are judged as a declared source's."""
    w.link("~/.pr/docs/s", "~/o")
    for rows in ((), (("docs", "read-write", "~/.pr/docs", "~/.pr/docs"),), (("docs", "read-only", "~/.pr/docs", "~/.pr/docs"),)):
        if rows:
            w.of_b(*rows)
        x, [m], p = w.at("~/.pr/docs/s", "~/.pr/docs/s/ = read-only sandbox:@b")
        assert m.source == w.path("~/o") and x.source == w.path("~/.pr/docs/s") and p.places[m.at].mode == "read-only"
    assert w.at("~/.pr/conf.json", "~/.pr/conf.json = read-only sandbox:@c")[0].source == w.path("~/.conf.json")  # the profile's path follows its own source


@pytest.mark.parametrize("rows, loud, text", [
    ((("x", "own", "~/x", "/s"),), True, "connect: 'sandbox:@b' has no store at '%s' (not among the paths its last launch bound); skipped this launch"),
    ((("docs", "read-only", "~/d", ""),), False, "connect: 'sandbox:@b' had nothing at '%s' at its last launch; skipped this launch"),
    ((("docs", "own", "~/d", "~/none"),), False, "connect: 'sandbox:@b' has nothing at '%s' yet; skipped this launch"),
    ((("docs", "copy-on-write", "~/d", "-"),), None, "connect: 'sandbox:@b' keeps 'docs' at copy-on-write, which is not one store to read (an overlay, or a store per join). Refusing rather than reading something else; 'sandbox:' "
                                                    "reads a role's own, seed-only, copy, read-only or read-write channel (#200).")])
def test_where_another_role_has_nothing_to_read_it_is_said(w, rows, loud, text):
    w.of_b(*rows)
    x, mounts, p = w.at("~/d", "~/d/ = copy sandbox:@b")
    assert mounts == [] and (why(x) == text if loud is None else x.what is What.NOTHING and p.said == [(loud, text % w.path("~/d"))])


DOCS = (("~/.pr/docs", DIR), ("~/.pr/NOTE.md", FILE))  # the channel's two paths
# how another role has nothing at a channel's path: its record, None for none; is it said without --verbose, and as what
WITHOUT = {"no such path": ([("x", "own", "~/x", "/s")], True, "has no store at '%s' (not among the paths its last launch bound)"),
           "nothing there": ([("docs", "read-only", at, "") for at, _ in DOCS], False, "had nothing at '%s' at its last launch"),
           "its store is gone": ([("docs", "own", at, "~/none") for at, _ in DOCS], False, "has nothing at '%s' yet"),
           "never launched": (None, False, "has nothing at '%s' yet")}


def users(w, has):
    """What the user HAS at the channel's paths: what belongs there, something of the other kind, or nothing."""
    for at, kind in DOCS:
        at = pathlib.Path(w.path(at))
        at.rmdir() if kind == DIR else at.unlink()
        if has != "nothing":
            at.mkdir() if (kind == DIR) == (has == "its own") else at.write_text("the user's")


@pytest.mark.parametrize("has", ["its own", "another kind", "nothing"])
@pytest.mark.parametrize("mode", ["read-only", "copy", "seed-only", "copy run-scoped"])
@pytest.mark.parametrize("way", WITHOUT)
def test_a_channel_has_an_empty_place_where_the_other_role_has_nothing(w, way, mode, has):
    """Of the channel's kind, read-only, and the launch's own, whatever the user has there. No store is made; and it is on record that there is nothing."""
    rows, loud, says = WITHOUT[way]
    if rows is None and has != "nothing":
        return  # a role that was never launched has the user's own
    if rows:
        w.of_b(*rows)
    users(w, has)
    if "run-scoped" in mode:
        os.makedirs(w.store.slot("docs", "copy", w.path("~/.pr/docs"), "run-scoped"))  # of a run before this one
    p = w.plan("docs = %s sandbox:@b" % mode)
    for at, kind in DOCS:
        at = w.path(at)
        [x], [m] = [x for x in p.each if x.asked.at == at], [m for m in p.mounts if m.at == at]
        assert (x.what, x.source, x.there, x.store) == (What.EMPTY, "", False, "") and x.record == ("docs", mode.split()[0], at, "")
        assert (m.how, m.directory) == (How.READ_ONLY, kind == DIR) and m.source.startswith(str(w.top / "session/connect/docs/")) and Make(m.source, kind) in p.makes
        assert (loud, "connect: 'sandbox:@b' " + says % at + "; the place is empty and read-only this launch") in p.said
        assert p.places[at] == (at, "", "own", "docs", False)  # no link of the user's is judged for it
    assert not [q for q in p.reads if q.asked.whose == "docs"] and not [x for x in p.makes if x.path.startswith(w.store.path + "/docs")] and len([x for x in p.said if "sandbox:@b" in x[1]]) == 2


@pytest.mark.parametrize("has", ["its own", "nothing"])
@pytest.mark.parametrize("mode", ["copy", "seed-only"])
@pytest.mark.parametrize("way", WITHOUT)
def test_a_channel_keeps_the_store_that_the_role_has_of_it_where_the_other_role_has_nothing(w, way, mode, has):
    """Nothing is read into it. A store of another mode's is not that one; and a link in its stead refuses."""
    rows, loud, says = WITHOUT[way]
    if rows is None and has != "nothing":
        return
    if rows:
        w.of_b(*rows)
    users(w, has)
    for at, kind in DOCS:
        store = pathlib.Path(w.store.slot("docs", mode, w.path(at)))
        store.parent.mkdir(parents=True, exist_ok=True)
        store.mkdir() if kind == DIR else store.write_text("the role's")
    p = w.plan("docs = %s sandbox:@b" % mode)
    for at, kind in DOCS:
        at = w.path(at)
        store = w.store.slot("docs", mode, at)
        [x], [m] = [x for x in p.each if x.asked.at == at], [m for m in p.mounts if m.at == at]
        assert (x.what, x.source, x.there, x.store, x.since) == (What.STORE, "", False, store, "") and x.record == ("docs", mode, at, store)
        assert (m.how, m.source, m.directory) == (How.READ_WRITE if kind == DIR else How.FILE, store, kind == DIR) and p.places[at] == (at, "", "own", "docs", False)
        assert (loud, "connect: 'sandbox:@b' " + says % at + "; this role's own store stays this launch") in p.said
    assert not [q for q in p.reads if q.asked.whose == "docs"]
    assert {x.what for x in w.plan("docs = %s sandbox:@b" % ("copy" if mode == "seed-only" else "seed-only")).each if x.asked.whose == "docs"} == {What.EMPTY}
    os.rmdir(w.store.slot("docs", mode, w.path("~/.pr/docs")))
    at = w.link(w.store.slot("docs", mode, w.path("~/.pr/docs")), "~/o")
    x = next(x for x in w.plan("docs = %s sandbox:@b" % mode).each if x.asked.at == w.path("~/.pr/docs"))
    assert x.what is What.REFUSED and why(x) == stores.LINKED % at.replace(str(w.home), "~")


@pytest.mark.parametrize("way", WITHOUT)
def test_under_native_a_channel_is_not_moved_where_the_other_role_has_nothing(w, way):
    rows, loud, says = WITHOUT[way]
    if rows:
        w.of_b(*rows)
    else:
        users(w, "nothing")
    os.makedirs(w.store.slot("docs", "copy", w.path("~/.pr/docs")))
    for mode in "read-only", "copy":
        p = w.plan("docs = %s sandbox:@b" % mode, preset="native")
        assert {x.what for x in p.each if x.asked.whose == "docs"} == {What.NOTHING} and p.mounts == []
        assert p.said == [(loud, "connect: 'sandbox:@b' " + says % w.path(at) + "; skipped this launch") for at, _ in DOCS]


def test_a_channel_may_have_another_roles_store_and_is_on_record_with_it(w):
    store = record(w)
    p = w.plan("docs = read-only sandbox:@b")
    assert ("docs", "read-only", w.path("~/.pr/docs"), store) in p.record and ("docs", "read-only", w.path("~/.pr/NOTE.md"), "") in p.record


# ---- native ----

def test_under_native_the_home_shows_what_is_there_and_nothing_is_moved(w):
    p = w.plan("~/x/ = read-only outside:~/o", "~/d/ = read-write", "~/o/ = copy", preset="native")
    assert {w.said(x.asked.at): x.what for x in p.each if x.what is not What.SHOWS} == {"~/x": What.ELSEWHERE, "~/d": What.HOSTS, "~/o": What.STORE, "~/.pr/conf.json": What.ELSEWHERE, "~/.pr/far": What.ELSEWHERE}
    assert [w.said(m.at) for m in p.mounts] == ["~/d", "~/o"] and ("conf", "read-write", w.path("~/.pr/conf.json"), w.path("~/.conf.json")) in p.record
    assert p.said == [(False, "connect: '~/x/' follows 'outside:%s', and --preset native relocates nothing; not bound" % w.path("~/o"))]


def test_under_native_a_line_has_another_roles_store_and_a_channel_has_not(w):
    """The agent reads a channel's own place there; of a role that was never launched it is that very place, which is given by its mode."""
    store = record(w)
    assert w.at("~/.pr/docs", "~/.pr/docs/ = read-only sandbox:@b", preset="native")[1][0].source == store
    for role, what, record_ in (("b", What.ELSEWHERE, ("docs", "read-write", w.path("~/.pr/docs"), store)), ("c", What.HOSTS, ("docs", "read-only", w.path("~/.pr/docs"), w.path("~/.pr/docs")))):
        p = w.plan("docs = read-only sandbox:@" + role, preset="native")
        assert [x.what for x in p.each if x.asked.at == w.path("~/.pr/docs")] == [what] and record_ in p.record


@pytest.mark.parametrize("there", [True, False])
def test_under_native_a_channels_own_place_is_bound_where_a_line_binds_above_it(w, there):
    """What that line shows there is not the channel's; with no such line the home shows it as it is."""
    at = w.path("~/.pr/docs/in")
    if there:
        os.mkdir(at)
    x, [m], p = next((x, [m for m in p.mounts if m.at == at], p) for p in [w.plan("~/.pr/docs/ = own", "inner = read-write", preset="native")] for x in p.each if x.asked.at == at)
    assert x.what is What.HOSTS and (m.how, m.source) == (How.READ_WRITE, at) and [q.how for q in p.reads if q.read.at == at] == ([] if there else [plan.Does.MADE])
    assert [x.what for x in w.plan("inner = read-write", preset="native").each if x.asked.at == at] == [What.SHOWS]


def test_under_native_a_store_that_is_a_link_is_followed(w):
    w.link(w.store.slot("", "own", w.path("~/d")), "~/o")
    assert w.at("~/d", "~/d/ = own", preset="native")[0].what is What.STORE


def test_a_place_that_is_the_roles_own_has_no_source_to_judge(w):
    at = w.path("~/.pr/conf.json")
    assert [w.plan("conf = " + m).places[at].source for m in ("own", "copy")] == ["", w.path("~/.conf.json")]


def test_a_layer_for_each_session_has_its_missing_place_made_too(w):
    p = w.plan("inner = copy-on-write join-scoped")
    at = w.path("~/.pr/docs/in")
    assert [(q.how, q.read) for q in p.reads] == [(Does.MADE, (plan.LOWER + "0", at, at, True))]


# ---- what cannot be made ----

@pytest.mark.parametrize("what", ["a store that is a file", "a file on its way"])
def test_what_is_to_be_made_where_something_else_stands_refuses_before_anything_is(w, what):
    at = pathlib.Path(w.store.slot("", "own", w.path("~/x")))
    if what == "a file on its way":
        at = at.parent
    at.parent.mkdir(parents=True)
    at.write_text("")
    x, mounts, p = w.at("~/x", "~/x/ = own")
    slot, there = ("~" + str(q)[len(str(w.home)):] for q in (w.store.slot("", "own", w.path("~/x")), at))
    assert mounts == [] and p.makes == [] and why(x) == "connect: %s cannot be made: %s is a file, where a directory is wanted. Refusing to launch" % (slot, there)


@pytest.mark.parametrize("to", ["/none", "~/o"])
@pytest.mark.parametrize("mode, kind", [("own", "own"), ("seed-only", "seed-only"), ("copy", "copy"), ("copy-on-write", "upper"), ("copy-on-write", "work"), ("copy-on-write", "seen"), ("copy", "base")])
def test_a_store_that_is_a_link_refuses_wherever_it_leads(w, mode, kind, to):
    at = w.link(w.store.slot("", kind, w.path("~/d")), to)
    x, mounts, _ = w.at("~/d", "~/d/ = " + mode)
    assert mounts == [] and why(x) == stores.LINKED % ("~" + at[len(str(w.home)):])


@pytest.mark.parametrize("now", ["nothing", "a file"])
@pytest.mark.parametrize("mode", ["own", "copy", "seed-only"])
def test_a_store_that_is_a_directory_stays_one_whatever_the_users_is_by_now(w, mode, now):
    """What the role has is not lost to it as the user's directory goes, or as the `/` of the line does."""
    store = pathlib.Path(w.store.slot("", mode, w.path("~/x")))
    store.mkdir(parents=True)
    if now == "a file":
        pathlib.Path(w.path("~/x")).write_text("")
    x, mounts, _ = w.at("~/x", "~/x = " + mode)
    if now == "nothing" and mode != "own":
        assert x.what is What.NOTHING
    else:
        assert x.what is What.STORE and [(m.how, m.source, m.directory) for m in mounts] == [(How.READ_WRITE, str(store), True)]


@pytest.mark.parametrize("mode", ["copy", "seed-only", "copy-on-write"])
def test_a_channels_file_is_read_from_no_directory(w, mode):
    x = next(x for x in w.plan("conf = %s outside:~/o" % mode).each if x.asked.whose == "conf")
    assert x.what is What.REFUSED and why(x) == "connect: ~/o is a directory, where a file is wanted. Refusing to launch"


def test_a_store_that_was_seeded_stays_what_it_was_seeded_as(w):
    """A directory of a channel's from a file of the user's."""
    for _ in range(2):
        p = w.plan("inner = seed-only outside:~/f")
        [m] = [m for m in p.mounts if m.at == w.path("~/.pr/docs/in")]
        assert m.how is How.FILE and not any(x.why for x in p.each)
        os.makedirs(os.path.dirname(m.source), exist_ok=True)
        pathlib.Path(m.source).write_text("x")


# ---- the project ----

@pytest.mark.parametrize("mode, how", [("read-write", How.READ_WRITE), ("read-only", How.READ_ONLY), ("copy-on-write", How.LAYER)])
def test_the_project_is_the_hosts_own_or_a_layer(w, mode, how):
    p = plan.Plan(Ways())
    plan.project(p, mode, "--connect", str(w.project), w.role(w.given()))
    [m] = p.mounts
    assert (m.at, m.source, m.how) == (str(w.project), str(w.project), how) and [x.path for x in p.makes] == [w.store.path + "/@project/" + k for k in ("upper", "work")] * (how is How.LAYER)
    assert (m.upper, m.work) == ((w.store.path + "/@project/upper", w.store.path + "/@project/work") if how is How.LAYER else ("", ""))


@pytest.mark.parametrize("more, text", [({"overlay": "off"}, "needs an overlay, and the overlay is turned off; refusing rather than copying the whole project."), ({"preset": "native"}, "is refused under --preset native, which layers nothing.")])
def test_the_project_is_never_copied(w, more, text):
    with pytest.raises(Refused) as e:
        plan.project(plan.Plan(Ways()), "copy-on-write", "--connect", str(w.project), w.role(w.given(**more)))
    assert e.value.messages == ("connect (--connect): 'project = copy-on-write' " + text,)


# ---- what is true of any of them ----

KEYS = ["~/d/", "~/d/in/", "~/f", "~/no/", "~/no2", "~/o/", "~/o/in/x/", "~/.pr/docs/", "~/.pr/docs/in/y", "~/.pr/NOTE.md", "./sub/", "./sub/in/", "./g", "~/l/", "~/lf", "docs", "inner", "conf", "far", "hist", "made"]
SOURCES = ["", "", "", "outside:~/o", "outside:~/f", "outside:~/gone", "outside:~/l", "sandbox:@b", "sandbox:@c"]


HOLD = {"own": "own", "seed-only": "seed-only", "copy": "copy", "copy-on-write": "copy"}  # the store that a mode keeps


def stored(x):
    """Is what X, a place that is given a store, has a directory? The store as what it is, where the role has one; else as the line asks for it."""
    a, source = x.asked, x.source
    has, there = (DIR if os.path.isdir(p) else FILE if os.path.exists(p) else "" for p in (x.store, source))
    asks = a.kind or there or FILE
    return (has or (there or asks if a.mode == "seed-only" else asks)) == DIR, has and has != asks


def drawn(rng, top):
    """A host with some things missing and some links, another role's record, and lines that a file may have; and for some of them a store from an earlier launch, of either kind, whatever the line asks for now."""
    w = World(top, [d for d in (".pr/docs", ".pr/docs/in", "d/in", "o/in", "far-src", "../proj/sub", ".made") if rng.random() < 0.7] or ["d"], [f for f in (".pr/NOTE.md", ".conf.json", "f", "../proj/g", ".pr/cache/hist.md") if rng.random() < 0.7])
    for at, to in (("~/l", "~/o"), ("~/lf", "~/f"), ("~/d/k", "/none")):
        if rng.random() < 0.7:
            w.link(at, to)
    if rng.random() < 0.7:
        store = w.path("@b/docs/own/s")
        os.makedirs(store + "/in")
        w.of_b(("docs", "own", "~/.pr/docs", store), ("x", "own", "~/d", store), ("x", "copy-on-write", "~/o", "-"), ("x", "read-write", "~/f", "~/f"))
        if rng.random() < 0.4:
            os.rmdir(store + "/in")
            w.link(store + "/in", "~/o")
    if rng.random() < 0.3:
        w.link(w.store.slot("", rng.choice(["own", "copy"]), w.path(rng.choice(["~/d", "~/o"]))), rng.choice(["~/o", "/none"]))
    lines = []
    more = {"preset": rng.choice(["shared", "inherit", "isolated", "native"]), "overlay": rng.choice(["auto", "auto", "off"])}
    for key in rng.sample(KEYS, rng.randrange(1, 8)):
        line = " ".join(filter(None, (key, "=", rng.choice(MODES), rng.choice(SOURCES), rng.choice(["", "", "run-scoped", "join-scoped"]))))
        try:
            w.given(line, **more)
            lines.append(line)
        except Refused:
            continue  # a file may not have it
        mode, scope = line.split()[2], "run-scoped" if line.endswith("run-scoped") else ""
        for whose, at in [(p.whose, p.path) for p in reset.places(key, w.of)] if mode in HOLD else ():
            slot = pathlib.Path(w.store.slot(whose, HOLD[mode], at, scope))
            if rng.random() < 0.6 and not os.path.lexists(slot):
                slot.parent.mkdir(parents=True, exist_ok=True)
                slot.mkdir() if rng.random() < 0.5 else slot.write_text("the role's")
    return w, lines, {**more, "account": rng.random() < 0.3}


def each(tmp_path):
    for seed in range(DRAWS):
        top = tmp_path / "h"
        rng = random.Random(seed)
        try:
            yield (seed, rng, *drawn(rng, top))
        finally:
            shutil.rmtree(top)


def says(w, x, role):
    """What the mode of X, a place of a plan, says of it, told without the plan: the host's own place that shows there and may it be written, or a word: the role's own, or an empty one."""
    a = x.asked
    if a.mode == "hide":
        return "empty", False
    real = os.path.realpath(a.source or a.at)
    if a.another and not x.source:  # that role has nothing there: what this one has of its own, which no run takes with it
        return ("the role's", True) if a.mode != "read-only" and not a.scope and os.path.exists(w.store.slot(a.whose, a.mode, a.at)) else ("empty", False)
    if a.another:
        real = os.path.realpath(x.source)
    if a.scope == "join-scoped" and a.mode != "read-only":
        return "empty", False
    if a.mode in ("own", "seed-only", "copy") or a.mode == "copy-on-write" and (not role.overlay or (a.kind or (DIR if os.path.isdir(real) else FILE)) == FILE):  # a channel's kind is the profile's
        return "the role's", True
    if a.mode == "copy-on-write":
        return "a layer over " + (real if os.path.exists(real) or not a.source else "an empty one"), True
    if os.path.exists(real) or x.what is What.HOSTS:
        return real, a.mode == "read-write"
    return "empty", False


def shows(w, m):
    if m.how is How.NOTHING or m.source.startswith(str(w.top / "session")) and m.how is How.READ_ONLY:
        return "empty", False
    if m.how is How.LAYER:
        assert m.upper.startswith(w.store.path) and m.work == m.upper.replace("/upper/", "/work/")
        return "a layer over " + ("an empty one" if m.source.startswith(str(w.top / "session")) else m.source), True
    if m.source.startswith(w.store.path):
        return "the role's", True
    return m.source.replace("/./", "/"), m.how is not How.READ_ONLY


def test_at_random_what_shows_at_a_place_is_what_its_mode_says(tmp_path):
    """Where a mount is at it; where none is, nothing is asked of the host that is there, or it shows as it is."""
    n, held = collections.Counter(), collections.Counter()
    for seed, _, w, lines, more in each(tmp_path):
        p = w.plan(*lines, **more)
        v, role = Shown(tuple(p.mounts), (), str(w.state)), w.role(w.given(*lines, **{k: x for k, x in more.items() if k != "account"}))
        last = {x.asked.at: x for x in p.each if x.what not in (What.NOTHING, What.SHOWS, What.ELSEWHERE, What.REFUSED)}
        assert {m.at for m in p.mounts if not m.at.startswith("/run/")} == set(last), (seed, lines)
        for at, x in last.items():
            m = v.at(at)
            assert m is not None and m.at == at and shows(w, m) == says(w, x, role), (seed, lines, x, m)
            if x.what is What.STORE:
                directory, other = stored(x)
                assert m.directory == directory, (seed, lines, x, m)
                held["a store of another kind than is asked for"] += bool(other)
        for x in p.each:
            held["refused for a store that is a file"] += "/a/" in why(x) and "is a file, where a directory is wanted" in why(x)
            if x.what is What.NOTHING:
                assert (not x.asked.whose or role.native) if x.asked.another else not os.path.exists(x.source), (seed, lines, x)
            n[x.what] += 1
    assert set(n) == set(What) and min(n.values()) > 10 and len(held) == 2 and min(held.values()) > 20, (n, held)


def test_at_random_the_deeper_line_governs_in_whichever_order_they_were_said(tmp_path):
    n = 0
    for seed, rng, w, lines, more in each(tmp_path):
        mounts = [w.plan(*ls, **more).mounts for ls in (lines, rng.sample(lines, len(lines)))]
        shown = [{m.at: (m.how, m.source.rsplit("-", 1)[0], m.upper) for m in ms if not m.at.startswith("/run/")} for ms in mounts]
        assert shown[0] == shown[1], (seed, lines)
        for x in w.plan(*lines, **more).each:
            if x.what is What.SHOWS:  # the home does, and so nothing is bound above it
                n += 1
                assert not any(x.asked.at.startswith(m.at + "/") for m in mounts[0]), (seed, lines, x)
        for ms in mounts:
            assert all(a.at.count("/") <= b.at.count("/") for a, b in itertools.pairwise(m for m in ms if not m.at.startswith("/run/"))), (seed, lines)
    assert n > 10


def test_at_random_deciding_makes_nothing_and_reads_each_link_once(tmp_path, monkeypatch):
    read = collections.Counter()
    monkeypatch.setattr(links.os, "readlink", lambda p, real=os.readlink, **k: (read.update([p]), real(p, **k))[1])
    for seed, _, w, lines, more in each(tmp_path):
        c = w.given(*lines, **{k: x for k, x in more.items() if k != "account"})
        places, role, before = w.places(c), w.role(c), w.tree()
        read.clear()
        plan.planned(p := plan.Plan(Ways()), places, role, w.contract.base.path if more["account"] else "")
        assert max(read.values(), default=1) == 1, (seed, lines, read)
        assert w.tree() == before, (seed, lines)
        assert all(not os.path.lexists(m.path) for m in p.makes), (seed, lines)


def test_at_random_each_store_that_a_plan_names_goes_with_a_reset_of_its_key(tmp_path):
    n = 0
    for seed, _, w, lines, more in each(tmp_path):
        p = w.plan(*lines, **more)
        for x in p.each:
            a = x.asked
            own = [q for q in p.reads if q.asked is a]
            mine = [y for y in (x.store, *(y for q in own for y in (q.beside, q.upper)), *(m.work for m in p.mounts for q in own if q.upper and m.upper == q.upper)) if y]
            if not mine or a.scope == "run-scoped":  # a run's go with the run
                continue
            taken = {w.store.slot(at.whose, k, at.path) for at in reset.places(a.key, w.of) for kinds, _ in reset.KEPT for k in kinds}
            assert set(mine) <= taken, (seed, lines, a)
            n += len(mine)
    assert n > 500


def test_what_decides_can_make_nothing():
    """It asks the host by core/ways.py alone: of `os` neither has more than the names of paths, and neither knows what reads or writes."""
    for name in "plan", "base":
        tree = ast.parse(pathlib.Path(ROOT, "agent_sandbox/launch", name + ".py").read_text())
        used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "os"}
        paths = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Attribute) and n.value.attr == "path" and isinstance(n.value.value, ast.Name) and n.value.value.id == "os"}
        assert used <= {"path"} and paths <= {"dirname", "basename", "join"}
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert "open" not in called
        known = {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
        assert not known & {"files", "reads", "external", "shutil", "subprocess", "opened", "pathlib"}


def test_the_values_have_no_word_of_bwraps():
    assert Make("/x", DIR).text == "" and Asked("/x", "own").whose == ""
    text = pathlib.Path(ROOT, "agent_sandbox/launch/plan.py").read_text()
    assert "--bind" not in text and "--overlay-src" not in text and "--tmpfs" not in text
