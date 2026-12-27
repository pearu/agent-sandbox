"""--init of the github and market models, and of two models in one file (T94, group 3): what
a model adds to a file that is there, which roles its lines reach, and the refusals of two
models with one role pattern and of a file an --init before #267 wrote. Each was a bats test
of tests/unit/init-models.bats that started the whole engine. What the engine makes of a
file is asked of the engine itself, by its review and --check (model_texts.Project)."""

import re
import shutil
import subprocess

import pytest

from agent_sandbox.core import read_text
from init_harness import Harness
from model_texts import Project, asb, dot_view, has_section, lacks, says


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def ok(hs, words, **kw):
    """`--init WORDS`, exit 0: what it said."""
    st, out = hs.init(words, **kw)
    assert st == 0, out
    return out


def write(hs, text):
    """The project's file, TEXT, its bytes as they are."""
    hs.p(".agent-sandbox").write_bytes(text.encode())


def refused(hs, words, *said, **kw):
    """`--init WORDS` is refused, saying SAID, exit 1, with the file and .asb/ as they were:
    what it said."""
    before, there = hs.p(".agent-sandbox").read_bytes(), hs.p(".asb").exists()
    st, out = hs.init(words, **kw)
    assert st == 1, out
    says(out, *said)
    assert hs.p(".agent-sandbox").read_bytes() == before and hs.p(".asb").exists() == there
    return out


def reaches(said, path, mode, section):
    """The --check SAID shows PATH with MODE, by the file's [SECTION]."""
    assert re.search(r"^  %s +%s +the working tree +\.agent-sandbox \[%s\]" % (re.escape(path), mode, re.escape(section)), said, re.M), said


# ---- the github model ------------------------------------------------------------------------

@pytest.fixture
def gh(hs):
    """The github model, with the environment DEV, appended to a file of the user's."""
    (hs.h / "envs/dev/conda-meta").mkdir(parents=True)
    write(hs, "[allow]\nexample.org\n")
    said = ok(hs, "github --env %s/envs/dev" % hs.h)
    p = Project(hs, said)
    p.dev = "%s/envs/dev/" % hs.h
    return p


def test_the_github_model_is_appended_to_a_file_once(hs, gh):
    """What was there stays, first; one shared section for all its roles, none for a number;
    the launch lines said; run again, nothing is added."""
    says(gh.said, "--role gh-review-<N> claude", "--role gh-fix-<N> claude")
    assert gh.dot.lines[:2] == ["[allow]", "example.org"]
    for s in ("net:gh-fix-*", "connect:default", "ssh:gh-fix-*"):
        assert has_section(gh.dot, s), s
    assert len(gh.dot.matching(r"^\[connect:gh-\*\]")) == 1
    assert not re.search(r"\[[a-z]+:gh-[a-z]+-[0-9]", gh.dot.text)
    for r in ("gh-review", "gh-triage", "gh-fix"):
        lacks(gh.role(r), "{")
    assert "nothing added to it" in ok(hs, "github --env " + gh.dev[:-1])


def test_the_github_roles_paths(gh):
    """The project and the environment copy-on-write for every role, by the shared section
    alone, so a rebuild in one lands in its own layer; read-write for gh-setup alone; the
    login of ghstack (a token) and the fixer's SSH are commented out."""
    shared = gh.section("connect:gh-*")
    for path in ("project", gh.dev):
        assert shared.matching(r"^%s = copy-on-write( |$)" % re.escape(path)), path
        assert len(gh.dot.matching(r"^%s = read-write" % re.escape(path))) == 1, path
        assert gh.section("connect:gh-setup").matching(r"^%s = read-write( |$)" % re.escape(path)), path
        assert not gh.section("connect:gh-fix-*").matching("^%s *=" % re.escape(path)), path
    assert not gh.dot.matching(r"^\[connect:gh-(review|triage)")
    assert gh.dot.matching(r"^# ~/\.ghstackrc = read-only .") and not gh.dot.matching(r"^~/\.ghstackrc")
    assert gh.dot.matching(r"^# github\.com .") and not gh.dot.matching(r"^github\.com")
    assert "#   asb --apply '[ssh:gh-fix-*]' github.com" in gh.dot.lines


def test_what_the_github_roles_get(hs, gh):
    """By --check, the file approved: a reviewer fetches only and has no SSH; a fixer may push,
    and has SSH once its host is applied, which gives the reviewer none; ghstack's login is
    not bound even when it is there; a launch with no role is admitted."""
    assert "approved." in gh.review
    ssh = r"SSH +only the hosts a launch names with --ssh, through the broker"
    review = gh.check("gh-review-1234")
    says(review, "git transport: fetch only", "briefed from: .asb/roles/gh-review.md")
    (hs.home / ".ghstackrc").write_text("token\n")
    fix = gh.check("gh-fix-1234")
    says(fix, "briefed from: .asb/roles/gh-fix.md")
    lacks(fix, "git transport: fetch only")
    policy = fix[re.search("^Policy:", fix, re.M).start():]  # the table and the binds, not the file shown
    assert "briefed from:" in policy and "ghstackrc" not in policy
    assert re.search(ssh, fix)
    st, out = asb(hs, "--profile", "claude", "--apply", "[ssh:gh-fix-*]", "github.com", stdin="y\n")
    assert st == 0 and re.search(r"added to \[ssh:gh-fix-\*\]: github\.com.*approved\.", out, re.S), out
    gh.checks.clear()
    assert re.search(r"SSH +github\.com \(\.agent-sandbox \[ssh:gh-fix-\*\]\) -- through the broker", gh.check("gh-fix-1234"))
    assert re.search(ssh, gh.check("gh-review-1234"))
    st, out = asb(hs, "--profile", "claude", "--check")
    assert st == 0 and "matches no role section" not in out, out


# ---- the market model --------------------------------------------------------------------------

def test_the_market_model_in_a_repositorys_subdirectory(hs):
    """Written there; git sees the file, yours to commit or not, and nothing of .asb/; the
    repository's own exclude file is not written."""
    sub = hs.p("market")
    sub.mkdir()
    st, out = hs.init("market", cwd=sub)
    assert st == 0, out
    assert (sub / ".agent-sandbox").is_file() and (sub / ".asb/roles/market.md").is_file() and not hs.p(".asb").exists()
    status = subprocess.run(["git", "-C", str(hs.proj), "status", "--porcelain", "--untracked-files=all"], env=hs.environ,
                            capture_output=True, text=True, check=True).stdout
    assert status == "?? market/.agent-sandbox\n"
    exclude = hs.p(".git/info/exclude")
    assert not exclude.exists() or ".asb" not in exclude.read_text()


def test_the_market_model_where_there_is_no_repository(hs):
    """A model that clones is refused there; this one is written, and makes no repository. Its
    roles reach every public host, and have no git and no GPU."""
    shutil.rmtree(hs.p(".git"))
    (hs.h / "envs/an/conda-meta").mkdir(parents=True)
    st, out = hs.init("roles")
    assert st != 0 and re.search(r"model 'roles' clones the project.*is not in one", out, re.S), out
    p = Project(hs, ok(hs, "market --env %s/envs/an" % hs.h))
    says(p.said, "--role market-<N> claude")
    assert p.section("net:market-*").matching(r"^hosts = public( |$)")
    assert p.dot.matching(r"^%s/envs/an/ = copy-on-write( |$)" % re.escape(str(hs.h)))
    lacks(p.role("market"), "{")
    assert not p.p(".git").exists() and read_text(p.p(".asb/.gitignore")) == "*\n"
    says(p.review, "[net:market-*] hosts = public: every public host is reachable")
    says(p.check("market-laptops"), "network: every public host", "git transport: refused", "gpu: off", "briefed from: .asb/roles/market.md")


# ---- two models in one file (#267) ----------------------------------------------------------------

@pytest.mark.parametrize("order", ["github roles", "roles github"])
def test_two_models_in_one_file_keep_each_its_own_policy(hs, order):
    """In either order, with one environment: by --check, each role gets its own model's lines
    and none of the other's; the sections the second adds are marked as its own."""
    (hs.h / "conda/envs/E/conda-meta").mkdir(parents=True)
    stub = hs.bin / "conda-stub"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    env = {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}
    for m in order.split():
        ok(hs, m + (" planner=1 implementer=1 reviewer=1" if m == "roles" else "") + " --env E", extra_env=env)
    p = Project(hs)
    assert "\t@owner = " + order.split()[1] in read_text(p.p(".agent-sandbox")).splitlines()
    assert "approved." in p.review
    review, planner = p.check("gh-review-1"), p.check("planner-1")
    reaches(review, "project", "copy-on-write", "connect:gh-*")
    says(review, "git transport: fetch only")
    lacks(review, "network: retrieve-only")
    assert not re.search(r"^  (\./\.git/|\.asb/coord/) ", review, re.M)  # no history of its own, no roles' file
    reaches(planner, "project", "read-only", "connect:planner-*")
    says(planner, "network: retrieve-only", "git transport: refused")
    for r in ("gh-setup", "setup"):
        reaches(p.check(r), "project", "read-write", "connect:" + r)


COLLIDES = "--init: model '%s' uses role pattern %s, and this .agent-sandbox already has sections for %s (another model, or an earlier --init): two models need distinct role names"


def test_two_models_role_patterns_must_not_overlap(hs, tmp_path):
    """The same pattern, a name the other's glob matches, a glob over the other's name: each is
    refused, naming both, before anything is written. The shipped models are disjoint, and one
    run again only adds."""
    for name, head in (("ghx", "connect:gh-{n}"), ("bot", "connect:gh-review-bot"), ("sup", "connect:supervisor"), ("all", "connect:s-{n}")):
        (tmp_path / "m" / name).mkdir(parents=True)
        (tmp_path / "m" / name / "agent-sandbox").write_text("[%s]\n.asb/x-{n}/ = read-write\n" % head)
    mine = {"models": tmp_path / "m"}
    ok(hs, "github")
    refused(hs, "ghx", COLLIDES % ("ghx", "gh-*", "gh-*"), **mine)
    refused(hs, "bot", COLLIDES % ("bot", "gh-review-bot", "gh-*"), **mine)
    ok(hs, "roles planner=1")
    assert "nothing added to it" in ok(hs, "github")
    assert "added to .agent-sandbox: [connect:planner-2] [serve:planner-2] [connect:planner-3] [serve:planner-3]" in ok(hs, "roles planner=3")
    refused(hs, "sup", COLLIDES % ("sup", "supervisor", "supervisor"), **mine)
    # and the other way round: a glob over a name the file has
    hs.p(".asb/init.models").unlink()
    write(hs, "[connect:s-one]\na/ = read-only\n")
    refused(hs, "all", COLLIDES % ("all", "s-*", "s-one"), **mine)


def test_a_file_from_before_the_record_is_the_models_by_a_role_section_of_its_own(hs):
    """github from before gh-setup: what it lacks is added, its shared section not doubled. A
    file with another's role alone, and no record, is another model's."""
    write(hs, "[connect:gh-*]\nproject = copy-on-write\n[briefing:gh-review-*]\nfile = .asb/roles/gh-review.md\n")
    ok(hs, "github")
    dot = dot_view(read_text(hs.p(".agent-sandbox")))
    assert has_section(dot, "connect:gh-setup") and len(dot.matching(r"^\[connect:gh-\*\]")) == 1
    hs.p(".asb/init.models").unlink()
    write(hs, "[connect:gh-review-bot]\n")
    refused(hs, "github", "uses role pattern gh-*, and this .agent-sandbox already has sections for gh-review-bot")


# ---- a file an --init before #267 wrote: its common sections unsuffixed ------------------------------

OLD = ("agent-sandbox: --init: this .agent-sandbox has unsuffixed what looks like model 'roles''s common sections, as an old --init wrote them: %s. "
       "It reaches every role of every model. If an --init wrote it, remove it (or start from a fresh file) and run --init again, which writes it per "
       "role pattern of the model. If it is yours, move its lines under the roles they are for, such as %s:ROLE], and run --init again\n")


@pytest.mark.parametrize("model", ["roles", "github"])
@pytest.mark.parametrize("text, blocks", [
    ("[connect]\nproject = read-only\n[net]\nretrieve-only = on\n[connect:planner-*]\n.asb/plan/ = read-write\n", "[connect] block at line 1 and [net] block at line 3"),
    # told by a line of the template's, its blanks and its comment aside; commented out too
    ("[connect:planner-*]\n.asb/plan/ = read-write\n[conda]\nprefix   =   /x/env   # the env\n[connect]\n.asb/coord/ = read-only\n# [net]\n# mode = strict\n",
     "[conda] block at line 3, [connect] block at line 5 and [net] block at line 7"),
    # the user's own [conda] beside it is not named
    ("[connect:planner-*]\n.asb/plan/ = read-write\n[conda]\nbase = sandbox\n[connect]\nproject = read-only\n", "[connect] block at line 5"),
    # #523: a CRLF file as its LF twin
    ("[net]\nmode = strict\n[connect:supervisor]\n", "[net] block at line 1"),
    ("[net]\r\nmode = strict\r\n[connect:supervisor]\r\n", "[net] block at line 1"),
])
def test_an_old_common_block_is_refused_by_any_models_init_naming_it(hs, text, blocks, model):
    """The whole of what is said, and nothing made: no .asb/ either."""
    write(hs, text)
    assert refused(hs, model) == OLD % (blocks, blocks.split("]")[0])
    assert not hs.p(".asb").exists()


@pytest.mark.parametrize("beside", ["", "[connect:mine]\ndata/ = read-only\n"])
def test_an_unsuffixed_section_with_no_role_of_a_models_is_yours(hs, beside):
    """Though its line is one of the model's: alone in the file, or beside a role of yours."""
    write(hs, "[net]\nmode = strict\n" + beside)
    ok(hs, "roles")
    assert dot_view(read_text(hs.p(".agent-sandbox"))).lines[:2] == ["[net]", "mode = strict"]


def test_unsuffixed_sections_with_none_of_the_models_lines_are_yours(hs):
    """Beside the model's role sections, its environment under agent-sandbox's own root: --init
    goes on and leaves them, byte for byte."""
    env = {"AGENT_SANDBOX_CONDA_BASE": "sandbox"}
    ok(hs, "roles --env dev", extra_env=env)
    with open(hs.p(".agent-sandbox"), "a") as fh:
        fh.write("\n[conda]\nbase = sandbox\n\n[conda]\nname = x\n")
    before = hs.p(".agent-sandbox").read_bytes()
    assert "nothing added to it" in ok(hs, "roles --env dev", extra_env=env)
    assert hs.p(".agent-sandbox").read_bytes() == before
