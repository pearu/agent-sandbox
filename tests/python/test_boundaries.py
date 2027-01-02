"""The package's module boundaries (docs/engine-refactor.md, "One feature per module"): no
feature module imports another feature's module; a feature module imports, of the
package, its own modules, `core` and the data types, nothing else. The rule is a
direction: features build on `core` and the data types, never the other way round, so
neither of those imports a feature module either (P1's ruling, T60).

The modules are the map's (scripts/engine-modules.tsv, the engine's section banners):
`core` and 15 features. A feature is one file, agent_sandbox/NAME.py, or a subpackage,
agent_sandbox/NAME/, whose files are all that feature's. The data types are
agent_sandbox/datatypes.py (not `types`, which would shadow the standard library's for a
script run from inside the package without -I).

An import is read from the code (ast), in every form: `import agent_sandbox.X`,
`from agent_sandbox import X`, `from agent_sandbox.X import Y`, relative ones (`from . import
X`, `from .X import Y`, `from .. import X`), and `importlib.import_module` or `__import__`
of a constant name. A name imported from the package itself, or a subpackage, that is not
a module there is an import of its __init__: for a feature, of the package's root,
which is not core. An import built at run time (a name in a variable) is not seen.
"""

import ast
import os
import sys
import textwrap

import pytest

from conftest import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
from engine_parse import read_map  # noqa: E402

PKG = "agent_sandbox"
CORE = "core"
DATATYPES = "datatypes"
MODULES = sorted({row.module for row in read_map(os.path.join(ROOT, "scripts", "engine-modules.tsv"))})
FEATURES = sorted(set(MODULES) - {CORE})


def package_modules(pkg_dir):
    """(path, dotted name, is a package's __init__) of every .py under PKG_DIR."""
    out = []
    for d, dirs, files in os.walk(pkg_dir):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(d, f)
            parts = [PKG] + os.path.relpath(path, pkg_dir)[:-3].split(os.sep)
            is_init = parts[-1] == "__init__"
            if is_init:
                parts.pop()
            out.append((path, ".".join(parts), is_init))
    return out


def is_module(pkg_dir, dotted):
    """Is DOTTED (PKG.A.B) a module or a subpackage under PKG_DIR?"""
    rel = os.path.join(pkg_dir, *dotted.split(".")[1:])
    return os.path.isfile(rel + ".py") or os.path.isfile(os.path.join(rel, "__init__.py"))


def ours(name):
    return name == PKG or name.startswith(PKG + ".")


def imports(pkg_dir, path, modname, is_init):
    """(line, dotted name) of every module of the package that PATH imports."""
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    here = modname if is_init else modname.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if ours(a.name):
                    yield node.lineno, a.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = here.split(".")
                base = ".".join(parts[: len(parts) - (node.level - 1)])
                if node.module:
                    base += "." + node.module
            else:
                base = node.module or ""
            if not ours(base):
                continue
            for a in node.names:
                sub = base + "." + a.name
                yield node.lineno, sub if is_module(pkg_dir, sub) else base
        elif isinstance(node, ast.Call):
            f = node.func
            fname = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
            if fname in ("import_module", "__import__") and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and ours(arg.value):
                    yield node.lineno, arg.value


def owner(dotted):
    """The module of the program that DOTTED belongs to: PKG.connect.binds is connect;
    the package's root, PKG, is None."""
    parts = dotted.split(".")
    return parts[1] if len(parts) > 1 else None


def violations(pkg_dir):
    """Every import that crosses a boundary, as `path:line: ...`, and how many modules
    were read."""
    bad, mods = [], package_modules(pkg_dir)
    for path, modname, is_init in mods:
        feature = owner(modname)
        if feature not in FEATURES and feature not in (CORE, DATATYPES):
            continue
        where = os.path.relpath(path, os.path.dirname(pkg_dir))
        for line, target in imports(pkg_dir, path, modname, is_init):
            to = owner(target)
            if feature in FEATURES and to not in (feature, CORE, DATATYPES):
                what = "the package's root" if to is None else f"the module {to}"
                bad.append(f"{where}:{line}: the feature {feature} imports {what} ({target}): "
                           f"a feature imports only its own modules, {CORE} and {DATATYPES}")
            elif feature in (CORE, DATATYPES) and to in FEATURES:
                bad.append(f"{where}:{line}: {feature} imports the feature {to} ({target}): "
                           f"{CORE} and {DATATYPES} import no feature")
    return bad, len(mods)


def test_the_modules_are_the_maps():
    assert len(MODULES) == 15
    assert CORE in MODULES
    assert DATATYPES not in MODULES and "connect" in FEATURES and "launch" in FEATURES


def test_the_real_package_keeps_the_boundaries():
    bad, n = violations(os.path.join(ROOT, PKG))
    assert n >= 2  # __init__ and __main__, at least: it read the package
    assert bad == []


def test_the_package_imports_nothing_of_the_tests():
    # the tests' own modules -- their harnesses, the dot-file corpus (#504, T67) -- are not
    # the package's to import, in any form
    tests = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(ROOT, "tests", "python")) if f.endswith(".py")}
    assert {"init_harness", "dotfile_corpus"} <= tests
    bad = []
    for path, _, _ in package_modules(os.path.join(ROOT, PKG)):
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                f = node.func
                if (isinstance(f, ast.Name) and f.id == "__import__") or (isinstance(f, ast.Attribute) and f.attr == "import_module"):
                    names = [node.args[0].value]
            bad += ["%s: %s" % (os.path.relpath(path, ROOT), n) for n in names if n.split(".")[0] in tests | {"tests"}]
    assert bad == []


PROFILES = sorted(d for d in os.listdir(os.path.join(ROOT, "profiles")) if os.path.isfile(os.path.join(ROOT, "profiles", d, "agent-sandbox")))
QUESTIONS = "agent_sandbox.core.questions"


def profile_imports(text):
    """What the module of a profile that has TEXT imports beside the standard library and QUESTIONS."""
    bad = []
    for node in ast.walk(ast.parse(text)):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else ["." * node.level + (node.module or "")] if isinstance(node, ast.ImportFrom) else []
        bad += [n for n in names if n != QUESTIONS and n.split(".")[0] not in sys.stdlib_module_names]
    return bad


def test_a_profiles_module_imports_the_standard_library_and_one_module_of_the_package():
    """That of what it is asked with, which imports nothing that acts."""
    found = {n: os.path.join(ROOT, "profiles", n, "profile.py") for n in PROFILES}
    assert PROFILES == ["claude", "sshd"] and all(map(os.path.isfile, found.values()))
    for path in found.values():
        with open(path, encoding="utf-8") as fh:
            assert profile_imports(fh.read()) == [], path
    path = os.path.join(ROOT, PKG, "core/questions.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    assert {(n.level, n.module, a.name) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names} == {(0, "__future__", "annotations"), (0, "typing", "NamedTuple"), (1, None, "Refused"), *((0, "collections.abc", x) for x in ("Callable", "Mapping", "Sequence"))}
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Import)]


@pytest.mark.parametrize("line", ["import agent_sandbox", "import agent_sandbox.core.files", "from agent_sandbox.core import files", "from agent_sandbox.launch import told", "from . import x", "from ..sshd import profile", "import yaml", "def f():\n    from agent_sandbox import core"])
def test_another_import_of_a_profiles_module_is_found(line):
    assert len(profile_imports(line)) == 1


def test_no_module_of_the_package_names_a_profile():
    """What is true of one agent is its profile's to say. A docstring and a sentence may have its name for an example."""
    bad = []
    for path, _, _ in package_modules(os.path.join(ROOT, PKG)):
        with open(path, encoding="utf-8") as fh:
            bad += ["%s:%d" % (os.path.relpath(path, ROOT), n.lineno) for n in ast.walk(ast.parse(fh.read())) if isinstance(n, ast.Constant) and n.value in PROFILES]
    assert bad == []


def fixture_package(tmp_path, files):
    root = tmp_path / PKG
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text), encoding="utf-8")
    return str(root)


# A package with core, the data types, a feature that is one file (trust) and one that is
# a subpackage (connect, with binds and pins).
BASE = {
    "__init__.py": "",
    "__main__.py": "from agent_sandbox import trust, connect  # the dispatch: not a feature\n",
    "core.py": "",
    "datatypes.py": "",
    "trust.py": "",
    "connect/__init__.py": "",
    "connect/binds.py": "",
    "connect/pins.py": "",
}


def test_a_fixture_package_with_one_allowed_and_one_forbidden_import(tmp_path):
    pkg = fixture_package(tmp_path, BASE | {
        "trust.py": "from . import core\nfrom .connect import binds\n",
    })
    bad, n = violations(pkg)
    assert n == len(BASE)
    assert bad == [
        f"{PKG}/trust.py:2: the feature trust imports the module connect "
        f"({PKG}.connect.binds): a feature imports only its own modules, core and datatypes"
    ]


@pytest.mark.parametrize(
    "where, code",
    [
        ("trust.py", "import agent_sandbox.core"),
        ("trust.py", "from agent_sandbox import core, datatypes"),
        ("trust.py", "from agent_sandbox.datatypes import Plan"),
        ("trust.py", "from . import core"),
        ("trust.py", "from .datatypes import Plan"),
        ("trust.py", "import os, json\nfrom os import path"),
        ("connect/binds.py", "from . import pins"),
        ("connect/binds.py", "from .pins import Pin"),
        ("connect/binds.py", "from agent_sandbox.connect import pins"),
        ("connect/binds.py", "from .. import core"),
        ("connect/binds.py", "from ..datatypes import Plan"),
        ("connect/__init__.py", "from . import binds"),
        ("trust.py", "import importlib\nimportlib.import_module('agent_sandbox.core')"),
    ],
)
def test_allowed(tmp_path, where, code):
    bad, _ = violations(fixture_package(tmp_path, BASE | {where: code + "\n"}))
    assert bad == []


@pytest.mark.parametrize(
    "where, code, target",
    [
        ("trust.py", "import agent_sandbox.connect", "agent_sandbox.connect"),
        ("trust.py", "import agent_sandbox.connect.binds as b", "agent_sandbox.connect.binds"),
        ("trust.py", "from agent_sandbox import connect", "agent_sandbox.connect"),
        ("trust.py", "from agent_sandbox.connect import binds", "agent_sandbox.connect.binds"),
        ("trust.py", "from agent_sandbox.connect.binds import f", "agent_sandbox.connect.binds"),
        ("trust.py", "from . import core, connect", "agent_sandbox.connect"),
        ("trust.py", "from .connect.pins import Pin", "agent_sandbox.connect.pins"),
        ("trust.py", "def f():\n    from . import connect", "agent_sandbox.connect"),
        ("trust.py", "import agent_sandbox", "agent_sandbox"),
        ("trust.py", "from agent_sandbox import __version__", "agent_sandbox"),
        ("trust.py", "from . import __version__", "agent_sandbox"),
        ("connect/binds.py", "from .. import trust", "agent_sandbox.trust"),
        ("connect/binds.py", "from ..trust import f", "agent_sandbox.trust"),
        ("connect/binds.py", "from agent_sandbox import trust", "agent_sandbox.trust"),
        ("connect/__init__.py", "from .. import trust", "agent_sandbox.trust"),
        ("trust.py", "import importlib\nimportlib.import_module('agent_sandbox.connect')",
         "agent_sandbox.connect"),
        ("trust.py", "__import__('agent_sandbox.connect')", "agent_sandbox.connect"),
    ],
)
def test_forbidden(tmp_path, where, code, target):
    bad, _ = violations(fixture_package(tmp_path, BASE | {where: code + "\n"}))
    assert len(bad) == 1
    assert bad[0].startswith(f"{PKG}/{where}:")
    assert f"({target}):" in bad[0]


@pytest.mark.parametrize("feature", FEATURES)
def test_every_feature_of_the_map_is_held_to_it(tmp_path, feature):
    other = "trust" if feature != "trust" else "connect"
    pkg = fixture_package(tmp_path, BASE | {
        f"{feature}.py" if feature != "connect" else "connect/__init__.py":
            f"from agent_sandbox import core\nfrom agent_sandbox import {other}\n",
    })
    bad, _ = violations(pkg)
    assert len(bad) == 1 and f"the feature {feature} imports the module {other}" in bad[0]


def test_core_importing_a_feature_fails(tmp_path):
    pkg = fixture_package(tmp_path, BASE | {"core.py": "from . import datatypes\nfrom . import trust\n"})
    bad, _ = violations(pkg)
    assert bad == [
        f"{PKG}/core.py:2: core imports the feature trust ({PKG}.trust): "
        f"core and datatypes import no feature"
    ]


@pytest.mark.parametrize(
    "where, code, target",
    [
        ("core.py", "import agent_sandbox.connect.binds", "agent_sandbox.connect.binds"),
        ("core.py", "def f():\n    from .connect import pins", "agent_sandbox.connect.pins"),
        ("datatypes.py", "from agent_sandbox.trust import Record", "agent_sandbox.trust"),
        ("datatypes.py", "from . import launch", "agent_sandbox.launch"),
    ],
)
def test_core_and_datatypes_import_no_feature(tmp_path, where, code, target):
    files = BASE | {"launch.py": ""} | {where: code + "\n"}
    bad, _ = violations(fixture_package(tmp_path, files))
    assert len(bad) == 1
    assert bad[0].startswith(f"{PKG}/{where}:")
    assert f"({target}):" in bad[0]


@pytest.mark.parametrize(
    "where, code",
    [
        ("core.py", "from . import datatypes"),
        ("datatypes.py", "from agent_sandbox import core"),
        ("core.py", "import os, json"),
    ],
)
def test_core_and_datatypes_import_each_other(tmp_path, where, code):
    bad, _ = violations(fixture_package(tmp_path, BASE | {where: code + "\n"}))
    assert bad == []
