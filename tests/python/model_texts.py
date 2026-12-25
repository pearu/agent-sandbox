"""What --init writes from a model, read as a text (T94, group 1): for the tests of the
words of purpose files, sections and docs. Each was a bats test that rendered a project to
look at a file of it; here a model is rendered once for the session, and what the engine
says of the result (`asb --trust`, `asb --check`) is asked once too.

- Text: a file as the tests ask of it -- its lines, the same on one line (FLAT), the part
  between two lines, a bullet;
- Project: a rendered project, its files, and the engine's review and --check of it;
- says, lacks: every phrase of a list in a text, or none of them; the first that fails is
  named, so a failure reads as the bats' did."""

import functools
import os
import pathlib
import re
import subprocess
import sys
import tempfile

from agent_sandbox.core import lines, read_text
from agent_sandbox.core.document import Document
from init_harness import ENGINE, ROOT, Harness

ROLES = pathlib.Path(ROOT, "models/roles")
ONE = "roles planner=1 implementer=1 reviewer=1"
TWO = "roles planner=2 implementer=1 reviewer=1"

# parts of a purpose file, each from its bold heading to the next one's
PROTOCOL = (r"^\*\*Protocol\.\*\*", r"^\*\*What you never")
SENDING = (r"^\*\*Sending a message\.\*\*", r"^\*\*The Gate")
EXECUTING = (r"^\*\*Executing a message\.\*\*", r"^\*\*Closing line")


class Text:
    """A text, as a reader asks of it."""

    def __init__(self, text, name="the text"):
        self.text, self.name = text, name
        self.lines = lines(text)

    @property
    def flat(self):
        """The text on one line, each run of blanks one (`tr '\\n' ' ' | tr -s ' '`): a
        phrase is found wherever the lines break."""
        return re.sub(" +", " ", "".join(x + " " for x in self.lines))

    def part(self, start, end):
        """The lines from one matching START to the next matching END, both in, each time
        (`sed -n '/START/,/END/p'`); START must be there."""
        out, on = [], False
        for x in self.lines:
            if on:
                out.append(x)
                on = not re.search(end, x)
            elif re.search(start, x):
                out.append(x)
                on = True
        assert out, "%s has no line %r" % (self.name, start)
        return Text("".join(x + "\n" for x in out), "%s, from %s" % (self.name, start))

    def bullet(self, start):
        """The bullet that begins with START, to the next bullet, bold heading or blank
        line, on one line."""
        i = next((i for i, x in enumerate(self.lines) if x.startswith(start)), None)
        assert i is not None, "%s has no bullet %r" % (self.name, start)
        out = [self.lines[i]]
        for x in self.lines[i + 1:]:
            if re.match(r"- |\*\*|$", x):
                break
            out.append(x)
        return re.sub(" +", " ", "".join(x + " " for x in out))

    def where(self, pattern):
        """The index of the one line PATTERN is found in."""
        at = [i for i, x in enumerate(self.lines) if re.search(pattern, x)]
        assert len(at) == 1, "%s: %d lines match %r" % (self.name, len(at), pattern)
        return at[0]

    def near(self, pattern, by):
        """The line BY lines below the one PATTERN is found in (above it: BY negative)."""
        i = self.where(pattern) + by
        assert 0 <= i < len(self.lines), "%s: no line %+d from %r" % (self.name, by, pattern)
        return self.lines[i]

    def matching(self, pattern):
        """The lines PATTERN is found in."""
        return [x for x in self.lines if re.search(pattern, x)]

    def with_text(self, text):
        """The lines TEXT stands in."""
        return [x for x in self.lines if text in x]


def says(text, *phrases):
    """TEXT (a str, or a Text by its lines as they are) has every one of PHRASES, none empty."""
    body = text.text if isinstance(text, Text) else text
    for p in phrases:
        assert p, "an empty phrase is in every text"
        assert p in body, "not said: %s" % p


def lacks(text, *phrases):
    """TEXT has none of PHRASES."""
    body = text.text if isinstance(text, Text) else text
    for p in phrases:
        assert p not in body, "said: %s" % p


def has_lines(text, *wanted):
    """The Text TEXT has each of WANTED as a whole line."""
    for x in wanted:
        assert x in text.lines, "%s has no line: %s" % (text.name, x)


def tree(rel):
    """The checkout's file REL as a Text."""
    return Text(read_text(os.path.join(ROOT, rel)), rel)


def wrapped(text, width=88):
    """No line of the Text TEXT is over WIDTH characters."""
    long = [x for x in text.lines if len(x) > width]
    assert not long, "%s: over %d: %s" % (text.name, width, long[0])


class _Said:
    """What a run says, for a harness outside a test, where capfd is not: fds 1 and 2 in a
    file while the block runs."""

    def __enter__(self):
        self.file = tempfile.TemporaryFile()
        self.kept = [os.dup(1), os.dup(2)]
        self.streams = sys.stdout, sys.stderr
        for fd in (1, 2):
            os.dup2(self.file.fileno(), fd)
        sys.stdout = open(1, "w", encoding="utf-8", errors="surrogateescape", closefd=False)
        sys.stderr = open(2, "w", encoding="utf-8", errors="surrogateescape", closefd=False)
        return self

    def readouterr(self):
        sys.stdout.flush()
        sys.stderr.flush()
        self.file.seek(0)
        out = self.file.read().decode("utf-8", "surrogateescape")
        self.file.seek(0)
        self.file.truncate()
        return "", out

    def __exit__(self, *exc):
        sys.stdout.flush()
        sys.stderr.flush()
        sys.stdout, sys.stderr = self.streams
        for fd, k in zip((1, 2), self.kept, strict=True):
            os.dup2(k, fd)
            os.close(k)
        self.file.close()


def engine_home(hs):
    """HS's home and PATH made fit for the engine itself: asb's Python environment, as
    tests/helpers/python-env.bash lays it out, and a stub bwrap that says its version."""
    pe = hs.home / ".local/share/agent-sandbox/python-env"
    if pe.exists():
        return
    (pe / "a").mkdir(parents=True)
    (pe / "a/env").symlink_to(sys.prefix)
    (pe / "a/record").write_text("python %d.%d.%d\n" % sys.version_info[:3])
    (pe / "current").symlink_to("a")
    stub = hs.bin / "bwrap"
    stub.write_text("#!/bin/sh\necho 'bubblewrap 0.12.0'\n")
    stub.chmod(0o755)


def asb(hs, *args, stdin="", env=None):
    """`asb ARGS` in HS's project, the engine itself: (status, what it said)."""
    engine_home(hs)
    p = subprocess.run([ENGINE, *args], cwd=hs.proj, env=dict(hs.environ, **(env or {})), input=stdin.encode(),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "surrogateescape")


class Project:
    """A project --init wrote from a model: HS, its harness; SAID, what the runs said."""

    def __init__(self, hs, said=""):
        self.hs, self.said, self.checks = hs, said, {}
        self.proj = hs.proj

    @classmethod
    def rendered(cls, tmp, *runs, env=None):
        """RUNS (each --init's words) in a new project under TMP, outside a test."""
        with _Said() as cap:
            hs, said = Harness(tmp, cap), ""
            for words in runs:
                st, out = hs.init(words, env)
                said += out
                if st:
                    raise AssertionError("--init %s: %d: %s" % (words, st, said))
        return cls(hs, said)

    def again(self, words, env=None):
        """--init WORDS run again here, exit 0: what it said. For a project of the test's own,
        never a fixture's that others read."""
        with _Said() as cap:
            self.hs.capfd = cap
            st, out = self.hs.init(words, env)
        assert st == 0, out
        return out

    def edit(self, rel, change):
        """The file REL with its text CHANGEd (a function of it), which must differ."""
        was = read_text(self.p(rel))
        now = change(was)
        assert now != was, "%s: the edit changes nothing" % rel
        self.p(rel).write_bytes(now.encode("utf-8", "surrogateescape"))

    def p(self, rel):
        return self.proj / rel

    def text(self, rel):
        """The project's file REL as a Text."""
        return Text(read_text(self.p(rel)), rel)

    def role(self, name):
        """The purpose file of the role NAME."""
        return self.text(".asb/roles/%s.md" % name)

    @property
    def dot(self):
        """.agent-sandbox as the parser reads its lines, comments kept (dot_view)."""
        return dot_view(read_text(self.p(".agent-sandbox")))

    def section(self, name):
        """The lines of every section [NAME], comments kept, as a Text."""
        return section(self.dot, name)

    @functools.cached_property
    def review(self):
        """What `asb --trust` says of the project, answered yes, then no to what follows."""
        st, out = asb(self.hs, "--trust", stdin="y\nn\n")
        assert st == 0 and "approved." in out, out
        return out

    def check(self, role):
        """What `asb --check --role ROLE` says, asked once."""
        if role not in self.checks:
            st, self.checks[role] = asb(self.hs, "--profile", "claude", "--check", "--role", role)
            assert st == 0, self.checks[role]
        return self.checks[role]


def dot_view(text):
    """A dot-file's TEXT as the parser reads its lines, comments kept: no blank line, no
    @owner line, no blanks at a line's edges (tests/helpers/init.bash's dot_view)."""
    out = [x.strip(" \t\v\f\r") for x in lines(text)]
    return Text("".join(x + "\n" for x in out if x and not re.match(r"@[ \t]*owner([ \t]*=.*)?$", x)), ".agent-sandbox")


def section(dot, name):
    """The lines of every section [NAME] of DOT, a dot_view's Text; [NAME] is there. A
    commented-out header ends it too."""
    head, out, on, there = "[%s]" % name, [], False, False
    for x in dot.lines:
        if x.split(" ", 1)[0] == head:
            on = there = True
        elif re.match(r"(# )?\[", x):
            on = False
        elif on:
            out.append(x)
    assert there, ".agent-sandbox has no section %s" % head
    return Text("".join(x + "\n" for x in out), head)


def has_section(dot, name):
    """Has DOT, a dot_view's Text, a section [NAME]?"""
    return any(x.split(" ", 1)[0] == "[%s]" % name for x in dot.lines)


def without(text, *keys):
    """The dot-file's TEXT without the lines of KEYS: a file from before --init wrote them."""
    return "".join(x for x in text.splitlines(keepends=True) if not re.match(r"\s*(%s) = " % "|".join(keys), x))


def values(text, key):
    """KEY's values, in order, over every section of the dot-file's TEXT:
    (SECTION, VALUE)."""
    return [(s.name, x.value) for s, x in Document.parse(text).items() if x.key == key]
