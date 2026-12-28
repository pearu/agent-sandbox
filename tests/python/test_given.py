"""What each channel and path is given (agent_sandbox/launch/given.py, #504, Stage 5a), by the clauses of its spec: R, the preset; O, how copy-on-write is made; K, the order of what is said; M, [share-memory];
F, the role's own policy, and what it is briefed from; G, a login that is lacking; V, what is said. One line of [connect] is test_connect.py's.

BY CLAUSE, by hand. BY WHOLE INPUTS drawn from every place where a word may stand, for this role, for others and for all: what holds of each, whatever a table says. BESIDE THE RECORD: given_answers.json,
what the engine did with lines like these before."""

import collections
import json
import os
import pathlib
import random

import pytest

from agent_sandbox.core import Refused, line, policy
from agent_sandbox.core.connect import Bad, Outside, Store, declared
from agent_sandbox.core.contract import MODES, Channel, Path
from agent_sandbox.launch import given
from agent_sandbox.launch.given import Briefed, Given
from agent_sandbox.launch.reach import Word
from agent_sandbox.trust.notes import REFUSED, Facts, notes
from given_harness import LETTERS, Place, slug
from test_connect import Place as Lines


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    """One for the tests that change nothing of it."""
    return Place(tmp_path_factory.mktemp("given"))


@pytest.fixture
def own(tmp_path):
    return Place(tmp_path)


def refused(place, status, says, *args, **kw):
    with pytest.raises(Refused) as e:
        place.given(*args, **kw)
    assert e.value.status == status and place.shown("\n".join(e.value.messages)).startswith(says), e.value.messages


def loud(r):
    return [text for always, text in r.said if always]


OWN = Given("read-only", where="built in, #143", written="./.agent-sandbox")


# ---- R, the preset; O, how copy-on-write is made ----

def test_r1_the_lines_preset_then_the_variables_then_the_files_for_the_role(place):
    file = "[sandbox]\npreset = shared\n[sandbox:a]\npreset = isolated\n[sandbox:b]\npreset =\n"
    at = lambda *args, **kw: place.given(*args, **kw).preset  # noqa: E731
    assert at(file, "--preset", "inherit", PRESET="shared") == ("inherit", "--preset") and at(file, PRESET="shared") == ("shared", "AGENT_SANDBOX_PRESET")
    assert at(file, PRESET="") == ("isolated", ".agent-sandbox [sandbox:a] preset") and at(file, role="c") == ("shared", ".agent-sandbox [sandbox] preset")
    assert at(file, role="b") == at() == at("") == ("inherit", "")


@pytest.mark.parametrize("word, says", [("bad", "unknown preset 'bad' (isolated|inherit|shared|native|none)"), ("native", "'native' turns this sandbox's state isolation off entirely"), ("none", "'none' runs the agent with no sandbox at all"), ("Shared", "unknown preset 'Shared'")])
def test_r2_a_preset_that_is_none_or_the_lines_alone(place, word, says):
    refused(place, 2, "preset (AGENT_SANDBOX_PRESET): " + says, PRESET=word)
    refused(place, 1, "preset (.agent-sandbox [sandbox] preset): " + says, "[sandbox]\npreset = %s\n" % word)
    if word[0] not in "n":
        refused(place, 2, "preset (--preset): " + says, None, "--preset", word)
    assert place.given("[sandbox]\npreset = %s\n" % word, "--preset", "shared").preset.value == "shared"  # which nobody asks


def test_r3_a_channels_mode_is_the_profiles_word_for_the_preset_else_the_presets(place):
    modes = {p: "".join(LETTERS[g.mode] for k, g in place.given(None, "--preset", p).each.items() if k != "project") for p in ("isolated", "inherit", "shared", "native")}
    assert modes == {"isolated": "o" * 16, "inherit": "wwwwwwsooooooswo", "shared": "WWWWWWsooWWoWWWo", "native": "W" * 16}
    assert list(place.given().each) == [c.name for c in place.contracts["claude"].channels] + ["project"] and place.given().each["project"] == Given("read-write", written="project")
    assert place.given(profile="sshd").each == {"project": Given("read-write", written="project")}


def test_r4_native_is_said(place):
    r = place.given(None, "--preset", "native")
    assert [t[:42] for t in loud(r)] == ["preset native: state isolation is OFF -- ev"[:42]] and loud(place.given()) == []


def test_o_how_copy_on_write_is_made(place):
    at = lambda *args, **kw: place.given(*args, **kw).overlay  # noqa: E731
    file = "[overlay]\nmode = off\n"
    assert at() == Word("auto") == at("[overlay]\nmode = bad\n") and at(file) == ("off", ".agent-sandbox [overlay] mode") == at(file, OVERLAY="") == at(file + "mode = bad\n")
    assert at(file, OVERLAY="auto") == ("auto", "AGENT_SANDBOX_OVERLAY") and at(file, "--overlay", "auto", OVERLAY="off") == ("auto", "--overlay")
    refused(place, 2, "overlay (AGENT_SANDBOX_OVERLAY): unknown mode 'bad' (auto|off)", file, OVERLAY="bad")
    refused(place, 2, "overlay (--overlay): unknown mode 'on' (auto|off)", file, "--overlay", "on", OVERLAY="off")


# ---- K, the order ----

SAYERS = [("[connect:a]", ".agent-sandbox [connect:a]"), ("[connect]", ".agent-sandbox [connect]"), ("AGENT_SANDBOX_CONNECT", "AGENT_SANDBOX_CONNECT"), ("--connect", "--connect")]


@pytest.mark.parametrize("key", ["skills", "project", "~/d/", "memory"])
def test_k_the_last_word_for_a_key_holds(place, key):
    """The file's, in the file's order, whichever of them is for some roles; then the variable's; then the line's."""
    words = ["read-only", "copy-on-write", "read-only", "copy-on-write"]
    for n in range(1, 5):
        file = "".join("%s\n%s = %s\n" % (SAYERS[i][0], key, words[i]) for i in range(min(n, 2)))
        r = place.given(file, *(["--connect", "%s = own" % key if key != "project" else "project = read-only", "--connect", "%s = %s" % (key, words[3])] if n == 4 else []), **({"CONNECT": "%s = read-write; ; %s = %s;" % (key, key, words[2])} if n >= 3 else {}))
        g = r.each[str(place.home / "d") if "/" in key else key]
        assert (g.mode, g.where, g.written) == (words[n - 1], SAYERS[n - 1][1], key)


def test_k_a_later_word_takes_the_whole_of_the_earlier_ones_place(place):
    d, o = str(place.home / "d"), str(place.home / "o")
    r = place.given("[connect]\n~/d/ = copy outside:~/o run-scoped\nskills = copy sandbox:@b run-scoped\n[connect:b]\nskills = read-write\n", CONNECT="~/x/../d = read-only")
    assert r.each[d] == Given("read-only", where="AGENT_SANDBOX_CONNECT", written="~/x/../d")
    assert r.each["skills"] == Given("copy", Store(str(place.project), "b", "sandbox:@b"), "run-scoped", ".agent-sandbox [connect]", "skills")
    assert place.given("[connect]\n~/d/ = copy outside:~/o run-scoped\n").each[d] == Given("copy", Outside(o), "run-scoped", ".agent-sandbox [connect]", "~/d/", True)


def test_k_a_line_that_is_not_understood_refuses_the_launch(place):
    """Even one that a later line would replace; and it is said where it stands."""
    refused(place, 1, "connect (.agent-sandbox [connect:a]): unknown mode 'bad' for 'skills'", "[connect:a]\nskills = bad\n", "--connect", "skills = own")
    refused(place, 1, "connect (AGENT_SANDBOX_CONNECT): expected 'channel = mode [source] [scope]', got 'skills'", CONNECT="agents = own; skills")
    refused(place, 1, "connect (--connect): profile 'claude' has no channel 'nosuch'", None, "--connect", "nosuch = own")
    assert place.given("[connect:b]\nskills = bad\n").each == place.given("").each


# ---- M, [share-memory] ----

def shared(place, name, project=None):
    """What a share of the project NAME of the home gives."""
    path = str(place.home / name)
    return {str(place.memory(name)): Given("read-only", Store(os.path.realpath(path), "default", "sandbox:" + path), "", ".agent-sandbox [share-memory]", "{base}/projects/{slug:%s}/memory/" % path, True)}


def of_shares(r):
    return {k: g for k, g in r.each.items() if "share-memory" in g.where}


def test_m_every_project(place):
    assert of_shares(place.given("[share-memory]\nall\n")) == {"projects": Given("read-write", where=".agent-sandbox [share-memory]", written="projects")}
    assert place.given("[share-memory]\nall\n[connect]\nprojects = own\n").each["projects"].mode == "own"
    refused(place, 1, "connect (.agent-sandbox [share-memory]): 'all' is every project's memory, so it stands alone", "[share-memory]\nall\n~/p2\n")


@pytest.mark.parametrize("name", ["p2", "p 4", "p=5", "p@v", "nosuch"])
def test_m_a_project_is_its_memory_as_its_role_default_has_it(place, name):
    """A value, whatever is in its path: absolute, of the home, or of this project."""
    want = shared(place, name)
    for written in "~/" + name, "%H/" + name + "/", "../home/" + name:
        assert of_shares(place.given("[share-memory]\n%s\n" % written)) == want


def test_m_a_project_by_a_link_is_the_one_that_it_leads_to(place):
    (key, g), = of_shares(place.given("[share-memory]\n~/l-p2\n")).items()
    assert key == str(place.memory("p2")) and g.source == Store(str(place.home / "p2"), "default", "sandbox:%s/l-p2" % place.home)


def test_m_this_project_and_a_line_with_nothing_to_share(place):
    for text in "[share-memory]\n", "[share-memory]\n%J\n", "[share-memory]\n~/l-proj\n.\n", "[share-memory]\n~/../pro*\n":
        r = place.given(text, there=False)
        assert r.each == place.given().each
    refused(place, 1, "connect (.agent-sandbox [share-memory]): '~x/p': only '~' and '~/' are expanded", "[share-memory]\n~x/p\n")


def test_m_a_pattern_is_each_project_with_a_memory(own):
    """By its role `default`, or natively where that was never launched; one that matches none is said."""
    text = "[share-memory]\n~/ps/*\n"
    r = own.given(text)
    assert of_shares(r) == shared(own, "ps/one") | shared(own, "ps/two") and loud(r) == []
    r = own.given("[share-memory]\n~/ps/n*\n../home/ps/o?e\n")
    assert of_shares(r) == shared(own, "ps/one") and loud(r) == ["share-memory: pattern '~/ps/n*' matched no project with memory"]
    store = own.home / "kept"
    store.mkdir()
    own.stored(own.home / "ps/none", "default", ("own", own.memory("ps/none"), store))
    own.stored(own.home / "ps/one", "default", ("own", own.memory("ps/one"), own.home / "gone"))
    own.stored(own.home / "ps/two", "default", ("copy-on-write", own.memory("ps/two"), "-"))
    assert of_shares(own.given(text)) == shared(own, "ps/none")


def test_m_a_profile_without_the_channel_shares_nothing_and_says_so(place):
    got = [loud(place.given("[share-memory]\n%s" % x, profile="sshd")) for x in ("all\n", "~/p2\n", "")]
    assert got == [["share-memory: profile 'sshd' has no 'projects' channel; 'all' is ignored"], ["share-memory: profile 'sshd' has no per-project 'memory' channel; the shares are ignored"], []]


def test_m_a_project_that_the_profile_has_no_name_for(place):
    of = place.of(slug=lambda path: "" if path.endswith("p2") else "x")
    refused(place, 1, "connect (.agent-sandbox [share-memory]): profile 'claude' gave no usable slug for %H/p2", "[share-memory]\n~/p2\n", of=of)


# ---- F, the role's own policy ----

ROLES = ("%J/.asb/roles/a.md", "%J/.asb/roles/a.addendum.md")


def test_f_the_projects_file_and_what_the_role_is_briefed_from_are_read_only(place):
    dot = str(place.project / ".agent-sandbox")
    r = place.given("[briefing:a]\n", purpose=ROLES)
    files = [place.filled(f) for f in ROLES]
    assert {k: g for k, g in r.each.items() if "built in" in g.where} == {dot: OWN, **{f: Given("read-only", where="built in, #222", written=f) for f in files}}
    assert dot not in place.given().each and place.given(there=True).each[dot] == OWN
    r = place.given("[briefing:a]\n", "--preset", "native", purpose=ROLES)
    assert not {dot, *files} & set(r.each) and r.briefed.file == files[0]


@pytest.mark.parametrize("name, why", [("./.agent-sandbox", "the sandbox's own policy file is never the agent's to write (#143)"), (".asb/roles/a.md", "a role's purpose file and its addenda are part of its approved policy (#222, #353)"),
                                       (".asb/roles/a.addendum.md", "a role's purpose file")])
def test_f_a_word_of_the_users_holds_for_them_but_read_write(place, name, why):
    file = "[briefing:a]\n[connect]\n%s = " % name
    key = os.path.normpath(place.project / name)
    for preset in ("inherit", "native"):
        for mode in MODES[:-1]:
            assert place.given(file + mode + "\n", "--preset", preset, purpose=ROLES).each[key] == Given(mode, where=".agent-sandbox [connect]", written=name)
        refused(place, 1, "connect (.agent-sandbox [connect]): '%s = read-write' is refused: %s" % (name, why), file + "read-write\n", "--preset", preset, purpose=ROLES)


def test_f_a_purpose_file_in_a_protected_place_is_not_bound(place):
    refused(place, 1, "connect (built in, #222): refusing '%H/.ssh/id' ('%H/.ssh/id' is inside the secret store", "[briefing:a]\nfile = ~/.ssh/id\n", purpose=["%H/.ssh/id"])


@pytest.mark.parametrize("file, role, want", [
    ("", "a", None), ("[briefing]\nmode = on\n", "a", None), ("[briefing:b]\n", "a", None),
    ("[briefing:a]\n", "a", (".asb/roles/a.md", ["a"])), ("[briefing:a-*]\n", "a-1", (".asb/roles/a-1.md", ["a", "a-1"])), ("[briefing:a?1]\n", "a-1", (".asb/roles/a-1.md", ["a-1"])),
    ("[briefing]\nfile = r/{role}/{role}.md\n", "a-1", ("r/a-1/a-1.md", ["a-1"])), ("[briefing]\nfile = x.md\n[briefing:a-*]\n", "a-1", ("x.md", ["a", "a-1"])),
    ("[briefing:a-*]\nfile = y.md\n[briefing]\nfile = x.md\n", "a-1", ("x.md", ["a", "a-1"])), ("[briefing:a-*]\nfile = y.md\n[briefing:a-1]\nfile = ~/z.md\n", "a-1", ("~/z.md", ["a-1"])),
    ("[briefing:a-1]\n[briefing:a-*]\n", "a-1", (".asb/roles/a-1.md", ["a", "a-1"]))])
def test_f_what_a_role_is_briefed_from(place, file, role, want):
    """The last `file` of its sections; then the addenda beside it of the name that the last section gives, and the role's own, each where it is there."""
    at = lambda x: place.filled(x.replace("~", "%H", 1) if x[0] == "~" else "%J/" + x)  # noqa: E731
    beside = [os.path.join(os.path.dirname(want[0]), n + ".addendum.md") for n in want[1]] if want else []
    purpose = [at(x) for x in ([want[0], *beside] if want else [])]
    r = place.given(file, role=role, purpose=purpose)
    assert r.briefed == (Briefed(purpose[0], want[0], tuple((at(x), x) for x in beside)) if want else None)
    if want:
        assert place.given(file, role=role, purpose=purpose[:1]).briefed.addenda == ()
        refused(place, 1, "role '%s' is briefed from '%s' ([briefing]), which does not exist." % (role, want[0]), file, role=role)


def test_f_a_line_that_starts_no_session_is_briefed_from_nothing(place):
    view = policy.read("[briefing:a]\n").for_role("a")
    r = given.given(line.read(["claude"], line.Host("asb", {}, lambda w: True, lambda f: True, list)), view, given.Host(place.of(), {}))
    assert r.briefed is None


# ---- G, a login; V, what is said ----

def test_g_a_login_that_the_channels_source_lacks(own):
    note = ["gh: gh is not logged in: run `gh auth login` on the host; a running role sees it at once"]
    (own.home / "o/gh").mkdir()
    (own.home / "o/gh/hosts.yml").write_text("x")
    store = own.home / "kept"
    store.mkdir()
    own.stored(own.project, "b", ("own", own.home / ".config/gh", store))
    own.stored(own.project, "c", ("copy-on-write", own.home / ".config/gh", "-"))
    lacks = lambda *args, **kw: list(own.given(*args, **kw).lacking)  # noqa: E731
    assert lacks() == lacks(None, "--connect", "gh = own run-scoped") == lacks(None, "--preset", "native") == lacks(None, "--connect", "gh = copy outside:~/o/gh") == []
    for source in ("", "outside:~/o", "sandbox:@b", "sandbox:@d"):
        assert lacks(None, "--connect", "gh = read-only " + source) == note
    assert lacks(None, "--connect", "gh = copy sandbox:@c") == []  # which the bind refuses
    (store / "hosts.yml").write_text("x")
    assert lacks(None, "--connect", "gh = read-only sandbox:@b") == []
    (own.home / ".config/gh/hosts.yml").write_text("x")
    assert lacks(None, "--connect", "gh = read-only") == lacks(None, "--connect", "gh = read-only sandbox:@d") == []


def test_v_what_differs_from_the_preset_is_said_with_verbose(place):
    r = place.given("[share-memory]\n~/p2\n[connect]\ngh = read-only outside:~/o\nskills = copy run-scoped sandbox:@b\n", "--connect", "project = read-only", "--connect", "gh = read-only native")
    assert loud(r) == [] and [place.shown(t) for _, t in r.said] == [
        "connect: preset inherit (copy-on-write, for a channel of which the profile says no other)", "connect: skills = copy sandbox:@b run-scoped (.agent-sandbox [connect])", "connect: gh = read-only (--connect)", "connect: project = read-only (--connect)",
        "connect: {base}/projects/{slug:%H/p2}/memory/ = read-only sandbox:%H/p2 (.agent-sandbox [share-memory])"]
    assert place.given(None, "--connect", "gh = copy outside:~/o").said[-1] == (False, "connect: gh = copy outside:~/o (--connect)")


# ---- over whole inputs ----

KEYS = ["skills", "gh", "config", "memory", "projects", "project", "~/d/", "~/d", "./sub/", "{base}/skills/", "./.agent-sandbox", ".asb/roles/a.md", "~/.ssh/", "~/l-o/", "nosuch", "~/"]
SOURCES = ["", "", "", "native", "outside:~/o", "outside:~/.ssh", "sandbox:@b", "sandbox:@a", "sandbox:~/p2", "bogus"]
HEADS = ["[connect]", "[connect:a]", "[connect:b]", "[connect:?]", "[connect:a*]"]
MINE = {"[connect]", "[connect:a]", "[connect:?]", "[connect:a*]"}


def whole(rng):
    """A whole input: the preset by any of its places, shares, and lines of [connect] in each: (what `Place.given` is asked; every line that is this role's, in the one order)."""
    def text():
        key = rng.choice(KEYS)
        return "%s = %s" % (key, " ".join(filter(None, (rng.choice([*MODES] * 3 + ["bad"]), rng.choice(SOURCES) if rng.random() < 0.4 else "", rng.choice(["run-scoped", "join-scoped", ""]) if rng.random() < 0.2 else ""))))
    file, said = "[briefing:a]\n", []
    if rng.random() < 0.3:
        file += "[sandbox%s]\npreset = %s\n" % (rng.choice(["", ":a", ":b"]), rng.choice(["isolated", "shared", "inherit", "native", "none", "bad"] if rng.random() < 0.3 else ["isolated", "shared"]))
    if rng.random() < 0.3:
        file += "[share-memory]\n%s\n" % rng.choice(["all", "~/p2", "~/ps/*", ""])
    for _ in range(rng.randrange(4)):
        head, x = rng.choice(HEADS), text()
        file += "%s\n%s\n" % (head, x)
        said += [(".agent-sandbox " + head, x)] * (head in MINE)
    variable, flags = [text() for _ in range(rng.randrange(3))], [text() for _ in range(rng.randrange(3))]
    said += [("AGENT_SANDBOX_CONNECT", x) for x in variable] + [("--connect", x) for x in flags]
    env = {"CONNECT": rng.choice([";", " ; ", ";;"]).join(variable)} if variable else {}
    if rng.random() < 0.2:
        env["PRESET"] = rng.choice(["isolated", "shared", "native", ""])
    words = [w for x in flags for w in ("--connect", x)] + (["--preset", rng.choice(["isolated", "native", "shared"])] if rng.random() < 0.2 else [])
    return file, words, env, said


@pytest.fixture(scope="module")
def inputs(place):
    """4,000 of them, each with what it is given, or why it is refused."""
    rng, out = random.Random(112), []
    for _ in range(4000):
        file, words, env, said = whole(rng)
        try:
            got = place.given(file, *words, purpose=ROLES, **env)
        except Refused as e:
            got = e
        out.append((file, words, env, said, got))
    return out


@pytest.fixture(scope="module")
def taken(inputs):
    some = [x for x in inputs if not isinstance(x[-1], Refused)]
    assert 800 < len(some) < 3400
    return some


def test_a_key_has_one_mode_and_it_is_the_last_one_said_for_it(place, taken):
    """Of the lines for this role, in the one order; and where no line says one, [share-memory]'s, the preset's, or that of the role's own policy."""
    n = 0
    for _, _, _, said, r in taken:
        last = {}
        for where, x in said:
            key, _, rest = x.partition(" = ")
            at = place.of()._replace(role="a")
            last[key if "/" not in key else declared(x, at).key] = (where, rest.split()[0])
        for key, g in r.each.items():
            if key in last:
                n += 1
                assert (g.where, g.mode) == last[key]
            else:
                assert g.where in ("", ".agent-sandbox [share-memory]") or g.where.startswith(("preset ", "built in"))
        assert not set(last) - set(r.each)
    assert n > 1000


def test_a_line_that_is_not_understood_is_a_refusal_and_never_a_wider_mode(place, inputs):
    """One bad line of this role's refuses, whatever stands beside it; and nothing but this role's lines, its preset and its own policy ever does."""
    refusals = collections.Counter()
    for _, words, env, said, r in inputs:
        def bad(x):
            try:
                return not declared(x, place.of())
            except Bad:
                return True
        preset = next((w for w in (words[words.index("--preset") + 1] if "--preset" in words else "", env.get("PRESET", "")) if w), None)
        a_bad_line = any(bad(x) for _, x in said)
        assert not a_bad_line or isinstance(r, Refused)
        if isinstance(r, Refused):
            why = r.messages[0]
            refusals[why.partition(" (")[0]] += 1
            assert a_bad_line or why.startswith("preset (") or "= read-write' is refused: " in why
        else:
            assert r.preset.value != "native" or preset == "native" and "--preset" in words
    assert set(refusals) == {"connect", "preset"} and min(refusals.values()) > 20


def test_another_roles_lines_change_nothing(place, inputs):
    """Those of [connect:b], for the role a."""
    n = 0
    for file, words, env, _, r in inputs:
        if "[connect:b]" in file:
            left = "\n".join(x for x in file.replace("[connect:b]\n", "[connect:b] ").split("\n") if not x.startswith("[connect:b]")) + "\n"
            try:
                again = place.given(left, *words, purpose=ROLES, **env)
            except Refused as e:
                assert isinstance(r, Refused) and e.messages == r.messages
                continue
            n += 1
            assert again == r
    assert n > 100


def test_nothing_protected_is_given_and_no_policy_or_store_is_written(place, taken):
    h, seen = str(place.home), collections.Counter()
    policies = [str(place.project / ".agent-sandbox"), *map(place.filled, ROLES)]
    for _, _, _, _, r in taken:
        for key, g in r.each.items():
            for path in filter(None, ("/" in key and key, isinstance(g.source, Outside) and g.source.path)):
                for p in (path, os.path.realpath(path)):
                    assert not (h + "/").startswith(p.rstrip("/") + "/") and not (p + "/").startswith(h + "/.ssh/") and p not in (h + "/.claude", str(place.project))
            if isinstance(g.source, Store):
                seen["store"] += 1
                assert g.mode in ("read-only", "copy", "seed-only") and (g.source.project, g.source.role) != (str(place.project), "a")
        for p in policies:
            assert p not in r.each or r.each[p].mode != "read-write"
            assert p in r.each or r.preset.value == "native"
            seen["policy"] += 1
    assert min(seen.values()) > 100


def test_the_review_says_of_a_line_what_the_launch_does(place, inputs):
    """`refused`, in the launch's words, of each line that refuses it by itself, and of no other. That the role's own policy is `read-write` is not a line's to say, and the review has no word of it yet."""
    lines = {x for _, _, _, said, _ in inputs for _, x in said if not x.startswith(("./.agent-sandbox", ".asb/"))}
    of = place.of()
    facts = Facts(of.project, of.guard.home, of.guard.state, of.guard.root, place.contracts, lambda directory, function, *args: slug(*args), chosen="claude")
    n = 0
    for x in lines:
        file = "[connect:a]\n%s\n" % x
        refusals = [t.text for t in notes(policy.read(file), facts) if t.kind == REFUSED]
        try:
            place.given(file)
        except Refused as e:
            n += 1
            assert refusals == ["connect: '%s': %s (profile claude); a launch refuses the line." % (x, e.messages[0].removeprefix("connect (.agent-sandbox [connect:a]): ").removesuffix("."))]
        else:
            assert refusals == []
    assert 200 < n < len(lines) - 200


# ---- beside the record ----

ANSWERS = json.loads(pathlib.Path(__file__).with_name("given_answers.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("n", range(len(ANSWERS)))
def test_what_the_engine_did(place, n):
    """[the line's words, the file, asb's variables, the role's purpose files, is it --check's; the status, what is said, what is given]"""
    words, file, env, files, check, *was = ANSWERS[n]
    try:
        r = place.given(file, *words, purpose=files, **env)
    except Refused as e:
        assert [e.status, [place.shown("\n".join(e.messages))], []] == was
        return
    said = [place.shown(t).partition(" --")[0] if t.startswith("preset native") else place.shown(t) for t in loud(r)] + list(r.lacking)
    rows = place.rows(r, check)
    assert [0, said, rows if check else [rows[0], *sorted(rows[1:]), "overlay " + r.overlay.value]] == was


# ---- the lines that change nothing ----

@pytest.fixture(scope="module")
def idle(tmp_path_factory):
    """idle(FILE): what is said of its lines, for the role a, under a preset that moves channel `one` alone by the profile's word."""
    place = Lines(tmp_path_factory.mktemp("given"))
    c = place.contract
    moved = tuple(Channel(x.name, x.paths, modes=(("inherit", "own"),)) if x.name == "one" else x for x in c.channels)
    of = place.of._replace(contract=type(c)(c.name, c.directory, base=c.base, accounts=c.accounts, channels=(*moved, Channel("projects", (Path("dir", "/p", "/p"),)))))

    def ask(text, preset="inherit"):
        return list(given.idle(policy.read(text), of, preset))
    return ask


def test_a_line_that_a_later_one_of_its_section_replaces(idle):
    """For whichever role; a path by its place, and a channel however it is written."""
    assert idle("[connect]\ntwo = own\ntwo = copy\n") == ["[connect] two: set twice; the earlier 'two = own' never applies"]
    assert idle("[connect:b]\n~/d/ = own\n[connect]\n~/d = own\n[connect:b]\n~/x/../d = read-only  native\n[connect:b]\n~/d = read-only\n") == ["[connect:b] ~/d: set twice; the earlier '~/d/ = own' never applies"]
    assert idle("[connect]\nt wo = own\ntwo = read-only outside:~/o\ntwo=copy\ntwo = own run-scoped\n") == ["[connect] two: set twice; the earlier 'two = own' never applies", "[connect] two: set twice; the earlier 'two = copy' never applies"]
    assert idle("[connect]\ntwo = own\n[connect:a]\ntwo = copy\n") == []


def test_a_line_that_says_what_the_preset_gives(idle):
    said = "%s %s = %s: already preset %s's rung for %s; the line does nothing"
    assert idle("[connect:a]\ntwo = copy-on-write\none = own\n") == [said % ("[connect:a]", "two", "copy-on-write", "inherit", "two"), said % ("[connect:a]", "one", "own", "inherit", "one")]
    assert idle("[connect:b]\ntwo = own\n[connect:a]\ntwo = copy-on-write\n") == [said % ("[connect:a]", "two", "copy-on-write", "inherit", "two")]  # the other is not this role's
    assert idle("[connect]\none = own\n", "isolated") == [said % ("[connect]", "one", "own", "isolated", "one")] and idle("[connect]\none = own\n", "shared") == []


@pytest.mark.parametrize("text", ["[connect]\ntwo = own\n", "[connect:b]\ntwo = copy-on-write\n", "[connect:b]\ntwo = copy-on-write\n[connect:a]\ntwo = own\n", "[connect]\ntwo = own\n[connect:a]\ntwo = copy-on-write\n", "[connect]\ntwo = copy-on-write run-scoped\n", "[connect]\nmine = copy-on-write outside:~/o\n",
                                  "[connect]\nproject = copy-on-write\n~/d = copy-on-write\n", "[connect]\nprojects = copy-on-write\n[share-memory]\nall\n", "[connect]\nnosuch = own\n", ""])
def test_a_line_that_changes_something(idle, text):
    """Another mode than the preset's, a scope or a source; another role's; one that takes the place of an earlier line, or of what [share-memory] says; and what has no preset."""
    assert idle(text) == []


@pytest.mark.parametrize("share", ["~/p9", "~/p9*"])
@pytest.mark.parametrize("to, says", [(".ssh", "is the secret store"), (".", "it would cover all of"), (".local/state/agent-sandbox/x", "is inside the sandbox's own control plane")])
def test_m_a_projects_memory_is_judged_by_where_it_leads(own, share, to, says):
    """As a line of [connect] for it would be."""
    (own.home / "p9").mkdir()
    (own.home / to).mkdir(parents=True, exist_ok=True)
    own.memory("p9").parent.mkdir(parents=True)
    own.memory("p9").symlink_to(own.home / to)
    with pytest.raises(Refused) as e:
        own.given("[share-memory]\n%s\n" % share)
    assert e.value.status == 1 and e.value.messages[-1].startswith("connect (.agent-sandbox [share-memory]): refusing '{base}/projects/{slug:") and says in e.value.messages[-1]
