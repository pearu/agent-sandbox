"""--init's writes in the project, through core.files: every path was checked before
anything was written (checks.paths); each write checks again for a symbolic link planted
since, which stops the run there (2), said in --init's words."""

from __future__ import annotations

from collections.abc import Mapping

from ..core import Refused, files


class Writer:
    proj: str
    environ: Mapping[str, str]
    wrote: bool  # .agent-sandbox, or a file the review reads, changed

    def __init__(self, proj: str, environ: Mapping[str, str]) -> None:
        self.proj, self.environ = proj, environ
        self.wrote = False

    def nolink(self, rel: str) -> None:
        """No component of PROJ/REL is a symbolic link; else said, 2 (_init_nolink)."""
        link = files.first_link(self.proj, rel)
        if link is not None:
            raise Refused(2, "--init: %s became a symbolic link while --init ran: stopped before writing %s; remove the link and run --init again" % (
                link, rel.rstrip("/") or rel))

    def mkdir(self, rel: str) -> None:
        self.nolink(rel)
        files.deprecated_mkdir_p(self.proj + "/" + rel)

    def put(self, rel: str, data: str) -> None:
        self.nolink(rel)
        files.put(self.proj + "/" + rel, data)

    def dotfile(self, text: str) -> None:
        """.agent-sandbox's new text (_as_dotfile_write)."""
        files.deprecated_write_checked(self.proj + "/.agent-sandbox", text, self.environ)
        self.wrote = True
