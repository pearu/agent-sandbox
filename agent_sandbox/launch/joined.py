"""WHAT THE AGENT OF A SESSION THAT JOINS A RUNNING ROLE IS STARTED WITH (#504, Stage 5a): its one question, once the role's keeper has admitted it, and under the keeper's lock. The join itself is the engine's (Stage 6).

It goes by what this line's answer handed on, but for what the sandbox that runs was started under, which its keeper has on record: its preset, and is it briefed? A session that joins has files of its own, in a directory of its own in the
briefing's, which the engine removes as it ends."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Mapping
from typing import Any

from ..core import ENC, ERRS, Refused, msg, state_dir
from ..core.module import module
from ..core.questions import Line
from ..core.stores import Store
from . import broker, mounted, prepared, words
from .given import Handed, kept_at
from .told import INSIDE

ANSWER = 3  # the descriptor that the answer goes to, as entry.py's


def main(argv: list[str], environ: Mapping[str, str], judge: Callable[..., tuple[Any, Any]]) -> int:
    """`join PROJECT PROFILES INVOKED PROFILE STORE OWN QUIET`, a join's (_as_join_question): STORE, the role's directory; OWN, the one that the session has for its files, "" where the keeper has no session's. What bash said is on stdin, in groups, and the answer, the
    words behind the agent's program, goes to ANSWER so."""
    project, directory, invoked, name, store, own, quiet = argv
    of, _ = judge(project, directory, invoked, name, environ)
    said = mounted.read("/dev/stdin")
    handed, arguments, role = Handed.read(said["given"][0]), said["session"], Store.of(state_dir(environ), name, *store.split("/")[-2:])
    of = of._replace(role=role.role, slug=lambda path: module(of.contract).slug(path))
    started = role.policy
    briefed = started.get("briefing") == "on" and os.path.isdir(os.path.dirname(own))
    try:
        module(of.contract).runs(Line(arguments=tuple(arguments), joins=role.role))
        asked = words.session(of, role.role, handed, arguments, started.get("preset") == "native", *((INSIDE, INSIDE + "/" + os.path.basename(own)) if briefed else ()))
        x = words.given(of.contract, asked, handed.starts.levels, words.NONE_TO_JOIN, broker.aloud(quiet != "1"))
        if briefed:
            shutil.rmtree(own, ignore_errors=True)  # of a session that was killed, and whose number this one has
            words.laid(x, of.contract, own)
        for at, change in prepared.of_stores(x.changes, of, dict(kept_at(handed.channels, of))):
            prepared.changed(at, change)
    except Refused as e:
        for text in e.messages:
            msg(text)
        return e.status
    with open(ANSWER, "wb") as fh:
        fh.write(mounted.written({"words": [*x.before, *x.own, *x.behind], "end": []}).encode(ENC, ERRS))
    return 0
