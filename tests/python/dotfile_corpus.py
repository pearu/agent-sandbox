"""The corpus of the dot-file document's tests (#504, T67): real dot-files, as --init
writes them for each shipped model, mutated as a user's hand or editor leaves them.

The bases are made by running --init in-process (init_harness), with and without an
environment, first runs and re-runs; each base is then mutated in every way MUTATIONS
names, with a fixed seed, so that a run of the tests sees the same files and a failure
is reproduced by its name, BASE.MUTATION. The harness's temporary root in a file (the
project's path, the conda base's) is written /H."""

import pathlib
import random
import re

from init_harness import Harness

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
