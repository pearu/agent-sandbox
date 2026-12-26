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


def _dotfile(argv: list[str]) -> int:
    """`dotfile HOME STATE WHOSE ROLE PROFILE ACCOUNT NAME...`: what the dot-files on stdin
    say, for the engine (_as_dotfile_ask), and the dates of the logins this invocation will
    ask for (profile/login.py's Asked), each as `login`, FILE<TAB>KEYPATH and the date. NAME:
    the installed profiles. Transitional, until Stage 5a."""
    import importlib
    import os

    pkg = _package().__name__
    core, bridge, login = (importlib.import_module(pkg + x) for x in (".core", ".dotfile.bridge", ".profile.login"))
    home, state, whose, role, profile, account, *names = argv
    read = bridge.ask(sys.stdin.buffer.read(), names, home, os.environ)
    out = list(bridge.fields(read, home))
    project = next((p for own, p in read if not own and not isinstance(p, core.Refused)), None)
    contracts = {p.name: p for own, p in read if own}
    asked = login.Asked(whose, role, profile, account)
    for path, keypath, date in login.first(asked, state, os.getcwd(), project, contracts):
        out += ("login", "%s\t%s" % (path, keypath), date)
    sys.stdout.buffer.write("".join(x + "\0" for x in out).encode(core.ENC, core.ERRS))
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["dotfile"]:  # at every launch, and over in 20 ms: no garbage to look for
        import gc

        gc.disable()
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
    if argv[:1] == ["dotfile"]:
        return _dotfile(argv[1:])
    # `apply PROFILES PROJECT HEADER LINE...`: --apply up to its review (_as_apply)
    if argv[:1] == ["apply"]:
        import os

        apply: Callable[..., int] = importlib.import_module(_package().__name__ + ".dotfile.apply").main
        try:
            return apply(argv[1:], os.environ)
        except KeyboardInterrupt:
            _interrupted()
    # `login-expiry FILE KEYPATH...`: when logins expire, one that the first answer lacks
    # (_as_login_expiry)
    if argv[:1] == ["login-expiry"]:
        login: Callable[[list[str]], int] = importlib.import_module(_package().__name__ + ".profile.login").main
        return login(argv[1:])
    if argv != ["self-check"]:
        print("usage: python3 -I agent_sandbox/__main__.py self-check", file=sys.stderr)
        return 2
    check: Callable[[], int] = _package().self_check
    return check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
