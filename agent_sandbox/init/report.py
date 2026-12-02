"""What --init leaves to the user, said at its end: the lines the model gained that the
file's existing sections lack, each section's with its --apply line; then the next steps."""

import os
import re

from .. import core
from . import text as T


def lacks(df_lines, head, rendered):
    """The rendered section's lines that the file's section HEAD lacks: a key whose KEY it
    lacks, or a bare line it lacks verbatim; a line it has commented out is the user's
    choice, and a key's value is never compared (_init_missing)."""
    want = T.header(head)
    have, keys, cur = [], [], ""
    for x in df_lines:
        h = T.header(x)
        if h:
            cur = h
            continue
        if cur != want:
            continue
        y = x.lstrip(T.SPACE)
        while y.startswith("#"):
            y = y[1:].lstrip(T.SPACE)
        y = T.norm(y)
        if y:
            have.append(y)
            keys.append(T.key(y))
    out, on = [], False
    for x in T.herestring(rendered):
        if not on:
            on = x.startswith("[")
            continue
        y = T.norm(x)
        if not y:
            continue
        k = T.key(y)
        if (k and k not in keys) or (not k and y not in have):
            out.append(y)
    return out


def quote(word):
    """WORD quoted for a shell, '...' (_init_q)."""
    return "'" + word.replace("'", "'\\''") + "'"


def missing(run):
    """The lines model MODEL has now that the file's existing sections lack, said with
    the --apply line for each section; a header that comes twice is said in one --apply."""
    run.nmiss = 0
    if not run.plan.chk:
        return
    with open(run.df, encoding=core.ENC, errors=core.ERRS) as fh:
        df_lines = T.lines(fh.read())
    mh, mm = [], []
    for head, rendered in run.plan.chk:
        hd = head.split("]", 1)[0] + "]"
        if hd.startswith("# "):
            hd = hd[2:]
        miss = [x for x in lacks(df_lines, hd, rendered) if (hd, x) not in run.completion.skip]
        if not miss:
            continue
        if hd not in mh:
            mh.append(hd)
            mm.append([])
        j = mh.index(hd)
        for x in miss:
            if x not in mm[j]:
                mm[j].append(x)
    applies = ""
    for hd, ls in zip(mh, mm):
        applies += "    %s --apply %s%s\n" % (run.invoked, quote(hd), "".join(" " + quote(x) for x in ls))
        run.nmiss += len(ls)
    if run.nmiss:
        core.say("\n")
        n = run.nmiss
        core.msg("--init: %d line%s model '%s' has now that your .agent-sandbox lacks -- --init does not write into an existing file; add %s with:" % (
            n, "" if n == 1 else "s", run.model, "it" if n == 1 else "them"))
        core.say(applies)


def next_steps(run):
    say, inv, model = [], run.invoked, run.model
    say.append("\nNext, yours:\n")
    if run.nmiss:
        say.append("  - the --apply line%s above: what model '%s' gained that your existing sections lack\n" % ("" if run.nmiss == 1 else "s", model))
    say.append("  - read .agent-sandbox and the purpose files in .asb/roles/; add what this project needs\n")
    say.append("    (hosts to [allow], paths a role reads as read-only lines in its own [connect:...] section;\n")
    say.append("    what a role does in this project in .asb/roles/<role>.addendum.md, not in its purpose file,\n")
    say.append("    which --init keeps the model's)\n")
    if not run.env:
        say.append("  - no --env: the environment's lines (the [conda] sections, the lines naming ENVPATH) are\n")
        say.append("    commented out; %s --init %s --env NAME, run again, completes them with NAME's prefix\n" % (inv, model))
        say.append("    and changes nothing else\n")
    elif run.completion.left:
        say.append("  - the environment's line%s left above: yours to complete, by hand\n" % ("" if len(run.completion.left) == 1 else "s"))
    if run.setup_left:
        say.append("  - the left-over setup role %s above: yours to remove\n" % run.setup_left)
    with open(run.df, encoding=core.ENC, errors=core.ERRS) as fh:
        gh = any(re.match(r"^%s*gh%s*=%s*read-(only|write)" % (T.S, T.S, T.S), x) for x in T.lines(fh.read()))
    if gh and not os.path.isfile(run.home + "/.config/gh/hosts.yml"):
        say.append("  - gh auth login            the roles read GitHub with your gh login, and you have none yet\n")
    # the review this run ran (T57) leaves nothing to say once it approved
    if run.cbrev:
        if not run.trusted_now():
            say.append("  - %s --trust            the review, then the approval\n" % inv)
    elif run.writer.wrote:
        say.append("  - %s --trust            the review, then the approval\n" % inv)
    if run.nbuilt:
        nbl = ", ".join(run.nbuilt)
        one = len(run.nbuilt) == 1
        say.append("  - the environment %s is not built yet, so %s %s none: %s --role %s claude builds it,\n" % (
            run.env, nbl, "has" if one else "have", inv, run.tpl.setup))
        say.append("    then %s --init %s again (no flags needed: the file has them) clones it for %s\n" % (inv, model, "it" if one else "each"))
    if run.plan.insts:
        say.append("  - %s --check --role NAME  what a role has (%s)\n" % (inv, " ".join(x[0] for x in run.plan.insts)))
    for a in run.globs:
        say.append("  - %s --role %s-<N> claude  an instance for each <N> you choose; --check --role %s-<N> shows what it has\n" % (inv, a, a))
    core.say("".join(say))
