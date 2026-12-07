"""The corpus of the dot-file document's tests (#504, T67): real dot-files, as --init
writes them for each shipped model, mutated as a user's hand or editor leaves them.

The bases are made by running --init in-process (init_harness), with and without an
environment, first runs and re-runs; each base is then mutated in every way MUTATIONS
names, with a fixed seed, so that a run of the tests sees the same files and a failure
is reproduced by its name, BASE.MUTATION. The harness's temporary root in a file (the
project's path, the conda base's) is written /H."""

import os
import pathlib
import random
import re
import subprocess

from init_harness import ENGINE, Harness

from agent_sandbox.core import ENC, ERRS

SEED = 67

# name: the --init runs whose last leaves the base; a base without an environment is
# made with --no-env since T77, whose default a first run without --env takes
BASES = {
    "roles": ["roles --no-env"],
    "roles-env": ["roles --env dev"],
    "roles-2-env": ["roles implementer=2 --env dev"],
    "roles-completed": ["roles --no-env", "roles --env dev"],
    "roles-added": ["roles --no-env", "roles implementer=3 planner=2"],
    "roles-dropped": ["roles implementer=3 --no-env", "roles implementer=1"],
    "roles-cbase": ["roles --env dev --conda-base host"],
    "roles-gpu": ["roles --enable-gpu --no-env"],
    "github": ["github --no-env"],
    "github-env": ["github --env dev"],
    "market": ["market"],
    "roles+github": ["roles --no-env", "github --no-env"],
    "market+roles-env": ["market", "roles --env dev"],
}


class _Quiet:
    """The capture Harness clears between runs; here nothing is read back."""

    def readouterr(self):
        return "", ""


def bases(tmp: pathlib.Path) -> dict[str, bytes]:
    """Each base's bytes, made under TMP."""
    out = {}
    for name, steps in BASES.items():
        d = tmp / name
        d.mkdir()
        hs = Harness(d, _Quiet())
        (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
        stub = hs.bin / "conda"
        stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
        stub.chmod(0o755)
        env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
        try:
            for w in steps:
                st, said = hs.init(w, env)
                assert st == 0, (name, w, said)
        finally:
            hs.stop()
        out[name] = (hs.proj / ".agent-sandbox").read_bytes().replace(str(hs.h).encode(), b"/H")
    return out


def _each(lines, pred, f):
    return b"\n".join(f(x) if pred(x) else x for x in lines)


def mutations(b: bytes, rng: random.Random) -> dict[str, bytes]:
    """B as written, and each mutation of it, by name."""
    L = b.split(b"\n")
    heads = [i for i, x in enumerate(L) if x.startswith(b"[")]
    items = [i for i, x in enumerate(L) if x and not x.startswith((b"[", b"#"))]
    shadows = [i for i, x in enumerate(L) if x.startswith(b"# [")]

    def at(i, f):
        M = list(L)
        M[i] = f(M[i])
        return b"\n".join(M)

    def anything(_):
        return True

    out = {
        "as-written": b,
        "crlf": b.replace(b"\n", b"\r\n"),
        "marks-crlf": _each(L, lambda x: x.startswith(b"# ----"), lambda x: x + b"\r"),
        "no-final-newline": b.rstrip(b"\n"),
        "truncated": b[: len(b) * 2 // 3],
        "trailing-blanks": _each(L, bool, lambda x: x + b" \t"),
        "tabs-around": _each(L, bool, lambda x: b"\t" + x + b"\t"),
        "indented": _each(L, bool, lambda x: b"  " + x),
        "vt-ff-around-headers": _each(L, lambda x: x.startswith(b"["), lambda x: b"\v" + x + b"\f"),
        "header-blanks-inside": _each(L, anything, lambda x: re.sub(rb"^\[([^]:]*)(:?)([^]]*)\]", rb"[ \1 \2 \3 ]", x)),
        "header-comment-after": _each(L, lambda x: x.startswith(b"["), lambda x: x + b"  # a note"),
        "header-text-after": _each(L, lambda x: x.startswith(b"["), lambda x: x + b"x"),
        "text-after-bracket": _each(L, lambda x: x.startswith(b"["), lambda x: re.sub(rb"\]", b"]x", x, count=1)),
        "cr-inside-header": _each(L, lambda x: x.startswith(b"["), lambda x: x.replace(b":", b"\r:", 1)),
        "empty-header-after": _each(L, lambda x: x.startswith(b"["), lambda x: x + b"\n[]"),
        "blank-header-after": _each(L, lambda x: x.startswith(b"["), lambda x: x + b"\n[ ]"),
        "items-indented": _each(L, lambda x: x and not x.startswith((b"[", b"#")), lambda x: b"  " + x),
        "shadow-text-after": _each(L, lambda x: x.startswith(b"# ["), lambda x: re.sub(rb"\]", b"]x", x, count=1)),
        "shadow-blanks-inside": _each(L, lambda x: x.startswith(b"# ["), lambda x: re.sub(rb"^# \[([^]:]*)(:?)([^]]*)\]", rb"# [ \1 \2 \3 ]", x)),
        "shadow-tab": _each(L, lambda x: x.startswith(b"# ["), lambda x: b"#\t" + x[2:]),
        "shadow-name-longer": _each(L, lambda x: x.startswith(b"# ["), lambda x: re.sub(rb"^# \[([^]:]*)", rb"# [\1-x", x)),
        "eq-blanks": _each(L, anything, lambda x: re.sub(rb"^(\s*)([^#=\s]+)\s*=\s*", rb"\1\2   =\t", x)),
        "key-blank-inside": _each(L, anything, lambda x: re.sub(rb"^(\s*)([^#=\s])([^#=\s]+)\s*=", rb"\1\2 \3 =", x)),
        "empty": b"",
    }
    for k, i in enumerate(rng.sample(heads, min(3, len(heads)))):
        out["header-commented-%d" % k] = at(i, lambda x: b"# " + x)
    for k, i in enumerate(shadows[:3]):
        out["uncommented-%d" % k] = at(i, lambda x: x[2:])
    for k, i in enumerate(rng.sample(items, min(3, len(items)))):
        out["item-commented-%d" % k] = at(i, lambda x: b"#" + x)
    M = list(L)
    rng.shuffle(M)
    out["shuffled"] = b"\n".join(M)
    if heads:
        i = rng.choice(heads)
        M = list(L)
        M[i:i] = [b"user.example.org", b"# a user's note", b""]
        out["user-lines"] = b"\n".join(M)
    M = list(L)
    M.insert(len(M) // 2, b"\xff\xfe caf\xe9 = 1")
    out["non-utf8"] = b"\n".join(M)
    M = list(L)
    M.insert(len(M) // 2, b"x\x00y = 1")
    out["nul"] = b"\n".join(M)
    return out


def corpus(tmp: pathlib.Path) -> dict[str, bytes]:
    """Every file, by its name BASE.MUTATION."""
    rng = random.Random(SEED)
    return {"%s.%s" % (name, m): v for name, b in bases(tmp).items() for m, v in mutations(b, rng).items()}


# bash's own parser, sourced from the tree's engine: _as_dotfile_parse with its
# _as_dotfile_line replaced by a recorder of each item line (SECTION, GLOB, LINE), and
# the role lines it files apart (_df_role_lines) after; one bash for every file, each
# file's records ended by a line of its own
_BASH = r'''
source "$1"; shift
_as_dotfile_line() { printf 'L\t%s\t%s\t%s\0' "$1" "$2" "$3"; }
each() {
  local -a _df_allow=() _df_share=() _df_forward=() _df_env_set=() _df_env_set_by=() _df_env_refuse=() _df_channel_lines=() _df_preset_lines=() _df_net_host_port=() _df_net_agent_port=()
  local -a _df_connect=() _df_preset_by=() _df_role_globs=() _df_profile_kv=() _df_profile_pairs=() _df_profile_vals=() _df_deny=() _df_role_lines=()
  local -a _df_briefing_globs=() _df_briefing_files=() _df_briefing_start=() _df_briefing_context=() _df_briefing_asking=() _df_ssh=() _df_perm=() _df_serve=() _df_agent=()
  local _df_net_git="" _df_net_retrieve_only="" _df_net_hosts="" _df_hosts_seen="" _df_net_mode="" _df_share_set=0 _df_conda_name="" _df_conda_prefix="" _df_conda_write="" _df_conda_pkgs="" _df_conda_base=""
  local -a _df_gpu_devices=() _df_remote=()
  local _df_gpu_mode="" _df_seccomp_mode="" _df_briefing_mode="" _df_overlay_mode="" _df_preset="" _df_role="" x
  _as_dotfile_parse "$1" 2>/dev/null
  for x in "${_df_role_lines[@]}"; do printf 'R\t%s\0' "$x"; done
}
for f; do each "$f"; printf 'E\0'; done
'''


def bash_items(paths, locale="C"):
    """Per file of PATHS, bash's (SECTION, LINE) of each item line, SECTION `name:glob`,
    the engine's parser run under LC_ALL=LOCALE."""
    p = subprocess.run(["bash", "-c", _BASH, "bash", ENGINE, *paths], capture_output=True, check=True,
                       env={"LC_ALL": locale, "PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    out, cur = [], []
    for rec in p.stdout.decode(ENC, ERRS).split("\0")[:-1]:
        f = rec.split("\t", 3)
        if f[0] == "E":
            out.append(cur)
            cur = []
        elif f[0] == "L":
            cur.append((f[1] + ("" if f[2] == "*" else ":" + f[2]), f[3]))
        else:  # R GLOB SECTION LINE
            cur.append((f[2] + ":" + f[1], f[3]))
    return out
