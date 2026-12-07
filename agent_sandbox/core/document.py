"""The dot-file as one document (#504, T67, T68): each line read once, as the launch's
parser reads it (the engine's _as_dotfile_parse), into a structure of sections; and the
one writer of its text, which lays the file out canonically.

THE LINES. A line is the text between two newlines, as `read -r` takes it: a CR, a byte
that is not UTF-8 (kept as a surrogate, core.ENC/ERRS) and a last line with no newline all
stay the line's own text. Each line knows its number in the file read, for a message (0: a
line an edit made). The parser's reading of a line, taken from _as_dotfile_parse:
- a NUL is dropped (bash's `read` drops it); the text keeps it;
- the comment is everything from the first `#` (`${line%%#*}`), wherever it stands; its
  text, the blanks around it gone, is the line's `comment`;
- the blanks around what is left go: [[:space:]] in the C locale (text.SPACE), a CR at
  the line's end among them, so a CRLF file reads as the LF one does. In a UTF-8 locale
  bash's class has the Unicode spaces too (U+3000): a named difference, every Python
  reader's, which goes with bash's reader (Stages 4, 5a);
- nothing left: a blank line, or a comment when the line had a `#`;
- `[...]` left: a header, its name the text inside with every blank gone; a role suffix
  is the name's part after its first `:` (`[conda:x-*]` is `conda` for `x-*`). A header
  opens a section whatever its name: `[]` and `[ ]` (an unknown section "" to the launch)
  close the one above;
- anything else: an item of the section above it; one above every header is the
  preamble's, the section with no header.
What the launch then makes of a section's name (an unknown one said and skipped, a suffix
a section does not take) is its rule, not the text's, and is not read here.

A DIRECTIVE, `@owner = MODEL` (T69): in a section with a name, an item whose name -- after
the `@`, before any `=`, its blanks gone -- is `owner` is about its section, and none of
its items: it is the section's `owner`, as bash skips it (_as_dotfile_directive_name). In
the preamble, or under `[]` or `[ ]`, it is an item, as it is to bash. --init writes one in
each section it adds, for the review alone; the approval removes it.

--init reads one thing more than a launch, until A.4 (T68's Q3) removes it: a
commented-out header, `# [conda]` as --init writes one without an environment, blanks
before it or not (the writer indents a section's comment lines), is `shadowed`, and
carries the header's name.

THE STRUCTURE. The preamble, then each section in order: its LEAD, the run of comment lines
just above its header that follows an empty line (or, for the first header, the file's
start); its HEADER; its OWNER, the @owner lines; its BODY, its items and comment lines in
order, a run of blank lines inside it one GAP, the blank lines at its edges gone. A
comment line that is no lead is its section's, in its place: a commented-out item stays
where it is.

THE WRITER, Document.text(): the preamble at column 0; then each section, one empty line
before it, its lead and header at column 0, its owner lines and body each after a tab, a
gap one empty line; each line's own text between its edges, so an item's inline comment and
the gap before it stay as written; every line ending in the file's kind of line end
(core.line_end: CRLF when the file read had one anywhere; a new document LF), the last one
too. It normalises the blanks at a line's edges, the blank lines, the line ends and the
final newline, and never changes an item's or a comment's text between its edges, nor the
order of sections or of lines: what bash reads of the file is what it read before.

EDITS are edits of the structure, by the Section and Line objects the document gave, never
by a line's index; each returns a new document or section."""

from __future__ import annotations

import dataclasses
import enum
from collections.abc import Iterable, Iterator

from . import line_end
from .text import SPACE


class Kind(enum.Enum):
    BLANK = "blank"
    COMMENT = "comment"
    HEADER = "header"
    ITEM = "item"


def _squash(x: str) -> str:
    """X with every blank gone (bash's `${x//[[:space:]]/}`)."""
    return "".join(c for c in x if c not in SPACE)


@dataclasses.dataclass(frozen=True, slots=True)
class Line:
    """One line: TEXT as its bytes are, without its newline, and its NUMBER in the file
    read (from 1; 0 for a line an edit made); the parser's reading of it."""

    text: str
    number: int
    kind: Kind
    norm: str  # no comment, no blanks around: what the parser matches ("": blank, comment)
    name: str  # a header's section name, `conda:x-*`, or a commented-out header's
    shadowed: bool  # a comment that is a commented-out header, as --init reads it
    comment: str  # the comment's text, after its `#`, no blanks around ("": none, or empty)
    bracket: bool  # NORM begins with `[`: a header, or an item that is one that does not close

    @classmethod
    def read(cls, text: str, number: int = 0) -> Line:
        x = text.replace("\0", "")
        before, _, after = x.partition("#")
        norm, comment = before.strip(SPACE), after.strip(SPACE)
        if not norm:
            # its blanks before the `# ` aside: the writer indents a section's comment lines (T83)
            y = x.lstrip(SPACE)
            h = Line.read(y[2:], number) if y.startswith("# ") else None
            if h is not None and h.kind is Kind.HEADER:
                return cls(text, number, Kind.COMMENT, "", h.name, True, comment, False)
            return cls(text, number, Kind.COMMENT if "#" in x else Kind.BLANK, "", "", False, comment, False)
        if norm[0] == "[":
            if len(norm) >= 2 and norm[-1] == "]":
                return cls(text, number, Kind.HEADER, norm, _squash(norm[1:-1]), False, comment, True)
            return cls(text, number, Kind.ITEM, norm, "", False, comment, True)
        return cls(text, number, Kind.ITEM, norm, "", False, comment, False)

    @property
    def key(self) -> str:
        """An item's key, `KEY = VALUE`'s KEY with every blank gone (_as_dotfile_kv's ck);
        "" for none: a line with no `=`, or not an item."""
        k, sep, _ = self.norm.partition("=")
        return _squash(k) if sep and self.kind is Kind.ITEM else ""

    @property
    def value(self) -> str:
        """An item's VALUE, the blanks around it gone (_as_dotfile_kv's cv)."""
        return self.norm.partition("=")[2].strip(SPACE)

    @property
    def is_owner(self) -> bool:
        """Is it an @owner line: an item `@` + a name `owner` (before any `=`, its blanks
        gone, as _as_dotfile_directive_name reads it)? A directive in a section with a name."""
        return self.kind is Kind.ITEM and self.norm[:1] == "@" and _squash(self.norm[1:].partition("=")[0]) == "owner"

    @property
    def edged(self) -> str:
        """The text between its edges: what the writer writes of it."""
        return self.text.strip(SPACE)


class _Gap:
    """A run of blank lines inside a body: one empty line written."""

    def __repr__(self) -> str:
        return "GAP"


GAP = _Gap()


@dataclasses.dataclass(frozen=True, slots=True)
class Section:
    """A section: its NAME (the preamble's ""), its HEADER (the preamble: None), its LEAD
    (the comment lines just above the header), its OWNER (the @owner lines: --init's mark
    of the model that added it, for the review), its BODY (items and comment lines, GAP for
    a run of blank lines)."""

    name: str
    header: Line | None
    lead: tuple[Line, ...] = ()
    owner: tuple[Line, ...] = ()
    body: tuple[Line | _Gap, ...] = ()

    @classmethod
    def new(cls, name: str, items: Iterable[str] = (), owner: str | None = None, lead: Iterable[str] = ()) -> Section:
        """Section [NAME] with ITEMS, each a line's text; OWNER, the model whose --init adds
        it (None: no @owner line); LEAD, comment lines above it."""
        head = Line.read("[%s]" % name)
        if head.kind is not Kind.HEADER or head.name != name or not name:
            raise ValueError("not a section's name: %r" % name)
        own = () if owner is None else (Line.read("@owner = " + owner),)
        s = cls(name, head, tuple(_comment(x) for x in lead), own)
        for x in items:
            s = s.adding(x)
        return s

    @property
    def base(self) -> str:
        """The name without its role suffix (`conda`)."""
        return self.name.partition(":")[0]

    @property
    def glob(self) -> str:
        """The role suffix (`x-*`), `*` for none."""
        _, sep, g = self.name.partition(":")
        return g if sep else "*"

    def items(self) -> Iterator[Line]:
        """Its items, in order: no comment, no @owner line."""
        return (x for x in self.body if isinstance(x, Line) and x.kind is Kind.ITEM)

    def adding(self, text: str, after: Line | None = None) -> Section:
        """With the item TEXT added after its last item, before the comments that end it
        (as --apply places a line); after its header when it has none. AFTER, one of its
        items: right after that one instead (--init's base beside the prefix, T57)."""
        x = _item(text)
        if self.header is not None and x.is_owner:
            raise ValueError("an @owner line is the section's owner, not an item: %r" % text)
        if after is not None:
            hit = [i + 1 for i, y in enumerate(self.body) if y is after]
            if not hit:
                raise ValueError("not an item of [%s]: %r" % (self.name, after.text))
            at = hit[0]
        else:
            at = max((i + 1 for i, y in enumerate(self.body) if isinstance(y, Line) and y.kind is Kind.ITEM), default=0)
        return dataclasses.replace(self, body=self.body[:at] + (x,) + self.body[at:])

    def changing(self, item: Line, text: str) -> Section:
        """With ITEM's text TEXT; its inline comment kept unless TEXT has one of its own."""
        y = _item(text)
        if y.is_owner and self.header is not None:
            raise ValueError("an @owner line is the section's owner, not an item: %r" % text)
        if item.comment and "#" not in text:
            y = _item("%s  # %s" % (text.strip(SPACE), item.comment))
        hit = [i for i, z in enumerate(self.body) if z is item]
        if not hit:
            raise ValueError("not an item of [%s]: %r" % (self.name, item.text))
        i = hit[0]
        return dataclasses.replace(self, body=self.body[:i] + (y,) + self.body[i + 1:])

    def owned(self, model: str) -> Section:
        """With one @owner line, MODEL's, in place of those it has."""
        return dataclasses.replace(self, owner=(Line.read("@owner = " + model),))

    def without_lines(self, lines: Iterable[Line]) -> Section:
        """Without LINES (Line objects of its lead or body, by identity): a comment, or an
        item; a run of blank lines left between two others is one GAP, none at an edge."""
        gone = [x for x in lines]

        def kept(xs: Iterable[Line | _Gap]) -> list[Line | _Gap]:
            out: list[Line | _Gap] = []
            for x in xs:
                if any(x is g for g in gone) or (x is GAP and (not out or out[-1] is GAP)):
                    continue
                out.append(x)
            while out and out[-1] is GAP:
                out.pop()
            return out

        lead = tuple(x for x in self.lead if not any(x is g for g in gone))
        return dataclasses.replace(self, lead=lead, body=tuple(kept(self.body)))


def _item(text: str) -> Line:
    x = Line.read(text)
    if "\n" in text or x.kind is not Kind.ITEM:
        raise ValueError("not an item's line: %r" % text)
    return x


def _comment(text: str) -> Line:
    x = Line.read(text)
    if "\n" in text or x.kind is not Kind.COMMENT:
        raise ValueError("not a comment line: %r" % text)
    return x


@dataclasses.dataclass(frozen=True, slots=True)
class Problem:
    """A LINE of the file, and WHAT is wrong with it as the reader of a file edited by
    hand sees it (not the launch's rules: those of sections and keys)."""

    line: Line
    what: str


class Document:
    """The file as SECTIONS, the preamble first, and its kind of line end (CRLF: True)."""

    sections: tuple[Section, ...]
    crlf: bool

    def __init__(self, sections: Iterable[Section], crlf: bool = False) -> None:
        self.sections, self.crlf = tuple(sections), crlf
        if not self.sections or self.sections[0].header is not None:
            raise ValueError("a document's first section is its preamble")

    @classmethod
    def parse(cls, text: str) -> Document:
        parts = text.split("\n")
        if parts[-1] == "":
            parts.pop()
        cur = _Open("", None, [], [], [])
        done: list[Section] = []
        for n, t in enumerate(parts, 1):
            x = Line.read(t, n)
            if x.kind is Kind.HEADER:
                lead = cur.take_lead(not done)
                done.append(cur.close())
                cur = _Open(x.name, x, lead, [], [])
            elif x.kind is Kind.BLANK:
                if not cur.body or cur.body[-1] is not GAP:
                    cur.body.append(GAP)
            elif x.is_owner and cur.name:
                cur.owner.append(x)
            else:
                cur.body.append(x)
        done.append(cur.close())
        return cls(done, line_end(text) == "\r\n")

    @classmethod
    def new(cls) -> Document:
        """An empty document: a new file's, LF."""
        return cls([Section("", None)])

    def text(self) -> str:
        """THE WRITER: the file's text, laid out (the module's docstring)."""
        out: list[str] = []
        for s in self.sections:
            if s.header is None:
                out += ["" if isinstance(x, _Gap) else x.edged for x in s.body]
                continue
            if out:
                out.append("")
            out += [x.edged for x in s.lead]
            out.append(s.header.edged)
            out += ["\t" + x.edged for x in s.owner]
            out += ["" if isinstance(x, _Gap) else "\t" + x.edged for x in s.body]
        end = "\r\n" if self.crlf else "\n"
        return "".join(x + end for x in out)

    def items(self) -> Iterator[tuple[Section, Line]]:
        """(SECTION, ITEM) of each item, in order, SECTION the one it is in."""
        for s in self.sections:
            for x in s.items():
                yield s, x

    def adding(self, *sections: Section) -> Document:
        """With SECTIONS appended, in order."""
        if any(s.header is None for s in sections):
            raise ValueError("a preamble is not a section to add")
        return Document(self.sections + sections, self.crlf)

    def without(self, *sections: Section, keep: Iterable[Section] = ()) -> Document:
        """Without SECTIONS, each with its lead, but for those in KEEP (the caller's rule:
        a lead that is not the template's own): a kept lead stays, above the next section
        left, before its own lead; with none after it, at the end of the section before."""
        if any(s.header is None for s in sections):
            raise ValueError("the preamble is not a section to remove")
        gone = [s for s in sections if not any(s is t for t in self.sections)]
        if gone:
            raise ValueError("not a section of the document: [%s]" % gone[0].name)
        kept = tuple(keep)
        out: list[Section] = []
        held: tuple[Line, ...] = ()
        for s in self.sections:
            if any(s is t for t in sections):
                if any(s is t for t in kept):
                    held += s.lead
                continue
            if held:
                s = dataclasses.replace(s, lead=held + s.lead)
                held = ()
            out.append(s)
        if held:
            out[-1] = dataclasses.replace(out[-1], body=out[-1].body + ((GAP,) if out[-1].body else ()) + held)
        return Document(out, self.crlf)

    def replacing(self, old: Section, new: Section) -> Document:
        """With NEW in OLD's place."""
        if (old.header is None) != (new.header is None):
            raise ValueError("the preamble is replaced by a preamble only")
        hit = [i for i, s in enumerate(self.sections) if s is old]
        if not hit:
            raise ValueError("not a section of the document: [%s]" % old.name)
        i = hit[0]
        return Document(self.sections[:i] + (new,) + self.sections[i + 1:], self.crlf)

    def problems(self) -> list[Problem]:
        """What the reader of a file edited by hand sees wrong in it, by line: an item that
        begins with `[` (a header that does not close, or text after its `]`), an item
        above every header, an @owner line where it is no directive (the preamble, `[]`,
        `[ ]`), a second @owner line in a section. Not the launch's rules (sections, keys),
        and not an @owner line's value, which nothing reads."""
        out: list[Problem] = []
        for s in self.sections:
            out += [Problem(x, "a second @owner line in [%s]" % s.name) for x in s.owner[1:]]
            for x in s.items():
                if x.is_owner:
                    out.append(Problem(x, "an @owner line is a directive only in a section with a name: here it is an item, %s" % (
                        "above every header" if s.header is None else "of [%s]" % s.header.norm[1:-1].strip(SPACE))))
                elif x.bracket:
                    out.append(Problem(x, "a line that begins with '[' and is no header (a header is `[NAME]`, the whole line): it is an item %s" % (
                        "above every header" if s.header is None else "of [%s]" % s.name)))
                elif s.header is None:
                    out.append(Problem(x, "an item above every header, of no section"))
        return sorted(out, key=lambda p: p.line.number)


def _is_comment(x: Line | _Gap) -> bool:
    return isinstance(x, Line) and x.kind is Kind.COMMENT


@dataclasses.dataclass
class _Open:
    """A section being read (Document.parse)."""

    name: str
    header: Line | None
    lead: list[Line]
    owner: list[Line]
    body: list[Line | _Gap]

    def take_lead(self, first: bool) -> list[Line]:
        """The comment lines that end the body and follow a gap (or, in the preamble FIRST,
        begin it): the next header's lead, taken from this body."""
        b = self.body
        j = len(b)
        while j > 0 and _is_comment(b[j - 1]):
            j -= 1
        if j == len(b) or not ((j > 0 and b[j - 1] is GAP) or (j == 0 and first)):
            return []
        lead = [x for x in b[j:] if isinstance(x, Line)]
        del b[j:]
        return lead

    def close(self) -> Section:
        while self.body and self.body[-1] is GAP:
            self.body.pop()
        while self.body and self.body[0] is GAP:
            self.body.pop(0)
        return Section(self.name, self.header, tuple(self.lead), tuple(self.owner), tuple(self.body))
