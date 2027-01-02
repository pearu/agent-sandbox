"""What a launch does on the host (agent_sandbox/launch/made.py, #504, Stage 5a), by its whole question, asked as the engine asks it (launch/mounted.py's main): what is there afterwards, what bwrap is told, and what a refusal leaves. By
hand; with a path turned before each step; and over DRAWS hosts and lines drawn at random, one at a time at one place."""

import collections
import dataclasses
import json
import os
import pathlib
import random
import shutil
import stat

import pytest
from test_approval import nonroot
from test_launch_links import counting
from test_plan import drawn

from agent_sandbox.core import Refused, state_dir, stores
from agent_sandbox.core.files import own
from agent_sandbox.core.links import DIR, FILE, Link, Record, followed
from agent_sandbox.core.logins import Login
from agent_sandbox.core.opened import BELOW, IsLink, asbs, opened
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch.rows import row
from agent_sandbox.launch import given, made, mounted, pins, plan, reach, start
from agent_sandbox.launch.links import Told
from agent_sandbox.launch.plan import Make
from mounts_harness import mounting
from odd_names import NAMES
from plan_harness import World

DRAWS = 150


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def text(path):
    return pathlib.Path(path).read_text()


def bound(args, at):
    """The option and the source of the last mount AT a place, by bwrap's words."""
    return next((args[n - 2], args[n - 1]) for n in range(len(args) - 1, 1, -1) if args[n] == at and mounting(args[n - 2]))


def files(got):
    """The answer's files that the session's end takes away, but for the config channel's, which each of these launches has."""
    return [x for x in got["files"] if not x.endswith("/conf.json")]


def said(capfd):
    out, err = capfd.readouterr()
    assert out == ""
    return [x.removeprefix("agent-sandbox: ") for x in err.splitlines()]


# ---- each mode ----

@pytest.mark.parametrize("key, at, whose", [("docs", "~/.pr/docs", "docs"), ("~/d/", "~/d", "")])
@pytest.mark.parametrize("mode", ["own", "seed-only", "copy"])
def test_a_store_is_made_and_filled_and_bound_as_asbs(w, mode, key, at, whose):
    pathlib.Path(w.path(at), "in").mkdir(exist_ok=True)
    pathlib.Path(w.path(at), "in/f").write_text("the user's")
    store = w.store.slot(whose, mode, w.path(at))
    for _ in range(2):
        status, _, args = w.ask("%s = %s" % (key, mode))
        assert status == 0 and bound(args, w.path(at)) == ("--bind-own", store)
        assert os.listdir(store) == ([] if mode == "own" else ["in"]) and (mode == "own" or text(store + "/in/f") == "the user's")
        pathlib.Path(w.path(at), "in/f").write_text("the user's")
    pathlib.Path(w.path(at), "in/f").write_text("later")
    w.ask("%s = %s" % (key, mode))
    if mode != "own":
        assert text(store + "/in/f") == ("later" if mode == "copy" else "the user's")


def test_a_layer_has_its_directories_and_the_look_its_record(w):
    status, _, _ = w.ask("~/d/ = copy-on-write")
    slot = {k: w.store.slot("", k, w.path("~/d")) for k in ("upper", "work", "seen")}
    assert status == 0 and os.listdir(slot["upper"]) == os.listdir(slot["work"]) == [] and json.loads(text(slot["seen"])) == {}
    assert (w.top / "session/layers").read_text().split("\0")[:-1] == [w.path("~/d"), "judged", w.path("~/d"), slot["upper"], slot["work"]]


def test_what_is_on_record_is_what_each_channel_has_and_another_role_reads_it(w):
    pathlib.Path(w.path("~/.pr/docs/x")).write_text("the user's")
    assert w.ask("docs = own", role="b")[0] == 0
    rows = [x.split("\t") for x in text(w.other.path + "/record.tsv").splitlines()]
    store = w.other.slot("docs", "own", w.path("~/.pr/docs"))
    assert ["docs", "own", w.path("~/.pr/docs"), store] in rows and len(rows) == 7
    pathlib.Path(store, "f").write_text("b's")
    assert w.ask("docs = copy sandbox:@b")[0] == 0 and text(w.store.slot("docs", "copy", w.path("~/.pr/docs")) + "/f") == "b's"
    status, _, args = w.ask("~/.pr/docs/f = read-only sandbox:@b")
    assert status == 0 and bound(args, w.path("~/.pr/docs/f")) == ("--ro-bind-own", store + "/./f")


def test_a_seed_is_taken_once_the_other_role_has_one_and_is_kept_once_that_is_gone(w):
    """Until then the place is empty, but for where another channel's is, and no store is made that would stand in its way. What the role then has stays its own, whatever becomes of the other's."""
    at, theirs, its = w.path("~/.pr/docs"), w.other.slot("docs", "own", w.path("~/.pr/docs")), w.store.slot("docs", "seed-only", w.path("~/.pr/docs"))
    pathlib.Path(at, "x").write_text("the user's")
    w.of_b(("docs", "own", at, theirs))
    for _ in range(2):
        status, _, args = w.ask("docs = seed-only sandbox:@b")
        option, source = bound(args, at)
        assert status == 0 and option == "--ro-bind-own" and source.startswith(str(w.top / "session/")) and os.listdir(source) == ["in"] and not os.path.lexists(its)
    os.makedirs(theirs)
    pathlib.Path(theirs, "f").write_text("b's")
    assert w.ask("docs = seed-only sandbox:@b")[0] == 0 and text(its + "/f") == "b's"
    pathlib.Path(its, "g").write_text("its own")
    shutil.rmtree(theirs)
    status, _, args = w.ask("docs = seed-only sandbox:@b")
    assert status == 0 and bound(args, at) == ("--bind-own", its) and sorted(os.listdir(its)) == ["f", "g"] and text(at + "/x") == "the user's"


def test_a_copy_is_kept_whole_while_the_other_role_has_nothing_and_follows_it_again(w):
    at, theirs, its = w.path("~/.pr/docs"), w.other.slot("docs", "own", w.path("~/.pr/docs")), w.store.slot("docs", "copy", w.path("~/.pr/docs"))
    w.of_b(("docs", "own", at, theirs))
    for has in "1", "", "2":
        if has:
            os.makedirs(theirs)
            pathlib.Path(theirs, "f").write_text(has)
        status, _, args = w.ask("docs = copy sandbox:@b")
        assert status == 0 and bound(args, at) == ("--bind-own", its) and text(its + "/f") == (has or "1")
        if has:
            shutil.rmtree(theirs)


@pytest.mark.parametrize("mode", ["read-only", "copy", "seed-only"])
@pytest.mark.parametrize("below", ["inner = read-write", "inner = own", "~/.pr/docs/new/ = own"])
def test_a_place_below_an_empty_one_is_mounted_there_and_no_mount_is_of_the_users_directory(w, mode, below):
    """Where the other role has nothing: what lies below has its own mount, and nothing above it is fixed in the user's own."""
    at = w.path("~/.pr/docs")
    os.mkdir(at + "/in")
    w.of_b(("docs", "own", at, "~/none"))
    status, _, args = w.ask("docs = %s sandbox:@b" % mode, below)
    over = [args[n + 1] for n in range(len(args) - 2) if mounting(args[n]) and args[n + 2] == at]
    assert status == 0 and len(over) == 1 and over[0].startswith(str(w.top / "session/")) and bound(args, at + ("/new" if "new" in below else "/in"))
    assert set(os.listdir(over[0])) == {"in", *(["new"] if "new" in below else [])}  # bwrap makes no place in what shows read-only
    assert os.listdir(at) == ["in"]


@pytest.mark.parametrize("line", ["docs = read-only", "docs = read-only sandbox:@b"])
def test_the_places_below_an_empty_one_are_there_each_of_its_kind(w, line):
    """In the launch's own directory, and nothing of them in the home but what a line wants there."""
    at = w.path("~/.pr/docs")
    os.rmdir(at)
    w.of_b(("docs", "own", at, "~/none"))
    status, got, args = w.ask(line, "inner = own", "~/.pr/docs/new/d/ = own", "~/.pr/docs/f = own")
    _, empty = bound(args, at)
    assert status == 0 and os.path.isdir(empty + "/in") and os.path.isdir(empty + "/new/d") and os.path.isfile(empty + "/f") and not os.path.lexists(at) and not [x for x in got["files"] if x.startswith(empty)]


def test_below_what_stands_in_for_each_session_no_place_is_made(w):
    """A session that joins has its own there, over it, which would hide the place."""
    status, _, args = w.ask("docs = own join-scoped", "inner = own")
    assert status == 0 and os.listdir(bound(args, w.path("~/.pr/docs"))[1]) == []


def test_an_empty_place_makes_nothing_in_the_home_for_a_channel_that_is_made_there(w):
    w.of_b(("x", "own", "~/x", "/s"))
    status, _, args = w.ask("made = read-only sandbox:@b")
    assert status == 0 and bound(args, w.path("~/.made"))[0] == "--ro-bind-own" and not os.path.lexists(w.path("~/.made"))


def test_a_role_that_was_given_an_empty_place_has_nothing_for_another(w):
    pathlib.Path(w.path("~/.pr/docs/x")).write_text("the user's")
    (pathlib.Path(w.state) / "pr" / w.store.slug / "c").mkdir(parents=True)
    (pathlib.Path(w.state) / "pr" / w.store.slug / "c/record.tsv").write_text("x\town\t/x\t/s\n")
    assert w.ask("docs = read-only sandbox:@c", role="b")[0] == 0 and w.other.has(w.path("~/.pr/docs"), "native") == ""
    status, _, args = w.ask("docs = copy sandbox:@b")
    assert status == 0 and bound(args, w.path("~/.pr/docs"))[1].startswith(str(w.top / "session/"))


def test_a_link_at_the_users_path_is_no_source_of_an_empty_place(w, capfd):
    """It is judged as for a store of the role's own, and not as for the user's own, read-only."""
    os.rmdir(w.path("~/.pr/docs"))
    w.link("~/.pr/docs", "~/.ssh")
    w.of_b(("x", "own", "~/x", "/s"))
    own, empty = ((w.ask("docs = " + line)[0], [x for x in said(capfd) if "sandbox:@b" not in x]) for line in ("own", "read-only sandbox:@b"))
    assert own == empty


def test_a_file_of_the_roles_own_starts_from_the_template_and_so_does_a_seed_with_no_source(w):
    at = w.path("~/.pr/conf.json")
    for mode in "own", "seed-only":
        for _ in range(2):
            assert w.ask("conf = " + mode, role=mode)[0] == 0
        assert text(stores.Store(os.path.dirname(w.store.path) + "/" + mode, "pr", "", mode).slot("conf", mode, at)) == ('{"from": "template"}\n' if mode == "own" else "the user's")
    os.unlink(w.path("~/.conf.json"))
    assert w.ask("conf = seed-only")[0] == 0 and text(w.store.slot("conf", "seed-only", at)) == '{"from": "template"}\n'
    assert w.ask("conf = copy", role="b")[0] == 0 and text(w.other.slot("conf", "copy", at)) == ""


def test_a_source_that_is_missing_is_made_as_the_place_wants_it(w):
    old = os.umask(0o022)
    try:
        assert w.ask("made = read-only", "inner = copy-on-write")[0] == 0
        modes = [stat.S_IMODE(os.stat(w.path(x)).st_mode) for x in ("~/.made", "~/.pr/docs/in")]
        os.rmdir(w.path("~/.made"))
        assert w.ask("made = copy-on-write")[0] == 0
    finally:
        os.umask(old)
    assert modes == [0o700, 0o755] and stat.S_IMODE(os.stat(w.path("~/.made")).st_mode) == 0o755


def test_a_sessions_own_file_is_new_and_the_users_alone_and_never_written_over(tmp_path):
    """As a view is, and each file of the briefing."""
    at = tmp_path / "view"
    own(str(at), b"KEEP")
    assert at.read_bytes() == b"KEEP" and stat.S_IMODE(at.stat().st_mode) == 0o600
    (tmp_path / "l").symlink_to(tmp_path / "none")
    for path in at, tmp_path / "l":
        with pytest.raises(FileExistsError):
            own(str(path), b"other")
    assert at.read_bytes() == b"KEEP" and not (tmp_path / "none").exists()


FILTERED = "[channel:conf]\n{base}/other.json = outside:~/.conf.json filter:seen\n"
SEEN = "VIEWS = {'seen': lambda source, project: b'view of ' + source}\n"


def test_a_view_is_made_of_the_sources_bytes_and_the_project_and_is_what_is_read(w):
    w.on_disk(FILTERED, "VIEWS = {'seen': lambda source, project: b'%s of %s' % (source, project.encode())}\n")
    w.profile(FILTERED)
    store = w.store.slot("conf", "copy", w.path("~/.pr/other.json"))
    for source, want in ("the user's", "the user's of %s" % w.project), ("", " of %s" % w.project), (None, " of %s" % w.project):  # one that is not there is an empty one
        path = pathlib.Path(w.path("~/.conf.json"))
        path.unlink() if source is None else path.write_text(source)
        pathlib.Path(store).unlink(missing_ok=True)
        assert w.ask("conf = seed-only")[0] == 0
        store = w.store.slot("conf", "seed-only", w.path("~/.pr/other.json"))
        assert text(store) == want and stat.S_IMODE(os.stat(store).st_mode) == 0o600


def test_the_project_has_the_name_that_the_profiles_module_gives(w):
    more = "[channel:mine]\n{base}/p/{slug}/\n"
    w.on_disk(more)
    w.profile(more)
    status, _, args = w.ask("mine = copy")
    assert status == 0 and bound(args, w.path("~/.pr/p/slug"))


@pytest.mark.parametrize("code, why", [
    ("", "has no view 'seen', which filter:seen of its file names"), ("VIEWS = {'other': lambda *a: b''}\n", "has no view 'seen', which filter:seen of its file names"),
    ("VIEWS = {'seen': lambda *a: 1 / 0}\n", "the view 'seen' failed: ZeroDivisionError: division by zero"), ("VIEWS = {'seen': lambda *a: 7}\n", "the view 'seen' failed: TypeError: memoryview: a bytes-like object is required, not 'int'")])
def test_a_source_of_which_no_view_is_made_refuses_the_launch(w, code, why, capfd):
    """In one line; nothing of the source is in the store then."""
    w.on_disk(FILTERED, code)
    w.profile(FILTERED)
    status, _, args = w.ask("conf = copy")
    assert (status, args) == (1, None) and not os.path.lexists(w.store.slot("conf", "copy", w.path("~/.pr/other.json")))
    assert said(capfd)[-1] == "profile 'pr': %s/profiles/pr/profile.py: %s" % (w.top, why)


@pytest.mark.parametrize("by", ["l/session", "l/./session", "x/../l/session", "up/l/session"])
@pytest.mark.parametrize("mode", ["copy", "seed-only"])
def test_the_view_that_a_filter_makes_is_read_where_the_sessions_directory_is_by_a_link(w, mode, by):
    """The way to it is the user's, as a variable of theirs may have it; the view is a file of asb's own there."""
    w.on_disk(FILTERED, SEEN)
    w.profile(FILTERED)
    (w.top / "x").mkdir()
    (w.top / "l").symlink_to(w.top)
    (w.top / "up").symlink_to(w.top)
    assert w.ask("conf = " + mode, by="%s/%s" % (w.top, by))[0] == 0 and text(w.store.slot("conf", mode, w.path("~/.pr/other.json"))) == "view of the user's"


@pytest.mark.parametrize("by", ["l/session", "/l/session", "x/.././l/session"])
def test_the_empty_one_where_another_mount_shows_is_made_where_the_sessions_directory_is_by_a_link(w, by):
    """A channel's place that a declaration takes over, with no store of the channel's yet: the stand-in for it is a file of asb's own there too."""
    (w.top / "x").mkdir()
    (w.top / "l").symlink_to(w.top)
    status, _, args = w.ask("docs = copy", "~/.pr/docs/ = own", by="%s/%s" % (w.top, by))
    assert status == 0 and str(w.top / "session/connect/@hidden/0") in args and os.listdir(w.top / "session/connect/@hidden") == ["0"]


@pytest.mark.parametrize("mode", ["copy", "seed-only"])
@pytest.mark.parametrize("step", ["opens", "read"])
def test_a_source_with_a_filter_that_becomes_a_link_gives_nothing_of_where_it_leads(w, mode, step, monkeypatch, capfd):
    """Before it is opened the launch is refused; after that the filter sees what was judged."""
    w.on_disk(FILTERED, "VIEWS = {'seen': lambda source, project: source}\n")
    w.profile(FILTERED)
    pathlib.Path(w.path("~/o/secret")).write_text("another's")
    turning(monkeypatch, step, lambda: turn(w, "~/.conf.json", "~/o/secret"))
    status, store = w.ask("conf = " + mode)[0], w.store.slot("conf", mode, w.path("~/.pr/other.json"))
    if step == "read":
        assert status == 0 and text(store) == "the user's"
    else:
        assert status and "~/.conf.json became a symbolic link while this launch looked at it" in said(capfd)[-1] and not os.path.lexists(store)


def test_what_is_said_of_a_copys_file_names_the_key_the_command_and_not_the_vendors(w, capfd):
    more = "[channel:v]\n{base}/v/ = vendor:synced/\n"
    w.on_disk(more)
    w.profile(more)
    for d in "~/d/f", "~/.pr/v/synced/f", "~/.pr/v/g":
        os.makedirs(os.path.dirname(w.path(d)), exist_ok=True)
        pathlib.Path(w.path(d)).write_text("one")
    lines = "~/d/ = copy", "v = copy"
    assert w.ask(*lines)[0] == 0
    for whose, at, f in ("", "~/d", "f"), ("v", "~/.pr/v", "synced/f"), ("v", "~/.pr/v", "g"):
        pathlib.Path(w.store.slot(whose, "copy", w.path(at)), f).write_text("the role's")
        pathlib.Path(w.path(at), f).write_text("two")
    capfd.readouterr()
    assert w.ask(*lines)[0] == 0
    assert [x for x in said(capfd) if "kept" in x] == ["connect: %s: kept this sandbox's '%s'; your own copy of it has changed since. To take yours instead: asb --reset %s pr" % (k, f, k) for k, f in (("~/d/", "f"), ("v", "g"))]


def test_what_is_said_of_a_layers_file_is_not_of_the_vendors(w, capfd):
    more = "[channel:v]\n{base}/v/ = vendor:synced/\n"
    w.on_disk(more)
    w.profile(more)
    for f in "synced/f", "g":
        os.makedirs(os.path.dirname(w.path("~/.pr/v/" + f)), exist_ok=True)
        pathlib.Path(w.path("~/.pr/v/" + f)).write_text("one")
    assert w.ask("v = copy-on-write")[0] == 0
    upper = w.store.slot("v", "upper", w.path("~/.pr/v"))
    os.mkdir(upper + "/synced")
    for text_ in "the role's", "two":
        for f in "synced/f", "g":
            pathlib.Path(upper if text_ != "two" else w.path("~/.pr/v"), f).write_text(text_)
        capfd.readouterr()
        assert w.ask("v = copy-on-write")[0] == 0
    assert [x for x in said(capfd) if "has its own" in x] == ["connect: v: this sandbox has its own 'g' and your copy of it has changed since. The sandbox goes on using its own. To take yours: asb --reset v pr"]


# ---- a place that is missing in what the role is given read-only ----

@pytest.mark.parametrize("where", ["the project", "a line", "an approved link's target"])
@pytest.mark.parametrize("key, kind", [("no/deep/", DIR), ("no/x", FILE)])
def test_a_place_that_is_missing_where_the_host_shows_read_only_is_made(w, where, key, kind):
    """bwrap cannot. The directory stays, and the file is one that goes at the session's end."""
    if where == "the project":
        lines, top = ["project = read-only"], "."
    elif where == "a line":
        lines, top = ["~/d/ = read-only"], "~/d"
    else:
        w.link("./l", "~/../ext/d".replace("~/..", str(w.top)))
        w.approve("./l", "read-only")
        lines, top = ["./l/ = read-only"], "./l"
    status, got, args = w.ask(*lines, "%s/%s = own" % (top, key))
    at = os.path.realpath(w.path(top)) + "/" + key.rstrip("/")
    assert status == 0 and (os.path.isdir if kind == DIR else os.path.isfile)(at) and bound(args, at)[0] == "--bind-own"
    assert files(got) == ([] if kind == DIR else [at])
    status, got, _ = w.ask(*lines, "%s/%s = own" % (top, key))  # the next launch, or one beside it
    assert status == 0 and files(got) == [] and got["maybe"] == ([] if kind == DIR else [at])


@nonroot
def test_a_launch_that_a_read_refuses_leaves_nothing_in_the_users_directories(w, capfd):
    """A file deep in a source, say, that cannot be read: a place that was made for a mount would stay there, as the user's own."""
    pathlib.Path(w.path("~/o/in/f")).write_text("x")
    os.chmod(w.path("~/o/in/f"), 0)
    before = sorted(os.listdir(w.path("~/d")))
    try:
        assert w.ask("~/d/ = read-only", "~/d/no/x = own", "~/d/no/deep/ = own", "~/o/ = seed-only")[0] and "could not be copied" in said(capfd)[-1]
    finally:
        os.chmod(w.path("~/o/in/f"), 0o600)
    assert sorted(os.listdir(w.path("~/d"))) == before


@nonroot
def test_a_source_that_is_made_for_the_user_is_not_there_either(w, capfd):
    pathlib.Path(w.path("~/o/in/f")).write_text("x")
    os.chmod(w.path("~/o/in/f"), 0)
    try:
        assert w.ask("made = read-only", "~/o/ = seed-only")[0] and "could not be copied" in said(capfd)[-1]
    finally:
        os.chmod(w.path("~/o/in/f"), 0o600)
    assert not os.path.lexists(w.path("~/.made"))


@nonroot
@pytest.mark.parametrize("how", ["the next one cannot be made", "a pin cannot be made", "Ctrl-C"])
def test_a_file_that_was_made_for_a_place_goes_again_where_the_launch_ends_before_the_engine_knows_of_it(w, how, monkeypatch):
    """A later launch would take it for the user's, and leave it there for good."""
    (w.project / "sub/in").mkdir()
    lines = ["~/d/ = read-only", "~/d/x = own", *(["~/o/ = read-only", "~/o/in/x = own"] if how.startswith("the next") else ["./sub/in/no/x = own"])]
    closed = pathlib.Path(w.path("~/o/in" if how.startswith("the next") else "./sub/in"))
    if how == "Ctrl-C":
        def interrupted(*_):
            assert os.path.exists(w.path("~/d/x"))
            raise KeyboardInterrupt
        monkeypatch.setattr(made, "recorded", interrupted)
        with pytest.raises(KeyboardInterrupt):
            w.ask(*lines)
    else:
        os.chmod(closed, 0o500)
        try:
            assert w.ask(*lines)[0] == 1
        finally:
            os.chmod(closed, 0o700)
    assert not os.path.lexists(w.path("~/d/x")) and not os.path.lexists(w.path("~/o/in/x"))


@pytest.mark.parametrize("preset", ["shared", "native"])
@pytest.mark.parametrize("line, key, below, kind", [("docs = read-only sandbox:@b", "", "in", DIR), ("~/.pr/docs/ = read-only sandbox:@b", "", "in", DIR), ("~/.pr/docs/ = read-only sandbox:@b", "~/.pr/docs/no/x = own", "no/x", FILE)])
@pytest.mark.parametrize("what", ["nothing", "a link to nothing", "a link to a directory"])
def test_nothing_is_made_in_another_roles_store_and_no_link_of_its_is_taken_away(w, what, line, key, below, kind, preset, capfd):
    """A place that is missing there, a channel's or a line's, refuses the launch before anything is made: that store is read and never written."""
    if preset == "native" and (line.startswith("docs") or what == "a link to a directory"):
        return  # a channel's other role's store is not bound there; and through a link that leads somewhere nothing is made
    store = w.path("@b/docs/own/x")
    os.makedirs(store + ("/no" if key else ""))
    if what != "nothing":
        os.symlink(w.path("~/none" if what == "a link to nothing" else "~/o"), store + "/" + below)
    w.of_b(("docs", "own", "~/.pr/docs", store))
    if below == "no/x":
        os.mkdir(store + "/in")
    w.on_disk()
    before = w.tree_modes()
    status, _, args = w.ask(line, *filter(None, [key]), preset=preset)
    assert status == 1 and args is None and w.tree_modes() == before
    place, its = "~/.pr/docs/" + below, "directory" if kind == DIR else "file"
    has = "no such " + its if what == "nothing" or preset == "native" else "a symbolic link"
    assert said(capfd)[-1].startswith("connect: %s has its place in ~/.pr/docs, which shows another role's store, and that store has %s at %s. asb writes nothing" % (place, has, w.path(store).replace(str(w.home), "~") + "/" + below))


def test_a_place_that_another_roles_store_has_is_mounted_on(w):
    store = w.path("@b/docs/own/x")
    os.makedirs(store + "/in")
    w.of_b(("docs", "own", "~/.pr/docs", store))
    assert w.ask("docs = read-only sandbox:@b", "inner = own")[0] == 0 and os.listdir(store + "/in") == []


@pytest.mark.parametrize("path", ["state", "state/", "x//state", "x/./state", "x/state/./.", "x/y/../state", "x/up/../state"])
def test_the_state_directory_may_be_reached_through_a_link_however_it_is_written(w, path):
    """A variable of the user's may end in a slash, or have a part that is a dot: what is below a store has another mark."""
    (w.top / "x").mkdir()
    (w.top / "far/sub").mkdir(parents=True)
    (w.top / "x/y").mkdir()
    (w.top / "x/up").symlink_to(w.top / "far/sub")  # what is above it is not x
    for at in "state", "x/state", "far/state":
        (w.top / at).symlink_to(w.top / "far")
    store = state_dir({"XDG_STATE_HOME": "%s/%s" % (w.top, path)}) + "/pr/s/b/docs/own/x"
    assert BELOW not in store
    os.makedirs(store + "/s")
    for source in store, store + BELOW + "s":
        fd = opened(source, (str(w.home), str(w.project), asbs(source)))
        assert fd is not None and os.path.samestat(os.fstat(fd), os.stat(source))
        os.close(fd)
    os.rename(store + "/s", store + "/t")
    os.symlink("t", store + "/s")
    with pytest.raises(IsLink):
        opened(store + BELOW + "s", (str(w.home), str(w.project), asbs(store + BELOW + "s")))


@pytest.mark.parametrize("path", ["/x/l/.", "/x/l/./.", "/x/./l/", "/x//y/../l"])
def test_what_the_engine_hands_down_of_asbs_own_is_written_plain_and_what_is_below_a_store_is_marked(w, path):
    """The engine has the state directory as the user's variable has it, which may have the mark in it."""
    it = mounted.Launch.__new__(mounted.Launch)
    it.told = Told("/h", "/p", ("/x/l/agent-sandbox",), {})
    assert BELOW not in it.written(path + "/agent-sandbox/keeper") and it.written("/x/l/agent-sandbox/b/own/s" + BELOW + "in") == "/x/l/agent-sandbox/b/own/s" + BELOW + "in"


@pytest.mark.parametrize("mode", ["copy", "seed-only", "copy-on-write", "read-only"])
@pytest.mark.parametrize("source", ["~/z", "~/./z", "~//z", "~/z/.", "~/z/./.", "~/d/../z"])
def test_a_source_of_the_profiles_is_read_through_an_approved_link_however_it_is_written(w, source, mode):
    """Its spelling is that of a variable of the user's, say. A part of it that is a dot is no mark of the plan's."""
    more = "[channel:z]\n{base}/z/ = outside:%s links:yes\n" % source
    w.on_disk(more)
    w.profile(more)
    w.link("~/z", "~/o")
    pathlib.Path(w.path("~/o/in/f")).write_text("x")
    Record(str(w.project), str(w.home)).add(Link(w.path("~/.pr/z"), *followed(w.path(source)), DIR, mode))
    status, _, args = w.ask("z = " + mode)
    assert status == 0
    if mode == "read-only":
        assert bound(args, w.path("~/.pr/z")) == ("--ro-bind-judged", w.path("~/o"))
    elif mode != "copy-on-write":
        assert text(w.store.slot("z", mode, w.path("~/.pr/z")) + "/in/f") == "x"


def test_another_roles_store_is_read_where_the_state_directory_is_a_link(w):
    """What is read of it is opened as it is written, the store and the rest: the way to the store is the user's."""
    os.makedirs(w.other.path + "/docs/own/x/s")
    pathlib.Path(w.other.path + "/docs/own/x/s/f").write_text("b's")
    w.of_b(("docs", "own", "~/.pr/docs", "@b/docs/own/x"))
    os.rename(w.state, w.top / "far")
    w.state.symlink_to(w.top / "far")
    for mode in "copy", "seed-only":
        assert w.ask("~/.pr/docs/s/ = %s sandbox:@b" % mode)[0] == 0 and text(w.store.slot("", mode, w.path("~/.pr/docs/s")) + "/f") == "b's"


@pytest.mark.parametrize("mode", ["copy", "seed-only"])
def test_one_source_that_is_read_twice_is_whole_each_time(w, mode):
    pathlib.Path(w.path("~/o/in/f")).write_text("x")
    assert w.ask("~/f = " + mode, "~/x = %s outside:~/f" % mode, "~/y/ = %s outside:~/o" % mode, "~/o/ = " + mode)[0] == 0
    assert [text(w.store.slot("", mode, w.path(at)) + more) for at, more in (("~/f", ""), ("~/x", ""), ("~/y", "/in/f"), ("~/o", "/in/f"))] == ["the user's"] * 2 + ["x"] * 2


@nonroot
@pytest.mark.parametrize("refused", [False, True])
def test_no_opening_is_left_whether_the_launch_starts_or_is_refused(w, refused):
    """The tests are one process, and there `select` takes no descriptor beyond 1,023."""
    pathlib.Path(w.path("~/o/in/f")).write_text("x")
    os.chmod(w.path("~/o/in/f"), 0 if refused else 0o600)
    lines = "~/d/ = copy", "~/f = seed-only", "~/o/ = seed-only", "docs = copy-on-write", "~/x/ = copy outside:~/d"
    w.ask("~/z = own")
    before = len(os.listdir("/proc/self/fd"))
    try:
        assert bool(w.ask(*lines)[0]) is refused and len(os.listdir("/proc/self/fd")) == before
    finally:
        os.chmod(w.path("~/o/in/f"), 0o600)


def test_nothing_is_made_where_bwrap_can(w):
    status, got, _ = w.ask("./no/deep/x = own", "~/new/y = own")
    assert status == 0 and files(got) == [w.path("./no/deep/x")] and os.listdir(w.path("./no/deep")) == []  # a pin's directory, and the file is bwrap's to make


def test_a_link_that_nobody_approved_makes_nothing_in_what_is_read_only(w, capfd):
    """Another role may have left it, in the project that it writes, to a directory that this one only reads."""
    w.link("./a", "~/d")
    before = w.tree()
    status, _, args = w.ask("project = read-only", "~/d/ = read-only", "./a/b/ = own")
    assert status and args is None and "leads through a symbolic link to ~/d/b, which is not there" in said(capfd)[-1]
    assert not os.path.exists(w.path("~/d/b")) and {k: v for k, v in w.tree().items() if k in before and "/d" in k} == {k: v for k, v in before.items() if "/d" in k}


@pytest.mark.parametrize("to", ["none/x", "home/away"])
def test_a_link_out_of_what_the_role_has_takes_its_own_place_with_it_and_nothing_is_made_on_the_host(w, to):
    """As in a project that is read-write: inside, the store is where the link leads."""
    to = str(w.top / to)
    w.link("./new", to)
    status, got, args = w.ask("project = read-only", "./new = own")
    assert status == 0 and bound(args, w.path(to))[0] == "--bind-own" and files(got) == [] and not os.path.lexists(w.path(to))


# ---- the places that bwrap makes, and those of another launch ----

def test_a_file_that_bwrap_will_make_is_the_sessions_and_one_that_is_there_may_be_anothers(w):
    pathlib.Path(w.path("~/.pr/cache")).mkdir()
    status, got, _ = w.ask("hist = own", "docs = own")
    assert status == 0 and got["files"] == [w.path(x) for x in ("~/.pr/conf.json", "~/.pr/cache/hist.md")] and got["maybe"] == [w.path("~/.pr/NOTE.md")]


def test_under_an_account_a_place_is_in_its_directory_but_below_an_entry_of_the_bases(w):
    acct = w.account.directory
    os.makedirs(acct)
    os.mkdir(w.path("~/.pr/cache"))
    pathlib.Path(w.path("~/.pr/settings")).write_text("the user's")
    status, got, _ = w.ask("hist = own", account=w.account)
    assert status == 0 and set(got["files"]) == {acct + "/conf.json", acct + "/settings", acct + "/NOTE.md", w.path("~/.pr/cache/hist.md")} and got["maybe"] == []


# ---- an account ----

def test_an_accounts_directory_gets_the_bases_links_and_loses_what_is_stale(w):
    acct = pathlib.Path(w.account.directory)
    acct.mkdir(parents=True)
    w.link("~/.pr/new", "/none")
    w.link("~/.pr/covered", "~/d")
    (acct / "covered").mkdir()
    (acct / "stale").symlink_to("/none")
    os.mkdir(w.path("~/.pr/stale"))
    for _ in range(2):
        status, _, args = w.ask(account=w.account)
        assert status == 0 and os.readlink(acct / "new") == "/none" and os.readlink(acct / "covered") == w.path("~/d") and not os.path.lexists(acct / "stale")
        assert bound(args, w.path("~/.pr")) == ("--bind-own", str(acct)) and bound(args, w.path("~/.pr/stale")) == ("--bind-judged", w.path("~/.pr/stale"))


@pytest.mark.parametrize("same", [True, False])
def test_a_link_that_another_launch_has_made_meanwhile(tmp_path, same):
    m = made.Maker(made.Of(str(tmp_path), (str(tmp_path),), False, "", "", str, lambda *a: False))
    (tmp_path / "x").symlink_to("/t" if same else "/other")
    if same:
        m.again((), {str(tmp_path / "x"): "/t"})
    else:
        with pytest.raises(Refused) as e:
            m.again((), {str(tmp_path / "x"): "/t"})
        assert "could not be made: File exists" in e.value.messages[0]


def test_what_a_profile_shows_comes_with_the_base(w, capfd):
    (w.home / "t").write_text("x")
    w.adds(shown={w.path("~/d"): w.path("~/d"), w.path("~/t"): w.path("~/.pr/s")})
    status, got, args = w.ask()
    n = [[r[2] for r in zip(args, args[1:], args[2:]) if mounting(r[0])].index(x) for x in (w.path("~/.pr"), w.path("~/d"), w.path("~/.pr/s"), str(w.project))]
    assert status == 0 and n == sorted(n) and bound(args, w.path("~/d")) == ("--ro-bind-judged", w.path("~/d")) and bound(args, w.path("~/.pr/s")) == ("--ro-bind-judged", w.path("~/t")) and w.path("~/.pr/s") in got["files"]
    w.adds(shown={w.path("~/none"): "/put"})
    assert w.ask()[0] == 1 and said(capfd)[-1] == "profile 'pr': '%s', which it shows read-only, does not exist" % w.path("~/none")


def test_what_a_profile_shows_is_bound_from_where_it_leads(w):
    w.link("~/s", "~/d")
    w.adds(shown={w.path("~/s"): w.path("~/s")})
    status, _, args = w.ask()
    assert status == 0 and bound(args, w.path("~/s")) == ("--ro-bind-judged", w.path("~/d"))


def test_what_a_profile_shows_through_a_link_that_a_role_can_have_made_is_refused(w, capfd):
    """One that stood there before the launch: no line shows it to a person who could be asked. One of the user's own is followed, in the home or above it."""
    def shows(path, **more):
        w.adds(shown={w.path(path): w.path("~/put")})
        return w.ask(**more)[0]
    w.link("~/o/l", "~/d")
    w.link("~/d/in/up", "~/o")
    for path, link, to in ("~/o/l", "~/o/l", "~/d"), ("~/o/l/in", "~/o/l", "~/d"), ("~/d/in/up/in", "~/d/in/up", "~/o"):
        assert shows(path) == 1
        assert said(capfd)[-1] == "profile 'pr': '%s', which it shows read-only, is reached through a symbolic link that a sandbox may have made (%s -> %s). Remove the link, or have the profile name where it leads. Refusing to launch" % tuple(map(w.path, (path, link, to)))
    assert shows("~/o/l", preset="native") == 0
    w.link("~/.gnupg", "~/o/in")  # a directory that holds a protected place by where it leads, and then one that does by its name
    assert shows("~/o/l") == 1 and "is reached through a symbolic link" in said(capfd)[-1]
    os.makedirs(w.path("~/.config"), exist_ok=True)
    w.link("~/.config/l", "~/d")
    assert shows("~/.config/l") == 0
    assert shows(next(x.path for x in os.scandir("/usr/bin") if x.is_symlink() and x.is_file())) == 0


def test_a_profile_shows_nothing_that_no_sandbox_is_given_but_the_roles_own(w, capfd):
    (w.home / ".ssh").mkdir()
    for path in "~/.ssh", "~/.local/state", "~", "@b":
        os.makedirs(w.path(path), exist_ok=True)
        w.adds(shown={w.path(path): "/put"})
        assert w.ask()[0] == 1 and "profile 'pr': refusing to show '%s' read-only (" % w.path(path) in said(capfd)[-1], path
        assert w.ask(preset="native")[0] == 0
    os.makedirs(w.path("~/.local/bin"))  # what is read there is no harm
    os.makedirs(w.path("@a/own"))
    w.adds(shown={w.path("~/.local/bin"): w.path("~/.local/bin"), w.path("@a/own"): w.path("@a/own")})
    status, _, args = w.ask()
    assert status == 0 and bound(args, w.path("@a/own"))[0] == "--ro-bind-own"


def test_the_roles_own_directory_is_asbs_to_show_whatever_links_lead_to_it(w):
    """Its user can change no line of a profile that asb ships, and every store of the role's is reached so too: `~/.local` a link, and `state` in it a second."""
    for a, b in ("~/disk/local", "~/.local"), ("~/disk/state", "~/disk/local/state"):
        os.makedirs(w.path(a), exist_ok=True)
        w.link(b, a)
    os.makedirs(w.path("@a/own"))
    w.adds(shown={w.path("@a/own"): "/put"})
    assert w.ask()[0] == 0


def test_an_agent_that_is_named_by_its_path_is_judged_where_it_led(w, capfd):
    for f in ".ssh/run", ".local/bin/tool", "o/tool", ".local/state/agent-sandbox/other/install/1/tool", ".local/state/agent-sandbox/other/run/tool":
        pathlib.Path(w.path("~/" + f)).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(w.path("~/" + f)).touch(0o755)
    for f, status in (".ssh/run", 1), (".local/state/agent-sandbox/other/run/tool", 1), (".local/bin/tool", 0), ("o/tool", 0), (".local/state/agent-sandbox/other/install/1/tool", 0):
        path = w.path("~/" + f)
        got, _, args = w.ask(agent=(path, ""))
        out = said(capfd)
        assert got == status and (bound(args, path)[0].startswith("--ro-bind-") if not status else "refusing '~/%s' as the agent (" % f in out[-1]), f
    status, _, args = w.ask(agent=(w.path("~/.ssh/run"), ""), preset="native")
    assert status == 0 and w.path("~/.ssh/run") not in args  # the home has it


def test_no_file_of_the_systems_is_a_place_that_a_sessions_end_takes_away(w):
    """The bundle's, say, which is there and has the session's own over it."""
    _, got, args = w.ask(proxy=("proxy", "8888", "0", "0", "0", "0"))
    assert any(x.endswith("/ca-bundle.crt") for x in args) and not [x for x in (*got["files"], *got["maybe"]) if x.startswith(("/etc", "/usr"))]


# ---- native ----

def test_under_native_the_list_is_what_was_decided_and_nothing_is_judged_or_on_record(w):
    w.link("~/l", "~/d")
    p = w.plan("~/l/ = read-write", "~/d/ = copy", preset="native")
    base = w.based(preset="native")[0]
    status, got, args = w.ask("~/l/ = read-write", "~/d/ = copy", preset="native")
    tree = ["--bind", str(w.project), str(w.project)]
    true = os.path.realpath("/bin/true")
    want = [*(x for m in base.mounts for x in row(m, p.ways).words), "--ro-bind", true, true, *tree, *(x for m in p.mounts for x in row(m, p.ways).words)]
    assert status == 0 and args[-len(want):] == got["list"][-len(want):] == want and not os.path.exists(w.view)
    assert os.path.isdir(w.store.slot("", "copy", w.path("~/d"))) and os.path.isfile(w.store.path + "/record.tsv")


@pytest.mark.parametrize("mode", ["copy", "seed-only"])
def test_under_native_a_source_that_is_a_link_is_copied_from_where_it_leads(w, mode):
    """A channel's, and a line's: nobody is asked about it."""
    pathlib.Path(w.path("~/o/f")).write_text("the user's")
    os.rmdir(w.path("~/.pr/docs"))
    w.link("~/.pr/docs", "~/o")
    w.link("~/l", "~/o")
    assert w.ask("docs = " + mode, "~/l/ = " + mode, preset="native")[0] == 0
    assert [text(w.store.slot(whose, mode, w.path(at)) + "/f") for whose, at in (("docs", "~/.pr/docs"), ("", "~/l"))] == ["the user's"] * 2


def test_under_an_account_a_directory_of_a_channels_that_is_missing_behind_a_link_of_the_bases_refuses_the_launch(w, capfd):
    """The account's directory lies over the base there, so the place is wanted. With no account the base shows the link as it is, and nothing is bound."""
    os.rmdir(w.path("~/.pr/docs"))
    w.link("~/.pr/docs", "~/gone/docs")
    assert w.ask("docs = read-write")[0] == 0
    capfd.readouterr()
    assert w.ask("docs = read-write", account=w.account)[0] == 1 and not os.path.lexists(w.path("~/gone"))
    assert said(capfd)[0].startswith("connect: ~/.pr/docs (the docs channel) is reached through the symbolic link ~/.pr/docs -> %s, and" % w.path("~/gone/docs"))


# ---- for the sessions that join, and for the briefing ----

def test_for_the_sessions_that_join(w):
    status, got, args = w.ask("~/o/ = copy join-scoped", "~/d/ = copy-on-write join-scoped", "~/x = own join-scoped")
    names = [stores.flat(w.path(x)) for x in ("~/o", "~/d", "~/x")]
    assert status == 0 and got["joins"] == [DIR, names[0], w.path("~/o"), w.path("~/o"), "", DIR, names[1], w.path("~/d"), "-", "1", FILE, names[2], w.path("~/x"), "-", ""]
    assert bound(args, "/run/agent-sandbox-stage") == ("--bind-own", w.store.path + "/@join-stage") and bound(args, "/run/agent-sandbox-lower/1") == ("--ro-bind-judged", w.path("~/d")) and os.path.isdir(w.store.path + "/@join")


# ---- a path that is turned while the launch looks ----

def turning(monkeypatch, step, does):
    """DOES is done right before the executor's STEP."""
    of, name = (made, step) if hasattr(made, step) else (made.Maker, step)
    real = getattr(of, name)
    left = [does]

    def turned(*a, **k):
        while left:
            left.pop()()
        return real(*a, **k)
    monkeypatch.setattr(of, name, turned)


def turn(w, path, to):
    os.rename(w.path(path), w.path(path) + ".was")
    w.link(path, to)


@pytest.mark.parametrize("line", ["~/d/ = seed-only", "~/d/ = copy", "~/d/ = copy-on-write", "~/d/in/ = copy", "docs = copy"])
def test_a_source_that_became_a_link_refuses_the_launch_with_nothing_made(w, monkeypatch, line, capfd):
    pathlib.Path(w.path("~/o/secret")).write_text("another's")
    at = "~/.pr/docs" if line.startswith("docs") else "~/d"
    turning(monkeypatch, "opens", lambda: turn(w, at, "~/o"))
    status, _, args = w.ask(line)
    assert status and args is None and any("%s became a symbolic link while this launch looked at it" % at in x for x in said(capfd))
    assert not os.path.exists(w.store.path)


@pytest.mark.parametrize("line", ["~/d/ = seed-only", "~/d/ = copy"])
def test_a_source_that_is_turned_once_it_is_open_gives_what_was_judged(w, monkeypatch, line):
    pathlib.Path(w.path("~/d/f")).write_text("judged")
    pathlib.Path(w.path("~/o/f")).write_text("another's")
    turning(monkeypatch, "read", lambda: turn(w, "~/d", "~/o"))
    assert w.ask(line)[0] == 0 and text(w.store.slot("", line.split()[2], w.path("~/d")) + "/f") == "judged"


@pytest.mark.parametrize("what", ["a place in the project", "a source that is made"])
def test_nothing_is_made_below_a_directory_that_became_a_link(w, monkeypatch, what, capfd):
    lines, at = (["project = read-only", "./sub/no/ = own"], "./sub") if what == "a place in the project" else (["inner = copy-on-write"], "~/.pr/docs")
    turning(monkeypatch, "make" if what == "a place in the project" else "read", lambda: turn(w, at, "~/o"))
    status, _, args = w.ask(*lines)
    assert status and args is None and sorted(os.listdir(w.path("~/o"))) == ["f", "in"] and any("became a symbolic link" in x for x in said(capfd))
    assert not os.path.exists(w.store.path + "/record.tsv")


@pytest.mark.parametrize("what", ["a link to a directory", "a directory"])
def test_what_stands_at_a_name_that_was_missing_a_moment_ago(w, monkeypatch, what, capfd):
    """Another launch may have made that directory; and another role may have put a link there, which is not followed."""
    real, far = os.mkdir, w.path("~/o/in")

    def turned(name, mode=0o777, *, dir_fd=None):
        if name == "new" and what == "a directory":
            real(name, mode, dir_fd=dir_fd)
        elif name == "new":
            os.symlink(far, name, dir_fd=dir_fd)
        real(name, mode, dir_fd=dir_fd)  # so something is there
    w.on_disk()
    monkeypatch.setattr(os, "mkdir", turned)
    status, _, args = w.ask("project = read-only", "./new/x/ = own")
    if what == "a directory":
        assert status == 0 and os.listdir(w.path("./new/x")) == []
    else:
        assert status == 1 and args is None and os.listdir(far) == [] and said(capfd)[-1] == "connect: ./new/x could not be made: Not a directory. Refusing to launch".replace(".", str(w.project), 1)


def test_in_a_directory_that_is_gone_nothing_is_done_nor_in_the_one_that_the_launch_is_in(tmp_path, monkeypatch):
    """No directory to work in is the current one, for the system: the project, with the same names in it."""
    m = made.Maker(made.Of(str(tmp_path), (str(tmp_path),), False, "", "", str, lambda *a: False))
    (tmp_path / "proj/x").mkdir(parents=True)
    (tmp_path / "proj/l").symlink_to("/t")
    monkeypatch.chdir(tmp_path / "proj")
    ways, gone = Ways(), str(tmp_path / "gone/%s")
    for does in lambda: m.pins([pins.Make(gone % "y", 0o700)]), lambda: m.again([gone % "x"], {}), lambda: m.again([gone % "l"], {}), lambda: m.again([], {gone % "y": "/t"}), lambda: m.cover({gone % "l": DIR}, ways):
        with pytest.raises(Refused) as e:
            does()
        assert "/gone is gone since this launch looked at it" in e.value.messages[0]
        assert sorted(os.listdir(".")) == ["l", "x"] and os.readlink("l") == "/t"


def test_what_another_launch_on_the_account_took_away_meanwhile_is_no_fault(tmp_path):
    made.Maker(made.Of(str(tmp_path), (str(tmp_path),), False, "", "", str, lambda *a: False)).again([str(tmp_path / "x")], {str(tmp_path / "y"): "/t"})
    assert os.listdir(tmp_path) == ["y"]


@nonroot
def test_a_store_that_was_seeded_is_let_be_whatever_its_source_is_by_now(w):
    """The source is not opened for it, so one that cannot be read refuses nothing; and a file that the role has emptied does not start again."""
    os.unlink(w.path("~/.conf.json"))
    lines = "~/f = seed-only", "conf = seed-only"
    assert w.ask(*lines)[0] == 0
    store = w.store.slot("conf", "seed-only", w.path("~/.pr/conf.json"))
    pathlib.Path(store).write_text("")
    os.chmod(w.path("~/f"), 0)
    try:
        assert w.ask(*lines)[0] == 0 and text(store) == "" and text(w.store.slot("", "seed-only", w.path("~/f"))) == "the user's"
    finally:
        os.chmod(w.path("~/f"), 0o600)


@pytest.mark.parametrize("part", ["/s", "/s/in"])
def test_what_is_below_another_roles_store_is_opened_through_no_link_of_that_roles(w, monkeypatch, part, capfd):
    """That role runs, and turns a part of the way: before the read of it, and before bwrap has it."""
    store = w.path("@b/docs/own/x")
    os.makedirs(store + "/s/in")
    w.of_b(("docs", "own", "~/.pr/docs", store))
    turning(monkeypatch, "opens", lambda: turn(w, "@b/docs/own/x" + part, "~/o"))
    assert w.ask("~/.pr/docs/s/in/ = copy sandbox:@b")[0] and any("became a symbolic link" in x for x in said(capfd))
    os.unlink(store + part)
    os.rename(store + part + ".was", store + part)
    monkeypatch.undo()
    status, _, args = w.ask("~/.pr/docs/s/in/ = read-only sandbox:@b")
    assert status == 0 and bound(args, w.path("~/.pr/docs/s/in")) == ("--ro-bind-own", store + "/./s/in")
    turn(w, "@b/docs/own/x" + part, "~/o")
    monkeypatch.setattr("sys.path", list(__import__("sys").path))
    with pytest.raises(SystemExit, match="became a symbolic link while this launch looked at it"):
        start.main(["/none", str(w.top / "session/bwrap.args"), str(w.home), str(w.project), "--", "true"])


# ---- what a refusal leaves ----

def test_two_places_of_one_source_are_each_read_from_what_was_judged(w, monkeypatch):
    pathlib.Path(w.path("~/d/f")).write_text("judged")
    pathlib.Path(w.path("~/o/f")).write_text("another's")
    turning(monkeypatch, "read", lambda: turn(w, "~/d", "~/o"))
    assert w.ask("~/a/ = copy outside:~/d", "~/b/ = copy outside:~/d", "~/c/ = seed-only outside:~/d")[0] == 0
    assert [text(w.store.slot("", m, w.path(at)) + "/f") for at, m in (("~/a", "copy"), ("~/b", "copy"), ("~/c", "seed-only"))] == ["judged"] * 3


@pytest.mark.parametrize("line, why", [("~/f/ = own", "ends in '/' but"), ("~/.pr/docs/l/ = read-only sandbox:@b", "nothing is read through a link there"), ("~/o/ = copy sandbox:@b", "which is not one store to read"),
                                       ("./g/x = own", "cannot be made: %s is a file, where a directory is wanted"), ("./g/x/y/ = own", "cannot be made: %s is a file, where a directory is wanted"), ("project = copy-on-write", "needs an overlay")])
@pytest.mark.parametrize("project", ["read-write", "read-only"])
def test_a_place_that_is_refused_refuses_the_launch_and_leaves_the_host_as_it_was(w, line, why, project, capfd):
    store = w.path("@b/docs/own/x")
    os.makedirs(store)
    w.link(store + "/l", "~/o")
    w.of_b(("docs", "own", "~/.pr/docs", store), ("x", "copy-on-write", "~/o", "-"))
    w.on_disk()
    before = w.tree_modes()
    lines = ["project = " + project, "~/d/ = copy", "./no/ = own", line]
    status, _, args = w.ask(*lines, overlay="off" if line.startswith("project") else "auto")
    assert status == 1 and args is None and why.replace("%s", w.path("./g")) in said(capfd)[-1] and w.tree_modes() == before


def test_the_briefing_is_read_only_and_the_roles_summary_is_written_in_it(w):
    """Whose directory is made with the launch. Nothing of the session's is left for its end to take away."""
    status, got, args = w.ask("./sub/ = own", briefing=True)
    session = str(w.top / "session")
    assert status == 0 and os.path.isdir(w.store.path + "/summary") and not [x for x in (*got["files"], *got["maybe"]) if x.startswith(session)]
    assert [bound(args, "/run/agent-sandbox" + x) for x in ("", "/refused.log", "/summary")] == [("--ro-bind-own", session + "/briefing"), ("--ro-bind-own", session + "/refused.log"), ("--bind-own", w.store.path + "/summary")]
    assert "/run/agent-sandbox" not in w.ask()[2]


def test_a_store_that_is_a_directory_where_the_host_shows_a_file_is_refused_and_where_it_shows_nothing_is_given(w, capfd):
    """The user's directory became a file since. In the home, which is blank, the role has its store as it was."""
    for at in "~/x", "./x":
        store = pathlib.Path(w.store.slot("", "own", w.path(at)))
        store.mkdir(parents=True)
        (store / "k").write_text("the role's")
        pathlib.Path(w.path(at)).write_text("the user's")
    status, _, args = w.ask("~/x = own")
    assert status == 0 and bound(args, w.path("~/x")) == ("--bind-own", w.store.slot("", "own", w.path("~/x")))
    assert w.ask("./x = own")[0] == 1 and "./x cannot be made: %s is a file, where a directory is wanted".replace("./x", w.path("./x")) % w.path("./x") in said(capfd)[-1]
    assert text(w.store.slot("", "own", w.path("./x")) + "/k") == "the role's"


@nonroot
@pytest.mark.parametrize("line, why", [("~/f = copy", "could not be read"), ("~/fifo = copy", "neither a file nor a directory"), ("conf = copy outside:~/d", "is a directory, where a file is wanted")])
def test_a_source_that_cannot_be_read_leaves_the_host_as_it_was(w, line, why, capfd):
    """With all that would have been made and read beside it."""
    w.on_disk()
    os.mkfifo(w.path("~/fifo"))
    os.chmod(w.path("~/f"), 0)
    before = w.tree_modes()
    status, _, args = w.ask("project = read-only", "~/d/ = copy", "./no/ = own", "made = read-only", line)
    assert status and args is None and why in said(capfd)[-1] and w.tree_modes() == before


def test_at_random_a_refused_launch_has_left_its_view_and_nothing_else_and_one_that_starts_reads_no_path_twice(tmp_path, monkeypatch, capfd):
    n, read, decide = collections.Counter(), collections.Counter(), plan.asked

    def deciding(*a):
        """From here on each link that is read is counted."""
        places = decide(*a)
        monkeypatch.setattr(os, "readlink", counting(read, readlink))
        return places
    readlink = os.readlink
    for seed in range(DRAWS):
        top, rng = tmp_path / "h", random.Random(seed)
        try:
            w, lines, more = drawn(rng, top)
            account = w.account if more.pop("account") else None
            if account:
                os.makedirs(account.directory)
            w.on_disk()
            if rng.random() < 0.5:
                lines.append("project = read-only")
            before = w.tree_modes()
            read.clear()
            monkeypatch.setattr(plan, "asked", deciding)
            status, got, args = w.ask(*lines, account=account, **more)
            monkeypatch.undo()
            messages = said(capfd)
            twice = {k: n for k, n in read.items() if n > 1}
            assert not twice, (seed, lines, twice)
            n["read"] += len(read)
            after = w.tree_modes()
            assert not any("Traceback" in x or "looked at it" in x for x in messages), (seed, lines, messages)
            if status:
                assert args is None and messages and after == before, (seed, lines, messages, {k for k in {*after, *before} if after.get(k) != before.get(k)})
                n["refused"] += 1
                continue
            n["starts"] += 1
            for key, x in before.items():  # what was there is as it was, but for a cover
                if key.startswith(str(w.home)) and "agent-sandbox" not in key or key.startswith(str(w.project)):
                    assert after.get(key) == x, (seed, lines, key)
            assert all(a in args or more["preset"] == "native" or "--overlay" in got["list"] for a in got["list"] if a.startswith(str(w.top))), (seed, lines)
        finally:
            shutil.rmtree(top)
    assert n["refused"] > 20 and n["starts"] > 60 and n["read"] > 1000, n


# ---- what bash holds ----

def test_the_word_that_bash_holds_comes_back_as_it_was_and_is_one_line_of_ascii(w):
    c = w.given("~/d/ = copy outside:~/o run-scoped", "docs = read-only sandbox:@b", "./sub/ = own", overlay="off")
    odd = {"/h/" + n: given.Given("own", None, "", "x" + n, n, True) for n in NAMES}
    b = given.Briefed("/f", "f.md", tuple((n, "x" + n) for n in NAMES), "Do.\udcff\n")
    c = given.Channels(c.preset, c.overlay, {**c.each, **odd}, b, (), tuple(NAMES), "", tuple((n, "/m/" + n) for n in NAMES))
    r = w.reach(conda=("./e", "read-write", "~/c"), base="~/b", tool="~/m", allow=NAMES, sets=tuple((n, n) for n in NAMES), ssh=("0", "", "", "open", "h"), rules=(reach.Word("x", "y"),))
    h = given.Handed(c, r, tuple(NAMES), ("x\ny",), "~/k", "30m", "8890", "/t", Login("due", "2026-01-31", 3), True, True)
    assert given.Handed.read(h.word) == h and h.word.isascii() and h.word.isprintable()
    h = h._replace(channels=dataclasses.replace(c, briefed=None), login=None)
    assert given.Handed.read(h.word) == h


def test_a_thing_that_is_made_is_as_it_was_asked_for(tmp_path):
    m = made.Maker(made.Of(str(tmp_path), (str(tmp_path),), False, "", "", str, lambda *a: False))
    (tmp_path / "t").write_text("template")
    old = os.umask(0o022)
    try:
        for x in Make(str(tmp_path / "a/b/c"), DIR), Make(str(tmp_path / "a/f"), FILE, "é\udcff"), Make(str(tmp_path / "a/s"), FILE, starts=str(tmp_path / "t")), Make(str(tmp_path / "a/n"), FILE, starts="/none"):
            for _ in range(2):
                m.make(x)
    finally:
        os.umask(old)
    assert (tmp_path / "a/f").read_bytes() == b"\xc3\xa9\xff" and text(tmp_path / "a/s") == "template" and text(tmp_path / "a/n") == "" and stat.S_IMODE(os.stat(tmp_path / "a/b").st_mode) == 0o755


@pytest.mark.parametrize("quiet", ["", "1"])
def test_the_question_says_what_is_pinned_and_what_refuses_it(w, quiet, capfd):
    status, got, _ = w.ask("./sub/in/x/ = own", quiet=quiet)
    assert status == 0 and list(got)[-1] == "end"
    assert [set(x.rpartition(": ")[2].split(", ")) for x in said(capfd) if x.startswith("pinned, on the way to a declared path or its source (the role cannot")] == ([] if quiet else [{"./sub", "~/.pr/tmp", "./sub/in"}])
    w.link("./l", "l")
    assert w.ask("./l = own", quiet=quiet)[0] == 1 and "does not resolve" in said(capfd)[-1]


def test_what_is_only_told_with_verbose(w, capfd):
    lines = "~/x/ = read-only outside:~/o", "~/no/ = copy"
    for quiet in "", "1":
        w.ask(*lines, preset="native", quiet=quiet)
        out = said(capfd)
        assert any("--preset native relocates nothing" in x for x in out) == (quiet == "") and any("its declaration is skipped" in x for x in out)
