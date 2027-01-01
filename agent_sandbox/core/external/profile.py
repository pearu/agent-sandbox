"""The profile's own programs. Its resolver, which says where a version of its agent is. And what its script still says
by itself, until no profile has one (Stage 5a): its lists, and whether bash can read it. What its module says is core/module.py's.

Each is started with a PATH of the user's absolute entries, where process.py looks for a program: so its own programs are looked for there too."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence
from typing import Any

from .. import ENC, ERRS
from . import process


def _run(argv: Sequence[str], env: Mapping[str, str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
    """process.run's, of what is a profile's. Where no entry is absolute it is the system's own PATH: an empty one would be the directory that asb is started in."""
    path = ":".join(d for d in env.get("PATH", "").split(":") if os.path.isabs(d))
    return process.run(argv, {**env, "PATH": path or os.defpath}, **kw)


_LISTS = ("profile_config_binds", "profile_ro_binds", "profile_env_set", "profile_env_pass", "profile_env_refuse")  # docs/profiles.md
_ITS = r'''_as_msg() { :; }; profile_config_binds=() profile_ro_binds=() profile_env_set=() profile_env_pass=() profile_env_refuse=(); source "$1" >/dev/null
for _f in ''' + " ".join(_LISTS) + r'''; do declare -n _l=$_f; printf '%s\0' ${#_l[@]} "${_l[@]}"; done'''


def lists(env: Mapping[str, str], directory: str) -> dict[str, tuple[str, ...]]:
    """The five of the contract that the script of the profile in DIRECTORY may set, each by its name, as it has them when it is read: what profile_prepare adds is a launch's. For --check, which runs nothing of its agent's."""
    p = _run(["bash", "-c", _ITS, "_", directory + "/profile.sh"], env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    out, items = {}, p.stdout.decode(ENC, ERRS).split("\0")
    for name in _LISTS:
        n = int(items[0] or 0) if items else 0
        out[name], items = tuple(items[1:n + 1]), items[n + 1:]
    return out


def is_bash(env: Mapping[str, str], directory: str) -> bool:
    """Can bash read the script of the profile in DIRECTORY to its end? It runs nothing of it, a `shopt -s extglob` neither:
    so the script is read with extended globs too, where it is none without."""
    return any(_run(["bash", *more, "-n", directory + "/profile.sh"], env, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
               for more in ([], ["-O", "extglob"]))


def resolved(env: Mapping[str, str], directory: str, version: str, platform: str, base: str) -> tuple[int, str]:
    """The exit status of the resolver of the profile in DIRECTORY, and what it printed, of VERSION for
    PLATFORM; from BASE in place of the vendor's source, where one is given. Its messages are said. Bash
    starts it, and so one with no `#!` line runs too."""
    p = _run(["bash", "-c", 'exec "$@"', "_", directory + "/resolve.sh", version, platform, *([base] if base else [])],
             env, stdout=subprocess.PIPE)
    return process.status(p), p.stdout.decode(ENC, ERRS)
