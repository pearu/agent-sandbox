"""THE ENVIRONMENT INSIDE (#504, Stage 5a). bwrap clears it, so a variable is there by one of the rules here, or not at all; and of two rules for one name the later holds."""

from __future__ import annotations

import os
import pwd
from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple

from ..core import Refused, files
from ..core.connect import Of, filled
from .plan import Conda
from .reach import Reach

# what is passed where the caller has it: how things are shown and said; the network's, a CA's, and where the GPU's libraries are
LOCALE = ("LANG", "LC_ALL", "LC_CTYPE", "LC_MESSAGES", "LC_NUMERIC", "LC_TIME", "LC_COLLATE", "TZ", "COLORTERM", "NO_COLOR", "FORCE_COLOR")
NETWORK = ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "no_proxy", "all_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "CONDA_SSL_VERIFY", "MAMBA_SSL_VERIFY", "PIP_CERT",
           "GIT_SSL_CAINFO", "NODE_EXTRA_CA_CERTS", "NPM_CONFIG_CAFILE", "CARGO_HTTP_CAINFO", "CUDA_HOME", "CUDAToolkit_ROOT", "LD_LIBRARY_PATH")
# the tools of asb's own that send usage reports: each with where, and what turns it off (#304). `gh help environment` has its variable; the host is refused as any that is not listed, and gh works without it. The briefing has the host too (_as_briefing_write, Stage 5a)
TOOLS = (("gh", "cafe.github.com", "GH_TELEMETRY=false"),)
QUIET = {**dict([off.split("=", 1) for _, _, off in TOOLS]), "DO_NOT_TRACK": "1"}  # the last for any other tool that heeds it
ITSELF = ("HOME", "USER", "PATH", "TERM", "AGENT_SANDBOX")  # what asb says, whatever the caller has
A_SHELLS = ("PWD", "OLDPWD", "SHLVL", "_")  # what each shell says for itself; asb's own is one
SYSTEMS = ("/usr", "/bin", "/sbin", "/snap/bin")


class Script(NamedTuple):
    """What the profile says of the environment, as its script leaves it: the variables that it SETs, each `NAME=VALUE`; those that are PASSED from the caller; and those that it REFUSES (docs/profiles.md)."""

    sets: tuple[str, ...]
    passed: tuple[str, ...]
    refuses: tuple[str, ...]


def variables(of: Of, script: Script, r: Reach, native: bool, path: str, environ: Mapping[str, str], say: Callable[[str], None]) -> dict[str, str]:
    """Those that every sandbox of the profile's has, for a role that may reach R, with PATH the one inside; what is not taken as it was asked for, SAY says. Under NATIVE the role has all that the caller exports, as with no sandbox: nothing is refused, and
    nothing that is only a preference is set. Refused: what the script sets is no variable."""
    c = of.contract
    if bad := next((x for x in script.sets if "=" not in x), ""):
        raise Refused(1, "profile '%s': profile_env_set entry '%s' is not NAME=VALUE" % (c.name, bad))
    sets = dict((name, value) for name, _, value in (x.partition("=") for x in script.sets))
    channels = {} if native else {v: ch for ch in c.channels if ch.paths for v in ch.variables}  # each points a tool at the channel's path, whatever is given there
    if not native and c.base.variable and c.base.path:
        sets[c.base.variable] = c.base.path
    sets |= {v: filled(ch.paths[0].path, of) for v, ch in channels.items()}
    held = {*sets, *(() if native else script.refuses)}
    for name in (n for n in r.forward if n in held):
        if name in channels:
            say("not forwarding %s: profile '%s' points it at its '%s' channel; to use yours, connect it: '%s = read-only' in [connect]" % (name, c.name, channels[name].name, channels[name].name))
        else:
            say("not forwarding %s: profile '%s' sets or refuses it inside the sandbox" % (name, c.name))
    asked = [n for n in (*r.forward, *((n for n in environ if n not in (*ITSELF, *A_SHELLS)) if native else ())) if n not in held]
    out = {"HOME": of.guard.home, "USER": environ.get("USER") or _uids_name(), "PATH": path, "TERM": environ.get("TERM") or "dumb", "AGENT_SANDBOX": "1"}  # the last says that this is a sandbox, for an asb that is run inside
    out |= {} if native else QUIET
    out |= sets
    out |= {n: environ[n] for n in (*LOCALE, *script.passed, *NETWORK, *asked) if n in environ}
    for name, value in r.sets if c.project_env else ():
        if name in held or name in ("HOME", "USER", "AGENT_SANDBOX"):
            say("not setting %s from .agent-sandbox [env]: profile '%s' or the engine sets it inside the sandbox" % (name, c.name))
        else:
            out[name] = of.guard.home + value[1:] if value == "~" or value.startswith("~/") else value
    return out


def _uids_name() -> str:
    """The user's by the system; its number, where that has none, as in a container that runs as any uid."""
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return str(os.getuid())


def of_conda(has: Conda, r: Reach, environ: Mapping[str, str]) -> dict[str, str]:
    """Conda's, where the role HAS some of it: the environment that is active; whose root it is, asb's own or what the caller names; and where packages are looked for, the role's cache first."""
    if not (has.base or has.environment):
        return {}
    whose = {"MAMBA_ROOT_PREFIX": has.base} if has.tool else {n: environ.get(n, "") for n in ("MAMBA_ROOT_PREFIX", "CONDA_ROOT_PREFIX", "CONDA_PYTHON_EXE")}
    active = {"CONDA_PREFIX": has.environment, "CONDA_DEFAULT_ENV": r.conda.name, "CONDA_SHLVL": r.conda.level} if has.environment else {}
    packages = ",".join([has.cache, *([has.base + "/pkgs"] if has.base and os.path.isdir(has.base + "/pkgs") else [])])
    return {name: value for name, value in {**active, **whose, "CONDA_PKGS_DIRS": environ.get("CONDA_PKGS_DIRS") or packages}.items() if value}


def with_tools(path: str, slot: str, say: Callable[[bool, str], None]) -> str:
    """PATH with the programs of the tools' environment at SLOT right before the first directory of the system's, or at its end; as it is, where there is none, or it has no program."""
    directory = slot + "/bin"
    programs = files.listed(directory) if slot else []
    if not programs:
        return path
    say(False, "tools env %s on PATH before the system directories: %s" % (slot, " ".join(programs)))
    dirs = [d for d in path.split(":") if d and d != directory]
    first = next((n for n, d in enumerate(dirs) if _systems(d)), len(dirs))
    return ":".join([*dirs[:first], directory, *dirs[first:]])


def _systems(directory: str) -> bool:
    return directory in SYSTEMS or directory.startswith("/usr/")


def words(variables_: Mapping[str, str]) -> list[str]:
    return [w for name, value in variables_.items() for w in ("--setenv", name, value)]


def exported(environ: Mapping[str, str], locale: Sequence[str]) -> dict[str, str]:
    """The caller's: ENVIRON, but that asb's Python may have a LC_ALL of its own (_as_package). LOCALE: the caller's, or nothing."""
    return {**{n: v for n, v in environ.items() if n != "LC_ALL"}, **dict(zip(("LC_ALL",), locale))}
