"""The approval of a project's .agent-sandbox (#504, Stage 4c). An approval is of a CONTENT: the
file's text, and that of every purpose file and addendum that a launch can brief a role from
(#222, #353), byte for byte. A project is approved when its content now has the digest that its
RECORD holds; a content that cannot be read has none, so nothing is approved by it.

Every verb that acts on the file asks for the project's STANDING, so it is core's.

THE RECORD, in the user's own configuration, by the SHA-256 of the project's path, P:
- P: the digest, 64 hexadecimal digits. It alone decides.
- P.approved, P.purpose/: the content approved, for the next review to compare with: the file's
  text, and each purpose file's, by the SHA-256 of its path; and P.purpose/paths, those paths, each
  NUL-ended. A record made before Stage 4c has no such list.
A content that is kept counts only while it has the record's digest: one left from an earlier
approval, or written in part, is as none."""

from __future__ import annotations

import contextlib
import dataclasses
import enum
import os
import re
import shutil
from collections.abc import Mapping

from . import Engine, Refused, msg, policy, read_text, say, sha256_text
from .files import globbed, name_glob, no_controls, put, read_regular
from .policy import Policy
from .text import realpath_s

DOTFILE = ".agent-sandbox"
ROLES_FILE = ".asb/roles/{role}.md"  # what a role is briefed from where no line names another
_NAME_OF = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)-\*")
_LISTED = re.compile(r"[0-9a-f]{64}\n")


def _purpose_files(p: Policy, project: str, home: str) -> dict[str, tuple[str, ...]]:
    """Each role glob that P, PROJECT's, briefs, with its `file` (its own or the unsuffixed one, the
    later) as a path of globs: the role's in `{role}`'s place, and all else a name, as a launch takes
    it, its `..` taken off as text."""
    v = p.everyone()
    lines = [e for e in v.entries if (e.section, e.key) == ("briefing", "file")]
    globs = {h.glob for h in v.headers if h.name == "briefing" and h.says} | {e.glob for e in lines if e.glob == "*"}
    files = {}
    for g in globs:
        # the glob is put into the path's parts, last: it may have a `/` in its brackets
        f = (next((e.value for e in reversed(lines) if e.glob in ("*", g)), "") or ROLES_FILE).replace("{role}", "\0")
        path = realpath_s(project, home + f[1:] if f.split("/")[0] == "~" else f)
        files[g] = tuple(name_glob(x).replace("\0", g) for x in path.split("/")[1:])
    return files


def named(p: Policy, project: str, home: str) -> set[str]:
    """The files that are there of all that a launch can brief a role from, by P, PROJECT's: the
    purpose file of each role that a glob matches, and beside any of them the addenda, GLOB's and, for
    `NAME-*`, NAME's."""
    files = _purpose_files(p, project, home)
    names = files.keys() | {m[1] for g in files if (m := _NAME_OF.fullmatch(g))}
    return _there({*files.values(), *((*f[:-1], n + ".addendum.md") for f in files.values() for n in names)})


def unread(p: Policy, project: str, home: str) -> set[str]:
    """The addenda beside a purpose file that no role reads, by P: not among those that are named. None
    where a directory cannot be listed."""
    try:
        return _there({(*f[:-1], "*.addendum.md") for f in _purpose_files(p, project, home).values()}) - named(p, project, home)
    except OSError:
        return set()


def _there(files: set[tuple[str, ...]]) -> set[str]:
    return {x for f in files for x in globbed(f) if os.path.isfile(x)}


@dataclasses.dataclass(frozen=True, slots=True)
class Content:
    """What an approval is of: the file's TEXT, and each PURPOSE file's, by its path."""

    text: str
    purpose: Mapping[str, str]

    @classmethod
    def now(cls, project: str, home: str) -> Content:
        """PROJECT's as it is. OSError: a file of it cannot be read, or .agent-sandbox is a link, or
        no regular file. Refused: its text gives no policy."""
        return cls.of(read_regular(os.path.join(project, DOTFILE)), project, home)

    @classmethod
    def of(cls, text: str, project: str, home: str) -> Content:
        """That of the file's TEXT, which was read, and of the purpose files as they are."""
        return cls(text, {f: read_text(f) for f in named(policy.read(text), project, home)})

    @property
    def digest(self) -> str:
        """The text's SHA-256; with purpose files, that of these lines: it, then each one's with its
        path, in the paths' order. A text that begins as those lines do has theirs too, or it would be
        approved by the digest of the content they list."""
        own = sha256_text(self.text)
        if not self.purpose and not _LISTED.match(self.text):
            return own
        return sha256_text(own + "\n" + "".join("%s %s\n" % (sha256_text(t), f) for f, t in sorted(self.purpose.items())))


class NotKept(Exception):
    """A content was approved, and could not be kept at PATH: the next review has none to compare
    with."""

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self.path = path


class Record:
    """PROJECT's approval, as the store has it."""

    def __init__(self, project: str, home: str) -> None:
        self.project, self.home = project, home
        self.path = os.path.join(home, ".config/agent-sandbox/trust", sha256_text(project))
        self.text, self.purpose = self.path + ".approved", self.path + ".purpose"

    @property
    def exists(self) -> bool:
        return os.path.isfile(self.path)

    @property
    def digest(self) -> str:
        return read_text(self.path).rstrip("\n")

    def holds(self, c: Content) -> bool:
        """Is C approved?"""
        try:
            return self.exists and self.digest == c.digest
        except OSError:
            return False

    def content(self) -> Content | None:
        """The content approved; None where it was not kept, or gives no policy any more."""
        try:
            text = read_text(self.text)
            c = Content(text, {f: read_text(self._copy(f)) for f in self._paths(policy.read(text))})
            return c if c.digest == self.digest else None
        except (OSError, Refused):
            return None

    def _paths(self, p: Policy) -> list[str]:
        """The purpose files approved with P."""
        try:
            return read_text(self._list).split("\0")[:-1]
        except FileNotFoundError:  # there were none; or the record is an earlier asb's: those of now that it has
            return [f for f in named(p, self.project, self.home) if os.path.isfile(self._copy(f))]

    def _copy(self, f: str) -> str:
        return os.path.join(self.purpose, sha256_text(f))

    @property
    def _list(self) -> str:
        return os.path.join(self.purpose, "paths")

    def approve(self, c: Content) -> None:
        """C is approved. OSError: it is not, and the record is as it was. NotKept: it is."""
        put(self.path, c.digest)
        at = self.purpose
        try:
            _remove(self.purpose)
            if c.purpose:
                for f, t in c.purpose.items():
                    put(self._copy(f), t)
                put(self._list, "".join(f + "\0" for f in c.purpose))
            at = self.text
            put(self.text, c.text)
        except OSError as e:
            raise NotKept(at) from e

    def forget(self) -> None:
        """No approval. OSError: it stands."""
        os.unlink(self.path)
        for x in (self.text, self.purpose):
            with contextlib.suppress(OSError):
                _remove(x)


def _remove(path: str) -> None:
    """Nothing at PATH, a file or a directory with all it holds."""
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.unlink(path)


class Standing(enum.Enum):
    """A project's: is its .agent-sandbox there, and is it what was approved?"""

    NONE = "none"  # no file, and none was approved
    NEW = "new"  # a file, and none was approved
    APPROVED = "approved"
    CHANGED = "changed"  # not the content approved, or one that cannot be read
    GONE = "gone"  # no file, and one was approved


@dataclasses.dataclass(frozen=True, slots=True)
class Now:
    """A project's file by ONE reading: its STANDING; the CONTENT that this is of, None where there is none to be had; WHY not, for a file that is
    there; and that same reason, REFUSED, where the file gives no policy."""

    standing: Standing
    content: Content | None = None
    why: str = ""
    refused: str = ""

    @property
    def unapproved(self) -> str:
        """What is said beside a role that runs, or of one that does not, of a file that no approval is of; "" of one that is approved, and of none."""
        return "" if self.standing in (Standing.APPROVED, Standing.NONE) else "%s, or a purpose file it names, is not approved as it is now" % DOTFILE


def now(project: str, home: str, gate: bool = True) -> Now:
    """PROJECT's. Without the GATE, under --check and inside a sandbox, a file that is there is as approved."""
    record, path = Record(project, home), os.path.join(project, DOTFILE)
    content, why, refused = None, "", ""
    try:
        text = read_regular(path)
        try:
            content = Content.of(text, project, home)
        except Refused:  # the reason has the header as it is written: said of plain text alone
            no_controls(DOTFILE, text, 1)
            raise
    except Refused as e:
        why = refused = e.messages[0]
    except OSError as e:
        if not os.path.isfile(path):
            return Now(Standing.GONE if gate and record.exists else Standing.NONE)
        why = "%s could not be read: %s" % (e.filename or path, e.strerror or e)
    if gate and not record.exists:
        return Now(Standing.NEW, content, why, refused)
    approved = not gate or content is not None and record.holds(content)
    return Now(Standing.APPROVED if approved else Standing.CHANGED, content, why, refused)


def standing(project: str, home: str) -> Standing:
    if os.path.isfile(os.path.join(project, DOTFILE)) and not Record(project, home).exists:
        return Standing.NEW  # whatever it says: it is not read
    return now(project, home).standing


def in_force(project: str, home: str) -> Policy | None:
    """What PROJECT's file says, by one reading: the text is the one whose approval is found. None: there is no file, and none was
    approved. Refused: why nothing goes by it."""
    record = Record(project, home)
    try:
        now = Content.now(project, home)
    except FileNotFoundError as e:
        if not record.exists:
            return None
        raise Refused(1, "%s is not approved as it is now" % DOTFILE) from e  # it is gone
    except OSError as e:
        raise Refused(1, "%s cannot be read as it is now (%s)" % (DOTFILE, e.strerror or e)) from e
    if not record.holds(now):
        raise Refused(1, "%s is not approved as it is now" % DOTFILE)
    return policy.read(now.text)


def approved(project: str, home: str) -> bool:
    return standing(project, home) is Standing.APPROVED


def review_written(engine: Engine, project: str, home: str, profile: str = "", whole: bool = False, yes: str = "") -> int:
    """--trust's review of PROJECT's file, which a verb has just written: its status, 0 or 1. PROFILE, the one
    that the line chose; WHOLE, --all's; YES, the digest of the one content that --yes answers for, `-` for none, or "" with no --yes. However it ends, a Ctrl-C and one that broke among the ways, it is
    said where the file is there and not approved. The engine runs it, as the links' questions
    follow the file's in bash until Stage 5a."""
    try:
        return int(engine.ask("review", project, profile, "all" if whole else "", yes)[0] != 0)
    except KeyboardInterrupt:
        say("\n")  # the question's line has no end
        raise
    finally:
        if standing(project, home) in (Standing.NEW, Standing.CHANGED):
            msg("the change stays in .agent-sandbox, unapproved, for you to look at: %s --trust reviews it again." % engine.invoked)
