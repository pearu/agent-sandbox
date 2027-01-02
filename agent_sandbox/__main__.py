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
from typing import Any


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


def _review(*of: Any, **how: Any) -> int:
    """What a verb that writes the project's file has it reviewed by (core.approval.Review), loaded once it is."""
    import importlib

    status: int = importlib.import_module(_package().__name__ + ".trust").written(*of, **how)
    return status


def main(argv: list[str]) -> int:
    # before core.tidied, and for a question, nothing is there to tidy up: a Ctrl-C ends it, unsaid
    if argv[:1] in (["install"], ["login"], ["which"], ["set-default-agent"], ["list"], ["roles"], ["status"], ["delete"], ["printed"], ["line"], ["join"], ["agents"], ["conda-base"]):
        import signal

        if signal.getsignal(signal.SIGINT) is signal.default_int_handler:
            signal.signal(signal.SIGINT, signal.SIG_DFL)
    # the streams first, for every verb: a closed or read-only fd 0-2 on /dev/null, the
    # text streams utf-8 with surrogateescape (core.streams)
    import importlib

    importlib.import_module(_package().__name__ + ".core").streams()
    # `init ARGS...`: --init (entry.py); its words are its own
    if argv[:1] == ["init"]:
        import os

        verb: Callable[..., int] = importlib.import_module(_package().__name__ + ".init").main
        try:
            return verb(argv[1:], environ=os.environ, cwd=os.getcwd(), review=_review)  # the process's, chosen here
        except KeyboardInterrupt:
            _interrupted()
    # `line ...`: what a line of asb says; many a verb is done there, by main, with its own words
    if argv[:1] == ["line"]:
        import os

        line: Callable[..., int] = importlib.import_module(_package().__name__ + ".entry").main
        return line(argv[1:], os.environ, main)
    # `apply ...`, --apply; `add ...`, its lines alone, for --setup-remote
    if argv[:1] in (["apply"], ["add"]):
        import os

        apply: Callable[..., int] = importlib.import_module(_package().__name__ + ".dotfile.apply").main
        try:
            return apply(argv, os.environ, _review)
        except KeyboardInterrupt:
            _interrupted()
    # `standing PROJECT`: is its .agent-sandbox approved? One word of core.approval.Standing, for
    # the engine (_as_standing); any status but 0 is no answer, and approves nothing
    if argv[:1] == ["standing"]:
        import os

        print(importlib.import_module(_package().__name__ + ".core.approval").standing(argv[1], os.environ["HOME"]).value)
        return 0
    # `review PROJECT ...`, --trust; `source PROJECT ...`, a join's (_as_src_guard)
    if argv[:1] in (["review"], ["source"]):
        import os

        trust = importlib.import_module(_package().__name__ + ".trust")
        try:
            return int({"review": trust.main, "source": trust.source}[argv[0]](argv[1:], os.environ))
        except KeyboardInterrupt:
            _interrupted()
    # `launch ...`, a launch's one question (_as_launch_question): by the review's links, which no other feature imports
    if argv[:1] == ["launch"]:
        import os

        trust = importlib.import_module(_package().__name__ + ".trust")
        try:
            return int(importlib.import_module(_package().__name__ + ".launch.mounted").main(argv[1:], os.environ, trust.judge))
        except KeyboardInterrupt:
            _interrupted()
    # `join ...`, the one question of a session that joins a running role (_as_join_question)
    if argv[:1] == ["join"]:
        import os

        trust = importlib.import_module(_package().__name__ + ".trust")
        return int(importlib.import_module(_package().__name__ + ".launch.joined").main(argv[1:], os.environ, trust.judge))
    # `read ...`, what a launch reads into a store (_as_read)
    if argv[:1] == ["read"]:
        import os

        reads: Callable[..., int] = importlib.import_module(_package().__name__ + ".launch.reads").main
        try:
            return reads(argv[1:], os.environ)
        except KeyboardInterrupt:
            _interrupted()
    # `reset ...`, what a role keeps at a channel or a path (_as_connect_reset)
    if argv[:1] == ["reset"]:
        import os

        reset: Callable[..., int] = importlib.import_module(_package().__name__ + ".launch.reset").main
        return reset(argv[1:], os.environ)
    # `install ...`, --install
    if argv[:1] == ["install"]:
        import os

        install: Callable[..., int] = importlib.import_module(_package().__name__ + ".install").main
        return install(argv, os.environ)
    # `agents ...`, what install.sh reports of them
    if argv[:1] == ["agents"]:
        import os

        agents: Callable[..., int] = importlib.import_module(_package().__name__ + ".install.agents").main
        return agents(argv[1:], os.environ)
    # `conda-base`: that of the host's conda, or nothing, as a launch finds it, for install.sh's question; any status but 0 is no answer
    if argv == ["conda-base"]:
        import os

        print(importlib.import_module(_package().__name__ + ".core.conda").host_said(os.environ))
        return 0
    # `login ...`, --login
    if argv[:1] == ["login"]:
        import os

        account_login: Callable[..., int] = importlib.import_module(_package().__name__ + ".install.login").main
        return account_login(argv[1:], os.environ)
    # `which ...`, the offer of an agent's install, and its binary (_as_install_now)
    if argv[:1] == ["which"]:
        import os

        which: Callable[..., int] = importlib.import_module(_package().__name__ + ".install.launch").which
        return which(argv[1:], os.environ)
    # `set-default-agent ...`, --set-default-agent
    if argv[:1] == ["set-default-agent"]:
        import os

        default: Callable[..., int] = importlib.import_module(_package().__name__ + ".profile.default").main
        return default(argv[1:], os.environ)
    # `list ...`, --list and --list-all
    if argv[:1] == ["list"]:
        import os

        listing: Callable[..., int] = importlib.import_module(_package().__name__ + ".roles.listing").main
        return listing(argv[1:], os.environ)
    # `status ...` and `delete ...`, --status and --delete of a role; `printed`, what the engine joined for the first
    if argv[:1] in (["status"], ["delete"]):
        import os

        module = {"status": "status", "delete": "deletion"}[argv[0]]
        of_role: Callable[..., int] = importlib.import_module("%s.roles.%s" % (_package().__name__, module)).main
        return of_role(argv[1:], os.environ)
    # `roles ...`, --roles
    if argv[:1] == ["roles"]:
        import os

        opening: Callable[..., int] = importlib.import_module(_package().__name__ + ".roles.opening").main
        return opening(argv[1:], os.environ)
    if argv == ["printed"]:
        joined: Callable[..., int] = importlib.import_module(_package().__name__ + ".roles.status").joined
        return joined(sys.stdin.buffer)
    # `remote FILE NAME`: one [remote:NAME] section of FILE, for the engine (_as_remote_eval); `remotes FILE [twice]`: the names of all
    if argv[:1] in (["remote"], ["remotes"]):
        remote = importlib.import_module(_package().__name__ + ".remote")
        return int((remote.main if argv[0] == "remote" else remote.names)(argv[1:]))
    if argv != ["self-check"]:
        print("usage: python3 -I agent_sandbox/__main__.py self-check", file=sys.stderr)
        return 2
    check: Callable[[], int] = _package().self_check
    return check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
