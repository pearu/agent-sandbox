"""bwrap's words, read into rows, and a row's words said anew (#504, Stage 5a). It is the seam's, until the engine makes no mount itself: what a launch binds comes from bash as the words of bwrap's options.

A ROW is what bwrap reads as one: an option with its arguments, and before it the options that qualify it. It is AT the path that it touches, "" for none, and has the MOUNT that it makes, if it makes one."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from typing import NamedTuple

from ..core import Refused
from ..core.links import DIR
from ..core.mounts import How, Mount
from ..core.text import realpath_s
from ..core.ways import Ways


class _Option(NamedTuple):
    """How many ARGS it takes; which of them is the PLACE and which the SOURCE, from 0, -1 for none; and does it QUALIFY the next?"""

    args: int
    place: int = -1
    source: int = -1
    qualifies: bool = False


_BINDS = ("--bind", "--bind-try", "--dev-bind", "--dev-bind-try", "--ro-bind", "--ro-bind-try")
_BLANKS = ("--tmpfs", "--dev", "--proc", "--mqueue", "--tmp-overlay", "--ro-overlay")
_DATA = ("--bind-fd", "--ro-bind-fd", "--bind-data", "--ro-bind-data")
READ_ONLY = "--remount-ro"  # what makes a mount before it read-only
LINK = "--symlink"

# each option of bubblewrap 0.12's
OPTIONS = {
    **dict.fromkeys(("--help", "--version", "--level-prefix", "--unshare-all", "--share-net", "--unshare-user", "--unshare-user-try", "--unshare-ipc", "--unshare-pid", "--unshare-net", "--unshare-uts", "--unshare-cgroup",
                     "--unshare-cgroup-try", "--disable-userns", "--assert-userns-disabled", "--clearenv", "--new-session", "--die-with-parent", "--as-pid-1", "--not-a-security-boundary"), _Option(0)),
    **dict.fromkeys(("--args", "--argv0", "--userns", "--userns2", "--pidns", "--uid", "--gid", "--hostname", "--chdir", "--unsetenv", "--lock-file", "--sync-fd", "--exec-label", "--file-label", "--seccomp", "--add-seccomp-fd",
                     "--block-fd", "--userns-block-fd", "--info-fd", "--json-status-fd", "--cap-add", "--cap-drop"), _Option(1)),
    "--setenv": _Option(2),
    **dict.fromkeys((*_BLANKS, "--dir", READ_ONLY), _Option(1, 0)),
    **dict.fromkeys(_BINDS, _Option(2, 1, 0)),
    **dict.fromkeys((*_DATA, "--file", "--symlink", "--chmod"), _Option(2, 1)),
    "--overlay": _Option(3, 2),
    **dict.fromkeys(("--overlay-src", "--perms", "--size"), _Option(1, qualifies=True)),
}


class Row(NamedTuple):
    words: tuple[str, ...]
    at: str = ""
    mount: Mount | None = None
    declared: str = ""  # the path whose mount this is, where a link moved it

    @property
    def line(self) -> str:
        """The path for which it was mounted, wherever it is now."""
        return self.declared or self.at

    @property
    def option(self) -> int:
        """Where the option stands in the words, behind those that qualify it."""
        n = 0
        while OPTIONS[self.words[n]].qualifies:
            n += 1 + OPTIONS[self.words[n]].args
        return n

    @property
    def values(self) -> Iterator[str]:
        """Each word that is no option's name, but an argument of one."""
        n = 0
        while n < len(self.words):
            args = OPTIONS[self.words[n]].args
            yield from self.words[n + 1:n + 1 + args]
            n += 1 + args

    @property
    def source(self) -> str:
        """What it binds, or what a layer lies over, as it is written; "" for neither."""
        n = self._at_source()
        return self.words[n] if n >= 0 else ""

    def _at_source(self) -> int:
        n = self.option
        if self.words[n] == "--overlay":
            return n - 1 if n and self.words[n - 2] == "--overlay-src" else -1
        source = OPTIONS[self.words[n]].source
        return n + 1 + source if source >= 0 else -1

    def put(self, at: str = "", source: str = "") -> Row:
        """The same AT another path, or from another SOURCE."""
        w = list(self.words)
        if at:
            w[self.option + 1 + OPTIONS[w[self.option]].place] = at
        if source:
            w[self._at_source()] = source
        m = self.mount
        return Row(tuple(w), at or self.at, m and m._replace(at=at or m.at, source=source or m.source), self.line)


def rows(words: Sequence[str], ways: Ways) -> list[Row]:
    """WORDS, bwrap's options, as rows; where a source leads is WAYS' to say. Refused: one is none that bwrap has."""
    out: list[Row] = []
    n = held = 0
    while n < len(words):
        option = OPTIONS.get(words[n])
        if option is None or n + option.args >= len(words):
            raise Refused(1, "the pins cannot read the bwrap option '%s' (at %d): this is a bug in agent-sandbox, and the launch is refused rather than run without them" % (words[n], n))
        n += 1 + option.args
        if not option.qualifies:
            row = Row(tuple(words[held:n]))
            out.append(row._replace(at=realpath_s("/", row.words[row.option + 1 + option.place])) if option.place >= 0 else row)
            held = n
    last = {r.at: n for n, r in enumerate(out) if r.words[0] == READ_ONLY}
    return [r._replace(mount=_mount(r, last.get(r.at, -1) > n, ways)) for n, r in enumerate(out)]


def _mount(r: Row, read_only: bool, ways: Ways) -> Mount | None:
    """The one that R makes; READ_ONLY: what comes later has it so."""
    name = r.words[r.option]
    if name in _BLANKS or name in _DATA:
        return Mount(r.at, How.NOTHING, "", directory=name in _BLANKS)
    if name not in _BINDS and name != "--overlay":
        return None
    way = ways(r.source)
    if name == "--overlay":
        return Mount(r.at, How.LAYER, way.target, upper=realpath_s("/", r.words[r.option + 1]))
    if name.endswith("-try") and not way.kind:
        return None
    directory = way.kind == DIR
    how = How.READ_ONLY if read_only or name.startswith("--ro-") else How.READ_WRITE if directory else How.FILE
    return Mount(r.at, how, way.target, directory=directory)


def of(m: Mount) -> tuple[str, ...]:
    """The words that make M."""
    if m.how is How.NOTHING:
        return "--tmpfs", m.at
    if m.how is How.LAYER:
        return "--overlay-src", m.source, "--overlay", m.upper, m.work, m.at
    return "--ro-bind" if m.how is How.READ_ONLY else "--bind", m.source, m.at


def bound(m: Mount) -> Row:
    """The row of M, which binds a path of the host's."""
    return Row(of(m), m.at, m)


def linked(text: str, at: str) -> Row:
    return Row((LINK, text, at), at)


def said(rs: Iterable[Row]) -> list[str]:
    return [w for r in rs for w in r.words]
