"""`asb --install` (agent_sandbox/install, #504, Stage 3c): which version, from where, what is checked
before it is used, that a version is whole or not there however it ends, and what is said. curl, the resolver and
the file system are the real ones. The engine's part, the line and the refusal inside a sandbox: tests/unit/install.bats."""

import errno
import os
import signal
import time

import pytest

from install_harness import BINARY, PLATFORM, Host, tarball

from agent_sandbox import core, install
from agent_sandbox.core import terminal

SHOWN = "~/.local/state/agent-sandbox/fake/install"
CURRENT = "and is now fake's current version"
WHOLE = {"1.1.0": "/", "1.1.0/fakeagent": "755", "current": "-> 1.1.0"}


@pytest.fixture
def h(tmp_path, capfd):
    return Host(tmp_path, capfd)


# --- which version, and what it is made from ---

def test_the_pin_is_fetched_checked_put_in_place_and_made_current(h):
    h.release("1.1.0")
    assert h.install("fake") == (0, "downloading fake 1.1.0 for %s, 0 MB, from file://T/source/1.1.0/asset\n"
                                 "fake 1.1.0 is installed at %s/1.1.0/fakeagent, %s\n" % (PLATFORM, SHOWN, CURRENT))
    assert h.tree() == WHOLE
    assert (h.root / "1.1.0/fakeagent").read_bytes() == BINARY
    # the resolver's words: the version, the platform, the source that stands for the vendor's
    assert (h.source / "called").read_text().splitlines() == ["1.1.0", PLATFORM, str(h.source)]


def test_another_version_beside_it_and_back_with_nothing_fetched(h):
    h.release("1.1.0")
    h.release("1.0.0", b"#!/bin/sh\necho old\n", size=False)
    assert h.install("fake")[0] == 0
    status, said = h.install("fake@1.0.0")
    assert (status, said.splitlines()[0]) == (0, "downloading fake 1.0.0 for %s (size not stated) from file://T/source/1.0.0/asset" % PLATFORM)
    assert h.tree()["current"] == "-> 1.0.0" and "1.1.0/fakeagent" in h.tree()
    for f in h.source.glob("*"):  # the source is gone: neither the resolver nor curl is asked
        f.rename(h.tmp / ("gone-" + f.name))
    (h.profiles / "fake/resolve.sh").write_text("exit 1\n")
    assert h.install("fake@1.1.0") == (0, "fake 1.1.0 is installed already at %s/1.1.0/fakeagent (no download), %s\n" % (SHOWN, CURRENT))
    assert h.tree()["current"] == "-> 1.1.0"


def test_a_version_that_the_table_lacks_is_said_to_be_untested_first_and_last(h):
    h.release("9.9.9")
    status, said = h.install("fake@9.9.9")
    first, _, last = said.splitlines()
    assert status == 0 and first == "fake 9.9.9 is not in profile 'fake''s versions table: it has not been tested with asb"
    assert last == "fake 9.9.9 is installed at %s/9.9.9/fakeagent, %s (untested with asb)" % (SHOWN, CURRENT)


@pytest.mark.parametrize("agent, place", [("install = file\n", "fake"), ("command = {profile}/x/agent\ninstall = file\n", "agent")])
def test_a_file_is_named_after_the_profiles_command(h, agent, place):
    h.profile("fake", agent)
    h.release("1.1.0")
    assert h.install("fake")[0] == 0
    assert h.tree() == {"1.1.0": "/", "1.1.0/" + place: "755", "current": "-> 1.1.0"}


def test_what_is_wrong_with_the_table_is_said_here(h):
    h.release("1.1.0")
    h.profile("fake", "install = file\n", "1.0.0\n1.1.0 pinned\n1.2 latest\n1.0.0\n")
    said = h.install("fake")[1].splitlines()
    assert said[:2] == ["| profile 'fake': T/profiles/fake/versions:3: '1.2 latest' is not VERSION or VERSION pinned, with VERSION exact (1.2.3); ignoring",
                        "| profile 'fake': T/profiles/fake/versions:4: 1.0.0 is listed again; ignoring"]


def test_the_resolver_has_asbs_own_gpg_before_the_hosts(h):
    h.release("1.1.0")
    h.tools = str(h.tmp / "tools")
    os.makedirs(h.tools + "/engine-bin")
    h.program(h.bin / "gpg", "#!/bin/sh\n")
    h.program(h.tmp / "tools/engine-bin/gpg", "#!/bin/sh\n")
    assert h.install("fake")[0] == 0
    assert (h.source / "gpg").read_text() == h.tools + "/engine-bin/gpg\n"


def test_a_resolver_with_no_interpreter_line_runs_too(h):
    h.release("1.1.0")
    h.program(h.profiles / "fake/resolve.sh", (h.profiles / "fake/resolve.sh").read_text().split("\n", 1)[1])
    assert h.install("fake")[0] == 0


@pytest.mark.parametrize("ldd, libc", [("echo 'musl libc (x86_64)' >&2; exit 1", "musl"), ("echo libc.so.6", "gnu"), (None, "gnu")])
def test_the_c_library_is_what_ldd_names(h, ldd, libc):
    h.release("1.1.0")
    if ldd is None:  # none on PATH
        h.environ["PATH"] = str(h.bin)
        for tool in ("bash", "cat", "curl", "env"):
            (h.bin / tool).symlink_to("/usr/bin/" + tool)
    else:
        h.program(h.bin / "ldd", "#!/bin/sh\n%s\n" % ldd)
    assert h.install("fake")[0] == 0
    assert (h.source / "called").read_text().splitlines()[1] == "%s-%s" % (os.uname().machine, libc)


# --- --from, --sha256 ---

def test_a_file_is_taken_in_place_of_the_download_and_checked_against_the_resolvers_sum(h):
    (h.release("1.1.0") / "asset").rename(h.tmp / "mine")
    assert h.install("fake", h.tmp / "mine") == (0, "fake 1.1.0 for %s from T/mine, checked against the SHA-256 its resolver gives\n"
                                                 "fake 1.1.0 is installed at %s/1.1.0/fakeagent, %s\n" % (PLATFORM, SHOWN, CURRENT))
    assert (h.tmp / "mine").read_bytes() == BINARY
    h.release("1.0.0", b"another", size=False)
    status, said = h.install("fake@1.0.0", h.tmp / "mine")
    assert status == 1 and said.endswith("not the %s its resolver gives; nothing installed\n" % (h.source / "1.0.0/sum").read_text().strip())
    assert h.tree() == WHOLE
    assert h.install("fake", h.tmp / "mine") == (0, "fake 1.1.0 is installed already at %s/1.1.0/fakeagent (T/mine not used), %s\n" % (SHOWN, CURRENT))


def test_with_a_sum_too_no_resolver_runs(h):
    good = (h.release("1.1.0") / "sum").read_text().strip()
    (h.source / "1.1.0/asset").rename(h.tmp / "mine")
    h.program(h.profiles / "fake/resolve.sh", "#!/bin/sh\ntouch %s/ran\nexit 1\n" % h.tmp)
    bad = good[1:] + good[0]
    assert h.install("fake", h.tmp / "mine", bad) == (1, "fake 1.1.0 from T/mine, checked against the SHA-256 given (--sha256)\n"
                                                      "the SHA-256 of T/mine is %s, not the %s given (--sha256); nothing installed\n" % (good, bad))
    assert h.tree() == {}
    status, said = h.install("fake", h.tmp / "mine", good)
    assert status == 0 and h.tree() == WHOLE and not (h.tmp / "ran").exists()
    assert h.install("fake@2.0.0", h.tmp / "mine", good)[1].endswith("(untested with asb)\n")


# --- refused, 2, with nothing made ---

def nothing(h):
    pass


def two_pins(h):
    h.profile("fake", "install = file\n", "1.0.0 pinned\n1.1.0 pinned\n")


REFUSED = [
    (nothing, ["fake@"], "'fake@' names no version after the @: asb --install AGENT[@VERSION]"),
    (nothing, ["fake@>=1.0"], "'>=1.0' is not an exact version (1.2.3): asb --install fake@VERSION"),
    (nothing, ["fake@1.0.0 1.1.0"], "'1.0.0 1.1.0' is not an exact version (1.2.3): asb --install fake@VERSION"),
    (nothing, ["fake@v1.0"], "'v1.0' is not an exact version (1.2.3): asb --install fake@VERSION"),
    (nothing, ["fake@1.0\n"], "'1.0\n' is not an exact version (1.2.3): asb --install fake@VERSION"),
    (nothing, ["fake@../x"], "'../x' is not an exact version (1.2.3): asb --install fake@VERSION"),
    (nothing, ["nosuch"], "'nosuch' names no profile. Profiles available in T/profiles: fake"),
    (lambda h: h.profile("agent", "install = file\n", "1.0 pinned\n"), ["agent"], "'agent' names no profile. Profiles available in T/profiles: fake"),
    (lambda h: (h.profiles / "fake/profile.sh").unlink(), ["fake"], "'fake' names no profile. Profiles available in T/profiles: (none)"),
    (lambda h: h.profile("fake", "command = x\n"), ["fake"], "profile 'fake' has no install recipe ([agent] install in T/profiles/fake/agent-sandbox), so asb does not install its agent"),
    (lambda h: h.profile("fake", "install = file\nby-name-only = no\n"), ["fake"], "profile 'fake': T/profiles/fake/agent-sandbox: [agent] by-name-only = 'no' is not yes"),
    (lambda h: (h.profiles / "fake/resolve.sh").chmod(0o644), ["fake"], "profile 'fake' has no resolver, an executable T/profiles/fake/resolve.sh"),
    (lambda h: (h.profiles / "fake/versions").unlink(), ["fake"], "profile 'fake' lists no versions in T/profiles/fake/versions"),
    (two_pins, ["fake"], "| profile 'fake': T/profiles/fake/versions: more than one version is pinned (1.0.0 1.1.0); none is the pin\n"
                         "profile 'fake' has no pinned version; name one of its versions: asb --install fake@VERSION (listed: 1.0.0 1.1.0)"),
    (nothing, ["fake", "/nowhere"], "--from /nowhere is not a readable file"),
    (nothing, ["fake", "/tmp"], "--from /tmp is not a readable file"),
    *((nothing, ["fake", "/dev/null", s], "--sha256 '%s' is not a SHA-256: 64 lowercase hexadecimal digits" % s) for s in ("", "a" * 63, "a" * 65, "A" * 64, "a" * 64 + "\n")),
]


@pytest.mark.parametrize("made, words, why", REFUSED, ids=[repr(x[2])[1:40] for x in REFUSED])
def test_refused_and_nothing_is_made(h, made, words, why):
    h.release("1.1.0")
    made(h)
    assert h.install(*words) == (2, (why if "more than one" in why else why.replace("\n", "^J")) + "\n")
    assert not h.state.exists() and not (h.source / "called").exists()


def test_a_file_that_cannot_be_read_is_refused(h):
    if os.geteuid() == 0:
        pytest.skip("root reads every file")
    (h.tmp / "mine").write_bytes(BINARY)
    (h.tmp / "mine").chmod(0)
    assert h.install("fake", h.tmp / "mine") == (2, "--from T/mine is not a readable file\n")


@pytest.mark.parametrize("level", ["fake", "fake/install", "fake/install/1.1.0"])
@pytest.mark.parametrize("what, why", [("link", "is a symlink"), ("dangling", "is a symlink"), ("file", "is not a directory")])
def test_nothing_is_made_through_a_level_that_is_not_its_own(h, level, what, why):
    h.release("1.1.0")
    at, elsewhere = h.state / level, h.tmp / "elsewhere"
    at.parent.mkdir(parents=True)
    if what == "file":
        at.write_text("")
    else:
        at.symlink_to(elsewhere)
        if what == "link":
            elsewhere.mkdir()
    assert h.install("fake") == (2, "T/home/.local/state/agent-sandbox/%s %s; refusing to install through it\n" % (level, why))
    assert not elsewhere.exists() or not list(elsewhere.iterdir())
    assert not (h.source / "called").exists()


def test_the_state_directory_itself_may_be_a_link(h):
    h.release("1.1.0")
    (h.tmp / "elsewhere").mkdir()
    h.state.parent.mkdir(parents=True)
    h.state.symlink_to(h.tmp / "elsewhere")
    assert h.install("fake")[0] == 0 and h.tree() == WHOLE


def test_a_current_that_is_no_link_is_refused_and_a_broken_one_is_mended(h):
    h.release("1.1.0")
    (h.root / "current").mkdir(parents=True)
    assert h.install("fake") == (2, "T/home/.local/state/agent-sandbox/fake/install/current is not a symlink; it names the version launches run. "
                                    "Remove it, then run this again\n")
    assert h.tree() == {"current": "/"}
    (h.root / "current").rmdir()
    (h.root / "current").symlink_to("../..")
    assert h.install("fake")[0] == 0 and h.tree() == WHOLE


@pytest.mark.parametrize("inside", [{}, {"fakeagent": 0o644}, {"fakeagent": "/bin/sh"}])
def test_a_version_without_its_binary_is_not_taken_for_one(h, inside):
    h.release("1.1.0")
    (h.root / "1.1.0").mkdir(parents=True)
    for name, what in inside.items():
        f = h.root / "1.1.0" / name
        if isinstance(what, str):
            f.symlink_to(what)  # one that leads out of the version
        else:
            f.write_text("")
            f.chmod(what)
    before = h.tree()
    assert h.install("fake") == (2, "T/home/.local/state/agent-sandbox/fake/install/1.1.0 is there and has no executable fakeagent; remove it, then run this again\n")
    assert h.tree() == before


# --- what is fetched is checked before it is used ---

@pytest.mark.parametrize("asset, size, why", [
    (BINARY + b"x", False, "the SHA-256 of ASSET is "),
    (BINARY[:5], True, "ASSET is 5 bytes, not the 17 its resolver states"),
    (BINARY + b"x", True, "the download of ASSET failed (curl exit 63)"),
    (None, True, "the download of ASSET failed (curl exit 37)"),
])
def test_a_download_that_is_not_the_resolvers_leaves_nothing_and_current_stays(h, asset, size, why):
    h.release("1.0.0")
    assert h.install("fake@1.0.0")[0] == 0
    before = h.tree()
    d = h.release("1.1.0", size=size)
    (d / "asset").unlink()
    if asset is not None:
        (d / "asset").write_bytes(asset)
    status, said = h.install("fake")
    last = said.splitlines()[-1]
    assert status == 1 and last.startswith(why.replace("ASSET", "file://T/source/1.1.0/asset")) and last.endswith("; nothing installed")
    assert h.tree() == before


def test_a_size_of_none_is_no_leave_to_fetch_without_a_bound(h):
    d = h.release("1.1.0")
    (d / "size").write_text("0")
    assert h.install("fake")[1].splitlines()[-1] == "the download of file://T/source/1.1.0/asset failed (curl exit 63); nothing installed"
    d = h.release("1.1.0", b"")
    assert h.install("fake")[0] == 0


def test_curl_is_held_to_https_and_files_and_to_the_size(h):
    h.program(h.bin / "curl", '#!/bin/sh\nprintf "%%s\\n" "$@" >%s/curl\nexec /usr/bin/curl "$@"\n' % h.tmp)
    for version, bound in (("1.1.0", "17"), ("1.0.0", str(4 << 30))):
        h.release(version, size=version == "1.1.0")
        assert h.install("fake@" + version)[0] == 0
        words = (h.tmp / "curl").read_text().splitlines()
        assert words[:7] == ["-fsSL", "--proto", "=https,file", "--proto-redir", "=https", "--max-filesize", bound]
        assert words[7] == "-o" and words[9:] == ["--", "file://%s/%s/asset" % (h.source, version)]


def test_no_curl_is_said(h):
    h.release("1.1.0")
    h.environ["PATH"] = str(h.bin)
    for tool in ("bash", "cat", "env"):
        (h.bin / tool).symlink_to("/usr/bin/" + tool)
    assert h.install("fake")[1].splitlines()[-1] == "there is no curl on PATH to download file://T/source/1.1.0/asset with; nothing installed"


def test_a_resolver_that_fails(h):
    assert h.install("fake") == (1, "fake resolve.sh: no release 1.1.0\nprofile 'fake''s resolver could not say which file is fake 1.1.0 for %s (exit 7); nothing installed\n" % PLATFORM)
    h.program(h.profiles / "fake/resolve.sh", "#!/bin/sh\nkill -TERM $$\n")
    assert h.install("fake")[1].endswith("(exit 143); nothing installed\n")


SUM = "a" * 64


@pytest.mark.parametrize("printed", [
    "", "URL", "URL %s 1" % SUM, "http://x/a\t%s\t1" % SUM, "file:/x\t%s\t1" % SUM, "URL\tnotasum\t1", "URL\t%s\t12ab" % SUM, "URL\t%s\t-1" % SUM, "URL\t%s\t１" % SUM,
    "\tURL\t%s\t1" % SUM, "URL\t%s\t1\t" % SUM, "URL\t%s\t\t" % SUM, "URL\t%s\t1\r" % SUM, "URL\t%s\t1\nmore" % SUM, "\nURL\t%s\t1" % SUM, "URL\t%s\t%s" % (SUM, "9" * 19)])
def test_an_answer_of_another_shape_is_none(h, printed):
    printed = printed.replace("URL", "https://x/a")
    (h.release("1.1.0") / "printed").write_text(printed + "\n")
    assert h.install("fake") == (1, "profile 'fake''s resolver printed '%s', not URL<TAB>SHA256<TAB>SIZE; nothing installed\n" % printed.translate({9: "^I", 10: "^J", 13: "^M"}))
    assert h.tree() == {}


@pytest.mark.parametrize("end", ["\t17", "\t017", "\t", "", "\t17\n\n\n"])
def test_the_size_may_be_left_out_and_newlines_end_the_answer(h, end):
    d = h.release("1.1.0")
    (d / "printed").write_text("file://%s/asset\t%s%s" % (d, (d / "sum").read_text().strip(), end))
    assert h.install("fake")[0] == 0 and h.tree() == WHOLE


# --- whole, or not there ---

def test_a_directory_that_takes_no_file(h):
    if os.geteuid() == 0:
        pytest.skip("root writes everywhere")
    h.release("1.1.0")
    h.root.mkdir(parents=True)
    h.root.chmod(0o555)
    status, said = h.install("fake")
    h.root.chmod(0o755)
    assert status == 1 and said.splitlines()[-1].startswith("T/home/.local/state/agent-sandbox/fake/install/.1.1.0.")
    assert said.endswith(": Permission denied; nothing installed\n") and h.tree() == {}


def test_a_place_that_was_taken_meanwhile(h):
    d = h.release("1.1.0")
    h.program(h.bin / "curl", '#!/bin/sh\nmkdir -p %s/1.1.0/x\nexec /usr/bin/curl "$@"\n' % h.root)
    status, said = h.install("fake")
    assert status == 1 and said.splitlines()[-1] == "could not rename the version into place at T/home/.local/state/agent-sandbox/fake/install/1.1.0: Directory not empty; nothing installed"
    assert h.tree() == {"1.1.0": "/", "1.1.0/x": "/"} and d.exists()


def test_a_current_that_cannot_be_moved_is_not_said_to_be(h):
    h.release("1.1.0")
    h.program(h.bin / "curl", '#!/bin/sh\nmkdir -p %s/current\nexec /usr/bin/curl "$@"\n' % h.root)  # put there after the check
    assert h.install("fake") == (1, "downloading fake 1.1.0 for %s, 0 MB, from file://T/source/1.1.0/asset\nfake 1.1.0 is installed at %s/1.1.0/fakeagent, "
                                 "but T/home/.local/state/agent-sandbox/fake/install/current could not be pointed at it: Is a directory\n" % (PLATFORM, SHOWN))
    assert h.tree() == {"1.1.0": "/", "1.1.0/fakeagent": "755", "current": "/"}


def test_where_nothing_can_be_run_it_is_not_said_to_be_installed(h, monkeypatch):
    h.release("1.1.0")
    monkeypatch.setattr(install, "runs", lambda directory, where: False)  # a stub: a file system mounted noexec
    status, said = h.install("fake")
    assert status == 1 and said.splitlines()[-1] == "fakeagent cannot be run where it is unpacked, in T/home/.local/state/agent-sandbox/fake/install; nothing installed"
    assert h.tree() == {}


def test_what_an_earlier_run_left_is_not_in_the_way(h):
    h.release("1.1.0")
    for name in ("current.new", ".current.x", ".1.1.0.x"):
        (h.root / name).mkdir(parents=True)
    assert h.install("fake")[0] == 0
    assert (h.root / "current").is_symlink() and os.readlink(h.root / "current") == "1.1.0"


def full(*a, **k):  # a stub: the real full disk is tests/integration/install.bats's
    raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))


@pytest.mark.parametrize("where", ["copyfile", "mkdir", "rename", "symlink"])
def test_a_disk_that_is_full_at_each_step(h, monkeypatch, where):
    (h.release("1.1.0") / "asset").rename(h.tmp / "mine")
    monkeypatch.setattr({"copyfile": install.shutil}.get(where, install.os), where, full)
    status, said = h.install("fake", h.tmp / "mine")
    monkeypatch.undo()
    assert status == 1 and "No space left on device" in said and "current version" not in said
    assert h.tree() == ({k: v for k, v in WHOLE.items() if k != "current"} if where == "symlink" else {})


@pytest.mark.parametrize("link", ["l pkg/x nowhere", "l pkg/x agent", "l pkg/x lib", "h pkg/x pkg/agent"])
def test_a_link_that_the_disk_does_not_take_is_no_version_without_it(h, monkeypatch, link):
    h.profile("fake", "install = tar pkg/agent\n")
    h.release("1.1.0", tarball("f pkg/agent", "d pkg/lib", link))
    monkeypatch.setattr(install.os, "link" if link[0] == "h" else "symlink", full)
    status, said = h.install("fake")
    monkeypatch.undo()
    assert status == 1 and said.endswith(": No space left on device; nothing installed\n") and h.tree() == {}


def test_a_link_that_no_file_system_takes(h):
    h.profile("fake", "install = tar pkg/agent\n")
    h.release("1.1.0", tarball("f pkg/agent", "l pkg/x " + "y" * 5000))
    status, said = h.install("fake")
    assert status == 1 and said.endswith("/tree/pkg/x: File name too long; nothing installed\n") and h.tree() == {}


def test_a_name_of_the_tarballs_is_shown_and_does_not_act(h):
    h.profile("fake", "install = tar pkg/agent\n")
    h.release("1.1.0", tarball("f pkg/agent", "f ../\x1b[2J\nfine"))
    assert h.install("fake")[1].splitlines()[-1] == "the tarball has a member '../^[[2J^Jfine', which is absolute or has a '..' part; nothing installed"


# a run stopped at a step: STEP writes its mark, and waits
STOP = """
    import time
    def stop(*a, **k):
        open({mark!r}, "w").close()
        time.sleep(60)  # wait-ok: ended by the test's signal
"""
STEPS = {
    "resolver": "",
    "download": "",
    "unpacking": "install.tarball.shutil.copyfileobj = stop",
    "rename": "real = os.rename\nos.rename = lambda a, b: stop() if b.endswith('/1.1.0') else real(a, b)",
    "current": "os.replace = stop",
}


def stopped(h, step):
    """An install of a tarball that has come to STEP."""
    mark = h.tmp / ("mark-" + step)
    h.profile("fake", "install = tar pkg/agent\n")
    h.release("1.1.0", tarball("f pkg/agent", "f pkg/more"))
    # (no child of the shell's after the mark: it can pass over a Ctrl-C that comes as it starts one)
    wait = "#!/bin/sh\n: >%s\nexec sleep 60\n" % mark  # wait-ok: ended by the test's signal
    if step == "resolver":
        h.program(h.profiles / "fake/resolve.sh", wait)
    if step == "download":
        h.program(h.bin / "curl", "#!/bin/sh\necho half >\"$9\"\n" + wait[10:])
    p = h.process("fake", before=STOP.format(mark=str(mark)) + "    " + STEPS[step].replace("\n", "\n    "))
    until = time.monotonic() + 20
    while not mark.exists():
        assert p.poll() is None and time.monotonic() < until, p.communicate()[0]
        time.sleep(0.01)  # wait-ok: an event wait on the mark
    return p


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
@pytest.mark.parametrize("step", STEPS)
def test_a_signal_ends_it_by_the_signal_with_nothing_left_and_nothing_said(h, step, sig):
    h.release("1.0.0")
    h.root.mkdir(parents=True)
    p = stopped(h, step)
    os.killpg(p.pid, sig)
    said = p.communicate(timeout=20)[0]
    assert p.returncode == -sig
    assert said.count("\n") == (0 if step == "resolver" else 1), said
    whole = {"1.1.0": "/", "1.1.0/pkg": "/", "1.1.0/pkg/agent": "755", "1.1.0/pkg/more": "755"}
    assert h.tree() == (whole if step == "current" else {})


@pytest.mark.parametrize("step", ["download", "unpacking", "rename", "current"])
def test_a_kill_leaves_no_version_and_the_next_install_succeeds(h, step):
    h.release("1.0.0")
    assert h.install("fake@1.0.0")[0] == 0
    p = stopped(h, step)
    os.killpg(p.pid, signal.SIGKILL)
    p.communicate(timeout=20)
    assert os.readlink(h.root / "current") == "1.0.0"
    left = {x.name for x in h.root.iterdir()} - {"current", "1.0.0"}
    assert left and all(x.startswith(".") for x in left - ({"1.1.0"} if step == "current" else set()))
    (h.bin / "curl").unlink(missing_ok=True)
    assert h.install("fake")[0] == 0
    assert os.readlink(h.root / "current") == "1.1.0" and h.tree()["1.1.0/pkg/agent"] == "755"


def test_a_second_ctrl_c_does_not_stop_the_tidying_up(h):
    h.release("1.1.0")
    before = """
        import shutil, signal
        real = shutil.rmtree
        shutil.rmtree = lambda *a, **k: (signal.raise_signal(signal.SIGINT), real(*a, **k))
        install.tarball.os.rename = lambda *a: signal.raise_signal(signal.SIGINT)
    """
    p = h.process("fake", before=before)
    p.communicate(timeout=20)
    assert p.returncode == -signal.SIGINT and h.tree() == {}


def test_a_signal_that_was_ignored_stays_so(h):
    h.release("1.1.0")
    before = "import signal\nsignal.signal(signal.SIGHUP, signal.SIG_IGN)\nreal = os.rename\nos.rename = lambda a, b: (signal.raise_signal(signal.SIGHUP), real(a, b))"
    p = h.process("fake", before=before)
    assert "current version" in p.communicate(timeout=20)[0] and p.returncode == 0


# --- a launch's offer: asked first ---

ASKED = "| fake is not installed for agent-sandbox; looking up fake 1.1.0, its pinned version...\n"


@pytest.mark.parametrize("answer, yes", [(b"y", 1), (b"Y\n", 1), (b"yes\n", 1), (b"YES\n", 1), (b" y\t\n", 1), (b"n\n", 0), (b"\n", 0), (b"", 0), (b"Yes\n", 0), (b"y x\n", 0)])
def test_the_offer_says_size_and_site_and_takes_a_yes_alone(h, monkeypatch, answer, yes):
    h.release("1.1.0")
    monkeypatch.setattr(terminal, "read_line", lambda: answer.split(b"\n")[0])
    status, said = h.offer()
    question = ASKED + "| install fake 1.1.0 (0 MB from file://T/source/1.1.0/asset)? [y/N] "
    done = "agent-sandbox: fake 1.1.0 is installed at %s/1.1.0/fakeagent, %s\n" % (SHOWN, CURRENT)
    assert (status, said) == ((0, question + done) if yes else (2, question))
    assert h.tree() == (WHOLE if yes else {}) and h.state.exists() == bool(yes)


def test_the_offer_names_the_site_alone_and_a_size_that_is_not_stated(h, monkeypatch):
    questions = []
    monkeypatch.setattr(install, "confirmed", lambda q: questions.append(q))
    for size in ("", "1499999", "1500000"):
        (h.release("1.1.0") / "printed").write_text("https://dl.example.org/a/b\t%s\t%s\n" % (SUM, size))
        assert h.offer()[0] == 2
    assert questions == ["install fake 1.1.0 (%s from dl.example.org)?" % x for x in ("size not stated,", "1 MB", "2 MB")]


def test_a_version_that_is_there_is_offered_as_it_is(h, monkeypatch):
    h.release("1.1.0")
    assert h.install("fake")[0] == 0
    (h.root / "current").unlink()
    (h.source / "called").unlink()
    questions = []
    monkeypatch.setattr(install, "confirmed", lambda q: questions.append(q) or len(questions) > 1)
    assert h.offer() == (2, "")
    assert h.offer() == (0, "| fake 1.1.0 is installed already at %s/1.1.0/fakeagent (no download), %s\n" % (SHOWN, CURRENT))
    assert questions == ["make fake 1.1.0, installed already at %s/1.1.0 (no download), fake's current version?" % SHOWN] * 2
    assert not (h.source / "called").exists()


def test_the_offers_messages_are_the_launchs(h):
    h.profile("fake", "install = file\n", "1.0.0\n")
    assert h.offer() == (2, "| profile 'fake': T/profiles/fake/versions: no version is pinned\n"
                                               "| profile 'fake' has no pinned version; name one of its versions: asb --install fake@VERSION (listed: 1.0.0)\n")


def test_the_state_directory_is_where_the_user_has_it(h):
    h.release("1.1.0")
    h.environ["XDG_STATE_HOME"] = str(h.tmp / "xdg")
    assert h.install("fake")[1].endswith("is installed at T/xdg/agent-sandbox/fake/install/1.1.0/fakeagent, %s\n" % CURRENT)
    assert core.state_dir(h.environ) == str(h.tmp / "xdg/agent-sandbox")
