"""A host for test_given.py: a home and a project, the claude profile's own file, two roles' stores, and what is asked of them."""

import pathlib
import re

from agent_sandbox.core import contract, line, policy, stores, tilde
from agent_sandbox.core.connect import Of, Outside, Store
from agent_sandbox.core.protected import Guard
from agent_sandbox.launch import given
from conftest import ROOT

DIRS = [".ssh", ".config/gh", ".local/bin", "d/in", "o", "p", "p2", "p3", "p 4", "p=5", "p@v", "ps/one", "ps/two", "ps/none", ".claude/skills", "../proj/sub", "../ext/d"]
FILES = ["f", "o/f", ".claude/CLAUDE.md", ".claude.json", ".claude/settings.json", ".ssh/id"]
LETTERS = {"own": "o", "seed-only": "s", "copy": "c", "copy-on-write": "w", "read-only": "r", "read-write": "W"}
LINKS = {"l-proj": "../proj", "l-o": "o", "l-p2": "p2", "l-gone": "nowhere"}


def slug(path):
    """claude's own name for a project."""
    return re.sub("[^A-Za-z0-9]", "-", path)


class Place:
    def __init__(self, top: pathlib.Path) -> None:
        self.home, self.project, self.state = top / "home", top / "proj", top / "home/.local/state/agent-sandbox"
        self.home.mkdir()
        for d in DIRS:
            (self.home / d).mkdir(parents=True)
        for f in FILES:
            (self.home / f).write_text("x\n")
        for name, to in LINKS.items():
            (self.home / name).symlink_to(to)
        self.contracts = {n: contract.read(n, ROOT + "/profiles/" + n, pathlib.Path(ROOT, "profiles", n, "agent-sandbox").read_text(encoding="utf-8"), "", str(self.home), {}) for n in ("claude", "sshd")}
        for p in ("p", "p2", "p3", "p@v", "p 4", "p=5", "ps/one", "ps/two"):  # which have a memory, natively
            self.memory(p).mkdir(parents=True)
        (self.home / ".claude/projects" / slug(str(self.project)) / "memory").mkdir(parents=True)

    def memory(self, project):
        return self.home / ".claude/projects" / slug(str(self.home / project)) / "memory"

    def stored(self, project, role, *rows):
        """What the last launch of ROLE in PROJECT bound: (MODE, PATH, where it is)."""
        at = self.state / "claude" / stores.slug(str(project)) / role
        at.mkdir(parents=True, exist_ok=True)
        (at / "record.tsv").write_text("".join("c\t%s\t%s\t%s\n" % r for r in rows))
        return at

    def of(self, role="a", profile="claude", **more):
        c = self.contracts[profile]
        guard = Guard(str(self.home), str(self.state), str(self.home / ".local/share/agent-sandbox/conda"), c.base.path, c.accounts.files)
        return Of(c, guard, str(self.project), role, slug if profile == "claude" else lambda path: "")._replace(**more)

    def filled(self, text):
        """%H is the home, %J the project, and %S the home's name in the agent's own state."""
        return text.replace("%H", str(self.home)).replace("%J", str(self.project)).replace("%S", slug(str(self.home)))

    def given(self, file=None, *words, role="a", profile="claude", purpose=(), there=None, of=None, **variables):
        """For a line with WORDS, FILE the project's text, None for none; PURPOSE, the files that a role may be briefed from; VARIABLES, asb's own."""
        host = line.Host("asb", {}, lambda w: True, lambda f: True, list)
        view = None if file is None else policy.read(self.filled(file), tuple(self.contracts)).for_role(role)
        env = {"HOME": str(self.home), **{"AGENT_SANDBOX_" + k: self.filled(v) for k, v in variables.items()}}
        return given.given(line.read([*map(self.filled, words), "claude"], host), view, given.Host(of or self.of(role, profile), env, "asb", file is not None if there is None else there, {self.filled(f): "" for f in purpose}))

    def shown(self, text):
        return text.replace(slug(str(self.home)), "%S").replace(str(self.project), "%J").replace(str(self.home), "%H")

    def rows(self, r, check=True):
        """R's preset, with a letter for the mode of each channel that it alone gives one; and what is given otherwise, as --check's table says it, or, with no CHECK, as a keeper records it: each a row's words."""
        out = ["%s: %s" % (r.preset.value, "".join(LETTERS[g.mode] for k, g in r.each.items() if g.where.startswith("preset ")))]
        for key, g in r.each.items():
            if g.where.startswith("preset ") or key == "project" and (not g.where or not check):
                continue
            source = g.source.written if isinstance(g.source, Store) else "outside:" + tilde(g.source.path, str(self.home)) if isinstance(g.source, Outside) and check else ""
            if check:
                source = source or ("the working tree" if key == "project" else "the same path" if "/" in key else "native")
            out.append(" ".join(" ".join((g.written if check else key, g.mode, g.scope, source, g.where)).split()))
        return [self.shown(x) for x in out]
