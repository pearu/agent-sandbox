"""--init re-reads .agent-sandbox through the checked read (core.files.deprecated_read_checked,
#389) where it writes: the completion of the environment's lines and the append of
sections. This replaces, by name, the test of tests/unit/init-paths.bats that wrapped the
engine's _as_dotfile_read (tests/mechanism-pins.tsv, Stage 3a): the read is hooked here to
plant a link at its Nth call. The clones' environment directories, a checked read of their
own before T75, read the text read once (Run._read: test_init_one_read.py), so the
append's is the roles model's first."""

import os

import pytest

from agent_sandbox.core import files
from init_harness import Harness


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def swap(monkeypatch, hs, secret, at):
    """The checked read, with a link to SECRET swapped in for the file at its AT-th call."""
    real, calls = files.deprecated_read_checked, []

    def hooked(f):
        calls.append(f)
        if len(calls) == at:
            os.unlink(f)
            os.symlink(secret, f)
        return real(f)

    monkeypatch.setattr(files, "deprecated_read_checked", hooked)
    return calls


def test_init_reads_agent_sandbox_through_the_checked_read_completing_the_environments_lines_and_appending_sections_a_link_swapped_in_is_refused_exit_2(hs, monkeypatch):
    (hs.h / "base/envs").mkdir(parents=True)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "base")}
    df = hs.p(".agent-sandbox")
    st, _ = hs.init("github", env)
    assert st == 0
    github = df.read_bytes()
    # the secret looks like the file, so a by-path read would copy it into the new one
    secret = hs.h / "secret"
    secret.write_bytes(b"".join(b"# " + x + b"\n" for x in github.split(b"\n")[:-1]) + b"SECRET-TOKEN\n")
    orig = secret.read_bytes()

    def no_secret_copied():
        for d, _, fs in os.walk(hs.p(".asb")):
            for f in fs:
                p = os.path.join(d, f)
                if os.path.isfile(p) and not os.path.islink(p):
                    assert b"SECRET-TOKEN" not in open(p, "rb").read()

    swap(monkeypatch, hs, secret, 1)
    st, out = hs.init("github --env dev", env)
    assert st == 2
    assert "--init: .agent-sandbox became a symbolic link while --init ran; nothing written" in out
    assert "completed in .agent-sandbox" not in out
    assert secret.read_bytes() == orig
    assert os.path.islink(df)  # nothing renamed over the link
    no_secret_copied()
    # the roles model re-reads it for the append of its sections, its first checked read
    for at, said in ((1, "nothing added to it"),):
        os.unlink(df)
        df.write_bytes(github)
        monkeypatch.undo()
        swap(monkeypatch, hs, secret, at)
        st, out = hs.init("roles", env)
        assert st == 2
        assert "--init: .agent-sandbox became a symbolic link while --init ran; %s" % said in out
        assert secret.read_bytes() == orig
        assert os.path.islink(df)
