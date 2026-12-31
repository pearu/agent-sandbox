"""The profile's own programs. Its resolver, which says where a version of its agent is. And what only its
script knows, asked of it by itself (until Stage 5a): the agent's name for a project (profile_slug),
and what the review says of the profile's section (profile_trust_notes).

Each is started with a PATH of the user's absolute entries, where process.py looks for a program: so its own programs are looked for there too."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

from .. import ENC, ERRS
from . import process

_ASK = '_as_msg() { :; }; source "$1" >/dev/null && shift && declare -F "$1" >/dev/null && "$@"'


def _run(argv: Sequence[str], env: Mapping[str, str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
    """process.run's, of what is a profile's. Where no entry is absolute it is the system's own PATH: an empty one would be the directory that asb is started in."""
    path = ":".join(d for d in env.get("PATH", "").split(":") if os.path.isabs(d))
    return process.run(argv, {**env, "PATH": path or os.defpath}, **kw)


def said(env: Mapping[str, str], directory: str, function: str, *args: str) -> str:
    """What FUNCTION of the profile in DIRECTORY prints for ARGS; "" where its script has none."""
    p = _run(["bash", "-c", _ASK, "_", directory + "/profile.sh", function, *args], env,
             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).rstrip("\n")


_LISTS = ("profile_config_binds", "profile_ro_binds", "profile_env_set", "profile_env_pass", "profile_env_refuse")  # docs/profiles.md
_FACTS = r'''_as_msg() { :; }; profile_config_binds=() profile_ro_binds=() profile_env_set=() profile_env_pass=() profile_env_refuse=(); source "$1" >/dev/null; shift; for _f; do printf -v "${_f%%=*}" %s "${_f#*=}"; done
for _f in ''' + " ".join(_LISTS) + r'''; do declare -n _l=$_f; printf '%s\0' ${#_l[@]} "${_l[@]}"; done
for _f in profile_effort_args profile_auto_compact_args; do declare -F "$_f"; done; printf '\0'; declare -F profile_telemetry_hosts >/dev/null && profile_telemetry_hosts; printf '\0'; declare -F profile_check_notes >/dev/null && profile_check_notes; :'''


class Facts(NamedTuple):
    """Which of the hooks that a level goes to the script has, by their names, the TAKES; and the hosts that the agent reaches on its own, its TELEMETRY; and the profile's NOTES of the role. And its LISTS, each
    by its name, as the script has them when it is read: what profile_prepare adds is a launch's."""

    takes: tuple[str, ...] = ()
    telemetry: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    lists: Mapping[str, tuple[str, ...]] = {}


def facts(env: Mapping[str, str], directory: str, names: Mapping[str, str]) -> Facts:
    """Of the profile in DIRECTORY, for --check, which runs nothing of its agent's. The notes are made from NAMES, the variables that docs/profiles.md has for their hook."""
    p = _run(["bash", "-c", _FACTS, "_", directory + "/profile.sh", *("%s=%s" % x for x in names.items())], env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    lists, items = {}, p.stdout.decode(ENC, ERRS).split("\0")
    for name in _LISTS:
        n = int(items[0] or 0) if items else 0
        lists[name], items = tuple(items[1:n + 1]), items[n + 1:]
    takes, telemetry, notes = [*items, "", "", ""][:3]
    return Facts(tuple(takes.split()), tuple(telemetry.split()), tuple(x for x in notes.split("\n") if x), lists)


_VIEW = r'''_as_msg() { printf 'agent-sandbox: %s\n' "$*" >&2; }; _as_project_dir() { printf %s "$project"; }
_as_python() { if [[ -n ${AGENT_SANDBOX_TEST_PYTHON:-} ]]; then $AGENT_SANDBOX_TEST_PYTHON "$@"; else "$python" -I -S "$@"; fi; }
profile_home=$1 project=$2 python=$3; source "$1/profile.sh" >/dev/null && "$4" "$5" "$6"'''


def viewed(env: Mapping[str, str], directory: str, function: str, source: str, to: str, project: str) -> bool:
    """Has the FUNCTION of the profile in DIRECTORY, a `filter`, written its view of SOURCE in TO, for PROJECT? What it says is said. It has the names that docs/profiles.md gives it."""
    return process.status(_run(["bash", "-c", _VIEW, "_", directory, project, sys.executable, function, source, to], env, stdin=subprocess.DEVNULL)) == 0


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
