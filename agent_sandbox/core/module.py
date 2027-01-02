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

from . import ENC, ERRS, Refused
from .contract import Contract
from .questions import INFO, REFUSED, WARNING, Asked, Change, Launch, Line, Runs, Session, Told, Words
from .values import VARIABLE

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

    def launch(self, asked: Asked) -> Launch:
        """What the profile adds to a launch that is ASKED of so. Refused: there is none."""
        x = self._asked("launch", lambda x: _added(_a(Launch, x), asked.directory), asked)
        return x._replace(runs=tuple(r._replace(refuses=self._sentence("launch", r.refuses)) for r in x.runs))

    def other_account(self) -> Change:
        """What is to become of a file of the role's own, as it last ran on another account; of none, for a profile that has nothing to change."""
        return self._change("other_account", self._asked("other_account", lambda x: _changed(_a(Change, x))))

    def session(self, asked: Session) -> Words:
        """What the agent is started with for the session that is ASKED of: its own words alone, for a profile that has nothing to add. Refused: it is not to start."""
        x = self._asked("session", lambda x: _started(Words(own=asked.arguments) if x is None else _a(Words, x), asked.directory), asked)
        return x._replace(changes=tuple(self._change("session", c) for c in x.changes))

    def _change(self, name: str, c: Change) -> Change:
        return c._replace(lacks=self._sentence(name, c.lacks))

    def _sentence(self, name: str, says: Callable[..., str]) -> Callable[..., str]:
        """What SAYS, which the function NAME gave, says later."""
        return lambda *args: self._tried("a sentence of %s()" % name, lambda: str(says(*args)))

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


def _a[T](kind: type[T], x: Any) -> T:
    """X, one of KIND; an empty one for nothing."""
    if not isinstance(x, kind | None):
        raise TypeError("it gives no %s" % kind.__name__)
    return x or kind()


def _word(x: object) -> bool:
    return isinstance(x, str) and b"\0" not in x.encode(ENC, ERRS)


def _each[T: tuple[Any, ...]](x: T, **right: Callable[[Any], bool]) -> T:
    """X, where each of its fields is RIGHT."""
    for name, is_ in right.items():
        if not is_(getattr(x, name)):
            raise TypeError("its `%s` is of another kind" % name)
    return x


def _words(x: object) -> bool:
    return isinstance(x, tuple) and all(map(_word, x))


def _pairs(x: object, key: Callable[[str], object], value: Callable[[Any], object]) -> bool:
    return isinstance(x, Mapping) and all(_word(k) and key(k) and value(v) for k, v in x.items())


def _below(path: str) -> bool:
    """Does PATH lead to a file below where it starts?"""
    return not path.startswith("/") and path.split("/")[-1] not in ("", ".") and ".." not in path.split("/")


def _bytes(x: object) -> bool:
    return isinstance(x, bytes)


def _changed(x: Change) -> Change:
    return _each(x, file=_word, to=callable, lacks=callable, done=_word)


def _added(x: Launch, directory: str) -> Launch:
    """X, where it is what docs/profiles.md has of it: its files are below DIRECTORY, the role's own."""
    _each(x, files=lambda f: _pairs(f, lambda k: k.startswith(directory + "/") and ".." not in k.split("/"), _bytes), runs=lambda r: isinstance(r, tuple) and all(isinstance(y, Runs) for y in r),
          shown=lambda s: _pairs(s, lambda k: k.startswith("/"), lambda v: _word(v) and v.startswith("/")), variables=lambda v: _pairs(v, VARIABLE.fullmatch, _word), said=_words)
    for r in x.runs:
        _each(r, argv=lambda a: _words(a) and a != (), refuses=callable, makes=_word)
    return x


def _started(x: Words, directory: str) -> Words:
    """X, where it is what Words has of it: its files, and the copies, are below DIRECTORY, the session's; and it has none where that is "", for none."""
    _each(x, before=_words, own=_words, behind=_words, files=lambda f: _pairs(f, _below, _bytes), copies=lambda c: _words(c) and all(map(_below, c)), said=_words, changes=lambda c: isinstance(c, tuple) and all(isinstance(y, Change) for y in c))
    for c in x.changes:
        _changed(c)
    if not directory and (x.files or x.copies):
        raise ValueError("it gives files, and this session has no directory for any")
    return x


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
