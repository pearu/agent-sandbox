"""WHAT `--check` SAYS, of the lines that the package makes and the engine prints at their place (#504, Stage 5a): two sections, of what is on the host and has a name that asb did not choose.

EACH IS A TEXT, "" where there is nothing to say. A NAME IS SHOWN, NEVER SENT: whoever may write in the agent's state directory or in a conda environment chooses the names there, so of a character
in one that does not print, a tab and a line break among them, its bytes are shown."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterable, Iterator, Mapping

from ..core import conda, tilde
from ..core.connect import Of, Outside, filled, reading
from ..core.policy import Header, Policy
from ..core.terminal import shown
from ..core.text import awk_fields, quote, realpath_s
from ..core.values import under
from .given import Given


def _section(head: str, rows: Iterable[str]) -> str:
    """The HEAD and the ROWS under it, or "" with none."""
    found = ["  " + shown(x) for x in rows]
    return "\n".join(["", shown(head), *found, ""]) if found else ""


def unread(prefix: str, p: Policy | None, of: Of, each: Mapping[str, Given], invoked: str) -> str:
    """The source trees of the active conda environment, at PREFIX, "" for none, that the role cannot read, by what EACH path is given; its imports of them fail inside. With the line for `INVOKED --apply` that
    declares one, in the role's own section where the file P has sections for roles."""
    home = of.guard.home
    own = of.role != "default" and p is not None and any(isinstance(x, Header) and x.names_roles for x in p.lines)
    section = "[connect:%s]" % of.role if own else "[connect]"

    def row(path: str) -> str:
        line = reading(path, of)
        how = "its path cannot be written as a line of [connect]" if not line else "to declare it: %s --apply %s %s" % (invoked, quote(section), quote(line)) if shown(line) == line else "its name does not print here, and so no line to declare it is shown"
        return "%s -- its imports fail inside; %s" % (tilde(path, home), how)

    # what the role has under its own name; an `own` place is empty, and one from `outside:` shows another's files
    has = [of.project, *(k for k, g in each.items() if "/" in k and g.mode != "own" and not isinstance(g.source, Outside))]
    sources = conda.sources(prefix) if prefix and os.path.isdir(prefix + "/conda-meta") else []
    return _section("The conda env %s imports from source trees this role cannot read (editable installs):" % tilde(prefix, home), (row(s) for s in sources if not any(under(s, d) for d in has)))


def unclassified(p: Policy | None, of: Of) -> str:
    """What is in the agent's state directory and the profile has no word for (#82): no channel's path, `hide` or `visible` line, nor an account's file, or one of the project's file P. It is the native one,
    read-write, and every project's; so it is said, to be decided. Of an entry that is named only in part, what is."""
    return _section("Unclassified in %s  (no channel, hide or visible line: the native path, read-write, and every project's)" % tilde(of.contract.base.path, of.guard.home), _entries(p, of))


def _entries(p: Policy | None, of: Of) -> Iterator[str]:
    c, base = of.contract, of.contract.base.path
    names: list[str] = []
    with contextlib.suppress(OSError):
        names = sorted(os.listdir(base) if base else (), key=lambda n: (n[0] == ".", n))
    own = (w for e in (p.for_role(of.role).of_profile(c.name) if p and c.name in p.profiles else ()) if e.key == "hide" for w in awk_fields(e.value))
    known = [filled(x.path, of) for ch in c.channels for x in ch.paths] + [realpath_s(base, x) for x in (*c.hide, *c.visible, *c.accounts.files, *own)]
    for n in names:
        at = base + "/" + n
        parts = [k[len(at) + 1:] for k in known if k.startswith(at + "/")]
        if at in known:
            continue
        yield "%s/ -- only %s is classified" % (n, ", ".join(parts)) if parts else n + "/" * (os.path.isdir(at) and not os.path.islink(at))
