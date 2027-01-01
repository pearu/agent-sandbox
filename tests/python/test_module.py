"""What a profile says as code (agent_sandbox/core/module.py, T125): how its module is loaded, what stands in for what it has not, and how it fails. What the shipped profiles' modules say: test_profile_claude.py, test_profile_sshd.py."""

import os
import re
import sys

import pytest

from agent_sandbox.core import Refused, contract, module
from agent_sandbox.core.module import Module
from agent_sandbox.core.questions import Line, Told


@pytest.fixture
def made(tmp_path):
    """The module of CODE, as it is loaded for its profile."""
    def one(code=None, name="prof"):
        d = tmp_path / name
        d.mkdir(exist_ok=True)
        if code is not None:
            (d / "profile.py").write_bytes(code.encode() if isinstance(code, str) else code)
        module._loaded.cache_clear()
        return module.module(contract.read(name, str(d), "", "", "/h", {}))
    yield one
    module._loaded.cache_clear()


ASKED = {"slug": ("/p",), "notes": (Told("in"),), "reviewed": ("/p", "/h", (("k", "v"),)), "runs": (Line(),)}


def test_a_profile_with_no_module_or_an_empty_one_says_nothing(made):
    for m in made(), made(""):
        assert (m.telemetry, m.levels) == ((), ()) and [getattr(m, f)(*args) for f, args in ASKED.items()] == ["", (), (), None]


def test_what_a_module_has_is_what_is_said(made):
    m = made("""
TELEMETRY = [".a.example", "b.example"]
LEVELS = {"effort"}
VIEWS = {"v": lambda source, project: bytearray(source + project.encode())}
slug = lambda directory: directory[1:]
def notes(told):
    yield told.inbox
    yield told.asking or "none"
def reviewed(project, home, pairs):
    for key, value in pairs:
        yield "info", project + home + key + value
""")
    assert (m.telemetry, m.levels, m.view("v", b"x", "/p")) == ((".a.example", "b.example"), ("effort",), b"x/p")
    assert [getattr(m, f)(*args) for f, args in ASKED.items()] == ["p", ("in", "none"), (("info", "/p/hkv"),), None]


def test_a_function_that_gives_none_gives_nothing(made):
    m = made("def slug(d): pass\ndef notes(t): pass\ndef reviewed(*a): pass\ndef runs(line): return 3\n")
    assert [getattr(m, f)(*args) for f, args in ASKED.items()] == ["", (), (), None]


def test_a_refusal_of_the_modules_own_is_the_answer_as_it_is(made):
    m = made("from agent_sandbox.core.questions import Refused\ndef runs(line): raise Refused(3, 'no', 'never')\n")
    with pytest.raises(Refused) as e:
        m.runs(Line())
    assert (e.value.status, e.value.messages) == (3, ("no", "never"))


@pytest.mark.parametrize("name", ASKED)
def test_a_function_that_fails_refuses_in_one_line_that_names_it(made, tmp_path, name):
    for body, error in (("raise KeyError('a\\nb')", "KeyError: 'a\\\\nb'"), ("raise OSError(2, 'a\\nb')", "FileNotFoundError: [Errno 2] a b"), ("raise ValueError", "ValueError"), ("raise SystemExit(0)", "SystemExit: 0")):
        m = made("def %s(*args):\n    %s\n" % (name, body))
        with pytest.raises(Refused) as e:
            getattr(m, name)(*ASKED[name])
        assert (e.value.status, e.value.messages) == (1, ("profile 'prof': %s/prof/profile.py: %s() failed: %s" % (tmp_path, name, error.replace("\\\\", "\\")),))


@pytest.mark.parametrize("code, why", [("def f(:\n", "SyntaxError: "), ("raise OSError(2, 'a\\nb')\n", "FileNotFoundError: [Errno 2] a b"), ("import sys; sys.exit(3)\n", "SystemExit: 3"), ("import profile_nosuch\n", "ModuleNotFoundError: No module named 'profile_nosuch'"),
                                       (b"\xff\n", "SyntaxError: ")])
def test_a_module_that_cannot_be_loaded_refuses_in_one_line(made, tmp_path, code, why):
    with pytest.raises(Refused) as e:
        made(code)
    (text,) = e.value.messages
    assert e.value.status == 1 and text.startswith("profile 'prof': %s/prof/profile.py could not be loaded: %s" % (tmp_path, why)) and "\n" not in text and "profile_prof" not in sys.modules


def test_one_that_cannot_be_loaded_is_tried_once(tmp_path):
    (tmp_path / "profile.py").write_text("open(__file__ + '.n', 'a').write('x')\n1 / 0\n")
    for _ in range(3):
        with pytest.raises(Refused):
            module.module(contract.read("prof", str(tmp_path), "", "", "/h", {}))
    assert (tmp_path / "profile.py.n").read_text() == "x"


def test_a_note_of_another_kind_is_an_error(made):
    with pytest.raises(Refused) as e:
        made("def reviewed(*args): return [('info', 'a'), ('odd', 'b')]\n").reviewed(*ASKED["reviewed"])
    assert e.value.messages[0].endswith("/profile.py: reviewed() failed: ValueError: 'odd' is no kind of a note")


def test_a_module_that_cannot_be_read_is_no_missing_one(made, tmp_path):
    (tmp_path / "prof/profile.py").mkdir(parents=True)
    with pytest.raises(Refused) as e:
        made()
    assert "profile.py could not be loaded: IsADirectoryError: " in e.value.messages[0]


def test_a_module_is_loaded_once_and_by_its_own_file_alone(made, tmp_path):
    """No bytecode is written beside it, and none that is there is read. Python 3.14 looks for a dataclass's module where an import leaves it."""
    (tmp_path / "prof/__pycache__").mkdir(parents=True)
    stale = tmp_path / "prof/__pycache__" / ("profile.%s.pyc" % sys.implementation.cache_tag)
    stale.write_bytes(b"stale")
    m = made("from __future__ import annotations\nimport dataclasses\nopen(__file__ + '.n', 'a').write('x')\n@dataclasses.dataclass\nclass D:\n    a: int\ndef slug(d): return d + D.__annotations__['a']\n")
    assert m.slug("x") == "xint" and module._loaded("prof", str(tmp_path / "prof")) is m
    assert sorted(os.listdir(tmp_path / "prof")) == ["__pycache__", "profile.py", "profile.py.n"] and (tmp_path / "prof/profile.py.n").read_text() == "x"
    assert os.listdir(stale.parent) == [stale.name] and stale.read_bytes() == b"stale"


@pytest.mark.parametrize("value", [None, 3, "effort", b"x", {"a": "b"}, (1, "a"), lambda: ()])
def test_a_value_of_another_kind_refuses_in_one_line(value):
    """A forgotten comma makes a string of a tuple of one, whose letters are no names."""
    for name, has in ("TELEMETRY", lambda m: m.telemetry), ("LEVELS", lambda m: m.levels):
        with pytest.raises(Refused) as e:
            has(Module("prof", "/d", {name: value}))
        assert (e.value.status, e.value.messages) == (1, ("profile 'prof': /d/profile.py: %s is no tuple of strings" % name,))
    if not isinstance(value, dict):
        with pytest.raises(Refused) as e:
            Module("prof", "/d", {"VIEWS": value}).view("v", b"", "/p")
        assert e.value.messages == ("profile 'prof': /d/profile.py: VIEWS is no dict of functions",)


def test_a_view_that_ends_the_process_refuses():
    """A launch ended by it with nothing said."""
    with pytest.raises(Refused) as e:
        Module("prof", "/d", {"VIEWS": {"v": lambda source, project: sys.exit(0)}}).view("v", b"", "/p")
    assert e.value.messages == ("profile 'prof': /d/profile.py: the view 'v' failed: SystemExit: 0",)


def test_a_view_that_there_is_none_of_refuses():
    for has in {}, {"VIEWS": {"w": bytes}}:
        with pytest.raises(Refused) as e:
            Module("prof", "/d", has).view("v", b"", "/p")
        assert e.value.messages == ("profile 'prof': /d/profile.py: has no view 'v', which filter:v of its file names",)


def test_the_documents_have_each_name_that_a_module_may_have():
    with open(os.path.join(os.path.dirname(module.__file__), "../../docs/profiles.md"), encoding="utf-8") as fh:
        rows = set(re.findall(r"(?m)^\| `([A-Za-z]+)[`(]", fh.read()))
    assert {*ASKED, "TELEMETRY", "LEVELS", "VIEWS"} <= rows


def test_the_packages_own_way_to_read_annotations_is_not_a_modules(made):
    assert made("class D:\n    a: int\ndef slug(d): return D.__annotations__['a'].__name__\n").slug("") == "int"
