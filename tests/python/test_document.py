"""The dot-file document (core.document), #504 T67, T68: the reader of the dot-files the
bash wrote and users edit, and its structure. On the corpus (dotfile_corpus: real files
mutated, a fixed seed), every line read as bash's own parser reads it; each reading the
parser has, on its single lines; the sections, their leads, owners and bodies; the
problems a hand-edited file shows. A failure names the corpus file, BASE.MUTATION. The
writer's own tests: test_document_writer.py."""

import collections

import pytest

import dotfile_corpus

from agent_sandbox.core import ENC, ERRS
from agent_sandbox.core.document import GAP, Document, Kind, Line


def _text(raw):
    return raw.decode(ENC, ERRS)


# ---- the document ---------------------------------------------------------------------


def test_every_line_is_read_as_bashs_parser_reads_it(corpus, tmp_path):
    # bash files a role-suffixed [allow], [conda]... line apart, so the items are
    # compared as a multiset; a NUL bash's `read` drops, and so does the reading
    names = sorted(corpus)
    paths = []
    for n in names:
        (tmp_path / n).write_bytes(corpus[n])
        paths.append(str(tmp_path / n))
    got = dotfile_corpus.bash_items(paths)
    assert len(got) == len(names) > 300
    bad = []
    for n, b in zip(names, got):
        d = [(s.name, x.norm) for s, x in Document.parse(_text(corpus[n])).items()]
        if collections.Counter(b) != collections.Counter(d):
            bad.append(n)
    assert not bad


@pytest.mark.parametrize("line, kind, norm, name, comment", [
    ("", Kind.BLANK, "", "", ""),
    (" \t\r", Kind.BLANK, "", "", ""),
    ("# a note", Kind.COMMENT, "", "", "a note"),
    ("x = 1 # a note", Kind.ITEM, "x = 1", "", "a note"),
    ("[conda]", Kind.HEADER, "[conda]", "conda", ""),
    ("[conda]\r", Kind.HEADER, "[conda]", "conda", ""),
    (" [ conda : x-* ] # a note", Kind.HEADER, "[ conda : x-* ]", "conda:x-*", "a note"),
    ("\v[conda]\f", Kind.HEADER, "[conda]", "conda", ""),
    ("[conda\r:x-1]", Kind.HEADER, "[conda\r:x-1]", "conda:x-1", ""),
    ("[conda]x", Kind.ITEM, "[conda]x", "", ""),
    ("[co#nda]", Kind.ITEM, "[co", "", "nda]"),
    ("[]", Kind.HEADER, "[]", "", ""),
    ("[ ]", Kind.HEADER, "[ ]", "", ""),
    ("[", Kind.ITEM, "[", "", ""),
    ("#[conda]", Kind.COMMENT, "", "", "[conda]"),
    ("#x[conda]", Kind.COMMENT, "", "", "x[conda]"),
    ("#\t[conda]", Kind.COMMENT, "", "", "[conda]"),
    ("# [conda]x", Kind.COMMENT, "", "", "[conda]x"),
    ("# x", Kind.COMMENT, "", "", "x"),
    ("a\0b = 1", Kind.ITEM, "ab = 1", "", ""),
])
def test_a_line_is_read_as_the_parser_reads_it(line, kind, norm, name, comment):
    x = Line.read(line, 7)
    assert (x.text, x.number, x.kind, x.norm, x.name, x.comment) == (line, 7, kind, norm, name, comment)


@pytest.mark.parametrize("line, kind, norm, name, comment", [
    ("\u3000[conda]", Kind.HEADER, "[conda]", "conda", ""),
    ("[\u2003con\u3000da\u1680]\u205f", Kind.HEADER, "[\u2003con\u3000da\u1680]", "conda", ""),
    ("\u2028x = 1\u3000# \u3000c", Kind.ITEM, "x = 1", "", "c"),
    ("\u3000", Kind.BLANK, "", "", ""),
    # the no-break ones, and what str.strip takes besides, are text
    ("\xa0x\u202f", Kind.ITEM, "\xa0x\u202f", "", ""),
    ("\u2007x", Kind.ITEM, "\u2007x", "", ""),
    ("\x85x\x1c", Kind.ITEM, "\x85x\x1c", "", ""),
])
def test_a_blank_that_is_not_ascii_is_a_blank_in_every_locale(line, kind, norm, name, comment):
    # bash's in a UTF-8 locale (the user's word of 561)
    x = Line.read(line, 7)
    assert (x.kind, x.norm, x.name, x.comment) == (kind, norm, name, comment)


def test_a_wide_blank_beside_the_equals_sign_is_no_part_of_the_key_or_the_value():
    x = Line.read("a\u3000b\u2003=\u3000c\u3000d\u2007")
    assert (x.key, x.value) == ("ab", "c\u3000d\u2007")


@pytest.mark.parametrize("line", ["# [conda:x-1]", "#  [conda] # c", "# []", "\t# [conda:x-1]"])
def test_a_commented_out_header_is_a_comment_with_no_name(line):
    # T83(b) (T68's Q3): as to a launch; --init read it as a section of its own (`shadowed`,
    # its name) until it stopped writing them -- that reading, and its rows above, retired
    x = Line.read(line, 7)
    assert (x.kind, x.norm, x.name) == (Kind.COMMENT, "", "")


def _lines(doc):
    """Every line the document holds, in the file's order: each section's lead, header,
    owner and body."""
    out = []
    for s in doc.sections:
        out += list(s.lead) + ([s.header] if s.header else []) + list(s.owner) + [x for x in s.body if x is not GAP]
    return out


def test_each_line_knows_its_number_in_the_file_read():
    doc = Document.parse("[a]\n\n# c\nk = v # d\n")
    assert [(x.number, x.kind, x.comment) for x in _lines(doc)] == [
        (1, Kind.HEADER, ""), (3, Kind.COMMENT, "c"), (4, Kind.ITEM, "d")]


def test_an_empty_header_closes_the_section_above_it():
    # `[]` and `[ ]` are headers to bash (an unknown section "", said and its lines
    # skipped): the lines after one are not the section above's
    doc = Document.parse("[conda]\nprefix = /a\n[]\nbase = host\n[ ]\nx = 1\n# []\ny = 2\n")
    assert [(s.name, s.header and s.header.number) for s in doc.sections] == [("", None), ("conda", 1), ("", 3), ("", 5)]
    assert [(s.name, x.number, x.key) for s, x in doc.items()] == [("conda", 2, "prefix"), ("", 4, "base"), ("", 6, "x"), ("", 8, "y")]


def test_a_key_and_a_value_are_the_parsers():
    x = Line.read("  pre fix\t=  /a b  # c", 1)
    assert (x.key, x.value, x.comment) == ("prefix", "/a b", "c")
    assert Line.read("no equals", 1).key == "" and Line.read("[a=b]", 1).key == ""


def test_a_commented_out_header_is_a_comment_line_of_the_section_above_it():
    # as to a launch (T83(b): --init's reading of it as a section, `shadowed`, retired)
    doc = Document.parse("[a]\nx = 1\n# [b]\ny = 2\n")
    assert [s.name for s in doc.sections] == ["", "a"]
    assert [(x.kind, x.name) for x in doc.sections[1].body] == [(Kind.ITEM, ""), (Kind.COMMENT, ""), (Kind.ITEM, "")]


def test_a_crlf_line_reads_as_the_lf_one_and_its_text_keeps_the_cr():
    # a CR at a line's end is a trailing blank to the parser
    x = Document.parse("[a]\r\nb = 1 # c\r\n").sections[1].body[0]
    assert (x.text, x.norm, x.key, x.value, x.comment) == ("b = 1 # c\r", "b = 1", "b", "1", "c")


# ---- the structure (T68) ----------------------------------------------------------------


def _shape(doc):
    """Each section as (NAME, LEAD, OWNER, BODY), each line by its edged text, GAP as "|"."""
    return [(s.name, [x.edged for x in s.lead], [x.edged for x in s.owner],
             ["|" if x is GAP else x.edged for x in s.body]) for s in doc.sections]


def test_a_comment_run_just_above_a_header_after_an_empty_line_is_its_lead():
    doc = Document.parse("# the file\n\n[a]\nx = 1\n\n# about b\n# more\n[b]\ny = 2\n")
    assert _shape(doc) == [("", [], [], ["# the file"]),
                           ("a", [], [], ["x = 1"]),
                           ("b", ["# about b", "# more"], [], ["y = 2"])]


def test_the_files_first_comments_are_the_first_headers_lead_when_nothing_parts_them():
    assert _shape(Document.parse("# head\n[a]\n")) == [("", [], [], []), ("a", ["# head"], [], [])]


def test_a_comment_with_no_empty_line_above_it_stays_in_its_section():
    # a commented-out item at a section's end (--init's `#devices` under [gpu:...]), and
    # a section's first lines when they are comments, are the section's own
    doc = Document.parse("[gpu:x]\nmode = on\n#devices = /dev/a\n[gpu:y]\n# off: z\n# one more\n[c]\n")
    assert _shape(doc)[1:] == [("gpu:x", [], [], ["mode = on", "#devices = /dev/a"]),
                               ("gpu:y", [], [], ["# off: z", "# one more"]),
                               ("c", [], [], [])]


def test_a_section_with_nothing_but_an_empty_line_gives_the_comments_after_it_to_the_next_header():
    doc = Document.parse("[a]\n\n# about b\n[b]\n")
    assert _shape(doc)[1:] == [("a", [], [], []), ("b", ["# about b"], [], [])]


def test_blank_lines_inside_a_body_are_one_gap_and_none_at_its_edges():
    doc = Document.parse("[a]\n\n\nx = 1\n\n \t\n# c\ny = 2\n\n\n")
    assert _shape(doc)[1] == ("a", [], [], ["x = 1", "|", "# c", "y = 2"])


def test_an_owner_line_is_its_sections_owner_and_none_of_its_items():
    # as _as_dotfile_directive_name reads it: the name, its blanks gone, before any `=`
    doc = Document.parse("[allow]\nhost.example\n @ own er=m # c\n@owner\n@ownerx = m\n@data/ = read-only\n")
    s = doc.sections[1]
    assert [x.edged for x in s.owner] == ["@ own er=m # c", "@owner"]
    assert [x.norm for x in s.items()] == ["host.example", "@ownerx = m", "@data/ = read-only"]
    assert s.owner[0].value == "m"


@pytest.mark.parametrize("text", ["@owner = m\n[a]\n", "[]\n@owner = m\n", "[ ]\n@owner = m\n"])
def test_an_owner_line_where_a_section_has_no_name_is_an_item_as_to_bash(text, tmp_path):
    doc = Document.parse(text)
    assert [x.norm for _, x in doc.items()] == ["@owner = m"] and not any(s.owner for s in doc.sections)
    (tmp_path / "f").write_text(text)
    assert [x for _, x in dotfile_corpus.bash_items([str(tmp_path / "f")])[0]] == ["@owner = m"]


def test_a_line_beginning_with_a_bracket_is_marked_so_a_header_or_not():
    assert [Line.read(x).bracket for x in ("[a]", "[a", "[a]x", " [", "a[b]", "# [a]", "")] == [
        True, True, True, True, False, False, False]


def test_the_problems_of_a_file_edited_by_hand_are_said_by_line():
    text = "\n".join([
        "stray = 1",          # 1 an item above every header
        "@owner = m",         # 2 no directive above every header
        "[conda:x-1",         # 3 a header that does not close: an item above every header
        "[allow]",            # 4
        "@owner = a",         # 5
        "@owner = b",         # 6 a second one
        "[permissions]x",     # 7 text after its `]`
        "ok.example",         # 8
        "[ ]",                # 9
        "@owner",             # 10 no directive under [ ]
        "[net]",              # 11
        "@owner",             # 12 a value is never read: no problem
        "",
    ])
    got = [(p.line.number, p.what) for p in Document.parse(text).problems()]
    assert [n for n, _ in got] == [1, 2, 3, 6, 7, 10]
    assert "above every header" in got[0][1] and "directive" in got[1][1] and "begins with '['" in got[2][1]
    assert "second @owner" in got[3][1] and "of [allow]" in got[4][1] and "of []" in got[5][1]


def test_a_well_formed_file_has_no_problems(corpus):
    for n in ("roles.as-written", "roles+github.as-written", "github-env.crlf"):
        assert Document.parse(_text(corpus[n])).problems() == [], n
