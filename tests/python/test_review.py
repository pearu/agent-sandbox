"""The review of a project's .agent-sandbox (agent_sandbox/trust/review.py, #504 Stage 4c): what it
shows, the question, and what a yes does. Each test names the statement of the spec that it holds.

review_answers.json has what the engine's own review said of projects that were approved and then
changed, by its output alone: those where the words are the same. PROJ is the project."""

import collections
import functools
import json
import os
import pathlib
import pty
import random
import re
import select
import shutil
import signal
import subprocess
import sys

import pytest

from agent_sandbox.core import approval, contract, terminal
from agent_sandbox.core.approval import Content, Record, Standing
from agent_sandbox.core.external import profile
from agent_sandbox import trust
from agent_sandbox.trust import review
from agent_sandbox.trust.notes import Facts
from conftest import ROOT

ANSWERS = json.loads(pathlib.Path(__file__).with_name("review_answers.json").read_text(encoding="utf-8"))
HOW = "what does not print is shown as cat -v shows it"
TEXT = "[connect:*]\n[briefing:a]\n[allow]\nexample.com\n[permissions]\nRead\n"
NO = "agent-sandbox: not approved; launches from here refuse until it is.\n"
ASKED = "agent-sandbox: approve this .agent-sandbox for PROJ? [y/N] "
SAME = "agent-sandbox: this exact content is already approved.\n"


class Project:
    def __init__(self, top, capfd, monkeypatch):
        self.home, self.proj, self.capfd, self.patch = top / "home", top / "proj", capfd, monkeypatch
        self.file, self.roles = self.proj / ".agent-sandbox", self.proj / ".asb/roles"
        self.roles.mkdir(parents=True)
        self.home.mkdir()
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        self.record = Record(str(self.proj), str(self.home))

    def put(self, text=TEXT, **roles):
        self.file.write_bytes(text.encode("utf-8", "surrogateescape"))
        for f, t in (roles or {"a": "A.\n"}).items():
            (self.roles / (f.replace("__", ".") + ".md")).write_text(t)
        return self

    def ok(self):
        self.record.approve(Content.now(str(self.proj), str(self.home)))
        return self

    def facts(self, **more):
        names = ("claude", "sshd")
        dirs = {n: os.path.join(ROOT, "profiles", n) for n in names}
        cs = {n: contract.read(n, d, pathlib.Path(d, "agent-sandbox").read_text(encoding="utf-8"), "", str(self.home), self.env) for n, d in dirs.items()}
        return Facts(str(self.proj), str(self.home), "/s", "/r", cs, functools.partial(profile.said, self.env), **more)

    def said(self, run, say=""):
        """(the status, what was said) of RUN, with SAY on standard input."""
        r, w = os.pipe()
        os.write(w, say.encode())
        os.close(w)
        old = os.dup(0)
        os.dup2(r, 0)
        try:
            self.capfd.readouterr()
            status = run()
            self.left = os.read(0, 100).decode()
        finally:
            os.dup2(old, 0)
            os.close(old)
            os.close(r)
        got = self.capfd.readouterr()
        assert got.out == ""  # S4: all of it on standard error
        return status, got.err.replace(self.record.path, "REC").replace(str(self.proj), "PROJ").replace(str(self.home), "HOME")

    def trust(self, say="n\n", facts=None, **how):
        return self.said(lambda: review.trust(facts or self.facts(), self.env, **how), say)

    def check(self, **facts):
        return self.said(lambda: review.check(self.facts(**facts), self.env))

    @property
    def standing(self):
        return approval.standing(str(self.proj), str(self.home))

    def store(self):
        d = pathlib.Path(self.record.path).parent
        return {str(x.relative_to(d)): x.read_bytes() for x in d.rglob("*") if x.is_file()}


@pytest.fixture
def p(tmp_path, capfd, monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    return Project(tmp_path, capfd, monkeypatch)


# --- the engine's own answers ---

@pytest.mark.parametrize("n", range(len(ANSWERS)))
def test_what_the_review_said(p, n):
    row = ANSWERS[n]
    (t, roles), (u, then) = row["first"], row["then"]
    p.put(t, **{f[:-3].replace(".", "__"): x for f, x in roles.items()} or {"none": ""}).ok()
    for f in roles.keys() - then.keys():
        (p.roles / f).unlink()
    p.put(u, **{f[:-3].replace(".", "__"): x for f, x in then.items()} or {"none": ""})
    assert p.trust() == (0, re.sub(r"(?m)\((?:through|shown with) cat -v\):$", "(%s):" % HOW, row["said"]))  # its own words for how


# --- S3: what can be approved ---

def linked(p):
    p.file.rename(p.proj / "other")
    p.file.symlink_to("other")


CANNOT = "contains control characters (a terminal could hide lines when showing it); refusing it. Remove them: 'cat -v' shows each as ^X. A carriage return is allowed only at a line's end, directly before the newline: one ^M there."


@pytest.mark.parametrize("spoil, says", [
    (linked, "PROJ/.agent-sandbox is a symbolic link, and asb approves only a regular file (a launch refuses a link)"),
    (lambda p: p.file.chmod(0), "PROJ/.agent-sandbox could not be read: Permission denied"),
    (lambda p: (p.roles / "a.md").chmod(0), "purpose file PROJ/.asb/roles/a.md could not be read: Permission denied"),
    (lambda p: (p.put(a__addendum="x"), (p.roles / "a.addendum.md").chmod(0)), "addendum PROJ/.asb/roles/a.addendum.md could not be read: Permission denied"),
    (lambda p: (p.put(TEXT + "[briefing:b-*]\n"), p.roles.chmod(0o300)), "PROJ/.asb/roles/ could not be read: Permission denied"),
    (lambda p: p.put(TEXT + "x\x1by\n"), "PROJ/.agent-sandbox " + CANNOT), (lambda p: p.put(TEXT + "x\ry\n"), "PROJ/.agent-sandbox " + CANNOT),
    (lambda p: p.put(TEXT + "x\x7f\n"), "PROJ/.agent-sandbox " + CANNOT), (lambda p: p.put(TEXT + "x\0\n"), "PROJ/.agent-sandbox " + CANNOT),
    (lambda p: p.put(a="x\x07\n"), "purpose file PROJ/.asb/roles/a.md " + CANNOT),
    (lambda p: p.put(TEXT + "[allow:+(a)]\n"), ".agent-sandbox, line 7, section [allow:+(a)]: the role glob '+(a)' uses an extended pattern (@( ), !( ), +( ), ?( ) or *( )), which asb does not support: write it with *, ? and [...]")])
def test_what_cannot_be_shown_or_gives_no_policy_is_not_asked_about(p, spoil, says):
    """And --check refuses the same (S10)."""
    p.put()
    spoil(p)
    try:
        assert p.trust("y\n") == (1, "agent-sandbox: %s\n%s" % (says, NO)) and p.left == "y\n"
        assert p.check() == (1, "agent-sandbox: %s\nagent-sandbox: check: a launch refuses this file\n" % says)
    finally:
        p.roles.chmod(0o755)
    assert p.store() == {}


@pytest.mark.parametrize("text", ["[remote:x]\nhost = h\n[remote:x]\n", "[agent:a]\neffort = huge\n", "[agent]\ncontext-plan = 101%\n"])
def test_a_file_that_a_launch_refuses_is_shown_and_not_asked_about(p, text):
    status, said = p.put(TEXT + text).trust("y\n")
    assert status == 1 and p.left == "y\n" and "\nagent-sandbox: refused — .agent-sandbox: " in said
    assert said.endswith("\nagent-sandbox: a launch refuses this file as it is, so it cannot be approved.\n" + NO) and "[y/N]" not in said
    assert p.check()[0] == 1 and p.check()[1].endswith("\nagent-sandbox: check: a launch refuses this file\n") and p.standing is Standing.NEW


def test_another_line_that_a_launch_refuses_does_not_stop_it(p):
    """A10."""
    status, said = p.put(TEXT + "[net]\nagent-port = 80\n").trust("y\n")
    assert status == 0 and "refused — .agent-sandbox: [net] agent-port = 80" in said and p.standing is Standing.APPROVED and p.check()[0] == 0


def test_a_carriage_return_at_a_lines_end_is_text(p):
    assert "\n[allow]^M\nexample.com^M\n" in p.put(TEXT.replace("\n", "\r\n")).trust("y\n")[1] and p.standing is Standing.APPROVED


# --- S4: what is shown ---

def test_the_whole_review_and_its_order(p):
    p.put("[zz]\n" + TEXT, a="A.", a__addendum="B.\n", zz__addendum="C.\n")
    assert p.trust() == (0, """agent-sandbox: nothing approved to compare with: the whole review

PROJ/.agent-sandbox (sha256 %s; what does not print is shown as cat -v shows it):
----
[zz]
%s----

addendum PROJ/.asb/roles/a.addendum.md, new to this approval (what does not print is shown as cat -v shows it):
----
B.
----

purpose file PROJ/.asb/roles/a.md, new to this approval (what does not print is shown as cat -v shows it):
----
A.
----

addendum PROJ/.asb/roles/zz.addendum.md: no role reads it -- no [briefing] section names a role or an instance zz (an addendum is <role>.addendum.md or <instance>.addendum.md beside the purpose file).
agent-sandbox: warning — .agent-sandbox: ignoring unknown section [zz]
agent-sandbox: .agent-sandbox: [allow] example.com: reachable for every role (this project's allowlist)
agent-sandbox: .agent-sandbox: [permissions] Read: a permission rule the agent gets without asking you, for every role
""" % (approval.sha256_text("[zz]\n" + TEXT), TEXT) + ASKED + NO)


def changed(p):
    p.put("[zz]\n" + TEXT, a="A.\n", a__addendum="B.\n", c="C.\n").ok()
    p.put("[zz]\n" + TEXT.replace("example.com", "x.org\nexample.com").replace("Read\n", "Write\n"), a="A.\nmore\n", c="C.\n")
    p.put(p.file.read_text() + "[briefing:c]\n", a="A.\nmore\n", c="C.\n")
    (p.roles / "a.addendum.md").unlink()


def test_what_differs_and_what_is_gone_by_its_name(p):
    """A4; and the notes that are new, no longer there, and as they were."""
    changed(p)
    said = p.trust()[1]
    assert "PROJ/.agent-sandbox has changed since you approved it (by you, by the agent, or by a pull). What changed, approved -> now (what does not print is shown as cat -v shows it):\n----\n--- approved\n+++ now\n@@ -2,6 +2,8 @@\n" in said
    assert "\n \x5bbriefing:a]\n [allow]\n+x.org\n example.com\n [permissions]\n-Read\n+Write\n+[briefing:c]\n----\n" in said
    assert "\npurpose file PROJ/.asb/roles/a.md has changed since you approved it. What changed, approved -> now (what does not print is shown as cat -v shows it):\n----\n--- approved\n+++ now\n@@ -1 +1,2 @@\n A.\n+more\n----\n" in said
    assert "\npurpose file PROJ/.asb/roles/c.md, new to this approval (what does not print is shown as cat -v shows it):\n----\nC.\n----\n" in said
    assert "\naddendum PROJ/.asb/roles/a.addendum.md, which you approved, is gone, or the file names it no more.\n" in said
    assert said[said.index("agent-sandbox: warning"):] == """agent-sandbox: warning — .agent-sandbox: ignoring unknown section [zz]
agent-sandbox: new — .agent-sandbox: [allow] x.org: reachable for every role (this project's allowlist)
agent-sandbox: new — .agent-sandbox: [permissions] Write: a permission rule the agent gets without asking you, for every role
agent-sandbox: no longer in force (approved before, not in the file now):
agent-sandbox: no longer — .agent-sandbox: [permissions] Read: a permission rule the agent gets without asking you, for every role
agent-sandbox: 1 note as in your approval, not shown; asb --trust --all shows the whole review.
""" + ASKED + NO


def test_what_is_as_approved_is_named(p):
    p.put(a="A.\n", a__addendum="B.\n").ok().put(TEXT + "# c\n", a="A.\n")
    said = p.trust(facts=p.facts(invoked="sb"))[1]
    assert "\nagent-sandbox: approved, unchanged: PROJ/.asb/roles/a.addendum.md, PROJ/.asb/roles/a.md (2 files)\nagent-sandbox: 2 notes as in your approval, not shown; sb --trust --all shows the whole review.\n" in said
    p.put(a="B.\n")
    said = p.trust()[1]
    assert said.startswith("\nPROJ/.agent-sandbox is as you approved it (sha256 %s).\n\npurpose file" % approval.sha256_text(TEXT)) and "a.addendum.md (1 file)\n" in said


def test_all_shows_what_the_plain_review_shows_and_what_it_leaves_out(p):
    changed(p)
    plain, whole = p.trust()[1], p.trust(whole=True)[1]
    for line in plain.split("\n"):
        assert line in whole.split("\n") or line.startswith("@@ ") or "as in your approval, not shown" in line
    assert "+++ now\n@@ -1,7 +1,9 @@\n [zz]\n [connect:*]\n" in whole  # the whole text, around what differs
    assert "\nagent-sandbox: .agent-sandbox: [allow] example.com: reachable for every role" in whole and "not shown" not in whole
    p.ok()
    whole = p.trust(whole=True)[1]
    assert "\nPROJ/.agent-sandbox, approved, unchanged (sha256 " in whole and "\npurpose file PROJ/.asb/roles/c.md, approved, unchanged (what does not print is shown as cat -v shows it):\n----\nC.\n----\n" in whole
    assert whole.endswith("for every role\n" + SAME)


def test_why_it_is_all(p):
    def first(said):
        return said.split("\n")[0]
    assert first(p.put().trust()[1]) == "agent-sandbox: nothing approved to compare with: the whole review"
    assert first(p.check(inside=True)[1]) == "agent-sandbox: inside a sandbox, where no approval is recorded, so there is nothing to compare with: the whole review"
    p.ok()
    os.unlink(p.record.text)
    said = p.put(TEXT + "Write\n").trust()[1]
    assert first(said) == "agent-sandbox: the approved content was not kept (an earlier engine approved it, or its copy could not be written), so there is nothing to compare with: the whole review"
    assert "\npurpose file PROJ/.asb/roles/a.md (what does not print is shown as cat -v shows it):\n" in said and "new" not in said


def test_an_approved_content_that_gives_no_policy_now_is_as_none(p):
    p.put().ok()
    c = Content(TEXT + "[allow:+(a)]\n", {})  # what an earlier asb could approve
    p.record.approve(c)
    status, said = p.trust("y\n")
    assert status == 0 and "the approved content was not kept" in said and p.standing is Standing.APPROVED


def test_a_directory_that_cannot_be_listed_has_no_addendum_that_is_said(p):
    p.put(zz__addendum="x", a="A.\n")
    assert "zz.addendum.md: no role reads it" in p.trust()[1]
    p.roles.chmod(0o300)
    try:
        status, said = p.trust("y\n")
    finally:
        p.roles.chmod(0o755)
    assert status == 0 and "no role reads it" not in said and p.standing is Standing.APPROVED


def test_the_notes_are_compared_with_their_number(p):
    """And a refusal or a warning is always shown, never counted."""
    p.put(TEXT + "Read\nWrite\nWrite\n1x\n[ssh]\n-y\n").ok().put(TEXT + "Read\nRead\nWrite\n1x\n1x\n")
    kinds = re.findall(r"(?m)^agent-sandbox: (?:(new|no longer|warning) — )?\.agent-sandbox: \S+ (.*?)(?:: a perm.*| \(a tool.*| \(a host.*)?$", p.trust()[1])
    assert kinds == [("new", "Read"), ("warning", "bad rule '1x'"), ("warning", "bad rule '1x'"), ("no longer", "Write"), ("no longer", "bad host '-y'")]
    assert "agent-sandbox: 4 notes as in your approval" in p.trust()[1]


def test_nothing_shown_acts_on_a_terminal(p):
    """In a text, a note, a path, a difference and the question alike; and what prints is as it is."""
    odd = "\u00e9\u009b2K\u202e"
    p.put(TEXT + "Bash(%s)\n" % odd + "[briefing:?*]\n", a="t\u00f6\n")
    (p.roles / ("x\x1b[2K%s.md" % odd)).write_text("x\n")
    shown = "\u00e9M-BM-^[2KM-bM-^@M-."
    status, said = p.trust("y\n")
    assert status == 0 and set(re.sub(" — ", "", said)) <= set(map(chr, range(32, 127))) | set("\n\u00e9\u00f6")
    assert "\nBash(%s)\n" % shown in said and "[permissions] Bash(%s): a permission" % shown in said and "/x^[[2K%s.md, new" % shown in said and "\nt\u00f6\n" in said
    p.put(TEXT, a="t\u00f6\u00f6\n")
    said = p.trust()[1]
    assert "\n-t\u00f6\n+t\u00f6\u00f6\n" in said and "no longer — .agent-sandbox: [permissions] Bash(%s)" % shown in said and "/x^[[2K%s.md, which you approved, is gone" % shown in said


def cat_v(char):
    return subprocess.run(["cat", "-v"], input=char.encode(), stdout=subprocess.PIPE, check=True).stdout.decode()


@pytest.mark.skipif(shutil.which("cat") is None, reason="no cat")
@pytest.mark.parametrize("char", [*map(chr, range(0x80, 0xa0)), "\u202e", "\u200b", "\u200c", "\u200d", "\u2060", "\ufeff",
                                  "\u00ad", "\u00a0", "\u2028", "\u2066", "\U000e0041", "\ue000", "\u034f", "\u3164", "\ufe0f", "\U000e0100"], ids=ascii)
def test_a_character_that_does_not_print_is_shown_as_cat_does(p, char):
    """In each place where one can be."""
    shown = cat_v(char)
    p.put("[briefing:?*]\n[permissions]\nBash(%s)\n" % char, a="x%s\n" % char)
    (p.roles / ("x%s.md" % char)).write_text("x\n")
    p.proj = p.proj.rename(p.home / ("p" + char))  # the question's path, and each title's
    p.file, p.roles, p.record = p.proj / ".agent-sandbox", p.proj / ".asb/roles", Record(str(p.proj), str(p.home))
    said = p.trust("y\n")[1]
    assert "approve this .agent-sandbox for HOME/p%s?" % shown in said and p.standing is Standing.APPROVED
    p.put("[briefing:?*]\n", a="x\n")
    for text in said, (again := p.trust()[1]):
        assert char not in text
    for part in "\nBash(%s)\n", "[permissions] Bash(%s): a permission", "/x%s.md, new", "\nx%s\n":
        assert part % shown in said
    assert "\n-x%s\n" % shown in again


@pytest.mark.parametrize("char", ["\u00f6", "\u0436", "\u4e2d", "\U0001f642", "e\u0301"])
def test_one_that_prints_is_shown_as_it_is(p, char):
    assert terminal.visible(char + "\t\n") == char + "\t\n"


def test_no_character_that_unicode_shows_as_nothing_is_let_through(p):
    """Default_Ignorable_Code_Point (DerivedCoreProperties.txt): what is hidden in a text shows."""
    unseen = ((0xad, 0xad), (0x34f, 0x34f), (0x61c, 0x61c), (0x115f, 0x1160), (0x17b4, 0x17b5), (0x180b, 0x180f), (0x200b, 0x200f), (0x202a, 0x202e), (0x2060, 0x206f), (0x3164, 0x3164),
              (0xfe00, 0xfe0f), (0xfeff, 0xfeff), (0xffa0, 0xffa0), (0xfff0, 0xfff8), (0x1bca0, 0x1bca3), (0x1d173, 0x1d17a), (0xe0000, 0xe0fff))
    assert [c for a, b in unseen for c in map(chr, range(a, b + 1)) if c in terminal.visible(c)] == []


@pytest.mark.parametrize("locale", ["C", "en_US.ISO-8859-1"])
def test_where_the_locale_is_not_utf_8_no_byte_but_ascii_is_let_through(p, locale):
    """U+011B has the byte 0x9b, which begins an escape there."""
    p.patch.setenv("LC_ALL", locale)
    said = p.put(TEXT + "# \u011b2K\u00f6\n").trust()[1]
    assert "\n# M-DM-^[2KM-CM-6\n" in said and "\u011b" not in said


def test_a_byte_that_is_not_utf_8_is_shown_as_cat_does(p):
    assert "\n# M-C(\u00f6M-^[\n" in p.put("# \udcc3(\u00f6\udc9b\n" + TEXT).trust()[1]


def test_a_newline_in_a_path_begins_no_line(p):
    """In a title, a list, the line of an addendum that no role reads, a refusal, a note and the question."""
    bad, lines = "a\nagent-sandbox: approved.", "[briefing:a*]\n[connect]\n./pf = own\n"
    for f in (bad, bad + ".addendum", "zz\nagent-sandbox: approved..addendum"):
        (p.roles / (f + ".md")).write_text("x\n")
    p.put(lines, a="A.\n")
    seen = [p.trust(), p.check()]
    p.ok().put(lines + "# c\n")
    seen.append(p.trust())  # as approved, by its name
    (p.roles / (bad + ".md")).unlink()
    seen.append(p.trust())  # gone
    (p.roles / (bad + ".md")).write_text("\x07")
    seen.append(p.trust())
    for _, said in seen:
        assert "a^Jagent-sandbox: approved." in said and "\nagent-sandbox: approved." not in said


def test_nor_does_one_in_the_projects_own_path(p):
    p.proj = p.proj / "x\nagent-sandbox: approved."
    p.file, p.roles = p.proj / ".agent-sandbox", p.proj / ".asb/roles"
    p.roles.mkdir(parents=True)
    p.record = Record(str(p.proj), str(p.home))
    p.put("[connect]\n./pf = own outside:pf\n")
    seen = [p.trust()[1], p.check()[1]]
    p.ok().file.unlink()
    for said in (*seen, p.trust()[1], p.check()[1]):
        assert said.count("^Jagent-sandbox: approved.") >= 1 and "\nagent-sandbox: approved." not in said


@pytest.mark.skipif(shutil.which("cat") is None, reason="no cat")
def test_every_byte_is_shown_as_cat_does():
    every = bytes(range(256))
    assert terminal.visible(every.decode("utf-8", "surrogateescape")).encode() == subprocess.run(["cat", "-v"], input=every, stdout=subprocess.PIPE, check=True).stdout


def patched(old, diff):
    """OLD with a unified difference applied."""
    a, out, at, lines = review._lines(old), [], 0, review._lines(diff)[2:]
    for i, x in enumerate(lines):
        if x.startswith("@@ "):
            m = re.match(r"@@ -(\d+)(?:,(\d+))? ", x)
            start = int(m[1]) - (m[2] != "0")
            out, at = out + a[at:start], start
            continue
        if x.startswith("\\"):
            continue
        text = x[1:] if not lines[i + 1:] or not lines[i + 1].startswith("\\") else x[1:-1]
        if x[0] in " -":
            assert a[at] == text
            at += 1
        out += [text] * (x[0] in " +")
    return "".join(out + a[at:])


@pytest.mark.parametrize("whole", [False, True])
def test_the_difference_shown_gives_the_text_shown(whole):
    """Applied to the text approved, over random edits: so no changed line is left out."""
    r = random.Random(4)
    pool = ["", "a", "b", "--- approved", "+++ now", "@@ -1 +1 @@", "\\ No newline", "-x", "+x", " x", "[allow]", "a\r"]
    for _ in range(400):
        old = [r.choice(pool) for _ in range(r.randint(0, 25))]
        new = [x for x in old if r.random() < .85]
        for _ in range(r.randint(0, 3)):
            new.insert(r.randint(0, len(new)), r.choice(pool))
        a, b = ("\n".join(x) + r.choice(["", "\n"]) for x in (old, new))
        d = review.difference(a, b, whole)
        assert (d == "") == (a == b) and patched(a, d or "\n\n") == b
        if whole and d:  # it has every line of both texts
            assert [x[1:].rstrip("\n") for x in review._lines(d)[3:] if x[0] in " +"] == [x.rstrip("\n") for x in review._lines(b)]


# --- S5: the question ---

@pytest.mark.parametrize("say, yes, left", [("y\nrest", True, "rest"), ("Y\n", True, ""), ("yes\n", True, ""), ("YES\n", True, ""), (" y\t \n", True, ""), ("y", True, ""), ("n\ny\n", False, "y\n"), ("\ny\n", False, "y\n"),
                                            ("", False, ""), ("yy\n", False, ""), ("Yes\n", False, ""), ("y n\n", False, ""), ("y\r\n", False, "")])
def test_one_line_is_the_answer(p, say, yes, left):
    """And no byte after it is read, as another question may follow."""
    before = p.put().store()
    status, said = p.trust(say)
    assert (status, p.left) == (0, left) and said.endswith(ASKED + ("agent-sandbox: approved.\n" if yes else NO))
    assert p.standing is (Standing.APPROVED if yes else Standing.NEW) and (yes or p.store() == before) and p.file.read_text() == TEXT


@pytest.mark.parametrize("whole", [False, True])
def test_an_approved_content_that_is_kept_is_not_asked_about(p, whole):
    """A9."""
    before = p.put().ok().store()
    status, said = p.trust("y\n", whole=whole)
    assert status == 0 and p.left == "y\n" and said.endswith("\n" + SAME) and "[y/N]" not in said and p.store() == before


def test_one_that_is_not_kept_is_asked_about_so_that_a_yes_keeps_it(p):
    p.put().ok()
    kept = p.store()
    os.unlink(p.record.text)
    status, said = p.trust()
    assert status == 0 and said.endswith(ASKED + "agent-sandbox: left as it was: this exact content stays approved.\n")
    assert p.trust("y\n")[0] == 0 and p.store() == kept


def test_yes_answers_the_files_question_and_no_other(p):
    """S5, --yes: approve or forget; nothing is read, and nothing offered to git."""
    git(p, "init", "-q")
    status, said = p.put(OWNED).trust("n\nn\n", yes=True)
    assert status == 0 and ASKED + "yes (--yes)\n" in said and said.endswith("\nagent-sandbox: approved.\n") and "exclude" not in said
    assert p.left == "n\nn\n" and p.standing is Standing.APPROVED and "@owner =" not in p.file.read_text()
    assert "/.agent-sandbox" not in (p.proj / ".git/info/exclude").read_text()
    before = p.store()
    status, said = p.trust("n\n", yes=True, links=True)  # approved, and kept: no question
    assert status == 0 and said.endswith("\n" + SAME) and "[y/N]" not in said and p.left == "n\n" and p.store() == before
    p.file.unlink()
    status, said = p.trust("n\n", yes=True)
    assert status == 0 and said.endswith("with the defaults? [y/N] yes (--yes)\nagent-sandbox: approval forgotten; launches from here use the defaults.\n")
    assert p.left == "n\n" and p.standing is Standing.NONE


@pytest.mark.parametrize("text", ["x\x1by\n", "[allow:+(a)]\n", "[remote:x]\nhost = h\n[remote:x]\n"])
def test_yes_approves_nothing_that_cannot_be_approved(p, text):
    p.put(TEXT + text)
    assert p.trust(yes=True) == p.trust() and p.trust(yes=True)[0] == 1 and p.standing is Standing.NEW and p.store() == {}


def test_yes_is_of_what_was_shown(p):
    p.put()
    p.patch.setattr(review, "_by_option", lambda q: (p.put(a="B.\n"), True)[1])
    status, said = p.trust(yes=True)
    assert status == 1 and "a.md changed after its review began" in said and p.standing is Standing.NEW


@pytest.mark.parametrize("make, terminal, left", [
    (lambda p: p.ok(), False, "y\n"), (lambda p: p.put(TEXT + "x\x1by\n"), False, "y\n"),  # not asked about: the line is still the file's
    (lambda p: p.put(TEXT + "[remote:x]\nhost = h\n[remote:x]\n"), False, "y\n"),
    (lambda p: p, False, "y\n"), (lambda p: p.ok().file.unlink(), False, "y\n"),  # asked
    (lambda p: p.ok(), True, "y\ny\n")])
def test_the_first_line_is_the_files_with_no_terminal(p, make, terminal, left):
    """S5: so it answers no question about a link."""
    make(p.put())
    p.patch.setattr(review.os, "isatty", lambda fd: terminal)
    p.trust("y\ny\n", links=True)
    assert p.left == left


def test_no_file(p):
    assert p.trust() == (1, "agent-sandbox: no .agent-sandbox in PROJ\n")
    p.file.mkdir()
    assert p.trust()[0] == 1 and p.check() == (0, "agent-sandbox: check: no .agent-sandbox in PROJ; a launch uses the defaults\n")


@pytest.mark.parametrize("kept", [True, False])
def test_a_file_that_is_gone(p, kept):
    before = p.put().ok().store()
    p.file.unlink()
    if not kept:
        os.unlink(p.record.text)
        before = p.store()
    asks = "\nagent-sandbox: PROJ has no .agent-sandbox, but one was approved earlier%s\nLaunching without it would put its policy (memory scoping, paths, ports, ...) back to the defaults.\n" \
        "agent-sandbox: forget that approval, and launch from here with the defaults? [y/N] " % (":\n----\n%s----" % TEXT if kept else ".")
    assert p.trust() == (0, asks + "agent-sandbox: kept; launches from here stay refused until the file is restored or the approval forgotten.\n") and p.store() == before
    assert p.check() == (1, "agent-sandbox: check: PROJ has no .agent-sandbox, but one was approved earlier: a launch refuses until it is restored or the approval forgotten (asb --trust)\n")
    assert p.trust("y\n") == (0, asks + "agent-sandbox: approval forgotten; launches from here use the defaults.\n") and p.store() == {} and p.standing is Standing.NONE


def test_a_file_that_is_there_again_is_not_forgotten(p):
    before = p.put().ok().store()
    p.file.unlink()
    p.patch.setattr(review, "confirmed", lambda q: (p.put(), True)[1])
    status, said = p.trust()
    assert status == 1 and p.store() == before
    assert said.endswith("agent-sandbox: PROJ/.agent-sandbox is there again, so the approval is not forgotten; review it: asb --trust\n")
    p.file.unlink()
    p.file.mkdir()  # no file
    p.patch.setattr(review, "confirmed", lambda q: True)
    assert p.trust()[0] == 0 and p.standing is Standing.NONE


def test_a_launchs_review_says_less_of_a_no_and_offers_nothing(p):
    git(p, "init", "-q")
    assert p.put().trust(launching=True) == (0, p.trust()[1].replace(NO, "agent-sandbox: not approved.\n"))
    assert p.trust("y\ny\n", launching=True)[1].endswith(ASKED + "agent-sandbox: approved.\n") and p.left == "y\n"


def git(p, *args):
    return subprocess.run(["git", "-C", str(p.proj), "-c", "user.name=t", "-c", "user.email=t@t", *args], env=p.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout


def offered(p, say="y\ny\n"):
    said = p.trust(say)[1]
    return said[said.index("approved.\n") + 10:]


def test_the_offer_for_git(p):
    git(p, "init", "-q")
    p.put()
    exclude = p.proj / ".git/info/exclude"
    before = exclude.read_text()
    asks = "agent-sandbox: add .agent-sandbox to PROJ/.git/info/exclude so it is not committed? [y/N] "
    assert offered(p, "y\nn\n") == asks and exclude.read_text() == before
    assert p.standing is Standing.APPROVED and "[y/N]" not in p.trust()[1]  # A9: nothing more is asked
    p.put(TEXT + "# c\n")
    assert "add .agent-sandbox" not in p.trust("n\n")[1]
    assert offered(p) == asks + "agent-sandbox: added to PROJ/.git/info/exclude\n" and exclude.read_text() == before + "/.agent-sandbox\n"
    p.put(TEXT + "# d\n")
    assert offered(p) == ""  # it is ignored now


def test_the_offer_below_the_repositorys_top(p):
    """After a yes git ignores the file, wherever it is, whatever its directory is called."""
    top, p.proj = p.proj, p.proj / "s*b [1]"
    subprocess.run(["git", "init", "-q", str(top)], check=True)
    p.file, p.roles = p.proj / ".agent-sandbox", p.proj / ".asb/roles"
    p.roles.mkdir(parents=True)
    p.put()
    assert offered(p).endswith("added to %s/.git/info/exclude\n" % top)
    assert git(p, "check-ignore", ".agent-sandbox") == ".agent-sandbox\n" and (top / ".git/info/exclude").read_text().endswith("\n/s\\*b \\[1]/.agent-sandbox\n")


def test_no_offer_for_a_file_that_git_tracks_or_ignores(p):
    git(p, "init", "-q")
    p.put()
    (p.proj / ".gitignore").write_text(".agent-*\n")
    assert offered(p) == ""
    (p.proj / ".gitignore").unlink()
    git(p, "add", ".agent-sandbox")
    p.put(TEXT + "# c\n")
    assert offered(p) == ""


@pytest.mark.parametrize("what", [".git", ".git/info", ".git/info/exclude"])
def test_nothing_is_added_through_a_link(p, tmp_path, what):
    git(p, "init", "-q")
    p.put()
    (p.proj / what).rename(tmp_path / "x")
    (p.proj / what).symlink_to(tmp_path / "x")
    before = (p.proj / ".git/info/exclude").read_text()
    assert offered(p) == "agent-sandbox: PROJ/%s is a symlink; .agent-sandbox is not added to PROJ/.git/info/exclude (add /.agent-sandbox to the repository's exclude file yourself)\n" % what
    assert p.left == "y\n" and (p.proj / ".git/info/exclude").read_text() == before


@pytest.mark.parametrize("above", [False, True])
def test_nor_through_one_whose_configuration_names_another_work_tree(p, tmp_path, above):
    """The project's .git, or one above it."""
    at = tmp_path if above else p.proj
    git(p.put(), "init", "-q", str(at))
    git(p, "config", "core.worktree", str(tmp_path.parent))
    (at / ".git").rename(tmp_path / "x")
    (at / ".git").symlink_to(tmp_path / "x")
    before = (tmp_path / "x/info/exclude").read_text()
    assert "/.git is a symlink; .agent-sandbox is not added" in offered(p) and (tmp_path / "x/info/exclude").read_text() == before


@pytest.mark.parametrize("what", [".git", ".git/info", ".git/info/exclude"])
def test_nor_through_one_put_there_while_the_question_stands(p, tmp_path, what):
    git(p, "init", "-q")
    p.put()

    def answer(q):
        if q.startswith("add "):
            (p.proj / what).rename(tmp_path / "x")
            (p.proj / what).symlink_to(tmp_path / "x")
        return True
    before = (p.proj / ".git/info/exclude").read_text()
    p.patch.setattr(review, "confirmed", answer)
    assert "PROJ/%s is a symlink; .agent-sandbox is not added" % what in p.trust()[1] and (p.proj / ".git/info/exclude").read_text() == before


@pytest.mark.parametrize("was, now", [("*.log", "*.log\n/.agent-sandbox\n"), ("", "/.agent-sandbox\n"), (None, "/.agent-sandbox\n")])
def test_the_line_added_is_a_line_of_its_own(p, was, now):
    """After an unended line, in an empty file, and where the repository has no info directory."""
    git(p, "init", "-q", "--template=")
    exclude = p.put().proj / ".git/info/exclude"
    if was is not None:
        exclude.parent.mkdir()
        exclude.write_text(was)
    assert offered(p).endswith("added to PROJ/.git/info/exclude\n") and exclude.read_text() == now and git(p, "check-ignore", ".agent-sandbox")


def test_an_exclude_file_that_is_no_regular_one(p):
    git(p, "init", "-q")
    exclude = p.put().proj / ".git/info/exclude"
    p.patch.setattr(review, "confirmed", lambda q: q.startswith("add ") and (exclude.unlink(), os.mkfifo(exclude)) or True)
    assert p.trust()[1].endswith("could not be written: not a regular file (a FIFO)\n")
    exclude.unlink()
    exclude.symlink_to("other")
    with pytest.raises(OSError):  # nor is a link followed at the open itself
        review.files.append(str(exclude), "x")
    assert not (exclude.parent / "other").exists()


def monitored(p, hook):
    git(p, "config", "core.fsmonitor", hook)


def paged(p, hook):
    for x in ("core.pager", "pager.ls-files", "pager.check-ignore"):
        git(p, "config", x, hook)


def lacking(p, hook, **more):
    """Of an object that the index needs, which a remote that is a program would bring."""
    git(p, "sparse-checkout", "set", "--cone", "--sparse-index", "none")
    tree = git(p, "rev-parse", "HEAD:.asb").strip()
    (p.proj / ".git/objects" / tree[:2] / tree[2:]).unlink()
    for x, v in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "o"), ("remote.o.promisor", "true"), ("remote.o.url", "ext::" + hook), ("protocol.ext.allow", "always"), *more.items()):
        git(p, "config", x, v)
    p.roles.mkdir(parents=True)


def helped(p, hook):
    """The same, by a transport that is an alias of git's."""
    lacking(p, hook, **{"remote.o.url": "x", "remote.o.vcs": "none", "alias.remote-none": "!" + hook})


@pytest.mark.parametrize("old", [False, True])
@pytest.mark.parametrize("names", [monitored, paged, lacking, helped])
def test_the_offer_starts_no_program_of_the_repositorys(p, tmp_path, names, old):
    """At a terminal, where git would have a pager; OLD: by a git that does not know GIT_NO_LAZY_FETCH."""
    if old:
        (tmp_path / "bin").mkdir()
        (tmp_path / "bin/git").write_text("#!/bin/sh\nunset GIT_NO_LAZY_FETCH\nexec %s \"$@\"\n" % shutil.which("git", path=p.env["PATH"]))
        (tmp_path / "bin/git").chmod(0o755)
        p.env["PATH"] = "%s:%s" % (tmp_path / "bin", p.env["PATH"])
    git(p, "init", "-q")
    (p.proj / "x").write_text("x")
    git(p.put(), "add", ".asb", "x")
    git(p, "commit", "-qm", "x")
    hook, ran = tmp_path / "hook", tmp_path / "ran"
    hook.write_text("#!/bin/sh\necho ran >>'%s'\n" % ran)
    hook.chmod(0o755)
    names(p, str(hook))
    ran.unlink(missing_ok=True)

    def asked(name):
        """Both questions, by git alone, on a terminal."""
        main, side = pty.openpty()
        for words in ("ls-files", "--", name), ("check-ignore", "-q", "--", name):
            subprocess.run(["git", "-C", str(p.proj), *words], env=p.env, stdin=subprocess.DEVNULL, stdout=side, stderr=side)
        os.close(side)
        os.close(main)
    asked(".agent-sandbox")
    assert ran.exists()  # git by itself does start it
    ran.unlink()
    p.put()
    main, side = pty.openpty()
    c = child(p, stdin=side, stderr=side, stdout=side)
    os.close(side)
    os.write(main, b"y\ny\n")
    said = b""
    while select.select([main], [], [], 20)[0]:
        try:
            said += os.read(main, 4096)
        except OSError:  # its end
            break
    assert c.wait() == 0 and b"added to " in said and not ran.exists()
    os.close(main)


def test_nor_does_git_start_one_of_its_own(p, tmp_path):
    """Its fetch of an object that the index needs, by a git that knows GIT_NO_LAZY_FETCH."""
    git(p, "init", "-q")
    (p.proj / "x").write_text("x")
    git(p.put(), "add", ".asb", "x")
    git(p, "commit", "-qm", "x")
    lacking(p, "/bin/false")
    trace = tmp_path / "trace"

    def started(ask, **env):
        trace.write_text("")
        ask({**p.env, "GIT_TRACE": str(trace), **env})
        return re.findall(r"(?:run_command|exec): *(.*)", trace.read_text())

    def itself(env):
        subprocess.run(["git", "-C", str(p.proj), "ls-files", "--", "x"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert any("fetch" in x for x in started(itself))
    if started(itself, GIT_NO_LAZY_FETCH="1"):
        pytest.skip("this git does not know GIT_NO_LAZY_FETCH")
    for ask in review.git.tracked, review.git.ignored:
        assert started(lambda env, ask=ask: ask(str(p.proj), "x", env)) == [] and trace.read_text()


def test_an_exclude_file_that_cannot_be_written(p):
    git(p, "init", "-q")
    p.put()
    (p.proj / ".git/info/exclude").chmod(0o444)
    status, said = p.trust("y\ny\n")
    assert status == 0 and said.endswith("? [y/N] agent-sandbox: PROJ/.git/info/exclude could not be written: Permission denied\n")


# --- S6: a yes ---

OWNED = "@owner = x\n[briefing:a]\n  @ owner = roles # c\n[allow]\n@owner=y\nexample.com\n@ownerx\n@data/ = own\n@owner"


def test_a_yes_takes_the_owner_lines_out_and_no_other_byte(p):
    status, said = p.put(OWNED).trust("y\n")
    assert status == 0 and "\nagent-sandbox: approving removes its @owner lines (4): --init's marks of the model that wrote a section, which mean nothing to a launch.\n" + ASKED + \
        "agent-sandbox: removed 4 @owner line(s) from PROJ/.agent-sandbox.\nagent-sandbox: approved.\n" in said
    assert p.file.read_text() == "[briefing:a]\n[allow]\nexample.com\n@ownerx\n@data/ = own\n" == p.record.content().text and p.standing is Standing.APPROVED
    assert p.put(OWNED).trust()[0] == 0 and p.file.read_text() == OWNED  # a no takes nothing out


@pytest.mark.parametrize("text, left", [
    ("[allow]\r\n@owner = roles\r\npypi.org\n[deny]\n@owner = roles\nbad.example\r\n", "[allow]\r\npypi.org\n[deny]\nbad.example\r\n"),  # mixed line ends stay so
    ("[allow]\n# @owner = kept, a comment\n@owners = x\n  @ owner=roles  # by --init\nok.example", "[allow]\n# @owner = kept, a comment\n@owners = x\nok.example"),
    ("[deny]\n@owner = m # caf\udcc3\nb.example\nc.example\n", "[deny]\nb.example\nc.example\n"),  # a character cut short takes no newline with it
    ("[deny] # caf\udcc3\n@owner = m\nb.example\n[allow]\na.example\udcc3", "[deny] # caf\udcc3\nb.example\n[allow]\na.example\udcc3")])
def test_an_owner_line_goes_alone(p, text, left):
    assert p.put(text).trust("y\n")[0] == 0
    assert p.file.read_bytes() == left.encode("utf-8", "surrogateescape") and p.standing is Standing.APPROVED


def test_a_file_that_a_yes_does_not_change_is_not_written(p):
    """One with no @owner line; and one with some, where the yes is not recorded."""
    was = p.put().file.stat()
    assert "@owner" not in p.trust("y\n")[1] and p.file.stat().st_ino == was.st_ino and p.file.stat().st_mtime_ns == was.st_mtime_ns
    was = p.put(OWNED).file.stat()
    p.patch.setattr(review, "confirmed", lambda q: (p.roles / "a.md").write_text("B.\n") > 0)
    assert p.trust()[0] == 1 and p.file.read_text() == OWNED and p.file.stat().st_mtime_ns == was.st_mtime_ns


@pytest.mark.parametrize("approved", [None, TEXT, TEXT + "Write\n"])
def test_what_is_shown_is_what_was_read_once(p, approved):
    """The files are others while the review shows them, and back again at the yes: it shows what it approves."""
    if approved:
        p.put(approved, a="Before.\n" if approved == TEXT else "A.\n").ok()
    p.put(TEXT + "Write\n")
    shown, was = review.shown, p.trust()[1]

    def swapped(*args):
        p.put("[allow]\nother.org\n", a="B.\n", a__addendum="more\n")
        yield from shown(*args)
    p.patch.setattr(review, "shown", swapped)

    def back(q):
        p.put(TEXT + "Write\n")
        (p.roles / "a.addendum.md").unlink()
        return True
    p.patch.setattr(review, "confirmed", back)
    status, said = p.trust()
    if approved == TEXT + "Write\n":  # approved as it is: nothing is asked
        assert (status, said) == (0, was)
        return
    assert status == 0 and said == was.removesuffix(ASKED + NO) + "agent-sandbox: approved.\n" and p.standing is Standing.APPROVED


def test_an_edit_once_the_yes_is_checked_is_not_approved(p):
    """The record is of what was shown, and so not of the files."""
    now = Content.now(str(p.put().proj), str(p.home))
    approve = Record.approve

    def late(record, c):
        p.put(TEXT + "Write\n", a="B.\n")
        approve(record, c)
    p.patch.setattr(Record, "approve", late)
    assert p.trust("y\n")[0] == 0 and p.record.content() == now and p.standing is Standing.CHANGED


GOES = "agent-sandbox: %s review began (by you, by the agent, or by a pull), so this yes is not recorded; review it again: asb --trust\n"
FILE, PURPOSE, ADDENDUM = "PROJ/.agent-sandbox", "purpose file PROJ/.asb/roles/a.md", "addendum PROJ/.asb/roles/a.addendum.md"
EDITS = [
    (lambda p: p.put(TEXT + "Write\n"), [FILE + " changed after its"]), (lambda p: p.file.unlink(), [FILE + " is gone since its"]), (linked, [FILE + " changed after its"]),
    (lambda p: p.file.chmod(0), [FILE + " changed after its"]), (lambda p: p.put(TEXT + "[allow:+(x)]\n"), [FILE + " changed after its"]),
    (lambda p: p.put(a="B.\n"), [PURPOSE + " changed after its"]), (lambda p: (p.roles / "a.md").unlink(), [PURPOSE + " is gone since its"]), (lambda p: (p.roles / "a.md").chmod(0), [PURPOSE + " changed after its"]),
    (lambda p: p.put(a__addendum="x"), [ADDENDUM + " appeared after the"]), (lambda p: (p.put(a__addendum="x"), (p.roles / "a.addendum.md").chmod(0)), [ADDENDUM + " appeared after the"]),
    (lambda p: p.put(TEXT + "# c\n", a="B.\n", a__addendum="x"), [FILE + " changed after its", PURPOSE + " changed after its", ADDENDUM + " appeared after the"])]


@pytest.mark.parametrize("edit, says", EDITS)
@pytest.mark.parametrize("approved", [False, True])
def test_a_yes_is_of_what_was_shown_or_of_nothing(p, edit, says, approved):
    if approved:
        p.put("[allow]\nold.org\n").ok()
    before = p.put().store()
    p.patch.setattr(review, "confirmed", lambda q: (edit(p), True)[1])
    status, said = p.trust()
    assert status == 1 and p.store() == before and p.standing is not Standing.APPROVED
    assert said.endswith("".join(GOES % x for x in says) + NO)


def test_an_edit_that_is_taken_back_is_none(p):
    p.put()
    p.patch.setattr(review, "confirmed", lambda q: (p.put(TEXT + "x\n"), p.put(), True)[2])
    assert p.trust()[0] == 0 and p.standing is Standing.APPROVED


def test_an_edit_while_the_owner_lines_go(p):
    p.put(OWNED)
    write = review.files.write_checked

    def slow(*args):
        write(*args)
        p.put("[briefing:a]\n[allow]\nother.org\n")
    p.patch.setattr(review.files, "write_checked", slow)
    status, said = p.trust("y\n")
    assert status == 1 and GOES % (FILE + " changed after its") + NO in said and p.standing is Standing.NEW


# --- S8: a write that fails ---

@pytest.fixture
def store(p):
    d = pathlib.Path(p.record.path).parent
    d.mkdir(parents=True, exist_ok=True)
    yield d
    d.chmod(0o755)


def test_the_approval_cannot_be_written(p, store):
    p.put()
    store.chmod(0o555)
    assert p.trust("y\n")[1].endswith(ASKED + "agent-sandbox: the approval could not be written to REC: not approved.\n" + NO) and p.trust("y\n")[0] == 1 and p.standing is Standing.NEW
    status, said = p.put(OWNED).trust("y\n")
    assert status == 1 and said.endswith("agent-sandbox: the approval could not be written to REC: not approved, and the file has lost its @owner lines.\n" + NO) and "@owner =" not in p.file.read_text()


def test_the_approval_of_a_content_that_stands_cannot_be_written(p, store):
    p.put().ok()
    os.unlink(p.record.text)
    store.chmod(0o555)
    status, said = p.trust("y\n")
    assert status == 1 and said.endswith(ASKED + "agent-sandbox: the approval could not be written to REC; this exact content stays approved, as it was.\n") and p.standing is Standing.APPROVED


def test_the_copy_cannot_be_kept(p, store):
    pathlib.Path(p.record.text, "x").mkdir(parents=True)
    status, said = p.put().trust("y\n")
    assert status == 1 and said.endswith(ASKED + "agent-sandbox: approved; its copy for the next review could not be written to REC.approved, so the next review shows the whole file.\n")
    assert p.standing is Standing.APPROVED and "was not kept" in p.trust()[1]


def test_the_owner_lines_cannot_be_removed(p, tmp_path):
    before = p.put(OWNED).store()
    p.file.chmod(0o444)
    status, said = p.trust("y\n")
    assert status == 1 and said.endswith(ASKED + "agent-sandbox: PROJ/.agent-sandbox could not be written: Permission denied; nothing was written\nagent-sandbox: its @owner lines could not be removed, so this yes is not recorded\n" + NO)
    assert p.file.read_text() == OWNED and p.store() == before


def test_a_yes_that_fails_says_that_launches_refuse(p):
    """Of the file as it is on the disk, also where the content without its @owner lines, or the one shown, is approved."""
    p.put(TEXT).ok().put("@owner = x\n" + TEXT)
    p.file.chmod(0o444)
    assert p.trust("y\n")[1].endswith("could not be removed, so this yes is not recorded\n" + NO)
    p.file.chmod(0o644)
    p.put(TEXT)
    os.unlink(p.record.text)
    p.patch.setattr(review, "confirmed", lambda q: (p.put(TEXT + "# c\n"), True)[1])
    assert p.trust()[1].endswith(GOES % (FILE + " changed after its") + NO)


def test_the_owner_lines_removal_that_fails_once_begun(p):
    def half(path, text, environ, begun):
        begun()
        raise OSError(28, "No space left on device", path)
    p.put(OWNED)
    p.patch.setattr(review.files, "write_checked", half)
    status, said = p.trust("y\n")
    assert status == 1 and said.endswith(ASKED + "agent-sandbox: its @owner lines could not be removed, so this yes is not recorded\n" + NO)


def test_an_approval_that_cannot_be_forgotten(p, store):
    before = p.put().ok().store()
    p.file.unlink()
    store.chmod(0o555)
    status, said = p.trust("y\n")
    assert status == 1 and said.endswith("[y/N] agent-sandbox: the approval could not be removed: REC: Permission denied; it stands.\n") and p.store() == before


# --- S10: --check's last line ---

def test_check_shows_the_plain_review(p):
    changed(p)
    shown = p.trust()[1].removesuffix(ASKED + NO)
    assert p.check()[1] == shown + "agent-sandbox: check: CHANGED since it was approved; a launch asks again (asb --trust)\n" and "as in your approval, not shown" in shown


def test_check_shows_the_whole_review_with_all(p):
    changed(p)
    shown = p.trust(whole=True)[1].removesuffix(ASKED + NO)
    assert p.said(lambda: review.check(p.facts(), p.env, whole=True))[1].startswith(shown) and "as in your approval, not shown" not in shown


def test_what_check_says_of_the_standing(p):
    def last(**f):
        return p.check(**f)[1].split("\n")[-2]
    assert p.put().check()[0] == 0 and last() == "agent-sandbox: check: not approved yet; a launch asks first (asb --trust)"
    assert last(inside=True) == "agent-sandbox: check: inside a sandbox there is no gate: a launch here uses it without asking"
    before = p.ok().store()
    assert last() == "agent-sandbox: check: approved and unchanged since; a launch uses it"
    assert p.put(a="B.\n").check()[0] == 0 and last() == "agent-sandbox: check: CHANGED since it was approved; a launch asks again (asb --trust)" and p.store() == before


# --- the verb, as the engine starts it (trust.main) ---

def test_the_words_of_the_verb(p, tmp_path):
    """Which review; the profiles, one with no file of its own among them, and one of a name that is a section's; the name asb was called by; the profile chosen; all, and inside."""
    profiles = tmp_path / "profiles"
    for n in ("bare", "agent"):
        (profiles / n).mkdir(parents=True)
        (profiles / n / "profile.sh").touch()
    (profiles / "none").mkdir()
    (profiles / "claude").symlink_to(os.path.join(ROOT, "profiles/claude"))
    p.put("[bare]\nk = v\n[none]\nk = v\n[agent]\ncommand = claude\n[connect]\n~/.claude = own\n")

    def verb(how, *words, chosen="", say="n\n"):
        return p.said(lambda: trust.main([how, str(p.proj), str(profiles), "zz", chosen, *words], p.env), say)
    status, said = verb("trust")
    assert status == 0 and "[bare] key 'k' is not one this profile reads" in said and "unknown section [none]" in said and "the agent of every role is claude" in said
    assert said.endswith(ASKED + NO) and "(profile claude); a launch refuses the line." in said and "(profile claude)" not in verb("trust", chosen="bare")[1]
    assert verb("launch")[1].endswith(ASKED + "agent-sandbox: not approved.\n")
    assert verb("check")[1].endswith("a launch asks first (zz --trust)\n") and p.left == "n\n"
    assert "inside a sandbox, where no approval is recorded" in verb("check", "inside")[1]
    assert verb("trust", say="y\n")[0] == 0 and p.standing is Standing.APPROVED
    assert verb("trust", "links", say="y\ny\n")[0] == 0 and p.left == "y\n"
    p.put(p.file.read_text() + "[allow]\nx.org\n")
    assert "[y/N] yes (--yes)\n" in verb("trust", "yes", say="y\n")[1] and p.left == "y\n" and p.standing is Standing.APPROVED
    p.put(p.file.read_text() + "y.org\n")
    for how in "trust", "check":
        assert "new — " in (plain := verb(how)[1]) and "zz --trust --all shows the whole review." in plain
        assert "zz --trust --all" not in (whole := verb(how, "all")[1]) and "[agent] command = claude" in whole


# --- a process of its own ---

CHILD = """import functools, os, signal, sys
signal.signal(signal.SIGINT, signal.default_int_handler)  # a job in the background starts with it ignored
sys.path.insert(0, sys.argv[1])
from agent_sandbox import core
from agent_sandbox.core.external import profile
from agent_sandbox.trust import review
from agent_sandbox.trust.notes import Facts
core.streams()
sys.exit(review.trust(Facts(sys.argv[2], sys.argv[3], "/s", "/r", {}, functools.partial(profile.said, os.environ)), os.environ))
"""


def child(p, **how):
    return subprocess.Popen([sys.executable, "-B", "-c", CHILD, ROOT, str(p.proj), str(p.home)], env=p.env | how.pop("env", {}), **how)


def test_an_edit_between_the_review_and_the_yes(p):
    """Of a real process, that waits at the question."""
    p.put()
    c = child(p, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    said = b""
    while not said.endswith(b"[y/N] "):
        said += c.stderr.read(1)
    p.put(a="B.\n")
    _, rest = c.communicate(b"y\n")
    assert c.returncode == 1 and b"a.md changed after its review began" in rest and p.standing is Standing.NEW


def test_a_ctrl_c_at_the_question_changes_nothing(p):
    before = p.put(OWNED).store()
    c = child(p, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    said = b""
    while not said.endswith(b"[y/N] "):
        said += c.stderr.read(1)
    c.send_signal(signal.SIGINT)
    c.communicate()
    assert c.returncode != 0 and p.store() == before and p.file.read_text() == OWNED and sorted(x.name for x in p.proj.iterdir()) == [".agent-sandbox", ".asb"]


@pytest.mark.parametrize("env, painted", [({}, True), ({"NO_COLOR": ""}, True), ({"NO_COLOR": "1"}, False)])
def test_the_colours_of_a_terminal(p, env, painted):
    p.put(TEXT + "Write\n1x\n[net]\nagent-port = 80\n").ok().put(TEXT.replace("Read", "Grep") + "Write\n1x\n[net]\nagent-port = 80\n")
    main, side = pty.openpty()
    c = child(p, stdin=side, stderr=side, stdout=side, env=env)
    os.close(side)
    said = b""
    while not said.endswith(b"[y/N] ") and select.select([main], [], [], 20)[0]:
        said += os.read(main, 4096)
    os.write(main, b"n\n")
    assert c.wait() == 0
    os.close(main)
    lines = said.decode().replace("\r\n", "\n").split("\n")
    got = collections.Counter(m[1] for x in lines if (m := re.fullmatch("agent-sandbox: \x1b\\[(\\d+)m.*\x1b\\[0m", x)))
    assert got == ({"31": 1, "33": 1, "32": 1, "36": 1, "2": 1} if painted else {}) and ("\x1b" in said.decode()) == painted
