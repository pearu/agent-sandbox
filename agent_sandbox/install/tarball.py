"""A tarball of the vendor's, judged whole and then unpacked: every member of it is judged before one
is written, and what is judged is what is written, as one reader does both."""

from __future__ import annotations

import os
import shutil
import tarfile
from collections.abc import Mapping

FORMATS = ", ".join({"tar": "plain", "gz": "gzip", "bz2": "bzip2", "xz": "xz, lzma", "zst": "zstd"}[x] for x in tarfile.TarFile.OPEN_METH)
_DIRECTORY = tarfile.TarInfo()
_DIRECTORY.type = tarfile.DIRTYPE

type _At = tuple[str, ...]  # a name's parts, from the top


class Bad(Exception):
    """Why nothing of the tarball is taken."""


def unpack(file: str, tree: str, binary: str) -> None:
    """The tarball FILE in TREE, a new directory: the user's files, with the modes that the archive gives
    them under the umask, but for the set-id and sticky bits. Bad, and no TREE, where a member is not one to
    take, or no executable file is at BINARY. A write that fails raises its OSError: tarfile's own
    extractall goes on without a link that the disk did not take."""
    umask = os.umask(0)
    os.umask(umask)
    with _open(file) as t:
        members = _members(t)
        judge(members, binary)
        os.mkdir(tree)
        try:
            for m in members:
                _write(t, m, tree, umask)
            for m in members:  # a directory's time once all that is in it is written
                if not m.issym():
                    os.utime(_place(tree, m.name), (m.mtime, m.mtime))
        except (ValueError, OverflowError, RecursionError) as e:  # a NUL in a name, a time that is none, too deep
            raise Bad("the tarball cannot be unpacked (%s)" % e) from None


def _write(t: tarfile.TarFile, m: tarfile.TarInfo, tree: str, umask: int) -> None:
    to = _place(tree, m.name)
    os.makedirs(to if m.isdir() else os.path.dirname(to), exist_ok=True)
    if m.issym():
        os.symlink(m.linkname, to)
    elif m.islnk():
        os.link(_place(tree, m.linkname), to)
    else:
        if (data := t.extractfile(m)) is not None:  # None: a directory
            with data, open(to, "xb") as f:
                shutil.copyfileobj(data, f)
        os.chmod(to, m.mode & 0o777 & ~umask | (0o700 if m.isdir() else 0))


def _place(tree: str, name: str) -> str:
    return os.path.join(tree, *_parts(name))


def _open(file: str) -> tarfile.TarFile:
    try:
        return tarfile.open(file)
    except tarfile.TarError:
        raise Bad("the download is not a tarball in a format that asb reads (%s)" % FORMATS) from None


def _members(t: tarfile.TarFile) -> list[tarfile.TarInfo]:
    """T's, all of them: tarfile ends quietly at a header that is damaged, as at the archive's end, and
    reads no further, so that what is compressed is not known to be whole."""
    try:
        members = t.getmembers()
        assert t.fileobj is not None  # open for reading
        t.fileobj.seek(t.offset)
        rest = t.fileobj.read(tarfile.BLOCKSIZE)
        while t.fileobj.read(1 << 20):
            pass
    except Exception as e:  # each format has its own
        raise Bad("the tarball cannot be read to its end (%s)" % e) from None
    if rest.strip(b"\0"):
        raise Bad("the tarball cannot be read to its end (a damaged header)")
    return members


def judge(members: list[tarfile.TarInfo], binary: str) -> None:
    """Bad, unless each of MEMBERS is a file, a directory or a link that stays inside the tree, none is
    written over another or through a link, and an executable file is at BINARY."""
    tree: dict[_At, tarfile.TarInfo] = {(): _DIRECTORY}
    for m in members:
        at = _parts(m.name)
        if m.name.startswith("/") or ".." in at:
            raise Bad("the tarball has a member '%s', which is absolute or has a '..' part" % m.name)
        if not (m.isreg() or m.isdir() or m.issym() or m.islnk()):
            raise Bad("the tarball has '%s', which is not a file, a directory or a symlink" % m.name)
        for n in range(1, len(at)):  # a directory that no member names is one all the same
            if not tree.setdefault(at[:n], _DIRECTORY).isdir():
                raise Bad("the tarball has '%s' below '%s', which is not a directory in it" % (m.name, "/".join(at[:n])))
        if at in tree and not (m.isdir() and tree[at].isdir()):
            raise Bad("the tarball has '%s' twice" % m.name)
        file = m
        if m.islnk():
            if m.linkname.startswith("/") or (file := tree.get(_parts(m.linkname), _DIRECTORY)).isdir():
                raise Bad("the tarball's hard link '%s' -> '%s' is to no file before it" % (m.name, m.linkname))
            if file.issym():
                raise Bad("the tarball's hard link '%s' -> '%s' is to a symlink, not to a file" % (m.name, m.linkname))
        tree[at] = file  # of a hard link, the file that it is
    for at, m in tree.items():
        if m.issym() and _leads(tree, at) is None:
            raise Bad("the tarball's symlink '%s' -> '%s' points outside it" % (m.name, m.linkname))
    found = tree.get(_leads(tree, _parts(binary)) or ())
    if found is None or not found.isreg() or not found.mode & 0o100:
        raise Bad("the tarball has no executable file at %s (the profile's [agent] install)" % binary)


def _parts(name: str) -> _At:
    return tuple(p for p in name.split("/") if p not in ("", "."))


def _leads(tree: Mapping[_At, tarfile.TarInfo], at: _At, followed: int = 0) -> _At | None:
    """Where AT is once every link on the way is followed, as the kernel does; None where one leaves the
    tree. Bad where there are more than the kernel follows, as when one leads through itself."""
    here: _At = ()
    for i, part in enumerate(at):
        if part == "..":
            if not here:
                return None
            here = here[:-1]
            continue
        here += (part,)
        m = tree.get(here)
        if m is not None and m.issym():
            if followed == 40:
                raise Bad("the tarball's symlink '%s' -> '%s' leads through more than 40 symlinks" % (m.name, m.linkname))
            if m.linkname.startswith("/"):
                return None
            return _leads(tree, here[:-1] + _parts(m.linkname) + at[i + 1:], followed + 1)
    return here
