"""What --init leaves to the user, said at its end: the lines the model gained that the
file's existing sections lack, each section's with its --apply line; then the next steps."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

from .. import core
from ..core import syntax, text as T

if TYPE_CHECKING:
    from . import Run
    from .writes import Left


def _lacks(df_lines: list[str], head: str, rendered: str) -> list[str]:
    """The rendered section's lines that the file's section HEAD lacks: a key whose KEY it
    lacks, or a bare line it lacks verbatim; a line it has commented out is the user's
    choice, and a key's value is never compared (_init_missing)."""
    want = syntax.header(head)
    have, keys, cur = set(), set(), ""
    for x in df_lines:
        if h := syntax.header(x):
            cur = h
            continue
        if cur != want:
            continue
        y = syntax.norm(x.lstrip(T.SPACE + "#"))
        if y:
            have.add(y)
            keys.add(syntax.key(y))
    it = iter(rendered.split("\n"))
    for x in it:  # the lines after the header, the first `[` line
        if x.startswith("["):
            break
    out = []
    for x in it:
        y = syntax.norm(x)
        if not y:
            continue
        k = syntax.key(y)
        if (k and k not in keys) or (not k and y not in have):
            out.append(y)
    return out


def missing(run: Run) -> int:
    """The lines model MODEL has now that the file's existing sections lack, said with
    the --apply line for each section; a header that comes twice is said in one --apply.
    How many they are."""
    if not run.plan.chk:
        return 0
    df_lines = core.read_lines(run.df)
    groups: dict[str, dict[str, None]] = {}  # each header's lines, in the order first found
    for head, rendered in run.plan.chk:
        hd = (head.split("]", 1)[0] + "]").removeprefix("# ")
        if miss := [x for x in _lacks(df_lines, hd, rendered) if (hd, x) not in run.completion.skip]:
            groups.setdefault(hd, {}).update(dict.fromkeys(miss))
    n = sum(map(len, groups.values()))
    applies = "".join("    %s --apply %s\n" % (run.invoked, " ".join(map(T.quote, [hd, *ls]))) for hd, ls in groups.items())
    if n:
        core.say("\n")
        core.msg("--init: %d line%s model '%s' has now that your .agent-sandbox lacks -- --init does not write into an existing file; add %s with:" % (
            n, "" if n == 1 else "s", run.model, "it" if n == 1 else "them"))
        core.say(applies)
    return n


_GH = re.compile(r"^%s*gh%s*=%s*read-(only|write)" % (T.S, T.S, T.S))


def next_steps(run: Run, nmiss: int, left: Left) -> None:
    """What is left to the user, said: NMISS, the lines missing() said; LEFT, what the
    writes left."""
    out, inv, model = [], run.invoked, run.model
    out.append("\nNext, yours:\n")
    if nmiss:
        out.append("  - the --apply line%s above: what model '%s' gained that your existing sections lack\n" % ("" if nmiss == 1 else "s", model))
    out.append("  - read .agent-sandbox and the purpose files in .asb/roles/; add what this project needs\n")
    out.append("    (hosts to [allow], paths a role reads as read-only lines in its own [connect:...] section;\n")
    out.append("    what a role does in this project in .asb/roles/<role>.addendum.md, not in its purpose file,\n")
    out.append("    which --init keeps the model's)\n")
    e = run.env
    if e is not None and e.given.default:
        out.append("  - the environment is the default, %s (--conda-base sandbox: this project's own), as no\n" % e.given.name)
        out.append("    --env was given and nothing names a conda base; for another, or none, give the first\n")
        out.append("    --init --env NAME or --no-env (a re-run keeps what .agent-sandbox has)\n")
    if e is None:
        out.append("  - no --env: the environment's lines (the [conda] sections, the lines naming ENVPATH) are\n")
        out.append("    commented out; %s --init %s --env NAME, run again, completes them with NAME's prefix\n" % (inv, model))
        out.append("    and changes nothing else\n")
    elif run.completion.left:
        out.append("  - the environment's line%s left above: yours to complete, by hand\n" % ("" if len(run.completion.left) == 1 else "s"))
    if left.setup_left:
        out.append("  - the left-over setup role %s above: yours to remove\n" % left.setup_left)
    gh = any(map(_GH.match, core.read_lines(run.df)))
    if gh and not os.path.isfile(run.home + "/.config/gh/hosts.yml"):
        out.append("  - gh auth login            the roles read GitHub with your gh login, and you have none yet\n")
    # the review this run ran (T57) leaves nothing to say once it approved
    if left.cbrev:
        if not run.trusted_now():
            out.append("  - %s --trust            the review, then the approval\n" % inv)
    elif run.writer.wrote:
        out.append("  - %s --trust            the review, then the approval\n" % inv)
    if left.nbuilt and e is not None:  # an environment not built yet: one is given
        nbl = ", ".join(left.nbuilt)
        one = len(left.nbuilt) == 1
        out.append("  - the environment %s is not built yet, so %s %s none: %s --role %s claude builds it,\n" % (
            e.given.name, nbl, "has" if one else "have", inv, run.tpl.setup))
        out.append("    then %s --init %s again (no flags needed: the file has them) clones it for %s\n" % (inv, model, "it" if one else "each"))
    if run.plan.insts:
        out.append("  - %s --check --role NAME  what a role has (%s)\n" % (inv, " ".join(x[0] for x in run.plan.insts)))
    for a, _ in run.plan.gfiles:
        out.append("  - %s --role %s-<N> claude  an instance for each <N> you choose; --check --role %s-<N> shows what it has\n" % (inv, a, a))
    core.say("".join(out))
