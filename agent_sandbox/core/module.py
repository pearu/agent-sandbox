"""WHAT A PROFILE SAYS AS CODE (#504, Stage 5a): its module, `profile.py` beside its own file, which whoever installed the profile wrote.

It is loaded by its path when the first thing is asked of it, once, in the process that asks; nothing is written beside it, and no bytecode of it is read. It has functions and values by fixed names, each optional: a profile
with none, or with no module, says what stands here in its stead. WHAT IT CANNOT DO IS SAID IN ONE LINE, and refuses: that it cannot be loaded, that a function of its ends in an error or the process, and that a value
of its is of another kind."""

from __future__ import annotations

import contextlib
import functools
import sys
from collections.abc import Callable, Collection, Mapping
from types import CodeType, ModuleType
from typing import Any

from . import Refused
from .contract import Contract
from .questions import INFO, REFUSED, WARNING, Line, Told

FILE = "profile.py"


class Module:
    """What the module of the profile NAME, in DIRECTORY, HAS, by its names."""

    def __init__(self, name: str, directory: str, has: Mapping[str, Any]) -> None:
        self.name, self.directory, self.has = name, directory, has

    @property
    def telemetry(self) -> tuple[str, ...]:
        """TELEMETRY: the hosts that the agent reaches on its own, as the allowlist writes them."""
        return self._words("TELEMETRY")

    @property
    def levels(self) -> tuple[str, ...]:
        """LEVELS: which of a session's its agent can be given, `effort` and `auto-compact`."""
        return self._words("LEVELS")

    def _words(self, name: str) -> tuple[str, ...]:
        """The strings of the value NAME. One string is none of them: `("a")` is no tuple."""
        x = self.has.get(name, ())
        if isinstance(x, Mapping) or not isinstance(x, Collection) or isinstance(x, str) or not all(isinstance(w, str) for w in x):
            raise self._refused("%s is no tuple of strings" % name)
        return tuple(x)

    def slug(self, directory: str) -> str:
        """The agent's name, in its own state, for the project at DIRECTORY, a real path; "": it gives none."""
        return self._asked("slug", lambda x: str(x or ""), directory)

    def notes(self, told: Told) -> tuple[str, ...]:
        """What --check says of a role that is TOLD so, a line each."""
        return self._asked("notes", lambda x: tuple(map(str, x or ())), told)

    def reviewed(self, project: str, home: str, pairs: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
        """What the review says of the PAIRS, keys and values, of the section of PROJECT's file that has the profile's name: a kind, and a text, each."""
        def taken(x: Any) -> tuple[tuple[str, str], ...]:
            said = tuple((kind, str(text)) for kind, text in x or ())
            if other := [kind for kind, _ in said if kind not in (INFO, WARNING, REFUSED)]:
                raise ValueError("%r is no kind of a note" % other[0])
            return said
        return self._asked("reviewed", taken, project, home, pairs)

    def runs(self, line: Line) -> None:
        """Refused: LINE is none that the profile runs."""
        self._asked("runs", lambda _: None, line)

    def view(self, name: str, source: bytes, project: str) -> bytes:
        """What of SOURCE, b"" for none, a store of PROJECT is seeded with, by the function of VIEWS that a `filter:` NAMEs. Refused: there is none, and the whole is no answer."""
        views = self.has.get("VIEWS", {})
        if not isinstance(views, Mapping):
            raise self._refused("VIEWS is no dict of functions")
        if name not in views:
            raise self._refused("has no view '%s', which filter:%s of its file names" % (name, name))
        return self._tried("the view '%s'" % name, lambda: bytes(memoryview(views[name](source, project))))

    def _asked[T](self, name: str, taken: Callable[[Any], T], *args: object) -> T:
        """What the function NAME gives for ARGS, as it is TAKEN; where there is none, that of nothing."""
        function = self.has.get(name)
        return self._tried("%s()" % name, lambda: taken(function(*args) if function else None))

    def _tried[T](self, what: str, does: Callable[[], T]) -> T:
        try:
            return does()
        except Refused:
            raise
        except (Exception, SystemExit) as e:
            raise self._refused("%s failed: %s" % (what, _error(e))) from e

    def _refused(self, why: str) -> Refused:
        return Refused(1, "profile '%s': %s/%s: %s" % (self.name, self.directory, FILE, why))


def module(c: Contract) -> Module:
    """That of the profile of C. Refused: it cannot be loaded."""
    m = _loaded(c.name, c.directory)
    if isinstance(m, Refused):
        raise m
    return m


@functools.cache
def _loaded(name: str, directory: str) -> Module | Refused:
    m = ModuleType("profile_" + name)
    try:
        code = compiled(directory)
        m.__file__ = code.co_filename
        sys.modules[m.__name__] = m  # as an import has it: a dataclass looks there
        exec(code, m.__dict__)
    except (Exception, SystemExit) as e:
        sys.modules.pop(m.__name__, None)
        return Refused(1, "profile '%s': %s/%s could not be loaded: %s" % (name, directory, FILE, _error(e)))
    return Module(name, directory, m.__dict__)


def compiled(directory: str) -> CodeType:
    """The module of the profile in DIRECTORY, read to its end, with nothing of it run; where it has none, an empty one. Any Exception: it cannot be, by what is there or, nested too deep, by Python's own bounds."""
    path, text = "%s/%s" % (directory, FILE), b""
    with contextlib.suppress(FileNotFoundError), open(path, "rb") as fh:
        text = fh.read()
    return compile(text, path, "exec", dont_inherit=True)


def _error(e: BaseException) -> str:
    """E in one line."""
    return ": ".join(filter(None, (type(e).__name__, " ".join(str(e).split()))))
