"""A path of the host opened as it was judged (#504, Stage 5a): part by part, through no link but the user's own.

What a launch judged is a path with no link on its way. Whoever acts on it later by its name follows it again, and may be led elsewhere by then; what is opened here is what was judged, or it is no opening.

This file stands alone: it imports nothing of the package's, nor more of Python's than `os` and `stat`, so that a program that is started by its path can load it too."""

from __future__ import annotations

import os
import stat


class IsLink(Exception):
    """AT, a part of a path, is a link."""

    def __init__(self, at: str) -> None:
        super().__init__(at)
        self.at = at


def opened(path: str, tops: tuple[str, ...] = ()) -> int | None:
    """What is at PATH, as a place alone (O_PATH), or None for nothing. Each part of it is opened from the one before. IsLink: a part is one, and is neither one of TOPS, which are the user's home and the project,
    nor above one: a link there places what is below it, for a path beside it too."""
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
