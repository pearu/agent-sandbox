"""What a role is started and watched with (agent_sandbox/launch/told.py, #504, Stage 5a). By clause: W, which line of a key holds; F, the first turn; K, a file that the role keeps; I and S, the inbox and the
summary line. Then over whole inputs made from the tables, held to what is true of any of them, each said without the module's own way."""

import itertools
import os
import subprocess

import pytest

from agent_sandbox.core import policy
from agent_sandbox.launch import told
from agent_sandbox.launch.told import MISSING, NO_PATH, SUMMARY, Kept, Start, Told
from conftest import ROOT
from given_harness import Place


class Lines(Place):
    def told(self, file, *words, role="a", briefing=True, turn="", starts=True, purpose=("%J/.asb/roles/a.md",), **variables):
        """For ROLE under FILE, the project's text, by what the line's WORDS and asb's VARIABLES give each place."""
        each = self.given(file, *words, role=role, purpose=purpose, **variables).each
        return told.told(policy.read(self.filled(file), tuple(self.contracts)).for_role(role), self.of(role), each, briefing, turn, starts)

    def put(self, name, text=b"Go.\n"):
        f = self.project / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(text)
        return f


@pytest.fixture
def p(tmp_path):
    return Lines(tmp_path)


# ---- W: which line of a key holds ----

KEYS = {"start": "briefing", "context": "briefing", "asking": "briefing", "watch": "serve"}


def has(t, key):
    """What T has of KEY, as it is written; "" for nothing."""
    return {"start": t.start.written if t.start else "", "context": t.context.written, "asking": t.asking.written, "watch": t.inbox}[key]


@pytest.mark.parametrize("key", KEYS)
def test_w_the_last_line_that_is_said_for_the_role_holds(p, key):
    s = KEYS[key]
    for file, want in (("[S]\nK = x\n", "x"), ("[S]\nK = x\n[S:a]\nK = y\n", "y"), ("[S:a]\nK = y\n[S]\nK = x\n", "x"), ("[S:a]\nK = y\n[S:b]\nK = x\n", "y"), ("[S:b]\nK = x\n", ""), ("[S:a*]\nK = z\n", "z"), ("[S]\nK = x\nK = y\n", "y"),
                       ("[S]\nK = x\n[S:a]\nK =\n", ""), ("[S:a]\nK =\n[S]\nK = x\n", "x"), ("[S:b]\nK =\n[S]\nK = x\n[S:b]\nK =\n", "x"), ("", "")):
        assert has(p.told(file.replace("S", s).replace("K", key)), key) == want, file


def test_w_the_roles_name_is_filled_in_in_briefing_alone(p):
    t = p.told("[briefing]\nstart = {role}/{role}\ncontext = c-{role}\nasking = {role}\n[serve]\nwatch = {role}.md\n")
    assert (t.start.written, t.context.written, t.asking.written, t.inbox) == ("a/a", "c-a", "a", "{role}.md")


def test_w_with_no_file_there_is_nothing_but_the_summary_line(p):
    assert told.told(None, p.of(), p.given().each, True) == Told(summary=SUMMARY) and told.told(None, p.of(), p.given().each, False) == Told()


# ---- F: the first turn ----

S = "[briefing]\nstart = s\n"


def why(p, text):
    return text.replace("%F", "the file %s/s" % p.project).replace("%P", str(p.project))


@pytest.mark.parametrize("raw, text", [(b"Go.\n", "Go."), (b"Go.", "Go."), (b"\n a\tb\n\n\n", "\n a\tb"), ("h\u00e9\u4e2d\u00a0".encode(), "h\u00e9\u4e2d\u00a0"), ("\u00a0".encode(), "\u00a0"), (b"a\x9bb\xff", "a\udc9bb\udcff"), (b"-p x", "-p x"), (b"x" * 65536, "x" * 65536)])
def test_f2_the_text_is_all_of_the_file_but_the_line_breaks_at_its_end(p, raw, text):
    p.put("s", raw)
    assert p.told(S).start == Start("s", text)


@pytest.mark.parametrize("raw, said", [(b"", "%F is empty"), (b" \t\n ", "%F is empty"), ("\u3000\n".encode(), "%F is empty"), *((b"a" + c + b"b", "%F has control characters; not sending it") for c in (b"\r", b"\x1b[2K", b"\x7f", b"\0", b"\x01")),
                                       (b"x" * 65537, "%F is over 64 KiB; not sending it"), (b"x" * 65536 + b"\n", "%F is over 64 KiB; not sending it"), ("\u00e9".encode() * 40000, "%F is over 64 KiB; not sending it")])
def test_f3_a_text_that_is_not_sent(p, raw, said):
    p.put("s", raw)
    assert p.told(S).start == Start("s", why=why(p, said))


def test_f3_what_is_no_file_of_the_projects(p):
    (p.home / "o/t").write_text("Go.\n")
    for make, said in ((lambda s: None, MISSING), (lambda s: s.symlink_to("gone"), MISSING), (lambda s: s.mkdir(), "%P/s is not a regular file; not reading it"), (os.mkfifo, "%P/s is not a regular file; not reading it"),
                       (lambda s: s.symlink_to(p.home / "o/t"), "%F is " + str(p.home) + "/o/t, not a file in the project; not reading it"), (lambda s: s.symlink_to("/dev/null"), "%F is /dev/null, not a file in the project; not reading it"),
                       (lambda s: s.symlink_to("s"), "%F could not be read: Too many levels of symbolic links")):
        s = p.project / "s"
        make(s)
        assert p.told(S).start == Start("s", why=why(p, said))
        if os.path.lexists(s):
            s.rmdir() if s.is_dir() and not s.is_symlink() else s.unlink()
    p.put("in/t")
    (p.project / "s").symlink_to("in/t")
    assert p.told(S).start == Start("s", "Go.") and p.told("[briefing]\nstart = in/t/x\n").start.why == MISSING


def test_f3_one_that_cannot_be_read(p):
    if os.geteuid() == 0:
        pytest.skip("root reads every file")
    p.put("s").chmod(0)
    assert p.told(S).start.why == why(p, "%F could not be read: Permission denied")


def test_f1_it_is_read_for_a_line_that_starts_a_session_alone(p, monkeypatch):
    """And not with the briefing off, which it goes with: --check says so."""
    p.put("s")
    monkeypatch.setattr(told, "first_turn", lambda *a: pytest.fail("read"))
    assert p.told(S, briefing=False).start == Start("s")
    assert p.told(S, starts=False).start is None and p.told(S, turn="1").start is None and p.told(S, turn="summarize").start is None


@pytest.mark.parametrize("why, said", [
    (NO_PATH, "role 'a': [briefing] start 's' is not a path in the project (relative to it, no '..'). Refusing: fix the line, then asb --trust."),
    (MISSING, "role 'a' starts with the text of 's' ([briefing] start), which does not exist. Refusing rather than starting the role without its first turn: create it, or drop the line, then asb --trust."),
    ("the file /p/s is empty", "[briefing] start: the file /p/s is empty")])
def test_f3_how_a_launch_is_refused(why, said):
    e = told.refusal(Start("s", why=why), "a", "asb")
    assert (e.status, e.messages) == (1, (said,))


# ---- K: a file that the role keeps ----

@pytest.mark.parametrize("key", ["context", "asking"])
def test_k1_it_is_kept_where_the_role_writes_it_through(p, key):
    (p.project / "in").mkdir()
    (p.project / "l-in").symlink_to("in")
    (p.project / "l-file").symlink_to(p.home / "f")
    for written, path in (("c", "c"), ("in/c", "in/c"), ("./in//c", "in/c"), ("no/such", "no/such"), ("l-in/c", "l-in/c"), ("l-file", "l-file"), ("it's $x", "it's $x")):  # a link of its own name is replaced
        assert getattr(p.told("[briefing]\n%s = %s\n" % (key, written)), key) == Kept(written, "%s/%s" % (p.project, path))
    for lines in ("project = read-only\n./in/ = read-write\n", "./in/ = read-write\nproject = copy-on-write\n"):  # by the innermost line, whatever the project is
        assert getattr(p.told("[briefing]\n%s = in/no/c\n[connect]\n%s" % (key, lines)), key) == Kept("in/no/c", "%s/in/no/c" % p.project)


@pytest.mark.parametrize("key", ["context", "asking"])
@pytest.mark.parametrize("written, lines, said", [
    ("../c", "", "[briefing] KEY '../c' is not a path in the project (relative to it, no '..')"), ("~/c", "", "[briefing] KEY '~/c' is not a path in the project (relative to it, no '..')"),
    ("c", "project = read-only", "[briefing] KEY 'c' is in ./, which this role has read-only, not read-write"), ("in/c", "project = copy-on-write", "[briefing] KEY 'in/c' is in in/, which this role has copy-on-write, not read-write"),
    ("in/d/c", "./in/ = own", "[briefing] KEY 'in/d/c' is in in/d/, which this role has own, not read-write"), ("in/c", "./in/c = read-only", "[briefing] KEY 'in/c', which this role has read-only, not read-write"),
    ("in/c", "./in/ = read-write outside:~/o", "[briefing] KEY 'in/c' is in in/, which shows this role 'outside:~/o', not the project's own"), ("l-in/c", "./in/ = copy", "[briefing] KEY 'l-in/c' is in in/, which this role has copy, not read-write"),
    ("l-out/c", "", "[briefing] KEY 'l-out/c' leads to %H/o/c, which is not in the project"), (".", "", "[briefing] KEY '.' leads to %J, which is not in the project"),
    (".agent-sandbox", "", "[briefing] KEY '.agent-sandbox', which this role has read-only, not read-write")])
def test_k2_else_it_is_not_and_why(p, key, written, lines, said):
    (p.project / "in").mkdir()
    (p.project / "l-in").symlink_to("in")
    (p.project / "l-out").symlink_to(p.home / "o")
    got = getattr(p.told("[briefing]\n%s = %s\n[connect]\n%s\n" % (key, written, lines)), key)
    assert got == Kept(written, why=p.filled(said.replace("KEY", key)))


def test_k1_the_context_has_its_level_beside_it_and_the_asking_file_has_none(p):
    t = p.told("[briefing]\ncontext = c\nasking = c\n[connect]\n./c.level = read-only\n")
    assert t.context == Kept("c", why="[briefing] context 'c': 'c.level', which this role has read-only, not read-write") and t.asking.path == "%s/c" % p.project


def test_k1_a_file_that_a_line_gives_by_itself_is_none(p):
    """It is bound by itself: nothing is renamed over it, whatever its directory is."""
    p.put("in/f")
    p.put("in/f.level")
    for key, lines, which in (("context", "./in/ = read-only\n./in/f = read-write\n./in/f.level = read-write\n", "'in/f'"), ("context", "./in/f = read-write\n", "'in/f'"), ("context", "./in/f.level = read-write\n", "'in/f': 'in/f.level'"), ("asking", "./in/f = read-write\n", "'in/f'")):
        k = getattr(p.told("[briefing]\n%s = in/f\n[connect]\n%s" % (key, lines)), key)
        assert k == Kept("in/f", why="[briefing] %s %s, which has a line of its own, and nothing is renamed over such a file" % (key, which))
    assert p.told("[briefing]\nasking = in/f\n[connect]\n./in/f.level = read-write\n").asking.path


def test_k1_a_file_that_the_role_is_briefed_from_is_not_its_to_write(p):
    files = ["%J/.asb/roles/a.md", "%J/.asb/roles/a.addendum.md"]
    for f in files:
        t = p.told("[briefing:a]\ncontext = %s\n" % f.removeprefix("%J/"), purpose=files)
        assert not t.context.path and "read-only, not read-write" in t.context.why


def test_k4_a_declaration_holds_under_native_too(p):
    file = "[briefing]\ncontext = in/c\n[connect]\n./in/ = read-only\n"
    assert p.told(file, "--preset", "native").context.why and p.told(file.replace("./in/", "./x/"), "--preset", "native").context.path


def test_k3_a_turn_that_is_not_the_roles_keeps_no_context(p):
    file = "[briefing]\ncontext = c\nasking = q\n[serve]\nwatch = i\n"
    c, q = Kept("c", "%s/c" % p.project), Kept("q", "%s/q" % p.project)
    for turn, want in ("", (c, q, "i")), ("1", (c, q, "")), ("summarize", (Kept(), q, "")):
        assert p.told(file, turn=turn)[1:4] == want


# ---- I and S ----

def test_i_the_inbox_is_a_path_in_the_project_as_it_is_written(p):
    for w, want in (("i.md", "i.md"), ("./a//i", "./a//i"), ("..i", "..i"), ("../i", ""), ("a/../i", ""), ("/i", ""), ("~/i", ""), ("~", "")):
        assert p.told("[serve]\nwatch = %s\n" % w).inbox == want


# ---- over whole inputs ----

FORMS = ["f", "in/f", "in/deep/f", "./in/../in/f", "../f", "..", ".", "/f", "~/f", "~x/f", "in/f/", "l-in/f", "l-out/f", "l-file", "gone/f", "..f", ".agent-sandbox", ".asb/roles/a.md", "{role}", "a b", "in//f"]
PLACES = ["", "project = read-only", "project = copy-on-write", "./in/ = read-only", "./in/ = own", "./in/ = read-write", "./in/ = read-write outside:~/o", "./in/deep/ = read-write", "./in/f = read-only", "./in/f.level = own", "./in/deep/f = copy", "./f = read-write", "./f = read-only"]


@pytest.fixture(scope="module")
def host(tmp_path_factory):
    p = Lines(tmp_path_factory.mktemp("told"))
    for f in ("f", "in/f", "in/deep/f", "a", ".asb/roles/a.md"):
        p.put(f, b"text of " + f.encode() + b"\n")
    (p.project / "l-in").symlink_to("in")
    (p.project / "l-out").symlink_to(p.home / "o")
    (p.home / "o/f").write_text("outside\n")
    (p.project / "l-file").symlink_to(p.home / "o/f")
    return p


def walked(p, each, file):
    """What is given at the first place that is met on the way up from FILE."""
    while file != str(p.project):
        if file in each:
            return each[file]
        file = os.path.dirname(file)
    return each["project"]


def test_a_file_is_kept_only_where_each_place_that_it_has_is_the_projects_own_and_read_write(host):
    named = none = 0
    for form, places, preset in itertools.product(FORMS, [*itertools.combinations(PLACES, 1), *itertools.combinations(PLACES[1:], 2)], ("inherit", "native")):
        file = "[briefing:a]\ncontext = %s\nasking = %s\n[connect]\n%s\n" % (form, form, "\n".join(places))
        purpose = ["%J/.asb/roles/a.md"]
        each = host.given(file, "--preset", preset, purpose=purpose).each
        t = host.told(file, "--preset", preset, purpose=purpose)
        for got, ends in (t.context, ("", ".level")), (t.asking, ("",)):
            assert bool(got.path) != bool(got.why)
            named, none = named + bool(got.path), none + bool(got.why)
            if not got.path:
                continue
            assert got.path.startswith(str(host.project) + "/") and "/../" not in got.path + "/"
            real = os.path.realpath(os.path.dirname(got.path)) + "/" + os.path.basename(got.path)
            assert real.startswith(str(host.project) + "/")
            for f in itertools.product((got.path, real), ends):
                g = walked(host, each, "".join(f))
                assert g.mode == "read-write" and g.source is None and "".join(f) not in each, (file, preset)
            if preset != "native":
                assert os.path.relpath(real, host.project) not in (".agent-sandbox", ".asb/roles/a.md")
    assert named > 500 and none > 500


def test_the_first_turn_is_the_whole_text_of_one_file_in_the_project_or_nothing(host):
    sent = 0
    for form in FORMS:
        s = host.told("[briefing:a]\nstart = %s\n" % form, purpose=["%J/.asb/roles/a.md"]).start
        assert bool(s.text) != bool(s.why)
        if s.text:
            sent += 1
            real = os.path.realpath(host.project / s.written)
            assert real.startswith(str(host.project) + "/") and s.text == open(real, encoding="utf-8").read().rstrip("\n")
    assert sent >= 6


def test_about_the_limit_a_text_is_sent_whole_or_not_at_all(host):
    f = host.project / "long"
    for letter, n in itertools.product("x\u00e9\u4e2d\U0001f642", range(65530, 65542)):
        size = len(letter.encode())
        raw = (letter * (n // size)).encode() + b"y" * (n % size)
        f.write_bytes(raw)
        s = told.first_turn(str(host.project), "long")
        assert s.text.encode() == (raw if n <= 65536 else b"") and bool(s.why) == (n > 65536)


def test_a_line_for_another_role_changes_nothing(host):
    mine = "[briefing:a]\nstart = f\ncontext = in/f\nasking = a\n[serve:a]\nwatch = f\n"
    want = host.told(mine)
    for section, key, value, glob in itertools.product(("briefing", "serve"), ("start", "context", "asking", "watch", "prompt"), ("in/f", ""), ("b", "b*", "[!a]", "aa", "?a")):
        if (key in ("watch", "prompt")) == (section == "serve"):
            other = "[%s:%s]\n%s = %s\n" % (section, glob, key, value)
            assert host.told(mine + other) == host.told(other + mine) == want, other


# ---- what --serve's prompt may be: bash's own rule, until Stage 6 ----

def test_a_prompt_of_serves_is_judged_as_a_first_turn_is(p, tmp_path):
    """transitional: 6. By the loop's `_as_serve_text`, over the same files: the text is the same, or neither has one. But for the two that are named: where a text is over 64 KiB, bash counts its letters, and
    not the line breaks at its end; and it leaves out a NUL."""
    (p.home / "o/t").write_text("Go.\n")
    texts = [b"Go.\n", b"Go.", b"\n a\tb\n\n", "h\u00e9\u4e2d".encode(), b"-n", b"", b" \t\n ", "\u3000".encode(), b"a\rb", b"a\x1bb", b"a\x7fb", b"x" * 65536, b"x" * 65537]
    other = [b"a\0b", b"x" * 65536 + b"\n", "\u00e9".encode() * 40000]
    for i, raw in enumerate([*texts, *other]):
        p.put("t%02d" % i, raw)
    links = {"l-in": "in/t", "l-out": p.home / "o/t", "l-gone": "gone", "l-dev": "/dev/null", "l-self": "l-self"}
    for name, to in links.items():
        (p.project / name).symlink_to(to)
    p.put("in/t")
    os.mkfifo(p.project / "fifo")
    names = sorted(n for n in os.listdir(p.project) if n[0] in "tl" or n in ("in", "fifo"))
    script = 'source "$1"; for f in "${@:3}"; do _as_serve_text "$2" "$2/$f" 2>/dev/null; printf "%s\\0%s\\0" "" "$?"; done'
    out = subprocess.run(["bash", "-c", script, "_", os.path.join(ROOT, "agent-sandbox"), str(p.project), *names], capture_output=True, check=True, env={"HOME": str(p.home), "PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8"}).stdout.split(b"\0")
    of_bash = {n: os.fsdecode(text) if rc == b"0" else None for n, text, rc in zip(names, out[::2], out[1::2], strict=False)}
    of_ours = {n: told.first_turn(str(p.project), n).text or None for n in names}
    assert len(names) > 20 and [n for n in names if of_bash[n] != of_ours[n]] == ["t%02d" % i for i in range(len(texts), len(texts) + len(other))]
