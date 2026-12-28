"""Whose conda a sandbox gets (agent_sandbox/core/conda.py, #504, Stage 5a), by the clauses C1 to C4, C6 and E1, E2 of its spec."""

import re

import pytest

from agent_sandbox.core import Refused, conda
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


@pytest.mark.parametrize("prefix, bytes_", [("/" + "p" * 254, 255), ("/" + "p" * 255, 256), ("/" + "\u00e9" * 127, 255), ("/" + "\u00e9" * 128, 257)])
def test_a_prefix_is_as_long_as_condas_packages_can_take(prefix, bytes_):
    if bytes_ <= 255:
        conda.fits(prefix, "x")
        return
    with pytest.raises(Refused) as e:
        conda.fits(prefix, "WHAT")
    assert e.value.status == 1 and e.value.messages[0].startswith("WHAT: the conda prefix %s is %d bytes, longer than 255: " % (prefix, bytes_))
