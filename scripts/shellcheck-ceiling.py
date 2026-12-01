#!/usr/bin/env python3
# transitional: 5a
"""The engine's shellcheck ceiling (docs/engine-refactor.md, Stage 2; P1's ruling 334).

    scripts/shellcheck-ceiling.py [--engine FILE] [--table TSV]            # the check
    scripts/shellcheck-ceiling.py --codes                  # the capped codes, comma-separated
    scripts/shellcheck-ceiling.py [--engine FILE] [--table TSV] --record   # rewrite the record

Since Stage 2 the engine is in module order, not the order of its calls. Five of
shellcheck's checks read a file in order -- a variable changed in a subshell and read
after it (SC2030, SC2031), a name an array in one place and a string later (SC2128,
SC2178, SC2179) -- and the regroup gave them 73 findings, in 19 functions of 9 modules,
every one an artefact of the order: no function's text changed. They are capped, not
turned off. scripts/check.sh runs shellcheck on the engine without these codes, which
must find nothing, and then this, which runs it with only these codes and fails on each
finding the record (scripts/shellcheck-ceiling.tsv) lacks, printing it -- also when
another has gone, so a fixed one leaves no room for a new one. A finding is its code,
its function, its line's text and its message, so a line that moves keeps its finding.

The ceiling only comes down. Each stage that moves a module out of bash removes the
findings of its functions and of the names they shared; rewrite the record then
(--record), saying so in the commit, as for a new shellcheck version that changes the
counts. By Stage 5a it is about empty, and this script and its step go.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine_parse import parse, read_lines  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(HERE, "scripts", "shellcheck-ceiling.tsv")
CODES = ("SC2030", "SC2031", "SC2128", "SC2178", "SC2179")
HEAD = """\
# The engine's shellcheck ceiling (scripts/shellcheck-ceiling.py): every finding of the
# codes shellcheck reads in the file's order, which the regroup by module (Stage 2) made.
# Written by `scripts/shellcheck-ceiling.py --record`; a code may find no more than its
# rows here. Columns, tab-separated: CODE, FUNCTION, TEXT (the line, stripped), MESSAGE.
"""


def findings(engine: str) -> list[tuple[str, str, str, str]]:
    lines = read_lines(engine)
    funcs = parse(lines)
    cwd = os.path.dirname(os.path.abspath(engine))
    run = subprocess.run(
        ["shellcheck", "-x", "-f", "json1", "--include=" + ",".join(CODES),
         os.path.basename(engine)],
        capture_output=True, text=True, cwd=cwd)
    if run.returncode not in (0, 1):
        raise SystemExit(f"shellcheck-ceiling: shellcheck failed: {run.stderr.strip()}")
    out = []
    for c in json.loads(run.stdout)["comments"]:
        ln = c["line"]
        name = next((f.name for f in funcs if f.head <= ln <= f.end), "(top level)")
        out.append((f"SC{c['code']}", name, lines[ln - 1].strip(), c["message"]))
    return out


def read_record(path: str) -> list[tuple[str, ...]]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if line and not line.startswith("#"):
                rows.append(tuple(line.split("\t")))
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--engine", default=os.path.join(HERE, "agent-sandbox"))
    ap.add_argument("--table", default=RECORD, help="the record (default: %(default)s)")
    ap.add_argument("--record", action="store_true", help="rewrite the record from the engine")
    ap.add_argument("--codes", action="store_true", help="print the capped codes")
    args = ap.parse_args(argv)
    if args.codes:
        print(",".join(CODES))
        return 0
    now = findings(args.engine)
    if args.record:
        with open(args.table, "w", encoding="utf-8") as fh:
            fh.write(HEAD)
            for f in sorted(now):
                fh.write("\t".join(f) + "\n")
        print(f"shellcheck-ceiling: recorded {len(now)} findings in {args.table}")
        return 0
    rec = read_record(args.table)
    cn, cr = Counter(f[0] for f in now), Counter(r[0] for r in rec)
    new = Counter(now) - Counter(rec)
    failed = False
    for code in CODES:
        # a finding the record lacks fails, even when another one has gone: a count alone
        # lets a new finding take the place of one fixed, unseen
        nc = sum(k for f, k in new.items() if f[0] == code)
        if nc:
            failed = True
            print(f"{code}: {cn[code]} findings, ceiling {cr[code]}, {nc} not in the record:")
            for f, k in sorted(new.items()):
                if f[0] == code:
                    for _ in range(k):
                        print(f"  {f[1]}: {f[2]}\n    {f[3]}")
        else:
            print(f"{code}: {cn[code]} findings, ceiling {cr[code]}")
    if failed:
        print("shellcheck-ceiling: a finding the record lacks. Fix it; if it is an "
              "artefact of the order, say why in the commit and run --record.")
        return 1
    if sum(cn.values()) < sum(cr.values()):
        print(f"shellcheck-ceiling: {sum(cr.values()) - sum(cn.values())} fewer than "
              "recorded: lower the ceiling with --record")
    return 0


if __name__ == "__main__":
    sys.exit(main())
