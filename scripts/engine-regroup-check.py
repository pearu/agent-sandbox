#!/usr/bin/env python3
"""The proof that a regroup of the engine changed nothing but its order
(docs/engine-refactor.md, Stage 2).

    scripts/engine-regroup-check.py OLD NEW

NEW is OLD regrouped: whole top-level functions and whole blocks of top-level glue moved,
and a section banner added before each module's first item. A banner is a top-level
line `# ===== MODULE NAME =====...`, the comment lines after it, and the blank line that
ends it (scripts/engine_parse.py's BANNER). Four checks, each printed:

- functions: every function's text is the same. bash's `declare -f` after sourcing each
  file without running it, as tests/helpers/common.bash's source_engine does; and each
  top-level function's own lines, from its header comment to its closing line, by name
  (the comments too, which `declare -f` drops).
- state: what sourcing leaves is the same: `declare -p` of every variable but bash's own
  changing ones (BASH_ARGV names the file sourced), `set +o` and `shopt -p`. A glue block
  moved past one it depends on at source time leaves another value here.
- lines: NEW's lines, less its banners, are OLD's as a multiset, and so are the blocks of
  top-level glue. It names each banner (its line and module), and any line that is in
  one file and not the other.
- dispatch: the lines after the last function, which run the engine when the file is
  executed, are byte-identical, from their first non-blank line to the file's end.

Exits 0 when all four hold, else 1.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine_parse import banners, parse, read_lines  # noqa: E402

# bash's own variables that change from one shell to the next, or name the file sourced.
NOISE = {
    "BASHPID", "BASH_ARGC", "BASH_ARGV", "BASH_ARGV0", "BASH_COMMAND", "BASH_LINENO",
    "BASH_MONOSECONDS", "BASH_SOURCE", "BASH_SUBSHELL", "EPOCHREALTIME", "EPOCHSECONDS",
    "FUNCNAME", "HISTCMD", "LINENO", "PIPESTATUS", "PPID", "RANDOM", "SECONDS", "SRANDOM",
    "_",
}
SHOW = 10  # differences named per check

PROBE = r'''
source "$1" </dev/null >/dev/null 2>&1
printf '\n@@functions\n'; declare -f
printf '\n@@variables\n'; declare -p
printf '\n@@options\n'; set +o; shopt -p
'''


def sourced(path: str) -> dict[str, list[str]]:
    """What a shell that sourced PATH holds, by part."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/")}
    out = subprocess.run(["bash", "--norc", "--noprofile", "-c", PROBE, "_", path],
                         capture_output=True, text=True, env=env, check=True).stdout
    parts: dict[str, list[str]] = {}
    cur = None
    for line in out.split("\n"):
        if line.startswith("@@"):
            cur = line[2:]
            parts[cur] = []
        elif cur:
            parts[cur].append(line)
    return parts


def split_functions(lines: list[str]) -> dict[str, str]:
    """`declare -f`'s output, by function."""
    funcs: dict[str, list[str]] = {}
    cur = None
    for line in lines:
        if line.endswith(" () ") and " " not in line[:-4]:
            cur = line[:-4]
            funcs[cur] = []
        if cur:
            funcs[cur].append(line)
    return {k: "\n".join(v).rstrip() for k, v in funcs.items()}


def variables(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        if not line.startswith("declare "):
            if out and line:
                out[-1] += "\n" + line  # a value that spans lines
            continue
        name = line.split(" ", 2)[2].split("=", 1)[0]
        if name not in NOISE:
            out.append(line)
    return out


def glue(lines: list[str], funcs, drop: set[int]) -> Counter:
    """The blocks of top-level lines between functions (and before the first), each
    stripped of its banner lines and its blank ends."""
    blocks = Counter()
    edges = [0] + [x for f in funcs for x in (f.head - 1, f.end)] + [len(lines)]
    for a, b in zip(edges[::2], edges[1::2]):
        body = [lines[i] for i in range(a, b) if i + 1 not in drop]
        while body and not body[0].strip():
            body.pop(0)
        while body and not body[-1].strip():
            body.pop()
        if body:
            blocks["\n".join(body)] += 1
    return blocks


def dispatch(path: str, lines: list[str], funcs) -> bytes:
    """The file's bytes after its last function, from their first non-blank line."""
    with open(path, "rb") as fh:
        raw = fh.read()
    k = funcs[-1].end if funcs else 0
    while k < len(lines) and not lines[k].strip():
        k += 1
    return b"".join(raw.splitlines(keepends=True)[k:])


def diff_named(what: str, a: dict, b: dict) -> list[str]:
    out = []
    for name in sorted(set(a) | set(b)):
        if name not in b:
            out.append(f"{what} {name}: in OLD only")
        elif name not in a:
            out.append(f"{what} {name}: in NEW only")
        elif a[name] != b[name]:
            out.append(f"{what} {name}: differs")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    old, new = argv
    ol, nl = read_lines(old), read_lines(new)
    of, nf = parse(ol), parse(nl)
    bans = banners(nl, nf)
    drop = {ln for b in bans for ln in range(b.start, b.end + 1)}
    failed = False

    def report(title: str, problems: list[str], ok: str):
        nonlocal failed
        if problems:
            failed = True
            print(f"{title}: FAILED, {len(problems)} difference(s)")
            for p in problems[:SHOW]:
                print(f"  {p}")
            if len(problems) > SHOW:
                print(f"  ... and {len(problems) - SHOW} more")
        else:
            print(f"{title}: ok, {ok}")

    so, sn = sourced(old), sourced(new)
    fo, fn = split_functions(so["functions"]), split_functions(sn["functions"])
    to = {f.name: ol[f.head - 1:f.end] for f in of}
    tn = {f.name: nl[f.head - 1:f.end] for f in nf}
    problems = diff_named("declare -f", fo, fn) + diff_named("the text of", to, tn)
    report("functions", problems,
           f"{len(fo)} identical by declare -f; {len(to)} top-level, each with its header "
           "comment, identical by text")

    vo, vn = variables(so["variables"]), variables(sn["variables"])
    oo, on = so["options"], sn["options"]
    problems = [f"OLD only: {v}" for v in sorted(set(vo) - set(vn))]
    problems += [f"NEW only: {v}" for v in sorted(set(vn) - set(vo))]
    problems += [f"option, OLD: {x}" for x in oo if x not in on]
    problems += [f"option, NEW: {x}" for x in on if x not in oo]
    report("state", problems, f"{len(vo)} variables (declare -p), set +o and shopt -p identical")

    co = Counter(ol)
    cn = Counter(x for i, x in enumerate(nl, 1) if i not in drop)
    problems = []
    for ln, text in enumerate(ol, 1):
        if co[text] > cn[text]:
            problems.append(f"OLD line {ln} not in NEW: {text!r}")
            co[text] -= 1
    co = Counter(ol)
    for ln, text in enumerate(nl, 1):
        if ln not in drop and cn[text] > co[text]:
            problems.append(f"NEW line {ln} not in OLD: {text!r}")
            cn[text] -= 1
    go, gn = glue(ol, of, set()), glue(nl, nf, drop)
    problems += [f"a glue block in OLD only: {b.splitlines()[0]!r}..." for b in go - gn]
    problems += [f"a glue block in NEW only: {b.splitlines()[0]!r}..." for b in gn - go]
    report("lines", problems,
           f"{len(ol)} lines and {sum(go.values())} glue blocks the same multiset; NEW adds "
           f"{len(drop)} lines, {len(bans)} banners")
    for b in bans:
        print(f"  banner: NEW lines {b.start}-{b.end}, module {b.module}")

    do, dn = dispatch(old, ol, of), dispatch(new, nl, nf)
    report("dispatch", [] if do == dn else ["the lines after the last function differ"],
           f"{len(do.splitlines())} lines after the last function, byte-identical")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
