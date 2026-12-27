"""asb --list and --list-all (agent_sandbox/roles/, #314, #355, T106): what is said of each role, in which order, from which of its records;
and what is made of the files that a sandbox writes, which are never as expected and never stop the list. The verb is run in this process;
as a user runs it: tests/unit/role-verbs.bats."""

import datetime
import json
import os
import pty
import shutil
import subprocess
import sys
import time

import pytest

from agent_sandbox.core import path_slug
from agent_sandbox.roles import listing
from conftest import ROOT
from test_stores import started

DAY = 86400
AGENT = "[agent]\nbase = ~/.plain\naccount-paths = login.json\naccount-expiry = login.json a.exp\nlogin-renew = /login\n"
LINE = "created 2026-12-01 10:00   active 2026-12-02 10:00   plain, base"
T = 1796205600  # 2026-12-02 10:00 UTC, when a conversation here was last written to


def rec(**kw):
    return json.dumps(kw) + "\n"


def user(text, at="2026-12-01T10:00:00Z", **kw):
    return rec(type="user", timestamp=at, message={"role": "user", "content": text}, **kw)


def title(text, kind="ai"):
    return rec(**{"type": kind + "-title", kind + "Title": text})


class Lister:
    """A state directory, two profiles, a project; and the verb."""

    def __init__(self, tmp, capfd, monkeypatch):
        self.tmp, self.capfd, self.home, self.profiles = tmp, capfd, tmp / "home", tmp / "profiles"
        self.project, self.state = tmp / "proj", self.home / ".local/state/agent-sandbox"
        self.project.mkdir()
        (self.home / ".plain").mkdir(parents=True)
        for name, text in (("plain", AGENT), ("other", "[agent]\n")):
            (self.profiles / name).mkdir(parents=True)
            (self.profiles / name / "profile.sh").write_text("exit 1\n")
            (self.profiles / name / "agent-sandbox").write_text(text)
        for k in ("LC_ALL", "LC_CTYPE", "XDG_STATE_HOME", "NO_COLOR"):
            monkeypatch.delenv(k, raising=False)
        monkeypatch.setenv("LANG", "C.UTF-8")
        monkeypatch.setenv("TZ", "UTC")
        time.tzset()
        monkeypatch.chdir(self.project)
        self.environ = {"HOME": str(self.home), "LANG": "C.UTF-8", "TZ": "UTC"}

    def store(self, role="a", *said, project=None, profile="plain", at=T, record=True):
        """A role's store: one conversation of the records SAID, last written to AT; the project on record."""
        project = str(project or self.project)
        sb = self.state / profile / path_slug(project) / role
        (sb / "transcripts/own").mkdir(parents=True)
        if record:
            (sb / "project").write_text(project + "\n")
        if said:
            self.talk(sb, "x", *said, at=at)
        os.utime(sb, (at, at))
        return sb

    def talk(self, sb, name, *said, at=T):
        d = sb / "transcripts/own/home_.plain_projects_p"
        d.mkdir(exist_ok=True)
        (d / (name + ".jsonl")).write_text("".join(said))
        os.utime(d / (name + ".jsonl"), (at, at))
        return d / (name + ".jsonl")

    def words(self, scope="here", word=""):
        return [str(self.profiles), "asb", path_slug(str(self.home / ".cache/agent-sandbox/account-login")), "" if scope == "all" else path_slug(str(self.project)), word]

    def __call__(self, scope="here", word="", status=0):
        self.capfd.readouterr()
        assert listing.main(self.words(scope, word), self.environ) == status
        sys.stdout.flush()
        out, err = self.capfd.readouterr()
        assert err == ""
        return out.splitlines()

    def roles(self, *a):
        """The roles listed, in order."""
        return [x.split()[0] for x in self(*a) if x.startswith("  ") and " created " in x]


@pytest.fixture
def ls(tmp_path, capfd, monkeypatch):
    yield Lister(tmp_path, capfd, monkeypatch)
    monkeypatch.undo()
    time.tzset()


# ---- which roles, in which order (L1, L2, L8, L11) ----


def test_this_projects_roles_the_newest_first_and_every_projects(ls):
    ls.store("old", user("one"), at=T - DAY)
    ls.store("newer", user("two"))
    ls.store("x", user("three"), project="/else/where", at=T + 60)
    here = [str(ls.project), "  newer   stopped   " + LINE, "    two",
            "  old     stopped   created 2026-12-01 10:00   active 2026-12-01 10:00   plain, base", "    one"]
    assert ls() == [*here, "To resume: asb --role ROLE --agent plain --resume"]
    assert ls("all") == ["/else/where", "  x   stopped   created 2026-12-01 10:00   active 2026-12-02 10:01   plain, base", "    three", *here,
                         "To resume: cd PROJECT_DIR && asb --role ROLE --agent plain --resume"]


def test_ties_go_by_name(ls):
    for r in ("b", "C", "a"):
        ls.store(r, user("x"))
    ls.store("a", user("x"), profile="other")
    for p, profile in (("/q", "other"), ("/p", "plain")):
        ls.store("a", user("x"), project=p, profile=profile)
    assert ls.roles() == ["C", "a", "a", "b"]
    assert [x for x in ls("all") if x in ("/p", "/q")] == ["/p", "/q"]
    assert [x.split("   ")[-1] for x in ls() if x.startswith("  a ")] == ["other, base", "plain, base"]


def test_a_project_is_one_block_whatever_the_profiles(ls):
    ls.store("a", user("x"))
    ls.store("b", user("x"), profile="other", record=False)
    assert ls().count(str(ls.project)) == 1 and ls.roles() == ["a", "b"] and "path is not recorded" not in "".join(ls())


def test_no_store_and_no_match_are_a_line_each(ls):
    assert ls() == ["asb --list: no role of this project has stores"]
    assert ls("all") == ["asb --list-all: no role has stores (nothing under %s)" % ls.state]
    ls.store("a", user("x"))
    assert ls("here", "Zz") == ["asb --list: no role of this project mentions 'Zz'"]
    assert ls("all", "Zz") == ["asb --list-all: no role of any project mentions 'Zz'"]


def test_the_scratch_project_of_a_login_is_left_out(ls):
    scratch = ls.home / ".cache/agent-sandbox/account-login"
    ls.store("account-login", user("x"), project=scratch)
    assert ls("all")[0].startswith("asb --list-all: no role has stores")
    ls.store("a", user("x"))
    assert ls.roles("all") == ["a"]


def test_a_projects_path_is_the_records_or_the_historys_or_the_slug(ls):
    history = "transcripts/own/home_.plain_history.jsonl"
    one = ls.store("a", project="/p/one")
    (one / history).write_text(rec(project="/WRONG"))
    two = ls.store("a", project="/p/two", record=False)
    (two / history).write_text(rec(display="x") + rec(project=7) + rec(project="/p/two") + rec(project="/WRONG"))
    three = ls.store("a", project="/p/three", record=False)
    (three / "project").write_text("\n")
    paths = [x for x in ls("all")[:-1] if x[0] != " "]
    assert sorted(paths) == ["-p-three  (the path is not recorded; this is the store's slug)", "/p/one", "/p/two"]
    # one store that says it is enough
    ls.store("b", project="/p/three", at=T - DAY)
    assert "/p/three" in ls("all")


def test_a_record_of_the_path_wins_over_another_roles_history(ls):
    for role, record in (("a", False), ("b", True)):
        ls.store(role, project="/p/one", record=record, at=T if record else T + 60)
    (ls.state / "plain/-p-one/a/transcripts/own/home_.plain_history.jsonl").write_text(rec(project="/WRONG"))
    assert ls("all")[0] == "/p/one"


# ---- a role's line (L3, L4) ----


def test_created_is_the_earliest_beginning_and_active_the_last_write(ls):
    sb = ls.store("a", user("new", "2026-11-05T00:00:00Z"))
    ls.talk(sb, "old", rec(type="mode"), rec(type="mode", timestamp="2026-11-01T01:00:00+01:00"), user("x", "2020-01-01T00:00:00Z"), at=T - DAY)
    ls.talk(sb, "none", rec(type="mode"), at=T - 2 * DAY)
    ls.talk(sb, "bad", rec(timestamp="soon"), user("x", "2020-01-01T00:00:00Z"), at=T - 3 * DAY)
    assert ls()[1] == "  a   stopped   created 2026-11-01 00:00   active 2026-12-02 10:00   plain, base"


def test_a_time_deeper_in_a_record_is_not_the_records_own(ls):
    """Claude Code's conversations begin with a file-history-snapshot."""
    ls.store("a", rec(type="file-history-snapshot", snapshot={"timestamp": "2020-01-01T00:00:00Z"}), user("x"))
    assert ls()[1] == "  a   stopped   " + LINE


def test_with_no_conversation_both_are_the_stores_time(ls):
    ls.store("a", at=T + 60)
    assert ls()[1:3] == ["  a   stopped   created 2026-12-02 10:01   active 2026-12-02 10:01   plain, base", "    no conversation"]


def test_what_is_no_conversation_counts_for_no_time(ls):
    sb = ls.store("a", user("x"))
    d = ls.talk(sb, "x", user("x")).parent
    os.mkfifo(d / "fifo.jsonl")
    (d / "dir.jsonl").mkdir()
    (d / "link.jsonl").symlink_to("/etc/hostname")
    assert ls()[1:3] == ["  a   stopped   " + LINE, "    x"]


def test_a_role_that_runs_and_how_many_are_joined(ls):
    me = "%d %s" % (os.getpid(), started(os.getpid()))
    for r, joined in (("a", 2), ("b", 0)):
        sb = ls.store(r, user("x"))
        (sb / "keeper/joined").mkdir(parents=True)
        (sb / "keeper/id").write_text("%s %s %s\n" % (me, me, me))
        (sb / "keeper/policy").write_text("account\tplain/now\tx\nversion\t2.0.0\tx\n")
        (sb / "account").write_text("plain\tlast\n")
        (sb / "version").write_text("plain\t1.0.0\n")
        for i in range(joined):
            (sb / "keeper/joined" / str(i)).write_text(me + "\n")
        os.utime(sb, (T, T))
    ls.store("c", user("x"))
    times = LINE.removesuffix("plain, base")
    assert [x for x in ls() if " created " in x] == ["  a   running (2 joined)   " + times + "plain 2.0.0, account now", "  b   running              " + times + "plain 2.0.0, account now",
                                                     "  c   stopped              " + LINE]


@pytest.mark.parametrize("days, said, renew", [(8, "", ""), (7, ", login due in 7 days", ""), (1, ", login due in 1 day", ""), (-1, ", login expired", ": ")])
def test_a_login_that_ends_soon_or_has_ended(ls, days, said, renew):
    work = ls.state / "plain/accounts/work"
    work.mkdir(parents=True)
    for d in (work, ls.home / ".plain"):
        (d / "login.json").write_text(json.dumps({"a": {"exp": (time.time() + days * DAY - 3600) * 1000}, "secret": "SECRET"}))
    ls.store("a", user("x"))
    (ls.store("b", user("x")) / "account").write_text("plain\twork\n")
    out = [x.rpartition("   ")[2] for x in ls() if " created " in x]
    assert out == ["plain, base" + said + (renew and renew + "run /login"), "plain, account work" + said + (renew and renew + "asb --agent plain --account work --login")]
    assert "SECRET" not in "".join(ls())


def test_an_account_that_the_store_does_not_name_is_not_said(ls):
    (ls.store("a", user("x")) / "account").write_text("plain\t../x\n")
    (ls.store("b", user("x")) / "account").write_text("plain\té\n")
    assert [x for x in ls() if " created " in x] == ["  a   stopped   " + LINE.removesuffix("   plain, base"), "  b   stopped   " + LINE.replace("base", "account é")]


# ---- the summary and the description (L5, L6) ----


def test_a_conversation_of_which_nothing_prints_is_one_still(ls, monkeypatch):
    sb = ls.store("a", user("привет мир"))
    monkeypatch.setenv("LANG", "C")
    assert ls()[2] == "    (no prompt text)"
    assert ls.roles("here", "ПРИВЕТ МИР") == ["a"]
    (sb / "summary").mkdir()
    (sb / "summary/line").write_text("\u200b \u200b\n")
    ls.talk(sb, "x", user("plain text"))
    assert ls()[2] == "    plain text"


@pytest.mark.parametrize("said, summary", [
    ([user("first"), user("second")], "first"),
    ([user("a\n b\t c")], "a b c"),
    ([user("x" * 200)], "x" * 100),
    ([user([{"type": "text", "text": "one"}, {"type": "image"}, {"type": "text", "text": "two"}])], "one two"),
    ([user("made", isMeta=True), user("typed")], "typed"),
    ([user("made", isMeta=True)], "(no prompt text)"),
    ([user("p"), title("one"), title("  two\n words ")], "two words"),
    ([title("agent's"), title("mine", "custom"), title("agent's later"), user("p")], "mine"),
    ([user("p"), title("mine", "custom"), title("", "custom")], "mine"),
    ([title("a title alone")], "no conversation"),
    ([rec(type="assistant", message={"content": "x"})], "no conversation"),
])
def test_the_summary(ls, said, summary):
    ls.store("a", *said)
    assert ls()[2] == "    " + summary


def test_the_newest_conversation_in_which_the_user_speaks_gives_it(ls):
    sb = ls.store("a", rec(type="mode"))
    ls.talk(sb, "y", user("yes"), at=T - 1)
    ls.talk(sb, "z", user("older"), at=T - 2)
    assert ls()[2] == "    yes"


def test_the_sessions_own_line_comes_before_a_title(ls):
    sb = ls.store("a", user("p"), title("t"))
    (sb / "summary").mkdir()
    for text, want in (("Mine  here\nsecond\n", "Mine here"), ("\nsecond\n", "t"), ("", "t"), ("x" * 5000, "x" * 4096)):
        (sb / "summary/line").write_text(text)
        assert ls()[2] == "    " + want
    ls.talk(sb, "x", rec(type="mode"))
    assert ls()[2] == "    no conversation"  # a session that has begun, and in which nothing was asked


def test_the_description(ls):
    sb = ls.store("a", user("p"))
    (sb / "summary").mkdir()
    d = sb / "summary/description.md"
    for text, want in (("# S\n\n  two\tx \n\t\n", ["# S", "  two x"]), ("1\n2\n\n3\n4\n5\n\n", list("12345")), ("1\n2\n3\n4\n5\n6\n", [*"12345", "full description: %s" % d]), ("\n", [])):
        d.write_text(text)
        assert ls()[3:-1] == ["    " + x for x in want]
        assert ls("all")[3:-1] == ["    description: %s" % d]


# ---- WORD (L7) ----


def test_a_word_is_looked_for_in_the_name_the_summary_and_every_conversation(ls):
    sb = ls.store("Name", user("the prompt"), title("A Title"))
    ls.talk(sb, "old", user("long ago"), at=T - DAY)
    (sb / "summary").mkdir()
    (sb / "summary/line").write_text("Own LINE\n")
    (sb / "summary/description.md").write_text("described\n")
    ls.store("else", user("x"))
    for w in ("nAME", "own line", "A TITLE", "Long Ago", "prompt"):
        assert ls.roles("here", w) == ["Name"], w
    assert ls.roles("here", "described") == ls.roles("here", "plain") == []
    assert ls.roles("here", "") == ["Name", "else"]


# ---- the line that resumes a role (L9) ----


def test_what_a_role_needs_on_the_line_that_resumes_it(ls):
    a, b = ls.store("a", user("x")), ls.store("b", user("x"))
    to = "To resume: asb --role ROLE%s --resume"

    def said(for_a, for_b):
        for sb, text in ((a, for_a), (b, for_b)):
            (sb / "agent").write_text(text)
        return [x for x in ls() if "resume" in x or "add --agent" in x]
    assert said("dotfile:[agent:a]\nplain --x\n", "dotfile:[agent]\nplain\n") == [to % ""]
    assert said("line\nplain\n", "line\nplain\n") == [to % " --agent plain"]
    assert said("line\nplain\n", "dotfile:[agent]\nplain\n") == [to % "", "  add --agent plain for: a"]
    assert said("line\nplain\n", "line\n/x/codex\n") == [to % "", "  add --agent /x/codex for: b", "  add --agent plain for: a"]
    assert said("", "line\nplain\n") == [to % " --agent plain"]  # no record: the profile


def test_an_agent_on_record_is_printed_as_text(ls):
    (ls.store("a", user("x")) / "agent").write_text("line\n/x/\x1b[31my\n")
    assert ls()[-1] == "To resume: asb --role ROLE --agent /x/[31my --resume"


# ---- at a terminal (L10) ----


def at_a_terminal(ls, *words, **environ):
    """What the command writes to a terminal of its own."""
    main, ours = os.path.join(ROOT, "agent_sandbox/__main__.py"), pty.openpty()
    p = subprocess.Popen([sys.executable, "-I", main, "list", *ls.words(*words)], env={**ls.environ, **environ}, cwd=ls.project, stdin=ours[1], stdout=ours[1], stderr=ours[1])
    os.close(ours[1])
    out = b""
    while True:
        try:
            more = os.read(ours[0], 1 << 16)
        except OSError:
            break
        if not more:
            break
        out += more
    os.close(ours[0])
    assert p.wait() == 0
    return out.decode().replace("\r\n", "\n").splitlines()


def test_the_project_is_bold_and_a_role_cyan_and_nothing_else(ls):
    ls.store("a", user("x"))
    ls.store("bb", user("x"), project="/p", record=False, at=T - DAY)
    plain = ls("all")
    coloured = list(plain)
    coloured[0], coloured[3] = ("\033[1m%s\033[0m" % x for x in (plain[0], plain[3]))
    coloured[1], coloured[4] = plain[1].replace("  a ", "  \033[36ma\033[0m "), plain[4].replace("  bb ", "  \033[36mbb\033[0m ")
    assert at_a_terminal(ls, "all") == coloured
    assert at_a_terminal(ls, "all", NO_COLOR="") == coloured
    assert at_a_terminal(ls, "all", NO_COLOR="1") == plain


# ---- a sandbox writes these files (G1, G2) ----

DIRTY = "a\x1b[31mb\u202ec\u009bd\x07e\x00f"
CLEAN = "a[31mbcdef"


def sandboxed(sb):
    """Each text that a sandbox writes and the list prints: its path, how TEXT is put there, and what the line that says it looks like."""
    talk = sb / "transcripts/own/home_.plain_projects_p/x.jsonl"
    return {
        "prompt": (talk, user, "    %s"), "title": (talk, lambda t: user("p") + title(t), "    %s"), "user's title": (talk, lambda t: user("p") + title(t, "custom"), "    %s"),
        "history": (sb / "transcripts/own/home_.plain_history.jsonl", lambda t: rec(project=t), "%s"),
        "line": (sb / "summary/line", str, "    %s"), "description": (sb / "summary/description.md", str, "    %s")}


NAMES = ["prompt", "title", "user's title", "history", "line", "description"]


@pytest.fixture
def written(ls):
    """A role with no project on record, beside one of another project, which is listed whatever becomes of the first."""
    sb = ls.store("a", user("prompt"), record=False)
    (sb / "summary").mkdir()
    ls.store("good", user("x"), project="/good", at=T - DAY)
    ls.sb = sb
    return ls


def good(out):
    return "/good" in out and any(x.startswith("  good   stopped   ") for x in out)


@pytest.mark.parametrize("name", NAMES)
def test_what_does_not_print_is_left_out(written, name):
    path, put, line = sandboxed(written.sb)[name]
    path.write_text(put(DIRTY), encoding="utf-8")
    out = written("all") if name != "description" else written()
    assert line % CLEAN in out, out
    assert all(c.isprintable() for x in out for c in x)


@pytest.mark.parametrize("name", NAMES)
def test_what_is_not_ascii_is_left_out_where_the_locale_is_not_utf_8(written, monkeypatch, name):
    path, put, line = sandboxed(written.sb)[name]
    path.write_text(put("\u00dbx \u26a0\ufe0f"), encoding="utf-8")  # its bytes have a 0x9b
    scope = "here" if name == "description" else "all"
    assert (line % "\u00dbx \u26a0\ufe0f") in written(scope)
    monkeypatch.setenv("LC_ALL", "C")
    out = written(scope)
    assert (line % "x ").rstrip() in [x.rstrip() for x in out] and all(x.isascii() for x in out)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("kind", ["link", "dangling", "fifo", "directory", "unreadable"])
def test_what_is_no_regular_file_is_as_none(written, name, kind):
    if kind == "unreadable" and os.geteuid() == 0:
        pytest.skip("root reads every file")
    path, put, _ = sandboxed(written.sb)[name]
    path.unlink(missing_ok=True)
    elsewhere = written.tmp / "elsewhere"
    elsewhere.write_text(put("SECRET"))
    {"link": lambda: path.symlink_to(elsewhere), "dangling": lambda: path.symlink_to("/nowhere"), "fifo": lambda: os.mkfifo(path), "directory": path.mkdir,
     "unreadable": lambda: (path.write_text(put("SECRET")), path.chmod(0))}[kind]()
    for scope, word in (("here", ""), ("all", ""), ("all", "good")):
        out = written(scope, word)
        assert "SECRET" not in "".join(out) and (scope == "here" or good(out))
        assert not any(x.startswith("    description: ") for x in out if name == "description") or kind == "unreadable"
    assert written.roles("all", "SECRET") == []


@pytest.mark.parametrize("name", NAMES)
def test_a_fifo_that_a_sandbox_holds_open_is_as_none(written, name):
    path, put, _ = sandboxed(written.sb)[name]
    path.unlink(missing_ok=True)
    os.mkfifo(path)
    fd = os.open(path, os.O_RDWR)
    try:
        for text in ("", put("SECRET")):  # nothing to read yet, and a text
            os.write(fd, text.encode())
            for scope in ("here", "all"):
                assert "SECRET" not in "".join(written(scope))
    finally:
        os.close(fd)


ODD = ["[]", '"timestamp user -title"', "7", "null", "{}", "[" * 200000, '{"type":"user","timestamp":' + "[" * 200000, "\udcff\udcfe", '{"type":"user"', '{"type":"user","message":"text"}',
       '{"type":"user","message":["x"]}', '{"type":"user","message":{"content":7}}', '{"type":"user","message":{"content":[7,{"type":"text"},{"type":"text","text":7},{"type":"text","text":["x"]}]}}',
       '{"type":["user"],"timestamp":"x"}', '{"type":{"-title":"user"}}', '{"type":"ai-title","aiTitle":["x"]}', '{"type":"custom-title"}', '["user"]', '["-title","project","timestamp"]',
       '{"project":["x"]}', '{"project":null}', '{"project":""}', '{"timestamp":7,"type":"mode"}', '{"timestamp":null}', '{"timestamp":"0001-01-01T00:00:00"}', '{"timestamp":"9999-12-31T23:59:59-23:59"}',
       '{"timestamp":"\\ud800","type":"user","message":{"content":"\\ud800"}}', '{"type":"user","message":{"content":"' + "9" * 5000 + '"}}', '{"timestamp":' + "9" * 5000 + "}"]


@pytest.mark.parametrize("name", ["prompt", "history"])
@pytest.mark.parametrize("line", ODD, ids=range(len(ODD)))
def test_a_record_that_is_none_ends_nothing(written, name, line):
    path = sandboxed(written.sb)[name][0]
    path.write_bytes((line + "\n").encode("utf-8", "surrogateescape"))
    out = written("all")
    assert good(out) and any(x.startswith("  a   ") for x in out)
    # and what follows it is read
    path.write_bytes((line + "\n").encode("utf-8", "surrogateescape") + (title("After", "custom") + user("p") if name == "prompt" else rec(project="/after")).encode())
    assert ("    After" if name == "prompt" else "/after") in written("all")


@pytest.mark.parametrize("text", [b"/p/\xff\n", b"\x1b[2J\n", b"/" + b"x" * 100000])
def test_a_project_on_record_that_is_odd_ends_nothing(written, text):
    (written.sb / "project").write_bytes(text)
    assert good(written("all"))


def test_no_more_of_the_line_and_the_description_is_read_than_their_bounds(written):
    for name, scope, bound in (("line", "all", 4096), ("description", "here", 1 << 16)):
        path = sandboxed(written.sb)[name][0]
        path.write_text("begins")
        os.truncate(path, 1 << 40)
        assert "    begins" in written(scope)
        path.write_text("x" * bound + "yz")
        assert "    " + "x" * bound in written(scope)
        path.unlink()


def test_a_long_conversation_is_read_to_its_end(written):
    sandboxed(written.sb)["prompt"][0].write_text(user("first") + rec(type="assistant", message={"content": "x" * 1000}) * 20000 + title("At the end"))
    assert "    At the end" in written("all") and written.roles("all", "at the END") == ["a"]


@pytest.mark.parametrize("at", [2 ** 33, 2 ** 40, -2 ** 40])
def test_a_time_that_no_calendar_has(written, at):
    path = sandboxed(written.sb)["prompt"][0]
    os.utime(path, (at, at))
    assert good(written("all"))


def test_how_a_time_is_said():
    assert listing._time(T) == datetime.datetime.fromtimestamp(T).strftime("%Y-%m-%d %H:%M")
    assert [listing._time(t) for t in (2.0 ** 62, -2.0 ** 62, float("inf"), float("nan"))] == ["at no known time"] * 4


def test_what_goes_while_it_is_listed_ends_nothing(written, monkeypatch):
    path = sandboxed(written.sb)["prompt"][0]
    lstat = os.lstat

    def gone(p, *a, **kw):
        if str(p) == str(path):
            path.unlink(missing_ok=True)
        return lstat(p, *a, **kw)
    monkeypatch.setattr(os, "lstat", gone)
    assert "    no conversation" in written("all")
    monkeypatch.setattr(os, "lstat", lstat)

    entry = listing.entry

    def store_gone(store, word):
        if store.path == str(written.sb):
            shutil.rmtree(store.path)
        return entry(store, word)
    monkeypatch.setattr(listing, "entry", store_gone)
    out = written("all")
    assert good(out) and not any(x.startswith("  a   ") for x in out)


# ---- the verb ----


def test_it_writes_nothing_and_runs_no_profile(ls):
    ls.store("a", user("x"))

    def tree():
        return sorted((os.path.join(d, n), os.lstat(os.path.join(d, n)).st_mtime_ns) for d, ds, fs in os.walk(ls.tmp) for n in ds + fs)
    was = tree()
    main = os.path.join(ROOT, "agent_sandbox/__main__.py")
    p = subprocess.run([sys.executable, "-I", main, "list", *ls.words()], env=ls.environ, cwd=ls.project, capture_output=True, text=True)
    assert (p.returncode, p.stderr, p.stdout.splitlines()) == (0, "", ls())  # its profile.sh ends whoever reads it as a script
    assert tree() == was
