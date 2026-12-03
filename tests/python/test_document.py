"""The dot-file document (core.document), #504 T67: the reader of the dot-files the bash
wrote and users edit. On the corpus (dotfile_corpus: real files mutated, a fixed seed),
every line read as bash's own parser reads it; and each reading the parser has, on its
single lines. A failure names the corpus file, BASE.MUTATION."""

import collections
import os
import subprocess

import pytest

import dotfile_corpus
from conftest import ROOT

from agent_sandbox.core import ENC, ERRS
from agent_sandbox.core.document import Document, Kind, Line

ENGINE = os.path.join(ROOT, "agent-sandbox")


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    return dotfile_corpus.corpus(tmp_path_factory.mktemp("corpus"))


def _text(raw):
    return raw.decode(ENC, ERRS)


# ---- the document ---------------------------------------------------------------------


def test_every_corpus_file_reads_back_as_its_text(corpus):
    # a property of the reading (each line's text kept, and whether the text ends in a
    # newline), which nothing depends on
    bad = [f for f, raw in corpus.items() if Document.parse(_text(raw)).text().encode(ENC, ERRS) != raw]
    assert not bad
    assert len(corpus) > 300


# bash's own parser, sourced from the tree's engine: _as_dotfile_parse with its
# _as_dotfile_line replaced by a recorder of each item line (SECTION, GLOB, LINE), and
# the role lines it files apart (_df_role_lines) after; one bash for every file, each
# file's records ended by a line of its own
_BASH = r'''
source "$1"; shift
_as_dotfile_line() { printf 'L\t%s\t%s\t%s\0' "$1" "$2" "$3"; }
each() {
  local -a _df_allow=() _df_share=() _df_forward=() _df_env_set=() _df_env_set_by=() _df_env_refuse=() _df_channel_lines=() _df_preset_lines=() _df_net_host_port=() _df_net_agent_port=()
  local -a _df_connect=() _df_preset_by=() _df_role_globs=() _df_profile_kv=() _df_profile_pairs=() _df_profile_vals=() _df_deny=() _df_role_lines=()
  local -a _df_briefing_globs=() _df_briefing_files=() _df_briefing_start=() _df_briefing_context=() _df_briefing_asking=() _df_ssh=() _df_perm=() _df_serve=() _df_agent=()
  local _df_net_git="" _df_net_retrieve_only="" _df_net_hosts="" _df_hosts_seen="" _df_net_mode="" _df_share_set=0 _df_conda_name="" _df_conda_prefix="" _df_conda_write="" _df_conda_pkgs="" _df_conda_base=""
  local -a _df_gpu_devices=() _df_remote=()
  local _df_gpu_mode="" _df_seccomp_mode="" _df_briefing_mode="" _df_overlay_mode="" _df_preset="" _df_role="" x
  _as_dotfile_parse "$1" 2>/dev/null
  for x in "${_df_role_lines[@]}"; do printf 'R\t%s\0' "$x"; done
}
for f; do each "$f"; printf 'E\0'; done
'''


def _bash_items(paths):
    """Per file of PATHS, bash's (SECTION, LINE) of each item line, SECTION `name:glob`."""
    p = subprocess.run(["bash", "-c", _BASH, "bash", ENGINE, *paths], capture_output=True, check=True,
                       env={"LC_ALL": "C", "PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    out, cur = [], []
    for rec in p.stdout.decode(ENC, ERRS).split("\0")[:-1]:
        f = rec.split("\t", 3)
        if f[0] == "E":
            out.append(cur)
            cur = []
        elif f[0] == "L":
            cur.append((f[1] + ("" if f[2] == "*" else ":" + f[2]), f[3]))
        else:  # R GLOB SECTION LINE
            cur.append((f[2] + ":" + f[1], f[3]))
    return out


def test_every_line_is_read_as_bashs_parser_reads_it(corpus, tmp_path):
    # bash files a role-suffixed [allow], [conda]... line apart, so the items are
    # compared as a multiset; a NUL bash's `read` drops, and so does the reading
    names = sorted(corpus)
    paths = []
    for n in names:
        (tmp_path / n).write_bytes(corpus[n])
        paths.append(str(tmp_path / n))
    got = _bash_items(paths)
    assert len(got) == len(names)
    bad = []
    for n, b in zip(names, got):
        d = [(s.name, x.norm) for _, s, x in Document.parse(_text(corpus[n])).items()]
        if collections.Counter(b) != collections.Counter(d):
            bad.append(n)
    assert not bad


@pytest.mark.parametrize("line, kind, norm, name, shadowed, comment", [
    ("", Kind.BLANK, "", "", False, ""),
    (" \t\r", Kind.BLANK, "", "", False, ""),
    ("# a note", Kind.COMMENT, "", "", False, "a note"),
    ("x = 1 # a note", Kind.ITEM, "x = 1", "", False, "a note"),
    ("[conda]", Kind.HEADER, "[conda]", "conda", False, ""),
    ("[conda]\r", Kind.HEADER, "[conda]", "conda", False, ""),
    (" [ conda : x-* ] # a note", Kind.HEADER, "[ conda : x-* ]", "conda:x-*", False, "a note"),
    ("\v[conda]\f", Kind.HEADER, "[conda]", "conda", False, ""),
    ("[conda\r:x-1]", Kind.HEADER, "[conda\r:x-1]", "conda:x-1", False, ""),
    ("[conda]x", Kind.ITEM, "[conda]x", "", False, ""),
    ("[co#nda]", Kind.ITEM, "[co", "", False, "nda]"),
    ("[]", Kind.HEADER, "[]", "", False, ""),
    ("[ ]", Kind.HEADER, "[ ]", "", False, ""),
    ("[", Kind.ITEM, "[", "", False, ""),
    ("# [conda:x-1]", Kind.COMMENT, "", "conda:x-1", True, "[conda:x-1]"),
    ("#  [conda] # c", Kind.COMMENT, "", "conda", True, "[conda] # c"),
    ("# []", Kind.COMMENT, "", "", True, "[]"),
    ("#[conda]", Kind.COMMENT, "", "", False, "[conda]"),
    ("#x[conda]", Kind.COMMENT, "", "", False, "x[conda]"),
    ("#\t[conda]", Kind.COMMENT, "", "", False, "[conda]"),
    ("# [conda]x", Kind.COMMENT, "", "", False, "[conda]x"),
    ("# x", Kind.COMMENT, "", "", False, "x"),
    ("a\0b = 1", Kind.ITEM, "ab = 1", "", False, ""),
    ("\u3000[conda]", Kind.ITEM, "\u3000[conda]", "", False, ""),
])
def test_a_line_is_read_as_the_parser_reads_it(line, kind, norm, name, shadowed, comment):
    x = Line.read(line, 7)
    assert (x.text, x.number, x.kind, x.norm, x.name, x.shadowed, x.comment) == (line, 7, kind, norm, name, shadowed, comment)


def test_each_line_knows_its_number_in_the_file_read():
    doc = Document.parse("[a]\n\n# c\nk = v # d\n")
    assert [(x.number, x.kind, x.comment) for x in doc.lines] == [
        (1, Kind.HEADER, ""), (2, Kind.BLANK, ""), (3, Kind.COMMENT, "c"), (4, Kind.ITEM, "d")]


def test_an_empty_header_closes_the_section_above_it():
    # `[]` and `[ ]` are headers to bash (an unknown section "", said and its lines
    # skipped): the lines after one are not the section above's
    doc = Document.parse("[conda]\nprefix = /a\n[]\nbase = host\n[ ]\nx = 1\n# []\ny = 2\n")
    assert [(s.at, s.end, s.name) for s in doc.sections()] == [(-1, 0, ""), (0, 2, "conda"), (2, 4, ""), (4, 8, "")]
    assert [(i, s.at, x.key) for i, s, x in doc.items()] == [(1, 0, "prefix"), (3, 2, "base"), (5, 4, "x"), (7, 4, "y")]
    assert [(s.at, s.name, s.commented) for s in doc.sections(commented=True)][-1] == (6, "", True)
    assert [x.key for i, s, x in doc.items() if s.name == "conda"] == ["prefix"]


def test_a_key_and_a_value_are_the_parsers():
    x = Line.read("  pre fix\t=  /a b  # c", 1)
    assert (x.key, x.value, x.comment) == ("prefix", "/a b", "c")
    assert Line.read("no equals", 1).key == "" and Line.read("[a=b]", 1).key == ""


def test_a_commented_out_header_opens_a_section_to_init_and_not_to_a_launch():
    doc = Document.parse("[a]\nx = 1\n# [b]\ny = 2\n")
    assert [(s.name, s.commented) for s in doc.sections()] == [("", False), ("a", False)]
    assert [(s.name, s.commented) for s in doc.sections(commented=True)] == [("", False), ("a", False), ("b", True)]
    assert [s.name for _, s, _ in doc.items(commented=True)] == ["a", "b"]


def test_a_crlf_line_reads_as_the_lf_one_and_its_text_keeps_the_cr():
    # a CR at a line's end is a trailing blank to the parser
    x = Document.parse("[a]\r\nb = 1 # c\r\n").lines[1]
    assert (x.text, x.norm, x.key, x.value, x.comment) == ("b = 1 # c\r", "b = 1", "b", "1", "c")
