"""What asb needs of git, each by the git command line the engine ran."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Mapping

from .. import ENC, ERRS
from ..text import realpath_s
from . import process


def _read(path: str, env: Mapping[str, str], *args: str, stdout: int | None = None) -> subprocess.CompletedProcess[bytes]:
    """What git says of the repository at PATH. That repository's own configuration may name
    programs for git to start as it reads the index, or an object: a monitor of its files, a pager, the transport that
    fetches an object it has not. None is started: `/` is the one transport allowed, and no transport,
    alias or program has that name."""
    return process.run(["git", "--no-pager", "-c", "core.fsmonitor=false", "-C", path, *args],
                       {**env, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "/"}, stdout=stdout, stderr=subprocess.DEVNULL)


def toplevel(path: str, env: Mapping[str, str]) -> str:
    """The top of the git repository PATH is in, or "" when it is in none
    (`git -C PATH rev-parse --show-toplevel`)."""
    p = process.run(["git", "-C", path, "rev-parse", "--show-toplevel"], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).rstrip("\n") if p.returncode == 0 else ""


def tracked(path: str, name: str, env: Mapping[str, str]) -> bool:
    """Does the repository at PATH track NAME, a literal path (`git ls-files`)?"""
    p = _read(path, env, "ls-files", "--", ":(literal)" + name, stdout=subprocess.PIPE)
    return bool(p.stdout)  # git quotes a name with a newline: its first line is never empty


def ignored(path: str, name: str, env: Mapping[str, str]) -> bool:
    """Does the repository at PATH ignore NAME (`git check-ignore`)?"""
    return _read(path, env, "check-ignore", "-q", "--", name).returncode == 0


def exclude_file(path: str, env: Mapping[str, str]) -> str:
    """Where the repository at PATH has its own list of what it ignores, info/exclude; PATH is in one. By
    its name, so that a link there is seen: git's absolute form has followed it."""
    p = process.run(["git", "-C", path, "rev-parse", "--git-path", "info/exclude"], env, stdout=subprocess.PIPE)
    return realpath_s(path, p.stdout.decode(ENC, ERRS).rstrip("\n"))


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


def described(path: str, env: Mapping[str, str]) -> str:
    """The commit that the checkout at PATH is at, by its nearest tag; "" where it is none. The commit alone is asked for,
    not whether files in the checkout have changed."""
    try:
        p = _read(path, env, "describe", "--always", "--tags", stdout=subprocess.PIPE)
    except OSError:
        return ""
    return p.stdout.decode(ENC, ERRS).rstrip("\n") if p.returncode == 0 else ""


def identity(path: str, env: Mapping[str, str]) -> bool:
    """Does the repository at PATH name an author by itself, both parts of one (`git config --local`)?"""
    p = process.run(["git", "-C", path, "config", "--local", "-z", "--get-regexp", "^user[.](name|email)$"], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return {name for name, _, value in (x.partition("\n") for x in p.stdout.decode(ENC, ERRS).split("\0")) if value} == {"user.name", "user.email"}


def ssh_origin(path: str, env: Mapping[str, str]) -> str:
    """The host of `origin` of the repository at PATH, where that is reached by ssh (`git remote get-url origin`): `ssh://[USER@]HOST[:PORT]/...`, or `[USER@]HOST:...`. "" for any other, one whose host
    has another character than a name's or an address's, and where git does not say."""
    try:
        p = _read(path, env, "remote", "get-url", "origin", stdout=subprocess.PIPE)
    except OSError:
        return ""
    url = p.stdout.decode(ENC, ERRS).rstrip("\n") if p.returncode == 0 else ""
    m = re.match("ssh://([^/]*)", url) or "://" not in url and re.match("([^/:]*):", url)
    host = m[1].rpartition("@")[2].partition(":")[0] if m else ""
    return host if re.fullmatch("[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?", host) else ""
