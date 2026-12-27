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
    """`dotfile HOME STATE WORD... -- NAME...`: what the dot-files on stdin say, for the engine
    (_as_dotfile_ask), and what else the invocation asked, in WORDs (dotfile/asked.py):
    the agent of its roles, the line's forms, and the dates of the logins it will ask for, each
    as `login`, FILE<TAB>KEYPATH and login.py's word of it; and of a project's file, read here, what a launch
    goes by (dotfile/launch.py). NAME: the installed profiles. Whatever fails here ends the process, and the engine takes no answer
    that is not closed. Transitional, until Stage 5a."""
    import importlib
    import os

    pkg = _package().__name__
    core, bridge, launch, login, policy = (importlib.import_module(pkg + x) for x in (".core", ".dotfile.bridge", ".dotfile.launch", ".profile.login", ".core.policy"))
    (home, state), rest = argv[:2], argv[2:]
    cut = rest.index("--")
    asked = bridge.Asked.read(rest[:cut])
    read = bridge.ask(sys.stdin.buffer.read(), rest[cut + 1:], home, os.environ)
    live = launch.asked(rest[:cut], home, os.environ, rest[cut + 1:])
    if live:
        read.append(("", live.policy or policy.read("")))
        asked = asked._replace(roles=asked.roles or (live.role.name or "default",))
    out = list(bridge.fields(read, home, asked))
    if asked.whose:
        # the project's file; the empty text beside it is one that says nothing
        said = [p for own, p in read if not own and not isinstance(p, core.Refused)]
        agents = asked.agents(next((p for p in said if p.lines), policy.read("")))
        contracts = {p.name: p for own, p in read if own}
        found = login.of_launch(state, asked.profile, agents[0], contracts) if asked.whose == "launch" else None
        if found:
            out += ("login", "%s\t%s" % found[:2], found[2])
    out += launch.fields(launch.of_live(live) if live else ())
    sys.stdout.buffer.write("".join(x + "\0" for x in out).encode(core.ENC, core.ERRS))
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["dotfile"]:  # at every launch, and over in 20 ms: no garbage to look for
        import gc

        gc.disable()
    # before core.tidied, and for a question, nothing is there to tidy up: a Ctrl-C ends it, unsaid
    if argv[:1] in (["install"], ["login"], ["which"], ["version"], ["account"], ["set-default-agent"], ["default"], ["to-check"], ["list"], ["roles"], ["status"], ["delete"], ["printed"]):
        import signal

        if signal.getsignal(signal.SIGINT) is signal.default_int_handler:
            signal.signal(signal.SIGINT, signal.SIG_DFL)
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
    # `held ...`: what runs of the project, for the engine's gate
    if argv[:1] == ["held"]:
        what_runs: Callable[[list[str]], int] = importlib.import_module(_package().__name__ + ".dotfile.launch").main
        return what_runs(argv[1:])
    # `apply ...`, --apply (_as_apply); `add ...`, its lines alone, for --setup-remote
    if argv[:1] in (["apply"], ["add"]):
        import os

        apply: Callable[..., int] = importlib.import_module(_package().__name__ + ".dotfile.apply").main
        try:
            return apply(argv, os.environ)
        except KeyboardInterrupt:
            _interrupted()
    # `standing PROJECT`: is its .agent-sandbox approved? One word of core.approval.Standing, for
    # the engine (_as_standing); any status but 0 is no answer, and approves nothing
    if argv[:1] == ["standing"]:
        import os

        print(importlib.import_module(_package().__name__ + ".core.approval").standing(argv[1], os.environ["HOME"]).value)
        return 0
    # `review HOW PROJECT ...`: the review of its .agent-sandbox (_as_review)
    if argv[:1] == ["review"]:
        import os

        review: Callable[..., int] = importlib.import_module(_package().__name__ + ".trust").main
        try:
            return 3 if review(argv[1:], os.environ) else 0  # 1 is Python's own too, of an exception
        except KeyboardInterrupt:
            _interrupted()
    # `install ...`, --install
    if argv[:1] == ["install"]:
        import os

        install: Callable[..., int] = importlib.import_module(_package().__name__ + ".install").main
        return install(argv, os.environ)
    # `login ...`, --login
    if argv[:1] == ["login"]:
        import os

        account_login: Callable[..., int] = importlib.import_module(_package().__name__ + ".install.login").main
        return account_login(argv[1:], os.environ)
    # `which ...`, the agent's binary (_as_resolve_bin); `version ...`, how one is said (_as_version_said); `account ...`,
    # an account's directory (_as_account_dir)
    if argv[:1] in (["which"], ["version"], ["account"]):
        import os

        launch: Callable[..., int] = getattr(importlib.import_module(_package().__name__ + ".install.launch"), argv[0])
        return launch(argv[1:], os.environ)
    # `set-default-agent ...`, --set-default-agent; `default ...` and `to-check ...`, what a verb with no agent takes
    if argv[:1] in (["set-default-agent"], ["default"], ["to-check"]):
        default: Callable[[list[str]], int] = importlib.import_module(_package().__name__ + ".profile.default").verb
        return default(argv)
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
    # `remote FILE NAME`: one [remote:NAME] section of FILE, for the engine (_as_remote_eval)
    if argv[:1] == ["remote"]:
        remote: Callable[[list[str]], int] = importlib.import_module(_package().__name__ + ".remote").main
        return remote(argv[1:])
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
