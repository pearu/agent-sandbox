"""A version that comes as a tarball (agent_sandbox/install/tarball.py, T105): every member judged before
one is written, then unpacked. The tarballs that are taken are the real tools'; those that are
not, no tool makes, so tarfile does."""

import io
import os
import shutil
import subprocess
import tarfile

import pytest

from install_harness import BINARY, Host, member, tarball

from agent_sandbox.install import tarball as tarball_reader
from agent_sandbox.install.tarball import FORMATS, Bad, unpack

AGENT = "f pkg/bin/agent"
AT = "pkg/bin/agent"


@pytest.fixture
def h(tmp_path, capfd):
    host = Host(tmp_path, capfd)
    host.profile("fake", "install = tar %s\n" % AT)
    return host


def taken(tmp_path, data, umask=0o022):
    """The tree that DATA unpacks to, by path; Bad for one that is not taken, when nothing is there."""
    (tmp_path / "download").write_bytes(data)
    tree = tmp_path / "tree"
    old = os.umask(umask)
    try:
        unpack(str(tmp_path / "download"), str(tree), AT)
    except Bad:
        assert not tree.exists() and sorted(x.name for x in tmp_path.iterdir()) == ["download"]
        raise
    finally:
        os.umask(old)
    return Host.tree(None, tree)


@pytest.mark.parametrize("specs, tree", [
    (["d pkg", "d pkg/bin", AGENT], {}),
    (["d ./", "f ./pkg/bin/agent", "f pkg//x"], {"pkg/x": "755"}),
    (["d pkg", "d pkg", AGENT], {}),
    ([AGENT, "f pkg/lib/h", "l pkg/bin/h ../lib/h", "l pkg/self .", "l pkg/none nowhere"],
     {"pkg/lib": "/", "pkg/lib/h": "755", "pkg/bin/h": "-> ../lib/h", "pkg/self": "-> .", "pkg/none": "-> nowhere"}),
    ([AGENT, "h pkg/hard pkg/bin/agent"], {"pkg/hard": "755"}),
    ([AGENT, "f pkg/a\nb", "f pkg/\udcff"], {"pkg/a\nb": "755", "pkg/\udcff": "755"}),
    ([AGENT, "h pkg/h1 pkg/bin/agent", "h pkg/h2 pkg/h1"], {"pkg/h1": "755", "pkg/h2": "755"}),
    # inside as the kernel follows it, outside as it is written; before the link that it goes through, too
    ([AGENT, "f top", "l pkg/x d/../../../top", "d pkg/deep/dir", "l pkg/d deep/dir"],
     {"top": "755", "pkg/x": "-> d/../../../top", "pkg/deep": "/", "pkg/deep/dir": "/", "pkg/d": "-> deep/dir"}),
    ([AGENT, "l pkg/x/up ../bin/../../pkg"], {"pkg/x": "/", "pkg/x/up": "-> ../bin/../../pkg"}),
])
def test_files_directories_and_links_that_stay_inside_are_taken(tmp_path, specs, tree):
    assert taken(tmp_path, tarball(*specs)) == {"pkg": "/", "pkg/bin": "/", AT: "755", **tree}


def test_a_link_is_written_in_the_words_that_were_judged(tmp_path):
    """`..` after a link is where the link leads, and not what a normalised path makes of it."""
    specs = [AGENT, "d pkg/deep/dir", "f pkg/deep/x", "l pkg/bin/d ../deep/dir", "l pkg/bin/x d/../x"]
    assert taken(tmp_path, tarball(*specs))["pkg/bin/x"] == "-> d/../x"
    assert (tmp_path / "tree/pkg/bin/x").read_bytes() == BINARY


def test_the_binary_may_be_reached_through_a_link_inside(tmp_path):
    assert taken(tmp_path, tarball("f pkg/v1/agent", "l pkg/bin v1"))["pkg/bin"] == "-> v1"
    assert (tmp_path / "tree" / AT).read_bytes() == BINARY


OUTSIDE = "the tarball's symlink '%s' -> '%s' points outside it"
ENDLESS = "the tarball's symlink '%s' -> '%s' leads through more than 40 symlinks"
NONE = "the tarball has no executable file at pkg/bin/agent (the profile's [agent] install)"


@pytest.mark.parametrize("specs, why", [
    ([AGENT, "f /tmp/evil"], "the tarball has a member '/tmp/evil', which is absolute or has a '..' part"),
    ([AGENT, "f pkg/../../evil"], "the tarball has a member 'pkg/../../evil', which is absolute or has a '..' part"),
    ([AGENT, "d .."], "the tarball has a member '..', which is absolute or has a '..' part"),
    ([AGENT, "p pkg/pipe"], "the tarball has 'pkg/pipe', which is not a file, a directory or a symlink"),
    ([AGENT, "c pkg/null"], "the tarball has 'pkg/null', which is not a file, a directory or a symlink"),
    # a link that leaves
    ([AGENT, "l pkg/etc /etc"], OUTSIDE % ("pkg/etc", "/etc")),
    ([AGENT, "l pkg/up ../.."], OUTSIDE % ("pkg/up", "../..")),
    ([AGENT, "l pkg/back ../../tree/pkg"], OUTSIDE % ("pkg/back", "../../tree/pkg")),
    # inside as it is written, outside as the kernel follows it: d is pkg/x itself
    ([AGENT, "d pkg/x", "l pkg/x/d .", "l pkg/x/e d/../../.."], OUTSIDE % ("pkg/x/e", "d/../../..")),
    # one that never ends
    ([AGENT, "l pkg/a b", "l pkg/b a"], ENDLESS % ("pkg/a", "b")), ([AGENT, "l pkg/m m/e/d/m"], ENDLESS % ("pkg/m", "m/e/d/m")),
    ([AGENT, "l pkg/one two/x", "l pkg/two ../.."], OUTSIDE % ("pkg/one", "two/x")),
    # a member written through a link, or over another
    (["l pkg/out ../..", "f pkg/out/evil", AGENT], "the tarball has 'pkg/out/evil' below 'pkg/out', which is not a directory in it"),
    (["l pkg/out /tmp", "f pkg/out/evil", AGENT], "the tarball has 'pkg/out/evil' below 'pkg/out', which is not a directory in it"),
    (["d pkg/real", "l pkg/in real", "f pkg/in/x", AGENT], "the tarball has 'pkg/in/x' below 'pkg/in', which is not a directory in it"),
    ([AGENT, "f pkg/bin/agent/x"], "the tarball has 'pkg/bin/agent/x' below 'pkg/bin/agent', which is not a directory in it"),
    ([AGENT, "f pkg/real", "l pkg/x real", "f pkg/x"], "the tarball has 'pkg/x' twice"),
    ([AGENT, "f pkg/x", "f ./pkg//x"], "the tarball has './pkg//x' twice"),
    ([AGENT, "l pkg/d bin", "d pkg/d"], "the tarball has 'pkg/d' twice"),
    ([AGENT, "l pkg elsewhere"], "the tarball has 'pkg' twice"),  # the directory that no member names
    ([AGENT, "l . elsewhere"], "the tarball has '.' twice"), ([AGENT, "f ./"], "the tarball has './' twice"),
    # a hard link
    ([AGENT, "h pkg/x /etc/passwd"], "the tarball's hard link 'pkg/x' -> '/etc/passwd' is to no file before it"),
    ([AGENT, "h pkg/x ../../etc/passwd"], "the tarball's hard link 'pkg/x' -> '../../etc/passwd' is to no file before it"),
    (["h pkg/x pkg/bin/agent", AGENT], "the tarball's hard link 'pkg/x' -> 'pkg/bin/agent' is to no file before it"),
    ([AGENT, "l pkg/s bin/agent", "h pkg/x pkg/s"], "the tarball's hard link 'pkg/x' -> 'pkg/s' is to a symlink, not to a file"),
    # the binary
    (["f pkg/bin/other"], NONE), (["d pkg/bin/agent"], NONE), (["f pkg/bin/agent 644"], NONE), (["l pkg/bin/agent nowhere"], NONE), ([], NONE),
    (["l pkg/bin/agent /bin/sh"], OUTSIDE % (AT, "/bin/sh")),
])
def test_what_is_refused_with_nothing_written(tmp_path, specs, why):
    with pytest.raises(Bad) as e:
        taken(tmp_path, tarball(*specs))
    assert str(e.value) == why


@pytest.mark.parametrize("umask, agent, wide, bare", [(0o022, "755", "755", "644"), (0o002, "755", "775", "664"), (0o077, "700", "700", "600")])
def test_the_modes_are_the_archives_under_the_umask_with_no_set_id(tmp_path, umask, agent, wide, bare):
    data = tarball("d pkg 7777", "f pkg/bin/agent 755", "f pkg/wide 7777", "f pkg/bare 666", "d pkg/shut 0", "d pkg/readonly 555")
    tree = taken(tmp_path, data, umask)
    assert (tree[AT], tree["pkg/wide"], tree["pkg/bare"]) == (agent, wide, bare)
    assert "%o" % (os.stat(tmp_path / "tree/pkg").st_mode & 0o7777) == wide
    assert os.stat(tmp_path / "tree/pkg/shut").st_mode & 0o7777 == 0o700  # its owner can take it away
    assert os.stat(tmp_path / "tree/pkg/readonly").st_mode & 0o7777 == 0o755 & ~umask
    assert os.stat(tmp_path / "tree" / AT).st_uid == os.getuid()


def test_the_times_are_the_archives_a_directorys_too(tmp_path):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        for n, s in enumerate(("d pkg", "d pkg/bin", AGENT, "f pkg/x"), 1):
            m, data = member(s)
            m.mtime = n * 1000
            t.addfile(m, data)
    taken(tmp_path, out.getvalue())
    assert [(tmp_path / "tree" / x).stat().st_mtime for x in ("pkg", "pkg/bin", AT, "pkg/x")] == [1000, 2000, 3000, 4000]


def test_a_file_is_never_written_over_another_even_unjudged(tmp_path, monkeypatch):
    monkeypatch.setattr(tarball_reader, "judge", lambda members, binary: None)
    (tmp_path / "mine").write_text("mine")
    (tmp_path / "download").write_bytes(tarball(AGENT, "l pkg/x %s/mine" % tmp_path, "f pkg/x"))
    with pytest.raises(FileExistsError):
        unpack(str(tmp_path / "download"), str(tmp_path / "tree"), AT)
    assert (tmp_path / "mine").read_text() == "mine"


TOOLS = {"plain": ["cat"], "gzip": ["gzip", "-c"], "bzip2": ["bzip2", "-c"], "xz": ["xz", "-c"], "lzma": ["xz", "--format=lzma", "-c"], "zstd": ["zstd", "-qc"]}


@pytest.mark.parametrize("form", TOOLS)
def test_what_the_real_tools_make_is_read(h, tmp_path, form):
    if not shutil.which(TOOLS[form][0]):
        pytest.skip("no " + TOOLS[form][0])
    made = tmp_path / "made"
    (made / "pkg/bin").mkdir(parents=True)
    h.program(made / AT, BINARY.decode())
    (made / "pkg/bin/again").symlink_to("agent")
    os.link(made / AT, made / "pkg/hard")
    plain = subprocess.run(["tar", "-C", made, "-c", "pkg"], stdout=subprocess.PIPE, check=True).stdout
    h.release("1.1.0", subprocess.run(TOOLS[form], input=plain, stdout=subprocess.PIPE, check=True).stdout)
    status, said = h.install("fake")
    if form not in FORMATS:
        assert form == "zstd" and status == 1 and h.tree() == {}
        assert said.splitlines()[-1] == "the download is not a tarball in a format that asb reads (plain, gzip, bzip2, xz, lzma); nothing installed"
        return
    assert status == 0, said
    assert h.tree() == {"1.1.0": "/", "1.1.0/pkg": "/", "1.1.0/pkg/bin": "/", "1.1.0/pkg/bin/agent": "755", "1.1.0/pkg/bin/again": "-> agent",
                        "1.1.0/pkg/hard": "755", "current": "-> 1.1.0"}


def test_the_formats_are_what_this_python_reads():
    assert FORMATS == "plain, gzip, bzip2, xz, lzma" + (", zstd" if "zst" in tarfile.TarFile.OPEN_METH else "")


@pytest.mark.parametrize("data", [BINARY, b"", b"BZh91AY", b"PK\3\4" + b"\0" * 600])
def test_what_is_no_tarball_is_refused(h, data):
    h.release("1.1.0", data)
    status, said = h.install("fake")
    assert status == 1 and h.tree() == {} and said.splitlines()[-1].startswith("the download is not a tarball in a format that asb reads (plain, gzip,")


def damaged():
    """A plain tarball whose second header is damaged, where tarfile would end as at the end."""
    data = bytearray(tarball(AGENT, "f pkg/more", mode="w:"))
    data[1024 + 148:1024 + 156] = b"garbage!"  # the header's checksum
    return bytes(data)


@pytest.mark.parametrize("data", [
    tarball(AGENT, "f pkg/more")[:-20], tarball(AGENT, "f pkg/more", mode="w:bz2")[:-20], tarball(AGENT, "f pkg/more", mode="w:xz")[:-20],
    tarball(AGENT, "f pkg/more", mode="w:")[:1024 + 512 + 3], damaged()], ids=["gz", "bz2", "xz", "plain", "header"])
def test_one_that_cannot_be_read_to_its_end_is_not_a_part_of_one(tmp_path, data):
    # (of so short a one as bzip2's, cut, not even the first block can be read)
    with pytest.raises(Bad, match="the tarball cannot be read to its end|is not a tarball in a format"):
        taken(tmp_path, data)


@pytest.mark.skipif("zstd" not in FORMATS, reason="this Python reads no zstd")
def test_a_zstd_that_is_damaged_is_refused_wherever_it_is(tmp_path):
    data = tarball(AGENT, *("f pkg/%d" % i for i in range(400)), mode="w:zst")
    for i in range(len(data) - 12, len(data)):  # its end is read once the members are
        try:
            taken(tmp_path, data[:i] + bytes([data[i] ^ 0x55]) + data[i + 1:])
        except Bad:
            continue
        shutil.rmtree(tmp_path / "tree")


def test_a_mode_is_the_files_whichever_name_has_another(tmp_path):
    assert taken(tmp_path, tarball("f pkg/f 755", "h %s pkg/f" % AT))[AT] == "755"
    shutil.rmtree(tmp_path / "tree")
    with pytest.raises(Bad, match="no executable file"):
        (tmp_path / "download").unlink()
        taken(tmp_path, tarball("f pkg/f 644", "h %s pkg/f" % AT))


@pytest.mark.parametrize("header", [{"path": "pkg/a\0b"}, {"mtime": "inf"}, {"mtime": "nan"}, {"mtime": "1e30"}])
def test_what_python_cannot_write_is_refused(h, header):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        for s, more in ((AGENT, {}), ("f pkg/x", header)):
            m, data = member(s)
            m.pax_headers = more
            t.addfile(m, data)
    h.release("1.1.0", out.getvalue())
    status, said = h.install("fake")
    assert status == 1 and h.tree() == {} and said.splitlines()[-1].startswith("the tarball cannot be unpacked (")
