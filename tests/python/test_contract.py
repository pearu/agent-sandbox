"""What a profile's own file says (agent_sandbox/core/contract.py, #504, Stage 4b), and what the
engine has of it.

THE READER is held to bash's: contract_answers.json has every variable of the contract, message and
status that _as_profile_dotfile left, and the reader of a versions table then, of files by hand and
generated ones, as recorded from the last engine that read them itself, in the C locale. It started
with what a profile's script could have set. A file whose reading has changed on purpose since is not
there: one that is refused, of which more is read (T110), and one with a channel in several places,
whose lines stand together. What holds of every file, whatever is on it, is stated by itself.

THE BRIDGE: tests/helpers/contract-dump.sh sources the engine, which asks and plays the answer
(_as_contract_play), and dumps the same; it is what the contract says by the steps' names
(dotfile/contract_steps.py), for those files and the shipped profiles', in three locales."""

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
from agent_sandbox.dotfile import contract_steps as steps
from conftest import ROOT
from contract_generated import REST, profiles

ENGINE = os.path.join(ROOT, "agent-sandbox")
DUMP = os.path.join(ROOT, "tests", "helpers", "contract-dump.sh")
ANSWERS = pathlib.Path(__file__).with_name("contract_answers.json")
HOME = "/home/u"
LOCALES = ("C", "C.UTF-8", "en_US.UTF-8")

# What the steps may name: the profile's contract, listed one by one, as the engine lists it.
LISTS = """profile_verbs profile_verbs_observe profile_daemon_argv profile_status_argv profile_serve_new profile_serve_resume
profile_resume profile_account_paths profile_login profile_account_expiry profile_install profile_hide profile_visible
profile_env_pass profile_env_set profile_env_refuse _profile_allow_hosts profile_channels profile_channel_sources
profile_channel_filters profile_channel_vendor profile_channel_start profile_channel_links profile_channel_presets
profile_channel_templates profile_channel_reach profile_channel_env profile_channel_create profile_channel_login profile_versions
profile_dotfile_keys""".split()
SCALARS = "profile_command profile_clear profile_login_set profile_login_renew profile_base_env profile_base_from profile_version_pin profile_self_contained profile_project_env_set profile_by_name_only".split()

# What a profile's script could have set, as contract-dump.sh sets it.
SCRIPT = {"profile_verbs": ["script"], "profile_login": ["script"], "profile_account_expiry": ["script", "x"], "profile_install": ["script"],
          "profile_command": ["script"], "profile_clear": ["script"], "profile_login_renew": ["script"], "profile_env_set": ["SCRIPT=1"], "profile_channels": ["script"]}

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


def slug_filled(x, whole):
    """The engine's _as_slug_expand, over contract-dump.sh's profile_slug."""
    def one(m):
        p = "/proj" if m[1] is None else m[1][1:]
        return "S" + re.sub("[^a-z0-9]", "-", os.path.normpath(HOME + p[1:] if p[:1] == "~" else p))
    return re.sub(r"\{slug(:[^}]+)?\}", one, x)


def of_versions(c):
    """What a versions table left in bash, as the answers recorded have it."""
    for v in c.versions.known:
        yield steps.Step("v", "+profile_versions", v)
    if c.versions.pin:
        yield steps.Step("v", "=profile_version_pin", c.versions.pin)
    for text in c.versions.said:
        yield steps.Step("v", ",", text)


def played(c, when="-", have=None):
    """The variables the steps of the contract C leave, as the engine will play them."""
    out = {k: list(v) for k, v in (SCRIPT if have is None else have).items()}
    said, status = [], ["0"]
    for s in (*steps.of_contract(c), *of_versions(c)):
        if s.when != when:
            continue
        if s.what in ("!", ","):
            said.append(("!" if s.what == "!" else "") + s.value)
        elif s.what == "refused":
            said.append(s.value)
            status = ["1"]
            break
        elif s.what == "base":  # connect's rule, bash's: contract-dump.sh's twin of it
            if s.value in ("/", HOME, HOME + "/.ssh") or HOME.startswith(s.value + "/"):
                moved = out.get("profile_base_from")
                said.append("profile '%s': %s/agent-sandbox: refusing [agent] base '%s'%s (/, $HOME, a parent of it, or a protected path)" % (
                    c.name, c.directory, s.value, " (from %s)" % moved[0] if moved else ""))
                status = ["1"]
                break
            out["profile_base"] = [s.value]
        else:
            act, name, v = s.what[0], s.what[1:], s.value
            assert name in (SCALARS if act == "=" else LISTS), s
            head, sep, tail = v.partition({"&": "\t", "$": "="}.get(act, "\0"))
            v = {"&": slug_filled(head, v) + sep + tail, "$": head + sep + slug_filled(tail, v), "~": slug_filled(v, v)}.get(act, v)
            out[name] = [] if act == "0" else [v] if act == "=" else out.get(name, []) + [v]
    return out, said, status


def python_reads(directory, text, table, moved):
    environ = {} if moved is None else {"T103_BASE": moved}
    c = contract.read(os.path.basename(directory), directory, text, table or "", HOME, environ)
    out, said, status = played(c)
    out, more, _ = played(c, "v", out)
    out.update(status=status, said=said + more)
    return {k: v for k, v in out.items() if v and (v != [""] or k not in SCALARS)}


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


# the one hook that a reading asks of a profile's script: contract-dump.sh's own
SLUG = """profile_slug() { printf 'S%s' "${1//[^a-z0-9]/-}"; }\n"""


def bash_reads(tmp_path, files, loc="C", what="contract"):
    dirs = []
    for name, (text, table, moved) in files.items():
        d = tmp_path / name
        d.mkdir()
        for f, x in (("agent-sandbox", text), ("versions", table), ("moved", moved), ("profile.sh", SLUG)):
            if x is not None:
                (d / f).write_bytes(x.encode(ENC, ERRS))
        dirs.append(str(d))
    n = min(len(dirs), os.cpu_count() or 1)
    return bash_says(tmp_path, what, [dirs[i::n] for i in range(n)], loc)


def test_the_contract_is_what_bash_made_of_the_file():
    was = json.loads(ANSWERS.read_text())
    files = {k: v for k, v in every_file().items() if not k.startswith(("shipped-", "keys-"))}
    assert len(was) > 150 and set(was) < set(files)
    for name in was:
        text, table, moved = files[name]
        got = python_reads("/dir/" + name, text, table, moved)
        got = {k: [x.replace("/dir/" + name, "DIR") for x in v] for k, v in sorted(got.items())}
        if isinstance(was[name], str):  # a generated file's: a digest
            got = hashlib.sha256(json.dumps(got).encode()).hexdigest()[:16]
        assert got == was[name], "%s\n%s" % (name, text)


@pytest.mark.parametrize("loc", LOCALES)
def test_the_engine_plays_what_the_contract_says(tmp_path, loc):
    files = every_file()
    bash = bash_reads(tmp_path, files, loc)
    assert len(bash) == len(files)
    for name, (text, _, moved) in files.items():
        d = str(tmp_path / name)
        assert python_reads(d, text, None, moved) == bash[d], "%s\n%s" % (name, text)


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
    "a role glob that is refused is said": ("[agent]\nverbs = a\n[allow:@(a|b)]\nx.example\n", {"status": ["1"], "profile_verbs": ["script"], "said": [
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
    files = {"p%d" % i: (text, None, None) for i, (text, _) in enumerate(OTHERWISE.values())}
    bash = bash_reads(tmp_path, files)
    for name, (title, (text, want)) in zip(files, OTHERWISE.items(), strict=True):
        d = str(tmp_path / name)
        got = {k: [x.replace(d, "DIR").replace("'%s'" % name, "'NAME'") for x in v] for k, v in bash[d].items() if k in want or k == "said"}
        assert got == want, title
        assert python_reads(d, text, None, None) == bash[d], title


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
    assert c.versions.pin in c.versions.known and not (c.said or c.versions.said or c.refused)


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


def test_a_slugs_path_is_no_part_of_the_path_around_it():
    c = read("[channel:one]\n/a/./{slug:/w/../x}//b\n/a/{slug:/w/x}/..//{slug}/b/\n")
    # as `realpath -m -s` has it once they are filled in: a `..` takes away the name before it
    assert [p.path for p in c.channels[0].paths] == ["/a/{slug:/w/../x}/b", "/a/{slug}/b"]


# ---- the steps ----------------------------------------------------------------------------------

def test_the_engine_lists_the_same_names(tmp_path):
    names = bash_says(tmp_path, "values", [["x"]], "C")["names"]["contract"]
    assert sorted([*names, "profile_versions", "profile_version_pin"]) == sorted(LISTS + SCALARS)  # those two are the package's alone


# a call after another file's parse, whose answer stays the one that is current; a table with no file; a slug with no script
# to say it; and Python that fails
CALLS = """source "$1"; engine="$1" invoked=asb profile_dir=/none profile=mine; cd "$2"
_as_df_cur="7 9" profile_command="" profile_channel_sources=() profile_channel_templates=()
_as_profile_dotfile table/agent-sandbox; echo "$? $profile_command $_as_df_cur"
_as_profile_dotfile "$2/slug/agent-sandbox"; echo "$? ${#profile_channel_templates[@]} ${#profile_channel_sources[@]}"
AGENT_SANDBOX_TEST_PYTHON=false profile_command=before
_as_profile_dotfile "$2/failed/agent-sandbox" 2>/dev/null; echo "$? $profile_command\""""


def test_the_engine_alone(tmp_path):
    for d, f, text in (("table", "agent-sandbox", "[agent]\ncommand = y\n"), ("slug", "agent-sandbox", "[channel:one]\n/a = outside:/o/{slug}\n"), ("failed", "agent-sandbox", "[agent]\ncommand = x\n")):
        (tmp_path / d).mkdir()
        (tmp_path / d / f).write_text(text)
    p = subprocess.run(["bash", "-c", CALLS, "_", ENGINE, str(tmp_path)], capture_output=True, text=True,
                       env={"PATH": os.environ["PATH"], "HOME": HOME, "AGENT_SANDBOX_TEST_PYTHON": sys.executable + " -I -S"})
    assert p.stdout == "0 y 7 9\n1 1 0\n1 before\n"
    # the source's own words, not the line's: its path has no slug
    assert p.stderr == "agent-sandbox: '/o/{slug}': {slug} needs a profile that defines profile_slug; profile 'mine' does not\n"


# a refusal of the player's own ends the reading: a slug with no script to say it, in a path and in a variable, and a file that cannot be read
STOPS = """source "$1"; engine="$1" invoked=asb profile_dir=/none profile=mine profile_channels=() profile_env_set=()
[[ -z "$3" ]] || eval "$3"
_as_profile_dotfile "$2/agent-sandbox"; echo "$? ${#profile_channels[@]} ${profile_env_set[*]}\""""


@pytest.mark.parametrize("text, script, out, said", [
    ("[channel:one]\n/a/{slug}/b\n", "", "1 0 \n", "'/a/{slug}/b': {slug} needs a profile that defines profile_slug; profile 'mine' does not\n"),
    ("[env]\nX = a/{slug}\n[channel:one]\n/a\n", "", "1 0 \n", "'a/{slug}': {slug} needs a profile that defines profile_slug; profile 'mine' does not\n"),
    ("[env]\nX = a=b/{slug}\n[channel:one]\n/a\n", "profile_slug() { echo S; }", "0 1 X=a=b/S\n", ""),
    (None, "", "1 0 \n", "Permission denied\n")])
def test_what_the_player_refuses_ends_the_reading(tmp_path, text, script, out, said):
    f = tmp_path / "agent-sandbox"
    f.write_text(text or "[channel:one]\n/a\n")
    if text is None:
        f.chmod(0)
        if os.access(f, os.R_OK):
            pytest.skip("this user reads any file")
    p = subprocess.run(["bash", "-c", STOPS, "_", ENGINE, str(tmp_path), script], capture_output=True, text=True,
                       env={"PATH": os.environ["PATH"], "HOME": HOME, "AGENT_SANDBOX_TEST_PYTHON": sys.executable + " -I -S"})
    assert p.stdout == out
    assert p.stderr.endswith(said) and bool(p.stderr) == bool(said)


GATE = """source "$1"; engine="$1" invoked=asb profile_bin="" profile_bin_dir="" profile_command=""
profile_verbs=() profile_config_binds=()
_as_df_texts=("$2:") _as_df_places=("0 3") _as_df_steps=(- "$3" /x - end "")
_as_contract_play - "$2"; echo "$? ${profile_bin}${profile_bin_dir}${profile_command}${profile_verbs[*]}${profile_config_binds[*]}\""""


@pytest.mark.parametrize("what", ["=profile_bin", "=profile_bin_dir", "+profile_config_binds", "=profile_prepare", "+profile_slug", "=PATH", "=_df_role", "=profile_command profile_verbs",
                                  "profile_command", "xprofile_command", "=", "=profile_x[$(echo no >&2)]", "=profile_command", "+profile_verbs"])
def test_the_engine_takes_no_other_name(tmp_path, what):
    p = subprocess.run(["bash", "-c", GATE, "_", ENGINE, str(tmp_path), what], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "HOME": HOME})
    if what in ("=profile_command", "+profile_verbs"):
        assert (p.stdout, p.stderr) == ("0 /x\n", "")
    else:
        assert p.stdout == "1 \n"
        assert p.stderr.endswith("internal: asb's Python named '%s', which is no variable of a profile's contract\n" % what) and p.stderr.count("\n") == 1


def test_the_steps_name_nothing_but_the_contracts_variables():
    seen = set()
    for name, (text, table, moved) in every_file().items():
        c = contract.read(name, "/p/" + name, text, table or "", HOME, {"T103_BASE": moved or ""})
        seen |= {s.what for s in steps.of_contract(c)}
    names = {x[1:] for x in seen - {"!", ",", "base", "refused"}}
    assert names == (set(LISTS) | set(SCALARS)) - {"profile_versions", "profile_version_pin"}  # each is reached, and no other


# ---- what bash keeps too ------------------------------------------------------------------------

def test_the_hosts_pattern_and_the_modes_are_the_engines(tmp_path):
    words = ["a", "a.b", ".a.b", "a-b.c", "-a", "a-", "a..b", ".", "a_b", "A9.x", "a.b.", "*", "a b"]
    got = bash_says(tmp_path, "values", [words], "C")["host"]
    assert {w: [str(int(contract.HOST.fullmatch(w) is not None))] for w in words} == got
    # connect's, which holds a declaration's mode against its own list
    with open(ENGINE, encoding=ENC, errors=ERRS) as fh:
        lists = re.findall(r"^ +(own \| seed-only[a-z| -]+)\) ;;$", fh.read(), re.M)
    assert lists and {tuple(x.split(" | ")) for x in lists} == {contract.MODES}
