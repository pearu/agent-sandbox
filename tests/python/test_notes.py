"""The notes of a .agent-sandbox (agent_sandbox/trust/notes.py, #504 Stage 4c). Each test names the
statement of their spec that it holds.

notes_answers.json has what the engine's own review said of generated files, by its output alone, in the
C.UTF-8 locale: files where the notes differ from it in nothing but their order. In them %P is the project,
%H the home and %S the project's name in claude's state."""

import collections
import json
import os
import pathlib
import random
import re

import pytest

from agent_sandbox.core import contract, policy
from agent_sandbox.core.connect import Bad, Of, declared
from agent_sandbox.core import module
from agent_sandbox.core.protected import Guard
from agent_sandbox.trust.notes import INFO, REFUSED, WARNING, Facts, Note, notes
from conftest import ROOT

ANSWERS = json.loads(pathlib.Path(__file__).with_name("notes_answers.json").read_text(encoding="utf-8"))
OURS = ".agent-sandbox: "


class Place:
    """A project and a home, with the files that the recorded answers had, and the shipped profiles."""

    def __init__(self, top):
        self.home, self.proj = top / "home", top / "proj"
        for f in ("f", "d/f", "k", ".claude/.credentials.json", ".claude/settings.json", ".claude/skills/a", ".claude/projects/x/y"):
            (self.home / f).parent.mkdir(parents=True, exist_ok=True)
            (self.home / f).write_text("x\n")
        self.proj.mkdir()
        (self.proj / "pf").write_text("x\n")
        for at, to in ("lf", "f"), ("ld", "d"), ("lc", ".claude"):
            (self.home / at).symlink_to(to)
        (self.proj / "pl").symlink_to(self.home / "d")
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        self.contracts = {n: self.contract(n, os.path.join(ROOT, "profiles", n)) for n in ("claude", "sshd")}

    def contract(self, name, directory):
        return contract.read(name, directory, pathlib.Path(directory, "agent-sandbox").read_text(encoding="utf-8"), "", str(self.home), self.env)

    def filled(self, text):
        return text.replace("%P", str(self.proj)).replace("%H", str(self.home)).replace("%S", re.sub("[^A-Za-z0-9-]", "-", str(self.proj)))

    def notes(self, text, **facts):
        given = dict(state=str(self.home / ".local/state/agent-sandbox"), root=str(self.home / ".local/share/agent-sandbox/conda"), contracts=self.contracts, module=module.module)
        return notes(policy.read(self.filled(text), self.contracts), Facts(str(self.proj), str(self.home), **(given | facts)))

    def texts(self, text, **facts):
        return [n.text.removeprefix(OURS) for n in self.notes(text, **facts)]


@pytest.fixture
def place(tmp_path):
    return Place(tmp_path)


# --- the engine's own answers ---

@pytest.mark.parametrize("n", range(len(ANSWERS)))
def test_what_the_review_said(place, n):
    row = ANSWERS[n]
    got = place.notes(row["text"], chosen=row["chosen"])
    assert collections.Counter((x.kind, x.text) for x in got) == collections.Counter((k, place.filled(t)) for k, t in row["said"])


def test_the_answers_have_every_kind_of_line():
    said = [t for row in ANSWERS for _, t in row["said"]]
    for what in ("[allow", "[deny", "[ssh", "[remote:", "[permissions", "[env", "[serve", "[briefing", "[agent", "[preset:", "[channel:", "[net", "[seccomp]", "[gpu", "[sshd]", "[claude]"):
        assert any(t.startswith(OURS + what) for t in said), what
    assert len(said) > 300 and sum(t.startswith("connect: ") for t in said) > 60


# --- N1: which lines have a note, and where it stands (A7) ---

SECTIONS = [
    "[allow]\npypi.org\nbad host\n", "[allow:a]\nx.org\n", "[deny]\n.anthropic.com\n", "[ssh]\nh\n-x\n", "[ssh:b]\nh\n", "[permissions]\nBash\n", "[env:a]\nA = b\n-B\n",
    "[net]\nmode = open\nhosts = public\nagent-port = 2222\n", "[net:a]\nmode = strict\nmode = open\ngit = x\n", "[seccomp]\nmode = off\n", "[gpu:b]\ndevices = /dev/nvidia0 /etc\n",
    "[briefing:a]\nstart = x\ncontext = /x\n", "[serve:a]\nprompt = p\nwatch = w\n", "[serve:b]\nwatch = w\n", "[remote:r]\nhost = h\nzz\nport = 2222\n", "[remote:s]\n",
    "[agent]\naccount = -\neffort = x\n", "[sshd]\nhome = project\nfoo = 1\n", "[connect]\n~/f = own\n~/.claude/skills/ = read-only\n", "[connect:a]\nskills = own sandbox:b\n",
    "[allow]\ny.org\n", "[deny]\nz.org\n", "[agent]\naccounts = -\n",  # and three of those above once more
    "[zz]\nx\n", "[preset:shared]\nx = own\ny = own\n", "[channel:skills]\n/x\n"]


def test_the_notes_are_those_of_the_lines_in_the_lines_order(place):
    """Sections that say nothing of each other, in any order, give their notes in that order."""
    each = {s: place.notes(s) for s in SECTIONS}
    assert all(each.values())
    for seed in range(20):
        some = random.Random(seed).sample(SECTIONS, len(SECTIONS))
        assert place.notes("".join(some)) == [n for s in some for n in each[s]]


def test_a_note_of_several_lines_stands_where_the_first_does(place):
    got = place.texts("[serve:a]\nprompt = p\n[allow]\nx.org\n[serve:a]\nwatch = w\n[preset:shared]\nx\n[deny]\ny.org\n[preset:shared]\ny\n[remote:r]\nhost = h\n[ssh]\nz\n[remote:r]\n")
    assert [re.split(r"[ ,\]]", t)[0] for t in got] == ["[serve:a", "[allow", "[preset:shared", "[deny", "[remote:r", "[ssh"]


def test_a_line_that_is_not_read_says_why_where_it_stands(place):
    got = place.notes("lost\n[allow]\nx.org\n[zz]\nunder it\n[net]\nnoequals\nzz = 1\n[gpu]\ndevices = /etc /dev/dri\n")
    assert [n.kind for n in got] == [WARNING, INFO, WARNING, WARNING, WARNING, WARNING, INFO]
    assert got[0].text == OURS + "ignoring 'lost' before any [section]" and got[2].text == OURS + "ignoring unknown section [zz]"
    assert "'/etc': not a node under /dev/" in got[5].text and got[6].text.endswith("default list: /dev/dri")


def test_no_line_no_note(place):
    assert place.notes("") == place.notes("# x\n\n[net]\n[agent]\n[connect]\n[briefing:a]\n") == []
    quiet = "[net]\nmode = strict\nhosts = allowlist\nretrieve-only = 1\ngit = fetch\nagent-port = none\nhost-port = 5\nmode =\n[seccomp]\nmode = on\n[env]\nFOO\n[conda]\nname = x\n[sandbox]\npreset = shared\n[net:a]\ngit = refuse\nretrieve-only = 0\nhosts =\n[net:b]\ngit = allow\nmode = none\n"
    assert place.notes(quiet) == []


# --- N2: a line by itself ---

def test_each_sections_mode_is_said_with_its_roles(place):
    """And its section."""
    a, b = "[net:a]\nmode = open\n", "[net:b]\nmode = strict\n"
    said = Note(INFO, OURS + "[net:a] mode = open: the egress allowlist is off, for the roles a")
    assert place.notes(a + b) == place.notes(b + a) == place.notes(a + "[net]\nmode = none\n") == [said]
    assert place.texts("[net]\nmode = open\n" + a) == ["[net] mode = open: the egress allowlist is off, for every role", said.text.removeprefix(OURS)]
    assert place.texts("[gpu:a]\nmode = x\n[gpu]\nmode = on\n") == ["[gpu:a] mode 'x' unknown (on|off); ignoring"]


@pytest.mark.parametrize("section, key, bad", [("net", "mode", "open"), ("net", "mode", "zz"), ("net", "git", "zz"), ("net", "retrieve-only", "zz"), ("seccomp", "mode", "off"), ("gpu", "mode", "zz"), ("briefing", "mode", "zz")])
def test_a_line_that_its_own_section_replaces_has_no_note(place, section, key, bad):
    good = {"mode": "on", "git": "allow", "retrieve-only": "off"}[key] if section != "net" or key != "mode" else "proxy"
    assert place.notes("[%s]\n%s = %s\n%s = %s\n" % (section, key, bad, key, good)) == []
    assert len(place.notes("[%s]\n%s = %s\n%s = %s\n" % (section, key, good, key, bad))) == 1


def test_an_unknown_word_leaves_the_note_of_the_line_that_holds(place):
    unknown = "[net] mode 'zz' unknown (proxy|strict|open|none); ignoring"
    opened = "[net] mode = open: the egress allowlist is off, for every role"
    assert place.texts("[net]\nmode = open\nmode = zz\n") == [opened, unknown]
    assert place.texts("[net]\nmode = zz\nmode = open\n") == [opened]
    assert place.texts("[net]\nmode = open\n[net:a]\nmode = zz\n") == [opened, unknown.replace("[net]", "[net:a]")]
    # two of them: the last alone, as for lines that are read; a line that is not read for another reason is always said
    assert place.texts("[net]\nmode = yy\nmode = zz\n") == [unknown]
    assert len(place.texts("[briefing:a]\nmode = on\nmode = zz\n[net]\nmode\nmode = none\n")) == 3


def test_a_base_and_a_name_of_condas_that_are_none(place):
    assert place.texts("[conda]\nbase = x\nname = a/b\n[conda:a]\nname = ..\nbase = host\nname = x\n") == [
        "[conda] base 'x' unknown (host|sandbox); ignoring", "[conda] name 'a/b' is not the name of an environment (one by its path: prefix = PATH); ignoring",
        "[conda:a] name '..' is not the name of an environment (one by its path: prefix = PATH); ignoring"]


def test_a_base_that_is_none_is_said_though_a_later_line_replaces_it(place):
    assert place.texts("[conda]\nbase = x\nbase = host\n") == ["[conda] base 'x' unknown (host|sandbox); ignoring"]


def test_every_line_of_hosts_is_said(place):
    """The replaced one too; its whole value is the word, as a launch takes it."""
    got = place.notes("[net]\nhosts = public\nhosts = allowlist\n[net:a]\nhosts = public\nhosts = public x\nhosts =\n")
    assert [(n.kind, n.text.removeprefix(OURS).split(";")[0]) for n in got] == [
        (INFO, "[net] hosts = public: every public host is reachable, for every role"), (INFO, "[net:a] hosts = public: every public host is reachable, for the roles a"),
        (WARNING, "[net:a] hosts 'public x' unknown (allowlist|public)")]


@pytest.mark.parametrize("v, where", [("02222", "the host's 127.0.0.1:2222"), ("127.0.0.1:2222", "the host's 127.0.0.1:2222"),
                                      ("0.0.0.0:2222", "0.0.0.0:2222 -- every address of this host, reachable from the network (the host's firewall is yours)"),
                                      ("10.0.0.1:2222", "10.0.0.1:2222 -- that address of this host, reachable from wherever it is (the host's firewall is yours)")])
def test_where_a_port_is_published(place, v, where):
    assert place.notes("[net:a]\nagent-port = %s\n" % v) == [Note(INFO, OURS + "[net:a] agent-port = %s: (strict) published, for the roles a, at %s" % (v, where))]


@pytest.mark.parametrize("v", ["80", "x", "h:2222", "", "0.0.0.0:none"])
def test_a_port_that_is_none_is_refused_once(place, v):
    """And it does not stop an approval (A10)."""
    n, = place.notes("[net]\nagent-port = %s\n" % v)
    assert n.kind == REFUSED and not n.stops and n.text.startswith(OURS + "[net] agent-port = %s: not a port (" % v) and n.text.endswith("a launch refuses it")


def test_no_filter_is_said(place):
    assert place.texts("[seccomp]\nmode = 0\n") == ["seccomp mode 'off': the default-deny syscall filter is off for this project"]


@pytest.mark.parametrize("nodes, missing", [
    ("/dev/nvidia0", "/dev/nvidiactl /dev/nvidia-uvm"), ("/dev/nvidia[0-3] /dev/nvidiactl", "/dev/nvidia-uvm"), ("/dev/nvidia7 /dev/nvidia-uvm", "/dev/nvidiactl"),
    ("/dev/nvidia? /dev/nvidiactl /dev/nvidia-uvm*", ""), ("/dev/nvidia*", ""), ("/dev/nvidiactl", ""), ("/dev/dri", ""), ("", "")])
def test_what_cuda_needs(place, nodes, missing):
    got = place.texts("[gpu:a]\ndevices = %s\n" % nodes)
    assert ("; " not in got[0]) and [re.search("without (.*): CUDA", t)[1] for t in got[1:]] == ([missing] if missing else [])


def test_a_profiles_own_host_that_a_line_would_deny(place, tmp_path):
    (tmp_path / "prof").mkdir()
    (tmp_path / "prof/agent-sandbox").write_text("[allow]\none.x.org\n.y.org\ntwo.x.org\n")
    contracts = {"prof": place.contract("prof", str(tmp_path / "prof"))}
    says = "[deny:a] %s: refused for the roles a, whatever the allowlist and hosts = public"
    for host, own in ("one.x.org", "host one.x.org"), (".X.org", "hosts one.x.org, two.x.org"), ("z.y.org", "host .y.org"), ("y.org", "host .y.org"), (".org", "hosts one.x.org, .y.org, two.x.org"):
        assert place.texts("[deny:a]\n%s\n" % host, contracts=contracts) == [says % host + "; not under the profile prof, whose own %s it would take: a launch there leaves it out" % own]
    for host in "x.org", ".one.x.or", "ne.x.org", "a.one.x.org":
        assert place.texts("[deny:a]\n%s\n" % host, contracts=contracts) == [says % host]


def test_who_sets_a_variable(place):
    got = place.notes("[env:a]\nA=b=c\n")
    assert got == [Note(INFO, OURS + "[env:a] A = b=c: sets A inside, for the roles a, under the profile sshd; ignored under claude, where a project's file only forwards")]
    n, = place.notes("[env:a]\nA = b\n", contracts={"claude": place.contracts["claude"]})
    assert n.kind == WARNING and n.text.startswith(OURS + "[env] A = ...: a project's file only forwards")
    c, s = place.contracts["claude"], place.contracts["sshd"]
    assert place.texts("[env]\nA = b\n", contracts={"s": s}) == ["[env] A = b: sets A inside, for every role, under the profile s"]
    assert place.texts("[env]\nA = b\n", contracts={"s": s, "t": s, "c": c, "d": c})[0].endswith("under the profile s, t; ignored under c, d, where a project's file only forwards")


# --- N3: [agent] ---

@pytest.mark.parametrize("key, bad, says", [
    ("effort", "High", "not an effort level -- one of low medium high xhigh max; a launch refuses it"), ("auto-compact", "yes", "not a value -- one of on off idle-off; a launch refuses it"),
    ("context-plan", "0%", "not a value -- a percent of the stop, 1% to 100%; a launch refuses it"), ("context-rescue", "0", "not a value -- tokens left before the stop, a number; a launch refuses it")])
def test_a_level_that_is_none_stops_an_approval(place, key, bad, says):
    assert place.notes("[agent:a]\n%s = %s\n" % (key, bad)) == [Note(REFUSED, OURS + "[agent:a] %s = %s: %s" % (key, bad, says), stops=True)]
    n, = place.notes("[agent:a]\n%s = -\n" % key)
    assert n.kind == INFO and not n.stops


@pytest.mark.parametrize("args, flag", [
    ("--permission-mode bypassPermissions", "--permission-mode bypassPermissions"), ("-p --permission-mode=bypassPermissions", "--permission-mode bypassPermissions"),
    ("--dangerously-skip-permissions --permission-mode bypassPermissions", "--dangerously-skip-permissions"), ("--permission-mode plan bypassPermissions", None),
    ("--dangerously-skip-permissionsx", None), ("--permission-mode", None), ("x--dangerously-skip-permissions", None)])
def test_an_agent_with_no_prompts_of_its_own(place, args, flag):
    got = place.texts("[agent:a]\ncommand = /o/claude %s\n" % args)
    assert got[0] == "[agent:a] command = /o/claude %s: the agent of the roles a is /o/claude (the profile claude, installed here), always given the native arguments: %s" % (args, args)
    assert got[1:] == ([] if flag is None else ["[agent:a] command: %s turns off the agent's own permission prompts, for the roles a: inside the sandbox it does whatever the sandbox's policy allows without asking you" % flag])


@pytest.mark.parametrize("text, takes", [
    ("[agent:a-1]\neffort = low\n[agent:a-*]\neffort = max\n", "[agent:a-*] effort = max"),
    ("[agent:a-1]\neffort = low\n[agent:a-*]\neffort = max\n[agent:?-1]\neffort = high\n", "[agent:?-1] effort = high"),
    ("[agent:a-1]\neffort = low\n[agent:a-*]\naccount = x\n", None),  # another key
    ("[agent:a-*]\neffort = max\n[agent:a-1]\neffort = low\n", None),  # the glob's is before it
    ("[agent:a-1]\neffort = low\n[agent]\neffort = max\n[agent:b-*]\neffort = max\n", None),
    ("[agent:a-1]\neffort = low\n[agent:a-*]\neffort = max\n[agent:a-1]\neffort = high\n", None),
    ("[agent:a\\-1]\neffort = low\n", None),  # a glob that is no name
    ("[agent:a-?]\neffort = low\n[agent:a-*]\neffort = max\n", None)])
def test_a_later_glob_that_takes_a_role_from_its_name(place, text, takes):
    got = [n for n in place.notes(text) if n.kind == WARNING]
    assert [n.text for n in got] == ([] if takes is None else [
        OURS + "[agent:a-1] effort = low: role a-1 takes the later %s instead (among suffixed sections the later line wins); put [agent:a-1] after it to keep its own" % takes])


def test_whose_login_and_where_a_role_may_go(place):
    got = place.texts("[agent]\naccount = w\naccounts = - w\n")
    assert "its directory ~/.local/state/agent-sandbox/AGENT/accounts/w/ is" in got[0] and "may be moved to the base, 'w' by a restart marker" in got[1]
    assert "its directory /s/AGENT/accounts/w/ is" in place.texts("[agent]\naccount = w\n", state="/s")[0]


# --- N4: several lines together ---

@pytest.mark.parametrize("lines, says", [
    ("watch = w\nprompt = p", ["for the roles a: `asb"]), ("watch = w", ["for the roles a: watch only"]), ("prompt = p", ["has no 'watch"]), ("watch = /w", ["watch '/w' is not"]),
    ("watch = /w\nprompt = ../p", ["watch '/w' is not", "prompt '../p' is not"]), ("prompt = ~/p", ["has no 'watch", "prompt '~/p' is not"]), ("watch = w\nprompt = /p", ["prompt '/p' is not"]),
    ("watch = /w\nprompt = p", ["watch '/w' is not"]), ("watch = /w\nwatch = w\nprompt = p", ["for the roles a: `asb"]), ("watch =", ["has no 'watch"])])
def test_a_roles_serving(place, lines, says):
    got = place.notes("[serve:a]\n%s\n" % lines)
    assert [n.text.startswith((OURS + "[serve:a] " + s, OURS + "[serve:a], " + s)) for n, s in zip(got, says, strict=True)] == [True] * len(says)
    assert all((n.kind == INFO) == ("widens nothing" in n.text) and not n.stops for n in got)


def test_a_remote_and_whether_it_is_reached(place):
    text = "[remote:r]\nhost = me@h:22\nport = 2222\n"
    got = place.notes(text, invoked="sb")
    assert [n.text for n in got][2:] == [OURS + "[remote:r]: no [ssh] line names r, so no role reaches it yet", OURS + "[remote:r]: a sandboxed login on me@h:22 as the ssh user, set up by sb --setup-remote r"]
    reached = place.texts(text + "[ssh:a]\nr\n")
    assert not any("no [ssh] line" in t for t in reached) and reached[-1].endswith("; r is the remote r of this file, [remote:r]")
    bad = place.notes("[remote:r]\nport = 2222\naccount = x\n")
    assert bad[-1] == Note(REFUSED, OURS + "[remote:r]: unusable as written, for the reasons above; asb --setup-remote r refuses it")
    assert "as x, set up" in place.texts(text + "account = x\n")[-1]


def test_a_remote_written_twice_stops_an_approval(place):
    n, = place.notes("[remote:r]\nhost = h\n[remote:r]\nzz\n")
    assert n == Note(REFUSED, OURS + "[remote:r] is written more than once: the file is unusable, and cannot be approved, until one is renamed or removed", stops=True)


# --- N5: [connect] ---

def connect(place, line, **facts):
    return [(n.kind, n.text.removeprefix("connect: ")) for n in place.notes("[connect]\n%s\n" % line, **facts)]


@pytest.mark.parametrize("line, first", [
    ("~/.claude = own", "refusing '~/.claude': '%H/.claude' is the agent's state directory '%H/.claude'"), ("{base}/ = own", "refusing '{base}/': '%H/.claude' is the agent's state directory '%H/.claude'"),
    ("~/lc/ = own", "refusing '~/lc/': '%H/.claude' is the agent's state directory '%H/.claude'"),
    ("~/.claude/.credentials.json = own", "refusing '~/.claude/.credentials.json': '%H/.claude/.credentials.json' is the agent's login ('.credentials.json' in its state directory)"),
    ("x/ = copy outside:~/lc", "refusing 'outside:~/lc': '%H/.claude' is the agent's state directory '%H/.claude'"), ("gh = copy outside:{base}", "refusing 'outside:{base}': '%H/.claude' is the agent's state directory '%H/.claude'")])
def test_the_agents_state_is_no_path_of_a_projects(place, line, first):
    (kind, text), = connect(place, line)
    assert kind == REFUSED and text.startswith(place.filled("'%s': %s" % (line, first))) and text.endswith("(profile claude); a launch refuses the line.")
    assert connect(place, line, chosen="claude")[0] == (kind, text) and ("{base}" in line or all(k != REFUSED for k, _ in connect(place, line, chosen="sshd")))


def test_a_path_and_the_channels(place):
    within, = connect(place, "~/.claude/skills/x/ = own")
    assert within == (INFO, place.filled("'~/.claude/skills/x/' overlaps the claude profile's channel 'skills' ('%H/.claude/skills'); the path declaration wins there, whatever the channel's mode."))
    # the innermost, whose path has the project's name in claude's state
    (_, inner), = connect(place, "~/.claude/projects/%S/memory/x/ = own")
    assert "channel 'memory' ('" + place.filled("%H/.claude/projects/%S/memory") + "')" in inner
    over, holds = connect(place, "~/.claude/projects/%S/ = own")
    assert "channel 'transcripts'" in over[1] and place.filled("contains the channels 'memory' (%H/.claude/projects/%S/memory); bound") in holds[1]


@pytest.mark.parametrize("name", ["a/b", ""])
def test_a_channel_whose_name_the_profile_does_not_give_is_not_looked_at(place, name):
    assert not any("'transcripts'" in t for _, t in connect(place, "~/.claude/projects/ = own", module=lambda c: module.Module(c.name, c.directory, {"slug": lambda path: name})))


def test_a_channel_named_by_another_projects_path(place, tmp_path):
    (tmp_path / "prof").mkdir()
    (tmp_path / "prof/agent-sandbox").write_text("[channel:one]\n/s/{slug:~/ld}/x\n/s/{slug}-{slug:/none}\n")
    (tmp_path / "prof/profile.py").write_text("def slug(directory):\n    return directory.replace('/', '-')\n")
    (_, got), = connect(place, "/s/ = own", contracts={"prof": place.contract("prof", str(tmp_path / "prof"))})
    assert "contains the channels 'one' (/s/%s-d/x), 'one' (/s/%s--none); " % (str(place.home).replace("/", "-"), str(place.proj).replace("/", "-")) in got


@pytest.mark.parametrize("line, says", [
    ("skills = copy sandbox:@b", "'skills = copy sandbox:@b': what that role's agent wrote into its skills becomes"), ("sk ills = copy run-scoped sandbox:@b", "'skills = copy sandbox:@b': what that role's agent wrote into its skills becomes"),
    ("memory = copy sandbox:@b", None), ("skills = own", None), ("gh = copy outside:/x", None)])
def test_another_sandbox_that_writes_this_ones_instructions(place, line, says):
    got = connect(place, line)
    assert [t.startswith(says or "") for _, t in got] == [True] * (says is not None)


def test_the_same_by_a_path(place):
    for key in "~/.claude/skills/", "{base}/skills/":
        got = connect(place, key + " = copy sandbox:@b")
        assert [t for _, t in got] == [place.filled("'%s' overlaps the claude profile's channel 'skills' ('%%H/.claude/skills'); the path declaration wins there, whatever the channel's mode." % key),
                                       "'%s = copy sandbox:@b': what that role's agent wrote there becomes what this sandbox reads as yours." % key]
    for key in "~/.claude/projects/%S/memory/", "{base}/projects/{slug}/memory/":
        assert len(connect(place, key + " = copy sandbox:@b")) == 1


@pytest.mark.parametrize("name", ["instructions", "settings", "skills", "agents", "workflows", "plugins"])
def test_the_channels_of_instructions(place, name):
    assert name in [c.name for c in place.contracts["claude"].channels if c.paths] and len(connect(place, name + " = copy sandbox:@b")) == 1


def test_a_path_under_the_home_and_what_it_follows(place):
    assert connect(place, "~/d/ = own") == [(INFO, place.filled("'~/d/' is under your home directory, which is empty inside the sandbox: this is sandbox-only storage at '%H/d', and your real one stays hidden."))]
    assert connect(place, "~/d/ = read-only")[0][1].endswith(place.filled("this puts your real '%H/d' there, at read-only."))
    assert connect(place, "~/d/ = read-only sandbox:@b")[0][1].endswith("this puts what sandbox:@b has of it there, at read-only.")
    home, follows = connect(place, "~/n/ = read-only outside:~/d/../k")
    assert home[1].endswith(place.filled("this puts your real '%H/k' there, at read-only."))
    assert follows[1] == place.filled("'~/n/' follows '%H/k' outside, not the path of the same name; under --preset native it is not bound at all.")
    assert connect(place, "sub/ = own") == connect(place, "/etc/ = own") == []


def test_a_project_under_the_home_is_no_home(place):
    inside = place.home / "p"
    inside.mkdir()
    facts = Facts(str(inside), str(place.home), "/s", "/r", place.contracts, module.module)
    assert notes(policy.read("[connect]\nx/ = own\n~/p/y/ = own\n"), facts) == []
    assert len(notes(policy.read("[connect]\n~/py/ = own\n"), facts)) == 1


@pytest.mark.parametrize("line, says", [
    ("pf = own", "'pf/' is a file"), ("./pf = own", ". It is bound over, so it cannot be deleted or renamed from inside the sandbox."), ("./pf/ = own", None), ("pl/ = own", None),
    ("./pl/f = own", " reached through a symbolic link. The file it leads to is bound over, so that file cannot be deleted or renamed from inside the sandbox; a link on its way, in a directory the role can write, can be."),
    ("./n = copy outside:~/lf", ". It is bound over, so it cannot be deleted or renamed from inside the sandbox."),
    ("./pf = copy-on-write", ". It is bound over, so it cannot be deleted or renamed from inside the sandbox. And copy-on-write on a file is copy: overlayfs cannot stack on a single file.")])
def test_a_file(place, line, says):
    got = [t for _, t in connect(place, line) if " is a file" in t]
    assert got == ([] if says is None or line.startswith("pf") else ["'%s' is a file%s" % (line.split(" ")[0], says)])


def test_a_home_that_is_a_link_is_no_way_that_a_role_can_change(place, tmp_path):
    (tmp_path / "h").symlink_to(place.home)
    facts = Facts(str(place.proj), str(tmp_path / "h"), "/s", "/r", place.contracts, module.module)
    got = [n.text for n in notes(policy.read("[connect]\n~/f = own\n~/lf = own\n"), facts) if " is a file" in n.text]
    assert ["symbolic link" in t for t in got] == [False, True]


# --- N6: what a profile's module says ---

def test_what_a_profile_says_of_its_section(place):
    got = place.notes("[sshd]\nhome = x\nzz = 1\nauthorized-keys = %P/k\n")
    assert [(n.kind, n.text[len(OURS):].split(":")[0]) for n in got] == [
        (REFUSED, "[sshd] home = x"), (INFO, place.filled("[sshd] authorized-keys = %P/k")), (WARNING, place.filled("[sshd] authorized-keys = %P/k is inside the project directory, which every session can write")),
        (WARNING, "[sshd] key 'zz' is not one this profile reads; ignoring")]
    assert not any(n.stops for n in got)


def test_a_profile_is_asked_once_with_the_project_the_home_and_every_line(place):
    asked = []

    def reviewed(*args):
        asked.append(args)
        return [(INFO, "one"), (REFUSED, "two\tx"), (WARNING, "three")]
    got = place.notes("[sshd]\nhome = a=b\n[allow]\n[sshd]\nhome =\n", module=lambda c: module.Module(c.name, c.directory, {"reviewed": reviewed}))
    assert asked == [(str(place.proj), str(place.home), (("home", "a=b"), ("home", "")))]
    assert got == [Note(INFO, OURS + "one"), Note(REFUSED, OURS + "two\tx"), Note(WARNING, OURS + "three")]
    assert place.notes("[sshd]\nhome = x\n", module=lambda c: module.Module(c.name, c.directory, {})) == []


def test_a_profile_whose_module_does_not_load_is_said_where_the_file_has_a_line_for_it(place, tmp_path):
    """A launch under it is refused, and under another is not: the review goes on."""
    for name in "prof", "other":
        (tmp_path / name).mkdir()
        (tmp_path / name / "agent-sandbox").write_text("[agent]\nproject-keys = k\n[channel:one]\n{base}/{slug}/\n".replace("{base}", "/s"))
    (tmp_path / "prof/profile.py").write_text("import nosuch\n")
    (tmp_path / "other/profile.py").write_text("def slug(directory):\n    return 'x'\n")
    place.contracts = {n: place.contract(n, str(tmp_path / n)) for n in ("prof", "other")}
    why = "profile 'prof': %s/prof/profile.py could not be loaded: ModuleNotFoundError: No module named 'nosuch'" % tmp_path
    assert place.notes("[prof]\nk = v\n") == [Note(REFUSED, OURS + "[prof]: " + why)]
    assert [n.kind for n in place.notes("[allow]\na.example\n")] == [INFO]
    line = "[connect]\n/d/{slug}/ = own\n"
    assert place.notes(line) == []
    assert place.notes(line, chosen="prof") == [Note(REFUSED, "connect: '/d/{slug}/ = own': %s (profile prof); a launch refuses the line." % why)]


# --- N5: a line of [connect], or a preset, that a launch refuses ---

@pytest.mark.parametrize("line", ["skills = bogus", "skills = own own", "~/d/ = bogus", "~/ = own", "/ = read-only", "~x/ = own", "sub/ = own outside:", "skills = own sandbox:@b", "~/.ssh/ = read-only", "project = own", "x/ = copy {slug:x}", "~/d = copy outside:rel"])
def test_a_line_that_a_launch_refuses_has_the_launchs_words_and_no_other_note(place, line):
    """Whichever profile the line chose; and with none chosen, as each says it."""
    c = place.contracts["claude"]
    of = Of(c, Guard(str(place.home), str(place.home / ".local/state/agent-sandbox"), str(place.home / ".local/share/agent-sandbox/conda"), c.base.path, c.accounts.files), str(place.proj), "", lambda path: "x")
    with pytest.raises(Bad) as why:
        declared(line, of)
    assert connect(place, line, chosen="claude") == [(REFUSED, "'%s': %s (profile claude); a launch refuses the line." % (line, str(why.value).removesuffix(".")))]
    assert {k for k, _ in connect(place, line)} == {REFUSED}


def test_what_one_profile_lacks_is_said_where_every_profile_lacks_it(place):
    assert connect(place, "gh = own") == connect(place, "gh = own", chosen="claude") == [] and connect(place, "{base}/skills/ = own") == connect(place, "{base}/skills/ = own", chosen="claude") != []
    for line, words in ("gh = own", "profile 'sshd' has no channel 'gh'. It carries: none"), ("{base}/x = own", "'{base}/x': {base} needs a profile with an [agent] base; profile 'sshd' has none"):
        assert connect(place, line, chosen="sshd") == [(REFUSED, "'%s': %s (profile sshd); a launch refuses the line." % (line, words))]
    assert [t.partition("': ")[2][:42] for _, t in connect(place, "nosuch = own")] == ["profile 'claude' has no channel 'nosuch'. ", "profile 'sshd' has no channel 'nosuch'. It"]


def test_a_role_that_reads_its_own_store(place):
    """The section's role is the one that is meant, where it names one."""
    at = lambda head: [n.kind for n in place.notes("[%s]\nskills = copy sandbox:@b\n" % head)]  # noqa: E731
    assert (at("connect:b"), at("connect:a"), at("connect"), at("connect:b*")) == ([REFUSED], [INFO], [INFO], [INFO])


def test_a_preset_that_no_file_may_name(place):
    assert place.notes("[sandbox]\npreset = isolated\n[sandbox:a]\npreset =\n") == []
    for word, says in ("bad", "unknown preset 'bad' (isolated|inherit|shared|native|none)"), ("native", "'native' turns this sandbox's state isolation off entirely"), ("none", "'none' runs the agent with no sandbox at all"):
        (n,) = place.notes("[sandbox:a]\npreset = %s\n" % word)
        assert n.kind == REFUSED and not n.stops and n.text.startswith(OURS + "[sandbox:a] preset = %s: %s" % (word, says)) and n.text.endswith("; a launch refuses it")
        assert place.notes("[sandbox]\npreset = %s\npreset = shared\n" % word) == []


# --- N7: what stops an approval is S3's fourth, and nothing else ---

def test_a_line_that_a_launch_refuses_does_not_stop_an_approval(place):
    got = place.notes("[net]\nagent-port = x\n[briefing]\nstart = /x\n[serve:a]\nprompt = p\n[remote:r]\n[connect]\n~/.claude = own\n[sshd]\nhome = x\n")
    assert sum(n.kind == REFUSED for n in got) == 6 and not any(n.stops for n in got)


@pytest.fixture
def two(place):
    """With a profile more, the first by its name: of another base, and with two paths in a channel that has one in claude's."""
    text = "[agent]\ncommand = aaa\nbase = ~/.aaa\n[channel:agents]\ndir {base}/agents\ndir {base}/more\n"
    place.contracts = {"aaa": contract.read("aaa", os.path.join(ROOT, "profiles", "sshd"), text, "", str(place.home), place.env), **place.contracts}
    return place


def test_a_key_with_the_base_has_the_notes_of_its_place_under_each_profile(two):
    said = two.texts("[connect:x]\n{base}/CLAUDE.md = read-only sandbox:@b\n")
    assert "connect: '{base}/CLAUDE.md = read-only sandbox:@b': what that role's agent wrote there becomes what this sandbox reads as yours." in said
    assert sum("overlaps the claude profile's channel 'instructions'" in x for x in said) == 1 and len(set(said)) == len(said)


def test_a_line_that_one_profile_refuses_has_the_notes_of_what_it_does_to_anothers_channel(two):
    said = two.texts("[connect:x]\n~/.claude/skills/ = read-only outside:~/.aaa\n")
    assert "(profile aaa); a launch refuses the line." in said[0] and any("overlaps the claude profile's channel 'skills'" in x for x in said) and any("follows '%s/.aaa' outside" % two.home in x for x in said)
    assert [x.endswith("(profile claude); a launch refuses the line.") for x in two.texts("[connect:x]\n~/.claude = read-only\n")] == [True]
