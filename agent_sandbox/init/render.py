"""A section, a purpose file or a value, rendered for one instance (_init_render): the
template's placeholders replaced, and the lines an --init without an environment writes
commented out."""

import re

from .. import core
from . import text as T


class Renderer:
    """What a rendering reads beyond its arguments: the project's name, the environment
    (--env's name, its prefix, the editable installs' sources), the conda base recorded
    beside the prefix (cbrec, T57), and each instance's environment directory (#389)."""

    def __init__(self, project, home):
        self.project, self.home = project, home
        self.env, self.envpath, self.cbrec = "", "", ""
        self.editable = []
        self.envdir, self.envcommon = ".env", ".env"
        self.envdir_of, self.edroles = {}, set()

    def section(self, head, body, inst="", n="", handle="", lead="", env=None, envpath=None):
        """HEAD's section for one instance: the lead before it, the header, the body. ENV
        and ENVPATH, when given, stand in for the run's (an --init without them renders
        so)."""
        env = self.env if env is None else env
        envpath = self.envpath if envpath is None else envpath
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
        txt = txt.replace("{env}", env or "ENV")
        if inst and inst in self.envdir_of:
            edk = self.envdir_of[inst]  # an instance's own text: its clone's name
        elif re.search(r"-[0-9]", inst) and inst.rsplit("-", 1)[0] in self.edroles:
            edk = self.envdir  # a new instance of the role
        else:
            edk = self.envcommon  # every other role's
        txt = txt.replace("{envdir}", edk)
        conda = h == "[conda" or h.startswith("[conda:")
        # the conda base the environment is resolved under (T57), beside its prefix
        if env and self.cbrec and conda:
            txt = T.piped(txt, lambda ls: [y for x in ls for y in (
                [x, "base = " + self.cbrec] if re.match(r"^[ \t]*prefix[ \t]*=[ \t]*[{]envpath[}]", x) else [x])])
        txt = T.piped(txt, lambda ls: [x for x in ls if not x.startswith("#@")])
        if not env and conda:
            txt = T.piped(txt, lambda ls: ["# " + x if x else x for x in ls])
        # {envpath}: the environment's prefix; without --env a line naming it is written
        # commented out, as the [conda] sections are (a purpose file's prose: ENVPATH)
        if not envpath:
            if head:
                txt = T.piped(txt, lambda ls: ["# " + x if "{envpath}" in x and not x.startswith("#") else x for x in ls])
            txt = txt.replace("{envpath}", "ENVPATH")
        else:
            txt = txt.replace("{envpath}", envpath)
        if "{editable}" in txt:
            out = []
            for x in T.herestring(txt[:-1] if txt.endswith("\n") else txt):
                if "{editable}" in x:
                    out += [x.replace("{editable}", core.tilde(e, self.home)) + "\n" for e in self.editable]
                else:
                    out.append(x + "\n")
            txt = "".join(out)
        return lead + txt

    def kept(self, *args, **kw):
        """The section as `a="$(_init_render ...)"` keeps it: no newline at its end."""
        return T.subst(self.section(*args, **kw))

    def header(self, head, inst="", n="", handle="", **over):
        """HEAD's header line as rendered for an instance (`_init_render H "" ... | head -1`)."""
        return self.section(head, "", inst, n, handle, **over).split("\n", 1)[0]

    def line2(self, head, line, inst="", n="", handle="", **over):
        """LINE of HEAD's section as rendered for an instance (`... | sed -n 2p`)."""
        ls = T.lines(self.section(head, line, inst, n, handle, **over))
        return ls[1] if len(ls) > 1 else ""

    def value(self, value, inst="", n="", handle=""):
        """A `#@ KEY = VALUE` or a key's VALUE rendered for an instance (`... | sed -n 2p`)."""
        ls = T.lines(self.section("x", value, inst, n, handle))
        return ls[1] if len(ls) > 1 else ""

    def file(self, text, inst="", n="", handle=""):
        """A purpose file's TEXT rendered (`_init_render "" "$(...)" ... | sed 1d`)."""
        out = self.section("", T.subst(text), inst, n, handle)
        return "".join(x + "\n" for x in T.lines(out)[1:])
