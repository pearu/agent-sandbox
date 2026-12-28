"""The review of a project's .agent-sandbox (#504, Stage 4c; #143): what it shows, the question, and
what a yes does. An approval is of a content, core.approval's: the review takes it once, shows that,
and a yes approves that and nothing else.

A review says what became of it, and is no answer to "is it approved": whoever needs to know asks
core.approval.standing, afterwards."""

from __future__ import annotations

import collections
import dataclasses
import difflib
import errno
import os
import pathlib
import re
import sys
from collections.abc import Callable, Iterator, Mapping

from .. import core
from ..core import Refused, files, policy, sha256_text, terminal, tilde
from ..core.approval import DOTFILE, Content, NotKept, Record, Standing, standing, unread
from ..core.document import Line
from ..core.external import git
from ..core.terminal import confirmed, one_line, read_line
from .notes import INFO, REFUSED, WARNING, Facts, Note, notes

NEW, GONE, SUMMARY, TEXT = "new", "no longer", "summary", "text"  # beside a note's kinds
_COLOUR = {REFUSED: 31, WARNING: 33, NEW: 32, GONE: 36, SUMMARY: 2}

type Piece = tuple[str, str]  # a kind and a line; or TEXT, and what is shown as it stands

HOW = "what does not print is shown as cat -v shows it"


def difference(was: str, now: str, whole: bool) -> str:
    """The lines that differ, and three around them, or with WHOLE every other; "" for none."""
    a, b = ([x if x.endswith("\n") else x + "\n\\ No newline at end of file\n" for x in _lines(t)] for t in (was, now))
    return "".join(difflib.unified_diff(a, b, "approved", "now", n=len(a) + len(b) if whole else 3))


def without_owner(text: str) -> tuple[str, int]:
    """TEXT as it is approved: without its @owner lines (--init's marks), and how many they are."""
    kept = [x for x in _lines(text) if not Line.read(x.rstrip("\n")).is_owner]
    return "".join(kept), len(_lines(text)) - len(kept)


def _lines(text: str) -> list[str]:
    return re.findall("[^\n]*\n|[^\n]+", text)


# --- what is shown: a value ---

def shown(f: Facts, now: Content, said: list[Note], was: Content | None, approved: bool, whole: bool) -> Iterator[Piece]:
    """The review of NOW, whose notes are SAID, beside WAS, the content approved (None: there is none to
    compare with). APPROVED: is there an approval? WHOLE: what is as approved too."""
    unkept = was is None and approved
    if was is None:
        yield INFO, ("the approved content was not kept (an earlier engine approved it, or its copy could not be written), so there is nothing to compare with" if unkept else
                     "inside a sandbox, where no approval is recorded, so there is nothing to compare with" if f.inside else "nothing approved to compare with") + ": the whole review"
    dotfile = os.path.join(f.project, DOTFILE)
    before, after = ({} if c is None else {dotfile: c.text, **dict(sorted(c.purpose.items()))} for c in (was, now))
    kept = []
    for path, text in after.items():
        name, old, own = _name(f, path), before.get(path), path == dotfile
        if old is not None and old != text:
            yield TEXT, "\n%s has changed since you approved it%s. What changed, approved -> now (%s):\n----\n%s----\n" % (
                name, " (by you, by the agent, or by a pull)" if own else "", HOW, difference(old, text, whole))
        elif old is None or whole:
            about = "sha256 %s; %s" % (sha256_text(text), HOW) if own else HOW
            since = ", approved, unchanged" if old is not None else "" if own or unkept else ", new to this approval"
            yield TEXT, "\n%s%s (%s):\n%s" % (name, since, about, _block(text))
        elif own:
            yield TEXT, "\n%s is as you approved it (sha256 %s).\n" % (name, sha256_text(text))
        else:
            kept.append(one_line(tilde(path, f.home)))
    for path in sorted(before.keys() - after.keys()):
        yield TEXT, "\n%s, which you approved, is gone, or the file names it no more.\n" % _name(f, path)
    if kept:
        yield INFO, "approved, unchanged: %s (%d file%s)" % (", ".join(kept), len(kept), "s" if kept[1:] else "")
    for path in sorted(unread(policy.read(now.text), f.project, f.home)):
        yield TEXT, ("\n%s: no role reads it -- no [briefing] section names a role or an instance %s (an addendum is <role>.addendum.md or <instance>.addendum.md "
                     "beside the purpose file).\n" % (_name(f, path), one_line(os.path.basename(path).removesuffix(".addendum.md"))))
    yield from _noted(f, said, None if was is None else _notes(f, was), whole)


def _notes(f: Facts, c: Content) -> list[Note]:
    return notes(policy.read(c.text, f.contracts), f)


def _noted(f: Facts, now: list[Note], was: list[Note] | None, whole: bool) -> Iterator[Piece]:
    """The notes, compared as texts with their number."""
    left = collections.Counter(n.text for n in was or ())
    held = 0
    for n in now:
        known = left[n.text] > 0
        left[n.text] -= known
        if n.kind != INFO or was is None or known and whole:
            yield n.kind, n.text
        elif known:
            held += 1
        else:
            yield NEW, n.text
    gone = list((+left).elements())
    if gone:
        yield INFO, "no longer in force (approved before, not in the file now):"
        yield from ((GONE, text) for text in gone)
    if held:
        yield SUMMARY, "%d note%s as in your approval, not shown; %s --trust --all shows the whole review." % (held, "s" if held > 1 else "", f.invoked)


def _block(text: str) -> str:
    """TEXT between its marks, each on a line of its own."""
    return "----\n%s%s----\n" % (text, "\n" if text and not text.endswith("\n") else "")


def _name(f: Facts, path: str) -> str:
    if path == os.path.join(f.project, DOTFILE):
        return one_line(path)
    return ("addendum " if path.endswith(".addendum.md") else "purpose file ") + one_line(tilde(path, f.home))


# --- saying it, and asking ---

def _say(kind: str, text: str, environ: Mapping[str, str]) -> None:
    if kind == TEXT:
        core.say(text)
        return
    line = ("" if kind in (INFO, SUMMARY) else kind + " — ") + terminal.shown(text)
    if kind != INFO and sys.stderr.isatty() and not environ.get("NO_COLOR"):
        line = "\x1b[%dm%s\x1b[0m" % (_COLOUR[kind], line)
    core.msg(line, own=True)


def _by_option(question: str) -> bool:
    """--yes's answer: the question is shown, and nothing is read."""
    core.say("agent-sandbox: %s [y/N] yes (--yes)\n" % terminal.shown(question))
    return True


# --- the verbs' part ---

def trust(f: Facts, environ: Mapping[str, str], whole: bool = False, launching: bool = False, yes: bool = False, links: bool = False, only: str | None = None) -> int:
    """--trust's review, and --apply's: 0, answered; 1, there is nothing to review, it cannot be
    approved, or an answer could not be recorded. LAUNCHING: a launch's, which asks at a terminal, says less of
    a no, as it goes on to refuse, and offers nothing to git. YES: --yes answers this one question, and nothing
    is offered to git. LINKS: the links' questions follow, on the same input: with no terminal its first line
    is the file's, asked or not. ONLY: --yes's of an --apply, which is for the content of that digest; any other is asked about,
    and with no terminal it is refused."""
    asked, option = [], yes or only is not None

    def ask(question: str, digest: str = "") -> bool:
        asked.append(question)
        if only is not None and digest != only:
            core.msg("--yes is for the lines of this --apply alone, and more than these waits for your approval here.")
            if not os.isatty(0):
                raise Refused(1, "not approved: there is no terminal here to ask at. Review it with: %s --trust" % f.invoked)
            return confirmed(question)
        return _by_option(question) if option else confirmed(question)
    try:
        status = _reviewed(f, environ, whole, launching, ask, offer=not (launching or option))
    except Refused as e:
        core.msg(e.messages[0])
        status = 1
    if links and not (option or asked or os.isatty(0)):
        read_line()
    return status


def _reviewed(f: Facts, environ: Mapping[str, str], whole: bool, launching: bool, ask: Callable[..., bool], offer: bool) -> int:
    record = Record(f.project, f.home)
    if not os.path.isfile(os.path.join(f.project, DOTFILE)):
        if record.exists:
            return _forget(f, record, ask)
        core.msg("no .agent-sandbox in " + f.project)
        return 1
    no = "not approved." if launching else "not approved; launches from here refuse until it is."
    try:
        now = _taken(f)
    except Refused as e:
        core.msg(e.messages[0])
        core.msg(no)
        return 1
    was, stands, said = record.content(), record.holds(now), _notes(f, now)
    for kind, text in shown(f, now, said, was, record.exists, whole):
        _say(kind, text, environ)
    if any(n.stops for n in said):
        core.msg("a launch refuses this file as it is, so it cannot be approved.")
        core.msg(no)
        return 1
    if stands and was is not None:
        core.msg("this exact content is already approved.")
        return 0
    text, owned = without_owner(now.text)
    if owned:
        core.msg("approving removes its @owner lines (%d): --init's marks of the model that wrote a section, which mean nothing to a launch." % owned)
    if not ask("approve this .agent-sandbox for %s?" % f.project, now.digest):
        core.msg("left as it was: this exact content stays approved." if stands else no)
        return 0
    bare = dataclasses.replace(now, text=text)
    if not _approve(f, environ, record, now, bare, owned):
        if standing(f.project, f.home) is not Standing.APPROVED:
            core.msg(no)
        return 1
    if offer:
        _offer(f, environ)
    return 0


def check(f: Facts, environ: Mapping[str, str], whole: bool = False) -> int:
    """--check's: the review, with no question and nothing recorded. 1: a launch refuses."""
    record = Record(f.project, f.home)
    if not os.path.isfile(os.path.join(f.project, DOTFILE)):
        if record.exists:
            core.msg("check: %s has no .agent-sandbox, but one was approved earlier: a launch refuses until it is restored or the approval forgotten (%s --trust)" % (f.project, f.invoked))
            return 1
        core.msg("check: no .agent-sandbox in %s; a launch uses the defaults" % f.project)
        return 0
    try:
        now = _taken(f)
        said = _notes(f, now)
        for kind, text in shown(f, now, said, record.content(), record.exists, whole):
            _say(kind, text, environ)
        if any(n.stops for n in said):
            raise Refused(1)
    except Refused as e:
        for m in e.messages:
            core.msg(m)
        core.msg("check: a launch refuses this file")
        return 1
    if record.holds(now):
        core.msg("check: approved and unchanged since; a launch uses it")
    elif f.inside:
        core.msg("check: inside a sandbox there is no gate: a launch here uses it without asking")
    elif record.exists:
        core.msg("check: CHANGED since it was approved; a launch asks again (%s --trust)" % f.invoked)
    else:
        core.msg("check: not approved yet; a launch asks first (%s --trust)" % f.invoked)
    return 0


def _taken(f: Facts) -> Content:
    """The content now, read once. Refused, and why: it cannot be read, or cannot be shown as it is, or
    gives no policy."""
    try:
        c = Content.now(f.project, f.home)
    except OSError as e:
        path = e.filename or os.path.join(f.project, DOTFILE)
        if e.errno == errno.ELOOP and path == os.path.join(f.project, DOTFILE):
            raise Refused(1, "%s is a symbolic link, and asb approves only a regular file (a launch refuses a link)" % path) from e
        raise Refused(1, "%s could not be read: %s" % (tilde(path, f.home) if os.path.isdir(path) else _name(f, path), e.strerror or e)) from e
    for path, text in {os.path.join(f.project, DOTFILE): c.text, **c.purpose}.items():
        files.no_controls(_name(f, path), text, 1)
    return c


# --- a yes ---

def _approve(f: Facts, environ: Mapping[str, str], record: Record, now: Content, bare: Content, owned: int) -> bool:
    """NOW, as it was shown, is approved as BARE, without its OWNED @owner lines. False: it is not, or not in full, and why is said."""
    path, no = os.path.join(f.project, DOTFILE), "so this yes is not recorded"
    if not _still(f, now, no):
        return False
    if owned:
        begun: list[bool] = []
        try:
            files.write_checked(path, bare.text, environ, lambda: begun.append(True))
        except OSError as e:
            if not begun:  # else write_checked has said what the file may be
                core.msg("%s could not be written: %s; nothing was written" % (path, e.strerror or e))
            core.msg("its @owner lines could not be removed, " + no)
            return False
        core.msg("removed %d @owner line(s) from %s." % (owned, path))
        if not _still(f, bare, no):
            return False
    try:
        record.approve(bare)
    except NotKept as e:
        core.msg("approved; its copy for the next review could not be written to %s, so the next review shows the whole file." % e.path)
        return False
    except OSError:
        if record.holds(bare):
            core.msg("the approval could not be written to %s; this exact content stays approved, as it was." % record.path)
        else:
            core.msg("the approval could not be written to %s: not approved%s." % (record.path, ", and the file has lost its @owner lines" if owned else ""))
        return False
    core.msg("approved.")
    return True


def _still(f: Facts, was: Content, no: str) -> bool:
    """Is the content on disk WAS, still? Each file that changed, went or came is named; and one that
    keeps the content from being read, alone."""
    dotfile = os.path.join(f.project, DOTFILE)
    a = {dotfile: was.text, **was.purpose}
    try:
        now = Content.now(f.project, f.home)
        b = {dotfile: now.text, **now.purpose}
        moved = [x for x in {**a, **b} if a.get(x) != b.get(x)]
    except OSError as e:
        moved = [e.filename or dotfile]
    except Refused:
        moved = [dotfile]
    for path in moved:
        what = "appeared after the" if path not in a else "changed after its" if os.path.lexists(path) else "is gone since its"
        core.msg("%s %s review began (by you, by the agent, or by a pull), %s; review it again: %s --trust" % (_name(f, path), what, no, f.invoked))
    return not moved


def _forget(f: Facts, record: Record, ask: Callable[[str], bool]) -> int:
    was = record.content()
    core.say("\nagent-sandbox: %s has no .agent-sandbox, but one was approved earlier%s" % (one_line(f.project), ".\n" if was is None else ":\n" + _block(was.text)))
    core.say("Launching without it would put its policy (memory scoping, paths, ports, ...) back to the defaults.\n")
    if not ask("forget that approval, and launch from here with the defaults?"):
        core.msg("kept; launches from here stay refused until the file is restored or the approval forgotten.")
        return 0
    if os.path.isfile(os.path.join(f.project, DOTFILE)):
        core.msg("%s is there again, so the approval is not forgotten; review it: %s --trust" % (os.path.join(f.project, DOTFILE), f.invoked))
        return 1
    try:
        record.forget()
    except OSError as e:
        core.msg("the approval could not be removed: %s: %s; it stands." % (record.path, e.strerror or e))
        return 1
    core.msg("approval forgotten; launches from here use the defaults.")
    return 0


def _offer(f: Facts, environ: Mapping[str, str]) -> None:
    """One question more, whether git is to ignore the file, in a repository that neither tracks it nor
    ignores it. The repository is the project's, which a sandbox may write: nothing is added through a link."""
    top = git.toplevel(f.project, environ)
    if not top or git.tracked(f.project, DOTFILE, environ) or git.ignored(f.project, DOTFILE, environ):
        return
    exclude = git.exclude_file(f.project, environ)
    line = "/" + files.name_glob(os.path.relpath(os.path.join(f.project, DOTFILE), top))
    # the project's .git, or the one above it: by its name, as the repository's own configuration may name another top
    dotgit = next((x for d in (f.project, *map(str, pathlib.PurePath(f.project).parents)) if os.path.lexists(x := os.path.join(d, ".git"))), "")

    def linked() -> bool:
        x = next((x for x in (dotgit, os.path.dirname(exclude), exclude) if os.path.islink(x)), None)
        if x:
            core.msg("%s is a symlink; .agent-sandbox is not added to %s (add %s to the repository's exclude file yourself)" % (x, exclude, line))
        return x is not None
    # asked again after the answer: a sandbox may write there while the question stands
    if not linked() and confirmed("add .agent-sandbox to %s so it is not committed?" % exclude) and not linked():
        try:
            os.makedirs(os.path.dirname(exclude), exist_ok=True)
            files.append(exclude, line)
            core.msg("added to " + exclude)
        except OSError as e:
            core.msg("%s could not be written: %s" % (exclude, e.strerror or e))
