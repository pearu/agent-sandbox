"""Whose conda a sandbox gets (#504, Stage 5a): the host's own, or asb's, a micromamba and a conda root that install.sh places. For a launch and --check, for --init, and for --roles.

THE FIRST WORD COUNTS: one that is given for the line (--init's --conda-base), AGENT_SANDBOX_CONDA_BASE, the project's file, the answer that install.sh keeps in ~/.config/agent-sandbox/conda. With
none, it is the host's where the host has a conda, else asb's.

AN ENVIRONMENT BY ITS NAME is BASE/envs/NAME under the host's, which every project shares; under asb's root it is in a directory of the project's own, so that two projects' environments of one name are two."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from typing import NamedTuple

from . import Refused, read_text, sha256_text, tilde
from .external import conda
from .policy import SECTIONS

VARIABLE = "AGENT_SANDBOX_CONDA_BASE"
HOST, OWN = "host", "sandbox"  # the words for them
LONGEST = 255  # bytes: the placeholder that conda's packages are built with for the prefix, which an install writes over in their files


class Conda(NamedTuple):
    """asb's OWN or the host's; WHY, what said so; the HOST's base, or "" where it has none; asb's ROOT, and the directory of its micromamba, the TOOL; and what is SAID on the way."""

    own: bool
    why: str
    host: str
    root: str
    tool: str
    said: tuple[str, ...] = ()

    @property
    def base(self) -> str:
        """What holds its environments, or ""."""
        return self.root if self.own else self.host

    def env(self, name: str, project: str) -> str:
        """The prefix that NAME has in PROJECT, there or not; "" under a host's that has no base."""
        return own_env(self.root, name, project) if self.own else self.host and "%s/envs/%s" % (self.host, name)


def own_env(root: str, name: str, project: str) -> str:
    """That of NAME under asb's ROOT: PROJECT's directory there is its name made plain, cut short, and a part of its path's digest."""
    return "%s/envs/%s-%s/%s" % (root, re.sub("[^A-Za-z0-9._-]", "-", os.path.basename(project))[:32], sha256_text(project)[:12], name)


def placed(environ: Mapping[str, str]) -> tuple[str, str]:
    """asb's root, and the directory of its micromamba, where install.sh places them."""
    home = environ.get("AGENT_SANDBOX_HOME") or environ["HOME"] + "/.local/share/agent-sandbox"
    return home + "/conda", home + "/micromamba/bin"


def active(environ: Mapping[str, str]) -> str:
    """The environment that is active in the shell, and is there; or ""."""
    prefix = environ.get("CONDA_PREFIX", "")
    return prefix if os.path.isdir(prefix) else ""


def host(environ: Mapping[str, str]) -> str:
    """The base of the host's conda, by the first sign that holds: a variable that names it, the active environment's place, and what conda itself says, or mamba; "": none."""
    for variable in ("MAMBA_ROOT_PREFIX", "CONDA_ROOT_PREFIX"):
        if os.path.isdir(environ.get(variable, "")):
            return environ[variable]
    python, shell = environ.get("CONDA_PYTHON_EXE", ""), environ.get("CONDA_PREFIX", "")
    if _runs(python):
        return os.path.dirname(os.path.dirname(python))
    above, envs, name = shell.rpartition("/envs/")
    if envs and name:
        return above
    if active(environ) and os.path.isdir(shell + "/envs"):
        return shell
    named = environ.get("CONDA_EXE", "")
    return next((b for program in (*([named] if _runs(named) else []), "conda", "mamba") if os.path.isdir(b := conda.base(program, environ))), "")


def _runs(path: str) -> bool:
    return os.path.isabs(path) and os.access(path, os.X_OK)


def asked(environ: Mapping[str, str]) -> str:
    """The word of the variable, or "". Refused: it is none."""
    words, by = SECTIONS["conda"].keys["base"].words, environ.get(VARIABLE, "")
    if by and by not in words:
        raise Refused(2, "%s='%s' is none of %s" % (VARIABLE, by, ", ".join(words)))
    return by


def whose(environ: Mapping[str, str], file: str = "", given: tuple[str, str] = ("", "")) -> Conda:
    """The conda that applies, by the word that is GIVEN for the line and where, the variable, that of the project's FILE and install.sh's. Refused: the variable has a word that is none."""
    by, words = asked(environ), SECTIONS["conda"].keys["base"].words
    kept, there = tilde(environ["HOME"] + "/.config/agent-sandbox/conda", environ["HOME"]), host(environ)
    installed, said = _installed(environ["HOME"]), []
    if installed and installed not in words:
        said.append("%s: conda base '%s' is neither host nor sandbox; ignoring it" % (kept, installed))
        installed = ""
    word, why = next(((w, where) for w, where in (given, (by, VARIABLE), (file, "[conda] base"), (installed, kept)) if w), ("", ""))
    has = bool(there or active(environ) or any(_runs(environ.get(v, "")) for v in ("CONDA_EXE", "MAMBA_EXE")))
    if not word:
        word, why = (HOST, "default: this host has conda") if has else (OWN, "default: no conda on this host")
    elif word == HOST and not has:
        said.append("%s says host, but this host has no conda (MAMBA_ROOT_PREFIX, CONDA_ROOT_PREFIX, an active env, CONDA_EXE, conda on PATH): agent-sandbox's micromamba is used" % why)
        word, why = OWN, why + ", but no conda on this host"
    return Conda(word == OWN, why, there, *placed(environ), tuple(said))


def _installed(home: str) -> str:
    try:
        return read_text(home + "/.config/agent-sandbox/conda").strip()
    except OSError:
        return ""


def fits(prefix: str, what: str) -> None:
    """Refused: PREFIX is too long for conda's packages. Any base's, any prefix's, there or not: micromamba installs under a longer one and says nothing, and the binaries break. WHAT names it, for the refusal."""
    n = len(os.fsencode(prefix))
    if n > LONGEST:
        raise Refused(1, "%s: the conda prefix %s is %d bytes, longer than %d: conda packages' binaries are relocated through a %d-byte placeholder, so binaries installed there would break -- "
                         "use a shorter path, or ask for the feature at https://github.com/pearu/agent-sandbox/issues" % (what, prefix, n, LONGEST, LONGEST))
