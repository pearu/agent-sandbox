#!/usr/bin/env python3
"""The engine's size: its lines, by function and by module (docs/engine-refactor.md).

    scripts/engine-size.py [--engine FILE] [--map TSV] [--package DIR]
                           [--tsv] [--functions] [--state] [--check-map [--counts]]
                           [--check-sections]

The bash engine (default: agent-sandbox) is counted three ways:
- the whole file: lines, and of them code, comment and blank. A comment line is one
  whose first non-blank character is `#`; a blank one has none; every other line is
  code. A heredoc's lines are counted by the same rule (a line of its text that starts
  with `#` is a comment line);
- by function: every top-level function, with its header comment, and the functions
  defined inside one (scripts/engine_parse.py says how they are found);
- by module, from the map (default: scripts/engine-modules.tsv; engine_parse.py says
  what its rows name). A line no row covers counts as `(unmapped)`.

The Python package (default: agent_sandbox/, when it exists) is counted by module, one
module per file (a subpackage's files count to the subpackage), each line by its tokens: a
docstring's (a string statement first in a module, class or function), a comment's alone,
none (blank), or code's -- the measure of #504's restructuring, code lines with no
docstring, comment or blank.

Transitional lines, which exist only for the program's transition, are counted apart
(within the totals, and again on their own). The mark is a comment line
`# transitional: STAGE`, naming the stage that removes them. It marks:
- in a function's header comment (bash), or right above a `def` or `class` (Python):
  the whole function;
- anywhere else: the lines from the mark to the next `# end transitional` line, both
  included. A mark with no end is an error.

--tsv prints one record per line for a baseline file, its first field the record's kind:
    total    lines code comment blank functions nested transitional
    module   NAME lines code comment blank functions transitional
    function NAME module start end lines header
    python   MODULE lines code comment blank transitional docstring
--state prints, per module, the shared state its lines read and write by dynamic scope:
agent_sandbox()'s own locals, the dot-file's `_df_*`, the connection maps' `_connect_*`
and the profile contract's `profile_*` variables. A function's own `local` of a name
hides it there; a heredoc's text and comments are skipped. A write is an assignment (`N=`, `N+=`, `N[k]=`), `read`/`mapfile`/
`printf -v` into N, or `unset N`; a read is `$N`, `${N...}`, `-v N`, or N as a word in
an arithmetic `(( ))` or index. It is a reading of the text, not of bash's scoping: it
over-counts a name a nested function or a subshell declares, and misses one reached
through `eval` or a nameref. With --tsv:
    state    MODULE FAMILY written read NAMES-WRITTEN NAMES-READ-ONLY
--check-map prints what the map gets wrong (a function it lacks, a row naming nothing
or listed twice, rows that overlap, lines no row covers) and exits 1 if anything is;
with --counts, also a row whose lines column differs from what it counts.
--check-sections prints what sits outside its module's section and exits 1 if anything
does: the file is regrouped by module (Stage 2), each section opened by a banner,
`# ===== MODULE NAME =====`. Every module of the map has one; a top-level function and a
block of top-level glue sit in their row's module's section (a function's phases and
nested functions stay inside it, whatever their module); the header comes first and the
dispatch, the lines after the last function, last. A new function goes in its module's
section, and its row in the map at the same place. scripts/check.sh runs it with
--check-map on the engine.
"""

from __future__ import annotations

import argparse
import ast
import io
import os
import re
import sys
import tokenize

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine_parse import (  # noqa: E402
    UNMAPPED, heredoc_lines, kind, parse, read_lines, read_map, resolve, sections,
)

MARK = re.compile(r"^\s*#\s*transitional:\s*(\S.*?)\s*$")
END_MARK = re.compile(r"^\s*#\s*end transitional\s*$")


class Refused(Exception):
    pass


def transitional_lines(lines: list[str], defs: list[tuple[int, int, int]]) -> set[int]:
    """The 1-based line numbers marked transitional. DEFS: (head, start, end) of each
    function, so that a mark in its header comment takes the whole function."""
    marked: set[int] = set()
    in_header = {}
    for head, start, end in defs:
        for ln in range(head, start):
            in_header[ln] = (head, end)
    i, n = 0, len(lines)
    while i < n:
        if not MARK.match(lines[i]):
            i += 1
            continue
        ln = i + 1
        if ln in in_header:
            head, end = in_header[ln]
            marked.update(range(head, end + 1))
            i = end
            continue
        j = i + 1
        while j < n and not END_MARK.match(lines[j]):
            j += 1
        if j == n:
            raise Refused(f"line {ln}: `# transitional:` with no `# end transitional`")
        marked.update(range(ln, j + 2))
        i = j + 1
    return marked


def count(lines: list[str], numbers) -> dict[str, int]:
    c = {"lines": 0, "code": 0, "comment": 0, "blank": 0}
    for ln in numbers:
        c["lines"] += 1
        c[kind(lines[ln - 1])] += 1
    return c


def python_defs(lines: list[str]) -> list[tuple[int, int, int]]:
    """(head, start, end) of each def or class, the end by indentation; head is the
    first of the comment and decorator lines right above it."""
    out = []
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)(?:async\s+def|def|class)\s", line)
        if not m:
            continue
        indent = len(m.group(1))
        head = i
        while head > 0 and lines[head - 1].strip().startswith(("#", "@")):
            head -= 1
        j = i + 1
        while j < len(lines):
            s = lines[j]
            if s.strip() and len(s) - len(s.lstrip()) <= indent:
                break
            j += 1
        while j - 1 > i and not lines[j - 1].strip():
            j -= 1
        out.append((head + 1, i + 1, j))
    return out


def python_count(lines: list[str]) -> dict[str, int]:
    """A Python file's LINES by kind: code, docstring, comment, blank (above)."""
    src = "".join(x + "\n" for x in lines)
    doc: set[int] = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            b = node.body[0]
            if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str):
                doc.update(range(b.lineno, (b.end_lineno or b.lineno) + 1))
    code: set[int] = set()
    comment: set[int] = set()
    skip = (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER)
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type not in skip:
            (comment if tok.type == tokenize.COMMENT else code).update(range(tok.start[0], tok.end[0] + 1))
    code -= doc
    comment -= code | doc
    n = len(lines)
    return {"lines": n, "code": len(code), "docstring": len(doc), "comment": len(comment),
            "blank": n - len(code) - len(doc) - len(comment)}


def python_package(pkg: str) -> list[tuple[str, dict[str, int], int]]:
    if not os.path.isdir(pkg):
        return []
    acc: dict[str, dict[str, int]] = {}
    trans: dict[str, int] = {}
    for root, dirs, files in os.walk(pkg):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for fn in sorted(files):
            if not fn.endswith(".py"):
                continue
            path = os.path.join(root, fn)
            parts = os.path.relpath(path, pkg).split(os.sep)
            module = parts[0] if len(parts) > 1 else os.path.splitext(fn)[0]
            lines = read_lines(path)
            c = python_count(lines)
            try:
                t = len(transitional_lines(lines, python_defs(lines)))
            except Refused as e:
                raise Refused(f"{path}: {e}") from None
            a = acc.setdefault(module, {"lines": 0, "code": 0, "docstring": 0, "comment": 0, "blank": 0})
            for k in a:
                a[k] += c[k]
            trans[module] = trans.get(module, 0) + t
    return [(m, acc[m], trans[m]) for m in sorted(acc)]


FAMILIES = ("agent_sandbox", "_df_*", "_connect_*", "profile_*")
LOCAL = re.compile(r"^\s*(?:local|declare|typeset)\b((?:\s+-[A-Za-z]+)*)\s+(.*)$")


def declared(text: str) -> list[str]:
    """The names a `local`/`declare` line declares."""
    m = LOCAL.match(re.split(r"\s#", text, maxsplit=1)[0])
    if not m:
        return []
    return re.findall(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_]*)(?==|\s|$|\[)", m.group(2))


def shared_state(lines, funcs, owner):
    """{module: {family: (written set, read set)}}."""
    top = next((f for f in funcs if f.name == "agent_sandbox"), None)
    as_locals: set[str] = set()
    if top:
        # its locals at any depth of its blocks (bash scopes a `local` to the function),
        # not those of a function defined inside it
        inner = {ln for g in top.nested for ln in range(g.start, g.end + 1)}
        for ln in range(top.start + 1, top.end):
            if ln not in inner:
                as_locals.update(declared(lines[ln - 1]))

    def family(name: str) -> str | None:
        if name.startswith("_df_"):
            return "_df_*"
        if name.startswith("_connect_"):
            return "_connect_*"
        if name.startswith("profile_"):
            return "profile_*"
        if name in as_locals:
            return "agent_sandbox"
        return None

    # each line's function (innermost top-level one), and that function's own locals
    own: dict[int, set[str]] = {}
    fn_of = [None] * (len(lines) + 1)
    for f in funcs:
        mine: set[str] = set()
        if f.name != "agent_sandbox":
            for ln in range(f.start, f.end + 1):
                mine.update(declared(lines[ln - 1]))
        own[f.start] = mine
        for ln in range(f.start, f.end + 1):
            fn_of[ln] = f.start
    w_re = re.compile(r"(?:^|[\s;&|(])(?:local\s+(?:-\w+\s+)*|declare\s+(?:-\w+\s+)*)?"
                      r"([A-Za-z_][A-Za-z0-9_]*)(?:\[[^]]*\])?\+?=")
    w2_re = re.compile(r"\b(?:read|mapfile|readarray)\b[^;|&]*?\s([A-Za-z_][A-Za-z0-9_]*)\s*(?:<|$|;|\))"
                       r"|\bprintf\s+-v\s+([A-Za-z_][A-Za-z0-9_]*)|\bunset\s+(?:-v\s+)?([A-Za-z_][A-Za-z0-9_]*)")
    r_re = re.compile(r"\$\{?[#!]?([A-Za-z_][A-Za-z0-9_]*)|-v\s+([A-Za-z_][A-Za-z0-9_]*)")
    a_re = re.compile(r"\(\((.*?)\)\)|\[([^]$]*)\]")
    heredoc = heredoc_lines(lines)  # a heredoc's text is no code
    out: dict[str, dict[str, tuple[set, set]]] = {}
    for ln in range(1, len(lines) + 1):
        text = re.split(r"\s#\s", lines[ln - 1], maxsplit=1)[0]
        if ln in heredoc or not text.strip() or text.lstrip().startswith("#"):
            continue
        mod = owner[ln] or UNMAPPED
        hidden = own.get(fn_of[ln], set()) if fn_of[ln] else set()
        found = []
        for m in w_re.finditer(text):
            found.append((m.group(1), "w"))
        for m in w2_re.finditer(text):
            found.append((m.group(1) or m.group(2) or m.group(3), "w"))
        for m in r_re.finditer(text):
            found.append((m.group(1) or m.group(2), "r"))
        for m in a_re.finditer(text):
            for word in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", m.group(1) or m.group(2) or ""):
                found.append((word, "r"))
        for name, how in found:
            fam = family(name)
            if fam is None or name in hidden:
                continue
            ws, rs = out.setdefault(mod, {}).setdefault(fam, (set(), set()))
            (ws if how == "w" else rs).add(name)
    return out


def tsv(*fields) -> None:
    print("\t".join(map(str, fields)))


def run(args) -> int:
    lines = read_lines(args.engine)
    n = len(lines)
    try:
        funcs = parse(lines)
    except ValueError as e:
        raise Refused(f"{args.engine}: {e}") from None
    defs = [(f.head, f.start, f.end) for f in funcs]
    defs += [(g.head, g.start, g.end) for f in funcs for g in f.nested]
    trans = transitional_lines(lines, defs)
    rows = read_map(args.map) if os.path.exists(args.map) else []
    got = resolve(lines, funcs, rows)
    owner = got.owner

    if args.check_map or args.check_sections:
        problems = list(got.problems) if args.check_map else []
        if args.check_map and args.counts:
            own: dict[str, int] = {}
            for ln in range(1, n + 1):
                if got.item[ln]:
                    own[got.item[ln]] = own.get(got.item[ln], 0) + 1
            for row in rows:
                if row.item in own and row.lines != str(own[row.item]):
                    problems.append(f"map line {row.lineno}: {row.item} has {own[row.item]} "
                                    f"lines, the map says {row.lines or 'nothing'}")
        if args.check_sections:
            problems += sections(lines, funcs, rows)
        for p in problems:
            print(p)
        return 1 if problems else 0

    def mod(ln: int) -> str:
        return owner[ln] or UNMAPPED

    if args.state:
        st = shared_state(lines, funcs, owner)
        for m in sorted(st, key=lambda m: (m == UNMAPPED, m)):
            for fam in FAMILIES:
                if fam not in st[m]:
                    continue
                ws, rs = st[m][fam]
                ro = rs - ws
                if args.tsv:
                    tsv("state", m, fam, len(ws), len(ro), " ".join(sorted(ws)), " ".join(sorted(ro)))
                else:
                    print(f"{m} {fam}: writes {len(ws)}, reads {len(ro)} more")
                    if ws:
                        print(f"    writes: {' '.join(sorted(ws))}")
                    if ro:
                        print(f"    reads:  {' '.join(sorted(ro))}")
        return 0

    modules: dict[str, list[int]] = {}
    for ln in range(1, n + 1):
        modules.setdefault(mod(ln), []).append(ln)
    fcount: dict[str, int] = {}
    for f in funcs:
        fcount[mod(f.start)] = fcount.get(mod(f.start), 0) + 1
    total = count(lines, range(1, n + 1))
    nnested = sum(len(f.nested) for f in funcs)
    pkg = python_package(args.package)
    order = sorted(modules, key=lambda m: (m == UNMAPPED, -len(modules[m]), m))

    if args.tsv:
        tsv("total", total["lines"], total["code"], total["comment"], total["blank"],
            len(funcs), nnested, len(trans))
        for m in order:
            c = count(lines, modules[m])
            t = sum(1 for ln in modules[m] if ln in trans)
            tsv("module", m, c["lines"], c["code"], c["comment"], c["blank"], fcount.get(m, 0), t)
        for f in funcs:
            for g in [f] + f.nested:
                tsv("function", g.name, mod(g.start), g.start, g.end, g.lines, g.header)
        for m, c, t in pkg:
            tsv("python", m, c["lines"], c["code"], c["comment"], c["blank"], t, c["docstring"])
        return 0

    print(f"{os.path.relpath(args.engine)}: {total['lines']} lines: {total['code']} code, "
          f"{total['comment']} comment, {total['blank']} blank")
    print(f"  {len(funcs)} top-level functions, {nnested} defined inside them; "
          f"{len(trans)} transitional lines")
    print()
    print(f"  {'module':<14} {'lines':>6} {'code':>6} {'comment':>7} {'blank':>5} "
          f"{'funcs':>5} {'trans':>5}")
    for m in order:
        c = count(lines, modules[m])
        t = sum(1 for ln in modules[m] if ln in trans)
        print(f"  {m:<14} {c['lines']:>6} {c['code']:>6} {c['comment']:>7} {c['blank']:>5} "
              f"{fcount.get(m, 0):>5} {t:>5}")
    print()
    print("  every function:" if args.functions else "  the largest functions:")
    print(f"  {'lines':>6} {'header':>6} {'at':>6}  {'module':<10} name")
    shown = funcs if args.functions else sorted(funcs, key=lambda f: -f.lines)[:15]
    for f in shown:
        for g in [f] + (f.nested if args.functions else []):
            print(f"  {g.lines:>6} {g.header:>6} {g.start:>6}  {mod(g.start):<10} "
                  f"{'  ' if g is not f else ''}{g.name}")
    if pkg:
        print()
        print(f"{os.path.relpath(args.package)}/: {sum(c['lines'] for _, c, _ in pkg)} lines")
        print(f"  {'module':<14} {'lines':>6} {'code':>6} {'doc':>6} {'comment':>7} {'blank':>5} {'trans':>5}")
        for m, c, t in pkg:
            print(f"  {m:<14} {c['lines']:>6} {c['code']:>6} {c['docstring']:>6} {c['comment']:>7} "
                  f"{c['blank']:>5} {t:>5}")
    if got.problems:
        print(f"\nengine-size: the map has {len(got.problems)} problem(s); --check-map lists them",
              file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--engine", default=os.path.join(here, "agent-sandbox"))
    ap.add_argument("--map", default=os.path.join(here, "scripts", "engine-modules.tsv"))
    ap.add_argument("--package", default=os.path.join(here, "agent_sandbox"))
    ap.add_argument("--tsv", action="store_true", help="records for a baseline file")
    ap.add_argument("--functions", action="store_true", help="list every function")
    ap.add_argument("--state", action="store_true", help="the shared state per module")
    ap.add_argument("--check-map", action="store_true", help="report what the map gets wrong")
    ap.add_argument("--counts", action="store_true", help="with --check-map: the lines column too")
    ap.add_argument("--check-sections", action="store_true",
                    help="report what sits outside its module's section")
    args = ap.parse_args(argv)
    try:
        return run(args)
    except Refused as e:
        print(f"engine-size: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
