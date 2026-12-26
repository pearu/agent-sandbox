"""What a value may be, where more than one feature asks (agent_sandbox/core/values.py, #504): held to
the engine's own, which a launch keeps until Stage 5a, by what its review says of each value."""

import os
import re
import subprocess
import sys

import pytest

from agent_sandbox.core import contract, values
from conftest import ROOT

HOSTS = ["h", "h.example", "me@h.example", "H", "1", "h-", "-h", "h.", ".h", "h_1", "_h", "a@b@c", "@h", "me@", "me.x-y_z@h", "me @h", "h:22", "-oProxyCommand=x", "a..b", "a--b", "é", "h/x"]
PORTS = ["2222", "02222", "1024", "1023", "65535", "65536", "0", "99999", "099999", "002222", "0.0.0.0:2222", "127.0.0.1:2222", "127.0.0.2:2222", "010.0.0.01:2222", "255.255.255.255:2222",
         "256.0.0.1:2222", "1.2.3:2222", "1.2.3.4.5:2222", "1234.0.0.1:2222", "0.0.0.0:22", "0.0.0.0:", ":2222", "h:2222", "::1:2222", "x", "2222x", "+2222", "-1", "0.0.0.0:none", "10.0.0.1:02222"]
RULES = ["Bash", "Bash(git push:*)", "Bash()", "Bash(a) (b)", "Bash(a)b", "1x", "_x", "a b", "mcp__x-1", "Web-Fetch(é)", "é", "Bash(", "(x)", "A((("]
IN_PROJECT = ["a", "a/b", ".", ".x", "a..b", "a/..b", "/a", "~", "~/a", "~a", "a~", "..", "../a", "a/..", "a/../b", "./a", "x y", ""]
DENIED = ["api.anthropic.com", "API.Anthropic.com", ".anthropic.com", "anthropic.com", "x.anthropic.com", ".api.anthropic.com", "xanthropic.com", ".com", "com", "pi.anthropic.com", "anthropic.co", ".statsig.com"]
PLACES = ["~/.claude", "~/.claude/", "~/", "~/.claude/x", "~/.claudex", "~/.claude/.credentials.json", "~/.claude/.credentials.json/x", "~/.claude/.credentials.jsonx", "~/link", "~/link/.credentials.json", "~/link/x", "~/x/../.claude", "/usr", "~/.claude/skills/"]


@pytest.fixture(scope="module")
def review(tmp_path_factory):
    """What `asb --trust` says of a file with every one of them, a line each."""
    top = tmp_path_factory.mktemp("values")
    home, proj = top / "home", top / "p"
    pe = home / ".local/share/agent-sandbox/python-env"
    (pe / "a").mkdir(parents=True)
    proj.mkdir()
    (pe / "a/env").symlink_to(sys.prefix)
    (pe / "a/record").write_text("python %d.%d.%d\n" % sys.version_info[:3])
    (pe / "current").symlink_to("a")
    (home / ".claude").mkdir()
    (home / "link").symlink_to(".claude")
    text = "[ssh]\n%s\n[net]\n%s\n" % ("\n".join(HOSTS), "\n".join("agent-port = " + p for p in PORTS))
    text += "[permissions]\n%s\n[briefing]\n%s\n" % ("\n".join(RULES), "\n".join("start = " + p for p in IN_PROJECT))
    text += "[deny]\n%s\n[connect]\n%s\n" % ("\n".join(DENIED), "\n".join(p + " = own" for p in PLACES))
    (proj / ".agent-sandbox").write_text(text, encoding="utf-8")
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
    got = subprocess.run([os.path.join(ROOT, "agent-sandbox"), "--trust"], cwd=proj, env=env, input="n\n", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return got.stdout.split("\n") + ["HOME=" + str(home)]


@pytest.mark.parametrize("v", HOSTS)
def test_an_ssh_host(review, v):
    taken = any("[ssh] %s: SSH to it as you" % v in x for x in review)
    assert taken != any("[ssh] bad host '%s'" % v in x for x in review)
    assert values.ssh_host(v) == taken


@pytest.mark.parametrize("v", PORTS)
def test_a_port_that_is_published(review, v):
    said, = {x.partition("agent-port = %s: " % v)[2] for x in review if "agent-port = %s: " % v in x}
    if values.agent_port(v) is None:
        assert said == "a launch refuses it"
    else:
        assert re.search(r"published at (?:the host's 127\.0\.0\.1:)?([0-9.:]+)", said)[1] == values.agent_port(v)


def test_a_device_node_and_a_variables_name():
    """Once for every section that has one: [gpu], [env], a remote's lines, a profile's."""
    assert [values.not_a_node(v) for v in ("/dev/dri", "/dev/a..b", "/dev/nvidia[0-9]")] == [None] * 3
    assert {values.not_a_node(v) for v in ("/dev/", "/dev", "", "dri", "/etc", "/devx/y")} == {("is", "not a node under /dev/")}
    assert values.not_a_node("/dev/../etc") == values.not_a_node("/dev/a/..") == ("has", "a '..' component")
    assert [v for v in ("A", "_", "a1_B", "1a", "", "A-B", "A B", "é", "A\n") if values.VARIABLE.fullmatch(v)] == ["A", "_", "a1_B"]


@pytest.mark.parametrize("v", RULES)
def test_a_permission_rule(review, v):
    taken = any("[permissions] %s: a permission rule" % v in x for x in review)
    assert taken != any("[permissions] bad rule '%s'" % v in x for x in review)
    assert values.permission_rule(v) == taken


@pytest.mark.parametrize("v", IN_PROJECT)
def test_a_path_in_the_project(review, v):
    taken = any("is the text of %s (not under" % v in x for x in review)
    assert taken != any("[briefing] start '%s' is not a path in the project" % v in x for x in review)
    assert values.project_path(v) == taken


@pytest.mark.parametrize("v", DENIED)
def test_a_host_that_would_take_a_profiles_own(review, v):
    said, = [x for x in review if "[deny] %s: refused for" % v in x]
    d = os.path.join(ROOT, "profiles/claude")
    with open(d + "/agent-sandbox", encoding="utf-8") as fh:
        own = contract.read("claude", d, fh.read(), "", "/h", {}).allow
    m = re.search("whose own hosts? (.*) it would take", said)
    assert [h for h in own if values.denies(v, h)] == (m[1].split(", ") if m else [])


@pytest.mark.parametrize("v", PLACES)
def test_a_path_that_is_the_agents_own(review, v):
    home = review[-1].removeprefix("HOME=")
    said = [x.partition("connect: '%s = own': " % v)[2] for x in review if "connect: '%s = own': " % v in x]
    why = values.not_connected(os.path.normpath(home + v[1:]), home + "/.claude", (".credentials.json",))
    assert said == ([why + " (profile claude); a launch refuses the line."] if why else [])


def test_a_login_in_a_directory_of_the_agents():
    for p, login in ("/b/d", "d"), ("/b/d/x", "d"), ("/b/dx", ""), ("/b", ""):
        assert ("is the agent's login ('d' in" in values.not_connected(p, "/b", ("d/",))) == bool(login)


def test_no_port_is_none_of_them():
    assert values.agent_port("none") is None and values.agent_port("") is None and not values.ssh_host("")
