"""What a launch goes by of the project's .agent-sandbox, and for which role (#504, Stage 5a).

ONE READING. `read` reads the file and the purpose files that it names once. What is judged, what is in force, the role that the file
names, every word said of it, what the keeper records, what it keeps for the joins and what a role is briefed from are functions of that reading. A change after it does not
touch this launch; the next one judges the file anew. After a review `read` is asked again, and its later answer is the one that holds.

IN FORCE is a file that is approved as it was read, or one that is there where there is no gate (under --check, and inside a sandbox); that gives
a policy; and that has no control character, nor has a purpose file of it.

TWO SHAPES ARE THE SEAM'S, not the rules', and go when the bash between does (Stage 5a, a role's agent): the first answer has the words of
more than one outcome, as only bash finds out, later, whether the line is a verb of its profile's; and `held` is a question of its own, as the
profile is known only there. It reads nothing of the project's."""

from __future__ import annotations

import dataclasses
import sys
from collections.abc import Iterable, Iterator, Mapping
from typing import NamedTuple

from ..core import ENC, ERRS, Refused, approval, files, keeper, policy, sha256_text, stores, tilde
from ..core.approval import DOTFILE, Content, Now, Standing
from ..core.policy import Policy
from ..core.text import fnmatch


NOT_TAKEN = "asb does not take what .agent-sandbox says"  # approved, and with a control character or no policy


class Line(NamedTuple):
    """What the invocation says: the ROLE of --role, None where it is not given; that of the ENVIRONMENT, or ""; the name asb was INVOKED by; and is
    there a GATE, which a file has to be approved for?"""

    role: str | None = None
    environment: str = ""
    invoked: str = "asb"
    gate: bool = True


class Role(NamedTuple):
    """NAME, and WHERE it was said; both "" where only the file could say it, and may not."""

    name: str
    where: str


@dataclasses.dataclass(frozen=True, slots=True)
class Live:
    """The project's file as it was READ, for a LINE: the CONTENT in force and its POLICY, or None; why a content that is approved is NOT TAKEN; and
    the ROLE."""

    read: Now
    line: Line
    content: Content | None
    policy: Policy | None
    not_taken: str
    role: Role

    @property
    def digest(self) -> str:
        """That of the text in force, as a keeper has it on record: `-` for none."""
        return "-" if self.content is None else sha256_text(self.content.text)

    @property
    def to_review(self) -> bool:
        """Has a review something to ask?"""
        return self.read.standing not in (Standing.APPROVED, Standing.NONE)

    @property
    def refusal(self) -> str:
        """Why no launch starts a sandbox; "" where one may."""
        ask = "launch from a terminal to be asked, or review it with: %s --trust" % self.line.invoked
        return {
            Standing.CHANGED: ".agent-sandbox, or a purpose file or addendum it names, has changed since you approved it (by you, by the agent, or by a pull). "
                              "Refusing to launch until it is reviewed: " + ask,
            Standing.NEW: ".agent-sandbox is here but has never been approved. Refusing to launch until it is reviewed: %s (%s --trust --yes approves it without asking)" % (ask, self.line.invoked),
            Standing.GONE: "this project's approved .agent-sandbox is missing; its policy (memory scoping, paths, ports, ...) would silently fall back to the defaults. "
                           "Refusing to launch: restore the file, launch from a terminal to be asked, or forget the approval with: %s --trust" % self.line.invoked,
        }.get(self.read.standing, self.not_taken)

    @property
    def not_in_force(self) -> str:
        """That the file is not in force, where there is one or one was approved; else ""."""
        return self.read.unapproved or (NOT_TAKEN if self.not_taken else "")

    @property
    def not_needed(self) -> str:
        """What a line that looks at or stops what runs, and does not go by a keeper's file, says of one that is not in force; else ""."""
        why = ".agent-sandbox is here but has never been approved" if self.read.standing is Standing.NEW else self.not_in_force
        return why and why + "; this command does not need it."

    @property
    def names_no_role(self) -> str:
        """Why the file cannot say which role is meant; "" where it can, or names none."""
        return {Standing.CHANGED: ".agent-sandbox has changed since you approved it", Standing.GONE: "this project's approved .agent-sandbox is missing"}.get(
            self.read.standing, NOT_TAKEN if self.not_taken else "")

    @property
    def no_role(self) -> str:
        """Why nothing runs as the role under this file; "" where it may."""
        name, where = self.role
        if where and not stores.role_name_ok(name):
            return "role (%s): '%s' is not a role name -- a letter or digit, then letters, digits, '.', '_' or '-', at most 200 characters" % (where, name)
        globs = self.policy.role_globs if self.policy is not None else ()
        if not where or not globs or any(fnmatch(name, g) for g in globs):
            return ""
        return ("role (%s): role '%s' matches no role section of .agent-sandbox (it has: %s). Refusing rather than running it with the unsuffixed policy alone; "
                "add [connect:*] if every name should be accepted." % (where, name, " ".join(sorted(set(globs)))))


def read(project: str, home: str, line: Line, profiles: Iterable[str]) -> Live:
    """PROJECT's, by one reading of it. PROFILES: the installed ones' names, whose sections it may have."""
    now = approval.now(project, home, line.gate)
    content, not_taken = None, ""
    if now.standing is Standing.APPROVED:
        not_taken = now.why if now.content is None else _controls(now.content, home)
        content = None if not_taken else now.content
    p = None if content is None else policy.read(content.text, profiles)
    return Live(now, line, content, p, not_taken, _role(line, p, now.standing in (Standing.CHANGED, Standing.GONE) or not_taken != ""))


def _role(line: Line, p: Policy | None, untold: bool) -> Role:
    """The line's, else the environment's, else that of the file in force, else `default`. UNTOLD: the file may name one, and is not in force."""
    if line.role is not None:
        return Role(line.role, "--role")
    if line.environment:
        return Role(line.environment, "AGENT_SANDBOX_ROLE")
    if untold:
        return Role("", "")
    e = p.for_role("").one("sandbox", "role") if p is not None else None
    return Role(e.value, ".agent-sandbox [sandbox] role") if e is not None and e.value else Role("default", "default")


def _controls(c: Content, home: str) -> str:
    """Why C, which has a control character, is not taken, by whatever means it was approved; "" where it has none."""
    try:
        files.no_controls(DOTFILE, c.text, 1)
        for path, text in sorted(c.purpose.items()):
            files.no_controls(("addendum " if path.endswith(".addendum.md") else "purpose file ") + tilde(path, home), text, 1)
    except Refused as e:
        return e.messages[0]
    return ""


class Held(NamedTuple):
    """What runs, for a line: the ROLE that is meant; and is the file of its KEEPER the one that the line goes by, in place of the project's?"""

    role: str
    keeper: bool


class Ends(NamedTuple):
    """The line ends here, with STATUS, and TEXT is said."""

    status: int
    text: str


def held(state: str, profile: str, slug: str, role: str, verb: str = "", looks: bool = False, names_no_role: str = "") -> Held | Ends:
    """For ROLE, of the project SLUG under PROFILE, in the state directory STATE. A launch goes by the keeper's file only while something holds that
    keeper: one that nothing holds may be replaced. VERB, not "": the line looks at what runs, or would VERB it, and goes by any live
    keeper's; it only LOOKS. With no ROLE, for such a line, the one that runs is meant; NAMES_NO_ROLE, why the file cannot say which."""
    if not role:
        runs = [s.role for s in stores.stores(state, [profile], slug) if keeper.live(s.path)]
        if not runs:
            return Ends(0, "no role of this project is running") if looks else Ends(1, "no role of this project is running, so there is nothing to " + verb)
        if len(runs) > 1:
            return Ends(1, "%s, so it cannot say which role is meant, and %d are running (%s): name one with --role" % (names_no_role, len(runs), " ".join(runs)))
        role = runs[0]
    if not stores.role_name_ok(role):  # it has no store
        return Held(role, False)
    at = stores.Store.of(state, profile, slug, role).path
    return Held(role, keeper.live(at) is not None and (verb != "" or keeper.joined(at) > 0))


# ---- transitional: 5a: the two answers, as the bash that remains takes them (_as_lf_take has the table) ----

def of_live(x: Live) -> Iterator[tuple[str, str]]:
    """What the engine takes of X, by the names it has for it."""
    yield "refused", x.read.refused
    yield "ask", "1" if x.to_review else ""
    yield "role", x.role.name
    yield "from", x.role.where
    yield "gate", x.refusal
    yield "verb", x.not_needed
    yield "unnamed", x.names_no_role
    yield "unapproved", x.not_in_force
    yield "none", x.no_role
    yield "text", "" if x.content is None else x.content.text
    yield "sha", x.digest


def of_held(x: Held | Ends, asked: str) -> Iterator[tuple[str, str]]:
    """The same of X, the answer for the role ASKED about."""
    if isinstance(x, Ends):
        yield "end", str(x.status)
        yield "say", x.text
        return
    if not asked:
        yield "role", x.role
        yield "from", "the one that runs"
    yield "copy", "1" if x.keeper else ""


def fields(names: Iterable[tuple[str, str]], purpose: Iterable[tuple[str, str]] = ()) -> Iterator[str]:
    """NAMES, and each PURPOSE file's path and text, as the bridge's fields, three each, and the record that closes the answer: without it there is none."""
    for name, value in names:
        yield from ("file", name, value)
    for path, text in purpose:
        yield from ("purpose", path, text)
    yield from ("closed", "", "")


def answer(x: Live | None) -> Iterator[str]:
    """The first question's, of X. Every purpose file of the content in force is in it: which of them the role is briefed from is the briefing's to say."""
    if x is None:
        return fields(())
    return fields(of_live(x), x.content.purpose.items() if x.content is not None else ())


def asked(words: Iterable[str], home: str, environ: Mapping[str, str], profiles: Iterable[str]) -> Live | None:
    """The first question's part, in its WORDS: `project=PATH`, `invoked=NAME`, `flag=ROLE` for --role, and `gate`. None: no project's file is asked about."""
    d = dict(w.partition("=")[::2] for w in words)
    if "project" not in d:
        return None
    return read(d["project"], home, Line(d.get("flag"), environ.get("AGENT_SANDBOX_ROLE", ""), d["invoked"], "gate" in d), profiles)


def main(argv: list[str]) -> int:
    """`held STATE PROFILE SLUG ROLE VERB LOOKS UNNAMED`: the second question."""
    state, profile, slug, role, verb, looks, unnamed = argv
    out = fields(of_held(held(state, profile, slug, role, verb, looks == "1", unnamed), role))
    sys.stdout.buffer.write("".join(x + "\0" for x in out).encode(ENC, ERRS))
    return 0
