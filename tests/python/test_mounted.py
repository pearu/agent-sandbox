"""A launch's one question about its mounts (agent_sandbox/launch/mounted.py, #504, Stage 5a): the order of its steps and what a refusal leaves; the view, and the review that goes by it; what is made on the host; what bwrap is started with. By hand; and over
trees and lists drawn at random."""

import collections
import os
import random
import re
import stat
import sys
import types

import pytest

import agent_sandbox.trust as trust
from agent_sandbox.core import Refused, links as core_links
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import made, mounted, start
from agent_sandbox.launch.links import Account, Read
from agent_sandbox.launch.plan import Asked, Does, Join, Plan, Reading
from conftest import ROOT
from mounts_harness import Case, mounting, rows
from odd_names import NAMES
from test_launch_links import DIRS, MODES, UNSETTLED, counting, drawn

STATE = "home/.local/state/agent-sandbox"

NONE = types.SimpleNamespace(makes=lambda hosts: None, command=lambda home: [], strict=False)  # of the network: test_network.py


class World(Case):
    """A launch of the role `a` of the profile claude, over such a host: what bash says of it, and the review's gate."""

    def __init__(self, top, state=STATE):
        super().__init__(top, state)
        self.ready()

    def ready(self):
        self.environ = {"HOME": str(self.home), "PATH": "/usr/bin:/bin"}
        self.of, self.gate = trust.judge(str(self.project), os.path.join(ROOT, "profiles"), "asb", "claude", self.environ)
        self.record = core_links.Record(str(self.project), str(self.home))
        self.reads, self.joins, self.account, self.declined = [], [], None, []

    def decided(self, words=None):
        """What is decided of the paths that are declared, with WORDS for their mounts. Each store that is read into is there for all that is judged."""
        p = Plan(Ways())
        for q in self.reads:
            p.will_be(q.read.store, q.kind, str(self.home))
        w = words or self.words()
        self.variables = {w[n + 1]: w[n + 2] for n, x in enumerate(w) if x == "--setenv"}
        return mounted.Decided(rows(w, p.ways), self.declared, p.ways, str(self.state / "claude/p/a"), NONE, self.reads, joins=self.joins, account=self.account, world=frozenset(["/usr"]), apart=["--unshare-all"], variables=self.variables)

    def read(self, at, what="dir", how=Does.ONCE):
        """AT's source is read into its store, once the list is judged."""
        p, store = self.declared[at], self.store(at, what == "dir")
        beside = str(self.state / "base" / (os.path.basename(store) + ".json"))
        self.reads.append(Reading(Read(at, p.source or p.at, store), how, what, Asked(at, p.mode, key=at), beside))
        return store

    def by(self, tops):
        return made.Of(str(self.home), tops, False, str(self.session), ROOT + "/components/connect-sync.py", lambda key: "asb --reset %s claude" % key, lambda f, at, to: False)

    def launch(self, words=None, inside=False, native=False):
        """What the question answers, or its refusal."""
        for f in "bwrap.args", "layers":  # each launch has a session of its own
            (self.session / f).unlink(missing_ok=True)
        self.question = mounted.Launch(self.of, str(self.session), self.decided(words), self.gate, self.by, self.environ, self.declined, inside)
        try:
            return self.question.mounts(native)
        except Refused as e:
            return e

    @property
    def view(self):
        try:
            with open(self.record.view("claude", "a"), encoding="utf-8") as f:
                return [line.rstrip("\n").split("\t") for line in f]
        except FileNotFoundError:
            return None

    @property
    def started(self):
        """bwrap's words, as its starter has them."""
        with open(self.session / "bwrap.args", encoding="utf-8", errors="surrogateescape", newline="") as f:
            return f.read().split("\0")[:-1]

    def host(self):
        """All that is there, but a session's own and the record's place."""
        found = {d + "/" + x for d, ds, fs in os.walk(self.top) for x in ds + fs}
        return {x for x in found if not x.startswith((str(self.session), str(self.home / ".config")))}


TURNED = "while this launch looked at it", "since this launch looked at it", "that this launch looked at"


def of_a_host_that_stands(got, seed):
    """GOT, what a launch answers where nobody turns a path. No refusal of it says that one was turned, or is gone."""
    assert not isinstance(got, Refused) or not any(x in m for m in got.messages for x in TURNED), (seed, got.messages)
    return got


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def yes(w, monkeypatch, *answers):
    """A person who answers so at the gate; none after that."""
    left, asked = list(answers), []
    monkeypatch.setattr(trust, "at_a_terminal", lambda: True)
    monkeypatch.setattr("agent_sandbox.trust.links.confirmed", lambda question: (asked.append(question), left.pop(0) if left else False)[1])
    return asked


# ---- the file of the question ----

def test_a_refusal_has_its_own_place_before_that_of_whoever_asked():
    no, one, two = mounted.Refusals(goes_on=True), Refused(1, "a", place="/its/own"), Refused(1, "b")

    def raises(e):
        raise e
    assert [no.of(lambda e=e: raises(e), "instead", "/the/askers") for e in (one, two)] == ["instead"] * 2 and no.each == [("/its/own", one), ("/the/askers", two)]
    with pytest.raises(Refused):
        mounted.Refusals().of(lambda: raises(one), None)


def test_groups_come_back_as_they_were(tmp_path):
    """An item may have any character of a path's, be empty, or read as another group's name."""
    groups = {"list": ["", "a", "", *NAMES, "a\nb\t"], "none": [], "one": [""], "end": ["end", "0"]}
    with open(tmp_path / "said", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(mounted.written(groups))
    assert mounted.read(str(tmp_path / "said")) == groups


# ---- in order, and what a refusal leaves ----

def test_a_list_with_nothing_to_judge_comes_back_as_it_is(world):
    world.declare("%J/f", "own")
    words = world.words()
    got = world.launch()
    skipped = {"--unshare-all": 1, "--perms": 2, "--setenv": 3, "--remount-ro": 2}  # no mounts
    want, n = [], 0
    while n < len(words):
        if words[n] not in skipped:
            want += words[n:n + (2 if words[n] == "--tmpfs" else 3)]
        n += skipped.get(words[n], 2 if words[n] == "--tmpfs" else 3)
    assert got["list"] == want and world.question.pinned == [] and got["files"] == [] and list(got)[-1] == "end"
    assert [x[:2] for x in world.view] == [["/usr", "ro"], [str(world.home), "other"], [str(world.project), "rw"], [world.path("%J/f"), "rwfile"], [world.path("%J/f"), "connect"]]


def test_a_launch_that_no_line_may_have_leaves_nothing(world):
    world.link("%J/l", "l")
    world.declare("%J/l", "copy")
    world.declare("%J/no/x", "own")
    world.words()
    before = world.host()
    assert world.launch().status == 1 and world.view is None and world.host() == before and not (world.session / "bwrap.args").exists()


def test_a_launch_that_waits_for_an_approval_leaves_its_view_alone(world):
    """Which says what it waits for. Nothing is covered, made or read."""
    p = world.link("%J/l", "%X/d")
    world.declare("%J/l", "read-only")
    world.declare("%J/no/x", "own")
    world.declare("%J/sub", "own")
    os.symlink("/usr", world.store(world.path("%J/sub")) + "/l")
    world.declare("%J/sub/l/x", "own")
    world.words()
    before = world.host()
    assert "until it is reviewed" in world.launch().messages[-1] and world.host() == before and not (world.session / "bwrap.args").exists()
    assert [p, "gives", world.path("%X/d")] in world.view and [x.path for x in world.gate.links.waiting().links] == [p]


def test_a_launch_that_waits_has_what_an_approved_link_brings_on_record(world):
    """So the review asks about no link that leads into that."""
    p, other, e = world.link("%J/l", "%X/d"), world.link("%J/other", "%X/e"), world.path("%X/e")
    os.makedirs(e + "/in")
    world.record.add(core_links.Link(other, *core_links.followed(other), "dir", "read-write"))
    world.link("%J/into", "%X/e/in")
    world.declare("%J/l", "read-only")
    assert "until it is reviewed" in world.launch().messages[-1] and [e, "link", e, "-"] in world.view
    assert [x.path for x in world.gate.links.waiting().links] == [p]


def test_what_a_yes_brings_is_there_in_the_launch_that_asked(world, monkeypatch):
    """For a link that no line declares too, once another has the launch ask."""
    p, other, e = world.link("%J/l", "%X/d"), world.link("%J/other", "%X/e"), str(world.ext / "e")
    os.mkdir(e)
    world.declare("%J/l", "read-only")
    yes(world, monkeypatch, True, True)
    got = world.launch()
    assert {x.split("\t")[0] for x in world.record.lines()} == {p, other}
    assert got["list"][got["list"].index(e) - 1:][:3] == ["--bind", e, e] and [e, "link", e, "-"] in world.view


def test_a_no_refuses_the_launch_and_it_is_not_asked_twice(world, monkeypatch):
    p = world.link("%J/l", "%X/d")
    world.declare("%J/l", "read-only")
    asked = yes(world, monkeypatch, False)
    assert world.launch().messages == ("not approved; refusing to launch.",) and len(asked) == 1
    world.declined = ["\t".join((p, "%s -> %s" % (p, world.ext / "d"), str(world.ext / "d"), "dir", "read-only"))]
    assert world.launch().messages == ("not approved; refusing to launch.",) and len(asked) == 1


def test_inside_a_sandbox_nobody_is_asked_and_nothing_is_on_record(world):
    world.link("%J/l", "%X/d")
    world.declare("%J/l", "read-only")
    assert world.path("%X/d") in world.launch(inside=True)["list"] and world.view is None


def test_each_part_of_each_path_is_read_once(tmp_path, monkeypatch):
    """By all the steps together, but for a link that is taken away for a cover, which is read again where it is."""
    seen = 0
    for seed in range(150):
        w = drawn(tmp_path, random.Random(seed), state=STATE)
        w.__class__ = World
        w.ready()
        words, said = w.words(), collections.Counter()
        with monkeypatch.context() as m:
            m.setattr(core_links.os, "readlink", counting(said))
            w.launch(words)
        reviewed = {k: n for k, n in said.items() if n > 1}
        assert not reviewed, (seed, reviewed)
        seen += len(said)
    assert seen > 1000


# ---- the view, and the review that goes by it ----

def test_over_trees_at_random_what_a_launch_is_refused_for_the_review_asks_about_and_then_it_starts(tmp_path):
    """There is no launch that a review could not let start: what it names, `--trust` finds, each link of it; and with these approved it goes on."""
    seen = collections.Counter()
    for seed in range(500):
        draw = random.Random(seed)
        w = drawn(tmp_path, draw, DIRS, state=STATE)
        w.__class__ = World
        w.ready()
        if draw.random() < 0.5:
            w.declare(draw.choice(DIRS) + "/new/x", "own")  # its own directory is nowhere yet
        words = w.words(draw.choice(["--bind", "--ro-bind", "--overlay"]))
        got = of_a_host_that_stands(w.launch(words), seed)
        if not isinstance(got, Refused):  # and the review has nothing of its lines to ask about
            assert not [x for x in w.gate.links.waiting().links if x.path in w.declared], seed
            seen["starts"] += 1
            continue
        if "until it is reviewed" not in got.messages[-1]:
            seen["refused outright"] += 1
            continue
        named = [m.split(" is reached through ")[0].removeprefix("connect: ") for m in got.messages[:-1]]
        waits = w.gate.links.waiting().links
        assert set(named) <= {w.gate.links._short(x.path) for x in waits}, (seed, named, waits)
        for x in waits:
            w.record.add(x)
        again = of_a_host_that_stands(w.launch(words), seed)
        if isinstance(again, Refused):  # for good: nothing is asked in a circle
            assert UNSETTLED in again.messages[0] or " cannot be made: " in again.messages[0], (seed, again.messages)
            continue
        seen["asked, then starts"] += 1
    assert seen["asked, then starts"] > 40 and seen["starts"] > 200, seen


def test_the_view_has_an_accounts_directory_as_the_bases_and_its_own_files_as_nobodys(world):
    base, account = world.home / ".claude", world.state / "claude/accounts/x"
    for d in base, account:
        d.mkdir(parents=True)
    world.account = Account(str(account), str(base))
    world.launch(["--tmpfs", str(world.home), "--bind", str(account), str(base)])
    assert world.view[1:] == [[str(base), "rw", str(base), "read-write"], *([str(base / f.rstrip("/")), "other", "", "-"] for f in world.of.contract.accounts.files)]


def test_the_view_says_what_a_link_brought_and_that_a_layer_shows_nothing_of_its_own(world):
    d = world.path("%X/d")
    for name, mode in ("a", "read-only"), ("b", "copy-on-write"):
        p = world.link("%J/" + name, d if name == "a" else "%X/e")
        (world.ext / "e").mkdir(exist_ok=True)
        world.declare("%J/" + name, mode)
        world.record.add(core_links.Link(p, *core_links.followed(p), "dir", mode))
    world.launch()
    assert [d, "link", d, "-"] in world.view and [world.path("%X/e"), "link", "", "-"] in world.view


# ---- what is made ----

def test_a_link_in_a_store_is_taken_away_for_an_empty_one_and_a_pins_directory_is_there(world):
    world.declare("%J/sub", "own")
    store = world.store(world.path("%J/sub"))
    for name in "l", "m":
        os.symlink(str(world.ext / "d"), store + "/" + name)
    world.declare("%J/sub/l/x", "own")
    f = world.declare("%J/sub/m", "own")
    world.store(f, False)
    world.declare("%J/no/deep/x", "own")
    old = os.umask(0o022)
    try:
        got = world.launch()
    finally:
        os.umask(old)
    assert os.listdir(store + "/l") == [] and os.path.getsize(store + "/m") == 0 and not os.path.islink(store + "/l") and not os.path.islink(store + "/m") and got["files"] == [store + "/m"]
    assert (world.ext / "d/in/x").read_text() == "x" and [stat.S_IMODE(os.stat(world.path(x)).st_mode) for x in ("%J/no", "%J/no/deep")] == [0o700, 0o700]


@pytest.mark.parametrize("turn", ["another link", "a file", "gone", "the directory above a link"])
def test_what_is_no_longer_as_it_was_judged_refuses_the_launch_and_is_left(world, monkeypatch, turn):
    world.declare("%J/sub", "own")
    store = world.store(world.path("%J/sub"))
    os.mkdir(store + "/in")
    link = store + "/in/l"
    os.symlink(str(world.ext / "d"), link)
    world.declare("%J/sub/in/l/x", "own")

    def start(self, cover, ways, real=made.Maker.cover):
        os.rename(store + "/in", store + "/was") if turn == "the directory above a link" else os.unlink(link)
        if turn == "the directory above a link":
            os.symlink("was", store + "/in")
        elif turn == "another link":
            os.symlink("/usr", link)
        elif turn == "a file":
            open(link, "w").close()
        return real(self, cover, ways)
    monkeypatch.setattr(made.Maker, "cover", start)
    got = world.launch()
    assert isinstance(got, Refused) and ("became a symbolic link" if "above" in turn else "is not the symbolic link that this launch looked at") in got.messages[0]
    assert not (world.session / "bwrap.args").exists() and (turn != "another link" or os.readlink(link) == "/usr") and (turn != "a file" or os.path.isfile(link))


def test_a_directory_that_a_pin_lacks_is_made_below_no_link(world, monkeypatch):
    world.declare("%J/sub/no/x", "own")

    def turned(self, lacking, real=made.Maker.pins):
        os.rename(world.project / "sub", world.project / "was")
        os.symlink(str(world.ext / "d"), world.project / "sub")
        return real(self, lacking)
    monkeypatch.setattr(made.Maker, "pins", turned)
    assert "became a symbolic link" in world.launch().messages[0] and os.listdir(world.ext / "d") == ["in"]


def test_a_directory_is_made_in_the_one_that_was_opened(world, monkeypatch):
    """Whatever its name leads to by then."""
    world.declare("%J/sub/no/x", "own")

    def opens(path, tops, real=made.opened):
        fd = real(path, tops)
        if path == world.path("%J/sub"):
            os.rename(world.project / "sub", world.project / "was")
            os.symlink(str(world.ext / "d"), world.project / "sub")
        return fd
    monkeypatch.setattr(made, "opened", opens)
    world.launch()
    assert os.listdir(world.ext / "d") == ["in"] and "no" in os.listdir(world.project / "was")


def test_a_line_below_a_layer_starts_where_the_host_lacks_the_directory_above_it(world):
    """The project copy-on-write, a directory of it that is there, and in that one a line's place whose own directory is not: each part is made in the role's own directory of the layer, and nothing in the project."""
    world.declare("%J/sub/new/x", "own")
    got = world.launch(world.words("--overlay"))
    upper = world.state / "upper/project"
    assert not isinstance(got, Refused) and world.question.pinned == [world.path("%J/sub/new")] and (upper / "sub/new").is_dir() and not (world.project / "sub/new").exists()


@pytest.mark.parametrize("what", ["dir", "file"])
def test_a_store_that_does_not_show_and_was_never_made_has_an_empty_one_in_its_stead(world, what):
    p = world.declare("%J/sub" if what == "dir" else "%J/f", "copy")
    store = world.read(p, what)
    os.rmdir(store) if what == "dir" else os.unlink(store)
    words = ["--bind", str(world.project), str(world.project), "--bind", store, p, *(["--tmpfs", p] if what == "dir" else ["--ro-bind", world.path("%X/f"), p])]
    got = world.launch(words)
    empty = got["list"][got["list"].index(p) - 1]
    assert empty.startswith(str(world.session)) and (os.path.isdir if what == "dir" else os.path.isfile)(empty) and not os.path.lexists(store)


@pytest.mark.parametrize("has", [False, True])
def test_a_pins_directory_in_a_store_that_a_read_makes_is_there_after_it(world, has):
    """What was copied may have it; where it has not, it is made, by the mode that bwrap would give it."""
    p = world.declare("%J/sub", "copy")
    world.declare("%J/sub/in/deep/x", "own")
    world.declare("%J/no/x", "own")
    if has:
        os.mkdir(world.path("%J/sub/in/deep"), 0o755)
        os.chmod(world.path("%J/sub/in/deep"), 0o755)
    store = world.read(p)
    words = world.words()
    os.rmdir(store)
    got = world.launch(words)
    assert not isinstance(got, Refused) and (world.project / "no").is_dir() and store + "/in" in world.started
    assert open(store + "/g").read() == "x" and stat.S_IMODE(os.stat(store + "/in/deep").st_mode) == (0o755 if has else 0o700)


def test_a_read_goes_where_the_way_of_its_source_led_and_a_store_that_it_will_make_is_there(world):
    link = world.link("%X/l", "d")
    p = world.declare("%J/sub", "copy", link)
    store = world.read(p)
    os.rmdir(store)
    world.record.add(core_links.Link(p, *core_links.followed(link), "dir", "copy"))
    got = world.launch(["--bind", str(world.project), str(world.project), "--bind", store, p])
    assert not isinstance(got, Refused) and os.listdir(store) == ["in"] and [p, "rw", store, "-"] in world.view


# ---- a session that joins ----

def test_what_a_session_that_joins_reads_is_what_was_judged(world):
    link = world.link("%X/l", "d")
    a, b, c = world.declare("%J/sub", "copy", link), world.declare("%H/w", "copy-on-write", link), world.declare("%J/f", "own")
    for p, mode in (a, "copy"), (b, "copy-on-write"):
        world.record.add(core_links.Link(p, *core_links.followed(link), "dir", mode))
    lower = mounted.LOWER + "0"
    world.joins = [Join("dir", "sub", a, link), Join("layer", "w", b, "", "0"), Join("file", "f", c)]
    got = world.launch([*world.words(), "--ro-bind", link, lower])
    d = str(world.ext / "d")
    assert got["joins"] == ["dir", "sub", a, d, "", "layer", "w", b, "-", "0", "file", "f", c, "-", ""] and got["list"][-3:] == ["--ro-bind", d, lower]
    assert world.started[-7:-4] == ["--ro-bind-judged", d, lower]


# ---- what bwrap is started with ----

def test_what_was_judged_is_opened_and_a_line_of_the_sandboxs_own_is_as_it_was(world):
    """Each kind of mount: the project, a declared path, one that a link moved to what the role sees and to what it does not, a store, a pin; and what an approved link brings."""
    x, e = world.link("%J/x", "%X/d"), world.link("%J/found", "%X/e")
    (world.ext / "e").mkdir()
    world.link("%J/y", "sub/in")
    world.declare("%J/x", "read-write")
    world.declare("%J/y", "read-only")
    world.declare("%J/f", "own")
    world.declare("%H/v", "read-only", "%X/f")
    for p, mode in (x, "read-write"), (e, "read-write"):
        world.record.add(core_links.Link(p, *core_links.followed(p), "dir", mode))
    got = world.launch()
    assert not isinstance(got, Refused), got.messages
    ways = {world.started[n + 2].replace(str(world.project), "%J").replace(str(world.home), "%H").replace(str(world.ext), "%X"): w for n, w in enumerate(world.started) if mounting(w)}
    assert ways == {"/usr": "--ro-bind", "%J": "--bind-judged", "%X/d": "--bind-judged", "%X/e": "--bind-judged", "%J/sub/in": "--ro-bind-judged", "%J/sub": "--bind-judged", "%J/f": "--bind-own", "%H/v": "--ro-bind-judged"}
    assert stat.S_IMODE(os.stat(world.session / "bwrap.args").st_mode) == 0o600


def test_the_agents_base_and_what_an_account_shows_of_it_are_opened(world):
    base, account = world.home / ".claude", world.state / "claude/accounts/x"
    for d in base / "skills", account:
        d.mkdir(parents=True)
    head = ["--tmpfs", str(world.home)]
    world.launch([*head, "--bind", str(base), str(base)])
    assert world.started[3:] == ["--bind-judged", str(base), str(base)]
    world.account = Account(str(account), str(base))
    world.launch([*head, "--bind", str(account), str(base), "--ro-bind", str(base / "skills"), str(base / "skills")])
    assert world.started[3:] == ["--bind-own", str(account), str(base), "--ro-bind-judged", str(base / "skills"), str(base / "skills")]


def test_a_store_at_a_place_that_no_line_names_is_opened_as_asbs_own_and_is_no_link(world, monkeypatch):
    """What the sessions that join have, say: nobody but asb says what is there."""
    s = world.store("/stage")
    assert not isinstance(world.launch([*world.words(), "--bind", s, "/run/agent-sandbox-stage"]), Refused)
    assert world.started[-3:] == ["--bind-own", s, "/run/agent-sandbox-stage"]
    os.rename(s, s + ".was")
    os.symlink(s + ".was", s)
    monkeypatch.setattr("sys.path", list(sys.path))
    with pytest.raises(SystemExit, match=re.escape(s) + " became a symbolic link while this launch looked at it"):
        start.main(["/none", str(world.session / "bwrap.args"), str(world.home), str(world.project), "--", "true"])


def test_a_store_is_asbs_own_where_the_user_has_its_state_elsewhere(world):
    """The state directory a link of the user's: the role's copy is bound, and not what the link of the line leads to."""
    p = world.link("%J/l", "%X/d")
    world.declare("%J/l", "copy")
    world.record.add(core_links.Link(p, *core_links.followed(p), "dir", "copy"))
    words = world.words()
    state = world.home / ".local/state/agent-sandbox"
    os.rename(state, world.top / "disk")
    state.symlink_to(world.top / "disk")
    got = world.launch(words)
    assert not isinstance(got, Refused), got.messages
    n = world.started.index("--bind-own")
    assert world.started[n + 1:n + 3] == [world.store(p), world.path("%X/d")]


@pytest.mark.parametrize("word", sorted([*start.options(), start.WAIT, start.FILTER]))
def test_a_value_that_reads_as_a_word_of_the_starts_refuses_the_launch_and_says_so(world, word, monkeypatch):
    """It would be taken for that, and what comes after it for a path. The launch asks nothing before that, and leaves nothing, though a link waits and a pin lacks its directory. As any part of another value it is one."""
    world.link("%J/l", "%X/d")
    world.declare("%J/l", "read-only")
    world.declare("%J/no/x", "own")
    words, before = world.words(), world.host()
    monkeypatch.setattr(type(world.gate), "gate", lambda *_: pytest.fail("asked"))
    got = world.launch([*words, "--setenv", "X", word])
    assert world.view is None and world.host() == before
    monkeypatch.undo()
    world.declared.clear()
    assert isinstance(got, Refused) and got.messages == ("bwrap's --setenv X is to have the value %s, a word that asb keeps for itself there. Give it another value. Refusing to launch" % word,)
    assert not (world.session / "bwrap.args").exists()
    assert not isinstance(world.launch([*world.words(), "--setenv", "X", word + " "]), Refused) and world.started[world.started.index("X") - 1:][:3] == ["--setenv", "X", word + " "]


def test_a_variables_name_that_reads_as_one_does_too(world):
    got = world.launch([*world.words(), "--setenv", "--bind-own", "x"])
    assert isinstance(got, Refused) and "bwrap's --setenv is to have the value --bind-own, a word" in got.messages[0]


def test_a_devices_directory_goes_to_bwrap_by_its_name_and_so_does_what_is_pinned_in_it(world):
    """bwrap has no word for a device by a descriptor."""
    d = str(world.ext / "d")
    assert not isinstance(world.launch([*world.words(), "--dev-bind", d, "/dev/x"]), Refused) and world.started[-3:] == ["--dev-bind", d, "/dev/x"]


def test_a_links_text_that_reads_as_a_word_of_the_starts_refuses_the_launch(world):
    """The package itself makes the link again, where the role would not see it."""
    (world.home / "--bind-own").mkdir()
    path = world.link("%J/l", "%H/m")
    world.link("%H/m", "--bind-own")
    world.declare("%J/l", "read-only")
    world.record.add(core_links.Link(path, *core_links.followed(path), "dir", "read-only"))
    got = world.launch()
    assert isinstance(got, Refused) and "bwrap's --symlink is to have the value --bind-own, a word" in got.messages[0] and not (world.session / "bwrap.args").exists()


@pytest.mark.parametrize("mode", MODES)
def test_no_source_of_a_declared_path_goes_to_bwrap_by_its_name(tmp_path, mode):
    """Whatever its place and its source are."""
    for seed in range(40):
        draw = random.Random("%s %d" % (mode, seed))
        w = drawn(tmp_path, draw, DIRS, state=STATE)
        w.__class__ = World
        w.ready()
        for at, p in list(w.declared.items()):
            w.declared[at] = p._replace(mode=mode)
        words = w.words()
        of_a_host_that_stands(w.launch(words), seed)
        for x in w.gate.links.waiting().links:
            w.record.add(x)
        if not isinstance(of_a_host_that_stands(w.launch(words), seed), Refused):
            assert {w.started[n + 1] for n, x in enumerate(w.started) if x in ("--bind", "--ro-bind")} <= {"/usr"} and "--overlay" not in w.started, seed


def test_a_layer_is_a_blank_for_bwrap_which_waits_until_it_is_mounted(world):
    """Each that shows is in the session's file, in the list's order, by where the way of its source led; one that another mount hides is a blank alone."""
    a, b, c = world.declare("%J/sub", "copy-on-write", world.link("%X/l", "d")), world.declare("%J/sub/in", "copy-on-write", world.store("/x")), world.declare("%H/v", "copy-on-write", "%X/d")
    for p in (a,):
        world.record.add(core_links.Link(p, *core_links.followed(str(world.ext / "l")), "dir", "copy-on-write"))
    got = world.launch([*world.words(), "--tmpfs", c])
    assert not isinstance(got, Refused), got.messages
    up = lambda at: str(world.state / "upper" / at.strip("/").replace("/", "_"))  # noqa: E731
    assert (world.session / "layers").read_text().split("\0") == [a, "judged", str(world.ext / "d"), up(a), up(a) + ".work", b, "own", world.store("/x"), up(b), up(b) + ".work", ""]
    assert stat.S_IMODE(os.stat(world.session / "layers").st_mode) == 0o600
    s = world.started
    assert [s[n + 1] for n, w in enumerate(s) if w == "--tmpfs"] == [str(world.home), c, a, b, c] and s[-4:] == ["--dir", "/run/agent-sandbox-layers", "--block-pipe", str(world.session / "layers.go")]
    assert got["list"].count("--overlay") == 3  # what the engine tells of the launch is as it was


def test_a_launch_with_no_layer_waits_for_nobody(world):
    world.declare("%J/sub", "read-only")
    world.launch()
    assert not (world.session / "layers").exists() and not {"--block-pipe", "/run/agent-sandbox-layers"} & set(world.started)


# ---- what is said ----

def test_the_pinned_are_said_as_a_person_has_them(world):
    world.launch()
    j, h = str(world.project), str(world.home)
    text = mounted.named([j, j + "/a", h + "/.claude/projects/-p/x", h + "/.claude/-pq", "/ext"], world.question.told, "-p")
    assert text.endswith("): ., ./a, ~/.claude/projects/{slug}/x, ~/.claude/-pq, /ext")


def test_nothing_is_made_through_a_link_at_the_projects_place(tmp_path):
    """A launch begins in a real path."""
    w, tops = World(tmp_path), []
    mounted.Launch(w.of, str(w.session), w.decided(), w.gate, lambda x: tops.extend(x) or w.by(x), w.environ, w.declined, False)
    assert str(w.home) in tops and str(w.project) not in tops
