#!/usr/bin/env python3
"""A kcov cobertura report of the engine, without its heredoc bodies.

    scripts/cobertura-heredocs.py ENGINE IN [OUT]

kcov's basic bash parser (scripts/coverage.sh's) counts every line of a heredoc's body
as code: the usage text, the inline Python. Those lines never run, so a report that
kept them would count them as code no test reaches. This writes IN to OUT (default: IN
itself) with the engine's heredoc lines (scripts/engine_parse.py's heredoc_lines) left
out of the class whose file is ENGINE (by its name), and the lines' totals and rates of
that class, its package and the report recomputed. It prints one line:

    agent-sandbox: P% (COVERED/COUNTED lines; H heredoc lines left out)
"""

from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine_parse import heredoc_lines, read_lines  # noqa: E402


def totals(node) -> tuple[int, int]:
    lines = list(node.iter("line"))
    return sum(1 for ln in lines if int(ln.get("hits", "0")) > 0), len(lines)


def stamp(node) -> None:
    cov, val = totals(node)
    if node.get("lines-valid") is not None or node.tag in ("coverage", "package"):
        node.set("lines-covered", str(cov))
        node.set("lines-valid", str(val))
    node.set("line-rate", f"{cov / val:.3f}" if val else "1.0")


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    engine, src = argv[0], argv[1]
    dst = argv[2] if len(argv) == 3 else src
    drop = heredoc_lines(read_lines(engine))
    tree = ET.parse(src)
    root = tree.getroot()
    base = os.path.basename(engine)
    left = 0
    found = False
    for cls in root.iter("class"):
        if os.path.basename(cls.get("filename", "").rstrip("/")) != base:
            continue
        found = True
        for holder in cls.iter("lines"):
            for ln in list(holder):
                if int(ln.get("number", "0")) in drop:
                    holder.remove(ln)
                    left += 1
        stamp(cls)
    if not found:
        print(f"cobertura-heredocs: {src} has no report for {base}", file=sys.stderr)
        return 1
    for pkg in root.iter("package"):
        stamp(pkg)
    stamp(root)
    tree.write(dst, encoding="utf-8", xml_declaration=True)
    cov, val = totals(next(c for c in root.iter("class")
                           if os.path.basename(c.get("filename", "").rstrip("/")) == base))
    pct = 100 * cov / val if val else 100.0
    print(f"{base}: {pct:.2f}% ({cov}/{val} lines; {left} heredoc lines left out)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
