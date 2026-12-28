"""Whose conda a sandbox gets (agent_sandbox/core/conda.py, #504, Stage 5a), by the clauses C1 to C4, C6 and E1, E2 of its spec."""

import os
import re
import subprocess
import sys

import pytest

from agent_sandbox.core import Refused, conda
from conftest import ROOT
from reach_harness import Place


@pytest.fixture
def place(tmp_path):
    return Place(tmp_path)


@pytest.mark.parametrize("kind, base", [
    ("none", ""), ("root", "cb"), ("root-gone", ""), ("croot", "cb"), ("python", "cb"), ("active", "cb"), ("active-base", "cb"), ("active-loose", ""), ("active-gone", ""),
    ("two", "cb2"), ("on-path", "cb"), ("mamba-on-path", "cb2"), ("conda-fails", "cb2"), ("conda-lies", "cb2"), ("exe", "cb"), ("mexe", ""), ("loose-on-path", "cb")])
def test_the_hosts_base_by_the_first_sign_that_holds(place, kind, base):
    assert conda.host(place.environ(kind)) == (base and str(place.home / base))


def test_a_sign_stands_before_those_after_it(place):
    """Each names a base of its own here; the first one is taken away, and the next one holds."""
    signs = {"MAMBA_ROOT_PREFIX": "one", "CONDA_ROOT_PREFIX": "two", "CONDA_PYTHON_EXE": "three/bin/python", "CONDA_PREFIX": "four/envs/x", "CONDA_EXE": "five/bin/conda"}
    for p in signs.values():
        (place.home / p).parent.mkdir(parents=True, exist_ok=True)
    for p in ("one", "two", "five"):
        (place.home / p).mkdir(exist_ok=True)
    for p in ("three/bin/python", "five/bin/conda"):
        (place.home / p).write_text("#!/bin/sh\necho %s/five\n" % place.home)
        (place.home / p).chmod(0o755)
    env = place.environ("on-path") | {k: str(place.home / p) for k, p in signs.items()}
    got = []
    for k in signs:
        got.append(conda.host(env))
        del env[k]
    assert [*got, conda.host(env)] == [str(place.home / p) for p in ("one", "two", "three", "four", "five", "cb")]


def test_an_active_environment_that_holds_others_is_the_base(place):
    """With no conda to ask."""
    env = place.environ() | {"CONDA_PREFIX": str(place.home / "cb2")}
    assert conda.host(env) == str(place.home / "cb2") and conda.host(env | {"CONDA_PREFIX": str(place.home / "loose")}) == ""


def test_the_hosts_conda_is_the_one_that_conda_exe_names_by_an_absolute_path_or_else_paths(place, monkeypatch):
    """Whichever directory asb is in: no other path names one, for the base or for a clone."""
    monkeypatch.chdir(place.home / "cb/bin")  # where one is, whose base is cb
    exe = str(place.home / "cb/bin/conda")
    assert (conda.program({"CONDA_EXE": exe}), conda.host(place.environ() | {"CONDA_EXE": exe})) == (exe, str(place.home / "cb"))
    for other in ("./conda", "conda", "../bin/conda", "", exe + "-gone"):
        assert (conda.program({"CONDA_EXE": other}), conda.host(place.environ() | {"CONDA_EXE": other})) == ("conda", ""), other


SIGNS = {  # each names the base %B by itself
    "MAMBA_ROOT_PREFIX": "%B", "CONDA_ROOT_PREFIX": "%B", "CONDA_PYTHON_EXE": "%B/bin/python", "CONDA_PREFIX": "%B/envs/x", "the active one": "%B", "CONDA_EXE": "%B/bin/conda", "PATH": "%B/bin"}


@pytest.mark.parametrize("sign", SIGNS)
@pytest.mark.parametrize("where", ["home", "above", "a link to it", "another name of the home"])
def test_a_base_is_never_the_home_or_what_holds_it(tmp_path, sign, where):
    """By whichever sign: the next one is asked, and a base in the home is one."""
    top = tmp_path / "top"
    home, inside = top / "home", top / "home/cb"
    link = tmp_path / "link"
    for d in (top, home, inside):
        for f in ("python", "conda"):
            (d / "bin").mkdir(parents=True, exist_ok=True)
            (d / "bin" / f).write_text('#!/bin/sh\necho "${0%/bin/*}"\n')
            (d / "bin" / f).chmod(0o755)
        (d / "envs/x").mkdir(parents=True, exist_ok=True)
    link.symlink_to(home)

    def by(base, **more):
        name = "CONDA_PREFIX" if sign == "the active one" else sign
        return conda.host({"HOME": str(link if where == "another name of the home" else home), "PATH": "", name: SIGNS[sign].replace("%B", str(base))} | more)
    bad = {"home": home, "above": top, "a link to it": link, "another name of the home": home}[where]
    assert by(bad) == ""
    assert by(inside) == str(inside)
    if sign != "PATH":  # the last of them
        (tmp_path / "p").mkdir()
        (tmp_path / "p/conda").write_text("#!/bin/sh\necho %s\n" % inside)
        (tmp_path / "p/conda").chmod(0o755)
        assert by(bad, PATH=str(tmp_path / "p")) == str(inside)


def test_a_base_that_is_passed_over_is_said_where_the_hosts_is_asked_for(place):
    """And the host is not said to have no conda; but not where asb's own was asked for, nor where a base is found before it."""
    home = str(place.home)
    env = place.environ() | {"MAMBA_ROOT_PREFIX": home}
    said = "conda's %s is the home directory, so it is not bound: the sandbox would have all that is in it. asb goes on without it" % home
    for file in "", "host":
        got = conda.whose(env, file)
        assert (got.own, got.host, got.base, got.over, got.said) == (False, "", "", home, (said,)) and got.why == (file and "[conda] base" or "default: this host has conda")
    assert conda.whose(env, "sandbox")[-2:] == ((), "") and conda.whose(env | {"MAMBA_ROOT_PREFIX": str(place.home / "cb"), "CONDA_ROOT_PREFIX": home})[-2:] == ((), "")
    after = conda.whose(env | {"CONDA_ROOT_PREFIX": str(place.home / "cb")})
    assert (after.host, after.said) == (str(place.home / "cb"), (said,))


def test_the_home_that_holds_an_environment_in_envs_is_named_by_nothing(place, tmp_path):
    """Nor the root, nor what holds the home, so nothing is said of it; the next sign is asked, and where there is none, the host has a conda with no base."""
    (place.home / "envs/x").mkdir(parents=True)
    (tmp_path / "envs/x").mkdir(parents=True)
    for prefix in (str(place.home / "envs/x"), str(tmp_path / "envs/x")):
        env = place.environ() | {"CONDA_PREFIX": prefix}
        for file in "", "host":
            got = conda.whose(env, file)
            assert (got.own, got.host, got.over, got.said) == (False, "", "", ())
        after = conda.whose(place.environ("on-path") | {"CONDA_PREFIX": prefix})
        assert (after.host, after.over, after.said) == (str(place.home / "cb"), "", ())
        assert conda.whose(env | {"MAMBA_ROOT_PREFIX": str(place.home)}).over == str(place.home)  # which is named


def test_the_home_is_no_active_environment(place):
    assert [conda.active(place.environ() | {"CONDA_PREFIX": p}) for p in (str(place.home), "/", str(place.home.parent), str(place.home / "cb"))] == ["", "", "", str(place.home / "cb")]


def test_the_root_is_no_base(place):
    assert [conda.host(place.environ() | {k: v}) for k, v in (("MAMBA_ROOT_PREFIX", "/"), ("CONDA_PREFIX", "/envs/x"), ("CONDA_PREFIX", "//envs/x"))] == [""] * 3


def test_an_environment_in_an_environments_directory_is_of_the_nearest(place):
    assert conda.host(place.environ() | {"CONDA_PREFIX": "/x/envs/y/envs/z"}) == "/x/envs/y"


@pytest.mark.parametrize("given, by, file, installed, own, why", [
    ("host", "host", "sandbox", "sandbox", False, "--conda-base host"), ("", "sandbox", "host", "host", True, "AGENT_SANDBOX_CONDA_BASE"), ("", "", "sandbox", "host", True, "[conda] base"),
    ("", "", "", " sandbox\n", True, "~/.config/agent-sandbox/conda"), ("", "", "", "", False, "default: this host has conda")])
def test_the_first_word_counts(place, given, by, file, installed, own, why):
    place.installed.write_text(installed)
    got = conda.whose(place.environ("root", CONDA_BASE=by), file, (given, given and "--conda-base " + given))
    assert (got.own, got.why, got.host, got.said) == (own, why, str(place.home / "cb"), ())


@pytest.mark.parametrize("kind, has", [("none", False), ("root-gone", False), ("active-gone", False), ("root", True), ("active-loose", True), ("exe", True), ("mexe", True)])
def test_with_no_word_it_is_the_hosts_where_it_has_one(place, kind, has):
    """And a word for the host's, where it has none, is said to be asb's own."""
    free, asked = conda.whose(place.environ(kind)), conda.whose(place.environ(kind), "host")
    assert free.own == asked.own == (not has) and free.why == "default: " + ("this host has conda" if has else "no conda on this host") and free.said == ()
    assert asked.why == "[conda] base" + ("" if has else ", but no conda on this host")
    assert [s.partition(" (")[0] for s in asked.said] == ([] if has else ["[conda] base says host, but this host has no conda"])


def test_a_word_that_is_none(place):
    """The variable's is refused. The installer's is said, and passed over."""
    with pytest.raises(Refused) as e:
        conda.whose(place.environ("root", CONDA_BASE="Host"), "host")
    assert (e.value.status, e.value.messages) == (2, ("AGENT_SANDBOX_CONDA_BASE='Host' is none of host, sandbox",))
    place.installed.write_text("no thing\n")
    got = conda.whose(place.environ("root"))
    assert (got.own, got.why) == (False, "default: this host has conda") and got.said == ("~/.config/agent-sandbox/conda: conda base 'no thing' is neither host nor sandbox; ignoring it",)


@pytest.mark.parametrize("given, by, file", [("host", "", ""), ("", "host", ""), ("", "", "host")])
def test_the_installers_answer_is_not_asked_where_another_word_counts(place, given, by, file):
    place.installed.write_text("no thing\n")
    assert conda.whose(place.environ("root", CONDA_BASE=by), file, (given, given and "--conda-base")).said == ()


def test_an_environment_by_its_name(place):
    host, none, own = conda.whose(place.environ("root")), conda.whose(place.environ("active-loose")), conda.whose(place.environ(), "sandbox")
    assert host.env("x", "/p/q") == str(place.home / "cb/envs/x") == host.env("x", "/other") and (host.base, none.base, none.env("x", "/p/q")) == (host.host, "", "")
    assert own.base == own.root == str(place.root) and own.tool == str(place.home / ".local/share/agent-sandbox/micromamba/bin")
    moved = conda.whose(place.environ(HOME="/elsewhere"), "sandbox")
    assert (moved.root, moved.tool) == ("/elsewhere/conda", "/elsewhere/micromamba/bin")


@pytest.mark.parametrize("project, plain", [("/home/user/proj", "proj"), ("/p/a b+c", "a-b-c"), ("/p/" + "n" * 40, "n" * 32), ("/p/\u00e9.x_1", "-.x_1")])
def test_a_projects_own_directory_under_asbs_root(project, plain):
    """Two projects of one name have two, and it is short whatever the path."""
    got = conda.own_env("/r", "x", project)
    assert re.fullmatch("/r/envs/%s-[0-9a-f]{12}/x" % re.escape(plain), got) and conda.own_env("/r", "x", "/other" + project) != got


@pytest.mark.parametrize("locale", ["C", "C.UTF-8", "xx_XX.UTF-8"])
def test_the_directory_of_a_project_is_where_its_environments_have_been(locale):
    """By hand, with sha256sum, so that one that is there is found: a character is one, whatever the locale, and one that the host does not have is as C."""
    want = {"/home/user/proj": "proj-7d73bf4fdeae", "/w/a b+c": "a-b-c-eb765b234557", "/w/pr\u00e9": "pr--f3ad91bc304a"}
    code = "import sys; sys.path[:0] = [%r]; from agent_sandbox.core import conda; print(*(conda.own_env('/r', 'x', p) for p in sys.argv[1:]), sep='\\n')" % ROOT
    said = subprocess.run([sys.executable, "-I", "-S", "-c", code, *(p.encode() for p in want)], env={"LC_ALL": locale}, capture_output=True, check=True).stdout.decode()
    assert said.split() == ["/r/envs/%s/x" % d for d in want.values()] == [conda.own("/r", p) + "/x" for p in want]


@pytest.mark.parametrize("prefix, bytes_", [("/" + "p" * 254, 255), ("/" + "p" * 255, 256), ("/" + "\u00e9" * 127, 255), ("/" + "\u00e9" * 128, 257)])
def test_a_prefix_is_as_long_as_condas_packages_can_take(prefix, bytes_):
    if bytes_ <= 255:
        conda.fits(prefix, "x")
        return
    with pytest.raises(Refused) as e:
        conda.fits(prefix, "WHAT")
    assert e.value.status == 1 and e.value.messages[0].startswith("WHAT: the conda prefix %s is %d bytes, longer than 255: " % (prefix, bytes_))


# ---- the source trees of an environment's editable installs ----

URL = '{"url": "%s", "dir_info": {"editable": %s}}'


@pytest.fixture
def imports(tmp_path):
    """imports(NAME, TEXT, ...): the sources of an environment that has these files, %T being the directory that has src/a, src/b c and the environment, each by its name in there."""
    def ask(*files, python="python3.12"):
        site = tmp_path / "env/lib" / python / "site-packages"
        for name, text in zip(files[::2], files[1::2], strict=True):
            (site / name).parent.mkdir(parents=True, exist_ok=True)
            (site / name).write_bytes(text.replace("%T", str(tmp_path)).encode("utf-8", "surrogateescape"))
        got = conda.sources(str(tmp_path / "env"))
        assert all(x.startswith(str(tmp_path) + "/") for x in got)
        return [x[len(str(tmp_path)) + 1:] for x in got]
    for d in ("src/a", "src/b c", "env/own"):
        (tmp_path / d).mkdir(parents=True)
    return ask


@pytest.mark.parametrize("name, text, found", [
    ("a-1.dist-info/direct_url.json", URL % ("file://%T/src/a", "true"), ["src/a"]),
    ("a-1.dist-info/direct_url.json", URL % ("file://%T/src/b%20c/", "true"), ["src/b c"]),
    ("a-1.dist-info/direct_url.json", URL % ("file://%T/src/a", "false"), []),
    ("a-1.dist-info/direct_url.json", '{"url": "file://%T/src/a", "dir_info": {}}', []),
    ("a-1.dist-info/direct_url.json", URL % ("https://example.org/a", "true"), []),
    ("a-1.dist-info/direct_url.json", "[" * 200000, []),
    ("a-1.dist-info/direct_url.json", URL % ("file://%T/src/\\ud800", "true"), []),
    ("a-1.dist-info/direct_url.json", "\udcff", []),
    ("a.egg-link", "%T/src/a\n%T/src/b c\n", ["src/a"]),  # the first line; the second is where its setup.py is
    ("a.egg-link", ".\n", []),
    ("a.egg-link", "", []),
    ("a.pth", "import x\nsrc/a\n%T/src/b c\n%T/src/a/\n%T/src/../src/a\n%T/src/gone", ["src/a", "src/b c"]),
    ("a.pth", "%T/env\n%T/env/own\n%T/env/../src/a", ["src/a"]),  # the environment's own is none
    (".a.pth", "%T/src/a\n", []),
    ("a.txt", "%T/src/a\n", [])])
def test_a_source_by_what_says_it(imports, name, text, found):
    assert imports(name, text) == found


def test_an_environments_sources_are_those_of_all_that_say_one_each_once(imports, tmp_path):
    assert imports("a.pth", "%T/src/b c\n", "b.pth", "%T/src/a\n", "c.egg-link", "%T/src/a") == ["src/a", "src/b c"]
    (tmp_path / "x.pth").write_text("%s/src\n" % tmp_path)
    (tmp_path / "env/lib/python3.12/site-packages/d.pth").symlink_to(tmp_path / "x.pth")  # as an installer may leave it
    os.mkfifo(tmp_path / "env/lib/python3.12/site-packages/e.pth")  # which is not waited on
    (tmp_path / "env/lib/python3.12/site-packages/f.pth").mkdir()
    assert imports() == ["src", "src/a", "src/b c"]
    assert conda.sources(str(tmp_path / "none")) == [] and conda.sources(str(tmp_path / "src")) == []
