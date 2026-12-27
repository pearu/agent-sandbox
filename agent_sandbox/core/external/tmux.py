"""What asb needs of tmux: a session of the user's, its panes by the role that each shows, and what is done in one."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping, Sequence

from .. import ENC, ERRS
from . import process

A_WINDOW = 5  # panes: that many fit tmux's 80x24 of a session that no terminal shows yet


class Tmux:
    """The session NAME of the tmux at PATH, which has the environment ENV. It is named exactly (`=NAME`), where tmux would take a prefix."""

    def __init__(self, path: str, name: str, env: Mapping[str, str]) -> None:
        self.path, self.name, self.env = path, name, env
        self.held = ""

    def _run(self, *words: str) -> int:
        return process.status(process.run([self.path, *words], self.env))

    def _said(self, *words: str) -> str:
        return process.run([self.path, *words], self.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode(ENC, ERRS)

    def hold(self) -> None:
        """The session is the one that is there now: one that is opened later with its name is another."""
        self.held = self._which()

    def _which(self) -> str:
        return self._said("display-message", "-p", "-t", "=%s:" % self.name, "#{pid} #{session_id}").strip()

    def there(self) -> bool:
        if self.held:
            return self._which() == self.held
        return process.run([self.path, "has-session", "-t", "=" + self.name], self.env, stderr=subprocess.DEVNULL).returncode == 0

    def open(self, directory: str, panes: Sequence[tuple[str, str]]) -> int:
        """Made, with a pane for each (ROLE, LINE), where bash runs LINE in DIRECTORY; tmux's status. The first pane of a window is on top, over
        half of it, the others in a row below. A split halves the pane, so the layout is made again after each. The border shows the pane's
        `@role`, as a program can set the title of its own pane."""
        words: list[str] = []
        for i, (role, line) in enumerate(panes):
            run = ["-c", directory, "bash", "-c", line]
            if i % A_WINDOW:
                words += ["split-window", *run, ";", "select-layout", "main-horizontal", ";"]
            else:
                words += [*(["new-window"] if i else ["new-session", "-d", "-s", self.name]), "-n", role, *run, ";"]
                for option, value in (("main-pane-height", "50%"), ("pane-border-status", "top"), ("pane-border-format", " #{@role} ")):
                    words += ["set-option", "-w", option, value, ";"]
            words += ["select-pane", "-T", role, ";", "set-option", "-p", "@role", role, ";"]
        first = "=%s:^" % self.name  # by its place, whatever the user's first index is
        return self._run(*words, "select-window", "-t", first, ";", "select-pane", "-t", first + ".{top}")

    def attach(self) -> int:
        return self._run("attach-session", "-t", "=" + self.name)

    def pane(self, role: str) -> str:
        """The first that shows ROLE; "": none does."""
        rows = (x.split(" ") for x in self._said("list-panes", "-s", "-t", "=" + self.name, "-F", "#{pane_id} #{@role}").split("\n"))
        return next((r[0] for r in rows if r[1:] == [role]), "")

    def pid(self, pane: str) -> str:
        """Of the process that PANE runs; "": tmux does not say."""
        return self._said("display-message", "-p", "-t", pane, "#{pane_pid}").strip()

    def screen(self, pane: str) -> str:
        """What PANE shows, as text."""
        return self._said("capture-pane", "-p", "-t", pane)

    def respawn(self, pane: str, directory: str, line: str) -> bool:
        """What PANE runs is ended, and bash runs LINE there, in DIRECTORY."""
        return self._run("respawn-pane", "-k", "-t", pane, "-c", directory, "bash", "-c", line) == 0

    def type(self, pane: str, keys: str) -> bool:
        return self._run("send-keys", "-t", pane, keys, "Enter") == 0
