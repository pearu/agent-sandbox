"""The approval of a project's .agent-sandbox (agent_sandbox/core/approval.py, #504, Stage 4c).

Each test says which statement of the approval's spec it holds: S1, a project is approved exactly
when its content is the one approved; S2, that content has every file a launch can brief a role
from; S8, what a write that fails leaves; R, the record on the disk.

approval_answers.json has what the engine did with generated projects before this module was asked
by anything, by its outputs alone: the digest that `asb --trust` recorded on a yes in the C locale,
and the files whose text a launch of each role gave its agent."""

import contextlib
import hashlib
import json
import os
import pathlib
import resource
import shutil
import signal
import subprocess
import sys

import pytest

from agent_sandbox.core import Refused, approval, sha256_text
from agent_sandbox.core.approval import Content, NotKept, Record, Standing, standing
from conftest import ROOT

ENGINE = os.path.join(ROOT, "agent-sandbox")
ANSWERS = json.loads(pathlib.Path(__file__).with_name("approval_answers.json").read_text(encoding="utf-8"))
nonroot = pytest.mark.skipif(os.getuid() == 0, reason="root reads and writes a file whatever its mode")


class Project:
    def __init__(self, top, name="p"):
        self.path, self.home = top / name, top / "home"
        self.path.mkdir()
        self.home.mkdir(exist_ok=True)
        self.dotfile = self.path / ".agent-sandbox"
        self.record = Record(str(self.path), str(self.home))
        self.trust = self.home / ".config/agent-sandbox/trust"

    def put(self, **files):
        """TEXT, the file's; any other, by its path with `__` for `/`, under the project."""
        for f, t in files.items():
            p = self.dotfile if f == "text" else self.path / f.replace("__", "/")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(t, encoding="utf-8")
        return self

    def role(self, name, text):
        return self.put(**{".asb__roles__%s.md" % name: text})

    @property
    def now(self):
        return Content.now(str(self.path), str(self.home))

    @property
    def standing(self):
        return standing(str(self.path), str(self.home))

    @property
    def covers(self):
        return {os.path.relpath(f, self.path) for f in self.now.purpose}

    def approve(self):
        self.record.approve(self.now)
        return self

    def tree(self):
        return {str(p.relative_to(self.home.parent)): p.read_bytes() if p.is_file() else None for p in sorted(self.home.parent.rglob("*"))}


@pytest.fixture
def proj(tmp_path):
    yield Project(tmp_path)
    for d, _, _ in os.walk(tmp_path):
        os.chmod(d, 0o755)


@pytest.fixture
def briefed(proj):
    """One whose approval covers two purpose files."""
    return proj.put(text="[briefing:a-*]\n[allow]\nexample.com\n").role("a-1", "One.\n").role("a", "").put(**{".asb__roles__a.addendum.md": "More.\n"})


# --- S1: the standing ---

def test_with_no_file_and_no_record_there_is_nothing(proj):
    assert proj.standing is Standing.NONE


def test_a_file_never_approved_is_new_whatever_it_is(proj):
    proj.put(text="[briefing:a]\n")
    assert proj.standing is Standing.NEW
    proj.put(text="[allow:+(a)]\n")  # one that gives no policy
    assert proj.standing is Standing.NEW


def test_a_content_approved_stands_until_a_byte_of_it_changes(briefed):
    briefed.approve()
    assert briefed.standing is Standing.APPROVED
    for f in (briefed.dotfile, *(briefed.path / f for f in briefed.covers)):
        was = f.read_bytes()
        f.write_bytes(was + b" ")
        assert briefed.standing is Standing.CHANGED, f
        f.write_bytes(was)
        assert briefed.standing is Standing.APPROVED, f


def test_a_purpose_file_that_comes_or_goes_is_a_change(briefed):
    briefed.approve().role("a-2", "")  # an empty one too
    assert briefed.standing is Standing.CHANGED
    (briefed.path / ".asb/roles/a-2.md").unlink()
    assert briefed.standing is Standing.APPROVED
    (briefed.path / ".asb/roles/a-1.md").unlink()
    assert briefed.standing is Standing.CHANGED


def test_the_text_of_two_purpose_files_exchanged_is_a_change(proj):
    proj.put(text="[briefing:*]\n").role("a", "A\n").role("b", "B\n").approve()
    proj.role("a", "B\n").role("b", "A\n")
    assert proj.standing is Standing.CHANGED


def test_a_file_that_no_role_is_briefed_from_is_no_part_of_it(briefed):
    briefed.approve().role("b", "x").put(other="y")
    assert briefed.standing is Standing.APPROVED


def test_an_approved_file_that_is_no_longer_there_is_gone(briefed):
    briefed.approve().dotfile.unlink()
    assert briefed.standing is Standing.GONE
    briefed.dotfile.mkdir()  # nor is a directory a file
    assert briefed.standing is Standing.GONE


def test_an_approval_is_of_one_project_by_its_path(tmp_path):
    one, two = (Project(tmp_path, n).put(text="[allow]\nx.org\n") for n in ("one", "two"))
    one.approve()
    assert (one.standing, two.standing) == (Standing.APPROVED, Standing.NEW)


def test_asking_changes_nothing(briefed):
    for step in (lambda: None, briefed.approve, lambda: briefed.role("a-1", "Two.\n"), briefed.dotfile.unlink):
        step()
        was = briefed.tree()
        assert briefed.standing
        assert briefed.tree() == was


@nonroot
def test_what_cannot_be_read_is_not_approved(briefed):
    briefed.approve()
    for f in (briefed.dotfile, *(briefed.path / f for f in briefed.covers), briefed.path / ".asb/roles", briefed.trust / os.path.basename(briefed.record.path)):
        mode = f.stat().st_mode
        f.chmod(0o311 if f.is_dir() else 0)  # a directory whose files can be read by their names, and not listed
        assert briefed.standing is Standing.CHANGED, f
        f.chmod(mode)
        assert briefed.standing is Standing.APPROVED, f


def test_a_link_to_an_approved_text_is_not_approved(briefed):
    briefed.approve().dotfile.rename(briefed.path / "other")
    briefed.dotfile.symlink_to("other")
    assert briefed.standing is Standing.CHANGED


def test_a_file_that_gives_no_policy_is_not_approved_though_its_digest_is_recorded(proj):
    proj.put(text="[allow:+(a)]\n").record.approve(Content(proj.dotfile.read_text(), {}))
    assert proj.standing is Standing.CHANGED


@pytest.mark.parametrize("held", ["", "\n", "approved\n", "0" * 64])
def test_only_the_contents_digest_approves_it(proj, held):
    proj.put(text="[allow]\nx.org\n").approve()
    pathlib.Path(proj.record.path).write_text(held)
    assert proj.standing is Standing.CHANGED


def test_the_lines_that_a_digest_is_of_are_no_approved_text(briefed):
    """No file has the digest of another content: not one that is the list of an approved one."""
    c = briefed.approve().now
    listed = sha(c.text) + "\n" + "".join("%s %s\n" % (sha(t), f) for f, t in sorted(c.purpose.items()))
    assert sha(listed) == briefed.record.digest
    briefed.put(text=listed)
    assert briefed.now.purpose == {} and briefed.standing is Standing.CHANGED
    briefed.approve()  # nor the other way: such a file, approved, approves itself alone
    assert briefed.standing is Standing.APPROVED
    briefed.put(text=sha(listed) + "\n")
    assert briefed.standing is Standing.CHANGED


def test_a_directory_where_the_digest_would_be_is_no_approval(proj):
    os.makedirs(proj.put(text="").record.path)
    assert proj.standing is Standing.NEW


@pytest.mark.parametrize("name", ["p[1]", "p*", "p?", "p\\1", "p{a}", "a b", "é", "p\udcff"])
def test_a_projects_own_path_is_a_name_and_never_a_pattern(tmp_path, name):
    p = Project(tmp_path, name).put(text="[briefing:a]\n").role("a", "A.\n").approve()
    assert p.covers == {".asb/roles/a.md"} and p.standing is Standing.APPROVED
    p.role("a", "B.\n")
    assert p.standing is Standing.CHANGED


# --- S2: what is covered ---

def made(row, top):
    """ROW's project, made under TOP, and what each path of it is in ROW."""
    p, at = Project(top), {}
    for f, t in row["files"].items():
        path = (p.path if f[0] == "p" else p.home) / f[2:]
        if t is None:
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if not os.path.lexists(path):
            path.symlink_to(t[0]) if isinstance(t, list) else path.write_text(t, encoding="utf-8")
        at[str(path)] = f
    p.dotfile.write_text(row["text"], encoding="utf-8", newline="")
    return p, at


@pytest.mark.parametrize("n", range(len(ANSWERS)))
def test_what_launches_brief_their_roles_from_is_covered_and_the_digest_is_the_engines(n, tmp_path):
    row = ANSWERS[n]
    p, at = made(row, tmp_path)
    c = p.now
    covered = {at[f] for f in c.purpose}
    for role, files in row["reads"].items():
        assert set(files) <= covered, role
    there = {"p": row["project"], "h": row["home"]}
    mine = Content(c.text, {there[at[f][0]] + at[f][1:]: t for f, t in c.purpose.items()})
    # None: this module's content is not the engine's (S2), and such a project is asked about once more
    assert mine.digest == row["digest"] or row["digest"] is None


def test_the_answers_are_of_every_kind():
    assert sum(r["digest"] is None for r in ANSWERS) >= 10
    assert sum(bool(r["digest"]) for r in ANSWERS) >= 30
    assert sum(len(r["reads"]) for r in ANSWERS) >= 60


@pytest.mark.parametrize("text, covers", [
    ("[briefing:a]\n", {".asb/roles/a.md", ".asb/roles/a.addendum.md"}),
    ("[briefing:a-*]\n", {".asb/roles/a-1.md", ".asb/roles/a-1.addendum.md", ".asb/roles/a.addendum.md"}),  # the glob's, and NAME's addenda
    ("[ brief ing : a ]  # c\n", {".asb/roles/a.md", ".asb/roles/a.addendum.md"}),
    ("[briefing]\n", set()),  # nobody is briefed by it alone
    ("[briefing]\nmode = on\n", set()),
    ("[briefing]\nfile = r/one.md\n", {"r/one.md", "r/a.addendum.md"}),  # every role, so any role's addendum
    ("[briefing]\nfile = r/{role}/p.md\n", {"r/a/p.md"}),
    ("[briefing:a]\nfile = r/one.md\n", {"r/one.md", "r/a.addendum.md"}),
    ("[briefing:a]\nfile = r/one.md\nfile = r/{role}/p.md\n", {"r/a/p.md"}),  # the later line
    ("[briefing:a]\nfile = r/one.md\n[briefing]\nfile = r/{role}/p.md\n", {"r/a/p.md"}),  # of either section
    ("[briefing:a]\nfile =\n", {".asb/roles/a.md", ".asb/roles/a.addendum.md"}),  # none named: the default
    ("[briefing:a]\nfile = r/one.md\n[briefing:*-1]\n", {"r/one.md", "r/a.addendum.md", ".asb/roles/a-1.md", ".asb/roles/a-1.addendum.md", ".asb/roles/a.addendum.md"}),
    ("[briefing:a]\nfile = r/.{role}.md\n", {"r/.a.md", "r/a.addendum.md"}),
    ("[briefing:?]\nfile = r/.{role}.md\n", {"r/.a.md", "r/a.addendum.md"}),
    ("[briefing:[a/x]]\n", {".asb/roles/a.md", ".asb/roles/a.addendum.md"}),  # a `/` in a glob parts no path
    ("[briefing:a]\nfile = r/link.md\n", {"r/link.md", "r/a.addendum.md"}),
    ("[briefing:a]\nfile = r\n", set()),  # a directory
    ("[briefing:a]\nfile = ./r//../r/one.md\n", {"r/one.md", "r/a.addendum.md"}),  # by one name
    # all but `{role}` is a name, as a launch takes it, its `..` taken off as text
    ("[briefing:a]\nfile = q[1]/{role}.md\n", {"q[1]/a.md", "q[1]/a.addendum.md"}),
    ("[briefing:?]\nfile = q[1]/{role}.md\n", {"q[1]/a.md", "q[1]/a.addendum.md"}),
    ("[briefing:a]\nfile = q*/{role}.md\n", set()),
    ("[briefing:a]\nfile = ~x/{role}.md\n", {"~x/a.md"}),
    ("[briefing:a]\nfile = none/../r/one.md\n", {"r/one.md", "r/a.addendum.md"}),
    ("[briefing:a]\nfile = r/far/../one.md\n", {"r/one.md", "r/a.addendum.md"}),  # r/far leads elsewhere
    ("[briefing:a-*]\nfile = {role}/../r/one.md\n", {"r/one.md", "r/a.addendum.md"}),
    ("[briefing:a\\-1]\n", {".asb/roles/a-1.md", ".asb/roles/a-1.addendum.md"}),  # a glob that one name matches
    ("[briefing:a]\nfile = b\\1/{role}.md\n", {"b\\1/a.md"}),
    # S2's bound: what other keys name is not covered, as the review says of them
    ("[briefing:b]\nstart = r/one.md\ncontext = r/one.md\nasking = r/one.md\n[serve:b]\nprompt = r/one.md\nwatch = r/one.md\n", set()),
])
def test_what_a_file_names(proj, text, covers):
    for f in ("a", "a.addendum", "a-1", "a-1.addendum", "c", "c.addendum"):
        proj.role(f, f)
    proj.put(text=text, **{"r__one.md": "1", "r__a__p.md": "2", "r__a.addendum.md": "3", "r__.a.md": "4",
                         "q[1]__a.md": "5", "q[1]__a.addendum.md": "6", "q1__a.md": "7", "b\\1__a.md": "8", "~x__a.md": "9", "far__x__k": ""})
    (proj.path / "r/far").symlink_to("../far/x")
    (proj.path / "r/link.md").symlink_to("one.md")
    assert proj.covers == covers


def test_a_purpose_file_of_the_homes_and_one_by_its_whole_path(proj, tmp_path):
    (proj.home / "a.md").write_text("home")
    (tmp_path / "q[1]").mkdir()
    (tmp_path / "q[1]/a.md").write_text("whole")
    (tmp_path / "q1").mkdir()
    (tmp_path / "q1/a.md").write_text("no")  # a `file` is a name, and no pattern but for `{role}`
    proj.put(text="[briefing:a]\nfile = ~/{role}.md\n[briefing:?]\nfile = %s/q[1]/{role}.md\n" % tmp_path)
    assert proj.now.purpose == {str(proj.home / "a.md"): "home", str(tmp_path / "q[1]/a.md"): "whole"}


# --- R: the record on the disk ---

def sha(x):
    return hashlib.sha256(x.encode()).hexdigest()


def test_the_digest_and_the_places(briefed):
    """What today's asb wrote and reads, but for the list of the paths."""
    p, f = briefed.approve(), "%s/.asb/roles/%%s.md" % briefed.path
    text, files = p.dotfile.read_text(), [f % "a-1", f % "a.addendum"]  # by code point: `-` before `.`
    trust, name = p.trust, sha(str(p.path))
    digest = sha("%s\n%s %s\n%s %s\n" % (sha(text), sha("One.\n"), files[0], sha("More.\n"), files[1]))
    assert {str(x.relative_to(trust)): x.read_text() for x in trust.rglob("*") if x.is_file()} == {
        name: digest, name + ".approved": text, name + ".purpose/" + sha(files[0]): "One.\n",
        name + ".purpose/" + sha(files[1]): "More.\n", name + ".purpose/paths": "".join(x + "\0" for x in p.now.purpose)}


def test_with_no_purpose_file_the_digest_is_the_texts_own_and_no_directory_is_kept(briefed):
    briefed.approve().put(text="[allow]\nx.org\n").approve()
    assert pathlib.Path(briefed.record.path).read_text() == sha("[allow]\nx.org\n")
    assert not os.path.exists(briefed.record.purpose)


def test_the_digest_is_not_the_locales(briefed):
    """S1: B before a, whatever the locale's order."""
    code = "import locale,sys; locale.setlocale(locale.LC_ALL,''); sys.path.insert(0,%r); from agent_sandbox.core.approval import standing; print(standing(*sys.argv[1:]).value)" % ROOT
    for f in ("B", "a-b", "ab"):
        briefed.role(f, f)
    briefed.put(text="[briefing:*]\n").approve()
    for loc in ("C", "C.UTF-8", "en_US.UTF-8"):
        got = subprocess.run([sys.executable, "-c", code, briefed.path, briefed.home], env={"LC_ALL": loc}, stdout=subprocess.PIPE, text=True)
        assert got.stdout == "approved\n", loc


def test_the_content_approved_is_given_back_byte_for_byte(proj):
    proj.dotfile.write_bytes(b"[briefing:*]\r\n# \xff\xc3\xa9\n")
    proj.role("a", "").role("b", "x\r\ny").approve()
    was = proj.now
    proj.put(text="").role("a", "other")
    shutil.rmtree(proj.path / ".asb")  # its purpose files are known though they are gone
    assert proj.record.content() == was


def test_forgotten_it_leaves_no_approval_and_nothing_of_the_content(briefed):
    briefed.approve().record.forget()
    assert briefed.standing is Standing.NEW and list(briefed.trust.iterdir()) == []


def test_a_record_with_no_list_of_paths_is_read_by_the_files_there(briefed):
    """One that asb wrote before Stage 4c."""
    was = briefed.approve().now
    os.unlink(briefed.record.purpose + "/paths")
    assert briefed.record.content() == was
    briefed.role("a-2", "new\n").role("a-1", "changed\n")
    assert briefed.standing is Standing.CHANGED and briefed.record.content() == was
    (briefed.path / ".asb/roles/a-1.md").unlink()  # its path is not known any more
    assert briefed.record.content() is None


def engine(p, *words, say=""):
    env = {"HOME": str(p.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
    pe = p.home / ".local/share/agent-sandbox/python-env"
    if not pe.exists():  # as install.sh leaves it, with the Python that runs this
        (pe / "a").mkdir(parents=True)
        (pe / "a/env").symlink_to(sys.prefix)
        (pe / "a/record").write_text("python %d.%d.%d\n" % sys.version_info[:3])
        (pe / "current").symlink_to("a")
    return subprocess.run([ENGINE, *words], cwd=p.path, env=env, input=say, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout


def test_an_approval_holds_both_ways_with_the_engine(briefed):
    """Until the engine asks this module: the record that each writes, the other takes."""
    said = "this exact content is already approved."
    assert said in engine(briefed.approve(), "--trust", say="n\n")
    briefed.record.forget()
    assert said not in engine(briefed, "--trust", say="n\n")
    assert "approved.\n" in engine(briefed, "--trust", say="y\n")
    assert briefed.standing is Standing.APPROVED and briefed.record.content() == briefed.now
    briefed.role("a-1", "Two.\n")
    assert said not in engine(briefed, "--trust", say="n\n")
    briefed.approve()  # over the engine's record
    assert said in engine(briefed, "--trust", say="n\n")


# --- S8: a write that fails, on a real file system ---

def refused_leaves_all_as_it_was(p, hindrance=None):
    """An approval of what P is now cannot be recorded: nothing has changed."""
    now, was = p.now, (p.tree(), p.standing, p.record.content())
    with pytest.raises(OSError), hindrance or contextlib.nullcontext():
        p.record.approve(now)
    assert (p.tree(), p.standing, p.record.content()) == was


@nonroot
@pytest.mark.parametrize("before", [False, True])
def test_a_store_that_cannot_be_written_approves_nothing(briefed, before):
    briefed.trust.mkdir(parents=True)
    if before:
        briefed.approve().put(text="[allow]\nx.org\n")
    briefed.trust.chmod(0o555)
    refused_leaves_all_as_it_was(briefed)


def test_a_store_that_cannot_be_made_approves_nothing(briefed):
    (briefed.home / ".config").write_text("a file")
    refused_leaves_all_as_it_was(briefed)


def test_a_directory_where_the_digest_goes_approves_nothing(briefed):
    os.makedirs(briefed.record.path + "/x")
    refused_leaves_all_as_it_was(briefed)


def test_a_directory_where_the_text_goes_approved_and_nothing_kept(briefed):
    os.makedirs(briefed.record.text + "/x")
    with pytest.raises(NotKept) as e:
        briefed.approve()
    assert e.value.path == briefed.record.text
    assert briefed.standing is Standing.APPROVED and briefed.record.content() is None


@nonroot
def test_an_older_content_that_cannot_be_removed_is_none_that_is_kept(briefed):
    """So the next review shows the whole file, and says so truly."""
    briefed.approve().role("a-1", "Two.\n")
    os.chmod(briefed.record.purpose, 0o555)
    with pytest.raises(NotKept) as e:
        briefed.approve()
    assert e.value.path == briefed.record.purpose
    assert os.path.exists(briefed.record.text)  # the older one is there
    assert briefed.standing is Standing.APPROVED and briefed.record.content() is None
    briefed.role("a-1", "One.\n")  # the older content again: changed, and not said to be as approved
    assert briefed.standing is Standing.CHANGED and briefed.record.content() is None


@contextlib.contextmanager
def no_room(n):
    """No file can grow past N bytes: the kernel refuses the write that would. Around one call alone:
    pytest's own output may be a file."""
    was, sig = resource.getrlimit(resource.RLIMIT_FSIZE), signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (n, was[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, was)
        signal.signal(signal.SIGXFSZ, sig)


def test_no_room_for_the_digest_approves_nothing(briefed):
    briefed.approve().put(text="x")
    refused_leaves_all_as_it_was(briefed, no_room(10))


def test_no_room_for_the_content_approved_and_nothing_kept(briefed):
    now = briefed.approve().role("a-1", "long " * 100).now
    with pytest.raises(NotKept), no_room(100):  # the digest, 64 bytes, has room
        briefed.record.approve(now)
    assert briefed.standing is Standing.APPROVED and briefed.record.content() is None


KILL = """
import os, signal, sys
sys.path.insert(0, %r)
from agent_sandbox.core.approval import Content, Record
left = int(sys.argv[3])
def counted(f):
    def g(*a, **k):
        global left
        if left == 0:
            os.kill(os.getpid(), signal.SIGKILL)
        left -= 1
        return f(*a, **k)
    return g
c = Content.now(*sys.argv[1:3])
for n in ("open", "mkdir", "rename", "unlink", "rmdir", "write"):
    setattr(os, n, counted(getattr(os, n)))
Record(*sys.argv[1:3]).approve(c)
""" % ROOT


def test_killed_between_any_two_writes_no_content_is_kept_but_the_one_approved(briefed):
    """The digest is the old one or the new one, whole; and a content that is kept is its own."""
    old = briefed.approve().now
    seen = set()
    store = briefed.home / ".config"
    shutil.copytree(store, briefed.home / "was")
    briefed.role("a-1", "Two.\n").role("a-2", "Three.\n").put(text="[briefing:a-*]\n")
    new = briefed.now
    for n in range(200):
        shutil.rmtree(store)
        shutil.copytree(briefed.home / "was", store)
        done = subprocess.run([sys.executable, "-c", KILL, briefed.path, briefed.home, str(n)])
        held = briefed.record.digest
        assert held in (old.digest, new.digest)
        kept = briefed.record.content()
        assert kept is None or kept == (new if held == new.digest else old)
        assert briefed.standing is (Standing.APPROVED if held == new.digest else Standing.CHANGED)
        seen.add((held == new.digest, kept is not None))
        if done.returncode == 0:
            break
        assert done.returncode == -signal.SIGKILL
    assert n > 10 and seen == {(False, True), (True, False), (True, True)}


def test_the_store_is_the_users_own_and_never_the_projects(briefed):
    was = set(briefed.path.rglob("*"))
    assert set(briefed.approve().path.rglob("*")) == was


def test_a_policy_that_is_refused_has_no_content(proj):
    with pytest.raises(Refused):
        proj.put(text="[allow:+(a)]\n").now  # noqa: B018


def test_the_records_name_is_the_paths_hash(proj):
    assert os.path.basename(proj.record.path) == sha256_text(str(proj.path)) and approval.DOTFILE == ".agent-sandbox"
