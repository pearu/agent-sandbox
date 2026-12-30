"""The `copy` mode's three-way sync, for one channel path.

`copy` seeds a sandbox from a source once and, at every later launch, brings
across what the source changed WITHOUT overwriting what the sandbox did. That is
a three-way comparison and nothing less: source now, the sandbox's copy now, and
a BASE recording what the source held at the last sync. Two of those three are
not enough -- with only source and copy you cannot tell "the sandbox edited this"
from "the source did", and you would either clobber the sandbox's work or freeze
the channel at its seed.

NOTHING IS EVER MERGED TEXTUALLY. These are instruction files, settings and
skills; a three-way text merge on a natural-language instruction file invents
text nobody wrote, and the agent would then follow it. When both sides changed
the sandbox keeps its own and the launch says so, which is the whole of the
conflict policy. Nothing is ever written back to the source either: `copy` is
one-way by definition, and the study's C2 asserts it byte for byte.

The base is a manifest of hashes, not a copy of the files. Restoring never reads
it -- a restore comes from the source -- so its content is dead weight, and the
one thing it must record is what the source looked like, which a hash says.

    sync    --kind file|dir --source S --copy C --base M
    shadows --source S --upper U --seen M

The engine calls the functions `sync` and `shadows` (agent_sandbox/launch/reads.py),
which answer with values, and makes its warnings of them: a file's name may have any
character in it. Run by hand, as above, it prints a line for each: `conflict <path>`
for a file it refused to overwrite, relative for a directory channel and the source's
own name for a file one. The way back to the source is the engine's `--reset`, which
discards the copy and its manifest; the next launch's `sync` seeds it again.

`shadows` answers the same question for `copy-on-write`, where the kernel hides
and nothing here copies anything. An overlay's upper layer IS the list of files
the sandbox has written, so the scan is: for each of them, has the source changed
since we first noticed the shadow? That is the one thing the mode hides, and it hides
it loudly -- the source moved on and the sandbox will never see it.
"""

import hashlib
import json
import os
import stat
import sys

# The states a file can be in, as (source, copy, base) presence and
# equality, and what `copy` does with each. Written out because the matrix is
# the whole design and a reader should not have to re-derive it from branches:
#
#   source == base          the source has not moved: keep the copy, whatever it
#                           is. This is the common case and the reason an edit
#                           inside is never lost.
#   source != base, copy == base
#                           only the source moved: take it. The refresh.
#   source != base, copy != base
#                           both moved: KEEP THE COPY and report a conflict. The
#                           base is deliberately NOT advanced, so the warning
#                           persists at every launch while the two differ, until a
#                           reset resolves it.
#                           Warning once would be quieter and would let the one
#                           launch that said so scroll past unseen.
#   copy == source, where both moved or nothing is in base
#                           nothing is kept over anything, so nothing is said. And
#                           nothing is done: the base is left as it is, as the copy
#                           took nothing, and the file stays the sandbox's own.
#   source gone, copy == base
#                           the source deleted a file the sandbox never touched:
#                           delete it here too.
#   source gone, copy != base
#                           the source deleted a file the sandbox had changed:
#                           the sandbox keeps its own, and the base entry goes
#                           because there is no longer a source to track.
#   copy gone, base present
#                           THE SANDBOX DELETED IT. Stay deleted: the base entry
#                           is kept precisely so the next launch can tell this
#                           apart from "never seeded" and not resurrect it.
#   nothing in base, source present, copy absent
#                           new upstream, or the first seed: take it.
#   nothing in base, source present, copy present
#                           both created the same path independently: keep the
#                           sandbox's, report a conflict.
#   source absent, base absent
#                           the sandbox's own file. Leave it alone.


# What sha() says of a path that is there but is neither a regular file nor a directory:
# a FIFO, a socket, a device. Never opened -- a FIFO the sandbox made at a tracked name
# blocked the open, and with it the launch, for ever (measured) -- and never equal to a
# hash. A directory is None, no file at all, as it always was: a file the source turned
# into a directory is the source deleting the file (and seeding what is under it), and
# a directory the sandbox made at a tracked file's name is the sandbox deleting it.
SPECIAL = "special"


def opened(source, rel):
    """The file REL of SOURCE, open to be read; None where there is none. A link is none, at
    REL or above it: SOURCE is an opening, and each part below it is opened from the one
    before."""
    if source is None:
        return None
    try:
        if rel == "":  # the opening itself, from its beginning
            return os.open("/proc/self/fd/%d" % source, os.O_RDONLY | os.O_NONBLOCK)
        *parts, name = rel.split(os.sep)
        fd = _open_parent(source, parts, create=False)
        try:
            return os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
        finally:
            os.close(fd)
    except (OSError, InWay):
        return None


def sha(source, rel):
    fd = opened(source, rel)
    if fd is None:
        return None
    try:
        m = os.fstat(fd).st_mode
        if stat.S_ISDIR(m):
            return None
        if not stat.S_ISREG(m):
            return SPECIAL
        h = hashlib.sha256()
        while chunk := os.read(fd, 65536):
            h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None
    finally:
        os.close(fd)


def load_base(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_base(path, base):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = "%s.tmp.%d" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(base, fh, sort_keys=True)
    os.replace(tmp, path)


def files_of(source):
    """Relative paths of what is no directory under SOURCE, an opening (or [""] for a file).
    What each of them is, sha() says, and a link is no file."""
    if source is None:
        return []
    if not stat.S_ISDIR(os.fstat(source).st_mode):
        return [""]
    out = []
    for at, _dirs, names, _fd in os.fwalk(".", dir_fd=source):
        out += [os.path.normpath(os.path.join(at, name)) for name in names]
    return out


def walk(root):
    """Relative paths of the regular files under root (or [""] for a file)."""
    if os.path.isfile(root):
        return [""]
    out = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            full = os.path.join(dirpath, name)
            if os.path.isfile(full):
                out.append(os.path.relpath(full, root))
    return out


class InWay(Exception):
    """Something at PATH in the copy store where the sync was to write or remove: KIND
    `link`, a symlink; `special`, neither a regular file nor a directory; `file`, a
    regular file where the source has a directory; `dir`, a directory where the source
    has a file."""

    def __init__(self, path, kind="link"):
        super().__init__(path)
        self.path = path
        self.kind = kind


def _mode(name, dir_fd):
    """NAME's own mode at DIR_FD (a link's, not its target's), or None if absent."""
    try:
        return os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode
    except FileNotFoundError:
        return None


def _check(name, dir_fd, path, want):
    """InWay unless NAME at DIR_FD is absent or of the type WANT tests for."""
    m = _mode(name, dir_fd)
    if m is None:
        return
    if stat.S_ISLNK(m):
        raise InWay(path)
    if want(m):
        return
    if want is stat.S_ISDIR and stat.S_ISREG(m):
        raise InWay(path, "file")
    if want is stat.S_ISREG and stat.S_ISDIR(m):
        raise InWay(path, "dir")
    raise InWay(path, "special")


def _split(copy, rel):
    """(anchor, parent components, name) of REL in the store COPY: the anchor is the
    engine's own directory, every component below it the sandbox's to change."""
    if rel == "":
        return os.path.dirname(copy) or ".", [], os.path.basename(copy)
    parts = rel.split(os.sep)
    return copy, parts[:-1], parts[-1]


def _open_chain(anchor, parts, create):
    """Descriptors of ANCHOR and of ANCHOR/PARTS[:1], [:2], ..., each component opened
    without following a link (made first when CREATE); InWay names the first one that
    is a link, or no directory.

    THE COPY STORE IS THE SANDBOX'S: it can leave a symlink at any name in it, and a
    host-side write that follows one lands outside the store (a dangling one at an
    upstream file's name made the old copy2 create the file wherever it pointed). So
    nothing here -- a read, a write, a removal, a prune -- follows a link, at the name
    or above it."""
    opening = isinstance(anchor, int)  # of a source's; a store is named by its path
    fds = [os.dup(anchor) if opening else os.open(anchor, os.O_RDONLY | os.O_DIRECTORY)]
    path = "" if opening else anchor
    try:
        for part in parts:
            path = os.path.join(path, part)
            if create:
                try:
                    os.mkdir(part, 0o777, dir_fd=fds[-1])
                except FileExistsError:
                    pass
            _check(part, fds[-1], path, stat.S_ISDIR)
            fds.append(os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fds[-1]))
    except BaseException:
        for fd in fds:
            os.close(fd)
        raise
    return fds


def _open_parent(anchor, parts, create):
    """The descriptor of ANCHOR/PARTS..., opened as _open_chain opens it."""
    fds = _open_chain(anchor, parts, create)
    for fd in fds[:-1]:
        os.close(fd)
    return fds[-1]


def copy_state(copy, rel):
    """(STATE, SIZE) of REL in the store COPY, read through no link: STATE is the hash
    of a regular file there; None when there is none (nothing, a directory, or a file
    above it where a directory would be); an InWay, never raised, for a link at it or
    above it, or for what is neither a file nor a directory -- never read, so a link to
    a huge file is not read either, and a FIFO cannot hang the launch."""
    anchor, parts, name = _split(copy, rel)
    path = os.path.join(anchor, *parts, name)
    try:
        fd = _open_parent(anchor, parts, create=False)
    except InWay as e:
        return (e if e.kind == "link" else None), 0
    except OSError:
        return None, 0
    try:
        m = _mode(name, fd)
        if m is None or stat.S_ISDIR(m):
            return None, 0
        if stat.S_ISLNK(m):
            return InWay(path), 0
        if not stat.S_ISREG(m):
            return InWay(path, "special"), 0
        try:
            f = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
        except OSError:
            return None, 0
        h = hashlib.sha256()
        with os.fdopen(f, "rb") as fh:
            st = os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode):  # changed since the check
                return InWay(path, "special"), 0
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest(), st.st_size
    finally:
        os.close(fd)


def copy_file(source, copy, rel):
    """The content, mode and times of REL in SOURCE to REL in the store COPY, in place: the
    file there keeps its inode (a running bind of a file channel sees the change), and
    is opened with O_NOFOLLOW, so a link at its name is refused, never followed; and
    with O_NONBLOCK, so a FIFO there cannot hang it -- anything but a regular file is
    refused before the open, and checked again after it.

    The hash of what was copied, which is what the base records: the source may have
    changed since it was compared. None where it has gone, and nothing is touched."""
    src = opened(source, rel)
    if src is None:
        return None
    anchor, parts, name = _split(copy, rel)
    path = os.path.join(anchor, *parts, name)
    with os.fdopen(src, "rb") as fh:
        st = os.fstat(fh.fileno())
        if not stat.S_ISREG(st.st_mode):
            return None
        fd = _open_parent(anchor, parts, create=True)
        try:
            _check(name, fd, path, stat.S_ISREG)
            flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
            try:
                out = os.open(name, flags, 0o600, dir_fd=fd)
            except OSError:
                _check(name, fd, path, stat.S_ISREG)  # changed between the check and the open
                raise
            h = hashlib.sha256()
            try:
                if not stat.S_ISREG(os.fstat(out).st_mode):
                    raise InWay(path, "special")
                os.ftruncate(out, 0)
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
                    view = memoryview(chunk)
                    while view:  # os.write may write less than it was given
                        view = view[os.write(out, view):]
                os.fchmod(out, stat.S_IMODE(st.st_mode))
                # The source's mtime, as copy2 kept it: a seeded file looks to the agent
                # exactly as it does natively, and a tool that caches on mtime behaves the
                # same inside.
                os.utime(out, ns=(st.st_atime_ns, st.st_mtime_ns))
            finally:
                os.close(out)
        finally:
            os.close(fd)
    return h.hexdigest()


def remove(copy, rel):
    """Unlink REL in the store COPY -- never through a link at it or above it
    (InWay) -- and prune the directories it left empty, STRICTLY BELOW the store.

    The bound never used to be enforced -- the comment claimed it and the loop
    climbed until rmdir refused, which meant the channel's own copy directory
    went as soon as it was empty. The engine binds that directory, and for a
    file-shaped channel it then could not even recreate the slot inside it: the
    launch died on a redirection into a directory that had just been pruned away.

    The prune goes up the descriptors the removal came down by, each directory removed
    by name from its parent's (rmdir at a descriptor): a parent swapped for a link in
    between cannot have a directory outside the store removed.
    """
    anchor, parts, name = _split(copy, rel)
    try:
        fds = _open_chain(anchor, parts, create=False)
    except FileNotFoundError:
        return
    try:
        m = _mode(name, fds[-1])
        if m is not None and stat.S_ISLNK(m):
            raise InWay(os.path.join(anchor, *parts, name))
        try:
            os.unlink(name, dir_fd=fds[-1])
        except OSError:
            pass
        # parts[k] is a directory in fds[k]; for a file channel there are none, and the
        # store itself (the anchor of a directory channel) is never among them.
        for k in range(len(parts) - 1, -1, -1):
            try:
                os.rmdir(parts[k], dir_fd=fds[k])
            except OSError:
                break
    finally:
        for fd in fds:
            os.close(fd)


def sync(kind, source, copy, base_path):
    """The conflicts (relative paths), and what was in the way: (kind, store path)."""
    base = load_base(base_path)
    conflicts, links = [], []
    if kind == "dir":
        os.makedirs(copy, exist_ok=True)

    rels = sorted(set(files_of(source)) | set(walk(copy)) | set(base))
    src = {rel: sha(source, rel) for rel in rels}
    # TWO PASSES: what the source deleted first, then what it has. A directory the source
    # turned into a file (or the reverse) is then the old entries removed -- the emptied
    # directory pruned -- before the new one is seeded, in one sync and silently; in one
    # sorted pass the seed came first and found the old directory in its way.
    for deletions in (True, False):
        for rel in rels:
            s = src[rel]
            if (s is None) != deletions:
                continue
            if s == SPECIAL:
                continue  # yours, and no file to copy
            c, csize = copy_state(copy, rel)
            b = base.get(rel)
            inway = isinstance(c, InWay)

            if s is None and b is None:
                continue  # the sandbox's own file, or nothing at all
            if c is None and b is not None:
                continue  # the sandbox deleted it: stays deleted, base keeps the memory
            if s is None:
                # the source deleted it
                if c == b:
                    try:
                        remove(copy, rel)
                    except InWay as e:
                        links.append((e.kind, e.path))  # the base entry goes all the same
                base.pop(rel, None)
                continue
            if b is None:
                # Never synced. An EMPTY file here is not content: it is the mount
                # point the engine had to create so a launch could bind the channel
                # at a path the source did not have yet. Measured -- without this,
                # a launch that happened before the source had the file poisoned
                # every later seed, which came out as a conflict on the very first
                # one. Scoped to this branch on purpose: a sandbox that deliberately
                # empties a file it already had is a real edit, and the conflict
                # rules below protect it.
                if inway:
                    links.append((c.kind, c.path))  # not seeded: said again next launch
                elif c is None or csize == 0:
                    try:
                        if h := copy_file(source, copy, rel):  # seed, or new upstream
                            base[rel] = h
                    except InWay as e:
                        links.append((e.kind, e.path))  # not seeded: the next launch tries again
                elif c != s:
                    conflicts.append(rel)  # both created it; keep the sandbox's
                continue
            if s == b:
                continue  # the source has not moved; the copy is the sandbox's business
            if c == b:
                try:
                    if h := copy_file(source, copy, rel):  # refresh
                        base[rel] = h
                except InWay as e:
                    links.append((e.kind, e.path))  # the base stays: said again next launch
            elif inway:
                links.append((c.kind, c.path))  # the base stays: said again next launch
            elif c != s:
                # Both moved. Keep the copy, say so, and LEAVE THE BASE where it is
                # so the next launch says so again.
                conflicts.append(rel)

    save_base(base_path, base)
    return conflicts, links


def shadows(source, upper, seen_path):
    """Which of the sandbox's shadowed files has the source changed underneath?

    A shadow is a regular file in the overlay's upper layer. Whiteouts are
    character devices and are skipped: a file the sandbox DELETED is not one it
    is holding a stale version of, and W5 already covers the hiding.

    THE SNAPSHOT IS OF THE WHOLE SOURCE, TAKEN EVERY LAUNCH, not of shadowed
    files when they are first noticed. That was the first version and it was a
    launch too late: a shadow is created DURING a session, so the launch that
    first sees it is already after any source edit the user made in between, and
    recording the source's state then records the changed file as the baseline.
    The warning never fired. Snapshotting every source file at every launch means
    a shadow's baseline is the source as of the previous launch, which is what
    "has your copy changed since" actually needs.
    """
    old = load_base(seen_path)
    seen, conflicts = {}, []
    shadowed = set(walk_regular(upper))
    for rel in sorted(set(files_of(source)) | shadowed | set(old)):
        if rel == "":
            continue  # a file-shaped path never gets here: overlays need a directory
        cur = sha(source, rel)
        if rel in shadowed and rel in old and old[rel] != cur:
            # The source moved under a file this sandbox is holding. Keep the OLD
            # hash rather than the current one, so the next launch says it again:
            # the same reasoning as `copy`'s conflicts, and for the same reason --
            # a single line at one launch is a line that scrolls past unseen.
            conflicts.append(rel)
            seen[rel] = old[rel]
        elif cur is not None:
            seen[rel] = cur
    save_base(seen_path, seen)
    return conflicts


def walk_regular(root):
    """Relative paths of the REGULAR files under root: no whiteouts, no dirs."""
    out = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            full = os.path.join(dirpath, name)
            # os.path.isfile is False for a character device, which is what an
            # overlay whiteout is, so this filters them without naming them.
            if os.path.isfile(full):
                out.append(os.path.relpath(full, root))
    return out


def main(argv):
    if len(argv) < 1 or argv[0] not in ("sync", "shadows"):
        sys.stderr.write("connect-sync.py sync --kind file|dir "
                         "--source S --copy C --base M\n"
                         "connect-sync.py shadows --source S --upper U --seen M\n")
        return 2
    cmd, opts = argv[0], {}
    i = 1
    while i < len(argv):
        if i + 1 >= len(argv):
            sys.stderr.write("connect-sync.py: %s needs a value\n" % argv[i])
            return 2
        opts[argv[i].lstrip("-")] = argv[i + 1]
        i += 2
    needed = ("source", "upper", "seen") if cmd == "shadows" \
        else ("kind", "source", "copy", "base")
    for need in needed:
        if need not in opts:
            sys.stderr.write("connect-sync.py: missing --%s\n" % need)
            return 2
    if cmd != "shadows" and opts["kind"] not in ("file", "dir"):
        sys.stderr.write("connect-sync.py: --kind is file or dir\n")
        return 2

    source = os.open(opts["source"], os.O_RDONLY) if os.path.exists(opts["source"]) else None
    links = []
    if cmd == "shadows":
        rels = shadows(source, opts["upper"], opts["seen"])
        base_name = opts["source"]
    else:
        rels, links = sync(opts["kind"], source, opts["copy"], opts["base"])
        base_name = opts["source"]
    for rel in rels:
        # A file channel has one unnamed entry; name it after the source so the
        # warning reads as a path the user recognises.
        sys.stdout.write("conflict %s\n" % (rel or os.path.basename(base_name)))
    for kind, path in links:
        # A symlink, or no regular file, in the sandbox's copy where the sync was to
        # write or remove: not followed, not opened, not replaced.
        sys.stdout.write("%s %s\n" % (kind, path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
