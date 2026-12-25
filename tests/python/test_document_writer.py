"""The dot-file's one writer, Document.text() (core.document), #504 T68: its layout, and
that every bash reader of .agent-sandbox reads what it writes as it read the file before.
On T67's corpus (dotfile_corpus: real files --init wrote, mutated as a hand or an editor
leaves them; a failure names the file, BASE.MUTATION), the shipped templates and a file
with a line in every section kind; in the C locale and a UTF-8 one; LF and CRLF; with an
@owner line in every section, as --init will add them."""

import dataclasses
import collections
import os
import subprocess

import pytest

import dotfile_corpus
from conftest import ROOT

from agent_sandbox.core import ENC, ERRS
from agent_sandbox.core.document import GAP, Document, Kind, Line, Section
from agent_sandbox.core.text import BLANKS

ENGINE = os.path.join(ROOT, "agent-sandbox")

# every section kind the parser knows, as _as_dotfile_parse dispatches them (T69's list),
# role-suffixed ones and a profile's among them
KINDS = ["allow", "deny", "share-memory", "env", "ssh", "permissions", "remote:r1", "connect", "conda", "net",
         "gpu", "seccomp", "sandbox", "overlay", "briefing", "serve", "agent", "claude", "allow:x", "env:x",
         "conda:x-*", "connect:x-1", "permissions:x"]
EVERY_KIND = "".join("[%s]\nkey%d = value\n" % (k, i) for i, k in enumerate(KINDS))


def _text(raw):
    return raw.decode(ENC, ERRS)


@pytest.fixture(scope="module")
def inputs(corpus):
    """Every input text, by name: the corpus, the shipped templates and examples, the file
    with every section kind."""
    out = {n: _text(b) for n, b in corpus.items()}
    for rel in ("models/roles/agent-sandbox", "models/github/agent-sandbox", "models/market/agent-sandbox",
                "docs/agent-sandbox.example"):
        with open(os.path.join(ROOT, rel), "rb") as fh:
            out["tree:" + rel] = _text(fh.read())
    out["every-kind"] = EVERY_KIND
    out["every-kind.crlf"] = EVERY_KIND.replace("\n", "\r\n")
    return out


def _owned(doc, model="roles"):
    """DOC with an @owner line of MODEL in each section with a name, as --init adds them."""
    for s in doc.sections:
        if s.name:
            doc = doc.replacing(s, s.owned(model))
    return doc


def _variants(text):
    """What the writer makes of TEXT: as read (the file's kind of line end), as CRLF, and
    with @owner lines."""
    doc = Document.parse(text)
    return {"written": doc.text(), "crlf": Document(doc.sections, True).text(), "owned": _owned(doc).text()}


@pytest.mark.parametrize("locale", ["C", "C.UTF-8"])
def test_bash_reads_what_the_writer_writes_as_it_read_the_file(inputs, tmp_path, locale):
    # the launch's parser, which --check, --trust's notes and the conda-base query read
    # through: the sequence of (section, line) of every item it reads, in its order (a
    # later key wins), the file before and each writing of it; and the document's own
    # reading of what it wrote, as a multiset (bash files role lines apart, after)
    names = sorted(inputs)
    texts = {}
    for n in names:
        texts[(n, "in")] = inputs[n]
        for v, t in _variants(inputs[n]).items():
            texts[(n, v)] = t
    keys = sorted(texts)
    paths = []
    for i, k in enumerate(keys):
        p = tmp_path / str(i)
        p.write_bytes(texts[k].encode(ENC, ERRS))
        paths.append(str(p))
    got = dict(zip(keys, dotfile_corpus.bash_items(paths, locale)))
    bad = [(n, v) for n in names for v in ("written", "crlf", "owned") if got[(n, v)] != got[(n, "in")]]
    assert not bad
    doc = [(n, v) for n in names for v in ("written", "crlf", "owned")
           if collections.Counter((s.name, x.norm) for s, x in Document.parse(texts[(n, v)]).items()) != collections.Counter(got[(n, v)])]
    assert not doc
    assert len(names) > 300


def _content(text):
    """What the writer never changes: each header's name and each item's norm, in order;
    the @owner lines aside."""
    return [y for s in Document.parse(text).sections
            for y in ([("H", s.name)] if s.header else []) + [("I", x.norm) for x in s.items()]]


def test_the_writer_changes_no_items_text_and_no_order(inputs):
    # the guarantee (inbox 408): read, write, read again -- the same headers and items,
    # in the same order; so Q1's conversion is formatting alone
    bad = [n for n, t in inputs.items() if _content(Document.parse(t).text()) != _content(t)]
    assert not bad


def test_a_writer_that_touches_an_items_text_fails_the_guarantee(inputs, monkeypatch):
    # the mutant: one blank more inside every item with a `=`
    edged = Line.edged

    def mutant(self):
        x = edged.fget(self)
        return x.replace("=", " =", 1) if self.kind is Kind.ITEM else x

    monkeypatch.setattr(Line, "edged", property(mutant))
    caught = [n for n, t in inputs.items() if _content(Document.parse(t).text()) != _content(t)]
    assert len(caught) > 300


def test_writing_what_the_writer_wrote_changes_nothing(inputs):
    bad = [n for n, t in inputs.items() if Document.parse(w := Document.parse(t).text()).text() != w]
    assert not bad


def test_every_line_it_writes_ends_in_the_files_kind_of_line_end(inputs):
    # #534: CRLF when the file read had one anywhere, else LF; one kind throughout, the
    # last line ended too
    bad = []
    for n, t in inputs.items():
        w = Document.parse(t).text()
        if not w:
            continue
        lines = w.split("\n")[:-1]
        crlf = "\r\n" in t
        if not w.endswith("\n") or any(x.endswith("\r") != crlf for x in lines):
            bad.append(n)
    assert not bad
    assert Document.new().adding(Section.new("allow", ["a.example"])).text() == "[allow]\n\ta.example\n"


def test_it_writes_no_blank_at_a_lines_edge_but_the_indentation(inputs):
    # the layout's blanks are a tab and the line end; those of the file's own lines' edges,
    # U+3000 among them (T95), are gone
    edge = BLANKS
    bad = []
    for n, t in inputs.items():
        for x in Document.parse(t).text().split("\n"):
            x = x.removesuffix("\r").removeprefix("\t")
            if x and (x[0] in edge or x[-1] in edge):
                bad.append((n, x))
    assert not bad


def test_an_ideographic_space_is_a_blank_at_an_edge_and_text_inside():
    # at a line's edges a blank as any other, which the layout drops; between, the item's own
    # text (the user's word of 561)
    assert Document.parse("[a]\n\u3000x = 1\u30002\u3000\n").text() == "[a]\n\tx = 1\u30002\n"


def test_the_layout():
    text = "\n".join([
        "  # the file's head  ",
        "",
        "",
        "[allow]   # hosts",
        "  a.example   # one",
        "@owner = roles",
        "",
        "",
        "  # b.example",
        "c.example\t",
        "",
        "# about net",
        "[net]",
        "mode = strict",
        "#off = 1",
        "[conda:x-*]",
        "",
    ])
    assert Document.parse(text).text() == "\n".join([
        "# the file's head",
        "",
        "[allow]   # hosts",
        "\t@owner = roles",
        "\ta.example   # one",
        "",
        "\t# b.example",
        "\tc.example",
        "",
        "# about net",
        "[net]",
        "\tmode = strict",
        "\t#off = 1",
        "",
        "[conda:x-*]",
        "",
    ])


def test_an_empty_file_is_written_empty_and_one_with_no_header_at_column_0():
    assert Document.parse("").text() == "" and Document.new().text() == ""
    assert Document.parse("# only\n\n x = 1").text() == "# only\n\nx = 1\n"


# ---- the other bash readers, on the writer's layout ---------------------------------------


def _bash(script, *args):
    """SCRIPT run with the engine sourced, ARGS its $1...: (STATUS, STDOUT, STDERR), the
    output decoded as it is (no newline translated)."""
    p = subprocess.run(["bash", "-c", 'source "$1"; shift; ' + script, "bash", ENGINE, *args],
                       capture_output=True, env={"LC_ALL": "C", "PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    return p.returncode, _text(p.stdout), _text(p.stderr)


def test_the_approvals_removal_of_owner_lines_reads_them_indented(corpus, tmp_path):
    # _as_trust_owner_text: every @owner line the writer wrote, and nothing else
    for n in ("roles.as-written", "roles+github.crlf"):
        doc = Document.parse(_text(corpus[n]))
        # the files --init writes carry @owner lines (T83): the plain text is without them
        plain, owned = Document([dataclasses.replace(s, owner=()) for s in doc.sections], doc.crlf).text(), _owned(doc).text()
        (tmp_path / "f").write_bytes(owned.encode(ENC, ERRS))
        _, out, _ = _bash('_as_trust_owner_text "$1"; printf "%s\\n" "$_to_n"; printf "%s" "$_to_text"', str(tmp_path / "f"))
        count, _, rest = out.partition("\n")
        assert int(count) == sum(1 for s in doc.sections if s.name) > 20, n
        assert rest == plain, n


def test_the_conda_base_lister_reads_base_lines_indented(tmp_path):
    # _as_init_conda_base's own awk, on its refusal path: two bases for one name
    doc = Document.new().adding(Section.new("conda:x-*", ["prefix = /e", "base = host"], "m"),
                                Section.new("conda:y-*", ["prefix = /e", "base = sandbox"], "m"))
    (tmp_path / "f").write_text(doc.text())
    st, _, err = _bash('_as_conda_mode() { _conda_mode="$1"; }; _as_init_conda_base "$1" m e x-1 y-1', str(tmp_path / "f"))
    assert st == 2
    assert "line 4, in [conda:x-*]: base = host" in err and "line 9, in [conda:y-*]: base = sandbox" in err


def test_apply_adds_to_the_layout_and_the_next_write_lays_its_lines_out(tmp_path):
    # --apply (_as_apply) on a file the writer wrote: its line goes after the section's
    # last item, unindented, before the comments that end it; a new section after an
    # empty line. The document reads them in their sections, and the writer indents them.
    doc = Document.parse("[allow]\n@owner = roles\ngithub.com\n# a trailing note\n\n# the lead of [net]\n[net]\n@owner = roles\nmode = strict\n")
    for crlf in (False, True):
        d = tmp_path / str(crlf)
        d.mkdir()
        (d / ".agent-sandbox").write_bytes(Document(doc.sections, crlf).text().encode())
        # (the review stubbed: --init's _ap_noreview went with the `apply` query, T83(c))
        st, _, err = _bash("_as_inside_sandbox() { return 1; }; _as_trust_review() { return 0; }; profile_dir= invoked=asb; "
                           "_as_apply \"$1\" '[allow]' example.org && _as_apply \"$1\" '[deny]' bad.example", str(d))
        assert st == 0, err
        got = (d / ".agent-sandbox").read_bytes().decode()
        end = "\r\n" if crlf else "\n"
        assert got == end.join(["[allow]", "\t@owner = roles", "\tgithub.com", "example.org", "\t# a trailing note", "",
                                "# the lead of [net]", "[net]", "\t@owner = roles", "\tmode = strict", "",
                                "[deny]", "bad.example", ""])
        read = Document.parse(got)
        assert [(s.name, x.norm) for s, x in read.items()] == [
            ("allow", "github.com"), ("allow", "example.org"), ("net", "mode = strict"), ("deny", "bad.example")]
        assert read.text() == end.join(["[allow]", "\t@owner = roles", "\tgithub.com", "\texample.org", "\t# a trailing note", "",
                                        "# the lead of [net]", "[net]", "\t@owner = roles", "\tmode = strict", "",
                                        "[deny]", "\tbad.example", ""])


# ---- the edits ------------------------------------------------------------------------------


def test_a_new_section_has_its_header_its_owner_first_and_its_lead():
    s = Section.new("connect:x-1", [".asb/a/ = read-write  # its own"], "roles", ["# ---- x"])
    assert Document.new().adding(s).text() == "# ---- x\n[connect:x-1]\n\t@owner = roles\n\t.asb/a/ = read-write  # its own\n"
    for bad in ("", "a b", "a#b", "a\nb"):
        with pytest.raises(ValueError):
            Section.new(bad)
    with pytest.raises(ValueError):
        Section.new("a", lead=["not a comment"])


def test_an_item_is_added_after_the_last_item_before_the_comments_that_end_the_section():
    doc = Document.parse("[a]\n# first\nx = 1\n\n# c\n[b]\n# only a note\n")
    a, b = doc.sections[1], doc.sections[2]
    doc = doc.replacing(a, a.adding("y = 2")).replacing(b, b.adding("z = 3"))
    assert doc.text() == "[a]\n\t# first\n\tx = 1\n\ty = 2\n\n# c\n[b]\n\tz = 3\n\t# only a note\n"
    for bad in ("", "# c", "[x]", "a\nb", "@owner = m"):
        with pytest.raises(ValueError):
            a.adding(bad)


def test_an_item_changed_keeps_its_comment_unless_it_brings_its_own():
    doc = Document.parse("[conda:x]\nprefix = /a   # the env\nbase = host\n")
    s = doc.sections[1]
    p, b = list(s.items())
    s2 = s.changing(p, "prefix = /b").changing(b, "base = sandbox # now")
    assert doc.replacing(s, s2).text() == "[conda:x]\n\tprefix = /b  # the env\n\tbase = sandbox # now\n"
    with pytest.raises(ValueError):
        s.changing(Line.read("x = 1"), "x = 2")  # not this section's item
    with pytest.raises(ValueError):
        s.changing(p, "@owner = m")


def test_a_section_removed_goes_with_its_lead_and_the_others_stay_as_they_were():
    doc = Document.parse("[a]\nx = 1\n\n# about b\n[b]\ny = 2\n\n# about c\n[c]\nz = 3\n")
    assert doc.without(doc.sections[2]).text() == "[a]\n\tx = 1\n\n# about c\n[c]\n\tz = 3\n"
    with pytest.raises(ValueError):
        doc.without(doc.sections[0])
    with pytest.raises(ValueError):
        doc.without(Section.new("b"))


def test_a_section_removed_leaves_a_lead_the_caller_keeps():
    # step 1's rule (Drop): a lead goes with its section only when it is the template's;
    # a user's note stays, above the next section left, or at the end when none is
    doc = Document.parse("[a]\nx = 1\n\n# my note\n[b]\ny = 2\n\n# about c\n[c]\nz = 3\n")
    b, c = doc.sections[2], doc.sections[3]
    out = doc.without(b, keep=[b])
    assert out.text() == "[a]\n\tx = 1\n\n# my note\n# about c\n[c]\n\tz = 3\n"
    assert Document.parse(out.text()).text() == out.text()
    out = doc.without(b, c, keep=[b, c])
    assert out.text() == "[a]\n\tx = 1\n\n\t# my note\n\t# about c\n"
    assert Document.parse(out.text()).text() == out.text()
    assert doc.without(b, keep=[c]).text() == doc.without(b).text()


def test_a_section_replaced_or_owned_keeps_its_place():
    doc = Document.parse("[a]\n@owner = x\n@owner = y\nk = 1\n[b]\n")
    a = doc.sections[1]
    assert doc.replacing(a, a.owned("roles")).text() == "[a]\n\t@owner = roles\n\tk = 1\n\n[b]\n"
    with pytest.raises(ValueError):
        doc.replacing(doc.sections[0], a)
    with pytest.raises(ValueError):
        doc.replacing(Section.new("a"), a)


def test_edits_keep_the_files_kind_of_line_end_and_a_new_document_is_lf():
    doc = Document.parse("[a]\r\nx = 1\r\n")
    assert doc.adding(Section.new("b", ["y = 2"])).text() == "[a]\r\n\tx = 1\r\n\r\n[b]\r\n\ty = 2\r\n"
    assert not Document.new().crlf
    with pytest.raises(ValueError):
        Document([Section.new("a")])
    assert GAP is not None
