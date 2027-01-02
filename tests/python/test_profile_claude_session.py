"""What the claude profile starts a session with (session() of profiles/claude/profile.py, T125): the words, the settings, the other files, what is said, and what is recorded as trusted. Each setting and each sentence is here as it is written."""

import json
import os

import pytest

from conftest import ROOT

from agent_sandbox.core import Refused, module
from agent_sandbox.core.questions import Linked, Session, Told, Words

CLAUDE = module._loaded("claude", ROOT + "/profiles/claude")
IN, JOIN, SUMMARY = "/run/agent-sandbox", "/run/agent-sandbox/join.7", "/run/agent-sandbox/summary/line"
START = "Read your inbox."


def none(path):
    raise FileNotFoundError(2, "No such file or directory", path)


def asked(*arguments, content=none, **more):
    """Of a session with a briefing; `off=True`: with none."""
    told = Told(**{"summary": SUMMARY, **{k: more.pop(k) for k in Told._fields if k in more}})
    where = {} if more.pop("off", False) else {"briefing": IN, "directory": IN, "told": told}
    return CLAUDE.session(Session(**{"role": "default", "project": "/p", "home": "/home/u", "arguments": arguments, "content": content, **where, **more}))


def settings(w):
    return json.loads(w.files["settings.json"])


def commands(w):
    """Each hook's, by its event."""
    return {event: [h["command"] for entry in entries for h in entry["hooks"]] for event, entries in settings(w)["hooks"].items()}


def merged(theirs, **more):
    """The settings with THEIRS, and what is said after the first sentence, which every merge has."""
    w = asked("--settings", json.dumps(theirs), **more)
    assert w.own == () and w.said[0] == "briefing: merged your --settings with the briefing's session hooks"
    return settings(w), w.said[1:]


# ---- the settings ----

def test_the_settings_of_a_plain_session():
    def runs(command):
        return {"type": "command", "command": command}

    def state(event):
        return [{"hooks": [runs("bash %s/state-hook.sh %s off" % (IN, event))]}]
    w = asked()
    assert settings(w) == {
        "hooks": {
            "SessionStart": [{"hooks": [runs("cat /run/agent-sandbox/hook-SessionStart.json"), runs("bash /run/agent-sandbox/state-hook.sh SessionStart off"), runs("cat /run/agent-sandbox/rm-hint.md")]}],
            "SubagentStart": [{"hooks": [runs("cat /run/agent-sandbox/hook-SubagentStart.json"), runs("cat /run/agent-sandbox/rm-hint.subagent.json")]}],
            **{event: [{"matcher": "Bash", "hooks": [runs("bash /run/agent-sandbox/refusal-hook.sh " + event)]}, *state(event)] for event in ("PostToolUse", "PostToolUseFailure")},
            **{event: state(event) for event in ("UserPromptSubmit", "PermissionRequest", "Notification")},
            "Stop": [{"hooks": [runs("AGENT_SANDBOX_SUMMARY=/run/agent-sandbox/summary/line bash /run/agent-sandbox/state-hook.sh Stop off")]}]},
        "statusLine": {"type": "command", "command": "AGENT_SANDBOX_SUMMARY=/run/agent-sandbox/summary/line bash /run/agent-sandbox/statusline.sh default", "refreshInterval": 1},
        "permissions": {"allow": ["Read(//run/agent-sandbox/**)", "Edit(//run/agent-sandbox/summary/line)", "Read(//home/u/.cache/**)", "Edit(//home/u/.cache/**)", "Read(//tmp/**)", "Edit(//tmp/**)"]}}
    assert w == Words(("--settings", "/run/agent-sandbox/settings.json"), (), (), w.files, ("refusal-hook.sh", "state-hook.sh", "statusline.sh", "context.sh", "rm-hint.md", "rm-hint.subagent.json"))
    assert all(os.path.isfile(os.path.join(ROOT, "profiles/claude", x)) for x in w.copies) and list(w.files) == ["settings.json"]


def test_a_session_that_joins_has_its_own_files_and_the_roles_briefing():
    w = asked(directory=JOIN, start=START)
    assert w.before == ("--add-dir", JOIN, "--settings", JOIN + "/settings.json")
    text = w.files["settings.json"].decode()
    assert {x for x in ("hook-SessionStart.json", "hook-SubagentStart.json") if IN + "/" + x in text} and JOIN + "/hook-" not in text
    for script in "state-hook.sh", "refusal-hook.sh", "statusline.sh", "rm-hint.md", "rm-hint.subagent.json":
        assert text.count(JOIN + "/" + script) == text.count(script) > 0
    assert settings(w)["permissions"]["allow"][0] == "Read(//run/agent-sandbox/**)"  # the whole of it, a join's own below it


ALL = dict(role="a", inbox=".asb/to/a.md", context="/p/c", asking="/p/ask", plan="70", rescue="30000")
CONTEXT = "AGENT_SANDBOX_CONTEXT=/p/c AGENT_SANDBOX_CONTEXT_PLAN=70 AGENT_SANDBOX_CONTEXT_RESCUE=30000 "


def test_what_a_role_is_watched_by_is_in_the_commands():
    w = asked("--continue", **ALL)
    got = commands(w)
    state = "AGENT_SANDBOX_ASKING=/p/ask bash /run/agent-sandbox/state-hook.sh %s off"
    assert got["Stop"] == [CONTEXT + "AGENT_SANDBOX_WATCH=.asb/to/a.md AGENT_SANDBOX_SUMMARY=/run/agent-sandbox/summary/line " + state % "Stop"]
    assert got["UserPromptSubmit"] == [CONTEXT + state % "UserPromptSubmit"]
    assert [got["SessionStart"][1], got["PostToolUse"][1], got["PostToolUseFailure"][1], *got["PermissionRequest"], *got["Notification"], *got["SessionEnd"]] == [
        state % x for x in ("SessionStart", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "Notification", "SessionEnd")]
    assert settings(w)["statusLine"]["command"] == "AGENT_SANDBOX_SUMMARY=/run/agent-sandbox/summary/line bash /run/agent-sandbox/statusline.sh a /tmp/agent-sandbox-state /p/c 70 30000"


@pytest.mark.parametrize("word", ["-p", "--print"])
def test_a_print_run_has_the_context_alone(word):
    """Its turn is the run: nothing is to be watched once it ends, and nobody is there to be asked."""
    w = asked("-c", word, "hello", **ALL)
    assert commands(w)["Stop"] == [CONTEXT + "bash /run/agent-sandbox/state-hook.sh Stop off"] and "SessionEnd" not in commands(w)
    text = w.files["settings.json"].decode()
    assert not [x for x in ("AGENT_SANDBOX_WATCH", "AGENT_SANDBOX_ASKING", "AGENT_SANDBOX_SUMMARY") if x in text]
    assert settings(w)["statusLine"]["command"] == "bash /run/agent-sandbox/statusline.sh a /tmp/agent-sandbox-state /p/c 70 30000"
    assert "Edit(//run/agent-sandbox/summary/line)" in settings(w)["permissions"]["allow"]


def test_a_turn_of_serve_is_said_served_and_a_level_that_is_none_is_a_dash():
    got = commands(asked("-p", context="/p/c", served=True))
    was = "AGENT_SANDBOX_CONTEXT=/p/c AGENT_SANDBOX_CONTEXT_PLAN=- AGENT_SANDBOX_CONTEXT_RESCUE=- AGENT_SANDBOX_CONTEXT_SERVED=1 bash /run/agent-sandbox/state-hook.sh %s off"
    assert [*got["Stop"], *got["UserPromptSubmit"]] == [was % "Stop", was % "UserPromptSubmit"]
    assert "SERVED" not in str(commands(asked("-p", served=True)))


def test_a_path_is_one_word_to_the_shell():
    w = asked(context="/p/a b'\"$x", inbox="in\\b", asking="/p/`x`", plan="-", rescue="-")
    assert commands(w)["Stop"] == ["AGENT_SANDBOX_CONTEXT='/p/a b'\"'\"'\"$x' AGENT_SANDBOX_CONTEXT_PLAN=- AGENT_SANDBOX_CONTEXT_RESCUE=- AGENT_SANDBOX_WATCH='in\\b' AGENT_SANDBOX_SUMMARY=/run/agent-sandbox/summary/line AGENT_SANDBOX_ASKING='/p/`x`' bash /run/agent-sandbox/state-hook.sh Stop off"]
    assert settings(w)["statusLine"]["command"].endswith(" /tmp/agent-sandbox-state '/p/a b'\"'\"'\"$x' - -")


@pytest.mark.parametrize("section, value, said", [
    ((), "off", ()), ((("state-background", "on"),), "on", ()), ((("hide", "x"), ("state-background", "on"), ("state-background", "off")), "off", ()), ((("state-background", "maybe"), ("state-background", "on")), "on", ()),
    ((("state-background", "on"), ("state-background", "maybe")), "off", (".agent-sandbox: [claude] state-background 'maybe' unknown (on|off); keeping off",))])
def test_the_background_follows_the_state_by_the_last_line_that_says_it(section, value, said):
    w = asked(section=section)
    assert w.said == said and [*commands(w)["Notification"], *commands(w).get("SessionEnd", ())] == ["bash /run/agent-sandbox/state-hook.sh %s %s" % (x, value) for x in ("Notification", *(["SessionEnd"] if value == "on" else []))]


def test_the_rules_of_the_file_stand_behind_asbs_and_native_has_none_of_the_sandboxs_own_places():
    assert settings(asked(rules=("Bash(a \"b\")", "Tab(\t)")))["permissions"]["allow"][4:] == ["Read(//tmp/**)", "Edit(//tmp/**)", "Bash(a \"b\")", "Tab(\t)"]
    assert settings(asked(rules=("R",), native=True))["permissions"] == {"allow": ["Read(//run/agent-sandbox/**)", "Edit(//run/agent-sandbox/summary/line)", "R"]}
    assert settings(asked(summary=""))["permissions"]["allow"][:2] == ["Read(//run/agent-sandbox/**)", "Read(//home/u/.cache/**)"]


def test_a_roles_own_keys():
    for value, key in {"": {}, "on": {}, "off": {"autoCompactEnabled": False}, "idle-off": {"idleCompaction": False}}.items():
        for role, off in {"default": {}, "a": {"skillOverrides": {"auto-mode-setup": "off"}}}.items():
            s = settings(asked(role=role, auto_compact=value))
            assert {k: v for k, v in s.items() if k not in ("hooks", "statusLine", "permissions")} == {**key, **off}


# ---- the words ----

def test_the_order_of_the_words():
    """`--add-dir` takes several values: with a word of the user's behind it, as their prompt, that is one of them."""
    w = asked("--settings", "{}", "fix the bug", role="a", effort="high", start=START)
    assert (w.before, w.own, w.behind) == (("--add-dir", IN, "--settings", IN + "/settings.json", "--effort", "high"), ("fix the bug",), ("--", START))
    w = asked("mcp", "list", effort="low", start=START)
    assert (w.before, w.own, w.behind) == (("--settings", IN + "/settings.json", "--effort", "low"), ("mcp", "list"), ())


def test_with_no_briefing_there_is_the_level_alone():
    for words in (), ("-c", "--settings", "x"):
        assert asked(*words, off=True, effort="high", auto_compact="off", rules=("R",), section=(("state-background", "maybe"),)) == Words(("--effort", "high"), words)
    assert asked(off=True) == Words()
    assert asked(off=True, start=START).behind == ("--", START) and asked(off=True, start=START).files == {}


STARTS = [(), ("",), ("-c",), ("--resume", "id"), ("--settings", "{}", "fix the bug"), ("-cp",), ("-nhotfix",), ("-pnx",), ("--settings", "-p")]
NO_START = [("fix the bug",), ("mcp", "list"), ("-c", "-p"), ("--print",), ("--bg",), ("-c", "--background"), ("-h",), ("--help",), ("-v",), ("-c", "--version"), ("-c", "--"), ("--", "x")]


@pytest.mark.parametrize("words, given", [*((x, True) for x in STARTS), *((x, False) for x in NO_START)])
def test_a_first_turn_is_given_to_a_session_that_starts_at_the_terminal(words, given):
    """And there alone is `/start`, and its directory added."""
    w = asked(*words, start=START, role="a", content=lambda path: b"{}")
    assert (w.behind, w.before[:2] == ("--add-dir", IN), len(w.changes)) == ((("--", START), True, 1) if given else ((), False, int("--bg" in words or "--background" in words)))
    assert w.files.get(".claude/commands/start.md") == (b"---\ndescription: The start text of role a, as a turn (after /clear)\ndisable-model-invocation: true\n---\n\nRead your inbox.\n" if given else None)


def test_a_start_text_is_handed_on_as_it_is():
    w = asked(start="\u00e9\udcff\n\n\tx")
    assert w.behind == ("--", "\u00e9\udcff\n\n\tx") and w.files[".claude/commands/start.md"].endswith(b"---\n\n\xc3\xa9\xff\n\n\tx\n")


def test_what_stands_behind_two_dashes_is_not_claude_codes():
    words = ("mcp", "add", "x", "--", "cmd", "--settings", "{\"model\": \"m\"}", "-p", "--bg")
    w = asked(*words, role="a", inbox="in")
    assert w.own == words and w.said == () and "model" not in settings(w) and "AGENT_SANDBOX_WATCH=in" in commands(w)["Stop"][0] and w.changes == ()
    assert asked("-c", "--settings", "{}", "--", "--settings", "x").own == ("-c", "--", "--settings", "x")


# ---- the user's own --settings ----

def test_the_last_settings_are_the_ones_and_none_of_them_stays():
    for words, model in {("--settings", '{"model": "a"}', "-c", "--settings", '{"model": "b"}'): "b", ("--settings", '{"model": "a"}', "-c", '--settings={"model": "b"}'): "b", ("--settings=x", "-c", "--settings", ' {"model": "a"}'): "a"}.items():
        w = asked(*words)
        assert settings(w)["model"] == model and w.own == ("-c",) and w.before == ("--settings", IN + "/settings.json")
    for words in ("--settings={\"model\": \"a\"}", "-c", "--settings", ""), ("--settings", "{\"model\": \"a\"}", "-c", "--settings="):  # an empty one is none, and it is the last: nothing is merged
        assert asked(*words) == asked("-c")
    assert asked("--settings", " ").own == ("--settings", " ")  # Claude Code looks for such a file
    w = asked("-c", "--settings")
    assert w.own == ("-c", "--settings") and w.said == ()  # Claude Code says what is wrong with such a line
    assert asked("--settings", "{}", "--settings").own == ("--settings",)


@pytest.mark.parametrize("value, path", [("s.json", "/p/s.json"), ("../s", "/p/../s"), ("/x/s.json", "/x/s.json"), ("~/s.json", "/home/u/s.json"), ("~", "/home/u"), ("~u/s", "/p/~u/s"), (" s.json ", "/p/s.json"), ("--", "/p/--"), ("[]", "/p/[]")])
def test_a_file_is_named_from_the_project_or_the_home(value, path):
    """The word behind `--settings` is its value, a `--` too; and one that begins with `{` alone is no path, as Claude Code has it."""
    seen = []
    w = asked("--settings", value, content=lambda x: seen.append(x) or b'{"model": "\xc3\xa9"}')
    assert seen == [path] and settings(w)["model"] == "\u00e9"


def test_theirs_stand_first_and_are_left_as_they_are():
    hooks = {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}], "Mine": 3}
    plain = settings(asked())
    got, said = merged({"model": "m", "hooks": hooks})
    assert asked("--settings", "{}", section=(("state-background", "x"),)).said[1] == "briefing: merged your --settings with the briefing's session hooks"
    assert said == () and got == {**plain, "model": "m", "hooks": {**plain["hooks"], "Mine": 3, "Stop": hooks["Stop"] + plain["hooks"]["Stop"]}}
    assert list(got["hooks"])[:2] == ["Stop", "Mine"]
    for line in {"type": "command", "command": "x"}, None:
        assert merged({"statusLine": line})[0]["statusLine"] == line
    got, said = merged({"permissions": {"allow": ["Mine", "Read(//tmp/**)"], "deny": ["Edit(//tmp/**)"]}}, rules=("R",), native=True)
    assert said == () and got["permissions"] == {"allow": ["Mine", "Read(//tmp/**)", "Read(//run/agent-sandbox/**)", "Edit(//run/agent-sandbox/summary/line)", "R"], "deny": ["Edit(//tmp/**)"]}
    assert merged({"permissions": {"allow": ["R"]}}, rules=("R",))[0]["permissions"]["allow"].count("R") == 1


@pytest.mark.parametrize("value", [None, "x", [], {"allow": "x"}, {"allow": None, "deny": ["y"]}])
def test_permissions_of_another_shape_stay_and_have_none_of_ours(value):
    got, said = merged({"permissions": value})
    assert got["permissions"] == value and "SessionStart" in got["hooks"]
    assert said == ("briefing: your --settings has a permissions value that is not an object (or allow that is not an array); the engine's and [permissions] rules were not added, so the agent will ask",)


def test_hooks_that_they_switch_off_are_said():
    got, said = merged({"disableAllHooks": True})
    assert got["disableAllHooks"] is True and merged({"disableAllHooks": False})[1] == ()
    assert said == ("briefing: your settings set disableAllHooks, so the briefing will NOT be injected into the session; /run/agent-sandbox/briefing.md is bound read-only and can be read on request",)


def test_a_key_of_compaction_of_theirs_decides():
    for theirs in {"autoCompactEnabled": True}, {"idleCompaction": None}:
        for value in "off", "idle-off":
            got, said = merged(theirs, auto_compact=value)
            assert {k: v for k, v in got.items() if "ompact" in k} == theirs
            assert said == ("briefing: your --settings sets autoCompactEnabled or idleCompaction, so it decides how the session compacts; the role's auto-compact %s is not added" % value,)
        assert merged(theirs, auto_compact="on")[1] == () == merged(theirs)[1]
    assert merged({"model": "m"}, auto_compact="off")[0]["autoCompactEnabled"] is False


def test_an_entry_of_theirs_for_auto_mode_setup_decides():
    assert merged({"skillOverrides": {"simplify": "off"}}, role="a") == ({**settings(asked(role="a")), "skillOverrides": {"auto-mode-setup": "off", "simplify": "off"}}, ())
    got, said = merged({"skillOverrides": {"auto-mode-setup": "on", "x": "y"}}, role="a")
    assert got["skillOverrides"] == {"auto-mode-setup": "on", "x": "y"}
    assert said == ('briefing: your --settings sets skillOverrides "auto-mode-setup", so it decides whether /auto-mode-setup is offered; the role\'s "off" is not added',)
    for value in "off", None, []:
        got, said = merged({"skillOverrides": value}, role="a")
        assert got["skillOverrides"] == value
        assert said == ('briefing: your --settings has a skillOverrides value that is not an object; it is left as it is, and the role\'s "auto-mode-setup": "off" is not added, so Claude Code may offer /auto-mode-setup',)
        assert merged({"skillOverrides": value})[1] == ()


def test_all_that_is_said_of_one_merge_in_its_order():
    _, said = merged({"disableAllHooks": True, "permissions": 1, "idleCompaction": 1, "skillOverrides": 1}, role="a", auto_compact="off")
    assert [" ".join(x.split()[2:5]) for x in said] == ["settings set disableAllHooks,", "--settings has a", "--settings sets autoCompactEnabled", "--settings has a"] and "permissions" in said[1] and "skillOverrides" in said[3]


BAD = {"[]": "its top level is not an object", "3": "its top level is not an object", '{"hooks": []}': "its hooks is not an object", '{"hooks": null}': "its hooks is not an object", '{"hooks": {"Stop": {}}}': "its hooks.Stop is not an array",
       '{"hooks": {"SessionStart": null}}': "its hooks.SessionStart is not an array", "{": "cannot read it: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"}


@pytest.mark.parametrize("text", BAD)
def test_what_cannot_be_merged_keeps_their_words_and_hands_no_file(text):
    for value, content in ("s.json", lambda path: text.encode()), *(((text, none),) if text[0] == "{" else ()):
        words = ("-c", "--settings", value)
        w = asked(*words, content=content, effort="high", start=START)
        assert w == Words(("--effort", "high"), words, ("--", START), said=("briefing: keeping your --settings unchanged (%s); the briefing's hooks were not installed. /run/agent-sandbox/briefing.md is bound read-only either way." % BAD[text],))


def test_what_a_role_loses_with_them_is_said():
    for role, value, lost in ("default", "off", " (and the role's auto-compact off is not applied)"), ("a", "", " (and /auto-mode-setup is not turned off)"), ("a", "on", " (and the role's auto-compact on is not applied) (and /auto-mode-setup is not turned off)"):
        assert asked("--settings", "no.json", role=role, auto_compact=value).said == (
            "briefing: keeping your --settings unchanged (cannot read it: No such file or directory); the briefing's hooks were not installed%s. /run/agent-sandbox/briefing.md is bound read-only either way." % lost,)
    w = asked("--settings", "no.json", role="a", section=(("state-background", "x"),), approved=True, start=START)
    assert len(w.said) == 2 and w.said[0].startswith(".agent-sandbox: [claude] state-background 'x'") and [c.done for c in w.changes] == ["recorded workspace trust for /p in role 'a' (its .agent-sandbox is approved)"]  # no directory is added


def test_each_way_that_a_file_cannot_be_read():
    def other():
        raise OSError("no regular file")
    for content, why in (lambda path: b"\xff", "'utf-8' codec can't decode byte 0xff in position 0: invalid start byte"), (lambda path: other(), "no regular file"), (lambda path: b"", "Expecting value: line 1 column 1 (char 0)"), (lambda path: b"[" * 200000, ""):
        said, = asked("--settings", "s.json", content=content).said
        assert said.startswith("briefing: keeping your --settings unchanged (cannot read it: %s" % why)


def test_a_file_behind_a_link_that_is_not_the_users_refuses():
    def linked(path):
        raise Linked("/p/s.json", "/home/u/o/s.json")
    with pytest.raises(Refused) as e:
        asked("--settings", "./s.json", content=linked)
    assert (e.value.status, e.value.messages) == (1, (
        "briefing: your --settings ./s.json is reached through a symbolic link (/p/s.json -> /home/u/o/s.json) that stands where a sandbox can be given to write, or in the sandbox's own control plane, so asb does not take it for yours. "
        "Remove the link, or name where it leads. Refusing to launch",))
    assert asked("--settings", "./s.json", content=linked, off=True).own == ("--settings", "./s.json")  # it is read for a briefing alone


# ---- what Claude Code need not ask about ----

def after(change, whole):
    got = change.to(json.dumps(whole).encode())
    assert got is None or isinstance(got, bytes)
    return got if got is None else json.loads(got)


PROJECT = "could not record workspace trust for '/p' in /s/f"


def test_the_project_is_trusted_by_a_consent_that_was_given():
    for words, role, approved, why in ((), "a", True, "its .agent-sandbox is approved"), (("--bg",), "a", True, "its .agent-sandbox is approved"), (("--bg", "x"), "a", False, "a --bg cannot ask"), (("-c", "--background"), "default", True, "a --bg cannot ask"):
        for off in False, True:
            c, = asked(*words, role=role, approved=approved, off=off).changes
            assert (c.file, c.done, c.lacks("/s/f", "WHY")) == (".claude.json", "recorded workspace trust for /p in role '%s' (%s)" % (role, why), PROJECT)
            assert after(c, {"a": "\u00e9", "projects": {"/p": {"x": 1}, "/q": {}}}) == {"a": "\u00e9", "projects": {"/p": {"x": 1, "hasTrustDialogAccepted": True}, "/q": {}}}
            assert after(c, {}) == {"projects": {"/p": {"hasTrustDialogAccepted": True}}} == after(c, {"projects": {"/p": {"hasTrustDialogAccepted": False}}})
            assert after(c, {"projects": {"/p": {"hasTrustDialogAccepted": True}}}) is None
    for words, role, approved in ((), "default", True), ((), "a", False), (("-c", "--", "--bg"), "a", False):
        assert asked(*words, role=role, approved=approved).changes == ()


def test_asbs_own_directory_is_trusted_where_it_is_added():
    for role, more in ("default", 0), ("a", 1):
        *project, c = asked(role=role, approved=True, start=START, directory=JOIN).changes
        assert len(project) == more and c.file == ".claude.json"
        assert c.done == "recorded asb's briefing directory, /run/agent-sandbox, as trusted by Claude Code in role '%s' (it holds /start)" % role
        assert c.lacks("/s/f", "WHY") == "could not record asb's briefing directory, /run/agent-sandbox, as trusted in /s/f; Claude Code may ask about it"
        assert after(c, {"projects": {"/p": {}}}) == {"projects": {"/p": {}, "/run/agent-sandbox": {"hasTrustDialogAccepted": True}}}  # what is below it is trusted with it: no entry for each session that joins


@pytest.mark.parametrize("text", [b"", b'{"oauthAccount": {}, "proj', b"[]", b'{"projects": []}', b'{"projects": null}', b'{"projects": {"/p": 3}}', b'{"projects": {"/p": null}}', b'{"a": "\xff"}', b"[" * 200000])
def test_a_config_of_another_shape_is_left_as_it_is(text):
    """It may be one that a session is writing, with the role's login in it."""
    c, = asked(role="a", approved=True).changes
    with pytest.raises(ValueError):
        c.to(text)
