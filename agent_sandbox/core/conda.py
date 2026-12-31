"""Whose conda a sandbox gets (#504, Stage 5a): the host's own, or asb's, a micromamba and a conda root that install.sh places. For a launch and --check, for --init, and for --roles.

THE FIRST WORD COUNTS: one that is given for the line (--init's --conda-base), AGENT_SANDBOX_CONDA_BASE, the project's file, the answer that install.sh keeps in ~/.config/agent-sandbox/conda. With
none, it is the host's where the host has a conda, else asb's.

AN ENVIRONMENT BY ITS NAME is BASE/envs/NAME under the host's, which every project shares; under asb's root it is in a directory of the project's own, so that two projects' environments of one name are two."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from . import ENC, ERRS, Refused, lines, msg, read_text, sha256_text, tilde
from .external import conda
from .files import listed, read_if_regular
from .policy import SECTIONS
from .text import realpath_s
from .values import under

VARIABLE = "AGENT_SANDBOX_CONDA_BASE"
HOST, OWN = "host", "sandbox"  # the words for them
LONGEST = 255  # bytes: the placeholder that conda's packages are built with for the prefix, which an install writes over in their files


class Conda(NamedTuple):
    """asb's OWN or the host's; WHY, what said so; the HOST's base, or "" where it has none; asb's ROOT, and the directory of its micromamba, the TOOL; what is SAID on the way; and the host's base that was passed OVER, "" for none, where it was asked for."""

    own: bool
    why: str
    host: str
    root: str
    tool: str
    said: tuple[str, ...] = ()
    over: str = ""

    @property
    def base(self) -> str:
        """What holds its environments, or ""."""
        return self.root if self.own else self.host

    def env(self, name: str, project: str) -> str:
        """The prefix that NAME has in PROJECT, there or not; "" under a host's that has no base."""
        return own_env(self.root, name, project) if self.own else self.host and "%s/envs/%s" % (self.host, name)


def own(root: str, project: str) -> str:
    """What holds PROJECT's environments under asb's ROOT: its name made plain, cut short, and a part of its path's digest."""
    return "%s/envs/%s-%s" % (root, re.sub("[^A-Za-z0-9._-]", "-", os.path.basename(project))[:32], sha256_text(project)[:12])


def own_env(root: str, name: str, project: str) -> str:
    """That of NAME there."""
    return own(root, project) + "/" + name


def home(environ: Mapping[str, str]) -> str:
    """Where install.sh places what it builds: asb's conda root, its micromamba, the proxy's environment."""
    return environ.get("AGENT_SANDBOX_HOME") or environ["HOME"] + "/.local/share/agent-sandbox"


def placed(environ: Mapping[str, str]) -> tuple[str, str]:
    """asb's root, and the directory of its micromamba."""
    return home(environ) + "/conda", home(environ) + "/micromamba/bin"


def active(environ: Mapping[str, str]) -> str:
    """The environment that is active in the shell, and is there; or ""."""
    prefix = environ.get("CONDA_PREFIX", "")
    return prefix if os.path.isdir(prefix) and not whole(prefix, environ["HOME"]) else ""


def whole(path: str, home: str) -> str:
    """What PATH leads to, where that is the root, the HOME or what holds it; else "". What conda has is bound whole, so such a one is neither a base nor an environment."""
    there, home = os.path.realpath(path), os.path.realpath(home)
    return "" if not under(home, there) else "the root" if there == "/" else "the home directory" if there == home else "a directory that holds the home"


def passed_over(path: str, home: str) -> str:
    """That PATH, an environment or a base, is one that is WHOLE."""
    return "conda's %s is %s, so it is not bound: the sandbox would have all that is in it. asb goes on without it" % (path, whole(path, home))


def host(environ: Mapping[str, str]) -> str:
    """The base of the host's conda, by the first sign that holds: a variable that names it, the active environment's place, and what conda itself says, or mamba; "": none. One that is
    WHOLE is none, and the next sign is asked."""
    return _found(environ)[0]


def host_said(environ: Mapping[str, str]) -> str:
    """The same, and one that something named and that is passed over before it is said, as a launch says it."""
    base, over = _found(environ)
    if over:
        msg(passed_over(over, environ["HOME"]))
    return base


def _found(environ: Mapping[str, str]) -> tuple[str, str]:
    """The base, and the first that something named and that is passed over before it, each "" for none."""
    over = ""
    for b in filter(None, _signs(environ)):
        if not whole(b, environ["HOME"]):
            return b, over
        over = over or b
    return "", over


def _signs(environ: Mapping[str, str]) -> Iterator[str]:
    yield from (environ[v] for v in ("MAMBA_ROOT_PREFIX", "CONDA_ROOT_PREFIX") if os.path.isdir(environ.get(v, "")))
    python, shell = environ.get("CONDA_PYTHON_EXE", ""), environ.get("CONDA_PREFIX", "")
    if _runs(python):
        yield os.path.dirname(os.path.dirname(python))
    above, envs, name = shell.rpartition("/envs/")
    if envs and name:
        if not whole(above, environ["HOME"]):  # else nothing named it: the environment is in a directory `envs` there
            yield above
    elif active(environ) and os.path.isdir(shell + "/envs"):
        yield shell
    yield from (b for p in dict.fromkeys((program(environ), "conda", "mamba")) if os.path.isdir(b := conda.base(p, environ)))


def program(environ: Mapping[str, str]) -> str:
    """The host's conda: the one that CONDA_EXE names, or a word for PATH."""
    named = environ.get("CONDA_EXE", "")
    return named if _runs(named) else "conda"


def _runs(path: str) -> bool:
    return os.path.isabs(path) and os.access(path, os.X_OK)


def asked(environ: Mapping[str, str]) -> str:
    """The word of the variable, or "". Refused: it is none."""
    words, by = SECTIONS["conda"].keys["base"].words, environ.get(VARIABLE, "")
    if by and by not in words:
        raise Refused(2, "%s='%s' is none of %s" % (VARIABLE, by, ", ".join(words)))
    return by


def whose(environ: Mapping[str, str], file: str = "", given: tuple[str, str] = ("", "")) -> Conda:
    """The conda that applies, by the word that is GIVEN for the line and where, the variable, that of the project's FILE and install.sh's. Refused: the variable has a word that is none."""
    by, words = asked(environ), SECTIONS["conda"].keys["base"].words
    kept, (there, over) = tilde(environ["HOME"] + "/.config/agent-sandbox/conda", environ["HOME"]), _found(environ)
    installed, said = _installed(environ["HOME"]), []
    if installed and installed not in words:
        if not (given[0] or by or file):  # else it is not asked
            said.append("%s: conda base '%s' is neither host nor sandbox; ignoring it" % (kept, installed))
        installed = ""
    word, why = next(((w, where) for w, where in (given, (by, VARIABLE), (file, "[conda] base"), (installed, kept)) if w), ("", ""))
    if word == OWN:
        over = ""
    elif over:
        said.append(passed_over(over, environ["HOME"]))
    has = bool(there or over or os.path.isdir(environ.get("CONDA_PREFIX", "")) or any(_runs(environ.get(v, "")) for v in ("CONDA_EXE", "MAMBA_EXE")))
    if not word:
        word, why = (HOST, "default: this host has conda") if has else (OWN, "default: no conda on this host")
    elif word == HOST and not has:
        said.append("%s says host, but this host has no conda (MAMBA_ROOT_PREFIX, CONDA_ROOT_PREFIX, an active env, CONDA_EXE, conda on PATH): agent-sandbox's micromamba is used" % why)
        word, why = OWN, why + ", but no conda on this host"
    return Conda(word == OWN, why, there, *placed(environ), tuple(said), over)


def _installed(home: str) -> str:
    try:
        return read_text(home + "/.config/agent-sandbox/conda").strip()
    except OSError:
        return ""


def sources(prefix: str) -> list[str]:
    """The source trees that the environment at PREFIX imports from by an editable install (#268), in order, each a directory that is there and not the environment's own, by its plain name. Whoever may write in the
    environment chooses them."""
    found = {realpath_s("/", x) for x in _named(prefix) if x.startswith("/") and os.path.isdir(x)}
    return sorted(x for x in found if not under(x, realpath_s("/", prefix)))


def _named(prefix: str) -> Iterator[str]:
    """What says one: a wheel's direct_url.json that is marked editable (pip install -e), the first line of an .egg-link (setup.py develop), and each line of a .pth."""
    for python in listed(prefix + "/lib"):
        site = "%s/lib/%s/site-packages" % (prefix, python)
        for name in listed(site) if python.startswith("python") else ():
            if name.endswith(".dist-info"):
                yield _editable(_text(site + "/" + name + "/direct_url.json"))
            elif name.endswith(".egg-link"):
                yield from lines(_text(site + "/" + name))[:1]
            elif name.endswith(".pth"):
                yield from lines(_text(site + "/" + name))


def _text(path: str) -> str:
    """The text at PATH, through a link too, as an environment may have its files; "" where no regular file is there, or none that can be read."""
    return read_if_regular(os.path.realpath(path)).decode(ENC, ERRS)


def _editable(text: str) -> str:
    """The directory of a direct_url.json, whose TEXT it is, that is marked editable; or ""."""
    import json  # here, and the next: no launch needs them
    import urllib.parse

    try:
        match json.loads(text):
            case {"url": str(url), "dir_info": {"editable": True}}:
                return urllib.parse.unquote_to_bytes(url.removeprefix("file://").encode(ENC, ERRS)).decode(ENC, ERRS)
    except (ValueError, RecursionError):
        pass
    return ""


def fits(prefix: str, what: str) -> None:
    """Refused: PREFIX is too long for conda's packages. Any base's, any prefix's, there or not: micromamba installs under a longer one and says nothing, and the binaries break. WHAT names it, for the refusal."""
    n = len(os.fsencode(prefix))
    if n > LONGEST:
        raise Refused(1, "%s: the conda prefix %s is %d bytes, longer than %d: conda packages' binaries are relocated through a %d-byte placeholder, so binaries installed there would break -- "
                         "use a shorter path, or ask for the feature at https://github.com/pearu/agent-sandbox/issues" % (what, prefix, n, LONGEST, LONGEST))
