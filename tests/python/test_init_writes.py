"""Every write of --init checks its path again for a symbolic link planted since the
checks (#389): here a link is planted at the moment each step starts -- a removed
instance's files, a migration copy, a backup, a clone, a clone's environment, a directory
the file declares, the environment made empty -- and the step must refuse (2), nothing
written through the link. Also the steps a failure stops, and the writes no bats test
singles out. agent_sandbox.init.main runs in-process (init_harness)."""

import os

import pytest

from agent_sandbox import core
from agent_sandbox.core import files
from agent_sandbox.init import purpose, writes
from init_harness import Harness


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def planted(hs, rel):
    """REL made a link to a directory outside, which holds what REL held; that directory."""
    out = hs.h / ("outside-" + rel.replace("/", "-"))
    p = hs.p(rel)
    if p.exists():
        os.rename(p, out)
    else:
        out.mkdir(parents=True)
    os.symlink(out, p)
    return out


def at_start(monkeypatch, owner, name, plant):
    """OWNER.NAME with PLANT() run as it starts, once."""
    real, done = getattr(owner, name), []

    def hooked(*a, **kw):
        if not done:
            done.append(1)
            plant()
        return real(*a, **kw)
    monkeypatch.setattr(owner, name, hooked)


def stopped(out, rel):
    assert "became a symbolic link while --init ran: stopped before writing %s; remove the link and run --init again" % rel in out


def test_a_removed_instances_purpose_file_is_not_removed_through_a_link(hs, monkeypatch):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    out = {}
    at_start(monkeypatch, purpose.Purpose, "unwrite", lambda: out.setdefault("d", planted(hs, ".asb/roles")))
    st, said = hs.init("roles implementer=1")
    assert st == 2
    stopped(said, ".asb/roles/implementer-2.md")
    assert (out["d"] / "implementer-2.md").exists()


def test_a_migration_copy_is_not_removed_through_a_link(hs, monkeypatch):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    mig = hs.p(".asb/migrate")
    mig.mkdir(exist_ok=True)
    (mig / "implementer-2.md").write_text("offered\n")
    out = {}
    real = purpose.Purpose.unwrite

    def unwrite(self, f):  # the link planted once the purpose file is gone, before its copy
        realrm = files.rm

        def rm(path, *a, **kw):
            realrm(path, *a, **kw)
            if "d" not in out:
                out["d"] = planted(hs, ".asb/migrate")
        files.rm = rm
        try:
            return real(self, f)
        finally:
            files.rm = realrm
    monkeypatch.setattr(purpose.Purpose, "unwrite", unwrite)
    st, said = hs.init("roles implementer=1")
    assert st == 2
    stopped(said, ".asb/migrate/implementer-2.md")
    assert (out["d"] / "implementer-2.md").read_text() == "offered\n"


def test_a_purpose_files_migration_copy_is_not_removed_through_a_link(hs, monkeypatch):
    st, _ = hs.init("roles")
    assert st == 0
    hs.p(".asb/roles/supervisor.md").unlink()  # written anew: its copy then goes
    (hs.p(".asb/migrate")).mkdir(exist_ok=True)
    hs.p(".asb/migrate/supervisor.md").write_text("old offer\n")
    out = {}
    real = core.files.put

    def put(path, data):  # the link planted once the purpose file is written
        real(path, data)
        if path.endswith("/.asb/roles/supervisor.md") and "d" not in out:
            out["d"] = planted(hs, ".asb/migrate")
    monkeypatch.setattr(core.files, "put", put)
    st, said = hs.init("roles")
    assert st == 2
    stopped(said, ".asb/migrate/supervisor.md")
    assert (out["d"] / "supervisor.md").read_text() == "old offer\n"


@pytest.mark.parametrize("rel, said", [(".asb/impl", ".asb/impl"), (".asb/git", ".asb/git"), (".asb/backup", ".asb/backup")])
def test_a_backup_is_not_made_through_a_link(hs, monkeypatch, rel, said):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    if rel == ".asb/backup":
        hs.p(rel).mkdir()
    out = {}
    at_start(monkeypatch, writes, "_stale_clone", lambda: out.setdefault("d", planted(hs, rel)))
    st, out_ = hs.init("roles implementer=2")
    assert st == 2
    stopped(out_, said if rel == ".asb/backup" else said)
    assert not os.path.exists(out["d"] / "backup") and not any(n.startswith("implementer-2-") for n in os.listdir(out["d"]))


@pytest.mark.parametrize("rel, said", [(".asb/impl", ".asb/impl/1/.git"), (".asb/git", ".asb/git/1")])
def test_a_clone_is_not_made_through_a_link(hs, monkeypatch, rel, said):
    out = {}
    at_start(monkeypatch, writes, "_clone", lambda: out.setdefault("d", planted(hs, rel)))
    st, out_ = hs.init("roles")
    assert st == 2
    stopped(out_, said)
    assert os.listdir(out["d"]) == []


def test_a_backup_whose_name_is_taken_checks_for_a_link_before_the_next(hs, monkeypatch):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    hs.p(".asb/backup/implementer-2-20260101T000000Z").mkdir(parents=True)
    real, out = os.mkdir, {}

    def mkdir(path, *a, **kw):  # the first name is taken; a link planted before the next try
        try:
            return real(path, *a, **kw)
        except FileExistsError:
            if "d" not in out:
                out["d"] = planted(hs, ".asb/backup")
            raise
    monkeypatch.setattr(writes.os, "mkdir", mkdir)
    st, said = hs.init("roles implementer=2")
    assert st == 2
    stopped(said, ".asb/backup")
    assert os.listdir(out["d"]) == ["implementer-2-20260101T000000Z"]


def built(hs, conda_exe=None):
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text(conda_exe or '#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}


def test_a_clones_environment_is_not_made_through_a_link(hs, monkeypatch):
    env = built(hs)
    out = {}

    from agent_sandbox.core.external import process
    realrun = process.run

    def hooked(argv, env, **kw):
        r = realrun(argv, env, **kw)
        if argv[:1] == ["git"] and "switch" in argv and "d" not in out:
            out["d"] = planted(hs, ".asb/impl/1/.env")
        return r
    monkeypatch.setattr(process, "run", hooked)
    st, said = hs.init("roles --env dev", env)
    assert st == 2
    stopped(said, ".asb/impl/1/.env")
    assert os.listdir(out["d"]) == []


def test_a_declared_directory_is_not_made_through_a_link(hs, monkeypatch):
    out = {}
    at_start(monkeypatch, purpose.Purpose, "offer", lambda: out.setdefault("d", planted(hs, ".asb/plan")))
    st, said = hs.init("roles")
    assert st == 2
    stopped(said, ".asb/plan/planner-1")
    assert os.listdir(out["d"]) == []


def test_the_environment_made_empty_is_not_made_through_a_link(hs, monkeypatch, tmp_path):
    out = {}
    at_start(monkeypatch, writes, "_shared", lambda: out.setdefault("d", planted(hs, ".asb/envs")))
    st, said = hs.init("roles --env .asb/envs/dev")
    assert st == 2
    stopped(said, ".asb/envs/dev")
    assert os.listdir(out["d"]) == []


def test_a_model_without_purpose_files_still_gets_asb_roles_and_its_declared_file(hs, tmp_path):
    m = tmp_path / "model"
    m.mkdir()
    (m / "agent-sandbox").write_text("[connect:solo]\n.asb/notes = read-only\n.asb/dir/ = read-write\n")
    st, out = hs.init(str(m))
    assert st == 0
    assert hs.p(".asb/roles").is_dir()
    assert hs.p(".asb/notes").is_file() and hs.p(".asb/notes").read_text() == ""
    assert hs.p(".asb/dir").is_dir()


def test_an_env_dir_rename_alone_is_written(hs):
    env = built(hs)
    st, _ = hs.init("roles --env dev", env)
    assert st == 0
    st, _ = hs.init("roles implementer=2", env)
    assert st == 0
    import shutil
    for n in (1, 2):
        shutil.rmtree(hs.p(".asb/impl/%d/.env" % n))
    st, out = hs.init("roles --env dev --env-dir _env", env)
    assert st == 0
    assert "agent-sandbox: --init: renamed in .agent-sandbox the environment's directory of implementer-1 implementer-2 to _env (--env-dir; none was built at the old name)\n" in out
    text = hs.p(".agent-sandbox").read_text()
    assert "prefix = .asb/impl/1/_env" in text and "prefix = .asb/impl/2/_env" in text
    assert ".asb/impl/1/.env" not in text


def test_a_lowered_count_is_written_through_the_guard(hs, monkeypatch):
    # T83: the drop is an edit of the one document, written once; the write's guard reads the
    # file again through the checked open, and a link swapped in there refuses the run (the
    # drop's own re-read, which this tested, is gone)
    import os
    from test_init_checked_read import at_the_guard
    st, _ = hs.init("roles implementer=2 --no-env")
    assert st == 0
    secret = hs.h / "secret"
    secret.write_text("SECRET\n")

    def swap(f):
        os.unlink(f)
        os.symlink(secret, f)
    calls = at_the_guard(monkeypatch, hs, swap)
    st, out = hs.init("roles implementer=1")
    assert st == 2 and "so nothing was written: run --init again" in out
    assert len(calls) == 2 and secret.read_text() == "SECRET\n"


def test_a_tree_that_cannot_be_put_back_is_said_where_it_is(hs, monkeypatch):
    st, _ = hs.init("roles implementer=2")
    assert st == 0
    st, _ = hs.init("roles implementer=1")
    assert st == 0
    real, n = os.rename, []

    def rename(a, b):  # the tree moves; the history and the tree's way back fail
        n.append(1)
        if len(n) > 1:
            raise PermissionError(13, "Permission denied")
        return real(a, b)
    monkeypatch.setattr(writes.os, "rename", rename)
    st, out = hs.init("roles implementer=2")
    assert st == 1
    b = ".asb/backup/implementer-2-20260101T000000Z"
    # T85: the error's text in the refusal, in place of mv's own line (changed in place)
    assert ("--init: moving implementer-2's old history .asb/git/2 to %s/git failed (Permission denied), and its tree could not be put back (Permission denied): it is in %s/tree; nothing else was written (.agent-sandbox unchanged)" % (b, b)) in out
    assert hs.p(b + "/tree/.git").exists()


def test_a_clones_environment_with_a_prefix_too_long_for_conda_is_refused(tmp_path, capfd):
    import shutil
    import tempfile
    deep = tmp_path
    while len(str(deep)) < 240:
        deep = deep / "d123456789"
    hs = Harness(deep, capfd)
    base = tempfile.mkdtemp(prefix="c")  # the environment's own prefix short, the clone's long
    try:
        os.makedirs(base + "/envs/dev/conda-meta")
        env = dict(built(hs), MAMBA_ROOT_PREFIX=base)
        st, out = hs.init("roles --env dev", env)
    finally:
        shutil.rmtree(base)
    assert st == 1
    assert "--init: implementer-1's environment: the conda prefix %s/.asb/impl/1/.env is" % hs.proj in out
    assert not hs.p(".asb/impl/1/.env").exists()


def test_a_clones_environment_that_conda_cannot_make_is_said(hs):
    env = built(hs, conda_exe="#!/bin/sh\nexit 4\n")
    st, out = hs.init("roles --env dev", env)
    assert st == 1
    assert out.endswith("agent-sandbox: --init: 'conda create --clone dev -p .asb/impl/1/.env' failed\n")


@pytest.mark.parametrize("query", ["review"])  # T83(c): the `apply` query is gone, its case with it
def test_the_base_lines_review_failing_stops_the_run_with_its_status(hs, monkeypatch, query):
    env = built(hs)
    st, _ = hs.init("roles --env %s" % (hs.h / "conda/envs/dev"), env)  # a path: no base recorded
    assert st == 0
    assert "base = " not in hs.p(".agent-sandbox").read_text()
    real = core.Engine.ask

    def ask(self, name, *a, **kw):
        if name == query:
            return 3, []
        return real(self, name, *a, **kw)
    monkeypatch.setattr(core.Engine, "ask", ask)
    st, out = hs.init("roles --env dev", env)
    assert st == 3
    assert "Next, yours:" not in out
