"""What a session reads from a source on the host into a role's store (agent_sandbox/launch/reads.py, and components/connect-sync.py, which it runs).

By its clauses: the opening, part by part; the reading below it; each of the four reads; a store; and what a refusal leaves, which is nothing. How the engine asks: tests/unit/connect.bats and harness.bats."""

import hashlib
import json
import os
import pathlib
import signal
import socket
import stat
import subprocess
import sys

import pytest
from test_approval import nonroot

from agent_sandbox import core
from agent_sandbox.core import Refused
from agent_sandbox.launch import reads
from agent_sandbox.launch.reads import Notices, Reads
from conftest import ROOT
from odd_names import NAMES, prints

SYNC = ROOT + "/components/connect-sync.py"
WHATS = ("seed", "sync", "take", "shadows")
OF = ("skills", "asb --reset skills claude", "synced/", "own-")  # a key, its command, and the vendor's


class Host:
    """A home with a project in it, a source S of the user's in shared/, the state directory, and EXT, which nobody judged. TREE is made at each source, and at EXT's places with other content."""

    def __init__(self, top):
        self.top, self.home, self.project = top, top / "home", top / "home/proj"
        self.source, self.ext = self.home / "shared/s", top / "ext"
        self.state = self.home / ".local/state/agent-sandbox"
        self.role = self.state / "claude/-p/a/@paths"
        for d in (self.project, self.role, self.home / "session"):
            d.mkdir(parents=True)
        for at, text in ((self.source, "judged"), (self.ext, "another's"), (self.project / "s", "judged"), (self.ext / "s", "another's")):
            (at / "in").mkdir(parents=True)
            (at / "f").write_text(text)
            (at / "in/g").write_text(text)
        self.environ = {"HOME": str(self.home)}

    def reads(self, native=False):
        return Reads(native, self.environ)

    def ask(self, what, source, native="", kind="dir", capsys=None):
        """As a launch does it: the status of what refuses it, and where the read went to."""
        to = {"seed": self.role / "seed-only/x", "sync": self.role / "copy/x", "take": self.home / "session/of/f", "shadows": self.role / "seen/x.json"}[what]
        upper = self.role / "upper/x"
        if what == "shadows":
            upper.mkdir(parents=True, exist_ok=True)
        r, of = self.reads(native != ""), Notices(OF[0], OF[1], OF[2:])
        try:
            said = {"seed": lambda: r.seed(str(source), str(to), kind), "take": lambda: r.taken(str(source), str(to)), "sync": lambda: r.synced(str(source), SYNC, kind, str(to), str(self.role / "base/x.json"), of),
                    "shadows": lambda: r.shadowed(str(source), SYNC, str(upper), str(to), of)}[what]()
        except Refused as e:
            for text in e.messages:
                core.msg(text)
            return e.status, to
        for text in said or ():
            core.msg(text)
        return 0, to

    def left(self):
        """Every path below the state directory and the session's, but the directories that a read may make on its way."""
        return sorted(str(p.relative_to(self.home)) for t in (self.state, self.home / "session") for p in t.rglob("*") if p.is_symlink() or not p.is_dir() or p.name not in ("claude", "-p", "a", "@paths", "seed-only", "copy", "base", "of", "upper", "x"))


@pytest.fixture
def h(tmp_path):
    return Host(tmp_path)


def content(at):
    """What is at AT: the text of a file, or of every file below it."""
    return at.read_text() if at.is_file() else " ".join(p.read_text() for p in sorted(at.rglob("*")) if p.is_file() and not p.is_symlink())


def turn(at, to):
    """AT is a link to TO from now on."""
    os.rename(at, str(at) + ".was")
    os.symlink(to, at)


# ---- the user's own links ----

def test_the_home_may_be_a_link_and_nothing_below_it_nor_the_project(h):
    turn(h.top / "home", str(h.top / "home") + ".was")
    assert h.reads().source(str(h.project / "s")) is not None
    os.rename(h.project / "s", h.project / "t")
    os.symlink("t", h.project / "s")
    with pytest.raises(Refused):
        h.reads().source(str(h.project / "s"))
    turn(h.project, str(h.project) + ".was")
    with pytest.raises(Refused):
        h.reads().source(str(h.project / "t"))


def test_a_link_above_the_home_places_what_is_there(tmp_path):
    (tmp_path / "data").mkdir()
    os.symlink("data", tmp_path / "users")
    h = Host(tmp_path / "users")
    assert h.reads().source(str(h.source)) is not None


def test_a_link_above_the_home_places_what_is_beside_it_too(tmp_path):
    (tmp_path / "data").mkdir()
    os.symlink("data", tmp_path / "users")
    h = Host(tmp_path / "users")
    assert h.reads().source(str(h.ext / "s")) is not None
    os.rename(h.ext / "s", h.ext / "t")
    os.symlink("t", h.ext / "s")
    with pytest.raises(Refused):
        h.reads().source(str(h.ext / "s"))


def test_an_interrupted_read_says_nothing():
    """Ctrl-C while a first launch copies: the status that a shell gives it, and no traceback."""
    code = ("import signal, sys\nsignal.signal(signal.SIGINT, signal.default_int_handler)\nsys.path.insert(0, %r)\nfrom agent_sandbox import __main__\nfrom agent_sandbox.launch import reads\n"
            "def main(argv, environ):\n    raise KeyboardInterrupt\nreads.main = main\n__main__.main(['read', 'seed'])\n" % str(pathlib.Path(__file__).parents[2]))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert (r.returncode, r.stdout, r.stderr) == (-signal.SIGINT, "", "")


# ---- each read: from what was judged, or refused ----

@pytest.mark.parametrize("what", WHATS)
@pytest.mark.parametrize("part", ["shared", "shared/s"])
def test_a_source_that_became_a_link_is_refused_and_nothing_is_left(h, what, part, capfd):
    source = h.source / "f" if what == "take" else h.source
    turn(h.home / part, h.ext if part == "shared/s" else h.top)
    assert h.ask(what, source)[0] == reads.REFUSED
    named = "~/" + part
    on = "" if str(source) == str(h.home / part) else ", on the way of ~/" + str(source.relative_to(h.home))
    assert capfd.readouterr() == ("", "agent-sandbox: connect: %s became a symbolic link while this launch looked at it%s. Refusing to launch\n" % (named, on))
    assert h.left() == []


@pytest.mark.parametrize("what", WHATS)
def test_a_source_turned_once_it_is_open_gives_what_was_judged(h, what, monkeypatch):
    source, real = h.source / "f" if what == "take" else h.source, Reads.source

    def then_turned(self, *of):
        fd = real(self, *of)
        turn(h.source, h.ext)
        return fd
    monkeypatch.setattr(Reads, "source", then_turned)
    status, to = h.ask(what, source)
    assert status == 0
    if what == "shadows":
        monkeypatch.undo()
        os.unlink(h.source)
        os.rename(str(h.source) + ".was", h.source)
        before = to.read_text()
        assert h.ask(what, source)[0] == 0 and to.read_text() == before and "f" in json.loads(before)
    else:
        assert set(content(to).split()) == {"judged"}


@pytest.mark.parametrize("what", ["seed", "sync"])
def test_a_directory_below_it_turned_while_it_is_read_gives_nothing_of_another(h, what, monkeypatch):
    real, done = os.open, []

    def opening(path, *a, **k):
        if path == "in" and not done:
            done.append(1)
            turn(h.source / "in", h.ext / "in")
        return real(path, *a, **k)
    monkeypatch.setattr(os, "open", opening)
    status, to = h.ask(what, h.source)
    monkeypatch.undo()
    assert done and "another's" not in (content(to) if to.exists() else "")
    assert status in (0, reads.REFUSED) and (status == 0 or h.left() == [])


@pytest.mark.parametrize("what", ["seed", "take", "sync"])
def test_what_is_open_is_read_by_no_name_of_it(h, what, monkeypatch):
    real, done = os.open, []

    def opening(path, *a, **k):
        if str(path).startswith("/proc/self/fd/") and not done:
            done.append(1)
            turn(h.source, h.ext)
        return real(path, *a, **k)
    monkeypatch.setattr(os, "open", opening)
    status, to = h.ask(what, h.source / "f" if what == "take" else h.source)
    monkeypatch.undo()
    assert done and status == 0 and set(content(to).split()) == {"judged"}


def test_a_file_below_it_turned_once_it_is_listed_is_not_followed(h, monkeypatch):
    real = os.open

    def opening(path, *a, **k):
        if path == "g" and not (h.source / "in/g").is_symlink():
            turn(h.source / "in/g", h.ext / "in/g")
        return real(path, *a, **k)
    monkeypatch.setattr(os, "open", opening)
    status, _ = h.ask("seed", h.source)
    monkeypatch.undo()
    assert status == reads.REFUSED and h.left() == []


@pytest.mark.parametrize("what", ["seed", "sync"])
def test_no_content_of_what_a_link_below_leads_to_is_in_a_store(h, what):
    os.symlink(h.ext / "f", h.source / "to-file")
    os.symlink(h.ext, h.source / "to-dir")
    os.symlink("nowhere", h.source / "to-nothing")
    status, to = h.ask(what, h.source)
    assert status == 0 and set(content(to).split()) == {"judged"}
    assert {p.name for p in to.iterdir() if p.is_symlink()} == ({"to-file", "to-dir", "to-nothing"} if what == "seed" else set())


@pytest.mark.parametrize("kind", ["dir", "file"])
@pytest.mark.parametrize("what", ["seed", "sync"])
def test_a_source_that_is_not_there(h, what, kind):
    status, to = h.ask(what, h.home / "no/such", kind=kind)
    assert status == 0
    if what == "seed":
        assert to.is_dir() and not list(to.iterdir()) if kind == "dir" else to.read_text() == ""
    else:
        assert to.is_dir() if kind == "dir" else not to.exists()  # which the engine makes, as a mount point


def test_a_filter_is_handed_no_file_where_nothing_is_there(h):
    status, to = h.ask("take", h.home / "no")
    assert status == 0 and not to.exists()


def test_a_filters_copy_has_the_content_and_the_mode(h):
    os.chmod(h.source / "f", 0o640)
    _, to = h.ask("take", h.source / "f")
    assert to.read_text() == "judged" and stat.S_IMODE(to.stat().st_mode) == 0o640


# ---- the seed ----

def test_a_seed_is_the_directories_files_and_links_with_their_modes_and_times(h):
    s = h.source
    (s / "deep/er").mkdir(parents=True)
    (s / "deep/x").write_text("x")
    (s / "empty").mkdir()
    os.symlink("../f", s / "deep/l")
    os.link(s / "f", s / "f2")
    os.mkfifo(s / "fifo")
    with socket.socket(socket.AF_UNIX) as k:
        os.chdir(s)
        k.bind("sock")
        os.chdir(ROOT)
    os.chmod(s / "deep/x", 0o750)
    os.chmod(s / "empty", 0o500)
    for p, t in (("f", 11), ("deep/x", 12), ("deep/er", 13), ("deep", 14), ("empty", 15), (".", 16)):
        os.utime(s / p, (t, t))
    os.utime(s / "deep/l", (17, 17), follow_symlinks=False)
    os.utime(s / "deep", (14, 14))
    status, to = h.ask("seed", s)

    def look(at):
        def one(p):
            i = p.lstat()
            return (os.readlink(p), i.st_mtime_ns) if p.is_symlink() else (stat.S_IFMT(i.st_mode), stat.S_IMODE(i.st_mode), i.st_mtime_ns, p.read_bytes() if p.is_file() else b"")
        return {str(p.relative_to(at)): one(p) for p in [at, *at.rglob("*")]}
    want = {k: v for k, v in look(s).items() if k not in ("fifo", "sock")}
    os.chmod(s / "empty", 0o700)
    assert status == 0 and look(to) == want
    assert (to / "f").stat().st_ino != (to / "f2").stat().st_ino


def test_a_seed_is_made_once(h):
    _, to = h.ask("seed", h.source)
    (to / "f").write_text("the role's")
    (h.source / "f").write_text("changed")
    assert h.ask("seed", h.source)[0] == 0 and (to / "f").read_text() == "the role's"


def test_a_file_is_seeded_as_a_file(h):
    status, to = h.ask("seed", h.source / "f", kind="file")
    assert status == 0 and to.read_text() == "judged"


def test_what_an_interrupted_seed_left_is_taken_away(h):
    half = h.role / ("seed-only/x.seeding.%d" % os.getpid())
    half.mkdir(parents=True)
    (half / "f").write_text("half")
    assert h.ask("seed", h.source)[0] == 0 and not half.exists()


@pytest.mark.parametrize("moved", ["", "@paths", "@paths/seed-only", "@paths/copy", "@join-stage", "@join"])
def test_what_the_user_has_moved_by_a_link_is_where_it_leads(h, moved):
    """The role's own directory, or one on the way to a store: no role writes there. A launch, a session that joins, and its end."""
    at, disk = h.role.parent / moved, h.home / "disk"
    at.mkdir(exist_ok=True, parents=True)
    os.rename(at, disk)
    at.symlink_to(disk)
    for what in "seed", "sync":
        status, to = h.ask(what, h.source)
        assert status == 0 and content(to) == "judged judged"
    assert stage(h) == 0 and content(h.role.parent / "@join-stage/j7/s") == "judged judged"
    (h.role.parent / "@join").mkdir(exist_ok=True)
    os.rename(h.role.parent / "@join-stage/j7", h.role.parent / "@join/j7")
    assert clear(h) == 0 and not any((p / "j7").exists() for p in places(h)) and at.is_symlink() and disk.is_dir()


# ---- a store ----

@pytest.mark.parametrize("to", ["dir", "file", "nothing"])
@pytest.mark.parametrize("what", ["seed", "sync"])
def test_a_store_that_is_a_link_is_refused_and_says_what_to_remove(h, what, to, capfd):
    at = h.role / {"seed": "seed-only", "sync": "copy"}[what] / "x"
    at.parent.mkdir()
    at.symlink_to({"dir": h.ext, "file": h.ext / "f", "nothing": h.ext / "none"}[to])
    before = sorted(h.ext.rglob("*")), (h.ext / "f").read_text()
    assert h.ask(what, h.source)[0] == reads.REFUSED
    said = capfd.readouterr().err
    assert "the store ~/%s is a symbolic link" % at.relative_to(h.home) in said and "remove the link" in said and "--reset" not in said
    assert at.is_symlink() and (sorted(h.ext.rglob("*")), (h.ext / "f").read_text()) == before


# ---- what a session that joins has of its own ----

KINDS = [("dir", "d", ""), ("file", "f", ""), ("layer", "ov0", ""), ("dir", "s", "%s"), ("file", "t", "%s/f")]


def stage(h, *kinds, session="j7"):
    """As the engine asks: the status."""
    words = [w % h.source if "%s" in w else w for k in kinds or KINDS for w in k]
    return reads.main(["stage", str(h.project), "", str(h.role.parent / "@join-stage"), session, *words], h.environ)


def test_each_store_of_a_session_is_made_new(h):
    assert stage(h) == 0
    at = h.role.parent / "@join-stage/j7"
    assert sorted(str(p.relative_to(at)) for p in at.rglob("*")) == ["d", "f", "ov0", "ov0/upper", "ov0/work", "s", "s/f", "s/in", "s/in/g", "t"]
    assert (at / "f").read_text() == "" and content(at / "s") == "judged judged" and (at / "t").read_text() == "judged"
    assert stage(h, session="j8") == 0


def user(h):
    return {str(p.relative_to(h.ext)): (p.lstat().st_mode, p.read_text() if p.is_file() else "") for p in [h.ext, *h.ext.rglob("*")]}


@pytest.mark.parametrize("planted", ["a link", "a link to a file", "a link to nothing", "a directory", "a file"])
@pytest.mark.parametrize("kind", KINDS, ids=lambda k: k[0] + (", from a source" if k[2] else ""))
def test_a_name_that_is_there_refuses_the_session(h, kind, planted, capfd, monkeypatch):
    """The role writes in the stage: one of its processes makes the name once the session's directory is there."""
    make, before = {"a link": lambda p: p.symlink_to(h.ext), "a link to a file": lambda p: p.symlink_to(h.ext / "f"), "a link to nothing": lambda p: p.symlink_to(h.ext / "none"), "a directory": pathlib.Path.mkdir,
                    "a file": lambda p: p.write_text("the role's")}[planted], user(h)
    real, at = os.mkdir, h.role.parent / "@join-stage/j7"

    def made(path, *a, **k):
        real(path, *a, **k)
        if path == "j7":
            make(at / kind[1])
    monkeypatch.setattr(os, "mkdir", made)
    assert stage(h, kind) == reads.REFUSED
    said = capfd.readouterr().err
    assert "~/%s is there already" % (at / kind[1]).relative_to(h.home) in said and said.count("\n") == 1
    assert user(h) == before


@pytest.mark.parametrize("planted", ["a link", "a directory", "a directory with the link in it"])
def test_a_directory_made_beforehand_refuses_the_session(h, planted, capfd):
    before, at = user(h), h.role.parent / "@join-stage/j7"
    at.parent.mkdir()
    if planted == "a link":
        at.symlink_to(h.ext)
    else:
        at.mkdir()
        if "link" in planted:
            for _, name, _ in KINDS:
                (at / name).symlink_to(h.ext / "f")
    assert stage(h) == reads.REFUSED
    assert "~/%s is there already" % at.relative_to(h.home) in capfd.readouterr().err
    assert user(h) == before


@pytest.mark.parametrize("name", ["j7", "ov0"])
def test_a_directory_turned_once_it_is_made_gives_nothing_outside(h, name, monkeypatch):
    before, real, stages = user(h), os.mkdir, h.role.parent / "@join-stage"

    def made(path, *a, **k):
        real(path, *a, **k)
        if path == name:
            turn(stages / ("j7" if name == "j7" else "j7/ov0"), h.ext)
    monkeypatch.setattr(os, "mkdir", made)
    assert stage(h) == reads.REFUSED and user(h) == before


def test_a_session_whose_source_became_a_link_is_refused(h, capfd):
    turn(h.source, h.ext)
    assert stage(h, KINDS[3]) == reads.REFUSED and "~/shared/s became a symbolic link" in capfd.readouterr().err
    assert not list((h.role.parent / "@join-stage/j7").iterdir())


def test_a_session_whose_source_is_a_directory_where_a_file_is_wanted(h, capfd):
    assert stage(h, ("file", "t", "%s")) == reads.REFUSED and "~/shared/s is a directory, where a file is wanted" in capfd.readouterr().err


def clear(h, session="j7"):
    return reads.main(["clear", str(h.project), "", str(h.role.parent), session], h.environ)


def places(h):
    return [h.role.parent / s for s in reads.STAGES]


def test_what_one_session_had_is_taken_away_and_no_others(h):
    for at in places(h):
        for j in ("j7", "j8"):
            (at / j / "d/in").mkdir(parents=True)
            (at / j / "d/in/f").write_text("x")
            (at / j / "l").symlink_to("nowhere")
    assert clear(h) == 0
    assert [sorted(p.name for p in at.iterdir()) for at in places(h)] == [["j8"], ["j8"]] and (places(h)[0] / "j8/d/in/f").exists()
    assert clear(h, "") == 0 and not any(at.exists() for at in places(h))
    assert clear(h) == clear(h, "") == 0  # nothing is there


@nonroot
def test_a_directory_with_no_permission_is_taken_away(h):
    """As an overlay leaves its own."""
    at = places(h)[1] / "j7/ov0/work/work"
    at.mkdir(parents=True)
    (at / "f").write_text("x")
    for p, mode in ((at, 0), (at.parent, 0o500), (at.parent.parent, 0o100)):
        os.chmod(p, mode)
    assert clear(h) == 0 and not (places(h)[1] / "j7").exists()


@pytest.mark.parametrize("session", ["j7", ""])
@pytest.mark.parametrize("to", ["d", "f", "none"])
@pytest.mark.parametrize("name", ["", "s", "s/in/l"])
def test_a_link_is_taken_away_as_a_link(h, name, to, session):
    (h.ext / "d").mkdir()
    (h.ext / "d/f").write_text("x")
    os.chmod(h.ext / "d/f", 0o400)
    os.chmod(h.ext / "f", 0o400)
    os.chmod(h.ext / "d", 0o500)
    before = user(h)
    for at in places(h):
        link = at / "j7" / name if name else at / "j7"
        link.parent.mkdir(parents=True)
        link.symlink_to(h.ext / to)
    assert clear(h, session) == 0
    assert user(h) == before and not any(os.path.lexists(at / "j7") for at in places(h))
    os.chmod(h.ext / "d", 0o700)


class Turning:
    """The name AT is a link to TO before the STEP-th call of the clearing's: CALLS, how many there were."""

    def __init__(self, step, at, to, aside):
        self.step, self.at, self.to, self.aside, self.calls, self.rename = step, at, to, aside, 0, os.rename

    def before(self, real):
        def then(*a, **k):
            self.calls += 1
            if self.calls == self.step and os.path.lexists(self.at):
                self.rename(self.at, self.aside)
                os.symlink(self.to, self.at)
            return real(*a, **k)
        return then


@pytest.mark.parametrize("mode", [0o500, 0o755])  # one whose mode would change, and one from which a file could go
@pytest.mark.parametrize("which", ["", "in", "in/deep"])
def test_a_directory_turned_at_any_step_of_the_clearing_gives_nothing_outside(h, which, mode):
    os.chmod(h.ext / "f", 0o400)
    os.chmod(h.ext, mode)
    before, at, step, steps = user(h), places(h)[0] / "j7", 0, 1
    while step < steps:  # as many as a clearing has
        step += 1
        (at / "in/deep").mkdir(parents=True)
        (at / "in/deep/f").write_text("x")
        os.chmod(at / "in/deep", 0o300)  # to be read, it is given permission; it can be moved
        os.chmod(at / "in", 0o300)
        t = Turning(step, at / which, h.ext, places(h)[0] / "aside")
        with pytest.MonkeyPatch.context() as m:
            for name in ("unlink", "open", "chmod", "listdir", "rmdir"):
                m.setattr(os, name, t.before(getattr(os, name)))
            status = clear(h)
        steps = max(steps, t.calls)
        assert status in (0, reads.REFUSED) and user(h) == before, step
        assert clear(h, "") == 0 and not places(h)[0].exists() and user(h) == before, step
    assert steps > 20
    os.chmod(h.ext, 0o700)


@pytest.mark.parametrize("session", ["j7", ""])
def test_a_directory_of_any_depth_is_taken_away(h, session):
    for at in places(h):
        (at / "j7/f").mkdir(parents=True)
        fd = os.open(at / "j7", os.O_RDONLY)
        for _ in range(sys.getrecursionlimit() + 200):
            os.mkdir("d", dir_fd=fd)
            below = os.open("d", os.O_RDONLY, dir_fd=fd)
            os.close(fd)
            fd = below
        os.close(fd)
    assert clear(h, session) == 0 and not any((at / "j7").exists() for at in places(h))


@nonroot
def test_one_place_that_cannot_be_cleared_leaves_the_other_cleared(h, capfd):
    for at in places(h):
        (at / "j7/d").mkdir(parents=True)
    os.chmod(places(h)[0], 0)
    status = clear(h)
    os.chmod(places(h)[0], 0o700)
    assert status == reads.REFUSED and "@join-stage could not be cleared: Permission denied" in capfd.readouterr().err
    assert [(at / "j7").exists() for at in places(h)] == [True, False]


def test_what_cannot_be_cleared_is_said(h, capfd, monkeypatch):
    (places(h)[0] / "j7").mkdir(parents=True)

    def busy(*a, **k):
        raise OSError(16, "Device or resource busy")
    monkeypatch.setattr(os, "rmdir", busy)
    assert clear(h) == reads.REFUSED
    assert "@join-stage could not be cleared: Device or resource busy" in capfd.readouterr().err


# ---- under native nothing is judged ----

@pytest.mark.parametrize("what", WHATS)
def test_under_native_a_source_is_read_where_it_leads(h, what):
    turn(h.source, h.ext)
    status, to = h.ask(what, h.source / "f" if what == "take" else h.source, native="1")
    assert status == 0 and (what == "shadows" or "another's" in content(to))


def test_under_native_a_store_that_is_there_is_left_as_it_is(h):
    for _ in range(2):
        status, to = h.ask("seed", h.source, native="1")
        assert status == 0 and content(to) == "judged judged"
    turn(to, h.ext)
    assert h.ask("seed", h.source, native="1")[0] == 0 and to.is_symlink()


# ---- every failure is a sentence, and leaves nothing half made ----

def refused(h, capfd, what, source, **how):
    status, _ = h.ask(what, source, **how)
    said = capfd.readouterr()
    assert status == reads.REFUSED and said.out == "" and h.left() == []
    assert said.err.startswith("agent-sandbox: connect: ") and said.err.endswith(". Refusing to launch\n") and said.err.count("\n") == 1
    return said.err


@pytest.mark.parametrize("native", ["", "1"])
@pytest.mark.parametrize("what", ["seed", "sync", "take"])
def test_a_source_that_is_no_directory_and_no_file(h, capfd, what, native):
    """It is not opened to be read: that would wait for a writer, which fails here once a second has gone."""
    def late(*_):
        raise TimeoutError("the read waits")
    before = signal.signal(signal.SIGALRM, late)
    signal.alarm(1)
    try:
        os.mkfifo(h.home / "fifo")
        assert "~/fifo is neither a file nor a directory" in refused(h, capfd, what, h.home / "fifo", native=native)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)


@pytest.mark.parametrize("what", ["seed", "sync", "take"])
def test_a_directory_where_a_file_is_wanted(h, capfd, what):
    assert "~/shared/s is a directory, where a file is wanted" in refused(h, capfd, what, h.source, kind="file")


@nonroot
@pytest.mark.parametrize("what", ["seed", "sync", "take"])
def test_a_source_that_cannot_be_read(h, capfd, what):
    os.chmod(h.source / "f", 0)
    assert "~/shared/s/f could not be read: Permission denied" in refused(h, capfd, what, h.source / "f", kind="file")


@nonroot
def test_a_file_below_it_that_a_seed_cannot_read(h, capfd):
    os.chmod(h.source / "in/g", 0)
    assert "~/shared/s could not be copied to ~/.local/state/agent-sandbox/claude/-p/a/@paths/seed-only/x: Permission denied" in refused(h, capfd, "seed", h.source)


@nonroot
def test_a_store_that_cannot_be_written(h, capfd):
    (h.role / "copy/x").mkdir(parents=True)
    os.chmod(h.role / "copy/x", 0o500)
    status, to = h.ask("sync", h.source)
    os.chmod(to, 0o700)
    assert status == reads.REFUSED and "could not be brought into" in capfd.readouterr().err


# ---- a copy does not follow a link in its source ----

LINKS = {"a file": lambda h: h.ext / "f", "a file, by a relative text": lambda h: os.path.relpath(h.ext / "f", h.source), "a file of the source": lambda h: "f", "a directory": lambda h: h.ext, "nothing": lambda h: "nowhere", "itself": lambda h: "l"}


@pytest.mark.parametrize("to", LINKS)
def test_a_link_in_the_source_is_passed_over(h, to, capfd):
    os.symlink(LINKS[to](h), h.source / "l")
    for text in ("judged", "refreshed"):  # and what is no link is copied, and refreshed
        (h.source / "f").write_text(text)
        status, at = h.ask("sync", h.source)
        assert status == 0 and capfd.readouterr() == ("", "")
        assert sorted(str(p.relative_to(at)) for p in at.rglob("*")) == ["f", "in", "in/g"] and (at / "f").read_text() == text
    assert sorted(json.loads((h.role / "base/x.json").read_text())) == ["f", "in/g"]


@pytest.mark.parametrize("changed", [False, True])
def test_a_link_that_takes_a_files_place_is_that_file_gone(h, changed, capfd):
    """The nine cases: taken away where the role has not changed it; its own where it has, and nothing is said."""
    _, at = h.ask("sync", h.source)
    if changed:
        (at / "f").write_text("the role's")
    turn(h.source / "f", h.ext / "f")
    for _ in range(2):
        assert h.ask("sync", h.source)[0] == 0 and capfd.readouterr() == ("", "")
        assert (at / "f").read_text() == "the role's" if changed else not (at / "f").exists()


def test_a_file_that_takes_a_links_place_is_a_new_file(h):
    os.symlink(h.ext / "f", h.source / "l")
    _, at = h.ask("sync", h.source)
    os.unlink(h.source / "l")
    (h.source / "l").write_text("now a file")
    assert h.ask("sync", h.source)[0] == 0 and (at / "l").read_text() == "now a file"


def test_a_store_that_has_a_file_from_a_link(h):
    """As one made before has it: the source has no such file."""
    os.symlink(h.ext / "f", h.source / "l")
    _, at = h.ask("sync", h.source)
    base = h.role / "base/x.json"
    (at / "l").write_text("another's")
    base.write_text(json.dumps({**json.loads(base.read_text()), "l": hashlib.sha256(b"another's").hexdigest()}))
    assert h.ask("sync", h.source)[0] == 0 and not (at / "l").exists()


def test_a_link_in_the_source_is_no_file_for_the_shadow_check(h, capfd):
    os.symlink(h.ext / "f", h.source / "l")
    upper = h.role / "upper/x"
    upper.mkdir(parents=True)
    (upper / "l").write_text("the role's")
    _, seen = h.ask("shadows", h.source)
    (h.ext / "f").write_text("changed")
    assert h.ask("shadows", h.source)[0] == 0 and capfd.readouterr() == ("", "")
    assert sorted(json.loads(seen.read_text())) == ["f", "in/g"]


@nonroot
def test_a_shadow_check_that_fails_is_said_and_stops_no_launch(h, capfd):
    """What is said names what failed: here the record of the look, and not the source or the layer."""
    _, seen = h.ask("shadows", h.source)
    os.chmod(seen.parent, 0o500)
    status = h.ask("shadows", h.source)[0]
    os.chmod(seen.parent, 0o700)
    assert status == 0 and capfd.readouterr() == ("", "agent-sandbox: connect: could not check 'skills' for shadowed files: ~/%s.tmp.%d: Permission denied\n" % (seen.relative_to(h.home), os.getpid()))


# ---- what is said of a file that does not follow the user's ----

MINE = "To take yours instead: asb --reset skills claude"
IN_THE_WAY = "in this sandbox's copy is %s; the sync left it as it is, so the sandbox's copy there does not follow yours. Remove it, or take yours: asb --reset skills claude"


def said(capfd):
    """Each message, without its beginning; and nothing is on stdout."""
    out, err = capfd.readouterr()
    lines = err.split("\n")
    assert out == "" and lines.pop() == "" and all(x.startswith("agent-sandbox: ") and prints(x) for x in lines), err
    return [x.removeprefix("agent-sandbox: ") for x in lines]


def both_changed(h, what, names):
    """Of each of NAMES the role has a version of its own, and the user has changed theirs since."""
    for name in names:
        (h.source / name).parent.mkdir(exist_ok=True)
        (h.source / name).write_text("one")
    _, to = h.ask(what, h.source)
    store = to if what == "sync" else h.role / "upper/x"
    for name in names:
        (store / name).parent.mkdir(parents=True, exist_ok=True)
        (store / name).write_text("the role's")
        (h.source / name).write_text("two")


def test_a_file_that_both_have_changed_is_said_at_every_launch(h, capfd):
    both_changed(h, "sync", ["in/g"])
    for _ in range(2):
        assert h.ask("sync", h.source)[0] == 0
        assert said(capfd) == ["connect: skills: kept this sandbox's 'in/g'; your own copy of it has changed since. " + MINE]


ONE_OF = {"dir": ("s", "in/g"), "file": ("s/f", "")}  # a source, and one file of it


@pytest.mark.parametrize("kind", ONE_OF)
@pytest.mark.parametrize("way", ["the record is lost", "both changed it"])
def test_a_file_that_is_the_same_on_both_sides_is_kept_over_nothing(h, way, kind, capfd):
    """So nothing is said, and nothing is done (T119): the record is of what the copy took, and it has taken nothing."""
    of, name = ONE_OF[kind]
    source, record = h.home / "shared" / of, h.role / "base/x.json"
    (h.role / "copy").mkdir()
    _, at = h.ask("sync", source, kind=kind)
    if way == "the record is lost":  # a first sync that was ended between its copies and its record
        record.unlink()
        was = {}
    else:
        was = json.loads(record.read_text())
        for side in source, at:
            (side / name).write_text("the role's")
    before = (at / name).stat()
    for _ in range(2):
        assert h.ask("sync", source, kind=kind)[0] == 0 and said(capfd) == []
        assert json.loads(record.read_text()) == was and (at / name).stat().st_mtime_ns == before.st_mtime_ns and (at / name).read_text() == (source / name).read_text()


@pytest.mark.parametrize("then", ["goes back", "is deleted", "is another"])
@pytest.mark.parametrize("name", ["in/g", "in/new"], ids=["the role changed it", "the role created it"])
def test_the_roles_file_stays_its_own_once_the_users_was_the_same(h, name, then, capfd):
    """The user has taken the role's version over, and a launch found the two alike. Whatever becomes of the user's then, the role's work is not taken back, nor removed; and a file that differs from what the record has is said."""
    source, was = h.source / name, "judged"
    _, at = h.ask("sync", h.source)
    (at / name).write_text("the role's")
    h.ask("sync", h.source)
    source.write_text("the role's")
    said(capfd)
    assert h.ask("sync", h.source)[0] == 0 and said(capfd) == []
    source.unlink() if then == "is deleted" else source.write_text(was if then == "goes back" else "another")
    for _ in range(2):
        assert h.ask("sync", h.source)[0] == 0 and (at / name).read_text() == "the role's"
        silent = then == "is deleted" or then == "goes back" and name == "in/g"
        assert said(capfd) == ([] if silent else ["connect: skills: kept this sandbox's '%s'; your own copy of it has changed since. %s" % (name, MINE)])


@pytest.mark.parametrize("kind", ONE_OF)
@pytest.mark.parametrize("way", ["the record is lost", "both changed it"])
def test_a_file_that_differs_is_kept_and_said_at_every_launch(h, way, kind, capfd):
    of, name = ONE_OF[kind]
    source, record = h.home / "shared" / of, h.role / "base/x.json"
    (h.role / "copy").mkdir()
    _, at = h.ask("sync", source, kind=kind)
    (at / name).write_text("the role's")
    if way == "the record is lost":
        record.unlink()
    else:
        (source / name).write_text("the user's")
    for _ in range(2):
        assert h.ask("sync", source, kind=kind)[0] == 0 and (at / name).read_text() == "the role's"
        assert said(capfd) == ["connect: skills: kept this sandbox's '%s'; your own copy of it has changed since. %s" % (name or "f", MINE)]


def test_the_one_file_of_a_path_that_is_one_has_its_sources_name(h, capfd):
    source = h.source / "f"
    (h.role / "copy").mkdir()
    _, at = h.ask("sync", source, kind="file")
    at.write_text("the role's")
    source.write_text("two")
    assert h.ask("sync", source, kind="file")[0] == 0
    assert said(capfd) == ["connect: skills: kept this sandbox's 'f'; your own copy of it has changed since. " + MINE]


@pytest.mark.parametrize("what, is_", [("link", "a symlink"), ("special", "neither a regular file nor a directory (a FIFO, a socket or a device)"), ("dir", "a directory where your copy has a file"), ("file", "a file where your copy has a directory")])
def test_what_is_in_the_way_is_said_by_what_it_is_and_where(h, what, is_, capfd):
    _, at = h.ask("sync", h.source)
    if what == "file":
        there = at / "in"
        (there / "g").unlink()
        there.rmdir()
        there.write_text("the role's")
        (h.source / "in/new").write_text("new")
    else:
        there = at / "new"
        (h.source / "new").write_text("new")
        {"link": lambda: there.symlink_to(h.ext / "f"), "special": lambda: os.mkfifo(there), "dir": there.mkdir}[what]()
    assert h.ask("sync", h.source)[0] == 0
    assert said(capfd) == ["connect: skills: '%s' " % there + IN_THE_WAY % is_]


@pytest.mark.parametrize("what, is_", [("link", "a symlink"), ("file", "a file where your copy has a directory")])
def test_what_is_in_the_way_of_many_files_is_said_once(h, what, is_, capfd):
    _, at = h.ask("sync", h.source)
    (h.source / "new").mkdir()
    for name in "abc":
        (h.source / "new" / name).write_text("new")
    there = at / "new"
    there.symlink_to(h.ext) if what == "link" else there.write_text("the role's")
    assert h.ask("sync", h.source)[0] == 0
    assert said(capfd) == ["connect: skills: '%s' " % there + IN_THE_WAY % is_]


def test_what_is_in_the_way_is_said_of_the_vendors_files_too(h, capfd):
    """The agent's own writing makes no link of them."""
    _, at = h.ask("sync", h.source)
    (h.source / "own-y").write_text("new")
    (at / "own-y").symlink_to(h.ext / "f")
    assert h.ask("sync", h.source)[0] == 0
    assert said(capfd) == ["connect: skills: '%s' " % (at / "own-y") + IN_THE_WAY % "a symlink"]


def test_a_file_that_a_layer_hides_is_said(h, capfd):
    both_changed(h, "shadows", ["f"])
    for _ in range(2):
        assert h.ask("shadows", h.source)[0] == 0
        assert said(capfd) == ["connect: skills: this sandbox has its own 'f' and your copy of it has changed since. The sandbox goes on using its own. To take yours: asb --reset skills claude"]


@pytest.mark.parametrize("what", ["sync", "shadows"])
def test_the_vendors_files_are_not_named(h, what, capfd):
    """The agent rewrites them on both sides. By what the name begins with, and by that alone."""
    both_changed(h, what, ["synced/x", "own-y", "not-synced", "in/own-z"])
    h.ask(what, h.source)
    lines = said(capfd)
    assert len(lines) == 2 and "'in/own-z'" in lines[0] and "'not-synced'" in lines[1]


@pytest.mark.parametrize("what", ["sync", "shadows"])
def test_whatever_a_file_is_called_one_sentence_is_said_of_it(h, what, capfd):
    """The role gives a file its name. A line break in it ends no sentence and begins none, and nothing of it acts on the terminal."""
    names = [x for x in NAMES if "/" not in x and "\0" not in x and x not in (".", "..")]
    assert any("\n" in x for x in names) and any("\x1b" in x for x in names)
    both_changed(h, what, names)
    assert h.ask(what, h.source)[0] == 0
    begins, ends = ("kept this sandbox's '", "'; your own copy of it has changed since. " + MINE) if what == "sync" else ("this sandbox has its own '", "' and your copy of it has changed since. The sandbox goes on using its own. To take yours: asb --reset skills claude")
    lines = said(capfd)
    assert len(lines) == len(names) and all(x.startswith("connect: skills: " + begins) and x.endswith(ends) for x in lines)


def test_whatever_stands_in_the_way_is_called_one_sentence_is_said_of_it(h, capfd):
    """A name that has a line of the component's own in it, too."""
    names = ["n\nlink notes.md", "n\nconflict f", "e\x1b[1A\x1b[2Kx", "\udcff"]
    _, at = h.ask("sync", h.source)
    for name in names:
        (h.source / name).write_text("new")
        (at / name).symlink_to(h.ext / "f")
    assert h.ask("sync", h.source)[0] == 0
    lines = said(capfd)
    assert len(lines) == len(names) and all(x.startswith("connect: skills: '%s/" % at) and x.endswith("' " + IN_THE_WAY % "a symlink") for x in lines)


def test_a_component_that_is_not_there_refuses_the_sync(h, capfd):
    with pytest.raises(Refused) as e:
        h.reads().synced(str(h.source), str(h.top / "none.py"), "dir", str(h.role / "copy/x"), str(h.role / "base/x.json"), Notices(*OF[:2]))
    assert e.value.status == reads.REFUSED and h.left() == []
    assert [*e.value.messages] == ["connect: cannot find the sync helper at %s/none.py (re-run install.sh, or set AGENT_SANDBOX_CONNECT_SYNC)" % h.top]


# ---- the sync's own side of a source that changes ----

def component():
    return reads._module(SYNC)


def test_a_file_that_goes_between_the_comparison_and_the_copy_is_not_recorded(h, monkeypatch):
    m, real = component(), None
    real = m.copy_file

    def gone_first(source, copy, rel):
        if rel == "f":
            os.unlink(h.source / "f")
        return real(source, copy, rel)
    m.copy_file = gone_first
    copy, base = str(h.role / "c"), str(h.role / "b.json")
    m.sync("dir", os.open(h.source, os.O_RDONLY), copy, base)
    assert not os.path.exists(copy + "/f") and list(json.loads(pathlib.Path(base).read_text())) == ["in/g"]


def test_what_is_recorded_is_what_was_copied(h):
    """A file that changes between the comparison and the copy is no conflict at the next launch."""
    m = component()
    real = m.copy_file

    def changed_first(source, copy, rel):
        (h.source / rel).write_text("later")
        return real(source, copy, rel)
    m.copy_file = changed_first
    copy, base = str(h.role / "c"), str(h.role / "b.json")
    m.sync("dir", os.open(h.source, os.O_RDONLY), copy, base)
    m.copy_file = real
    (h.source / "f").write_text("later still")
    assert m.sync("dir", os.open(h.source, os.O_RDONLY), copy, base) == ([], []) and pathlib.Path(copy, "f").read_text() == "later still"
