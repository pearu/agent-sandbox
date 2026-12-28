"""What a line of asb says (agent_sandbox/core/line.py, #504, Stage 5a): its verb, the role it acts on, its command, or why it is refused.

In three ways. BY CLAUSE, by hand: L the grammar, X what cannot stand on one line, R the role; TAKES and READS are the spec's tables, written here a second time, so that a
row that is wrong in the reader is not what it is held to. BY LINES MADE OF EVERY FLAG AND VERB THE READER HAS: what holds of each whatever a table says, so that a flag
added later is under it with no test of its own: a line that names a role acts on that role or is refused, help is the usage and nothing else, no word is passed over in
silence. BESIDE MAIN'S RECORD: line_answers.json, what the bash engine said of 4,700 lines, where the reader says the same or a clause of RULED says why not; it is a proof
that nothing else changed, and not what a line should mean."""

import itertools
import json
import os

import pytest

from agent_sandbox.core import Refused, line
from agent_sandbox.core.line import FLAGS, USAGE, VERBS, Host
from conftest import ROOT

PROFILES = ("claude", "sshd")
FILES = ("KEY", "/home/user/.ssh/key", ".")  # that can be read


def host(invoked="asb", **environ):
    return Host(invoked, environ, lambda w: os.path.basename(w.rstrip("/")) in PROFILES, lambda f: f in FILES, lambda: "github roles")


def read(words, **environ):
    return line.read(words.split() if isinstance(words, str) else words, host(**environ))


def refused(words, **environ):
    """Why it is refused; every refusal of a line is one message, status 2."""
    with pytest.raises(Refused) as e:
        read(words, **environ)
    assert e.value.status == 2 and len(e.value.messages) == 1
    return e.value.messages[0]


def said(words, h):
    """The line, or the words of its refusal."""
    try:
        return line.read(words, h)
    except Refused as e:
        return e.messages[0]


# ---- the spec's tables, by hand ----

# a flag that takes a value: one, another, what is asked for where it is missing, and whether each counts
TAKES = {
    "--profile": ("claude", "sshd", "a name", False),
    "--allow": ("a.example", ".b.example", "a host (hostname, or .domain for a domain and its subdomains)", True),
    "--host-port": ("5432", "none", "a port (1024-65535), or none", True),
    "--agent-port": ("8000", "255.0.0.1:8001", "a port (1024-65535, or ADDR:PORT), or none", True),
    "--ssh": ("hosta", "u@hostb", "a host (hostname, user@host, or ~/.ssh/config alias)", True),
    "--ssh-key": (*FILES[:2], "a path", False),
    "--ssh-timeout": ("30m", "3600", "a lifetime (seconds, or e.g. 30m)", False),
    "--connect": ("skills=own", "~/a/=read-only", "a spec, e.g. --connect 'instructions=read-only native'", True),
    "--overlay": ("off", "auto", "a value (auto or off)", False),
    "--role": ("a", "b.c-1", "a name", False),
    "--agent": ("claude", "a*=claude", "an agent: --agent AGENT, or --agent ROLE=AGENT", True),
    "--account": ("work", "a=-", "an account: --account NAME, or --account ROLE=NAME (NAME '-': the base)", True),
    "--preset": ("isolated", "shared", "a name (isolated, inherit or shared)", False),
}
BARE = ("--ssh-unrestricted", "--verbose", "--all", "--yes", "--resume")
# a verb: a line of it, and how many words of a command it reads: none, the agent's name, or all
NO_SANDBOX = "--preset none runs the agent, or --exec's command, with no sandbox; it is not combined with "
LISTS_NONE = "names an agent, and what --list and --list-all read is a word to look for, in the roles of every agent"
READS = {
    "--exec": ("--profile claude --exec true", "all"), "--serve": ("--role a --serve claude", "all"),
    "--status": ("--status claude", "agent"), "--shutdown": ("--shutdown claude", "agent"), "--delete": ("--delete claude", "agent"), "--reset": ("--reset skills claude", "agent"),
    "--summarize": ("--summarize claude", "agent"), "--check": ("--check claude", "agent"),
    "--trust": ("--trust", "none"), "--version": ("--version", "none"), "--login": ("--login", "none"), "--roles": ("--roles a b", "own"), "--list": ("--list word", "none"), "--list-all": ("--list-all word", "none"),
    "--init": ("--init roles implementer=2", "none"), "--apply": ("--apply [allow] a.example", "own"), "--setup-remote": ("--setup-remote hosta", "none"), "--install": ("--install claude", "none"),
    "--set-default-agent": ("--set-default-agent claude", "none"),
}
ALONE = ("--login", "--install", "--set-default-agent")  # nothing, or little, stands beside these


def test_the_reader_has_the_flags_and_the_verbs_of_the_spec():
    assert set(FLAGS) == {*TAKES, *BARE, "--reset"}
    assert set(VERBS) == {"", *READS}


# ---- L, the grammar ----

@pytest.mark.parametrize("flag", TAKES)
def test_l3_l4_a_flag_with_a_value_in_each_form(flag):
    a, b, needs, each = TAKES[flag]
    for words in ([flag, a], [flag + "=" + a]):
        x = read([*words, *([] if flag == "--agent" else ["claude", "-p"])])
        assert x.values == {flag: (a,)} and x.last(flag) == a and x.verb == "" and x.own == len(words)
    twice = read([flag, a, flag + "=" + b])
    assert twice.each(flag) == ((a, b) if each else (b,)) and twice.last(flag) == b
    for words in ([flag], [flag, ""], [flag + "="], [flag, "-x"], [flag, "--verbose"], [flag, "--role", "b"], [flag, a, flag + "="]):
        assert refused(words) == "%s needs %s" % (flag, needs)


def test_l3_a_value_may_begin_with_a_dash_after_the_equals_sign_and_the_base_account_is_a_dash():
    assert read("--connect=-x claude").last("--connect") == "-x"
    assert read("--account - claude").last("--account") == read("--account=- claude").last("--account") == "-"
    assert refused("--account -x claude").startswith("--account needs an account")
    assert refused("--ssh-key=-k claude") == "--ssh-key: cannot read '-k'"  # a file of that name, which is not there


@pytest.mark.parametrize("flag", BARE)
def test_l4_a_flag_with_no_value(flag):
    beside = ["--trust"] if flag in ("--all", "--yes") else ["claude"]
    assert read([flag, *beside]).values == read([flag, flag, *beside]).values == {flag: ()}
    assert "'%s=x' is not an option of agent-sandbox" % flag in refused([flag + "=x", *beside])
    assert "'%s=' is not an option of agent-sandbox" % flag in refused([flag + "=", *beside])


def test_l1_the_first_word_that_is_none_of_asbs_is_the_command_and_the_rest_is_its_own():
    rest = ["claude", "--role", "b", "--help", "", "--", "a b", "\udcff\n", "--delete"]
    x = read(["--role", "a", *rest])
    assert x.command == tuple(rest) and x.verb == "" and x.role == ("a", "--role") and x.own == 2
    assert read("/path/to/claude --version").command == ("/path/to/claude", "--version")
    assert read([]).command == () and read([]).verb == ""


def test_l2_after_exec_nothing_is_asbs():
    for rest in (["--help"], ["-h", "x"], ["--delete"], ["--", "x"], ["--role", "b"], ["--exec", "x"]):
        x = read(["--role", "a", "--profile", "claude", "--exec", *rest])
        assert (x.verb, x.command, x.role) == ("--exec", tuple(rest), ("a", "--role"))


@pytest.mark.parametrize("word", ["--nosuch", "-x", "-", "--", "--roles=a", "--status=x", "--exe", "--Role", "-p"])
def test_l6_a_word_with_a_dash_that_is_none_of_asbs_is_refused(word):
    for words in ([word], [word, "claude"], ["--role", "a", word], ["--status", word], ["--trust", word], ["--roles", "a", word]):
        assert refused(words) == ("'%s' is not an option of agent-sandbox. Its options come before the command, and the agent's after it: "
                                  "asb [ENGINE FLAGS] CMD [AGENT ARGS], e.g. asb --role reviewer claude -r" % word)


def test_l6_the_first_broken_word_is_the_one_that_is_said_and_before_what_two_whole_ones_cannot_be():
    assert refused("--role --nosuch --delete --status").startswith("--role needs")
    assert refused("--nosuch --role --delete").startswith("'--nosuch' is not an option")
    assert refused("--delete --status --nosuch").startswith("'--nosuch' is not an option")


@pytest.mark.parametrize("h", ["-h", "--help", "--engine-help"])
def test_l5_help_is_the_usage_and_nothing_else_wherever_a_word_of_asbs_is_due(h):
    for before in ("", "--role a", "--role", "--profile claude", "--delete", "--role a --delete", "--reset", "--reset skills", "--trust", "--shutdown", "--roles", "--roles a", "--list", "--list x", "--init", "--init roles",
                   "--init roles --env", "--init roles a=2", "--apply", "--setup-remote", "--setup-remote hosta", "--setup-remote hosta --port", "--install", "--install claude", "--install claude --from", "--set-default-agent",
                   "--login", "--account", "--serve", "--version", "--delete --status", "--agent"):
        for after in ("", "--nosuch", "claude", "--delete", "--role"):
            x = read([*before.split(), h, *after.split()])
            assert x.verb == USAGE and not x.command and not x.values and not x.words, (before, h, after)
    assert refused(["--nosuch", h]).startswith("'--nosuch'") and refused(["--role=", h]) == "--role needs a name"  # what is broken before it is said
    assert read(["claude", h]).command == ("claude", h)
    assert read(["--apply", "[allow]", h]).words == ("[allow]", h)  # a line of the file, whatever it is


# ---- the verbs' own words ----

@pytest.mark.parametrize("words, own, left", [
    ("--roles", (), ()), ("--roles a b --verbose", ("a", "b"), ()), ("--list", (), ()), ("--list x", ("x",), ()), ("--list --verbose", (), ()), ("--list a --list-all b", ("b",), ()), ("--list-all a --list", (), ()),
    ("--apply [allow] a.example --all -x", ("[allow]", "a.example", "--all", "-x"), ()), ("--apply [x] --env=a --env=b --no-env", ("[x]", "--env=a", "--env=b", "--no-env"), ()),
    ("--setup-remote u@hosta:22", ("u@hosta:22",), ()), ("--setup-remote hosta --port 0.0.0.0:2222", ("hosta", "--port", "0.0.0.0:2222"), ()), ("--setup-remote hosta --status", ("hosta", "--status"), ()),
    ("--verbose --setup-remote hosta --shutdown", ("hosta", "--shutdown"), ()),
    ("--install claude@2.1.3", ("claude@2.1.3",), ()), ("--install claude --from f", ("claude", "--from", "f"), ()), ("--install claude --from f --sha256 0a", ("claude", "--from", "f", "--sha256", "0a"), ()),
    ("--set-default-agent", (), ()), ("--set-default-agent claude", ("claude",), ()),
    ("--init roles", ("roles",), ()), ("--init roles a=2 --env e b=1 --env-dir=d --conda-base host --enable-gpu --verbose", ("roles", "a=2", "--env=e", "b=1", "--env-dir=d", "--conda-base=host", "--enable-gpu"), ()),
    ("--init roles --shared-env=/p/q=r a=b=c", ("roles", "--shared-env=/p/q=r", "a=b=c"), ()),
    ("--reset=skills claude", (), ("claude",)), ("--status claude", (), ("claude",)), ("--status", (), ()),
])
def test_the_own_words_of_a_verb(words, own, left):
    x = read(words)
    assert x.words == own and x.command == left


@pytest.mark.parametrize("words, why", [
    ("--roles a claude", "'claude' names an agent, not a role: --agent claude, or [agent:<glob>] command"), ("--roles /bin/claude", "'/bin/claude' names an agent"),
    ("--apply", "--apply needs a section and a line"), ("--apply [allow]", "--apply needs a section and a line"), ("--apply -x y", "--apply needs a section and a line"),
    *(("--setup-remote" + w, "--setup-remote takes a [remote:ALIAS] section") for w in ("", " -x", " hosta x", " hosta --port", " hosta --port -x", " hosta --delete", " hosta --status x", " hosta --verbose", " hosta --port=2222")),
    *(("--install" + w, "--install takes an agent, optionally @VERSION") for w in ("", " -x", " claude x", " claude --from", " claude --from=f", " claude --from f x", " claude --from f --sha256", " claude --sha256 0 --from f")),
    ("--install claude --sha256 0", "--install: --sha256 checks a local file, so it needs --from FILE: asb --install AGENT[@VERSION] --from FILE --sha256 SUM"),
    *(("--set-default-agent" + w, "--set-default-agent takes an agent, or nothing to print the one set") for w in (" -x", " claude x", " claude --verbose")),
    ("--init", "--init needs a model: --init MODEL [ROLE=N ...] [--env NAME | --shared-env NAME] (shipped: github roles)"), ("--init -x", "--init needs a model"),
    *(("--init roles " + w, "--init: %s needs " % w.partition("=")[0].split()[0]) for f in ("--env", "--shared-env", "--env-dir", "--conda-base") for w in (f, f + "=", f + " -x")),
    ("--init roles --no-env=x", "'--no-env=x' is not an option of agent-sandbox"), ("--init roles =2", "'=2' is nothing that --init reads"), ("--init roles Impl=2", "'Impl=2' is nothing that --init reads"),
    ("--init roles --env e --shared-env f", "--init: one environment"), ("--init roles --env e --env f", "--init: one environment"),
    *(("--init roles --no-env " + w, "--init: --no-env asks for no environment") for w in ("--env e", "--shared-env e", "--conda-base host")),
])
def test_the_own_words_of_a_verb_that_are_not_of_its_form(words, why):
    assert refused(words).startswith(why)


def test_an_empty_word_where_a_verb_has_one_due_is_refused():
    for words in (["--install", ""], ["--set-default-agent", ""], ["--setup-remote", ""], ["--setup-remote", "a", "--port", ""], ["--init", ""], ["--init", "roles", "--env", ""], ["--apply", "", "x"], ["--reset", ""], ["--roles", ""], ["--install", "claude", "--from", ""]):
        refused(words)


# ---- X, what cannot stand on one line ----

def test_x1_two_verbs_are_refused_naming_both_and_so_is_one_twice():
    for a, b in itertools.permutations(READS, 2):
        if {a, b} in ({"--roles", "--serve"}, {"--list", "--list-all"}) or a in ("--exec", "--apply", "--setup-remote", "--install", "--set-default-agent") or b in ("--install", "--set-default-agent") or "--serve" in (a, b):
            continue
        assert refused(READS[a][0].replace(" claude", "") + " " + READS[b][0]) == "%s and %s are two verbs, and a line does one: run them on their own" % (a, b)
    assert refused("--role a --serve --delete") == "--serve and --delete are two verbs, and a line does one: run them on their own"
    assert refused("--delete --version") == "--delete and --version are two verbs, and a line does one: run them on their own"
    assert refused("--role a --delete --delete") == "--delete is given once"
    assert refused("--reset a --reset=b") == "--reset is given once"
    assert refused("--roles a --verbose --roles b") == "--roles is given once, with every role after it"
    assert read("--roles a b --serve").words == read("--serve --roles a b").words == ("a", "b") and read("--list a --list").words == ()
    x = read("--roles a --serve")
    assert (x.verb, x.verbs, x.words) == ("--roles", ("--roles", "--serve"), ("a",)) and read("--serve --roles a").verb == "--roles"


def test_x2_a_login_an_install_and_the_default_agent_are_the_whole_line():
    assert read("--agent claude --account x --login").verb == read("--login --account=x").verb == "--login"
    for words in ("--login --verbose", "--role a --login", "--account x --account y --login", "--agent claude --login --agent claude", "--login --resume"):
        assert refused(words).startswith("--login takes --agent AGENT and --account NAME, each at most once, and nothing else on the line")
    assert refused("--verbose --install claude").startswith("--install takes nothing else on the line")
    assert refused("--role a --set-default-agent").startswith("--set-default-agent takes nothing else on the line")


@pytest.mark.parametrize("verb", READS)
def test_x3_what_a_verb_does_not_read_is_refused(verb):
    words, reads = READS[verb]
    if reads == "agent":
        assert refused(words + " x --help").startswith("'x' is nothing that %s reads: asb " % verb)
        assert read(words).command == ("claude",) and read(words.replace(" claude", "")).command == ()
    elif verb in ("--trust", "--version", "--login", "--list", "--list-all", "--init"):
        assert refused(words + " x").startswith("'x' is nothing that %s reads: asb " % verb)
    elif verb == "--roles":
        assert refused(words + " --verbose x").startswith("'x' is nothing that --roles reads: asb ")
    if verb in ("--list", "--list-all"):
        assert refused(verb + " claude") == refused(verb + " x claude").replace("is nothing that %s reads: asb %s [WORD]" % (verb, verb), LISTS_NONE)


def test_x4_the_flags_that_go_with_some_verbs_alone():
    role = {"", "--roles", "--login", "--status", "--shutdown", "--delete", "--reset", "--summarize", "--check", "--serve"}
    goes = {"--all": {"--trust", "--check", "--apply"}, "--yes": {"--trust", "--apply"}, "--resume": {"", "--roles"}, "--agent": role, "--account": role | {"--exec"}}
    for flag, (verb, words) in itertools.product(goes, {"": "", **{v: w for v, (w, _) in READS.items()}}.items()):
        given = [flag, *(["claude"] if flag in TAKES else [])] if flag != "--account" else [flag, "x"]
        x = said([*given, *words.replace(" claude", "" if flag == "--agent" and verb not in ("--install",) and "--profile" not in words else " claude").split()], host())
        if verb in goes[flag]:
            assert not isinstance(x, str) and x.verb == verb and x.has(flag), (flag, verb, x)
        else:
            assert isinstance(x, str) and (flag + " " in x and ("goes with" in x or "not combined with " + verb in x) or verb in ALONE and "nothing else on the line" in x), (flag, verb, x)
    assert refused("--roles a --serve --resume") == "--resume resumes the agent's last session at a launch; it is not combined with --serve"


@pytest.mark.parametrize("flags", [["--yes"], ["--all"], ["--yes", "--all"], ["--all", "--yes"]])
def test_x4_the_two_flags_of_apply_stand_before_its_words_on_either_side_of_it(flags):
    for n in range(len(flags) + 1):
        x = read([*flags[:n], "--apply", *flags[n:], "[allow]", "a.example", "--yes", "--all"])
        assert x.verb == "--apply" and x.words == ("[allow]", "a.example", "--yes", "--all") and [x.has(f) for f in ("--yes", "--all")] == [f in flags for f in ("--yes", "--all")] and x.own == len(flags) + 5
    assert refused(" ".join(["--apply", *flags])) == refused("--apply") == refused("--apply --verbose [allow] a")


def test_x4_no_sandbox_goes_with_a_launch_exec_and_the_panes_of_roles_alone():
    for verb, (words, _) in READS.items():
        for none in (["--preset", "none"], ["--preset=none"], ["--preset", "isolated", "--preset", "none"]):
            x = said([*none, *words.split()], host())
            if verb in ("--exec", "--roles"):
                assert x.verb == verb and x.last("--preset") == "none"
            elif verb in ALONE:
                assert "nothing else on the line" in x
            else:
                assert x == NO_SANDBOX + verb
        if verb not in ALONE:
            for other in (["--preset", "none", "--preset", "isolated"], ["--preset", "native"]):  # the last counts
                assert said([*other, *words.split()], host()).verb == verb
    assert refused("--roles a --serve --preset none") == NO_SANDBOX + "--serve"
    assert read("--preset none claude agents").verb == read("--resume --preset none claude").verb == read("--preset none").verb == ""


def test_x5_x7_the_agent_is_one_and_is_named_once():
    assert refused("--agent claude claude -p x").startswith("the agent is named once: --agent claude or the command 'claude', not both")
    assert refused(["--agent", "claude x"]).startswith("--agent 'claude x': AGENT is one word")
    assert refused("--account =x claude").startswith("--account '=x': '' is not a role or a glob of roles")
    assert refused("--account ../x claude").startswith("--account '../x': '../x' is not an account name")
    assert [(f.flag, f.glob, f.value) for f in read("--agent a=claude --account x").forms] == [("--agent", "a", "claude"), ("--account", "", "x")]
    assert refused([""]) == refused(["", "claude"]) == "the command is empty, as an unset variable leaves it: asb [ENGINE FLAGS] CMD [AGENT ARGS]"
    assert refused(["--status", ""]).startswith("the command is empty") and refused(["--profile", "claude", "--exec", "", "x"]).startswith("the command is empty")
    assert refused("--profile claude --exec") == "--exec needs a command, e.g. --exec bash -l"


def test_x6_the_roles_of_a_session_and_the_role_that_is_served():
    assert refused("--roles a a") == "--roles: role 'a' is listed twice; a role runs in one pane"
    assert refused("--roles ../a").startswith("--roles: '../a' is not a role name")
    assert refused("--roles a --role b").startswith("--roles opens a pane per role, each with its own --role")
    assert refused("--roles a --profile claude").startswith("--roles takes no --profile")
    assert refused("--serve claude") == "--serve needs the role it serves: asb --role NAME --serve CMD (its [serve:NAME] section says what to wait on and what to say)"
    assert read("--serve claude", AGENT_SANDBOX_ROLE="b").role == ("b", "AGENT_SANDBOX_ROLE")


@pytest.mark.parametrize("words, why", [
    ("--ssh-unrestricted --ssh hosta", "--ssh-unrestricted and --ssh HOST are mutually exclusive"), ("--ssh-timeout 30x", "--ssh-timeout: bad lifetime '30x' (seconds, or e.g. 30m, 2h)"), ("--ssh-timeout=-1", "--ssh-timeout: bad lifetime '-1'"),
    ("--ssh-key /nosuch", "--ssh-key: cannot read '/nosuch'"), ("--allow a.example --allow a_b", "--allow: bad host 'a_b' (expected a hostname, or .domain)"), ("--allow a.example:443", "--allow: bad host"), ("--allow *.a.example", "--allow: bad host"),
    ("--host-port 80", "--host-port: port 80 refused (below 1024: pasta cannot bind system ports unprivileged)"), ("--host-port 65536", "--host-port: bad port '65536' (expected a port 1024-65535, or none)"), ("--host-port \u0661\u0662\u0663\u0664", "--host-port: bad port"),
    ("--host-port 0.0.0.0:8000", "--host-port: bad port"), ("--agent-port 10.0.0.1:80", "--agent-port 10.0.0.1:80: port 80 refused"), ("--agent-port 10.0.0.1:99999", "--agent-port 10.0.0.1:99999: bad port '99999' (expected a port 1024-65535, or none)"),
    ("--agent-port 80", "--agent-port: port 80 refused (below 1024: pasta cannot bind system ports unprivileged)"), ("--agent-port 99999", "--agent-port: bad port '99999' (expected a port 1024-65535, or none)"),
    *(("--agent-port " + v, "--agent-port: bad port '%s' (expected PORT, or ADDR:PORT" % v) for v in ("h:8000", "::1:8000", "256.0.0.1:8000", "10.0.0.0/8:8000", ":8000", "8000:", "0.0.0.0:none", "x")),
])
def test_x9_the_forms_of_the_values(words, why):
    assert refused(words + " claude").startswith(why)


def test_x9_the_environment_that_is_read_with_the_line():
    for words in ("claude", "--version", "--install claude", "--list"):
        assert refused(words, AGENT_SANDBOX_VERBOSE="x") == "AGENT_SANDBOX_VERBOSE='x' is not recognised (use 'on' or 'off')"
        assert refused(words, AGENT_SANDBOX_PROFILE_DIR="prof").startswith("AGENT_SANDBOX_PROFILE_DIR='prof' is not an absolute path")
        for ok in ("", "on", "off", "0", "1"):
            read(words, AGENT_SANDBOX_VERBOSE=ok, AGENT_SANDBOX_PROFILE_DIR="/p")
    assert read("--help", AGENT_SANDBOX_VERBOSE="x").verb == USAGE


def test_n_the_name_asb_was_called_by_is_in_what_is_said_to_type_and_changes_nothing_else():
    for words in (["--nosuch"], ["--trust", "x"], ["--install"], ["--all"], ["--login", "--verbose"], [""], ["--serve"], ["--agent", "claude", "claude"]):
        assert said(words, host("sbx")) == said(words, host()).replace("asb ", "sbx ") and "sbx " in said(words, host("sbx"))
    assert line.read(["--role", "a", "claude"], host("sbx")) == read("--role a claude")


# ---- what holds of every line, whatever a table says ----

VALUES = {f: v[0] for f, v in TAKES.items()} | {"--reset": "skills"}
USE = {"": "claude -p x", **{v: w for v, (w, _) in READS.items()}}  # a verb that a later change adds is used as it is


def given(flag):
    return [flag, VALUES.get(flag, "x")] if FLAGS[flag].value else [flag]


def lines():
    """Every verb the reader has, bare and with an agent, with every flag and with a second one, before it and after it; each verb with each other. As [words]."""
    verbs = [USE.get(v, v).split() for v in VERBS] + [[w for w in USE.get(v, v).split() if w not in ("claude", "-p", "x")] for v in VERBS] + [[v] for v in VERBS if v]
    flags = [given(f) for f in FLAGS]
    for v in verbs:
        n = len(v) - (v[-1:] == ["claude"]) if v[:1] != ["claude"] else 0
        yield v
        for f in flags:
            yield f + v
            yield v[:n] + f + v[n:]
            yield v + f
            for g in (["--verbose"], ["--resume"], ["--agent=claude"]):
                yield f + v[:n] + g + v[n:]
        for w in verbs:
            yield v + w


LINES = [list(w) for w in dict.fromkeys(map(tuple, lines()))]


def outcomes(words, **environ):
    return said(words, host(**environ))


def test_no_line_that_names_a_role_acts_on_another():
    done = 0
    for words in LINES:
        words = [w for i, w in enumerate(words) if w != "--role" and words[max(i - 1, 0)] != "--role"]
        for role, environ in ((["--role", "R"], {}), (["--role=R"], {}), (["--role=R"], {"AGENT_SANDBOX_ROLE": "other"}), ([], {"AGENT_SANDBOX_ROLE": "R"}), (["--role", "other", "--role", "R"], {})):
            for extra in ([], ["--help"], ["-h"], ["zz"], ["--role="], ["--role", ""]):
                for x in (outcomes(role + words + extra, **environ), outcomes(role + extra + words, **environ)):
                    if isinstance(x, str) or x.verb == USAGE:
                        continue
                    done += 1
                    if x.verb == "--roles":  # each pane is of a role it names, or that the file does; the line itself is of none
                        assert x.role == ("", "")
                        continue
                    assert x.role[0] == "R", (role, words, extra, environ, x)
                    assert x.role[1] == ("--role" if role else "AGENT_SANDBOX_ROLE")
    assert done > 1000


def test_a_role_counts_wherever_it_stands_among_asbs_own_words_and_nowhere_else():
    n = 0
    for words in LINES:
        if any(w.startswith("--role") for w in words):
            continue
        for i, role in itertools.product(range(len(words) + 1), (["--role", "R"], ["--role=R"])):
            whole = words[:i] + role + words[i:]
            x = outcomes(whole, AGENT_SANDBOX_ROLE="other")
            if isinstance(x, str) or x.verb == USAGE:
                continue
            n += 1
            if i < x.own and "--apply" not in whole[:i]:
                assert x.role == ("R", "--role"), (whole, x)
            else:  # the command's, or a line of the file's
                assert role[0] in x.command + x.words and x.role[0] in ("other", ""), (whole, x)
    assert n > 3000


# a role as a line may spell it, by the flag and the environment, and the one that it is of; None: refused where the flag is read, or, for a flag with nothing beside it, of the word that comes next
SPELT = {
    "none": ([], "", ""), "R": (["--role", "R"], "", "R"), "=R": (["--role=R"], "", "R"), "=": (["--role="], "", None), "''": (["--role", ""], "", None), "missing": (["--role"], "", None),
    "a, R": (["--role", "a", "--role", "R"], "", "R"), "a, =R": (["--role", "a", "--role=R"], "", "R"), "R, =": (["--role", "R", "--role="], "", None), "env R": ([], "R", "R"), "env ''": ([], "", ""),
    "env a, R": (["--role", "R"], "a", "R"), "env a, =": (["--role="], "a", None),
}
VERBS_OF_A_ROLE = [[], ["--status"], ["--shutdown"], ["--delete"], ["--reset", "skills"], ["--reset=skills"], ["--reset"], ["--check"], ["--summarize"], ["--serve"], ["--resume"], ["--profile", "claude", "--exec"]]


@pytest.mark.parametrize("spelt", SPELT)
def test_the_role_of_a_line_by_its_spelling_and_its_place(spelt):
    """Each verb of a role, by how the role is spelt; before the verb, after it, and last; with each way to name the agent, and with what may follow, help before the role and after it."""
    role, environment, want = SPELT[spelt]
    done = 0
    for verb, agent, after, place in itertools.product(VERBS_OF_A_ROLE, ([], ["claude"], ["--agent", "claude"], ["--profile", "claude"]), ([], ["-h"], ["--help"], ["--version"], ["x"], ["agents"], ["stop", "x"]), range(3)):
        words = [role + verb + agent + after, verb + role + agent + after, verb + agent + after + role][place]
        x = outcomes(words, AGENT_SANDBOX_ROLE=environment)
        if isinstance(x, str):
            continue
        if x.verb == USAGE:
            assert not x.command and not x.values
            continue
        done += 1
        flag = bool(role) and any(w.startswith("--role") for w in words[:x.own])  # past the command it is the agent's, and the line is of the environment's, or of none
        meant = words[words.index("--role") + 1] if flag and spelt == "missing" else want if flag or not role else environment
        assert meant is not None and x.role[0] == meant, (words, x)
    assert done > 40


def test_a_line_with_no_role_says_that_it_names_none_and_an_empty_one_is_refused():
    for words in LINES:
        if any(w.startswith("--role") for w in words):
            continue
        for environ in ({}, {"AGENT_SANDBOX_ROLE": ""}):
            x = outcomes(words, **environ)
            assert isinstance(x, str) or x.role == ("", "")
        for empty in (["--role="], ["--role", ""]):
            assert outcomes(empty + words) == "--role needs a name"


def test_a_line_with_a_verb_is_that_verbs_whatever_stands_beside_it():
    """One that has a verb is that verb's, whatever flags stand beside it; and where there is to be no sandbox, no verb is on it but --exec, or --roles, whose panes are launches."""
    verbs = done = 0
    for words in LINES:
        x = outcomes(words)
        if not isinstance(x, str):
            assert x.verb == USAGE or (x.verb != "") == any(w.partition("=")[0] in VERBS for w in words[:x.own]), (words, x)
            verbs += x.verb not in ("", USAGE)
        for i, none in itertools.product(range(len(words) + 1), (["--preset", "none"], ["--preset=none"])):
            whole = words[:i] + none + words[i:]
            x = outcomes(whole)
            if isinstance(x, str) or x.last("--preset") != "none":  # refused, the usage, or past asb's own words
                continue
            done += 1
            assert x.verbs in ((), ("--exec",), ("--roles",)), (whole, x)
    assert verbs > 300 and done > 300


def test_help_among_asbs_own_words_is_the_usage_and_nothing_else():
    n = 0
    for words in LINES:
        x = outcomes(words)
        if isinstance(x, str):
            continue
        end = {"--exec": x.own - 1, "--apply": x.own - len(x.words)}.get(x.verb, x.own)  # past these every word is another's
        for i, h in itertools.product(range(end + 1), ("-h", "--help", "--engine-help")):
            y = outcomes(words[:i] + [h] + words[i:])
            assert not isinstance(y, str) and y.verb == USAGE and y.command == y.words == () and not y.values, (words, i, y)
            n += 1
    assert n > 3000


def test_a_line_with_two_verbs_is_refused():
    for a, b in itertools.product(VERBS, repeat=2):
        if not a or not b or {a, b} in ({"--roles", "--serve"}, {"--list", "--list-all"}, {"--list"}, {"--list-all"}) or a in ("--exec", "--apply"):  # past these every word is another's
            continue
        first = [w for w in USE.get(a, a).split() if w != "claude" or a in ("--install", "--set-default-agent")]  # with no command, past which every word is the agent's
        for words in (first + USE.get(b, b).split(), [a, b], ["--role", "a", *first, "--verbose", *USE.get(b, b).split()]):
            assert isinstance(outcomes(words), str), words


def test_no_word_is_passed_over_in_silence():
    """Each word is counted: asb's own are read, and the rest is the command, which the verb reads or the line is refused."""
    for words in LINES:
        x = outcomes(words)
        if not isinstance(x, str) and x.verb != USAGE:
            assert words[x.own:] == list(x.command)
        y = outcomes(words + ["zz"])
        if isinstance(y, str) or y.verb == USAGE:
            continue
        assert "zz" in y.words + y.each("--reset") or y.command[-1:] == ("zz",) and (y.verb in ("", "--exec", "--serve") or y.command == ("zz",)), (words, y)


def test_every_flag_among_asbs_own_words_is_in_what_the_line_says():
    """None is lost on the way, whichever verb stands beside it; and no option is left to a verb as its command."""
    n = 0
    for words in LINES:
        x = outcomes(words)
        if isinstance(x, str) or x.verb == USAGE:
            continue
        assert x.verb == "--exec" or not x.command or not x.command[0].startswith("-"), (words, x)
        own = words[: x.own - len(x.words) if x.verb == "--apply" else x.own]  # past --apply every word is the file's
        typed = {}
        for i, w in enumerate(own):  # a value of its own begins with no dash, so what has a flag's name is the flag
            name, sep, value = w.partition("=")
            if name in FLAGS:
                typed.setdefault(name, []).extend([value if sep else own[i + 1]] if FLAGS[name].value else [])
        assert {f: v[-1:] for f, v in typed.items()} == {f: list(v[-1:]) for f, v in x.values.items()}, (words, x)
        n += len(typed)
    assert n > 1000


def test_the_two_forms_of_a_value_mean_the_same():
    for words in LINES:
        for i, w in enumerate(words):
            if w in FLAGS and FLAGS[w].value and i + 1 < len(words) and not words[i + 1].startswith("-"):
                x, y = outcomes(words), outcomes(words[:i] + [w + "=" + words[i + 1]] + words[i + 2:])
                if isinstance(x, str):
                    assert isinstance(y, str), words
                elif i < x.own - (len(x.words) if x.verb == "--apply" else 0):  # whose lines are the file's, as typed
                    assert (x.verbs, x.words, x.values, x.command) == (y.verbs, y.words, y.values, y.command), words


def test_the_commands_words_are_untouched():
    rest = ("--role", "b", "-h", "", "--delete", "a b", "\udcfe", "x\ny", "--", "=")
    for words in LINES:
        x = outcomes(words)
        if isinstance(x, str) or x.verb not in ("", "--exec", "--serve") or x.has("--agent") or not x.command:
            continue
        assert outcomes([*words, *rest]).command == x.command + rest


# ---- main's record ----

# what is typed for a verb, by hand, as a refusal shows it
FORMS = {
    "": "[ENGINE FLAGS] CMD [AGENT ARGS]", "--exec": "--profile NAME --exec CMD [ARGS]", "--serve": "--role NAME --serve CMD [AGENT ARGS]", "--status": "--status [AGENT]", "--shutdown": "--shutdown [AGENT]",
    "--delete": "--delete [AGENT]", "--reset": "--reset CHANNEL|PATH [AGENT]", "--summarize": "--summarize [AGENT]", "--check": "--check [AGENT]", "--trust": "--trust [--yes] [--all]", "--version": "--version",
    "--login": "[--agent AGENT] --account NAME --login", "--list": "--list [WORD]", "--list-all": "--list-all [WORD]", "--roles": "--roles ROLE... [ENGINE FLAGS], each role's agent by --agent AGENT or [agent:<glob>] command",
    "--init": "--init MODEL [ROLE=N ...] [--env NAME | --shared-env NAME | --no-env] [--env-dir DIR] [--conda-base host|sandbox]", "--install": "--install AGENT[@VERSION] [--from FILE [--sha256 SUM]]",
    "--set-default-agent": "--set-default-agent [AGENT]",
}
GOES = {"--agent": "--agent names a role's agent for a launch, a role verb or --check", "--account": "--account names a role's account for a launch, a role verb or --check", "--resume": "--resume resumes the agent's last session at a launch"}
# the refusals that main has not, or not in these words
NEW = {
    "--preset needs a name (isolated, inherit or shared)", "--init needs a model: --init MODEL [ROLE=N ...] [--env NAME | --shared-env NAME] (shipped: github roles)",
    "the agent is named once: --agent claude or the command '', not both. Its arguments go after the command, asb [ENGINE FLAGS] CMD [AGENT ARGS], or in .agent-sandbox, [agent:ROLE] command = AGENT ARGS",
    "AGENT_SANDBOX_PROFILE_DIR='prof' is not an absolute path: the profiles would be those of the directory that asb is run in",
    *("the command is empty, as an unset variable leaves it: asb " + f for f in FORMS.values()), *("%s takes nothing else on the line: asb %s" % (v, FORMS[v]) for v in ("--install", "--set-default-agent")),
    *("%s and %s are two verbs, and a line does one: run them on their own" % x for x in itertools.permutations(READS, 2)), *("%s is given once" % v for v in READS),
    *("%s; it is not combined with %s" % (GOES[f], v) for f in GOES for v in ("--version", "--list-all", "--exec")), *("%s; it is not combined with %s" % (GOES["--resume"], v) for v in ("--serve", "--setup-remote")),
    *(NO_SANDBOX + v for v in READS),
    "--yes answers yes to the review's question about the .agent-sandbox, and beside --apply for the lines that it adds alone; it goes with --trust or --apply (before --apply's words), not on its own or with another verb: asb --trust --yes",
}


def test_the_form_of_each_verb_is_in_what_is_said_of_a_word_that_it_does_not_read():
    for verb, form in FORMS.items():
        if READS.get(verb, ("", "all"))[1] == "all":
            words = {"": [""], "--exec": ["--exec", ""], "--serve": ["--role", "a", "--serve", ""]}[verb]
            assert refused(words) == "the command is empty, as an unset variable leaves it: asb " + form
        elif verb not in ("--install", "--set-default-agent"):  # whose own words end the line
            words = READS[verb][0].split() + ["--verbose"] * (verb == "--roles") + ["zz"]
            assert refused(words) == "'zz' is nothing that %s reads: asb %s" % (verb, form)


RULED = {  # why a line, W, is judged otherwise than main judged it, by what is on it and what the reader says now: the LINE x, or its REFUSAL
    "help is the usage, and nothing is done": lambda w, x, no: not no and x.verb == USAGE,
    "one verb on a line, once": lambda w, x, no: "are two verbs" in no or "is given once" in no,
    "what a verb does not read is refused": lambda w, x, no: "is nothing that" in no or no.endswith(LISTS_NONE),
    "an empty value, or command, is refused": lambda w, x, no: no and ("" in w or any(v.endswith("=") for v in w)),
    "a value does not begin with a dash": lambda w, x, no: " needs " in no,
    "--version is a verb, and its line is judged": lambda w, x, no: no and "--version" in w,
    "the environment is judged for every line": lambda w, x, no: "AGENT_SANDBOX_VERBOSE" in no or "AGENT_SANDBOX_PROFILE_DIR" in no,
    "--resume goes with a launch and --roles alone": lambda w, x, no: no.startswith("--resume resumes") and "--setup-remote" in w,
    "--preset none goes with a launch, --exec and --roles alone": lambda w, x, no: no.startswith(NO_SANDBOX),
    "--yes goes with --apply too": lambda w, x, no: not no and x.verb == "--apply" and x.has("--yes"),
    "after --exec nothing is asb's": lambda w, x, no: not no and x.verb == "--exec" and x.command[0] in ("-h", "--help"),
}


def test_beside_mains_record_nothing_else_changed():
    with open(os.path.join(ROOT, "tests/python/line_answers.json"), encoding="utf-8") as fh:
        record = json.load(fh)
    same, ruled, known = 0, dict.fromkeys(RULED, 0), {was for was, _ in record} | NEW
    for was, recorded in record:
        for words, environ in recorded:
            now = outcomes(words, **environ)
            is_now = ("the usage" if now.verb == USAGE else "") if not isinstance(now, str) else now
            if is_now == was:
                same += 1
                continue
            assert is_now in known or is_now.endswith(LISTS_NONE) or is_now.rpartition(" is nothing that ")[2] in {"%s reads: asb %s" % x for x in FORMS.items()}, (words, environ, is_now)  # no sentence that nobody has read
            why = [k for k, holds in RULED.items() if holds(words, now, now if isinstance(now, str) else "")]
            assert why or was and is_now and was != "the usage", (words, environ, was, is_now)  # with neither: two refusals, and another is said first, or one of NEW's words
            for k in why[:1]:
                ruled[k] += 1
    assert same > 3000 and all(ruled.values())
