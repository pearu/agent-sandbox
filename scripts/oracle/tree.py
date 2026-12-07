"""tree.py H [PRE] [--keep DIR] -- every entry under H, one per line, tab-separated: the
path, its kind and mode, and what it holds (a link's target, a file's SHA-256), never
following a link and never opening anything but a regular file. With PRE (an earlier
listing of H, or "-" for none), a file that was there before says whether it is the same
inode (`kept`) or another one (`new`): a write in place and a rename over a file differ
there. With --keep DIR, each regular file named .agent-sandbox is also copied to DIR at
its path under H, for compare.py's comparison by meaning (T83).

Left out: home/.local/state (the keepers'). A git directory's volatile files (`index`,
which holds stat times; `logs/`, whose lines hold the time) are listed with their
content masked or normalised."""

import hashlib
import os
import re
import stat
import sys

SKIP = {"home/.local/state"}
STAMP = re.compile(rb" \d{9,11} [+-]\d{4}\t")
# the backup's time stamp, in any file (a moved tree's .git names its backup): the
# oracle's documented exception, as in the paths (compare.py)
BACKUP = re.compile(rb"\d{8}T\d{6}Z")


def volatile(rel, root):
    parts = rel.split("/")
    for i in range(len(parts) - 1, 0, -1):
        gd = os.path.join(root, *parts[:i])
        if os.path.isfile(os.path.join(gd, "HEAD")) and os.path.isdir(os.path.join(gd, "objects")) \
                and not os.path.islink(os.path.join(gd, "HEAD")):
            rest = parts[i:]
            if rest == ["index"]:
                return "index"
            if rest[0] == "logs":
                return "logs"
            return None
    return None


def digest(path, how):
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as e:
        return "unreadable:%s" % e.errno
    if how == "index":
        return "masked"
    if how == "logs":
        data = STAMP.sub(b" @TIME@\t", data)
    data = BACKUP.sub(b"@STAMP@", data)
    return hashlib.sha256(data).hexdigest()[:20]


def main(argv):
    keep = ""
    if "--keep" in argv:
        i = argv.index("--keep")
        keep, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    root = argv[1]
    pre = {}
    if len(argv) > 2 and argv[2] != "-":
        with open(argv[2], encoding="utf-8", errors="surrogateescape") as fh:
            for line in fh:
                f = line.rstrip("\n").split("\t")
                pre[f[0]] = f[3]
    out = []

    def walk(d, rel):
        try:
            names = sorted(os.listdir(d))
        except OSError as e:
            out.append((rel or ".", "unlistable", str(e.errno), "", ""))
            return
        for n in names:
            r = n if not rel else rel + "/" + n
            if r in SKIP:
                continue
            p = os.path.join(d, n)
            st = os.lstat(p)
            mode = "%o" % stat.S_IMODE(st.st_mode)
            ino = "%d:%d" % (st.st_dev, st.st_ino)
            if stat.S_ISLNK(st.st_mode):
                out.append((r, "l", mode, ino, os.readlink(p)))
            elif stat.S_ISDIR(st.st_mode):
                out.append((r, "d", mode, ino, ""))
                walk(p, r)
            elif stat.S_ISREG(st.st_mode):
                out.append((r, "f", mode, ino, digest(p, volatile(r, root))))
                if keep and n == ".agent-sandbox":
                    os.makedirs(os.path.join(keep, rel), exist_ok=True)
                    with open(p, "rb") as src, open(os.path.join(keep, r), "wb") as dst:
                        dst.write(src.read())
            elif stat.S_ISFIFO(st.st_mode):
                out.append((r, "p", mode, ino, ""))
            else:
                out.append((r, "o", mode, ino, ""))

    walk(root, "")
    w = sys.stdout.buffer
    for r, k, mode, ino, what in out:
        r = r.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")
        if pre:
            same = "" if r not in pre else ("kept" if pre[r] == ino else "new")
            ino_out = same
        else:
            ino_out = ino
        w.write(("%s\t%s\t%s\t%s\t%s\n" % (r, k, mode, ino_out, what)).encode("utf-8", "surrogateescape"))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
