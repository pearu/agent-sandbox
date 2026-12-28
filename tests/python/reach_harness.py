"""A host for the tests of what a sandbox may reach (test_reach.py, test_conda.py): a home, a project, the host's conda and asb's own, and what is asked of them."""

import pathlib

from agent_sandbox.core import conda, line, policy
from agent_sandbox.launch import reach

KINDS = {  # what the shell has of conda's: %H is the home, %P the PATH that every one of them ends with, the system's
    "none": {}, "root": {"MAMBA_ROOT_PREFIX": "%H/cb"}, "root-gone": {"MAMBA_ROOT_PREFIX": "%H/gone"}, "croot": {"CONDA_ROOT_PREFIX": "%H/cb"}, "python": {"CONDA_PYTHON_EXE": "%H/cb/bin/python"},
    "active": {"CONDA_PREFIX": "%H/cb/envs/w", "CONDA_DEFAULT_ENV": "w", "CONDA_SHLVL": "2", "PATH": "%H/cb/envs/w/bin:%H/cb/condabin:%P"},
    "active-base": {"CONDA_PREFIX": "%H/cb", "CONDA_DEFAULT_ENV": "base", "CONDA_SHLVL": "1", "PATH": "%H/cb/bin:%H/cb/condabin:%P"},
    "active-loose": {"CONDA_PREFIX": "%H/loose", "CONDA_DEFAULT_ENV": "loose", "CONDA_SHLVL": "1", "PATH": "%H/loose/bin:%P"},
    "active-gone": {"CONDA_PREFIX": "%H/gone", "CONDA_DEFAULT_ENV": "gone"},
    "two": {"CONDA_PREFIX": "%H/cb/envs/w", "CONDA_DEFAULT_ENV": "w", "MAMBA_ROOT_PREFIX": "%H/cb2", "PATH": "%H/cb/envs/w/bin:%P"},
    "on-path": {"PATH": "%H/p.conda:%P"}, "mamba-on-path": {"PATH": "%H/p.mamba:%P"}, "conda-fails": {"PATH": "%H/p.fails:%H/p.mamba:%P"}, "conda-lies": {"PATH": "%H/p.lies:%H/p.mamba:%P"},
    "exe": {"CONDA_EXE": "%H/cb/bin/conda"}, "mexe": {"MAMBA_EXE": "%H/cb/bin/conda"},
    "loose-on-path": {"CONDA_PREFIX": "%H/loose", "CONDA_DEFAULT_ENV": "loose", "PATH": "%H/loose/bin:%H/p.conda:%P"},
}
ROLES = ("a", "b", "ab")


class Place:
    def __init__(self, top: pathlib.Path) -> None:
        self.home, self.project = top / "home", top / "proj"
        self.root = self.home / ".local/share/agent-sandbox/conda"
        self.system = (str(top / "system/usr/bin"), str(top / "system/bin"))  # with nothing in it: a conda of the host's that runs the tests is none of theirs
        for d in self.system:
            pathlib.Path(d).mkdir(parents=True)
        self.own = pathlib.Path(conda.own_env(str(self.root), "x", str(self.project))).parent
        for d in ("cb/envs/w", "cb/envs/x", "cb2/envs/x", "loose", "cl/.env", str(self.own / "x"), str(self.root / "envs/old"), str(self.root / "envs/other-0/x"), str(self.project / ".env")):
            (self.home / d / "conda-meta").mkdir(parents=True)
        for d in ("cb/envs/bare", "cb/condabin", str(self.own / "bare"), str(self.project / "noenv"), ".config/agent-sandbox"):
            (self.home / d).mkdir(parents=True)
        for p, says in (("p.conda/conda", "echo %H/cb"), ("p.mamba/mamba", "echo %H/cb2"), ("p.fails/conda", "exit 1"), ("p.lies/conda", "echo /nonexistent"), ("cb/bin/conda", "echo %H/cb"), ("cb/bin/python", "exit 1")):
            f = self.home / p
            f.parent.mkdir(exist_ok=True)
            f.write_text('#!/bin/sh\n[ "$*" = "info --base" ] || exit 9\n%s\n' % self.filled(says))
            f.chmod(0o755)
        self.installed = self.home / ".config/agent-sandbox/conda"

    def filled(self, text: str) -> str:
        return text.replace("%P", ":".join(self.system)).replace("%H", str(self.home))

    def environ(self, kind: str = "none", **asb: str) -> dict[str, str]:
        """The shell's, for a host of the KIND; ASB's own variables by the end of their names."""
        env = {"HOME": "%H", "PATH": "%P", **KINDS[kind], **{"AGENT_SANDBOX_" + k: v for k, v in asb.items()}}
        return {k: self.filled(v) for k, v in env.items()}

    def reach(self, file: str | None = None, *words: str, role: str = "a", kind: str = "none", environ: dict[str, str] | None = None, **asb: str) -> reach.Reach:
        """For the line of WORDS and an agent, under FILE, the project's in force, or None."""
        env = self.environ(kind, **asb) if environ is None else environ
        x = line.read([*map(self.filled, words), "claude"], line.Host("asb", env, lambda w: w == "claude", lambda f: True, list))
        return reach.reach(x, None if file is None else policy.read(self.filled(file)).for_role(role), env, str(self.project))
