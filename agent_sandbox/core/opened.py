"""A path of the host opened as it was judged (#504, Stage 5a): part by part, through no link but the user's own.

What a launch judged is a path with no link on its way. Whoever acts on it later by its name follows it again, and may be led elsewhere by then; what is opened here is what was judged, or it is no opening.

This file stands alone: it imports nothing of the package's, nor more of Python's than `os` and `stat`, so that a program that is started by its path can load it too."""

from __future__ import annotations

import os
import stat


BELOW = "/./"  # between a store and what lies below it: every opening passes over it, and no path of asb's has it by itself, as each is written `plain`, nor has a real path. One of the user's may: of that it is not asked


class IsLink(Exception):
    """AT, a part of a path, is a link."""

    def __init__(self, at: str) -> None:
        super().__init__(at)
        self.at = at


def plain(path: str) -> str:
    """PATH, one from the root, with no part that is empty or a dot, which a variable of the user's may have; a `..` stays, as what is above a link is another directory than what is written before it."""
    return "/" + "/".join(x for x in path.split("/") if x not in ("", "."))


def asbs(path: str) -> str:
    """Of PATH, a store of asb's, the directory to which the way is the user's, as no role can write there: the one that the store is in. A path below a store is written STORE/./REST, and no part of the REST is a link either."""
    return os.path.dirname(plain(path.partition(BELOW)[0]))


def opened(path: str, tops: tuple[str, ...] = ()) -> int | None:
    """What is at PATH, as a place alone (O_PATH), or None for nothing. Each part of it is opened from the one before. IsLink: a part is one, and is neither one of TOPS, the user's home say, nor above one: a link there places
    what is below it, for a path beside it too. The project is no such: a launch begins in a real path."""
    at, fd = "", os.open("/", os.O_PATH)
    for part in path.split("/"):
        if part in ("", "."):
            continue
        at += "/" + part
        try:
            below = os.open(part, os.O_PATH | (0 if any((top + "/").startswith(at + "/") for top in tops) else os.O_NOFOLLOW), dir_fd=fd)
        except (FileNotFoundError, NotADirectoryError):
            return None
        finally:
            os.close(fd)
        fd = below
        if stat.S_ISLNK(os.fstat(fd).st_mode):
            os.close(fd)
            raise IsLink(at)
    return fd
