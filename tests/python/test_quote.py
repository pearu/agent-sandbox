"""A word quoted in --init's messages and its --apply lines (text.quote, T88): shlex.quote's
form, or $'...' with its control characters made visible -- the user's ruling on T88's Q1,
which narrows T65's "shlex.quote": shlex.quote leaves a control character as it is, so an
ESC in a path would reach the terminal as an escape sequence."""

import shlex
import subprocess

from agent_sandbox.core import ENC, ERRS
from agent_sandbox.core import text as T
from agent_sandbox import init
from init_harness import Harness, clock, handover

import pytest

PLAIN = ["", "plain", ".readthedocs.io", "a b", "it's", "$HOME", "~home", "#x", "a#b", "[ab]*?", "back\\slash",
         "ü", "\udcff", "\udca0", "!bang", "`cmd`", "a;b|c&d", "(x)", " "]
CONTROL = ["\x1b[31mred", "a\nb", "tab\there", "\x01", "\x00x", "\x7f", "it's\n", "back\\slash\x1b", "\u0085", "\u009b2J",
           "\udc9b2J", "\udc80", "\x1f\udcff", "\x01a", "\x1bf"]


def _bash_reads(quoted, loc):
    """The bytes a bash command line gives for the word QUOTED, in locale LOC."""
    r = subprocess.run(["bash", "-c", 'eval "w=$1"; printf %s "$w"', "_", quoted.encode(ENC, ERRS)],
                       stdout=subprocess.PIPE, env={"PATH": "/usr/bin:/bin", "LC_ALL": loc}, check=True)
    return r.stdout


@pytest.mark.parametrize("word", PLAIN)
def test_a_word_with_no_control_character_is_shlex_quoted(word):
    assert T.quote(word) == shlex.quote(word)


@pytest.mark.parametrize("word", CONTROL)
def test_a_control_character_is_made_visible(word):
    q = T.quote(word)
    assert q.startswith("$'") and q.endswith("'")
    assert not any(c < " " or "\x7f" <= c <= "\x9f" or "\udc80" <= c <= "\udc9f" for c in q)


@pytest.mark.parametrize("loc", ["C", "C.UTF-8"])
@pytest.mark.parametrize("word", PLAIN + CONTROL)
def test_bash_reads_the_quoted_word_as_the_word(word, loc):
    if "\x00" in word:
        pytest.skip("a NUL is no part of a shell word: bash's $'\\x00' ends it")
    assert _bash_reads(T.quote(word), loc) == word.encode(ENC, ERRS)


def test_the_named_escapes():
    assert T.quote("/h/\x1b[31mx") == "$'/h/\\E[31mx'"
    assert T.quote("a\nb's\\") == "$'a\\nb\\'s\\\\'"
    assert T.quote("\u009b") == "$'\\xc2\\x9b'"
    assert T.quote("\udc9b") == "$'\\x9b'"
    assert T.quote("\a\b\t\v\f\r") == "$'\\a\\b\\t\\v\\f\\r'"


def test_an_apply_line_of_safe_characters_is_said_bare(tmp_path, capfd):
    # T88: the --apply lines quote as shlex.quote does -- a host line is bare (it was
    # '.readthedocs.io'); a header, with its brackets, is quoted; and each line, as said,
    # applies as it reads
    hs = Harness(tmp_path, capfd)
    hs.p(".agent-sandbox").write_text("[allow:gh-*]\n.github.io\n")
    st, out = hs.init("github --no-env")
    hs.stop()
    assert st == 0, out
    assert "    agent-sandbox --apply '[allow:gh-*]' .readthedocs.io .readthedocs.org docs.python.org .python.org\n" in out


def test_an_apply_lines_command_name_is_quoted(tmp_path, capfd):
    # T88: the --apply line's command name as text.quote quotes it, as the running role's
    # refusal says it: a path with a space whole
    hs = Harness(tmp_path, capfd)
    hs.p(".agent-sandbox").write_text("[allow:gh-*]\n.github.io\n")
    argv = handover(shlex.split("github --no-env"))
    argv[argv.index("--invoked") + 1] = "/opt/my asb/asb"
    hs.capfd.readouterr()
    st = init.main(argv, environ=hs.environ, cwd=str(hs.proj), clock=clock)
    out, err = hs.capfd.readouterr()
    hs.stop()
    assert st == 0, out + err
    assert "\n    '/opt/my asb/asb' --apply '[allow:gh-*]' .readthedocs.io " in out + err
