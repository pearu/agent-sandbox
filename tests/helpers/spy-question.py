"""Stands in for asb's Python (AGENT_SANDBOX_TEST_PYTHON), and leaves in SPY_DIR what a launch is asked: `launch`, the file that bash hands down, as it was; `check`, the words that --check makes of the same line (agent_sandbox/entry.py, _asks).

usage: spy-question.py PACKAGE VERB WORD..."""

import os
import runpy
import shutil
import sys

out, (package, verb, *words) = os.environ["SPY_DIR"], sys.argv[1:]
if verb == "launch":
    shutil.copy(words[4] + "/question", out + "/launch")
elif verb == "line" and "--check" in words:
    sys.path.insert(0, os.path.dirname(os.path.dirname(package)))
    from agent_sandbox.launch import mounted

    looked = mounted.looked

    def spied(of, session, said, environ, gate):
        with open(out + "/check", "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
            fh.write(mounted.written(said))
        return looked(of, session, said, environ, gate)

    mounted.looked = spied
sys.argv = [package, verb, *words]
runpy.run_path(package, run_name="__main__")
