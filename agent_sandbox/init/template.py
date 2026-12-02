"""The model (models/README.md): its dot-file template, read for this --init.

A line `#@own LINE` belongs to an environment of the project's own (--env, or none),
`#@shared LINE` to one another project owns (--shared-env): the tag is stripped from the
one kept, the other dropped (#268). The template's role-suffixed sections declare the
roles: `[x:name-{n}]` numbered instances, `[x:name]` a single one, `[x:name-*]` written
once when the role has any instance. `#@ scope = roles` (#267): the unsuffixed sections
after it are the model's common block, written once per role pattern of the model."""

import re

from .. import core
from ..core import Refused
from . import text as T


class Template:
    def __init__(self, model, path, shared):
        self.model, self.path = model, path
        keep, drop = ("shared", "own") if shared else ("own", "shared")
        self.keep, self.drop = keep, drop
        raw = core.read_text(path)
        self.text = T.subst("".join(own_shared(T.lines(raw), keep, drop)))

    def parse(self):
        """The sections, their leads, the setup role and the roles: refused (1) when the
        scope is not `roles`, a role is both numbered and single, there is none, or two
        handled roles share an initial."""
        self.pre, self.heads, self.bodies, self.scope_at = [], [], [], -1
        self._sections()
        self.leads = self._leads()
        self.setup = ""
        for line in T.herestring(self.text):
            m = re.match(r"^#@%s*setup%s*=%s*([^%s]*)" % (T.S, T.S, T.S, T.SPACE), line)
            if m:
                self.setup = m.group(1)
                break
        self._roles()

    def _sections(self):
        cur = -1
        for line in T.herestring(self.text):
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

    def _leads(self):
        """The comments and blank lines that end a section introduce the next one: they
        move with it, so an appended section does not carry the next one's heading."""
        leads = [""] * len(self.heads)
        for i in range(len(self.heads) - 1):
            body, tail = self.bodies[i], ""
            while True:
                m = re.search(r"(^|\n)((#[^@\n][^\n]*|#|%s*)\n)\Z" % T.S, body)
                if not m:
                    break
                tail = m.group(2) + tail
                body = body[: len(body) - len(m.group(2))]
            self.bodies[i], leads[i + 1] = body, tail
        return leads

    def _roles(self):
        self.roles, self.kind, self.count, self.handled, self.numbered = [], {}, {}, set(), set()
        for head in self.heads:
            h = head.split("]", 1)[0]
            if ":" in h:
                T.no_extglob(h.split(":", 1)[1], "model '%s', section %s]" % (self.model, h))
            rn, rk = T.role_of(head)
            if not rn:
                continue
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
        initial = {}
        for rn in self.roles:
            if rn not in self.handled:
                continue
            k = rn[0].upper()
            if k in initial:
                raise Refused(1, "--init: roles '%s' and '%s' of model '%s' share the initial %s, so their handles would collide; give the roles distinct initials" % (initial[k], rn, self.model, k))
            initial[k] = rn

    def counts(self, given):
        """Each ROLE=N given: its count, refused when the role or the number is not one."""
        self.given = set()
        for a in given:
            rn, v = a.split("=", 1)[0], a.split("=", 1)[1] if "=" in a else a
            if not self.kind.get(rn):
                raise Refused(1, "--init: model '%s' has no role '%s' (it has: %s)" % (self.model, rn, " ".join(self.roles)))
            # a count is decimal: 08 is 8; one too long for the arithmetic is refused
            if re.fullmatch(r"[0-9]{1,6}", v):
                v = str(int(v))
            if not re.fullmatch(r"[0-9]{1,6}", v) or (self.kind[rn] == "single" and int(v) > 1):
                single = ", 0 or 1 for %s, which is a single role" % rn if self.kind[rn] == "single" else ""
                raise Refused(1, "--init: '%s' -- a count is a number%s" % (a, single))
            self.count[rn] = int(v)
            self.given.add(rn)

    def has(self, pattern):
        """Has the template's text a line matching PATTERN (grep -q)?"""
        return any(re.search(pattern, x) for x in T.herestring(self.text))


def own_shared(lns, keep, drop):
    """`sed -e "/^#@DROP /d" -e "s/^#@KEEP //"`: the lines, each with its newline."""
    out = []
    for x in lns:
        if x.startswith("#@%s " % drop):
            continue
        if x.startswith("#@%s " % keep):
            x = x[len(keep) + 3:]
        out.append(x + "\n")
    return out
