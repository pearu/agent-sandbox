"""The variables inside a sandbox (agent_sandbox/launch/environment.py, #504, Stage 5a), rule by rule; and what holds of every one, whatever the caller, the profile and the file have."""

import dataclasses
import json
import os
import pwd
import random

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.contract import Env
from agent_sandbox.launch import environment, reach
from agent_sandbox.launch.environment import A_SHELLS, ITSELF, LOCALE, NETWORK, QUIET, exported, of_conda, variables, with_tools
from agent_sandbox.launch.plan import Conda
from plan_harness import World

BASE = {"HOME", "USER", "PATH", "TERM", "AGENT_SANDBOX"}


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def inside(w, environ=None, sets=(), passed=(), refuses=(), forward=(), file=(), native=False, path="/in", of=None, adds=None):
    """The variables, and what is said; where the profile's file SETS, has PASSED and REFUSES these, and its module ADDS those."""
    said = []
    r = w.reach(forward=tuple(forward), sets=tuple(file))
    of = of or w.of
    of = of._replace(contract=dataclasses.replace(of.contract, env=Env(tuple(passed), tuple(x.partition("=")[::2] for x in sets), tuple(refuses))))
    return variables(of, adds or {}, r, native, path, environ or {}, said.append), said


# ---- rule by rule ----

def test_what_asb_says_of_itself(w):
    got, said = inside(w, {"HOME": "/other", "PATH": "/mine", "USER": "me", "TERM": "xterm", "AGENT_SANDBOX": "7", "SECRET": "s"})
    assert {k: got[k] for k in BASE} == {"HOME": str(w.home), "USER": "me", "PATH": "/in", "TERM": "xterm", "AGENT_SANDBOX": "1"} and "SECRET" not in got and said == []
    for none in {}, {"USER": "", "TERM": ""}:
        assert (inside(w, none)[0]["USER"], inside(w, none)[0]["TERM"]) == (pwd.getpwuid(os.getuid()).pw_name, "dumb")


def test_a_uid_that_the_system_has_no_name_for_is_its_number(w, monkeypatch):
    def none(uid):
        raise KeyError(uid)
    monkeypatch.setattr(pwd, "getpwuid", none)
    assert inside(w)[0]["USER"] == str(os.getuid()) and inside(w, {"USER": "me"})[0]["USER"] == "me"


def test_a_tools_reports_are_off_but_under_native_and_the_users_own_word_is_over_it(w):
    assert QUIET == {"GH_TELEMETRY": "false", "DO_NOT_TRACK": "1"} and QUIET.items() <= inside(w)[0].items() and not QUIET.keys() & inside(w, native=True)[0].keys()
    assert inside(w, {"GH_TELEMETRY": "true"})[0]["GH_TELEMETRY"] == "false" and inside(w, {"GH_TELEMETRY": "true"}, forward=["GH_TELEMETRY"])[0]["GH_TELEMETRY"] == "true" == inside(w, {"GH_TELEMETRY": "true"}, native=True)[0]["GH_TELEMETRY"]


def test_what_the_profile_sets_and_where_its_base_and_its_channels_are(w):
    w.profile("[channel:one]\nenv = ONE\nenv = UN\n~/.one/\n~/.more/\n[channel:two]\nenv = TWO\n~/.two\n[channel:three]\nenv = NOWHERE\n")
    got, _ = inside(w, sets=("A=1", "B=x=y", "A=2", "C="))
    assert (got["A"], got["B"], got["C"]) == ("2", "x=y", "") and got["PR_HOME"] == w.path("~/.pr") and got["ONE"] == got["UN"] == w.path("~/.one") and got["TWO"] == w.path("~/.two") and "NOWHERE" not in got
    got, _ = inside(w, sets=("A=1",), native=True)
    assert got["A"] == "1" and not {"PR_HOME", "ONE", "TWO"} & got.keys()
    got, said = inside(w, {"B": "caller's"}, sets=("A=1", "B={base}/{slug}"), adds={"A": "3", "D": "{base}"}, forward=("B", "D"))
    assert (got["A"], got["B"], got["D"]) == ("3", w.path("~/.pr/slug"), "{base}") and [x.split(":")[0] for x in said] == ["not forwarding B", "not forwarding D"]  # the module's are over the file's, and are as they are
    with pytest.raises(Refused) as e:
        inside(w, sets=("A={slug}",), of=w.of._replace(slug=lambda path: ""))
    assert (e.value.status, *e.value.messages) == (1, "'{slug}': profile 'pr' gave no usable slug for %s" % w.project)


def test_what_is_passed_where_the_caller_has_it(w):
    every = {n: n.lower() for n in (*LOCALE, *NETWORK)}
    got, _ = inside(w, {**every, "KEY": "k", "EMPTY": ""}, passed=("KEY", "EMPTY", "NOT_THERE"))
    assert {k: v for k, v in got.items() if k in every} == every and got["KEY"] == "k" and got["EMPTY"] == "" and "NOT_THERE" not in got


def test_the_names_that_go_in_unasked(w):
    words = """LANG LC_ALL LC_CTYPE LC_MESSAGES LC_NUMERIC LC_TIME LC_COLLATE TZ COLORTERM NO_COLOR FORCE_COLOR CUDA_HOME CUDAToolkit_ROOT LD_LIBRARY_PATH HTTP_PROXY HTTPS_PROXY NO_PROXY ALL_PROXY http_proxy https_proxy no_proxy all_proxy
    SSL_CERT_FILE SSL_CERT_DIR REQUESTS_CA_BUNDLE CURL_CA_BUNDLE CONDA_SSL_VERIFY MAMBA_SSL_VERIFY PIP_CERT GIT_SSL_CAINFO NODE_EXTRA_CA_CERTS NPM_CONFIG_CAFILE CARGO_HTTP_CAINFO""".split()
    others = ("AWS_SECRET_ACCESS_KEY", "GH_TOKEN", "TERM_PROGRAM", "SSH_AUTH_SOCK", "ANTHROPIC_API_KEY")  # the last is for a profile to pass
    got, _ = inside(w, dict.fromkeys((*words, *others), "the caller's"))
    assert sorted(n for n, v in got.items() if v == "the caller's") == sorted(words)


def test_what_is_forwarded_and_what_is_not_which_is_said(w):
    w.profile("[channel:one]\nenv = ONE\n~/.one/\n")
    environ = dict.fromkeys(("MINE", "SET", "NO", "ONE", "PR_HOME", "PATH"), "caller's")
    got, said = inside(w, environ, sets=("SET=1",), refuses=("NO",), forward=("MINE", "SET", "NO", "ONE", "PR_HOME", "GONE", "PATH"))
    assert got["MINE"] == got["PATH"] == "caller's" and (got["SET"], got["ONE"], got["PR_HOME"]) == ("1", w.path("~/.one"), w.path("~/.pr")) and not {"NO", "GONE"} & got.keys()
    sets = "not forwarding %s: profile 'pr' sets or refuses it inside the sandbox"
    assert said == [sets % "SET", sets % "NO", "not forwarding ONE: profile 'pr' points it at its 'one' channel; to use yours, connect it: 'one = read-only' in [connect]", sets % "PR_HOME"]


def test_under_native_all_that_the_caller_exports_is_there_but_what_each_shell_says_for_itself(w):
    environ = {"EDITOR": "vi", "NO": "n", "SET": "mine", "BASH_FUNC_f%%": "() { :; }", **dict.fromkeys(("PWD", "OLDPWD", "SHLVL", "_"), "a shell's"), "HOME": "/x", "PATH": "/mine", "AGENT_SANDBOX": "7"}
    got, said = inside(w, environ, sets=("SET=1",), refuses=("NO",), native=True)
    assert (got["EDITOR"], got["NO"], got["SET"], got["BASH_FUNC_f%%"], got["PATH"], got["HOME"], got["AGENT_SANDBOX"]) == ("vi", "n", "1", "() { :; }", "/in", str(w.home), "1") and not {"PWD", "OLDPWD", "SHLVL", "_"} & got.keys() and said == []
    assert "PR_HOME" not in got and inside(w, {"PR_HOME": "/mine"}, native=True)[0]["PR_HOME"] == "/mine"  # the base's variable is the caller's own
    assert inside(w, environ, sets=("SET=1",), forward=("SET",), native=True)[1] == ["not forwarding SET: profile 'pr' sets or refuses it inside the sandbox"]


def test_what_the_projects_file_sets_where_the_profile_lets_it(w):
    file = (("A", "1"), ("B", "~"), ("C", "~/x"), ("D", "a~/x"), ("HOME", "/x"), ("USER", "x"), ("AGENT_SANDBOX", "0"), ("SET", "2"), ("NO", "3"), ("A", "4"), ("TERM", "vt"))
    got, said = inside(w, {"A": "caller's"}, sets=("SET=1",), refuses=("NO",), file=file)
    assert "A" not in got and said == []
    w.profile(without="project-keys = hide\n", more="[agent]\nproject-env-set = yes\n")
    got, said = inside(w, {"A": "caller's"}, sets=("SET=1",), refuses=("NO",), forward=("A",), file=file)
    assert (got["A"], got["B"], got["C"], got["D"], got["SET"], got["HOME"], got["TERM"]) == ("4", str(w.home), w.path("~/x"), "a~/x", "1", str(w.home), "vt") and "NO" not in got
    assert said == ["not setting %s from .agent-sandbox [env]: profile 'pr' or the engine sets it inside the sandbox" % n for n in ("HOME", "USER", "AGENT_SANDBOX", "SET", "NO")]


def test_condas(w):
    os.makedirs(w.path("~/cb/pkgs"))
    r = w.reach(conda=("~/cb/envs/e", "read-only", ""))
    host = Conda(w.path("~/cb"), "", w.path("~/cb/envs/e"), "read-only", "/c")
    theirs = {"MAMBA_ROOT_PREFIX": "/m", "CONDA_ROOT_PREFIX": "", "CONDA_PYTHON_EXE": "/py"}
    assert of_conda(host, r, theirs) == {"CONDA_PREFIX": w.path("~/cb/envs/e"), "CONDA_DEFAULT_ENV": "e", "CONDA_SHLVL": "1", "MAMBA_ROOT_PREFIX": "/m", "CONDA_PYTHON_EXE": "/py", "CONDA_PKGS_DIRS": "/c," + w.path("~/cb/pkgs")}
    w.link("~/l", "~/cb")
    assert of_conda(host._replace(environment=w.path("~/l/envs/e")), r, {})["CONDA_PREFIX"] == w.path("~/l/envs/e")  # as it was named
    assert of_conda(host._replace(tool="/mm", base="/root/none"), r, theirs)["MAMBA_ROOT_PREFIX"] == "/root/none" and "CONDA_PYTHON_EXE" not in of_conda(host._replace(tool="/mm"), r, theirs)
    assert of_conda(host._replace(environment="", base="/none"), r, {"CONDA_PKGS_DIRS": "/mine"}) == {"CONDA_PKGS_DIRS": "/mine"} and of_conda(Conda("", "", "", "", ""), r, theirs) == {}


@pytest.mark.parametrize("path, want", [("/a:/b", "/a:/b:%s"), ("%s:/a:/snap/bin:/usr/bin", "/a:%s:/snap/bin:/usr/bin"), ("/a:/bin:/usr/sbin", "/a:%s:/bin:/usr/sbin"), ("/a::/usr/x:/usr", "/a:%s:/usr/x:/usr"), ("/usrs:/binx:/sbin", "/usrs:/binx:%s:/sbin"), ("", "%s")])
def test_the_tools_come_before_the_first_directory_of_the_systems(tmp_path, path, want):
    said, slot = [], str(tmp_path / "a")
    os.makedirs(slot + "/bin")
    path, want = (x.replace("%s", slot + "/bin") for x in (path, want))
    assert with_tools(path, slot, lambda *x: said.append(x)) == path and with_tools(path, "", lambda *x: said.append(x)) == path and said == []  # none in it, and none
    for f in "gh", "aq":
        (tmp_path / "a/bin" / f).touch()
    assert with_tools(path, slot, lambda *x: said.append(x)) == want and said == [(False, "tools env %s on PATH before the system directories: aq gh" % slot)]


def test_the_callers_own_locale_is_the_one_that_goes_in():
    assert exported({"A": "1", "LC_ALL": "C"}, ()) == {"A": "1"} and exported({"A": "1", "LC_ALL": "C"}, ("",)) == {"A": "1", "LC_ALL": ""} and exported({}, ("et_EE",)) == {"LC_ALL": "et_EE"}


# ---- of every one ----

def test_over_callers_at_random_no_name_is_there_but_by_a_rule_and_the_later_rule_holds(tmp_path):
    w = World(tmp_path)
    w.profile(without="project-keys = hide\n", more="[agent]\nproject-env-set = yes\n[channel:one]\nenv = V0\n~/.one/\n")
    names = ["V%d" % i for i in range(9)] + ["LANG", "HTTPS_PROXY", "PWD", "SHLVL", "GH_TELEMETRY", "PATH", "HOME", "TERM"]
    draw, seen = random.Random(7), 0
    for _ in range(2000):
        some = lambda k=5: draw.sample(names, draw.randrange(k))  # noqa: E731
        environ, native = {n: "the caller's " + n for n in some(12)}, draw.random() < 0.4
        sets, passed, refuses, forward, file = some(), some(), some(), some(), [(n, "the file's") for n in some()]
        got, said = inside(w, environ, ["%s=the profile's" % n for n in sets], passed, refuses, forward, file, native)
        held = {*sets, *(() if native else (*refuses, "PR_HOME", "V0"))}
        for n, v in got.items():
            theirs = n in environ and v == environ[n]
            assert theirs or n in BASE or n in QUIET or n in held or (n, v) in file, (n, v)
            if theirs and n not in BASE:
                assert n in (*LOCALE, *NETWORK, *passed) or n not in held and (n in forward or native and n not in A_SHELLS), n
            seen += theirs
        assert BASE <= got.keys() and got["HOME"] == (environ["HOME"] if "HOME" in environ and ("HOME" in forward or "HOME" in passed) and "HOME" not in held or "HOME" in passed and "HOME" in environ else "the profile's" if "HOME" in sets else str(w.home))
        assert all(got.get(n) == v for n, v in dict(file).items() if n not in (*held, "HOME", "USER", "AGENT_SANDBOX")) and len(said) == len([n for n in forward if n in held]) + len([n for n, _ in file if n in held or n in ("HOME", "USER", "AGENT_SANDBOX")])
        if native:
            assert all(got.get(n) == v or n in (*held, *dict(file)) for n, v in environ.items() if n not in (*ITSELF, *A_SHELLS))
    assert seen > 3000


def test_what_the_line_may_reach_comes_back_as_it_was(w):
    """Through the one word that bash holds; what was said of it is said already."""
    r = w.reach(conda=("./e", "read-write", "~/c"), base="~/b", tool="~/m", allow=["a"], sets=(("A", "b=c"),), rules=(reach.Word("x", "y"),), host_ports=reach.Ports(("1",), False, ("1",)), said=((True, "x"),))
    again = reach.Reach.read(json.loads(json.dumps(r.fields)))
    assert again.said == () and again.fields == r.fields and type(again.net) is reach.Word and again.conda.whose == r.conda.whose and again.host_ports == r.host_ports
    nothing = w.reach()
    assert reach.Reach.read(json.loads(json.dumps(nothing.fields))).fields == nothing.fields


def test_bwraps_words_for_them():
    assert environment.words({"A": "b c", "D": ""}) == ["--setenv", "A", "b c", "--setenv", "D", ""]
