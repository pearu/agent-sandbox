"""The one question that the engine asks at the start of every line of asb: `line` (#504, Stage 5a).

The line is judged (core/line.py) before anything is read or asked. Then one of two things. A VERB THAT NEEDS NOTHING OF THE ENGINE'S IS DONE HERE, in this process, as the
usage, the version and every refusal are. For any other line THE ANSWER has what the engine's later phases read of the line, and what it goes by of the project's file, by one
reading of it (launch/file.py): who runs (launch/who.py), what its sandbox may reach (launch/reach.py), and what the file and the profile's own say of that role, by the engine's names for it (launch/names.py).

The answer is on fd 3, so that stdin, stdout and stderr stay the user's. Its last record says that it is whole: `ended`, written before a verb is done or a refusal is said, and the
line ends with this process's status, whatever becomes of it;
or `closed`, and the engine plays what stands before it. What a line asks of a person first, the review of the project's file and of its links (trust), is asked here. With none there is no answer, and nothing is run.

No feature: it is the package's, as __main__.py is, and calls the features."""

from __future__ import annotations

import contextlib
import os
import signal
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import NamedTuple

from . import cli, core
from .core import approval, conda, connect, keeper, logins, profiles, proxy, questions, session_base, state_dir, which
from .core.connect import Of
from .core.external import bwrap
from .core.links import Record
from .core.line import LAUNCH, USAGE, Host, Line, read
from .core.module import module
from .core.protected import Guard
from .core.stores import Store
from .core.ways import Ways
from .dotfile import bridge
from .launch import file as launch
from .launch import base, given, names, network, plan, prepared, reach, session, ssh_files, told, who, words
from .trust import STANDS, Trust

ANSWER = 3  # the descriptor that the answer goes to

type Verb = Callable[[list[str]], int]  # __main__.main, of a verb's own words


class Asb(NamedTuple):
    """What only the engine can say: its own path; asb as it was STARTED, by an absolute path, and the name it was INVOKED by; the PROFILES' directory; the TOOLS environment in use, or "";
    the PROJECT's name in the state directory, --login's SCRATCH project and its name there; LC_ALL as asb was called with it, where the package may have another; the MODELS' directory; and is this
    MARKED as a sandbox, by one sign of two, where it runs on the host as far as the other goes? And is it --check's own call for ONE profile of several?"""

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
    one: str


_ON_THE_HOST = {
    "--login": "the login it makes is the account's, for every role on it in every project; a role proposes the line, you run it.",
    "--install": "it downloads the agent there, for every sandbox to run; a role proposes the line, you run it.",
    "--set-default-agent": "agent-sandbox's user config is not inside a sandbox.",
}
OF_NO_AGENT = ("--roles", "--setup-remote")  # and --roles asks for each of its roles itself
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
        if does is None or does[:1] in (["apply"], ["review"]):  # which need a file that gives a policy, if there is one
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
    if x.verb == "--trust":
        return ["review", os.getcwd(), asb.profiles, asb.invoked, x.last("--profile"), *(w.removeprefix("--") for w in ("--all", "--yes") if x.has(w))]
    if x.verb in ("--list", "--list-all"):
        return ["list", asb.profiles, asb.invoked, asb.scratch_project, asb.project if x.verb == "--list" else "", *(x.words or ("",))]
    if x.verb == "--login":
        return ["login", asb.engine, asb.invoked, asb.profiles, asb.tools, asb.started, asb.scratch, asb.scratch_project, asb.lc_all, *("%s=%s" % (f, v) for f in ("--agent", "--account") for v in x.each(f))]
    if x.verb == "--apply":
        return ["apply", asb.engine, asb.invoked, x.last("--profile"), "all" if x.has("--all") else "", "yes" if x.has("--yes") else "", asb.profiles, asb.project, os.getcwd(), *x.words]
    if x.verb == "--init":
        return _init(x.words, asb)
    return None


def _init(words: tuple[str, ...], asb: Asb) -> list[str]:
    """--init's: the words of init/handover.py."""
    model, *own = words
    given = {name: value for name, _, value in (w.partition("=") for w in own) if name.startswith("-")}  # of one given twice, the last
    gpu = [w.removeprefix("--").removesuffix("-gpu") for w in own if w in ("--enable-gpu", "--disable-gpu")]
    shared = "--shared-env" in given
    said: dict[str, str | bool] = {"engine": asb.engine, "invoked": asb.invoked, "slug": asb.project, "profiles": asb.profiles, "models-dir": asb.models, "model": model, "env": given.get("--shared-env", given.get("--env", "")), "shared": shared,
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


def _answer(x: Line, own: tuple[str, ...], live: launch.Live, asb: Asb, environ: Mapping[str, str]) -> list[str]:
    """What the engine plays: what it reads of X, whose OWN words these are, and, but for a line that no agent runs for, who runs. Where the review is due, it is asked for first, and the line judged by the file as it then is."""
    out = list(cli.names(x, own, environ))
    if x.verb == "--roles":
        with _unwound():
            _trust(x, asb, environ).opens()
    if x.verb not in OF_NO_AGENT:
        terminal = os.isatty(0) and os.isatty(2)
        h = who.Host(asb.profiles, asb.engine, asb.invoked, state_dir(environ), asb.project, environ, terminal, terminal and not asb.marked and not environ.get("AGENT_SANDBOX_SERVE_TURN"), asb.one != "")
        w = who.who_runs(x, live, h)
        if isinstance(w, who.Review):
            with _unwound():
                _, declined = _trust(x, asb, environ).asked(launching=True)
            out += (("add", "_links_declined", y.line) for y in declined)
            live = _live(x, asb, environ)
            w = who.who_runs(x, live, h, reviewed=True)
            assert not isinstance(w, who.Review)
        if isinstance(w, launch.Ends):
            raise core.Refused(w.status, w.text)
        r, given_, told_, port, handed = None, None, None, None, None
        starts = isinstance(w, who.Who) and not w.verb and x.verb == LAUNCH  # a session of the agent's
        arguments = (*w.before, *x.command[1:], *w.after) if isinstance(w, who.Who) else ()  # the agent's own
        turn = environ.get("AGENT_SANDBOX_SERVE_TURN", "") if x.verb != "--check" else ""
        if isinstance(w, who.Who) and reach.needed(x):
            try:
                view = None if w.policy is None else w.policy.for_role(w.role or "default")
                r = reach.reach(x, view, environ, os.getcwd())
                purpose = None if w.keeper or w.verb else live.content.purpose if live.content else {}
                given_ = given.given(x, view, given.Host(_of(w, h), environ, asb.invoked, live.there, purpose))
                reach.judged(r, view, _of(w, h).guard, os.getcwd(), given_.preset.value == "native")
                if not w.keeper:
                    reach.working(os.getcwd(), _of(w, h).guard)
                    if r.net.value in session.FILTERS:
                        port = proxy.port(environ)
                if r.broker and not w.keeper:  # a session that joins reads none of them
                    files = ssh_files.judged(ssh_files.Asked(tuple(host for host, _ in r.ssh), r.unrestricted, x.last("--ssh-key"), x.last("--ssh-timeout"), r.net.value), ssh_files.Judge(_of(w, h).guard, os.getcwd(), Ways()))
                    if x.verb == "--check" and (text := ssh_files.not_run(files)):  # a launch says it as it asks ssh
                        core.msg(text)
                told_ = told.told(view, _of(w, h), given_.each, r.briefing.value == "on", turn, starts or x.verb == "--check")
                if starts and told_.start and told_.start.why:
                    raise told.refusal(told_.start, w.role or "default", asb.invoked)
                watched = questions.Told(told_.inbox, told_.summary, told_.context.path, told_.asking.path)
                handed = given.Handed(given_, r, key=x.last("--ssh-key"), timeout=x.last("--ssh-timeout"), port=port.number if port else "", tools=asb.tools,
                                      login=logins.of(w.contract, w.account.name, h.state), sections=bool(w.policy and w.policy.role_globs), session=starts and turn != "summarize" or x.verb == "--serve",
                                      starts=given.Starts(watched, w.of_session, told_.start.text if told_.start else "", turn != "", live.content is not None))
            except core.Refused as e:
                if x.verb != "--check":
                    raise
                w = who.Check((), e.messages, e.status)  # once the file is shown
        if isinstance(w, who.Check):
            out += names.of_check(w)
        else:
            if x.last("--preset") == "none" and any(x.has(f) for f in ("--ssh", "--ssh-unrestricted", "--allow")):
                core.msg("--ssh*/--allow do nothing under --preset none: there is no sandbox to open")
            for text in w.said:
                core.msg(text)
            if r and given_ and told_:
                loud = cli.verbose(x, environ)
                for always, text in (*r.said, *given_.said, *((True, t) for t in given_.lacking)):
                    if always or loud:
                        core.msg(text)
                if (starts or x.verb == "--serve") and not turn:
                    for what, k in ("context", told_.context), ("asking", told_.asking):
                        if k.why:
                            core.msg("role '%s': %s; no %s file is written" % (w.role or "default", k.why, what))
                of_told = [*names.of_told(told_, w.of_session)]
                if x.verb != "--check" and not w.keeper:
                    for text in (*session.unheard(x, r), *network.unheard(x, view, r, environ), *([port.said] if port and port.said else [])):
                        core.msg(text)
                    try:
                        bwrap.checked(environ)
                    except core.Refused as e:
                        out += names.of_bwrap(e, w)
                out += [*names.of_reach(r), *(names.of_proxy(port.number) if port else ()), *names.of_given(given_), *of_told]
            out += _who(w, x, live, h, handed)
            if r and x.verb in (LAUNCH, "--exec"):  # the last that may refuse it
                module(w.contract).runs(questions.Line(x.verb == "--exec", names.word_of(w, x), x.command if x.verb == "--exec" else arguments))
            if starts and not reach.needed(x):  # with no sandbox, and so with no briefing and no store
                alone = questions.Session(w.role or "default", os.getcwd(), environ["HOME"], arguments, lambda path: prepared.content(path, _of(w, h).guard))
                out += names.of_words(words.given(w.contract, alone, w.of_session, words.NO_SANDBOX, lambda always, text: core.msg(text) if always or cli.verbose(x, environ) else None))
            if x.verb == "--check" and r and given_ and told_:
                of = _of(w, h)
                from .launch import check, mounted

                account = base.Account(w.account.name, w.account.directory) if w.account.name else None
                for text in plan.hidden(w.contract, w.policy, of.role)[1]:
                    core.msg(text)
                says = _asks(out, w, account, Store.of(h.state, w.contract.name, h.project, of.role), asb, environ)
                if not {*w.named.words[1:2]} & {*w.contract.verbs}:  # a session of the agent's, by the words that the file gives it: --check itself takes none
                    says["session"] = [*w.named.words[1:]]
                looks = mounted.looked(of, core.session_base(environ) + "/check", says, environ, _trust(x, asb, environ, w.contract.name))
                if told_.start and told_.start.why:  # a launch ends at it, before it comes to a link
                    looks = looks._replace(refuses=[("", told.refusal(told_.start, of.role, asb.invoked)), *looks.refuses], asks=())
                seen = check.Seen(w, r, given_, told_, module(w.contract), of, asb.invoked)
                out += names.of_looks(check.text(seen, looks, account, environ, cli.verbose(x, environ), approval.standing(os.getcwd(), environ["HOME"]) not in STANDS))
    if x.verb == "--check" and not asb.one:
        named = w.contract.name if isinstance(w, who.Who) and w.named.words and not x.command else ""
        if status := _trust(x, asb, environ, named).checked(x.has("--all")):
            raise core.Refused(status)  # which it has said
    return [v for record in (*names.handed((*out, *names.of_file(live))), ("closed", "", "")) for v in record]


@contextlib.contextmanager
def _unwound() -> Iterator[None]:
    """A Ctrl-C while a person is asked: what is half made is taken away, and the line ends by it, unsaid. Else it ends the question of the line at once (__main__.py)."""
    if signal.getsignal(signal.SIGINT) is not signal.SIG_DFL:  # ignored, or a test's
        yield
        return
    signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        yield
    except KeyboardInterrupt:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.raise_signal(signal.SIGINT)
    finally:
        signal.signal(signal.SIGINT, signal.SIG_DFL)


def _trust(x: Line, asb: Asb, environ: Mapping[str, str], named: str = "") -> Trust:
    """The review for X, by the profile that it chose, or the one of the agent that is NAMED."""
    return Trust.of(os.getcwd(), asb.profiles, asb.invoked, named or x.last("--profile"), environ)


def _asks(handed: Iterable[names.Name], w: who.Who, account: base.Account | None, store: Store, asb: Asb, environ: Mapping[str, str]) -> dict[str, list[str]]:
    """What the engine would hand a launch of W in the role that has STORE, by its groups (_as_launch_question), one of them what it was HANDED here."""
    agent_ = which.Agent("", "")
    with contextlib.suppress(core.Refused):  # it is not installed: --check goes on
        agent_ = which.binary(w.named.words[0] if w.named.words else w.contract.command, w.contract, w.whose, asb.engine, asb.invoked, environ)
    return {"given": [value for _, name, value in handed if name == "_given"], "role": [store.path, *(account or ("", "")), "", ""], "agent": [agent_.path, agent_.directory],
            "locale": [asb.lc_all] if asb.lc_all else []}


def _of(w: who.Who, h: who.Host) -> Of:
    """What a line of [connect] is read beside, for W."""
    c, home = w.contract, h.environ["HOME"]
    guard = Guard(home, h.state, conda.placed(h.environ)[0], c.base.path, c.accounts.files, session_base(h.environ))
    return Of(c, guard, os.getcwd(), w.role or "default", lambda path: module(c).slug(path))


def _who(w: who.Who, x: Line, live: launch.Live, h: who.Host, handed: given.Handed | None) -> Iterator[names.Name]:
    """W, and what the file that the line goes by and the profile's own say, for the role that is meant; and what is HANDED to its launch, with where that role has its stores."""
    c, role, home = w.contract, w.role or "default", h.environ["HOME"]
    running = Store.of(h.state, c.name, h.project, role)
    versions = {os.path.basename(w.binary.directory) if w.binary else "", running.on(True).version if keeper.live(running.path) else ""} - {""}
    yield from names.of_who(w, x, versions)
    yield "set", "_links_view", Record(os.getcwd(), home).view(c.name, role)
    if w.policy is not None:
        yield from bridge.played(w.policy, home, role)

    of = _of(w, h)
    if x.verb == "--reset":
        from .launch import reset

        try:
            yield from (("add", "_reset_places", word) for p in reset.places(x.last("--reset"), of) for word in p)
        except connect.Bad as e:
            raise core.Refused(1, "connect (--reset): %s" % e) from e

    def slug(path: str) -> str:
        return of.slug(os.path.realpath(home + path[1:] if path[:1] == "~" else path) if path else of.project)

    yield from names.of_contract(c, slug, looks=x.verb in who.LOOKS)
    if handed:
        hide, said = plan.hidden(c, w.policy, role)
        section = w.policy.for_role(role).of_profile(c.name) if w.policy and c.name in w.policy.profiles else ()
        yield from names.of_handed(handed._replace(hide=tuple(hide), said=tuple(said), section=tuple((e.key, e.value) for e in section)))
