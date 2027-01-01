"""The structural counts of init's restructuring (#504, T66), each held at a ceiling: the
count measured on main 3bb2625, which a part of the restructuring lowers in its own PR
and which no change may raise. How each is counted is said at its test, so that a
reviewer counts it the same way.

- the Python reads and writes of .agent-sandbox per run, and the engine queries asked,
  per kind of run (the harness's runs, instrumented);
- the sites that read a line of the dot-file as "a header line" (a scan of the code,
  every candidate classified by hand);
- the functions that return a sentinel ("", None, a tuple with one) for "none" or
  "couldn't" (a scan, every candidate listed with what it means);
- the functions that take `run`, and the uses of `self.run` (a scan)."""

import ast
import builtins
import collections
import os
import pathlib
import re
import shutil

import pytest

from conftest import ROOT
from init_harness import Harness

from agent_sandbox import core, init
from agent_sandbox.init import writer

PKG = os.path.join(ROOT, "agent_sandbox")


def _modules(*subs):
    """(PATH relative to the package's parent, its AST) of each module of the package's
    subpackages SUBS, in order."""
    for sub in subs:
        for d, dirs, files in os.walk(os.path.join(PKG, sub)):
            dirs.sort()
            for f in sorted(files):
                if f.endswith(".py"):
                    p = os.path.join(d, f)
                    with open(p, encoding="utf-8") as fh:
                        yield os.path.relpath(p, ROOT), ast.parse(fh.read())


def _docstrings(tree):
    """The ids of TREE's docstring nodes: a scan reads code, not prose."""
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            b = node.body[0]
            if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str):
                out.add(id(b.value))
    return out


def _scoped(tree):
    """(SCOPE, NODE) for every node of TREE, SCOPE its enclosing def's or class's dotted
    name (`<module>` at the top)."""
    stack = [("", tree)]
    while stack:
        scope, node = stack.pop()
        for ch in ast.iter_child_nodes(node):
            s = scope
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                s = scope + "." + ch.name if scope else ch.name
            yield s or "<module>", ch
            stack.append((s, ch))


# ---- the reads, the writes and the queries, per kind of run ----------------------------
#
# Counted on the harness's runs (init_harness: the real engine, a host conda base faked
# with a built environment `dev` and a conda that makes a clone's environment). A read is
# an open of the project's .agent-sandbox for reading by the package that succeeds --
# builtins.open with a mode that reads, or os.open without O_WRONLY or O_RDWR (since T75:
# an open that fails, a first run's of no file, is none), the writer's own write's included
# (since T86 its one open is for writing: it reads none, counted so); the reads
# BEFORE the writes (until Run._writes begins) are counted apart, and exactly: since T75
# the one read (Run._read) is all of them, 1 for a run that has a file, 0 for a first run;
# the engine's own reads (review) are its queries, counted
# there. A write is a call of Writer.dotfile. A query is a call of core.Engine.ask, by its
# name. The last of a kind's steps is counted; the steps before it make the file it reads.
# `!rm REL` removes a clone's environment, so --env-dir may rename its lines.

KINDS = {
    # kind: (steps, reads before the writes (exact), reads in all, writes, queries). T83
    # (A.4's one write): the one read before the writes is Run._read's; the run writes the
    # file once, its edits composed as one document (writes.compose), which the readers
    # after the writes read, with no re-read; the one write's guard reads it once more,
    # counted apart (log["guard"], one per write of a file that was there: P1's ruling
    # 466); the base lines are edits of that document (T83(c): the engine's `apply` query
    # gone, and its re-read with it)
    "first, no env": (["roles --no-env"], 0, 0, 1, []),
    "first, the default": (["roles"], 0, 0, 1, []),
    "first, env": (["roles --env dev"], 0, 0, 1, []),
    "first, env, --conda-base": (["roles --env dev --conda-base host"], 0, 0, 1, []),
    "first, github, env": (["github --env dev"], 0, 0, 1, []),
    "first, market": (["market"], 0, 0, 1, []),
    "re-run, no env, nothing new": (["roles --no-env", "roles"], 1, 1, 0, []),
    "re-run, env, nothing new": (["roles --env dev", "roles --env dev"], 1, 1, 0, []),
    "re-run, env from the file": (["roles --env dev", "roles"], 1, 1, 0, []),
    "re-run, completion": (["roles --no-env", "roles --env dev"], 1, 1, 1, []),
    "re-run, completion, --conda-base": (["roles --no-env", "roles --env dev --conda-base host"], 1, 1, 1,
                                         []),
    "re-run, a count adds": (["roles --no-env", "roles implementer=2"], 1, 1, 1, []),
    "re-run, a count removes": (["roles implementer=2 --no-env", "roles implementer=1"], 1, 1, 1, []),
    "re-run, --env-dir renames": (["roles --env dev", "!rm .asb/impl/1/.env", "roles --env dev --env-dir _env"], 1, 1, 1,
                                  []),
    "re-run, base lines added": (["roles --env @PATH", "roles --env dev"], 1, 2, 1, []),  # and the review's own
    "re-run, rename, completion, drop and append": (
        ["roles implementer=2 --no-env", "roles --env dev --env-dir _env implementer=1 planner=2"],
        1, 1, 1, []),
}

# each query the package asks, and the rule it calls, which a bash module owns (the engine's
# _as_query; a new query is added here with its rule)
QUERIES = {
    "keeper-live": "_as_keeper_live (keeper, stays bash)",
}


def _counted(tmp_path, capfd, monkeypatch, steps):
    hs = Harness(tmp_path, capfd)
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
    df = str(hs.p(".agent-sandbox"))
    log = {"reads": 0, "before": 0, "guard": 0, "writes": 0, "queries": []}
    wrote, guarding = [False], [False]
    real_open, real_osopen, real_dotfile, real_ask = builtins.open, os.open, writer.Writer.dotfile, core.Engine.ask
    real_writes = init.Run._writes

    def read():
        if guarding[0]:  # the one write's guard (T83): counted apart, as P1 ruled (466)
            log["guard"] += 1
            return
        log["reads"] += 1
        if not wrote[0]:
            log["before"] += 1

    def is_df(p):
        return isinstance(p, (str, os.PathLike)) and os.fspath(p) == df

    def opened(f, mode="r", *a, **k):
        fh = real_open(f, mode, *a, **k)
        if is_df(f) and "r" in mode:
            read()
        return fh

    def osopened(p, flags, *a, **k):
        fd = real_osopen(p, flags, *a, **k)
        if is_df(p) and not flags & (os.O_WRONLY | os.O_RDWR):
            read()
        return fd

    def writes(self, clock):
        wrote[0] = True
        return real_writes(self, clock)

    def dotfile(self, text):
        log["writes"] += 1
        return real_dotfile(self, text)

    def ask(self, name, *a, **k):
        log["queries"].append(name)
        return real_ask(self, name, *a, **k)

    monkeypatch.setattr(builtins, "open", opened)
    monkeypatch.setattr(os, "open", osopened)
    monkeypatch.setattr(writer.Writer, "dotfile", dotfile)
    monkeypatch.setattr(core.Engine, "ask", ask)
    monkeypatch.setattr(init.Run, "_writes", writes)
    from agent_sandbox.init import writes as writes_mod
    real_guard = writes_mod._guard

    def guard(*a, **k):
        guarding[0] = True
        try:
            return real_guard(*a, **k)
        finally:
            guarding[0] = False
    monkeypatch.setattr(writes_mod, "_guard", guard)
    try:
        for w in steps:
            if w.startswith("!rm "):
                shutil.rmtree(hs.p(w[4:]))
                continue
            log.update(reads=0, before=0, guard=0, writes=0, queries=[])
            wrote[0] = False
            st, said = hs.init(w.replace("@PATH", str(hs.h / "conda/envs/dev")), env)
            assert st == 0, said
    finally:
        hs.stop()
    return log


@pytest.mark.parametrize("kind", list(KINDS))
def test_the_dot_files_reads_writes_and_queries_per_run_stay_at_their_ceilings(tmp_path, capfd, monkeypatch, kind):
    steps, before, reads, writes, queries = KINDS[kind]
    log = _counted(tmp_path, capfd, monkeypatch, steps)
    assert log["before"] == before, "%s: %d reads of .agent-sandbox before the writes, not %d" % (kind, log["before"], before)
    assert log["reads"] <= reads, "%s: %d reads of .agent-sandbox, the ceiling %d" % (kind, log["reads"], reads)
    assert log["writes"] <= writes, "%s: %d writes of .agent-sandbox, the ceiling %d" % (kind, log["writes"], writes)
    # the guard reads the file once before its one write, and only then (T83); a first
    # write finds none to read
    assert log["guard"] <= log["writes"] <= 1, "%s: the guard read %d, the writes %d" % (kind, log["guard"], log["writes"])
    assert log["guard"] == log["writes"] or kind.startswith("first"), "%s: a write of a file read, unguarded" % kind
    assert not set(log["queries"]) - set(QUERIES), "a query with no bash-owned rule named in QUERIES"
    over = collections.Counter(log["queries"]) - collections.Counter(queries)
    assert not over, "%s: queries over the ceiling: %s" % (kind, dict(over))


# ---- a program is started in one place --------------------------------------------------

STARTS = re.compile(r"(subprocess\.(run|Popen|call|check_call|check_output)|os\.(exec|spawn|posix_spawn|system|popen)\w*|pty\.spawn|shutil\.which)$")


def test_one_place_starts_a_program_and_says_where_it_is():
    """core/external/process.py's run, which looks for one named by a word in the absolute entries of PATH. asb itself, by its own path, may take this process's place; and so does bwrap, that of the file which opens what it binds."""
    found = []
    for p in sorted(pathlib.Path(PKG).rglob("*.py")):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and STARTS.match(ast.unparse(n.func)):
                found.append((str(p.relative_to(PKG)), ast.unparse(n.func), ast.unparse(n.args[0])))
    assert found == [("core/external/process.py", "subprocess.run", "argv"), ("launch/start.py", "os.execve", "bwrap"), ("launch/strict.py", "subprocess.run", "[nft, '-f', '-']"), ("roles/opening.py", "os.execve", "self.asb")]


# ---- the notions of "a header line" ---------------------------------------------------
#
# A candidate is, in core/ and init/ (docstrings not read): a string constant with `\[` in
# it (a pattern that matches a bracket); a call `X.startswith(C)` with C, or one of C's
# items, a string beginning with `[`; a comparison with the constant "[". Each candidate,
# by its module, its scope and its source text, is classified here by what it reads:
#   dotfile   a line of the project's .agent-sandbox, as a header;
#   template  a line or header of a model's template;
#   rendered  a header or text the run rendered (not read from the file);
#   derived   a header a dot-file reader already found (its name, its suffix);
#   glob      bash's glob patterns (core/text.py), no header at all.
# The count is the scopes with a dotfile candidate: each is a place with its own notion of
# a header line. The document's (core/document.py, T67) is one of them: the one the
# others move onto. A candidate not classified fails the test: classify it, and if it reads
# the dot-file, it is a notion over the ceiling.

HEADER_SITES = {
    ("agent_sandbox/core/syntax.py", "header", "x[:1] == '['"): "dotfile",
    ("agent_sandbox/core/syntax.py", "role_of", "h.startswith('[')"): "template",
    ("agent_sandbox/core/text.py", "<module>", "\\[\\. \\]?+ [^]]*? \\.\\] | \\\\. | [^]]"): "glob",
    ("agent_sandbox/core/text.py", "<module>", "\n    (?P<star> \\* [*?]*+ ) (?P<dead> \\\\ \\Z )? | (?P<one> \\? ) | \\\\ (?P<esc> . )\n  | \\[ (?P<neg> [!^]?+ ) (?P<body> \\]?+ (?:\n        \\[: [^]]*? :\\] | \\[= [^]]*? =\\] | (?:"): "glob",
    ("agent_sandbox/core/text.py", "<module>", "\n    \\[: (?P<cls> [^]]*? ) :\\] | \\[= (?P<eq> [^]]*? ) =\\]\n  | (?P<lo> \\A\\] | "): "glob",
    ("agent_sandbox/core/text.py", "_char", "t.startswith('[.')"): "glob",
    ("agent_sandbox/core/document.py", "Line.read", "norm[0] == '['"): "dotfile",
    ("agent_sandbox/init/envs.py", "_env_dir_lines", "^\\[[a-z-]+:([a-z][a-z0-9-]*)-\\{n\\}\\]"): "template",
    ("agent_sandbox/init/envs.py", "_env_dir_lines", "line.startswith('[')"): "template",
    ("agent_sandbox/init/envs.py", "_conda_instances", "h.startswith('[conda:')"): "template",
    ("agent_sandbox/init/envs.py", "record_base", "x.startswith('[')"): "template",
    ("agent_sandbox/init/envs.py", "record_base", "x.startswith(('[conda]', '[conda:'))"): "template",
    ("agent_sandbox/init/plan.py", "walk", "heads[k].startswith('[serve:')"): "template",
    ("agent_sandbox/init/plan.py", "walk", "heads[i].startswith('[briefing:')"): "template",
    ("agent_sandbox/init/plan.py", "walk", "heads[i].startswith('[serve:')"): "template",
    ("agent_sandbox/init/plan.py", "_collect", "head.startswith('[conda:')"): "template",
    ("agent_sandbox/init/plan.py", "_collect", "head.startswith('[serve:')"): "template",
    ("agent_sandbox/init/plan.py", "_starts", "head.startswith('[briefing:')"): "template",
    ("agent_sandbox/init/plan.py", "_starts", "^\\[briefing:([a-z][a-z0-9-]*)-\\*\\]"): "template",
    ("agent_sandbox/init/render.py", "Renderer.section", "^\\[.*:.*[*?]"): "template",
    ("agent_sandbox/init/render.py", "Renderer._environment", "h.startswith('[conda:')"): "template",
    ("agent_sandbox/init/report.py", "_lacks", "r.startswith('[')"): "rendered",
    ("agent_sandbox/init/rerun.py", "<module>", "^\\[[^]]+\\]"): "template",  # _TEMPLATE_HEADER
    ("agent_sandbox/init/rerun.py", "_bhdr", "x[0] == '['"): "dotfile",
    ("agent_sandbox/init/rerun.py", "EnvLines.pairs", "hdr.startswith(('[conda]', '[conda:'))"): "template",
    ("agent_sandbox/init/template.py", "Template._sections", "^\\[[^]]+\\]"): "template",
    ("agent_sandbox/init/writes.py", "_base_heads", "hd.startswith('[conda')"): "rendered",
}
HEADER_NOTIONS = 3  # 3bb2625: 11, and the document's (T67); T80 (A.3(a)): 9 -- from_file's _SECTION_NAME, _conda_instances' regex and syntax.section_lines gone; T82 (A.3(c)): syntax.connect_rw, syntax.conda_section and writes._shared's regex gone; T83(b): Completion's three gone (plan, apply, report)


def _header_candidates():
    out = []
    for rel, tree in _modules("core", "init"):
        docs = _docstrings(tree)
        for scope, node in _scoped(tree):
            text = None
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "\\[" in node.value and id(node) not in docs:
                text = node.value
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "startswith" and node.args:
                a = node.args[0]
                vals = [a] if isinstance(a, ast.Constant) else list(getattr(a, "elts", []))
                if any(isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value.startswith("[") for v in vals):
                    text = ast.unparse(node)
            elif isinstance(node, ast.Compare) and any(isinstance(c, ast.Constant) and c.value == "[" for c in node.comparators):
                text = ast.unparse(node)
            if text is not None:
                out.append((rel, scope, text))
    return out


def test_the_notions_of_a_dot_file_header_line_stay_at_their_ceiling():
    found = _header_candidates()
    unclassified = [x for x in found if x not in HEADER_SITES]
    assert not unclassified, "classify these in HEADER_SITES: %r" % unclassified
    notions = sorted({(rel, scope) for rel, scope, text in found if HEADER_SITES[rel, scope, text] == "dotfile"})
    assert len(notions) <= HEADER_NOTIONS, notions


# ---- the sentinel returns ---------------------------------------------------------------
#
# A candidate is a function of core/ or init/ whose return annotation names None (but
# `-> None`), or which returns "", None or a tuple with one of them -- itself, as a branch
# of a conditional expression, or as an operand of `and` / `or` -- from its own body (a
# nested def's are its own).
# Each one is listed here with what the sentinel stands for: "couldn't" (a failure the
# caller must tell from a value) or "none" (an answer: no header, no such line). The
# restructuring leaves no "couldn't" one, or names each one left with its reason; the
# ceiling is the candidates' number, and a new candidate fails until it is listed.

SENTINELS = {
    ("agent_sandbox/core/connect.py", "preset_fault"): "none: '' for a preset that a file may name, and for no word (T112)",
    ("agent_sandbox/core/connect.py", "writes"): "none: '' for what does not have the sandbox write the file (T112)",
    ("agent_sandbox/core/connect.py", "_moved"): "none: '' for a path that never was an environment's (T112)",
    ("agent_sandbox/core/links.py", "followed"): "none: None for a path that leads nowhere, by a loop (T114)",
    ("agent_sandbox/core/links.py", "kind"): "none: '' for a place where nothing is (T114)",
    ("agent_sandbox/core/links.py", "text_of"): "none: None for a path that is no link (T116)",
    ("agent_sandbox/core/stores.py", "held"): "none: None for a role that was never launched (T117)",
    ("agent_sandbox/core/ways.py", "text"): "none: None for a path that is no link (T116)",
    ("agent_sandbox/core/ways.py", "_kind"): "none: '' for a place where nothing is (T116)",
    ("agent_sandbox/core/mounts.py", "at"): "none: None where no mount shows (T116)",
    ("agent_sandbox/core/mounts.py", "hosted"): "none: '' where nothing of the host's shows (T116)",
    ("agent_sandbox/core/opened.py", "opened"): "none: None for a place where nothing is (T116)",
    ("agent_sandbox/core/connect.py", "reading"): "none: '' for a path whose line would say something else, or be refused (T113)",
    ("agent_sandbox/core/which.py", "version_said"): "none: the reason that a version is said always, where nothing is wrong with it (T113)",
    ("agent_sandbox/core/conda.py", "_editable"): "none: '' for a wheel that is not marked editable, or names no directory (T113)",
    ("agent_sandbox/core/conda.py", "active"): "no environment is active in the shell, or it is not there",
    ("agent_sandbox/core/conda.py", "whole"): "none: '' for a path that is not the root, the home or what holds it (T111)",
    ("agent_sandbox/core/conda.py", "_found"): "none: '' for no base, and for none passed over (T111)",
    ("agent_sandbox/core/conda.py", "_installed"): "install.sh kept no answer that can be read",
    ("agent_sandbox/core/external/conda.py", "base"): "the program is not there, fails, or says none",
    ("agent_sandbox/core/document.py", "key"): "none: no key (a line with no `=`, or not an item)",
    ("agent_sandbox/core/policy.py", "one"): "none: no line gives the key, or the one that holds says none (T95)",
    ("agent_sandbox/core/policy.py", "resolved"): "none: '' for the value that says none, as bash keeps it (T95)",
    ("agent_sandbox/core/__init__.py", "tidied"): "no sentinel: a context, Iterator[None] to the type check (T105)",
    ("agent_sandbox/core/external/disk.py", "remove"): "none: '' for a tree that is gone, else why some of it stays (T106)",
    ("agent_sandbox/core/keeper.py", "live"): "none: no keeper runs (T106)",
    ("agent_sandbox/core/stores.py", "has"): "none: '' for a path of which the role's last launch had nothing, or no one place (T112)",
    ("agent_sandbox/core/stores.py", "agent"): "none: the store does not say which agent ran (T106)",
    ("agent_sandbox/core/logins.py", "expiry"): "none: no such file, or no number in it: when the login ends is not known (T106)",
    ("agent_sandbox/core/logins.py", "ending"): "none: when the login ends is not known (T106)",
    ("agent_sandbox/core/logins.py", "of"): "none: when the login ends is not known, or the profile does not say where that is (T106)",
    ("agent_sandbox/core/logins.py", "renewal"): "none: '' for a base of which the profile does not say what renews it (T106)",
    ("agent_sandbox/core/profiles.py", "text"): "none: '' for a file of a profile's that is not there, or cannot be read: it says nothing (T105)",
    ("agent_sandbox/core/approval.py", "content"): "none: the content approved was not kept (T104)",
    ("agent_sandbox/core/approval.py", "in_force"): "none: the project has no file, and none was approved (T106)",
    ("agent_sandbox/core/approval.py", "unapproved"): '"": nothing to say, the file is approved or there is none (T107)',
    ("agent_sandbox/core/runnable.py", "default"): "none: '' for no default agent (T105)",
    ("agent_sandbox/core/runnable.py", "broken"): "none: '' for a profile with nothing wrong (T105)",
    ("agent_sandbox/core/which.py", "on_path"): "none: '' for no such program on PATH, and for none passed over (T105)",
    ("agent_sandbox/core/files.py", "first_link"): "none: no component is a link",
    ("agent_sandbox/core/files.py", "not_own"): "none: each level is a directory of its own, or is not there (T105)",
    ("agent_sandbox/core/files.py", "read_dotfile"): "none: there is no .agent-sandbox (T95)",
    ("agent_sandbox/core/line.py", "last"): "none: '' for a flag that is not on the line; one that is has a value that is not empty (T109)",
    ("agent_sandbox/core/line.py", "role"): "none: ('', '') for a line that names no role (T109)",
    ("agent_sandbox/core/values.py", "agent_port"): "none: not a port that is published (T104)",
    ("agent_sandbox/core/values.py", "host_port_fault"): "none: '' for a port, or `none` (T109)",
    ("agent_sandbox/core/values.py", "agent_port_fault"): "none: '' for a port, or `none` (T109)",
    ("agent_sandbox/core/values.py", "not_a_node"): "none: a device node (T104)",
    ("agent_sandbox/core/protected.py", "protected"): "none: the path gives nothing away that is protected (T112)",
    ("agent_sandbox/core/protected.py", "shown"): "none: '' for a path that gives away neither the home nor a protected place (T120)",
    ("agent_sandbox/core/protected.py", "agents_own"): "none: '' for a path that may be one of [connect]'s (T104)",
    ("agent_sandbox/core/policy.py", "aside"): "none: a line bash applies as it parses (T95; until Stage 5a)",
    ("agent_sandbox/core/profiles.py", "named"): "none: the word names no installed profile (T105)",
    ("agent_sandbox/core/syntax.py", "extglob"): "none: '' for a glob with no extended pattern (T95)",
    ("agent_sandbox/core/syntax.py", "header"): "none: not a header",
    ("agent_sandbox/core/syntax.py", "key"): "none: no key",
    ("agent_sandbox/core/syntax.py", "role_of"): "none: (None, None) for a common section",
    ("agent_sandbox/core/syntax.py", "mark_model"): "none: not a mark",
    ("agent_sandbox/core/syntax.py", "hash_value"): "none: no such line",
    ("agent_sandbox/core/syntax.py", "key_value"): "none: no such line",
    ("agent_sandbox/core/syntax.py", "first_value"): "none: '' for no such line, or an empty value",
    ("agent_sandbox/core/text.py", "_char"): "none: not a bracket's character",
    ("agent_sandbox/core/external/git.py", "described"): "couldn't: '' for no checkout, for no git, and for git failing (T109)",
    ("agent_sandbox/core/external/git.py", "ssh_origin"): "couldn't: '' for no git, no repository and no such remote; none: for one that is not reached by ssh (T123)",
    ("agent_sandbox/core/external/git.py", "toplevel"): "couldn't: '' for not in a repository, and for git failing",
    ("agent_sandbox/core/external/ssh.py", "addresses"): "none: None for a host that has no getent; [] for a name with no address (T120)",
    ("agent_sandbox/core/external/ssh.py", "resolved"): "couldn't: None for a name that ssh does not resolve, and for no ssh (T120)",
    ("agent_sandbox/init/__init__.py", "shipped"): "couldn't: '' for a models' directory that cannot be listed",
    ("agent_sandbox/init/checks.py", "_change"): "none: no change to refuse",
    ("agent_sandbox/init/envs.py", "_first"): "none: no pattern matches",
    ("agent_sandbox/init/writes.py", "_conda_section"): "none: no base item, or an empty one (T82: syntax.conda_section's, moved)",
    ("agent_sandbox/init/envs.py", "_default"): "none: '' for no default environment (T77)",
    ("agent_sandbox/init/envs.py", "conda_base"): "none: '' for no [conda] base of the file's for the model's roles (T95)",
    ("agent_sandbox/init/envs.py", "given"): "none: no environment, the stage's absence (T76: run.given)",
    ("agent_sandbox/init/noenv.py", "held"): "none: no environment in the file for --no-env to remove (T78: run.unenv)",
    ("agent_sandbox/init/purpose.py", "recorded"): "none: '' for no record",
    ("agent_sandbox/init/render.py", "section"): "none: '' for a section rendered as none, a [conda] one with no environment (T83(b))",
    ("agent_sandbox/init/render.py", "_environment"): "none: '' for a [conda] section with no environment (T83(b))",
    ("agent_sandbox/init/purpose.py", "sums_lines"): "couldn't: None for init.sums that cannot be read",
    ("agent_sandbox/init/render.py", "line2"): "none: '' for a line rendered to nothing",
    ("agent_sandbox/init/rerun.py", "_bhdr"): "none: not a header",
}


def _own_returns(fn):
    stack, out = list(fn.body), []
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(n, ast.Return):
            out.append(n.value)
        stack.extend(ast.iter_child_nodes(n))
    return out


def _sentinel(v):
    if isinstance(v, ast.IfExp):
        return _sentinel(v.body) or _sentinel(v.orelse)
    if isinstance(v, ast.BoolOp):
        return any(_sentinel(x) for x in v.values)
    if isinstance(v, ast.Constant):
        return v.value in ("", None)
    if isinstance(v, ast.Tuple):
        return any(isinstance(e, ast.Constant) and e.value in ("", None) for e in v.elts)
    return False


def _sentinel_candidates():
    out = []
    for rel, tree in _modules("core", "init"):
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            ann = ast.unparse(node.returns) if node.returns else ""
            named = "None" in ann and ann != "None"
            if named or any(v is not None and _sentinel(v) for v in _own_returns(node)):
                out.append((rel, node.name))
    return out


def test_the_functions_that_return_a_sentinel_stay_at_their_ceiling():
    found = _sentinel_candidates()
    unlisted = [x for x in found if x not in SENTINELS]
    assert not unlisted, "list these in SENTINELS, with what the sentinel stands for: %r" % unlisted
    assert len(found) <= len(SENTINELS)


# ---- the functions that take `run` -----------------------------------------------------
#
# A function or method of init/ with a parameter named `run`; and every `self.run`
# (an attribute `run` of the name `self`), read or written.

RUN_TAKERS = 31  # 3bb2625: 36; T76 part 2: the environment's stages, envs.conda and record_base taking explicit inputs; T81: rerun.read_file and overlap explicit, writes.dotfile_changes new
SELF_RUN = 27  # 3bb2625: 28; T76 part 2: Completion holds the environment


def test_the_functions_taking_run_and_the_uses_of_self_run_stay_at_their_ceilings():
    takers, uses = [], 0
    for rel, tree in _modules("init"):
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if "run" in [a.arg for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs]:
                    takers.append("%s:%s" % (rel, node.name))
            elif isinstance(node, ast.Attribute) and node.attr == "run" and isinstance(node.value, ast.Name) and node.value.id == "self":
                uses += 1
    assert len(takers) <= RUN_TAKERS, takers
    assert uses <= SELF_RUN


def test_the_structural_scans_read_the_package_they_count():
    # the scans read files; a moved package would count nothing and pass
    assert pathlib.Path(PKG, "init", "__init__.py").is_file()
    assert len(_header_candidates()) == len(HEADER_SITES)
    assert len(_sentinel_candidates()) == len(SENTINELS)
