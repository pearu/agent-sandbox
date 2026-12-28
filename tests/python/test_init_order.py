"""The order of a list --init says or works through: code point (sorted), not the locale's
collation (T88 PR D; core/text.py's collated and glob had `sort`'s order and bash's
glob's). Each behaviour change against main 053689e1, pinned here in en_US.UTF-8, where
the two differ on case and punctuation (C and C.UTF-8 already sort by code point; in C a
non-UTF-8 byte sorted as a byte):
  checks._decls          the .asb/ paths the file declares: `.asb/X` before `.asb/a`;
  checks.running         the running roles said: another project `B...` before `a...`;
  envs (env_dirs)        the names said in the `'.'` refusal: `.asb/impl/1/B` before `a`;
  rerun.old_blocks       the models' templates looked at: `B` before `a`; and by their
                         names, `a` before `a b` (the glob sorted the whole path);
  the model's scripts    written, said and recorded in .asb/init.sums, and checked
                         as paths the run makes: `Zed` before `inbox-wait` (files.listed,
                         for the glob of bin/*).
`_models` (the models' list cli says too) stays the locale's (D2): test_init_parts.py's
test_the_models_listed_are_the_engines_list_in_its_order."""

import locale
import os
import shutil
import subprocess

import pytest

from agent_sandbox.core import text as T
from agent_sandbox.core.document import Document
from agent_sandbox.init import checks
from conftest import ROOT
from path_slug import path_slug
from init_harness import Harness


def _has_en_us():
    out = subprocess.run(["locale", "-a"], stdout=subprocess.PIPE, text=True).stdout.lower().split()
    return "en_us.utf8" in out or "en_us.utf-8" in out


@pytest.fixture
def en_us(monkeypatch):
    """The process's LC_COLLATE en_US.UTF-8, as a caller's would be: collated's order
    (read once, cached) differs from code point there."""
    if not _has_en_us():
        pytest.skip("no en_US.UTF-8 locale here")
    was = locale.setlocale(locale.LC_COLLATE)
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    T._collate_key.cache_clear()
    assert T.collated(["B", "a"]) == ["a", "B"]  # the locale that tells the two apart
    yield
    T._collate_key.cache_clear()
    locale.setlocale(locale.LC_COLLATE, was)


@pytest.fixture(params=["C.UTF-8", "en_US.UTF-8"])
def each_locale(request, monkeypatch):
    """The process's LC_COLLATE C.UTF-8, then en_US.UTF-8 (skipped where it is missing): a
    change the glob's whole-path sort made in one of them and not the other."""
    if request.param == "en_US.UTF-8" and not _has_en_us():
        pytest.skip("no en_US.UTF-8 locale here")
    was = locale.setlocale(locale.LC_COLLATE)
    monkeypatch.setenv("LC_ALL", request.param)
    T._collate_key.cache_clear()
    yield
    T._collate_key.cache_clear()
    locale.setlocale(locale.LC_COLLATE, was)


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def test_the_declared_paths_are_in_code_point_order(en_us):
    doc = Document.parse("[allow]\n.asb/a = own\n.asb/X = own\n.asb/a = own\n.asb/-b = own\n")
    assert checks._decls(doc) == [".asb/-b", ".asb/X", ".asb/a"]


def test_the_names_said_for_an_environment_directory_as_dot_are_in_code_point_order(hs, en_us):
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
    st, said = hs.init("roles --env dev", env)
    assert st == 0, said
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    assert text.count("prefix = .asb/impl/1/.env") == 1
    df.write_text(text.replace("prefix = .asb/impl/1/.env",
                               "prefix = .asb/impl/1/.\n\t# prefix = .asb/impl/1/a\n\t# prefix = .asb/impl/1/B", 1))
    st, said = hs.init("roles --env dev", env)
    assert st == 2
    assert "gives implementer-1's environment directory as '.' (.asb/impl/1/. .asb/impl/1/B .asb/impl/1/a): " in said


def test_the_models_templates_are_looked_at_in_code_point_order(hs, en_us, tmp_path):
    # rerun.old_blocks: the first model, after the run's own, whose common sections the
    # file has unsuffixed is the one said: `B` before `a` (both copies of roles)
    from agent_sandbox import init
    from init_harness import clock, handover
    md = tmp_path / "models"
    for name in ("a", "B"):
        shutil.copytree(os.path.join(ROOT, "models/roles"), md / name)
    hs.p(".agent-sandbox").write_text("[connect]\nproject = read-only\n[net]\nretrieve-only = on\n[connect:planner-*]\n.asb/plan/ = read-write\n")
    argv = handover([os.path.join(ROOT, "models/github"), "--no-env"])
    argv[argv.index("--models-dir") + 1] = str(md)
    hs.capfd.readouterr()
    st = init.main(argv, environ=hs.environ, cwd=str(hs.proj), review=None, clock=clock)
    out, err = hs.capfd.readouterr()
    assert st == 1, out + err
    assert "this .agent-sandbox has unsuffixed what looks like model 'B''s common sections" in out + err


def _running_other(hs, proj, role, binds):
    """A faked running sandbox of another project PROJ (Harness.running's, for a project not
    the harness's): ROLE's keeper, a live process of this test's, and its BINDS records."""
    sb = hs.home / ".local/state/agent-sandbox/claude" / path_slug(proj) / role
    (sb / "keeper").mkdir(parents=True)
    (sb / "project").write_text(proj + "\n")
    p = subprocess.Popen(["sleep", "600"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    hs.sleeps.append(p)
    with open("/proc/%d/stat" % p.pid) as fh:
        st = fh.read().rsplit(")", 1)[1].split()[19]
    (sb / "keeper/id").write_text("%d %s %d %s %d %s\n" % (p.pid, st, p.pid, st, p.pid, st))
    (sb / "keeper/binds").write_text("".join(x + "\0" for b in binds for x in b))


def test_the_running_roles_are_said_in_code_point_order(hs, en_us, tmp_path):
    # checks.running: the state directory's sandboxes, sorted whole: another project at
    # .../Bee before one at .../ant
    m = tmp_path / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    assert hs.init("%s --no-env" % m)[0] == 0
    with open(m / "roles/supervisor.md", "a") as fh:
        fh.write("NEW LINE\n")
    bound = [("rw", "ro", "y", str(hs.p(".asb/roles/supervisor.md")))]
    for name in ("ant", "Bee"):
        os.makedirs(hs.h / name)
        _running_other(hs, str(hs.h / name), "default", bound)
    st, out = hs.init("%s --no-env" % m)
    assert st == 2, out
    said = [x for x in out.split("\n") if x.startswith("  role 'default' of the project ")]
    assert [x.split()[5].rstrip(":") for x in said] == [str(hs.h / "Bee"), str(hs.h / "ant")]


def test_the_models_scripts_are_written_and_recorded_in_code_point_order(hs, en_us, tmp_path):
    # files.listed (the glob of bin/* it replaces had the locale's order): the scripts are
    # written, said and recorded in .asb/init.sums by code point -- `Zed` before `inbox-wait`
    m = tmp_path / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    for name in ("Zed", "zz", ".hidden"):
        (m / "bin" / name).write_text("#!/bin/sh\n")
    st, out = hs.init("%s --no-env" % m)
    assert st == 0, out
    want = sorted(n for n in os.listdir(m / "bin") if not n.startswith("."))
    assert want[0] == "Zed" and T.collated(want)[0] != "Zed"
    said = [x.split("wrote .asb/bin/", 1)[1] for x in out.split("\n") if "wrote .asb/bin/" in x]
    assert said == want
    sums = [x.split()[1] for x in hs.p(".asb/init.sums").read_text().split("\n") if x.split()[1:2] and x.split()[1].startswith(".asb/bin/")]
    assert sums == [".asb/bin/" + n for n in want]


def test_the_models_are_looked_at_by_their_names(hs, tmp_path, each_locale):
    # by the names, where the glob sorted the whole path: in C and C.UTF-8 (and in commit
    # 1's sorted() of the whole paths) `a b/agent-sandbox` came before `a/agent-sandbox`, a
    # space before a slash; en_US.UTF-8's collation, which skips both, put `a` first already
    from agent_sandbox import init
    from init_harness import clock, handover
    md = tmp_path / "models"
    for name in ("a b", "a"):
        shutil.copytree(os.path.join(ROOT, "models/roles"), md / name)
    hs.p(".agent-sandbox").write_text("[connect]\nproject = read-only\n[net]\nretrieve-only = on\n[connect:planner-*]\n.asb/plan/ = read-write\n")
    argv = handover([os.path.join(ROOT, "models/github"), "--no-env"])
    argv[argv.index("--models-dir") + 1] = str(md)
    hs.capfd.readouterr()
    st = init.main(argv, environ=hs.environ, cwd=str(hs.proj), review=None, clock=clock)
    out, err = hs.capfd.readouterr()
    assert st == 1, out + err
    assert "this .agent-sandbox has unsuffixed what looks like model 'a''s common sections" in out + err


def test_the_first_script_path_in_the_way_is_said_in_code_point_order(hs, en_us, tmp_path):
    # checks (the paths a run makes): the model's scripts by files.listed's order, so of two
    # .asb/bin/ paths that are directories where a script goes, `Zed` is refused first
    m = tmp_path / "m/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    (m / "bin" / "Zed").write_text("#!/bin/sh\n")
    for name in ("Zed", "inbox-wait"):
        hs.p(".asb/bin/%s/x" % name).mkdir(parents=True)
    st, out = hs.init("%s --no-env" % m)
    assert st != 0, out
    assert ".asb/bin/Zed" in out and ".asb/bin/inbox-wait" not in out
