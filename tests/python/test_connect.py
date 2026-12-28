"""One line of [connect] (agent_sandbox/core/connect.py, #504, Stage 5a), by the clauses of its spec: L, the line; P, a path; S, another role's store. By hand; over every key by every mode, source and
scope, held to what is true of any of them; and beside the reader that the engine still has, asked the same lines."""

import functools
import itertools
import os
import random
import re
import subprocess

import pytest

from agent_sandbox.core import conda, connect, contract
from agent_sandbox.core.connect import Bad, Declared, Lacks, Of, Outside, Store, declared
from agent_sandbox.core.contract import MODES
from agent_sandbox.core.protected import Guard
from agent_sandbox.launch import names
from conftest import ROOT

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


ASK = '''cd "$2"; source "$1"; set +e; source "$3"; cwd="$2" _role=a
while IFS= read -r -d "" x; do
  declare -A _connect_mode=() _connect_where=() _connect_scope=() _connect_key=() _connect_isdir=() _connect_src=() _connect_sandbox=(); declare -a _connect_paths=(); _connect_project_mode="" _connect_project_where=""
  said="$(_as_connect_parse "$x" LINE 2>&1)"; rc=$?; ((rc)) || _as_connect_parse "$x" LINE; printf '%s\\0%s\\0%s\\0' "$rc" "$said" "$_connect_project_mode"
  k="${!_connect_mode[*]}"; [[ -z "$k" ]] || printf '%s\\1%s\\1%s\\1%s\\1%s' "$k" "${_connect_mode[$k]}" "${_connect_scope[$k]}" "${_connect_sandbox[$k]-}" "${_connect_src[$k]-}"; printf '\\0'
done'''


def test_the_engines_own_reader_takes_the_same_lines_and_says_the_same(place, every, tmp_path):
    """Until the launch asks this one. Of a channel's `outside:` the engine has a sentence of its own, and fills in no name."""
    q = lambda s: "'%s'" % s.replace("'", "'\\''")  # noqa: E731
    slug = functools.cache(place.of.slug)
    own = ["profile=prof profile_home=/prof _conda_own=%s" % q(conda.own(str(place.root), str(place.project))), "profile_slug() { local s=\"${1//[^A-Za-z0-9]/-}\"; printf %s \"$s\"; }"]
    own += ["profile_base=%s" % q(v) if n == "base" else n[1:] + "=" + q(v) if n[0] == "=" else "%s+=(%s)" % (n, q(v)) for _, n, v in names.of_contract(place.contract, lambda path: slug(path or str(place.project)))]
    (tmp_path / "contract").write_text("\n".join(own) + "\n")
    some = random.Random(112).sample(LINES, 1600)
    parts = [some[i::16] for i in range(16)]
    asked = [subprocess.Popen(["bash", "-c", ASK, "_", os.path.join(ROOT, "agent-sandbox"), str(place.project), str(tmp_path / "contract")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                              env={"HOME": str(place.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}) for _ in parts]
    n = 0
    for part, p in zip(parts, asked, strict=True):
        got = iter(p.communicate("".join(place.filled(x) + "\0" for x in part))[0].split("\0"))
        for line in part:
            rc, said, project, maps = next(got), next(got), next(got), next(got)
            d = every[line]
            channels = "/" not in line.partition("=")[0] and "outside:" in line
            if channels and ("{" in line or rc != "0"):
                assert "{" in line or d is None, line
                continue
            n += 1
            assert (d is not None) == (rc == "0"), line
            if d is None:
                assert said.removeprefix("agent-sandbox: connect (LINE): ").replace(str(place.root), "%R").replace(str(place.home), "%H").replace(str(place.project), "%P") == place.why(line), line
            elif d.key == connect.PROJECT:
                assert project == d.mode and maps == ""
            else:
                s = d.source
                assert maps.split("\x01") == [d.key, d.mode, d.scope, "%s\t%s\t%s" % s if isinstance(s, Store) else "", s.path if isinstance(s, Outside) else ""], line
    assert n > 1200
