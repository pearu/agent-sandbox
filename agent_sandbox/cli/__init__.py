"""The command line's own verbs, the usage and the version, and what the engine plays of a line (#504, Stage 5a). What a line says: core/line.py."""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator, Mapping

from ..core import read_text
from ..core.external import git
from ..core.line import FLAGS, Line, Words


def usage() -> str:
    return read_text(os.path.join(os.path.dirname(os.path.abspath(__file__)), "usage.txt"))


def version(directory: str, env: Mapping[str, str]) -> str:
    """The asb in DIRECTORY, and the build that install.sh wrote there, or the commit of a checkout."""
    def file(name: str) -> str | None:
        try:
            return read_text(os.path.join(directory, name)).rstrip("\n")
        except OSError:
            return None
    number, build = file("VERSION"), file(".build")
    if build is None:
        build = git.described(directory, env)
    return "agent-sandbox %s%s" % (number if number is not None else "unknown", " (%s)" % build if build else "")


# ---- transitional: 5a: the line, as the bash that remains takes it (_as_line has the table of the names) ----

_GIVEN = {"--exec": "_do_exec", "--trust": "_do_trust", "--check": "_do_check", "--status": "_do_status", "--shutdown": "_do_shutdown", "--delete": "_do_delete", "--serve": "_do_serve", "--summarize": "_do_summarize",
          "--roles": "_roles_set", "--profile": "_profile_given", "--role": "_role_flag_set", "--resume": "_do_resume", "--verbose": "_do_verbose", "--all": "_review_all", "--yes": "_review_yes",
          "--ssh-unrestricted": "_ssh_unrestricted"}  # 1 where the line has it
_LAST = {"--profile": "profile", "--ssh-key": "_ssh_key", "--ssh-timeout": "_ssh_timeout", "--preset": "_preset_flag", "--overlay": "_overlay_flag", "--reset": "_reset_connection"}
_EACH = {"--ssh": "_ssh_hosts", "--allow": "_allow_hosts", "--host-port": "_host_ports", "--agent-port": "_agent_ports", "--connect": "_connect_flag", "--agent": "_agent_flag", "--account": "_account_flag"}


def names(x: Line, own: Words, environ: Mapping[str, str]) -> Iterator[tuple[str, str, str]]:
    """What the engine's later phases read of the line X, whose OWN words these are, as typed: `set` or `add`, the variable, and the value."""
    yield from (("set", name, "1") for given, name in _GIVEN.items() if given in x.verbs or x.has(given))
    yield from (("set", name, x.last(flag)) for flag, name in _LAST.items() if x.has(flag))
    yield from (("add", name, v) for flag, name in _EACH.items() for v in x.each(flag))
    if x.has("--ssh") or x.has("--ssh-unrestricted"):
        yield "set", "_ssh_want", "1"
    if x.has("--verbose") or environ.get("AGENT_SANDBOX_VERBOSE") in ("on", "1"):
        yield "set", "_as_quiet", "0"
    if x.verb == "--setup-remote":
        dest, *what = x.words
        yield "set", "_setup_remote", dest
        if what[:1] == ["--port"]:
            yield "set", "_setup_remote_port", what[1]
        elif what:
            yield "set", "_setup_remote_verb", what[0].removeprefix("--")
    # the words that asb starts itself with: a pane, a turn, the loop's holder
    if x.verb == "--roles":
        yield from (("add", "_roles", r) for r in x.words)
        at = own.index("--roles")
        yield from (("add", "_roles_flags", w) for w in _without(own[:at] + own[at + 1 + len(x.words):], "--agent", "--account"))
    if x.verb == "--summarize":
        yield from (("add", "_summ_flags", w) for w in _without(own, "--summarize", "--agent"))
    if x.verb == "--serve":
        yield from (("add", "_serve_given", w) for w in _without(own, "--serve"))
        yield from (("add", "_serve_flags", w) for w in _without(own, "--serve", "--agent"))
    yield "set", "_line_own", str(x.own)


def _without(own: Words, *taken: str) -> Iterator[str]:
    """OWN, a line's words, without the flags TAKEN, each with its value."""
    n = 0
    while n < len(own):
        name, sep, _ = own[n].partition("=")
        used = 2 if name in FLAGS and FLAGS[name].value and not sep else 1
        if name not in taken:
            yield from own[n:n + used]
        n += used


def encoded(fields: Iterable[str]) -> str:
    """FIELDS as bash reads them back, a line each: a mark, so that an empty one is there too, then the text, its backslashes and newlines escaped (`printf %b`)."""
    return "".join(".%s\n" % f.replace("\\", "\\\\").replace("\n", "\\n") for f in fields)
