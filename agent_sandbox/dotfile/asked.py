"""Transitional (#504, Stages 4b to 5a): for which roles the engine wants the agent, beside what a file says. Goes with the bash that asks: a caller that is
Python calls core/agent.py itself."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from ..core import agent
from ..core.agent import Form, RoleAgent
from ..core.policy import Policy


class Asked(NamedTuple):
    """The ROLES, and what the line says of them, the FORMS of --agent and --account."""

    roles: tuple[str, ...] = ()
    forms: tuple[Form, ...] = ()

    @classmethod
    def read(cls, words: Iterable[str]) -> Asked:
        """From WORDS, each KEY=VALUE: role, agent, account."""
        said = [w.partition("=")[::2] for w in words]
        return cls(tuple(v for k, v in said if k == "role"), tuple(agent.form("--" + key, v) for key in ("agent", "account") for k, v in said if k == key))

    def agents(self, p: Policy) -> list[RoleAgent]:
        """The agent of each, by the project's file P; of the one that P names where there is none. The engine asks by the role's name, so that one that was not foreseen costs it a
        start of Python and never a wrong agent."""
        e = p.for_role("").one("sandbox", "role")
        return [agent.of_role(r, self.forms, p) for r in self.roles or (e.value if e is not None and e.value else "default",)]
