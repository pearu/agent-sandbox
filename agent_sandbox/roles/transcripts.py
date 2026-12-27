"""What `asb --list` knows of Claude Code's own files, until a profile's hooks are Python (Stage 5a): the conversations that a role's store
keeps, each a file of JSON records, a line each, and its history of prompts.

A SANDBOX WRITES THEM. So each is read as a regular file, and nothing in it is taken to be as Claude Code writes it: what is not as
expected is as if it were not there."""

from __future__ import annotations

import datetime
import glob
import json
import os
import stat
from collections.abc import Iterator, Mapping

from ..core import ENC, files

_TITLES = {"custom-title": "customTitle", "ai-title": "aiTitle"}  # a record's type, and its key: the user's, and Claude Code's
NO_PROMPT = "(no prompt text)"  # of one that has no title, where what the user says is no text


def _files(store: str, name: str) -> list[tuple[float, str]]:
    """When each regular file of STORE's transcripts that the glob NAME matches was last written to, and its path."""
    found = []
    for f in glob.glob(os.path.join(glob.escape(store), "transcripts", "*", name)):
        try:
            s = os.lstat(f)
        except OSError:  # gone since
            continue
        if stat.S_ISREG(s.st_mode):
            found.append((s.st_mtime, f))
    return found


def conversations(store: str) -> list[tuple[float, str]]:
    """When each was last written to, and its path; the newest first."""
    return sorted(_files(store, "*_projects_*/*.jsonl"), reverse=True)


def text(path: str) -> str:
    return files.read_if_regular(path).decode(ENC, "replace")


def _records(said: str, *marks: str) -> Iterator[Mapping[str, object]]:
    """The records of SAID whose line has one of MARKS."""
    for line in said.split("\n"):
        if any(m in line for m in marks):
            try:
                r = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(r, dict):
                yield r


def project(store: str) -> str:
    """The project that the history names first, or ""."""
    for _, f in sorted(_files(store, "*history.jsonl"), key=lambda x: x[1]):
        for r in _records(text(f), '"project"'):
            p = r.get("project")
            if isinstance(p, str) and p:
                return p
    return ""


def began(said: str) -> float | None:
    """The time of the first record that has one."""
    t = next((r["timestamp"] for r in _records(said, '"timestamp"') if "timestamp" in r), None)  # a file-history-snapshot has it deeper
    try:
        return datetime.datetime.fromisoformat(t).timestamp() if isinstance(t, str) else None
    except (ValueError, OverflowError):
        return None


def summary(said: str) -> str:
    """The last title that the user gave it; else the last that Claude Code did; else its first prompt. "" for one in which the user says nothing."""
    titles, prompt, spoken = dict.fromkeys(_TITLES, ""), "", False
    for r in _records(said, '-title"', '"user"'):
        kind = r.get("type")
        if kind == "user":
            spoken, prompt = True, prompt or _prompt(r)
        elif isinstance(kind, str) and kind in titles:
            titles[kind] = _one_line(r.get(_TITLES[kind])) or titles[kind]
    return (titles["custom-title"] or titles["ai-title"] or prompt or NO_PROMPT) if spoken else ""


def _prompt(r: Mapping[str, object]) -> str:
    """What the user's record R says, 100 characters of it; "" for one that Claude Code made."""
    m = r.get("message")
    c = m.get("content") if isinstance(m, dict) and not r.get("isMeta") else ""
    if isinstance(c, list):
        c = " ".join(t for x in c if isinstance(x, dict) and x.get("type") == "text" and isinstance(t := x.get("text"), str))
    return _one_line(c)[:100]


def _one_line(x: object) -> str:
    return " ".join(x.split()) if isinstance(x, str) else ""
