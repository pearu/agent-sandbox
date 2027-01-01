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
from agent_sandbox.core.module import Module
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
        assert r.each == place.given().each and loud(r) == []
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


def test_m_each_line_is_handed_with_the_places_that_it_gives(own):
    """As it was written, its `~` the home, for what the role is told; but for a place that a later line has."""
    one, two, p2 = (str(own.memory(x)) for x in ("ps/one", "ps/two", "p2"))
    file = "[share-memory]\n~/ps/*\n../home/p2\n.\n%H/ps/two\n"
    assert own.given(file).shares == ((str(own.home) + "/ps/*", one), (str(own.home) + "/ps/*", two), ("../home/p2", p2), (str(own.home) + "/ps/two", two))
    assert own.given(file + "[connect]\n{base}/projects/{slug:~/ps/two}/memory/ = own\n").shares == ((str(own.home) + "/ps/*", one), ("../home/p2", p2)) and own.given("[share-memory]\nall\n").shares == ()


def test_m_a_share_with_no_memory_in_its_role_or_natively_is_said_by_check(own):
    text = "[share-memory]\n~/p2\n~/nosuch\n[connect]\n~/d/ = read-only sandbox:%H/nosuch\n"
    said = lambda: list(given.unshared(own.given(text).each, own.of()))  # noqa: E731
    line = "[share-memory] ~/%s: nothing to share yet -- no memory, in its role or natively"
    assert said() == [line % "nosuch"]
    own.stored(own.home / "p2", "default", ("own", own.memory("p2"), own.home / "gone"))
    own.stored(own.home / "nosuch", "default", ("own", own.memory("nosuch"), own.home / "o"))
    assert said() == [line % "p2"]  # its role's, though the native one is there


def test_m_a_profile_without_the_channel_shares_nothing_and_says_so(place):
    got = [loud(place.given("[share-memory]\n%s" % x, profile="sshd")) for x in ("all\n", "~/p2\n", "")]
    assert got == [["share-memory: profile 'sshd' has no 'projects' channel; 'all' is ignored"], ["share-memory: profile 'sshd' has no per-project 'memory' channel; the shares are ignored"], []]


def test_m_a_project_that_the_profile_has_no_name_for(place):
    of = place.of(slug=lambda path: "" if path.endswith("p2") else "x")
    refused(place, 1, "connect (.agent-sandbox [share-memory]): profile 'claude' gave no usable slug for %H/p2", "[share-memory]\n~/p2\n", of=of)


@pytest.mark.parametrize("odd", ["a\tb", "a\nb"])
def test_m_a_project_that_a_record_cannot_hold(own, odd):
    """The one whose memory it is: its store is found by its path. By a pattern, and by a link to it."""
    own.memory("ps/" + odd).mkdir(parents=True)
    (own.home / "ps" / odd).mkdir()
    (own.home / "l-odd").symlink_to(own.home / "ps" / odd)
    for written, named in {"~/ps/*": "%H/ps/" + odd, "~/l-odd": "%H/l-odd"}.items():
        refused(own, 1, "connect (.agent-sandbox [share-memory]): refusing '{base}/projects/{slug:%s}/memory/': '%%H/ps/%s' has a tab or a line break in it" % (named, odd), "[share-memory]\n%s\n" % written)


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


@pytest.mark.parametrize("odd", ["a\tb", "a\nb"])
def test_f_a_project_that_a_record_cannot_hold(tmp_path, odd):
    """Its file is refused as any path of it is; with no file, or under `native`, where nothing of it is bound by itself, what is given is what another project's is."""
    there = Place(tmp_path)
    there.project = tmp_path / odd
    refused(there, 1, "connect (built in, #143): refusing './.agent-sandbox': '%J/.agent-sandbox' has a tab or a line break in it, and asb cannot keep such a path on record. Rename it.", "")
    assert there.given(None).each["project"].mode == "read-write" and there.given("", "--preset", "native") and there.given(None, "--connect", "~/o = read-only").each[str(there.home / "o")].mode == "read-only"


@pytest.mark.parametrize("name, why", [("./.agent-sandbox", "the sandbox's own policy file is never the agent's to write (#143)"), (".asb/roles/a.md", "a role's purpose file and its addenda are part of its approved policy (#222, #353)"),
                                       (".asb/roles/a.addendum.md", "a role's purpose file")])
def test_f_a_word_of_the_users_holds_for_them_but_read_write(place, name, why):
    file = "[briefing:a]\n[connect]\n%s = " % name
    key = os.path.normpath(place.project / name)
    for preset in ("inherit", "native"):
        for mode in MODES[:-1]:
            assert place.given(file + mode + "\n", "--preset", preset, purpose=ROLES).each[key] == Given(mode, where=".agent-sandbox [connect]", written=name)
        refused(place, 1, "connect (.agent-sandbox [connect]): '%s = read-write' is refused: %s" % (name, why), file + "read-write\n", "--preset", preset, purpose=ROLES)


@pytest.fixture
def ways(own):
    """The project's file, and a purpose file, each with other ways to it: a link to it, to what holds it, and a directory outside that holds the purpose file itself."""
    for p in own.project / ".agent-sandbox", own.home / "kept/a.md":
        p.parent.mkdir(exist_ok=True)
        p.write_text("x\n")
    (own.project / ".asb").mkdir()
    (own.project / ".asb/roles").symlink_to(own.home / "kept")
    (own.home / "l-dot").symlink_to(own.project / ".agent-sandbox")
    (own.home / "l-asb").symlink_to(own.project / ".asb")
    return own


@pytest.mark.parametrize("line, leads", [
    ("~/l-dot = read-write", "'%H/l-dot' leads to '%J/.agent-sandbox', and "), ("~/x/ = read-write outside:%J", "it shows '%J/.agent-sandbox', and "), ("~/x = read-write outside:%J/.agent-sandbox", "it shows '%J/.agent-sandbox', and "),
    ("sub/x/ = read-write outside:~/l-proj", "'%H/l-proj' leads to '%J', which holds '%J/.agent-sandbox', and "), ("gh = read-write outside:%J", "it shows '%J/.agent-sandbox', and "), ("~/kept/ = read-write", "it shows '%J/.asb/roles/a.md', and "),
    ("~/kept/a.md = read-write", "it shows '%J/.asb/roles/a.md', and "), ("~/x/ = read-write outside:~/l-asb/roles", "'%H/l-asb/roles' leads to '%H/kept', which holds '%J/.asb/roles/a.md', and ")])
def test_f_no_other_way_has_the_sandbox_write_them(ways, line, leads):
    """In any other mode the same way is given; and under `native`, where the file is the sandbox's to write at its own place."""
    given = lambda preset, x: ways.given("[briefing:a]\n", "--preset", preset, "--connect", x, purpose=ROLES[:1])  # noqa: E731
    refused(ways, 1, "connect (--connect): '%s' is refused: %s" % (ways.shown(ways.filled(line)), leads), "[briefing:a]\n", "--connect", line, purpose=ROLES[:1])
    assert given("inherit", line.replace("read-write", "read-only")) and given("native", line)


@pytest.mark.parametrize("to, leads", [("proj", "'%J', which holds '%J/.agent-sandbox', and the sandbox's own policy file"), (".", "'%H/..', which holds '%J/.agent-sandbox', and "), ("home/kept", "'%H/kept', which holds '%J/.asb/roles/a.md', and a role's purpose file"),
                                       ("proj/.agent-sandbox", "'%J/.agent-sandbox', and ")])
def test_f_a_channels_own_place_is_such_a_way(ways, to, leads):
    """By a line or by the preset. In any other mode it is taken, and under `native`."""
    at = ways.home / ".claude/skills"
    at.rmdir()
    at.symlink_to(ways.home.parent / to)
    leads = leads.replace("%H/..", str(ways.home.parent))
    given = lambda *words: ways.given("[briefing:a]\n", *words, purpose=ROLES[:1])  # noqa: E731
    for words, where in (("--connect", "skills = read-write"), "--connect"), (("--preset", "shared"), "preset shared"):
        refused(ways, 1, "connect (%s): 'skills = read-write' is refused: '%%H/.claude/skills' leads to %s" % (where, leads), "[briefing:a]\n", *words, purpose=ROLES[:1])
    assert given("--preset", "native").each["skills"].mode == "read-write"
    for mode in MODES[:-1]:
        assert given("--preset", "shared", "--connect", "skills = " + mode).each["skills"].mode == mode


def test_f_a_channel_that_the_profile_has_elsewhere_is_such_a_way_by_that_place(ways):
    (ways.home / ".claude.json").unlink()
    (ways.home / ".claude.json").symlink_to(ways.project / ".agent-sandbox")
    refused(ways, 1, "connect (--connect): 'config = read-write' is refused: '%H/.claude.json' leads to '%J/.agent-sandbox', and ", "", "--connect", "config = read-write")
    assert ways.given("", "--connect", "config = copy").each["config"].mode == "copy"


def test_f_a_channel_that_leads_into_the_project_below_them_is_taken(ways):
    at = ways.home / ".claude/skills"
    at.rmdir()
    (ways.project / "skills").mkdir()
    at.symlink_to(ways.project / "skills")
    assert ways.given("[briefing:a]\n", "--preset", "shared", purpose=ROLES[:1]).each["skills"].mode == "read-write"


@pytest.mark.parametrize("line", ["./.asb/ = read-write", "./.asb/roles/ = read-write", "project = read-write", "~/o/ = read-write", "sub/ = read-write"])
def test_f_what_holds_them_at_its_own_place_may_be_written(ways, line):
    """There each of them is `read-only` in it."""
    r = ways.given("[briefing:a]\n", "--connect", line, purpose=ROLES[:1])
    assert [r.each[ways.filled(f)].mode for f in ("%J/.agent-sandbox", ROLES[0])] == ["read-only"] * 2


def test_f_a_purpose_file_in_a_protected_place_is_not_bound(place):
    refused(place, 1, "connect (built in, #222): refusing '%H/.ssh/id' ('%H/.ssh/id' is inside the secret store", "[briefing:a]\nfile = ~/.ssh/id\n", purpose=["%H/.ssh/id"])


def test_f_the_purpose_is_one_text(place):
    """The file's, then each addendum's behind its line, every one as it is, whatever its end."""
    texts = {place.filled("%J/" + f): x for f, x in (("r/a-1.md", "Do.\r\n\n"), ("r/a.addendum.md", "no end"), ("r/a-1.addendum.md", ""), ("r/b.md", "another role's"), ("r/a-2.addendum.md", "another instance's"))}
    b = lambda **kw: given.briefed(policy.read("[briefing:a-*]\nfile = ./r/{role}.md\n").for_role("a-1"), place.of("a-1"), {**texts, **kw}, "asb").text  # noqa: E731
    line = "\nagent-sandbox: this project's addendum, from ./r/%s.addendum.md; it extends the text above and overrides it where they differ:\n\n"
    assert b() == "Do.\r\n\n" + line % "a" + "no end" + line % "a-1"
    del texts[place.filled("%J/r/a.addendum.md")], texts[place.filled("%J/r/a-1.addendum.md")]
    assert b() == "Do.\r\n\n"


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
    assert (r.briefed and r.briefed._replace(text="")) == (Briefed(purpose[0], want[0], tuple((at(x), x) for x in beside)) if want else None)
    if want:
        assert place.given(file, role=role, purpose=purpose[:1]).briefed.addenda == ()
        refused(place, 1, "role '%s' is briefed from '%s' ([briefing]), which does not exist." % (role, want[0]), file, role=role)


def test_f_a_line_that_starts_no_session_is_briefed_from_nothing(place):
    view = policy.read("[briefing:a]\n").for_role("a")
    r = given.given(line.read(["claude"], line.Host("asb", {}, lambda w: True, lambda f: True, list)), view, given.Host(place.of(), {}))
    assert r.briefed is None


def test_f_the_review_says_it_of_the_projects_file(ways):
    of = ways.of()
    facts = Facts(of.project, of.guard.home, of.guard.state, of.guard.root, ways.contracts, lambda c: Module(c.name, c.directory, {"slug": slug}), chosen="claude")
    says = lambda x: [(n.kind, n.stops, ways.shown(n.text)) for n in notes(policy.read("[connect]\n%s\n" % x), facts)]  # noqa: E731
    why = "the sandbox's own policy file is never the agent's to write (#143). Any other mode keeps its writes inside; 'copy' gives it a copy of its own (profile claude); a launch refuses the line."
    assert says("./.agent-sandbox = read-write") == [(REFUSED, False, "connect: './.agent-sandbox = read-write': " + why)]
    assert says("~/l-dot = read-write") == [(REFUSED, False, "connect: '~/l-dot = read-write': '%H/l-dot' leads to '%J/.agent-sandbox', and " + why)] and REFUSED not in {k for k, _, _ in says("~/l-dot = read-only")}


def test_the_review_says_that_a_path_cannot_be_kept_on_record(place):
    of = place.of()
    facts = Facts(of.project, of.guard.home, of.guard.state, of.guard.root, place.contracts, lambda c: Module(c.name, c.directory, {"slug": slug}), chosen="claude")
    (kind, _, text), = [(n.kind, n.stops, place.shown(n.text)) for n in notes(policy.read("[connect]\n./a\tb/ = own\n"), facts)]
    assert (kind, text) == (REFUSED, "connect: './a\tb/ = own': refusing './a\tb/': '%J/a\tb' has a tab or a line break in it, and asb cannot keep such a path on record. Rename it (profile claude); a launch refuses the line.")


# ---- until Stage 6: what a join is not compared in ----

def test_what_a_join_is_not_compared_in(place):
    said = lambda *args, **kw: place.shown(place.given(*args, **kw).compared)  # noqa: E731
    assert said("[connect]\nproject = read-only\ngh = read-only outside:~/o\n", "--connect", "skills = own") == said() == ""
    assert said(None, "--connect", "project = read-only") == "this session has what the role 'a' was started with: 'project = read-only' (--connect) is not compared with it"
    assert said(None, "--connect", "~/x/ = copy outside:~/o", "--connect", "project = read-only", CONNECT="gh = read-only outside:~/o; ~/y = read-only") == (
        "this session has what the role 'a' was started with: 'gh = read-only outside:~/o' (AGENT_SANDBOX_CONNECT), 'project = read-only' (--connect) and '~/x/ = copy outside:~/o' (--connect) are not compared with it")
    assert said(None, "--connect", "gh = own", CONNECT="gh = read-only outside:~/o") == ""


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
            assert a_bad_line or why.startswith("preset (") or "= read-write" in why and "' is refused: the sandbox's own" in why or "' is refused: a role's purpose file" in why or "' is refused: it shows" in why or "' leads to '" in why
        else:
            assert r.preset.value != "native" or preset == "native" and "--preset" in words
    assert set(refusals) == {"connect", "preset"} and min(refusals.values()) > 20


def test_no_part_of_a_value_is_passed_over(place):
    """The variable's, and that of --connect: a line break is a blank, so what stands behind one is read, or the whole is refused."""
    rng, words, both = random.Random(47), ["skills = own", "agents = read-only", "~/d/ = copy", "project = read-only", "gh = own run-scoped"], collections.Counter()
    for _ in range(400):
        some = rng.sample(words, rng.randrange(1, 5))
        seps = [rng.choice([";", " ;\n", "\n", "\n;\n", ";\r\n"]) for _ in some]
        value = rng.choice(["", "\n", " \n;"]) + "".join(x + s for x, s in zip(some, seps, strict=True))
        whole = all(";" in s for s in seps[:-1])
        both[whole] += 1
        if not whole:
            refused(place, 1, "connect (AGENT_SANDBOX_CONNECT): ", CONNECT=value)
            continue
        got = {g.written: " ".join(filter(None, (g.mode, g.scope))) for g in place.given(CONNECT=value).each.values() if g.where == "AGENT_SANDBOX_CONNECT"}
        assert got == dict(x.split(" = ") for x in some)
    assert min(both.values()) > 50
    for text in "skills = own\nagents = own", "skills = own\n--", "project = read-only\nx":
        refused(place, 1, "connect (--connect): ", None, "--connect", text)
    assert place.given(None, "--connect", "\nskills\n=\nown\n").each["skills"].mode == "own"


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


def test_the_roles_own_policy_is_never_written_by_whatever_name(ways):
    """What is taken gives no such file `read-write`, at whatever place: by a path, by a source, or by the place of a channel, one of which is a link to the project here."""
    (ways.home / ".claude/skills").rmdir()
    (ways.home / ".claude/skills").symlink_to(ways.project)
    rng, files, seen = random.Random(50), [os.path.realpath(ways.filled(f)) for f in ("%J/.agent-sandbox", ROLES[0])], collections.Counter()
    channels = {c.name: [p.path.replace("{slug}", slug(str(ways.project))) for p in c.paths] for c in ways.contracts["claude"].channels}
    for _ in range(1500):
        lines = ["%s = %s" % (rng.choice(["skills", "gh", "~/l-dot", "~/x/", "~/kept/", "./.asb/", "./.agent-sandbox", "~/kept/a.md"]), rng.choice(["read-write", "read-write", "read-only", "copy"]) + rng.choice(["", "", " outside:%J", " outside:~/l-asb", " outside:~/o"])) for _ in range(rng.randrange(3))]
        preset = rng.choice(["shared", "inherit"])
        try:
            r = ways.given("[briefing:a]\n", "--preset", preset, *(w for x in lines for w in ("--connect", x)), purpose=ROLES[:1])
        except Refused:
            seen["refused"] += 1
            continue
        seen["taken"] += 1
        for key, g in r.each.items():
            if g.mode == "read-write" and key != "project":
                for at in channels.get(key, [key]):
                    shows = os.path.realpath(g.source.path if g.source else at)
                    for f, own in zip(files, (str(ways.project / ".agent-sandbox"), ways.filled(ROLES[0])), strict=True):
                        assert not (f + "/").startswith(shows + "/") or at + f[len(shows):] == own
    assert min(seen.values()) > 200


def test_the_review_says_of_a_line_what_the_launch_does(place, inputs):
    """`refused`, in the launch's words, of each line that refuses it by itself, and of no other. That the role's own policy is `read-write` is not a line's to say, and the review has no word of it yet."""
    lines = {x for _, _, _, said, _ in inputs for _, x in said if not x.startswith(("./.agent-sandbox", ".asb/"))}
    of = place.of()
    facts = Facts(of.project, of.guard.home, of.guard.state, of.guard.root, place.contracts, lambda c: Module(c.name, c.directory, {"slug": slug}), chosen="claude")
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


def test_f_a_file_that_is_not_there_is_none_that_a_channel_shows(own):
    """So a project that a channel's directory leads to is taken; its own path is refused still, there or not."""
    (own.home / ".claude/skills").rmdir()
    (own.home / ".claude/skills").symlink_to(own.project)
    assert own.given("", "--preset", "shared", there=False).each["skills"].mode == "read-write"
    refused(own, 1, "connect (preset shared): 'skills = read-write' is refused: ", "", "--preset", "shared", there=True)
    refused(own, 1, "connect (--connect): './.agent-sandbox = read-write' is refused: ", "", "--connect", "./.agent-sandbox = read-write", there=False)
