"""A role's agent (agent_sandbox/core/agent.py, #504, Stage 4b), and what the engine has of it.

THE RULE is held to the one it replaced: agent_answers.json has what bash's _as_agent_resolve,
_as_account_resolve, the levels' resolvers and _as_dotfile_pick said for a role, by the line's
forms and a project's file, for the cases by hand and 720 generated ones, as recorded from the
last engine that resolved them itself, in the C locale.

THE BRIDGE: tests/helpers/contract-dump.sh sources the engine, which asks and plays the answer
(_as_role_agent), and gives the same; it is what of_role says by the steps' names
(dotfile/contract_steps.py), in three locales."""

import functools
import hashlib
import json
import os
import pathlib
import subprocess
import sys

import pytest

from agent_sandbox.core import agent, policy
from agent_sandbox.core import Refused
from agent_sandbox.core.agent import LINE, Level, Levels, Named, form, forms_for, of_role
from agent_sandbox.dotfile import contract_steps as steps
from agent_sandbox.dotfile.asked import Asked
from contract_generated import ACCOUNTS, AGENTS, cases
from test_contract import ENGINE, HOME, LOCALES, bash_says

ANSWERS = pathlib.Path(__file__).with_name("agent_answers.json")

# What the steps of a role's agent may name, one by one, as the engine lists it.
NAMES = """role command command_from command_bad account account_from account_bad accounts accounts_from effort effort_from
auto_compact auto_compact_from context_plan context_plan_from context_rescue context_rescue_from""".split()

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
    for s in steps.of_role(role, forms, policy.read(text)):
        assert s.when == "%" + role and s.what[0] == "=" and s.what[1:] in NAMES, s
        out[s.what[1:]] = s.value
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


@pytest.mark.parametrize("loc", LOCALES)
def test_the_engine_has_the_agent_that_python_says(tmp_path, loc):
    files, asked = every_case()
    asked = [x for x in asked if not x[2]]  # one of several roles is the package's alone (roles/opening.py)
    asked = [x for x in asked if x[0] in ("both", "none")] + [x for x in asked if x[0] not in ("both", "none")][::6]  # each a start of Python
    bash = bash_reads(tmp_path, files, asked, loc)
    for x in asked:
        assert python_says(files[x[0]], *x[1:]) == bash[case_name(*x)], "%s\n%s" % (case_name(*x), files[x[0]])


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


def test_the_roles_an_invocation_is_taken_to_ask_for():
    p = policy.read("[sandbox]\nrole = b\n[agent:a]\ncommand = x\n[agent:c-*]\ncommand = y\n[connect:a]\n[connect:c-1]\n")

    def roles(*words, p=p):
        return list(Asked.read(words).of(p))
    assert roles("whose=launch") == ["b"] and roles("role=z") == ["z"] and roles("role=") == [""]
    assert roles(p=policy.read("")) == ["default"] == roles(p=policy.read("[sandbox]\nrole =\n"))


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


# ---- the steps, and the engine that plays them -------------------------------------------------------

def test_the_steps_name_nothing_but_what_the_engine_lists(tmp_path):
    files, asked = every_case()
    seen = {s.what[1:] for f, role, _, words in asked for s in steps.of_role(role, [form(*x.split("=", 1)) for x in words], policy.read(files[f]))}
    assert seen == set(NAMES)
    assert sorted(bash_says(tmp_path, "values", [["x"]], "C")["names"]["agent"]) == sorted(NAMES)


ALONE = """source "$1"; engine="$1" invoked=asb profile_dir=/none
declare -A _ra=(); _agent_flag=(b=x) _account_flag=() _df_asked=(role=a agent=b=x)
n() { echo "${#_as_df_places[@]}"; }
_as_dotfile_ask "" "$2"; _as_dotfile_text "$2"; _as_dotfile_find ":$_dt"; _dp_place="$_as_df_cur"; echo "$? $(n)"
_as_role_agent b "$_dp_place"; echo "$? ${_ra[command]-} ${_ra[command_from]-} $(n)"
_as_role_agent b "$_dp_place"; echo "$? ${_ra[command]-} $(n)"
_as_role_agent b; echo "$? ${_ra[command]-} ${_ra[effort]-} $(n)"
_as_level_none effort huge "$_dp_place" && echo "none: $_ln_takes"
_as_level_none effort high "$_dp_place" || echo "one"
_as_level_none effort huge || echo "no file"
_as_df_steps=(%b "$3" V %b =role b) _as_df_texts=(:) _as_df_places=("0 6")
_as_role_agent b; echo "$? ${_ra[command]-}"
AGENT_SANDBOX_TEST_PYTHON=false _as_df_texts=() _as_df_places=() _as_df_steps=()
_as_agent_resolve b 2>/dev/null; echo "launch $?"
_do_status=1; _as_agent_resolve b 2>/dev/null; echo "--status $? ${_agent_cmd[*]-}\""""


def test_the_engine_alone(tmp_path):
    # a role that was not foreseen costs one start, and is kept; its agent by the file, and by none; a name that
    # is nothing of an agent's; and no answer, which refuses a launch
    f = tmp_path / "f"
    f.write_text("[sandbox]\nrole = a\n[agent]\ncommand = c\neffort = huge\n")
    p = subprocess.run(["bash", "-c", ALONE, "_", ENGINE, str(f), "=profile_bin"], capture_output=True, text=True,
                       env={"PATH": os.environ["PATH"], "HOME": HOME, "AGENT_SANDBOX_TEST_PYTHON": sys.executable + " -I -S"})
    assert p.stdout.split("\n") == ["0 2", "0 x line 3", "0 x 3", "0 x  4", "none: low medium high xhigh max", "one", "no file", "1 ", "launch 2", "--status 0 ", ""]
    assert p.stderr.startswith("agent-sandbox: ") and p.stderr.endswith("internal: asb's Python named '=profile_bin', which is nothing of a role's agent\n")
