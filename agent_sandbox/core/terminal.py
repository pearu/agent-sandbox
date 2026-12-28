"""What is said to a person at a terminal, and what they answer: a text shown so that nothing in it
acts there (visible: all of it, for a review; printed: what prints of it, for a list), and the one question asb asks, `[y/N]`, with the one rule of what a yes is."""

from __future__ import annotations

import os
import re

from . import ENC, ERRS, say, utf8_locale

# how `cat -v` shows a byte; a tab and a newline are themselves
_SHOWN = {b: "^?" if b == 127 else "^" + chr(b + 64) if b < 32 else chr(b) for b in range(128)}
_SHOWN = {**_SHOWN, 9: "\t", 10: "\n", **{b + 128: "M-" + x for b, x in _SHOWN.items()}}

# printable to Python, and shown as nothing (Unicode's Default_Ignorable_Code_Point): text can be hidden in them
_UNSEEN = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180d\u180f\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")


def visible(text: str) -> str:
    """TEXT, so that nothing in it acts on a terminal or is hidden: a character that prints as it is, and of
    any other, or a byte that is not UTF-8, each byte as `cat -v` shows it; so of each that is not ASCII
    where the locale is not UTF-8, as a terminal there takes its bytes one by one."""
    utf8 = utf8_locale(os.environ)
    return "".join(c if c.isprintable() and (c.isascii() or utf8 and not _UNSEEN.match(c)) else "".join(_SHOWN[b] for b in c.encode(ENC, ERRS)) for c in text)


def printed(text: str) -> str:
    """TEXT, which a sandbox may have written, for a line that says something and that no one approves: what does not print is left out, and
    so is what is not ASCII where the locale is not UTF-8."""
    utf8 = utf8_locale(os.environ)
    return "".join(c for c in text if c.isprintable() and (c.isascii() or utf8))


def one_line(text: str) -> str:
    """TEXT as a part of one line, a path or a note: a newline in it is made visible too."""
    return text.replace("\n", "^J")


def shown(name: str) -> str:
    """NAME, which was read on the host and which asb did not choose, as a part of one line: it has only what prints, a tab and a line break made visible too."""
    return visible(one_line(name)).replace("\t", "^I")


def confirmed(question: str) -> bool:
    """Is the answer to QUESTION a yes? One line of standard input: another question may follow."""
    say("agent-sandbox: %s [y/N] " % visible(one_line(question)))
    return read_line().strip(b" \t") in (b"y", b"Y", b"yes", b"YES")


def read_line() -> bytes:
    """The next line of standard input, without its newline, and no byte after it."""
    line = b""
    while (c := os.read(0, 1)) not in (b"", b"\n"):
        line += c
    return line
