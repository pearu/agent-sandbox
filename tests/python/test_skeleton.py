"""The package's skeleton, unit by unit (Stage 1 of #504): the version, the self-check and
__main__'s usage. tests/unit/python-env.bats runs it end to end with the environment's
Python (by its path, isolated: the Python and the version printed; not isolated:
refused); these are the outcomes it does not reach."""

import os
import runpy
import sys
from types import SimpleNamespace

import pytest

import agent_sandbox
import agent_sandbox.__main__ as main_mod

PKG_DIR = os.path.dirname(os.path.abspath(agent_sandbox.__file__))


def version_beside(monkeypatch, tmp_path, content):
    """_version() for a package at tmp_path/agent_sandbox, with CONTENT as the VERSION
    file beside it (None: no file; a dict: a directory in its place)."""
    (tmp_path / "agent_sandbox").mkdir()
    if isinstance(content, dict):
        (tmp_path / "VERSION").mkdir()
    elif content is not None:
        (tmp_path / "VERSION").write_text(content, encoding="utf-8")
    monkeypatch.setattr(agent_sandbox, "__file__", str(tmp_path / "agent_sandbox" / "__init__.py"))
    return agent_sandbox._version()


@pytest.mark.parametrize(
    "content, expected",
    [
        ("1.2.3\n", "1.2.3"),
        ("  0.4.0-rc1 \n\n", "0.4.0-rc1"),
        (None, "unknown"),
        ("", "unknown"),
        (" \n\t\n", "unknown"),
        ({}, "unknown"),
    ],
    ids=["a release", "spaces around it", "no file", "an empty file", "blanks only",
         "a directory"],
)
def test_version_reads_the_file_beside_the_package(monkeypatch, tmp_path, content, expected):
    assert version_beside(monkeypatch, tmp_path, content) == expected


def test_version_is_the_checkouts_at_import():
    with open(os.path.join(os.path.dirname(PKG_DIR), "VERSION"), encoding="utf-8") as fh:
        assert agent_sandbox.__version__ == fh.read().strip()


class Streams:
    def __init__(self):
        self.out, self.err = [], []

    def run(self, monkeypatch, version_info, isolated):
        fake = SimpleNamespace(version_info=version_info, flags=SimpleNamespace(isolated=isolated))
        monkeypatch.setattr(agent_sandbox, "sys", fake)
        out = SimpleNamespace(write=self.out.append)
        err = SimpleNamespace(write=self.err.append)
        return agent_sandbox.self_check(out=out, err=err)


@pytest.mark.parametrize("version_info", [(3, 13, 0, "final", 0), (3, 15, 2), (4, 0, 0)])
def test_self_check_passes_from_the_oldest_python_on(monkeypatch, version_info):
    s = Streams()
    assert s.run(monkeypatch, version_info, 1) == 0
    shown = "%d.%d.%d" % version_info[:3]
    assert "".join(s.out) == "python %s\nagent_sandbox %s\n" % (shown, agent_sandbox.__version__)
    assert s.err == []


@pytest.mark.parametrize("version_info", [(3, 12, 99), (2, 7, 18)])
@pytest.mark.parametrize("isolated", [1, 0])
def test_self_check_refuses_an_older_python_first(monkeypatch, version_info, isolated):
    s = Streams()
    assert s.run(monkeypatch, version_info, isolated) == 1
    shown = "%d.%d.%d" % version_info[:3]
    # the text said, joined: print writes a line and its end in two calls (T85; this
    # asserted one write call)
    assert "".join(s.err) == "agent_sandbox: python %s is older than 3.13\n" % shown
    assert s.out == []


def test_self_check_refuses_a_python_not_run_isolated(monkeypatch):
    s = Streams()
    assert s.run(monkeypatch, (3, 13, 1), 0) == 1
    assert "".join(s.err) == "agent_sandbox: not run isolated (python -I)\n"  # joined, as above
    assert s.out == []


def test_python_need_is_3_13():
    assert agent_sandbox.PYTHON_NEED == (3, 13)


@pytest.mark.parametrize(
    "argv",
    [[], ["selfcheck"], ["--self-check"], ["self-check", "now"], ["now", "self-check"],
     ["-h"], [""]],
)
def test_main_refuses_anything_but_self_check_with_its_usage(capsys, monkeypatch, argv):
    monkeypatch.setattr(agent_sandbox, "self_check", lambda: pytest.fail("self_check ran"))
    assert main_mod.main(argv) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "usage: python3 -I agent_sandbox/__main__.py self-check\n"


@pytest.mark.parametrize("rc", [0, 1])
def test_main_self_check_is_the_packages_and_its_status(monkeypatch, rc):
    monkeypatch.setattr(agent_sandbox, "self_check", lambda: rc)
    assert main_mod.main(["self-check"]) == rc


def test_main_by_its_path_loads_the_package_from_beside_it(monkeypatch):
    # Run by its path (no __package__), __main__ loads the __init__.py beside it as
    # agent_sandbox, and registers it, so the package's own imports find it.
    monkeypatch.setitem(sys.modules, "agent_sandbox", agent_sandbox)
    ns = runpy.run_path(os.path.join(PKG_DIR, "__main__.py"), run_name="by_path")
    pkg = ns["_package"]()
    assert pkg is not agent_sandbox
    assert sys.modules["agent_sandbox"] is pkg
    assert pkg.__file__ == os.path.join(PKG_DIR, "__init__.py")
    assert list(pkg.__path__) == [PKG_DIR]
    assert pkg.__version__ == agent_sandbox.__version__


# self-check's own status: this Python's, refused when pytest runs not isolated
@pytest.mark.parametrize("argv, rc", [(["self-check", "x"], 2), (["self-check"], 1 - sys.flags.isolated)])
def test_main_run_as_a_script_exits_with_mains_status(monkeypatch, capsys, argv, rc):
    monkeypatch.setitem(sys.modules, "agent_sandbox", agent_sandbox)
    monkeypatch.setattr(sys, "argv", ["__main__.py"] + argv)
    with pytest.raises(SystemExit) as e:
        runpy.run_path(os.path.join(PKG_DIR, "__main__.py"), run_name="__main__")
    assert e.value.code == rc
