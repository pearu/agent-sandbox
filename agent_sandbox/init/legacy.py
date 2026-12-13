"""The legacy layer (T68's L1, T81): --init's readings of the file that its marks, the `#
---- written by` / `added by asb --init MODEL ----` lines, and files from before them call
for. Each piece says when it goes. Since T83, Completion is gone and Drop removes by name;
what reads the marks is here.

A model's sections are attributed by name (envs._owned, rerun.owns); which models --init
has run in the project is the record's (.asb/init.models, init/record.py), filled here from
the marks."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

from ..core import Refused, syntax
from ..core.document import Document, Kind, Line
from . import plan
from .template import Template
from .record import name_of


def numbered(doc: Document) -> Iterator[Line]:
    """Every line of DOC but its blank ones, in the document's order: each section's lead,
    header, @owner lines and body (the file's order, but an @owner line a hand put lower in
    its section, read first). Not by the lines' numbers: an edited document (writes.compose)
    holds lines an edit made, whose numbers are their own text's (T83). For the readers
    that read the file's lines as they stand, an old --init's blocks (rerun.old_blocks,
    T68's L3), the marks, and the stale environment lines. Goes with them."""
    for s in doc.sections:
        yield from s.lead
        if s.header is not None:
            yield s.header
        yield from s.owner
        yield from (x for x in s.body if isinstance(x, Line))


def marked(doc: Document) -> list[str]:
    """The models DOC's marks name, as each mark has it (a path, or a name), in order. Goes
    at A.4, which drops the marks (T68's Q-a) once the record has them."""
    return [m for x in numbered(doc) if x.kind is Kind.COMMENT and (m := syntax.mark_model(x.text)) is not None]


def region_suffixes(doc: Document, model: str, here: str) -> list[str]:
    """The role suffixes of the sections in model MODEL's marked regions (every mark naming
    it, by record.name_of against HERE, the run's directory), in order, once each, but
    `default` and `*`: a model's role patterns where its template is not found (fill).
    Goes at A.4."""
    mb, on, out = name_of(model, here), False, []
    for x in numbered(doc):
        if (m := syntax.mark_model(x.text)) is not None:
            on = name_of(m, here) == mb
        elif on and x.kind is Kind.HEADER:
            _, sep, g = x.name.partition(":")
            if sep and g not in ("default", "*") and g not in out:
                out.append(g)
    return out


def fill(doc: Document, models_dir: str, here: str) -> list[tuple[str, tuple[str, ...], bool]]:
    """(NAME, PATTERNS, TOLD) of each model DOC's marks name, once each, in order: the
    record's first filling (T81, the ruling of 456), at each run that writes until A.4,
    whose first write runs it once more before it drops the marks. NAME is the model's
    name (record.name_of, against HERE, the run's directory); PATTERNS its template's role patterns (shared=False, the setup role included)
    when the model is found -- a path's `agent-sandbox`, else the one in MODELS_DIR --
    else the suffixes of its region's sections; TOLD is False when neither tells (no
    patterns: the model is recorded by its name alone)."""
    out: list[tuple[str, tuple[str, ...], bool]] = []
    seen: set[str] = set()
    for m in marked(doc):
        mb = name_of(m, here)
        if mb in seen:
            continue
        seen.add(mb)
        path = (m if "/" in m else models_dir + "/" + m) + "/agent-sandbox"
        pats: list[str] = []
        if os.path.isfile(path):
            try:
                tpl = Template(mb, path, False)
                tpl.parse()
                pats = [p for p in plan.role_patterns(tpl) if p != "default"]
            except (Refused, OSError):
                pats = []
        if not pats:
            pats = region_suffixes(doc, m, here)
        out.append((mb, tuple(pats), bool(pats)))
    return out


def from_before_marks(tpl: Template, sufs: list[str], marks: list[str], has: Callable[[str], bool], header: Callable[[str, str], str]) -> bool:
    """A file from before the marks (no mark, no record), the model's own when it has a
    section of one of the model's single or launch-named roles: today's heuristic, kept for
    a file with neither marks nor a record (T81, the ruling of 456). TPL: the model's
    template; SUFS and MARKS: the file's (rerun.read_file); HAS: whether the file has the
    section a header line heads; HEADER: a template's header rendered for a role. Goes when
    no project can still have a file from before the marks without a record: the user's
    choice, at Stage 4 at the earliest; after A.4 it is also what a fresh clone (no
    record: .asb/ is git-ignored) falls back to."""
    return not marks and bool(sufs) and any(
        rn and rn != "default" and rk != "multi" and has(header(head, rn))
        for head in tpl.heads for rn, rk in [syntax.role_of(head)])


def stale_env_lines(doc: Document) -> list[tuple[int, str]]:
    """(NUMBER, TEXT) of each comment line of DOC, as read, that an older --init wrote for
    an environment it did not have: a commented-out [conda...] header, or a line naming
    ENVPATH (T68's L2, Q-b). T83(b): --init writes none, and reads none as a section; with
    an environment, the run names them, stale, and writes nothing on their account. Goes
    when no project can still have a file an --init before T83(b) wrote without an
    environment (the user's choice)."""
    out = []
    for x in numbered(doc):
        t = x.edged
        h = Line.read(t.lstrip("#"))  # the comment's text, read as a line: a header, uncommented
        if x.kind is Kind.COMMENT and x.number and ((h.kind is Kind.HEADER and h.name.partition(":")[0] == "conda") or "ENVPATH" in t):
            out.append((x.number, t))
    return out
