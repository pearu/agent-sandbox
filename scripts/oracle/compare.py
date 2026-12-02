"""compare.py LOG OLD_ENGINE NEW_ENGINE [TAP...] -- the oracle's verdict on every run of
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
    log, roots, taps = argv[1], [os.path.dirname(os.path.realpath(argv[2])), os.path.dirname(os.path.realpath(argv[3]))], argv[4:]
    names = tests_by_number(taps)
    counts = {"same": 0, "DIFF": 0, "unrestored": 0, "python": 0}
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
        if ta != tb:
            diffs.append("tree differs:")
            diffs += list(difflib.unified_diff(ta, tb, "old", "new", lineterm="", n=0))
        verdict = "DIFF" if diffs else "same"
        counts[verdict] += 1
        print("%-10s %s %s" % (verdict, "py  " if py else "    ", label))
        if diffs:
            details.append((label, diffs))
    for label, diffs in details:
        print("\n==== " + label)
        print("\n".join(diffs))
    print("\n%(same)d same, %(DIFF)d DIFF, %(unrestored)d unrestored; NEW's engine ran the package's verb in %(python)d" % counts)
    return 1 if counts["DIFF"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
