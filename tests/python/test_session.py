"""A session of asb --roles (agent_sandbox/roles/session.py, core/external/tmux.py; #317, #320, #355, T106): the line of a role's pane, and the session that a real
tmux makes of it: its windows, its panes, what each shows and runs, and what is asked of one later."""

import os
import shlex
import subprocess

import pytest

from agent_sandbox.core.external.tmux import Tmux
from roles_harness import TMUX, Host, until

SHELL = '; exec "${SHELL:-bash}"'


@pytest.fixture
def h(tmp_path):
    x = Host(tmp_path)
    yield x
    x.end()


# ---- a pane's line (O4, W8) ----


@pytest.mark.parametrize("pane, words, line", [
    ({}, (), "ASB --role a"),
    ({"agent": "plain", "account": "work"}, ("--allow", "x.org"), "ASB --role a --agent plain --account work --allow x.org"),
    ({"account": "-"}, ("--resume",), "ASB --role a --account - --resume"),
    ({"agent": "/x y/plain"}, ("--allow", "a b", ""), "ASB --role a --agent '/x y/plain' --allow 'a b' ''")])
def test_a_panes_line(h, pane, words, line):
    p = h.pane(**pane)
    s = h.session(p, words=words, asb="ASB")
    assert s.line(p, p.account) == line + SHELL
    assert shlex.split(line) == ["ASB", "--role", "a", *(["--agent", p.agent] if p.agent else []), *(["--account", p.account] if p.account else []), *words]


@pytest.mark.parametrize("words, line", [((), "--resume"), (("--resume", "--x"), "--resume --x"), (("--x",), "--x --resume"), (("--serve",), "--serve")])
def test_the_line_run_again_resumes_the_session_once_and_a_served_role_does_it_itself(h, words, line):
    p = h.pane(account="old")
    s = h.session(p, words=words, asb="ASB")
    assert s.line(p, "new", again=True) == "ASB --role a --account new %s" % line + SHELL
    assert s.line(p, "", again=True) == "ASB --role a %s" % line + SHELL
    assert s.served == ("--serve" in words)


# ---- what tmux is asked, and what it makes (O5) ----


def test_tmuxs_words(h):
    h.stand_in()
    t = h.tmux(path=str(h.bin / "tmux"))
    assert t.open("/p", [("a", "LINE A"), ("b", "LINE B")]) == 0
    options = "; set-option -w main-pane-height 50% ; set-option -w pane-border-status top ; set-option -w pane-border-format".split()
    assert h.said == [["new-session", "-d", "-s", "proj", "-n", "a", "-c", "/p", "bash", "-c", "LINE A", *options, " #{@role} ",
                       *"; select-pane -T a ; set-option -p @role a ; split-window -c /p bash -c".split(), "LINE B",
                       *"; select-layout main-horizontal ; select-pane -T b ; set-option -p @role b ; select-window -t =proj:^ ; select-pane -t =proj:^.{top}".split()]]
    (h.home / "tmux.fails").write_text("3")
    assert t.open("/p", [("a", "x")]) == 3


real = pytest.mark.skipif(not TMUX, reason="no tmux")


def asked(h, t, what, *words):
    return subprocess.run([TMUX, what, *words], env=h.env, capture_output=True, text=True, check=True).stdout.splitlines()


def opened(h, roles, line="exec sleep 60", name="proj"):  # wait-ok: ended with the server
    t = h.tmux(name)
    assert not t.there() and t.open(str(h.project), [(r, line) for r in roles]) == 0 and t.there()
    return t


@real
@pytest.mark.parametrize("n, windows", [(1, [1]), (5, [5]), (6, [5, 1]), (11, [5, 5, 1])])
def test_five_panes_to_a_window_the_first_on_top_over_the_whole_width(h, n, windows):
    roles = ["r%d" % i for i in range(1, n + 1)]
    t = opened(h, roles)
    rows = [x.split("|") for x in asked(h, t, "list-panes", "-s", "-t", "=proj", "-F",
                                        "#{window_index}|#{window_name}|#{@role}|#{pane_top}|#{pane_width}|#{window_width}|#{pane_height}|#{window_height}|#{pane_active}|#{window_active}|#{pane_current_path}")]
    assert [r[2] for r in rows] == roles and {r[10] for r in rows} == {str(h.project)}
    by = {}
    for r in rows:
        by.setdefault(r[0], []).append(r)
    assert [len(x) for x in by.values()] == windows
    for w in by.values():
        first, *below = w
        assert {r[1] for r in w} == {first[2]}  # named by its first role
        assert first[4] == first[5] and int(first[3]) <= 1
        assert not below or abs(2 * int(first[6]) - int(first[7])) <= 4  # the borders are of it
        assert len({r[3] for r in below}) <= 1 and all(int(r[3]) > int(first[6]) for r in below)
    assert [r[2] for r in rows if r[8:10] == ["1", "1"]] == ["r1"]
    assert set(asked(h, t, "list-windows", "-t", "=proj", "-F", "#{pane-border-format}|#{pane-border-status}")) == {" #{@role} |top"}


@real
def test_the_users_first_index_and_a_session_whose_name_begins_as_this_one(h):
    (h.home / ".tmux.conf").write_text("set -g base-index 1\nsetw -g pane-base-index 1\n")
    longer = opened(h, ["x"], name="proj2")
    t = h.tmux()
    assert not t.there()  # tmux would take the prefix
    assert t.open(str(h.project), [("a", "exec sleep 60"), ("b", "exec sleep 60")]) == 0  # wait-ok: ended with the server
    assert t.pane("a") and t.pane("b") and not t.pane("x") and longer.pane("x")
    assert asked(h, t, "display-message", "-p", "-t", "=proj:", "#{@role}") == ["a"]


@real
def test_a_pane_by_its_role_what_it_shows_and_runs_and_what_is_typed_there(h):
    t = opened(h, ["a", "a.b", "b"], "echo hello; read x; echo \"$x\" >\"$PWD/typed\"; exec sh")
    a = t.pane("a")
    assert a and t.pane("a.b") not in ("", a) and t.pane("") == t.pane("c") == ""
    until(lambda: "hello" in t.screen(a))
    assert t.type(a, "/clear")
    until(lambda: (h.project / "typed").exists() and (h.project / "typed").read_text() == "/clear\n")
    old = t.pid(a)
    assert os.path.exists("/proc/%s" % old)
    assert t.respawn(a, str(h.home), 'pwd >"$HOME/again"; exec sleep 60')  # wait-ok: ended with the server
    until(lambda: (h.home / "again").exists() and (h.home / "again").read_text() == str(h.home) + "\n")
    assert t.pid(a) != old and t.pane("a") == a and "hello" not in t.screen(a)


@real
def test_of_a_pane_or_a_session_that_is_gone_nothing_is_said_and_nothing_done(h):
    t = opened(h, ["a"])
    assert t.pid("%99") == t.screen("%99") == "" and not t.type("%99", "x") and not t.respawn("%99", "/", "true")
    subprocess.run([TMUX, "kill-session", "-t", "=proj"], env=h.env, check=True)
    assert not t.there() and t.pane("a") == ""


@real
@pytest.mark.parametrize("name", ["-x", "a b", "é", "q'$1"])  # tmux 3.4 (Ubuntu 24.04's) keeps `$x` as `\\$x`, and does not find it: 3.5 does
def test_a_session_of_an_odd_name(h, name):
    assert opened(h, ["a"], name=name).pane("a")


@real
def test_a_pane_that_shows_a_role_shows_it_though_its_program_sets_a_title(h):
    t = opened(h, ["a"], r"printf '\033]2;b\033\\'; echo done; exec sleep 60")  # wait-ok: ended with the server
    until(lambda: "done" in t.screen(t.pane("a")))
    assert t.pane("b") == ""


def test_attach_is_the_terminals(h):
    h.stand_in()
    assert Tmux(str(h.bin / "tmux"), "proj", h.env).attach() == 0 and h.said == [["attach-session", "-t", "=proj"]]
