"""What asb needs of curl: a file of the vendor's, fetched to the disk. The user's own ~/.curlrc is
read, as the host's proxy may be named there; what was fetched is checked by whoever asked for it."""

from __future__ import annotations

from collections.abc import Mapping

from . import process


def fetch(url: str, to: str, most: int, env: Mapping[str, str]) -> int:
    """What URL, `https` or `file`, holds, in the file TO; no more than MOST bytes, and redirected to `https`
    alone. curl's exit status, 0 when all of it came; its own messages are said."""
    return process.status(process.run(["curl", "-fsSL", "--proto", "=https,file", "--proto-redir", "=https",
                                       "--max-filesize", str(most), "-o", to, "--", url], env))
