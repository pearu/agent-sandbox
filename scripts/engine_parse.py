"""The bash engine's functions, as scripts/engine-size.py and scripts/func-coverage.py
read them (docs/engine-refactor.md).

A top-level function is `NAME() {` or `NAME() (` at column 0, from its header comment
(the comment lines right above it) to its closing `}` or `)` at column 0; a one-line
function (`NAME() { ...; }`) is one line. A function defined inside another (indented)
is PARENT/NAME, to its closing brace at its own indentation.

The map (scripts/engine-modules.tsv) gives each item a module. Its columns: the item, the
module, the item's lines (what it counts to its module), a note. An item is:
    NAME            a top-level function, with its header comment
    PARENT/NAME     a function defined inside PARENT, with its header comment
    FUNC:TEXT       a phase of FUNC: from the one line of FUNC that holds TEXT to the
                    line before FUNC's next phase, or FUNC's last line
    FUNC@A-B        lines A to B of FUNC, counted from its `NAME() {` line as 1
    (header)        the file's lines before its first function
    (after FUNC)    the top-level lines between FUNC and the next function
The most specific item wins a line: a nested function over a phase or range, and those
over their function. A blank line no item covers counts with the line above it. Items are anchored to names and text, not to the file's line
numbers, so moving whole functions (Stage 2) changes no row.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

TOP = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\(\)\s*([{(])(.*)$")
NESTED = re.compile(r"^(\s+)([A-Za-z_][A-Za-z0-9_]*)\(\)\s*([{(])(.*)$")
RANGE = re.compile(r"^(?P<func>[A-Za-z_][A-Za-z0-9_]*)@(?P<a>\d+)-(?P<b>\d+)$")
PHASE = re.compile(r"^(?P<func>[A-Za-z_][A-Za-z0-9_]*):(?P<text>.+)$")
AFTER = re.compile(r"^\(after (?P<func>[A-Za-z_][A-Za-z0-9_]*)\)$")
HEADER = "(header)"
UNMAPPED = "(unmapped)"


def read_lines(path: str) -> list[str]:
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # the file's last newline ends a line; it starts none
    return lines


def kind(line: str) -> str:
    """blank (no character but blanks), comment (`#` first) or code (any other line).
    A heredoc's lines are read by the same rule."""
    s = line.strip()
    if not s:
        return "blank"
    return "comment" if s.startswith("#") else "code"


def _one_liner(rest: str, opener: str) -> bool:
    """Does a definition line whose text after the opening brace is REST close it?"""
    if rest.lstrip().startswith("#"):
        return False
    body = rest.split(" #", 1)[0].rstrip()
    return body.endswith("}" if opener == "{" else ")")


def _header_start(lines: list[str], i: int, indent: str = "") -> int:
    """The first line (0-based) of the comment block right above line I (0-based)."""
    h = i
    while h > 0 and lines[h - 1].startswith(indent) and lines[h - 1].strip().startswith("#"):
        if h == 1 and lines[0].startswith("#!"):
            break  # the file's interpreter line is no function's header
        h -= 1
    return h


@dataclass
class Func:
    name: str  # NAME, or PARENT/NAME for a nested one
    start: int  # the definition line, 1-based
    end: int  # the closing line, 1-based
    head: int  # the first header comment line, 1-based (== start when none)
    nested: list[Func] = field(default_factory=list)

    @property
    def lines(self) -> int:
        """With its header comment."""
        return self.end - self.head + 1

    @property
    def header(self) -> int:
        return self.start - self.head


def parse(lines: list[str]) -> list[Func]:
    """The top-level functions, each with the functions defined inside it."""
    funcs: list[Func] = []
    n = len(lines)
    i = 0
    while i < n:
        m = TOP.match(lines[i])
        if not m:
            i += 1
            continue
        name, opener, rest = m.groups()
        closer = "}" if opener == "{" else ")"
        j = i
        if not _one_liner(rest, opener):
            j = i + 1
            while j < n and lines[j].rstrip() != closer:
                j += 1
            if j == n:
                raise ValueError(f"{name} (line {i + 1}) has no closing {closer} at column 0")
        f = Func(name, i + 1, j + 1, _header_start(lines, i) + 1)
        f.nested = _parse_nested(lines, i + 1, j, name)
        funcs.append(f)
        i = j + 1
    return funcs


def _parse_nested(lines: list[str], a: int, b: int, parent: str) -> list[Func]:
    """Functions defined on lines A..B-1 (0-based) of PARENT, at any depth."""
    out: list[Func] = []
    k = a
    while k < b:
        m = NESTED.match(lines[k])
        if not m:
            k += 1
            continue
        indent, name, opener, rest = m.groups()
        closer = "}" if opener == "{" else ")"
        e = k
        if not _one_liner(rest, opener):
            e = k + 1
            while e < b and lines[e].rstrip() != indent + closer:
                e += 1
            if e == b:  # no closing line at its indentation: its parent's lines
                k += 1
                continue
        out.append(Func(f"{parent}/{name}", k + 1, e + 1, _header_start(lines, k, indent) + 1))
        k = e + 1
    return out


def base(funcs: list[Func], item: str) -> int | None:
    """The definition line of the function a function item (NAME, PARENT/NAME, FUNC@A-B)
    names: its line 1."""
    m = RANGE.match(item)
    name = m["func"] if m else item
    for f in funcs:
        for g in [f] + f.nested:
            if g.name == name:
                return g.start
    return None


def find(funcs: list[Func], item: str) -> tuple[int, int] | None:
    """The 1-based line span (first, last) of a function item: NAME (with its header
    comment), PARENT/NAME or FUNC@A-B; None when it names nothing."""
    m = RANGE.match(item)
    if m:
        a, b = int(m["a"]), int(m["b"])
        f = next((f for f in funcs if f.name == m["func"]), None)
        if f is None or not 1 <= a <= b <= f.end - f.start + 1:
            return None
        return f.start + a - 1, f.start + b - 1
    for f in funcs:
        if f.name == item:
            return f.head, f.end
        for g in f.nested:
            if g.name == item:
                return g.head, g.end
    return None


@dataclass
class Row:
    item: str
    module: str
    lines: str
    note: str
    lineno: int  # in the map file


def read_map(path: str) -> list[Row]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for k, raw in enumerate(fh, 1):
            line = raw.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            cols = line.split("\t") + [""] * 3
            rows.append(Row(cols[0], cols[1], cols[2], cols[3], k))
    return rows


@dataclass
class Assigned:
    owner: list  # owner[ln]: the module of 1-based line ln, or None
    item: list  # item[ln]: the map item that gave it
    problems: list[str]


def resolve(lines: list[str], funcs: list[Func], rows: list[Row]) -> Assigned:
    """Each line's module by the map ROWS, and what the map gets wrong."""
    n = len(lines)
    owner: list = [None] * (n + 1)
    item_of: list = [None] * (n + 1)
    level = [0] * (n + 1)
    problems: list[str] = []
    by_name = {f.name: f for f in funcs}
    nested = {g.name: g for f in funcs for g in f.nested}
    seen: dict[str, int] = {}

    def claim(a: int, b: int, lv: int, row: Row):
        for ln in range(a, b + 1):
            if level[ln] == lv:
                problems.append(f"map line {row.lineno}: {row.item} overlaps {item_of[ln]} "
                                f"at engine line {ln}")
                return
        for ln in range(a, b + 1):
            if level[ln] < lv:
                owner[ln], item_of[ln], level[ln] = row.module, row.item, lv

    # the phases of each function, in line order, each to the next
    starts: dict[str, list[tuple[int, Row]]] = {}
    for row in rows:
        if row.item in seen:
            problems.append(f"map line {row.lineno}: {row.item} is listed twice "
                            f"(map line {seen[row.item]})")
            continue
        seen[row.item] = row.lineno
        if not row.module:
            problems.append(f"map line {row.lineno}: {row.item} has no module")
            continue
        m_range, m_after, m_phase = RANGE.match(row.item), AFTER.match(row.item), None
        if not (m_range or m_after or row.item == HEADER or row.item in by_name
                or row.item in nested):
            m_phase = PHASE.match(row.item)
        if row.item == HEADER:
            first = funcs[0].head if funcs else n + 1
            if first > 1:
                claim(1, first - 1, 1, row)
        elif m_after:
            k = next((k for k, f in enumerate(funcs) if f.name == m_after["func"]), None)
            if k is None:
                problems.append(f"map line {row.lineno}: {row.item}: no function {m_after['func']}")
                continue
            nxt = funcs[k + 1].head if k + 1 < len(funcs) else n + 1
            if nxt > funcs[k].end + 1:
                claim(funcs[k].end + 1, nxt - 1, 1, row)
        elif m_range:
            s = find(funcs, row.item)
            if s is None:
                problems.append(f"map line {row.lineno}: {row.item} is not inside a function")
                continue
            claim(s[0], s[1], 2, row)
        elif row.item in by_name:
            f = by_name[row.item]
            claim(f.head, f.end, 1, row)
        elif row.item in nested:
            g = nested[row.item]
            claim(g.head, g.end, 3, row)
        elif m_phase and m_phase["func"] in by_name:
            f = by_name[m_phase["func"]]
            hits = [ln for ln in range(f.start, f.end + 1) if m_phase["text"] in lines[ln - 1]]
            if len(hits) != 1:
                problems.append(f"map line {row.lineno}: {row.item}: "
                                f"{len(hits) or 'no'} line(s) of {f.name} hold that text")
                continue
            starts.setdefault(f.name, []).append((hits[0], row))
        else:
            problems.append(f"map line {row.lineno}: {row.item} names no function of the engine")
    for name, ph in starts.items():
        ph.sort(key=lambda t: t[0])
        f = by_name[name]
        for k, (a, row) in enumerate(ph):
            b = ph[k + 1][0] - 1 if k + 1 < len(ph) else f.end
            claim(a, b, 2, row)
    for f in funcs:
        if f.name not in seen:
            problems.append(f"function {f.name} (line {f.start}) is not in the map")
    for ln in range(2, n + 1):  # a blank line between rows: the line above's
        if owner[ln] is None and owner[ln - 1] is not None and not lines[ln - 1].strip():
            owner[ln], item_of[ln] = owner[ln - 1], item_of[ln - 1]
    gap = [ln for ln in range(1, n + 1) if owner[ln] is None]
    if gap:
        spans, a = [], gap[0]
        for p, q in zip(gap, gap[1:] + [None]):
            if q != p + 1:
                spans.append(f"{a}-{p}" if a != p else f"{a}")
                a = q
        problems.append(f"lines no row covers: {', '.join(spans)}")
    return Assigned(owner, item_of, problems)


HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def heredoc_lines(lines: list[str]) -> set[int]:
    """The 1-based lines of every heredoc's body: the text after a `<<WORD` (or `<<-WORD`,
    `<<'WORD'`, `<<"WORD"`) on a line that is not a comment, up to, not including, the
    line that is WORD alone (for `<<-`, after leading tabs). Several on one line follow
    each other. A `<<WORD` with no such line after it is no heredoc (a word in a string)."""
    out: set[int] = set()
    i, n = 0, len(lines)
    while i < n:
        text = lines[i]
        if text.lstrip().startswith("#"):
            i += 1
            continue
        k = i + 1
        for m in HEREDOC.finditer(text):
            dash, word = m.group(1), m.group(3)
            j = k
            while j < n and (lines[j].lstrip("\t") if dash else lines[j]) != word:
                j += 1
            if j == n:
                continue
            out.update(range(k + 1, j + 1))
            k = j + 1
        i = k if k > i + 1 else i + 1
    return out


# The module sections (Stage 2): each module's items sit after its banner, a top-level
# `# ===== MODULE NAME =====...` line, with its comment lines and the blank line after.
BANNER = re.compile(r"^# ===== MODULE (?P<module>[a-z]+) =+$")


@dataclass
class Banner:
    module: str
    start: int  # the banner's line, 1-based
    end: int  # its last line: the blank line after its comment lines, when there is one


def banners(lines: list[str], funcs: list[Func]) -> list[Banner]:
    """The section banners: BANNER lines outside every function, in the file's order."""
    inside = {ln for f in funcs for ln in range(f.head, f.end + 1)}
    out = []
    n = len(lines)
    for ln in range(1, n + 1):
        m = BANNER.match(lines[ln - 1])
        if not m or ln in inside:
            continue
        e = ln
        while e < n and lines[e].startswith("#") and not BANNER.match(lines[e]):
            e += 1
        if e < n and not lines[e].strip():
            e += 1
        out.append(Banner(m["module"], ln, e))
    return out


def sections(lines: list[str], funcs: list[Func], rows: list[Row]) -> list[str]:
    """What sits outside its module's section. Each module of the map has one banner, and
    its section runs from there to the next banner. A top-level function sits in its own
    row's module's section, whatever its phases' and nested functions' modules (they stay
    inside it); so do the lines of a top-level glue block, (header) and (after FUNC),
    banners left out. (header) starts the file, before its first banner; the dispatch --
    the top-level lines after the last function, which run the engine -- ends it, after
    the last section."""
    problems: list[str] = []
    mod = {r.item: r.module for r in rows}
    bans = banners(lines, funcs)
    seen: dict[str, int] = {}
    for b in bans:
        if b.module in seen:
            problems.append(f"engine line {b.start}: a second banner of {b.module} "
                            f"(the first: line {seen[b.module]})")
        seen.setdefault(b.module, b.start)
    for m in sorted({r.module for r in rows if r.module} - set(seen)):
        problems.append(f"module {m} has no section banner")
    for m in sorted(set(seen) - {r.module for r in rows}):
        problems.append(f"engine line {seen[m]}: a banner of {m}, a module no row names")
    banner_lines = {ln for b in bans for ln in range(b.start, b.end + 1)}
    section: list = [None] * (len(lines) + 1)
    cur = None
    starts = {b.start: b.module for b in bans}
    for ln in range(1, len(lines) + 1):
        cur = starts.get(ln, cur)
        section[ln] = cur

    def check(item: str, a: int, b: int, ok_none: bool = False):
        want = mod.get(item)
        if want is None:
            return  # --check-map names it
        for ln in range(a, b + 1):
            if ln in banner_lines or not lines[ln - 1].strip():
                continue
            have = section[ln]
            if have is None and ok_none:
                continue
            if have != want:
                where = f"the {have} section" if have else "no section"
                problems.append(f"engine line {ln}: {item} ({want}) sits in {where}")
                return

    first = funcs[0].head if funcs else len(lines) + 1
    check(HEADER, 1, first - 1, ok_none=True)
    for k, f in enumerate(funcs):
        check(f.name, f.head, f.end)
        nxt = funcs[k + 1].head if k + 1 < len(funcs) else None
        if nxt is not None and nxt > f.end + 1:
            check(f"(after {f.name})", f.end + 1, nxt - 1)
    if funcs and bans and bans[-1].start > funcs[-1].end:
        problems.append(f"engine line {bans[-1].start}: a banner after the last function: "
                        "the dispatch must end the file")
    return problems
