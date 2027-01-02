"""What the claude profile says as code (profiles/claude/profile.py): of a project, of a role, and the views that its channels are seeded with. Its helper, run by profile.sh: tests/unit/profile-py.bats."""

import json
import re
import subprocess

import pytest

from conftest import ROOT

from agent_sandbox.core import module
from agent_sandbox.core.questions import Told

CLAUDE = module._loaded("claude", ROOT + "/profiles/claude")


# ---- a project's name: Claude Code's own ----

def long(seed, n):
    """A path that probes/config-dir-check.sh --matrix made, N directories deep."""
    return "/".join(["/tmp/as-leak-matrix.3WbHJO", seed, *("x" * 60 + str(i) for i in range(1, n + 1))])


@pytest.mark.parametrize("path, name", [
    ("/home/u/proj.x", "-home-u-proj-x"), ("/a/Ab.c_d+e@f~g:h=i,j-k9", "-a-Ab-c-d-e-f-g-h-i-j-k9"), ("/", "-"),
    ("/p/\u00e9t\u00e9", "-p--t-"), ("/p/\U0001f600x", "-p---x"), ("/p/\u0661\u00aa", "-p---"), ("/p/a\udcffb", "-p-a-b"),  # by UTF-16 units; a digit or a letter of another script is none; a byte that is no UTF-8
    ("/" + "a" * 199, "-" + "a" * 199), ("/" + "\U0001f600" * 99 + "a", "-" * 199 + "a")])  # 200 units are not too many
def test_a_projects_name(path, name):
    assert CLAUDE.slug(path) == name


@pytest.mark.parametrize("path, begins", [("/" + "a" * 200, "-" + "a" * 199), ("/" + "\U0001f600" * 99 + "ab", "-" * 199 + "a"), ("/a" + "\U0001f600" * 100, "-a" + "-" * 198)])
def test_one_of_201_units_or_more_is_cut_at_200_and_has_the_hash_of_all(path, begins):
    got = CLAUDE.slug(path)
    assert got[:200] == begins and re.fullmatch("-[0-9a-z]{1,6}", got[200:]) and got[200:] != CLAUDE.slug(path + "b")[200:]


@pytest.mark.parametrize("path, ends", [(long("long4", 4), "b8aa65"), (long("long7", 7), "mcwljf")])  # the hash of the second is negative
def test_a_long_projects_name_is_the_one_that_claude_code_gave(path, ends):
    want = "-tmp-as-leak-matrix-3WbHJO-%s-%s1-%s2-%s-%s" % (path.split("/")[3], "x" * 60, "x" * 60, "x" * 43, ends)
    assert CLAUDE.slug(path) == want and len(want) == 207


@pytest.mark.parametrize("units, out", [([], "0"), ([47, 97], "176"), ([0x8000, 0, 0, 0], None)])
def test_the_hash_has_no_fixed_width(units, out):
    got = CLAUDE.has["_path_hash"](units)
    assert got == out if out else 1 <= len(got) <= 6


def test_the_hash_of_the_largest_magnitude_is_its_absolute_value():
    """-2147483648, which has no positive one of 32 bits."""
    units, h = [], 2**31
    while h:  # the digits of it to the base 31
        h, d = divmod(h, 31)
        units.insert(0, d)
    assert CLAUDE.has["_path_hash"](units) == "zik0zk"


# ---- constants ----

def test_its_telemetry_is_hosts_of_the_allowlists_syntax_and_none_that_a_session_needs():
    assert CLAUDE.telemetry == (".datadoghq.com", "browser-intake-us5-datadoghq.com")


def test_the_levels_that_it_says_it_takes_are_those_that_its_script_gives():
    """Of each shipped profile, until the session's words are the module's too (T125, PR 6): this test goes then."""
    for name in "claude", "sshd":
        hooks = subprocess.run(["bash", "-c", 'source "$1"; for f in effort auto_compact; do declare -F "profile_${f}_args"; done', "_", "%s/profiles/%s/profile.sh" % (ROOT, name)], capture_output=True, text=True).stdout.split()
        assert hooks == ["profile_%s_args" % x.replace("-", "_") for x in module._loaded(name, "%s/profiles/%s" % (ROOT, name)).levels] and bool(hooks) == (name == "claude")


# ---- what --check says of a role ----

NOTES = {
    "inbox": "watcher: a turn does not end while %s has no watcher running (the Stop hook refuses once)",
    "summary": "summary: a turn does not end while the session's summary line is missing or empty (the Stop hook refuses once)",
    "context": "context: the status line and the Stop hook keep %s current, and --serve after each turn",
    "asking": "asking: the state hooks keep %s there from when the role asks the user something in its pane to its next hook event after the answer (at a terminal, not in a print run)"}


def test_there_is_a_line_for_each_thing_that_the_role_is_watched_by():
    assert CLAUDE.notes(Told()) == ()
    for key, text in NOTES.items():
        assert CLAUDE.notes(Told(**{key: "/x y"})) == (text.replace("%s", "/x y"),)
    assert CLAUDE.notes(Told("i", "s", "c", "a")) == tuple(t.replace("%s", k[0]) for k, t in NOTES.items())


# ---- the views ----

def config(source, project="/p/mine"):
    return json.loads(CLAUDE.view("config", source if isinstance(source, bytes) else json.dumps(source).encode(), project))


def test_the_config_has_every_key_and_of_the_projects_this_one_alone():
    whole = {"oauthAccount": {"e": "x"}, "projects": {"/p/first": {"secret": 1}, "/p/mine": {"t": 1}, "/p/other": {"secret": 1}}, "mcpServers": {"m": {"\u00e9": "\ud800"}}}
    assert config(whole) == {**whole, "projects": {"/p/mine": {"t": 1}}}
    assert config(whole, "/p") == {**whole, "projects": {}} and config({"a": 1}) == {"a": 1, "projects": {}} and config({"a": 1, "projects": ["/p/mine"]}) == {"a": 1, "projects": {}}


@pytest.mark.parametrize("source", [b"", b"not json", b'["a"]', b'{"a": "\xff"}', b'{"a": 1', b"[" * 200000, '{"a": 1}'.encode("utf-16")])
def test_a_config_that_is_no_object_of_json_is_an_empty_one(source):
    assert config(source) == {"projects": {}}


def test_the_history_is_the_lines_of_the_project_by_the_field_and_not_the_bytes():
    """Leak study, row 4 (#73): a record whose own project is another's came through as soon as it quoted or nested this one's path."""
    mine = [b'{"display":"MINE","project":"/home/u/mine"}', b' { "project" : "/home/u/\\u006dine" } \r']
    others = [b'{"display":"THEIRS","project":"/home/u/other"}', b'{"display":"NESTED","meta":{"project":"/home/u/mine"},"project":"/home/u/other"}', b'{"display":"\\"project\\":\\"/home/u/mine\\"","project":"/home/u/other"}',
              b'{"project":"/home/u/mine2"}', b'["/home/u/mine"]', b'{"project":["/home/u/mine"]}', b""]
    none = [b'no json "project":"/home/u/mine"', b'{"project":"/home/u/mine","x":"\xff"}', b"[" * 200000, b'{"project":"/home/u/mine"']
    view = lambda lines: CLAUDE.view("history", b"\n".join(lines), "/home/u/mine")  # noqa: E731
    assert view([others[0], mine[0], *others, *none, mine[1]]) == b"".join(x + b"\n" for x in mine)  # a record ends its line
    assert view(others) == view(none) == view([]) == b""


def test_its_file_names_each_view_that_it_has_and_no_other():
    with open(ROOT + "/profiles/claude/agent-sandbox", encoding="utf-8") as fh:
        assert sorted(re.findall(r"(?m)^\{base\}.* filter:(\S+)", fh.read())) == sorted(CLAUDE.has["VIEWS"]) == ["config", "history"]


# ---- the role's config file, where the account is another (#355) ----

def forgets(text):
    return CLAUDE.other_account().to(text if isinstance(text, bytes) else json.dumps(text).encode())


def test_the_config_forgets_when_the_accounts_profile_was_fetched():
    whole = {"profileFetchedAt": 5, "oauthAccount": {"organizationName": "\u00e9", "profileFetchedAt": 123}, "projects": {"/p": {"t": 1}}}
    assert isinstance(forgets(whole), bytes)
    assert json.loads(forgets(whole)) == {**whole, "oauthAccount": {"organizationName": "\u00e9", "profileFetchedAt": 0}}  # the key at the top is not Claude Code's
    for stays in {}, {"profileFetchedAt": 5}, {"oauthAccount": {"organizationName": "x"}}, {"oauthAccount": {"profileFetchedAt": 0}}, {"oauthAccount": None}, {"oauthAccount": [1]}:
        assert forgets(stays) is None, stays


@pytest.mark.parametrize("text, why", [(b"", "not JSON: "), (b"not json", "not JSON: "), (b'{"a": "\xff"}', "not JSON: "), (b"[" * 200000, "not JSON: "), (b"[]", "its top level is not an object"), (b"3", "its top level is not an object")])
def test_a_config_that_cannot_be_changed_says_why(text, why):
    with pytest.raises(ValueError) as e:
        forgets(text)
    assert str(e.value).startswith(why)


def test_what_is_said_of_a_config_that_was_not_changed():
    c = CLAUDE.other_account()
    assert c.file == ".claude.json" and c.lacks("/s/f", "WHY") == "config: could not reset oauthAccount.profileFetchedAt in /s/f (WHY); /status may name the previous account's organisation until Claude Code refetches it"
