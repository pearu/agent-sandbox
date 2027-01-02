"""What the agent is started with, from the line's answer to the words that are joined (T125): by a launch's one question (agent_sandbox/launch/mounted.py), and by that of a session that joins (joined.py). What a profile's module makes of it: test_profile_claude_session.py;
the levels, and what is said of them: test_words.py; what the line has for it: test_entry.py."""

import contextlib
import os
import pathlib
import stat
import subprocess
import sys

import pytest

from agent_sandbox import trust
from agent_sandbox.core import questions
from agent_sandbox.core.agent import ROLE, Level, Levels
from agent_sandbox.launch import joined, mounted
from agent_sandbox.launch.given import Starts
from agent_sandbox.launch.reach import Word
from plan_harness import World

INSIDE = "/run/agent-sandbox"
TOLD = questions.Told("in", INSIDE + "/summary/line", "/p/c", "/p/a")
NO = Level()
STARTS = Starts(TOLD, Levels(Level("high", "[agent]"), Level("off", ROLE), Level("85%", "default"), Level("-", "[agent]")), "Go.", True, True)
RULES = {"rules": (Word("R1", "[permissions]"), Word("R 2", "[permissions]"))}
MADE = "('b', '--'), asked.arguments, ('z',), {'s.json': b'x', 'd/e/f': b'\\xff'}, ('conf.json',)"


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def said(capfd):
    return [x.removeprefix("agent-sandbox: ") for x in capfd.readouterr().err.splitlines()]


def join(w, *arguments, lines=(), on=None, own="join.7", quiet="1", capfd=None, **more):
    """(status, the words) of a session that joins the role a, which was started with what its keeper has ON record; its own directory, by its name, "" for a keeper with no session's. LINES: of [connect]."""
    groups, env, _ = w.words(*lines, session=arguments, **more)
    keeper = pathlib.Path(w.path("@a/keeper"))
    keeper.mkdir(parents=True, exist_ok=True)
    (keeper / "policy").write_text("".join("%s\t%s\tits policy\n" % x for x in {"preset": "shared", "briefing": "on", **(on or {})}.items()))
    briefing = w.top / "session/briefing"
    briefing.mkdir(parents=True, exist_ok=True)
    question = w.top / "question"
    question.write_text(mounted.written({"given": groups["given"], "session": arguments}), encoding="utf-8", errors="surrogateescape")
    was, answer = os.dup(0), w.top / "answer"
    with open(question, "rb") as fh:
        os.dup2(fh.fileno(), 0)
    capfd.readouterr()
    try:
        with contextlib.chdir(w.project), open(answer, "wb") as fh, pytest.MonkeyPatch.context() as m:
            m.setattr(joined, "ANSWER", os.dup(fh.fileno()))
            status = joined.main([str(w.project), str(w.top / "profiles"), "asb", "pr", w.store.path, own and str(briefing / own), quiet], env, trust.judge)
    finally:
        os.dup2(was, 0)
        os.close(was)
    items = answer.read_text(encoding="utf-8", errors="surrogateescape").split("\0")[:-1]
    assert (items[:1] == ["words"] and items[-2:] == ["end", "0"] and int(items[1]) == len(items) - 4) if status == 0 else items == []
    return status, items[2:-2]


# ---- what the module is asked with ----

def test_a_launch_asks_with_what_the_line_has_of_the_role_and_of_its_file(w):
    w.speaks("own=asked.arguments")
    assert w.ask(session=("-c", "", "a\nb"), briefing=True, starts=STARTS, section=(("k", "v"), ("k", "w")), reached=RULES)[0] == 0
    x, = w.asked
    assert x._replace(content=None) == questions.Session("a", str(w.project), str(w.home), ("-c", "", "a\nb"), None, INSIDE, INSIDE, TOLD, "85", "-", "high", "off", "Go.", (("k", "v"), ("k", "w")), ("R1", "R 2"), False, True, True)
    assert x.content(w.path("~/o/f")) == b"the user's"
    w.link("./l", "~/o/f")
    with pytest.raises(questions.Linked):
        x.content(w.path("./l"))


def test_with_the_briefing_off_it_is_given_no_place(w):
    w.speaks("own=asked.arguments")
    assert w.ask(session=(), starts=STARTS)[0] == 0
    x, = w.asked
    assert (x.briefing, x.directory, x.effort, x.auto_compact) == ("", "", "high", "off")


def test_native_is_the_preset_of_the_sandbox(w):
    w.speaks("own=asked.arguments")
    for preset, native in ("native", True), ("inherit", False):
        assert w.ask(session=(), preset=preset)[0] == 0 and w.asked[-1].native is native


def test_one_that_joins_goes_by_what_the_keeper_has_on_record(w, capfd):
    """Its preset, and is it briefed: whatever this line says. The rest is the line's."""
    w.speaks("own=asked.arguments")
    for on, off, native, place in (({}, False, False, INSIDE), ({"preset": "native"}, False, True, INSIDE), ({"briefing": "off"}, False, False, ""), ({}, True, False, INSIDE)):
        assert join(w, "-c", "", on=on, briefing=not off, starts=STARTS, section=(("k", "v"),), reached=RULES, capfd=capfd) == (0, ["-c", ""])
        x = w.asked[-1]
        assert x._replace(content=None) == questions.Session("a", str(w.project), str(w.home), ("-c", ""), None, place, place and place + "/join.7", TOLD, "85", "-", "high", "off", "Go.", (("k", "v"),), ("R1", "R 2"), native, True, True)
    assert join(w, own="", capfd=capfd)[0] == 0 and w.asked[-1].briefing == ""  # a keeper that has no session's directory


def test_a_file_that_is_not_approved_is_handed_on_as_such(w, capfd):
    """To a launch's session and to one that joins: what the module has recorded as trusted goes by it."""
    w.speaks("own=asked.arguments")
    for approved in False, True:
        starts = STARTS._replace(approved=approved)
        assert w.ask(session=(), briefing=True, starts=starts)[0] == 0 and w.asked[-1].approved is approved
        assert join(w, starts=starts, capfd=capfd)[0] == 0 and w.asked[-1].approved is approved


def test_where_the_keepers_briefing_is_gone_there_is_none(w, capfd):
    w.speaks("own=asked.arguments")
    real = mounted.read

    def gone(path):
        os.rmdir(w.top / "session/briefing")
        return real(path)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(mounted, "read", gone)
        assert join(w, "x", capfd=capfd) == (0, ["x"])
    assert w.asked[-1].briefing == "" and not (w.top / "session/briefing").exists()


# ---- the words, and the files ----

def made(at):
    return {str(p.relative_to(at)): p.read_bytes() for p in pathlib.Path(at).rglob("*") if p.is_file()}


def test_the_words_are_answered_in_their_order_and_the_files_are_beside_the_briefing(w, capfd):
    w.speaks(MADE)
    status, got, args = w.ask(session=("-c", ""), briefing=True, starts=STARTS)
    at = w.top / "session/briefing"
    assert status == 0 and got["words"] == ["b", "--", "-c", "", "z"] and list(got)[-1] == "end"
    new = made(at)
    assert (new["s.json"], new["d/e/f"], new["conf.json"]) == (b"x", b"\xff", b'{"from": "template"}\n') and "briefing.md" in new
    assert {stat.S_IMODE(os.stat(at / f).st_mode) for f in ("s.json", "d/e/f", "conf.json")} == {0o600}
    assert join(w, "-c", "", starts=STARTS, capfd=capfd) == (0, ["b", "--", "-c", "", "z"])
    assert made(at / "join.7") == {"s.json": b"x", "d/e/f": b"\xff", "conf.json": b'{"from": "template"}\n'}


def test_a_launch_of_no_session_asks_for_no_words(w):
    """An --exec's, say: the engine has its command."""
    w.speaks(MADE)
    status, got, _ = w.ask(briefing=True)
    assert status == 0 and "words" not in got and w.asked == [] and "s.json" not in made(w.top / "session/briefing")


def test_a_profile_with_nothing_to_add_has_the_agents_own_words(w, capfd):
    w.on_disk()
    assert w.ask(session=("x",), briefing=True)[1]["words"] == ["x"] and w.ask(session=(), briefing=True)[1]["words"] == []
    assert join(w, "x", capfd=capfd) == (0, ["x"]) and join(w, capfd=capfd) == (0, [])


def test_the_directory_that_a_killed_session_left_is_made_anew(w, capfd):
    """Its number may be another's by then."""
    w.speaks(MADE)
    at = w.top / "session/briefing/join.7"
    at.mkdir(parents=True)
    (at / "s.json").write_text("old")
    (at / "more").write_text("old")
    assert join(w, capfd=capfd)[0] == 0 and "more" not in made(at) and made(at)["s.json"] == b"x"


# ---- what refuses ----

def test_what_the_module_refuses_ends_a_launch_with_nothing_made(w, capfd):
    w.speaks("own=()", "def session(asked): raise Refused(3, 'not so')\n")
    before = w.tree_modes()
    status, _, args = w.ask(session=(), briefing=True)
    assert (status, args) == (3, None) and said(capfd)[-1] == "not so" and w.tree_modes() == before and not (w.top / "session/briefing").exists()
    assert join(w, capfd=capfd) == (3, []) and not (w.top / "session/briefing/join.7").exists()


def test_check_says_it_too_and_reads_or_makes_nothing_for_it(w, capfd):
    w.speaks("own=()", "def session(asked): heard.append(asked); raise Refused(1, 'not so')\n")
    before = w.tree_modes()
    assert [str(e.messages[0]) for _, e in w.looked(session=("-c",), briefing=True).refuses] == ["not so"] and w.asked[-1].arguments == ("-c",) and w.tree_modes() == before
    assert w.looked(briefing=True).refuses == []


def test_a_file_that_cannot_be_written_or_copied_refuses_in_one_line(w, capfd):
    at = str(w.top / "session/briefing")
    for text, line in (("files={'briefing.md': b''}", "briefing: %s/briefing.md could not be written: File exists. Refusing to launch" % at), ("copies=('none.sh',)", "briefing: %s/none.sh could not be read: No such file or directory. Refusing to launch" % (w.top / "profiles/pr")),
                       ("files={'x/f': b'', 'x': b''}", "briefing: %s/x could not be written: File exists. Refusing to launch" % at)):
        w.speaks(text)
        status, _, args = w.ask(session=(), briefing=True)
        assert (status, args, said(capfd)[-1]) == (1, None, line)
    assert join(w, capfd=capfd) == (1, []) and said(capfd)[-1] == "briefing: %s/join.7/x could not be written: File exists. Refusing to launch" % at


def test_a_line_that_the_profile_does_not_let_join_is_refused_before_anything_is_asked(w, capfd):
    w.speaks("own=()", "def runs(line): raise Refused(1, repr(tuple(line)))\n")
    assert join(w, "-c", capfd=capfd) == (1, []) and said(capfd) == ["(False, '', ('-c',), 'a')"] and w.asked == []


# ---- what is said ----

def test_what_is_said_and_what_with_verbose_alone(w, capfd):
    w.speaks("said=('its own',)")
    off = "role 'a': its auto-compact value off (the default for a role) is not applied: profile 'pr' gives it in the briefing's settings, and "
    for quiet in "1", "0":
        loud = ["auto-compact: off (the default for a role)"] * (quiet == "0")
        mine = lambda: [x for x in said(capfd) if "auto-compact" in x or x == "its own"]  # noqa: E731
        w.ask(session=(), briefing=True, starts=STARTS, quiet=quiet)
        assert mine() == [*loud, "its own"]
        w.ask(session=(), starts=STARTS, quiet=quiet)
        assert mine() == [*loud, off + "the briefing is off", "its own"]
        join(w, starts=STARTS, quiet=quiet, on={"briefing": "off"}, capfd=capfd)
        assert mine() == [*loud, off + "the running role has no briefing to join", "its own"]


def test_no_value_is_said_where_there_is_none_or_the_profile_takes_none(w, capfd):
    levels = STARTS.levels._replace(auto_compact=Level("-", "[agent]"))
    w.speaks("")
    w.ask(session=(), briefing=True, starts=STARTS._replace(levels=levels))
    w.ask(session=(), briefing=True)
    w.speaks("", "LEVELS = ()\n")
    w.ask(session=(), briefing=True, starts=STARTS)
    assert not [x for x in said(capfd) if "auto-compact" in x]


def test_the_rules_of_the_file_are_said_not_to_be_passed_also_by_one_that_joins(w, capfd):
    w.speaks("")
    line = ".agent-sandbox [permissions]: not passed to the agent -- they travel with the briefing, which is off"
    w.ask(session=(), reached=RULES)
    assert said(capfd).count(line) == 1
    join(w, reached=RULES, on={"briefing": "off"}, capfd=capfd)
    assert said(capfd) == [line]
    join(w, reached=RULES, capfd=capfd)
    assert said(capfd) == []


# ---- the role's own files ----

CHANGES = "changes=(Change('conf.json', lambda text: text + b'1', str, 'one'), Change('conf.json', lambda text: text + b'2', str, 'two'), Change('none.json', lambda text: b'no', str, 'no'))"


@pytest.mark.parametrize("mode", ["own", "seed-only", "copy", "copy-on-write"])
def test_they_are_changed_in_their_order_before_the_sandbox_starts_and_once_it_runs(w, capfd, mode):
    """In the role's own store alone. And behind what the agent forgets of another account."""
    w.speaks(CHANGES, "def other_account(): return Change('conf.json', lambda text: text + b'0', str, 'other')\n", named := "[channel:named]\n{base}/p/{slug}/\n")
    w.profile(named)
    lines, native = ("conf = " + mode, "named = own"), w.home / ".conf.json"
    was = native.read_text()
    store = w.store.slot("conf", {"copy-on-write": "copy"}.get(mode, mode), w.path("~/.pr/conf.json"))
    assert w.ask(*lines, session=(), account=w.account)[0] == 0 and [x for x in said(capfd) if x in ("one", "two", "no", "other")] == ["other", "one", "two"]
    begun = pathlib.Path(store).read_text()
    assert begun.endswith("012") and not begun.endswith("12012") and native.read_text() == was
    inode = os.stat(store).st_ino
    assert joins(w, lines, capfd) == ["one", "two"] and pathlib.Path(store).read_text() == begun + "12" and os.stat(store).st_ino == inode  # in place: a role that runs has it bound


def joins(w, lines, capfd):
    """What is said as a session joins, whose line gives the places LINES."""
    assert join(w, lines=lines, capfd=capfd)[0] == 0
    return said(capfd)


def test_the_users_own_file_is_never_changed(w, capfd):
    w.speaks(CHANGES)
    native, base, beside = w.home / ".conf.json", w.home / ".pr/conf.json", w.home / "conf.json"
    was = native.read_text()
    beside.write_text("the user's")  # by its name under the home
    for lines, more in ((("conf = read-write",), {}), ((), {"preset": "native"}), (("conf = read-only",), {}), (("conf = own join-scoped",), {})):
        assert w.ask(*lines, session=(), **more)[0] == 0
        assert joins(w, lines, capfd) == [] and native.read_text() == was and beside.read_text() == "the user's" and not base.exists(), lines


def test_a_change_that_cannot_be_made_is_said_and_the_session_starts(w, capfd):
    w.speaks("changes=(Change('conf.json', lambda text: 1 / 0, lambda at, why: 'no: ' + why, 'done'),)")
    assert w.ask("conf = own", session=())[0] == 0 and "no: division by zero" in said(capfd) and joins(w, ("conf = own",), capfd) == ["no: division by zero"]


# ---- by the package's own command line ----

def test_the_question_of_a_join_is_one_of_the_packages(w, capfd):
    """Over a pipe, as the engine asks it; and the answer is whole where the module prints."""
    w.on_disk("", "def session(asked): print('printed')\n")
    groups, env, _ = w.words()
    (pathlib.Path(w.path("@a")) / "keeper").mkdir(parents=True)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    q = subprocess.run(["bash", "-c", 'exec "$@" 3>&2 2>/dev/null', "_", sys.executable, "-I", "-B", root + "/agent_sandbox/__main__.py", "join", str(w.project), str(w.top / "profiles"), "asb", "pr", w.store.path, "", "1"], input=mounted.written({"given": groups["given"], "session": ["\udcff", ""]}).encode("utf-8", "surrogateescape"),
                       capture_output=True, env=env, cwd=w.project)
    assert (q.returncode, q.stdout, q.stderr) == (0, b"printed\n", b"words\0002\0\xff\0\0end\0000\0")
