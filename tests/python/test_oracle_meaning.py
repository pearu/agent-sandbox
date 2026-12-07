"""The oracle's comparison of .agent-sandbox by meaning (T83, scripts/oracle/compare.py
--dotfile-meaning): the layout, the marks, the @owner lines and the blank lines are not
compared; a header, an item (with its inline comment) or a comment line is."""

import importlib.util
import os

from agent_sandbox.core.document import Document, Kind, Line
from conftest import ROOT

spec = importlib.util.spec_from_file_location("oracle_compare", os.path.join(ROOT, "scripts/oracle/compare.py"))
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)

OLD = ("# ---- written by asb --init roles ----\n# the project's file\n[sandbox:x-*]\npreset = inherit\n"
       "[connect:x-*]\nproject = read-only   # the tree\n# a note\n")


def _m(text):
    return compare.meaning(text, Line, Kind)


def test_the_canonical_layout_marks_and_owner_lines_are_no_difference():
    new = Document.parse(OLD).text().replace("# ---- written by asb --init roles ----\n", "")
    new = new.replace("[connect:x-*]\n", "[connect:x-*]\n\t@owner = roles\n").replace("\n", "\r\n")
    assert new != OLD and _m(new) == _m(OLD)


def test_a_dropped_comment_a_changed_item_or_a_renamed_section_is_a_difference():
    assert _m(OLD.replace("# a note\n", "")) != _m(OLD)
    assert _m(OLD.replace("project = read-only", "project = read-write")) != _m(OLD)
    assert _m(OLD.replace("   # the tree", "")) != _m(OLD)  # an item's inline comment is its own
    assert _m(OLD.replace("[connect:x-*]", "[connect:y-*]")) != _m(OLD)


def _log(tmp_path, a_text, b_text, a_err="", b_err=""):
    d = tmp_path / "log" / "1-1"
    for side, text, err in (("a", a_text, a_err), ("b", b_text, b_err)):
        (d / ("%s.dotfiles" % side) / "proj").mkdir(parents=True)
        (d / ("%s.dotfiles" % side) / "proj/.agent-sandbox").write_text(text)
        (d / ("%s.rc" % side)).write_text("0\n")
        (d / ("%s.out" % side)).write_text("")
        (d / ("%s.err" % side)).write_text(err)
        (d / ("%s.tree" % side)).write_text("proj/.agent-sandbox\tf\t644\tkept\t%s\n" % hash(text))
    for f in ("pre.tree", "restored.tree"):
        (d / f).write_text("")
    (d / "where").write_text("/x/test/7/h\n")
    (d / "argv").write_text("--init\0roles\0")
    return str(tmp_path / "log")


def test_compare_says_layout_for_a_file_whose_meaning_is_the_same(tmp_path, capsys):
    engine = os.path.join(ROOT, "agent-sandbox")
    log = _log(tmp_path, OLD, Document.parse(OLD).text())
    assert compare.main(["compare.py", "--dotfile-meaning", log, engine, engine]) == 0
    assert "0 same, 1 layout, 0 DIFF" in capsys.readouterr().out
    # without the mode, the same pair is a DIFF; and a real change is one with it
    assert compare.main(["compare.py", log, engine, engine]) == 1
    capsys.readouterr()
    log2 = _log(tmp_path / "2", OLD, OLD.replace("# a note\n", ""))
    assert compare.main(["compare.py", "--dotfile-meaning", log2, engine, engine]) == 1
    assert "0 same, 0 layout, 1 DIFF" in capsys.readouterr().out
