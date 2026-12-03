"""tests/helpers/coverage_run.py under kcov's bash tracing, without kcov: a pipe stands
for kcov's trace descriptor, a helper file for its BASH_ENV (PS4 and `set -x`). A bash the
measured Python starts through subprocess -- the engine, asked by the port's core.Engine
-- traces to that descriptor, never into its stderr (PR #525's coverage job)."""

import os
import subprocess
import sys

import pytest

from conftest import ROOT

RUNNER = os.path.join(ROOT, "tests/helpers/coverage_run.py")
pytest.importorskip("coverage", reason="coverage_run.py runs under coverage.py, which this python lacks")


def run_under_kcov(tmp_path, fd_open):
    """coverage_run.py running a script that starts `bash -c 'echo hi'`, in kcov's
    environment: (what bash traced to the descriptor, the run's stderr)."""
    helper = tmp_path / "bash-helper.sh"
    helper.write_text("PS4='kcov@'\nset -x\n")
    script = tmp_path / "script.py"
    script.write_text("import subprocess\nsubprocess.run(['bash', '-c', 'echo hi'], check=True)\n")
    (tmp_path / "data").mkdir()
    (tmp_path / "rc").write_text("[run]\n")
    r, w = os.pipe()
    fd = w if fd_open else 1000  # 1000: a descriptor this process does not have
    env = {"PATH": os.environ["PATH"], "BASH_ENV": str(helper), "BASH_XTRACEFD": str(fd),
           "KCOV_BASH_XTRACEFD": str(fd)}
    p = subprocess.run([sys.executable, "-I", RUNNER, str(tmp_path / "data"), str(tmp_path / "rc"), str(script)],
                       env=env, pass_fds=(w,), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    os.close(w)
    with os.fdopen(r) as fh:
        traced = fh.read()
    assert p.stdout == b"hi\n"
    return traced, p.stderr.decode()


@pytest.mark.parametrize("fd_open", [True, False])
def test_a_bash_the_measured_python_starts_never_traces_into_its_stderr(tmp_path, fd_open):
    traced, err = run_under_kcov(tmp_path, fd_open)
    assert "kcov@" not in err and "invalid value for trace file descriptor" not in err
    # with the descriptor, the trace reaches it, as the engine's own bash's did
    assert ("kcov@echo hi" in traced) == fd_open
