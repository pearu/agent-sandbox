"""--init on a CRLF .agent-sandbox reads it as its LF twin (#534, part 1): each of T67's
corpus bases (dotfile_corpus.BASES), as --init left it, then one more --init -- a re-run,
a count changed, another model, an environment -- on the file as it is and on the same
file with every LF made CRLF: the same exit status, the same words, and the same file
once its CRs are dropped. Each runs agent_sandbox.init.main in-process (init_harness).

Two readers are not held to it yet, as they also write what they read: the environment's
completion (rerun.Completion: an --env completing the lines --init wrote commented out)
and the sections a lowered count removes (rerun.Drop). They are part 2's (#534), with the
line ends of what --init writes; their cases are marked xfail(strict) until then."""

import pytest

import dotfile_corpus as dc
from init_harness import Harness

# (base, the next --init): what reads the file on each
NEXT = [
    ("roles", "roles"), ("roles", "roles implementer=2"), ("roles", "github"), ("roles", "roles --env dev"),
    ("roles-env", "roles --env dev"), ("roles-env", "roles implementer=3"),
    ("roles-2-env", "roles implementer=1 --env dev"), ("roles-2-env", "roles"),
    ("roles-added", "roles"), ("roles-added", "roles implementer=1 planner=1"),
    ("roles-dropped", "roles"), ("roles-dropped", "roles implementer=2"),
    ("roles-cbase", "roles --env dev"), ("roles-cbase", "roles --env dev2"),
    ("roles-completed", "roles"), ("roles-gpu", "roles"), ("roles-gpu", "roles --disable-gpu"),
    ("github", "github"), ("github", "github --env dev"), ("github", "roles"), ("github-env", "github --env dev"),
    ("market", "market"), ("market", "roles"),
    ("roles+github", "roles"), ("roles+github", "github"), ("roles+github", "market"),
    ("market+roles-env", "market"), ("market+roles-env", "roles --env dev"),
]
COMPLETION = "part 2 (#534): rerun.Completion completes no line of a CRLF file; it names them, to complete by hand"
DROP = "part 2 (#534): rerun.Drop compares a section's lines with their CR and writes what it read"
NOT_YET = {("roles", "roles --env dev"): COMPLETION, ("github", "github --env dev"): COMPLETION,
           ("roles-added", "roles implementer=1 planner=1"): DROP}


def _run(tmp, capfd, base, nxt, crlf):
    hs = Harness(tmp, capfd)
    try:
        for name in ("dev", "dev2"):
            (hs.h / "conda/envs" / name / "conda-meta").mkdir(parents=True)
        stub = hs.bin / "conda"
        stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
        stub.chmod(0o755)
        env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
        for w in dc.BASES[base]:
            st, said = hs.init(w, env)
            assert st == 0, (w, said)
        df = hs.p(".agent-sandbox")
        if crlf:
            df.write_bytes(df.read_bytes().replace(b"\n", b"\r\n"))
        st, said = hs.init(nxt, env)
        return st, said.replace(str(hs.h), "/H"), df.read_bytes().replace(str(hs.h).encode(), b"/H")
    finally:
        hs.stop()


@pytest.mark.parametrize("base, nxt", [
    pytest.param(b, n, marks=pytest.mark.xfail(strict=True, reason=NOT_YET[b, n])) if (b, n) in NOT_YET else (b, n)
    for b, n in NEXT])
def test_init_reads_a_crlf_file_as_its_lf_twin(tmp_path, capfd, base, nxt):
    (tmp_path / "lf").mkdir()
    (tmp_path / "crlf").mkdir()
    st, said, text = _run(tmp_path / "lf", capfd, base, nxt, False)
    st2, said2, text2 = _run(tmp_path / "crlf", capfd, base, nxt, True)
    assert (st2, said2) == (st, said)
    assert text2.replace(b"\r", b"") == text
