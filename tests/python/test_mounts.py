"""What a role has at each path (agent_sandbox/core/mounts.py, #504, Stage 5a): by clause; over lists of mounts at random, beside a copy of the tree that each mount in turn is put into; and a view on record, of any text."""

import dataclasses
import itertools
import os
import random

import pytest

from agent_sandbox.core.mounts import How, Mount, Place, Shown, moved, placed

HOSTS = (How.READ_ONLY, How.READ_WRITE, How.FILE)
STATE = "/h/state"


def shown(*mounts, **more):
    return Shown(tuple(mounts), (), STATE, **more)


# ---- S: the last of those at a path and above it ----

def test_the_last_at_a_path_or_above_it_shows():
    a, b, c = Mount("/a", How.READ_WRITE, "/a"), Mount("/a/b", How.READ_ONLY, "/x"), Mount("/a", How.NOTHING, "")
    assert shown(a, b).at("/a/b/c") == b and shown(b, a).at("/a/b/c") == a and shown(a, b, c).at("/a/b") == c
    assert shown(a, b).at("/a/bc") == a and shown(a).at("/ab") is None and shown().at("/") is None
    assert shown(Mount("/", How.READ_ONLY, "/r"), a).hosted("/b/c") == "/r/b/c"


def test_what_of_the_host_shows():
    v = shown(Mount("/a", How.READ_WRITE, "/x/y"), Mount("/a/b", How.NOTHING, ""), Mount("/a/f", How.FILE, "/f"), Mount("/a/n", How.READ_ONLY, ""))
    assert [v.hosted(p) for p in ("/a", "/a/c/d", "/a/b", "/a/b/c", "/a/f", "/a/n", "/z")] == ["/x/y", "/x/y/c/d", "", "", "/f", "", ""]


@pytest.mark.parametrize("how", HOSTS)
def test_the_role_sees_a_path_where_the_hosts_own_shows_at_it(how):
    assert shown(Mount("/a", how, "/a")).sees("/a/b") and not shown(Mount("/a", how, "/x")).sees("/a/b") and not shown(Mount("/b", how, "/a")).sees("/a")
    none = shown(Mount("/a", How.NOTHING, "/a"))
    assert not none.sees("/a") and not none.its_own(none.mounts[0]) and shown().its_own(Mount("/a", how, "/a")) and not shown().its_own(Mount("/a", how, "/b"))


def test_a_store_of_asbs_is_nothing_that_the_role_sees_of_the_user():
    v = shown(Mount("/h", How.READ_WRITE, "/h"))
    assert v.sees("/h/st") and v.sees("/h/state2") and not v.sees(STATE) and not v.sees(STATE + "/x")


def test_a_top_that_lies_elsewhere_is_where_the_user_has_it(tmp_path):
    real, home = tmp_path / "disk", tmp_path / "home"
    (real / "p").mkdir(parents=True)
    home.symlink_to(real)
    by = moved(str(home), str(tmp_path / "no"))
    assert by == ((str(real), str(home)),) and placed(str(real / "p/x"), by) == str(home / "p/x") and placed(str(real) + "2", by) == str(real) + "2"
    v = shown(Mount(str(home / "p"), How.READ_WRITE, str(real / "p")), moved=by)
    assert v.hosted(str(home / "p/x")) == str(home / "p/x") and v.sees(str(real / "p/x")) is False and v.sees(str(home / "p/x")) and v.its_own(v.mounts[0])
    assert not dataclasses.replace(v, moved=()).sees(str(home / "p/x"))


def test_a_layer_lies_over_the_hosts_and_shows_none_of_its_own():
    v = shown(Mount("/a", How.LAYER, "/a", upper="/u"))
    assert v.hosted("/a/b") == "/a/b" and not v.sees("/a/b") and not v.its_own(v.mounts[0]) and list(v.writable("/a")) == []


# ---- over lists at random ----

NAMES = ("a", "b", "ab")
PATHS = ["/"] + ["/" + "/".join(x) for n in (1, 2, 3) for x in itertools.product(NAMES, repeat=n)]


def painted(mounts):
    """What each path has once each mount in turn has been put over the tree: the host's path, and is it the host's own, or what a layer lies over? A mount at a path takes all that is below it with it."""
    has = dict.fromkeys(PATHS, ("", False))
    for m in mounts:
        for p in PATHS:
            if (p + "/").startswith(m.at.rstrip("/") + "/"):
                has[p] = ("/" + os.path.normpath(m.source + "/" + p[len(m.at.rstrip("/")) + 1:]).lstrip("/."), m.how in HOSTS) if m.how is not How.NOTHING and m.source else ("", False)
    return has


def test_what_shows_is_what_the_mounts_in_their_order_leave():
    draw, seen = random.Random(116), 0
    for _ in range(3000):
        ms = [Mount(draw.choice(PATHS), draw.choice(list(How)), draw.choice(["", "/s/x", STATE + "/r", *PATHS])) for _ in range(draw.randrange(1, 7))]
        ms = [m._replace(source=m.at) if draw.random() < 0.4 and m.at != "/" else m for m in ms]
        v, has = shown(*ms), painted(ms)
        for p in PATHS:
            assert v.hosted(p) == has[p][0], (ms, p)
            assert v.sees(p) == (has[p] == (p, True)), (ms, p)
            assert v.gives(p, False) == v.sees(p) and v.gives(p, True) == (v.sees(p) and v.at(p).how is not How.READ_ONLY), (ms, p)
            over = [m.at for m in ms if (p + "/").startswith(m.at.rstrip("/") + "/")]
            assert v.stands(p) == (over[-1:] == [p]), (ms, p)
            seen += v.sees(p)
        for source in PATHS[1:]:  # where the role has a path of the host's, read-write
            there = {p for p in PATHS[1:] if (m := v.at(p)) and m.how in (How.READ_WRITE, How.FILE) and has[p][0] == source}
            assert {p for p in v.writable(source) if p in PATHS[1:]} == there, (ms, source)
    assert seen > 4000


# ---- a view on record ----

def test_a_view_is_read_as_it_was_written(tmp_path):
    f = tmp_path / "view"
    f.write_text("/usr\tro\t/usr\t-\n/p\trw\t/p\tread-write\n/p/f\trwfile\t/x\t-\n/h\tother\t\t-\n/l\tlink\t/x\t-\n/p/s\tconnect\t/x/s\tread-only\n/p/o\tconnect\t/p/o\t-\n")
    v = Shown.read(str(f), STATE)
    assert v.mounts == (Mount("/usr", How.READ_ONLY, "/usr"), Mount("/p", How.READ_WRITE, "/p", "read-write"), Mount("/p/f", How.FILE, "/x"), Mount("/h", How.NOTHING, ""), Mount("/l", How.READ_ONLY, "/x", brought=True))
    assert v.places == (Place("/p/s", "/x/s", "read-only"), Place("/p/o", "/p/o", "-")) and v.hosted("/l") == "/x" and v.bare().mounts == v.mounts[:4]


def test_what_a_link_gives_is_a_line_that_no_reader_takes_for_a_mount(tmp_path):
    """It has three fields: one that knows it not, of four, passes over it. A view from before has none."""
    v = shown(Mount("/a", How.READ_ONLY, "/a"))
    text = dataclasses.replace(v, found={("/p/l", "/a/b"): True, ("/p/x\ty", "/a"): True, ("/p/k", "/c"): False}).lines({})
    assert text == "/a\tro\t/a\t-\n/p/k\tleads\t/c\n/p/l\tgives\t/a/b\n"
    (tmp_path / "v").write_text(text)
    got = Shown.read(str(tmp_path / "v"), STATE)
    assert got.found == {("/p/l", "/a/b"): True, ("/p/k", "/c"): False} and got.mounts == v.mounts and got.places == ()


@pytest.mark.parametrize("text", ["", "\n\n", "/p\trw\t/p\n", "/p\trw\t/p\t-\tmore\n", "\udcff\n"])
def test_a_line_of_other_than_four_fields_is_none(tmp_path, text):
    f = tmp_path / "view"
    f.write_text(text + "/q\trw\t/q\t-\n", errors="surrogateescape")
    assert Shown.read(str(f), STATE).mounts == (Mount("/q", How.READ_WRITE, "/q"),)


def test_a_view_that_cannot_be_read_has_nothing(tmp_path):
    for path in tmp_path / "no", tmp_path:
        assert Shown.read(os.fspath(path), STATE) == shown()
