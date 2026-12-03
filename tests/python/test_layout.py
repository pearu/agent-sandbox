"""The package's source layout where ruff has no rule for it (T65): a comment block is
never split by two blank lines or more. pycodestyle allows two blank lines at the top
level (E303), so a comment broken across them passes ruff; a scripted move left 32 such
splits in core/ once (T65's commit 7), each before a definition. A blank line after a
decorator is ruff's E304 (ruff.toml)."""

import os
import re

from conftest import ROOT

SPLIT = re.compile(r"^[ \t]*#[^\n]*\n(?:[ \t]*\n){2,}(?=[ \t]*#)", re.M)


def splits(text):
    """The line number of each comment line that two blank lines or more cut from the
    comment after them."""
    return [text.count("\n", 0, m.start()) + 1 for m in SPLIT.finditer(text)]


def test_a_split_is_found():
    assert splits("x = 1\n\n\n# a\n\n\n# b\ndef f():\n    pass\n") == [4]
    assert splits("# a\n\n \n\t\n# b\n") == [1]


def test_a_block_whole_or_apart_by_one_blank_is_not_a_split():
    assert splits("# a\n# b\ndef f():\n    pass\n") == []
    assert splits("# a\n\n# b\n") == []
    assert splits("# a\n\n\nx = 1\n") == []


def test_no_comment_block_in_the_package_is_split():
    found = []
    for d, dirs, files in os.walk(os.path.join(ROOT, "agent_sandbox")):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for f in sorted(files):
            if f.endswith(".py"):
                path = os.path.join(d, f)
                with open(path, encoding="utf-8") as fh:
                    found += ["%s:%d" % (os.path.relpath(path, ROOT), n) for n in splits(fh.read())]
    assert found == []
