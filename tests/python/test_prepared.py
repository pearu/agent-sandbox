"""What a profile adds to a launch, and what that changes on the host (agent_sandbox/launch/prepared.py, T125): how a file of the user's is judged and read, what is made and when, and the role's own config file where the account is another. What the
shipped profiles add: test_profile_sshd.py, test_profile_claude.py."""

import contextlib
import os
import pwd
import shutil
import stat

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.questions import Change, Launch, Linked, Runs
from agent_sandbox.launch import made, prepared
from agent_sandbox.launch.prepared import content
from plan_harness import World


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def bound(args, at):
    """How what is mounted AT a place is, and from where."""
    return next(x[:2] for x in zip(args, args[1:], args[2:]) if "bind" in x[0] and x[2] == at)


def said(capfd):
    return [x.removeprefix("agent-sandbox: ") for x in capfd.readouterr().err.splitlines()]


# ---- a file of the user's ----

def test_a_file_is_read_through_no_link_but_the_users_own(w):
    """Where the link stands: what no sandbox can be given to write is the user's; any other place, and asb's own directories, are not. The file itself may lie anywhere."""
    (w.home / "o/f").write_text("the keys")
    (w.home / ".ssh").mkdir()
    (w.home / ".config/agent-sandbox").mkdir(parents=True)
    text = lambda path: content(w.path(path), w.of.guard)  # noqa: E731
    for place in "~/o/keys", "./keys", "~/.ssh/authorized_keys", "~/.config/agent-sandbox/keys", "~/keys":
        os.link(w.path("~/o/f"), w.path(place))
        assert text(place) == b"the keys"
    for link in "~/l", "~/.config/l", "~/.ssh/l":
        w.link(link, "~/o/f")
        assert text(link) == b"the keys"
    w.link("~/in", "~/o")
    assert text("~/in/f") == b"the keys"
    for link in "./l", "~/dotfiles/l", "~/.config/agent-sandbox/l", "@a/l":
        w.link(link, "~/o/f")
        with pytest.raises(Linked) as e:
            text(link)
        assert (e.value.link, e.value.to) == (w.path(link), w.path("~/o/f"))
    w.link("~/o/up", "..")
    w.link("~/first", "~/o/up")  # one of the user's, and one behind it that is not
    with pytest.raises(Linked) as e:
        text("~/first/o/f")
    assert (e.value.link, e.value.to) == (w.path("~/o/up"), "..")
    w.link("./up", "~/o/up")  # of two that are not, the first
    with pytest.raises(Linked) as e:
        text("./up/o/f")
    assert e.value.link == w.path("./up")


def test_what_is_no_file_to_read(w):
    os.mkfifo(w.path("~/fifo"))
    w.link("~/loop", "~/loop")
    (w.home / "no").write_text("x")
    (w.home / "no").chmod(0)
    for path in "~/none", "~/none/x", "~/o/f/x", "~/o", "~/fifo", "~/loop", *(["~/no"] if os.getuid() else []):
        with pytest.raises(OSError):
            content(w.path(path), w.of.guard)


def test_a_link_that_is_put_there_after_the_look_is_not_followed(w, monkeypatch):
    (w.home / "secret").write_text("SECRET")
    for path, part in ("~/o/f", "~/o/f"), ("~/d/in/f", "~/d/in"):
        (w.home / path[2:]).write_text("x")

        def turned(place, opened=prepared.opened, part=part):
            os.rename(w.path(part), w.path(part) + ".was")
            w.link(part, "~/secret")
            return opened(place)
        monkeypatch.setattr(prepared, "opened", turned)
        with pytest.raises(Linked) as e:
            content(w.path(path), w.of.guard)
        assert (e.value.link, e.value.to) == (w.path(part), w.path("~/secret"))
        monkeypatch.undo()


def test_what_is_read_is_what_was_opened(w, monkeypatch):
    """Whatever has its name by then."""
    def turned(place, opened=prepared.opened):
        fd = opened(place)
        os.rename(place, place + ".was")
        w.link(place, "~/secret")
        return fd
    (w.home / "secret").write_text("SECRET")
    monkeypatch.setattr(prepared, "opened", turned)
    assert content(w.path("~/o/f"), w.of.guard) == b"the user's"


# ---- what is made ----

def maker(w):
    return made.Maker(made.Of(str(w.home), (str(w.home), str(w.state)), False, "/none", "", str, lambda name, source: source))


def test_its_files_are_whole_and_the_users_alone_and_made_anew(w):
    at = w.path("@a/own")
    for text in b"one", b"two":
        prepared.makes(Launch({at + "/f": text, at + "/g": b""}), maker(w), "pr", {})
        assert sorted(os.listdir(at)) == ["f", "g"] and open(at + "/f", "rb").read() == text
    assert stat.S_IMODE(os.stat(at).st_mode) == 0o700 and {stat.S_IMODE(os.stat(at + "/" + f).st_mode) for f in "fg"} == {0o600}
    os.unlink(at + "/f")
    w.link("@a/own/f", "~/f")
    prepared.makes(Launch({at + "/f": b"three"}), maker(w), "pr", {})
    assert not os.path.islink(at + "/f") and (w.home / "f").read_text() == "the user's"


def test_a_file_that_cannot_be_written_refuses_in_one_line(w):
    os.makedirs(w.path("@a/own/f/x"))
    with pytest.raises(Refused) as e:
        prepared.makes(Launch({w.path("@a/own/f"): b"x"}), maker(w), "pr", {})
    assert (e.value.status, e.value.messages) == (1, ("profile 'pr': %s could not be written: Is a directory. Refusing to launch" % w.path("@a/own/f"),)) and os.listdir(w.path("@a/own")) == ["f"]
    w.link("@a/away", "~/o")
    with pytest.raises(Refused) as e:
        prepared.makes(Launch({w.path("@a/away/f"): b"x"}), maker(w), "pr", {})
    assert e.value.messages == ("profile 'pr': %s could not be written: %s is a symbolic link. Refusing to launch" % (w.path("@a/away/f"), w.path("@a/away")),) and (w.home / "o/f").read_text() == "the user's"


def test_what_runs_makes_its_file_once_and_refuses_with_what_it_said(w):
    at = w.path("@a/own")
    one = Runs(("/bin/sh", "-c", 'cat; echo x >>"$1"', "_", at + "/key"), lambda why: "no key: " + why, at + "/key")
    each = Runs(("/bin/sh", "-c", 'echo y >>"$1"', "_", at + "/each"), str)
    for _ in range(2):
        prepared.makes(Launch({at + "/f": b""}, (one, each)), maker(w), "pr", {})
    assert (open(at + "/key").read(), open(at + "/each").read()) == ("x\n", "y\ny\n")
    for argv, why in (("/bin/sh", "-c", "echo; echo out; echo err >&2; exit 3"), "out\nerr"), (("/none/here",), "No such file or directory"), (("/bin/sh", "-c", "kill -9 $$"), ""):
        with pytest.raises(Refused) as e:
            prepared.makes(Launch({}, (Runs(argv, lambda why: "<%s>" % why), each)), maker(w), "pr", {})
        assert (e.value.status, e.value.messages) == (1, ("<%s>" % why,))
    assert open(at + "/each").read() == "y\ny\n"  # the first that fails is the last


ADDS = """from agent_sandbox.core.questions import Launch, Refused, Runs
def launch(asked):
    print(repr(asked[:8]))
    at = asked.directory + "/own"
    %s
    return Launch({at + "/f": b"x"}, (Runs(("/bin/sh", "-c", %r, "_", at), lambda why: "it failed: " + why),), {at: at, at + "/f": "/etc/group"}, {"V": "v"}, ("a note",))
"""


def test_a_launch_has_what_its_profile_adds_and_is_asked_with_what_is_its_own(w, capfd):
    w.on_disk(code=ADDS % ("", 'echo made >"$1/g"'))
    status, _, args = w.ask(section=(("k", "v"),), reached={"agent_ports": w.reach().agent_ports._replace(each=("1", "a:2"))})
    at, out = w.path("@a/own"), capfd.readouterr()
    assert status == 0 and bound(args, at) == ("--ro-bind-own", at) and bound(args, "/etc/group") == ("--ro-bind-own", at + "/f") and w.variables["V"] == "v" and (open(at + "/f").read(), open(at + "/g").read()) == ("x", "made\n")
    assert out.out == repr(("a", str(w.project), str(w.home), w.store.path, "none", ("1", "a:2"), (("k", "v"),), tuple(map(str, pwd.getpwuid(os.getuid()))))) + "\n" and "agent-sandbox: a note\n" in out.err


def test_what_it_refuses_leaves_nothing_and_what_it_makes_is_behind_the_gate(w, capfd):
    w.on_disk(code=ADDS % ("raise Refused(1, 'not so')", ""))
    was = w.tree_modes()
    assert w.ask()[0] == 1 and said(capfd)[-1] == "not so" and w.tree_modes() == was
    w.on_disk(code=ADDS % ("", "true"))
    w.link("./l", str(w.top / "ext/d"))  # a link that nobody has approved
    was = w.tree_modes()
    assert w.ask("./l/ = read-only")[0] == 1 and "l" in said(capfd)[-1] and w.tree_modes() == was
    w.on_disk(code=ADDS % ("", "echo no; exit 1"))
    assert w.ask()[0] == 1 and said(capfd)[-1] == "it failed: no" and not os.path.exists(w.path("@a/record.tsv"))


def test_a_place_outside_that_names_a_project_without_a_name_refuses(w, capfd):
    w.on_disk("[channel:odd]\n~/.odd = outside:~/{slug}/x\n", "def slug(directory):\n    return ''\n")
    assert w.ask()[0] == 1 and said(capfd)[-1] == "'%s/{slug}/x': profile 'pr' gave no usable slug for %s" % (w.home, w.project)


def test_check_asks_the_same_and_makes_nothing(w, capfd):
    w.on_disk(code=ADDS % ("", "true"))
    w.ask()
    (w.home / ".local").rename(w.home / "was")
    was = w.tree_modes()
    x = w.looked()
    assert x.refuses == [] and x.variables["V"] == "v" and [(m.at, m.source) for m in x.plan.mounts if m.source.startswith(w.path("@a/own"))] == [(w.path("@a/own"), w.path("@a/own")), ("/etc/group", w.path("@a/own/f"))] and w.tree_modes() == was
    w.on_disk(code=ADDS % ("raise Refused(1, 'not so')", ""))
    assert [e.messages for _, e in w.looked().refuses] == [("not so",)]


def test_a_program_is_one_of_path_or_of_the_directories_that_are_named(w, capfd, monkeypatch):
    one, two = w.top / "one", w.top / "two"
    for d, name in (one, "a"), (two, "a"), (two, "b"):
        d.mkdir(exist_ok=True)
        (d / name).write_text("")
        (d / name).chmod(0o755)
    (one / "b").write_text("")  # which is no program
    (two / "c").mkdir()
    w.link(str(one / "l"), str(two / "a"))
    w.on_disk(code="def launch(asked):\n    print([asked.program(n, d, p) for n, d, p in %r])\n" % [
        ("a", (str(two),), True), ("a", (str(two),), False), ("b", (str(two),), True), ("c", (str(two),), True), ("l", (), True), ("a", (), False), ("b", (), True), ("b", ("none", str(one), str(two)), True)])
    monkeypatch.chdir(two)
    for path in "%s:/usr/bin:/bin" % one, ".:%s:/usr/bin:/bin" % one:
        w.ask(environ={"PATH": path})
        a, b = str(one / "a"), str(two / "b")
        assert capfd.readouterr().out == "%r\n" % [a, str(two / "a"), b, "", str(two / "a"), "", "", b]
    for first, then in (one, two), (two, one):  # the first of PATH
        w.ask(environ={"PATH": "%s:%s:/usr/bin:/bin" % (first, then)})
        assert capfd.readouterr().out.startswith("['%s/a', " % first)


def test_a_profile_reads_a_file_of_the_users_as_it_is_judged(w, capfd):
    w.on_disk(code="from agent_sandbox.core.questions import Linked\ndef launch(asked):\n    print(asked.content(asked.home + '/o/f'))\n    try: asked.content(asked.project + '/l')\n    except Linked as e: print(e.link, e.to)\n")
    w.link("./l", "~/o/f")
    assert w.ask()[0] == 0 and capfd.readouterr().out == "%r\n%s %s\n" % ((w.home / "o/f").read_bytes(), w.path("./l"), w.path("~/o/f"))


# ---- the role's own config file, where the account is another ----

CHANGES = """from agent_sandbox.core.questions import Change
def other_account():
    def to(text):
        if text == b"bad":
            raise ValueError("so")
        return None if text == b"stays" else b"[" + text + b"]" if text != b"long" else b"s"
    return Change("conf.json", to, lambda at, why: "not changed: %s: %s" % (at, why))
"""


@pytest.fixture
def conf(w):
    """What the role a has at the channel `conf` after a launch in MODE on ACCOUNT, which last ran on WAS, None for no record; and its store, as it was with TEXT."""
    w.on_disk(code=CHANGES)
    os.makedirs(w.account.directory)

    def one(mode="own", account=None, was=None, text="t", more=(), **has):
        store = w.store.slot("conf", "copy" if mode.startswith("copy") else mode.split(" ")[0], w.path("~/.pr/conf.json"), "run-scoped" if "run-scoped" in mode else "")
        os.makedirs(os.path.dirname(store), exist_ok=True)
        with open(store, "w") as fh:
            fh.write(text)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(w.store.path + "/account")
        if was is not None:
            with open(w.store.path + "/account", "w") as fh:
                fh.write("pr\t%s\n" % was)
        assert w.ask("conf = " + mode, *more, account=account, **has)[0] == 0
        with open(store) as fh:
            return fh.read(), store
    return one


def test_a_switch_of_the_account_changes_the_file_once_it_is_there(w, conf):
    """The base counts as an account; no record is the base's. The record is the launch's to write, later."""
    for account, was, switches in (None, None, False), (None, "", False), (None, "w", True), (w.account, None, True), (w.account, "", True), (w.account, "w", False), (w.account, "other", True):
        assert conf(account=account, was=was)[0] == ("[t]" if switches else "t"), (account, was)
    assert conf(account=w.account, environ={"AGENT_SANDBOX_SERVE_TURN": "1"})[0] == "t"  # a turn of --serve leaves the record, and is none


def test_it_is_changed_in_each_store_of_the_roles_own_and_never_the_users_file(w, conf, capfd):
    for mode in "own", "seed-only", "own run-scoped":
        assert conf(mode, w.account)[0] == "[t]", mode
    for mode in "copy", "copy-on-write":
        (w.home / ".conf.json").write_text("t")
        text, store = conf(mode, w.account)
        assert text == "[t]", mode
    for mode in "seed-only", "copy":  # one that this launch is the first to make
        shutil.rmtree(w.store.path)
        os.makedirs(w.store.path)
        assert w.ask("conf = " + mode, account=w.account)[0] == 0
        with open(w.store.slot("conf", mode, w.path("~/.pr/conf.json"))) as fh:
            assert fh.read() == "[t]" and (w.home / ".conf.json").read_text() == "t"
    for mode in "read-write", "read-only":
        (w.home / ".conf.json").write_text("t")
        conf(mode, w.account)
        assert (w.home / ".conf.json").read_text() == "t" and "not changed" not in capfd.readouterr().err
    note = w.store.slot("docs", "own", w.path("~/.pr/NOTE.md"))  # a file of another channel's, in a store of the role's too
    os.makedirs(os.path.dirname(note), exist_ok=True)
    with open(note, "w") as fh:
        fh.write("t")
    assert conf("own", w.account, more=("docs = own",))[0] == "[t]"
    with open(note) as fh:
        assert fh.read() == "t"


def test_it_is_written_in_place_and_shorter_where_it_is(w, conf):
    seen = []
    real = prepared.changed

    def spy(store, c):
        seen.append(os.stat(store).st_ino)
        real(store, c)
        seen.append(os.stat(store).st_ino)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(prepared, "changed", spy)
        assert conf(account=w.account, text="long")[0] == "s"
    assert seen[0] == seen[1] and len(seen) == 2


def test_one_that_cannot_be_changed_is_said_and_the_launch_goes_on(w, conf, capfd):
    text, store = conf(account=w.account, text="bad")
    assert text == "bad" and "not changed: %s: so" % store in said(capfd)
    assert conf(account=w.account, text="stays")[0] == "stays" and not [x for x in said(capfd) if "not changed" in x]


def test_what_is_said_of_a_change_is_said_once_it_is_there(w, capfd):
    store = w.path("@a/c")
    os.makedirs(os.path.dirname(store))
    with open(store, "w") as fh:
        fh.write("long text")
    prepared.changed(store, Change("c", lambda text: b"new", done="it is done"))
    assert said(capfd) == ["it is done"] and open(store).read() == "new"
    w.link("@a/l", store)
    prepared.changed(w.path("@a/l"), Change("c", lambda text: b"no", done="it is done"))
    assert said(capfd) == ["it is a symbolic link"] and open(store).read() == "new"


def test_a_change_is_by_one_opening_through_no_link_and_ends_nothing(w, capfd):
    store, change = w.path("@a/c"), Change("c", lambda text: b"new", lambda at, why: "%s: %s" % (at, why))
    prepared.changed(store, change)  # nothing is there, and nothing is made
    assert not os.path.exists(store) and said(capfd) == []
    w.link("@a/c", "~/f")
    prepared.changed(store, change)
    assert said(capfd) == [store + ": it is a symbolic link"] and (w.home / "f").read_text() == "the user's"
    os.unlink(store)
    os.mkdir(store)
    prepared.changed(store, change)
    assert said(capfd) == [store + ": Is a directory"]
    os.rmdir(store)
    with open(store, "w") as fh:
        fh.write("x")
    prepared.changed(store, change._replace(to=lambda text: None, done="it is"))
    assert said(capfd) == [] and open(store).read() == "x"
    prepared.changed(store, change._replace(to=lambda text: 1 / 0))
    assert said(capfd) == [store + ": division by zero"] and open(store).read() == "x"

    def exits(text):
        raise SystemExit(0)
    prepared.changed(store, change._replace(to=exits))
    assert said(capfd) == [store + ": 0"] and open(store).read() == "x"

    def fails(at, why):
        raise Refused(1, "no sentence", "of two")
    prepared.changed(store, change._replace(to=exits, lacks=fails))
    w.link("@a/l", store)
    prepared.changed(w.path("@a/l"), change._replace(lacks=fails))
    assert said(capfd) == ["no sentence", "of two"] * 2 and open(store).read() == "x"
