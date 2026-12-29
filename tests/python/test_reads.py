"""What a session reads from a source on the host into a role's store (agent_sandbox/launch/reads.py, and components/connect-sync.py, which it runs).

By its clauses: the opening, part by part; the reading below it; each of the four reads; a store; and what a refusal leaves, which is nothing. How the engine asks: tests/unit/connect.bats and harness.bats."""

import ast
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

from agent_sandbox.core import Refused
from agent_sandbox.launch import reads
from agent_sandbox.launch.reads import Reads
from conftest import ROOT

SYNC = ROOT + "/components/connect-sync.py"
WHATS = ("seed", "sync", "take", "shadows")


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
        return Reads(str(self.project), native, self.environ)

    def ask(self, what, source, native="", kind="dir", capsys=None):
        """As the engine asks: the status, and where the read went to."""
        to = {"seed": self.role / "seed-only/x", "sync": self.role / "copy/x", "take": self.home / "session/of/f", "shadows": self.role / "seen/x.json"}[what]
        upper = self.role / "upper/x"
        if what == "shadows":
            upper.mkdir(parents=True, exist_ok=True)
        words = {"seed": [to, kind], "take": [to], "sync": [SYNC, kind, to, self.role / "base/x.json"], "shadows": [SYNC, upper, to]}[what]
        return reads.main([what, str(self.project), native, str(source), *map(str, words)], self.environ), to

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


# ---- the opening ----

def test_a_path_with_no_link_on_its_way_is_opened_as_what_is_there(h):
    fd = reads.opened(str(h.source / "in/g"))
    assert os.path.samestat(os.fstat(fd), os.stat(h.source / "in/g"))
    assert reads.opened(str(h.source / "no/such")) is None and reads.opened(str(h.source / "f/x")) is None
    assert os.path.samestat(os.fstat(reads.opened("/")), os.stat("/"))


@pytest.mark.parametrize("part", ["home", "home/shared", "home/shared/s", "home/shared/s/in"])
def test_each_part_that_is_a_link_is_named(h, part):
    path = h.source / "in"
    turn(h.top / part, str(h.top / part) + ".was")
    with pytest.raises(reads._Link) as e:
        reads.opened(str(path))
    assert e.value.at == str(h.top / part)


@pytest.mark.parametrize("top", ["home", "home/proj"])
def test_the_home_or_the_project_may_be_a_link_and_nothing_below_them(h, top):
    turn(h.top / top, str(h.top / top) + ".was")
    assert h.reads().source(str(h.project / "s")) is not None
    os.rename(h.project / "s", h.project / "t")
    os.symlink("t", h.project / "s")
    with pytest.raises(Refused):
        h.reads().source(str(h.project / "s"))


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
    return reads.main(["stage", str(h.project), "", "", str(h.role.parent / "@join-stage"), session, *words], h.environ)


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
    return reads.main(["clear", str(h.project), "", "", str(h.role.parent), session], h.environ)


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
def test_a_shadow_check_that_cannot_be_recorded_is_said(h, capfd):
    """Its status is no refusal: the launch says that it could not check, and goes on."""
    _, seen = h.ask("shadows", h.source)
    os.chmod(seen.parent, 0o500)
    status = h.ask("shadows", h.source)[0]
    os.chmod(seen.parent, 0o700)
    said = capfd.readouterr().err
    assert status == 1 and "could not be compared with" in said and said.endswith("Permission denied\n") and "Traceback" not in said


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


def test_the_component_never_ends_with_the_status_of_a_refusal():
    """The engine says what it says by that status, as it is: its `return`s and exits have no such number, and its `main` alone gives a status."""
    tree = ast.parse(pathlib.Path(SYNC).read_text())
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    given = [n.value for n in ast.walk(main) if isinstance(n, ast.Return)]
    assert {n.value for n in given if isinstance(n, ast.Constant)} == {0, 2} and all(isinstance(n, ast.Constant) for n in given)
    assert [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) in ("sys.exit", "exit", "os._exit")] == ["sys.exit(main(sys.argv[1:]))"]
