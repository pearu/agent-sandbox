"""The checks', the writes' and the report's readers on the document (T82, T66's A.3(c)):
each reads the file as the parser reads it, by section name and item -- the writes' and
the report's from one document of the file as written, read once after the run's writes
and once more after the engine's applies. Each behaviour change against main 4c077461 is
pinned here, by reader:
  checks._decls     an item's key as Line.key reads it (`.asb/a b = x` declares .asb/ab);
  writes._connect_rw  a header and an item as the parser reads them (` [connect:x]`,
                    an indented item); `[connect:x]junk` is no header; a section ends at
                    the next header, not at any line beginning with `[`; the value is
                    `read-write` exactly;
  writes._removed   the key as Line.key reads it;
  writes._shared    a header as the parser reads it (indented, blanks inside, any base);
                    `[connect:setup]junk` is no header;
  writes._conda_section  `\\vbase`, `ba se`, a CR inside a header;
  report._lacks     the keys as Line.key reads them, the file's and the model's;
  report's gh line  the key as Line.key reads it; the value `read-only` or `read-write`
                    exactly."""

import types

from agent_sandbox.core.document import Document
from agent_sandbox.init import checks, report, writes
from init_harness import Harness

import pytest


def _doc(text):
    return Document.parse(text)


def test_decls_reads_an_items_key_as_the_parser_does():
    # T83: the declared paths of the file as the run leaves it (writes.compose's document)
    got = checks._decls(_doc("[a]\n.asb/a b = x\n# .asb/commented = 1\n.asb/p/ = own  # c\n[x]\n  .asb/n/ = read-write\n.asb/c = 1\n"))
    assert got == [".asb/ab", ".asb/c", ".asb/n/", ".asb/p/"]


def test_connect_rw_reads_the_sections_by_name_and_their_items():
    doc = _doc(" [connect:x]\n  .asb/a/ = read-write\n.asb/b/ = read-writeish\n[not a header\n.asb/c/ = read-write\n"
               "[connect:x]junk\n.asb/d/ = read-write\n[y]\n.asb/e/ = read-write\n[ connect : x ]\n.asb/f/ = read-write  # c\n")
    # main: [] for ` [connect:x]`, .asb/b/ for its prefix match, and the range ended at `[not a header`
    assert writes._connect_rw(doc, "x") == [".asb/a/", ".asb/c/", ".asb/d/", ".asb/f/"]


def test_removed_keeps_a_path_another_item_declares_by_its_key(tmp_path, capfd):
    (tmp_path / ".asb/a b").mkdir(parents=True)
    run = types.SimpleNamespace(writer=None, proj=tmp_path, plan=types.SimpleNamespace(rminsts=[("x-2", "X2", "x", "2")], rmleft=[".asb/ab"]))
    (tmp_path / ".asb/ab").mkdir()
    writes._removed(run, _doc("[y]\n.asb/a b = read-write\n"))  # the parser's key: .asb/ab
    assert "left as they are" not in capfd.readouterr().err


@pytest.mark.parametrize("text, said", [
    ("  [connect:setup]\n", "[connect:setup]"),
    ("[ net : setup ]\n", "[net:setup]"),
    ("[x_y:setup]\n", "[x_y:setup]"),
    ("[connect:setup]junk\n", ""),
    ("# [connect:setup]\n", ""),
    ("[connect:gh-setup]\n", ""),  # its suffix is another role's
])
def test_the_left_over_setup_roles_sections_are_read_by_name(tmp_path, capfd, text, said):
    hs = Harness(tmp_path, capfd)
    (hs.h / "env/conda-meta").mkdir(parents=True)
    st, out = hs.init("roles --no-env")
    assert st == 0, out
    df = hs.p(".agent-sandbox")
    body = "".join(x for x in df.read_text().splitlines(True))
    # every setup section gone but the one this case writes
    kept, skip = [], False
    for x in body.splitlines(True):
        if x.startswith("["):
            skip = x.split("]", 1)[0].endswith(":setup")
        if not skip:
            kept.append(x)
    df.write_text("".join(kept) + text)
    st, out = hs.init("roles --shared-env %s" % (hs.h / "env"))
    hs.stop()
    assert st == 0, out
    if said:
        assert "has the setup role setup: a shared environment" in out and "(%s)" % said in out
    else:
        assert "has the setup role setup" not in out


def test_conda_section_reads_the_items_as_the_parser_does():
    doc = _doc("[conda:a]\nprefix = /p\n\vbase = host\n[conda:b]\npre fix = /p\nba se = sandbox\nbase =\n[conda\r:c]\nprefix = /p\n")
    assert writes._conda_section(doc, "[conda:a]") == (True, True, "host")
    assert writes._conda_section(doc, "[conda:b]") == (True, True, None)  # the last base empty: none
    assert writes._conda_section(doc, "[conda:c]") == (True, True, None)
    assert writes._conda_section(doc, "[conda:d]") == (False, False, None)


def test_lacks_reads_the_keys_as_the_parser_does():
    rendered = "[x:a]\nmode = strict\nretrieve-only = on\nBash(git fetch:*)\n"
    doc = _doc("[x:a]\nmo de = proxy\n# retrieve-only = off\n")
    # `mo de` is the key mode; a commented-out line counts as present (Q-e); the bare line lacks
    assert report._lacks(doc, "[x:a]", rendered) == ["Bash(git fetch:*)"]
    # a section commented out whole, its header too (read so until A.4)
    assert report._lacks(_doc("# [x:a]\n# mode = strict\n[y]\n"), "[x:a]", rendered) == ["retrieve-only = on", "Bash(git fetch:*)"]


@pytest.mark.parametrize("line, said", [("g h = read-only", True), ("gh = read-write  # c", True), ("gh = read-onlyx", False), ("# gh = read-only", False)])
def test_the_gh_line_reads_the_key_and_the_value_as_the_parser_does(tmp_path, capfd, line, said):
    hs = Harness(tmp_path, capfd)
    hs.p(".agent-sandbox").write_text("[x]\n%s\n" % line)
    st, out = hs.init("market")
    hs.stop()
    assert st == 0, out
    assert ("gh auth login" in out) == said


def _conda(hs):
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}


def test_the_index_is_read_from_the_file_as_written(tmp_path, capfd):
    # a first --init: the file read had nothing; the rows come from the sections just written
    hs = Harness(tmp_path, capfd)
    st, out = hs.init("roles --no-env")
    hs.stop()
    assert st == 0, out
    rows = hs.p(".asb/coord/COORDINATION.md").read_text()
    assert "| I1 | implementer-1 | .asb/coord/implementer-1/messages.md | .asb/handoff/implementer-1/, .asb/impl/1/, .asb/git/1/ |" in rows


def test_the_report_reads_the_file_after_the_base_lines_applied(tmp_path, capfd):
    # the base lines the engine applied are no lines the file lacks
    hs = Harness(tmp_path, capfd)
    env = _conda(hs)
    assert hs.init("roles --env %s" % (hs.h / "conda/envs/dev"), env)[0] == 0
    st, out = hs.init("roles --env dev", env)
    hs.stop()
    assert st == 0, out
    assert "base = host" in hs.p(".agent-sandbox").read_text()
    assert "that your .agent-sandbox lacks" not in out


def test_a_head_twice_is_applied_once_from_the_one_document(tmp_path, capfd, monkeypatch):
    # _base reads every head from one document read before its applies: a head that comes
    # twice (here a template that writes one section twice) is applied once (_base_heads)
    from agent_sandbox import core
    hs = Harness(tmp_path, capfd)
    env = _conda(hs)
    m = hs.h / "m/twice"
    m.mkdir(parents=True)
    (m / "agent-sandbox").write_text("[connect:x-*]\ny = 1\n[conda:x-*]\nprefix = {envpath}\n[conda:x-*]\nprefix = {envpath}\n")
    assert hs.init("%s --env %s" % (m, hs.h / "conda/envs/dev"), env)[0] == 0
    asked = []
    real = core.Engine.ask
    monkeypatch.setattr(core.Engine, "ask", lambda self, name, *a, **k: (asked.append(name), real(self, name, *a, **k))[1])
    st, out = hs.init("%s --env dev" % m, env)
    hs.stop()
    assert st == 0, out
    assert asked.count("apply") == 1


def test_base_reads_the_section_the_completion_wrote(tmp_path, capfd):
    # a commented-out section with an active base line of its own: the completion makes it
    # a section with a prefix, and _base, reading the file as written, finds its base there
    # (read as before the writes, the section was none: nothing said)
    hs = Harness(tmp_path, capfd)
    env = _conda(hs)
    assert hs.init("roles --no-env")[0] == 0
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    # T83: the file in --init's layout, its commented-out lines indented as its items
    at = text.index("\t# [conda:planner-*]\n\t# prefix = ENVPATH")
    end = text.index("\n", text.index("\n", at) + 1) + 1
    df.write_text(text[:end] + "\tbase = host\n" + text[end:])
    st, out = hs.init("roles --env dev --conda-base host", env)
    hs.stop()
    assert st == 0, out
    assert "already in [conda:planner-*]: base = host" in out


def test_the_report_reads_the_edited_document_in_its_own_order(tmp_path, capfd):
    # T83: the document the report reads holds the run's added sections, whose lines carry
    # their own text's numbers; read by number, they interleaved with the file's and a
    # section's lines went to another (the oracle's init-models.bats 83: lines said lacking
    # that the file had)
    hs = Harness(tmp_path, capfd)
    hs.p(".agent-sandbox").write_text("[connect:gh-*]\nproject = copy-on-write\n[briefing:gh-review-*]\nfile = .asb/roles/gh-review.md\n")
    st, out = hs.init("github --no-env")
    hs.stop()
    assert st == 0, out
    assert "agent-sandbox --apply '[connect:gh-*]' '.asb/scratch/ = own' 'gh = read-only'\n" in out
    assert "'project = copy-on-write'" not in out and "[briefing:gh-review-*]' 'file" not in out
