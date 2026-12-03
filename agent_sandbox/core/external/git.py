"""What --init needs of git, each by the git command line the engine ran."""

import subprocess

from .. import ENC, ERRS
from . import process


def toplevel(path, env):
    """The top of the git repository PATH is in, or "" when it is in none
    (`git -C PATH rev-parse --show-toplevel`)."""
    p = process.run(["git", "-C", path, "rev-parse", "--show-toplevel"], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).rstrip("\n") if p.returncode == 0 else ""


def tracked(path, name, env):
    """Does the repository at PATH track NAME, a literal path (`git ls-files`)?"""
    p = process.run(["git", "-C", path, "ls-files", "--", ":(literal)" + name], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return bool(p.stdout)  # git quotes a name with a newline: its first line is never empty


def clone_shared(path, tree, gitdir, branch, env):
    """The repository at PATH cloned to TREE, sharing PATH's objects, its history in GITDIR,
    on a new BRANCH; True when both steps succeed (`git clone --shared
    --separate-git-dir`, then `git switch -c`), git's own messages said."""
    if process.run(["git", "-C", path, "clone", "-q", "--shared", "--separate-git-dir=" + gitdir, ".", tree], env).returncode:
        return False
    return process.run(["git", "-C", tree, "switch", "-q", "-c", branch], env).returncode == 0


def config_get(path, key, env):
    """KEY's value as git reads it at PATH (`git config KEY`), "" when it has none."""
    p = process.run(["git", "-C", path, "config", key], env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout.decode(ENC, ERRS).rstrip("\n")


def config_set(path, key, value, env):
    """KEY set to VALUE in the repository at PATH's own config (`git config KEY VALUE`)."""
    process.run(["git", "-C", path, "config", key, value], env)
