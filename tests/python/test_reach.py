"""What the sandbox may reach (agent_sandbox/launch/reach.py, #504, Stage 5a), by the clauses of its spec: K, what a line needs; W, one word of a few; N, the switches of [net]; L, the lists; E and I,
conda's environments and what the sandbox is given of them; H, ssh; P, the ports.

BY CLAUSE, by hand. BY WHOLE INPUTS drawn from every source of a value, the line, the environment, the file's sections for this role, for others and for all, the host's conda: what holds of each,
whatever a table says. BESIDE THE RECORD: reach_answers.json, what the engine did with lines like these before."""

import dataclasses
import itertools
import json
import pathlib
import random
import re

import pytest

from agent_sandbox.core import Refused, line
from agent_sandbox.core.external import conda
from agent_sandbox.launch import reach
from agent_sandbox.launch.reach import DEVICES, Ports, Word
from reach_harness import KINDS, ROLES, Place


@pytest.fixture
def place(tmp_path):
    return Place(tmp_path)


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    """One for the tests that change nothing of it."""
    return Place(tmp_path_factory.mktemp("reach"))


def refused(place, status, says, *args, **kw):
    with pytest.raises(Refused) as e:
        place.reach(*args, **kw)
    assert (e.value.status, "\n".join(e.value.messages)) == (status, says)


def said(r):
    return [text for always, text in r.said if always], [text for always, text in r.said if not always]


# ---- K, what a line needs ----

@pytest.mark.parametrize("words, needs", [("claude", 1), ("claude agents", 1), ("--resume claude", 1), ("--profile claude --exec true", 1), ("--role a --serve claude", 1), ("--summarize claude", 1), ("--check claude", 1),
                                          ("--status claude", 0), ("--shutdown claude", 0), ("--delete claude", 0), ("--reset skills claude", 0), ("--preset none claude", 0), ("--preset native claude", 1)])
def test_k_a_line_that_starts_and_joins_no_sandbox_needs_none(words, needs):
    x = line.read(words.split(), line.Host("asb", {}, lambda w: w == "claude", lambda f: True, list))
    assert reach.needed(x) == bool(needs)


def test_k3_with_no_conda_in_play_nothing_is_looked_for(place):
    """Not even a word that says whose it is; but by --check, which says it."""
    for kind in ("none", "root", "on-path", "active-gone"):
        env = place.environ(kind)
        got = place.reach("[conda]\nbase = sandbox\nwrite = 1\n", kind=kind).conda
        assert (got.whose, got.base, got.path, got.env) == (None, "", env["PATH"], env.get("CONDA_PREFIX", ""))
        checked = place.reach("[conda]\nbase = sandbox\n", "--check", kind=kind).conda
        assert checked.whose.own and checked.path == env["PATH"]


# ---- W, one word of a few ----

EIGHT = {  # section, key: the variable, its field, two words, the default
    ("net", "mode"): ("NET", "net", "strict", "none", "proxy"), ("seccomp", "mode"): ("SECCOMP", "seccomp", "off", "on", "on"), ("gpu", "mode"): ("GPU", "gpu", "off", "on", "on"),
    ("briefing", "mode"): ("BRIEFING", "briefing", "off", "on", "on"), ("gpu", "devices"): ("GPU_DEVICES", "devices", "/dev/a", "/dev/b /dev/c*", DEVICES),
    ("conda", "write"): ("CONDA_WRITE", "write", "1", "0", ""), ("conda", "pkgs"): ("CONDA_PKGS", "pkgs", "/p", "q", ""),
}


@pytest.mark.parametrize("key", EIGHT)
def test_w_the_variables_word_then_the_files_then_the_default(shared, key):
    (section, name), (variable, field, one, two, default) = key, EIGHT[key]
    file, where = "[%s]\n%s = %s\n" % (section, name, two), "[%s] %s" % (section, name)

    def got(*args, **kw):
        r = shared.reach(*args, **kw)
        return getattr(r, field), said(r)
    assert got() == got("") == (Word(default), ([], []))
    assert got(file) == got(file, **{variable: ""}) == (Word(two, where), ([], ["using %s = %s from .agent-sandbox" % (where, two)]))
    assert got(None, **{variable: one}) == (Word(one, "AGENT_SANDBOX_" + variable), ([], []))
    assert got(file, **{variable: one}) == (Word(one, "AGENT_SANDBOX_" + variable), (["AGENT_SANDBOX_%s=%s is used, and not %s = %s of .agent-sandbox" % (variable, one, where, two)], []))
    assert got(file, **{variable: two}) == (Word(two, "AGENT_SANDBOX_" + variable), ([], []))  # the same word: neither is used in place of the other


def test_w_a_roles_word_over_the_files_wherever_it_stands(shared):
    for (section, name), (_, field, one, two, _) in EIGHT.items():
        if section in ("seccomp", "briefing"):
            continue
        for a, b in itertools.permutations(("[%s:a]\n%s = %s\n" % (section, name, one), "[%s]\n%s = %s\n" % (section, name, two))):
            assert getattr(shared.reach(a + b), field) == Word(one, "[%s:a] %s" % (section, name)) and getattr(shared.reach(a + b, role="b"), field).value == two


@pytest.mark.parametrize("variable, words", [("NET", "proxy, strict, open, none"), ("SECCOMP", "on, off"), ("GPU", "on, off"), ("BRIEFING", "on, off"), ("CONDA_BASE", "host, sandbox")])
def test_w3_a_variable_with_a_value_that_is_none_is_refused(shared, variable, words):
    for file in (None, "[net]\nmode = none\n[conda]\nname = x\nbase = host\n"):
        for words_ in ((), ("--check",)):
            refused(shared, 2, "AGENT_SANDBOX_%s='zz' is none of %s" % (variable, words), file, *words_, **{variable: "zz"})


def test_w3_the_refusal_has_the_value_as_it_was_given(shared):
    refused(shared, 2, "AGENT_SANDBOX_NET='1' is none of proxy, strict, open, none", None, NET="1")


def test_w_1_and_0_are_on_and_off(shared):
    r = shared.reach("[seccomp]\nmode = 0\n[gpu]\nmode = 1\n[net]\nretrieve-only = 1\n", BRIEFING="0", GPU="1")
    assert (r.seccomp.value, r.gpu, r.briefing.value, r.retrieve_only) == ("off", Word("on", "AGENT_SANDBOX_GPU"), "off", True) and said(r)[0] == []


def test_w_a_list_of_devices_may_be_empty(shared):
    assert shared.reach("[gpu]\ndevices = /dev/a\n[gpu:a]\ndevices =\n").devices == Word("", "[gpu:a] devices")
    assert shared.reach("[gpu]\ndevices = /etc /dev/a\n").devices.value == "/dev/a"


def test_w_the_package_cache_may_be_under_the_home(shared):
    assert shared.reach("[conda]\npkgs = ~/pk\n").pkgs.value == str(shared.home / "pk")


# ---- N, the switches of [net], and L, the lists ----

def test_n_each_switch_is_the_files_and_off_by_default(shared):
    r = shared.reach("[net]\nretrieve-only = on\nhosts = public\ngit = refuse\n[net:a]\nretrieve-only = off\nhosts = allowlist\ngit = fetch\n[net:ab]\ngit = allow\n[net:b]\nmode = open\n")
    b, none = shared.reach("[net]\nretrieve-only = on\nhosts = public\ngit = refuse\n", role="b"), shared.reach()
    assert [(x.retrieve_only, x.public, x.git) for x in (r, b, none, shared.reach("[net]\ngit = allow\n"))] == [(False, False, "fetch"), (True, True, "refuse"), (False, False, ""), (False, False, "")]


def test_l_a_list_adds_and_has_each_value_once(shared):
    r = shared.reach("[allow:a]\nr.org\nl.org\n[allow]\nz.org\nz.org\n[allow:b]\nb.org\n[deny]\nz.org\nd.org\n[deny:a]\nd.org\n[permissions:a]\nBash\nRead\n[permissions]\nBash\n",
                     "--allow", "l.org", "--allow", "l.org")
    assert (r.allow, r.deny) == (("l.org", "z.org", "r.org"), ("z.org", "d.org"))  # a host that is denied is among the denied, whatever allows it
    assert r.rules == (Word("Bash", "[permissions]"), Word("Read", "[permissions:a]"))


@pytest.mark.parametrize("text", ["A B", "A:B", "A,B", " A ,: B\n", "A\tB A"])
def test_l3_names_that_are_forwarded(shared, text):
    r = shared.reach("[env]\nC D\nA\n", FORWARD=text)
    assert (r.forward, r.forward_own) == (("A", "B", "C", "D"), ("A", "B"))


def test_l3_a_name_that_no_variable_has_is_said(shared):
    r = shared.reach("[env]\n1X\nA\n", FORWARD="-x B")
    assert r.forward == ("B", "A") and said(r) == (["not forwarded, as it is no variable's name: -x 1X"], [])


# ---- E and I, conda ----

def has(place, env, name, *path):
    """The environment that is active inside, by its place, its name, and the PATH's first entries."""
    def check(r):
        dirs = r.conda.path.split(":")
        assert (r.conda.env, r.conda.name) == (env and str(env), name if name != "" or not env else str(env))
        assert dirs == [*map(str, path), *place.system]
        return r
    return check


def test_e_the_files_environment_takes_the_place_of_the_shells(place):
    cb, mm = place.home / "cb", place.home / ".local/share/agent-sandbox/micromamba/bin"
    r = has(place, cb / "envs/x", "x", cb / "envs/x/bin", cb / "condabin")(place.reach("[conda]\nname = x\n", kind="active"))
    assert (r.conda.base, r.conda.level) == (str(cb), "2") and said(r) == ([], ["using conda env 'x' from .agent-sandbox"])
    has(place, cb / "envs/x", "x", cb / "envs/x/bin")(place.reach("[conda]\nname = x\n", kind="root"))  # none is active: first
    has(place, cb / "envs/w", "w", cb / "envs/w/bin", cb / "condabin")(place.reach("[conda]\nname = w\n", kind="active"))  # the same one: nothing moves
    for prefix, at in ((".env", place.project / ".env"), ("../proj/./x/../.env/", place.project / ".env"), ("~/cl/.env", place.home / "cl/.env"), ("%H/cb/envs/x", cb / "envs/x")):
        has(place, at, "", at / "bin")(place.reach("[conda]\nprefix = %s\n" % prefix, kind="root"))
    r = has(place, place.own / "x", "x", mm, place.own / "x/bin")(place.reach("[conda]\nbase = sandbox\nname = x\n"))
    assert r.conda.base == str(place.root)


@pytest.mark.parametrize("file, kind, says", [
    ("name = nosuch", "root", ".agent-sandbox: conda env 'nosuch' not found under %H/cb/envs: the conda base %H/cb is bound read-only, so conda runs (%H/cb/envs is not writable here)"),
    ("name = bare", "root", ".agent-sandbox: conda env 'bare' is not a conda env yet (no conda-meta/ in %H/cb/envs/bare): the conda base %H/cb is bound read-only, so conda runs"),
    ("prefix = noenv", "root", ".agent-sandbox: conda prefix 'noenv' is not a conda env yet (no conda-meta/ in %J/noenv): the conda base %H/cb is bound read-only, so it can be created there"),
    ("prefix = noenv", "active-loose", ".agent-sandbox: conda prefix 'noenv' is not a conda env yet: no conda base was found on this host, only the active env"),
    ("name = x", "mexe", ".agent-sandbox: conda env 'x' not found: no conda base was found on this host"),
])
def test_e4_one_that_is_not_there_is_said(place, file, kind, says):
    r = place.reach("[conda]\n%s\n" % file, kind=kind)
    assert said(r)[0] == [place.filled(says).replace("%J", str(place.project))]
    env = place.environ(kind)
    assert r.conda.env == env.get("CONDA_PREFIX", "")  # the shell's stays
    if kind == "root":  # the base stands alone, and conda runs
        assert r.conda.base == str(place.home / "cb") and r.conda.path == "%s/condabin:%s" % (r.conda.base, env["PATH"])


def test_e4_one_of_asbs_old_layout_is_told_where_it_is_now(place):
    r = place.reach("[conda]\nbase = sandbox\nname = old\n")
    assert [re.sub(r"%s|%s" % (place.own, place.root), "R", s)[:80] for s in said(r)[0]] == [
        ".agent-sandbox: conda env 'old' not found under R: agent-sandbox's conda root R ", ".agent-sandbox: R/envs/old is where agent-sandbox once kept it; a project's envi"]


@pytest.mark.parametrize("words", [(), ("--check",)])
@pytest.mark.parametrize("key", ["name = " + "n" * 250, "prefix = " + "p" * 250])
def test_e2_one_that_is_too_long_is_refused_there_or_not(place, key, words):
    with pytest.raises(Refused) as e:
        place.reach("[conda]\nbase = sandbox\n%s\n" % key, *words)
    assert e.value.status == 1 and e.value.messages[0].startswith(".agent-sandbox: [conda] %s: the conda prefix /" % key)


@pytest.mark.parametrize("kind", [k for k in KINDS if k not in ("none", "root-gone", "active-gone", "mexe")])
@pytest.mark.parametrize("file", ["name = x", "name = nosuch", "prefix = .env", "prefix = noenv"])
def test_e5_the_base_is_handed_wherever_conda_is_in_play(shared, kind, file):
    got = shared.reach("[conda]\nbase = host\n%s\n" % file, kind=kind).conda
    assert got.base == got.whose.host and (got.base != "" or kind == "active-loose")


def test_i2_under_asbs_own_the_shells_environment_is_left_outside(place):
    mm = place.home / ".local/share/agent-sandbox/micromamba/bin"
    r = has(place, "", "", mm)(place.reach("[conda]\nbase = sandbox\n", kind="active"))
    assert r.conda.level == "" and said(r) == ([], ["the active conda env %s/cb/envs/w is the host's: not bound; conda base = sandbox ([conda] base)" % place.home])
    inside = place.environ() | {"CONDA_PREFIX": str(place.own / "x"), "CONDA_DEFAULT_ENV": "x"}  # one of asb's own stays
    assert place.reach("[conda]\nbase = sandbox\n", environ=inside).conda.env == str(place.own / "x")


def test_i1_the_shells_level_is_the_hosts_alone(place):
    inside = place.environ() | {"CONDA_PREFIX": str(place.own / "x"), "CONDA_DEFAULT_ENV": "x", "CONDA_SHLVL": "1"}
    assert place.reach("[conda]\nbase = sandbox\n", environ=inside).conda[2:5] == (str(place.own / "x"), "x", "")


@pytest.mark.parametrize("kind, dirs", [("mexe", ""), ("root", ""), ("root", "%H/cb/bin:")])
def test_i3_where_none_is_active_the_environment_is_first(place, kind, dirs):
    """With a base or with none, and wherever the base's own `bin` stands: nothing of the PATH gives way."""
    env = place.environ(kind) | {"PATH": "%s:%s%s" % (place.system[0], place.filled(dirs), place.system[1])}
    assert place.reach("[conda]\nprefix = .env\n", environ=env).conda.path == "%s/.env/bin:%s" % (place.project, env["PATH"])


def test_i3_the_hosts_base_is_off_the_path_under_asbs_own_and_stays_under_the_hosts(place):
    cb, mm = place.home / "cb", place.home / ".local/share/agent-sandbox/micromamba/bin"
    env = place.environ("root") | {"PATH": "%s/bin:%s:%s/condabin:%s" % (cb, place.system[0], cb, place.system[1])}
    assert place.reach("[conda]\nbase = sandbox\nname = nosuch\n", environ=env).conda.path == place.filled("%s:%%P" % mm)
    assert place.reach("[conda]\nname = nosuch\n", environ=env).conda.path == env["PATH"]  # its condabin is there already
    env = place.environ("root")
    assert place.reach("", "--check", environ=env).conda.path == env["PATH"]  # nothing names an environment: it is looked for, and no more


@pytest.mark.parametrize("kind, words, first", [("root", "name = x", "%H/cb/envs/x/bin"), *((kind, "base = sandbox\nname = nosuch", "%H/.local/share/agent-sandbox/micromamba/bin") for kind in ("root", "none"))])
def test_i3_the_systems_bin_stays_where_no_environment_is_active_or_there_is_no_base(place, monkeypatch, kind, words, first):
    """`/bin` by its name: no prefix, and `/bin` after it, are that too. The host's programs are not asked for a base, as one may be there."""
    monkeypatch.setattr(conda, "base", lambda program, environ: "")
    assert place.reach("[conda]\n%s\n" % words, environ=place.environ(kind) | {"PATH": "/usr/bin:/bin"}).conda.path == place.filled(first) + ":/usr/bin:/bin"


def test_i3_the_path_is_as_it_was_where_conda_changes_nothing(place):
    env = place.environ("root") | {"PATH": "%s::%s:" % place.system}
    assert place.reach("", environ=env).conda.path == env["PATH"]
    assert place.reach("[conda]\nname = x\n", environ=env).conda.path == place.filled("%H/cb/envs/x/bin:%P")
    env = place.environ("active")
    env["PATH"] += ":"
    assert place.reach("", environ=env).conda.path == place.reach("[conda]\nname = w\n", environ=env).conda.path == env["PATH"]


# ---- H, ssh ----

FILE_SSH = "[ssh]\nh1\nh2\n[ssh:a]\nh2\nme@h3\n[ssh:b]\nh4\n"


def test_h_the_lines_hosts_then_the_files_each_with_where_it_is_named(shared):
    r = shared.reach(FILE_SSH, "--ssh", "h1", "--ssh", "h9", "--ssh", "h1")
    assert r.ssh == (("h1", (".agent-sandbox [ssh]", "--ssh")), ("h9", ("--ssh",)), ("h2", (".agent-sandbox [ssh]", ".agent-sandbox [ssh:a]")), ("me@h3", (".agent-sandbox [ssh:a]",)))
    assert r.broker and not r.unrestricted and not shared.reach("").broker


def test_h_unrestricted_has_no_list(shared):
    r = shared.reach(FILE_SSH, "--ssh-unrestricted", "--ssh-key", "k")
    assert (r.ssh, r.unrestricted, r.broker) == ((), True, True)
    assert said(r)[0] == ["--ssh-unrestricted: the key is loaded without a constraint, so the .agent-sandbox [ssh] hosts (h1 h2 me@h3) are reachable with the rest"]


@pytest.mark.parametrize("words", [("--ssh-key", "k"), ("--ssh-timeout", "30m")])
def test_h_a_key_or_a_lifetime_for_no_host_is_refused(shared, words):
    refused(shared, 2, "--ssh-key / --ssh-timeout need --ssh HOST, --ssh-unrestricted, or an .agent-sandbox [ssh] host for this role", "[ssh:b]\nh1\n", *words)
    assert shared.reach("[ssh:a]\nh1\n", *words).broker


# ---- P, the ports ----

def test_p_each_sources_ports_once_in_one_spelling(shared):
    r = shared.reach("[net]\nhost-port = 5555\nagent-port = 0.0.0.0:07777\n[net:a]\nhost-port = 03333\n[net:b]\nhost-port = 6666\n",
                     "--host-port", "03333", "--agent-port", "127.0.0.1:2222", HOST_PORTS="4444, 3333", AGENT_PORTS="10.0.0.01:08888")
    assert r.host_ports == Ports(("3333", "4444", "5555"), False, ("3333", "4444")) and r.agent_ports == Ports(("2222", "10.0.0.1:8888", "0.0.0.0:7777"), False, ("2222", "10.0.0.1:8888"))


@pytest.mark.parametrize("flag, variable, key, field", [("--host-port", "HOST_PORTS", "host-port", "host_ports"), ("--agent-port", "AGENT_PORTS", "agent-port", "agent_ports")])
def test_p_one_none_closes_and_one_that_is_no_port_is_refused(shared, flag, variable, key, field):
    file = "[net]\n%s = %%s\n%s = 2222\n" % (key, key)
    for args, kw in (((file % "none", flag, "3333"), {}), ((file % "2222", flag, "none"), {}), ((file % "2222",), {variable: "none 3333"})):
        got = getattr(shared.reach(*args, **kw), field)
        assert (got.each, got.closed) == ((), True)
    for words in ((), ("--check",)):  # which is refused as the launch is, and in whatever mode
        refused(shared, 1, flag + ": port 80 refused (below 1024: pasta cannot bind system ports unprivileged)", file % "80", *words, NET="open")
        with pytest.raises(Refused):
            shared.reach(None, *words, **{variable: "x"})


def test_p_one_port_has_one_address(shared):
    refused(shared, 1, "--agent-port: port 2222 is named twice, as 2222 and 0.0.0.0:2222; one address per port", "[net]\nagent-port = 0.0.0.0:2222\n", "--agent-port", "2222")


# ---- whole inputs, from every source ----

HOSTS = ["one.org", ".two.org", "three.org", "four.org"]
SECTIONS = {
    "net": lambda r: r.choice(["mode = " + r.choice(["proxy", "strict", "open", "none"]), "hosts = " + r.choice(["public", "allowlist"]), "retrieve-only = " + r.choice("10"), "git = " + r.choice(["fetch", "refuse", "allow"]),
                               "host-port = " + r.choice(["none", *PORTS]), "agent-port = " + r.choice(["none", *PORTS])]),
    "gpu": lambda r: r.choice(["mode = " + r.choice(["on", "off"]), "devices = " + r.choice(["", "/dev/a", "/dev/b /dev/c"])]), "allow": lambda r: r.choice(HOSTS), "deny": lambda r: r.choice(HOSTS), "ssh": lambda r: r.choice(["h1", "me@h2", "h3"]),
    "conda": lambda r: r.choice(["name = " + r.choice(["x", "w", "nosuch", "old", ""]), "prefix = " + r.choice([".env", "noenv", "~/cl/.env", "-"]), "base = " + r.choice(["host", "sandbox"]), "write = " + r.choice("10"), "pkgs = ~/p"]),
    "permissions": lambda r: r.choice(["Read", "Bash(ls)"]), "env": lambda r: r.choice(["FOO", "BAR"]), "seccomp": lambda r: "mode = " + r.choice(["on", "off"]), "briefing": lambda r: "mode = " + r.choice(["on", "off"]),
}
PORTS = ["2222", "3333", "4444"]
OF_ROLES = [s for s in SECTIONS if s not in ("seccomp", "briefing")]
VARIABLES = {"NET": ["proxy", "strict", "open", "none"], "SECCOMP": ["on", "off"], "GPU": ["on", "off"], "BRIEFING": ["on", "off"], "GPU_DEVICES": ["/dev/d"], "CONDA_BASE": ["host", "sandbox"], "CONDA_WRITE": ["1", "0"], "CONDA_PKGS": ["/e"],
             "FORWARD": ["BAZ", "FOO"], "HOST_PORTS": ["2222", "none"], "AGENT_PORTS": ["3333", "none"]}
FLAGS = {"--allow": HOSTS, "--ssh": ["h1", "h9"], "--host-port": [*PORTS, "none"], "--agent-port": [*PORTS, "none"]}


@dataclasses.dataclass
class Given:
    sections: list[tuple[str, str, list[str]]]  # name, glob, lines
    words: tuple[str, ...]
    asb: dict[str, str]
    kind: str

    def file(self, keep=lambda name, glob: True):
        return "".join("[%s%s]\n%s" % (n, g and ":" + g, "".join(x + "\n" for x in xs)) for n, g, xs in self.sections if keep(n, g))


def drawn(seed):
    r = random.Random(seed)
    sections = []
    for _ in range(r.randint(0, 6)):
        name = r.choice(list(SECTIONS))
        sections.append((name, r.choice(["", "a", "b", "a*", "[ab]"]) if name in OF_ROLES else "", [SECTIONS[name](r) for _ in range(r.randint(1, 3))]))
    words = [w for f, vs in FLAGS.items() for _ in range(r.randint(0, 2) if r.random() < .3 else 0) for w in (f, r.choice(vs))]
    return Given(sections, tuple(words), {k: r.choice(vs) for k, vs in VARIABLES.items() if r.random() < .2}, r.choice(list(KINDS)))


def of(place, g, role="a", file=None, **asb):
    return place.reach(g.file() if file is None else file, *g.words, role=role, kind=g.kind, **(g.asb | asb))


MATCHES = {"": "a b ab", "a": "a", "b": "b", "a*": "a ab", "[ab]": "a b"}
CASES = range(400)


@pytest.mark.parametrize("seed", CASES)
def test_what_holds_of_every_line(shared, seed):
    g = drawn(seed)
    by_role = {role: of(shared, g, role) for role in ROLES}
    for role, got in by_role.items():
        lines = [x for n, glob, xs in g.sections if role in MATCHES[glob].split() for x in xs]
        # NOTHING IS REACHED THAT NOBODY NAMED: the line, the environment's variables, the file for this role, asb's default, or the shell, whose own environment is active
        flag = lambda f: {v for k, v in itertools.pairwise(g.words) if k == f}  # noqa: E731
        listed = lambda name, key="", role=role: {x.removeprefix(key) for n, glob, xs in g.sections if n == name and role in MATCHES[glob].split() for x in xs if x.startswith(key)}  # noqa: E731
        assert set(got.allow) <= flag("--allow") | listed("allow") and {h for h, _ in got.ssh} <= flag("--ssh") | listed("ssh") and {w.value for w in got.rules} <= listed("permissions")
        assert set(got.forward) <= {g.asb.get("FORWARD")} | listed("env")
        assert set(got.host_ports.each) <= flag("--host-port") | {g.asb.get("HOST_PORTS")} | listed("net", "host-port = ")
        assert set(got.agent_ports.each) <= flag("--agent-port") | {g.asb.get("AGENT_PORTS")} | listed("net", "agent-port = ")
        named = set(g.words) | {v for x in (*lines, *g.asb.values()) for v in (x, x.partition("= ")[2], *x.partition("= ")[2].split(), *x.split())}
        assert set(got.devices.value.split()) <= named | set(DEVICES.split()) and got.net.value in named | {"proxy"}
        env, shell = got.conda.env.replace(str(shared.home), "~"), shared.environ(g.kind).get("CONDA_PREFIX", "")
        assert got.conda.env in ("", shell) or env in named or got.conda.name in named or got.conda.env == str(shared.project / ".env") and ".env" in named
        # WHAT CLOSES STAYS CLOSED
        for key, ports in ("host-port", got.host_ports), ("agent-port", got.agent_ports):
            closes = "%s = none" % key in lines or "none" in flag("--" + key) or g.asb.get(key[:-5].upper() + "_PORTS") == "none"
            assert ports.closed == closes and (not closes or ports.each == ())
        assert set(got.deny) == {x for n, glob, xs in g.sections if n == "deny" and role in MATCHES[glob].split() for x in xs}
        # THE ENVIRONMENT'S WORD IS THE ONE USED, whatever the file says
        for (variable, field, *_) in EIGHT.values():
            assert variable not in g.asb or getattr(got, field) == Word(g.asb[variable], "AGENT_SANDBOX_" + variable)
        assert got.conda.whose is None or "CONDA_BASE" not in g.asb or got.conda.whose.why.startswith("AGENT_SANDBOX_CONDA_BASE")
        # AN ENVIRONMENT UNDER ASB'S ROOT IS THIS PROJECT'S, in its own directory there
        assert not got.conda.env.startswith(str(shared.root)) or pathlib.Path(got.conda.env).parent == shared.own
        # A ROLE'S SECTION REACHES THAT ROLE, AND NO OTHER
        assert got == of(shared, g, role, g.file(lambda n, glob, role=role: role in MATCHES[glob].split()))
        # THE ORDER OF THE FILE'S SECTIONS is none of it, but for the lines of one kind: for every role, or for some
        some, every = g.file(lambda n, glob: glob != ""), g.file(lambda n, glob: glob == "")
        assert got == of(shared, g, role, every + some) == of(shared, g, role, some + every)
    # A FILE THAT IS NOT IN FORCE GIVES NOTHING
    none = shared.reach(None, *g.words, kind=g.kind, **g.asb)
    assert none == of(shared, g, file="") and none.deny == () and none.rules == ()


# ---- beside the record ----

ANSWERS = json.loads(pathlib.Path(__file__).with_name("reach_answers.json").read_text(encoding="utf-8"))


def answer(place, r):
    """R as the record has an answer: what the role's keeper wrote down, what the proxy was handed, and what the sandbox was given of conda's."""
    c = r.conda
    out = {"net": r.net.value, "seccomp": r.seccomp.value, "gpu": r.gpu.value, "briefing": r.briefing.value, "devices": r.devices.value, "write": r.write.value, "pkgs": r.pkgs.value, "whose": "" if c.whose is None else "sandbox" if c.whose.own else "host",
           "allow": " ".join(r.allow), "deny": " ".join(r.deny), "ssh": " ".join(h for h, _ in r.ssh), "host-ports": "none" if r.host_ports.closed else " ".join(r.host_ports.each), "agent-ports": "none" if r.agent_ports.closed else " ".join(r.agent_ports.each),
           "switches": " ".join(filter(None, (r.retrieve_only and "retrieve-only", r.public and "public", r.git))), "env": c.env if pathlib.Path(c.env).is_dir() and c.env else "", "path": c.path}
    system = dict(zip(place.system, ("/usr/bin", "/bin"), strict=True))
    out["path"] = ":".join(system.get(p, p) for p in out["path"].split(":"))
    return {k: v.replace(str(place.own), "%O").replace(str(place.project), "%J").replace(str(place.home), "%H") for k, v in out.items() if v}


@pytest.mark.parametrize("n", range(len(ANSWERS)))
def test_what_the_engine_did(shared, n):
    words, file, kind, asb, was = ANSWERS[n]
    got = answer(shared, shared.reach(file, *words, kind=kind, **asb))
    if was.get("whose", "") is None:  # the record has the variable's word, and not what came of it
        got["whose"] = None
    assert got == was


# ---- what conda has is bound whole ----

@pytest.fixture
def at_home(tmp_path):
    """A home that is an environment of conda's itself, and a link to it."""
    p = Place(tmp_path)
    (p.home / "conda-meta").mkdir()
    (p.home / "to-home").symlink_to(p.home)
    return p


NOT_BOUND = "conda's %s is %s, so it is not bound: the sandbox would have all that is in it. asb goes on without it"
WHOLE = [("%H", "the home directory"), ("%H/to-home", "the home directory"), ("/", "the root"), ("%T", "a directory that holds the home")]


@pytest.mark.parametrize("path, what", WHOLE)
def test_the_shells_environment_is_not_the_home(at_home, path, what):
    """Nor the root, nor what holds the home: nothing of it is given, and it is said, once."""
    path = path.replace("%H", str(at_home.home)).replace("%T", str(at_home.home.parent))
    for file in None, "[conda]\nwrite = 1\n", "[conda]\nbase = host\n":
        for more in {}, {"CONDA_EXE": "/usr/bin/true"}:
            r = at_home.reach(file, environ=at_home.environ() | {"CONDA_PREFIX": path, "CONDA_DEFAULT_ENV": "base", "CONDA_SHLVL": "1"} | more)
            assert (r.conda.env, r.conda.name, r.conda.level, r.conda.base) == ("", "", "", "") and said(r)[0] == [NOT_BOUND % (path, what)]


@pytest.mark.parametrize("path, what", WHOLE)
def test_the_files_environment_is_not_the_home(at_home, path, what):
    """By its `prefix`, or by a `name` that leads there; and it is not said to be no environment yet, nor the host to have no conda."""
    written = {"%H": "~", "%H/to-home": "~/to-home"}.get(path, "../" if path == "%T" else path)
    path = path.replace("%H", str(at_home.home)).replace("%T", str(at_home.home.parent))
    r = at_home.reach("[conda]\nbase = host\nprefix = %s\n" % written, kind="root")
    assert (r.conda.env, r.conda.base) == ("", str(at_home.home / "cb")) and said(r)[0] == [NOT_BOUND % (path, what)]
    (at_home.home / "cb/envs/h").symlink_to(path)
    r = at_home.reach("[conda]\nname = h\n", kind="root")
    assert r.conda.env == "" and said(r)[0] == [NOT_BOUND % (at_home.home / "cb/envs/h", what)]


def test_an_environment_that_is_its_base_is_said_once(at_home):
    home = str(at_home.home)
    r = at_home.reach("[conda]\nname = nosuch\n", environ=at_home.environ() | {"MAMBA_ROOT_PREFIX": home, "CONDA_PREFIX": home})
    assert said(r)[0] == [NOT_BOUND % (home, "the home directory"), ".agent-sandbox: conda env 'nosuch' not found: the host's conda base is not bound"]


def test_with_the_base_passed_over_an_environment_in_the_home_is_one(at_home):
    env = at_home.environ() | {"MAMBA_ROOT_PREFIX": str(at_home.home)}
    r = at_home.reach("[conda]\nprefix = ~/cb/envs/x\n", environ=env)
    assert (r.conda.env, r.conda.base) == (str(at_home.home / "cb/envs/x"), "") and said(r)[0] == [NOT_BOUND % (at_home.home, "the home directory")]
    assert said(at_home.reach("[conda]\nname = nosuch\n", environ=env))[0][1:] == [".agent-sandbox: conda env 'nosuch' not found: the host's conda base is not bound"]


def test_with_the_home_active_conda_is_in_play_as_with_any_other(at_home):
    """A real base is bound; and asb's own conda is given where that is asked for, with no word of the home, which it would leave out anyway."""
    home, mm = str(at_home.home), str(at_home.home / ".local/share/agent-sandbox/micromamba/bin")
    env = at_home.environ() | {"CONDA_PREFIX": home, "CONDA_DEFAULT_ENV": "base", "CONDA_SHLVL": "1", "PATH": home + "/bin:" + at_home.system[0]}
    r = at_home.reach(None, environ=env | {"MAMBA_ROOT_PREFIX": home + "/cb"})
    assert (r.conda.env, r.conda.base) == ("", home + "/cb") and said(r)[0] == [NOT_BOUND % (home, "the home directory")]
    r = at_home.reach("[conda]\nbase = sandbox\n", environ=env)
    assert (r.conda.env, r.conda.base, r.conda.path) == ("", home + "/.local/share/agent-sandbox/conda", mm + ":" + at_home.system[0]) and said(r)[0] == []


def test_the_home_by_the_shell_and_by_the_file_is_said_once(at_home):
    home = str(at_home.home)
    assert said(at_home.reach("[conda]\nprefix = ~\n", environ=at_home.environ() | {"CONDA_PREFIX": home}))[0] == [NOT_BOUND % (home, "the home directory")]


# ---- D, the GPUs' nodes ----

def test_d_the_nodes_that_are_on_this_host(place, monkeypatch):
    """In the order of the globs, a glob's own by code point; and each glob that a list named, and that has none."""
    dev = place.home / "dev"
    for n in ("nvidia1", "nvidia0", "nvidia-uvm", "dri/card0", ".nvidia9"):
        (dev / n).parent.mkdir(parents=True, exist_ok=True)
        (dev / n).write_text("")
    (dev / "nvidia-gone").symlink_to("nowhere")
    r = place.reach(GPU_DEVICES="%H/dev/dri %H/dev/kfd %H/dev/nvidia* x/dev/null %H/dev/dri/*")
    at = lambda *names: tuple(str(dev / n) for n in names)  # noqa: E731
    assert (r.nodes, r.absent) == (at("dri", "nvidia-uvm", "nvidia0", "nvidia1", "dri/card0"), (*at("kfd"), "x/dev/null"))
    monkeypatch.setattr(reach, "DEVICES", "%s/kfd %s/nvidia0" % (dev, dev))
    r = place.reach()
    assert (r.nodes, r.absent) == (at("nvidia0"), ())  # nobody named the default's
    assert [(x.nodes, x.absent) for x in (place.reach(GPU="off", GPU_DEVICES="/dev/null"), place.reach(GPU="0", GPU_DEVICES="/dev/null"), place.reach("[gpu]\ndevices =\n"))] == [((), ())] * 3
