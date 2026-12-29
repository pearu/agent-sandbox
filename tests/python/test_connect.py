"""One line of [connect] (agent_sandbox/core/connect.py, #504, Stage 5a), by the clauses of its spec: L, the line; P, a path; S, another role's store. By hand; over every key by every mode, source and
scope, held to what is true of any of them. What the engine's own reader made of lines like these is in the record of test_given.py."""

import itertools
import os
import re

import pytest

from agent_sandbox.core import conda, connect, contract
from agent_sandbox.core.connect import Bad, Declared, Lacks, Of, Outside, Store, declared, reading
from agent_sandbox.core.contract import MODES
from agent_sandbox.core.protected import Guard
from odd_names import NAMES

PROFILE = """[agent]
base = ~/.agent
account-paths = login.json
[channel:one]
{base}/one/
[channel:two]
{base}/two/a/
{base}/two/b
[channel:seen]
{base}/seen = filter:_view
[channel:moved]
{base}/moved = outside:~/elsewhere
[channel:mine]
{base}/of/{slug}/
"""


class Place:
    def __init__(self, top):
        self.home, self.project = top / "home", top / "proj"
        self.root = self.home / ".local/share/agent-sandbox/conda"
        for d in (".ssh", ".agent/one", "d", "o", ".local/bin", "q", str(self.root / "envs/old"), str(self.root / "envs/p-0/x")):
            (self.home / d).mkdir(parents=True)
        (self.project / "sub").mkdir(parents=True)
        for name, to in {"to-ssh": ".ssh", "to-o": "o", "to-home": ".", "to-proj": self.project, "to-agent": ".agent", "to-env": self.root / "envs/p-0/x", "to-q": "q"}.items():
            (self.home / name).symlink_to(to)
        self.contract = contract.read("prof", "/prof", PROFILE, "", str(self.home), {})
        self.of = Of(self.contract, Guard(str(self.home), str(self.home / ".local/state/agent-sandbox"), str(self.root), self.contract.base.path, self.contract.accounts.files), str(self.project), "a",
                     lambda path: re.sub("[^A-Za-z0-9]", "-", path))

    def filled(self, text):
        return text.replace("%H", str(self.home)).replace("%P", str(self.project)).replace("%R", str(self.root))

    def read(self, line, **of):
        return declared(self.filled(line), self.of._replace(**of))

    def why(self, line, **of):
        with pytest.raises(Bad) as e:
            self.read(line, **of)
        return str(e.value).replace(str(self.root), "%R").replace(str(self.home), "%H").replace(str(self.project), "%P")


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    return Place(tmp_path_factory.mktemp("connect"))


# ---- L, the line ----

def test_l_a_channel_a_path_and_the_working_tree(place):
    assert place.read("one = own") == Declared("one", "own", written="one") == place.read(" o n e\u3000=\town ") == place.read("one=own")
    assert place.read("one = read-only native") == Declared("one", "read-only", written="one")
    assert place.read("project = copy-on-write") == Declared("project", "copy-on-write", written="project")
    assert place.read(" ~/a b/ = own") == Declared(str(place.home / "a b"), "own", written="~/a b/", directory=True) and not place.read("~/a b = own").directory


def test_l_a_source_and_a_scope_in_either_order(place):
    want = Declared("one", "copy", Store(str(place.project), "b", "sandbox:@b"), "run-scoped", "one")
    assert place.read("one = copy sandbox:@b run-scoped") == place.read("one = copy run-scoped sandbox:@b") == want
    assert place.read("mine = read-only outside:~/o").source == Outside(str(place.home / "o"))


@pytest.mark.parametrize("line, says", [
    ("one", "expected 'channel = mode [source] [scope]', got 'one'"), ("one =", "unknown mode '' for 'one' (own|seed-only|copy|copy-on-write|read-only|read-write)"), ("one = Own", "unknown mode 'Own'"),
    ("one = own a b c", "trailing 'c' in 'one = own a b c'"), ("one = copy native sandbox:@b", "two sources in 'one = copy native sandbox:@b' ('native' and 'sandbox:@b'); a spec carries one"),
    ("one = own run-scoped join-scoped", "two scopes in"), ("one = own x-scoped", "unknown scope 'x-scoped' for 'one' (run-scoped|join-scoped; nothing written means the role)."),
    ("one = copy other", "source 'other' is not one this engine knows"), ("one = copy outside:", "source 'outside:' is not one"), ("~/d = copy native", "'~/d' is a path; its source is the same path outside"),
    ("two = copy outside:~/o", "'two' has 2 paths; an outside source names one"), ("one = read-write run-scoped", "'one = read-write run-scoped' does not mean anything"), ("one = own outside:~/o", "'one = own outside:~/o' -- own is the sandbox's own storage"),
    ("~/d = own outside:~/o", "'~/d = own outside:~/o' -- own is the sandbox's own storage"), ("project = own", "'project = own' is refused: the project is"), ("project = read-only native", "'project' takes a mode and nothing else, got")])
def test_l_a_line_that_is_none(place, line, says):
    assert place.why(line).startswith(says)


def test_l_what_a_profile_has_not_another_may_have(place):
    none = contract.read("bare", "/bare", "", "", str(place.home), {})
    for line in ("nosuch = own", "{base}/x = own"):
        with pytest.raises(Lacks):
            place.read(line, contract=none)
    assert place.why("nosuch = own") == "profile 'prof' has no channel 'nosuch'. It carries: one, two, seen, moved, mine" and place.why("one = own", contract=none).endswith("It carries: none")
    with pytest.raises(Lacks):
        place.read("{slug}/x = own", slug=lambda path: "")


def test_l_a_seed_of_each_join_is_a_plain_copy(place):
    """Not of a channel whose source the profile filters, or has elsewhere."""
    for mode in ("copy", "seed-only", "copy-on-write"):
        assert place.read("one = %s join-scoped" % mode).scope == "join-scoped" and all("is refused for '%s': its seed is a filtered view" % c in place.why("%s = %s join-scoped" % (c, mode)) for c in ("seen", "moved"))
    assert place.read("seen = own join-scoped").scope == place.read("moved = read-only join-scoped").scope == "join-scoped"


# ---- P, a path ----

@pytest.mark.parametrize("key, at", [
    ("~/d", "%H/d"), ("~/d/", "%H/d"), ("~/x/../d", "%H/d"), ("./sub", "%P/sub"), ("sub/", "%P/sub"), ("%H/d", "%H/d"), ("//nosuch//x", "/nosuch/x"), ("{base}/one", "%H/.agent/one"), ("{profile}/x", "/prof/x"), ("~/to-o/x", "%H/to-o/x"),
    ("~/.local/share/agent-sandbox/conda/envs/p-0/x", "%R/envs/p-0/x"), ("~/to-env", "%H/to-env")])
def test_p_the_place_of_a_key(place, key, at):
    assert place.read(key + " = read-only").key == place.filled(at) == place.read("~/k = read-only outside:" + place.filled(at)).source.path


def test_p_a_project_by_its_name_in_the_agents_state(place):
    """Its real path's: a link to it is that project."""
    slug = place.of.slug
    assert place.read("{base}/of/{slug}/x = own").key == "%s/.agent/of/%s/x" % (place.home, slug(str(place.project)))
    assert place.read("{base}/of/{slug:~/to-q}/x = own") == place.read("{base}/of/{slug:%H/q}/x = own")._replace(written="{base}/of/{slug:~/to-q}/x")
    assert place.why("{slug:q}/x = own").startswith("'{slug:q}/x': {slug:q} names a project by an absolute path") and place.why("{nosuch}/x = own").startswith("'{nosuch}/x': unknown placeholder {nosuch} (only")


@pytest.mark.parametrize("key, says", [
    ("/", "refusing '/' (it would cover all of '/'"), ("~/", "refusing '~/' (it would cover all of '%H'"), ("~/to-home/", "refusing '~/to-home/' (it would cover all of '%H'"), ("~x/y", "'~x/y': only '~' and '~/' are expanded"),
    ("./", "refusing './' ('%P' is the project or a parent of it"), ("~/to-proj/", "refusing '~/to-proj/' ('%P' is the project"), ("~/.ssh/id", "refusing '~/.ssh/id' ('%H/.ssh/id' is inside the secret store '%H/.ssh'), in every mode."),
    ("~/to-ssh/", "refusing '~/to-ssh/' ('%H/.ssh' is the secret store '%H/.ssh'), in every mode."), ("~/.config/", "refusing '~/.config/' ('%H/.config' contains the secret store"), ("{base}/", "refusing '{base}/': '%H/.agent' is the agent's state directory"),
    ("~/to-agent/login.json", "refusing '~/to-agent/login.json': '%H/.agent/login.json' is the agent's login"), ("%R/envs", "refusing '%R/envs' ('%R/envs' is inside the sandbox's own control plane")])
def test_p_what_a_path_may_not_be(place, key, says):
    for mode in ("read-only", "own"):
        assert place.why("%s = %s" % (key, mode)).startswith(says)


def test_p_the_users_commands_may_be_read(place):
    assert place.read("~/.local/bin/ = read-only").mode == "read-only" and place.why("~/.local/bin/ = copy").endswith("in every mode but read-only.")


def test_p_an_environment_that_asb_once_kept_elsewhere(place):
    now = conda.own_env(str(place.root), "old", str(place.project))
    assert "this project's old is now %s: change the lines" % now.replace(str(place.root), "%R") in place.why("%R/envs/old = read-only")


@pytest.mark.parametrize("path, says", [
    ("o", "'outside:o' is relative"), ("~/.ssh", "refusing 'outside:~/.ssh' ('%H/.ssh' is the secret store '%H/.ssh')."), ("~/to-home", "refusing 'outside:~/to-home' (it would show all of '%H'"), ("{base}", "refusing 'outside:{base}': '%H/.agent' is the agent's")])
def test_p_what_a_source_may_not_be_of_a_path_or_a_channel(place, path, says):
    for key in "~/k", "mine":
        assert place.why("%s = copy outside:%s" % (key, path)).startswith(says)


def test_p_a_source_is_one_place_however_it_is_written(place):
    for written in "/nosuch/x", "//nosuch//x/", "/nosuch/./y/../x":
        source = place.read("~/k = read-only outside:" + written).source
        assert isinstance(source, connect.Outside) and source.path == "/nosuch/x"


def test_p_an_environment_is_a_source_for_a_path_alone(place):
    assert place.read("~/k = read-only outside:~/to-env").source and "own control plane" in place.why("mine = read-only outside:~/to-env")


def test_p_a_path_that_a_record_cannot_hold(place):
    """A place, in every mode, wherever in its name the tab or the line break stands. A name that the path has not in the end is none of its."""
    for name in "a\tb", "a\nb", "a\t", "\nb", "a\t/b", "b/\t":
        for mode in MODES:
            assert place.why("./%s/ = %s" % (name, mode)) == "refusing './%s/': '%%P/%s' has a tab or a line break in it, and asb cannot keep such a path on record. Rename it." % (name, name)
        assert place.read("./%s%s/d = own" % (name, "/.." * len(name.split("/")))).key == place.filled("%P/d")
        assert reading("/s/" + name, place.of) == ""


@pytest.mark.parametrize("odd", ["a\tb", "a\nb"])
def test_p_a_source_that_a_record_cannot_hold(tmp_path, odd):
    """By the name of the home or of the project, as a line's own words end at a blank. A line that names neither is read, and so is one of `--reset`, which binds nothing."""
    (tmp_path / odd).mkdir()
    there = Place(tmp_path / odd)
    says = "has a tab or a line break in it, and asb cannot keep such a path on record. Rename it."
    for line, path in {"/k = read-only outside:~/o": "%H/o", "mine = copy outside:{base}/one": "", "mine = copy outside:~/o": "%H/o", "one = copy sandbox:@b": "%P", "one = read-only sandbox:~/q@b": "%H/q", "/k = seed-only sandbox:": "%P", "~/d = own": "%H/d", "./sub/ = read-only": "%P/sub"}.items():
        if path:
            assert there.why(line) == "refusing '%s': '%s' %s" % (line.partition(" =")[0], path, says)
    for line in "one = own", "mine = read-write", "project = read-only", "/k = own", "/k = copy outside:/o", "one = copy sandbox:/q@b":
        assert there.read(line)
    assert connect.placed("./sub/", "own", there.of) == str(there.project / "sub")


# ---- S, another role's store ----

@pytest.mark.parametrize("written, project, role", [("", "%P", "default"), ("@b", "%P", "b"), ("~/q", "%H/q", "default"), ("~/to-q@b", "%H/q", "b"), ("/nosuch/../x@b.c", "/x", "b.c")])
def test_s_whose_store(place, written, project, role):
    assert place.read("one = copy sandbox:" + written).source == Store(place.filled(project), role, "sandbox:" + written)


@pytest.mark.parametrize("words, says", [
    ("copy sandbox:q@b", "'sandbox:q@b': the project is absolute or under '~', or empty for this one ('sandbox:@b')"), ("copy sandbox:@-b", "'sandbox:@-b': '-b' is not a role name"), ("copy sandbox:@", "'sandbox:@': '' is not a role name"),
    ("copy sandbox:@a", "'sandbox:@a' names this very role"), ("copy sandbox:%P@a", "'sandbox:%P@a' names this very role"), ("copy sandbox:@b join-scoped", "'sandbox:@b' with join-scoped is not implemented"),
    ("own sandbox:@b", "'one = own sandbox:@b' -- own is"), ("read-write sandbox:@b", "'one = read-write sandbox:@b' is refused: the store is that role's own"), ("copy-on-write sandbox:@b", "'one = copy-on-write sandbox:@b' is not implemented")])
def test_s_a_store_that_is_none(place, words, says):
    assert place.why("one = " + words).startswith(says)


def test_s_where_the_role_is_not_known_no_store_is_its_own(place):
    assert place.read("one = copy sandbox:@a", role="").source.role == "a"


# ---- over every line of the tables ----

KEYS = ["one", "two", "seen", "moved", "mine", "nosuch", "project", "~/d/", "~/f", "./sub/", "{base}/one/x", "~/.ssh/", "/", "~/to-o/", "%R/envs/p-0/x"]
SOURCES = ["", "native", "outside:~/o", "outside:o", "outside:", "outside:~/to-ssh/id", "outside:{base}/one", "sandbox:", "sandbox:@b", "sandbox:@a", "sandbox:~/q@b", "sandbox:q@b", "other"]
SCOPES = ["", "run-scoped", "join-scoped", "x-scoped"]
LINES = [" ".join(filter(None, (k + " =", m, s, c))) for k, m, s, c in itertools.product(KEYS, (*MODES, "bogus", ""), SOURCES, SCOPES)]


@pytest.fixture(scope="module")
def every(place):
    """Each line, and what it declares, or None."""
    def read(line):
        try:
            return place.read(line)
        except Bad:
            return None
    return {line: read(line) for line in LINES}


def test_a_line_gives_what_it_says_or_is_refused(place, every):
    """The mode, the source and the scope are the line's own words, and the key the one that it begins with; no line that has a word too many or an unknown one is taken."""
    taken = {line: d for line, d in every.items() if d}
    assert 600 < len(taken) < len(LINES) / 4
    for line, d in taken.items():
        key, _, rest = line.partition(" =")
        words = rest.split()
        assert d.written == place.filled(key) and words[0] == d.mode and d.mode in MODES
        assert {w for w in words[1:] if w != "native"} == {d.scope, d.source.written if isinstance(d.source, Store) else next((w for w in words if d.source and w[:8] == "outside:"), "")} - {""}
        assert (d.key == key) if "/" not in key else d.key == str(place.home / "x") or os.path.isabs(d.key)


def test_no_line_gives_what_is_protected_or_writes_anothers_store(place, every):
    h = str(place.home)
    for line, d in every.items():
        for path in filter(None, (d and "/" in d.key and d.key, d and isinstance(d.source, Outside) and d.source.path)):
            for p in (path, os.path.realpath(path)):
                assert not (h + "/").startswith(p.rstrip("/") + "/") and not (p + "/").startswith(h + "/.ssh/") and p != h + "/.agent", line
        if d and isinstance(d.source, Store):
            assert d.mode in ("read-only", "copy", "seed-only") and (d.source.project, d.source.role) != (str(place.project), "a"), line
        assert not d or d.mode not in ("own", "read-write") or not (d.source if d.mode == "own" else d.scope), line


# ---- a line that is written for a path ----

@pytest.mark.parametrize("path, line", [
    ("/s/a", "/s/a/ = read-only"), ("%H/a", "~/a/ = read-only"), ("/s/a b", "/s/a b/ = read-only"), ("/s/it's", "/s/it's/ = read-only"), ("/s/~a", "/s/~a/ = read-only"),
    ("/s/a = read-write", ""), ("/s/a=b", ""), ("/s/a #b", ""), ("/s/a#b", ""), ("/s/{slug}", ""), ("/s/{base}", ""), ("/s/{profile}x", ""), ("/s/{x}", ""), ("/s/a\nb", ""), ("/s/a\n[allow]\nb", ""), ("/s/a\x1bb", ""), ("/s/a\rb", ""), ("/s/a/../b", ""),
    ("%H/.ssh", ""), ("%H", ""), ("%P", ""), ("%H/to-ssh", "")])
def test_w_a_line_is_written_for_a_path_where_it_reads_back_as_that(place, path, line):
    """And where a launch takes it: no sandbox is given the last four."""
    assert reading(place.filled(path), place.of) == line


def test_w_what_is_written_reads_back_as_the_path_and_nothing_else(place):
    """Over every odd name, in a file with more in it: the one line more is the path's, `read-only`."""
    from agent_sandbox.core import policy

    before, written = "[connect]\n~/d = own\n", 0
    for name in NAMES:
        path = "/s/" + name.replace("%T", "/t")
        if not (line := reading(path, place.of)):
            continue
        written += 1
        p = policy.read(before + line + "    # why\n[allow]\na.example\n")
        got = [declared(e.value, place.of) for e in p.everyone().many("connect")]
        assert [(d.key, d.mode, d.source, d.scope, d.directory) for d in got[1:]] == [(path, "read-only", None, "", True)] and len(p.everyone().many("allow")) == 1, repr(name)
    assert 40 < written < len(NAMES) - 40
