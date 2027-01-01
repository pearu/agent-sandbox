"""What a launch tells its session (agent_sandbox/launch/briefs.py, #504, Stage 5a), by the launch's own question: each sentence of a place beside the mount that the same launch made there, as a sentence by itself can be right of another launch;
what the text has of the rest that the launch decided; when its files are written, and what stops them; and the record of the purpose. The words themselves, by every value: test_briefing.py."""

import hashlib
import json
import os
import pathlib

import pytest

from agent_sandbox.core import files
from agent_sandbox.core.external import git
from agent_sandbox.core.logins import Login
from agent_sandbox.launch import briefing, briefs, mounted
from agent_sandbox.launch.given import Briefed
from mounts_harness import mounting
from plan_harness import World

INSIDE = "/run/agent-sandbox"
FILES = {"briefing.md", "hook-SessionStart.json", "hook-SubagentStart.json", "apply-section", "restart", "telemetry-hosts", "refused.log", "summary"}
PROJECTS = "[channel:projects]\n{base}/projects/\n"


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


@pytest.fixture
def seen(monkeypatch):
    """The values of each text that is made."""
    found, real = [], briefing.files
    monkeypatch.setattr(briefing, "files", lambda v: found.append(v) or real(v))
    return found


def told(w, *lines, **more):
    """What the session of a launch is told: the whole text, and the short form; and what is bound: each place, by the last of bwrap's words for it, the option and the source."""
    status, _, args = w.ask(*lines, briefing=True, **more)
    assert status == 0
    d = w.top / "session/briefing"
    bound = {}
    for n, x in enumerate(args[:-2]):
        if mounting(x):
            bound[args[n + 2]] = x.removesuffix("-judged").removesuffix("-own"), args[n + 1]
        elif x == "--tmpfs":
            bound[args[n + 1]] = x, ""
    return (d / "briefing.md").read_text(errors="surrogateescape"), json.loads((d / "hook-SubagentStart.json").read_text())["hookSpecificOutput"]["additionalContext"], bound


def row(text, begins):
    """The item of the text that BEGINS so, without that."""
    (one,) = [x for x in text.split("\n") if x.startswith("- " + begins)]
    return one.removeprefix("- " + begins)


def reached(text):
    """The list of where the user reaches what the session writes."""
    return text.partition("Where the user reaches your files, on the host:\n\n")[2].partition("\n\n## ")[0].replace("\n  ", " ").split("\n")


# ---- a place, by its mount ----

def test_each_place_is_said_as_it_is_bound(w):
    """In the order in which they were said; where it is on the host is where its mount is from."""
    for d in "sub", "co", "se", "la", "ro":
        (w.project / d).mkdir(exist_ok=True)
    slot = lambda kind, at: w.store.slot("", kind, w.path(at))  # noqa: E731
    text, short, bound = told(w, "./sub/ = read-write", "./ro/ = read-only", "./co/ = copy", "./se/ = seed-only", "./la/ = copy-on-write", "~/f = own", "./run/ = own run-scoped", "~/o/ = own join-scoped", "~/d/ = read-write outside:~/o", "docs = own")
    p = str(w.project)
    assert row(text, "writable: ") == "%s, %s/sub, %s; kept: ~/f (yours, across launches)" % (p, p, w.path("~/d")) and "Writable: " + row(text, "writable: ") + ";" in short
    assert row(text, "extra read-only paths: ") == p + "/ro"
    assert reached(text) == [
        "- the project (read-write) is the project directory itself, " + p, "- ./sub/ (read-write) is, on the host, the user's own %s/sub" % p,
        "- ./co/ (copy) is, on the host, %s -- this role's copy, not the user's %s/co" % (slot("copy", "./co"), p), "- ./se/ (seed-only) is, on the host, " + slot("seed-only", "./se"),
        "- ./la/ (copy-on-write): a file you write into it is in this role's layer, not in the user's %s/la -- on the host, under %s" % (p, slot("upper", "./la")),
        "- ~/f (own) is, on the host, " + slot("own", "~/f"), "- ./run/ (own) is, on the host, " + w.store.slot("", "own", w.path("./run"), "run-scoped"), "- ~/o/ (own, join-scoped): a store per join, not one path on the host", "- ~/d/ (read-write) is, on the host, the user's own " + w.path("~/o")]
    ways = {"./sub": ("--bind", p + "/sub"), "./ro": ("--ro-bind", p + "/ro"), "./co": ("--bind", slot("copy", "./co")), "./se": ("--bind", slot("seed-only", "./se")), "./la": ("--tmpfs", ""), "~/f": ("--bind", slot("own", "~/f")), "~/d": ("--bind", w.path("~/o"))}
    assert {at: bound[w.path(at)] for at in ways} == ways and bound[p] == ("--bind", p)


def test_a_project_that_the_shell_has_with_two_slashes_is_named_with_one(w, monkeypatch):
    """`cd //home/me` leaves them in PWD: in what the session is told, and in bwrap's words."""
    main, p = mounted.main, str(w.project)
    monkeypatch.setattr(mounted, "main", lambda argv, *more: main(["/" + argv[0], *argv[1:]], *more))
    text, short, bound = told(w, "./sub/ = read-only")
    assert bound[p] == ("--bind", p) and bound[p + "/sub"] == ("--ro-bind", p + "/sub") and not [x for x in bound if x.startswith("//")]
    assert row(text, "writable: ") == p and row(text, "extra read-only paths: ") == p + "/sub" and "/" + p not in text + short


def test_a_place_that_is_a_link_is_where_that_led(w):
    """Once it is approved: the host's path is that of the mount as it is in the end, wherever the link moved it."""
    w.link("./l", "~/o")
    w.approve("./l", "read-write")
    text, _, bound = told(w, "./l/ = read-write")
    assert w.path("./l") not in bound and bound[w.path("~/o")] == ("--bind", w.path("~/o")) and reached(text)[1:] == ["- ./l/ (read-write) is, on the host, the user's own " + w.path("~/o")]
    assert row(text, "writable: ") == "%s, %s/l" % (w.project, w.project)
    text, _, bound = told(w, "./l/ = read-write", "~/o/ = own")  # another line governs there: that place is the role's store, and not the user's own
    assert bound[w.path("~/o")] == ("--bind", w.store.slot("", "own", w.path("~/o"))) and [x.partition(" (")[0] for x in reached(text)[1:]] == ["- ~/o/"] and row(text, "writable: ") == "%s; kept: ~/o/ (yours, across launches)" % w.project


def test_a_place_that_is_not_bound_is_in_no_list(w):
    """One that is not there; and, under `native`, one that lies elsewhere. Nor is what asb adds itself."""
    text, short, bound = told(w, "./lacks/ = read-write", "./lacks2/ = read-only")
    assert not [x for x in bound if "lacks" in x] and "lacks" not in text + short and row(text, "extra read-only paths: ") == "none"
    (w.project / ".agent-sandbox").write_text("")
    given = w.given
    w.given = lambda *a, **kw: (c := given(*a, **kw)) and c.each.update({w.path("./.agent-sandbox"): given("./.agent-sandbox = read-only").each[w.path("./.agent-sandbox")]._replace(where="built in, #143")}) or c
    text, _, bound = told(w, "~/x/ = read-write outside:~/o", "./sub/ = own", preset="native")
    assert bound[w.path("./.agent-sandbox")][0] == "--ro-bind" and w.path("~/x") not in bound and "~/x" not in text and w.path("~/x") not in text and row(text, "extra read-only paths: ") == "none"
    assert row(text, "writable: ") == "%s; kept: ./sub/ (yours, across launches)" % w.project


def test_what_stands_at_a_lines_place_in_its_stead_is_not_the_lines(w):
    """A channel's own store, where the line's path is not there; conda's environment, or the system's own, where `native` moves nothing; and a blank of the profile's."""
    os.rmdir(w.path("~/.pr/docs"))
    (w.project / "e").mkdir()
    for lines, at, source, more in ((("~/.pr/docs/ = read-write", "docs = own"), "~/.pr/docs", w.store.slot("docs", "own", w.path("~/.pr/docs")), {}), (("./e/ = read-write outside:~/o",), "./e", w.path("./e"), {"preset": "native", "conda": ("./e", "read-write", "")}),
                                    (("/var/tmp/ = read-write outside:~/o",), "/var/tmp", "/var/tmp", {"preset": "native"}), (("~/.pr/scratch/ = own",), "~/.pr/scratch", "", {})):
        text, _, bound = told(w, *lines, **more)
        assert bound[w.path(at)][1] == source and row(text, "writable: ") == str(w.project) and len(reached(text)) == 1, lines


@pytest.mark.parametrize("mode, how, writes, reads, reach", [
    ("read-write", "--bind", "%s", "none", "- the project (read-write) is the project directory itself, %s"), ("read-only", "--ro-bind", "nothing in the project", "%s (the project)", "- none: nothing this session can write is a file the user can reach"),
    ("copy-on-write", "--tmpfs", "%s (copy-on-write: your writes stay in this role and never reach the project)", "none", "- the project (copy-on-write): a file you write into it is in this role's layer, not in the user's tree -- %s/X is, on the host, @a/@project/upper/X")])
def test_the_project_is_said_as_it_is_bound(w, mode, how, writes, reads, reach):
    text, _, bound = told(w, "project = " + mode)
    of = lambda x: x % w.project if "%s" in x else x  # noqa: E731
    assert bound[str(w.project)][0] == how and (row(text, "writable: "), row(text, "extra read-only paths: ")) == (of(writes), of(reads)) and [w.said(x).replace(".", "") for x in reached(text)] == [w.said(of(reach)).replace(".", "")]


@pytest.mark.parametrize("mode", ["read-write", "read-only", "copy-on-write"])
def test_from_the_home_the_blank_at_the_projects_path_is_no_project(w, mode):
    w.project = w.home
    text, short, bound = told(w, "project = " + mode, "~/o/ = own")
    assert bound[str(w.home)] == ("--tmpfs", "") and row(text, "writable: ") == "nothing in the project; kept: ~/o/ (yours, across launches)" and row(text, "extra read-only paths: ") == "none"
    assert reached(text) == ["- ~/o/ (own) is, on the host, " + w.store.slot("", "own", w.path("~/o"))] and "Writable: nothing in the project;" in short and "- $HOME is read-only" in text
    text, _, bound = told(w, "project = read-write")
    assert reached(text) == ["- none: nothing this session can write is a file the user can reach"]


@pytest.mark.parametrize("mode", ["read-write", "read-only", "copy-on-write"])
def test_from_the_home_under_native_the_home_is_the_project(w, mode):
    """Whatever mode it was to have: it is the host's whole, to be written."""
    w.project = w.home
    text, short, bound = told(w, "project = " + mode, preset="native")
    home = str(w.home)
    assert bound[home] == ("--bind", home) and row(text, "writable: ") == home and row(text, "extra read-only paths: ") == "none" and reached(text) == ["- the project (read-write) is the project directory itself, " + home]
    assert "- $HOME is the host's own, writable\n" in text and "Writable: %s." % home in short


@pytest.mark.parametrize("line, preset, sees", [("projects = own", "shared", False), ("projects = read-write", "shared", True), ("projects = read-only", "shared", True), ("projects = copy", "shared", True), ("projects = seed-only", "shared", True),
                                                ("projects = copy-on-write", "shared", True), ("", "native", True), ("projects = own", "native", False), ("", "isolated", False)])
def test_other_projects_are_in_view_where_the_hosts_store_of_them_is_or_a_copy(w, line, preset, sees):
    """At `own` the channel has a mount too, of a store of the role's, under `native` as well, where else it has none, as the home shows it."""
    (w.home / ".pr/projects/other").mkdir(parents=True)
    w.profile(PROJECTS).on_disk(PROJECTS)
    text, short, bound = told(w, *filter(None, [line]), preset=preset)
    at = w.path("~/.pr/projects")
    assert (at in bound) is (preset != "native" or line != "")
    if line == "projects = own" or preset == "isolated":
        assert bound[at][1].startswith(w.store.path + "/projects/own/")
    assert ("every project's memory and transcripts are visible.\n" in text, "Other projects: every project is visible." in short) == (sees, sees) and ("only this project. Other projects are not in view.\n" in text) is not sees


def test_a_store_of_them_that_is_not_there_yet_is_in_view_by_the_bases_own_directory(w):
    """At a user's first launch: nothing is mounted for the channel, and what another project's session leaves there is seen."""
    w.profile(PROJECTS).on_disk(PROJECTS)
    text, _, bound = told(w, "projects = read-write")
    assert w.path("~/.pr/projects") not in bound and bound[w.path("~/.pr")] == ("--bind", w.path("~/.pr")) and "every project's memory and transcripts are visible.\n" in text
    assert "only this project. Other projects are not in view.\n" in told(w, "projects = own")[0]


def test_with_no_channel_of_projects_none_is_in_view(w):
    text, short, _ = told(w)
    assert "only this project. Other projects are not in view.\n" in text and "Other projects: hidden; only this project is visible." in short
    assert "every project's memory and transcripts are visible.\n" in told(w, preset="native")[0]  # where the home is the host's whole


def test_a_share_is_named_by_its_line_where_a_memory_is_bound(w, seen):
    """A line that is a pattern is one line, whatever it matches; one whose project has no memory is not named, nor one that another line replaced."""
    for d in "one", "two":
        (w.home / "m" / d).mkdir(parents=True)
        (w.home / "m" / d / "MEMORY.md").write_text("CANARY")
    real = w.given
    at = {d: w.path("~/m/" + d) for d in ("one", "two", "none")}
    lines = (("/h/p/*", at["one"]), ("/h/p/*", at["two"]), ("/h/none", at["none"]), ("/h/two", at["two"]))

    def given(*a, **kw):
        c = real(*a, **kw)
        return type(c)(**{f: getattr(c, f) for f in c.__dataclass_fields__} | {"shares": lines})
    w.given = given
    text, short, bound = told(w, *("~/m/%s/ = read-only" % d for d in at))
    assert not [f for f in (w.top / "session/briefing").iterdir() if f.is_file() and b"CANARY" in f.read_bytes()]  # names, and nothing of what is shared
    assert at["none"] not in bound and "only this project, plus read-only memory of: /h/p/* /h/two.\n" in text and "Other projects: this project, plus 2 shared read-only." in short
    assert row(text, "extra read-only paths: ") == "%s, %s" % (at["one"], at["two"]) and seen[0].shares == ("/h/p/*", "/h/two")


def test_what_is_fixed_is_what_the_launch_pinned(w, seen, monkeypatch):
    text, _, bound = told(w, "./sub/in/ = own")
    assert seen[-1].fixed and set(seen[-1].pinned) == {w.path("./sub"), w.path("~/.pr/tmp")} and bound[w.path("./sub")] == ("--bind", w.path("./sub"))
    assert "cannot be renamed, removed or replaced (%s)" % ", ".join(seen[-1].pinned) in text
    told(w, "./sub/in/ = own", preset="native")
    assert seen[-1].pinned == () and not seen[-1].fixed
    real = mounted.pins.pinned
    monkeypatch.setattr(mounted.pins, "pinned", lambda *a: real(*a)._replace(fixed=False))
    told(w, "./sub/in/ = own")
    assert seen[-1].pinned and not seen[-1].fixed


def test_what_conda_has_is_what_is_bound_of_it(w, seen):
    (w.home / "cb/envs/e").mkdir(parents=True)
    text, short, bound = told(w, base="~/cb", conda=("~/cb/envs/e", "read-write", "~/c"))
    assert row(text, "conda: ") == "the host's `conda` at " + w.path("~/cb") and {w.path("~/cb"), w.path("~/cb/envs/e"), w.path("~/c")} <= bound.keys() and "  state, what conda writes, and the places" in text
    assert w.path("~/c") not in reached(text)[0] and len(reached(text)) == 1  # none of conda's is a place of a line's
    told(w)
    assert seen[-1].conda.base == seen[-1].conda.cache == ""


# ---- the rest of what was decided ----

def test_each_other_value_is_the_launchs(w, seen, monkeypatch):
    (w.home / ".config/agent-sandbox").mkdir(parents=True)
    allowlist = w.home / ".config/agent-sandbox/allowlist.txt"
    allowlist.write_bytes(b"# one\n\n\na.example\n  \n\t# two\n .b.example # x\n\xff\nlast.example")
    w.profile("[agent]\nlogin-renew = /in\ncommand = its-program\n").on_disk("[agent]\nlogin-renew = /in\ncommand = its-program\n", "profile_telemetry_hosts() { printf 't.example\\n.u.example\\n'; }\n")
    monkeypatch.setattr(git, "ssh_origin", lambda path, env: "%s of %s" % (env["HOME"], path))
    purpose = Briefed("/f", "f.md", (("/a", "a.md"),), "Do.\n")
    c = w.given
    w.given = lambda *a, **kw: type(x := c(*a, **kw))(**{f: getattr(x, f) for f in x.__dataclass_fields__} | {"lacking": ("gh: none",)})
    login = Login("due", "2026-01-31", 3)
    told(w, role="b-1", account=w.account, briefed=purpose, login=login, sections=True, invoked="asb2", proxy=("proxy", "8888"), allow=("x.example",))
    v = seen[-1]
    assert (v.role, v.restart, v.sections, v.agent, v.account, v.login, v.renews, v.native) == ("b-1", "asb2 --role b-1 --shutdown pr", True, "pr", "w", login, "/in", False)
    assert (v.allowlist, v.hosts, v.origin, v.telemetry, v.project) == (str(allowlist), 4, "%s of %s" % (w.home, w.project), ("t.example", ".u.example"), str(w.project))
    assert (v.reach.net.value, v.reach.allow, v.lacking, v.purpose, v.changed) == ("proxy", ("x.example",), ("gh: none",), purpose, False)
    allowlist.unlink()
    told(w, preset="native")
    v = seen[-1]
    assert told(w, role="default", itself="--profile pr") and seen[-1].restart == "asb --role default --shutdown --profile pr"
    assert (v.role, v.sections, v.account, v.login, v.native, v.hosts, v.purpose) == ("a", False, "", None, True, None, None)


def test_origin_is_the_projects_by_the_real_git_and_starts_no_program_of_the_repositorys(w, seen):
    mark = w.top / "mark"
    (w.top / "x").write_text("#!/bin/sh\ntouch %s\n" % mark)
    (w.top / "x").chmod(0o755)
    (w.project / ".git").mkdir()
    (w.project / ".git/HEAD").write_text("ref: refs/heads/main\n")
    for d in "objects", "refs":
        (w.project / ".git" / d).mkdir()
    (w.project / ".git/config").write_text('[core]\n\trepositoryformatversion = 0\n\tfsmonitor = %s/x\n\tpager = %s/x\n[remote "origin"]\n\turl = git@one.example:a/b.git\n' % (w.top, w.top))
    told(w)
    assert seen[-1].origin == "one.example" and not mark.exists()


# ---- the files ----

def test_the_files_are_there_for_every_launch_with_a_briefing_and_for_no_other(w):
    session, ours = w.top / "session", lambda args: [x for x in args if x.startswith(INSIDE) and not x.startswith(INSIDE + "-")]
    for preset in "shared", "native":
        assert w.ask(briefing=True, preset=preset, briefed=Briefed("/f", "f.md", (), "Do.\n"))[0] == 0
        assert {x.name for x in (session / "briefing").iterdir()} == FILES and (session / "briefing/summary").is_dir() and (session / "refused.log").read_bytes() == (session / "briefing/refused.log").read_bytes() == b""
        assert ours(w.ask(briefing=True, preset=preset)[2]) == [INSIDE, INSIDE + "/refused.log", INSIDE + "/summary"]
    os.unlink(w.store.path + "/purpose.sha256")
    status, _, args = w.ask(briefed=Briefed("/f", "f.md", (), "Do.\n"))
    assert status == 0 and ours(args) == [] and not (session / "briefing").exists() and not (session / "refused.log").exists() and not os.path.exists(w.store.path + "/purpose.sha256")


@pytest.mark.parametrize("name", ["briefing/summary", "briefing/briefing.md", "briefing/restart", "refused.log"])
def test_a_file_that_cannot_be_written_refuses_the_launch_before_anything_of_the_roles_is_made(w, capfd, monkeypatch, name):
    path, real, mkdir = str(w.top / "session" / name), files.own, os.mkdir

    def full(at, *a, does, **kw):
        if at == path:
            raise OSError(28, "No space left on device")
        return does(at, *a, **kw)
    monkeypatch.setattr(files, "own", lambda at, data: full(at, data, does=real))
    monkeypatch.setattr(os, "mkdir", lambda at, *a, **kw: full(at, *a, does=mkdir, **kw))
    (w.home / "d/in/f").write_text("x")
    w.words()
    before = w.tree_modes()
    status, _, args = w.ask("~/d/ = copy", "./no/ = own", briefing=True, briefed=Briefed("/f", "f.md", (), "Do.\n"))
    assert status == 1 and args is None and w.tree_modes() == before
    assert capfd.readouterr().err.splitlines()[-1] == "agent-sandbox: briefing: %s could not be written: No space left on device. Refusing to launch" % path


# ---- the record of the purpose ----

CHANGED = "agent-sandbox: role 'a': its purpose changed since its previous launch (its purpose file or an addendum); the session is told"
NOTICE = "agent-sandbox: this role's purpose has changed since its previous launch; "


def purpose(text):
    return Briefed("/f", "f.md", (), text)


@pytest.fixture
def launch(w, capfd):
    """A launch of a role with the purpose TEXT, None for none: is its session told that it has changed, and how often is the host?"""
    def one(text, *lines, **more):
        status, _, _ = w.ask(*lines, **{"briefing": True, "briefed": text and purpose(text), **more})
        first = w.top / "session/briefing/hook-SessionStart.json"
        return status, status == 0 and first.exists() and NOTICE in first.read_text(), capfd.readouterr().err.splitlines().count(CHANGED)
    return one


def on_record(w):
    path = pathlib.Path(w.store.path) / "purpose.sha256"
    return path.read_text() if path.exists() else None


def digest(text):
    return hashlib.sha256(text.encode(errors="surrogateescape")).hexdigest() + "\n"


def test_a_role_is_told_once_that_its_purpose_has_changed(w, launch):
    assert launch("A.\n") == (0, False, 0) and on_record(w) == digest("A.\n")
    assert launch("A.\n") == (0, False, 0)
    assert launch("B.\n") == (0, True, 1) and on_record(w) == digest("B.\n")
    assert launch("B.\n") == (0, False, 0)
    assert launch("A.\udcff\n", quiet="1") == (0, True, 1) and on_record(w) == digest("A.\udcff\n")


def test_a_launch_that_is_not_the_roles_own_session_leaves_the_notice_for_that(w, launch):
    """An --exec, or a turn of --summarize: its files have the notice, as a session may join it, and the host is not told."""
    assert launch("A.\n", own=False) == (0, False, 0) and on_record(w) is None
    launch("A.\n")
    for _ in range(2):
        assert launch("B.\n", own=False) == (0, True, 0) and on_record(w) == digest("A.\n")
    assert launch("B.\n") == (0, True, 1) and launch("B.\n") == (0, False, 0)


def test_a_role_with_no_purpose_keeps_no_record(w, launch):
    assert launch(None) == (0, False, 0) and on_record(w) is None


def test_a_launch_that_is_refused_leaves_the_notice_for_the_next(w, launch, monkeypatch):
    """At a link that nobody approved; and at the last thing that it does."""
    launch("A.\n")
    w.link("./l", "../ext")
    assert launch("B.\n", "./l/ = read-write") == (1, False, 0) and on_record(w) == digest("A.\n")
    (w.project / "l").unlink()
    with monkeypatch.context() as m:
        m.setattr(files, "own", lambda path, data, real=files.own: (_ for _ in ()).throw(OSError(28, "full")) if path.endswith("bwrap.args") else real(path, data))
        with pytest.raises(OSError):
            launch("B.\n")
    assert on_record(w) == digest("A.\n") and launch("B.\n") == (0, True, 1)


def test_the_record_is_the_last_that_the_question_does(w, launch, monkeypatch):
    """Its answer is written by then: what fails before that uses no notice up."""
    there, real = [], briefs.Briefs.recorded
    monkeypatch.setattr(briefs.Briefs, "recorded", lambda self: there.append("end" in mounted.read(str(w.top / "session/question"))) or real(self))
    assert launch("A.\n")[0] == 0 and there == [True]


@pytest.mark.parametrize("there", ["a directory", "a FIFO", "an empty file", "a link"])
def test_what_is_no_record_says_nothing(w, launch, there):
    path = pathlib.Path(w.store.path) / "purpose.sha256"
    path.parent.mkdir(parents=True)
    (w.top / "other").write_text("x\n")
    {"a directory": path.mkdir, "a FIFO": lambda: os.mkfifo(path), "an empty file": path.touch, "a link": lambda: path.symlink_to(w.top / "other")}[there]()
    assert launch("A.\n")[:2] == (0, False) and (w.top / "other").read_text() == "x\n"


def test_a_record_that_cannot_be_written_is_said_and_refuses_nothing(w, launch, capfd):
    path = pathlib.Path(w.store.path) / "purpose.sha256"
    path.mkdir(parents=True)
    assert w.ask(briefing=True, briefed=purpose("A.\n"))[0] == 0
    assert "agent-sandbox: briefing: could not record the purpose file's hash (%s); a change to it will not be noticed at the next launch" % path in capfd.readouterr().err.splitlines() and path.is_dir()
