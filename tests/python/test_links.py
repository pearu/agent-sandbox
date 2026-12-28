"""The links that lead out of what a project's launches were given (agent_sandbox/core/links.py, trust/links.py; #504, Stage 5a): by clause, by hand; over whole trees made from the tables, held to what is true of each of them; and beside the rule that bash
keeps for a launch with nothing to ask."""

import itertools
import os
import subprocess

import pytest

from agent_sandbox.core import links as core_links
from agent_sandbox.core import profiles, sha256_text
from agent_sandbox.core.connect import Of
from agent_sandbox.core.links import Link, NotRecorded, Record, Step, followed
from agent_sandbox.core.protected import Guard
from agent_sandbox.trust.links import Links
from conftest import ROOT
from odd_names import NAMES


class Case:
    """A home, a project in it, and what is outside of both; a role's launch showed the project read-write, and DECLARED (path, source, mode)."""

    def __init__(self, top):
        self.home, self.project, self.out = str(top / "home"), str(top / "home/proj"), str(top / "home/out")
        for d in (self.project + "/sub", self.out + "/d/in", self.home + "/.ssh"):
            os.makedirs(d)
        for f in (self.out + "/f", self.out + "/d/in/x", self.home + "/.ssh/id"):
            open(f, "w").close()
        self.environ = {"HOME": self.home, "PATH": "/usr/bin:/bin"}
        self.declared = []
        os.makedirs(self.home + "/.config/agent-sandbox/trust")
        self.record = Record(self.project, self.home)
        self.view()

    def view(self, *more, role="a"):
        """MORE, mounts: (at, kind, source, mode)."""
        rows = [(self.home, "other", "", "-"), ("/usr", "ro", "/usr", "-"), (self.project, "rw", self.project, "read-write"), *more, *((p, "connect", s, m) for p, s, m in self.declared)]
        with open(self.record.path + ".view." + sha256_text("claude/" + role), "w", errors="surrogateescape") as f:
            f.writelines("\t".join(r) + "\n" for r in rows)

    @property
    def links(self):
        state, root = self.home + "/.local/state/agent-sandbox", self.home + "/.local/share/agent-sandbox/conda"
        c = profiles.contract_of(os.path.join(ROOT, "profiles"), "claude", self.environ)
        return Links(self.project, self.home, state, root, (Of(c, Guard(self.home, state, root, c.base.path, c.accounts.files), self.project, "", str),))

    def waiting(self):
        return self.links.waiting()


@pytest.fixture
def case(tmp_path):
    return Case(tmp_path)


def link(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    os.symlink(text, path)
    return path


# ---- the way of a path ----

def by_the_kernel(path):
    """Where PATH leads, by the kernel; None: nowhere, by too many links."""
    try:
        os.stat(path)
    except FileNotFoundError:
        pass
    except OSError:
        return None
    return os.path.realpath(path)


TEXTS = ["d", "../out/d", "%O/d", "%O/./d//in/../", "f", "none", "l0", "/", "..", ".", "l1/in", "%P/sub", "l2/../f"]


@pytest.mark.parametrize("texts", [*itertools.product(TEXTS, repeat=2)])
def test_a_way_leads_where_the_kernel_goes(case, texts):
    os.symlink(case.out + "/d", case.out + "/l2")
    for i, t in enumerate(texts):
        os.symlink(t.replace("%O", case.out).replace("%P", case.project), "%s/l%d" % (case.out, i))
    for p in ("l0", "l1", "l0/in", "l1/in/x"):
        path, to = case.out + "/" + p, None
        to = followed(path)
        if by_the_kernel(path) is None:
            assert to is None or not os.path.exists(path)
        else:
            assert to is not None and to[1] == os.path.realpath(path)
            assert all(os.readlink(s.link) == s.text and not os.path.islink(os.path.dirname(s.link)) for s in to[0])


@pytest.mark.parametrize("n, there", [(1, True), (40, True), (41, False)])
def test_forty_links_and_no_more(case, n, there):
    for i in range(n):
        os.symlink(str(i + 1) if i + 1 < n else case.out + "/d", "%s/%d" % (case.out, i))
    to = followed(case.out + "/0")
    assert (to is not None) == there == os.path.exists(case.out + "/0")


# ---- whole trees ----

SHAPES = {"a directory": ("%O/d", 1), "a file": ("%O/f", 1), "through another": ("%P/m", 1), "dots": ("../out//d/in/..", 1), "nothing": ("%O/no", 0), "itself": ("l", 0), "what the role sees": ("%P/sub", 0), "the system's": ("/usr/bin", 0),
          "a store": ("%H/.ssh", 0), "in a store": ("%H/.ssh/id", 0), "the home": ("%H", 0), "the root": ("/", 0), "the approvals": ("%H/.config/agent-sandbox/trust", 0)}
PLACES = {"scan": "read-write", "declared": "read-only", "copied": "copy"}


def lay(case, shape, place, name="l"):
    """A link of SHAPE at a PLACE."""
    text = SHAPES[shape][0]
    for a, b in ("%O", case.out), ("%P", case.project), ("%H", case.home):
        text = text.replace(a, b)
    if not os.path.lexists(case.project + "/m"):
        os.makedirs(case.home + "/more")
        link(case.home + "/more/m", case.out + "/d")
        os.symlink(case.home + "/more/m", case.project + "/m")
    path = link(case.project + "/" + name, text)
    if place != "scan":
        case.declared.append((path, path, PLACES[place]))
    case.view()
    return path


def rest(case, path):
    return [x for x in case.waiting().links if x.path == path]


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("shape", SHAPES)
def test_what_waits_is_what_gives_the_role_something(case, shape, place):
    path = lay(case, shape, place)
    found = rest(case, path)
    assert len(found) == SHAPES[shape][1]
    for x in found:
        assert (x.target, x.mode, os.path.isdir(x.target)) == (os.path.realpath(path), PLACES[place], x.kind == "dir")


TURNS = {"another place": lambda c, p: (os.unlink(p), os.symlink(c.out + "/f", p)), "another text to the same": lambda c, p: (os.unlink(p), os.symlink(c.out + "/./d", p)), "the place a file": lambda c, p: (os.rename(c.out + "/d", c.out + "/dd"), open(c.out + "/d", "w").close()),
         "the place a link": lambda c, p: (os.rename(c.out + "/d", c.out + "/dd"), os.symlink("dd", c.out + "/d")), "a link above it": lambda c, p: (os.rename(c.out, c.home + "/moved"), os.symlink("moved", c.out)), "nothing": lambda c, p: None}


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("turn", TURNS)
def test_an_approval_is_of_the_link_as_it_is_read(case, turn, place):
    path = lay(case, "a directory", place)
    for x in case.waiting().links:
        case.record.add(x)
    assert rest(case, path) == []
    TURNS[turn](case, path)
    now = rest(case, path)
    assert bool(now) == (turn != "nothing") and all(x.line not in case.record.lines() for x in now)


GRANTS = {("read-write", m): True for m in ("read-write", "read-only", "copy", "seed-only", "copy-on-write")} | {("read-only", m): m != "read-write" for m in ("read-write", "read-only", "copy", "seed-only", "copy-on-write")} | {("copy", m): False for m in ("read-write", "read-only", "copy")}
CHILDREN = {"in it": ("p/d", "%O/d", True), "deep in it": ("p/d/in/x", "%O/d/in/x", True), "over a link that stays in it": ("p/s", "%O/d", True), "over a link that leaves it": ("p/q", "%H/more", False), "by its name alone": ("p-d", "%O/d", False)}


@pytest.mark.parametrize("child", CHILDREN)
@pytest.mark.parametrize("parent, mode", GRANTS)
def test_a_parent_covers_what_lies_in_it_by_where_both_lead(case, parent, mode, child):
    at, target, inside = CHILDREN[child]
    os.makedirs(case.home + "/more")
    link(case.out + "/s", "d")
    link(case.out + "/q", "../more")
    link(case.project + "/p", case.out)
    link(case.project + "/p-d", case.out + "/d")
    path = case.project + "/" + at
    case.declared = [(case.project + "/p", case.project + "/p", parent), (path, path, mode)]
    case.view((case.project, "ro", case.project, "-"))
    (p,), (c,) = rest(case, case.project + "/p"), [x for x in rest(case, path) if x.mode == mode]
    assert c.target == target.replace("%O", case.out).replace("%H", case.home)
    case.record.add(p)
    assert (c not in case.waiting().links) == (inside and GRANTS[parent, mode])


def odd(case, where):
    """A link for each odd name, as its own or as what it leads to; by its path, the name."""
    out = {}
    for n, name in enumerate(NAMES):
        os.mkdir("%s/%d" % (case.project, n))
        if where == "target":
            os.makedirs("%s/%d/%s" % (case.out, n, name))
        out[link("%s/%d/%s" % (case.project, n, name if where == "link" else "l"), "%s/%d/%s" % (case.out, n, name) if where == "target" else case.out + "/d")] = name
    return out


@pytest.mark.parametrize("where", ["link", "target"])
def test_a_link_is_one_value_or_is_said_to_be_none(case, where):
    """` -> ` ends a link's name, on record, and not its text."""
    ends = ("\t", "\n", " ; ", *([" -> "] if where == "link" else []))
    fit = {path for path, name in odd(case, where).items() if not any(x in name for x in ends)}
    waits = case.waiting()
    assert {x.path for x in waits.links} == fit and len(waits.links) == len(fit) and len(waits.said) == len(NAMES) - len(fit)
    for x in waits.links:
        case.record.add(x)
    assert len(case.record.lines()) == len(fit) and case.waiting().links == []


# ---- what a view says ----

def test_a_declared_link_is_judged_without_what_links_brought(case):
    """The launch put the target at its own place, as the link leads there: that is no reason to say that the role has it. It is one, where the file declares that place too."""
    path = link(case.project + "/l", case.out + "/d")
    case.declared = [(path, path, "read-only")]
    case.view((case.out + "/d", "ro", case.out + "/d", "-"))
    assert [x.path for x in case.waiting().links] == [path]
    case.declared.append((case.out + "/d", case.out + "/d", "read-only"))
    case.view((case.out + "/d", "ro", case.out + "/d", "read-only"))
    assert case.waiting().links == []


def test_a_link_is_looked_for_in_what_a_plain_mount_shows_and_nowhere_else(case):
    """Not in what another mount shows, by its name, whatever is in that; nor among asb's own stores."""
    state = case.home + "/.local/state/agent-sandbox"
    for d in (case.project + "/s*", case.project + "/s[u]b", case.home + "/.local/x", state):
        os.makedirs(d)
        link(d + "/l", case.out + "/d")
    link(case.project + "/sub/l", case.out + "/d")
    case.view((case.project + "/s*", "rw", state + "/x", "-"), (case.project + "/s[u]b", "rw", state + "/y", "-"), (case.home + "/.local", "ro", case.home + "/.local", "read-only"))
    assert [(x.path, x.mode) for x in case.waiting().links] == [(case.home + "/.local/x/l", "read-only"), (case.project + "/sub/l", "read-write")]


def test_a_parent_stands_before_its_children_and_covers_them(case):
    link(case.project + "/p", case.out)
    paths = [case.project + "/" + x for x in ("p", "p/d", "p/d/in", "p-d")]
    link(paths[3], case.out + "/f")
    case.declared = [(p, p, "read-write") for p in reversed(paths)]
    case.view()
    found = case.waiting().links
    assert [x.path for x in found] == [paths[0], paths[3], paths[1], paths[2]]
    case.record.add(found[0])
    assert [x.path for x in case.waiting().links] == [paths[3]] and [x.covered(case.record.lines()) for x in found] == ["", "", paths[0], paths[0]]


@pytest.mark.parametrize("mode", ["own", "hide", "", "-"])
def test_what_takes_nothing_from_its_source_needs_no_approval(case, mode):
    path = link(case.project + "/l", case.out + "/d")
    case.declared = [(path, path, mode)]
    case.view((case.project, "ro", case.project, "-"))
    assert case.waiting().links == []


def test_a_home_that_is_a_link_is_where_things_are(tmp_path):
    (tmp_path / "really").mkdir()
    (tmp_path / "home").symlink_to("really")
    case = Case(tmp_path)
    path = link(case.home + "/l", "out/d")
    case.declared = [(path, path, "read-only"), (case.home + "/plain", case.home + "/out/d", "read-only")]
    case.view()
    (x,) = case.waiting().links
    assert (x.path, x.target, x.way) == (path, case.home + "/out/d", (Step(os.path.realpath(case.home) + "/l", "out/d"),))


def test_a_home_that_is_a_link_is_on_no_way_wherever_the_project_is(tmp_path):
    """With the project elsewhere, over two links below the home."""
    (tmp_path / "really").mkdir()
    (tmp_path / "home").symlink_to("really")
    case = Case(tmp_path)
    case.project = str(tmp_path / "elsewhere")
    os.mkdir(case.project)
    case.record = Record(case.project, case.home)
    link(case.home + "/m", "out/d")
    path = link(case.home + "/l", "m")
    case.declared = [(path, path, "read-only")]
    case.view()
    (x,) = case.waiting().links
    real = os.path.realpath(case.home)
    assert (x.path, x.target, x.way) == (path, case.home + "/out/d", (Step(real + "/l", "m"), Step(real + "/m", "out/d")))


def test_a_link_to_what_a_role_has_from_asbs_own_state_is_said(case):
    """As the agent that asb installed, which a launch shows at its own path: no declaration may name it, and a link there gives the role nothing."""
    d = case.links.state + "/claude/install/1"
    os.makedirs(d)
    link(case.project + "/l", d)
    case.view((d, "ro", d, "-"))
    w = case.waiting()
    assert w.links == [] and len(w.said) == 1 and w.said[0].startswith("connect: ~/proj/l is reached through a symbolic link")


@pytest.mark.parametrize("text", ["", "\n", "a\n", "a\tb\tc\n", "\t\t\t\t\n", "a\tb\tc\tdir\tread-write\tx\n", "a\tb\tc\tdir\tread-write"])
def test_a_record_of_any_text_approves_what_it_says_and_keeps_its_lines(case, text):
    with open(case.record.path, "w") as f:
        f.write(text)
    path = lay(case, "a directory", "scan")
    (x,) = rest(case, path)
    case.record.add(x)
    assert set(case.record.lines()) == {x.line, *(y for y in text.split("\n") if y or "\n\n" in "\n" + text)} | ({""} if text == "\n" else set())


def test_two_that_record_at_once_lose_nothing(case):
    import threading
    xs = [Link("/p/%d" % i, (Step("/p/%d" % i, "/t"),), "/t", "dir", "copy") for i in range(24)]
    ts = [threading.Thread(target=case.record.add, args=(x,)) for x in xs]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert set(case.record.lines()) == {x.line for x in xs}


def test_what_no_declaration_may_name_is_said_once_and_does_not_wait(case):
    link(case.project + "/keys", case.home + "/.ssh")
    os.rename(case.home + "/.ssh", case.home + "/kept")
    os.symlink("kept", case.home + "/.ssh")  # the store is a link itself: by its name, and by where it leads
    link(case.project + "/kept", case.home + "/kept")
    link(case.project + "/login", case.home + "/.claude/.credentials.json")
    os.mkdir(case.home + "/.claude")
    open(case.home + "/.claude/.credentials.json", "w").close()
    case.view(role="b")
    w = case.waiting()
    assert w.links == [] and [x.split(" is reached ")[0] for x in w.said] == ["connect: ~/proj/" + x for x in ("kept", "keys", "login")]
    assert w.said[0] == "connect: ~/proj/kept is reached through a symbolic link (%s/kept -> %s/kept) to ~/kept, which stands for '~/proj/kept = read-write outside:~/kept'; as written that is refused, so the link is: refusing 'outside:~/kept' ('%s/kept' is the secret store '%s/.ssh')." % (case.project, *[case.home] * 3)


def test_a_launch_needs_what_its_own_paths_are_reached_through(case):
    """Not what lies in a directory, nor what another role's paths need; and with no view on record, nothing is known of it."""
    link(case.project + "/found", case.out + "/d")
    a, b = link(case.project + "/a", case.out + "/d"), link(case.project + "/b", case.out + "/f")
    case.declared = [(a, a, "read-only")]
    case.view()
    case.declared = [(b, b, "copy")]
    case.view(role="b")
    assert [[(x.path, x.mode) for x in case.links.needed("claude", r).links] for r in ("a", "b", "c")] == [[(a, "read-only")], [(b, "copy")], []]
    assert {x.path for x in case.waiting().links} == {case.project + "/found", a, b}


def test_a_parent_covers_a_child_whose_own_way_cannot_be_on_record(case):
    """It needs no approval, and so nothing is said of it; without the parent it is said that it can have none."""
    p = link(case.project + "/p", case.out)
    os.mkdir(case.out + "/x ; y")
    os.symlink("x ; y", case.out + "/c")
    case.declared = [(p, p, "read-write"), (p + "/c", p + "/c", "read-only")]
    case.view((case.project, "ro", case.project, "-"))
    w = case.waiting()
    assert [x.path for x in w.links] == [p] and len(w.said) == 1
    case.record.add(w.links[0])
    assert case.waiting() == ([], [])


def test_a_parent_of_two_links_covers_by_both(case):
    """A child's way begins with its parent's whole way, each link of it, and not with its first alone."""
    a, b = Step("/p", "/m"), Step("/m", "/t")
    parent = Link("/p", (a, b), "/t", "dir", "read-write").line
    ways = {(a, b): True, (a, b, Step("/t/x", "y")): True, (a,): False, (a, Step("/m", "/t2")): False, (b,): False, (Step("/p", "/m ; /m -> /t"),): False}
    assert {w: Link("/p/x", w, "/t/x", "dir", "copy").within(parent) for w in ways} == ways


SEEN = {"read-only": ("ro", "%", True), "a file read-write": ("rwfile", "%", True), "an empty directory of its own": ("tmpfs", "", False), "a store at its place": ("rw", "%H/.local/state/agent-sandbox/s", False), "another place": ("ro", "%H/more", False), "a copy-on-write": ("overlay", "%", False)}


@pytest.mark.parametrize("seen", SEEN)
def test_the_role_has_a_target_where_the_host_s_own_shows_at_its_place(case, seen):
    kind, source, there = SEEN[seen]
    d = case.out + "/d"
    path = link(case.project + "/l", d + "/in")
    case.view((d, kind, d if source == "%" else source.replace("%H", case.home), "-"))
    assert rest(case, path) == [] if there else len(rest(case, path)) == 1


def test_the_last_mount_at_a_place_is_the_one_that_shows(case):
    path, d = link(case.project + "/l", case.out + "/d"), case.out + "/d"
    case.view((d, "tmpfs", "", "-"), (d, "ro", d, "-"))
    assert rest(case, path) == []
    case.view((d, "ro", d, "-"), (d, "tmpfs", "", "-"))
    assert len(rest(case, path)) == 1


def test_what_an_approved_link_brought_is_no_reason_that_a_declared_one_leads_there(case):
    link(case.project + "/l", case.out + "/d")
    case.record.add(case.waiting().links[0])
    path = link(case.home + "/s", case.out + "/d/in")
    case.declared = [(path, path, "read-only")]
    case.view((case.out + "/d", "rw", case.out + "/d", "-"))
    assert [x.path for x in case.waiting().links] == [path]


def test_a_declared_path_is_followed_from_its_source(case):
    """The link that its source is counts, and one that lies at the path itself, in the project, is not looked for a second time."""
    source, path = link(case.home + "/s", case.out + "/d"), link(case.project + "/l", case.out + "/f")
    case.declared = [(path, source, "read-only")]
    case.view()
    assert [(x.path, x.way, x.target) for x in case.waiting().links] == [(path, (Step(source, case.out + "/d"),), case.out + "/d")]


def test_a_source_that_leads_to_the_declared_path_itself_brings_nothing(case):
    source = link(case.home + "/s", case.out + "/d")
    case.declared = [(case.out + "/d", source, "copy")]
    case.view()
    assert case.waiting().links == []


def test_every_view_of_the_project_is_read_and_no_other(case):
    """Not one that a launch is writing, nor another project's; one that cannot be read has nothing, and ends nothing."""
    paths = [link(case.home + "/" + x, case.out + "/d") for x in "abcd"]
    for role, path in zip("abcd", paths, strict=True):
        case.declared = [(path, path, "read-only")]
        case.view(role=role)
    os.rename(case.links.view("claude", "c"), case.links.view("claude", "c") + ".7.tmp")
    os.rename(case.links.view("claude", "d"), Record("/another", case.home).path + ".view.d")
    os.mkdir(case.record.path + ".view.0")
    os.symlink("none", case.record.path + ".view.1")
    assert [x.path for x in case.waiting().links] == paths[:2]


def test_with_no_approvals_nothing_is_known(tmp_path):
    links = Links(str(tmp_path / "proj"), str(tmp_path), "", "", ())
    assert links.waiting() == links.needed("claude", "a") == ([], [])


def test_with_no_profile_what_no_declaration_may_name_is_the_same(case):
    link(case.project + "/keys", case.home + "/.ssh")
    w = case.links.__class__(case.project, case.home, case.links.state, case.links.root, ()).waiting()
    assert w.links == [] and len(w.said) == 1


def test_a_directory_that_cannot_be_listed_has_no_links_and_ends_nothing(case):
    for d in ("0", "1", "2"):
        link("%s/%s/l" % (case.project, d), case.out + "/d")
    os.chmod(case.project + "/1", 0)
    try:
        assert [x.path for x in case.waiting().links] == [case.project + "/0/l", case.project + "/2/l"]
    finally:
        os.chmod(case.project + "/1", 0o755)


def test_a_mount_whose_place_is_a_link_now_is_not_searched(case):
    link(case.home + "/moved/l", case.out + "/d")
    os.symlink("moved", case.home + "/m")
    case.view((case.home + "/m", "ro", case.home + "/m", "read-only"))
    assert case.waiting().links == []


def test_what_no_declaration_may_name_is_said_of_one_on_record_too(case):
    path = link(case.project + "/keys", case.home + "/.ssh")
    case.record.add(Link(path, (Step(path, case.home + "/.ssh"),), case.home + "/.ssh", "dir", "read-write"))
    assert case.waiting().links == [] and len(case.waiting().said) == 1


@pytest.mark.parametrize("what", ["the record cannot be read", "the record is a directory", "the lock is one", "there is a file for the directory"])
def test_a_link_that_cannot_be_recorded_is_not_and_the_record_stays(case, what):
    """The path that could not be written is named."""
    r = case.record.path
    if what == "the record cannot be read":
        with open(r, "w") as f:
            f.write("kept\n")
        os.chmod(r, 0)
    elif what == "there is a file for the directory":
        case = Links(case.project, case.out + "/f", "", "", ())
        r = os.path.dirname(case.record.path)
    else:
        os.mkdir(r if what == "the record is a directory" else r + ".lock")
    with pytest.raises(NotRecorded) as e:
        case.record.add(Link("/p", (Step("/p", "/t"),), "/t", "dir", "copy"))
    assert e.value.path == (r + ".lock" if what == "the lock is one" else r)
    if what == "the record cannot be read":
        os.chmod(r, 0o600)
        with open(r) as f:
            assert f.read() == "kept\n"


def test_the_first_link_that_is_approved_makes_the_place_of_the_record(tmp_path):
    r = Record("/p", str(tmp_path))
    r.add(Link("/p", (Step("/p", "/t"),), "/t", "dir", "copy"))
    assert r.lines() == ["/p\t/p -> /t\t/t\tdir\tcopy"]


# ---- beside bash's own ----

def test_bash_has_the_same_rule_of_what_is_approved_and_covered(case):
    """Its copy, for a launch with nothing to ask, until the binds are the package's."""
    P, T = link(case.project + "/l", case.out + "/d"), case.out + "/d"
    parents = [Link(P, (Step(P, T),), T, k, m) for k, m in (("dir", "read-write"), ("dir", "read-only"), ("dir", "copy"), ("dir", "copy-on-write"), ("file", "read-write"))]
    children = [Link(p, w, t, "file", m) for p in (P, P + "/x", P + "x") for t in (T, T + "/x", T + "x") for w in ((Step(P, T),), (Step(P, T), Step(T + "/x", "y")), (Step(case.project + "/m", T),), (Step(P, T + "x"),)) for m in ("read-write", "read-only", "copy")] + [Link(P, (Step(P, T),), T, "dir", "copy")]  # whose line another's begins with
    M = link(case.project + "/m", T)  # and a parent over two links
    K = link(case.project + "/k", M)
    parents.append(Link(K, (Step(K, M), Step(M, T)), T, "dir", "read-write"))
    children += [Link(K + "/x", w, T + "/x", "file", "copy") for w in ((Step(K, M),), (Step(K, M), Step(M, T)), (Step(K, M), Step(M, T + "x")), (Step(K, M), Step(M, T), Step(T + "/x", "y")), (Step(M, T),))]
    asked, want = [], []
    for p in parents:
        for c in children:
            asked += [p.line, c.line]
            want.append("%d%d" % (c.line == p.line, c.within(p.line)))
    # its record's path is of its own finding once, and then given: a process each time
    script = 'source "$1"; shift; R="$(_as_links_rec "$PWD")"; _as_links_rec() { printf %s "$R"; }; while (($#)); do printf "%s\\n" "$1" >"$R"; a=0 b=0; _as_links_approved "$PWD" "$2" && a=1; _as_links_covered "$PWD" "$2" && b=1; echo "$a$b"; shift 2; done'
    r = subprocess.run(["bash", "-c", script, "_", os.path.join(ROOT, "agent-sandbox"), *asked], cwd=case.project, env={**os.environ, "HOME": case.home}, capture_output=True, text=True)
    assert r.stdout.split() == want, r.stderr[-500:]
    assert core_links._MOST == 40


@pytest.mark.parametrize("name", ["proj", "projé", "a b", "日本\udcff"])
def test_bash_names_the_same_two_files(tmp_path, name):
    """The record of a project and a role's view, whatever the project's name, in a locale that has no such letter."""
    project = str(tmp_path / name)
    script = 'source "$1"; printf "%s\\n" "$(_as_links_rec "$2")" "$(_as_links_view_file "$2")$(_as_sha256_str claude/a)"'
    out = subprocess.run(["bash", "-c", script, "_", os.path.join(ROOT, "agent-sandbox"), os.fsencode(project)], env={"HOME": str(tmp_path), "PATH": os.environ["PATH"], "LC_ALL": "C"}, capture_output=True).stdout
    links = Links(project, str(tmp_path), "", "", ())
    assert out.decode().splitlines() == [links.record.path, links.view("claude", "a")]
