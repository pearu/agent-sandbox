"""A role's agent (agent_sandbox/core/agent.py, #504, Stage 4b), proven against the engine's own
resolvers: tests/helpers/contract-dump.sh sources the engine and gives what _as_agent_resolve,
_as_account_resolve, the levels' resolvers and _as_dotfile_pick say for a role, by the line's
forms and a project's file; the same is made here from of_role by the steps' names
(dotfile/contract_steps.py), and the two are one, in three locales.

The named difference: a letter that is not ASCII in --account's name (the file's rule, which the
user chose). The bash resolvers are deleted once the engine plays these steps."""

import functools
import os

import pytest

from agent_sandbox.core import agent, policy
from agent_sandbox.core.agent import LINE, Said, form, forms_for, of_role
from agent_sandbox.dotfile import contract_steps as steps
from contract_generated import ACCOUNTS, AGENTS, cases
from test_contract import LOCALES, bash_says

# What the steps of a role's agent may name, one by one.
NAMES = """_ra_role _ra_command _ra_command_from _ra_command_bad _ra_account _ra_account_from _ra_account_bad _ra_accounts _ra_accounts_from
_ra_effort _ra_effort_from _ra_auto_compact _ra_auto_compact_from _ra_context_plan _ra_context_plan_from _ra_context_rescue _ra_context_rescue_from""".split()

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
    out = {}
    for s in steps.of_role(of_role(role, forms, policy.read(text))):
        assert s.when == "%" + role and s.what[0] == "=" and s.what[1:] in NAMES, s
        out[s.what[5:]] = s.value
    assert out.pop("role") == role

    def get(k):
        return out.get(k, "")
    got = {"agent-status": ["2" if get("command_bad") else "0"], "agent": get("command").split(), "agent-from": [get("command_from")],
           "agent-said": [get("command_bad")], "account-status": ["2" if get("account_bad") else "0"], "account": [get("account").removeprefix("-")],
           "account-from": [get("account_from")], "account-said": [get("account_bad")], "accounts": [get("accounts"), get("accounts_from")]}
    got.update({"_" + k: [get(k), get(k + "_from")] for k in ("effort", "auto_compact", "context_plan", "context_rescue")})
    return {k: v for k, v in got.items() if v not in ([], [""])}


def bash_reads(tmp_path, files, asked, loc="C"):
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    n = min(len(asked), os.cpu_count() or 1)
    shares = []
    for i in range(n):
        words = [w for f, r, several, forms in asked[i::n] for w in (str(tmp_path / f), r, str(int(several)), str(len(forms)), *forms)]
        (tmp_path / ("cases.%d" % i)).write_text("".join(w + "\0" for w in words))
        shares.append([str(tmp_path / ("cases.%d" % i))])
    return bash_says(tmp_path, "agent", shares, loc)


@pytest.mark.parametrize("loc", LOCALES)
def test_a_roles_agent_is_what_the_engines_resolvers_say(tmp_path, loc):
    files, asked = every_case()
    bash = bash_reads(tmp_path, files, asked, loc)
    for f, role, several, forms in asked:
        case = "%s %s %d %s" % (f, role, several, " ".join(forms))
        assert python_says(files[f], role, several, forms) == bash[case], "%s\n%s" % (case, files[f])


def test_an_accounts_name_is_the_files_rule(tmp_path):
    # the user's word (T95): a letter of any alphabet, in every locale; bash took ASCII here
    case = ("none", "r", False, ["--account=\u00e9"])
    old = bash_reads(tmp_path, {"none": ""}, [case])["none r 0 --account=\u00e9"]
    assert old["account-status"] == ["2"] and "is not an account name" in old["account-said"][0]
    assert of_role("r", [form("--account", "\u00e9")], None).account == Said("\u00e9", LINE)


# ---- the value ----------------------------------------------------------------------------------

def test_no_file_is_a_file_that_says_nothing():
    for role in ("r", "default", ""):
        for forms in ([], [form("--agent", "claude"), form("--account", "r=work")]):
            assert of_role(role, forms, None) == of_role(role, forms, policy.read(""))


def test_each_value_and_where_it_was_said():
    a = of_role("r", [form("--account", "spare")], policy.read(BOTH))
    assert a == agent.RoleAgent("r", command=Said("b", "[agent:r]"), account=Said("spare", "line"), accounts=Said("work spare", "[agent]"),
                                effort=Said("high", "[agent:r]"), auto_compact=Said("off", "role"),
                                context_plan=Said("85%", "default"), context_rescue=Said("25000", "default"))
    assert of_role("default", [], None).auto_compact == Said()


def test_the_agents_fault_is_not_the_accounts():
    a = of_role("r", [form("--agent", "s=x"), form("--account", "work")], None)
    assert a.command.bad and not a.command.value and a.account == Said("work", LINE)


# ---- what bash keeps too ------------------------------------------------------------------------

def test_the_levels_and_their_defaults_are_the_engines(tmp_path):
    words = ["low", "medium", "high", "xhigh", "max", "on", "off", "idle-off", "low medium", "on off", "-", "High", "0%", "1%", "9%", "10%", "99%", "100%", "101%", "110%", "05%", "50", "%", "1", "0", "25000",
             "1" * 15, "1" * 16, "1k", "low\n", "50%\n"]
    got = bash_says(tmp_path, "values", [words], "C")
    for key, name in (("effort", "_as_effort_ok"), ("auto-compact", "_as_auto_compact_ok"), ("context-plan", "_as_context_plan_ok"), ("context-rescue", "_as_context_rescue_ok")):
        assert {w: [str(int(agent.takes(key, w)))] for w in words} == got[name], key
    assert got["defaults"] == {"plan": [agent.CONTEXT_PLAN], "rescue": [agent.CONTEXT_RESCUE], "efforts": [policy.EFFORT_LEVELS], "auto-compact": [policy.AUTO_COMPACT_VALUES]}
