"""What a launch goes by of the project's .agent-sandbox, and for which role (agent_sandbox/launch/file.py, core/approval.now, #504, Stage 5a).

By the statements that it is written from: O, one reading, of which all that is said and handed on is a function; F, which file is honoured; R, the
role; G, what each standing lets a launch do; N, an answer that is not whole is none. How the engine goes by the answers:
tests/unit/gate.bats and one-reading.bats."""

import os
import pathlib
import subprocess
import sys

import pytest
from roles_harness import Host
from test_approval import Project, nonroot
from test_stores import started

from agent_sandbox.core import Refused, approval, sha256_text
from agent_sandbox.core.approval import Content, Standing
from agent_sandbox.launch import file as launch
from agent_sandbox.launch.file import Ends, Held, Line, held, kept
from agent_sandbox.launch.names import of_file
from conftest import ROOT

FILE = "[sandbox]\nrole = a\n[briefing:a]\n[connect:*]\n[deny]\nx.example\n"
MAIN = os.path.join(ROOT, "agent_sandbox/__main__.py")


@pytest.fixture
def p(tmp_path):
    return Project(tmp_path).put(text=FILE).role("a", "A.\n")


def approve(p):
    p.record.approve(p.now)
    return p


def stand(p, standing):
    """P in STANDING, its file FILE."""
    if standing in ("approved", "changed", "gone"):
        approve(p)
    if standing == "changed":
        p.put(text=FILE + "y.example\n")
    if standing in ("gone", "none"):
        p.dotfile.unlink()
    return p


def read(p, role=None, environment="", gate=True, profiles=()):
    return launch.read(str(p.path), str(p.home), Line(role, environment, "asb", gate), profiles)


def names(x):
    """The text and the digest that are handed on, as the engine is told them (launch/names.py)."""
    return {n.removeprefix("_lf_"): v for act, n, v in of_file(x) if act == "set"}


def purposes(x):
    """The purpose files of the same: each one's text, by its path."""
    return {path: text for act, path, text in of_file(x) if act == "purpose"}


STANDINGS = ["none", "new", "approved", "changed", "gone"]


# ---- O: one reading ----

def test_the_file_and_each_purpose_file_are_opened_once(p, monkeypatch):
    approve(p.role("b", "B.\n").put(text=FILE + "[briefing:b]\n"))
    opened, was, was_open = [], os.open, open
    monkeypatch.setattr(os, "open", lambda f, *a, **k: opened.append(os.path.basename(f)) or was(f, *a, **k))
    monkeypatch.setattr("builtins.open", lambda f, *a, **k: opened.append(os.path.basename(f)) or was_open(f, *a, **k))
    x = names(read(p))
    monkeypatch.undo()
    assert x["sha"] == sha256_text(p.dotfile.read_text())
    assert sorted(f for f in opened if f in (".agent-sandbox", "a.md", "b.md")) == [".agent-sandbox", "a.md", "b.md"]


@pytest.mark.parametrize("of", ["the file", "a purpose file"])
def test_a_change_right_after_the_reading_touches_nothing_of_the_answer(p, monkeypatch, of):
    before = list(of_file(read(approve(p))))
    f, was = (p.dotfile if of == "the file" else p.path / ".asb/roles/a.md"), Content.of

    def then_change(text, project, home):
        c = was(text, project, home)
        f.write_text("[sandbox]\nrole = other\n")
        return c
    monkeypatch.setattr(Content, "of", then_change)
    x = read(p)
    assert list(of_file(x)) == before and (names(x)["text"], x.role.name, purposes(x)) == (FILE, "a", {str(p.path / ".asb/roles/a.md"): "A.\n"})
    monkeypatch.undo()
    assert read(p).read.standing is Standing.CHANGED  # the next one judges it anew


def test_what_a_keeper_is_handed_is_the_text_that_was_judged_and_its_digest(p):
    x = names(read(approve(p)))
    assert (x["text"], x["sha"]) == (FILE, sha256_text(FILE))


def test_what_a_role_is_briefed_from_is_each_purpose_file_and_addendum_as_it_was_judged(p):
    p.role("b", "").role("a.addendum", "more\r\nno end").role("c", "C.\n").put(text=FILE + "[briefing:b]\n")  # b's is empty, c's no role reads
    at = str(p.path / ".asb/roles") + "/"
    want = {at + "a.md": "A.\n", at + "a.addendum.md": "more\r\nno end", at + "b.md": ""}
    assert purposes(read(p, gate=False)) == want == purposes(read(approve(p))) == purposes(read(p, role="b"))


@pytest.mark.parametrize("standing", ["none", "new", "changed", "gone"])
def test_no_text_that_is_not_in_force_is_handed_on(p, standing):
    x = read(stand(p, standing))
    assert (names(x)["text"], names(x)["sha"], x.policy, x.content, purposes(x)) == ("", "-", None, None, {})


# ---- in force ----

@pytest.mark.parametrize("standing", ["new", "changed", "approved"])
def test_with_no_gate_a_file_that_is_there_is_in_force(p, standing):
    x = read(stand(p, standing), gate=False)
    assert x.content.text == p.dotfile.read_text() and (x.refusal, x.to_review, x.not_needed, x.names_no_role) == ("", False, "", "")


@pytest.mark.parametrize("standing", ["none", "gone"])
def test_with_no_gate_a_file_that_is_not_there_is_none_whatever_was_approved(p, standing):
    x = read(stand(p, standing), gate=False)
    assert (x.read.standing, x.content, x.refusal, x.role.name) == (Standing.NONE, None, "", "default")


@pytest.mark.parametrize("bad", ["\x1b", "\0", "a\rb"])
@pytest.mark.parametrize("where, said", [("the file", ".agent-sandbox"), ("a purpose file", "purpose file "), ("an addendum", "addendum ")])
def test_a_control_character_is_not_taken_by_whatever_means_it_was_approved(p, bad, where, said):
    if where == "the file":
        p.put(text=FILE + "# %s\n" % bad)
    else:
        p.role("a" if where == "a purpose file" else "a.addendum", "x%s\n" % bad)
    x = read(approve(p))
    assert x.read.standing is Standing.APPROVED and x.content is None and names(x)["sha"] == "-" and purposes(x) == {}
    assert x.refusal.startswith(said) and "contains control characters" in x.refusal and bad not in x.refusal and str(p.home) not in x.refusal


def test_an_approved_file_that_is_not_taken_does_not_say_which_role_is_meant(p):
    x = read(approve(p.put(text=FILE + "# \1\n")))
    assert x.role == ("", "") and x.names_no_role == names(x)["unapproved"] == "asb does not take what .agent-sandbox says"
    assert x.not_needed == "asb does not take what .agent-sandbox says; this command does not need it."
    assert read(p, role="b").role == ("b", "--role") and read(p, environment="b").role == ("b", "AGENT_SANDBOX_ROLE")


def test_a_file_that_gives_no_policy_says_why_and_is_not_in_force(p):
    p.put(text=FILE + "[allow:+(a)]\nx.org\n")
    for gate in True, False:
        x = read(p, gate=gate)
        assert "line 7, section [allow:+(a)]: the role glob '+(a)' uses an extended pattern" in x.read.refused and x.content is None
    assert x.refusal == x.read.refused  # with no gate too nothing starts under it


def test_the_reason_is_said_of_plain_text_alone(p):
    p.put(text=FILE + "[allow:+(\x1b[2J)]\nx.org\n")
    why = read(p).read.refused
    assert "contains control characters" in why and "\x1b" not in why


@nonroot
@pytest.mark.parametrize("gate", [True, False])
def test_a_file_that_cannot_be_read(p, gate):
    approve(p).dotfile.chmod(0)
    x = read(p, gate=gate)
    assert x.content is None and x.read.refused == "" and x.refusal and (gate or x.refusal == "%s could not be read: Permission denied" % p.dotfile)


@pytest.mark.parametrize("make, standing", [("link", Standing.CHANGED), ("dangling", Standing.GONE), ("directory", Standing.GONE), ("fifo", Standing.GONE)])
def test_what_is_there_and_is_no_file_of_its_own(p, make, standing):
    approve(p)
    p.dotfile.rename(p.path / "elsewhere")
    {"link": lambda: p.dotfile.symlink_to("elsewhere"), "dangling": lambda: p.dotfile.symlink_to("nowhere"), "directory": p.dotfile.mkdir, "fifo": lambda: os.mkfifo(p.dotfile)}[make]()
    assert read(p).read.standing is standing and read(p).content is None
    assert approval.standing(str(p.path), str(p.home)) is standing


# ---- R: the role ----

@pytest.mark.parametrize("role, environment, name, where", [
    ("x", "y", "x", "--role"), (None, "y", "y", "AGENT_SANDBOX_ROLE"), (None, "", "a", ".agent-sandbox [sandbox] role")])
def test_the_role_is_the_lines_then_the_environments_then_the_files(p, role, environment, name, where):
    assert read(approve(p), role, environment).role == (name, where)


@pytest.mark.parametrize("standing, role", [("none", ("default", "default")), ("new", ("default", "default")), ("changed", ("", "")), ("gone", ("", ""))])
def test_a_file_that_is_not_in_force_names_no_role(p, standing, role):
    assert read(stand(p, standing)).role == role
    assert read(p, "x").role == ("x", "--role")


def test_a_file_in_force_that_names_none(p):
    assert read(approve(p.put(text="[deny]\nx.example\n"))).role == ("default", "default")


@pytest.mark.parametrize("name, ok", [("a", True), ("0.b_c-D", True), ("a" * 200, True), ("a" * 201, False), ("", False), ("a b", False), ("a/b", False), ("..", False), ("-a", False), ("é", False), ("a\n", False), ("٣", False)])
def test_a_roles_name(tmp_path, name, ok):
    why = read(Project(tmp_path), name).no_role
    assert why == "" if ok else why.startswith("role (--role): '%s' is not a role name -- a letter or digit" % name)


@pytest.mark.parametrize("name, ok", [("a", True), ("b-1", True), ("b", False), ("default", False)])
def test_a_role_matches_a_section_where_the_file_in_force_has_any(p, name, ok):
    approve(p.put(text="[connect:b-*]\n[allow:a]\n[allow:a]\nx.example\n"))
    assert read(p, name).no_role == ("" if ok else "role (--role): role '%s' matches no role section of .agent-sandbox (it has: a b-*). Refusing rather than running it with the "
                                     "unsuffixed policy alone; add [connect:*] if every name should be accepted." % name)
    p.put(text="[allow:zz]\n")
    assert read(p, name).no_role == ""  # not in force: it says nothing of roles


# ---- G: what each standing lets a launch do ----

REVIEW = "launch from a terminal to be asked, or review it with: asb --trust"


UNAPPROVED = ".agent-sandbox, or a purpose file it names, is not approved as it is now"


@pytest.mark.parametrize("standing, ask, refusal, verb, unnamed", [
    ("none", "", "", "", ""),
    ("approved", "", "", "", ""),
    ("new", "1", ".agent-sandbox is here but has never been approved. Refusing to launch until it is reviewed: %s (asb --trust --yes approves it without asking)" % REVIEW,
     ".agent-sandbox is here but has never been approved; this command does not need it.", ""),
    ("changed", "1", ".agent-sandbox, or a purpose file or addendum it names, has changed since you approved it (by you, by the agent, or by a pull). Refusing to launch until it is reviewed: " + REVIEW,
     UNAPPROVED + "; this command does not need it.", ".agent-sandbox has changed since you approved it"),
    ("gone", "1", "this project's approved .agent-sandbox is missing; its policy (memory scoping, paths, ports, ...) would silently fall back to the defaults. Refusing to launch: restore the file, "
     "launch from a terminal to be asked, or forget the approval with: asb --trust", UNAPPROVED + "; this command does not need it.", "this project's approved .agent-sandbox is missing")])
def test_what_is_said_of_each_standing(p, standing, ask, refusal, verb, unnamed):
    x = read(stand(p, standing))
    assert (x.to_review, x.refusal, x.not_needed, x.names_no_role) == (ask == "1", refusal, verb, unnamed)
    assert names(x)["unapproved"] == ("" if standing in ("none", "approved") else UNAPPROVED)


def test_a_purpose_file_that_changed_is_a_change(p):
    approve(p).role("a", "B.\n")
    assert read(p).read.standing is Standing.CHANGED and names(read(p))["sha"] == "-"


# ---- F, R2: what runs ----

@pytest.fixture
def host(tmp_path, capfd):
    h = Host(tmp_path)
    yield h
    h.end()


def join(h, role, p):
    d = h.state / "plain" / h.slug / role / "keeper/joined"
    d.mkdir(exist_ok=True)
    (d / str(p.pid)).write_text("%d %s\n" % (p.pid, started(p.pid)))


def asks(h, role, verb="", looks=False, why="WHY"):
    return held(str(h.state), "plain", h.slug, role, verb, looks, why)


def test_a_launch_goes_by_the_keepers_file_while_something_holds_it(host):
    assert asks(host, "a") == Held("a", False)
    k = host.runs("a")
    assert asks(host, "a") == Held("a", False)  # idle: it may be replaced
    join(host, "a", k)
    assert asks(host, "a") == Held("a", True) and asks(host, "b") == Held("b", False)
    k.kill()
    k.wait()
    assert asks(host, "a") == Held("a", False)


def test_a_line_that_looks_or_stops_goes_by_any_live_keepers(host):
    assert asks(host, "a", "shut down") == Held("a", False)
    host.runs("a")
    assert asks(host, "a", "shut down") == Held("a", True) == asks(host, "a", "agents", True)


def test_with_no_role_the_one_that_runs_is_meant(host):
    assert asks(host, "", "shut down", True) == Ends(0, "no role of this project is running")
    assert asks(host, "", "shut down") == Ends(1, "no role of this project is running, so there is nothing to shut down")
    host.runs("b")
    host.runs("c", "other")  # another profile's
    assert asks(host, "", "stop") == Held("b", True)
    host.runs("a")
    assert asks(host, "", "stop") == asks(host, "", "stop", True) == Ends(1, "WHY, so it cannot say which role is meant, and 2 are running (a b): name one with --role")


@pytest.mark.parametrize("name", ["..", "a/b", "../../x"])
def test_a_name_that_is_no_roles_leads_to_no_store(host, name):
    (host.state / "plain" / host.slug).mkdir(parents=True)
    host.runs(name)  # what the path leads to runs
    assert asks(host, name, "stop") == Held(name, False)


def test_what_runs_is_told_with_nothing_of_the_projects_read(host, monkeypatch):
    host.file("[deny]\nx.example\n")
    k = host.runs("a")
    join(host, "a", k)
    was = os.open
    monkeypatch.setattr(os, "open", lambda f, *a, **k: pytest.fail("opened %s" % f) if str(host.project) in str(f) else was(f, *a, **k))
    assert asks(host, "a") == Held("a", True)


def test_what_a_keeper_was_started_by_is_read_from_its_own_copy_alone(host):
    at = host.state / "plain" / host.slug / "a"
    (at / "keeper").mkdir(parents=True)
    copy, record = at / "keeper/dotfile.copy", at / "keeper/dotfile"
    record.write_text("-\n")
    assert kept(str(at), ("plain",)) is None  # its launch had no file
    record.write_text("0a1b\n")
    copy.write_text("[deny]\nx.example\n[plain]\nk = v\n")
    p = kept(str(at), ("plain",))
    assert [e.value for e in p.for_role("a").many("deny")] == ["x.example"] and p.profiles == {"plain"}
    copy.write_text("[allow:+(a)]\nx\n")
    with pytest.raises(Refused) as e:
        kept(str(at), ())
    assert e.value.status == 1 and "extended pattern" in e.value.messages[0]


@nonroot
@pytest.mark.parametrize("gone", ["the copy", "the keeper", "neither, and it cannot be read"])
def test_a_keepers_copy_that_cannot_be_read_is_no_file_that_says_nothing(host, gone):
    at = host.state / "plain" / host.slug / "a"
    (at / "keeper").mkdir(parents=True)
    if gone != "the keeper":
        (at / "keeper/dotfile").write_text("0a1b\n")
    if gone.startswith("neither"):
        (at / "keeper/dotfile.copy").touch(mode=0)
    with pytest.raises(Refused) as e:
        kept(str(at), ())
    assert e.value.status == 1 and e.value.messages[0].startswith("role 'a': asb could not read the .agent-sandbox that it was started by") and "Run this again" in e.value.messages[0]


# ---- the question that no line asks any more, and N ----

def test_the_second_answer_names_the_role_only_where_it_found_it():
    assert dict(launch.of_held(Held("a", True), "a")) == {"copy": "1"}
    assert dict(launch.of_held(Held("a", False), "")) == {"role": "a", "from": "the one that runs", "copy": ""}
    assert dict(launch.of_held(Ends(1, "why"), "")) == {"end": "1", "say": "why"}


def run(*argv, env, stdin=b""):
    return subprocess.run([sys.executable, "-I", MAIN, *argv], env=env, input=stdin, capture_output=True, check=False)


def test_an_answer_ends_with_the_record_that_closes_it(p, host):
    """The second question's, and that of a text that the first did not have; the first's: test_entry.py."""
    env = {"HOME": str(p.home), "PATH": "/usr/bin:/bin"}
    r = run("dotfile", str(p.home), "role=a", "agent=x", "--", "plain", env=env, stdin=b"\0[deny]\nx.example\n\0")
    assert r.returncode == 0 and b"%a\0=command\0x\0" in r.stdout and b"file\0" not in r.stdout and r.stdout.endswith(b"-\0end\0\0closed\0\0\0")
    r = run("held", str(host.state), "plain", host.slug, "a", "", "0", "", env=env)
    assert r.stdout == b"file\0copy\0\0closed\0\0\0"


def test_a_failure_anywhere_under_the_first_question_ends_the_process_with_no_answer(p, tmp_path):
    tree = tmp_path / "tree"
    subprocess.run(["cp", "-r", os.path.join(ROOT, "agent_sandbox"), str(tree)], check=True)
    f = tree / "launch/file.py"
    old = "    now = approval.now(project, home, line.gate)\n"
    assert f.read_text().count(old) == 1
    f.write_text(f.read_text().replace(old, '    raise ValueError("put in by the test")\n'))
    ask = ["bash", "-c", '"$@" 3>&1 1>/dev/null', "_", sys.executable, "-I", str(tree / "__main__.py"), "line", "/e", "/s", "asb", "/nowhere", "", "-p", "/x", "-x", "", "/m", "", "first", "--", "--check"]
    r = subprocess.run(ask, env={"HOME": str(p.home), "PATH": "/usr/bin:/bin"}, cwd=p.path, capture_output=True, check=False)
    assert r.returncode == 1 and r.stdout == b"" and b"put in by the test" in r.stderr


def test_the_path_of_a_project_is_its_own(p, tmp_path):
    """The approval is by the project's path: by a link to it there is none, so the engine gives the resolved one."""
    link = pathlib.Path(tmp_path / "link")
    link.symlink_to(p.path)
    approve(p)
    assert launch.read(str(link), str(p.home), Line(), ()).read.standing is Standing.NEW
