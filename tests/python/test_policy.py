"""What a .agent-sandbox says (agent_sandbox/core/policy.py, #504, Stage 4a), and what the
engine has of it.

THE READER is held to the one it replaced: dotfile_answers.json has every _df_* variable
that bash's parse and its _as_dotfile_apply_role left for a role, and every warning, of the
files by hand (HAND) and of 400 generated ones, as recorded from the last engine that read
the file itself, in the C locale; the same is made here from Policy.for_role(ROLE) and the
bridge's names. A reading that changes on purpose changes its answer there.

THE BRIDGE: tests/helpers/dotfile-dump.sh sources the engine, which plays the answer that has
the file for a role (bridge.played, _as_line_play), and dumps the same variables and what the readers that
are bash's still pick from them; they are what the policy says, file by file and role by
role, in three locales.

What only the review read of a file, and what no bash reads any more (WAS_READ), is in the
recorded answers, and held to the policy there, and in no dump.

Two arrays are put in one order first: bash keeps [agent]'s lines in the file's order and
applied the suffixed ones last where it read them (the review still does), a view has them last
already."""

import ast
import collections
import functools
import hashlib
import json
import os
import pathlib
import re
import subprocess

import pytest

from agent_sandbox import cli, core
from agent_sandbox.core import policy
from agent_sandbox.core.document import Document
from agent_sandbox.core.policy import LIST, SECTIONS, Header, Suffix, Take
from agent_sandbox.dotfile import bridge
from conftest import ROOT
from dotfile_generated import generated

ENGINE = os.path.join(ROOT, "agent-sandbox")
DUMP = os.path.join(ROOT, "tests", "helpers", "dotfile-dump.sh")
ANSWERS = pathlib.Path(__file__).with_name("dotfile_answers.json")
HOME = "/home/u"
PROFILES = ("claude", "sshd")

# what each glob of the generated files, the shipped ones and the corpus meets: several,
# one, none, and a role with no name
ROLES = ("impl-1", "implementer-1", "p", "nobody", "")
VIEWS = ("own", "review") + tuple("=" + r for r in ROLES)
PLAYED = VIEWS[2:]  # a launch's: a profile's own file is its contract's (test_contract.py), and the review is the package's

# Files by hand: what the other files reach by chance or not at all.
HAND = {
    "a bad header of each kind": "[]\nx\n[ : ]\nx\n[:x]\nx\n[foo]\nx\n[foo:p]\nx\n[claude:p]\nx\n[share-memory:p]\nx\n[proxy-ca]\nx\n[proxy-ca:p]\nx\n"
                                 "[remote]\nx\n[channel]\nx\n[preset]\nx\n[remote:a/b]\nx\n[remote:*]\nx\n[channel:A]\nx\n[channel:*]\nx\n[preset:x]\nx\n[preset:]\nx\n",
    "an empty section of each kind": "".join("[%s]\n[%s:p]\n[%s:*]\n" % (n, n, n) for n in SECTIONS),
    "a list's line in each list": "".join("[%s%s]\nx = y\n~/z\n" % (n, {Suffix.NAME: ":isolated"}.get(g.suffix, "")) for n, g in SECTIONS.items() if LIST in g.keys),
    "a line with no = in each section of keys": "".join("[%s]\nx\n" % n for n, g in SECTIONS.items() if LIST not in g.keys),
    "conda: name, then prefix": "[conda]\nname = a\nprefix = /p\n",
    "conda: prefix, then name": "[conda]\nprefix = /p\nname = a\n",
    "conda: a role's prefix over the file's name": "[conda:p]\nprefix = /p\n[conda]\nname = a\n",
    "conda: - is no prefix, and clears the name": "[conda]\nname = a\nprefix = -\n[conda:p]\nname = b\n",
    "conda: a role with none": "[conda]\nprefix = /p\n[conda:p]\nprefix = -\n",
    "conda: name = - is a name": "[conda]\nname = -\n",
    "a role's line above the file's": "".join("[%s:p]\n%s = 1\n[%s]\n%s = 2\n" % (n, k, n, k) for n, g in SECTIONS.items()
                                              if g.suffix in (Suffix.OVER, Suffix.KEPT) for k in g.keys if k),
    "two globs that match one role": "[net:impl*]\nmode = a\nhosts = public\n[net:*-1]\nmode = b\nhosts = x\n[agent:*-1]\naccount = b\n[agent:impl*]\naccount = c\n"
                                     "[allow:impl*]\na\n[allow]\nb\n[allow:*-1]\nc\n",
    "an empty value over a value": "".join("[%s]\n%s = 1\n%s =\n" % (n, k, k) for n, g in SECTIONS.items() for k in g.keys if k and n not in ("env",)),
    "accounts and their blanks": "[agent]\naccounts =  a \t -   b.c \n[agent:p]\naccounts =\naccounts = a !b -x -\naccount = -\naccount = _x\n",
    "an account's length": "[agent]\naccount = %s\naccount = %s\n" % ("n" * 200, "m" * 201),
    "devices, some of them wrong": "[gpu]\ndevices = /dev/a /dev/ /etc /dev/../x /dev/b/.. /dev/..a\n[gpu:p]\ndevices = x\n[gpu:impl-*]\ndevices =\n",
    "a role's faults are said for that role": "[net:p]\nx\n[net]\ny\n[env:impl-*]\n-1\n1=2\n[briefing:p]\nmode = on\nz = 1\n[sandbox:p]\nrole = x\n",
    "env, each form": "[env]\nA\nA B\n-A\n- A _B\n--A\n-\n-1\n-A=1\nA=1\nA B = 1 = 2\nA =\n1A = 1\n= 1\n[env:p]\nA = 2\n-A\nC\n",
    "names at their limits": "[remote:a.b-c_D9]\nhost = a\n[channel:1a]\nx\n[channel:a-_9]\nx\n[env]\n-A\t \vB\n[agent]\naccounts = a \t b!  c\n",
    "a remote's header, twice": "[remote:h]\nhost = a\n[remote:h]\n[remote:g]\nreach = b\n",
    "~ in and out of place": "[share-memory]\n~\n~/a\n~b\na~\n[conda]\npkgs = ~/p\nbase = ~\n[allow]\n~/x\n",
    "no newline at the end": "[allow]\na",
}


def text_of(data):
    return data.decode(core.ENC, core.ERRS)


def bash_reads(tmp_path, files, views=PLAYED, loc="C", home=HOME):
    """{(name, view): {variable: values}} as the engine has it, FILES' bytes by name."""
    cases = []
    for name, data in files.items():
        p = policy.read(text_of(data), PROFILES)
        for view in views:
            records = [("set", "_line_own", "0"), *bridge.played(p, home, view[1:], "claude"), ("closed", "", "")]
            cases.append((name, view[1:], cli.encoded(x for r in records for x in r)))
    n = min(len(cases), os.cpu_count() or 1)
    ps = []
    for i in range(n):  # each into a file: one that waits for its reader would hold the rest up
        (tmp_path / ("cases.%d" % i)).write_bytes("".join(x + "\0" for c in cases[i::n] for x in c).encode(core.ENC, core.ERRS))
        with open(tmp_path / ("dump.%d" % i), "wb") as fh:
            ps.append(subprocess.Popen(["bash", DUMP, ENGINE, str(tmp_path / ("cases.%d" % i))], stdout=fh, stderr=subprocess.DEVNULL, env={"PATH": os.environ["PATH"], "HOME": home, "LC_ALL": loc}))
    out = {}
    for i, q in enumerate(ps):
        assert q.wait() == 0
        f = iter(text_of((tmp_path / ("dump.%d" % i)).read_bytes()).split("\0")[:-1])
        for name in f:
            got = out[name, "=" + next(f)] = {}
            while var := next(f):
                got[var] = [next(f) for _ in range(int(next(f)))]
    assert len(out) == len(files) * len(views)
    return out


# (section, key) -> the variable that bash had for it, and its packing, where no bash reads it any more: what is Python's to judge now, the review's or the launch's. The record has them all
SET, ADD = "set", "add"  # a scalar's value; one more element of an array
WAS_READ = {("env", "set"): (ADD, "_df_env_set_by", "{glob}\t{value}"), ("env", "refuse"): (ADD, "_df_env_refuse", "{value}"),
            ("channel", LIST): (ADD, "_df_channel_lines", "{glob}\t{value}"), ("preset", LIST): (ADD, "_df_preset_lines", "{glob}\t{value}"),
            ("sandbox", "role"): (SET, "_df_role", "{value}"), ("remote", LIST): (ADD, "_df_remote", "{glob}\t{value}"),
            ("allow", LIST): (ADD, "_df_allow", "{value}"), ("deny", LIST): (ADD, "_df_deny", "{value}"), ("env", "forward"): (ADD, "_df_forward", "{value}"),
            ("ssh", LIST): (ADD, "_df_ssh", "{glob}\t{value}"), ("permissions", LIST): (ADD, "_df_perm", "{glob}\t{value}"), ("gpu", "devices"): (ADD, "_df_gpu_devices", "{glob}\t{value}"),
            **{("net", k + "-port"): (ADD, "_df_net_%s_port" % k, "{value}") for k in ("host", "agent")}, **{("net", k): (SET, "_df_net_" + k.replace("-", "_"), "{value}") for k in ("mode", "retrieve-only", "hosts", "git")},
            **{("conda", k): (SET, "_df_conda_" + k, "{value}") for k in ("name", "prefix", "write", "pkgs", "base")}, **{(n, "mode"): (SET, "_df_%s_mode" % n, "{value}") for n in ("gpu", "seccomp", "briefing", "overlay")},
            ("sandbox", "preset"): (ADD, "_df_preset_by", "{glob}\t{value}"), ("connect", LIST): (ADD, "_df_connect", "{glob}\t{value}"), ("briefing", "file"): (ADD, "_df_briefing_files", "{glob}\t{value}"),
            **{("briefing", k): (ADD, "_df_briefing_" + k, "{glob}\t{value}") for k in ("start", "context", "asking")}}
HEADERS = {"share-memory": lambda glob: (SET, "_df_share_set", "1"), "briefing": lambda glob: (ADD, "_df_briefing_globs", glob)}  # the same, of a section's header alone
NO_ROW = WAS_READ.keys()
NO_BASH = {name for _, name, _ in WAS_READ.values()} | {"_df_env_set", "_df_share_set", "_df_briefing_globs", "_df_hosts_seen", "_df_profile_pairs", "_df_profile_vals", "_df_role_lines", "said"}


def played(steps):
    """The bash variables that STEPS leave, an unset or empty one not there."""
    out = collections.defaultdict(list)
    for do, name, value in steps:
        if do == ADD:
            out[name].append(value)
        else:
            out[name] = [value]
    return {k: v for k, v in out.items() if v != [""] or k not in SCALARS}


SCALARS = {name for do, name, _ in WAS_READ.values() if do == SET} | {"_df_share_set"}


@functools.cache  # the same in every locale
def python_reads(text, view_name, launching=PROFILES):
    """The same, from the policy, its view and the bridge's names, and those of WAS_READ. LAUNCHING: the profiles
    whose sections a launch knows; the engine asks for every installed one's, and bash's own
    reader knew the launching one's alone."""
    own = view_name == "own"
    launch = view_name[:1] == "="
    p = policy.read_own(text) if own else policy.read(text, launching if launch else PROFILES)
    v = p.for_role(view_name[1:]) if launch else p.everyone()
    steps = [(SET, "_df_share_set", "0")]
    for x in v.lines:
        if isinstance(x, Header):
            steps += [(ADD, *step) for step in bridge.of_header(x)]
            if x.says and x.name in HEADERS:
                steps.append(HEADERS[x.name](x.glob))
            if x.name == "remote" and x.says:
                steps.append((ADD, "_df_remote", x.glob + "\t"))
        elif x.section in p.profiles:
            if x.section == ("agent" if own else "claude" if launch else ""):
                steps.append((ADD, "_df_profile_kv", "%s=%s" % (x.key, x.value)))
            steps += [(ADD, "_df_profile_pairs", "%s\t%s" % (x.section, x.key)),
                      (ADD, "_df_profile_vals", "%s\t%s=%s" % (x.section, x.key, x.value))]
        else:
            steps += [(ADD, *step) for step in bridge.of_entry(x, HOME)]
            if (x.section, x.key) in WAS_READ:
                steps += [(SET, WAS_READ[x.section, k][1], "") for k in SECTIONS[x.section].keys[x.key].clears]
                if (x.section, x.key) == ("env", "set"):  # bash had it without its role, too
                    steps.append((ADD, "_df_env_set", x.value))
                do, name, form = WAS_READ[x.section, x.key]
                steps.append((do, name, form.format(glob=x.glob, value=policy.resolved(x, HOME))))
    out = played(steps)
    if asked := "".join(" " + e.value for e in v.entries if (e.section, e.key) == ("net", "hosts")):
        out["_df_hosts_seen"] = [asked]
    out["said"] = [".agent-sandbox: " + x for x in v.notices]
    out["_df_role_lines"] = []
    for x in p.lines:  # those bash kept aside: the table's mark
        if (glob := p.aside(x)) is not None:
            out["_df_role_lines"].append("%s\t%s\t%s" % (glob, x.name if isinstance(x, Header) else x.section.partition(":")[0], x.line.norm))
    if not launch:
        out["the file's role globs"] = list(p.role_globs)
    else:
        out["the profile's"] = ["%s=%s" % (e.key, e.value) for e in v.of_profile("claude")]
        for n, g in SECTIONS.items():
            for k, key in g.keys.items():
                if key.take is Take.ONE:
                    e = v.one(n, k)
                    out["one:%s.%s" % (n, k)] = [] if e is None else [policy.resolved(e, HOME)]
        for k in ("start", "context", "asking"):  # their readers put the role's name in
            out["one:briefing." + k] = [x.replace("{role}", view_name[1:]) for x in out["one:briefing." + k]]
        for n, k in {(n, k) for n, g in SECTIONS.items() for k, key in g.keys.items() if key.take is Take.MANY}:
            out["many:%s.%s" % (n, k)] = [policy.resolved(e, HOME) for e in v.many(n, k)]
        out["hosts asked"] = [asked]
    return {k: x for k, x in out.items() if x and not (x == [""] and (k[:4] == "one:" or k == "hosts asked"))}


def as_bash_has_it(got, view_name):
    """GOT, the dump of a view, with what the picks of the scalars and the lists add to it."""
    out = dict(got)
    if "_df_agent" in out:
        out["_df_agent"] = sorted(out["_df_agent"], key=lambda x: not x.startswith("*\t"))  # stable
    if view_name[:1] != "=":
        return out | ({"the file's role globs": got["_df_role_globs"]} if "_df_role_globs" in got else {})
    out["the profile's"] = got.get("_df_profile_kv", [])
    for (n, k), row in bridge.NAMES.items():
        do, var, form = (ADD, *row[0]) if row else WAS_READ[n, k]
        values = got.get(var, [])
        if SECTIONS[n].keys[k].take is Take.MANY:
            out["many:%s.%s" % (n, k)] = [x if form == "{value}" else x.partition("\t")[2] for x in values]
        elif do == SET:
            out["one:%s.%s" % (n, k)] = values
    out["many:remote."] = [x for x in out["many:remote."] if x]  # its headers are `NAME<TAB>`
    out["hosts asked"] = got.get("_df_hosts_seen", [])
    return {k: x for k, x in out.items() if x}


def differ(tmp_path, files, views=PLAYED, loc="C"):
    """The views that are not one: (name, view, {variable: (bash's, Python's)})."""
    out = []
    for (name, view), got in bash_reads(tmp_path, files, views, loc).items():
        a, b = as_bash_has_it(got, view), python_reads(text_of(files[name]), view)
        # a role's agent is not picked from the variables: test_agent.py; and what no bash reads is in none
        b = {k: v for k, v in b.items() if k[:10] != "one:agent." and k not in NO_BASH | {"hosts asked"} | {"%s:%s.%s" % (how, *row) for how in ("one", "many") for row in NO_ROW}}
        if a != b:
            out.append((name, view, {k: (a.get(k), b.get(k)) for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)}))
    return out


@pytest.fixture(scope="module")
def shipped():
    root = pathlib.Path(ROOT)
    ps = [root / "docs/agent-sandbox.example", *root.glob("models/*/agent-sandbox"), *root.glob("profiles/*/agent-sandbox")]
    assert len(ps) > 4
    return {str(p.relative_to(root)): p.read_bytes() for p in ps}


@pytest.fixture(scope="module")
def files(corpus, shipped):
    return {**{k: v.encode() for k, v in HAND.items()}, **shipped, **corpus, **generated(400)}


def locale_or_skip(loc):
    have = subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.lower().replace("-", "").split()
    if loc != "C" and loc.lower().replace("-", "") not in have:
        pytest.skip("no locale %s here" % loc)


# ---- the reader against the one it replaced -----------------------------------------------


def test_every_view_of_a_file_by_hand_is_what_bash_made_of_it():
    was = json.loads(ANSWERS.read_text())["hand"]
    assert set(was) == set(HAND)
    for name, text in HAND.items():
        for view in VIEWS:
            got = was[name][view]
            got = was[name][got] if isinstance(got, str) else got  # a view equal to another
            assert python_reads(text, view, PROFILES[:1]) == as_bash_has_it(got, view), (name, view)


def test_every_view_of_a_generated_file_is_what_bash_made_of_it():
    # by a digest of the seven views, each as as_bash_has_it has it
    was = json.loads(ANSWERS.read_text())["generated"]
    got = generated(400)
    assert set(was) == set(got)
    bad = []
    for name, data in got.items():
        x = {v: python_reads(text_of(data), v, PROFILES[:1]) for v in VIEWS}
        if hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16] != was[name]:
            bad.append(name)
    assert bad == []


# ---- the bridge: what the engine has is what the policy says --------------------------------


@pytest.mark.parametrize("loc", ["C", "C.UTF-8", "en_US.UTF-8"])
def test_every_view_the_engine_plays_is_the_policys(tmp_path, files, loc):
    locale_or_skip(loc)
    assert differ(tmp_path, files, loc=loc) == []


# What the locale decided when bash read the file, and does not now (#504, T95, each ruled): a
# file, and what it says in every locale.
READINGS = {
    "a wide blank at a line's edge, and in a name, is a blank": (
        "\u3000[share-\u2003memory]\u3000\nx\u3000\n\u2028y z\n", {"_df_share": ["x", "y z"]}),
    "the same on a line with a byte that is not UTF-8": (
        b"[share-memory]\nx\xff\xe3\x80\x80\n", {"_df_share": ["x\udcff"]}),
    "an account's name may have letters of any alphabet": (
        "[agent]\naccount = \u00e9\naccounts = - \u00e9.1\n[agent:p]\naccount = \u03b1\n",
        {"_df_agent": ["*\taccount\t\u00e9", "*\taccounts\t- \u00e9.1", "p\taccount\t\u03b1"]}),
    "a variable's name is ASCII": ("[env]\n\u00e9 = 1\n-\u00e9\nA = 1\n", {"_df_env_set": ["A=1"]}),
    "a remote's name is ASCII": ("[remote:\u00e9]\nhost = a\n", {}),
    "a channel's name is ASCII": ("[channel:\u00e9]\na\n", {}),
}


@pytest.mark.parametrize("loc", ["C", "C.UTF-8", "en_US.UTF-8"])
def test_a_reading_that_the_locale_decided_is_one_in_every_locale(tmp_path, loc):
    locale_or_skip(loc)
    data = {name: text if isinstance(text, bytes) else text.encode() for name, (text, _) in READINGS.items()}
    assert differ(tmp_path, data, loc=loc) == []
    got = bash_reads(tmp_path, data, ["=p"], loc)
    keys = {"_df_share", "_df_agent"}
    assert {n: {k: v for k, v in got[n, "=p"].items() if k in keys} for n in READINGS} == {n: {k: v for k, v in says.items() if k in keys} for n, (_, says) in READINGS.items()}
    assert all(python_reads(text_of(data[n]), "=p").get("_df_env_set") == says.get("_df_env_set") for n, (_, says) in READINGS.items())
    assert not [r for n in READINGS for r in python_reads(text_of(data[n]), "review").get("_df_remote", [])]


def test_a_class_in_a_role_glob_is_ascii():
    text = "[env:[[:alpha:]]]\nX = 1\n"
    for role, held in (("a", True), ("\u00e9", False)):
        assert ("_df_env_set" in python_reads(text, "=" + role)) == held


@pytest.mark.parametrize("glob", ["!(impl-*)", "@(p|q)", "impl-+([0-9])", "a?(b)", "*(a|b)"])
@pytest.mark.parametrize("section", ["deny", "agent", "briefing"])
def test_a_role_glob_with_an_extended_pattern_refuses_the_file(section, glob):
    # bash matched it, and this reader does not: a [deny] under it would deny no one
    text = "[allow]\na.org\n[ %s : %s ]  # c\nx = 1\n" % (section, glob)
    for read in (policy.read, policy.read_own) if section != "agent" else (policy.read,):
        with pytest.raises(core.Refused) as e:
            read(text)
        assert e.value.messages == (".agent-sandbox, line 3, section [%s:%s]: the role glob '%s' uses an extended pattern (@( ), !( ), +( ), ?( ) "
                                    "or *( )), which asb does not support: write it with *, ? and [...]" % (section, glob, glob),)
    # no role glob: the name of a remote, and a header that is refused for another reason
    assert len(policy.read("[remote:@(a)]\n[foo:@(a)]\n[%s:a(b)]\n" % section).lines) == 3


@pytest.mark.parametrize("cut", [b"\xc3", b"\xe6\xbc", b"\xf0\x9f\x98"])
@pytest.mark.parametrize("loc", ["C", "C.UTF-8", "en_US.UTF-8"])
def test_a_line_that_ends_inside_a_character_ends_there(tmp_path, loc, cut):
    # whatever the bash, since T97: the header below is a line of its own
    locale_or_skip(loc)
    data = b"[env]\nA = 1 # caf" + cut + b"\n[share-memory]\nb.org\n"
    got = python_reads(text_of(data), "review")
    assert (got["_df_env_set"], got["_df_share"]) == (["A=1"], ["b.org"])
    was = bash_reads(tmp_path, {"f": data}, ["=p"], loc)["f", "=p"]
    assert was["_df_share"] == ["b.org"]


def test_a_home_with_an_ampersand_is_that_home(tmp_path):
    # which bash 5.2 and newer made /home/a~b (`&` is the text replaced, in ${line/#\~/$HOME})
    home, text = "/home/a&b", "[share-memory]\n~/m\n[conda]\npkgs = ~/p\n"
    v = policy.read(text).everyone()
    assert [policy.resolved(e, home) for e in v.entries] == [home + "/m", home + "/p"]
    got = bash_reads(tmp_path, {"f": text.encode()}, ["=p"], home=home)["f", "=p"]
    assert got["_df_share"] == ["/home/a&b/m"]


# ---- the policy is total -----------------------------------------------------------------


def test_every_line_that_says_something_is_in_the_policy_once_and_in_order(files):
    for name, data in files.items():
        text = text_of(data)
        d = Document.parse(text)
        want = [x for s in d.sections for x in ([] if s.header is None else [s.header]) + list(s.items())]
        for p in (policy.read(text, PROFILES), policy.read(text), policy.read_own(text)):
            assert [x.line for x in p.lines] == want, name
            assert [x.line.number for x in p.lines] == sorted({x.line.number for x in p.lines}), name


def test_a_line_that_is_not_read_says_why():
    p = policy.read("a\n[foo]\nb = 1\n[net]\nc\nmode = none\n@owner = m\n[foo:p]\n[]\nd\n")
    assert [(type(x).__name__, x.line.norm, x.said) for x in p.lines] == [
        ("Unread", "a", ("ignoring 'a' before any [section]",)),
        ("Header", "[foo]", ("ignoring unknown section [foo]",)),
        ("Unread", "b = 1", ()),
        ("Header", "[net]", ()),
        ("Unread", "c", ("[net] expects 'key = value', ignoring: c",)),
        ("Entry", "mode = none", ()),
        ("Header", "[foo:p]", ("[foo:p] -- [foo] does not take a role suffix (sandbox, connect, allow, deny, env, conda, net, gpu, ssh, "
                               "permissions, briefing, serve and agent do); ignoring the section",)),
        ("Header", "[]", ("ignoring unknown section []",)),
        ("Unread", "d", ("ignoring 'd' before any [section]",)),
    ]
    assert [(x.section, x.why) for x in p.lines if isinstance(x, policy.Unread)] == [
        ("", "ignoring 'a' before any [section]"), ("foo", "its section is not read"),
        ("net", "[net] expects 'key = value', ignoring: c"), ("", "ignoring 'd' before any [section]")]


def test_a_header_that_says_something_alone():
    def says(text):
        return [x.line.norm for x in policy.read(text, PROFILES).lines if x.says]

    every = "".join("[%s]\n[%s:shared]\n" % (n, n) for n in SECTIONS)
    assert says(every) == ["[briefing:shared]", "[share-memory]", "[remote:shared]"]
    assert says("[remote:a/b]\n[remote]\n[claude]\n[foo]\n[]\n") == []  # refused, a profile's, and none


# ---- a line whose value is none of its key's ----------------------------------------------

# By hand, and not from the grammar: what each key takes, what it does not, and which of its values close, ask for less or shut off.
WORDS = {
    ("net", "mode"): ("proxy strict open none", "bad None 1 on proxy|strict nonee", "none strict"),
    ("net", "retrieve-only"): ("on off 1 0", "yes true On 2", "on 1"),
    ("net", "hosts"): ("allowlist public", "all none public. 0", "allowlist"),
    ("net", "git"): ("allow fetch refuse", "no off deny 0", "refuse fetch"),
    ("gpu", "mode"): ("on off 1 0", "no none Off", "off 0"),
    ("conda", "base"): ("host sandbox", "none Host conda", "sandbox"),
    ("seccomp", "mode"): ("on off 1 0", "default strict no", "on 1"),
    ("briefing", "mode"): ("on off 1 0", "no none", "off 0"),
    ("overlay", "mode"): ("auto off", "on 0 none Off", "off"),
}
OTHERS = {  # a value of one word or more, of a key that takes one line, or of a list
    ("conda", "name"): (["x", "x.y-1", "-", "..x"], ["a/b", "../o/x", "/x", ".", "..", "x/"]),
    ("allow", LIST): (["a.org", ".a.org", "localhost"], ["a b", "-x", "a..b", "*.a.org", "a.org:1"]),
    ("deny", LIST): (["a.org", ".a.org"], ["http://a.org", "a_b"]),
    ("ssh", LIST): (["h", "me@h", "h_1"], ["-oX=1", "a b", "h:22"]),
    ("permissions", LIST): (["Bash", "Bash(git push:*)"], ["1x", "Bash(", "a b"]),
}
NONE = [(k, bad) for k, (_, bads, _) in WORDS.items() for bad in bads.split()] + [(k, bad) for k, (_, bads) in OTHERS.items() for bad in bads]
FILE_ONLY = ("seccomp", "briefing", "overlay")  # whose lines are for every role


def line(key, value):
    return (value if key[1] == LIST else "%s = %s" % (key[1], value)) + "\n"


def goods(key):
    return WORDS[key][0].split() if key in WORDS else OTHERS[key][0]


def seen(text, role):
    """What a role has of TEXT's lines, where they stand in the order that they apply."""
    v = policy.read(text, PROFILES).for_role(role)
    return [(e.section, e.glob, e.key, e.value) for e in v.entries], [h.glob for h in v.headers]


@pytest.mark.parametrize("key", [*WORDS, *OTHERS])
def test_each_value_that_a_key_takes_is_a_line(key):
    for value in goods(key):
        assert seen("[%s]\n%s" % (key[0], line(key, value)), "p")[0] == [(key[0], "*", key[1], value)]


@pytest.mark.parametrize("key, bad", NONE)
def test_a_line_whose_value_is_none_of_its_keys_is_no_line(key, bad):
    """What each role has with it is what it has without it, wherever it stands: before the others of its section and after them, in a role's section, one that a glob matches or
    the file's, and in one of its own at the end. And it is said why."""
    n, good = key[0], goods(key)
    heads = ["[%s]\n" % n] + ([] if n in FILE_ONLY else ["[%s:p]\n" % n, "[%s:impl-*]\n" % n])
    around = [h + "".join(line(key, v) for v in good[i:] + good[:i]) for i, h in enumerate(heads)]
    for at, h in enumerate(heads):
        for with_it in (h + line(key, bad) + around[at][len(h):], around[at] + line(key, bad)):
            whole = "".join([*around[:at], with_it, *around[at + 1:]])
            for role in ROLES:
                assert seen(whole, role) == seen("".join(around), role), whole
        for role in ROLES:
            assert seen("".join(around) + h + line(key, bad), role)[0] == seen("".join(around), role)[0]
        (x,) = [x for x in policy.read(h + line(key, bad)).lines if not isinstance(x, Header)]
        assert isinstance(x, policy.Unread) and x.said == (x.why,) and bad in x.why and x.why.endswith("ignoring")


# A value that shuts off, asks for less or refuses is a line, whatever else its key takes: the last word of a role's section is the role's.
CLOSES = [(k, v) for k, (_, _, vs) in WORDS.items() for v in vs.split()] + [
    (("conda", "write"), v) for v in ("0", "off", "no", "none", "x", "")] + [(("conda", "name"), ""), (("gpu", "devices"), ""), (("conda", "prefix"), "")]


@pytest.mark.parametrize("key, closes", CLOSES)
def test_a_value_that_closes_is_a_line(key, closes):
    opens = {("conda", "write"): "1", ("conda", "name"): "x", ("conda", "prefix"): "/p", ("gpu", "devices"): "/dev/a"}
    before = goods(key) if key in WORDS else [opens[key]]
    last = "[%s]\n" % key[0] if key[0] in FILE_ONLY else "[%s:p]\n" % key[0]
    for value in before:
        assert policy.read("[%s]\n%s%s%s" % (key[0], line(key, value), last, line(key, closes))).for_role("p").one(*key).value == closes


def test_a_port_that_is_none_and_one_that_closes_are_lines():
    """The first for a launch to refuse."""
    values = ["none", "80", "x", "0.0.0.0:2222", ""]
    for key in ("host-port", "agent-port"):
        v = policy.read("[net]\n" + "".join(line(("net", key), x) for x in values)).for_role("p")
        assert [e.value for e in v.many("net", key)] == values


@pytest.mark.parametrize("key", WORDS)
def test_an_empty_value_is_a_line_and_the_keys_default(key):
    v = policy.read("[%s]\n%s%s" % (key[0], line(key, goods(key)[0]), line(key, ""))).for_role("p")
    assert v.one(*key).value == "" and v.notices == ()


def test_a_name_that_is_none_leaves_the_prefix():
    v = policy.read("[conda]\nprefix = /p\nname = a/b\n").for_role("p")
    assert v.one("conda", "prefix").value == "/p" and v.one("conda", "name") is None


@pytest.mark.parametrize("key, bad", NONE)
def test_a_profiles_own_file_keeps_such_a_line_for_its_contract(key, bad):
    text = "[%s]\n%s" % (key[0], line(key, bad))
    v = policy.read_own(text).unsuffixed()
    assert [(e.key, e.value) for e in v.entries] == [(key[1], bad)] and v.notices == ()


# ---- a view, asked ------------------------------------------------------------------------


@pytest.mark.parametrize("section, key", [("net", "moed"), ("nte", "mode"), ("net", LIST), ("allow", "x"), ("claude", "x")])
def test_a_key_the_table_does_not_have_raises(section, key):
    v = policy.read("[claude]\nx = 1\n", PROFILES).for_role("p")
    for ask in (v.one, v.many):
        with pytest.raises(KeyError):
            ask(section, key)


def test_no_line_holds_and_a_line_that_says_none_are_one_answer():
    def one(text, key):
        e = policy.read("[conda]\n" + text).for_role("p").one("conda", key)
        return None if e is None else e.value

    assert one("", "prefix") is None and one("prefix = /p\nprefix = -\n", "prefix") is None
    assert one("name = a\nprefix = -\n", "name") is None and one("prefix = /p\nname = a\n", "prefix") is None
    assert one("prefix = -\nname = -\n", "name") == "-" and one("prefix =\n", "prefix") == ""


def test_one_and_many_are_not_asked_for_each_other():
    v = policy.read("[net]\nmode = none\nhost-port = 1\n").for_role("p")
    with pytest.raises(KeyError):
        v.one("net", "host-port")
    with pytest.raises(KeyError):
        v.many("net", "mode")
    assert v.one("net", "mode").value == "none" and [e.value for e in v.many("net", "host-port")] == ["1"]


def test_a_profile_s_own_section_is_asked_by_its_name():
    text = "[claude]\nx = 1\n[agent]\ncommand = c\n"
    v = policy.read(text, PROFILES).everyone()
    assert [(e.key, e.value) for e in v.of_profile("claude")] == [("x", "1")] and v.of_profile("sshd") == ()
    with pytest.raises(KeyError):
        v.of_profile("agent")
    own = policy.read_own(text).everyone()
    assert [(e.key, e.value) for e in own.of_profile("agent")] == [("command", "c")]
    with pytest.raises(KeyError):  # the engine's [agent], which that file has not
        own.one("agent", "command")


def test_a_profile_named_as_a_section_of_the_engine_s_does_not_take_it():
    v = policy.read("[net]\nmode = none\nfoo = 1\n", ["net"]).everyone()
    assert v.one("net", "mode").value == "none" and v.notices == ("ignoring unknown [net] key 'foo'",)


def test_the_roles_a_file_names():
    p = policy.read("[net:p]\n[agent:q-*]\n[remote:h]\n[foo:r]\n[briefing]\n[net:p]\n[briefing:]\n[env:*]\n")
    assert p.role_globs == ("p", "q-*", "p", "", "*")
    assert [(h.name, h.suffix) for h in p.for_role("p").headers] == [
        ("net", "p"), ("remote", "h"), ("briefing", None), ("net", "p"), ("env", "*")]


# ---- the names a file may give, and the words of a message --------------------------------


def test_an_account_s_name():
    good = ["a", "1", "a.b_c-d", "\u00e9", "\u6f22\u5b57", "n" * 200, "\u0661x"]
    bad = ["", "-", ".a", "_a", "-a", "a b", "a/b", "a\u3000b", "a\n", "\udcff", "a\udcff", "n" * 201, "\u20ac"]
    assert [x for x in good if not policy.account_name_ok(x)] == [] and [x for x in bad if policy.account_name_ok(x)] == []


# ---- the bridge: names, and no rule ---------------------------------------------------------


def test_the_bridge_names_every_key_and_every_variable_of_the_parse():
    assert set(bridge.NAMES) == {(n, k) for n, g in SECTIONS.items() for k in g.keys}
    names = {name for row in bridge.NAMES.values() for name, _ in row} | {"_df_role_globs", "_df_profile_kv"}
    assert {key for key, row in bridge.NAMES.items() if not row} == NO_ROW
    with open(ENGINE, encoding="utf-8") as fh:
        text = fh.read()
    declared = set(re.findall(r"\b(_df_\w+)=", text))
    assert set(re.search(r'(?s)\n_as_file_names="(.*?)"', text)[1].split()) == names  # what an answer may set of the file: these, and no other
    # what is said of the file, not in it
    of_the_file = {"_df_from_keeper", "_df_rn", "_df_standing"}
    assert declared - names - of_the_file == set() and names <= declared


def test_no_code_of_the_bridge_names_a_section_or_a_key():
    words = {w for n, g in SECTIONS.items() for w in (n, *g.keys)} - {LIST}
    with open(bridge.__file__, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    fns = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    assert {"of_header", "of_entry"} <= {f.name for f in fns}
    said = [(f.name, c.value) for f in fns for c in ast.walk(f) if isinstance(c, ast.Constant) and c.value in words]
    asked = [f.name for f in fns for c in ast.walk(f) if isinstance(c, ast.Name) and c.id == "LIST"]
    assert said == [] and asked == []
