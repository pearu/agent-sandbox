"""A role's agent (agent_sandbox/core/agent.py, #504, Stage 4b), and what the engine has of it.

THE RULE is held to the one it replaced: agent_answers.json has what bash's _as_agent_resolve,
_as_account_resolve, the levels' resolvers and _as_dotfile_pick said for a role, by the line's
forms and a project's file, for the cases by hand and 720 generated ones, as recorded from the
last engine that resolved them itself, in the C locale."""

import functools
import hashlib
import json
import pathlib

import pytest

from agent_sandbox.core import agent, policy
from agent_sandbox.core import Refused
from agent_sandbox.core.agent import LINE, Level, Levels, Named, form, forms_for, of_role
from contract_generated import ACCOUNTS, AGENTS, cases

ANSWERS = pathlib.Path(__file__).with_name("agent_answers.json")

BOTH = "[agent]\ncommand = a --x\naccount = work\naccounts = work spare\neffort = low\n[agent:r]\ncommand = b\naccount = -\neffort = high\n[agent:*]\ncommand = c\n"


@functools.cache
def every_case():
    """(files, cases), the generated ones and, by hand: each form alone for a role it names, one it does not and --roles'; no
    file; a role with no name."""
    files, out = cases(240)
    files.update(both=BOTH, none="")
    for x in [*("--agent=" + a for a in AGENTS), *("--account=" + a for a in ACCOUNTS)]:
        out += [("both", "r", False, [x]), ("none", "impl-1", False, [x]), ("both", "impl-1", True, [x])]
    out += [(f, r, False, []) for f in ("both", "none") for r in ("r", "s", "default", "")]
    out.append(("both", "r", True, ["--agent=s=x", "--agent=y", "--agent=[rs]=z", "--account=s=q", "--account=r=w"]))
    out.append(("none", "r", False, ["--agent=[rs]=x", "--agent=r*=x", "--agent=?=y", "--account=r=a", "--account=r=a", "--account=r=b"]))
    return files, out


def python_says(text, role, several, words):
    forms = [form(*x.split("=", 1)) for x in words]
    if several:
        forms = forms_for(role, forms)
    p = policy.read(text)
    where = lambda x: "dotfile:" + x if x[:1] == "[" else x  # as bash had it  # noqa: E731

    def said(of):
        """(status, the words, where, why there are none)."""
        try:
            x = of(role, forms, p)
        except Refused as e:
            return str(e.status), (), "", e.messages[0]
        return "0", x.words, where(x.where), ""
    (a_status, a_words, a_from, a_said), (c_status, c_words, c_from, c_said) = said(agent.agent_of), said(agent.account_of)
    accounts = agent.may_move_to(role, p)
    got = {"agent-status": [a_status], "agent": list(a_words), "agent-from": [a_from], "agent-said": [a_said], "account-status": [c_status], "account": [" ".join(c_words).removeprefix("-")],
           "account-from": [c_from], "account-said": [c_said], "accounts": [" ".join(accounts.words), where(accounts.where)]}
    got.update({"_" + k: [x.value, where(x.where)] for k, x in agent.levels_of(role, p)._asdict().items()})
    return {k: v for k, v in got.items() if v not in ([], [""])}


def case_name(f, role, several, forms):
    return "%s %s %d %s" % (f, role, several, " ".join(forms))


def test_a_roles_agent_is_what_bash_made_it():
    was = json.loads(ANSWERS.read_text())
    files, asked = every_case()
    assert set(was) == {case_name(*x) for x in asked}
    for x in asked:
        got = dict(sorted(python_says(files[x[0]], *x[1:]).items()))
        if x[0] not in ("both", "none"):  # a generated file's: a digest
            got = hashlib.sha256(json.dumps(got).encode()).hexdigest()[:16]
        assert got == was[case_name(*x)], "%s\n%s" % (case_name(*x), files[x[0]])


# ---- what bash did otherwise, each ruled (T103) ----------------------------------------------------

def test_an_accounts_name_is_the_files_rule():
    # a letter of any alphabet, in every locale (the user's word, T95); --account took ASCII
    assert of_role("r", [form("--account", "\u00e9")], None).account == Named(("\u00e9",), LINE)


@pytest.mark.parametrize("blank", [" ", "\t", "\u3000", "\u2003", "\u2028"])
def test_an_agent_is_one_word_in_every_locale(blank):
    # bash refused a blank that is not ASCII in a UTF-8 locale alone; a no-break space is no blank
    assert form("--agent", "a%sb" % blank).bad.startswith("--agent 'a%sb': AGENT is one word" % blank)
    assert not form("--agent", "a\u00a0b").bad


# ---- the value ----------------------------------------------------------------------------------

def test_no_file_is_a_file_that_says_nothing():
    for role in ("r", "default", ""):
        for forms in ([], [form("--agent", "claude"), form("--account", "r=work")]):
            assert of_role(role, forms_for(role, forms), None) == of_role(role, forms_for(role, forms), policy.read(""))


def test_each_value_and_where_it_was_said():
    a = of_role("r", [form("--account", "spare")], policy.read(BOTH))
    assert a == agent.RoleAgent("r", agent=Named(("b",), "[agent:r]"), account=Named(("spare",), "line"), may_move_to=Named(("work", "spare"), "[agent]"),
                                levels=Levels(Level("high", "[agent:r]"), Level("off", "role"), Level("85%", "default"), Level("25000", "default")))
    assert of_role("default", [], None).levels.auto_compact == Level()
    a = of_role("s", [], policy.read(BOTH))
    assert (a.agent, a.account, a.account.account) == (Named(("c",), "[agent]"), Named(("work",), "[agent]"), "work")  # `[agent:*]` is `[agent]`, the later line of the two
    base = of_role("r", [], policy.read(BOTH)).account
    assert (base, base.account) == (Named(("-",), "[agent:r]"), "")


def test_a_level_that_its_key_does_not_take_says_what_it_takes():
    a = of_role("r", [], policy.read("[agent]\neffort = low high\nauto-compact = -\ncontext-plan = 0%\ncontext-rescue = 1\n")).levels
    assert a == (Level("low high", "[agent]", policy.EFFORT_LEVELS), Level("-", "[agent]"), Level("0%", "[agent]", "a percent of the stop, 1% to 100%"), Level("1", "[agent]"))


def test_the_agents_fault_is_not_the_accounts():
    forms = [form("--agent", "s=x"), form("--account", "work")]
    assert agent.account_of("r", forms, None) == Named(("work",), LINE)
    for of in (agent.agent_of, of_role):
        with pytest.raises(Refused) as e:
            of("r", forms, None)
        assert (e.value.status, e.value.messages) == (2, ("--agent s=x: 's' matches no role of this launch (its role is 'r')",))


FILE = "[connect:*]\n[agent:r*]\ncommand = claude -a\neffort = max\n[agent:r1]\ncommand = claude -b\n[agent]\ncommand = claude -u\neffort = low\n[agent:gate]\neffort = -\n"


@pytest.mark.parametrize("role, forms, command, effort", [
    ("q", [], ("claude -u", "[agent]"), ("low", "[agent]")),  # every role's
    ("r2", [], ("claude -a", "[agent:r*]"), ("max", "[agent:r*]")),  # a role's own beats it, whatever the order
    ("r1", [], ("claude -b", "[agent:r1]"), ("max", "[agent:r*]")),  # among those that match, the later
    ("gate", [], ("claude -u", "[agent]"), ("-", "[agent:gate]")),  # none, whatever a weaker line says
    ("r1", ["claude"], ("claude", "line"), ("max", "[agent:r*]")),  # the line's beats the file's, its fixed arguments with it
])
def test_the_order_of_the_file_and_the_line(role, forms, command, effort):
    a = of_role(role, [form("--agent", x) for x in forms], policy.read(FILE))
    assert ((" ".join(a.agent.words), a.agent.where), a.levels.effort[:2]) == (command, effort)


@pytest.mark.parametrize("forms", [["claude"], ["r=claude"], ["r*=claude"], ["r*=nosuch", "r=claude"], ["nosuch", "r*=claude"], ["r=claude", "nosuch"], ["r=claude", "r=claude"]])
def test_the_lines_forms(forms):
    # the name, then a glob, then a bare one; the same twice is one
    assert of_role("r", [form("--agent", x) for x in forms], policy.read(FILE)).agent == Named(("claude",), "line")


def test_which_levels_a_key_takes():
    takes = {"effort": ["low", "medium", "high", "xhigh", "max"], "auto-compact": ["on", "off", "idle-off"], "context-plan": ["1%", "9%", "10%", "99%", "100%"],
             "context-rescue": ["1", "50", "25000", "1" * 15]}
    words = {w for ws in takes.values() for w in ws} | {"low medium", "on off", "off idle-off", "High", "0%", "101%", "110%", "05%", "%", "0", "01", "1" * 16, "1k", "low\n", "50%\n", "", "\u0661"}
    for key, ws in takes.items():
        assert {w for w in words if agent.takes(key, w)} == set(ws), key
        assert agent.takes(key, "-")  # none
    # what a refusal says of the two that are no list of words
    assert (agent.LEVELS["context-plan"], agent.LEVELS["context-rescue"]) == ("a percent of the stop, 1% to 100%", "tokens left before the stop, a number")
