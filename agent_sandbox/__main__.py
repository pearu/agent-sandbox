"""Run the package by its path, isolated:

    ENV/bin/python3 -I PATH/agent_sandbox/__main__.py self-check

Under -I the script's directory is not put on sys.path, and the package is not installed
in the environment, so it is loaded from the directory this file is in, and from nothing
beside it. `python -m agent_sandbox`, with the package on sys.path, works too.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from types import ModuleType


def _package() -> ModuleType:
    if __package__:
        return sys.modules[__package__]
    import importlib.util
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "agent_sandbox", os.path.join(here, "__init__.py"), submodule_search_locations=[here]
    )
    assert spec is not None and spec.loader is not None  # the file beside this one
    pkg = importlib.util.module_from_spec(spec)
    sys.modules["agent_sandbox"] = pkg
    spec.loader.exec_module(pkg)
    return pkg


def _interrupted() -> None:
    """A verb the user interrupted (Ctrl-C) ends as the engine did: by the signal, with
    nothing said -- not with Python's traceback."""
    import signal

    sys.stderr.flush()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.raise_signal(signal.SIGINT)


def main(argv: list[str]) -> int:
    # the streams first, for every verb: a closed or read-only fd 0-2 on /dev/null, the
    # text streams utf-8 with surrogateescape (core.streams)
    import importlib

    importlib.import_module(_package().__name__ + ".core").streams()
    # `init ARGS...`: --init, handed over by the engine (_as_init_py); its words are its own
    if argv[:1] == ["init"]:
        import os

        verb: Callable[..., int] = importlib.import_module(_package().__name__ + ".init").main
        try:
            return verb(argv[1:], environ=os.environ, cwd=os.getcwd())  # the process's, chosen here
        except KeyboardInterrupt:
            _interrupted()
    # `dotfile HOME PROFILE...`: what the dot-files on stdin say, for the engine
    # (_as_dotfile_ask); transitional, until Stage 5a
    if argv[:1] == ["dotfile"]:
        dotfile: Callable[[list[str]], int] = importlib.import_module(_package().__name__ + ".dotfile.bridge").main
        return dotfile(argv[1:])
    if argv != ["self-check"]:
        print("usage: python3 -I agent_sandbox/__main__.py self-check", file=sys.stderr)
        return 2
    check: Callable[[], int] = _package().self_check
    return check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
