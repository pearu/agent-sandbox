"""The sections of --check that the package makes (agent_sandbox/launch/check.py, #504, Stage 5a). E: the source trees of the active conda environment that a role cannot read; U: what is in the agent's
state directory and the profile has no word for; N: a name that was read on the host is shown, and never sent, over every odd name there is a table of; P: the policy, each of its sentences by hand; R: its rows; L: the lines that change nothing; X: what crosses between sessions; B: what a launch binds."""

import dataclasses
import hashlib
import importlib.util
import itertools
import os
import pathlib
import random
import re
import shlex
import shutil
import sys
import types

import pytest

from agent_sandbox.core import Refused, agent, contract, policy
from agent_sandbox.core.agent import LINE, Named
from agent_sandbox.core.connect import Of, Store, declared
from agent_sandbox.core.external import profile
from agent_sandbox.core.external.profile import Facts
from agent_sandbox.core.protected import Guard
from agent_sandbox.launch import briefing, check, world
from agent_sandbox.launch.base import Account as OfBase
from agent_sandbox.launch.environment import TOOLS
from agent_sandbox.launch.plan import Conda as Nothing, What
from agent_sandbox.launch.given import Briefed, Channels, Given, Outside
from agent_sandbox.launch.reach import Ports, Word
from agent_sandbox.launch.session import Asked, lets, lists
from agent_sandbox.launch.told import MISSING, NO_PATH, Kept, Start, Told
from agent_sandbox.launch.who import Account, Who
from conftest import ROOT
from odd_names import NAMES, prints
from plan_harness import World
from reach_harness import Place

PROFILE = """[agent]
base = ~/.agent
account-paths = login.json
hide = junk deep/er
visible = cache
[channel:one]
{base}/one/
{base}/p/{slug}/mem/
[channel:two]
{base}/two.json
"""


class Host:
    def __init__(self, top):
        self.top, self.home, self.project, self.env = top, top / "home", top / "proj", top / "env"
        self.site = self.env / "lib/python3.12/site-packages"
        for d in (self.home / ".agent", self.project, self.site, self.env / "conda-meta"):
            d.mkdir(parents=True)
        self.contract = contract.read("prof", "/prof", PROFILE, "", str(self.home), {})

    def of(self, role="a"):
        c = self.contract
        return Of(c, Guard(str(self.home), str(self.home / ".local/state/agent-sandbox"), str(self.home / ".local/share/agent-sandbox/conda"), c.base.path, c.accounts.files), str(self.project), role, lambda path: "slug")

    def imports(self, *paths):
        """The environment imports from each of PATHS under the top, which is there."""
        for i, p in enumerate(paths):
            os.makedirs(os.path.join(self.top, p), exist_ok=True)
            url = "".join("%%%02x" % b for b in os.fsencode(os.path.join(self.top, p)))
            (self.site / ("d%d-1.dist-info" % i)).mkdir()
            (self.site / ("d%d-1.dist-info" % i) / "direct_url.json").write_text('{"url": "file://%s", "dir_info": {"editable": true}}' % url)
        return self

    def unread(self, file=None, role="a", prefix=None, **each):
        """The rows for ROLE under FILE, by what EACH place, a name under the top, is given."""
        p = None if file is None else policy.read(file, ("prof",))
        text = check.unread(str(self.env) if prefix is None else prefix, p, self.of(role), {str(self.top / k): g for k, g in each.items()}, "asb")
        return self.rows(text, "The conda env %s imports from source trees this role cannot read (editable installs):" % self.env)

    def unclassified(self, file=None, role="a"):
        text = check.unclassified(None if file is None else policy.read(file, ("prof",)), self.of(role))
        return self.rows(text, "Unclassified in ~/.agent  (no channel, hide or visible line: the native path, read-write, and every project's)")

    def rows(self, text, head):
        if not text:
            return []
        first, second, *rows, last = text.split("\n")
        assert (first, second, last) == ("", head, "") and all(r.startswith("  ") for r in rows) and rows
        return [r[2:].replace(str(self.top), "%T") for r in rows]


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    return Host(tmp_path)


# ---- E, the environment's source trees ----

def row(path, section="[connect]"):
    return "%s -- its imports fail inside; to declare it: asb --apply '%s' '%s/ = read-only'" % (path, section, path)


def test_e1_each_source_with_the_line_that_declares_it(host):
    host.imports("s/a", "home/b c")
    assert host.unread() == [row("~/b c"), row("%T/s/a")]


def test_e2_the_line_is_for_the_role_where_the_file_has_sections_for_roles(host):
    host.imports("s/a")
    for file, role, section in (("[connect:b]\n~/d = own\n", "a", "[connect:a]"), ("[connect:*]\n", "a", "[connect:a]"), ("[connect:b]\n", "default", "[connect]"), ("[connect]\n~/d = own\n", "a", "[connect]"), ("[remote:x]\nhost = h\n", "a", "[connect]")):
        assert host.unread(file, role) == [row("%T/s/a", section)], file


def test_e3_a_source_that_the_role_reads_is_none(host):
    host.imports("proj", "proj/in", "projects", "s/a/deep", "t")
    g = Given
    assert host.unread() == [row("%T/projects"), row("%T/s/a/deep"), row("%T/t")]
    assert host.unread(s=g("read-only"), t=g("copy-on-write")) == [row("%T/projects")]
    assert host.unread(s=g("own"), t=g("copy", Outside("/other"))) == [row("%T/projects"), row("%T/s/a/deep"), row("%T/t")]  # empty there, and another's files


def test_e4_with_no_environment_there_is_nothing_to_say(host):
    host.imports("s/a")
    assert host.unread(prefix="") == host.unread(prefix=str(host.top / "gone")) == []
    (host.env / "conda-meta").rmdir()
    assert host.unread() == []


def test_e5_a_path_that_no_line_can_say_is_said_without_one(host):
    host.imports("s/a = read-write #x", "s/b\nc", "home/.ssh/x", "s/\u202e")
    no = " -- its imports fail inside; its path cannot be written as a line of [connect]"
    assert host.unread() == ["~/.ssh/x" + no, "%T/s/a = read-write #x" + no, "%T/s/b^Jc" + no, "%T/s/M-bM-^@M-. -- its imports fail inside; its name does not print here, and so no line to declare it is shown"]


# ---- U, the agent's state directory ----

def put(host, *names):
    for n in names:
        p = host.home / ".agent" / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.mkdir() if n.endswith("/") else p.write_text("")


def test_u1_what_a_line_of_the_profiles_names_is_not_listed_and_all_else_is(host):
    put(host, "one/x", "two.json", "junk/", "cache/x", "login.json", "new.json", "dir/", ".dot", "Upper")
    (host.home / ".agent/link").symlink_to("dir")
    assert host.unclassified() == ["Upper", "dir/", "link", "new.json", ".dot"]


def test_u2_of_an_entry_that_is_named_in_part_what_is_named(host):
    put(host, "p/slug/mem/x", "p/other", "deep/x")
    assert host.unclassified() == ["deep/ -- only er is classified", "p/ -- only slug/mem is classified"]


def test_u3_the_projects_file_may_name_more(host):
    put(host, "x", "y/", "z/in/a")
    assert host.unclassified("[prof]\nhide = x y/\n[prof]\nhide = z/in\n") == ["z/ -- only in is classified"]
    assert host.unclassified("[prof]\nother = x\n") == ["x", "y/", "z/"]


def test_u4_with_no_such_directory_or_nothing_in_it_there_is_nothing_to_say(host):
    assert host.unclassified() == []
    (host.home / ".agent").rmdir()
    assert host.unclassified() == []


# ---- N, a name is shown ----

FILES = [n.replace("%T", "") for n in NAMES]


@pytest.mark.parametrize("locale", ["C.UTF-8", "C"])
def test_n_no_name_reaches_the_terminal_as_it_is(host, monkeypatch, locale):
    """Each entry has one line, and no line has a character that does not print."""
    monkeypatch.setenv("LC_ALL", locale)
    host.imports(*("s%d/%s" % (i, n) for i, n in enumerate(FILES)))
    for i, n in enumerate(FILES):
        (host.home / ".agent" / ("%d%s" % (i, n))).write_text("")
    for rows in host.unread(), host.unclassified():
        assert len(rows) == len(FILES) and all(prints(r) and (r.isascii() or locale != "C") for r in rows)


def test_n_the_head_of_a_section_shows_its_name_too(host):
    """The environment's own path, and the state directory's."""
    env = host.top / "e\x1b[2K\nz"
    host.imports("s/a").env.rename(env)
    (host.home / ".agent/x").write_text("")
    host.contract = contract.read("prof", "/prof", PROFILE.replace("~/.agent", "~/a\u202e"), "", str(host.home), {})
    (host.home / ".agent").rename(host.home / "a\u202e")
    heads = [text.split("\n")[1] for text in (check.unread(str(env), None, host.of(), {}, "asb"), check.unclassified(None, host.of()))]
    assert heads[0].startswith("The conda env %s/e^[[2K^Jz imports from " % host.top) and heads[1].startswith("Unclassified in ~/aM-bM-^@M-.  (")


def test_n_a_line_to_type_gives_the_source_and_nothing_else(host):
    """As a shell takes the words, and asb's reader the line. An ordinary name is shown as it is."""
    host.imports(*("s%d/%s" % (i, n) for i, n in enumerate(FILES)))
    paths = {"s%d/%s" % (i, n) for i, n in enumerate(FILES)}
    typed = 0
    for r in host.unread():
        name, said = re.fullmatch(r"(.*?) -- its imports fail inside; (.*)", r.replace("%T", str(host.top))).groups()
        if not said.startswith("to declare it: "):
            continue
        typed += 1
        verb, section, line = shlex.split(said.removeprefix("to declare it: asb "))
        d = declared(line, host.of())
        assert (verb, section, d.mode, d.source, d.scope) == ("--apply", "[connect]", "read-only", None, "") and d.key == name and os.path.relpath(d.key, host.top) in paths
    assert 40 < typed < len(FILES) - 40


# ---- P, the policy ----

HOOKS = Facts(("profile_effort_args", "profile_auto_compact_args"), ("a.example", "b.example"))
CHANNELS = Channels(Word("inherit"), Word("auto"), {"project": Given("read-write", written="project")}, None, (), (), "")


@pytest.fixture(scope="module")
def seen(tmp_path_factory):
    """What is seen of a role under FILE: each part of WHO, REACH and GIVEN by its name, else what the file says of it."""
    reached, host = Place(tmp_path_factory.mktemp("reach")), Host(tmp_path_factory.mktemp("host"))

    def one(file=None, *words, role="a", facts=HOOKS, who=None, reach=None, given=None, told=None):
        p = None if file is None else policy.read(file, ("prof",))
        w = Who(host.contract, role="" if role == "default" else role, where="--role", policy=p, levels=agent.levels_of(role, p))
        r = reached.reach(file, *words, role=role)
        return check.Seen(dataclasses.replace(w, **(who or {})), dataclasses.replace(r, **(reach or {})), dataclasses.replace(CHANNELS, **(given or {})), Told(**(told or {})), facts, host.of(role), "asb")
    one.host, one.reached = host, reached
    return one


def parts(s):
    """The policy's lines, without the head, which is one line behind an empty one; and the rows."""
    first, head, *found, last = check.policy(s).split("\n")
    assert first == last == "" and head.startswith("Policy: profile prof, role ") and all(r.startswith("  ") for r in found)
    cut = next(i for i, r in enumerate(found) if r.startswith("  channel or path  "))
    return [r[2:] for r in found[:cut]], found[cut:]


def of(s, *starts):
    """Those that begin with one of STARTS."""
    return [r for r in parts(s)[0] if r.startswith(starts)]


def test_p_the_head(seen):
    head = lambda s: check.policy(s).split("\n")[1]  # noqa: E731
    assert head(seen()) == "Policy: profile prof, role a (--role), preset inherit"
    assert head(seen(role="default", who={"where": ".agent-sandbox [sandbox] role"}, given={"preset": Word("native", "--preset")})) == "Policy: profile prof, role default ([sandbox] role), preset native"


def test_p_the_roles_that_the_file_names(seen):
    """Each once, and none for a file with none."""
    assert of(seen("[net:b]\nmode = none\n[allow:a-*]\nx.example\n[env:b]\nFOO\n"), "roles") == ["roles in this file: a-*, b; see another with: asb --check --role NAME"]
    assert of(seen("[net]\nmode = none\n"), "roles") == of(seen(), "roles") == []


def test_p_the_agent_and_the_lines_of_it_for_the_role(seen):
    file = "[agent]\ncommand = prof -x\neffort = low\n[agent:a]\naccount = w\n[agent:b]\naccount = v\n[net:a]\nmode = none\n"
    s = seen(file, who={"named": Named(("prof", "-x"), "[agent]")})
    assert of(s, "agent:") == ["agent: prof -x -- .agent-sandbox [agent] wins", "agent: [agent] command = prof -x", "agent: [agent] effort = low", "agent: [agent:a] account = w"]
    assert of(seen(who={"named": Named(("prof",), LINE)}), "agent:") == ["agent: prof -- named on the line, over any line below"] and of(seen(), "agent:") == []


def test_p_the_account(seen):
    at, state = str(seen.host.home / "acc"), "~/.local/state/agent-sandbox"
    for a, want in ((Account("w", "--account", at), "account: w -- --account; its directory ~/acc is the state directory; the base's other entries bound one by one, never its login"),
                    (Account("w", "[agent] account", wrong="why"), "account: w -- [agent] account; its directory %s/prof/accounts/w is NOT USABLE (above), so a launch refuses: log it in with asb --agent prof --account w --login" % state),
                    (Account("", "--account"), "account: the base (-, --account)")):
        assert of(seen(who={"account": a}), "account:") == [want]
    assert of(seen(), "account:") == []


@pytest.mark.parametrize("key, name, hook, given", [("effort", "low", "profile_effort_args", "before the agent's arguments"), ("auto-compact", "off", "profile_auto_compact_args", "in the briefing's settings")])
def test_p_a_level(seen, key, name, hook, given):
    file = "[agent:a]\n%s = %%s\n" % key
    at, off = "%s: %s -- .agent-sandbox [agent:a]; " % (key, name), {"briefing": Word("off", "[briefing] mode")}
    assert of(seen(file % name), key) == [at + "given by profile prof (%s) %s" % (hook, given)]
    assert of(seen(file % name, facts=Facts()), key) == [at + "NOT APPLIED: profile prof has no way to give its agent one (%s)" % hook] == of(seen(file % name, facts=Facts(), reach=off), key)
    assert of(seen(file % name, reach=off), key) == [at + ("NOT APPLIED: profile prof gives it in the briefing's settings, and the briefing is off" if key == "auto-compact" else "given by profile prof (%s) %s" % (hook, given))]
    assert of(seen(file % "-"), key) == ["%s: none, the agent's own (-, .agent-sandbox [agent:a])" % key]


def test_p_the_levels_that_no_line_says(seen):
    assert of(seen(), "effort", "auto-compact") == ["auto-compact: off -- the default for a role; given by profile prof (profile_auto_compact_args) in the briefing's settings"] and of(seen(role="default"), "effort", "auto-compact") == []


def test_p_the_gpus(seen):
    assert of(seen("[gpu]\ndevices = /dev/null /dev/nvidia-none\n"), "gpu") == ["gpu: on -- /dev/null", "gpu devices: /dev/null /dev/nvidia-none -- [gpu] devices"]
    assert of(seen("[gpu]\ndevices =\n"), "gpu") == ["gpu: on -- none on this host", "gpu devices: none -- [gpu] devices"]
    assert of(seen("[gpu]\nmode = off\ndevices = /dev/null\n"), "gpu") == ["gpu: off -- no GPU device in the sandbox"] and len(of(seen(), "gpu")) == 1


def test_p_conda(seen):
    home = seen.reached.home
    of_conda = lambda r: r._replace(of=r.of._replace(guard=r.of.guard._replace(home=str(home))))  # noqa: E731
    own = of_conda(seen("[conda]\nbase = sandbox\n", "--check"))
    tool = own.reach.conda.whose.tool
    root = "conda: agent-sandbox's micromamba, root ~/.local/share/agent-sandbox/conda"
    assert of(own, "conda") == [root + " (NOT INSTALLED: a launch with conda refuses; run install.sh) -- [conda] base"]
    os.makedirs(tool)
    for mode, there in ((0o644, " (NOT INSTALLED: a launch with conda refuses; run install.sh)"), (0o755, "")):
        with open(tool + "/micromamba", "w") as fh:
            os.fchmod(fh.fileno(), mode)
        assert of(own, "conda") == [root + there + " -- [conda] base"]
    c = own.reach.conda._replace(whose=own.reach.conda.whose._replace(own=False))
    for base, env, want in ((str(home / "cb"), "/e", "at ~/cb"), ("", "/e", "at /e"), ("", "", "is not bound")):
        assert of(of_conda(seen("", reach={"conda": c._replace(base=base, env=env)})), "conda") == ["conda: the host's %s (conda) -- [conda] base" % want]
    assert of(seen(), "conda") == []


def test_p_the_network(seen):
    """What the allowlist refuses is said where it applies: under proxy and strict, and not with every public host."""
    own, gh = "network: the agent's own telemetry is refused and not reported to it (2 hosts)", "telemetry: gh's usage telemetry is off (GH_TELEMETRY=false, DO_NOT_TRACK=1)"
    refused, native = " and cafe.github.com is refused; opt in with an [allow] line", "telemetry: gh's cafe.github.com is refused and not reported; under native its usage telemetry is not turned off (GH_TELEMETRY and DO_NOT_TRACK are your shell's)"
    said = lambda file, **kw: of(seen(file, **kw), "git", "network", "telemetry")  # noqa: E731
    public = "network: every public host -- the allowlist does not apply; localhost, the LAN and [deny] stay refused"
    for mode in "proxy", "strict", "open", "none":
        listed = mode in ("proxy", "strict")
        assert said("[net]\nmode = %s\n" % mode) == [*([own] if listed else []), gh + refused * listed]
        assert said("[net]\nmode = %s\n" % mode, given={"preset": Word("native", "--preset")}) == ([own, native] if listed else [])
        assert said("[net]\nmode = %s\nhosts = public\n" % mode) == [public, gh]
    assert said("[net]\ngit = refuse\n", facts=Facts()) == ["git transport: refused -- git over HTTPS to any host", gh + refused]
    assert said("[net]\ngit = fetch\nretrieve-only = on\n", facts=Facts()) == [
        "git transport: fetch only -- a push over HTTPS is refused", gh + refused,
        "network: retrieve-only -- GET and HEAD only (a GraphQL query, not a mutation; git's fetch where [net] git allows it, not a push), but to the profile's own hosts"]
    ports = {"agent_ports": Ports(("8000", "0.0.0.0:2222", "192.0.2.1:4000"))}
    assert said("[net]\nmode = strict\n", facts=Facts(), reach=ports)[:-1] == ["network: agent port 8000 published at the host's 127.0.0.1:8000", *("network: agent port %s published at %s (the host's firewall is yours)" % x for x in (
        ("2222", "0.0.0.0:2222 -- every address of this host, reachable from the network"), ("4000", "192.0.2.1:4000 -- that address of this host, reachable from wherever it is")))]
    assert said("", facts=Facts(), reach=ports) == [gh + refused]


def test_p_the_purpose(seen):
    b = Briefed("/p/a.md", "a.md", (("/p/x.md", "x.md"), ("/p/y.md", "y.md")))
    assert of(seen(given={"briefed": b}), "briefed", "then") == ["briefed from: a.md", *("then this project's addendum: %s (it extends the purpose file, and wins where they differ)" % n for n in ("x.md", "y.md"))] and of(seen(), "briefed", "then") == []


def test_p_no_part_of_it_reaches_the_terminal_as_it_is(seen):
    """Whoever gave the name: each stands in its place in turn, and the policy has as many lines as with an ordinary one."""
    def texts(name):
        whose = seen("[conda]\nbase = sandbox\n", "--check").reach.conda
        c = whose._replace(whose=whose.whose._replace(own=False), base="/b/" + name)
        parts = [{"who": {"named": Named(("prof", name), LINE)}}, {"who": {"account": Account(name, "--account", "/a/" + name)}}, {"who": {"account": Account(name, "--account")}}, {"who": {"where": name}}, {"reach": {"conda": c}},
                 {"reach": {"conda": whose._replace(whose=whose.whose._replace(root="/r/" + name))}}, {"reach": {"nodes": ("/dev/" + name,)}}, {"reach": {"devices": Word("/dev/" + name, "[gpu] devices")}},
                 {"given": {"briefed": Briefed("", name, (("", name),))}}, {"facts": Facts(notes=(name,))}, {"reach": {"rules": (Word(name, name),)}},
                 *({"told": {"start": Start(name, why=w)}} for w in ("", MISSING, NO_PATH, name)), {"told": {"start": Start(name, "Go.")}}, {"told": {"context": Kept(name, "/c"), "asking": Kept(name, why=name)}}]
        yield from (check.policy(seen("", **p)) for p in parts)
        each = {"one": Given("own", Outside("/o/" + name), where="--connect"), "project": Given("read-write"), "/p/" + name: Given("read-only", Store("/q", "b", "sandbox:%s@b" % name), "", "--connect", "/p/" + name)}
        yield check.policy(seen("", given={"each": each}))
    plain = [t.count("\n") for t in texts("plain")]
    for name in NAMES:
        got = list(texts(name))
        assert [t.count("\n") for t in got] == plain and all(prints(t.replace("\n", "")) for t in got), name


def test_p_the_first_turn(seen):
    first = lambda start, **kw: of(seen("", told={"start": start}, **kw), "first turn")  # noqa: E731
    assert first(None) == [] and first(Start("s", "Go.")) == ["first turn at every start: the text of s"]
    assert first(Start("s", why=MISSING)) == ["first turn at every start: the text of s -- MISSING: a launch refuses"]
    assert first(Start("../s", why=NO_PATH)) == ["first turn: refused -- [briefing] start ../s is not a path in the project"]
    assert first(Start("s", why="the file /p/s is empty")) == ["first turn: refused -- the file /p/s is empty"]
    assert first(Start("s")) == ["first turn: none -- the text of s goes with the briefing, which is off"]


def test_p_the_files_that_the_role_keeps(seen):
    off = {"briefing": Word("off", "[briefing] mode")}
    t = {"context": Kept("c", "/p/c"), "asking": Kept("q", "/p/q")}
    asking = "asking file: q, there from when the role asks the user something in its pane to its next hook event after the answer"
    assert of(seen(told=t), "context", "asking") == ["context file: c (and c.level); levels: plan at 85% of the stop (the default), rescue at 25000 tokens left (the default)", asking]
    file = "[agent]\ncontext-plan = -\ncontext-rescue = 9\n[agent:a]\ncontext-rescue = -\n"
    assert of(seen(file, told=t), "context") == ["context file: c (and c.level); levels: plan never (.agent-sandbox [agent]), rescue never (.agent-sandbox [agent:a])"]
    assert of(seen(told=t, reach=off), "context", "asking") == ["%s file: %s -- NOT WRITTEN: its agent's profile writes it from the briefing's hooks, and the briefing is off" % x for x in (("context", "c"), ("asking", "q"))]
    none = {"context": Kept("c", why="so it is"), "asking": Kept("q", why="and so")}
    assert of(seen(told=none), "context", "asking") == of(seen(told=none, reach=off), "context", "asking") == ["context file: none -- so it is", "asking file: none -- and so"] and of(seen(), "context", "asking") == []


def test_p_the_permission_rules(seen):
    file = "[permissions]\nRead\n[permissions:a]\nBash(git push:*)\n"
    said = "Read ([permissions]), Bash(git push:*) ([permissions:a])"
    assert of(seen(file), "permission") == ["permission rules the agent gets without asking: " + said] and of(seen(), "permission") == []
    assert of(seen(file + "[briefing]\nmode = off\n"), "permission") == ["permission rules: NOT passed -- they travel with the briefing, which is off: " + said]


def test_p_what_serve_would_do(seen):
    """As its loop would: a prompt is judged as a first turn is."""
    project = seen.host.project
    (project / "p.md").write_text("Go.\n")
    (project / "e.md").write_text("")
    serve = lambda watch, prompt, glob="a": of(seen("[serve:%s]\nwatch = %s\nprompt = %s\n" % (glob, watch, prompt)), "--serve")  # noqa: E731
    turn = "--serve: a turn of its session per change to w, told the text of "
    assert serve("w", "p.md") == [turn + "p.md"] and serve("w", "x") == [turn + "x -- MISSING: --serve refuses"] and serve("w", "e.md") == [turn + "e.md -- --serve refuses: the file %s/e.md is empty" % project]
    assert serve("w", "") == ["--serve: watch only -- the watcher on w is enforced, the role is not served"]
    for watch, prompt in (("../w", ""), ("", "p.md"), ("w", "/p"), ("~/w", "p.md")):
        assert serve(watch, prompt) == ["--serve: refused -- [serve] needs watch and prompt, paths in the project (watch = %s, prompt = %s)" % (watch or "none", prompt or "none")]
    assert serve("", "") == serve("w", "p.md", "b") == of(seen(), "--serve") == []


def test_p_the_profiles_own_notes_are_the_last_before_the_rows(seen):
    assert parts(seen(facts=Facts(notes=("one", "two"))))[0][-2:] == ["one", "two"]


# ---- R, its rows ----

def test_r_each_key_has_one_row_and_its_place(seen):
    """Whatever is given: the channels first, the project, and the paths, each in the order of what was handed."""
    home = str(seen.host.home)
    sources = (None, "native", "the same path"), (Outside(home + "/o"), "outside:~/o", "outside:~/o"), (Store("/q", "b", "sandbox:@b"), "sandbox:@b", "sandbox:@b")
    kinds = [(m, s, scope, where) for m in ("own", "copy-on-write", "read-write") for s in sources for scope in ("", "run-scoped") for where in ("--connect", "preset inherit")]
    for i, order in enumerate(itertools.permutations(("one", "two", "project", "/p/a", home + "/b"))):
        given = {k: kinds[(i * 5 + j) % len(kinds)] for j, k in enumerate(order)}
        each = {k: Given(m, None if k == "project" else s[0], scope, where, k.replace(home, "~")) for k, (m, s, scope, where) in given.items()}
        head, *rows = parts(seen("", given={"each": each}))[1]
        assert head.split("  ")[1] == "channel or path" and head.split()[-4:] == ["mode", "source", "set", "by"]
        keys = [*(k for k in order if k in ("one", "two")), "project", *(k for k in order if "/" in k)]
        want = [(each[k].written, " ".join(filter(None, (each[k].mode, each[k].scope))), "the working tree" if k == "project" else given[k][1][2 if "/" in k else 1], each[k].where) for k in keys]
        assert rows == ["  %-28s %-15s %-24s %s" % w for w in want]


def test_r_the_project_that_nobody_has_said_anything_of(seen):
    assert parts(seen(""))[1][1:] == ["  %-28s %-15s %-24s %s" % ("project", "read-write", "the working tree", "default")]


# ---- what the profile's script alone says ----

def test_the_facts_of_a_script(tmp_path):
    env, names = {"PATH": os.environ["PATH"]}, {"_watch_path": "a b", "_context_path": "$(x) 'q'=", "_asking_path": ""}
    script = tmp_path / "profile.sh"
    script.write_text("echo noise\nprofile_effort_args() { echo never; }\nprofile_telemetry_hosts() { printf '%s\\n' a.example '' .b.example; }\n"
                      "profile_check_notes() { printf 'note: %s\\n\\n' \"$_watch_path\" \"$_context_path\" \"${_asking_path-unset}\"; }\n")
    none = dict.fromkeys(("profile_config_binds", "profile_ro_binds", "profile_env_set", "profile_env_pass", "profile_env_refuse"), ())
    assert profile.facts(env, str(tmp_path), names) == Facts(("profile_effort_args",), ("a.example", ".b.example"), ("note: a b", "note: $(x) 'q'=", "note: "), none)
    script.write_text("profile_auto_compact_args() { :; }\n")
    assert profile.facts(env, str(tmp_path), names) == Facts(("profile_auto_compact_args",), (), (), none)
    script.write_text("")
    assert profile.facts(env, str(tmp_path), names) == Facts(lists=none)
    script.write_text("profile_config_binds=(/a $'/b c\\t/d\\n' '')\nprofile_env_set+=(A=1)\nprofile_env_pass=(P Q)\nprofile_prepare() { profile_ro_binds+=(/no); }\nprofile_check_notes() { echo n; }\n")
    assert profile.facts(env, str(tmp_path), names) == Facts(notes=("n",), lists={**none, "profile_config_binds": ("/a", "/b c\t/d\n", ""), "profile_env_set": ("A=1",), "profile_env_pass": ("P", "Q")})
    script.write_text("profile_env_set=(A=1)\nprofile_check_notes() { profile_env_set+=(B=2); printf 'a\\0b\\0c'; }\n")  # what a hook prints, or does, is not read for a list
    assert profile.facts(env, str(tmp_path), names) == Facts(notes=("a",), lists={**none, "profile_env_set": ("A=1",)})
    script.write_text("exit 3\n")  # it says nothing at all
    assert profile.facts(env, str(tmp_path), names) == Facts(lists=none)


def test_the_tools_that_send_of_their_own_are_the_briefings_too():
    """Whose hosts are refused and not reported."""
    assert {host for _, host, _ in TOOLS} == {briefing.GH}


# ---- B, what a launch binds ----

@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def has(w, key, *lines, **more):
    """The last row of the place KEY."""
    return [(mode, what) for name, mode, what in w.table(*lines, **more)[0] if name == key][-1]


def test_b_the_places_are_the_launchs_each_once_in_its_order(w):
    lines = "~/d/ = own", "~/.pr/docs/ = copy", "~/no/ = copy", "~/f/ = own", "far = copy sandbox:@b", "./sub/ = read-only"
    for more in ({}, {"preset": "native"}, {"preset": "isolated", "overlay": "off"}):
        rows, _, _ = w.table(*lines, **more)
        assert [r[0] for r in rows] == ["~/.pr", ".", *(w.said(x.asked.at) for x in w.plan(*lines, **more).each)]


NATIVE = "native has nothing there"
# of a channel, by its line: a directory's row, and a file's
CHANNEL = {
    "read-write": ("native", "native"), "read-only": ("native, read-only", "native, read-only"),
    "copy-on-write": ("an overlay: native read through, writes in this role", "this role's copy of native (copy-on-write as copy)"),
    "own": ("this role's own",) * 2, "seed-only": ("this role's, seeded once from native",) * 2, "copy": ("this role's copy of native",) * 2,
    "copy-on-write run-scoped": ("an overlay: native read through, writes in this run", "this run's copy of native (copy-on-write as copy)"),
    "own run-scoped": ("this run's own",) * 2, "seed-only run-scoped": ("this run's, seeded once from native",) * 2, "copy run-scoped": ("this run's copy of native",) * 2,
    "copy-on-write join-scoped": ("an overlay for each session: native read through, writes in that session", "each session's copy of native (copy-on-write as copy)"),
    "own join-scoped": ("each session's own",) * 2, "seed-only join-scoped": ("each session's, seeded once from native",) * 2, "copy join-scoped": ("each session's copy of native",) * 2,
    "read-only run-scoped": ("native, read-only",) * 2, "read-only join-scoped": ("native, read-only",) * 2}


@pytest.mark.parametrize("line", CHANNEL)
def test_b_a_channels_row_by_its_mode_and_scope(w, line):
    for key, what in zip(("~/.pr/docs", "~/.pr/NOTE.md"), CHANNEL[line], strict=True):
        assert has(w, key, "docs = " + line) == (line.split()[0], "docs: " + what)


def test_b_a_channel_with_nothing_at_its_source(w):
    for d in ("~/.pr/docs", "~/far-src"):
        os.rmdir(w.path(d))
    assert has(w, "~/.pr/docs") == ("read-write", "docs: native; nothing is there yet") and has(w, "~/.pr/cache/hist.md") == ("read-write", "hist: native; nothing is there yet")
    assert has(w, "~/.pr/docs/in", "~/.pr/docs/ = own") == ("read-write", "inner: native")  # made there, and bound
    assert has(w, "~/.pr/docs", "docs = read-only") == ("read-only", "docs: an empty one, read-only: " + NATIVE)
    assert has(w, "~/.pr/docs", "docs = copy-on-write") == ("copy-on-write", "docs: an overlay: native read through, writes in this role")  # over the place itself, which is made
    assert has(w, "~/.pr/far", "far = copy-on-write") == ("copy-on-write", "far: an overlay: over an empty one, as %s, writes in this role" % NATIVE)
    assert has(w, "~/.pr/far") == ("read-write", "far: native, ~/far-src; nothing is there yet")


def test_b_a_channel_whose_source_is_elsewhere(w):
    assert has(w, "~/.pr/conf.json") == ("read-write", "conf: native, ~/.conf.json") and has(w, "~/.pr/docs/in", "inner = read-write outside:~/o") == ("read-write", "inner: native, ~/o")


# of a line, by its words: the row
LINES = {
    "~/d/ = read-write": "declared", "~/d/ = read-only": "declared", "~/d/ = copy": "declared", "~/d/ = copy-on-write": "declared", "~/d/ = own": "declared; this role's own", "~/no/ = own": "declared; this role's own",
    "~/f = copy-on-write": "declared; a copy (copy-on-write as copy)", "~/no/ = copy": "declared; does not exist, so skipped until it does", "~/no/ = copy join-scoped": "declared; does not exist, so skipped until it does",
    "~/x/ = read-only outside:~/o": "declared, outside:~/o", "~/x/ = copy outside:~/no": "declared, outside:~/no; does not exist, so skipped until it does",
    "~/d/ = own run-scoped": "declared; this run's own", "~/d/ = copy run-scoped": "declared; this run's own", "~/d/ = copy-on-write join-scoped": "declared; each session's own",
    "~/f = copy-on-write run-scoped": "declared; a copy (copy-on-write as copy); this run's own", "~/f = copy-on-write join-scoped": "declared; a copy (copy-on-write as copy); each session's own", "~/d/ = read-only run-scoped": "declared"}


@pytest.mark.parametrize("line", LINES)
def test_b_a_lines_row(w, line):
    key, mode = line.split()[0].rstrip("/"), line.split()[2]
    rows, end, _ = w.table(line)
    assert [r[1:] for r in rows if r[0] == key] == [(mode, LINES[line])] and end == "check: a launch would apply the above"


def test_b_with_no_overlay_each_layer_is_a_copy(w):
    assert has(w, "~/.pr/docs", "docs = copy-on-write", overlay="off") == ("copy-on-write", "docs: this role's copy of native (copy-on-write as copy)")
    assert has(w, "~/d", "~/d/ = copy-on-write", overlay="off") == ("copy-on-write", "declared; a copy (copy-on-write as copy)")


def test_b_another_roles_store(w):
    store = w.path("@b/docs/own/s")
    os.makedirs(store + "/in")
    w.of_b(("docs", "own", "~/.pr/docs", store), ("x", "copy-on-write", "~/o", "-"))
    at = "~/.local/state/agent-sandbox/pr/%s/b/docs/own/s" % w.store.slug
    show = lambda key, *lines: tuple(x.replace("@b/docs", at.removesuffix("/own/s")) for x in has(w, key, *lines))  # noqa: E731
    assert show("~/.pr/docs", "docs = read-only sandbox:@b") == ("read-only", "docs: sandbox:@b: " + at) and has(w, "~/.pr/NOTE.md", "docs = read-only sandbox:@b") == ("read-only", "docs: sandbox:@b: an empty one, read-only: nothing there")
    for mode in "read-only", "copy":
        assert has(w, "~/.pr/NOTE.md", "docs = %s sandbox:@b" % mode, preset="native") == (mode, "docs: sandbox:@b: nothing there; skipped")
    assert has(w, "~/f", "~/f = copy sandbox:@b") == ("copy", "declared, sandbox:@b: nothing there; skipped")
    assert has(w, "~/.pr/NOTE.md", "docs = copy sandbox:@b") == ("copy", "docs: sandbox:@b: an empty one, read-only: nothing there")
    its = pathlib.Path(w.store.slot("docs", "copy", w.path("~/.pr/NOTE.md")))
    its.parent.mkdir(parents=True)
    its.touch()
    assert has(w, "~/.pr/NOTE.md", "docs = copy sandbox:@b") == ("copy", "docs: sandbox:@b: nothing there; this role's own store stays")
    assert show("~/.pr/docs/in", "~/.pr/docs/in/ = copy run-scoped sandbox:@b") == ("copy", "declared, sandbox:@b: %s/in; this run's own" % at)


def test_b_under_native(w):
    more = {"preset": "native"}
    assert has(w, "~/.pr/docs", **more) == ("read-write", "docs: native") and has(w, "~/.pr/conf.json", **more) == ("read-write", "conf: native, ~/.conf.json, where the agent has it: --preset native moves nothing")
    assert has(w, "~/x", "~/x/ = read-only outside:~/o", **more) == ("read-only", "declared, outside:~/o; not bound: --preset native moves nothing")
    assert not [r for r in w.table(**more)[0] if r[1] == "tmpfs"] and has(w, "~/.pr/scratch") == ("tmpfs", "blanked every launch")


def test_b_a_place_whose_launch_would_be_refused_says_the_sentence_and_the_others_stand(w):
    store = w.path("@b/docs/own/s")
    os.makedirs(store)
    w.link(store + "/l", "~/o")
    w.of_b(("docs", "own", "~/.pr/docs", store))
    lines = "~/f/ = own", "~/.pr/docs/l/ = read-only sandbox:@b", "~/d/ = own"
    rows, end, _ = w.table(*lines)
    plan = w.plan(*lines)
    no = [x for x in plan.each if x.what is What.REFUSED]
    assert len(no) == 2 and [r[2] for r in rows if r[0] in ("~/f", "~/.pr/docs/l")] == [w.said(" ".join(x.why.messages)) for x in no] and end == "check: a launch would be refused, by what is said above"
    assert ("~/d", "own", "declared; this role's own") in rows and w.below == []


@pytest.mark.parametrize("line, what", [("./g/x = own", "%s/g/x cannot be made: %s/g is a file, where a directory is wanted"), ("./g/x/y/ = own", "%s/g/x/y cannot be made: %s/g is a file, where a directory is wanted"),
                                        ("./sub = copy outside:~/f", "%s/sub cannot be made: %s/sub is a directory, where a file is wanted"), ("./g = own", "%s/g cannot be made: %s/g is a file, where a directory is wanted")])
@pytest.mark.parametrize("project", ["read-only", "read-write"])
def test_b_a_place_over_which_nothing_can_be_mounted(w, line, what, project):
    """A file is on its way, or the other kind is there, as the host shows it: a launch says the same."""
    if line == "./g = own":  # from when the user's was a directory
        os.makedirs(w.store.slot("", "own", w.path("./g")))
    lines = "project = " + project, line
    rows, end, _ = w.table(*lines)
    said = "connect: %s. Refusing to launch" % what.replace("%s", ".")
    assert [r[2] for r in rows if r[0] == line.split()[0].rstrip("/")] == [said] and end.startswith("check: a launch would be refused")
    assert w.ask(*lines)[0] == 1
    assert "refused" not in w.table("project = " + project, "~/f/x = own")[1]  # in the home, which is blank, it is a place like any other


@pytest.mark.parametrize("more, end", [({"overlay": "off"}, "needs an overlay, and the overlay is turned off; refusing rather than copying the whole project."), ({"preset": "native"}, "is refused under --preset native, which layers nothing.")])
def test_b_the_project_that_no_launch_gives_so(w, more, end):
    assert has(w, ".", "project = copy-on-write") == ("copy-on-write", "the project")
    assert has(w, ".", "project = copy-on-write", **more) == ("copy-on-write", "connect (--connect): 'project = copy-on-write' " + end)


def test_b_the_base_and_the_project_are_named_by_their_paths(w):
    text = check.binds(w.looked("./sub/ = own"), w.given("./sub/ = own"), w.of, None, False)
    assert re.search("^  ~/.pr +read-write +the agent's base\n  %s +read-write +the project\n(  .*\n)*  ./sub +own +declared; this role's own$" % re.escape(str(w.project)), text.replace(str(w.project) + "\n" + " " * 46, str(w.project)), re.M)


def test_b_a_linked_base_is_refused_but_under_native(w):
    os.rename(w.path("~/.pr"), w.path("~/real"))
    w.link("~/.pr", "~/real")
    assert "a linked base is not supported" in w.table()[0][0][2] and w.table(preset="native")[0][0][2] == "the agent's base"


def test_b_under_native_a_channel_has_no_other_roles_store(w):
    os.makedirs(w.path("@b/docs/own/s"))
    w.of_b(("docs", "own", "~/.pr/docs", "@b/docs/own/s"))
    assert ("~/.pr/docs", "read-only", "docs: sandbox:@b: not bound: --preset native moves nothing") in w.table("docs = read-only sandbox:@b", preset="native")[0]


def test_b_the_base_and_an_account(w):
    assert has(w, "~/.pr") == ("read-write", "the agent's base")
    assert has(w, "~/.pr", account=w.account) == ("read-write", "account w: ~/.local/state/agent-sandbox/pr/accounts/w (its state directory)")
    rows, end, _ = w.table(account=OfBase("w", ""))
    assert rows[0] == ("~/.pr", "read-write", "account w: not usable, a launch refuses") and end.endswith("refused, by what is said above")
    os.rename(w.path("~/.pr"), w.path("~/else"))
    w.link("~/.pr", "~/else")
    assert "its base ~/.pr is reached through a symbolic link" in has(w, "~/.pr")[1]


def test_b_verbose_names_the_one_store_that_the_role_has(w):
    kinds = {"own": "own", "seed-only": "seed-only", "copy": "copy", "copy run-scoped": "@run"}
    for line, kind in kinds.items():
        slot = w.store.slot("docs", line.split()[0], w.path("~/.pr/docs"), "run-scoped" if kind == "@run" else "")
        assert has(w, "~/.pr/docs", "docs = " + line, verbose=True)[1].endswith(": ~" + slot[len(str(w.home)):])
    for line in "copy-on-write", "own join-scoped", "read-only", "read-write":
        assert has(w, "~/.pr/docs", "docs = " + line, verbose=True) == has(w, "~/.pr/docs", "docs = " + line)


def test_b_a_hidden_name_of_the_projects_file(w):
    rows, _, said = w.table(file="[pr]\nhide = x /y\n")
    assert ("~/.pr/x", "tmpfs", "blanked every launch") in rows and said == ['.agent-sandbox: [pr] hide: ignoring "/y" (must be a relative path under the state dir)']


def test_b_a_path_is_named_as_a_line_of_the_file_has_it(w):
    rows, _, _ = w.table("./sub/in/ = own", "~/.pr/slug/x/ = own", "~/.pr/slugs/ = own", "~/%s = own" % ("l" * 60))
    assert {"./sub/in", "~/.pr/{slug}/x", "~/.pr/slugs", "~/" + "l" * 60} <= {r[0] for r in rows}


@pytest.mark.parametrize("name", [n for n in FILES if n.strip() == n and not set("\t\n=#{") & set(n)][:60])
def test_b_no_name_reaches_the_terminal_as_it_is(w, name):
    text = check.binds(w.looked("~/%s = own" % name), w.given("~/%s = own" % name), w.of, None, True)
    assert all(prints(x) for x in text.split("\n"))


def test_b_the_table_makes_nothing(w):
    w.on_disk()
    before = w.tree()
    w.table("~/d/ = own", "docs = copy-on-write", "~/o/ = copy join-scoped", account=w.account)
    assert w.tree() == before


# ---- L, what a launch of the same words does ----

APPLIES, REFUSED, ASKS = ("check: a launch would " + x for x in ("apply the above", "be refused, by what is said above", "ask about what is said above first, and is refused where nobody can answer"))


def test_l_a_link_that_nobody_approved_is_said_at_its_place_and_one_that_is_approved_moves_it(w):
    w.link("./l", "../ext")
    for mode in "read-only", "copy":
        line = "./l/d/ = " + mode
        mount = "./l/d is reached through a symbolic link ("
        rows, end, _ = w.table(line, "~/d/ = own")
        assert next(r[2] for r in rows if r[0] == "./l/d").startswith("connect: " + mount) and end == ASKS and ("~/d", "own", "declared; this role's own") in rows and w.below == []
        assert w.ask(line)[0] == 1
        w.approve("./l/d", mode)
        assert has(w, "./l/d", line) == (mode, "declared; through a symbolic link, at %s/ext/d" % w.top) and w.table(line)[1] == APPLIES and w.ask(line)[0] == 0


def test_l_each_link_that_a_launch_would_ask_about(w):
    for n in "ab":
        w.link("./" + n, "../ext")
    rows, end, _ = w.table("./a/d/ = read-only", "./b/d/ = copy", "./sub/ = own")
    assert [r[0] for r in rows if "reached through a symbolic link" in r[2]] == ["./a/d", "./b/d"] and end == ASKS


def test_l_a_link_to_what_the_role_has_asks_nothing(w):
    w.link("./l", "./sub")
    w.link("./u", "/usr")
    rows, end, _ = w.table("./l/ = read-only", "./u/share/ = read-only")
    assert ("./l", "read-only", "declared; through a symbolic link, at ./sub") in rows and ("./u/share", "read-only", "declared; through a symbolic link, at /usr/share") in rows and end == APPLIES


def refused_at(w, key, *lines, **more):
    """The sentence at the place KEY, by which the launch is refused, as it is itself; the others have what they are given, and nothing is below them."""
    rows, end, _ = w.table(*lines, "~/d/ = own", **more)
    said = [r for r in rows if "Refusing to launch" in r[2] or "asb cannot" in r[2] or "refus" in r[2] or "cannot be approved" in r[2]]
    assert [r[0] for r in said] == [key] and end == REFUSED and w.below == [] and ("~/d", "own", "declared; this role's own") in rows, (said, end, w.below)
    assert w.ask(*lines, "~/d/ = own", **more)[0] == 1
    return said[0][2]


def test_l_a_link_that_refuses_whatever_is_answered(w):
    w.link("./loop", "./loop")
    assert "does not resolve (40 symbolic links: a loop?)" in refused_at(w, "./loop/x", "./loop/x/ = read-only outside:~/o")


def test_l_a_link_where_none_may_be(w):
    shutil.rmtree(w.path("~/.pr/docs/in"), ignore_errors=True)
    w.link("~/.pr/docs/in", "~/o")
    assert "this location is not supported through a symbolic link" in refused_at(w, "~/.pr/docs/in")


def test_l_a_link_that_stands_for_what_no_line_may_name(w):
    os.makedirs(w.path("~/.ssh"))
    os.rename(w.path("~/.pr/NOTE.md"), w.path("~/.ssh/x"))
    w.link("~/.pr/NOTE.md", "~/.ssh/x")
    assert "which stands for" in refused_at(w, "~/.pr/NOTE.md", "docs = read-only")


def test_l_a_link_that_cannot_be_on_record(w):
    os.makedirs(w.path("~/ext ; x/d"))
    w.link("./l", "../home/ext ; x")
    rows, end, _ = w.table("./l/d/ = read-only")
    assert end == REFUSED and "so it cannot be approved" in w.below[0]
    assert w.ask("./l/d/ = read-only")[0] == 1


def test_l_a_source_that_would_be_made_through_a_link(w):
    more = "[channel:z]\ncreate = yes\n~/.z/ = links:yes\n"
    w.profile(more).on_disk(more)
    w.link("~/.z", "~/none/x")
    assert "nothing is made through a link" in refused_at(w, "~/.z", "z = read-only")


def test_l_a_place_in_another_roles_store_and_one_through_a_link_in_a_directory_that_is_read_only(w):
    os.makedirs(w.path("@b/docs/own/s"))
    w.of_b(("docs", "own", "~/.pr/docs", "@b/docs/own/s"))
    w.link("./l", "./sub")
    assert "asb writes nothing in another role's store" in refused_at(w, "~/.pr/docs/in", "docs = read-only sandbox:@b")  # the channel within
    assert "nothing is made there through a link that nobody approved" in refused_at(w, "./l/new", "project = read-only", "./l/new/ = own")


def test_l_a_place_below_a_link_that_is_made_again(w):
    """The pins find it, once no link is to be asked about."""
    w.link("./a", "~/m")
    w.link("~/m", "../ext")
    assert "this location is not supported through a symbolic link" in refused_at(w, "~/m/z", "./a/p/ = own", "~/m/z/ = own")


def test_l_a_place_whose_link_leads_to_nothing_has_no_mount(w):
    w.link("./l", "../none/deep")
    line = "./l/ = read-only outside:~/o"
    assert has(w, "./l", line) == ("read-only", "declared, outside:~/o; not bound: a symbolic link on its way leads to nothing in the sandbox")
    status, _, args = w.ask(line)
    assert status == 0 and str(w.home / "o") not in args


def test_l_an_agent_that_no_sandbox_is_given(w):
    os.makedirs(w.path("~/.ssh"))
    shutil.copy("/bin/true", w.path("~/.ssh/agent"))
    agent_ = (w.path("~/.ssh/agent"), "")
    assert w.table(agent=agent_)[1] == REFUSED and w.below[0].startswith("refusing '~/.ssh/agent' as the agent") and w.ask(agent=agent_)[0] == 1
    assert w.table(agent=("", ""))[1] == APPLIES  # it is not installed


def test_l_where_a_launch_is_refused_and_would_ask_it_is_refused(w):
    w.link("./l", "../ext")
    rows, end, _ = w.table("./l/d/ = read-only", "~/f/ = own")
    assert end == REFUSED and [r[0] for r in rows if "Refusing" in r[2]] == ["~/f"] and ("./l/d", "read-only", "declared") in rows  # a launch comes to no link


def test_l_what_has_no_row_is_said_below_them(w):
    strict = {"reached": {"net": Word("strict")}, "environ": {"PATH": str(w.programs)}}
    assert w.table(**strict)[1] == REFUSED and w.below == ["strict mode needs pasta (the 'passt' package): 'sudo apt install passt', then re-run install.sh so it adds pasta's AppArmor profile."]
    (w.programs / "bwrap").write_text("#!/bin/sh\necho bubblewrap 0.9.0\n")
    assert w.table()[1] == REFUSED and len(w.below) == 1 and w.below[0].startswith("bubblewrap 0.9.0 (") and "--rebuild-bwrap" in w.below[0]
    (w.programs / "bwrap").unlink()
    assert w.table(environ={"PATH": "/no"})[1] == REFUSED and w.below == ["bwrap not found on PATH"]  # once, though two things ask


def test_l_the_last_line_is_the_refusals_where_the_file_waits_too(w):
    end = lambda line, waits: check.binds(w.looked(line), w.given(line), w.of, None, False, waits).splitlines()[-1]  # noqa: E731
    assert end("./sub/ = own", False) == APPLIES and end("./sub/ = own", True) == ASKS and end("~/f/ = own", True) == end("~/f/ = own", False) == REFUSED
    both = w.looked("~/f/ = own")._replace(asks=[("/p", "a link waits")])
    assert check.binds(both, w.given("~/f/ = own"), w.of, None, False).splitlines()[-1] == REFUSED


def test_l_a_refusal_of_a_place_and_one_of_none_each_where_it_belongs(w):
    rows, end, _ = w.table("~/f/ = own", reached={"net": Word("strict")}, environ={"PATH": str(w.programs)})
    assert next(r[2] for r in rows if r[0] == "~/f").startswith("connect: '~/f/' ends in '/' but ") and len(w.below) == 1 and w.below[0].startswith("strict mode needs pasta") and end == REFUSED


def test_l_a_conda_that_a_launch_has_not_refuses_nothing(w):
    """--check looks for one whatever is in play, to say whose it is."""
    r = w.reach(base="~/conda", tool="~/none")
    has = lambda play: world.conda(dataclasses.replace(r, conda=r.conda._replace(play=play)), str(w.home), str(w.project))  # noqa: E731
    assert has(False) == Nothing("", "", "", "", "")
    with pytest.raises(Refused, match="1"):
        has(True)
    assert w.table(base="~/conda", tool="~/none")[1] == REFUSED and "agent-sandbox's micromamba is not installed" in w.below[0]


def test_l_under_native_no_link_is_judged(w):
    w.link("./l", "../ext")
    assert w.table("./l/d/ = read-only", preset="native")[1] == APPLIES and w.ask("./l/d/ = read-only", preset="native")[0] == 0


PATHS = ("./sub/", "./sub/n/", "./l/d/", "./l/f", "./l/no/", "./in/", "./loop/x/", "./g", "./g/x/", "./no/", "~/d/", "~/d/in/", "~/f", "~/f/", "~/x/y/", "~/m/d/", "~/.pr/docs/", "~/.pr/docs/in/", "~/.pr/slug/z/", "docs", "conf", "far", "hist")
WORDS = ("read-only", "read-write", "copy", "seed-only", "copy-on-write", "own", "copy run-scoped", "own join-scoped", "copy outside:~/o", "read-only outside:~/m/d", "read-only outside:~/no", "read-only sandbox:@b")


@pytest.mark.parametrize("seed", range(24))
def test_l_beside_the_launch_of_the_same_words(tmp_path, seed, capfd):
    """Drawn lines, on hosts with links. Where the launch is refused, each of its sentences is in the text, and the last line is not that it would apply; where it starts, it is. And the host is as before."""
    rng, ends = random.Random(seed), set()
    for n in range(8):
        w = World(tmp_path / str(n))
        w.on_disk()
        for at, to in (("./l", "../ext"), ("./in", "./sub"), ("./loop", "./loop"), ("~/m", "../ext")):
            if rng.random() < 0.6:
                w.link(at, to)
        w.of_b(("docs", "own", "~/.pr/docs", "@b/docs/own/s"), ("conf", "copy-on-write", "~/.pr/conf.json", "-"))
        os.makedirs(w.path("@b/docs/own/s"))
        lines = ["%s = %s" % (p, rng.choice(WORDS if "/" in p else WORDS[:8])) for p in rng.sample(PATHS, rng.randrange(1, 5))]
        lines += ["project = " + rng.choice(("read-only", "copy-on-write"))] * (rng.random() < 0.3)
        more = {"preset": rng.choice(("shared", "inherit", "isolated", "native")), "overlay": rng.choice(("auto", "auto", "off")), "account": rng.choice((None, None, w.account))}
        if more["account"]:
            os.makedirs(w.account.directory)
        try:
            w.given(*lines, **{k: more[k] for k in ("preset", "overlay")})
        except Refused:  # by the line's answer, before either
            continue
        before = w.tree()
        rows, end, _ = w.table(*lines, **more)
        assert w.tree() == before, lines
        capfd.readouterr()
        status, _, _ = w.ask(*lines, **more)
        said = [w.said(x.removeprefix("agent-sandbox: ")) for x in capfd.readouterr().err.splitlines()]
        assert (end == APPLIES) == (status == 0), (lines, more, end, said)
        ends.add(end)
        if status:
            text = "\n".join([*(r[2] for r in rows), *w.below])
            why = [x for x in said if "Refusing" in x or "refus" in x or "stands for" in x]
            assert why and all(x in text or x.startswith("Refusing to launch until it is reviewed") for x in why), (lines, more, why, text)
            assert (end == ASKS) == any(x.startswith("Refusing to launch until") for x in why), (lines, more, why)
    SEEN.update(ends)


SEEN = set()


def test_l_the_draws_have_each_end():
    assert not SEEN or SEEN == {APPLIES, REFUSED, ASKS}  # none, where this test runs by itself


# ---- L, the lines that change nothing ----

def unheeded(seen, file, **kw):
    first, *found, last = check.unheeded(seen(file, **kw)).split("\n") if check.unheeded(seen(file, **kw)) else ("", "")
    assert first == last == ""
    return found


def test_l_a_key_of_agent_that_a_later_line_of_its_section_replaces(seen):
    """For whichever role, as of [connect]: whoever wrote the line meant something by it. Another section's line is for other roles too, and replaces none."""
    said = "  %s %s: set twice; the earlier '%s' never applies"
    assert unheeded(seen, "[agent]\neffort = low\n[agent:b]\naccount = v\naccount = -\n[agent]\naccount = w\neffort = high\n[agent:b]\naccount = u\n") == [
        "Lines with no effect for role a:", said % ("[agent:b]", "account", "account = v"), said % ("[agent]", "effort", "effort = low"), said % ("[agent:b]", "account", "account = -")]
    for file in "[agent]\neffort = low\n[agent:a]\neffort = high\n", "[agent:a]\neffort = low\n[agent:a*]\neffort = high\n", "[agent]\neffort = low\naccount = low\n", "[prof]\nhide = a\nhide = b\n", "", None:
        assert unheeded(seen, file) == [], file


def test_l_the_lines_of_connect_and_the_shares_then_those_of_agent(seen):
    """By the preset that holds."""
    file = "[agent]\neffort = low\neffort = high\n[connect]\none = own\ntwo = own\ntwo = copy\n[share-memory]\n~/gone\n"
    share = {"each": {**CHANNELS.each, "/m": Given("read-only", Store("%s/gone" % seen.host.home, "default", "sandbox:~/gone"), where=".agent-sandbox [share-memory]")}}
    twice, agent_ = "  [connect] two: set twice; the earlier 'two = own' never applies", "  [agent] effort: set twice; the earlier 'effort = low' never applies"
    share_ = "  [share-memory] ~/gone: nothing to share yet -- no memory, in its role or natively"
    assert unheeded(seen, file, role="default", given=share) == ["Lines with no effect for role default:", twice, share_, agent_]
    assert unheeded(seen, file, given={"preset": Word("isolated")}) == ["Lines with no effect for role a:", twice, "  [connect] one = own: already preset isolated's rung for one; the line does nothing", agent_]


# ---- X, what crosses between sessions ----

CROSSING = """[agent]
base = ~/.agent
[channel:zeta]
reach = context -- a note of it
{base}/zeta
[channel:found]
reach = searched
{base}/found/
{base}/more/
[channel:raw]
{base}/raw/
[channel:cold]
reach = never -- a cache
{base}/cold/
[channel:all]
reach = searched
{base}/p/
[channel:talk]
reach = pointed
~/.agent/p/{slug}/
[channel:mem]
reach = context
{base}/p/{slug}/mem/
{base}/p/{slug}/mem-2/
[channel:unplaced]
reach = context
"""
INTO = "Reaches this session  (what another session left, and how it arrives: context = in every session; searched = found when the agent looks; pointed = when someone goes there)"
OUT = "Leaves this session  (what this session writes that another can read)"


@pytest.fixture
def cross(tmp_path, monkeypatch):
    """cross(KEY=GIVEN...): the rows of the two tables, and the channels that are the role's own, `own` being each that is not named; a key with a `/` in it is a path, `~` the home and `.` the project."""
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    home, project = tmp_path / "home", tmp_path / "proj"
    c = contract.read("prof", "/prof", CROSSING, "", str(home), {})
    of_ = Of(c, Guard(str(home), str(home / ".local/state/agent-sandbox"), str(home / "conda"), c.base.path, c.accounts.files), str(project), "a", lambda path: "" if path.endswith("/nameless") else "S" + re.sub("[^A-Za-z0-9-]", "-", path))

    def one(given=None, verbose=False, text=False):
        place = lambda k: re.sub("^~", str(home), re.sub(r"^\\.", str(project), k)).replace("{slug}", of_.slug(str(project))).replace("{slug:~/o}", of_.slug(str(home / "o"))).rstrip("/")  # noqa: E731
        each = {ch.name: Given("own") for ch in c.channels if ch.paths} | {"project": Given("read-write", written="project")} | {place(k) if "/" in k else k: g for k, g in (given or {}).items()}
        said = check.crosses(check.Seen(None, None, Channels(Word("inherit"), Word("auto"), each, None, (), (), ""), None, None, of_, "asb"), verbose)
        if text:
            return said
        first, head, *lines = said.split("\n")
        i = lines.index(OUT)
        assert (first, head, lines[i - 1], lines[-1]) == ("", INTO, "", "")
        into, rest = lines[:i - 1], lines[i + 1:]
        out = rest[:rest.index("")]
        own = [r.removeprefix("This role's own, reaching no other session: ").split(", ") for r in rest[len(out) + 1:-1]]
        assert all(r.startswith("  ") for r in (*into, *out)) and len(own) < 2
        return [r[2:] for r in into], [r[2:] for r in out], own[0] if own else []
    one.home, one.project = home, project
    return one


def of_role(cross, role, project=None):
    return Store(str(cross.project if project is None else cross.home / project), role, "as written")


def test_x_the_whole_text(cross):
    """Each table under its head, by how a thing arrives, and then by its name; and the role's own channels in one sentence, in the profile's order."""
    each = {"mem": Given("read-write"), "zeta": Given("copy"), "found": Given("seed-only"), "raw": Given("read-write"), "./b/": Given("read-write"), "~/a/": Given("read-only")}
    assert cross(each, text=True) == """
%s
  context    mem                        yours, read live; this session's writes reach it
  context    zeta                       a copy of yours, refreshed at each launch -- a note of it
  searched   found                      seeded once from yours; this role's since
  pointed    ./b                        read-write, the same path
  pointed    ~/a                        read-only, the same path
  --         raw                        yours, read live; this session's writes reach it -- reach UNMEASURED: no study row yet

%s
  context    mem                        read-write: what this session writes there lands in yours, for every other session
  pointed    ./b                        read-write: this session's writes land there
  --         raw                        read-write: what this session writes there lands in yours, for every other session -- reach UNMEASURED: no study row yet

This role's own, reaching no other session: cold, all, talk
""" % (INTO, OUT)


def test_x_where_nothing_crosses_and_where_nothing_is_the_roles_own(cross):
    """A channel with no place is none. Of the working tree nothing is said: it is every session's that is opened there."""
    assert cross() == (["nothing"], ["nothing"], ["zeta", "found", "raw", "cold", "all", "talk", "mem"])
    assert cross({n: Given("read-only") for n in ("zeta", "found", "raw", "cold", "all", "talk", "mem")})[1:] == (["nothing"], [])


MODES = {"read-only": "%s, read live", "copy-on-write": "%s, read live; a write stays in this role", "copy": "a copy of %s, refreshed at each launch", "seed-only": "seeded once from %s; this role's since",
         "read-write": "%s, read live; this session's writes reach it"}


@pytest.mark.parametrize("mode", MODES)
def test_x_a_channel_by_its_mode_and_by_whose_it_is(cross, mode):
    """A file of the user's at another place is theirs too. Another role's store has its project, but for this one's, and its role, but for the `default` of another project."""
    row = lambda g: cross({"found": g})[0]  # noqa: E731
    for source in None, Outside("/x"):
        assert row(Given(mode, source, "run-scoped")) == ["%-10s %-26s %s" % ("searched", "found", MODES[mode] % "yours")]
    if mode != "read-write":  # which no line gives of a store
        for source, whose in ((of_role(cross, "b"), "@b"), (of_role(cross, "default"), "@default"), (of_role(cross, "b", "o"), "~/o@b"), (of_role(cross, "default", "o"), "~/o"), (of_role(cross, "default", "/else/where"), "/else/where")):
            assert row(Given(mode, source)) == ["%-10s %-26s %s" % ("searched", "found", MODES[mode] % ("from sandbox:" + whose))]
    assert len(cross({"found": Given(mode)})[1][0]) == (len("nothing") if mode != "read-write" else 38 + len("read-write: what this session writes there lands in yours, for every other session"))


def test_x_what_never_arrives_has_a_row_with_verbose_alone(cross):
    """And a table that has no other row says that there is such a one: what a session writes there is another's to read."""
    each = {"cold": Given("read-write"), "~/.agent/cold/in/": Given("read-write", Outside("/x"))}
    hidden = ["nothing but what never arrives (--verbose names it)"]
    assert cross(each)[:2] == (hidden, hidden) and "cold" not in cross(each)[2]
    assert cross({"cold": Given("copy")})[:2] == (hidden, ["nothing"])
    assert cross({**each, "raw": Given("copy")}, verbose=True)[:2] == (
        ["--         raw                        a copy of yours, refreshed at each launch -- reach UNMEASURED: no study row yet", "never      cold                       yours, read live; this session's writes reach it -- a cache",
         "never      ~/.agent/cold/in           read-write, /x"],
        ["never      cold                       read-write: what this session writes there lands in yours, for every other session", "never      ~/.agent/cold/in           read-write: this session's writes land there"])


def test_x_a_path_that_a_line_gives(cross):
    """But for one at `own`, and for what asb adds itself."""
    each = {"~/a/": Given("own", where="[connect]"), "./.agent-sandbox": Given("read-only", where="built in, #143"), "./.asb/roles/a.md": Given("read-only", where="built in, #222"), "./x": Given("copy", where="--connect"),
            "/opt/q": Given("read-only", Outside(str(cross.home / "o"))), "~/b": Given("seed-only", of_role(cross, "b", "o")), "~/c": Given("copy-on-write", scope="run-scoped")}
    assert cross(each)[:2] == ([
        "pointed    ./x                        copy, the same path", "pointed    /opt/q                     read-only, ~/o", "pointed    ~/b                        seed-only, from sandbox:~/o@b", "pointed    ~/c                        copy-on-write, the same path"], ["nothing"])


@pytest.mark.parametrize("path, how, name", [
    ("~/.agent/found", "searched", "~/.agent/found"), ("~/.agent/more/in", "searched", "~/.agent/more/in"), ("~/.agent/foundry", "pointed", "~/.agent/foundry"), ("~/.agent", "pointed", "~/.agent"), ("~/.agent/raw/x", "--", "~/.agent/raw/x"),
    ("~/.agent/p/other", "searched", "~/.agent/p/other"), ("~/.agent/p/{slug}/x", "pointed", "~/.agent/p/{slug}/x"), ("~/.agent/p/{slug}/memo", "pointed", "~/.agent/p/{slug}/memo"), ("~/.agent/p/{slug}/mem/x", "context", "~/.agent/p/{slug}/mem/x")])
def test_x_a_path_in_a_channels_arrives_as_the_innermost_of_them_does(cross, path, how, name):
    """Whatever the channel is given. Its place, by the file's own words."""
    rows = cross({path + "/": Given("read-write")})
    assert rows[0] == ["%-10s %-26s read-write, the same path%s" % (how, name, " -- reach UNMEASURED: no study row yet" * (how == "--"))]
    assert rows[1] == ["%-10s %-26s read-write: this session's writes land there%s" % (how, name, " -- reach UNMEASURED: no study row yet" * (how == "--"))]


def test_x_a_channels_path_for_another_project_is_named_as_that_channel_of_that_project(cross):
    """By the project that the store is of, and by the channel whose path it is: `talk` holds `mem`, and is not it. Its reach is the one of what holds it here."""
    o = {"~/.agent/p/{slug:~/o}/": "talk of ~/o", "~/.agent/p/{slug:~/o}/mem/": "mem of ~/o", "~/.agent/p/{slug:~/o}/mem/x/": "~/.agent/p/S%s/mem/x" % re.sub("[^A-Za-z0-9-]", "-", str(cross.home / "o")), "~/.agent/found/": "~/.agent/found"}
    for path, name in o.items():
        assert cross({path: Given("read-only", of_role(cross, "default", "o"))})[0] == ["searched   %-26s read-only, from sandbox:~/o" % name]
    other = Given("read-only", of_role(cross, "default", "p"))
    assert cross({"~/.agent/p/{slug:~/o}/mem/": other})[0][0].split()[1].startswith("~/.agent/p/S")  # a store of a project that it is not of
    assert cross({"~/.agent/p/{slug}/mem/": Given("copy", of_role(cross, "b"))})[0] == ["context    %-26s copy, from sandbox:@b" % ("mem of " + str(cross.project))]
    assert cross({"~/.agent/p/{slug:~/o}/mem/": Given("read-only")})[0][0].split()[1].startswith("~/.agent/p/S")  # and with no store it is a path


def test_x_a_project_that_the_profile_has_no_name_for(cross):
    """Its store may be given at a path: a launch needs no name for it. No channel's path is that project's."""
    assert cross({"~/d/": Given("read-only", of_role(cross, "default", "nameless"))})[0] == ["pointed    %-26s read-only, from sandbox:~/nameless" % "~/d"]


def test_x_two_places_of_one_channel_are_in_the_order_of_their_lines(cross):
    """As they have one name."""
    rows = {"~/.agent/p/{slug:~/o}/mem-2/": "copy", "~/.agent/p/{slug:~/o}/mem/": "read-only"}
    for keys in [*rows], [*rows][::-1]:
        assert cross({k: Given(rows[k], of_role(cross, "default", "o")) for k in keys})[0] == ["searched   %-26s %s, from sandbox:~/o" % ("mem of ~/o", rows[k]) for k in keys]


def test_x_the_order_is_one_in_every_locale(cross):
    """By the characters of the names."""
    names = ["~/B", "~/_a", "~/a", "~/a-b", "~/ab", "~/\u00f6"]
    assert [r.split()[1] for r in cross({n: Given("copy") for n in reversed(names)})[0]] == names


@pytest.mark.parametrize("locale", ["C.UTF-8", "C"])
def test_n_no_name_of_what_crosses_reaches_the_terminal_as_it_is(cross, monkeypatch, locale):
    """Of a path, of its source, and of a project."""
    monkeypatch.setenv("LC_ALL", locale)
    each = {}
    for i, n in enumerate(x for x in FILES if "/" not in x):
        each["~/%d%s" % (i, n)], each["~/s%d" % i], each["~/p%d" % i] = Given("read-write"), Given("copy", Outside("/x/" + n)), Given("copy", of_role(cross, "b", n))
    into, out, _ = cross(each)
    assert len(into) == len(each) == 3 * len(out) > 100 and all(prints(r) and (r.isascii() or locale != "C") for r in (*into, *out))


# ---- A, where the role can act as the user ----

NO = "no -- no GitHub credential here (gh is this role's own; no GH_TOKEN forwarded)"
GH = "[agent]\nproject-env-set = yes\n[channel:gh]\n~/.config/gh/\n"


@pytest.fixture
def act(tmp_path):
    """What the section says of each service, by its name, for LINES of [connect], and for a role that reaches by R, in an ENVIRONment."""
    w = World(tmp_path).profile(GH)
    w.on_disk(GH)
    (w.home / ".config/agent-sandbox").mkdir(parents=True)
    (w.home / ".config/gh").mkdir()

    def said(*lines, account="github.com\n", environ=None, r=None, looks=None, preset="shared"):
        (w.home / ".config/agent-sandbox/allowlist.txt").write_text(account)
        has = {"net": Word("proxy"), **(r or {})}
        g, reached = w.given(*lines, preset=preset), dataclasses.replace(w.reach(), **has)
        x = w.looked(*lines, reached=has, environ=environ, preset=preset, **(looks or {}))
        s = check.Seen(Who(w.contract), reached, g, Told(), Facts(), w.of, "asb")
        first, head, *rows, last = check.acts(s, x, {"HOME": str(w.home), **(environ or {})}).split("\n")
        assert (first, last) == ("", "") and head == "Can act as you at  (an outside service this role can reach, and a credential for it)"
        return {r[2:22].strip(): w.said(r[23:]) for r in rows}
    said.w = w
    return said


def test_a_the_login_is_the_one_in_what_the_role_is_given(act):
    w, user = act.w, act.w.home / ".config/gh/hosts.yml"
    other, own = w.path("@b/gh/own/s"), w.store.slot("gh", "own", w.path("~/.config/gh"))
    w.of_b(("gh", "own", "~/.config/gh", other))
    os.makedirs(other)
    yes = "YES -- a gh login (%s), writes included; git transport allowed"
    read = "gh = read-only sandbox:@b"
    assert act(read)["GitHub"] == "no -- gh is connected to sandbox:@b, which is not logged in" and act("gh = own")["GitHub"] == NO
    live, later = ("no -- gh is connected but not logged in: run `gh auth login` on the host; " + x for x in ("a running role sees it at once", "the next launch has it"))
    assert [act("gh = " + m)["GitHub"] for m in ("read-only", "read-write", "copy-on-write", "copy", "seed-only")] == [live, live, live, later, later]
    user.touch()
    assert act(read)["GitHub"] == "no -- gh is connected to sandbox:@b, which is not logged in" and act("gh = own")["GitHub"] == NO  # the user's is none of theirs
    assert [act("gh = " + m)["GitHub"] for m in ("read-only", "copy")] == [yes % "~/.config/gh, read-only", yes % "~/.config/gh, copy"]
    open(other + "/hosts.yml", "w").close()
    user.unlink()
    assert act(read)["GitHub"] == yes % "sandbox:@b, read-only"
    os.makedirs(own)
    assert act("gh = own")["GitHub"] == NO
    open(own + "/hosts.yml", "w").close()
    assert act("gh = own")["GitHub"] == yes % "this role's own store, own"
    run = w.store.slot("gh", "own", w.path("~/.config/gh"), "run-scoped")
    os.makedirs(run)
    open(run + "/hosts.yml", "w").close()
    assert act("gh = own run-scoped")["GitHub"] == NO  # each run begins with an empty one


def test_a_a_login_in_a_store_that_the_role_keeps_is_its_own(act):
    """The other role has none any more; no sync takes it away."""
    w, its = act.w, act.w.store.slot("gh", "copy", act.w.path("~/.config/gh"))
    w.of_b(("gh", "own", "~/.config/gh", "@b/gh/own/s"))
    (w.home / ".config/gh/hosts.yml").touch()
    none = "no -- gh is connected to sandbox:@b, which is not logged in"
    assert act("gh = copy sandbox:@b")["GitHub"] == none
    os.makedirs(its)
    assert act("gh = copy sandbox:@b")["GitHub"] == none
    open(its + "/hosts.yml", "w").close()
    had = pathlib.Path(w.store.slot("gh", "base", w.path("~/.config/gh")))  # what the other role's had at the last sync
    had.parent.mkdir(parents=True)
    had.write_text('{"hosts.yml": "%s"}' % hashlib.sha256(b"").hexdigest())
    assert act("gh = copy sandbox:@b")["GitHub"] == "YES -- a gh login (this role's own store, copy), writes included; git transport allowed"


def test_a_a_store_that_was_seeded_is_the_roles_from_then_on(act):
    w, seeded = act.w, act.w.store.slot("gh", "seed-only", act.w.path("~/.config/gh"))
    os.makedirs(seeded)
    (w.home / ".config/gh/hosts.yml").touch()
    assert act("gh = seed-only")["GitHub"] == "no -- gh is connected to this role's own store, seeded once, which is not logged in"
    open(seeded + "/hosts.yml", "w").close()
    assert act("gh = seed-only")["GitHub"].startswith("YES -- a gh login (this role's own store, seed-only), ")


def test_a_a_login_of_the_roles_own_in_a_copy_or_a_layer(act):
    """The next launch leaves it there: but for one that a copy had from the source, which has none by now."""
    w, at = act.w, act.w.path("~/.config/gh")
    for mode, kind in ("copy", "copy"), ("copy-on-write", "upper"):
        store = w.store.slot("gh", kind, at)
        os.makedirs(store)
        assert act("gh = " + mode)["GitHub"].startswith("no -- gh is connected but not logged in")
        with open(store + "/hosts.yml", "w") as fh:
            fh.write("mine")
        assert act("gh = " + mode)["GitHub"] == "YES -- a gh login (this role's own store, %s), writes included; git transport allowed" % mode
    had = w.store.slot("gh", "base", at)
    os.makedirs(os.path.dirname(had))
    for text, stays in ('{"hosts.yml": "%s"}' % hashlib.sha256(b"mine").hexdigest(), False), ('{"hosts.yml": "another"}', True), ("{", True), ("[]", True):
        with open(had, "w") as fh:
            fh.write(text)
        assert act("gh = copy")["GitHub"].startswith("YES" if stays else "no -- gh is connected but not logged in"), text


def test_a_a_token_that_the_role_has(act):
    """By the rules of the launch: forwarded; the caller's, under native; or set by the file."""
    yes = "YES -- %s, writes included; git transport allowed"
    have = {"environ": {"GH_TOKEN": "x", "GITHUB_TOKEN": ""}}
    assert act("gh = own", **have)["GitHub"] == NO and act(preset="native", **have)["GitHub"] == yes % "GH_TOKEN, from your shell"
    forward = {"forward": ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN")}
    assert act("gh = own", r=forward, **have)["GitHub"] == yes % "GH_TOKEN, forwarded" and act("gh = own", r=forward)["GitHub"] == NO
    assert act("gh = own", r=forward, looks={"refuses": ("GH_TOKEN",)}, **have)["GitHub"] == NO  # the profile keeps it back
    assert act("gh = own", r={"sets": (("GH_TOKEN", "z"),)})["GitHub"] == yes % "GH_TOKEN, set by [env]"
    both = {"GH_TOKEN": "x", "GITHUB_TOKEN": "y"}
    assert act("gh = own", r=forward, environ=both)["GitHub"] == yes % "GH_TOKEN, forwarded; GITHUB_TOKEN, forwarded"


def test_a_the_agents_own_login_is_there_always(act):
    assert act()["your agent's API"] == act(r={"net": Word("none")}, preset="native")["your agent's API"] == "yes -- your login, the identity every sandbox runs as"


def test_a_the_users_own_login_under_native(act):
    assert act(preset="native")["GitHub"] == NO
    (act.w.home / ".config/gh/hosts.yml").touch()
    assert act(preset="native")["GitHub"] == "YES -- your gh login (~/.config/gh), native, writes included; git transport allowed"


def test_a_what_the_network_lets_it_do(act):
    (act.w.home / ".config/gh/hosts.yml").touch()
    login = "a gh login (~/.config/gh, read-only)"
    git = lambda **r: act("gh = read-only", r=r)["GitHub"]  # noqa: E731
    yes, no = "YES -- %s, writes included; " % login, "no -- a credential (%s), but no GitHub host is reachable" % login
    note = " (proxy mode: binds the tools that use the proxy; strict binds every tool)"
    assert git() == git(net=Word("open")) == git(net=Word("open"), git="refuse", retrieve_only=True) == yes + "git transport allowed" and git(net=Word("none")) == no
    for mode, more in ("proxy", note), ("strict", ""):
        net = Word(mode)
        assert git(net=net, git="fetch") == yes + "git fetches but cannot push" + more and git(net=net, git="refuse") == yes + "git transport refused" + more
        assert git(net=net, retrieve_only=True) == "read only -- %s; retrieve-only refuses every write and GraphQL mutation; git transport allowed%s" % (login, more)
        assert git(net=net, deny=("github.com",)) == no and git(net=net, deny=("github.com",), allow=("api.github.com",)) == yes + "git transport allowed"
    lists = lambda account, **r: act("gh = read-only", account=account, r=r)["GitHub"] != no  # noqa: E731
    assert lists("", net=Word("open")) and not lists("", net=Word("none"))  # with no proxy no list is asked
    assert not lists("# github.com\n") and lists("", public=True) and lists("", allow=(".github.com",)) and lists(" .GitHub.com # x\n") and not lists("", public=True, deny=(".github.com",))


def test_a_ssh_and_the_variables_that_are_named_like_a_credential(act):
    assert act()["SSH"] == "only the hosts a launch names with --ssh, through the broker" and act(r={"net": Word("none")})["SSH"] == "no -- no network"
    s = act(r={"ssh": (("a.example", ("[ssh]", "--ssh")), ("b.example", ("[ssh:a]",))), "forward": ("MY_KEY", "EDITOR", "DB_PASSWORD", "GH_TOKEN")})
    assert s["SSH"].startswith("a.example ([ssh], --ssh), b.example ([ssh:a]) -- through the broker; plus any host a launch names with --ssh; ")
    assert list(s) == ["your agent's API", "GitHub", "SSH", "MY_KEY", "DB_PASSWORD"] and s["MY_KEY"] == "forwarded from your shell when set: acts wherever its service is reachable"


def test_a_what_the_proxy_lets_through_is_the_proxys_own_word(tmp_path, monkeypatch):
    """Over lists at random, beside the functions of components/allowlist_addon.py."""
    monkeypatch.setenv("HOME", str(tmp_path))
    for name, path in ("mitmproxy.http", "tests/helpers/mitmproxy_stub.py"), ("allowlist_addon", "components/allowlist_addon.py"):
        spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
        addon = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(addon)
        if name == "mitmproxy.http":
            package = types.ModuleType("mitmproxy")
            package.http, package.ctx = addon, None
            monkeypatch.setitem(sys.modules, "mitmproxy", package)
            monkeypatch.setitem(sys.modules, name, addon)
    w = World(tmp_path / "w").profile("[allow]\nown.example\n")
    account = w.home / ".config/agent-sandbox/allowlist.txt"
    account.parent.mkdir(parents=True)
    monkeypatch.setattr(addon, "ALLOWLIST_PATH", account)
    rng, hosts, seen = random.Random(7), ("github.com", "api.github.com", "x.api.github.com", "own.example", "com"), set()
    lines = [*hosts, *("." + h for h in hosts), "GitHub.com", "hub.com", ".hub.com"]
    odd = ("GitHub.com.", ".api.github.com.", "\uff47ithub.com", "github..com", "*.github.com", "github.com:443")  # the account's own list has whatever the user wrote
    for n in range(300):
        pick = lambda most: tuple(rng.sample(lines, rng.randrange(most)))  # noqa: E731
        a = Asked("proxy", "", pick(3), pick(3), False, rng.random() < 0.2, "")
        account.write_text("".join("%s%s\n" % (x, rng.choice(("", " # c", "  "))) for x in (*pick(4), *rng.sample(odd, rng.randrange(2)))) + "# api.github.com\n\n", encoding="utf-8")
        session = tmp_path / str(n)
        session.mkdir()
        for name, text in lists(a, w.contract, "s", lambda *_: None).items():
            (session / name).write_text(text)
        for h in hosts:
            want = not addon._is_denied(h, session) and (addon._is_allowed(h, *addon._load_allowlist(session)) or addon._session_has(session, "hosts-public.txt"))
            assert lets(h, a, w.contract, {"HOME": str(w.home)}) == want, (h, a, account.read_text())
            seen.add((h, want))
    assert len(seen) >= 2 * len(hosts) - 1  # the profile's own is never denied by its name
