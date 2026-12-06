"""--init's parts, one by one (agent_sandbox/init/): the text rules, against bash where
bash defines them; the template's parse and its refusals; the rendering; the static
path check; a link planted while --init runs; the removal of a section; a re-run over a
purpose file the user changed. The whole runs are tests/unit/init-*.bats's, and
scripts/oracle/ compares them with the engine's before."""

import dataclasses
import os
import subprocess
import sys
import types

import pytest

from agent_sandbox import core
from agent_sandbox.core import Refused
from agent_sandbox.init import checks, rerun
from agent_sandbox.core import syntax, text as T
from agent_sandbox.init.render import Renderer
from agent_sandbox.init.template import Template
from agent_sandbox.init.writer import Writer
from conftest import ROOT
from init_harness import ENGINE, Harness


def bash(script, *args):
    return subprocess.run(["bash", "-c", script, "_", *args], stdout=subprocess.PIPE, check=True,
                          env={"PATH": "/usr/bin:/bin"}).stdout.decode()


# ---- the text rules ----

@pytest.mark.parametrize("text", ["", "a", "a\n", "a\nb", "a\n\n", "\n"])
def test_lines_herestring_and_subst_are_the_shells(text):
    # core.lines is a pipe's lines; a here-string's are text.split("\n") and a command
    # substitution's text is text.rstrip("\n"), as the package writes them inline
    loop = 'while IFS= read -r l || [[ -n "$l" ]]; do printf "<%s>" "$l"; done'
    assert "".join("<%s>" % x for x in core.lines(text)) == bash('printf "%s" "$1" | ' + loop, text)
    assert "".join("<%s>" % x for x in text.split("\n")) == bash(loop + ' <<<"$1"', text)
    assert text.rstrip("\n") == bash('x="$(printf "%s" "$1")"; printf "%s" "$x"', text)


@pytest.mark.parametrize("line, want", [
    ("[connect:x]", "[connect:x]"), ("# [conda:a-1]   # c", "[conda:a-1]"), ("[ conda : x ] # c", "[conda:x]"),
    ("  [x]  ", "[x]"), ("#[x]", ""), ("x = 1", ""), ("[]", "[]"), ("[", "")])
def test_header_as_the_parser_reads_it(line, want):
    assert syntax.header(line) == want


@pytest.mark.parametrize("line, want", [
    ("a = 1", "a"), ("  .asb/x/ = rw", ".asb/x/"), ("a b =c", "a b"), ("# a = 1", ""), ("=x", ""), ("host.org", ""),
    ("k=", "k"), ("x\t= y", "x")])
def test_key(line, want):
    assert syntax.key(line) == want


@pytest.mark.parametrize("head, want", [
    ("[connect:planner-{n}]", ("planner", "multi")), ("[briefing:gh-*]  # x", ("gh", "group")),
    ("[agent:supervisor]", ("supervisor", "single")), ("[connect]", (None, None))])
def test_role_of(head, want):
    assert syntax.role_of(head) == want


@pytest.mark.parametrize("name, pat", [("gh-fix-1", "gh-*"), ("gh", "gh-*"), ("a1", "a[0-9]"), ("ab", "a?"),
                                       ("a*", "a\\*"), ("x", "[!a]"), ("a", "[!a]")])
def test_fnmatch_is_bashs(name, pat):
    want = bash('[[ "$1" == $2 ]] && echo y || echo n', name, pat).strip() == "y"
    assert T.fnmatch(name, pat) == want


def test_bash_order_is_an_associative_arrays():
    keys = ["implementer-1", "implementer-2", "implementer-3", "planner-1", "reviewer-12", "gh-fix-3", "a", "b"]
    want = bash('declare -A a; for k in "$@"; do a[$k]=1; done; echo "${!a[@]}"', *keys).split()
    assert T.bash_order(keys) == want


@pytest.mark.parametrize("p", ["a/b", "a/b/", "a", "/", "/a", "roles/", "a//b"])
def test_basename_dirname_are_the_tools(p):
    assert T.basename(p) == bash('basename -- "$1"', p).strip()
    assert T.dirname(p) == bash('dirname -- "$1"', p).strip()


# ---- the template ----

MODEL = """# head comment
#@ setup = setup
[agent]
command = claude

#@ scope = roles
[connect]
project = read-only
# the planners' heading

[connect:planner-{n}]
.asb/plan/planner-{n}/ = read-write
#@own [connect:setup]
#@own project = read-write
#@shared [connect:shared-x]
[briefing:reviewer-*]
file = .asb/roles/reviewer.md
"""


def model(tmp_path, text=MODEL, shared=False):
    p = tmp_path / "agent-sandbox"
    p.write_text(text)
    t = Template("m", str(p), shared)
    t.parse()
    return t


def test_the_template_parsed(tmp_path):
    t = model(tmp_path)
    assert t.pre == ["# head comment"]
    assert t.setup == "setup"
    assert t.roles == ["planner", "setup", "reviewer"]
    assert t.kind == {"planner": "multi", "setup": "single", "reviewer": "multi"}
    assert t.handled == {"planner"}
    assert t.scope_at == 1
    # the comments ending a section introduce the next one: they move with it
    i = t.heads.index("[connect:planner-{n}]")
    assert t.leads[i] == "# the planners' heading\n\n"
    assert t.bodies[i - 1] == "project = read-only\n"


def test_own_and_shared_lines(tmp_path):
    assert "[connect:shared-x]" not in model(tmp_path).heads
    t = model(tmp_path, shared=True)
    assert "[connect:shared-x]" in t.heads and "[connect:setup]" not in t.heads


@pytest.mark.parametrize("text, said", [
    ("#@ scope = all\n[x:a]\n", "--init: model 'm': '#@ scope = all' -- the one scope is 'roles'"),
    ("[x:a-{n}]\n[y:a]\n", "--init: model 'm' uses 'a' both as a numbered role ({n}) and a single one"),
    ("[x]\n", "--init: model 'm' declares no roles (no role-suffixed section in "),
    ("[x:alpha]\n[x:apex-{n}]\n", "--init: roles 'alpha' and 'apex' of model 'm' share the initial A, so their handles would collide; give the roles distinct initials"),
])
def test_the_templates_refusals(tmp_path, text, said):
    with pytest.raises(Refused) as e:
        model(tmp_path, text)
    assert e.value.status == 1 and e.value.messages[0].startswith(said)


@pytest.mark.parametrize("given, want", [(["planner=08"], 8), (["planner=0"], 0)])
def test_a_count_is_decimal(tmp_path, given, want):
    t = model(tmp_path)
    t.counts(given)
    assert t.count["planner"] == want and t.given == {"planner"}


@pytest.mark.parametrize("given, said", [
    (["nobody=1"], "--init: model 'm' has no role 'nobody' (it has: planner setup reviewer)"),
    (["planner=x"], "--init: 'planner=x' -- a count is a number"),
    (["planner=1234567"], "--init: 'planner=1234567' -- a count is a number"),
    (["setup=2"], "--init: 'setup=2' -- a count is a number, 0 or 1 for setup, which is a single role"),
])
def test_the_counts_refusals(tmp_path, given, said):
    t = model(tmp_path)
    with pytest.raises(Refused) as e:
        t.counts(given)
    assert e.value.messages == (said,)


# ---- the rendering ----

def test_render_without_an_environment_comments_the_conda_lines_and_envpath():
    r = Renderer("proj", "/h")
    out = r.section("[conda:x-{n}]", "prefix = {envpath}\n", "x-1", "1", "X1")
    assert out == "# [conda:x-1]\n# prefix = ENVPATH\n"
    out = r.section("[connect:x-{n}]", "{envpath}/ = read-only\n#@ inbox = q\nname = {env} {project} {handle}\n", "x-1", "1", "X1")
    assert out == "[connect:x-1]\n# ENVPATH/ = read-only\nname = ENV proj X1\n"


def test_render_with_an_environment_records_the_base_and_lists_the_editable_sources():
    r = Renderer("proj", "/h", "dev", "/c/envs/dev", "host", ["/h/src/a", "/o/b"])
    out = r.section("[conda:x-{n}]", "prefix = {envpath}\n{editable}/ = read-only\n", "x-1", "1", "X1")
    assert out == "[conda:x-1]\nprefix = /c/envs/dev\nbase = host\n~/src/a/ = read-only\n/o/b/ = read-only\n"


def test_a_glob_sections_context_and_asking_keep_role_for_the_launch():
    r = Renderer("proj", "/h")
    out = r.section("[briefing:planner-*]", "context = .asb/{role}/c\nasking = {role}\nfile = {role}.md\n", "planner")
    assert out == "[briefing:planner-*]\ncontext = .asb/{role}/c\nasking = {role}\nfile = planner.md\n"


# ---- the checks and the writes ----

@pytest.mark.parametrize("make, kind, rel, said", [
    (lambda p: os.symlink("/", p / ".asb"), "d", ".asb/roles", "--init: .asb is a symbolic link, where --init makes a directory"),
    (lambda p: (p / ".asb").write_text(""), "d", ".asb/roles", "--init: .asb is not a directory, which --init makes there"),
    (lambda p: ((p / ".asb").mkdir(), os.symlink("/etc/passwd", p / ".asb/x")), "a", ".asb/x",
     "--init: .asb/x is a symbolic link, a path .agent-sandbox declares under .asb/"),
    (lambda p: ((p / ".asb/f").mkdir(parents=True)), "f", ".asb/f", "--init: .asb/f is not a file, which --init makes there"),
])
def test_static_refuses_a_link_or_the_wrong_kind(tmp_path, make, kind, rel, said):
    make(tmp_path)
    with pytest.raises(Refused) as e:
        checks._static(tmp_path, kind, rel)
    assert e.value.status == 2 and e.value.messages[0].startswith(said)


def test_static_takes_what_is_not_there_yet(tmp_path):
    checks._static(tmp_path, "f", ".asb/roles/x.md")


def test_a_link_planted_while_init_runs_stops_the_write(tmp_path):
    (tmp_path / ".asb").mkdir()
    w = Writer(tmp_path, {})
    w.put(".asb/roles/a.md", "a\n")
    os.rename(tmp_path / ".asb/roles", tmp_path / "moved")
    os.symlink(tmp_path / "moved", tmp_path / ".asb/roles")
    with pytest.raises(Refused) as e:
        w.put(".asb/roles/b.md", "b\n")
    assert e.value.messages == ("--init: .asb/roles became a symbolic link while --init ran: stopped before writing .asb/roles/b.md; remove the link and run --init again",)
    assert not (tmp_path / "moved/b.md").exists()


def test_drop_takes_a_section_with_its_lead_and_an_empty_added_mark():
    class R:
        model = "roles"
        plan = type("P", (), {"rmleft": []})()
    d = rerun.Drop(R())
    d.add("# lead\n[connect:x-2]\n.asb/x/2/ = read-write", "# lead\n")
    head = "# ---- written by asb --init roles ----\n[connect:x-1]\na = 1\n"
    added = "\n# ---- added by asb --init roles ----\n# lead\n[connect:x-2]\n.asb/x/2/ = read-write\n"
    assert d.apply(head + added) == head
    # a comment after it that is not the section's own is the user's: it stays, and its mark
    assert d.apply(head + added + "# mine\n") == head + "\n# ---- added by asb --init roles ----\n# mine\n"
    assert R.plan.rmleft == [".asb/x/2/"]
    # a section of another model's region, or of the user's, stays
    assert d.apply("[connect:x-2]\nb = 1\n") == "[connect:x-2]\nb = 1\n"


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def test_a_re_run_keeps_a_purpose_file_you_changed_and_offers_the_models_text(hs):
    st, _ = hs.init("roles")
    assert st == 0
    f = hs.p(".asb/roles/supervisor.md")
    f.write_text(f.read_text() + "mine\n")
    sums = hs.p(".asb/init.sums").read_text()
    # the model's text changes: the file is kept, the new text goes to .asb/migrate/
    f2 = hs.p(".asb/init.sums")
    f2.write_text(sums.replace(sums.split()[0], "0" * 64, 1))
    st, out = hs.init("roles")
    assert st == 0
    assert "kept .asb/roles/supervisor.md: changed since --init wrote it" in out
    assert f.read_text().endswith("mine\n")


def test_a_re_run_with_nothing_new_says_so_and_writes_nothing(hs):
    st, _ = hs.init("roles")
    assert st == 0
    before = hs.snap()
    st, out = hs.init("roles")
    assert st == 0
    assert "agent-sandbox: .agent-sandbox already has every section for these roles; nothing added to it\n" in out
    assert hs.snap() == before


@pytest.mark.parametrize("name, pat", [("]", "[]]"), ("a", "[!]]"), ("[x", "[x"), ("a]", "a]"), ("-", "[a-]"),
                                       ("b", "[!a-c]"), ("d", "[^a-c]")])
def test_fnmatch_brackets_are_bashs(name, pat):
    want = bash('[[ "$1" == $2 ]] && echo y || echo n', name, pat).strip() == "y"
    assert T.fnmatch(name, pat) == want


@pytest.mark.parametrize("x, t, want", [
    ("a = 1 2 3", "a = {x} {y} {z}", True), ("a = 1 2", "a = {x} {y} {z}", False), ("ab", "a{x}b", False),
    ("a1b2c", "a{x}b{y}c", True), ("a = q", "a = q", True), ("a = qq", "a = {x}q{y}", False)])
def test_an_old_blocks_line_is_like_the_templates_each_placeholder_a_character_or_more(x, t, want):
    assert (rerun._like_re(t).fullmatch(x) is not None) == want


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_an_old_inits_unsuffixed_block_is_found_in_a_crlf_file_as_in_its_lf_twin(hs, eol):
    """#523's reproducer: a CRLF line is read as its LF twin, its header and its lines."""
    text = "[net]\nmode = strict\n[connect:supervisor]\n".replace("\n", eol)
    hs.p(".agent-sandbox").write_bytes(text.encode())
    st, out = hs.init("roles")
    assert st == 1
    assert "remove its unsuffixed [net] block at line 1 (or start from a fresh file)" in out
    assert hs.p(".agent-sandbox").read_bytes() == text.encode()


def test_a_directory_at_agent_sandbox_is_refused_by_the_one_read_before_anything_is_planned(hs):
    """Before T75 the write refused it, as mv did (`mv: cannot overwrite directory`, 1);
    the one read refuses it now, as no regular file (#523 part 3)."""
    hs.p(".agent-sandbox").mkdir()
    st, out = hs.init("github")
    assert st == 2
    assert out == "agent-sandbox: --init: .agent-sandbox is not a regular file (it is a directory): replace it with one, or remove it, and run --init again; nothing was written\n"
    assert not hs.p(".asb").exists()


@pytest.mark.skipif(os.getuid() == 0, reason="root lists a directory whatever its mode")
def test_glob_reads_its_directory_part_literally_where_its_parent_cannot_be_listed(tmp_path):
    # a model under a directory named with [ or *, whose parent may be searched but not
    # listed (mode 0311): the directory is listed as it is, never matched as a pattern
    # (an escaped [ is a pattern again, and its parent would have to be listed)
    for name in ("m[1]", "m*x"):
        (tmp_path / "p" / name / "bin").mkdir(parents=True)
        (tmp_path / "p" / name / "bin" / "tool").write_text("")
    os.chmod(tmp_path / "p", 0o311)
    try:
        for name in ("m[1]", "m*x"):
            d = "%s/p/%s/bin" % (tmp_path, name)
            assert T.glob(d + "/*") == [d + "/tool"]
    finally:
        os.chmod(tmp_path / "p", 0o755)


def test_glob_keeps_its_directory_part_as_given(tmp_path):
    (tmp_path / ".h[x]" / "m").mkdir(parents=True)
    (tmp_path / ".h[x]" / "m" / "a").write_text("")
    (tmp_path / ".h[x]" / "m" / ".dot").write_text("")
    d = "%s//.h[x]//m" % tmp_path
    assert T.glob(d + "/*") == [d + "/a"]


@pytest.mark.parametrize("loc", ["C", "C.UTF-8", "en_US.UTF-8"])
def test_the_models_listed_are_the_engines_list_in_its_order(tmp_path, loc):
    # the engine's _as_models_list: `DIR/*/agent-sandbox` globbed, each a file, its directory's
    # name; the glob sorts the whole path, so `a b`, `a-` and `a` sort so in C, where the names
    # alone sort `a`, `a b`, `a-`
    d = tmp_path / "models"
    for name in ("a", "a b", "a-", "b", ".hidden", "Zed", "\udcff"):
        (d / name).mkdir(parents=True)
        (d / name / "agent-sandbox").write_text("")
    (d / "none").mkdir()
    (d / "adir" / "agent-sandbox").mkdir(parents=True)
    (d / "plain").write_text("")
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "agent-sandbox").write_text("")
    os.symlink(tmp_path / "elsewhere", d / "linked")
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": loc}
    want = subprocess.run(["bash", "-c", 'source "$1"; AGENT_SANDBOX_MODELS_DIR="$2" _as_models_list', "_", ENGINE, str(d)],
                          stdout=subprocess.PIPE, env=env, check=True).stdout
    code = ("import sys, types; sys.path.insert(0, %r); from agent_sandbox import init\n"
            "run = types.SimpleNamespace(h=types.SimpleNamespace(models_dir=%r))\n"
            "sys.stdout.buffer.write(init._models(run).encode('utf-8', 'surrogateescape'))" % (ROOT, str(d)))
    got = subprocess.run([sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, env=env, check=True).stdout
    assert got == want.rstrip(b"\n")
    if loc == "C":
        assert got.startswith(b"Zed a b a- a b ")


def test_no_models_directory_lists_none(tmp_path):
    from agent_sandbox import init
    run = types.SimpleNamespace(h=types.SimpleNamespace(models_dir=str(tmp_path / "none")))
    assert init._models(run) == ""


def test_a_renderer_renders_with_its_own_environment_and_with_env_gives_another():
    # the choice made once, where the renderer is made: None is no environment
    r = Renderer("proj", "/h", "dev", "/c/envs/dev", "host")
    head, body = "[conda:x-{n}]", "prefix = {envpath}\nname = {env}\n"
    assert r.section(head, body, "x-1", "1", "X1") == "[conda:x-1]\nprefix = /c/envs/dev\nbase = host\nname = dev\n"
    none = "# [conda:x-1]\n# prefix = ENVPATH\n# name = ENV\n"
    assert r.with_env(None, None).section(head, body, "x-1", "1", "X1") == none
    assert r.with_env("", "").section(head, body, "x-1", "1", "X1") == none  # as "" was
    assert r.with_env("dev", None).line2(head, "prefix = {envpath}", "x-1", "1", "X1") == "# prefix = ENVPATH"
    assert r.with_env("dev", "@@E@@").line2(head, "prefix = {envpath}", "x-1", "1", "X1") == "prefix = @@E@@"
    assert (r.env, r.envpath) == ("dev", "/c/envs/dev")  # the copy is another renderer
    with pytest.raises(dataclasses.FrozenInstanceError):  # made once its environment is known
        r.envpath = "/other"  # type: ignore[misc]  # the point: it cannot be set
    bare = Renderer("proj", "/h")  # a run with no environment: None, and renders so
    assert bare.env is None and bare.envpath is None
    assert bare.section(head, body, "x-1", "1", "X1") == none


def test_engine_runs_its_queries_in_the_environment_it_is_given(monkeypatch):
    from agent_sandbox.core.external import process
    seen = []
    monkeypatch.setattr(process, "run", lambda argv, env, **kw: seen.append(env) or type("P", (), {"returncode": 0, "stdout": b""})())
    core.Engine("/e", "asb", {"T65_PROBE": "given"}).ask("q")
    core.Engine("/e", "asb", {}).ask("q", env={"T65_PROBE": "added"})
    assert [e.get("T65_PROBE") for e in seen] == ["given", "added"]
