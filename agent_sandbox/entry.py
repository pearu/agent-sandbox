"""The one question that the engine asks at the start of every line of asb: `line` (#504, Stage 5a).

The line is judged (core/line.py) before anything is read or asked. Then one of two things. A VERB THAT NEEDS NOTHING OF THE ENGINE'S IS DONE HERE, in this process, as the
usage, the version and every refusal are. For any other line THE ANSWER has what the engine's later phases read of the line, and what it goes by of the project's file, by one
reading of it (launch/file.py).

The answer is on fd 3, so that stdin, stdout and stderr stay the user's. Its last record says that it is whole: `ended`, written before a verb is done or a refusal is said, and the
line ends with this process's status, whatever becomes of it; or `closed`, and the engine plays what stands before it. With neither there is no answer, and nothing is run.

No feature: it is the package's, as __main__.py is, and calls the features."""

from __future__ import annotations

import contextlib
import os
import signal
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import NamedTuple

from . import cli, core
from .core import agent, policy, profiles, state_dir
from .core.contract import Contract
from .core.line import LAUNCH, USAGE, Host, Line, read
from .dotfile import bridge
from .dotfile.asked import Asked
from .launch import file as launch
from .profile import login

ANSWER = 3  # the descriptor that the answer goes to

type Verb = Callable[[list[str]], int]  # __main__.main, of a verb's own words


class Asb(NamedTuple):
    """What only the engine can say: its own path; asb as it was STARTED, by an absolute path, and the name it was INVOKED by; the PROFILES' directory; the TOOLS environment in use, or "";
    the PROJECT's name in the state directory, --login's SCRATCH project and its name there; LC_ALL as asb was called with it, where the package may have another; the MODELS' directory; and is this
    MARKED as a sandbox, by one sign of two, where it runs on the host as far as the other goes?"""

    engine: str
    started: str
    invoked: str
    profiles: str
    tools: str
    project: str
    scratch: str
    scratch_project: str
    lc_all: str
    models: str
    marked: str


_ON_THE_HOST = {
    "--login": "the login it makes is the account's, for every role on it in every project; a role proposes the line, you run it.",
    "--install": "it downloads the agent there, for every sandbox to run; a role proposes the line, you run it.",
    "--set-default-agent": "agent-sandbox's user config is not inside a sandbox.",
}
_STOPS_OR_LOOKS = ("--status", "--shutdown")  # at what runs: such a line needs no file


def main(argv: list[str], environ: Mapping[str, str], verb: Verb) -> int:
    """`line` and Asb's words, then `--` and the line's own. VERB does one that needs nothing of the engine's."""
    n = len(Asb._fields)
    asb, words = Asb(*argv[:n]), tuple(argv[n + 1:])
    try:
        x = read(words, Host(asb.invoked, environ, lambda w: profiles.named(asb.profiles, w) is not None, lambda f: os.access(f, os.R_OK), lambda: _models(asb.models)))
        if asb.marked and x.verb in _ON_THE_HOST:
            raise core.Refused(2, "%s runs on the host: %s" % (x.verb, _ON_THE_HOST[x.verb]))
        does = _here(x, asb)
        if does is None or does[:1] == ["apply"]:
            live = _live(x, asb, environ)
            if does is None:
                _say(_answer(x, words[:x.own], live, asb, environ))
                return 0
    except core.Refused as e:
        _say(["ended"])
        for m in e.messages:
            core.msg(m)
        return e.status
    _say(["ended"])
    if x.verb in (USAGE, "--version"):
        return _print(cli.usage() if x.verb == USAGE else cli.version(os.path.dirname(asb.engine), environ) + "\n")
    if signal.getsignal(signal.SIGINT) is signal.SIG_DFL:  # till here a Ctrl-C ends the question unsaid (__main__.py); what one does to the verb is the verb's
        signal.signal(signal.SIGINT, signal.default_int_handler)
    return verb(does)


def _say(fields: Iterable[str]) -> None:
    with open(ANSWER, "wb") as fh:
        fh.write(cli.encoded(fields).encode(core.ENC, core.ERRS))


def _print(text: str) -> int:
    """TEXT to the user's stdout. Written past Python's buffer, whose own words at the end would be a traceback's: a reader that has gone ends it with nothing said."""
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    left = text.encode(core.ENC, core.ERRS)
    try:
        while left:
            left = left[os.write(1, left):]
    except OSError as e:
        core.msg("not all of it could be written: %s" % e.strerror)
        return 1
    return 0


def _models(directory: str) -> str:
    from .init import shipped  # a third of the package: for a line of --init's alone

    return shipped(directory)


def _here(x: Line, asb: Asb) -> list[str] | None:
    """The words of the verb that does the line X, none for the usage and the version; None: a line that goes on in the engine."""
    if x.verb in (USAGE, "--version"):
        return []
    if x.verb == "--install":
        return ["install", asb.profiles, asb.invoked, asb.tools, *x.words[::2]]  # AGENT --from FILE --sha256 SUM
    if x.verb == "--set-default-agent":
        return ["set-default-agent", asb.profiles, asb.invoked, asb.engine, *x.words]
    if x.verb in ("--list", "--list-all"):
        return ["list", asb.profiles, asb.invoked, asb.scratch_project, asb.project if x.verb == "--list" else "", *(x.words or ("",))]
    if x.verb == "--login":
        return ["login", asb.engine, asb.invoked, asb.profiles, asb.tools, asb.started, asb.scratch, asb.scratch_project, asb.lc_all, *("%s=%s" % (f, v) for f in ("--agent", "--account") for v in x.each(f))]
    if x.verb == "--apply":
        return ["apply", asb.engine, asb.invoked, x.last("--profile"), "all" if x.has("--all") else "", asb.profiles, asb.project, os.getcwd(), *x.words]
    if x.verb == "--init":
        return _init(x.words, asb)
    return None


def _init(words: tuple[str, ...], asb: Asb) -> list[str]:
    """--init's: the words of init/handover.py."""
    model, *own = words
    given = {name: value for name, _, value in (w.partition("=") for w in own) if name.startswith("-")}  # of one given twice, the last
    gpu = [w.removeprefix("--").removesuffix("-gpu") for w in own if w in ("--enable-gpu", "--disable-gpu")]
    shared = "--shared-env" in given
    said: dict[str, str | bool] = {"engine": asb.engine, "invoked": asb.invoked, "slug": asb.project, "models-dir": asb.models, "model": model, "env": given.get("--shared-env", given.get("--env", "")), "shared": shared,
            "gpu": gpu[-1] if gpu else "", "env-dir": given.get("--env-dir", ""), "env-dir-set": "--env-dir" in given, "conda-base": given.get("--conda-base", ""), "conda-base-set": "--conda-base" in given,
            "no-env": "--no-env" in given}
    return ["init", *(w for k, v in said.items() for w in ("--" + k, str(int(v)) if isinstance(v, bool) else v)), "--", *(w for w in own if not w.startswith("-"))]


def _live(x: Line, asb: Asb, environ: Mapping[str, str]) -> launch.Live:
    """The project's file, as it is read for X. Refused: it gives no policy; a line that stops what runs, or looks at it, goes on, and says so."""
    live = launch.read(os.getcwd(), environ["HOME"], launch.Line(x.last("--role") if x.has("--role") else None, environ.get("AGENT_SANDBOX_ROLE", ""), asb.invoked, x.verb != "--check"), profiles.names(asb.profiles))
    if live.read.refused:
        if x.verb not in _STOPS_OR_LOOKS:
            raise core.Refused(1, live.read.refused)
        core.msg(live.read.refused)
    return live


def _answer(x: Line, own: tuple[str, ...], live: launch.Live, asb: Asb, environ: Mapping[str, str]) -> Iterator[str]:
    """What the engine plays: the files' steps; what it reads of X, whose OWN words these are; and what the line goes by of the project's file."""
    yield from _steps(x, live, asb, environ)
    yield from ("line", "", "")
    for record in cli.names(x, own, environ):
        yield from record
    yield from launch.answer(live)


def _steps(x: Line, live: launch.Live, asb: Asb, environ: Mapping[str, str]) -> Iterator[str]:
    """Those of every profile's own file, of the empty text and of the project's, each closed by the key that the engine finds it by; and the login whose date a launch asks for."""
    home, installed = environ["HOME"], profiles.names(asb.profiles)
    texts = [(os.path.join(asb.profiles, n), _text(os.path.join(asb.profiles, n, "agent-sandbox"))) for n in installed] + [("", "")]
    asked = Asked((x.role[0] or live.role.name or "default",), tuple(x.forms))
    said = bridge.ask("".join("%s\0%s\0" % t for t in texts).encode(core.ENC, core.ERRS), installed, home, environ)
    project = live.policy or policy.read("")
    keys = ["%s:%s" % t for t in texts] + [":" + (live.content.text if live.content is not None else "")]
    for key, one in zip(keys, [*said, ("", project)], strict=True):
        yield from bridge.steps(one, home, asked)
        yield from ("-", "end", key)
    if x.verb in (LAUNCH, "--exec", "--serve", "--summarize"):
        named = x.last("--profile") or (os.path.basename(x.command[0]) if x.command and x.verb != "--exec" else "")
        with contextlib.suppress(core.Refused):  # the line's forms: the engine says it
            found = login.of_launch(state_dir(environ), named, agent.of_role(asked.of(project)[0], asked.forms, project), {c.name: c for _, c in said if isinstance(c, Contract)})
            if found:
                yield from ("login", "%s\t%s" % found[:2], found[2])


def _text(path: str) -> str:
    try:
        return core.read_text(path)
    except OSError:
        return ""
