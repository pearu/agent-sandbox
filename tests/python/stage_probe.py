"""T76 part 2: what the environment's stages forbid, for mypy. test_env_stages.py runs
mypy once over this file: each line marked `# expect: CODE` must fail with that code, and
no other line may fail. Never imported, never run."""

from agent_sandbox import core, init
from agent_sandbox.init import envs


def probe(run: init.Run, g: envs.Given, c: envs.Conda, r: envs.Resolved, eng: core.Engine) -> None:
    # a phase given the stage before its own, or none: the given stage may be absent, and
    # only the phase that takes run tests it
    envs.conda(eng, run.proj, run.given, "")  # expect: arg-type
    envs.conda_base(run, run.given, run.doc, "")  # expect: arg-type
    envs.record_base("", "", "", g, g, [], run.doc)  # expect: arg-type
    envs.resolve(run, g, g, "")  # expect: arg-type
    envs.resolve(run, r, c, "")  # expect: arg-type
    envs.Resolved(run.given, c, "", None, ())  # expect: arg-type
    envs.Resolved(g, c, "", None, [])  # expect: arg-type
    # frozen means frozen: no field, and nothing in one, a reader can change
    g.name = "x"  # expect: misc
    g.query_env["AGENT_SANDBOX_CONDA_BASE"] = "host"  # expect: index
    r.editable.append("/src")  # expect: attr-defined
    r.conda.mode = "host"  # expect: misc
