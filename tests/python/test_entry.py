"""The one question that the engine asks of every line (agent_sandbox/entry.py, #504, Stage 5a): which lines are done where they are read, and with what words; what the answer
has for the others, and of which role it is, by the names that the engine has for it (launch/names.py); and what the engine takes for no answer. What a line says: test_line.py, whose lines are
used here; who runs: test_who.py. The engine's side of it, by the real asb: tests/unit/line.bats."""

import contextlib
import functools
import os
import re
import signal
import subprocess
import sys
import time

import pytest
from test_line import LINES, READS, SPELT, VALUES, VERBS_OF_A_ROLE

from agent_sandbox import cli, core, entry, trust
from agent_sandbox.core import approval, line, module, profiles
from agent_sandbox.core.agent import Level, Levels
from agent_sandbox.core.external import profile
from agent_sandbox.core.links import Link, Record
from agent_sandbox.core.logins import Login
from agent_sandbox.launch.given import Briefed, Handed
from conftest import ROOT
from system_path import SYSTEM, a_bwrap
from who_harness import PROFILES, Place

OURS = 3417  # a status that is a verb's


class Run:
    """asb in a PROJECT, with these PROFILES: a call with a line's words gives (status, the answer's fields, the words that a verb was run with)."""

    def __init__(self, tmp, monkeypatch, project, home, profiles, slug="-proj"):
        self.tmp, self.monkeypatch, self.home, self.profiles, self.slug, self.dotfile = tmp, monkeypatch, home, profiles, slug, project / ".agent-sandbox"
        monkeypatch.chdir(project)
        (tmp / "models/roles").mkdir(parents=True)
        (tmp / "models/roles/agent-sandbox").touch()

    def __call__(self, words, marked="", one="", terminal=False, **environ):
        ran = []
        with open(self.tmp / "answer", "wb") as fh:
            self.monkeypatch.setattr(entry, "ANSWER", os.dup(fh.fileno()))
        self.monkeypatch.setattr(os, "isatty", lambda fd: terminal)
        facts = entry.Asb("/app/agent-sandbox", "/bin/asb", "asb", str(self.profiles), "/tools", self.slug, "/scratch", "-scratch", "C.UTF-8", str(self.tmp / "models"), marked, one)
        status = entry.main([*facts, "--", *(words.split() if isinstance(words, str) else words)], {"HOME": str(self.home), "PATH": SYSTEM, **environ}, lambda argv: ran.append(argv) or OURS)
        fields = [re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], f[1:]) for f in (self.tmp / "answer").read_text(encoding="utf-8", errors="surrogateescape").split("\n")[:-1]]
        return status, fields, ran[0] if ran else None


@pytest.fixture
def asb(tmp_path, monkeypatch):
    """With the shipped profiles, and claude as asb installs it."""
    project, home = tmp_path / "proj", tmp_path / "home"
    program = home / ".local/state/agent-sandbox/claude/install/2.1.300/claude"
    program.parent.mkdir(parents=True)
    program.touch(mode=0o755)
    (program.parent.parent / "current").symlink_to("2.1.300")
    project.mkdir()
    return Run(tmp_path, monkeypatch, project, home, os.path.join(ROOT, "profiles"))


@pytest.fixture
def place(tmp_path):
    """The host that test_who.py has: eight ways for a profile to be, accounts, roles that run."""
    return Place(tmp_path / "host")


@pytest.fixture
def at(place, tmp_path, monkeypatch):
    """asb there."""
    run = Run(tmp_path, monkeypatch, place.project, place.home, place.profiles, place.slug)
    return lambda words, **kw: run(place.words(words), PATH="%s:%s" % (place.bin, SYSTEM), **kw)


def told(fields):
    """What the engine is told: name -> value, or values; the contract's as `own NAME`, conda's variables as `env NAME`; and a map's, by the key that stands before."""
    out, key = {}, ""
    assert fields[-3:] == ["closed", "", ""], fields
    for how, name, value in zip(fields[:-3:3], fields[1:-3:3], fields[2:-3:3], strict=True):
        assert how in ("set", "add", "own", "env", "key", "of")
        if how == "key":
            key = name
        elif how == "of":
            assert key and key not in out.get(name, {})
            out.setdefault(name, {})[key] = value
        elif how == "add":
            out.setdefault(name, []).append(value)
        elif how == "own":
            out.setdefault("own " + name, []).append(value)
        elif how == "env":
            out["env " + name] = value
        else:
            out[name] = value
    return out


# ---- done where it is read ----

HERE = {
    "--install claude@2.1.3": ["install", "PROFILES", "asb", "/tools", "claude@2.1.3"],
    "--install claude --from f": ["install", "PROFILES", "asb", "/tools", "claude", "f"],
    "--install claude --from f --sha256 0a": ["install", "PROFILES", "asb", "/tools", "claude", "f", "0a"],
    "--set-default-agent": ["set-default-agent", "PROFILES", "asb", "/app/agent-sandbox"],
    "--set-default-agent claude": ["set-default-agent", "PROFILES", "asb", "/app/agent-sandbox", "claude"],
    "--list": ["list", "PROFILES", "asb", "-scratch", "-proj", ""],
    "--list word": ["list", "PROFILES", "asb", "-scratch", "-proj", "word"],
    "--list-all word": ["list", "PROFILES", "asb", "-scratch", "", "word"],
    "--account=x --agent claude --login": ["login", "/app/agent-sandbox", "asb", "PROFILES", "/tools", "/bin/asb", "/scratch", "-scratch", "C.UTF-8", "--agent=claude", "--account=x"],
    "--apply [allow] a.example -x": ["apply", "/app/agent-sandbox", "asb", "", "", "", "PROFILES", "-proj", "PROJECT", "[allow]", "a.example", "-x"],
    "--all --profile claude --apply [allow] a": ["apply", "/app/agent-sandbox", "asb", "claude", "all", "", "PROFILES", "-proj", "PROJECT", "[allow]", "a"],
    "--apply --yes [allow] a --yes": ["apply", "/app/agent-sandbox", "asb", "", "", "yes", "PROFILES", "-proj", "PROJECT", "[allow]", "a", "--yes"],
}


def sets(x):
    """What the file gives the variables inside, as the launch is handed it."""
    return Handed.read(x["_given"]).reach.sets


def denied(x):
    """The hosts that are, the same."""
    return list(Handed.read(x["_given"]).reach.deny)


@pytest.mark.parametrize("words", HERE)
def test_a_verb_that_needs_nothing_of_the_engines_is_done_with_its_words_and_its_status_after_the_answer_says_so(asb, words):
    assert asb(words) == (OURS, ["ended"], [w.replace("PROFILES", os.path.join(ROOT, "profiles")).replace("PROJECT", os.getcwd()) for w in HERE[words]])


@pytest.mark.parametrize("words, said, counts", [
    ("--init roles", {}, []), ("--init roles a=2 b=0", {}, ["a=2", "b=0"]), ("--init roles --env e", {"env": "e"}, []), ("--init roles --shared-env=/p/q=r a=1", {"env": "/p/q=r", "shared": "1"}, ["a=1"]),
    ("--init roles --env-dir d --env-dir e", {"env-dir": "e", "env-dir-set": "1"}, []), ("--init roles --conda-base host", {"conda-base": "host", "conda-base-set": "1"}, []), ("--init roles --no-env", {"no-env": "1"}, []),
    ("--init roles --enable-gpu", {"gpu": "enable"}, []), ("--init roles --enable-gpu --disable-gpu", {"gpu": "disable"}, []),
])
def test_the_words_of_init(asb, tmp_path, words, said, counts):
    want = {"engine": "/app/agent-sandbox", "invoked": "asb", "slug": "-proj", "profiles": asb.profiles, "models-dir": str(tmp_path / "models"), "model": "roles", "env": "", "shared": "0", "gpu": "", "env-dir": "", "env-dir-set": "0", "conda-base": "", "conda-base-set": "0", "no-env": "0", **said}
    status, fields, ran = asb(words)
    cut = ran.index("--")
    assert (status, fields, ran[0], ran[cut + 1:]) == (OURS, ["ended"], "init", counts) and dict(zip(ran[1:cut:2], ran[2:cut:2], strict=True)) == {"--" + k: v for k, v in want.items()}


def test_a_refusal_is_said_after_the_answer_says_that_the_line_ended_and_nothing_is_done(asb, capfd):
    asb.dotfile.write_text("[allow:+(a)]\nx\n")  # which gives no policy, and is not read for a line that is refused
    for words in ("--nosuch", "--delete --status", "--trust x", "--init"):
        assert asb(words) == (2, ["ended"], None)
        out, err = capfd.readouterr()
        assert not out and err.startswith("agent-sandbox: ") and err.count("\n") == 1 and "allow" not in err
    asb("--init")
    assert "(shipped: roles)" in capfd.readouterr().err


def test_the_usage_and_the_version(asb, capfd):
    with open(os.path.join(ROOT, "agent_sandbox/cli/usage.txt"), encoding="utf-8") as fh:
        text = fh.read()
    for words in ("--help", "-h", "--engine-help claude", "--delete --help", "--role a --delete -h --role=c"):
        assert asb(words) == (0, ["ended"], None) and capfd.readouterr() == (text, "")
    assert asb("--version") == (0, ["ended"], None) and capfd.readouterr() == ("agent-sandbox unknown\n", "")


def test_the_usage_has_each_flag_and_each_verb_and_no_other():
    words = set(re.findall(r"(?m)^  (?:\[--agent AGENT\] --account NAME )?(--?[a-z-]+)", cli.usage()))
    assert words == ({*line.FLAGS, *line.VERBS, *line.HELP} - {"", "--help"}) and "-h, --help" in cli.usage()


def test_the_version_of_an_install_and_of_a_checkout(tmp_path):
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    assert cli.version(str(tmp_path), env) == "agent-sandbox unknown"
    (tmp_path / "VERSION").write_text("1.2\n")
    assert cli.version(str(tmp_path), env) == "agent-sandbox 1.2"
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.org"]
    (tmp_path / ".gitattributes").write_text("VERSION filter=f\n")
    for words in (["init", "-q"], ["add", "VERSION", ".gitattributes"], ["commit", "-qm", "x"], ["tag", "v9"]):
        subprocess.run([*git, *words], env=env, check=True)
    program = tmp_path / "program"
    program.write_text('#!/bin/sh\ntouch "%s/ran"\ncat 2>/dev/null\n' % tmp_path)
    program.chmod(0o755)
    for key in ("core.fsmonitor", "filter.f.clean", "filter.f.process", "core.pager", "alias.describe", "core.sshCommand"):
        subprocess.run([*git, "config", key, str(program)], env=env, check=True)
    (tmp_path / "VERSION").write_text("1.3\n")  # a change in the tree
    assert cli.version(str(tmp_path), env) == "agent-sandbox 1.3 (v9)"
    assert not (tmp_path / "ran").exists()  # the commit alone was asked for
    subprocess.run([*git, "tag", "-a", "-m", "m", "v10"], env=env, check=True)
    tag = subprocess.run([*git, "rev-parse", "v10"], env=env, check=True, capture_output=True, text=True).stdout.strip()
    (tmp_path / ".git/objects" / tag[:2] / tag[2:]).unlink()  # a tag whose object is gone
    for key, value in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "o"), ("remote.o.promisor", "true"), ("remote.o.url", "ssh://h.example/x"), ("protocol.ext.allow", "always")):
        subprocess.run([*git, "config", key, value], env=env, check=True)
    program.write_text('#!/bin/sh\ntouch "%s/ran"\nexit 1\n' % tmp_path)
    for url in ("ssh://h.example/x", "ext::" + str(program)):
        subprocess.run([*git, "config", "remote.o.url", url], env=env, check=True)
        assert cli.version(str(tmp_path), env) == "agent-sandbox 1.3 (v9)"
        assert not (tmp_path / "ran").exists(), url
    (tmp_path / ".build").write_text("v9-4-gabc\n")
    assert cli.version(str(tmp_path), env) == "agent-sandbox 1.3 (v9-4-gabc)"


def test_what_runs_on_the_host_only_is_refused_where_one_sign_says_that_this_is_a_sandbox(asb, capfd):
    for words in ("--login", "--install claude", "--set-default-agent"):
        assert asb(words, marked="1") == (2, ["ended"], None)
        assert words.split()[0] + " runs on the host: " in capfd.readouterr().err


# ---- the project's file ----

def test_the_review_comes_first_where_it_is_due_and_the_line_goes_by_the_file_as_it_then_is(asb, monkeypatch, capfd):
    asked = []
    monkeypatch.setattr(trust.Trust, "asked", lambda self, **how: asked.append((self.facts.chosen, how)) or answer(self))
    declined = [Link("/p/l", (), "/t", "dir", "copy")]

    def answer(self):
        if yes:
            approval.Record(self.facts.project, self.facts.home).approve(approval.now(self.facts.project, self.facts.home).content)
        return 0, declined
    for yes, words, named in ((False, "claude", ""), (True, "claude", ""), (False, "--role a --agent claude", ""), (True, "--profile claude", "claude"), (False, "--delete claude", ""), (False, "--profile claude --exec true", "claude")):
        asb.dotfile.write_text("[deny]\nx.example\n[connect:*]\n")
        with contextlib.suppress(FileNotFoundError):
            approval.Record(str(asb.dotfile.parent), str(asb.home)).forget()
        asked.clear()
        status, fields, _ = asb(words, terminal=True)
        assert asked == [(named, {"launching": True})]
        if yes:
            assert status == 0 and denied(told(fields)) == ["x.example"] and told(fields)["_links_declined"] == [declined[0].line]
        elif words != "--delete claude":
            assert (status, fields) == (1, ["ended"]) and "has never been approved" in capfd.readouterr().err
    yes = False
    asb.dotfile.write_text("[deny]\ny.example\n")
    asked.clear()
    assert asb("claude", terminal=True, marked="1")[1] == ["ended"] and len(asked) == 1  # which withholds the offer of an install alone
    asked.clear()
    for words in ("--status claude", "claude agents", "--check claude"):
        asb(words, terminal=True)
    assert asb("claude")[1] == ["ended"] and asked == []


def test_check_reviews_the_file_before_its_answer_and_once_for_several_profiles(asb, monkeypatch):
    seen = []
    monkeypatch.setattr(trust.Trust, "checked", lambda self, whole: seen.append((self.facts.chosen, whole)) or refused)
    for refused, words, want in ((0, "--check claude", ("", False)), (0, "--check --all --agent claude", ("claude", True)), (1, "--check claude", ("", False))):
        seen.clear()
        status, fields, _ = asb(words)
        assert seen == [want] and (status, fields[:1]) == (refused, ["ended"] if refused else ["set"])
    seen.clear()
    assert asb("--check --profile claude", one="one")[0] == 0 and seen == []


def test_roles_asks_before_it_is_answered(asb, monkeypatch, capfd):
    def opens(self):
        raise core.Refused(1, "no")
    assert asb("--roles a")[1][-3:] == ["closed", "", ""]
    monkeypatch.setattr(trust.Trust, "opens", opens)
    assert asb("--roles a") == (1, ["ended"], None) and capfd.readouterr().err == "agent-sandbox: no\n"


def test_a_file_that_gives_no_policy_stops_every_line_that_reads_it_but_one_that_stops_or_looks_at_what_runs(asb, capfd):
    asb.dotfile.write_text("[allow:+(a)]\nx\n")
    for words in ("claude", "--profile claude --exec true", "--trust", "--check", "--delete", "--reset skills", "--roles a", "--summarize", "--role a --serve", "--apply [allow] y", "--setup-remote hosta"):
        assert asb(words) == (1, ["ended"], None)
        assert "extended pattern" in capfd.readouterr().err
    for words in ("--status", "--shutdown"):
        status, fields, _ = asb(words)
        assert status == 0 and fields[-3:] == ["closed", "", ""] and "extended pattern" in capfd.readouterr().err
    for words in ("--list", "--install claude", "--init roles", "--login"):
        assert asb(words)[0] == OURS and not capfd.readouterr().err


# ---- the answer ----

# what the engine reads of the line itself (cli/__init__.py); each other name is who runs, or the file's
OF_THE_LINE = set("""_do_exec _do_check _do_status _do_shutdown _do_delete _do_serve _do_summarize _roles_set _roles _roles_flags _reset_connection _ssh_unrestricted
_ssh_key _ssh_timeout _preset_flag _overlay_flag _agent_flag _account_flag _summ_flags _serve_flags _serve_given
_setup_remote _setup_remote_port _setup_remote_verb _as_quiet _line_own""".split())


# what the sandbox may reach (names.of_reach)
OF_THE_REACH = set("""_knob_net _allow_hosts _knob_seccomp _seccomp_src _knob_gpu _knob_gpu_devices _gpu_devices_from _knob_briefing _knob_forward
_proxy_port _ssh_hosts _knob_conda_write _knob_conda_pkgs _conda_mode _host_ports _agent_ports _host_none _agent_none
_keeper_join_host_ports _keeper_join_agent_ports _keeper_join_forward""".split()) | {"env CONDA_" + x for x in ("PREFIX", "DEFAULT_ENV", "SHLVL")}


MAPS = {"_connect_mode", "_connect_where", "_connect_scope", "_connect_sandbox"}
OF_WHAT_IT_IS_TOLD = {"_context_path", "_context_plan", "_context_rescue", "_briefing_inside"}  # names.of_told
OF_WHAT_IS_GIVEN = MAPS | {"_preset", "_overlay_mode", "_given", "_join_not_compared"}


def of_the_line(x):
    return {k: v for k, v in x.items() if k in OF_THE_LINE}


def test_what_the_engine_is_told_of_a_line(asb):
    x = told(asb("--profile sshd --role a --ssh hosta --ssh=hostb --allow a.example --host-port 5432 --agent-port 8000 --connect skills=own --overlay off --preset isolated --ssh-timeout 30m --resume --verbose --profile claude claude -p")[1])
    assert of_the_line(x) == {
        "_overlay_flag": "off", "_preset_flag": "isolated", "_ssh_timeout": "30m", "_as_quiet": "0", "_line_own": "25"}
    assert told(asb("claude --role b")[1])["_line_own"] == "0" and all(told(asb("claude", AGENT_SANDBOX_VERBOSE=v)[1])["_as_quiet"] == "0" for v in ("on", "1"))
    assert "_as_quiet" not in told(asb("claude", AGENT_SANDBOX_VERBOSE="off")[1])
    verbs = {v: "_do_" + v[2:] for v in ("--exec", "--check", "--status", "--shutdown", "--delete", "--serve", "--summarize")} | {"--reset": "_reset_connection", "--roles": "_roles_set", "--setup-remote": "_setup_remote"}
    for verb, name in verbs.items():
        x = told(asb(READS[verb][0])[1])
        assert name in x and not (set(verbs.values()) - {name}) & x.keys(), verb


@pytest.mark.parametrize("verb", ["", "--exec", "--serve", "--status", "--shutdown", "--delete", "--reset", "--summarize", "--check", "--roles", "--setup-remote"])
def test_every_flag_of_a_line_is_in_what_the_engine_is_told(asb, verb):
    """None is lost between the line and the engine: with it the answer is another than without. A flag added later is under this from its first day. What a sandbox may reach is of no use
    to a line that has none to start or to join."""
    n = 0
    bare = {"": "claude", "--exec": "--profile claude --exec true", "--serve": "--role a --serve claude", "--reset": "--reset skills", "--roles": "--roles a", "--setup-remote": "--setup-remote hosta"}.get(verb, verb)
    without = asb(bare)[1]
    for flag in line.FLAGS:
        words = [flag, *([VALUES.get(flag, "x")] if line.FLAGS[flag].value else [])]
        status, fields, _ = asb([*words, *bare.split()])
        if fields == ["ended"] or flag == "--role" and verb == "--setup-remote" or flag == "--profile" and verb != "--roles" and verb != "--serve" or flag == "--all":
            continue  # it does not go with the verb, or the verb is of no role, or has it already
        if flag in ("--allow", "--ssh", "--host-port", "--agent-port", "--connect") and verb in ("--status", "--shutdown", "--delete", "--reset", "--setup-remote"):
            assert told(fields) == {**told(without), "_line_own": told(fields)["_line_own"]}, flag
            continue
        a, b = ({k: v for k, v in told(f).items() if k != "_line_own"} for f in (fields, without))
        assert a != b, flag
        n += 1
    assert n >= (3 if verb in ("--setup-remote", "--roles") else 8)


def test_the_words_that_asb_starts_itself_with(asb):
    x = told(asb("--role a --agent claude --account=w --ssh hosta --summarize")[1])
    assert x["_summ_flags"] == ["--role", "a", "--account=w", "--ssh", "hosta"]
    x = told(asb("--role a --connect=./--serve=own --serve --agent=claude --allow a.example")[1])  # a value is no flag
    assert x["_serve_given"] == ["--role", "a", "--connect=./--serve=own", "--agent=claude", "--allow", "a.example"] and x["_serve_flags"] == ["--role", "a", "--connect=./--serve=own", "--allow", "a.example"]
    x = told(asb("--verbose --roles a b --agent claude --serve --account w --preset isolated")[1])
    assert (x["_roles"], x["_roles_flags"], x["_do_serve"]) == (["a", "b"], ["--verbose", "--serve", "--preset", "isolated"], "1")
    for words, want in (("hosta", {}), ("hosta --port 0.0.0.0:22", {"_setup_remote_port": "0.0.0.0:22"}), ("hosta --status", {"_setup_remote_verb": "status"})):
        x = told(asb("--setup-remote " + words)[1])
        assert {k: v for k, v in x.items() if k.startswith("_setup")} == {"_setup_remote": "hosta", **want}


# ---- what the sandbox may reach ----

REACH = """[connect:*]
[net]
mode = none
retrieve-only = on
hosts = public
git = fetch
host-port = 5555
[net:a]
git = refuse
[allow]
b.example
[deny]
c.example
[ssh:a]
hostb
[permissions]
Read
[permissions:a]
Bash
[env]
FOO
[gpu]
devices = /dev/a
[seccomp]
mode = off
[conda]
base = host
name = x
write = 1
pkgs = ~/p
"""


@pytest.fixture
def reached(place, at, tmp_path):
    """at(LINE) for a project whose file, REACH, is in force, on a host with conda."""
    base = tmp_path / "cb"
    (base / "envs/x/conda-meta").mkdir(parents=True)
    place.file(REACH)
    return functools.partial(at, MAMBA_ROOT_PREFIX=str(base)), str(base)


def test_what_the_engine_is_told_of_the_reach(reached, place, capfd):
    run, base = reached
    x = told(run("--role a --allow a.example --ssh hosta --host-port 05432 --agent-port 8000 --agent-port 0.0.0.0:2222 plain", AGENT_SANDBOX_FORWARD="BAR:BAZ", AGENT_SANDBOX_NET="strict", CONDA_PREFIX="/gone", CONDA_SHLVL="2")[1])
    want = {"_knob_net": "strict", "_allow_hosts": ["a.example", "b.example"], "_knob_seccomp": "off", "_seccomp_src": "",
            "_knob_gpu": "on", "_knob_gpu_devices": "/dev/a", "_gpu_devices_from": "[gpu] devices", "_knob_briefing": "on", "_knob_forward": "BAR BAZ FOO",
            "_ssh_hosts": ["hosta", "hostb"],
            "_knob_conda_write": "1", "_knob_conda_pkgs": "%s/p" % place.home, "_conda_mode": "host", "_host_ports": ["5432", "5555"], "_agent_ports": ["8000", "0.0.0.0:2222"], "_keeper_join_host_ports": ["5432"], "_keeper_join_agent_ports": ["8000", "0.0.0.0:2222"], "_keeper_join_forward": ["BAR", "BAZ"],
            "env CONDA_PREFIX": base + "/envs/x", "env CONDA_DEFAULT_ENV": "x", "env CONDA_SHLVL": "2"}
    assert {k: x.get(k) for k in want} == want and denied(x) == ["c.example"] and not {"_host_none", "_agent_none"} & x.keys()
    r = Handed.read(x["_given"]).reach
    assert (r.retrieve_only, r.public, r.git, r.conda.base, [w.value for w in r.rules], r.ssh) == (True, True, "refuse", base, ["Read", "Bash"], (("hosta", ("--ssh",)), ("hostb", (".agent-sandbox [ssh:a]",))))
    # what a word of the file's gives way to is said, and what is used with --verbose alone
    assert capfd.readouterr().err == "agent-sandbox: AGENT_SANDBOX_NET=strict is used, and not [net] mode = none of .agent-sandbox\n"
    run("--role a --verbose plain")
    assert "agent-sandbox: using [net] mode = none from .agent-sandbox\n" in capfd.readouterr().err


def test_a_line_with_no_sandbox_to_start_or_join_is_told_nothing_of_the_reach(reached, capfd):
    run, _ = reached
    for words in ("--status plain", "--shutdown plain", "--delete plain", "--reset ./x/ plain", "--preset none plain"):
        x = told(run("--role a --ssh-key /dev/null " + words, AGENT_SANDBOX_NET="none of them")[1])
        assert not {"_knob_net", "_knob_briefing", "_conda_mode", "_given", "env CONDA_PREFIX"} & x.keys(), words
    told(run("--role a --allow a.example --preset none plain")[1])
    assert "agent-sandbox: --ssh*/--allow do nothing under --preset none: there is no sandbox to open\n" in capfd.readouterr().err


def test_a_reach_that_is_refused_ends_the_line_and_check_shows_the_file_first(reached, capfd):
    run, _ = reached
    said = "AGENT_SANDBOX_NET='x' is none of proxy, strict, open, none"
    assert run("--role a plain", AGENT_SANDBOX_NET="x")[:2] == (2, ["ended"]) and capfd.readouterr().err == "agent-sandbox: %s\n" % said
    status, fields, _ = run("--role a --check plain", AGENT_SANDBOX_NET="x")
    x = told(fields)
    assert (status, x["_check_said"], x["_check_ends"]) == (0, said, "2") and "profile" not in x
    err = capfd.readouterr().err
    assert said not in err and err.endswith("agent-sandbox: check: approved and unchanged since; a launch uses it\n")  # the file's review, and what refuses the line after it


# ---- who runs, and what the files say of it, by the engine's names ----

LEVELS = "[agent]\ncommand = fake\naccount = x\neffort = high\nauto-compact = off\ncontext-plan = 50%\ncontext-rescue = 9\n"


def test_what_the_engine_is_told_of_a_launch_by_a_role_of_the_files(place, at):
    place.file("[connect:*]\n[agent:a]\ncommand = BIN/fakebin --all  two\n" + LEVELS.replace("command = fake\n", ""))
    (place.bin / "fakebin").symlink_to("plain")
    x = told(at("--role a --profile fake --agent BIN/fakebin --resume")[1])
    assert (x["_cmd_word"], x["_self_cmd"], x["_agent_cmd_from"], x["_args_after"], "_args_before" in x, "_cmd_typed" in x) == (str(place.bin / "fakebin"), "--profile fake", "line", ["--continue"], False, False)
    place.file("[connect:*]\n[agent:a]\ncommand = fake --all  two\n" + LEVELS.replace("command = fake\n", ""))
    x = told(at("--role a")[1])
    version, record = place.state / "fake/install/2.1.300", Record(str(place.project), str(place.home))
    assert {k: v for k, v in x.items() if k not in OF_THE_LINE | OF_THE_REACH | OF_WHAT_IS_GIVEN | OF_WHAT_IT_IS_TOLD and not k.startswith(("own ", "_df_", "_lf_text", "_lf_sha"))} == {
        "profile": "fake", "_role": "a", "_lf_from": "--role", "_cmd_word": "fake", "_self_cmd": "fake", "_agent_cmd": ["fake", "--all", "two"], "_agent_cmd_from": "dotfile:[agent:a]", "_args_before": ["--all", "two"],
        "profile_bin": str(version / "fakebin"), "profile_bin_dir": str(version), "_agent_version": "2.1.300", "_versions_said": ["2.1.300\tuntested\tfake 2.1.300 (untested with asb)"],
        "_acct_name": "x", "_acct_from": ".agent-sandbox [agent] account", "_acct_dir": str(place.state / "fake/accounts/x"), "_acct_wrong": "", "_lf_unapproved": "", "_links_view": record.view("fake", "a")}
    assert (x["_context_plan"], x["_context_rescue"]) == ("50", "9")
    levels = Handed.read(x["_given"]).starts.levels
    assert levels == Levels(Level("high", "[agent]"), Level("off", "[agent]"), Level("50%", "[agent]"), Level("9", "[agent]"))


def test_what_the_engine_is_told_of_what_is_given(asb, capfd):
    """A key, then what each map has of it, a path by its place. What is said of it all is said here."""
    home, project = asb.home, asb.dotfile.parent
    (project / "b.md").write_text("x\n")
    x = told(asb(["--role", "a", "--check", "--verbose", "--preset", "shared", "--overlay", "off", "--connect", "~/d/ = copy outside:~/o run-scoped", "--connect", "gh = read-only sandbox:@b", "--connect", "project = read-only", "--connect", "~/e = own", "claude"])[1])
    paths = [str(home / "d"), str(home / "e")]
    of = lambda key: {m: x[m][key] for m in MAPS if key in x[m]}  # noqa: E731
    assert (x["_preset"], x["_overlay_mode"], [k for k in x["_connect_mode"] if "/" in k]) == ("shared", "off", paths) and "project" not in x["_connect_mode"]
    assert of(paths[0]) == {"_connect_mode": "copy", "_connect_where": "--connect", "_connect_scope": "run-scoped"}
    assert of("gh") == {"_connect_mode": "read-only", "_connect_where": "--connect", "_connect_scope": "", "_connect_sandbox": "%s\tb\tsandbox:@b" % project}
    assert of("skills") == {"_connect_mode": "read-write", "_connect_where": "preset shared", "_connect_scope": ""}
    has = Handed.read(x["_given"]).channels
    assert has.lacking == ("gh: gh is not logged in: run `gh auth login` on the host; a running role sees it at once",) and has.briefed is None
    said = capfd.readouterr().err
    assert "agent-sandbox: connect: ~/e = own (--connect)\n" in said and "agent-sandbox: %s\n" % has.lacking[0] in said


def test_the_policy_that_check_prints_is_of_what_the_launch_goes_by(asb):
    """And of the profile's script, what it alone says."""
    x = told(asb(["--role", "a", "--check", "--connect", "~/d/ = own", "claude"])[1])
    policy = x["_check_text"].split("\n\n")[0].splitlines()
    rows = policy[next(i for i, r in enumerate(policy) if r.startswith("  channel or path ")):]
    assert policy[:2] == ["", "Policy: profile claude, role a (--role), preset inherit"] and "  auto-compact: off -- the default for a role; given by profile claude in the briefing's settings" in policy
    assert len([r for r in policy if r.startswith("  network: the agent's own telemetry is refused and not reported to it (")]) == 1
    assert rows[-2:] == ["  %-28s %-15s %-24s %s" % r for r in (("project", "read-write", "the working tree", "default"), ("~/d/", "own", "the same path", "--connect"))] and rows[1].split()[2:] == ["native", "preset", "inherit"]
    assert "_check_text" not in told(asb("--role a claude")[1])


def test_the_sections_that_check_prints_in_their_order(place, at, tmp_path):
    """One text, each section behind an empty line; what a launch would do is its end. And what only --verbose shows, by the flag and by the variable."""
    (place.profiles / "plain/agent-sandbox").write_text("[agent]\ncommand = plain\nbase = ~/.plain\n[channel:one]\n{base}/one/\n[channel:cold]\nreach = never\n{base}/cold/\n")
    (place.home / ".plain/new").mkdir(parents=True)
    source, env = tmp_path / "source", tmp_path / "env"
    (env / "conda-meta").mkdir(parents=True)
    source.mkdir()
    (env / "lib/python3.12/site-packages/d-1.dist-info").mkdir(parents=True)
    (env / "lib/python3.12/site-packages/d-1.dist-info/direct_url.json").write_text('{"url": "file://%s", "dir_info": {"editable": true}}' % source)
    place.file("[connect]\ncold = copy\ncold = read-only\n~/d/ = read-write\n")
    says = lambda words, **environ: told(at(words, CONDA_PREFIX=str(env), **environ)[1])["_check_text"]  # noqa: E731
    first, *sections = (text := says("--role a --check --profile plain --preset isolated")).split("\n\n")
    assert [x.split("\n")[0].split("  (")[0] for x in (first.removeprefix("\n"), *sections)] == [
        "Policy: profile plain, role a (--role), preset isolated", "The conda env %s imports from source trees this role cannot read (editable installs):" % env, "Lines with no effect for role a:", "Reaches this session",
        "Leaves this session", "This role's own, reaching no other session: one", "Can act as you at", "Unclassified in ~/.plain", "Binds, outer first:", "check: a launch would apply the above"]
    never = "  never      cold                       yours, read live\n"
    assert never not in text and never in says("--role a --check --profile plain --verbose") and never in says("--role a --check --profile plain", AGENT_SANDBOX_VERBOSE="1")


def test_the_table_of_what_a_launch_binds_has_the_account_and_says_that_a_launch_asks(place, at):
    """The role's account, in the place of the agent's own state; and a file that nobody has approved."""
    says = lambda words: told(at("--role a %s --check fake" % words)[1])["_check_text"].splitlines()  # noqa: E731
    place.file("[connect:*]\n")
    of_base = "account x: ~/.local/state/agent-sandbox/fake/accounts/x (its state directory)"
    assert [r for r in says("--account x") if r.endswith(of_base)] and not [r for r in says("") if r.endswith(of_base)]
    assert says("")[-1] == "check: a launch would apply the above"
    place.file("[connect:*]\n", "new")
    assert says("")[-1] == "check: a launch would ask about what is said above first, and is refused where nobody can answer"


def of_section(text, head):
    """The rows under HEAD in TEXT, a --check's."""
    return next(x for x in text.split("\n\n") if x.startswith(head)).split("\n")[1:]


def test_what_check_says_of_the_shipped_claude_profile_s_channels(asb):
    """What is in every session's context first, then what is found when the agent looks, then what nobody has measured; and another project's memory, which [share-memory] names, as that."""
    other = asb.home.parent / "other"
    other.mkdir()
    (asb.home / (".claude/projects/%s/memory" % re.sub("[^A-Za-z0-9-]", "-", str(other)))).mkdir(parents=True)
    asb.dotfile.write_text("[connect]\nartefacts = read-write native\n[share-memory]\n%s\n" % other)
    text = told(asb("--check claude")[1])["_check_text"]
    row = lambda how, name, what: "  %-10s %-26s %s" % (how, name, what)  # noqa: E731
    live, body, no_row = "yours, read live; a write stays in this role", " -- their descriptions are in every session, a body when invoked", " -- reach UNMEASURED: no study row yet"
    assert of_section(text, "Reaches this session") == [
        row("context", "agents", live + body), row("context", "instructions", live), row("context", "settings", live + " -- a SessionStart hook runs, and what it prints is in context"), row("context", "skills", live + body),
        row("searched", "artefacts", "yours, read live; this session's writes reach it"), row("searched", "memory of %s" % other, "read-only, from sandbox:%s" % other),
        row("--", "changelog", live + no_row), row("--", "config", "seeded once from yours; this role's since" + no_row), row("--", "plugins", live + no_row), row("--", "policy", "seeded once from yours; this role's since" + no_row), row("--", "workflows", live + no_row)]
    assert of_section(text, "Leaves this session") == [row("searched", "artefacts", "read-write: what this session writes there lands in yours, for every other session")]
    assert "\n\nThis role's own, reaching no other session: projects, transcripts, memory, agent-memory, logs, gh\n\n" in text and "Lines with no effect" not in text


def test_the_lines_with_no_effect_that_check_names_for_a_role(asb):
    """And not one that says what the preset gives over a line of the file's that says another: it acts."""
    asb.dotfile.write_text("[sandbox]\npreset = inherit\n[connect]\ninstructions = copy-on-write\nartefacts = own\nartefacts = read-write native\nmemory = read-write\n[connect:reviewer]\nmemory = own\n[connect:*]\n[share-memory]\n~/nomem\n"
                           "[agent:r*]\neffort = low\neffort = high\n")
    assert of_section(told(asb("--role reviewer --check claude")[1])["_check_text"], "Lines with no effect for role reviewer:") == [
        "  [connect] artefacts: set twice; the earlier 'artefacts = own' never applies", "  [connect] instructions = copy-on-write: already preset inherit's rung for instructions; the line does nothing",
        "  [share-memory] ~/nomem: nothing to share yet -- no memory, in its role or natively", "  [agent:r*] effort: set twice; the earlier 'effort = low' never applies"]


TOLD = "[connect:*]\n[briefing]\nstart = s\ncontext = c\nasking = q\n[serve]\nwatch = w\n[agent]\ncontext-plan = 40%\ncontext-rescue = -\n"


def test_what_a_role_is_started_and_watched_with_by_kind_of_line(place, at, capfd):
    """The first turn's text for a session of the agent's alone; the rest for each line that may start or join a sandbox, a turn of --serve or --summarize but for what is not that session's. Handed on, as the engine reads none of it but the context file's."""
    def of(words, **environ):
        x = told(at(words, **environ)[1])
        names = {k: v for k, v in x.items() if k in OF_WHAT_IT_IS_TOLD}
        if "_given" not in x:
            return names
        s = Handed.read(x["_given"]).starts
        assert names == {"_context_path": s.told.context, "_context_plan": "40", "_context_rescue": "-", "_briefing_inside": "/run/agent-sandbox"} and (s.levels.context_plan.value, s.levels.context_rescue.value) == ("40%", "-"), words
        assert s.approved and s.served is ("AGENT_SANDBOX_SERVE_TURN" in environ), words
        return {**s.told._asdict(), "start": s.start}
    place.file(TOLD)
    (place.project / "s").write_text("Go.\n")
    top = str(place.project)
    kept = {"context": top + "/c", "asking": top + "/q", "inbox": "w", "summary": "/run/agent-sandbox/summary/line", "start": ""}
    assert of("--role a fake") == of("--role a --resume fake") == {**kept, "start": "Go."}
    for words in ("--role a --profile fake --exec true", "--role a fake agents", "--role a --serve fake", "--role a --summarize fake"):
        assert of(words) == kept, words
    assert of("--role a fake", AGENT_SANDBOX_SERVE_TURN="1") == {**kept, "inbox": ""} and of("--role a fake", AGENT_SANDBOX_SERVE_TURN="summarize") == {**kept, "inbox": "", "context": ""}
    assert of("--role a fake", AGENT_SANDBOX_BRIEFING="off") == {**kept, "summary": ""}
    for words in ("--role a --status fake", "--role a --shutdown fake", "--role a --delete fake", "--role a --reset ./x/ fake", "--role a --preset none fake"):
        assert of(words) == {}, words
    assert capfd.readouterr().err.count("file is written") == 0


def test_a_first_turn_that_cannot_be_told_ends_the_line_that_would_tell_it_and_no_other(place, at, capfd, monkeypatch):
    place.file(TOLD)
    said = "agent-sandbox: role 'a' starts with the text of 's' ([briefing] start), which does not exist. Refusing rather than starting the role without its first turn: create it, or drop the line, then asb --trust.\n"
    assert at("--role a fake")[:2] == (1, ["ended"]) and capfd.readouterr().err == said
    read, first_turn = [], entry.told.first_turn
    monkeypatch.setattr(entry.told, "first_turn", lambda *a: read.append(a) or first_turn(*a))
    for words, environ in (("--role a --profile fake --exec true", {}), ("--role a fake agents", {}), ("--role a --serve fake", {}), ("--role a --summarize fake", {}), ("--role a --status fake", {}), ("--role a fake", {"AGENT_SANDBOX_SERVE_TURN": "1"}),
                           ("--role a fake", {"AGENT_SANDBOX_BRIEFING": "off"}), ("--role a --preset none fake", {})):
        assert at(words, **environ)[0] == 0 and "does not exist" not in capfd.readouterr().err, words
    assert not read  # for none of these
    status, fields, _ = at("--role a --check fake")
    assert status == 0 and Handed.read(told(fields)["_given"]).starts.start == "" and "  first turn at every start: the text of s -- MISSING: a launch refuses" in told(fields)["_check_text"].splitlines()


def test_why_a_file_is_not_kept_is_said_once(place, at, capfd):
    """By the line that starts the session, or by --serve; not by its turns, nor by a line that starts none. --check says it in its table."""
    place.file(TOLD.replace("start = s\n", "").replace("= c", "= ../c").replace("= q", "= ../q"))
    says = ["agent-sandbox: role 'a': [briefing] %s '../%s' is not a path in the project (relative to it, no '..'); no %s file is written" % (k, f, k) for k, f in (("context", "c"), ("asking", "q"))]

    def said(words, **environ):
        x = told(at(words, **environ)[1])
        assert x.get("_context_path", "") == "" and ("_given" not in x or Handed.read(x["_given"]).starts.told.asking == "")
        return [r for r in capfd.readouterr().err.splitlines() if "file is written" in r]
    assert said("--role a fake") == said("--role a --serve fake") == says
    for words, environ in (("--role a fake", {"AGENT_SANDBOX_SERVE_TURN": "1"}), ("--role a --profile fake --exec true", {}), ("--role a fake agents", {}), ("--role a --summarize fake", {}), ("--role a --status fake", {}), ("--role a --reset ./x/ fake", {}),
                           ("--role a --check fake", {})):
        assert said(words, **environ) == [], words


def test_check_goes_by_no_turn(place, at):
    """AGENT_SANDBOX_SERVE_TURN is for a turn's own launch."""
    place.file(TOLD)
    (place.project / "s").write_text("Go.\n")
    x = told(at("--role a --check fake")[1])
    assert told(at("--role a --check fake", AGENT_SANDBOX_SERVE_TURN="summarize")[1]) == x and x["_context_path"] and Handed.read(x["_given"]).starts.served is False


def test_a_sentence_of_the_answer_is_shown(asb):
    """As it is handed: a name with a character that does not print."""
    asb.dotfile.write_text("[connect:*]\n[connect]\n~/d\u202e/ = own\n~/d\u202e/ = copy\n", encoding="utf-8")
    assert "  [connect] ~/dM-bM-^@M-./: set twice; the earlier '~/dM-bM-^@M-./ = own' never applies" in told(asb("--role a --check claude")[1])["_check_text"].splitlines()
    asb.dotfile.unlink()


def test_a_line_that_the_launch_does_not_take_ends_it_and_a_line_that_looks_at_what_runs_goes_on(asb, capfd):
    for line_ in ("--connect skills=bad", "--connect ~/.ssh/=read-only"):
        capfd.readouterr()
        assert asb("--role a %s claude" % line_)[:2] == (1, ["ended"]) and capfd.readouterr().err.startswith("agent-sandbox: connect (--connect): ")
        x = told(asb("--role a --check %s claude" % line_)[1])
        assert x["_check_said"].startswith("connect (--connect): ") and x["_check_ends"] == "1" and "_connect_mode" not in x
        for verb in "--status", "--shutdown", "--delete", "--reset skills":
            assert "_connect_mode" not in told(asb("--role a %s %s claude" % (verb, line_))[1])
    assert told(asb("--role a --reset ~/x/../d/ claude")[1])["_reset_places"] == ["", str(asb.home / "d"), ""]
    assert told(asb("--role a --reset skills claude")[1])["_reset_places"] == [x for p in ("skills", "commands") for x in ("skills", str(asb.home / ".claude" / p), "")]
    capfd.readouterr()
    assert asb("--role a --reset nosuch claude")[:2] == (1, ["ended"]) and capfd.readouterr().err.startswith("agent-sandbox: connect: profile 'claude' has no channel 'nosuch', and it is not a path")
    assert asb("--role a --reset ~/.ssh/ claude")[:2] == (1, ["ended"]) and capfd.readouterr().err.startswith("agent-sandbox: connect (--reset): refusing '~/.ssh/'")


def test_the_version_that_runs_is_said_beside_the_one_that_would_be_started(place, at):
    place.runs("a")
    (place.state / "fake" / place.slug / "a/keeper/policy").write_text("agent\t/x\tthis launch's agent\nversion\t2.0.1\tits version\n")
    assert sorted(told(at("--role a fake")[1])["_versions_said"]) == ["2.0.1\tuntested\tfake 2.0.1 (untested with asb)", "2.1.300\tuntested\tfake 2.1.300 (untested with asb)"]
    assert told(at("--role b fake")[1])["_versions_said"] == ["2.1.300\tuntested\tfake 2.1.300 (untested with asb)"]


def test_a_level_by_default_says_so(place, at):
    x = told(at("--role a fake")[1])
    assert (x["_context_plan"], x["_context_rescue"]) == ("85", "25000")
    assert Handed.read(x["_given"]).starts.levels == Levels(Level(), Level("off", "role"), Level("85%", "default"), Level("25000", "default"))


SPEAKS = """from agent_sandbox.core.questions import Refused, Words
LEVELS = ("effort", "auto-compact")
def session(x):
    if {"no", "fake"} & {*x.arguments}:
        raise Refused(3, "not so")
    return Words(("b",), (*x.arguments, x.role, x.effort, x.briefing, x.start, *x.rules), ("z",), said=("its own",))
"""


def test_what_the_agent_is_started_with_where_there_is_no_sandbox(place, at, capfd):
    """Its words by the profile's module are in the answer, which has nothing else for a launch of such. With no briefing, and no rule of the file said of."""
    (place.profiles / "fake/profile.py").write_text(SPEAKS)
    place.file("[connect:*]\n[briefing]\nstart = none\n[permissions]\nRead\n[agent]\neffort = high\n[agent:c]\ncommand = fake -f\n")
    lacks = "agent-sandbox: role '%s': its auto-compact value off (the default for a role) is not applied: profile 'fake' gives it in the briefing's settings, and --preset none gives its agent no briefing"
    of = lambda words, **kw: (told(at(words, **kw)[1]).get("_agent_words"), capfd.readouterr().err.splitlines())  # noqa: E731
    assert of("--role a --preset none fake x y") == (["b", "x", "y", "a", "high", "", "", "z"], [lacks % "a", "agent-sandbox: its own"])
    assert of("--role c --preset none --resume") == (["b", "-f", "--continue", "c", "high", "", "", "z"], [lacks % "c", "agent-sandbox: its own"])
    assert of("--preset none fake") == (["b", "default", "high", "", "", "z"], ["agent-sandbox: its own"])
    assert "agent-sandbox: auto-compact: off (the default for a role)" in of("--role a --verbose --preset none fake")[1]
    assert at("--preset none fake no")[:2] == (3, ["ended"]) and capfd.readouterr().err == "agent-sandbox: not so\n"
    for words in ("--preset none fake agents", "--preset none --profile fake --exec true", "--role a fake", "--role a --status fake", "--role a --serve fake"):  # which ask later, or never
        (place.project / "none").write_text("Go.\n")
        assert of(words)[0] is None, words


def test_check_asks_for_the_session_of_its_own_words(place, at):
    """By the words that the file gives the agent, as --check takes none: what its profile refuses a launch refuses too. A verb of the agent's is no session."""
    (place.profiles / "fake/profile.py").write_text(SPEAKS)
    place.file("[connect:*]\n[agent:a]\ncommand = fake no\n[agent:b]\ncommand = fake x\n[agent:c]\ncommand = fake agents no\n")
    for words, refused in ("--role a --check", True), ("--role b --check", False), ("--check --profile fake", False), ("--role c --check", False):
        text = told(at(words)[1])["_check_text"]
        assert ("not so" in text) is refused and ("a launch would be refused" in text) is refused, words


def test_a_session_that_joins_has_the_levels_of_the_file_in_force_and_those_of_the_context_file_of_the_keepers(place, at):
    place.runs("default", copy=True).file("[agent]\neffort = low\nauto-compact = on\ncontext-plan = 10%\n")
    (place.state / "fake" / place.slug / "default/keeper/dotfile.copy").write_text("[agent]\neffort = high\nauto-compact = idle-off\ncontext-plan = 20%\n")
    for state, effort, compact in ("approved", "low", "on"), ("changed", "", ""):
        place.file("[agent]\neffort = low\nauto-compact = on\ncontext-plan = 10%\n", state)
        x = told(at("--role default fake")[1])
        s = Handed.read(x["_given"]).starts
        assert (s.levels.effort.value, s.levels.auto_compact.value, s.levels.context_plan.value, x["_context_plan"], s.approved) == (effort, compact, "20%", "20", state == "approved")


def test_a_command_to_type_names_the_agent_as_this_line_did(place, at):
    for words, want in (("fake", "fake"), ("BIN/plain", "BIN/plain"), ("--profile other BIN/xyz", "--profile other"), ("--profile plain", "--profile plain"), ("--status --profile fake", "--profile fake"), ("--status fake", "fake"),
                        ("--role a --agent fake", "fake"), ("--profile plain --exec true", "--profile plain")):
        assert told(at(words)[1])["_self_cmd"] == want.replace("BIN", str(place.bin)), words
    place.file("[agent]\ncommand = fake\n")
    assert told(at("--status")[1])["_self_cmd"] == "--profile fake"


def test_the_kind_of_join_that_a_line_is(place, at):
    kind = lambda words: {k for k in told(at(words)[1]) if k in ("_do_verb", "_verb_observe", "_df_from_keeper", "_cmd_typed")}  # noqa: E731
    assert kind("fake") == {"_cmd_typed"} and kind("--profile fake") == set()
    place.runs("default", copy=True)
    assert kind("fake") == {"_cmd_typed", "_df_from_keeper"}
    assert kind("fake agents") == {"_cmd_typed", "_df_from_keeper", "_do_verb", "_verb_observe"} and kind("fake stop") == {"_cmd_typed", "_df_from_keeper", "_do_verb"}


def test_an_install_that_is_to_be_offered_is_said_with_whose_agent_it_is(tmp_path, monkeypatch):
    place = Place(tmp_path / "host", installed=False)
    run = Run(tmp_path, monkeypatch, place.project, place.home, place.profiles, place.slug)
    place.file("[connect:*]\n[agent]\ncommand = fake\n")
    for words, whose in (("fake", ""), ("", "*"), ("--role a", "a"), ("--profile fake", "")):
        x = told(run(words, terminal=True)[1])
        assert (x["_install_pending"], x["_install_whose"], "profile_bin" in x) == ("1", whose, False)
    for more in ({"marked": "1"}, {"AGENT_SANDBOX_SERVE_TURN": "1"}, {"terminal": False}):
        assert run("fake", **{"terminal": True, **more})[:2] == (1, ["ended"]), more
    for words in ("--status fake", "--profile fake --check"):  # which want none
        assert not {"_install_pending", "profile_bin"} & told(run(words, terminal=True)[1]).keys()


def test_the_lines_of_the_file_are_those_for_the_role_and_the_profile_and_a_roles_own_come_last(place, at):
    text = "[connect:*]\n[deny:a]\na.example\n[env:a]\nX = a\n[env]\nX = all\n[deny]\nall.example\n[deny:b]\nb.example\n[net:a]\nmode = strict\n[net]\nmode = proxy\n[fake]\nk = v\n[other]\nk = w\n"
    x = told(at("--role a fake")[1])
    assert x["_lf_sha"] == "-" and not [k for k in x if k.startswith("_df_")]
    place.file(text)
    x = told(at("--role a fake")[1])
    assert (sets(x), denied(x), x["_knob_net"], x["_lf_text"]) == ((("X", "all"), ("X", "a")), ["all.example", "a.example"], "strict", text)
    assert Handed.read(x["_given"]).section == (("k", "v"),) and Handed.read(told(at("--role a plain")[1])["_given"]).section == ()  # of the profile of the line alone
    x = told(at("--role c fake")[1])
    assert (sets(x), denied(x), x["_knob_net"]) == ((("X", "all"),), ["all.example"], "proxy")


def test_a_join_goes_by_the_lines_of_the_keepers_file_and_is_told_that_the_live_one_is_not_in_force(place, at):
    place.runs("default", copy=True).file("[deny]\nlive.example\n", "changed")
    (place.state / "fake" / place.slug / "default/keeper/dotfile.copy").write_text("[deny]\nkept.example\n")
    x = told(at("--role default fake")[1])
    assert (denied(x), x["_lf_text"], x["_lf_sha"]) == (["kept.example"], "", "-") and "is not approved as it is now" in x["_lf_unapproved"]


def test_what_is_asked_of_a_proxy_where_none_filters_is_said_to_a_launch_alone(place, at, capfd):
    """Its check says the policy; and a session that joins has the network of what runs."""
    said = "--allow is ignored with AGENT_SANDBOX_NET=none"
    words = "--role x --allow one.example %s"
    assert at(words % "fake", AGENT_SANDBOX_NET="none")[0] == 0 and capfd.readouterr().err.count(said) == 1
    assert at(words % "--check fake", AGENT_SANDBOX_NET="none")[0] == 0 and said not in capfd.readouterr().err
    place.runs("x", copy=True)
    status, answer, _ = at(words % "fake", AGENT_SANDBOX_NET="none")
    assert status == 0 and told(answer)["_df_from_keeper"] == "1" and said not in capfd.readouterr().err


def test_a_port_that_no_mode_but_strict_hears_is_said_to_a_launch_alone(place, at, capfd):
    said = "--host-port is ignored with [net] mode = proxy, the default: only strict separates the sandbox's network from the host's"
    assert at("--role x --host-port 5432 fake")[0] == 0 and capfd.readouterr().err.count(said) == 1
    assert at("--role x --host-port 5432 --check fake")[0] == 0 and said not in capfd.readouterr().err
    place.runs("x", copy=True)
    assert at("--role x --host-port 5432 fake")[0] == 0 and said not in capfd.readouterr().err


def test_with_no_bwrap_the_way_to_the_agent_without_a_sandbox_is_said_and_with_an_old_one_that_to_a_newer(place, tmp_path, monkeypatch):
    """By the agent's own path: asb puts nothing in its way. An old one is replaced, and nothing more is said."""
    (tmp_path / "none").mkdir()
    run = Run(tmp_path, monkeypatch, place.project, place.home, place.profiles, place.slug)
    x = told(run("--role a fake", PATH=str(tmp_path / "none"))[1])
    assert (x["_bwrap_ends"], x["_bwrap_lacks"]) == ("127", [
        "bwrap not found on PATH", "the sandbox did not start, so 'fakebin' cannot run in it. The agent itself is not affected; to run it without the sandbox -- to fix this, for instance:",
        "  fakebin    (%s/fake/install/2.1.300/fakebin)" % place.state, "See docs/troubleshooting.md, section 'The sandbox will not start'."])
    a_bwrap(tmp_path / "none", "bubblewrap 0.11.1")
    x = told(run("--role a fake", PATH=str(tmp_path / "none"))[1])
    assert x["_bwrap_ends"] == "1" and len(x["_bwrap_lacks"]) == 2 and "--rebuild-bwrap" in x["_bwrap_lacks"][1]


def test_check_of_a_start_with_no_text_asks_about_no_link(place, at):
    """A launch ends at the start, before it comes to one."""
    (place.project / "l").symlink_to(place.home)
    place.file("[connect:*]\n[connect]\n./l/d/ = read-only\n[briefing]\nstart = s\n")
    asks, says = "is reached through a symbolic link", "starts with the text of 's' ([briefing] start), which does not exist"
    table = lambda: told(at("--role a --check fake")[1])["_check_text"]  # noqa: E731
    (place.home / "d").mkdir()
    assert says in (x := table()) and asks not in x and x.splitlines()[-1] == "check: a launch would be refused, by what is said above"
    (place.project / "s").write_text("Go.\n")
    assert says not in (x := table()) and asks in x and x.splitlines()[-1].startswith("check: a launch would ask about what is said above first")


@pytest.fixture
def linked(place):
    """The user's ssh configuration is a link into a directory of dotfiles; and what is said of it."""
    for d in ".ssh", "dotfiles":
        (place.home / d).mkdir()
    (place.home / "dotfiles/config").touch()
    (place.home / ".ssh/config").symlink_to(place.home / "dotfiles/config")
    return "ssh: ~/.ssh/config is read from ~/dotfiles/config"


@pytest.mark.parametrize("asks", ["--ssh one.example", "--ssh-unrestricted"])
def test_sshs_files_are_judged_for_a_launch_with_an_ssh_host_and_for_its_check(at, capfd, linked, asks):
    assert at("--role x %s fake" % asks)[:2] == (1, ["ended"]) and linked in capfd.readouterr().err
    x = told(at("--role x %s --check fake" % asks)[1])
    assert linked in x["_check_said"] and x["_check_ends"] == "1"
    x = told(at("--role x --check fake")[1])
    assert at("--role x fake")[0] == 0 and "_check_ends" not in x and linked not in capfd.readouterr().err


def test_the_working_directory_and_the_proxys_port_are_judged_for_a_launch_and_its_check_and_not_for_a_join(place, at, capfd):
    here = {"AGENT_SANDBOX_SESSION_BASE": str(place.project / "s")}
    says = "refusing to bind '%s' as CWD: it contains the sandbox's own control plane '%s/s'" % (place.project, place.project)
    assert at("--role x fake", **here)[:2] == (1, ["ended"]) and says in capfd.readouterr().err
    assert says in told(at("--role x --check fake", **here)[1])["_check_said"]
    assert at("--role x fake", AGENT_SANDBOX_PROXY_PORT="80")[:2] == (2, ["ended"]) and "expected a port" in capfd.readouterr().err
    assert at("--role x fake", AGENT_SANDBOX_PROXY_PORT="80", AGENT_SANDBOX_NET="none")[0] == 0
    assert told(at("--role x fake", AGENT_SANDBOX_PROXY_PORT="8890")[1])["_proxy_port"] == "8890"
    (place.home / ".config/agent-sandbox").mkdir(parents=True, exist_ok=True)
    (place.home / ".config/agent-sandbox/proxy-port").write_text("x")
    capfd.readouterr()
    assert told(at("--role x fake")[1])["_proxy_port"] == "8888" and capfd.readouterr().err.count("proxy-port: 'x' is not a port (1024-65535); using 8888") == 1
    place.runs("x", copy=True)
    assert at("--role x fake", AGENT_SANDBOX_PROXY_PORT="80", **here)[0] == 0


def test_the_lines_answer_hands_the_launch_the_proxys_port_sshs_key_and_the_tools(place, at, capfd):
    (place.home / ".ssh").mkdir()
    (place.home / ".ssh/id").touch()

    def handed(words, **kw):
        return Handed.read(told(at("--role x %s fake" % words, **kw)[1])["_given"])
    assert handed("", AGENT_SANDBOX_PROXY_PORT="8890").port == "8890" and handed("", AGENT_SANDBOX_NET="none").port == ""
    key = str(place.home / ".ssh/id")
    x = handed("--ssh one.example --ssh-key %s --ssh-timeout 30m" % key)
    assert (x.key, x.timeout, x.tools) == (key, "30m", "/tools")
    assert at("--role x --ssh-unrestricted fake", AGENT_SANDBOX_NET="strict")[:2] == (2, ["ended"]) and "--ssh-unrestricted is not supported in strict mode" in capfd.readouterr().err


def test_what_the_line_goes_by_is_read_from_the_project_and_the_callers_environment(place, at, capfd):
    """A relative place is the project's: of the filter of system calls, which bash copies for the keeper by the name that it is told; and of conda's cache, which is judged there. And AGENT_SANDBOX_CONNECT is heard."""
    compiled = place.project / "f" / (os.uname().machine + ".bpf")
    compiled.parent.mkdir()
    compiled.touch()
    x = told(at("--role x fake", AGENT_SANDBOX_SECCOMP_DIR="./f", AGENT_SANDBOX_CONNECT="~/d/ = own")[1])
    assert x["_seccomp_src"] == Handed.read(x["_given"]).reach.filter == str(compiled) and [k for k in x["_connect_mode"] if "/" in k] == [str(place.home / "d")]
    assert at("--role x fake", AGENT_SANDBOX_CONDA_PKGS="../home/.ssh/p")[:2] == (1, ["ended"]) and "AGENT_SANDBOX_CONDA_PKGS = " in capfd.readouterr().err


def test_condas_environment_is_judged_but_under_native_which_has_the_home_whole(place, at, capfd):
    env = place.home / ".ssh/e"
    (env / "conda-meta").mkdir(parents=True)
    here = {"CONDA_PREFIX": str(env), "CONDA_DEFAULT_ENV": "e"}
    assert at("--role x fake", **here)[:2] == (1, ["ended"]) and "conda's environment ~/.ssh/e: refusing" in capfd.readouterr().err
    assert at("--role x --preset native fake", **here)[0] == 0


def test_a_relative_key_of_sshs_is_judged_in_the_project(place, at, capfd):
    (place.home / ".ssh").mkdir()
    (place.home / ".ssh/id").touch()
    (place.project / "k").symlink_to(place.home / ".ssh/id")
    assert at("--role x --ssh one.example --ssh-key k fake")[:2] == (1, ["ended"]) and "which a sandbox can be given to write" in capfd.readouterr().err


def test_the_file_of_the_policy_is_read_only_where_it_is_there(place, at, capfd):
    policy = str(place.project / ".agent-sandbox")
    assert policy not in told(at("--role a fake")[1]).get("_connect_mode", {})
    place.file("[connect:*]\n")
    assert told(at("--role a fake")[1])["_connect_mode"][policy] == "read-only"
    place.file("[connect:*]\n[briefing:a]\nfile = none.md\n")
    assert at("--role a fake")[:2] == (1, ["ended"]) and "then asb --trust." in capfd.readouterr().err  # by the name that asb was called by


def test_a_file_that_the_role_keeps_is_judged_by_what_its_directory_is_given(place, at, capfd):
    (place.project / "d").mkdir()
    place.file("[connect:*]\n[briefing]\ncontext = d/c\n")
    assert told(at("--role a fake")[1])["_context_path"] == str(place.project / "d/c")
    capfd.readouterr()
    assert not told(at(["--role", "a", "--connect", "./d/ = read-only", "fake"])[1]).get("_context_path") and "which this role has read-only, not read-write; no context file is written" in capfd.readouterr().err


@pytest.mark.parametrize("line, why", [("~/.fake/ = read-only", "'%s/.fake' is the agent's state directory"), ("~/.fake/login.json = read-only", "is the agent's login ('login.json' in its state directory)"), ("%s/s/agent-sandbox/fake/ = read-only", "the sandbox's own control plane")])
def test_no_line_gives_what_is_the_agents_or_asbs_own(place, at, capfd, line, why):
    """asb's state directory where the caller has it."""
    top, home = str(place.tmp), str(place.home)
    (place.tmp / "s").mkdir()
    (place.tmp / "s/agent-sandbox").symlink_to(place.state)
    status, fields, _ = at(["--role", "a", "--connect", line.replace("%s", top), "fake"], XDG_STATE_HOME=top + "/s")
    assert (status, fields) == (1, ["ended"]) and why.replace("%s", home) in capfd.readouterr().err


def test_the_launch_is_handed_the_hidden_paths_of_the_profile_and_of_the_projects_file_and_what_is_said_of_them(place, at):
    f = place.profiles / "fake/agent-sandbox"
    f.write_text(f.read_text() + "hide = own\nproject-keys = hide\n")
    place.file("[connect:*]\n[fake]\nhide = mine /abs\n")
    x = Handed.read(told(at("--role a fake")[1])["_given"])
    base = str(place.home / ".fake/")
    assert x.hide == (base + "/own", base + "/mine") and x.said == ('.agent-sandbox: [fake] hide: ignoring "/abs" (must be a relative path under the state dir)',)


def test_a_match_exec_is_said_by_check_and_not_to_a_launch_which_says_it_as_it_asks_ssh(place, at, capfd):
    (place.home / ".ssh").mkdir()
    (place.home / ".ssh/config").write_text("Match exec x\n")
    said = "ssh: a Match exec (~/.ssh/config, line 1): asb does not run its command on this host"
    for words, times in ("--role x --ssh one.example fake", 0), ("--role x --ssh one.example --check fake", 1):
        assert at(words)[0] == 0 and capfd.readouterr().err.count(said) == times, words


def test_sshs_files_are_not_judged_for_a_session_that_joins(place, at, capfd, linked):
    place.runs("x", copy=True)
    status, answer, _ = at("--role x --ssh one.example fake")
    assert status == 0 and told(answer)["_df_from_keeper"] == "1" and linked not in capfd.readouterr().err


def test_a_keepers_file_that_gives_no_policy_stops_what_would_join_and_not_what_looks_or_stops(place, at, capfd):
    place.runs("default", copy=True)
    copy = place.state / "fake" / place.slug / "default/keeper/dotfile.copy"
    for why in ("extended pattern", "could not read the .agent-sandbox that it was started by"):
        copy.write_text("[deny:+(a)]\nx\n") if why.startswith("ext") else copy.unlink()
        for words in ("fake", "--profile fake --exec true", "--delete fake", "--reset skills fake", "--summarize fake"):
            assert at(words)[:2] == (1, ["ended"]) and why in capfd.readouterr().err, words
        for words in ("--status fake", "--shutdown fake", "fake agents", "fake stop"):
            x = told(at(words)[1])
            assert [k for k in x if k.startswith("_df_")] == ["_df_from_keeper"] and x["_df_from_keeper"] == "1"


def test_the_roles_purpose_comes_as_one_text_and_no_other_roles(asb):
    asb.dotfile.write_text("[briefing:a]\n[briefing:b]\n")
    (asb.dotfile.parent / ".asb/roles").mkdir(parents=True)
    for role in "ab":
        (asb.dotfile.parent / ".asb/roles" / (role + ".md")).write_text(role.upper() + ".\n")
    x = told(asb("--role a --check claude")[1])
    assert Handed.read(x["_given"]).channels.briefed == Briefed(str(asb.dotfile.parent / ".asb/roles/a.md"), ".asb/roles/a.md", (), "A.\n") and not [k for k, v in x.items() if "B." in v]


def test_the_faults_of_the_profiles_own_file_are_said_each_time(place, at, capfd):
    f = place.profiles / "plain/agent-sandbox"
    f.write_text("[agent]\ncommand = plain\nnosuch = 1\ninstall = zip x\n")
    for words in ("plain", "--status plain", "--shutdown plain", "--check plain", "--profile plain --exec true", "--preset none plain"):
        assert at(words)[0] == 0
        err = [r for r in capfd.readouterr().err.splitlines() if not r.startswith("agent-sandbox: check: no .agent-sandbox in ")]
        assert len(err) == 2 and "key 'nosuch' is not one the engine reads" in err[0] and "install takes 'file'" in err[1], words


def test_a_projects_name_is_the_one_that_the_profiles_script_gives(place, at, capfd):
    (place.profiles / "plain/agent-sandbox").write_text("[channel:one]\n/a/{slug}\n/b/{slug:~/w}\n")
    for words in ("plain", "--delete plain", "--profile plain --exec true"):
        assert at(words)[:2] == (1, ["ended"]) and "profile 'plain' gave no usable slug" in capfd.readouterr().err
    (place.profiles / "plain/profile.py").write_text("raise ValueError('a\\nb')\n")
    module._loaded.cache_clear()
    for words in ("plain", "--delete plain", "--profile plain --exec true"):
        assert at(words)[:2] == (1, ["ended"]) and capfd.readouterr().err == "agent-sandbox: profile 'plain': %s/plain/profile.py could not be loaded: ValueError: a b\n" % place.profiles
    for words in ("--status plain", "--shutdown plain"):  # which need no name, and load no code of the profile's
        assert told(at(words)[1])["profile"] == "plain" and capfd.readouterr().err == ""
    (place.profiles / "plain/profile.py").write_text("def slug(directory):\n    return 'S' + directory.replace('/', '_')\n")  # it is asked by the whole path
    module._loaded.cache_clear()
    here, there = (os.path.realpath(x).replace("/", "_") for x in (place.project, place.home / "w"))
    assert told(at("plain")[1])["own profile_channels"] == ["one\tfile:/a/S%s\tfile:/b/S%s" % (here, there)]


RUNS = """from agent_sandbox.core.questions import Refused
def runs(line):
    raise Refused(1, repr(tuple(line)))
"""


def test_a_line_that_runs_something_is_the_profiles_to_refuse_once_nothing_else_does(place, at, capfd):
    """It is handed whether the command is the caller's own, the agent's first word, and its arguments, the file's among them, or the whole of the caller's command; also where a role runs, which it joins. No other line is asked of it."""
    (place.profiles / "fake/profile.py").write_text(RUNS)
    place.file("[agent:a]\ncommand = fake -x\n[agent:b]\ncommand = fake -x\nauto-compact = on\n[connect:*]\n")
    for words, asked in {"fake": (False, "fake", ()), "fake -p a": (False, "fake", ("-p", "a")), "--role a": (False, "fake", ("-x",)), "--profile fake": (False, "", ()), "--role a fake y": (False, "fake", ("y",)),
                        "--profile fake --exec true z": (True, "", ("true", "z")), "fake agents": (False, "fake", ("agents",))}.items():
        assert at(words)[:2] == (1, ["ended"]), words
        assert capfd.readouterr().err.splitlines()[-1] == "agent-sandbox: %r" % ((*asked, ""),), words
    for words in ("--preset none fake", "--check fake", "--role a --serve", "--role a --summarize", "--status fake", "--shutdown fake", "--delete fake", "--reset ~/d/ fake"):
        assert at(words)[1] != ["ended"] and "(False, " not in capfd.readouterr().err, words
    assert at("--connect ~/.ssh/=read-only fake")[:2] == (1, ["ended"]) and "~/.ssh" in (err := capfd.readouterr().err) and "(False, " not in err  # what the role is given is judged first
    place.runs("b", copy=True)
    for words, asked in {"--role b fake y": (False, "fake", ("y",)), "--role b --profile fake --exec true z": (True, "", ("true", "z"))}.items():  # which join what runs
        assert at(words)[:2] == (1, ["ended"]) and capfd.readouterr().err.splitlines()[-1] == "agent-sandbox: %r" % ((*asked, ""),), words  # that it joins is said later


def test_the_login_is_handed_for_every_line_that_may_start_a_sandbox_and_is_the_accounts(place, at, monkeypatch):
    asked = []
    monkeypatch.setattr(entry.logins, "of", lambda c, account, state: asked.append((c.name, account)) or Login("due", "2026-01-31", 3))
    for words, starts in {"fake": True, "--profile fake --exec true": True, "--role a --serve fake": True, "--summarize fake": True, "--check fake": True, "--status fake": False, "--shutdown fake": False, "--delete fake": False}.items():
        x = told(at(words)[1])
        assert ("_given" in x) is starts and (not starts or Handed.read(x["_given"]).login == Login("due", "2026-01-31", 3)), words
    at("--account x fake")
    assert asked == [("fake", "")] * 5 + [("fake", "x")]


def test_whether_the_file_has_sections_for_roles_is_handed(place, at):
    """For whichever role. And a profile's own, or a remote's, is none."""
    for file, has in (None, False), ("[allow]\na.example\n[remote:h]\n", False), ("[allow:b]\na.example\n[connect:*]\n", True), ("[connect:*]\n", True):
        place.file(file)
        assert Handed.read(told(at("--role a fake" if has else "fake")[1])["_given"]).sections is has, file


def test_which_line_starts_the_roles_own_session_is_handed(place, at):
    """One of its agent's, a turn of --serve's among them, or --serve itself, whose holder starts the sandbox; and no command's, nor --summarize's turn."""
    place.file("[connect:*]\n")
    own = lambda words, **kw: Handed.read(told(at(words, **kw)[1])["_given"]).session  # noqa: E731
    assert [own(x) for x in ("fake", "--role a fake", "--role a --resume fake", "--role a --serve fake")] == [True] * 4 and own("--role a fake", AGENT_SANDBOX_SERVE_TURN="1")
    assert not any(own(x) for x in ("--role a --profile fake --exec true", "--role a --summarize fake", "--role a fake agents", "--role a --check fake")) and not own("--role a fake", AGENT_SANDBOX_SERVE_TURN="summarize")


def test_what_check_goes_through(tmp_path, monkeypatch):
    place = Place(tmp_path / "host", {k: PROFILES[k] for k in ("plain", "other", "away", "bad")})
    run = Run(tmp_path, monkeypatch, place.project, place.home, place.profiles, place.slug)
    at = lambda words, **kw: told(run(words, PATH="%s:%s" % (place.bin, SYSTEM), **kw)[1])  # noqa: E731
    x = at("--check")
    assert x["_check_profiles"] == ["other", "plain"] and x["_check_said"].startswith("--check: skipped ") and "profile" not in x and not x.get("_check_ends")
    place.file("[agent]\ncommand = bad\n")
    x = at("--check")
    assert x["_check_ends"] == "1" and "is not yes" in x["_check_said"] and "profile" not in x and "_check_profiles" not in x  # the engine shows the file first
    place.file("[agent]\ncommand = other -x\n")
    of = lambda x: (x["profile"], x.get("_agent_cmd"))  # noqa: E731
    assert of(at("--profile plain --check", one="one")) == ("plain", ["other", "-x"]) and of(at("--profile plain --check")) == ("plain", None)  # its own call says the role's agent beside each
    place.file("[agent]\ncommand = plain\n")
    by = []
    monkeypatch.setattr(trust.Trust, "checked", lambda self, whole: by.append(self.facts.chosen) or 0)
    for w in ("--check", "--check --agent other", "--check other", "--profile other --check other"):
        at(w)
    assert by == ["plain", "other", "", "other"]  # the notes are of the role's agent, where that is named


def test_every_name_of_an_answer_is_in_the_engines_table_and_each_of_the_table_is_said(asb, tmp_path, monkeypatch):
    """And each has a reader there, or, of what a role is told, in a hook of the profile's. The file's own variables, `_df_*`, are held by test_policy.py, and the contract's by test_contract.py."""
    with open(os.path.join(ROOT, "agent-sandbox"), encoding="utf-8") as fh:
        text = fh.read()
    with open(os.path.join(ROOT, "profiles/claude/profile.sh"), encoding="utf-8") as fh:
        hooks = fh.read()
    table, maps = (set(re.search(r'(?s)\n%s="(.*?)"' % n, text)[1].split()) for n in ("_as_line_names", "_as_line_maps"))
    lines = ["--profile claude --role a --agent claude --account - --ssh h --ssh-key /dev/null --ssh-timeout 1 --allow a --host-port none --agent-port none --preset isolated --overlay off --connect skills=own --resume --verbose", "--ssh-unrestricted claude",
             "--allow a --ssh h --host-port 5432 --agent-port 0.0.0.0:8000 --verbose claude", "--verbose --roles a", "--setup-remote h --port 1", "--setup-remote h --status", "--role a --serve claude", "--role a --summarize", "--preset none claude -p", *(READS[v][0] for v in ("--exec", "--check", "--status", "--shutdown", "--delete", "--reset"))]
    said = set().union(*(told(asb(w)[1]) for w in lines))
    monkeypatch.setattr(entry.logins, "of", lambda *a: Login("due", "2026-01-31", 3))
    for d, installed in (("in", True), ("out", False)):
        place = Place(tmp_path / d, installed=installed).runs("r", copy=True).file(LEVELS.replace("command = fake", "command = fake -x") + "[connect:*]\n")
        run = Run(tmp_path / d / "run", monkeypatch, place.project, place.home, place.profiles, place.slug)
        said = said.union(*(told(run(w, terminal=True, PATH="%s:%s" % (place.bin, SYSTEM))[1]) for w in ("", *(("--role r", "--role r fake agents", "--resume") if installed else ("--check --profile fake",)))))
    for file in (REACH, REACH.replace("[net:a]\ngit = refuse\n", "")):
        said |= told(run("--role a --check fake", PATH="%s:%s" % (place.file(file).bin, SYSTEM), MAMBA_ROOT_PREFIX=str(tmp_path), AGENT_SANDBOX_FORWARD="BAR")[1]).keys()
    said |= told(run("--role a --check fake", PATH="%s:%s" % (place.file("[connect:a]\n~/d/ = own\n~/d = copy\n").bin, SYSTEM))[1]).keys()
    place.file(None)
    said |= told(run("--check", PATH="%s:%s" % (place.bin, SYSTEM))[1]).keys()
    run = Run(tmp_path / "shipped", monkeypatch, place.project, place.home, os.path.join(ROOT, "profiles"), place.slug)
    place.file("[briefing:a-*]\n[connect]\ngh = read-only outside:~/o\nskills = copy sandbox:@b\n[connect:*]\n")
    for name in "a-1.md", "a.addendum.md":
        (place.project / ".asb/roles").mkdir(parents=True, exist_ok=True)
        (place.project / ".asb/roles" / name).write_text("x\n")
    said |= told(run("--role a-1 --check claude")[1]).keys()
    place.file(None)
    said |= told(run("--role a-1 --reset ~/d/ claude")[1]).keys()
    (tmp_path / "no-bwrap").mkdir()
    for name in set(os.listdir(SYSTEM)) - {"bwrap"}:
        (tmp_path / "no-bwrap" / name).symlink_to(os.path.join(SYSTEM, name))
    said |= told(run("--role a claude", terminal=True, PATH=str(tmp_path / "no-bwrap"))[1]).keys()
    place.file("[connect:*]\n", state="new")  # a launch that is asked about it, and about a link, first
    monkeypatch.setattr(trust.Trust, "asked", lambda self, **how: place.file("[connect:*]\n") and (0, [Link("/p", (), "/t", "dir", "copy")]))
    said |= told(run("--role a --preset isolated claude", terminal=True)[1]).keys()
    said = {k for k in said if not k.startswith(("own ", "env ")) and not (k.startswith("_df_") and k not in table)}
    assert said == table | maps and maps == MAPS and not maps & table
    for name in table | maps:
        assert len(re.findall(r"[^\w-]%s\b" % name, re.sub(r'(?s)\n_as_line_(names|maps)=".*?"', "", text))) > 1 or name in OF_WHAT_IT_IS_TOLD and re.search(r"\$\{%s[:[]" % name, hooks), name


# ---- the role of the answer, for every line (the user, 658) ----

def quick(monkeypatch):
    """For thousands of lines on one host: its profiles are read once, and their names for the engine, which start a program for each line, are left out."""
    contract_of, is_bash, env = profiles.contract_of, profile.is_bash, {"HOME": "/h", "PATH": SYSTEM}
    read_one, runs = functools.cache(lambda directory, name: contract_of(directory, name, env)), functools.cache(lambda directory: is_bash(env, directory))
    monkeypatch.setattr(profiles, "contract_of", lambda directory, name, environ: read_one(directory, name))
    monkeypatch.setattr(profile, "is_bash", lambda env, directory: runs(directory))
    monkeypatch.setattr(entry.names, "of_contract", lambda *a, **k: iter(()))


def check_role(asb, words, want, **environ):
    """The answer for WORDS is of the role WANT, and so said, or the line ended with nothing done; True: it is an answer."""
    status, fields, ran = asb(words, **environ)
    if fields == ["ended"]:
        return False
    x = told(fields)
    assert status == 0 and ran is None
    if {"_roles_set", "_do_trust", "_setup_remote", "_check_ends"} & x.keys():  # no role's: --roles has several, the others none, and a --check that is refused says why
        return False
    assert (x["_role"], x["_lf_from"]) == want, words
    return True


def test_no_answer_is_of_another_role_than_the_one_the_line_names(asb, monkeypatch):
    quick(monkeypatch)
    n = 0
    for words in LINES:
        if any(w.startswith("--role") for w in words):
            continue
        for role in (["--role", "R"], ["--role=R"]):
            for environ in ({}, {"AGENT_SANDBOX_ROLE": "other"}):
                n += check_role(asb, role + words, ("R", "--role"), **environ)
        n += check_role(asb, words, ("R", "AGENT_SANDBOX_ROLE"), AGENT_SANDBOX_ROLE="R") + check_role(asb, words, ("default", "default"))
    assert n > 1500


def test_the_role_of_the_answer_by_its_spelling_and_its_place(asb, monkeypatch):
    quick(monkeypatch)
    n = 0
    for role, environment, want in SPELT.values():
        for verb in VERBS_OF_A_ROLE:
            for words in (role + verb, verb + role):
                if want is None or role and "--exec" in verb and words[-len(role):] == role:
                    continue
                n += check_role(asb, words, (want, "--role" if role else "AGENT_SANDBOX_ROLE") if want else ("default", "default"), AGENT_SANDBOX_ROLE=environment)
    assert n > 100


# ---- the form of an answer ----

def test_every_byte_of_a_field_arrives_by_bash_and_so_does_an_empty_one(tmp_path):
    fields = [bytes(b for b in range(1, 256)).decode("utf-8", "surrogateescape"), "", "ends\n\n", "a\\nb \\c \\0101 %s *", "", "\u00e9\u4e2d"]
    (tmp_path / "a").write_text(cli.encoded(fields), encoding="utf-8", errors="surrogateescape")
    script = 'ans="$(cat "$1")"; got=(); i=0; source "$2"; _as_line_play; printf "%s\\0" "${got[@]}"'
    for lc in ("C", "C.UTF-8"):
        out = subprocess.run(["bash", "-c", script, "_", str(tmp_path / "a"), os.path.join(ROOT, "agent-sandbox")], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={"PATH": os.environ["PATH"], "HOME": "/", "LC_ALL": lc}).stdout
        assert out.decode("utf-8", "surrogateescape").split("\0")[:-1] == fields


def test_the_question_itself_by_the_real_program(tmp_path):
    env = {"HOME": str(tmp_path), "PATH": SYSTEM}
    run = [sys.executable, "-I", "-S", os.path.join(ROOT, "agent_sandbox/__main__.py"), "line", os.path.join(ROOT, "agent-sandbox"), "/bin/asb", "asb", os.path.join(ROOT, "profiles"), "", "-p", "/s", "-s", "", "/nowhere", "", "", "--"]
    r = subprocess.run(["bash", "-c", '"$@" 3>&1 1>&2', "_", *run, "--version"], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert (r.returncode, r.stdout) == (0, ".ended\n") and r.stderr.startswith("agent-sandbox ")
    r = subprocess.run(["bash", "-c", '"$@" 3>&1 1>&2', "_", *run, "--role", "a", "--status", "claude"], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert (r.returncode, r.stderr) == (0, "") and r.stdout.endswith(".closed\n.\n.\n")


def test_a_ctrl_c_while_the_question_is_asked_ends_it_and_nothing_is_said(tmp_path):
    (tmp_path / "profiles/p").mkdir(parents=True)
    held = tmp_path / "profiles/p/agent-sandbox"
    os.mkfifo(held)  # the question waits here
    (tmp_path / "profiles/p/profile.sh").touch()
    p = subprocess.Popen(["bash", "-c", 'exec "$@" 3>/dev/null', "_", sys.executable, "-I", "-S", os.path.join(ROOT, "agent_sandbox/__main__.py"), "line", "/app/agent-sandbox", "/bin/asb", "asb", str(tmp_path / "profiles"), "",
                          "-p", "/s", "-s", "", "/nowhere", "", "", "--", "p"], env={"HOME": str(tmp_path), "PATH": SYSTEM}, cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # not ignored, as it is under a shell's `&`
    end = None
    while end is None and p.poll() is None:
        try:
            end = os.open(held, os.O_WRONLY | os.O_NONBLOCK)  # there once it is being read
        except OSError:
            time.sleep(0.01)  # wait-ok: between two looks
    p.send_signal(signal.SIGINT)
    assert p.communicate(timeout=60) == (b"", b"") and p.returncode == -signal.SIGINT
    assert end is not None
    os.close(end)


def test_a_join_is_refused_with_the_launchs_sentence_where_the_keepers_file_has_a_protected_place_for_condas(place, at, capfd):
    """The second session goes by the keeper's copy of the file; with none running, a launch by the project's own, approved."""
    place.runs("default", copy=True)
    copy = place.state / "fake" / place.slug / "default/keeper/dotfile.copy"
    copy.write_text("[deny]\nkept.example\n")
    assert at("--role default fake")[0] == 0
    for text, says in ("pkgs = ~/.ssh", "pkgs = ~/.ssh: refusing '~/.ssh' ('"), ("prefix = ~/.gnupg/e", "prefix = ~/.gnupg/e: refusing '~/.gnupg/e' ('"):
        copy.write_text("[conda]\n%s\n" % text)
        capfd.readouterr()
        assert at("--role default fake")[:2] == (1, ["ended"])
        assert capfd.readouterr().err.strip().splitlines()[-1].startswith("agent-sandbox: [conda] " + says)


def test_a_role_has_its_own_levels_and_what_the_file_asks_of_a_network_that_is_the_hosts_is_said(place, at, capfd):
    place.file("[agent:a]\ncontext-plan = 40%\n[net]\nhost-port = 5432\n")
    assert told(at("--role a fake")[1])["_context_plan"] == "40"
    assert capfd.readouterr().err.count("[net] host-port is ignored with [net] mode = proxy, the default") == 1
    assert at("--role a fake", AGENT_SANDBOX_AGENT_PORTS="8000")[0] == 0 and "AGENT_SANDBOX_AGENT_PORTS is ignored with" in capfd.readouterr().err


def test_a_session_that_joins_needs_no_text_of_the_purpose_that_the_one_which_runs_began_with(place, at):
    place.runs("a", copy=True).file("[connect:*]\n")
    (place.state / "fake" / place.slug / "a/keeper/dotfile.copy").write_text("[connect:*]\n[briefing:a]\nfile = gone.md\n")
    status, answer, _ = at("--role a fake")
    assert status == 0 and told(answer)["_df_from_keeper"] == "1"


def test_what_is_for_verbose_is_heard_by_the_variable_too(place, at, capfd):
    line = ["--role", "a", "--connect", "project = read-only", "fake"]
    assert at(line)[0] == 0
    quiet = capfd.readouterr().err
    assert at(line, AGENT_SANDBOX_VERBOSE="1")[0] == 0
    loud = capfd.readouterr().err
    assert at(["--verbose", *line])[0] == 0 and capfd.readouterr().err == loud != quiet


def test_the_rows_of_check_say_more_by_the_variable_too(asb):
    """Where the store of a copy is."""
    line = ["--role", "a", "--check", "--connect", "gh = copy", "claude"]
    quiet, by_variable, by_flag = (told(asb(x, **env)[1])["_check_text"] for x, env in ((line, {}), (line, {"AGENT_SANDBOX_VERBOSE": "1"}), (["--verbose", *line], {})))
    assert by_variable == by_flag != quiet
