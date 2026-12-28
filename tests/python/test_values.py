"""What a value may be, where more than one feature asks (agent_sandbox/core/values.py, #504): held to
the engine's own rules, which a launch keeps until Stage 5a, each asked of every value here."""

import os
import subprocess

import pytest

from agent_sandbox.core import values
from conftest import ROOT

HOSTS = ["h", "h.example", "me@h.example", "H", "1", "h-", "-h", "h.", ".h", "h_1", "_h", "a@b@c", "@h", "me@", "me.x-y_z@h", "me @h", "h:22", "-oProxyCommand=x", "a..b", "a--b", "é", "h/x"]
PORTS = ["2222", "02222", "1024", "1023", "65535", "65536", "0", "99999", "099999", "002222", "0.0.0.0:2222", "127.0.0.1:2222", "127.0.0.2:2222", "010.0.0.01:2222", "255.255.255.255:2222",
         "256.0.0.1:2222", "1.2.3:2222", "1.2.3.4.5:2222", "1234.0.0.1:2222", "0.0.0.0:22", "0.0.0.0:", ":2222", "h:2222", "::1:2222", "x", "2222x", "+2222", "-1", "0.0.0.0:none", "10.0.0.1:02222"]
RULES = ["Bash", "Bash(git push:*)", "Bash()", "Bash(a) (b)", "Bash(a)b", "1x", "_x", "a b", "mcp__x-1", "Web-Fetch(é)", "é", "Bash(", "(x)", "A((("]
IN_PROJECT = ["a", "a/b", ".", ".x", "a..b", "a/..b", "/a", "~", "~/a", "~a", "a~", "..", "../a", "a/..", "a/../b", "./a", "x y", ""]
DENIED = ["api.anthropic.com", "API.Anthropic.com", ".anthropic.com", "anthropic.com", "x.anthropic.com", ".api.anthropic.com", "xanthropic.com", ".com", "com", "pi.anthropic.com", "anthropic.co", ".statsig.com"]
PLACES = ["~/.claude", "~/.claude/", "~/", "~/.claude/x", "~/.claudex", "~/.claude/.credentials.json", "~/.claude/.credentials.json/x", "~/.claude/.credentials.jsonx", "~/link", "~/link/.credentials.json", "~/link/x", "~/x/../.claude", "/usr", "~/.claude/skills/"]


OWN = "api.anthropic.com", ".anthropic.com", "statsig.com", "anthropic.co"
LOGIN = ".credentials.json"


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """One with the agent's directory, and a link to it."""
    d = tmp_path_factory.mktemp("home")
    (d / ".claude").mkdir()
    (d / "link").symlink_to(".claude")
    return d


@pytest.fixture(scope="module")
def engine(home):
    """engine(FUNCTION, WORD...): (does the engine's rule take the WORDs, what it prints). The engine is
    sourced once, and one bash answers for all."""
    calls = [("_as_ssh_spec_ok", v) for v in HOSTS] + [("_as_agent_port_norm", "x", v) for v in PORTS]
    calls += [("_as_serve_path_ok", v) for v in IN_PROJECT] + [("_as_deny_takes", v, h) for v in DENIED for h in OWN]
    calls += [("_as_base_refused", at(p, home), str(home / ".claude"), LOGIN) for p in PLACES]
    script = 'source "$1"; while mapfile -d "" -t -n 1 n && ((${#n[@]})); do mapfile -d "" -t -n "${n[0]}" w; o="$("${w[@]}" 2>/dev/null)"; printf "%s\\0%s\\0" "$?" "$o"; done'
    asked = "".join("%d\0%s" % (len(c), "".join(w + "\0" for w in c)) for c in calls)
    got = subprocess.run(["bash", "-c", script, "_", os.path.join(ROOT, "agent-sandbox")], input=asked, capture_output=True, text=True, encoding="utf-8",
                         env={"HOME": str(home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, check=True).stdout.split("\0")[:-1]
    answers = {c: (rc == "0", out) for c, rc, out in zip(calls, got[::2], got[1::2], strict=True)}
    return lambda *c: answers[c]


def at(p, home):
    """The place P of HOME, by its name."""
    return os.path.normpath(str(home) + p[1:] if p[0] == "~" else p)


@pytest.mark.parametrize("v", HOSTS)
def test_an_ssh_host(engine, v):
    assert values.ssh_host(v) == engine("_as_ssh_spec_ok", v)[0]


@pytest.mark.parametrize("v", PORTS)
def test_a_port_that_is_published(engine, v):
    taken, port = engine("_as_agent_port_norm", "x", v)
    assert values.agent_port(v) == (port if taken else None)


def test_a_device_node_and_a_variables_name():
    """Once for every section that has one: [gpu], [env], a remote's lines, a profile's."""
    assert [values.not_a_node(v) for v in ("/dev/dri", "/dev/a..b", "/dev/nvidia[0-9]")] == [None] * 3
    assert {values.not_a_node(v) for v in ("/dev/", "/dev", "", "dri", "/etc", "/devx/y")} == {("is", "not a node under /dev/")}
    assert values.not_a_node("/dev/../etc") == values.not_a_node("/dev/a/..") == ("has", "a '..' component")
    assert [v for v in ("A", "_", "a1_B", "1a", "", "A-B", "A B", "é", "A\n") if values.VARIABLE.fullmatch(v)] == ["A", "_", "a1_B"]


def test_a_permission_rule():
    """A tool's name, alone or with something between parentheses, whatever that is."""
    assert [v for v in RULES if values.permission_rule(v)] == ["Bash", "Bash(git push:*)", "Bash(a) (b)", "mcp__x-1", "Web-Fetch(\u00e9)"]


@pytest.mark.parametrize("v", IN_PROJECT)
def test_a_path_in_the_project(engine, v):
    assert values.project_path(v) == engine("_as_serve_path_ok", v)[0]


@pytest.mark.parametrize("v", DENIED)
def test_a_host_that_would_take_a_profiles_own(engine, v):
    assert [values.denies(v, h) for h in OWN] == [engine("_as_deny_takes", v, h)[0] for h in OWN]


@pytest.mark.parametrize("v", PLACES)
def test_a_path_that_is_the_agents_own(engine, home, v):
    asked = at(v, home), str(home / ".claude")
    refused, why = engine("_as_base_refused", *asked, LOGIN)
    assert values.not_connected(*asked, (LOGIN,)) == (why if refused else "")


def test_a_login_in_a_directory_of_the_agents():
    for p, login in ("/b/d", "d"), ("/b/d/x", "d"), ("/b/dx", ""), ("/b", ""):
        assert ("is the agent's login ('d' in" in values.not_connected(p, "/b", ("d/",))) == bool(login)


def test_no_port_is_none_of_them():
    assert values.agent_port("none") is None and values.agent_port("") is None and not values.ssh_host("")
