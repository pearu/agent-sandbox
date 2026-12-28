"""The approval of a project's .agent-sandbox and its review (#504, Stage 4c)."""

from __future__ import annotations

import functools
from collections.abc import Mapping

from .. import core
from ..core import conda, profiles
from ..core.external import profile
from . import review
from .notes import Facts


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`review HOW PROJECT PROFILES INVOKED CHOSEN WORD...`, for the engine (_as_review): HOW, `trust`, `launch` or `check`; PROFILES,
    the profiles' directory; INVOKED, the name asb was called by; CHOSEN, the profile that the line
    chose, or empty; among the WORDs, `all`, the whole review; `inside`, inside a sandbox; `yes`, --yes, or `yes=DIGEST`, for that content alone; and
    `links`, the links' questions follow."""
    how, project, directory, invoked, chosen, *words = argv
    home = environ["HOME"]
    f = Facts(project, home, core.state_dir(environ), conda.placed(environ)[0], {n: profiles.contract_of(directory, n, environ) for n in profiles.names(directory)}, functools.partial(profile.said, environ),
              invoked, chosen, "inside" in words)
    whole = "all" in words
    only = next((w.removeprefix("yes=") for w in words if w.startswith("yes=")), None)
    return review.check(f, environ, whole) if how == "check" else review.trust(f, environ, whole, launching=how == "launch", yes="yes" in words, links="links" in words, only=only)
