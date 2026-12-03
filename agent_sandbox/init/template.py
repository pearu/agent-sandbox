"""The model (models/README.md): its dot-file template, read for this --init.

A line `#@own LINE` belongs to an environment of the project's own (--env, or none),
`#@shared LINE` to one another project owns (--shared-env): the tag is stripped from the
one kept, the other dropped (#268). The template's role-suffixed sections declare the
roles: `[x:name-{n}]` numbered instances, `[x:name]` a single one, `[x:name-*]` written
once when the role has any instance. `#@ scope = roles` (#267): the unsuffixed sections
after it are the model's common block, written once per role pattern of the model."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .. import core
from ..core import Refused, syntax, text as T

# a line that ends a section and leads the next: a comment (not #@...) or a blank one
_LEAD = re.compile(r"#[^@].*|#|[ \t\v\f\r]*", re.S)


class Template:
    model: str
    path: str
    keep: str  # the tag kept, own or shared
    drop: str  # the tag dropped
    text: str
    # parse()
    pre: list[str]  # the lines before the first section
    heads: list[str]
    bodies: list[str]
    leads: list[str]
    scope_at: int  # the first section under `#@ scope = roles`; -1: none
    setup: str
    roles: list[str]
    kind: dict[str, str]  # each role's: multi or single
    count: dict[str, int]
    handled: set[str]
    numbered: set[str]
    # counts()
    given: set[str]

    def __init__(self, model: str, path: str, shared: bool) -> None:
        self.model, self.path = model, path
        keep, drop = ("shared", "own") if shared else ("own", "shared")
        self.keep, self.drop = keep, drop
        raw = core.read_text(path)
        self.text = "".join(own_shared(core.lines(raw), keep, drop)).rstrip("\n")

    def parse(self) -> None:
        """The sections, their leads, the setup role and the roles: refused (1) when the
        scope is not `roles`, a role is both numbered and single, there is none, or two
        handled roles share an initial."""
        self.pre, self.heads, self.bodies, self.scope_at = [], [], [], -1
        self._sections()
        self.leads = self._leads()
        self.setup = ""
        for line in self.text.split("\n"):
            m = re.match(r"^#@%s*setup%s*=%s*([^%s]*)" % (T.S, T.S, T.S, T.SPACE), line)
            if m:
                self.setup = m.group(1)
                break
        self._roles()

    def _sections(self) -> None:
        cur = -1
        for line in self.text.split("\n"):
            m = re.match(r"^#@%s*scope%s*=%s*([^%s]*)" % (T.S, T.S, T.S, T.SPACE), line)
            if m:
                if m.group(1) != "roles":
                    raise Refused(1, "--init: model '%s': '#@ scope = %s' -- the one scope is 'roles'" % (self.model, m.group(1)))
                self.scope_at = len(self.heads)
            if re.match(r"^\[[^]]+\]", line):
                cur = len(self.heads)
                self.heads.append(line)
                self.bodies.append("")
            elif cur < 0:
                if not line.startswith("#@"):
                    self.pre.append(line)
            else:
                self.bodies[cur] += line + "\n"

    def _leads(self) -> list[str]:
        """The comments and blank lines that end a section introduce the next one: they
        move with it, so an appended section does not carry the next one's heading."""
        leads = [""] * len(self.heads)
        for i in range(len(self.heads) - 1):
            ls = self.bodies[i].split("\n")[:-1]  # a body is "" or lines each ending "\n"
            k = len(ls)
            while k and _LEAD.fullmatch(ls[k - 1]):
                k -= 1
            self.bodies[i] = "".join(x + "\n" for x in ls[:k])
            leads[i + 1] = "".join(x + "\n" for x in ls[k:])
        return leads

    def _roles(self) -> None:
        self.roles, self.kind, self.count, self.handled, self.numbered = [], {}, {}, set(), set()
        for head in self.heads:
            h = head.split("]", 1)[0]
            if ":" in h:
                syntax.no_extglob(h.split(":", 1)[1], "model '%s', section %s]" % (self.model, h))
            rn, rk = syntax.role_of(head)
            if not rn:
                continue
            assert rk is not None  # role_of gives a name and a kind, or neither
            # A role with numbered instances, or a single one, gets handles; one named only
            # by globs has its instances named at launch, and none; nor has the setup role
            if not (rk == "group" or rn == self.setup):
                self.handled.add(rn)
            # [x:default] keeps the unnamed role's policy: written, but no role of the model
            if rn == "default":
                continue
            if rk == "multi":
                self.numbered.add(rn)
            if rk == "group":
                rk = "multi"
            if self.kind.get(rn) and self.kind[rn] != rk:
                raise Refused(1, "--init: model '%s' uses '%s' both as a numbered role ({n}) and a single one" % (self.model, rn))
            if rn not in self.kind:
                self.roles.append(rn)
            self.kind[rn], self.count[rn] = rk, 1
        if not self.roles:
            raise Refused(1, "--init: model '%s' declares no roles (no role-suffixed section in %s)" % (self.model, self.path))
        initial: dict[str, str] = {}
        for rn in self.roles:
            if rn not in self.handled:
                continue
            k = rn[0].upper()
            if k in initial:
                raise Refused(1, "--init: roles '%s' and '%s' of model '%s' share the initial %s, so their handles would collide; give the roles distinct initials" % (initial[k], rn, self.model, k))
            initial[k] = rn

    def counts(self, given: list[str]) -> None:
        """Each ROLE=N given: its count, refused when the role or the number is not one."""
        self.given = set()
        for a in given:
            rn, sep, v = a.partition("=")
            v = v if sep else a
            if not self.kind.get(rn):
                raise Refused(1, "--init: model '%s' has no role '%s' (it has: %s)" % (self.model, rn, " ".join(self.roles)))
            # a count is decimal: 08 is 8; one too long for the arithmetic is refused
            single = self.kind[rn] == "single"
            if not re.fullmatch(r"[0-9]{1,6}", v) or (single and int(v) > 1):
                raise Refused(1, "--init: '%s' -- a count is a number%s" % (a, ", 0 or 1 for %s, which is a single role" % rn if single else ""))
            self.count[rn] = int(v)
            self.given.add(rn)


def own_shared(lns: Iterable[str], keep: str, drop: str) -> list[str]:
    """`sed -e "/^#@DROP /d" -e "s/^#@KEEP //"`: the lines, each with its newline."""
    return [x.removeprefix(f"#@{keep} ") + "\n" for x in lns if not x.startswith(f"#@{drop} ")]
