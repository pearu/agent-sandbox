"""--init writes .agent-sandbox once (T83, A.4), and its one write is guarded: just before
it, the file is read again through the one checked open (core.files.read_regular: no
link followed) and compared with the text the run read (Run._read). A link swapped in, a
file changed or removed while --init ran: refused (2), nothing written. Before T83 the
completion and the append each re-read the file through the checked read
(deprecated_read_checked, #389), which this file tested at its Nth call; those re-reads
are gone, and the guard is their one check. Its read is hooked here to plant a link, or
change the file, at that moment."""

import os

import pytest

from agent_sandbox.core import files
from init_harness import Harness


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def at_the_guard(monkeypatch, hs, act):
    """files.read_regular, with ACT done to .agent-sandbox at its second read of it: the
    guard's (the first is Run._read's)."""
    real, calls = files.read_regular, []

    def hooked(f):
        if str(f).endswith("/.agent-sandbox"):
            calls.append(f)
            if len(calls) == 2:
                act(f)
        return real(f)

    monkeypatch.setattr(files, "read_regular", hooked)
    return calls


def _no_secret_copied(hs):
    for d, _, fs in os.walk(hs.p(".asb")):
        for f in fs:
            p = os.path.join(d, f)
            if os.path.isfile(p) and not os.path.islink(p):
                assert b"SECRET-TOKEN" not in open(p, "rb").read()


def test_a_link_swapped_in_before_the_one_write_is_refused_and_nothing_written(hs, monkeypatch):
    (hs.h / "base/envs").mkdir(parents=True)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "base")}
    df = hs.p(".agent-sandbox")
    st, _ = hs.init("github --no-env", env)
    assert st == 0
    github = df.read_bytes()
    # the secret looks like the file, so a by-path read would copy it into the new one
    secret = hs.h / "secret"
    secret.write_bytes(github + b"SECRET-TOKEN\n")
    orig = secret.read_bytes()

    def swap(f):
        os.unlink(f)
        os.symlink(secret, f)
    calls = at_the_guard(monkeypatch, hs, swap)
    st, out = hs.init("roles --no-env", env)
    assert st == 2 and len(calls) == 2
    assert "--init: .agent-sandbox changed while --init ran (by you, by an agent, or by a pull), so nothing was written: run --init again" in out
    assert secret.read_bytes() == orig
    assert os.path.islink(df)  # nothing renamed over the link
    _no_secret_copied(hs)


@pytest.mark.parametrize("change", ["edited", "removed"])
def test_a_file_changed_or_removed_before_the_one_write_is_refused(hs, monkeypatch, change):
    st, _ = hs.init("github --no-env")
    assert st == 0
    df = hs.p(".agent-sandbox")

    def act(f):
        if change == "edited":
            with open(f, "a") as fh:
                fh.write("[allow:gh-*]\nmine.example.org\n")
        else:
            os.unlink(f)
    at_the_guard(monkeypatch, hs, act)
    st, out = hs.init("roles --no-env")
    assert st == 2 and "so nothing was written: run --init again" in out
    if change == "edited":
        assert df.read_text().endswith("[allow:gh-*]\nmine.example.org\n")  # the user's edit kept
    else:
        assert not os.path.lexists(df)


def test_a_run_the_guard_refuses_has_moved_no_stale_clone_and_said_no_edit(hs, monkeypatch):
    # the guard is the first thing the writes do: a refused run moves no old clone to
    # .asb/backup and says no edit as made before saying that nothing was written
    st, out = hs.init("roles implementer=2 --no-env")
    assert st == 0, out
    st, out = hs.init("roles implementer=1 --no-env")  # implementer-2 removed, its clone left
    assert st == 0, out

    def act(f):
        with open(f, "a") as fh:
            fh.write("[allow:planner-*]\nmine.example.org\n")
    at_the_guard(monkeypatch, hs, act)
    st, out = hs.init("roles implementer=2 --no-env")  # implementer-2 again: its old clone is stale
    assert st == 2 and "so nothing was written: run --init again" in out
    assert "added to .agent-sandbox" not in out and "moved to .asb/backup" not in out
    assert not hs.p(".asb/backup").exists() and hs.p(".asb/impl/2").exists()
