"""[remote:NAME], a sandboxed login on another host (agent_sandbox/core/remote.py, #344, #504 Stage
4c), and what the engine has of it (agent_sandbox/remote). Each test names the statement of the reader's spec it holds.

remote_answers.json has what the engine said of generated remotes before it asked this reader, by
its outputs alone, in the C.UTF-8 locale: the review's lines of each, and --check's one line."""

import json
import os
import pathlib
import re
import subprocess
import sys

import pytest

from agent_sandbox import remote as fields
from agent_sandbox.core import policy, remote
from agent_sandbox.core.remote import Remote
from conftest import ROOT
from system_path import SYSTEM

ANSWERS = json.loads(pathlib.Path(__file__).with_name("remote_answers.json").read_text(encoding="utf-8"))
GOOD = "host = h\nport = 2222\n"


def read(text):
    return remote.read(policy.read(text))


def one(lines, name="r"):
    r, = read("[remote:%s]\n%s" % (name, lines))
    return r


# --- the engine's own answers ---

@pytest.mark.parametrize("n", range(len(ANSWERS)))
def test_what_the_review_said_and_whether_it_can_be_used(n):
    row, got = ANSWERS[n], {}
    remotes = read(row["text"])
    assert [r.name for r in remotes] == list(dict.fromkeys(re.findall(r"^\[remote:(.*)\]$", row["text"], re.M)))
    for r in remotes:
        if r.twice:  # the file is refused: the review says that alone, and --check stops there
            assert row["said"][r.name] == [["refused", "is written more than once: the file is unusable, and cannot be approved, until one is renamed or removed"]]
            continue
        assert [list(x) for x in r.said] == row["said"].get(r.name, [])
        got[r.name] = "%s as %s, port %s" % (r.host + (r.ssh_port and ":" + r.ssh_port), r.account or "the ssh user", r.port) if r.usable else \
            "unusable as written (the review above says why)"
    assert row["check"] in (got, {}) and (row["check"] or any(r.twice for r in remotes))


def test_the_answers_have_every_kind_of_line():
    said = [x for row in ANSWERS for s in row["said"].values() for x in s]
    assert len(said) > 300 and {k for k, _ in said} == {"info", "warning", "refused"}
    assert sum("unusable" not in v for row in ANSWERS for v in row["check"].values()) > 5


# --- R1: a remote's lines ---

def test_the_remotes_in_the_order_of_their_first_headers():
    got = read("[remote:b]\n%s[remote:a]\n%s[allow]\nx.org\n[remote:b]\naccount = x\n[remote]\nhost = z\n[remote:a b]\n" % (GOOD, GOOD))
    assert [(r.name, r.twice, r.usable) for r in got] == [("b", True, False), ("a", False, True), ("ab", False, False)]
    assert got[0] == Remote("b", twice=True, usable=False)  # and nothing more is said of it
    assert read("[allow]\nx.org\n") == []


def test_blanks_in_a_key_do_not_count_and_a_values_do_inside():
    r = one("ho st=h\n\tport  =  2222  # c\nscratch = /a  b \n")
    assert (r.host, r.port, r.scratch, r.usable) == ("h", "2222", "/a  b", True)


# --- R2: the values ---

def test_what_a_remote_with_only_what_it_needs_is():
    r = one(GOOD)
    assert r.usable and (r.host, r.ssh_port, r.account, r.port, r.scratch, r.gpu, r.allow, r.env) == ("h", "", "", "2222", "", None, (), ())


@pytest.mark.parametrize("line, what", [
    ("host = me@h.example:0022", {"host": "me@h.example", "ssh_port": "22"}),
    ("host = h:65535", {"host": "h", "ssh_port": "65535"}),
    ("account = _a-9", {"account": "_a-9"}),
    ("account = " + "a" * 32, {"account": "a" * 32}),
    ("port = 02222", {"port": "2222"}),
    ("port = 127.0.0.1:2222", {"port": "2222"}),
    ("port = 010.0.0.01:2222", {"port": "10.0.0.1:2222"}),
    ("port = 0.0.0.0:1024", {"port": "0.0.0.0:1024"}),
    ("scratch = ~", {"scratch": "~"}),
    ("scratch = /", {"scratch": "/"}),  # --setup-remote's to refuse
    ("gpu = /dev/nvidia0\t/dev/dri", {"gpu": ("/dev/nvidia0", "/dev/dri")}),
    ("gpu = none", {"gpu": ()}),
    ("gpu =", {"gpu": ()}),
    ("gpu = /dev/a..b", {"gpu": ("/dev/a..b",)}),
    ("allow = a.org .b.org\nallow = c", {"allow": ("a.org", ".b.org", "c")}),
    ("env = A = b  c\nenv = B=\nenv = A=x=y", {"env": (("A", "b  c"), ("B", ""), ("A", "x=y"))}),
])
def test_a_value_that_is_taken(line, what):
    key = line.split(" ")[0]
    r = one("".join(x + "\n" for x in GOOD.splitlines() if not x.startswith(key + " ")) + line + "\n")
    assert r.usable and {k: getattr(r, k) for k in what} == what


@pytest.mark.parametrize("line", [
    "host =", "host = h:0", "host = h:65536", "host = -oX", "host = a b", "host = é", "host = h.", "host = me@r", "host = r:22",
    "account =", "account = A", "account = 9", "account = " + "a" * 33, "account = é", "account = aé", "account = a.b",
    "port =", "port = none", "port = 1023", "port = 65536", "port = 256.0.0.1:2222", "port = h:2222", "port = :2222", "port = 1.2.3:2222",
    "scratch =", "scratch = p", "scratch = ~x/p", "gpu = nvidia0", "gpu = /dev/", "gpu = /dev/x/../y", "gpu = none /dev/x",
    "allow = a.org b_c", "allow = é.org", "env = A", "env = =b", "env = 1A=b", "env = é=b", "env = A B=c"])
def test_a_value_that_is_not_taken_leaves_none_and_no_use(line):
    key, _, value = (x.strip() for x in line.partition("="))
    r = one("".join(x + "\n" for x in GOOD.splitlines() if not x.startswith(key + " ")) + line + "\n")
    kind, text = r.said[-1]
    assert not r.usable and kind == "warning" and text.startswith("%s = %s: " % (key, value)) and text.endswith("; unusable as written")
    assert not (r.ssh_port or getattr(r, key)) or key == "host" and r.host.rpartition("@")[2] == "r"


def test_the_names_of_all_and_of_those_with_two_headers_and_no_answer_for_a_file_that_gives_no_policy(tmp_path, capfd):
    f = tmp_path / "f"
    for text, names, twice in (("", "", ""), ("[allow]\nx\n", "", ""), ("[remote:b]\n[remote:a]\nhost = h\n[remote:b]\n[remote:x y]\n", "b\na\nxy\n", "b\n")):
        f.write_text(text)
        assert fields.names([str(f)]) == 0 and capfd.readouterr() == (names, "")
        assert fields.names([str(f), "twice"]) == 0 and capfd.readouterr() == (twice, "")
    f.write_text("[remote:a]\n[allow:+(a)]\nx\n")
    assert fields.names([str(f)]) == 1 == fields.names([str(tmp_path / "none"), "twice"]) and capfd.readouterr() == ("", "")


def test_a_host_that_is_the_remotes_own_name_is_a_value_that_is_not_taken():
    r = one("host = me@gpu:22\nport = 2222\n", "gpu")
    assert (r.host, r.usable) == ("me@gpu", False) and "shadow your alias gpu;" in r.said[0][1]
    assert one("host = gpu.x\nport = 2222\n", "gpu").usable


# --- R3: usable or not ---

@pytest.mark.parametrize("key, first, second", [("host", "h", "g"), ("port", "2222", "2223"), ("account", "a", "b"), ("scratch", "~/a", "~/b"), ("gpu", "/dev/a", "/dev/b")])
def test_the_second_line_of_a_key_that_has_one(key, first, second):
    rest = "".join(x + "\n" for x in GOOD.splitlines() if not x.startswith(key))
    r = one("%s%s = %s\n%s = %s\n" % (rest, key, first, key, second))
    assert not r.usable and getattr(r, key) in (first, (first,))
    assert r.said[-1] == ("warning", "%s = %s: a second %s line, where the section takes one; unusable as written" % (key, second, key))
    r = one("%s%s = ..\n%s = %s\n" % (rest, key, key, second))  # nor does it stand in for a first that is not taken
    assert not r.usable and not getattr(r, key)


@pytest.mark.parametrize("line, said", [
    ("nonsense", "expects 'key = value', ignoring: nonsense"),
    ("user = x", "key 'user' is not one a remote takes (host, account, port, scratch, gpu, allow, env); ignoring"),
    ("= x", "key '' is not one a remote takes (host, account, port, scratch, gpu, allow, env); ignoring"),
    ("allow =", "allow = : names no host; ignoring")])
def test_what_is_ignored_is_said_and_no_fault(line, said):
    r = one(GOOD + line + "\n")
    assert r.usable and r.said[-1] == ("warning", said) and len(r.said) == 3


@pytest.mark.parametrize("text, missing", [("", ["host", "port"]), ("host = h\n", ["port"]), ("port = 2222\n", ["host"]), ("port = x\n", ["host"])])
def test_a_host_and_a_port_are_needed_and_said_after_the_lines(text, missing):
    r = one(text)
    assert not r.usable and [x[1].split()[2] for x in r.said if x[1].startswith("has no ")] == missing == [x[1].split()[2] for x in r.said[-len(missing):]]


# --- R5: what the engine is given ---

def asked(capfdbinary, tmp_path, text, name):
    f = tmp_path / "f"
    f.write_text(text, encoding="utf-8")
    rc = fields.main([str(f), name])
    return rc, capfdbinary.readouterr().out.decode().split("\0")[:-1]


def test_the_fields(capfdbinary, tmp_path):
    text = "[remote:r]\nhost = me@h:22\naccount = a\nport = 0.0.0.0:2222\nscratch = ~/p\ngpu = /dev/a /dev/b\nallow = x.org\nallow = y.org\nenv = A = 1\nenv = B=\nuser = é\n"
    rc, got = asked(capfdbinary, tmp_path, text, "r")
    assert rc == 0 and got == ["usable", "me@h", "22", "a", "0.0.0.0:2222", "~/p", "/dev/a /dev/b", "x.org y.org", "A=1\nB=\n", "", ""]


def test_which_roles_ssh_lines_name_it_and_what_the_host_ports_are(capfdbinary, tmp_path):
    text = "[ssh:impl-*]\nr\nother\n[net:p]\nhost-port = 1 , 2\n[remote:r]\nhost = h\nport = 2222\n[ssh]\nr\nr2\n[net]\nmode = strict\nhost-port = none\nagent-port = 9000\n[ssh:p]\nr\n[ssh:q]\nr:22\n"
    rc, got = asked(capfdbinary, tmp_path, text, "r")
    assert rc == 0 and got[9:] == ["*\nimpl-*\np\n", "*\tnone\np\t1 , 2\n"]  # those for every role first


@pytest.mark.parametrize("lines, use, gpu", [(GOOD, "usable", ""), (GOOD + "gpu = none\n", "usable", "off"), (GOOD + "gpu = x\n", "unusable", "")])
def test_the_word_of_use_and_the_gpus(capfdbinary, tmp_path, lines, use, gpu):
    rc, got = asked(capfdbinary, tmp_path, "[remote:r]\n" + lines, "r")
    assert rc == 0 and (got[0], got[6]) == (use, gpu)


@pytest.mark.parametrize("text, name", [("[remote:r]\n" + GOOD, "x"), ("[allow:+(a)]\n[remote:r]\n" + GOOD, "r")])
def test_no_answer_for_a_name_that_is_none_and_a_file_that_is_refused(capfdbinary, tmp_path, text, name):
    assert asked(capfdbinary, tmp_path, text, name) == (1, [])
    assert fields.main([str(tmp_path / "none"), name]) == 1


@pytest.mark.parametrize("answer", ["", "usable\\0h\\0", "usable\\000h\\000\\000\\0002222\\000\\000\\000\\000A="])  # the last: all but the end of the environment
def test_with_no_answer_a_remote_cannot_be_used_and_the_engine_says_so(tmp_path, answer):
    """R5, by a real run: this reader's start fails, or is cut short, and no other of asb's Python."""
    home, proj, python = tmp_path / "home", tmp_path / "p", tmp_path / "python"
    pe = home / ".local/share/agent-sandbox/python-env"
    (pe / "a").mkdir(parents=True)
    proj.mkdir()
    (pe / "a/env").symlink_to(sys.prefix)
    (pe / "a/record").write_text("python %d.%d.%d\n" % sys.version_info[:3])
    (pe / "current").symlink_to("a")
    (proj / ".agent-sandbox").write_text("[remote:r]\n" + GOOD)
    python.write_text("#!/bin/sh\nfor a; do [ \"$a\" != remote ] || { printf '%s'; exit 1; }; done\nexec %s -I -S \"$@\"\n" % (answer, sys.executable))
    python.chmod(0o755)
    env = {"HOME": str(home), "PATH": SYSTEM, "LC_ALL": "C.UTF-8", "AGENT_SANDBOX_TEST_PYTHON": str(python)}
    got = subprocess.run([os.path.join(ROOT, "agent-sandbox"), "--check"], cwd=proj, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    assert "asb's Python could not say what [remote:r] says" in got
    assert "remote r: unusable as written" in got and "remote r: me@" not in got
