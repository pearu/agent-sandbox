#!/usr/bin/env python3
"""The engine functions the tests use by name: what tests/pins.tsv records
(docs/engine-refactor.md).

    scripts/pins-used.py [--engine FILE] [--tests DIR]

A use is a line of a test file (tests/**/*.bats, *.bash and *.sh) that is not a
comment nor a test's title and names an engine function as a word, in one of these ways:
- call:    the file sources the engine (source_engine, or `source`/`.` of $ENGINE, of
           the checkout's agent-sandbox or of a copy, ./engine*) and the line names the
           function;
- define:  the line defines a function of that name: the test replaces the engine's;
- text:    the line reads the function's text: `declare -f NAME`, `type NAME`;
- source:  the line reads the engine's source as text (grep, sed, awk or a read of
           $ENGINE or agent-sandbox) for the name;
- trace:   the line looks for the name in an xtrace (`+ NAME`, `^+* NAME`).
A name in a file that does not source the engine, in none of the other ways, is a
mention (a message the engine prints, a word in a string) and not a use.

For each function and file it prints a line:
    FUNCTION  FILE  TESTS  KINDS
TESTS: how many of the file's tests use it (a @test, or a function registered with
bats_test_function), through the file's own helpers, setup and setup_file too (setup:
every test); KINDS: the ways, comma-separated. tests/unit/pins-table.bats checks that
tests/pins.tsv has a row for each line.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine_parse import parse, read_lines  # noqa: E402

SOURCES = re.compile(
    r"\bsource_engine\b|(?:\bsource|(?:^|[;&|'\"(])\s*\.)\s+[\"']?(?:\$\{?ENGINE\}?|\$\{?REPO_ROOT\}?/agent-sandbox"
    r"|\$\{?(?:AS|ENG|E|[0-9])\}?|\./engine[\w.-]*)[\"']?(?:\s|;|$|\))")
TEST = re.compile(r"^@test\s+(['\"]).*?\1\s*\{\s*$")
FUNC = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\(\)\s*\{")
READS_SOURCE = re.compile(r"\b(grep|sed|awk|cat|diff|python3?)\b.*(\$\{?ENGINE\b|agent-sandbox\b|\$\{?E\}?\b)"
                          r"|(\$\{?ENGINE\b|agent-sandbox\b).*\|\s*(grep|sed|awk)\b")


def strip(line: str) -> str:
    """The line without a comment: a whole-line one, or one after ` # `."""
    s = line.lstrip()
    if s.startswith("#"):
        return ""
    return re.split(r"\s#\s", line, maxsplit=1)[0]


def blocks(lines: list[str]):
    """(kind, name, first, last) of each test and each top-level function, 0-based."""
    out = []
    i = 0
    while i < len(lines):
        m_t, m_f = TEST.match(lines[i]), FUNC.match(lines[i])
        if (m_t or m_f) and not lines[i].rstrip().endswith("}"):
            j = i + 1
            while j < len(lines) and lines[j].rstrip() != "}":
                j += 1
            out.append(("test" if m_t else "func", m_f.group(1) if m_f else None, i, j))
            i = j + 1
            continue
        i += 1
    return out


def scan(path: str, names: set[str], name_re: re.Pattern):
    lines = read_lines(path)
    code = [strip(ln) if not TEST.match(ln) else "" for ln in lines]
    sourced = any(SOURCES.search(c) for c in code)
    bl = blocks(lines)
    owner = [None] * len(lines)  # the block holding each line
    for k, (_, _, a, b) in enumerate(bl):
        for ln in range(a, b + 1):
            owner[ln] = k
    # name -> {kind}, and the blocks naming it
    kinds: dict[str, set[str]] = {}
    where: dict[str, set] = {}
    for ln, c in enumerate(code):
        if not c:
            continue
        for m in name_re.finditer(c):
            n = m.group(1)
            if n not in names:
                continue
            k = None
            if re.search(rf"(?:^|[;&|'\"({{]|\s){re.escape(n)}\(\)\s*[{{(]", c):
                k = "define"
            elif re.search(rf"\b(declare\s+-f|type)\s+(-\w+\s+)*{re.escape(n)}\b", c):
                k = "text"
            elif re.search(rf"\^?\\?\+\S*\s*{re.escape(n)}\b|\+ {re.escape(n)}\b", c):
                k = "trace"
            elif READS_SOURCE.search(c):
                k = "source"
            elif sourced:
                k = "call"
            if k is None:
                continue
            kinds.setdefault(n, set()).add(k)
            where.setdefault(n, set()).add(owner[ln])
    # which tests reach which block: a test, through the file's helpers and setup
    funcs = {bl[k][1]: k for k in range(len(bl)) if bl[k][0] == "func"}
    calls: dict[int, set[int]] = {}
    for k, (_, _, a, b) in enumerate(bl):
        body = " ".join(code[a + 1:b])
        calls[k] = {funcs[w] for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", body)
                    if w in funcs and funcs[w] != k}
    tests = [k for k in range(len(bl)) if bl[k][0] == "test"]
    # a test registered with bats_test_function: its function is the test's body
    for c in code:
        m = re.search(r"\bbats_test_function\b.*\s--\s+([A-Za-z_][A-Za-z0-9_]*)", c)
        if m and m.group(1) in funcs:
            tests.append(funcs[m.group(1)])
    every = {funcs[s] for s in ("setup", "setup_file") if s in funcs}

    def reach(k: int) -> set[int]:
        seen, todo = set(), [k]
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            todo += calls.get(x, ())
        return seen

    rch = {t: reach(t) for t in tests}
    pre = set().union(*(reach(s) for s in every)) if every else set()
    out = []
    for n in sorted(kinds):
        w = where[n]
        if None in w or (w & pre):  # at the file's top level, or in setup
            count = len(tests)
        else:
            count = sum(1 for t in tests if rch[t] & w)
        out.append((n, count, kinds[n], sourced))
    return out


def main(argv=None) -> int:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--engine", default=os.path.join(here, "agent-sandbox"))
    ap.add_argument("--tests", default=os.path.join(here, "tests"))
    args = ap.parse_args(argv)
    funcs = parse(read_lines(args.engine))
    names = {f.name for f in funcs}
    # Not a part of a longer word, nor of a path (`agent_sandbox/`, the package's
    # directory, is not the function), nor the name a message starts with (`NAME:`).
    name_re = re.compile(r"(?<![A-Za-z0-9_/-])(" + "|".join(
        sorted((re.escape(n) for n in names), key=len, reverse=True)) + r")(?![A-Za-z0-9_/:])")
    root = os.path.dirname(os.path.abspath(args.tests))
    for d, dirs, files in os.walk(args.tests):
        dirs.sort()
        for fn in sorted(files):
            if not fn.endswith((".bats", ".bash", ".sh")):
                continue
            path = os.path.join(d, fn)
            rel = os.path.relpath(path, root)
            for n, count, kinds, _ in scan(path, names, name_re):
                print(f"{n}\t{rel}\t{count}\t{','.join(sorted(kinds))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
