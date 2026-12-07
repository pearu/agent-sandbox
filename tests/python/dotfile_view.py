"""The tests' view of .agent-sandbox as the parser reads it (T83): since --init writes the
file in its own layout (core/document.py's writer: items indented, a blank line between
sections), a test asks for an item or compares two files by what they say, not by where
a line stands -- as tests/helpers/init.bash's has_item and dot_equal do for the bats."""

from agent_sandbox.core.document import Document, Kind, Line


def has_item(text, section, item):
    """Has TEXT's section SECTION (its name, `conda:x-*`; "" for the preamble) the item
    ITEM (as the parser reads it: no comment, the blanks around it gone)?"""
    want = Line.read(item).norm
    return any(s.name == section and any(x.norm == want for x in s.items()) for s in Document.parse(text).sections)


def items(text, section):
    """The items of TEXT's section SECTION, as the parser reads them, in order."""
    return [x.norm for s in Document.parse(text).sections if s.name == section for x in s.items()]


def meaning(text):
    """TEXT as the parser reads it: each header's name, item and comment line, in order
    (blank lines, the layout and @owner lines aside)."""
    out = []
    for raw in text.split("\n"):
        x = Line.read(raw)
        if x.kind is Kind.BLANK or (x.kind is Kind.ITEM and x.is_owner):
            continue
        out.append((x.kind.value, x.name if x.kind is Kind.HEADER else x.norm or x.comment, x.comment))
    return out


def dot_equal(a, b):
    """Do the texts A and B say the same, whatever their layout?"""
    return meaning(a) == meaning(b)
