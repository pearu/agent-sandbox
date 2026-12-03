"""The dot-file as one document (#504, T67): each line read once, as the launch's parser
reads it (the engine's _as_dotfile_parse), so that a file the bash wrote, or a user
edited, reads in Python as it reads at a launch.

A line is the text between two newlines, as `read -r` takes it: a CR, a byte that is not
UTF-8 (kept as a surrogate, core.ENC/ERRS) and a last line with no newline all stay the
line's own text. Each line knows its number in the file read, for a message. The
parser's reading of a line, taken from _as_dotfile_parse:
- a NUL is dropped (bash's `read` drops it); the text keeps it;
- the comment is everything from the first `#` (`${line%%#*}`), wherever it stands; its
  text, the blanks around it gone, is the line's `comment`;
- the blanks around what is left go: [[:space:]] in the C locale (text.SPACE), a CR at
  the line's end among them, so a CRLF file reads as the LF one does. In a UTF-8 locale
  bash's class has the Unicode spaces too (U+3000): a named difference, every Python
  reader's before this one;
- nothing left: a blank line, or a comment when the line had a `#`;
- `[...]` left: a header, its name the text inside with every blank gone; a role suffix
  is the name's part after its first `:` (`[conda:x-*]` is `conda` for `x-*`). A header
  opens a section whatever its name: `[]` and `[ ]` (an unknown section "" to the launch)
  close the one above;
- anything else: an item of the section above it; one above every header is the
  preamble's, a section with no header and the name "".
What the launch then makes of a section's name (an unknown one said and skipped, a suffix
a section does not take) is its rule, not the text's, and is not read here.

--init reads one thing more than a launch: a commented-out header, `# [conda]` as --init
writes one (the comment is `# ` then a header), is a section to it -- the user's to
uncomment -- and to no launch. Such a comment line is `shadowed`, and carries the
header's name."""

from __future__ import annotations

import dataclasses
import enum
from collections.abc import Iterable, Iterator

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
    read (from 1); the parser's reading of it."""

    text: str
    number: int
    kind: Kind
    norm: str  # no comment, no blanks around: what the parser matches ("": blank, comment)
    name: str  # a header's section name, `conda:x-*`, or a commented-out header's
    shadowed: bool  # a comment that is a commented-out header, as --init reads it
    comment: str  # the comment's text, after its `#`, no blanks around ("": none, or empty)

    @classmethod
    def read(cls, text: str, number: int) -> Line:
        x = text.replace("\0", "")
        before, _, after = x.partition("#")
        norm, comment = before.strip(SPACE), after.strip(SPACE)
        if not norm:
            h = Line.read(x[2:], number) if x.startswith("# ") else None
            if h is not None and h.kind is Kind.HEADER:
                return cls(text, number, Kind.COMMENT, "", h.name, True, comment)
            return cls(text, number, Kind.COMMENT if "#" in x else Kind.BLANK, "", "", False, comment)
        if len(norm) >= 2 and norm[0] == "[" and norm[-1] == "]":
            return cls(text, number, Kind.HEADER, norm, _squash(norm[1:-1]), False, comment)
        return cls(text, number, Kind.ITEM, norm, "", False, comment)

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

    def opens(self, commented: bool) -> bool:
        """Does the line open a section: a header; with COMMENTED, a commented-out header
        too? Its name is the section's."""
        return self.kind is Kind.HEADER or (commented and self.shadowed)


@dataclasses.dataclass(frozen=True, slots=True)
class Section:
    """The lines [AT, END) of a section: its header's line AT, NAME, and whether that
    header is commented out. The preamble, the lines above every header, is the section
    with no header: AT -1, NAME ""."""

    at: int
    end: int
    name: str
    commented: bool

    @property
    def base(self) -> str:
        """The name without its role suffix (`conda`)."""
        return self.name.partition(":")[0]

    @property
    def glob(self) -> str:
        """The role suffix (`x-*`), `*` for none."""
        _, sep, g = self.name.partition(":")
        return g if sep else "*"

    def body(self) -> range:
        """The indices of its lines, its header's not among them."""
        return range(self.at + 1, self.end)


class Document:
    """The file's text as lines, each read once. text() gives back the text read (a
    property of the reading, which nothing depends on: the writer's format is its own)."""

    lines: tuple[Line, ...]
    newline: bool  # the text ends in a newline (an empty text: True, nothing to end)

    def __init__(self, lines: Iterable[Line], newline: bool) -> None:
        self.lines, self.newline = tuple(lines), newline

    @classmethod
    def parse(cls, text: str) -> Document:
        parts = text.split("\n")
        newline = parts[-1] == ""
        if newline:
            parts.pop()
        return cls((Line.read(x, n) for n, x in enumerate(parts, 1)), newline)

    def text(self) -> str:
        out = "\n".join(x.text for x in self.lines)
        return out + "\n" if self.lines and self.newline else out

    def sections(self, commented: bool = False) -> list[Section]:
        """The preamble, then each section in order, each to the next one's header;
        COMMENTED: a commented-out header opens one too (--init's reading), else it is a
        comment of the section above (the launch's)."""
        heads = [i for i, x in enumerate(self.lines) if x.opens(commented)]
        ends = heads + [len(self.lines)]
        pre = Section(-1, ends[0], "", False)
        return [pre] + [Section(i, e, self.lines[i].name, self.lines[i].shadowed) for i, e in zip(heads, ends[1:])]

    def items(self, commented: bool = False) -> Iterator[tuple[int, Section, Line]]:
        """(INDEX, SECTION, LINE) of each item, in order, SECTION the one it is in."""
        for s in self.sections(commented):
            for i in s.body():
                if self.lines[i].kind is Kind.ITEM:
                    yield i, s, self.lines[i]
