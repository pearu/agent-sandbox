"""What --init needs of git, each by the git command line the engine ran."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping

from .. import ENC, ERRS
from . import process


def toplevel(path: str, env: Mapping[str, str]) -> str:
    """The top of the git repository PATH is in, or "" when it is in none
    (`git -C PATH rev-parse --show-toplevel`)."""
    p = process.run(["git", "-C", path, "rev-parse", "--show-toplevel"], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).rstrip("\n") if p.returncode == 0 else ""


def tracked(path: str, name: str, env: Mapping[str, str]) -> bool:
    """Does the repository at PATH track NAME, a literal path (`git ls-files`)?"""
    p = process.run(["git", "-C", path, "ls-files", "--", ":(literal)" + name], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return bool(p.stdout)  # git quotes a name with a newline: its first line is never empty


def clone_shared(path: str, tree: str, gitdir: str, branch: str, env: Mapping[str, str]) -> bool:
    """The repository at PATH cloned to TREE, sharing PATH's objects, its history in GITDIR,
    on a new BRANCH; True when both steps succeed (`git clone --shared
    --separate-git-dir`, then `git switch -c`), git's own messages said."""
    if process.run(["git", "-C", path, "clone", "-q", "--shared", "--separate-git-dir=" + gitdir, ".", tree], env).returncode:
        return False
    return process.run(["git", "-C", tree, "switch", "-q", "-c", branch], env).returncode == 0


def config_get(path: str, key: str, env: Mapping[str, str]) -> str:
    """KEY's value as git reads it at PATH (`git config KEY`), "" when it has none."""
    p = process.run(["git", "-C", path, "config", key], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).rstrip("\n")


def config_set(path: str, key: str, value: str, env: Mapping[str, str]) -> None:
    """KEY set to VALUE in the repository at PATH's own config (`git config KEY VALUE`)."""
    process.run(["git", "-C", path, "config", key, value], env)
