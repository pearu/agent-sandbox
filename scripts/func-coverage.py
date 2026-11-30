#!/usr/bin/env python3
"""The engine's kcov coverage, function by function: the program's coverage gate
(docs/engine-refactor.md).

    scripts/func-coverage.py [--engine FILE] [--tsv] KCOV [ITEM...]
    scripts/func-coverage.py --compare [--engine FILE] [--engine-after FILE] BEFORE AFTER ITEM...

KCOV, BEFORE and AFTER are a kcov run's output for the engine: its cobertura.xml, or a
directory holding one (scripts/coverage.sh's output directory, whose merge is
engine/kcov-merged/cobertura.xml, or a kcov output directory). An ITEM is a function
(NAME, or PARENT/NAME for one defined inside another), a range of one (FUNC@A-B, lines
A to B counted from its `NAME() {` line as 1), or `module:M`, every line the map
(scripts/engine-modules.tsv) puts in module M. No ITEM: every top-level function.

For each ITEM it prints its lines (from its header comment to its closing line), the
lines kcov counts as code, and of those the lines a test ran (hits > 0).

--compare is the gate: "equal or better", line by line. It exits 1 when a line of a
named ITEM that BEFORE counts as run is not run in AFTER, naming each such line; a line
AFTER no longer counts at all is not run. The engine is the same for both unless
--engine-after names the one AFTER ran: then each function's lines are matched by text,
and a run line whose text is gone from the function fails too (it is not the same line).

WHICH LINES KCOV COUNTS. kcov reads the script itself to choose the lines it counts, and
reports a hit only on those. Its default bash parser loses its place at a command
substitution that is quoted and spans lines (`x="$(` ... `)"`) and counts no line until
it finds its place again, many lines later: on the engine at main fec9209 it counts
7,590 lines and none of lines 16,800 to 23,121 (43 of agent_sandbox()'s 3,234 lines, all
after 23,121), 12,296 to 13,281 or 13,392 to 14,114. Its basic parser (`kcov
--configure=bash-use-basic-parser=1`, scripts/coverage.sh's) counts 13,793 lines, with no
such gap, and gives the same verdict as the default one on every line both count. It
also counts a heredoc's body, which never runs: this tool leaves those lines out (742 of
them at fec9209), as coverage.sh's report does. A function whose code kcov counts no
line of is marked `blind` here, and --compare fails it: the gate can say nothing about
it.
"""

from __future__ import annotations

import argparse
import difflib
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine_parse import (  # noqa: E402
    base, find, heredoc_lines, kind, parse, read_lines, read_map, resolve,
)


def cobertura(path: str) -> str:
    """The cobertura.xml a KCOV argument names."""
    if os.path.isfile(path):
        return path
    for rel in ("engine/kcov-merged/cobertura.xml", "kcov-merged/cobertura.xml",
                "engine-cobertura.xml", "cobertura.xml"):
        p = os.path.join(path, rel)
        if os.path.isfile(p):
            return p
    found = []
    for root, dirs, files in os.walk(path):
        dirs.sort()
        if "cobertura.xml" in files:
            found.append(os.path.join(root, "cobertura.xml"))
    if len(found) == 1:
        return found[0]
    if not found:
        raise SystemExit(f"func-coverage: no cobertura.xml in {path}")
    raise SystemExit(f"func-coverage: {len(found)} cobertura.xml files in {path}; name one")


def hits(path: str, engine: str) -> dict[int, int]:
    """Line -> hits, for the engine's file in a kcov cobertura report, its heredoc bodies
    left out (kcov's basic parser counts them; they never run)."""
    root = ET.parse(cobertura(path)).getroot()
    classes = list(root.iter("class"))
    base = os.path.basename(engine)
    mine = [c for c in classes if os.path.basename(c.get("filename", "").rstrip("/")) == base]
    if len(mine) != 1:
        mine = classes if len(classes) == 1 else []
    if not mine:
        raise SystemExit(f"func-coverage: {path} has no one report for {base}")
    out = {}
    for line in mine[0].iter("line"):
        out[int(line.get("number"))] = int(line.get("hits", "0"))
    for ln in heredoc_lines(read_lines(engine)):
        out.pop(ln, None)
    return out


def targets(names, lines, funcs, map_path, engine):
    """[(item, [1-based lines], its line 1)] for the ITEMs named, line 1 being a
    function's definition line (its header comment's lines count back from 0), and a
    module's first line; every top-level function when none is named."""
    if not names:
        names = [f.name for f in funcs]
    got = None
    out = []
    for n in names:
        if n.startswith("module:"):
            want = n.split(":", 1)[1]
            if got is None:
                if not os.path.exists(map_path):
                    raise SystemExit(f"func-coverage: no map at {map_path}")
                got = resolve(lines, funcs, read_map(map_path))
            mine = [ln for ln in range(1, len(lines) + 1) if got.owner[ln] == want]
            if not mine:
                raise SystemExit(f"func-coverage: the map puts no line in module {want}")
            out.append((n, mine, mine[0]))
            continue
        s = find(funcs, n)
        if s is None:
            raise SystemExit(f"func-coverage: {n} names no function, nested function or "
                             f"range of one in {engine}")
        out.append((n, list(range(s[0], s[1] + 1)), base(funcs, n)))
    return out


def report(args) -> int:
    lines = read_lines(args.engine)
    funcs = parse(lines)
    h = hits(args.kcov[0], args.engine)
    rows = []
    for item, mine, _ in targets(args.items, lines, funcs, args.map, args.engine):
        counted = [ln for ln in mine if ln in h]
        run = [ln for ln in counted if h[ln] > 0]
        code = sum(1 for ln in mine if kind(lines[ln - 1]) == "code")
        rows.append((item, len(mine), code, len(counted), len(run)))
    if args.tsv:
        print("item\tlines\tcode\tkcov\trun")
        for r in rows:
            print("\t".join(map(str, r)))
        return 0
    print(f"{'lines':>6} {'code':>6} {'kcov':>6} {'run':>6} {'%':>5}  item")
    for item, n, code, counted, run in rows:
        pct = f"{100 * run / counted:.0f}" if counted else "-"
        mark = "  (blind: kcov counts none of its code)" if code and not counted else ""
        print(f"{n:>6} {code:>6} {counted:>6} {run:>6} {pct:>5}  {item}{mark}")
    return 0


def compare(args) -> int:
    before_eng = args.engine
    after_eng = args.engine_after or args.engine
    lb, la = read_lines(before_eng), read_lines(after_eng)
    fb, fa = parse(lb), parse(la)
    hb, ha = hits(args.kcov[0], before_eng), hits(args.kcov[1], after_eng)
    if not args.items:
        raise SystemExit("func-coverage: --compare needs the items it gates")
    lost = blind = 0
    for item, mine, first in targets(args.items, lb, fb, args.map, before_eng):
        if not any(ln in hb for ln in mine) and any(kind(lb[ln - 1]) == "code" for ln in mine):
            # nothing to compare is no pass: kcov's default parser, say (COVERAGE_KCOV_PARSER)
            print(f"{item}: blind before: kcov counts none of its code")
            blind += 1
            continue
        if after_eng == before_eng:
            pair = {ln: ln for ln in mine}
        else:
            # before's line -> after's, matched by text within the item
            if item.startswith("module:"):
                raise SystemExit("func-coverage: a module is compared on one engine only; "
                                 "name its functions")
            s = find(fa, item)
            if s is None:
                print(f"{item}: not in {after_eng}")
                lost += 1
                continue
            pair = {}
            sm = difflib.SequenceMatcher(a=[lb[ln - 1] for ln in mine],
                                         b=la[s[0] - 1:s[1]], autojunk=False)
            for blk in sm.get_matching_blocks():
                for k in range(blk.size):
                    pair[mine[blk.a + k]] = s[0] + blk.b + k
        for ln in mine:
            if hb.get(ln, 0) == 0:
                continue
            ln2 = pair.get(ln)
            text = lb[ln - 1].strip()
            if ln2 is None:
                print(f"{item}: line {ln - first + 1} (engine line {ln}) was run before; "
                      f"its text is not in it after: {text}")
                lost += 1
            elif ha.get(ln2, 0) == 0:
                where = f"engine line {ln}" if ln2 == ln else f"engine line {ln}, after {ln2}"
                print(f"{item}: line {ln - first + 1} ({where}) was run before, not after: {text}")
                lost += 1
    if lost or blind:
        sys.stdout.flush()
        if lost:
            print(f"func-coverage: {lost} line(s) run before are not run after", file=sys.stderr)
        if blind:
            print(f"func-coverage: {blind} item(s) kcov counted none of before", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--engine", default=os.path.join(here, "agent-sandbox"),
                    help="the engine the run measured (BEFORE's, with --compare)")
    ap.add_argument("--engine-after", help="with --compare: the engine AFTER measured")
    ap.add_argument("--map", default=os.path.join(here, "scripts", "engine-modules.tsv"))
    ap.add_argument("--compare", action="store_true", help="the gate: BEFORE AFTER ITEM...")
    ap.add_argument("--tsv", action="store_true")
    ap.add_argument("args", nargs="+", metavar="KCOV [ITEM...]")
    ns = ap.parse_args(argv)
    k = 2 if ns.compare else 1
    if len(ns.args) < k:
        ap.error("--compare needs BEFORE and AFTER" if ns.compare else "a kcov output is needed")
    ns.kcov, ns.items = ns.args[:k], ns.args[k:]
    try:
        return compare(ns) if ns.compare else report(ns)
    except ValueError as e:
        print(f"func-coverage: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
