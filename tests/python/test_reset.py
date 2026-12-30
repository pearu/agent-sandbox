"""What a role keeps for a path, by its one name (core/stores.py), where a channel's is (launch/given.py), and `--reset` (launch/reset.py), which takes it away.

By clause, by hand; and over DRAWS hosts, one at a time at one place that is emptied before the next: whatever stands in a store, `--reset KEY` leaves nothing of KEY's and all else as it was."""

import dataclasses
import os
import pathlib
import random
import re
import shutil
import stat
import subprocess

import pytest
from test_approval import nonroot

from agent_sandbox.core import Refused, connect, stores
from agent_sandbox.core.contract import Channel
from agent_sandbox.core.stores import Store, flat, flat_by_bytes
from agent_sandbox.launch import given, reset
from agent_sandbox.launch.reset import Place
from conftest import ROOT
from given_harness import Place as Host
from odd_names import NAMES, prints

DRAWS = 250
KINDS = (stores.OWN, stores.SEEDED, stores.COPY, stores.BASE, stores.UPPER, stores.WORK, stores.SEEN)
ENGINE = os.path.join(ROOT, "agent-sandbox")


# ---- the name of what is kept ----


def test_a_store_and_what_belongs_to_it_are_by_the_channel_the_kind_and_the_path():
    s = Store("/s/p/-w/a", "p", "-w", "a")
    assert s.slot("docs", "own", "/h/.a/b c") == "/s/p/-w/a/docs/own/h_.a_b c" and s.slot("", "copy", "/h/x") == "/s/p/-w/a/@paths/copy/h_x"
    assert s.slot("", "base", "/h/x") == "/s/p/-w/a/@paths/base/h_x.json" and s.slot("docs", "seen", "/h/x") == "/s/p/-w/a/docs/seen/h_x.json"
    assert s.slot("docs", "own", "/h/x", "run-scoped") == "/s/p/-w/a/@run/docs/own/h_x"


def test_a_long_name_is_cut_and_no_two_are_one():
    a, b = "/" + "l" * 200 + "/a", "/" + "l" * 200 + "/b"
    assert flat("/" + "l" * 200) == "l" * 200 and flat("/" + "l" * 199 + "/x")[:200] == "l" * 199 + "_"
    assert flat(a) != flat(b) and len(flat(a)) == len(flat(b)) == 217 and flat(a).startswith("l" * 200 + "-")


@pytest.mark.parametrize("locale, name", [("C.UTF-8", flat), ("C", flat_by_bytes)])
def test_the_names_are_those_that_bash_has_for_a_launchs_binds(locale, name):
    """_as_iso_slug, until the binds are the package's: a store that a launch made is the one that is reset."""
    paths = [*("/h/" + n.replace("\0", "") for n in NAMES if not n.endswith("\n")), "/h", "/", "//x", "/" + "é" * 201, "/" + "é" * 120, "/x" + "é" * 120, "/" + "l/" * 150 + "x", "/h/\udcff"]
    ask = 'source "$1"; for p in "${@:2}"; do printf "%s\\0" "$(_as_iso_slug "$p")"; done'
    got = subprocess.run(["bash", "-c", ask, "_", ENGINE, *paths], stdout=subprocess.PIPE, env={"LC_ALL": locale, "PATH": "/usr/bin:/bin"}, check=True).stdout
    assert got.decode("utf-8", "surrogateescape").split("\0")[:-1] == [name(p) for p in paths]


# ---- where a role has its store of a channel's path ----


@pytest.fixture
def host(tmp_path):
    return Host(tmp_path)


@pytest.mark.parametrize("said, overlay, store", [
    ("own", "auto", "own"), ("seed-only", "auto", "seed-only"), ("copy", "auto", "copy"), ("copy-on-write", "auto", "copy"), ("copy-on-write", "off", "copy"), ("read-only", "auto", ""), ("read-write", "auto", ""),
    ("own run-scoped", "auto", "@run/own"), ("own join-scoped", "auto", "")])
def test_a_channels_path_has_one_store_by_its_mode(host, said, overlay, store):
    """Of a file, which has no layer. A mode with no store of its own has none, and so has one with a store for each session."""
    c = host.given(None, "--connect", "instructions = " + said, "--overlay", overlay)
    kept = dict(given.kept_at(c, host.of()))
    at, own = str(host.home / ".claude/CLAUDE.md"), Store.of(str(host.state), "claude", stores.slug(str(host.project)), "a").path
    scope, _, kind = store.rpartition("/")
    assert kept.get(at, "") == (store and "%s%s/instructions/%s/%s" % (own, scope and "/" + scope, kind, flat(at)))
    directory = kept.get(str(host.home / ".claude/rules"), "")
    assert (directory != "") == (store != "" and (said != "copy-on-write" or overlay == "off"))  # a layer is no one store


def test_a_channels_path_is_filled_in(host):
    kept = dict(given.kept_at(host.given(None, "--preset", "isolated"), host.of()))
    assert any(re.sub("[^A-Za-z0-9]", "-", str(host.project)) in p for p in kept) and not any("{" in p for p in kept)


# ---- which places a key has ----


def test_a_key_is_a_channel_with_each_of_its_paths_or_a_path(host):
    of = host.of()
    at = list(reset.places("config", of))
    assert at == [Place("config", str(host.home / ".claude/.claude.json"), "start")]
    assert [(p.whose, p.start) for p in reset.places("instructions", of)] == [("instructions", "")] * 2
    assert list(reset.places("~/x/../d/", of)) == [Place("", str(host.home / "d"))]
    with pytest.raises(connect.Bad):
        list(reset.places("~/.ssh/", of))


@pytest.mark.parametrize("key", ["nosuch", "project", "", "Skills"])
def test_a_key_that_is_neither_is_refused_by_what_there_is(host, key):
    with pytest.raises(Refused) as e:
        list(reset.places(key, host.of()))
    assert e.value.status == 1 and e.value.messages[0].startswith("connect: profile 'claude' has no channel '%s', and it is not a path (a path has a '/'). It carries: instructions, settings, " % key)


def test_a_channel_with_no_path_is_no_key(host):
    """The profile may say something of one, and the role keeps nothing there: it is not among those that a key can name either."""
    c = host.contracts["claude"]
    of = host.of(contract=dataclasses.replace(c, channels=(Channel("bare", reach=("never", "")), *c.channels)))
    with pytest.raises(Refused) as e:
        list(reset.places("bare", of))
    assert e.value.messages[0].startswith("connect: profile 'claude' has no channel 'bare', ") and "bare" not in e.value.messages[0].partition("It carries: ")[2]


# ---- the taking away ----


class Role:
    """A role's directory below TOP, and X, the user's own."""

    def __init__(self, top):
        self.top, self.x = top, top / "x"
        self.store = Store(str(top / "state/p/-w/a"), "", "", "a")
        (self.x / "in").mkdir(parents=True)
        (self.x / "f").write_text("the user's")
        (self.x / "in").chmod(0o500)
        (self.x / "f").chmod(0o400)

    def put(self, whose, kind, path, what="file"):
        at = pathlib.Path(self.store.slot(whose, kind, path))
        at.parent.mkdir(parents=True, exist_ok=True)
        fill(at, what, self.x)
        return at

    def reset(self, key, *places):
        return reset.reset(self.store, key, places, str(self.top))


def fill(at, what, x):
    """WHAT is made at AT; X is outside."""
    if what == "file":
        at.write_text("the role's")
    elif what == "fifo":
        os.mkfifo(at)
    elif what.startswith("link"):
        at.symlink_to({"link": x, "link to a file": x / "f", "link to nothing": x / "none"}[what])
    else:
        at.mkdir()
        (at / "f").write_text("the role's")
        (at / "l").symlink_to(x)
        (at / "lf").symlink_to(x / "f")
        if what == "closed":
            (at / "c/d").mkdir(parents=True)
            (at / "c/d/f").write_text("the role's")
            for d in (at / "c/d", at / "c", at):
                d.chmod(0)


WHATS = ("file", "directory", "closed", "fifo", "link", "link to a file", "link to nothing")


def opened(top):
    """Every directory below TOP can be entered, so that it can be taken away."""
    for d, ds, _ in os.walk(top):
        for x in ds:
            if not os.path.islink(d + "/" + x):
                os.chmod(d + "/" + x, 0o700)


def tree(top):
    """Each path below TOP: its mode, and its text. Nothing of what is below a directory that is closed."""
    out = {}
    for d, ds, fs in os.walk(top):
        for p in (os.path.join(d, x) for x in ds + fs):
            s = os.lstat(p)
            out[p] = (oct(s.st_mode), os.readlink(p) if stat.S_ISLNK(s.st_mode) else pathlib.Path(p).read_text() if stat.S_ISREG(s.st_mode) else "")
    return out


@pytest.fixture
def role(tmp_path):
    yield Role(tmp_path)
    opened(tmp_path)


SAID = {"own": "its own store discarded, the next launch starts it empty", "seed-only": "its seeded copy discarded, the next launch seeds it from yours again", "copy": "its copy discarded, the next launch copies it from yours again",
        "upper": "its layer discarded, yours shows through again"}


@pytest.mark.parametrize("what", WHATS)
@pytest.mark.parametrize("kind", SAID)
def test_a_store_goes_as_what_it_is_and_nothing_that_it_leads_to_is_touched(role, kind, what):
    at, before = role.put("docs", kind, "/h/x", what), tree(role.x)
    assert role.reset("docs", Place("docs", "/h/x")) == (["connect: reset 'docs' at /h/x: " + SAID[kind]], True)
    assert not os.path.lexists(at) and tree(role.x) == before


def test_a_store_that_a_launch_in_another_locale_made_goes_too(role):
    """bash cuts a long name at 200 characters, or at 200 bytes where the locale is not UTF-8."""
    path = "/h/" + "é" * 120
    for name in (flat, flat_by_bytes):
        at = pathlib.Path(role.store.slot("", "copy", path, name=name))
        at.mkdir(parents=True)
        assert role.reset("~/x/", Place("", path)) == (["connect: reset '~/x/' (%s); the next launch starts it from the source again" % path], True)
        assert not at.exists()
    assert flat(path) != flat_by_bytes(path)


def test_what_a_store_of_ones_own_starts_as_is_said(role):
    role.put("docs", "own", "/h/x")
    assert role.reset("docs", Place("docs", "/h/x", "start")) == (["connect: reset 'docs' at /h/x: its own store discarded, the next launch starts it from the profile's template"], True)


def test_each_store_of_each_path_is_said(role):
    for kind in KINDS:
        role.put("docs", kind, "/h/x")
    role.put("docs", "own", "/h/y")
    said, whole = role.reset("docs", Place("docs", "/h/x"), Place("docs", "/h/none"), Place("docs", "/h/y"))
    assert whole and [x.removeprefix("connect: reset 'docs' at ") for x in said] == ["/h/x: " + SAID[k] for k in ("seed-only", "own", "upper", "copy")] + ["/h/y: " + SAID["own"]]


def test_a_path_is_said_once_and_one_with_nothing_too(role):
    for kind in KINDS:
        role.put("", kind, "/h/x")
    assert role.reset("~/x/", Place("", "/h/x")) == (["connect: reset '~/x/' (/h/x); the next launch starts it from the source again"], True)
    assert role.reset("~/x/", Place("", "/h/x")) == (["connect: role 'a' holds nothing at '~/x/' (/h/x)"], True)


@nonroot
@pytest.mark.parametrize("whose", ["docs", ""])
def test_what_cannot_go_is_said_and_never_said_to_have_gone(role, whose):
    """The directory of the stores is closed; another kind's goes all the same."""
    stays, goes = role.put(whose, "own", "/h/x"), role.put(whose, "copy", "/h/x")
    stays.parent.chmod(0o500)
    said, whole = role.reset("K", Place(whose, "/h/x"))
    assert not whole and stays.exists() and not goes.exists()
    assert said == ["connect: 'K' at /h/x: ~/%s could not be removed: Permission denied" % stays.relative_to(role.top)] + ["connect: reset 'K' at /h/x: " + SAID["copy"]] * (whose != "")


@nonroot
def test_a_reset_is_whole_where_every_path_of_the_key_is(role):
    """The first of the channel's two cannot go, and the last goes."""
    stays, goes = role.put("docs", "own", "/h/x"), role.put("docs", "copy", "/h/y")
    stays.parent.chmod(0o500)
    said, whole = role.reset("docs", Place("docs", "/h/x"), Place("docs", "/h/y"))
    assert not whole and stays.exists() and not goes.exists()
    assert said == ["connect: 'docs' at /h/x: ~/%s could not be removed: Permission denied" % stays.relative_to(role.top), "connect: reset 'docs' at /h/y: " + SAID["copy"]]


@nonroot
def test_a_layer_of_which_a_part_stays_is_not_said_to_have_gone(role):
    upper, work = role.put("docs", "upper", "/h/x", "directory"), role.put("docs", "work", "/h/x", "closed")
    upper.parent.chmod(0o500)
    said, whole = role.reset("docs", Place("docs", "/h/x"))
    assert not whole and upper.exists() and not work.exists()
    assert said == ["connect: 'docs' at /h/x: ~/%s could not be removed: Permission denied" % upper.relative_to(role.top)]


def test_the_engine_is_told_by_the_status_and_each_sentence_is_a_message(role, capfd):
    name = "/h/n\nagent-sandbox: x\x1b[2K"
    role.put("", "own", name)
    assert reset.main([role.store.path, "a", "." + name + "/", "", name, ""], {"HOME": str(role.top)}) == 0
    out, err = capfd.readouterr()
    assert out == "" and err.count("\n") == 1 and prints(err[:-1]) and err.startswith("agent-sandbox: connect: reset '")


def drawn(rng, top):
    """A role with stores of several channels and paths, each of some kinds, in any state; and which key is reset."""
    r = Role(top)
    paths = ["/h/x", "/h/x/in", "/h/x_in", "/h/" + rng.choice([n for n in NAMES if "/" not in n and "\0" not in n])]
    for whose in ("", "docs", "docs2", "@run/docs"):
        for path in paths:
            for kind in rng.sample(KINDS, rng.randrange(4)):
                if not os.path.lexists(r.store.slot(whose, kind, path)):
                    r.put(whose, kind, path, rng.choice(WHATS))
    whose = rng.choice(["", "docs"])
    return r, whose, rng.sample(paths, 1 if whose == "" else rng.randrange(1, 4))


def test_at_random_nothing_of_the_key_is_left_and_all_else_is_as_it_was(tmp_path):
    top = tmp_path / "h"
    for seed in range(DRAWS):
        r, whose, paths = drawn(random.Random(seed), top)
        mine = {r.store.slot(whose, kind, p) for p in paths for kind in KINDS}
        try:
            held, before = {m for m in mine if os.path.lexists(m)}, tree(top)
            said, whole = r.reset("K", *(Place(whose, p) for p in paths))
            after = tree(top)
            assert whole and not any(map(os.path.lexists, mine)), seed
            assert after == {p: v for p, v in before.items() if not any(p == m or p.startswith(m + "/") for m in mine)}, seed
            assert (whose == "" and len(said) == 1) or bool(said) == bool(held), seed
        finally:
            opened(top)
            shutil.rmtree(top)
