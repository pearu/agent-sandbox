"""The record of the models --init has run in this project (T81; T68's rulings, the user's
decision of 450): .asb/init.models, one line per model -- its basename, as the marks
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
import pathlib
from collections.abc import Iterable

from .. import core
from ..core import Refused, text as T

PATH = ".asb/init.models"
_HEAD = "# asb --init's record of the models run in this project (.asb/init.models): each model, then its role patterns\n"


def name_of(model: str) -> str:
    """A model's name, by which the record and the marks keep it: the last component of
    MODEL as typed or written (pathlib's: `x/` and `x/.` are `x`); `.` for one that names
    the current directory (`./`), which has none."""
    return pathlib.PurePath(model).name or "."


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
            if "/" in name:
                why = "a model's name has no '/'"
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

    def has(self, model: str) -> bool:
        """Does the record name the model MODEL (as given: compared by its basename)?"""
        return name_of(model) in self.names()

    def others(self, model: str) -> list[tuple[str, tuple[str, ...]]]:
        """The models but MODEL (by its basename), each with its patterns."""
        mb = name_of(model)
        return [(n, p) for n, p in self.models if n != mb]

    def adding(self, name: str, pats: Iterable[str]) -> Record:
        """With NAME's line PATS: in its place when it has one, else at the end."""
        line = (name, tuple(pats))
        if name in self.names():
            return Record(tuple(line if n == name else (n, p) for n, p in self.models))
        return Record(self.models + (line,))

    def text(self) -> str:
        """The record's text, as --init writes it."""
        return _HEAD + "".join(" ".join((n,) + p) + "\n" for n, p in self.models)
