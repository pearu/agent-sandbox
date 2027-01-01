"""Who runs, for a line of asb (agent_sandbox/launch/who.py, #504, Stage 5a): the agent, its profile, binary, account and levels, or why the line is refused.

BY CLAUSE, by hand. BY LINES MADE OF EVERY WAY to name an agent, a profile and an account, for every kind of line and role, over a file that names another: what holds of each, whatever a
table says: what a line names for a role is what runs, or the line is refused; a form ROLE=X reaches that role and no other; a verb acts on the stores of the profile that the line or the
file gives the role; and what a kind of line does not need does not change it. BESIDE THE RECORD: who_answers.json, what the engine did with lines like these before; where who_runs says
otherwise, RULED says why."""

import dataclasses
import itertools
import json
import os
import pathlib

import pytest

from agent_sandbox.core.agent import LINE, Level, Named
from agent_sandbox.launch import who
from agent_sandbox.launch.file import Ends
from agent_sandbox.launch.who import Account, Check, Review
from who_harness import PROFILES, Place

AVAILABLE = "profiles available in T/profiles: away bad fake named other plain"


@pytest.fixture
def p(tmp_path):
    return Place(tmp_path)


def refused(p, words, status, *says, **kw):
    got = p.outcome(words, **kw)
    assert isinstance(got, tuple) and got[0] == status, got
    for x in says:
        assert x in got[1], got[1]


# ---- A, the agent of a role ----

FILE = "[connect:*]\n[agent]\ncommand = plain --all\naccount = x\n[agent:a]\ncommand = other -a  1\n[agent:[ab]]\neffort = low\n"


@pytest.mark.parametrize("words, named, profile, program, before", [
    ("plain -p x", Named(("plain",), LINE), "plain", "plain", ()),                           # the command: its first word
    ("BIN/plain", None, "plain", "plain", ()),
    ("--profile other plain", Named(("plain",), LINE), "other", "plain", ()),                # under another profile, by its name on PATH
    ("--profile other", Named(), "other", "otherbin", ()),                                   # the profile's own command, and the file is not asked
    ("--role a", Named(("other", "-a", "1"), "[agent:a]"), "other", None, ("-a", "1")),      # the file's section for the role, with its arguments
    ("--role b", Named(("plain", "--all"), "[agent]"), "plain", "plain", ("--all",)),        # and every role's
    ("--role a --agent plain", Named(("plain",), LINE), "plain", "plain", ()),               # a form takes the place of the whole line
    ("--role a --agent other --agent a=plain", Named(("plain",), LINE), "plain", "plain", ()),
    ("--role a --agent other --agent a*=plain", Named(("plain",), LINE), "plain", "plain", ()),
    ("--role a --agent a*=other --agent a=plain", Named(("plain",), LINE), "plain", "plain", ()),
    ("--role a --profile other --agent BIN/xyz", None, "other", "xyz", ()),
    ("--role a --profile plain --exec other x", Named(), "plain", "plain", ()),              # no word of --exec's names an agent
])
def test_a_which_agent_a_line_means(p, words, named, profile, program, before):
    p.file(FILE.replace("other -a", "BIN/other -a") if program is None else FILE)
    if program is None:  # `other` is a name, and the program of that profile is another: a path names it
        os.symlink(p.bin / "otherbin", p.bin / "other")
        named, program = named._replace(words=(str(p.bin / "other"), *named.words[1:])), "otherbin"
    w = p.who(words)
    assert (w.contract.name, p.program(w), w.before) == (profile, program, before)
    assert named is None or w.named == named


def test_a4_forms_that_do_not_reach_the_role_or_do_not_agree(p):
    for flag, v in (("--agent", "plain"), ("--account", "x")):
        refused(p, "--role a %s b=%s %s" % (flag, v, "" if flag == "--agent" else "fake"), 2, "%s b=%s: 'b' matches no role of this launch (its role is 'a')" % (flag, v))
    refused(p, "--role a --agent plain --agent fake", 2, "two agents for every role, 'plain' (--agent plain) and 'fake' (--agent fake); name it once")
    refused(p, "--role a --account a=x --account a=z fake", 2, "role 'a' is given two accounts, 'x' (--account a=x) and 'z' (--account a=z); name it once")
    refused(p, "--account x --account z fake", 2, "--account: two accounts for every role")
    refused(p, "--role a --agent a=plain --agent a=fake", 2, "role 'a' is given two agents, 'plain' (--agent a=plain) and 'fake' (--agent a=fake)")
    refused(p, "--role a1 --agent a*=plain --agent a?=fake", 2, "two globs give role 'a1' two agents")
    refused(p, "--role a --agent b*=plain", 2, "'b*' matches no role of this launch")
    for verb in ("--shutdown", "--status", "--delete", "--reset skills"):  # nor is the role ended by another agent
        refused(p, "--role a --agent b=plain " + verb, 2, "--agent b=plain: 'b' matches no role of this launch (its role is 'a')")
    assert p.who("--role a --agent a=plain --agent a=plain").contract.name == "plain"


def test_a6_with_none_a_launch_says_how_to_name_one_and_why_the_file_was_not_read(p):
    how = "no agent for role 'a'. Name it on the line, asb --agent AGENT, or a command: asb [ENGINE FLAGS] CMD [AGENT ARGS] (e.g. asb claude); or in .agent-sandbox, [agent:a] command = AGENT, or for every role: asb --apply '[agent]' 'command = AGENT'"
    for words in ("--role a", "--role a --serve", "--role a --preset none", "--role a --resume"):
        assert p.outcome(words) == (2, how + "\n" + AVAILABLE)
    p.file("[agent]\ncommand = plain\n", "changed")
    assert p.outcome("--role a") == (2, how + "\n.agent-sandbox is not approved, so it was not read: asb --trust\n" + AVAILABLE)
    p.runs("b", copy=True).runs("a", "other", copy=True)
    assert p.outcome("--role a") == (2, how + "\nrole a is running; .agent-sandbox changed since you approved it: re-approve with asb --trust, or type the command\n" + AVAILABLE)


def test_a6_the_example_is_the_default_agent(tmp_path):
    refused(Place(tmp_path, default="plain"), "", 2, "no agent for role 'default'", "'command = plain'")


def test_where_the_role_is_not_known_a_form_that_names_one_is_refused(p):
    p.file("[sandbox]\nrole = a\n", "changed").runs("a", "plain").runs("b", "plain")
    for words in ("--agent a=plain --shutdown", "--agent default=plain --shutdown", "--account [ab]=x --status plain"):
        refused(p, words, 2, ".agent-sandbox has changed since you approved it, so it cannot say which role is meant: name it with --role")
    assert p.who("--role a --agent a=plain --shutdown").role == "a"


# ---- P, the profile ----

@pytest.mark.parametrize("words, why", [
    ("nosuch", "'nosuch' names no profile. Say which one runs it: asb --profile NAME nosuch\n" + AVAILABLE), ("BIN/xyz a", "'T/bin/xyz' names no profile. Say which one"), ("agent", "'agent' names no profile"), ("Plain", "'Plain' names no profile"),
    ("--agent nosuch", "'nosuch' names no profile. Say which"), ("--status nosuch", "'nosuch' names no profile. Say which"), ("--status --agent nosuch", "'nosuch' names no profile. Say which"), ("--check --agent nosuch", "'nosuch' names no profile. Say which"),
    ("--profile nosuch", "no profile 'nosuch' (T/profiles/nosuch/profile.sh not found). Available: away bad fake named other plain"), ("--profile=.. plain", "bad profile name '..'"), ("--profile agent", "the profile name 'agent' is reserved"),
    ("--exec true", "--exec needs the profile whose sandbox it runs in: asb --profile NAME --exec true\n" + AVAILABLE)])
def test_p1_p3_a_word_that_names_no_profile(p, words, why):
    p.file("[agent]\ncommand = plain\n")
    refused(p, words, 2, why)


def test_p2_a_verb_with_no_agent_is_the_default_ones(tmp_path):
    p = Place(tmp_path, default="other")
    for verb in ("--status", "--shutdown", "--delete", "--reset skills", "--summarize"):
        w = p.who("--role a " + verb)
        assert (w.contract.name, w.role, w.named) == ("other", "a", Named())
    (p.home / ".config/agent-sandbox/default-agent").unlink()
    refused(p, "--reset skills", 2, "--reset skills acts on one profile's stores, and there are several agents asb can run (fake other plain; broken: bad, whose file is refused:", "asb --reset skills AGENT or --profile NAME", AVAILABLE)


@pytest.mark.parametrize("verb", ["--status", "--shutdown", "--delete", "--reset skills", "--summarize"])
def test_p4_a_verb_for_a_role_whose_agent_names_no_profile_here_is_refused(tmp_path, verb):
    p = Place(tmp_path, default="plain").file("[agent:a]\ncommand = nosuch\n[agent:b]\ncommand = other\n")
    refused(p, "--role a " + verb, 2, "'nosuch' names no profile. Say which one runs it: asb --profile NAME nosuch")
    assert p.who("--role a --profile fake " + verb).contract.name == "fake"


def test_check_is_of_each_that_asb_can_run_where_no_agent_is_named(tmp_path):
    p = Place(tmp_path / "1")
    got = p.who("--check")
    assert got == Check(("fake", "other", "plain"), ("--check: skipped bad, whose file is refused: " + str(p.profiles) + "/bad/agent-sandbox: [agent] self-contained = 'no' is not yes",))
    assert p.file("[agent]\ncommand = nosuch\n").who("--check") == got and p.who("--check plain").contract.name == "plain"  # the file may be another host's
    assert p.who("--check --profile plain", one_of=True).named == Named(("nosuch",), "[agent]") and p.who("--check --profile plain").named == Named()
    one = Place(tmp_path / "2", says={n: PROFILES[n] for n in ("plain", "away", "bad")}).who("--check")
    assert one.contract.name == "plain" and one.said[0].startswith("--check: skipped bad, whose file is refused")
    none = Place(tmp_path / "3", says={n: PROFILES[n] for n in ("away", "named")}).who("--check")
    assert none == Check((), ("--check: no policy or mount plan shown: skipped away, whose command is not on PATH; check one anyway: asb --check AGENT or --profile NAME",))
    p = Place(tmp_path / "5", says={n: PROFILES[n] for n in ("away", "bad")})
    (p.profiles / "bad/agent-sandbox").write_text("[agent]\ninstall = file\n")
    (p.profiles / "bad/profile.sh").write_text("if then\n")
    assert p.who("--check").said == ("--check: no policy or mount plan shown: skipped away, whose command is not on PATH; bad, whose profile.sh is not bash; check one anyway: asb --check AGENT or --profile NAME",)
    assert Place(tmp_path / "4", says={"named": PROFILES["named"]}).who("--check").said[0].endswith("no profile installed is picked by its command; check one: asb --check --profile NAME")


def test_check_shows_a_file_that_is_why_a_launch_would_be_refused_and_says_so_after_it(p):
    p.file("[connect:a]\n[agent:a]\ncommand = bad\n[connect:b]\n")
    for how in (" plain", " --agent plain", " --profile plain"):  # with none named, the call for each profile says it
        w = p.who("--check" + how)
        assert (w.profiles, w.ends) == ((), 1) and w.said[0].startswith("role (default): role 'default' matches no role section of .agent-sandbox (it has: a b)")
    w = p.who("--role a --check")
    assert (w.profiles, w.ends) == ((), 1) and "[agent] self-contained = 'no' is not yes" in w.said[0]
    for words, status in (("--role a --check --agent nosuch", 2), ("--role a --check bad", 1), ("--role a --check --account b=x plain", 2)):  # the line is wrong, whatever the file says
        assert p.outcome(words)[0] == status and not isinstance(p.outcome(words), Check)


@pytest.mark.parametrize("state", [None, "new", "changed", "gone"])
def test_a_role_that_runs_is_looked_at_and_stopped_under_the_profile_that_it_runs_under(tmp_path, state):
    """Where nothing tells its agent: neither the line, nor a file in force."""
    p = Place(tmp_path, default="plain").runs("a", "other").file(None if state is None else "[agent]\ncommand = fake\n", state)
    for verb in ("--status", "--shutdown"):
        w = p.who("--role a " + verb)
        assert (w.contract.name, w.role, w.keeper) == ("other", "a", True)
        (p.state / "fake" / p.slug / "b").mkdir(parents=True, exist_ok=True)
        assert p.who("--role b " + verb).contract.name == "plain"  # it has a store and runs under none: the default agent's
        assert p.who("--role a --profile fake " + verb).contract.name == p.who("--role a %s fake" % verb).contract.name == "fake"  # the line says
    if state in ("new", "changed"):
        refused(p, "--role a --delete", 1, "Refusing to launch until it is reviewed")
    p.runs("a", "fake")
    refused(p, "--role a --shutdown", 1, "nothing says which agent is meant, and 2 are running (a under fake a under other): name one, asb --shutdown --profile NAME")


def test_the_one_role_that_runs_is_meant_where_the_file_cannot_say_which_under_any_profile(tmp_path):
    p = Place(tmp_path, default="plain").file("[sandbox]\nrole = c\n", "changed")
    assert p.who("--shutdown") == Ends(1, "no role of this project is running, so there is nothing to shut down") and p.who("--status") == Ends(0, "no role of this project is running")
    p.runs("a", "other")
    w = p.who("--shutdown")
    assert (w.contract.name, w.role, w.where) == ("other", "a", "the one that runs")
    p.runs("b", "other")
    assert p.who("--shutdown").status == 1 and "2 are running (a b): name one with --role" in p.who("--shutdown").text


# ---- C, what the profile says ----

def test_c2_a_refused_file_refuses_the_line_but_one_that_looks_or_stops_which_goes_on_by_its_other_lines(p):
    why = "profile 'bad': T/profiles/bad/agent-sandbox: [agent] self-contained = 'no' is not yes"
    for words in ("bad", "--profile bad --exec true", "--profile bad --delete", "--reset skills bad", "--check bad", "--profile bad --preset none"):
        assert p.outcome(words) == (1, why)
    for words in ("--status bad", "--shutdown --profile bad"):
        w = p.who(words)
        assert [p.short(x) for x in w.said] == [why] and w.contract.daemon == ("d",)


LINES = ["", "--exec true", "--delete", "--reset skills", "--check", "--preset none", "--preset native", "--summarize", "--role a --serve"]  # each of a profile's that does not only look, or stop


def test_c2_so_does_a_base_that_no_sandbox_is_given_and_its_own_line_stands_for_what_looks_or_stops(tmp_path):
    p = Place(tmp_path, says={"plain": "[agent]\ncommand = plain\nbase = ~/link\n"})
    (p.home / ".ssh").mkdir()
    (p.home / "link").symlink_to(".ssh")
    why = "profile 'plain': T/profiles/plain/agent-sandbox: refusing [agent] base 'T/home/link' ('T/home/.ssh' is the secret store 'T/home/.ssh')."
    for words in LINES:
        assert p.outcome("--profile plain " + words) == (1, why), words
    for words in ("--status", "--shutdown", "--status plain", "--shutdown --profile plain"):  # the only agent here is the default one for these, as its file is refused
        w = p.who("--role a " + words)
        assert (w.contract.name, [p.short(x) for x in w.said]) == ("plain", [why])
    refused(p, "--role a --delete", 2, "; broken: plain, whose %s): name one, " % why[:-1].replace("profile 'plain': ", "file is refused: "))  # a part of a sentence has no stop


@pytest.mark.parametrize("chosen, good, status", [("", ["plain"], "plain"), ("bad", ["plain"], "bad"), ("plain", ["plain"], "plain"), ("bad", ["plain", "other"], "bad"), ("other", ["plain", "other"], "other"), ("", ["plain", "other"], None), ("", [], "bad"), ("bad", [], "bad")])
def test_p2_the_default_agent_for_what_looks_or_stops_may_be_one_whose_file_is_refused(tmp_path, chosen, good, status):
    """The one that is set; else the only one; and one that is refused stands beside no other. A line that does more has those alone that can run."""
    p = Place(tmp_path, says={n: PROFILES[n] for n in good} | {"bad": PROFILES["bad"] + "command = plain\n", "gone": PROFILES["bad"] + "command = nowhere\n", "torn": PROFILES["plain"], "typed": PROFILES["bad"] + "command = plain\nby-name-only = yes\n"}, default=chosen)
    (p.profiles / "torn/profile.sh").write_text("if then\n")  # no line can go on by that
    for verb in ("--status", "--shutdown"):
        if status is None:
            refused(p, "--role a " + verb, 2, "there are several agents asb can run (%s; broken: bad, whose file is refused" % " ".join(sorted(good)))
        else:
            assert p.who("--role a " + verb).contract.name == status
    does = good[0] if len(good) == 1 else chosen if chosen in good else ""
    if does:
        assert p.who("--role a --delete").contract.name == does
    else:
        refused(p, "--role a --delete", 2, "--delete acts on one profile's stores, and ")


# ---- B, the binary, and the offer of its install ----

def test_b7_what_runs_nothing_asks_for_no_binary_and_what_runs_one_does(p):
    for words in ("--status away", "--shutdown away", "--delete away", "--reset skills away", "--check away"):
        assert p.who(words).binary is None
    w = p.file("[agent]\ncommand = away --all\n").who("--status")
    assert w.named.words == ("away", "--all") and w.before == ()
    for words in ("--profile away", "--profile away --exec true", "--role a --serve --profile away", "--summarize --profile away", "--profile away --preset none"):
        refused(p, words, 1, "no 'awaybin' on PATH to run")
    refused(p, "away", 1, "no 'away' on PATH to run. Install the agent, or name its binary: asb --profile away /path/to/away")  # the word as it is typed, whatever command the profile names


def test_b8_how_another_is_named_is_said_where_this_one_was(p):
    p.file("[agent]\ncommand = other\n")
    refused(p, "", 1, "name its binary: --agent /path/to/other, or in .agent-sandbox, [agent] command = /path/to/other")
    refused(p, "--role default", 1, "name its binary for role 'default': --agent default=/path/to/other")
    refused(p, "--role a", 1, "name its binary for role 'a': --agent a=/path/to/other, or in .agent-sandbox, [agent:a] command = /path/to/other")
    refused(p, "--profile other xyzz", 1, "name its binary: asb --profile other /path/to/xyzz")


@pytest.mark.parametrize("words, offered", [
    ("fake", True), ("--profile fake", True), ("--agent fake", True), ("--resume fake", True), ("--preset none fake", True), ("--account nosuch fake", True), ("fake agents", False), ("--profile fake --exec true", False),
    ("--role a --serve fake", False), ("--summarize fake", False)])
def test_o_an_install_is_offered_to_a_launch_at_a_terminal_alone(tmp_path, words, offered):
    p = Place(tmp_path, installed=False)
    why = "fake is not installed for agent-sandbox: install it, asb --install fake"
    for kw in ({}, {"terminal": True, "turn": True}):
        refused(p, words, 1, why, **kw)
    if offered:
        assert p.who(words, terminal=True).binary is None
    else:
        refused(p, words, 1, why, terminal=True)
    (p.state / "fake/install").mkdir()
    (p.state / "fake/install/current").symlink_to("../x")
    refused(p, words, 1, "fake is not installed for agent-sandbox (", terminal=True)  # one that is broken never is


# ---- V, a verb of the agent's own; M, --resume ----

def test_v_a_verb_joins_what_runs_and_starts_nothing(p):
    p.file("[connect:*]\n[agent]\naccount = nosuch\neffort = high\n[agent:b]\ncommand = fake stop x\n")
    for words, verb, looks in (("fake agents", "agents", True), ("--role a fake stop x", "stop", False), ("--role b", "stop", False)):
        w = p.who(words)
        assert (w.verb, w.looks, w.account.directory, w.account.wrong, w.levels) == (verb, looks, "", "", None)
    assert p.who("fake -x agents").verb == p.who("--profile fake --exec agents").verb == p.who("plain agents").verb == ""
    p.file("[agent]\ncommand = fake\n", "changed").runs("b")
    w = p.who("--role a fake stop x", terminal=True)  # no review is asked, and the file is not needed
    assert w.said[-1].endswith("is not approved as it is now; this command does not need it.")
    assert p.who("--role b fake stop x").keeper


def test_v3_m_what_a_verb_does_not_go_with_and_the_words_that_resume(p):
    refused(p, "--resume fake agents", 2, "--resume resumes the agent's last session at a launch; it is not combined with the verb 'agents'")
    refused(p, "--role a --serve fake agents", 2, "--serve runs the agent's session; 'agents' is a verb, not a session")
    refused(p, "--resume plain", 2, "--resume: profile 'plain' says nothing of how to resume a session ([agent] resume)")
    w = p.file("[agent]\ncommand = fake --m 1\n").who("--resume")
    assert (w.before, w.after) == (("--m", "1"), ("--continue",)) and p.who("fake").after == ()


# ---- N, the account; Z, no sandbox ----

ACCOUNTS = "[connect:*]\n[agent]\naccount = x\n[agent:a]\naccount = z\n[agent:b]\naccount = -\n"


@pytest.mark.parametrize("words, name, whence", [
    ("fake", "x", ".agent-sandbox [agent] account"), ("--role a fake", "z", ".agent-sandbox [agent:a] account"), ("--role b fake", "", ".agent-sandbox [agent:b] account"), ("--role a --account - fake", "", "--account"),
    ("--role a --account x fake", "x", "--account"), ("--role a --account x --account a=- fake", "", "--account"), ("--role a --profile other", "z", ".agent-sandbox [agent:a] account"), ("--role a --profile fake --exec true", "z", ".agent-sandbox [agent:a] account"),
    ("--check fake", "x", ".agent-sandbox [agent] account")])
def test_n1_n2_the_account_is_the_roles_whatever_agent_the_line_names(p, words, name, whence):
    w = p.file(ACCOUNTS).who(words)
    assert w.account == Account(name, whence, str(p.state / w.contract.name / "accounts" / name) if name else "")


def test_n3_an_account_that_can_be_no_directory_is_said_to_the_start_that_wants_it(p):
    for words, why in (("--account nosuch fake", "the account 'nosuch' (--account): there is no T/home/.local/state/agent-sandbox/fake/accounts/nosuch for the agent fake: log it in with asb --agent fake --account nosuch --login"),
                       ("--account x plain", "the account 'x' (--account): profile 'plain' says nothing of which of its agent's files are an account's"),
                       ("--preset native --account x fake", "the account 'x' (--account): preset native binds the agent's own base")):
        w = p.who(words)
        assert p.short(w.account.wrong).startswith(why) and w.account.directory == "" and p.who("--check " + words if "preset" not in words else words).account.wrong == w.account.wrong
    assert p.who("--account nosuch --delete fake").account == Account("nosuch", "--account")  # which has no use for it


def test_n4_a_join_is_on_the_running_roles_account(p):
    p.file("[agent]\naccount = nosuch\neffort = high\n").runs("a")
    w = p.who("--role a fake")
    assert w.keeper and w.account == Account() and w.levels.effort == Level("high", "[agent]")  # the live file's level, where it is in force
    assert p.who("--role a --account x fake").account.name == "x"  # the engine holds it against the running one


def test_z_with_no_sandbox(p):
    p.file(ACCOUNTS + "effort = high\n").runs("b")
    refused(p, "--preset none fake", 2, "the account 'x' (.agent-sandbox [agent] account): --preset none runs the agent with no sandbox, so no account's directory can be its state directory")
    w = p.who("--role b --preset none fake")
    assert (w.keeper, w.levels.effort, w.role) == (False, Level("high", "[agent:b]"), "b")
    assert p.who("--role b --preset none --profile fake --exec true").levels is None and p.who("--role b --preset none fake agents").levels is None
    p.file(ACCOUNTS, "changed")
    assert p.who("--preset none fake").account == Account()  # nothing is taken of a file that is not in force, and it stops nothing
    assert p.who("--preset none fake", terminal=True).contract.name == "fake" and p.who("--preset none", terminal=True) == Review()  # it may name the agent


# ---- E, the levels ----

def test_e_the_levels_of_a_session(p):
    p.file("[connect:*]\n[agent]\neffort = low\n[agent:a]\neffort = -\nauto-compact = on\n[agent:b]\neffort = huge\n[agent:c]\nauto-compact = never\ncontext-plan = 200%\n[agent:d]\ncontext-plan = 200%\n[agent:e]\ncontext-rescue = 9%\n")
    assert p.who("fake").levels.effort == Level("low", "[agent]") and p.who("fake").levels.auto_compact == Level()
    assert p.who("--role a fake").levels[:2] == (Level("-", "[agent:a]"), Level("on", "[agent:a]"))
    refused(p, "--role b fake", 2, "role 'b': .agent-sandbox [agent:b] effort = huge is not an effort level (low medium high xhigh max); refusing the launch")
    refused(p, "--role c --preset none fake", 2, "role 'c': .agent-sandbox [agent:c] auto-compact = never is not a value (on off idle-off); refusing the launch")
    refused(p, "--role d fake", 2, "role 'd': .agent-sandbox [agent:d] context-plan = 200% is not a value (a percent of the stop, 1% to 100%); refusing the launch")
    refused(p, "--role e fake", 2, "role 'e': .agent-sandbox [agent:e] context-rescue = 9% is not a value (tokens left before the stop, a number); refusing the launch")
    assert p.who("--role b --check fake").levels.effort.takes == "low medium high xhigh max"  # which says it
    for words in ("--role b --profile fake --exec true", "--role b fake agents", "--role b --status fake", "--role b --delete fake", "--role b --serve fake", "--role b --summarize fake"):
        assert p.who(words).levels is None
    assert p.file(None).who("--role a fake").levels.auto_compact == Level("off", "role")


# ---- Q, the order; G, the gate ----

def test_q_what_the_line_alone_makes_a_refusal_comes_before_the_review_and_the_roles_agent_after_it(p):
    for state in ("new", "changed", "gone"):
        p.file("[agent]\ncommand = fake\neffort = huge\n", state)
        for words in ("nosuch", "--profile nosuch", "away", "--resume plain", "--exec true", "--profile bad"):
            assert p.outcome(words, terminal=True) == p.outcome(words)
        for words in ("", "fake", "--role a", "--agent fake", "--agent nosuch", "--agent b=fake", "--profile fake --exec true", "--delete", "--delete fake", "--reset skills", "--summarize", "--role a --serve", "--account nosuch fake", "--resume"):
            assert p.who(words, terminal=True) == Review()
            assert p.outcome(words, terminal=True, reviewed=True) == p.outcome(words)  # once
        for words in ("--status fake", "--shutdown fake", "fake agents"):
            assert p.who(words, terminal=True) != Review()
        refused(p, "fake", 1, "Refusing to launch")
        refused(p, "--delete fake", 1, "Refusing to launch")
    assert p.file("[agent]\ncommand = fake\n").who("", terminal=True).contract.name == "fake"


def test_g_a_role_that_the_file_has_no_section_for_and_a_join_by_the_keepers_file(p):
    p.file("[connect:a]\n")
    refused(p, "--role b fake", 1, "role (--role): role 'b' matches no role section of .agent-sandbox (it has: a)")
    assert p.runs("b").who("--role b fake").keeper  # it runs as that role
    p.file("[connect:a]\n", "changed")
    refused(p, "--role a fake", 1, "Refusing to launch")
    assert p.who("--role b fake").keeper


def test_a5_the_files_arguments_are_the_agents_for_each_line_that_runs_it(p):
    p.file("[agent]\ncommand = fake --m 1\n")
    for words in ("--role a", "--role a --serve", "--role a --summarize", "--role a --preset none"):
        assert p.who(words).before == ("--m", "1")


def test_a6_what_is_said_of_the_file_is_so(p):
    p.runs("b", copy=True).runs("a", "other")
    assert "approved" not in p.file("[briefing]\nmode = off\n").outcome("--role a")[1]  # it is, and names no agent
    assert ".agent-sandbox is not approved, so it was not read" in p.file("[agent]\ncommand = plain\n", "changed").outcome("--role a")[1]  # a runs under no file, and b is another


def test_check_goes_by_the_live_file_of_a_role_that_runs_and_by_its_own_call_for_one_profile(p):
    w = p.file("[agent]\naccount = x\n").runs("a", copy=True).who("--role a --check fake")
    assert not w.keeper and w.account.name == "x"
    assert p.who("--check --profile plain", one_of=True).contract.name == "plain"


def test_r_which_role_is_meant_and_where_it_was_said(p):
    p.runs("a")
    for words in ("--role a fake", "--role a --status fake", "--role a fake stop x", "--role a --preset none fake"):
        assert (p.who(words).role, p.who(words).where) == ("a", "--role")
    assert p.who("fake", AGENT_SANDBOX_ROLE="a").where == "AGENT_SANDBOX_ROLE" and p.who("fake").where == "default"
    p.file("[sandbox]\nrole = b\n", "changed")
    assert p.who("--preset none fake").role == "default"  # nothing is taken of the file


def test_g_a_keeper_that_nothing_holds_opens_no_gate(p):
    """Its launch may replace it, so the project's file is the one that counts; what looks at it or stops it goes by its own."""
    p.file("[agent]\ncommand = fake\n", "changed").runs("a", joined=False)
    for words in ("--role a fake", "--role a --profile fake --exec true", "--role a --delete fake", "--role a --reset skills fake"):
        refused(p, words, 1, "Refusing to launch")
    assert p.who("--role a --shutdown fake").keeper and p.who("--role a fake stop x").keeper


def test_v1_a_verb_where_no_role_runs_and_the_file_cannot_say_which(p):
    p.file("[sandbox]\nrole = a\n", "changed")
    assert p.who("fake stop x") == Ends(1, "no role of this project is running, so there is nothing to stop") and p.who("fake agents") == Ends(0, "no role of this project is running")


def test_all_that_is_wrong_is_said_to_a_line_that_goes_on(p):
    w = p.file("[agent]\ncommand = fake\n", "new").who("--status bad")
    assert "self-contained" in w.said[0] and "never been approved" in w.said[1] and len(w.said) == 2


# ---- what holds of every line, whatever a table says ----

# an agent as a line may say it, the program that it is and its profile; None: no profile is named by it
SAID = {"fake": ("fakebin", "fake"), "plain": ("plain", "plain"), "BIN/plain": ("plain", "plain"), "BIN/xyz": None, "nosuch": None}
KINDS = {"": [], "--resume": ["--resume"], "none": ["--preset", "none"], "--serve": ["--serve"], "--summarize": ["--summarize"], "--status": ["--status"], "--shutdown": ["--shutdown"], "--delete": ["--delete"], "--reset": ["--reset", "skills"], "--check": ["--check"]}
RUNS = ("", "--resume", "none", "--serve", "--summarize")
ROLES = ("default", "a", "b")
OTHERS = ("[agent]\ncommand = BIN/otherbin2\naccount = z\n", "[agent:*]\ncommand = other\naccount = z\n[agent:a]\ncommand = plain\naccount = -\n[agent:b]\ncommand = nosuch\naccount = x\n", None)


def ways(said, role):
    """Every way to say on a line that SAID is ROLE's."""
    yield [said]
    for form in ("", role + "=", "%s*=" % role[:1], "[%s]*=" % role[0], "*="):
        yield ["--agent", form + said]
        yield ["--agent=" + form + said]
    yield ["--agent", "*=other", "--agent", "%s=%s" % (role, said)]
    yield ["--agent", "other", "--agent", "%s*=%s" % (role[:1], said)]


def test_the_agent_that_a_line_names_for_a_role_is_the_one_that_runs_or_the_line_is_refused(p):
    ran = no = 0
    for text, role, (kind, flags), (said, is_) in itertools.product(OTHERS, ROLES, KINDS.items(), SAID.items()):
        p.file(text)
        for way in ways(said, role):
            for words in (["--role", role, *flags, *way], *([[*flags, *way]] if role == "default" and kind != "--serve" else [])):
                w = p.outcome(words)
                if isinstance(w, tuple):
                    no += 1
                    assert is_ is None or w[0] in (1, 2) and ("resume" in w[1] or "--preset none runs" in w[1]), (words, w)
                    continue
                assert is_ is not None and w.named.where == LINE and w.contract.name == is_[1] and w.before == (), (words, w)
                assert p.program(w) == (is_[0] if kind in RUNS else ""), (words, w)
                ran += 1
    assert ran > 1500 and no > 1000


def test_a_form_reaches_the_roles_that_it_names_and_no_other(p):
    n = 0
    for text, role, (_, flags), glob in itertools.product(OTHERS, ROLES, KINDS.items(), ("a", "b", "default", "[ab]", "a*", "?", "c", "d*")):
        reaches = {"a": role == "a", "b": role == "b", "default": role == "default", "[ab]": role in "ab", "a*": role == "a", "?": role in "ab", "c": False, "d*": role == "default"}[glob]
        p.file(text)
        for form in (["--agent", glob + "=plain"], ["--account", glob + "=x", "--agent", "fake"]):
            w = p.outcome(["--role", role, *flags, *form])
            if not reaches:
                assert w[0] == 2 and "'%s' matches no role of this launch (its role is '%s')" % (glob, role) in w[1], (role, form, w)
                n += 1
            elif not isinstance(w, tuple) and form[0] == "--agent":
                assert w.contract.name == "plain"
    assert n > 200


def test_a_verb_acts_on_the_stores_of_the_profile_that_the_line_or_the_file_gives_the_role(tmp_path):
    p = Place(tmp_path, default="other")
    for role, profile in itertools.product("abc", ("fake", "plain", "other")):
        p.runs(role, profile)
    p.file("[agent:a]\ncommand = plain\n[agent:b]\ncommand = fake\n[agent:c]\ncommand = nosuch\n")
    by_file = {"a": "plain", "b": "fake", "c": None}
    for role, verb in itertools.product("abc", ("--status", "--shutdown", "--delete", "--reset skills")):
        for line, want in (("", by_file[role]), ("--profile other", "other"), ("other", "other"), ("--agent %s=other" % role, "other"), ("--agent other", "other"), ("--profile fake --agent other", "fake"), ("--profile fake other", "fake")):
            words = ("--role %s %s %s" % (role, verb, line)).split()
            w = p.outcome(words)
            assert w[0] == 2 if want is None else (w.contract.name, w.role) == (want, role), (words, w)


def test_the_account_that_is_named_is_the_one_used_or_the_line_is_refused(p):
    n = 0
    for text, role, (kind, flags), name in itertools.product(OTHERS, ROLES, KINDS.items(), ("x", "z", "-", "nosuch")):
        p.file(text)
        for way in ([name], [role + "=" + name], ["*=" + name], ["z", role + "=" + name]):
            w = p.outcome(["--role", role, *flags, *(y for a in way for y in ("--account", a)), "fake"])
            if isinstance(w, tuple):
                assert kind == "none" and name != "-" and "--preset none" in w[1], (role, kind, way, w)
                continue
            n += 1
            assert w.account.name == name.removeprefix("-") and w.account.whence == "--account"
            wants = kind in ("", "--resume", "--check") and name != "-"
            assert (w.account.directory != "") == (wants and name != "nosuch") and (w.account.wrong != "") == (wants and name == "nosuch")
    assert n > 300


def test_what_a_kind_of_line_does_not_need_does_not_change_it(tmp_path):
    """The same of a host whose program, account and levels are broken as of a whole one."""
    whole, broken = Place(tmp_path / "w"), Place(tmp_path / "b", installed=False)
    text = "[agent]\ncommand = fake\naccount = %s\neffort = %s\n"
    whole.file(text % ("x", "low"))
    broken.file(text % ("nosuch", "huge"))
    same = lambda p, w: repr(dataclasses.replace(w, account=w.account._replace(name=""), policy=None)).replace(str(p.tmp), "T")  # noqa: E731
    for verb, role in itertools.product(("--status", "--shutdown", "--delete", "--reset skills"), ROLES):
        for how in ("", "fake", "--agent fake", "--profile fake"):
            words = "--role %s %s %s" % (role, verb, how)
            assert same(whole, whole.who(words)) == same(broken, broken.who(words)), words


def test_nothing_of_one_role_is_in_what_another_is_given(p):
    a, b = ("[agent:%s]\ncommand = BIN/plain of-%s\naccount = %s\naccounts = of-%s\neffort = %s\nauto-compact = %s\ncontext-plan = %s\n" % x for x in (("a", "a", "x", "a", "low", "on", "11%"), ("b", "b", "z", "b", "max", "idle-off", "22%")))
    alone = p.file(b).who("--role b")
    assert (alone.before, alone.account.name, alone.levels.effort.value) == (("of-b",), "z", "max")
    for text, line in itertools.product((a + b, b + a, "[agent]\ncommand = nosuch\n" + a + b), ("", "--check", "--preset isolated")):
        both, own = p.file(text).who("--role b " + line), p.file(b).who("--role b " + line)
        assert dataclasses.replace(both, levels=None, policy=None) == dataclasses.replace(own, levels=None, policy=None)  # the policy is the whole file, for any role
        assert p.file(text).who("--role b " + line).levels == alone.levels


def test_a_verb_of_asbs_starts_no_agent(p):
    """Nor does one that only looks at what runs, or stops it, have a program to start."""
    for text, role, (kind, flags), said in itertools.product(OTHERS, ROLES, KINDS.items(), SAID):
        if kind in RUNS:
            continue
        for extra in ([], ["--resume"], ["--preset", "none"], ["--verbose"], ["--preset", "native"]):
            w = p.file(text).outcome(["--role", role, *flags, *extra, said])
            assert isinstance(w, tuple) or w.binary is None and w.before == w.after == (), (flags, extra, said)


# ---- beside the record ----

RULED = {  # why a line of WORDS is judged otherwise than it was: by its words, what is said of it NOW, "" for nothing, and what was SAID of it
    "a form is judged for no role that is not known": lambda words, now, said: "it cannot say which role is meant: name it" in now,
    "what runs nothing asks for no binary": lambda words, now, said: not now and {"--status", "--shutdown", "--delete", "--reset"} & set(words) and any(x in said for x in ("is not installed", "on PATH to run", "is not profile", "is not an executable")),
    "one sentence for a word that names no profile": lambda words, now, said: "names no profile. Say which" in now and "names no profile. Profiles available" in said,
    "a file that is not approved stops no line that looks": lambda words, now, said: ".agent-sandbox" in said and "Refusing to launch" in said or "missing" in said,
}


def test_beside_the_engines_record_nothing_else_changed(tmp_path):
    with open(pathlib.Path(__file__).with_name("who_answers.json"), encoding="utf-8") as fh:
        record = json.load(fh)
    places, ruled, same = {}, dict.fromkeys(RULED, 0), 0
    for words, text, state, inst, default, runs, environ, status, said, ran, accounts in record["lines"]:
        inst = inst.removeprefix("late-")
        key = (inst, default, tuple(runs))
        if key not in places:
            q = places[key] = Place(tmp_path / str(len(places)), record["profiles"], default, installed=False, programs=("plain", "otherbin", "xyz", "claude2"), of="claude", binary="claude")
            q.install(inst)
            os.symlink(q.state / "claude/install/2.1.300/claude", q.bin / "claude")
            (q.state / "other/accounts/ln").symlink_to("x")
            (q.state / "claude/accounts/ln").symlink_to("x")
            for r in runs:
                role, profile = r[0], r[2:] if r[1:2] == ":" else "claude"
                q.runs(role, profile, joined=r[1:] != "~")
        q = places[key].file(text, state)
        w = q.outcome(words, turn="AGENT_SANDBOX_SERVE_TURN" in environ)
        now = w[1] if isinstance(w, tuple) and not isinstance(w, (Ends, Check)) else w.text if isinstance(w, Ends) else "\n".join(w.said) if isinstance(w, Check) and w.ends else ""
        if isinstance(w, who.Who):
            effort = w.levels.effort.value.removeprefix("-") if w.levels else ""
            typed = q.words(words)[len(words) - words[::-1].index("--exec"):] if "--exec" in words else []
            start = [*([{"claude": "--effort", "twin": "--effort", "other": "--level"}.get(w.contract.name, "")] if effort else []), *([effort] if effort else [])]
            ok = not ran or (ran == [pathlib.Path(x).name if i == 0 else x for i, x in enumerate(typed)] if typed and "none" not in " ".join(words) else ran[:1 + len(start)] in ([q.program(w), *start], [q.program(w), *start][:1]))
            ok = ok and (not ran or runs or not accounts or w.account.name in accounts or w.account.name == "ln")
        else:
            ok = not ran
        first = "" if isinstance(w, Ends) and w.status == status == 0 else q.short(now).split("\n")[0][:150]
        if ok and (first == said or not first and (not said or status == 0 or not refusal_of_who(said))):
            same += 1
            continue
        why = [k for k, holds in RULED.items() if holds(words, first, said)]
        assert why, (words, text, state, inst, default, runs, "was", status, said, ran, "is", first, w if not first else "")
        ruled[why[0]] += 1
    assert same > 300 and all(ruled.values()), (same, ruled)


def refusal_of_who(said):
    """Is SAID of who runs? What the later phases of the engine refuse is theirs."""
    return not any(x in said for x in ("no conversation to summarize", "names no prompt", "has no [serve] section", "says nothing of how to run one turn", "is running with", "is running;", "end it first", "is running, so", "is not running", "so it has no background", "a launch refuses this role",
                                       "[serve]", "approved earlier", "the account ", "there is no T/", "is already served", "context-", "is briefed from"))
