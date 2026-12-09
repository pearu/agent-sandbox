"""--init's writes in the project, through core.files: every path was checked before
anything was written (checks.paths); each write checks again for a symbolic link planted
since, which stops the run there (2), said in --init's words. Each records whether it
changed the project (Writer.changed), for the one handler's words (init.main, T85)."""

from __future__ import annotations

import os
import pathlib
from collections.abc import Mapping

from .. import core
from ..core import Refused, files


def in_project(proj: pathlib.Path, rel: str) -> pathlib.Path:
    """PROJ/REL, a path a model or the file names, kept in the project when REL is
    absolute, as the bash's "$proj/$rel" kept it (PROJ//ABS): `proj / rel` alone would be
    REL itself. A model's own paths never reach it absolute or with a `..` (refused before
    any write: plan.outputs, #522); an absolute one still comes from the file, or is a
    numbered role's environment prefix outside a clone, which --init does not write."""
    return proj / rel.lstrip("/")


class Writer:
    proj: pathlib.Path
    environ: Mapping[str, str]
    wrote: bool  # .agent-sandbox, or a file the review reads, changed
    # a change in the project (or an environment's directory) that stays: set where the
    # write may have begun, so a failure past it is "stopped partway" (T85). --no-env's
    # moves set nothing while they can be put back (noenv.move, put_back).
    changed: bool

    def __init__(self, proj: pathlib.Path, environ: Mapping[str, str]) -> None:
        self.proj, self.environ = proj, environ
        self.wrote = False
        self.changed = False

    def nolink(self, rel: str) -> None:
        """No component of PROJ/REL is a symbolic link; else said, 2 (_init_nolink)."""
        link = files.first_link(str(self.proj), rel)
        if link is not None:
            raise Refused(2, "--init: %s became a symbolic link while --init ran: stopped before writing %s; remove the link and run --init again" % (
                link, rel.rstrip("/") or rel))

    def makedirs(self, path: str) -> None:
        """PATH, a directory, made with its parents; a change from the moment it was not
        there (a failure may have made a parent)."""
        if not os.path.isdir(path):
            self.changed = True
        os.makedirs(path, exist_ok=True)

    def mkdir(self, rel: str) -> None:
        self.nolink(rel)
        self.makedirs(str(in_project(self.proj, rel)))

    def put(self, rel: str, data: str) -> None:
        self.nolink(rel)
        path = str(in_project(self.proj, rel))
        if not os.path.isdir(os.path.dirname(path)):
            self.changed = True  # put makes its directory
        if files.put(path, data):
            self.changed = True

    def rm(self, rel: str) -> None:
        """REL removed (files.rm); a change once it is gone."""
        path = in_project(self.proj, rel)
        there = os.path.lexists(path)
        try:
            files.rm(str(path))
        finally:
            if there and not os.path.lexists(path):
                self.changed = True

    def chmod(self, rel: str, mode: int) -> None:
        os.chmod(in_project(self.proj, rel), mode)
        self.changed = True

    def dotfile(self, text: str) -> None:
        """.agent-sandbox's new text (_as_dotfile_write), one kind of line end throughout
        (core.one_line_end, #534): CRLF when the text has a CRLF line end anywhere. A
        change once the write has begun -- its first byte in place, or a new file renamed
        into place -- and not before: a failure before it has written nothing (T86)."""
        files.deprecated_write_checked(str(self.proj / ".agent-sandbox"), core.one_line_end(text), self.environ, self._begun)
        self.wrote = True

    def _begun(self) -> None:
        self.changed = True
