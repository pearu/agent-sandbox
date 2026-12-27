"""A session of `asb --roles`: its project, its roles, and the line that a role's pane runs."""

from __future__ import annotations

import dataclasses

from ..core.contract import Contract
from ..core.text import quote


@dataclasses.dataclass(frozen=True, slots=True)
class Pane:
    """That of ROLE, whose agent's profile says C. AGENT and ACCOUNT, as asb's own line named them for the role, or ""; LAUNCH, the account that it was
    opened on, `-` for the base."""

    role: str
    c: Contract
    agent: str
    account: str
    launch: str


@dataclasses.dataclass(frozen=True, slots=True)
class Session:
    """The PROJECT, by its path, and SLUG, its stores' name; ASB, the program that each pane runs, and INVOKED, the name asb was called by; WORDS, those of its line
    that every pane gets, and PRESET, their --preset, or ""."""

    project: str
    slug: str
    asb: str
    invoked: str
    words: tuple[str, ...]
    preset: str
    panes: tuple[Pane, ...]

    @property
    def served(self) -> bool:
        return "--serve" in self.words

    def line(self, p: Pane, account: str, again: bool = False) -> str:
        """What P runs, on ACCOUNT ("": the one that the project's file gives it); AGAIN: its session is resumed, which a served role does by itself. A shell
        stays there after it."""
        words = [self.asb, "--role", p.role, *(["--agent", p.agent] if p.agent else []), *(["--account", account] if account else []), *self.words]
        if again and not self.served and "--resume" not in words:
            words.append("--resume")
        return " ".join(map(quote, words)) + '; exec "${SHELL:-bash}"'
