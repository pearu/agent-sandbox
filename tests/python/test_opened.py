"""A path opened as it was judged (agent_sandbox/core/opened.py, #504, Stage 5a): each part by hand, and over every tree of four parts, each a directory or a link, beside what the kernel makes of the path. And the file alone, as a program that is started by its path loads it."""

import ast
import itertools
import os
import pathlib
import subprocess
import sys

import pytest

from agent_sandbox.core import opened as module
from agent_sandbox.core.opened import IsLink, opened

FILE = pathlib.Path(module.__file__)


def same(fd, path):
    try:
        return os.path.samestat(os.fstat(fd), os.stat(path))
    finally:
        os.close(fd)


def test_what_is_there_is_opened_as_a_place_alone(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d/f").write_text("x")
    for path in tmp_path / "d", tmp_path / "d/f", "/", "%s//d/./f/" % tmp_path:
        assert same(opened(str(path)), str(path).rstrip("/") or "/")
    fd = opened(str(tmp_path / "d/f"))
    with pytest.raises(OSError):
        os.read(fd, 1)
    os.close(fd)


def test_nothing_is_none(tmp_path):
    (tmp_path / "f").write_text("x")
    for path in "no", "no/such", "f/x":
        assert opened(str(tmp_path / path)) is None


PARTS = ("a", "b", "c", "d")


@pytest.mark.parametrize("links", [x for n in range(5) for x in itertools.combinations(range(4), n)])
def test_the_first_part_that_is_a_link_is_named_but_one_that_a_top_lies_at_or_below(tmp_path, links):
    """Each of the four parts in LINKS is a link to its directory, elsewhere; and each place in the tree is a top, or one beside the way is."""
    base, at = pathlib.Path(os.path.realpath(tmp_path)), None
    at = base
    for n, part in enumerate(PARTS):
        real = base / "else" / part if n in links else at / part
        real.mkdir(parents=True)
        if n in links:
            (at / part).symlink_to(real)
        at = at / part
    whole = str(at)
    ways = ["%s/%s" % (base, "/".join(PARTS[:n + 1])) for n in range(4)]
    for depth, beside in itertools.product(range(-1, 4), (False, True)):  # how many of the parts are at or above the top
        top = (ways[depth] + ("/beside" if beside else "")) if depth >= 0 else str(base) + "/other"
        named = [ways[n] for n in links if n > depth]
        if named:
            with pytest.raises(IsLink) as e:
                opened(whole, ("/nowhere", top))
            assert e.value.at == named[0]
        else:
            assert same(opened(whole, ("/nowhere", top)), whole)


def test_a_name_that_begins_as_a_top_does_is_not_above_it(tmp_path):
    base = pathlib.Path(os.path.realpath(tmp_path))
    (base / "home2").mkdir()
    (base / "hom").symlink_to(base / "home2")
    with pytest.raises(IsLink):
        opened(str(base / "hom"), (str(base / "home"),))


def test_no_opening_is_left(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "l").symlink_to("d")
    before = len(os.listdir("/proc/self/fd"))
    for _ in range(20):
        assert opened(str(tmp_path / "d/no")) is None
        with pytest.raises(IsLink):
            opened(str(tmp_path / "l/x"))
    assert len(os.listdir("/proc/self/fd")) == before


def test_the_file_stands_alone():
    """The program that becomes bwrap loads it by its path, with nothing of the package's."""
    tree = ast.parse(FILE.read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names == {"__future__", "os", "stat"}
    code = "import os, stat, sys\nsys.path[:0] = [%r]\nbefore = set(sys.modules)\nimport opened\nos.fstat(opened.opened('/usr'))\nprint(sorted(set(sys.modules) - before))" % str(FILE.parent)
    r = subprocess.run([sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True, timeout=30)
    assert (r.stdout, r.stderr) == ("['__future__', 'opened']\n", "")


def test_there_is_one_such_function():
    """No other file of the package opens part by part: that would be a second rule of which link is followed."""
    package = FILE.parents[1]
    defines = [p.name for p in package.rglob("*.py") for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef) and n.name == "opened"]
    assert defines == ["opened.py"]
