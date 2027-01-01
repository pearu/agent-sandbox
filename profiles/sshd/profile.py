"""What the sshd profile says as code (#335): of a line, and of a project's [sshd] section. The functions are docs/profiles.md's; what a launch makes on the host is still in profile.sh."""

from __future__ import annotations

import os
from collections.abc import Iterator

from agent_sandbox.core.questions import INFO, REFUSED, WARNING, Line, Refused


def runs(line: Line) -> None:
    """The profile runs sshd itself. --exec runs a command in the role's sandbox, as under any profile."""
    if not line.exec and (line.command or line.arguments):
        raise Refused(1, "profile sshd runs sshd itself, with no command and no arguments: asb --profile sshd --role NAME, in the project whose .agent-sandbox is its policy")


def reviewed(project: str, home: str, pairs: tuple[tuple[str, str], ...]) -> Iterator[tuple[str, str]]:
    """Who may log in, a file of keys that the sessions could write, and the sessions' home (#344)."""
    for key, value in pairs:
        if key == "home" and value == "project":
            yield INFO, "[sshd] home = project: the sessions' HOME is the project directory %s, and every session starts there; dot-files a session's tools write go into the project" % project
        elif key == "home":
            yield REFUSED, "[sshd] home = %s: not a value it takes (project); a launch refuses it" % value
        elif key == "authorized-keys":
            path = home + value[1:] if value == "~" or value.startswith("~/") else value
            if not path.startswith("/"):
                yield REFUSED, "[sshd] authorized-keys = %s: a relative path; a launch refuses it (an absolute path, or under ~)" % value
                continue
            yield INFO, "[sshd] authorized-keys = %s: whoever holds a key listed there logs in to this project's sshd roles, in their sandbox; the file is copied at each launch" % value
            if (os.path.realpath(path) + "/").startswith(project + "/"):
                yield WARNING, ("[sshd] authorized-keys = %s is inside the project directory, which every session can write: a session could add a key that the next launch lets in. "
                                "Keep it outside the project" % value)
