"""The record of the models --init has run in this project (T81; T68's rulings, the user's
decision of 450): .asb/init.models, one line per model -- its name (name_of), as the marks
compare a model, then its role patterns (shared=False: the setup role included), blank-
separated; a line beginning with `#` is a comment. With it, attribution by section name
keeps the refusal of two models with one role pattern (rerun.overlap), and a re-run knows
the model ran here (rerun.Existing.inmodel).

--init alone reads it, once, beside .agent-sandbox (Run._read, a checked read), and writes
it through its Writer last, at a run that writes .agent-sandbox (writes.dotfile_changes);
a refused run, and one that changes nothing, write none. Until A.4 each such run fills it
from the marks (legacy.fill). Under .asb/, which git ignores, it is the working copy's, as
.asb/init.sums is: a project cloned elsewhere has none -- until A.4 the marks fill it
again; after A.4 a fresh clone falls back to legacy.from_before_marks."""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Iterable, Mapping

from .. import core
from ..core import Refused, text as T

PATH = ".asb/init.models"
_HEAD = "# asb --init's record of the models run in this project (.asb/init.models): each model, then its role patterns\n"


def run_dir(environ: Mapping[str, str], cwd: str) -> str:
    """The run's directory as the shell names it (`pwd`): $PWD when it names the same
    directory as CWD (the process's, os.getcwd(): its device and inode), else CWD -- so a
    directory reached through a link is named by the link, as the user typed it (T88)."""
    pwd = environ.get("PWD", "")
    try:
        if pwd.startswith("/") and os.path.samefile(pwd, cwd):
            return pwd
    except OSError:
        pass
    return cwd


def name_of(model: str, here: str) -> str:
    """A model's name, by which the record and the marks keep it: the last component of
    MODEL, as typed or written, made absolute against HERE (run_dir) and normalised
    lexically (T88: P1's rulings 525, 526) -- `./`, `x/.` and `x/..` name the directory
    they lead to, never `.` or `..`; `/` for one that normalises to the root."""
    return os.path.basename(os.path.normpath(os.path.join(here, model))) or "/"


@dataclasses.dataclass(frozen=True)
class Record:
    """MODELS: (NAME, PATTERNS) of each model, in the record's order."""

    models: tuple[tuple[str, tuple[str, ...]], ...] = ()

    @classmethod
    def parse(cls, text: str) -> Record:
        """The record's TEXT as read; a line that is no model's, or names one twice,
        refused (2), by its number, before anything is written."""
        out: list[tuple[str, tuple[str, ...]]] = []
        for no, line in enumerate(core.lines(text), 1):
            x = line.strip(T.SPACE)
            if not x or x.startswith("#"):
                continue
            name, *pats = x.split()
            why = ""
            if "/" in name and name != "/":
                why = "a model's name has no '/' (but `/`, the root's)"
            elif any("#" in p for p in pats):
                why = "a role pattern has no '#'"
            elif any(n == name for n, _ in out):
                why = "model '%s' has a line already" % name
            if why:
                raise Refused(2, "--init: %s, line %d: %r is no model's line (%s: a model's name, then its role patterns, blank-separated); nothing was written -- correct the line or remove it, then run --init again" % (
                    PATH, no, x, why))
            out.append((name, tuple(pats)))
        return cls(tuple(out))

    def names(self) -> list[str]:
        return [n for n, _ in self.models]

    def has(self, name: str) -> bool:
        """Does the record name the model named NAME (name_of)?"""
        return name in self.names()

    def others(self, name: str) -> list[tuple[str, tuple[str, ...]]]:
        """The models but the one named NAME, each with its patterns."""
        return [(n, p) for n, p in self.models if n != name]

    def resolving(self, model: str, name: str) -> Record:
        """With a line written before T88 for MODEL, as typed, renamed NAME (its name_of),
        in its place: a recorded `.` or `..` (the basename of a path ending in one) is the
        model's whose typed path ends so, when the record has no NAME line already (P1's
        rulings 525, 526). The run's record write writes it so; a run that writes nothing
        leaves the file, read so again next time."""
        old = model.rstrip("/").rsplit("/", 1)[-1]  # coreutils' basename, but of `/`
        if old not in (".", "..") or old not in self.names() or name in self.names():
            return self
        return Record(tuple((name if n == old else n, p) for n, p in self.models))

    def adding(self, name: str, pats: Iterable[str]) -> Record:
        """With NAME's line PATS: in its place when it has one, else at the end."""
        line = (name, tuple(pats))
        if name in self.names():
            return Record(tuple(line if n == name else (n, p) for n, p in self.models))
        return Record(self.models + (line,))

    def text(self) -> str:
        """The record's text, as --init writes it."""
        return _HEAD + "".join(" ".join((n,) + p) + "\n" for n, p in self.models)
