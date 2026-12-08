"""A section, a purpose file or a value, rendered for one instance (_init_render): the
template's placeholders replaced. Without an environment, the [conda] sections and the
lines naming {envpath} are not written at all (T83(b), T68's Q3: before, they were
written commented out, for a later --init --env to complete)."""

from __future__ import annotations

import dataclasses
import re

from .. import core
from ..core import syntax, text as T


@dataclasses.dataclass
class EnvDirs:
    """Each clone's environment directory (#389, envs.env_dirs), the template's and the
    file's, with an environment or without one: an instance's own (OF), that of a new
    instance of one of ROLES, and the one every other text names (COMMON: ENVDIR when they
    differ); the instances --env-dir renames to ENVDIR (RENAMED), and the patterns of the
    file's lines that name one (PATS: the keys', then the comments', each with its role)."""

    envdir: str = ".env"
    common: str = ".env"
    of: dict[str, str] = dataclasses.field(default_factory=dict)
    roles: set[str] = dataclasses.field(default_factory=set)
    renamed: list[str] = dataclasses.field(default_factory=list)
    pats: tuple[tuple[tuple[re.Pattern[str], str], ...], ...] = ()

    def rename_line(self, line: str) -> str:
        """LINE, an item's text, with a renamed instance's environment directory rewritten to
        ENVDIR (its value, or a comment naming it), else LINE itself (T83(b): an edit of the
        item, writes._renamed; it was a transform of the file's text)."""
        for pats in self.pats:
            hit = next(((m, role) for pat, role in pats if (m := pat.fullmatch(line))), None)
            if hit and "%s-%s" % (hit[1], hit[0].group(4)) in self.renamed:
                return hit[0].group(1) + self.envdir + hit[0].group(6)
        return line


@dataclasses.dataclass(frozen=True, eq=False)
class Renderer:
    """What a rendering reads beyond its arguments: the project's name, the environment
    (--env's name, its prefix, the editable installs' sources), the conda base recorded
    beside the prefix (cbrec, T57), and each instance's environment directory (#389).
    Made once the environment is resolved, and never changed: with_env gives another."""

    project: str
    home: str
    env: str | None = None  # None: no environment
    envpath: str | None = None  # None: no environment
    cbrec: str = ""
    editable: list[str] = dataclasses.field(default_factory=list)
    dirs: EnvDirs = dataclasses.field(default_factory=EnvDirs)

    def with_env(self, env: str | None, envpath: str | None) -> Renderer:
        """This renderer with ENV and ENVPATH (None: no environment) for its own: what an
        --init with that environment, or with none, renders."""
        return dataclasses.replace(self, env=env, envpath=envpath)

    def section(self, head: str, body: str, inst: str = "", n: str = "", handle: str = "", lead: str = "") -> str:
        """HEAD's section for one instance: the lead before it, the header, the body."""
        txt = head + "\n" + body
        h = head.split("]", 1)[0]
        # A glob section's `context = ...{role}...` and `asking = ...{role}...` keep their
        # {role} for the launch, which reads it as each role's own name (#456, #485)
        if re.match(r"^\[.*:.*[*?]", h, re.S) and "{role}" in txt:
            txt = "\n".join(
                x if re.match(r"^%s*(context|asking)%s*=" % (T.S, T.S), x) else x.replace("{role}", inst)
                for x in txt.split("\n"))
        else:
            txt = txt.replace("{role}", inst)
        txt = txt.replace("{n}", n).replace("{handle}", handle).replace("{project}", self.project)
        env = self._environment(txt, head, inst)
        return lead + env if env else ""  # no section (a [conda] one with no environment): no lead

    def _environment(self, txt: str, head: str, inst: str) -> str:
        """TXT, HEAD's section for INST, with the environment's placeholders filled: {env},
        {envdir}, the conda base beside the prefix, {envpath}, {editable}. With no
        environment, a [conda] section is none ("") and a line naming {envpath} is left out
        (T83(b), Q3); a purpose file's prose (no HEAD) keeps ENVPATH."""
        env, envpath = self.env, self.envpath
        h = head.split("]", 1)[0]
        txt = txt.replace("{env}", env or "ENV")
        dirs = self.dirs
        if inst and inst in dirs.of:
            edk = dirs.of[inst]  # an instance's own text: its clone's name
        elif re.search(r"-[0-9]", inst) and inst.rsplit("-", 1)[0] in dirs.roles:
            edk = dirs.envdir  # a new instance of the role
        else:
            edk = dirs.common  # every other role's
        txt = txt.replace("{envdir}", edk)
        conda = h == "[conda" or h.startswith("[conda:")
        ls = core.lines(txt)
        # the conda base the environment is resolved under (T57), beside its prefix
        if env and envpath and self.cbrec and conda:  # beside a prefix that is written
            ls = [y for x in ls for y in ([x, "base = " + self.cbrec] if syntax.ENVPATH_PREFIX.match(x) else [x])]
        ls = [x for x in ls if not x.startswith("#@")]
        if not env and conda:
            return ""
        # {envpath}: the environment's prefix; without one a line naming it is not written
        # (a purpose file's prose: ENVPATH)
        if not envpath and head:
            ls = [x for x in ls if "{envpath}" not in x or x.startswith("#")]
        txt = "\n".join(ls).rstrip("\n") + "\n"
        txt = txt.replace("{envpath}", envpath or "ENVPATH")
        if "{editable}" in txt:
            txt = "".join(y + "\n" for x in core.lines(txt) for y in (
                [x.replace("{editable}", core.tilde(e, self.home)) for e in self.editable] if "{editable}" in x else [x]))
        return txt

    def kept(self, head: str, body: str, inst: str = "", n: str = "", handle: str = "", lead: str = "") -> str:
        """The section as `a="$(_init_render ...)"` keeps it: no newline at its end."""
        return self.section(head, body, inst, n, handle, lead).rstrip("\n")

    def header(self, head: str, inst: str = "", n: str = "", handle: str = "") -> str:
        """HEAD's header line as rendered for an instance (`_init_render H "" ... | head -1`)."""
        return self.section(head, "", inst, n, handle).split("\n", 1)[0]

    def line2(self, head: str, line: str, inst: str = "", n: str = "", handle: str = "") -> str:
        """LINE of HEAD's section as rendered for an instance (`... | sed -n 2p`)."""
        ls = core.lines(self.section(head, line, inst, n, handle))
        return ls[1] if len(ls) > 1 else ""

    def value(self, value: str, inst: str = "", n: str = "", handle: str = "") -> str:
        """A `#@ KEY = VALUE` or a key's VALUE rendered for an instance (`... | sed -n 2p`)."""
        return self.line2("x", value, inst, n, handle)

    def file(self, text: str, inst: str = "", n: str = "", handle: str = "") -> str:
        """A purpose file's TEXT rendered (`_init_render "" "$(...)" ... | sed 1d`)."""
        return self.section("", text.rstrip("\n"), inst, n, handle).partition("\n")[2]
