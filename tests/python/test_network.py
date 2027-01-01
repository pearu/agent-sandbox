"""How a launch carries out its network's mode (agent_sandbox/launch/network.py, strict.py, core/external/pasta.py and bwrap.py; #504, Stage 5a): by clause, by hand, and the firewall's text over ports and hosts at random.
Whole launches: tests/unit/network-launch.bats and strict.bats; the real pasta, nft and bwrap: tests/integration/strict.bats."""

import os
import random
import re
import subprocess
import sys

import pytest

from agent_sandbox.core import Refused, line, policy
from agent_sandbox.core.external import bwrap, pasta
from agent_sandbox.launch import network, reach, start, strict, world
from agent_sandbox.launch.network import Network, firewall
from agent_sandbox.launch.reach import Ports, Word
from plan_harness import World
from system_path import a_bwrap

HEAD = "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"


def program(path, text="#!/bin/sh\n"):
    path.write_text(text)
    path.chmod(0o755)
    return str(path)


# ---- bubblewrap ----

@pytest.mark.parametrize("says, version", [(x, x.split("\n")[0].rpartition(" ")[2]) for x in (
    "bubblewrap 0.11.1", "bubblewrap 0.11.99", "bubblewrap 0.9.0", "bubblewrap 0.1.12", "bubblewrap 0", "bubblewrap ", "", "bubblewrap unknown", "bubblewrap 0.12.0-rc1", "bubblewrap v0.12.0", "bubblewrap 0.12.0 extra",
    "second\nbubblewrap 0.12.0", "bubblewrap 0.12.", "bubblewrap 0.11.1\nbuilt with 0.12.0")])
def test_an_older_bwrap_and_one_that_says_no_version_are_refused(tmp_path, says, version):
    path = a_bwrap(tmp_path, says)
    with pytest.raises(Refused) as e:
        bwrap.checked({"PATH": str(tmp_path)})
    why = "bubblewrap %s (%s) is below 0.12.0, which" % (version, path) if version else "bwrap --version (%s) names no version; " % path
    assert e.value.status == 1 and e.value.messages[0].startswith(why) and "./install.sh --rebuild-bwrap" in e.value.messages[1]


@pytest.mark.parametrize("says", ["bubblewrap 0.12.0", "bubblewrap 0.12", "bubblewrap 0.012.0", "bubblewrap 0.12.0\nsecond line", "bubblewrap 0.13.0", "bubblewrap 1.0", "bubblewrap 2", "bubblewrap 10.0.0", "0.12.0"])
def test_a_newer_one_is_the_one_that_a_launch_starts(tmp_path, says):
    assert bwrap.checked({"PATH": str(tmp_path)} if a_bwrap(tmp_path, says) else {}) == bwrap.found({"PATH": str(tmp_path)}) == str(tmp_path / "bwrap")


def test_the_status_of_its_answer_is_not_heard(tmp_path):
    program(tmp_path / "bwrap", "#!/bin/sh\necho bubblewrap 0.12.0\nexit 1\n")
    assert bwrap.checked({"PATH": str(tmp_path)})


def test_no_program_is_taken_from_the_working_directory(tmp_path, monkeypatch):
    """Through an entry of PATH that is empty, or none from the root."""
    monkeypatch.chdir(tmp_path)
    for x in "bwrap", "pasta", "nft":
        program(tmp_path / x)
    monkeypatch.setattr(network, "_SYSTEMS", "")
    for path in "", ":", ".", ":/none:.":
        with pytest.raises(Refused) as e:
            bwrap.checked({"PATH": path})
        assert (e.value.status, e.value.messages) == (127, ("bwrap not found on PATH",))
        for lacks in "pasta", "nft":
            (tmp_path / "d" / lacks).mkdir(parents=True)
            for x in {"bwrap", "pasta", "nft"} - {lacks}:
                program(tmp_path / "d" / lacks / x)
            with pytest.raises(Refused) as e:
                Network(World(tmp_path / "w").reach(net=Word("strict")), "/s", "8888", {"PATH": "%s:%s" % (path, tmp_path / "d" / lacks)}, lambda *_: None)
            assert e.value.status == 1 and e.value.messages[0].startswith("strict mode needs " + lacks)
            for d in "d", "w":
                subprocess.run(["rm", "-r", str(tmp_path / d)], check=True)


def test_why_a_bwrap_starts_no_sandbox_is_said_with_the_way_to_a_newer_one(tmp_path):
    ours = "agent-sandbox needs bubblewrap 0.12.0 or newer (it fixes CVE-2026-87766); refusing to launch."
    for says, why in (("bubblewrap 0.11.1", "bubblewrap 0.11.1 (%s) is below 0.12.0, which agent-sandbox needs (it fixes CVE-2026-87766); refusing to launch."), ("", "bwrap --version (%s) names no version; " + ours)):
        path = a_bwrap(tmp_path, says)
        with pytest.raises(Refused) as e:
            bwrap.checked({"PATH": str(tmp_path)})
        assert (e.value.status, e.value.messages) == (1, (why % path, "  On Ubuntu: ./install.sh --rebuild-bwrap (Ubuntu's own 0.12.0-1 source, rebuilt locally); elsewhere see docs/troubleshooting.md, 'bubblewrap older than 0.12.0'."))


# ---- what the keeper starts ----

@pytest.fixture
def host(tmp_path):
    """A host with each program; what R asks for as the mode's value, and what is said."""
    d = tmp_path / "bin"
    d.mkdir()
    a_bwrap(d)
    program(d / "pasta", "#!/bin/sh\necho \"$*\" >>%s/ran\n[ ! -e %s/new ] || echo '  -H, --hostname NAME'\n" % (tmp_path, tmp_path))
    program(d / "nft")
    said = []

    def net(mode="strict", **more):
        said.clear()
        return Network(World.reach(HERE, net=Word(mode), **more), str(tmp_path), "8890", {"PATH": str(d)}, lambda always, text: said.append(text) if always else None)
    net.said, net.top, net.bin = said, tmp_path, d
    return net


class Here:  # what World.reach asks of a world
    path = staticmethod(lambda x: x)


HERE = Here()


def python(module):
    return [sys.executable, "-I", "-S", os.path.abspath(module.__file__)]


@pytest.mark.parametrize("mode", ["none", "open", "proxy"])
def test_with_no_namespace_of_its_own_that_is_what_becomes_bwrap(host, mode):
    (host.bin / "pasta").unlink()
    (host.bin / "nft").unlink()
    n = host(mode, host_ports=Ports(("1",)), agent_ports=Ports((), True))
    n.makes([("192.0.2.1", 22)])
    assert not n.strict and host.said == [] and not (host.top / "firewall").exists()
    assert n.command("/h") == [*python(start), str(host.bin / "bwrap"), str(host.top / "bwrap.args"), "/h"]


def test_under_strict_it_is_pasta_which_starts_the_program_inside(host):
    n = host()
    assert not (host.top / "ran").exists()  # nothing is run by deciding
    assert n.strict and n.command("/h") == [str(host.bin / "pasta"), "--config-net", "--quiet", "-T", "none", "-U", "none", "-t", "none", "-u", "none", "--", "/bin/sh", "-c", 'exec "$@"', "sh",
                                                    *python(strict), str(host.bin / "nft"), "8890", str(host.bin / "bwrap"), str(host.top / "bwrap.args"), "/h"]
    assert (host.top / "ran").read_text() == "--help\n" and host.said == []


def test_the_namespace_keeps_the_hosts_name_where_pasta_would_change_it(host):
    (host.top / "new").touch()
    c = host().command("/h")
    assert c[c.index("--") - 2:c.index("--")] == ["--hostname", os.uname().nodename]


@pytest.mark.parametrize("options", [(), ("--hostname",), ("--host-lo-to-ns-lo",), ("--hostname", "--host-lo-to-ns-lo")])
def test_pasta_is_told_what_its_help_names_and_no_more(tmp_path, options):
    """Its own name for the namespace; and that a connection from the host's loopback comes to the namespace's."""
    p = program(tmp_path / "pasta", "#!/bin/sh\n%s:\n" % "".join("echo '  %s X'\n" % x for x in options))
    c = pasta.command(p, [], {"127.0.0.1": ["8000"]}, {})
    assert c[c.index("-u") + 2:] == [*(["--host-lo-to-ns-lo"] if "--host-lo-to-ns-lo" in options else []), *(["--hostname", os.uname().nodename] if "--hostname" in options else []), "--"]


def test_a_pasta_that_gives_its_help_on_stderr_is_heard_too(tmp_path):
    p = program(tmp_path / "pasta", "#!/bin/sh\necho '  -H, --hostname NAME' >&2\nexit 1\n")
    assert "--hostname" in pasta.command(p, [], {}, {})


def test_pastas_help_is_read_to_its_end_however_it_comes(tmp_path):
    """The option stands first, or last, in more than a pipe holds; and pasta has written all of it, as nobody stopped reading."""
    much = "head -c 300000 /dev/zero | tr '\\0' x"
    for first, last in ("echo --hostname", ":"), (":", "echo; echo --hostname"):
        p = program(tmp_path / "pasta", "#!/bin/bash\nset -o pipefail\n%s\n%s && %s && : >%s/whole\n" % (first, much, last, tmp_path))
        assert pasta.command(p, [], {}, {})[-3:] == ["--hostname", os.uname().nodename, "--"]
        (tmp_path / "whole").unlink()


def test_what_strict_lacks_is_said_with_what_to_install(host):
    for lacks, says in ("nft", "strict mode needs nft ('sudo apt install nftables'); not on PATH or in /usr/sbin, /sbin."), ("pasta", "strict mode needs pasta (the 'passt' package): 'sudo apt install passt', then re-run install.sh so it adds pasta's AppArmor profile."):
        (host.bin / lacks).unlink()
        with pytest.MonkeyPatch.context() as m, pytest.raises(Refused) as e:
            m.setattr(network, "_SYSTEMS", "/none")
            host()
        assert (e.value.status, e.value.messages) == (1, (says,))


def test_nft_is_looked_for_where_the_system_has_it_too(host, monkeypatch):
    (host.top / "sbin").mkdir()
    (host.bin / "nft").rename(host.top / "sbin/nft")
    monkeypatch.setattr(network, "_SYSTEMS", "/none:%s" % (host.top / "sbin"))
    assert host().nft == str(host.top / "sbin/nft")


def test_which_ports_are_forwarded_and_what_is_said_of_them(host):
    n = host(host_ports=Ports(("5432", "80")), agent_ports=Ports(("8000", "0.0.0.0:2222", "192.0.2.9:4000", "3000", "0.0.0.0:2223")))
    c = n.command("/h")
    assert c[3:c.index("--")] == ["-T", "5432,80", "-U", "none", "-t", "127.0.0.1/8000,3000", "-t", "0.0.0.0/2222,2223", "-t", "192.0.2.9/4000", "-u", "none"]
    assert host.said[0] == "strict: host ports the sandbox may reach at 127.0.0.1: 5432 80" and host.said[-1] == "strict: agent ports published at the host's 127.0.0.1: 8000 3000"
    assert [x.partition(" -- ")[0] for x in host.said[1:-1]] == ["strict: agent port %s published at %s" % (p, a) for p, a in (("2222", "0.0.0.0:2222"), ("4000", "192.0.2.9:4000"), ("2223", "0.0.0.0:2223"))]
    assert host.said[1] == "strict: agent port 2222 published at 0.0.0.0:2222 -- every address of this host, reachable from the network (the host's firewall is yours)"
    assert host.said[2] == "strict: agent port 4000 published at 192.0.2.9:4000 -- that address of this host, reachable from wherever it is (the host's firewall is yours)"
    n.makes([])
    assert "  tcp sport { 2222, 4000, 2223 } ct state established accept\n" in (host.top / "firewall").read_text()
    host(agent_ports=Ports(("192.0.2.9:4000",)))
    assert len(host.said) == 1
    host(host_ports=Ports((), True), agent_ports=Ports((), True))
    assert host.said == ["strict: host ports: none this session", "strict: agent ports: none this session"]


def test_a_port_that_no_mode_but_strict_hears_is_said_as_it_was_asked_for():
    def said(words, file="", **environ):
        x = line.read([*words.split(), "pr"], line.Host("asb", {}, lambda w: True, lambda f: True, list))
        view = policy.read(file, ("pr",)).for_role("a") if file else None
        return [t.partition(" is ignored with ") for t in network.unheard(x, view, reach.reach(x, view, {"HOME": "/h", **environ}, "/p"), environ)]
    why = ": only strict separates the sandbox's network from the host's"
    assert said("") == []
    assert [(a, b) for a, _, b in said("--host-port 1024 --agent-port none")] == [(f, "[net] mode = proxy, the default" + why) for f in ("--host-port", "--agent-port")]
    assert [(a, b) for a, _, b in said("", AGENT_SANDBOX_HOST_PORTS="1024", AGENT_SANDBOX_NET="open")] == [("AGENT_SANDBOX_HOST_PORTS", "AGENT_SANDBOX_NET=open" + why)]
    assert [(a, b) for a, _, b in said("", "[net]\nmode = none\nagent-port = 1024\n")] == [("[net] agent-port", "[net] mode = none" + why)]
    assert said("--host-port 1024", AGENT_SANDBOX_NET="strict") == []


# ---- the firewall ----

RULE = re.compile(r'  (oifname "lo"|ip daddr (\$gateway|[0-9]+(\.[0-9]+){3}) tcp dport [0-9]+|tcp sport \{ [0-9]+(, [0-9]+)* \} ct state established) accept')


def test_the_firewall_drops_all_but_what_is_named():
    assert firewall(8888, [], []) == """table inet agent_sandbox {
 chain output {
  type filter hook output priority 0; policy drop
  oifname "lo" accept
  ip daddr $gateway tcp dport 8888 accept
 }
}
"""


def test_over_ports_and_hosts_at_random_its_rules_are_those_that_were_asked_for():
    r = random.Random(744)
    for _ in range(300):
        port, replies = r.randint(1024, 65535), r.sample(range(1024, 65536), r.randint(0, 3))
        hosts = [(".".join(str(r.randint(0, 255)) for _ in range(4)), r.randint(1, 65535)) for _ in range(r.randint(0, 4))]
        text = firewall(port, hosts, replies)
        head, rules, tail = text.split("\n")[:3], text.split("\n")[3:-3], text.split("\n")[-3:]
        assert head == ["table inet agent_sandbox {", " chain output {", "  type filter hook output priority 0; policy drop"] and tail == [" }", "}", ""] and all(RULE.fullmatch(x) for x in rules)
        assert re.findall(r"daddr (\S+) tcp dport (\d+)", text) == [("$gateway", str(port)), *((a, str(p)) for a, p in hosts)] and len(rules) == 2 + len(hosts) + bool(replies)
        assert [int(x) for y in re.findall(r"sport \{ (.*) \}", text) for x in y.split(", ")] == replies


# ---- inside the namespace ----

def row(to, metric=0, at="00000000", mask="00000000", flags="0003"):
    return "eth0\t%s\t%s\t%s\t0\t0\t%d\t%s\t0\t0\t0\n" % (at, to, flags, metric, mask)


@pytest.mark.parametrize("rows, gateway", [
    ([], ""), ([row("0109090A")], "10.9.9.1"), ([row("0109090A", 100), row("010200C0", 50)], "192.0.2.1"), ([row("0109090A", 5), row("010200C0", 5)], "10.9.9.1"),
    ([row("00000000", flags="0001")], ""), ([row("0109090A", flags="0002")], ""), ([row("0109090A", at="0009090A", mask="00FFFFFF")], ""), ([row("0109090A", at="00000000", mask="00000080")], ""),
    ([row("00000000", at="000200C0", mask="00FFFFFF", flags="0001"), row("010200C0", 600)], "192.0.2.1")])
def test_the_gateway_is_that_of_the_default_route_with_the_least_metric(rows, gateway):
    assert strict.gateway(HEAD + "".join(rows)) == gateway


def test_the_kernels_table_is_one_that_is_read():
    with open(strict.ROUTES, encoding="ascii") as fh:
        assert re.fullmatch(r"|[0-9]+(\.[0-9]+){3}", strict.gateway(fh.read()))


@pytest.fixture
def inside(tmp_path):
    """The program, with a table of routes, an nft that keeps its rules and ends with a STATUS, and a bwrap that says what it is told; the status, and what it says."""
    s = tmp_path / "s"
    s.mkdir()
    (s / "firewall").write_text(firewall(8888, [], []))
    (s / "proxy.token").write_text("ab12\n")
    a_bwrap(tmp_path)
    program(tmp_path / "bwrap", "#!%s -IS\nimport os, sys\nprint(sys.argv[3:], [os.fsdecode(x) for x in open(int(sys.argv[2]), 'rb').read().split(b'\\0')[:-1]], [x for x in os.environ if x != 'LC_CTYPE'])\n" % sys.executable)

    def run(rows, status=0):
        (s / "bwrap.args").write_bytes(b"--unshare-all\0--clearenv\0")
        (tmp_path / "route").write_text(HEAD + "".join(rows))
        nft = program(tmp_path / "nft", "#!/bin/sh\necho \"$*\" >%s/nft.words\ncat >%s/nft.rules\nexit %d\n" % (tmp_path, tmp_path, status))
        code = "import runpy, sys\nm = runpy.run_path(%r)\nm['main'].__globals__['ROUTES'] = %r\nm['main'](sys.argv[1:])" % (strict.__file__, str(tmp_path / "route"))
        p = subprocess.run([sys.executable, "-I", "-S", "-c", code, nft, "8888", str(tmp_path / "bwrap"), str(s / "bwrap.args"), "/h", "--", "sh", "a b"], capture_output=True, text=True, timeout=30, env={"PATH": "/usr/bin:/bin"})
        return p.returncode, p.stdout, p.stderr
    run.top = tmp_path
    return run


def test_the_firewall_is_loaded_and_then_it_becomes_bwrap_with_the_proxys_address(inside):
    status, out, err = inside([row("010200C0")])
    url = "http://ab12:x@192.0.2.1:8888"
    words = ["--unshare-all", "--clearenv", *(w for x in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy") for w in ("--setenv", x, url))]
    assert (status, err, out) == (0, "", "%s %s []\n" % (["--", "sh", "a b"], words))
    assert (inside.top / "nft.words").read_text() == "-f -\n" and (inside.top / "nft.rules").read_text() == "define gateway = 192.0.2.1\n" + firewall(8888, [], [])


def test_with_no_gateway_or_no_firewall_there_is_no_bwrap(inside):
    assert inside([]) == (1, "", "agent-sandbox: strict mode found no IPv4 gateway inside the network namespace, so there is no route to the proxy; refusing to launch.\n") and not (inside.top / "nft.rules").exists()
    assert inside([row("010200C0")], status=2) == (1, "", "agent-sandbox: strict-mode egress firewall failed to load; refusing to launch\n") and (inside.top / "s/bwrap.args").exists()


def test_nft_knows_the_text():
    """The host's own, where there is one, by its parser alone: it needs no right for that."""
    nft = next((x for x in ("/usr/sbin/nft", "/usr/bin/nft", "/sbin/nft") if os.path.exists(x)), None)
    if not nft:
        pytest.skip("no nft on this host")
    p = subprocess.run([nft, "--check", "-f", "-"], input="define gateway = 192.0.2.1\n" + firewall(8888, [("192.0.2.7", 22)], [4000, 4001]), text=True, capture_output=True)
    assert "syntax" not in p.stderr and "unknown identifier" not in p.stderr


# ---- the filter of system calls ----

def test_which_filter_a_host_has(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    at = tmp_path / "f" / (os.uname().machine + ".bpf")

    def of(words="", **environ):
        return reach.reach(line.read(["pr"], line.Host("asb", {}, lambda w: True, lambda f: True, list)), None, {"HOME": str(tmp_path / "h"), **environ}, str(tmp_path)).filter
    where = {"AGENT_SANDBOX_SECCOMP_DIR": str(tmp_path / "f")}
    assert of(**where) == ""
    at.parent.mkdir()
    at.touch()
    assert of(**where) == of(AGENT_SANDBOX_SECCOMP_DIR="f") == of(AGENT_SANDBOX_SECCOMP_DIR="./f/") == str(at)
    assert of(**where, AGENT_SANDBOX_SECCOMP="off") == ""
    own = tmp_path / "h/.local/share/agent-sandbox/seccomp" / at.name
    own.parent.mkdir(parents=True)
    own.touch()
    assert of() == str(own)


def test_what_is_said_of_the_filter(tmp_path):
    def said(word, path=""):
        out = []
        world.filtered(World.reach(HERE, seccomp=word, filter=path), {"HOME": "/h"}, "/p", lambda always, text: out.append((always, text)))
        return out
    lacks = "no seccomp filter for %s at /h/.local/share/agent-sandbox/seccomp/%s.bpf" % ((os.uname().machine,) * 2)
    assert said(Word("off")) == said(Word("off", "[seccomp] mode")) == []
    assert said(Word("on"), "/f") == [(False, "seccomp: default-deny syscall filter on (/f)")]
    assert [always for always, _ in said(Word("on"))] == [True] * 3 and said(Word("on"))[0][1] == "WARNING: %s, so this session runs WITHOUT one." % lacks
    for word, by in (Word("on", "AGENT_SANDBOX_SECCOMP"), "AGENT_SANDBOX_SECCOMP=on"), (Word("on", "[seccomp] mode"), "[seccomp] mode = on"):
        with pytest.raises(Refused) as e:
            said(word)
        assert e.value.status == 1 and e.value.messages == ("%s: %s; re-run install.sh (needs libseccomp and pyseccomp), or set AGENT_SANDBOX_SECCOMP=off." % (by, lacks),)


# ---- pasta's words, by themselves ----

def test_pastas_words_name_every_direction(tmp_path):
    p = program(tmp_path / "pasta")
    assert pasta.command(p, [], {}, {}) == [p, "--config-net", "--quiet", "-T", "none", "-U", "none", "-t", "none", "-u", "none", "--"]
