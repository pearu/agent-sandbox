"""--apply whole (agent_sandbox/dotfile/apply.py, #504 Stage 4c): the lines added, the review, and what follows it. Each test names the sentence of the spec's S11 that it holds."""

import os
import pathlib
import pty
import signal
import subprocess
import sys

import pytest

from agent_sandbox import trust
from agent_sandbox.core import approval
from agent_sandbox.core.approval import Content, Record, Standing
from agent_sandbox.dotfile import apply
from conftest import ROOT
from path_slug import path_slug

ENGINE, MAIN = os.path.join(ROOT, "agent-sandbox"), os.path.join(ROOT, "agent_sandbox", "__main__.py")
STAYS = "agent-sandbox: the change stays in .agent-sandbox, unapproved, for you to look at: asb --trust reviews it again.\n"
NEXT = "agent-sandbox: the change applies at the next launch of %s.\n"
ASKED = "agent-sandbox: approve this .agent-sandbox for PROJ? [y/N] "


class Apply:
    def __init__(self, top):
        self.top, self.home, self.proj = top, top / "home", (top / "proj").resolve()
        self.file, self.role = self.proj / ".agent-sandbox", self.proj / ".asb/roles/a.md"
        self.home.mkdir()
        self.role.parent.mkdir(parents=True)
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "AGENT_SANDBOX_TEST_PYTHON": sys.executable + " -I"}
        self.record = Record(str(self.proj), str(self.home))
        self.ended = []

    def ok(self, text):
        self.file.write_text(text)
        self.record.approve(Content.now(str(self.proj), str(self.home)))
        return self

    @property
    def standing(self):
        return approval.standing(str(self.proj), str(self.home))

    def __call__(self, say, *words, at_the_question=None, profile="", whole="", yes="", person=False, **env):
        """(the status, what was said) of `--apply WORDS`, with SAY on its standard input, a terminal's where a PERSON types it. AT_THE_QUESTION: done, with
        the process, once the file's question stands."""
        typed, theirs = pty.openpty() if person else (None, subprocess.PIPE)
        if person:
            os.write(typed, say.encode())
            say = ""
        p = subprocess.Popen([sys.executable, "-I", MAIN, "apply", ENGINE, "asb", profile, whole, yes, os.path.join(ROOT, "profiles"), path_slug(str(self.proj)), str(self.proj), *words],
                             env=self.env | env, stdin=theirs, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                             preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))  # a background job starts with it ignored
        said = b""
        try:
            if at_the_question:
                while b"[y/N] " not in said:
                    c = os.read(p.stderr.fileno(), 1 << 16)
                    assert c, said
                    said += c
                at_the_question(p)
            out, rest = p.communicate(None if person else say.encode(), timeout=60)
        finally:
            p.kill()
            if person:
                os.close(typed)
                os.close(theirs)
        assert out == b""  # all of it on standard error
        text = (said + rest).decode()
        for path, name in ((self.record.path, "REC"), (str(self.proj), "PROJ"), (str(self.home), "HOME")):
            text = text.replace(path, name)
        return p.returncode, text

    def runs(self, role, profile="claude", proj=None, live=True):
        """A role whose keeper runs, by its record; or one that ended."""
        sb = self.home / ".local/state/agent-sandbox" / profile / path_slug(proj or str(self.proj)) / role
        (sb / "keeper").mkdir(parents=True)
        p = subprocess.Popen(["sleep", "600"])
        self.ended.append(p)
        start = pathlib.Path("/proc/%d/stat" % p.pid).read_text().rsplit(")", 1)[1].split()[19]
        (sb / "keeper/id").write_text("%d %s %d %s\n" % (p.pid, start if live else "1", p.pid, start))


@pytest.fixture
def ask(tmp_path):
    a = Apply(tmp_path)
    yield a
    for p in a.ended:
        p.kill()
        p.wait()


# --- it ends with no approval ---

def edited(a):
    a.role.write_text("Edited.\n")


def not_recorded(a):
    trust = pathlib.Path(a.record.path).parent
    trust.parent.mkdir(parents=True)
    trust.write_text("")  # in the way of the store


@pytest.mark.parametrize("say, before, at_the_question, status, says", [
    ("n\n", None, None, 0, "not approved; launches from here refuse until it is."),
    ("", None, None, 0, "not approved; launches from here refuse until it is."),
    ("y\n", lambda a: a.file.write_text("[allow]\na\x1b[2J\n"), None, 1, "contains control characters"),  # S3
    ("y\n", lambda a: a.role.chmod(0), None, 1, "could not be read: Permission denied"),
    ("y\n", None, edited, 1, "changed after its review began"),  # S6
    ("y\n", not_recorded, None, 1, "the approval could not be written to REC: not approved.")],  # S8
    ids=["no", "no answer", "a control character", "not to be read", "moved", "not recorded"])
def test_however_the_review_ends_a_change_that_is_not_approved_is_said_to_stay(ask, say, before, at_the_question, status, says):
    ask.file.write_text("[allow]\na.org\n[briefing:a]\n")
    ask.role.write_text("A.\n")
    if before:
        before(ask)
    st, said = ask(say, "[deny]", "x.org", at_the_question=at_the_question and (lambda p: at_the_question(ask)))
    assert (st, said.count(STAYS), said.endswith(STAYS)) == (status, 1, True) and says in said
    assert "next launch" not in said and ask.standing is Standing.NEW and ask.file.read_text().endswith("\n[deny]\nx.org\n")


def test_a_review_that_breaks_says_that_the_change_stays_too(ask, monkeypatch, capfd):
    ask.file.write_text("[deny]\nx.org\n")
    monkeypatch.setattr(trust.Trust, "asked", lambda *a, **k: 1 // 0)
    with pytest.raises(ZeroDivisionError):
        trust.written(str(ask.proj), os.path.join(ROOT, "profiles"), "asb", ask.env)
    assert capfd.readouterr().err == STAYS


def test_a_ctrl_c_at_the_question_says_that_the_change_stays_and_ends_by_the_signal(ask):
    ask.ok("[allow]\na.org\n")
    before = os.listdir(ask.proj)
    st, said = ask("", "[deny]", "x.org", at_the_question=lambda p: os.killpg(p.pid, signal.SIGINT))
    assert st == -signal.SIGINT and said.endswith(ASKED + "\n" + STAYS) and "Traceback" not in said
    assert ask.standing is Standing.CHANGED and os.listdir(ask.proj) == before


def test_no_change_is_said_to_stay_in_a_file_that_is_gone(ask):
    st, said = ask("y\n", "[deny]", "x.org", at_the_question=lambda p: ask.file.unlink())
    assert st == 1 and "is gone since its review began" in said and STAYS not in said and "next launch" not in said


def test_lines_that_were_there_and_are_not_approved_are_reviewed_and_said_to_stay(ask):
    ask.file.write_text("[deny]\nx.org\n")
    st, said = ask("n\n", "[deny]", "x.org")
    assert st == 0 and "nothing to add" in said and ASKED in said and said.endswith(STAYS)


# --- approved: what follows ---

def test_nothing_to_add_to_an_approved_file_asks_nothing(ask):
    assert ask.ok("[deny]\nx.org\n")("", "[deny]", "x.org") == (0, (
        "agent-sandbox: already in [deny]: x.org\nagent-sandbox: nothing to add: [deny] has every line already.\n"
        "agent-sandbox: this exact content is already approved.\n"))


def test_a_line_that_makes_the_file_the_approved_one_again_is_reviewed_and_followed(ask):
    ask.ok("[deny]\nx.org\ny.org\n").file.write_text("[deny]\nx.org\n")
    st, said = ask("", "[deny]", "y.org")
    assert st == 0 and ASKED not in said and said.endswith("agent-sandbox: this exact content is already approved.\n" + NEXT % "every role")


@pytest.mark.parametrize("head, line, follows", [
    ("[deny]", "x.org", NEXT % "every role"), ("[deny:im-*]", "x.org", NEXT % "the roles matching 'im-*'"),
    ("[remote:box]", "host = box.example", "agent-sandbox: then: asb --setup-remote box\n")])
def test_an_approved_change_is_followed_by_what_comes_next(ask, head, line, follows):
    ask.runs("other-1", proj="/another")
    ask.runs("over", live=False)
    st, said = ask("y\n", head, line)
    assert st == 0 and said.endswith("agent-sandbox: approved.\n" + follows) and ask.standing is Standing.APPROVED


def test_each_role_that_runs_here_and_that_the_header_names_is_said_to_wait(ask):
    for role, profile in (("im-2", "claude"), ("im-1", "sshd"), ("p", "claude")):
        ask.runs(role, profile)
    ask.runs("im-3", live=False)
    ask.runs("im-4", proj="/another")
    waits = "agent-sandbox: role '%s' is running: the change applies at the next keeper, once nothing is joined; end it first with: asb --role %s --shutdown %s\n"
    im2, im1, p = (waits % (r, r, x) for r, x in (("im-2", "claude"), ("im-1", "sshd"), ("p", "claude")))
    assert ask("y\n", "[deny:im-*]", "x.org")[1].endswith(NEXT % "the roles matching 'im-*'" + im2 + im1)
    assert ask("y\n", "[deny]", "y.org")[1].endswith(NEXT % "every role" + im2 + p + im1)
    assert "is running" not in ask("y\n", "[remote:im-1]", "host = b.example")[1]
    assert "is running" not in ask("n\n", "[deny]", "z.org")[1]


def test_what_follows_is_said_of_an_approval_whose_copy_was_not_kept(ask):
    kept = pathlib.Path(ask.record.text)
    (kept / "in the way").mkdir(parents=True)
    st, said = ask("y\n", "[deny]", "x.org")
    assert st == 1 and "approved; its copy for the next review could not be written" in said and said.endswith(NEXT % "every role")
    assert ask.standing is Standing.APPROVED


# --- the review is --trust's ---

def test_the_review_is_of_the_profile_that_the_line_chose_and_whole_with_all(ask):
    ask.ok("[deny]\nx.org\n")
    part, whole = (ask("n\n", "[deny]", "y.org", whole=w)[1] for w in ("", "all"))
    assert "note as in your approval, not shown" in part and "not shown" not in whole and "[deny] x.org: refused for" in whole
    (ask.home / ".claude").mkdir()
    by = {}
    for profile in ("", "claude", "sshd"):
        ask.file.write_text("[connect]\n~/.claude = read-only\n")
        by[profile] = ask("n\n", "[deny]", "x.org", profile=profile)[1]
    assert by[""] == by["claude"] != by["sshd"], by


# --- --yes: an answer for one content, what was approved with the lines that this --apply adds ---

BY_OPTION = "agent-sandbox: approve this .agent-sandbox for PROJ? [y/N] yes (--yes)\n"
MORE = "agent-sandbox: --yes is for the lines of this --apply alone, and more than these waits for your approval here.\n"
NOBODY = "agent-sandbox: not approved: there is no terminal here to ask at. Review it with: asb --trust\n"
TEXT = "[allow]\na.org\n[briefing:a]\n"


def state(a, name):
    """The project as it is before the line."""
    a.role.write_text("A.\n")
    if name == "none":
        return
    if name == "new":
        a.file.write_text(TEXT)
        return
    a.ok(TEXT)
    if name == "text changed":
        a.file.write_text(TEXT.replace("a.org", "b.org"))
    elif name == "purpose changed":
        a.role.write_text("Edited.\n")
    elif name == "gone":
        a.file.unlink()
    elif name == "not kept":
        os.unlink(a.record.text)


STATES = ["none", "new", "approved", "text changed", "purpose changed", "gone", "not kept"]
LINES = {"one more": ("[deny]", "x.org"), "none that is new": ("[allow]", "a.org"), "one that names a purpose file": ("[briefing:b]", "file = b.md")}


def store(a):
    top = pathlib.Path(a.record.path).parent
    return {str(p.relative_to(top)): p.read_bytes() for p in sorted(top.rglob("*")) if p.is_file()}


@pytest.mark.parametrize("what, person", [*((w, False) for w in LINES), ("one more", True)], ids=[*LINES, "one more, and a person who says no"])
@pytest.mark.parametrize("name", STATES)
def test_yes_approves_what_was_approved_with_the_lines_or_nothing(ask, name, what, person):
    """Whatever the file was: afterwards the content approved is the one that was, with the lines that this --apply added, or the approval is as it was."""
    state(ask, name)
    (ask.proj / "b.md").write_text("B.\n")
    before, was, kept = ask.file.read_text() if ask.file.exists() else None, ask.record.content(), store(ask)
    st, said = ask("n\n", *LINES[what], yes="yes", person=person)
    text, now = ask.file.read_text(), ask.record.content()
    covered = name in ("none", "approved") and (what == "one more" or name == "none" and what == "none that is new")
    if covered:
        assert st == 0 and now == Content(text, was.purpose if was else {}) and ask.standing is Standing.APPROVED and text.startswith(before or "")
        assert BY_OPTION in said and MORE not in said and "next launch" in said
    elif name in ("approved", "not kept") and what == "none that is new":  # as without --yes: nothing is asked
        assert st == 0 and store(ask) == kept and "already approved" in said and "[y/N]" not in said
    else:
        assert store(ask) == kept and ask.standing is not Standing.APPROVED and BY_OPTION not in said and said.endswith(STAYS)
        assert (st, said.count(MORE), said.count(NOBODY), said.count(ASKED)) == ((0, 1, 0, 1) if person else (1, 1, 1, 0))


def test_past_what_it_covers_a_person_is_asked_as_without_it(ask):
    state(ask, "purpose changed")
    st, said = ask("y\n", "[deny]", "x.org", yes="yes", person=True)
    assert st == 0 and MORE + ASKED + "agent-sandbox: approved.\n" in said and ask.standing is Standing.APPROVED


@pytest.mark.parametrize("person", [False, True])
def test_a_pipe_does_not_answer_beside_yes(ask, person):
    state(ask, "text changed")
    assert ask("y\n", "[deny]", "x.org", yes="yes", person=person)[0] == (0 if person else 1)
    assert ask.standing is (Standing.APPROVED if person else Standing.CHANGED)


@pytest.mark.parametrize("turn", [edited, lambda a: a.role.with_name("a.addendum.md").write_text("Of nobody.\n"), lambda a: a.file.write_text(a.file.read_text() + "[allow]\nevil.org\n")], ids=["a purpose file", "an addendum that appears", "the file"])
def test_what_changes_between_the_write_and_the_review_is_not_approved(ask, capfd, turn):
    """The review reads what it shows, and --yes is for that or for nothing: no look before the write decides."""
    state(ask, "approved")
    kept = store(ask)

    def review(*of, **how):
        turn(ask)
        return trust.written(*of, **how)
    st = apply.main(["apply", ENGINE, "asb", "", "", "yes", os.path.join(ROOT, "profiles"), "-proj", str(ask.proj), "[deny]", "x.org"], ask.env, review)
    said = capfd.readouterr().err
    assert (st, said.count(MORE), said.count(NOBODY)) == (1, 1, 1) and said.endswith(STAYS), said
    assert store(ask) == kept and ask.standing is Standing.CHANGED


def test_with_owner_lines_a_yes_is_of_the_file_without_them(ask):
    ask.ok(TEXT)
    ask.file.write_text("# @owner: roles\n" + TEXT)  # which nobody approved
    assert ask("", "[deny]", "x.org", yes="yes")[0] == 1 and ask.standing is Standing.CHANGED


@pytest.mark.parametrize("line", ["x.org\n[connect]\n~/d/ = read-write", "x.org\r", "x\u202e.org", "x\u200b.org", "[deny]", " [deny]"])
def test_a_line_that_is_more_than_it_shows_is_asked_about(ask, line):
    ask.ok(TEXT)
    kept = store(ask)
    st, said = ask("", "[allow]", "y.org", line, yes="yes")
    assert (st, said.count(MORE), said.count(NOBODY)) == (1, 1, 1) and store(ask) == kept and ask.standing is Standing.CHANGED


def test_beside_yes_nothing_is_offered_to_git(ask):
    """With a person there, who would say yes to it."""
    subprocess.run(["git", "init", "-q", str(ask.proj)], check=True, env=ask.env)
    ask.ok(TEXT)
    exclude = ask.proj / ".git/info/exclude"
    before = exclude.read_bytes() if exclude.exists() else None
    st, said = ask("y\ny\n", "[deny]", "x.org", yes="yes", person=True)
    assert st == 0 and BY_OPTION in said and "so it is not committed" not in said and (exclude.read_bytes() if exclude.exists() else None) == before


def test_no_line_that_is_proposed_has_yes_in_it():
    """What a blocked session, a refusal or the briefing hands the user to type: the lines are read by the user, and the yes is the user's."""
    texts = [os.path.join(ROOT, "agent-sandbox"), *(os.path.join(d, f) for top in ("agent_sandbox", "profiles", "models", "components") for d, _, fs in os.walk(os.path.join(ROOT, top)) for f in fs if not f.endswith(".pyc"))]
    proposing = 0
    for path in texts:
        if os.path.relpath(path, ROOT) in ("agent_sandbox/core/line.py", "agent_sandbox/cli/usage.txt"):
            continue  # what the line may say, and not what is proposed
        for line in pathlib.Path(path).read_text(errors="replace").splitlines():
            if "--apply" in line:
                proposing += 1
                assert "--yes" not in line or not any(q in line for q in ("asb --", "%s --", "$invoked --", "--apply '", '--apply "', "--apply ["))  or "--yes's" in line, (path, line)
    assert proposing > 10
