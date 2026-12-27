"""Transitional (#504, Stages 4b to 5a): what an invocation of the engine will want of Python beside
what its files say, so that it is all in the one answer (bridge.py). Goes with the bash that
asks: a caller that is Python calls core/agent.py and profile/login.py itself."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from ..core import agent
from ..core.agent import Form, RoleAgent
from ..core.policy import Policy


class Asked(NamedTuple):
    """What an invocation will want. WHOSE: the logins whose dates it asks for (profile/login.py):
    `launch`, the one of the launch's role; `status`, those its role's stores ran on; `roles`, none,
    but several roles' agents; "" for none. SLUG: for `status`, the project's
    name in the state directory, by the engine, which makes the stores. What the line says: the ROLES, the PROFILE and the FORMS of --agent and --account."""

    whose: str = ""
    slug: str = ""
    roles: tuple[str, ...] = ()
    profile: str = ""
    forms: tuple[Form, ...] = ()

    @classmethod
    def read(cls, words: Iterable[str]) -> Asked:
        """From WORDS, each KEY=VALUE: whose, slug, role, profile, agent, account."""
        d: dict[str, list[str]] = {}
        for w in words:
            k, _, v = w.partition("=")
            d.setdefault(k, []).append(v)
        return cls("".join(d.get("whose", [])), "".join(d.get("slug", [])), tuple(d.get("role", [])), "".join(d.get("profile", [])),
                   tuple(agent.form("--" + k, v) for k in ("agent", "account") for v in d.get(k, [])))

    def agents(self, p: Policy) -> list[RoleAgent]:
        """The agent, by the project's file P, of each role the invocation will ask for. WHICH ROLES
        IS A GUESS, where the line names none: a launch's by the file, and for --roles each that
        the file names. The engine asks by the role's name, so that a wrong guess costs it a
        start of Python and never a wrong agent."""
        roles: Iterable[str] = self.roles
        if self.whose == "roles":
            roles = roles or dict.fromkeys(g for g in p.role_globs if not set(g) & set("*?["))
            return [agent.of_role(r, agent.forms_for(r, self.forms), p) for r in roles]
        e = p.for_role("").one("sandbox", "role")
        return [agent.of_role(r, self.forms, p) for r in roles or (e.value if e is not None and e.value else "default",)]
