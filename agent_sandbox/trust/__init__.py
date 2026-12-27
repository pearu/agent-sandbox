"""The approval of a project's .agent-sandbox and its review (#504, Stage 4c)."""

from __future__ import annotations

import functools
import os
from collections.abc import Mapping

from .. import core
from ..core import contract, files
from ..core.contract import Contract
from ..core.external import profile
from . import review
from .notes import Facts


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`review HOW PROJECT PROFILES INVOKED CHOSEN WORD...`, for the engine (_as_review): HOW, `trust`, `launch` or `check`; PROFILES,
    the profiles' directory; INVOKED, the name asb was called by; CHOSEN, the profile that the line
    chose, or empty; among the WORDs, `all`, the whole review; `inside`, inside a sandbox; `yes`, --yes; and
    `links`, the links' questions follow."""
    how, project, profiles, invoked, chosen, *words = argv
    home = environ["HOME"]
    f = Facts(project, home, core.state_dir(environ), _contracts(profiles, home, environ), functools.partial(profile.said, environ),
              invoked, chosen, "inside" in words)
    whole = "all" in words
    return review.check(f, environ, whole) if how == "check" else review.trust(f, environ, whole, launching=how == "launch", yes="yes" in words, links="links" in words)


def _contracts(profiles: str, home: str, environ: Mapping[str, str]) -> dict[str, Contract]:
    """Each installed profile's, by its name; no note needs its table of versions."""
    out = {}
    for name in files.installed(profiles):
        directory = os.path.join(profiles, name)
        try:
            text = core.read_text(directory + "/agent-sandbox")
        except OSError:
            text = ""
        out[name] = contract.read(name, directory, text, "", home, environ)
    return out
