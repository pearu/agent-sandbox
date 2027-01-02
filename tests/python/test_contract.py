"""What a profile's own file says (agent_sandbox/core/contract.py, #504, Stage 4b), and what the
engine has of it.

THE READER is held to bash's: contract_answers.json has every variable of the contract that the engine still
has, and those that it has no more (as_it_was), each message and the status, as the last engine that read such files itself left them, of files by hand
and generated ones, in the C locale. It started with what a profile's script could have set. A file whose
reading has changed on purpose since is not there: one that is refused, of which more is read (T110), its base
too, one with a channel in several places, whose lines stand together, and one whose base is moved, with a path below
it that lies outside (T125). What holds of every file, whatever
is on it, is stated by itself.

THE ENGINE'S NAMES for it are launch/names.py's; tests/helpers/contract-dump.sh sources the engine, which plays
them (_as_contract_play), for those files and the shipped profiles', in three locales."""

import dataclasses
import functools
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

import pytest

from agent_sandbox.core import ENC, ERRS, Refused, contract, policy
from agent_sandbox.core import profiles as installed
from agent_sandbox.launch import names
from agent_sandbox.core.contract import SLUG
from agent_sandbox.core.values import HOST
from conftest import ROOT
from contract_generated import REST, profiles

ENGINE = os.path.join(ROOT, "agent-sandbox")
DUMP = os.path.join(ROOT, "tests", "helpers", "contract-dump.sh")
ANSWERS = pathlib.Path(__file__).with_name("contract_answers.json")
HOME = "/home/u"
LOCALES = ("C", "C.UTF-8", "en_US.UTF-8")

# The scalars among the engine's names for a contract; each other is a list.
SCALARS = "profile_command profile_base profile_base_from profile_self_contained".split()

# What a profile's script could have set, as contract-dump.sh sets it.
SCRIPT = {"profile_command": ["script"], "profile_channels": ["script"]}

# Files by hand: what the others reach by chance or not at all. (text, table, T103_BASE)
HAND = {
    "nothing": ("", "", None),
    "a header alone": ("[agent]\n[env]\n[allow]\n[channel:one]\n[preset:shared]\n", None, None),
    "each word of the agent's, twice": ("[agent]\n" + "".join("%s = a  b\n%s = c\n" % (k, k) for k in (
        "verbs", "verbs-observe", "daemon", "status", "serve-new", "serve-resume", "resume", "account-paths", "hide", "visible", "login", "command", "clear",
        "account-expiry", "login-renew", "install")), None, None),
    "a login of no word": ("[agent]\nlogin =\n", None, None),
    "an install, then a wrong one": ("[agent]\ninstall = tar a/b\ninstall = nope\naccount-expiry = f k\naccount-expiry = f\n", None, None),
    "every mode": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n[preset:shared]\n" + "".join("one = %s\n" % m for m in contract.MODES), None, None),
    "every word of a path": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a = outside:~/.o filter:f vendor:v/ start:{profile}/s links:yes vendor:w/\n", None, None),
    "a path in two channels, a channel in two sections": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n[channel:two]\n{base}/a/\n[channel:one]\n{base}/b\n", None, None),
    "the base's own words": ("[agent]\nbase-env = T103_BASE\nbase = ~/.x\n[env]\nX = {base}\n", None, "~/moved"),
    "a moved base that is relative": ("[agent]\nbase-env = T103_BASE\nbase = ~/.x\n", None, "rel"),
    "the base refused after faults": ("[agent]\nfrob = 1\nbase = ~/.ssh\nverbs = a\n[env]\nX = 1\n[allow]\nbad_\n", None, None),
    "the home's parent": ("[agent]\nbase = /home\n", None, None),
    "{base} with none": ("[agent]\nverbs = a\n[channel:one]\n/x = start:/s outside:{base}/y links:yes\n", None, None),
    "a preset, a preset's line with no mode": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n[preset:shared]\none = own\none\n[allow]\na.b\n", None, None),
    "a preset, with a wrong one": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n[preset:shared]\none = own\none = rw\n[allow]\na.b\n", None, None),
    "a preset, with an empty one": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n[preset:shared]\none = own\none =\n[allow]\na.b\n", None, None),
    "a preset, of no channel": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n[preset:shared]\none = own\ntwo = own\n[allow]\na.b\n", None, None),
    "a preset, of a channel spelt with a blank": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n[preset:shared]\none = own\no ne = own\n[allow]\na.b\n", None, None),
    "a channel, a word it does not know": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n{base}/a = filter:f frob vendor:v\n{base}/b\n[env]\nX = 1\n-Y\n", None, None),
    "a channel, a relative path": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\nrel/x\n{base}/b\n[env]\nX = 1\n-Y\n", None, None),
    "a channel, an unknown placeholder": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n{base}/{nope}\n{base}/b\n[env]\nX = 1\n-Y\n", None, None),
    "a channel, a slug of no absolute path": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\n{base}/{slug:rel}/{nope}\n{base}/b\n[env]\nX = 1\n-Y\n", None, None),
    "a channel, a wrong reach": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a\nreach = often\n{base}/b\n[env]\nX = 1\n-Y\n", None, None),
    "a word of a path with no value": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a = outside:\n", None, None),
    "a start with no value": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a = start:\n", None, None),
    "the home's own slug": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/{slug:~}/a\n", None, None),
    "a filter with a slug, which is none": ("[agent]\nbase = ~/.x\n[channel:one]\n{base}/a = filter:{slug}\n{base}/{slug} = filter:{slug} filter:f\n", None, None),
    "a shared directory for a role, which is none": ("[agent]\nverbs = a\n[share-memory:x]\n~/p\n", None, None),
    "two pins": ("", "1 pinned\n2 pinned\n", None),
    "none pinned": ("", "1\n2", None),
    "a table of faults": ("", "# c\n\n1.2 # x\n1.2\n1.2 pinned\nx\n3 pinned y\n\t4  pinned\t\n", None),
    "a glob that a role of no name matches": ("[allow:**]\nx.example\n[env:]\nX = 1\n[agent]\nverbs = a\n", None, None),
    "bytes that are no text": ("[agent]\nclear = \udcff\nverbs = a\udcffb c\n[env]\nX = \udcff/{base}\n", None, None),
}


class Refusal(Exception):
    pass


def slug(path):
    """A profile's name for a project: this one's, for ""."""
    path = path or "/proj"
    return "S" + re.sub("[^a-z0-9]", "-", os.path.normpath(HOME + path[1:] if path[:1] == "~" else path))


def played(c):
    """The variables that the contract C leaves, as the engine is to play it, with what is said and the status."""
    out = {k: list(v) for k, v in SCRIPT.items()}
    out.update(said=[*c.said, *filter(None, (c.refused,))], status=["1" if c.refused else "0"])
    for how, name, v in names.of_contract(c, slug):
        assert how == "own"
        assert (name[1:] in SCALARS) if name[0] == "=" else name not in SCALARS, name
        if name[0] == "=":
            out[name[1:]] = [v]
        else:
            out[name] = out.get(name, []) + [v]
    return {k: v for k, v in out.items() if v and (v != [""] or k not in SCALARS)}


def as_it_was(c):
    """The same, with those that no bash reads any more, which the record has: a channel's logins, its modes under a preset, what is left native on purpose; and what the launch's plan has of them since (T117); the hosts that it allows, which the package alone hands to the proxy (T120); and what renews its login, which a script could say (T123); how what is left in a channel arrives, and each path as it is written, which --check says; the variables that it passes, sets and refuses, and where a path's source lies outside, which the launch has of the contract itself (T125). And the base that is refused, which bash said, with a list in place of the place, and did not set (T125)."""
    def paths(word):
        return [(SLUG.sub(lambda m: slug(m[1] or ""), p.path), v) for ch in c.channels for p in ch.paths for k, v in p.says if k == word]

    def filled(x):
        return SLUG.sub(lambda m: slug(m[1] or ""), x)
    more = {"profile_env_pass": [*c.env.passed], "profile_env_set": ["SCRIPT=1", *("%s=%s" % (n, filled(v)) for n, v in c.env.set)], "profile_env_refuse": [*c.env.refused], "profile_channel_sources": ["%s\t%s" % (at, filled(v)) for at, v in paths("outside")],
            "profile_login_renew": [c.renew or "script"], "profile_base_env": [c.base.variable] if c.base.variable else [], "profile_channel_reach": ["\t".join((ch.name, *ch.reach)) for ch in c.channels if ch.reach[0]],
            "profile_channel_templates": ["%s\t%s" % (SLUG.sub(lambda m: slug(m[1] or ""), p.path), p.written) for ch in c.channels for p in ch.paths], "profile_channel_env": ["%s\t%s" % (ch.name, v) for ch in c.channels for v in ch.variables], "profile_visible": [*c.visible], "profile_channel_login": ["\t".join((ch.name, *x)) for ch in c.channels for x in ch.logins],
            "profile_channel_presets": ["%s\t%s" % (ch.name, " ".join("%s=%s" % x for x in ch.modes)) for ch in c.channels if ch.modes],
            "_profile_allow_hosts": [*c.allow], "profile_hide": [*c.hide], "profile_account_paths": [*c.accounts.files], "profile_channel_create": [ch.name for ch in c.channels if ch.create], "profile_channel_links": [at for at, _ in paths("links")], "profile_channel_filters": ["%s\t%s" % x for x in paths("filter")],
            "profile_channel_start": ["%s\t%s" % (at, SLUG.sub(lambda m: slug(m[1] or ""), v)) for at, v in paths("start")],
            "profile_channel_vendor": ["%s\t%s" % (ch.name, " ".join(v)) for ch in c.channels if (v := [x for p in ch.paths for k, x in p.says if k == "vendor"])]}
    out = played(c) | {k: v for k, v in more.items() if v}
    if why := installed.judged(dataclasses.replace(c, refused=""), {"HOME": HOME}).refused:
        why = re.sub(r" \((it would show|'/).*", " (/, $HOME, a parent of it, or a protected path)", why)
        out.update(said=[*out.get("said", ()), why], status=["1"])
        del out["profile_base"]
    return out


def the_contract(directory, text, table, moved):
    return contract.read(os.path.basename(directory), directory, text, table or "", HOME, {} if moved is None else {"T103_BASE": moved})


# The keys that a profile's script declared until T103: bash's reader had none of them, so no answer of its is recorded.
DECLARED = "command = {profile}/a {profile} {slug}\nself-contained = yes\nproject-env-set = yes\nby-name-only = yes\nproject-keys = a b-c\nproject-keys = D_1\n"
BAD = [("self-contained", x) for x in ("no", "", "Yes", "yes yes", "1")] + [("project-env-set", "on"), ("by-name-only", "true")]
KEYS = {"keys-all": ("[agent]\n" + DECLARED, None, None),
        **{"keys-%d" % i: ("[agent]\nresume = r\n%s = %s\nclear = c\n" % x, None, None) for i, x in enumerate([*BAD, ("project-keys", "a b.c")])}}


@functools.cache
def every_file():
    """{name: (text, table, moved)}."""
    out = {}
    for name in sorted(os.listdir(os.path.join(ROOT, "profiles"))):
        d = os.path.join(ROOT, "profiles", name)
        table = os.path.join(d, "versions")
        out["shipped-" + name] = (_read(os.path.join(d, "agent-sandbox")), _read(table) if os.path.exists(table) else None, None)
    return {**out, **KEYS, **{"hand-%02d" % i: v for i, v in enumerate(HAND.values())},
            **{"rest-%02d" % i: ("[agent]\nverbs = a\n[channel:one]\n/a\n%s\n" % x, None, None) for i, x in enumerate(REST)}, **profiles(240)}


def _read(path):
    with open(path, encoding=ENC, errors=ERRS) as fh:
        return fh.read()


def bash_says(tmp_path, what, shares, loc):
    """{case: {variable: values}} as contract-dump.sh WHAT has it, a process for each of SHARES' arguments."""
    env = {"PATH": os.environ["PATH"], "HOME": HOME, "LC_ALL": loc, "AGENT_SANDBOX_TEST_PYTHON": sys.executable + " -I -S"}
    ps, out = [], {}
    for i, args in enumerate(shares):  # each into a file: one that waits for its reader would hold the rest up
        with open(tmp_path / ("dump.%d" % i), "wb") as fh:
            ps.append(subprocess.Popen(["bash", DUMP, ENGINE, what, *args], stdout=fh, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env))
    for i, p in enumerate(ps):
        err = p.communicate()[1]
        assert p.returncode == 0 and not err, err.decode(ENC, ERRS)
        f = iter((tmp_path / ("dump.%d" % i)).read_bytes().decode(ENC, ERRS).split("\0")[:-1])
        for case in f:
            got = out[case] = {}
            while var := next(f):
                got[var] = [next(f) for _ in range(int(next(f)))]
    return out


def test_the_contract_is_what_bash_made_of_the_file():
    was = json.loads(ANSWERS.read_text())
    files = {k: v for k, v in every_file().items() if not k.startswith(("shipped-", "keys-"))}
    assert len(was) > 140 and set(was) < set(files)
    for name in was:
        text, table, moved = files[name]
        got = as_it_was(the_contract("/dir/" + name, text, table, moved))
        got = {k: [x.replace("/dir/" + name, "DIR") for x in v] for k, v in sorted(got.items())}
        if isinstance(was[name], str):  # a generated file's: a digest
            got = hashlib.sha256(json.dumps(got).encode()).hexdigest()[:16]
        assert got == was[name], "%s\n%s" % (name, text)


@pytest.mark.parametrize("loc", LOCALES)
def test_the_engine_plays_what_the_contract_says(tmp_path, loc):
    files = every_file()
    want, cases = {}, []
    for name, (text, table, moved) in files.items():
        c = dataclasses.replace(the_contract("/dir/" + name, text, table, moved), said=(), refused="")  # those two are said by the package
        want["/dir/" + name] = played(c)
        records = [x for _, k, v in names.of_contract(c, slug) for x in (k, v)]
        cases += ["/dir/" + name, str(len(records) // 2), *records]
    (tmp_path / "cases").write_bytes("".join(x + "\0" for x in cases).encode(ENC, ERRS))
    bash = bash_says(tmp_path, "contract", [[str(tmp_path / "cases")]], loc)
    assert bash == want and len(bash) == len(files)


# ---- the profiles that asb has ------------------------------------------------------------------


HAS = {"resume": lambda c: c.resume, "clear": lambda c: c.clear, "login": lambda c: c.login, "account-paths": lambda c: c.accounts.files, "account-expiry": lambda c: c.accounts.expiry, "login-renew": lambda c: c.renew,
       "install": lambda c: c.recipe.kind, "base": lambda c: c.base.path, "command": lambda c: c.command, "by-name-only": lambda c: c.by_name_only, "project-keys": lambda c: c.project_keys, "project-env-set": lambda c: c.project_env}


@pytest.mark.parametrize("name", sorted(os.listdir(os.path.join(ROOT, "profiles"))))
def test_an_installed_profile_says_what_its_file_has_and_nothing_is_said_of_it(name):
    text, table, _ = every_file()["shipped-" + name]
    c, p = contract.read(name, "/p/" + name, text, table or "", HOME, {}), policy.read_own(text)
    has = {e.key for e in p.unsuffixed().of_profile("agent")}
    for key in ("resume", "clear", "login", "account-paths", "account-expiry", "login-renew", "install", "base", "command", "by-name-only", "project-keys", "project-env-set"):
        assert (HAS[key](c) not in (None, (), "", False, name)) == (key in has) or key == "command" and c.command == name, key
    assert list(c.allow) == [e.value for e in p.unsuffixed().many("allow")]
    assert not c.base.path or c.base.path.startswith(HOME + "/")
    assert not (c.said or c.versions.said or c.refused)


# ---- what the bash reader did otherwise (T103, each ruled), now one in the engine too ------------

OTHERWISE = {
    # it said `profile 'agent'`, its caller's word for the section
    "a refusal names the profile": ("[channel:one]\n{base}/x\n", {"status": ["1"], "said": ["'{base}/x': {base} needs a profile with an [agent] base; profile 'NAME' has none"]}),
    # it stopped, and said nothing
    "a role glob that is refused is said": ("[agent]\nverbs = a\n[allow:@(a|b)]\nx.example\n", {"status": ["1"], "said": [
        "profile 'NAME': DIR/agent-sandbox: line 3, section [allow:@(a|b)]: the role glob '@(a|b)' uses an extended pattern (@( ), !( ), +( ), ?( ) or *( )), which asb does not support: write it with *, ? and [...]"]}),
    # it looked for the empty name in an empty list, found it, and tripped over it
    "a preset of no channel, in a file of none": ("[preset:shared]\n= own\n", {"status": ["1"], "said": ["profile 'NAME': DIR/agent-sandbox: [preset:shared] '' is not one of its channels"]}),
    # it had filled the slug in; which project it is, the contract does not know
    "a refusal shows a slug as written": ("[channel:one]\nrel/{slug}\n", {"status": ["1"], "said": ["profile 'NAME': DIR/agent-sandbox: [channel:one] 'rel/{slug}' is not absolute (write it under {base}, ~ or /)"]}),
    # it expanded the word against the directory asb runs in, where there is a `vendor:x`
    "a word of a channel's line is as written": ("[channel:one]\n/x = vendor:*\n", {"status": ["0"], "profile_channel_vendor": ["one\t*"]}),
    # it read any variable of its own by that name, as this one of its caller's
    "the variable that moves the base is the environment's": ("[agent]\nbase-env = profile_home\nbase = ~/.x\n", {"status": ["0"], "profile_base": [HOME + "/.x"]}),
}


def test_what_the_bash_reader_did_otherwise(tmp_path, monkeypatch):
    (tmp_path / "vendor:x").touch()
    monkeypatch.chdir(tmp_path)
    for title, (text, want) in OTHERWISE.items():
        got = as_it_was(the_contract("/dir/NAME", text, None, None))
        assert {k: [x.replace("/dir/NAME", "DIR") for x in v] for k, v in got.items() if k in want or k == "said"} == want, title


def test_an_ampersand_in_the_base_is_a_character():
    # the bash reader, under 5.2 and later, put the text they replace, `{base}`, in its place, and refused the file
    c = read("[agent]\nbase = ~/.x\nbase-env = T103_BASE\n[channel:one]\n{base}/a\n", environ={"T103_BASE": "/a&b"})
    assert not c.refused and [p.path for p in c.channels[0].paths] == ["/a&b/a"]


# ---- the value ----------------------------------------------------------------------------------

def read(text, table="", environ=None):
    return contract.read("mine", "/p/mine", text, table, HOME, environ or {})


def test_the_shipped_claude_contract():
    c = contract.read("claude", "/p/claude", *every_file()["shipped-claude"][:2], HOME, {"CLAUDE_CONFIG_DIR": "/moved/"})
    assert c.base == ("/moved", "CLAUDE_CONFIG_DIR", True)
    assert (c.command, c.program, c.login, c.resume, c.clear, c.recipe) == ("claude", "claude", ("auth", "login"), ("--continue",), "/clear", ("file", ""))
    of = {x.name: x for x in c.channels}
    assert list(of)[:3] == ["instructions", "settings", "skills"]
    assert contract.Path("dir", "/moved/projects/{slug}/memory", "{base}/projects/{slug}/memory") in of["memory"].paths
    assert ("inherit", "seed-only") in of["config"].modes
    assert {n: x.reach[0] for n, x in of.items() if x.reach[0]} == {**dict.fromkeys(("instructions", "settings", "skills", "agents", "memory"), "context"), **dict.fromkeys(("projects", "artefacts"), "searched")}  # as measured (docs/connections-study.md)
    assert c.versions.pin in c.versions.known and not (c.said or c.versions.said or c.refused)


def test_what_the_shipped_claude_profile_has_of_the_environment_and_of_the_hosts():
    c = contract.read("claude", "/p/claude", *every_file()["shipped-claude"][:2], HOME, {})
    assert c.env == contract.Env(("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "ANTHROPIC_SMALL_FAST_MODEL"), (("DISABLE_AUTOUPDATER", "1"), ("DISABLE_INSTALLATION_CHECKS", "1")), ("CLAUDE_CODE_PROJECT_DIR_NAME",))
    assert c.allow == ("api.anthropic.com", ".anthropic.com", "platform.claude.com", "statsigapi.net", ".statsig.com")


def test_what_an_accounts_keys_say():
    # claude's (#355): the login and its lock are an account's, and ide/ is native on purpose
    c = contract.read("claude", "/p/claude", *every_file()["shipped-claude"][:2], HOME, {})
    assert c.accounts.files == (".credentials.json", ".oauth_refresh.lock", ".oauth_refresh.lock.owner") and "ide" in c.visible
    assert (c.accounts.expiry, c.renew) == ((".credentials.json", "claudeAiOauth.refreshTokenExpiresAt"), "/login")
    c = read("[agent]\naccount-expiry = only-a-file\nlogin-renew = sign in   again\n")
    assert (c.accounts.expiry, c.renew) == (None, "sign in   again")
    assert c.said == ("profile 'mine': /p/mine/agent-sandbox: [agent] account-expiry takes FILE KEYPATH, two words; ignoring",)
    c = read("[agent]\nlogin-renew = run\t/login\n")
    assert (c.renew, c.said) == ("", ("profile 'mine': /p/mine/agent-sandbox: [agent] login-renew is one line of text, without a tab; ignoring",))
    c = read("[agent]\nclear = /clear\n")
    assert (c.resume, c.accounts, c.renew, c.login, c.recipe) == ((), ((), None), "", None, ("", ""))


def declared(c):
    return c.command, c.self_contained, c.project_env, c.by_name_only, c.project_keys


def test_what_a_profile_declares():
    assert declared(read("[agent]\n" + DECLARED)) == ("/p/mine/a /p/mine {slug}", True, True, True, ("a", "b-c", "D_1"))  # {profile} alone is filled in
    assert declared(read("")) == ("mine", False, False, False, ())
    assert declared(read("[agent]\ncommand =\nproject-keys =\n")) == ("", False, False, False, ())
    # in a section with a role's suffix, or another's: not read
    assert declared(read("[agent:r]\n%s[env]\nself-contained = yes\n" % DECLARED)) == ("mine", False, False, False, ())


def test_what_the_shipped_profiles_declare():
    d = "/p/sshd"
    assert declared(contract.read("sshd", d, every_file()["shipped-sshd"][0], "", HOME, {})) == (d + "/sshd-agent.sh", True, True, True, ("authorized-keys", "home"))
    assert declared(contract.read("claude", "/p/claude", every_file()["shipped-claude"][0], "", HOME, {})) == ("claude", False, False, False, ("hide", "state-background"))


@pytest.mark.parametrize("key, value", BAD)
def test_a_yes_that_is_none_refuses_the_file(key, value):
    c = read("[agent]\nresume = r\n%s = %s\nclear = c\n" % (key, value))
    assert c.refused == "profile 'mine': /p/mine/agent-sandbox: [agent] %s = '%s' is not yes" % (key, value)
    assert declared(c) == ("mine", False, False, False, ()) and (c.resume, c.clear) == (("r",), "c")  # the other lines are read


@pytest.mark.parametrize("value", ["bin/x", "./bin/x", "../x", "x/", "~/x", "~/x/{profile}", "$HOME/x", "x{profile}"])  # (the last: a path once it is filled in)
def test_a_command_that_is_a_relative_path_refuses_the_file(value):
    """It would be a file of whichever project asb is run in."""
    c = read("[agent]\nresume = r\ncommand = %s\nclear = c\n" % value)
    assert c.refused == ("profile 'mine': /p/mine/agent-sandbox: [agent] command = '%s' is neither a name nor an absolute path: write {profile}/PATH for a program that ships "
                         "with the profile, the absolute path of another, or a name, which PATH or asb's install answers" % value)
    assert (c.command, c.resume, c.clear) == ("mine", ("r",), "c")


@pytest.mark.parametrize("value, command", [("x", "x"), ("~x", "~x"), ("/opt/../x", "/opt/../x"), ("{profile}/bin/x", "/p/mine/bin/x"), ("{profile}/../x", "/p/mine/../x")])
def test_a_command_is_a_name_or_an_absolute_path(value, command):
    c = read("[agent]\ncommand = %s\n" % value)
    assert (c.command, c.refused) == (command, "")


@pytest.mark.parametrize("word", ["b.c", "-b", "1b", "b=c", "\u00e9"])
def test_a_projects_key_that_is_no_name_refuses_the_file(word):
    c = read("[agent]\nproject-keys = a %s\n" % word)
    assert (c.refused, c.project_keys) == ("profile 'mine': /p/mine/agent-sandbox: [agent] project-keys: '%s' is not a key's name" % word, ())


def test_the_shipped_claude_turns():
    # --serve's (#277): -p, the session by its id, --session-id for the first and --resume after, and the permission mode
    c = contract.read("claude", "/p/claude", every_file()["shipped-claude"][0], "", HOME, {})
    end = ("--permission-mode", "bypassPermissions", "--output-format", "json")
    assert c.turns == (("-p", "--session-id", "{id}", *end), ("-p", "--resume", "{id}", *end))


def test_a_role_section_of_the_agents_is_none_and_is_said():
    c = read("[agent]\ncommand = one\n[agent:r]\ncommand = two\n")  # (#355)
    assert c.command == "one"
    assert c.said == (".agent-sandbox: [agent:r] -- a profile's [agent] section does not take a role suffix; ignoring the section",)


@pytest.mark.parametrize("line, want", [("file", ("file", "")), ("tar codex-x86_64/bin/codex", ("tar", "codex-x86_64/bin/codex"))] + [(x, ("", "")) for x in (
    "tar", "file bin/x", "zip x", "tar a b", "tar /abs/codex", "tar ../codex", "tar bin/../codex", "tar ./codex", "tar bin//codex", "tar bin/", "",
    "tar -codex", "tar bin/-codex", "tar --x/codex")])
def test_an_install_is_a_file_or_a_tar_and_a_path_inside(line, want):
    c = read("[agent]\ninstall = %s\n" % line)
    assert c.recipe == want
    assert c.said == (() if want[0] else ("profile 'mine': /p/mine/agent-sandbox: [agent] install takes 'file', or 'tar PATH' with PATH the binary's "
                                       "relative path inside the tarball; ignoring",))


def test_the_versions_table():
    c = read("", "# tested live\n\n2.1.300\n2.1.321 pinned   # the one asb installs\n  2.2.0-rc.1\n3.0.0+b2\n1\n")
    assert c.versions == (("2.1.300", "2.1.321", "2.2.0-rc.1", "3.0.0+b2", "1"), "2.1.321", ())
    c = read("")  # no table
    assert c.versions == ((), "", ())
    c = read("", "2.1.321 pinned\n>=2.1.0\n2.1.*\n~2.1\n2.1\n2.1.3 latest\n2.1.4 pinned extra\nv2.1.5\n2.1.321\n")
    no = "profile 'mine': /p/mine/versions:%d: '%s' is not VERSION or VERSION pinned, with VERSION exact (1.2.3); ignoring"
    assert c.versions[:2] == (("2.1.321", "2.1"), "2.1.321")
    assert c.versions.said == (*(no % x for x in ((2, ">=2.1.0"), (3, "2.1.*"), (4, "~2.1"), (6, "2.1.3 latest"), (7, "2.1.4 pinned extra"), (8, "v2.1.5"))),
                               "profile 'mine': /p/mine/versions:9: 2.1.321 is listed again; ignoring")
    for table, said in (("2.1.300 pinned\n2.1.321 pinned\n", "more than one version is pinned (2.1.300 2.1.321); none is the pin"), ("2.1.300\n2.1.321\n", "no version is pinned")):
        c = read("", table)
        assert c.versions == (("2.1.300", "2.1.321"), "", ("profile 'mine': /p/mine/versions: " + said,))


def test_a_file_that_says_nothing_says_none():
    assert read("") == contract.Contract("mine", "/p/mine", "mine") and read("").program == "mine"


@pytest.mark.parametrize("bad, why", [("[agent]\nself-contained = no\n", "is not yes"), ("[agent]\ncommand = ./x\n", "is neither a name nor"), ("[env]\nX = {nope}\n", "unknown placeholder"), ("[channel:zz]\nrel/x\n", "is not absolute"),
                                      ("[channel:zz]\n/x = frob\n", "is not outside:"), ("[channel:zz]\nreach = often\n", "is not context"), ("[preset:shared]\nzz = own\n", "is not one of its channels"),
                                      ("[preset:shared]\nzz = frob\n", "'zz = frob': not a mode"), ("[preset:shared]\nzz\n", "expects 'channel = mode': zz"),
                                      *(("[channel:zz]\n/x = %s\n" % x, "'%s' is not outside:" % x) for x in ("outside:", "filter:", "vendor:", "start:", "frob:1", "links:no"))])
def test_a_line_that_refuses_the_file_takes_nothing_from_the_others(bad, why):
    """Of every file: with the line before it or after it, the contract is what it was, but for the refusal, and that is the first."""
    files = 0
    for name, (text, table, moved) in every_file().items():
        text = "" if text is None else text if text.endswith("\n") or not text else text + "\n"
        environ = {} if moved is None else {"T103_BASE": moved}
        c = read(text, table or "", environ)
        if not text.startswith("[") or policy_refuses(text):
            continue
        for x in (read(bad + text, table or "", environ), read(text + bad, table or "", environ)):
            assert x.refused and (c.refused or why in x.refused)
            assert dataclasses.replace(x, refused=c.refused) == c, (name, text)
            files += 1
    assert files > 400


def test_a_base_env_that_is_no_variables_name_refuses_the_file():
    c = read("[agent]\nbase = ~/.m\nbase-env = 1X\nverbs = a\n", environ={"1X": "/elsewhere"})
    assert c.refused.endswith("[agent] base-env '1X' is not a variable name") and c.base == contract.Base() and c.verbs == ("a",)


def policy_refuses(text):
    try:
        policy.read_own(text)
    except Refused:
        return True
    return False


def test_a_channels_lines_stand_together_wherever_they_are():
    c = read("[channel:one]\nreach = never -- n\n/a\n[channel:two]\n/b/ = links:yes vendor:v\n[channel:one]\nreach = pointed\ncreate = yes\nenv = A\nenv = B\nlogin = f -- do\n/c\n[preset:shared]\none = own\n[preset:inherit]\none = copy\n")
    assert not c.refused and c.channels == (
        contract.Channel("one", (contract.Path("file", "/a", "/a"), contract.Path("file", "/c", "/c")), ("pointed", ""), ("A", "B"), True, (("f", "do"),), (("shared", "own"), ("inherit", "copy"))),
        contract.Channel("two", (contract.Path("dir", "/b", "/b", (("links", "yes"), ("vendor", "v"))),)))


def test_a_misspelt_field_is_an_error():
    r = contract._Reader(contract.Contract("mine", "/p/mine"), "", HOME, {})
    with pytest.raises(TypeError):
        r.has(verb=("a",))
    with pytest.raises(AttributeError):
        _ = read("").verb


def test_a_path_of_a_base_that_was_moved_has_its_source_there():
    """The agent has it where it is told that its directory is (#190). One that lies elsewhere has the source that the file says."""
    text = "[agent]\nbase-env = T103_BASE\nbase = ~/.x\n[channel:one]\n{base}/a = outside:~/.a filter:f\n~/b = outside:~/.b\n/movedx/c = outside:~/.c\n"
    says = lambda moved: [(p.path, *p.says) for p in the_contract("/p/mine", text, "", moved).channels[0].paths]  # noqa: E731
    others = [(HOME + "/b", ("outside", HOME + "/.b")), ("/movedx/c", ("outside", HOME + "/.c"))]
    for none in None, "":
        assert says(none) == [(HOME + "/.x/a", ("outside", HOME + "/.a"), ("filter", "f")), *others]
    for moved in "/moved", HOME + "/.x":
        assert says(moved) == [(moved + "/a", ("filter", "f")), *others]


def test_a_slugs_path_is_no_part_of_the_path_around_it():
    c = read("[channel:one]\n/a/./{slug:/w/../x}//b\n/a/{slug:/w/x}/..//{slug}/b/\n")
    # as `realpath -m -s` has it once they are filled in: a `..` takes away the name before it
    assert [p.path for p in c.channels[0].paths] == ["/a/{slug:/w/../x}/b", "/a/{slug}/b"]


# ---- the engine's names for it -------------------------------------------------------------------

def test_the_names_are_those_that_the_engine_lists_and_each_is_reached(tmp_path):
    listed = bash_says(tmp_path, "values", [["x"]], "C")["names"]["contract"]
    seen = {name.removeprefix("=") for name, (text, table, moved) in every_file().items() for _, name, _ in names.of_contract(the_contract("/p/" + name, text, table, moved), slug)}
    assert seen - {"base"} == set(listed) and len(listed) == len(set(listed))


@pytest.mark.parametrize("text", ["[channel:one]\n/a/{slug}/b\n", "[channel:one]\n/x\n[channel:two]\n/a/{slug}/b\n"])
@pytest.mark.parametrize("none", ["", "a/b"])
def test_a_slug_that_cannot_be_used_refuses_the_line(text, none):
    c = read(text)
    with pytest.raises(Refused) as e:
        list(names.of_contract(c, lambda path: none))
    assert (e.value.status, e.value.messages) == (1, ("'/a/{slug}/b': profile 'mine' gave no usable slug for %s" % os.getcwd(),))


def test_a_line_that_looks_at_what_runs_asks_for_no_name_and_has_every_line_of_the_file(capfd):
    c = read("[agent]\ndaemon = d\nbase = ~/.x\n[channel:one]\n/a/{slug}\n/b/{slug}\n[channel:two]\n/c\n")
    said = [(name, v) for _, name, v in names.of_contract(c, lambda path: 1 / 0, looks=True)]
    assert {("profile_daemon_argv", "d"), ("profile_channels", "one\tfile:/a/{slug}\tfile:/b/{slug}"), ("profile_channels", "two\tfile:/c"), ("=profile_base", HOME + "/.x")} <= set(said)
    assert capfd.readouterr().err == ""


def test_a_projects_name_is_asked_for_once_and_that_of_another_by_its_path():
    asked = []
    c = read("[channel:one]\n/a/{slug}\n/b/{slug}/{slug:~/w}\n/c/{slug:/w/x}\n")
    said = [(name, v) for _, name, v in names.of_contract(c, lambda path: asked.append(path) or slug(path))]
    assert asked == ["", "~/w", "/w/x"]
    assert ("profile_channels", "one\tfile:/a/S-proj\tfile:/b/S-proj/S-home-u-w\tfile:/c/S-w-x") in said


# ---- what bash keeps too ------------------------------------------------------------------------

def test_the_hosts_pattern_is_the_engines(tmp_path):
    words = ["a", "a.b", ".a.b", "a-b.c", "-a", "a-", "a..b", ".", "a_b", "A9.x", "a.b.", "*", "a b"]
    got = bash_says(tmp_path, "values", [words], "C")["host"]
    assert {w: [str(int(HOST.fullmatch(w) is not None))] for w in words} == got
