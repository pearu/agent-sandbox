"""compare.py [--dotfile-meaning] LOG OLD_ENGINE NEW_ENGINE [TAP...] -- the oracle's verdict on every run of
the verb the wrapper took (scripts/oracle/oracle.sh): OLD's run against NEW's, whole (status, stdout, stderr byte for
byte, and the tree of the test's harness after it, with each file's kind, mode, content,
link target, and whether a file there before was written in place or replaced).

The documented exceptions, applied to both runs alike:
  - the engine's own directory (OLD's tree, NEW's) is @ROOT@;
  - a backup's time stamp, YYYYMMDDTHHMMSSZ, is @STAMP@ (paths, output; tree.py does
    file contents);
  - a temporary name (mktemp's tmp.XXXXXXXXXX, .asb-init.XXXXXX, .agent-sandbox.XXXXXX)
    is @TMP@;
  - bash's own error for a missing keeper record (`ENGINE: line N: .../keeper/policy: No
    such file or directory`) is left out of OLD's stderr: the one difference the port
    has, ruled (T65's ruling 6);
  - bash's own diagnostic's line number in the engine (`ENGINE: line N: ...`) is @N@: the
    engine's lines move from OLD to NEW;
  - a git directory's index (stat times) is masked and its logs' times normalised
    (tree.py).
An invocation whose harness could not be restored to its state before OLD's run (the
restored tree differs from it) is `unrestored`: no verdict.

With --dotfile-meaning (T83, oracle.sh's ORACLE_MEANING=1), each .agent-sandbox in the
trees is compared by its meaning, not its bytes: the sequence of its headers' names, its
items (the parser's reading, with their inline comments) and its comments' text, in
order -- its mark lines (`# ---- written/added by asb --init MODEL ----`), its @owner
lines and its blank lines left out, so its layout is not compared. The file is read from
the copies the wrapper keeps (a.dotfiles/, b.dotfiles/; pre.dotfiles/ too, the state
both runs began from, for a reader of the log), with NEW's parser
(agent_sandbox.core.document). An invocation whose only difference is such a file's
layout is `layout`, not DIFF; a dropped comment, or an item added, removed or changed,
is a DIFF.

Prints one line per invocation (same / DIFF / unrestored, with the test, and `py` where
NEW's engine ran the package's verb), then the differences, then the totals; exit 1 on a
DIFF."""

import difflib
import os
import re
import sys

STAMP = re.compile(r"\d{8}T\d{6}Z")
# the one difference in output the port has, ruled (T65, 354): bash's own error for a
# keeper record that is not there, which the Python does not say
LEAK = re.compile(r"^.*/agent-sandbox: line \d+: .*/keeper/policy: No such file or directory\n", re.M)
BASHLINE = re.compile(r"(/agent-sandbox: line )\d+(: )")
TMP = re.compile(r"(tmp\.[A-Za-z0-9]{10}|\.asb-init\.[A-Za-z0-9]{6}|\.agent-sandbox\.[A-Za-z0-9]{6})")
MARK = re.compile(r"^# ---- (written|added) by asb --init (.*) ----$")


def meaning(text, Line, Kind):
    """TEXT's meaning (above): (kind, what) per header, item and comment line, in order."""
    out = []
    for raw in text.split("\n"):
        x = Line.read(raw)
        if x.kind is Kind.BLANK or (x.kind is Kind.ITEM and x.is_owner) or MARK.match(raw.removesuffix("\r")):
            continue
        if x.kind is Kind.HEADER:
            out.append(("header", x.name))
        elif x.kind is Kind.COMMENT:
            out.append(("comment", x.comment))
        else:
            out.append(("item", x.norm, x.comment))
    return out


def by_meaning(lines, kept, parser):
    """The tree's LINES with each .agent-sandbox's hash replaced by its meaning's, read from
    the copies under KEPT."""
    import hashlib
    out = []
    for line in lines:
        f = line.split("\t")
        if len(f) >= 5 and f[1] == "f" and f[0].rsplit("/", 1)[-1] == ".agent-sandbox":
            text = read(os.path.join(kept, f[0]))
            if text is not None:
                f[4] = "meaning:" + hashlib.sha256(repr(meaning(text, *parser)).encode("utf-8", "surrogateescape")).hexdigest()[:20]
                line = "\t".join(f)
        out.append(line)
    return out


def read(path):
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8", "surrogateescape")
    except FileNotFoundError:
        return None


def norm(text, roots):
    for r in roots:
        text = text.replace(r, "@ROOT@")
    text = STAMP.sub("@STAMP@", text)
    text = BASHLINE.sub(r"\1@N@\2", text)
    return TMP.sub("@TMP@", text)


def tree(text, roots, keep_ino=True):
    out = []
    for line in (text or "").splitlines():
        f = line.split("\t")
        if len(f) < 5:
            out.append(line)
            continue
        f[0] = norm(f[0], roots)
        f[4] = norm(f[4], roots)
        if not keep_ino:
            f[3] = ""
        out.append("\t".join(f))
    return sorted(out)


def tests_by_number(taps):
    names = {}
    for t in taps:
        for line in open(t, encoding="utf-8", errors="replace"):
            m = re.match(r"(?:not )?ok (\d+) (.*?)(?: # .*)?$", line.rstrip("\n"))
            if m:
                names[m.group(1)] = m.group(2)
    return names


def main(argv):
    by = "--dotfile-meaning" in argv
    argv = [x for x in argv if x != "--dotfile-meaning"]
    log, roots, taps = argv[1], [os.path.dirname(os.path.realpath(argv[2])), os.path.dirname(os.path.realpath(argv[3]))], argv[4:]
    parser = None
    if by:
        sys.path.insert(0, roots[1])
        from agent_sandbox.core.document import Kind, Line
        parser = (Line, Kind)
    names = tests_by_number(taps)
    counts = {"same": 0, "layout": 0, "DIFF": 0, "unrestored": 0, "python": 0}
    details = []
    for inv in sorted(os.listdir(log)):
        d = os.path.join(log, inv)
        if not os.path.exists(os.path.join(d, "b.tree")):
            continue
        where = (read(os.path.join(d, "where")) or "").strip()
        m = re.search(r"/test/(\d+)/[^/]+$", where)
        num = m.group(1) if m else "?"
        argv_words = (read(os.path.join(d, "argv")) or "").split("\0")[:-1]
        runs = [x.split("\t", 1) for x in (read(os.path.join(d, "b.py")) or "").splitlines()]
        py = any(len(x) == 2 and "__main__.py " in x[1] for x in runs)
        counts["python"] += py
        pre = tree(read(os.path.join(d, "pre.tree")), roots, keep_ino=False)
        restored = tree(read(os.path.join(d, "restored.tree")), roots, keep_ino=False)
        label = "%s [%s] %s: %s" % (inv, num, names.get(num, "?"), " ".join(argv_words))
        if pre != restored:
            counts["unrestored"] += 1
            print("unrestored  " + label)
            details.append((label, ["pre vs restored:"] + list(difflib.unified_diff(pre, restored, lineterm="", n=0))))
            continue
        diffs = []
        for what in ("rc", "out", "err"):
            a = read(os.path.join(d, "a." + what)) or ""
            if what == "err":
                a = LEAK.sub("", a)
            a = norm(a, roots)
            b = norm(read(os.path.join(d, "b." + what)) or "", roots)
            if a != b:
                diffs.append("%s differs:" % what)
                diffs += list(difflib.unified_diff(a.splitlines(), b.splitlines(), "old", "new", lineterm="", n=2))
        ta = tree(read(os.path.join(d, "a.tree")), roots)
        tb = tree(read(os.path.join(d, "b.tree")), roots)
        layout = False
        if ta != tb and parser is not None:
            ma = sorted(by_meaning(ta, os.path.join(d, "a.dotfiles"), parser))
            mb = sorted(by_meaning(tb, os.path.join(d, "b.dotfiles"), parser))
            layout, ta, tb = ma == mb, ma, mb
        if ta != tb:
            diffs.append("tree differs:")
            diffs += list(difflib.unified_diff(ta, tb, "old", "new", lineterm="", n=0))
        verdict = "DIFF" if diffs else "layout" if layout else "same"
        counts[verdict] += 1
        print("%-10s %s %s" % (verdict, "py  " if py else "    ", label))
        if diffs:
            details.append((label, diffs))
    for label, diffs in details:
        print("\n==== " + label)
        print("\n".join(diffs))
    print("\n%(same)d same, %(layout)d layout, %(DIFF)d DIFF, %(unrestored)d unrestored; NEW's engine ran the package's verb in %(python)d" % counts)
    return 1 if counts["DIFF"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
