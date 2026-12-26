"""--init's environment (T94, group 4): what --env writes and clones, on a first run and on a
file written without one; the environment's directory in each clone, when the project
tracks its name or a clone's was moved (#389); an environment that is not built yet. Each was
a bats test of tests/unit/init-env.bats, init-roles.bats or init-models.bats that started the
whole engine for every run. Two refusals are the engine's own, of the flags it parses: asb
itself is asked (model_texts.asb)."""

import collections
import os
import re
import shlex
import shutil
import subprocess

import pytest

from agent_sandbox.core.document import Document
from init_harness import Harness
from model_texts import Project, asb, has_lines, has_section, lacks, says

MSG = "agent-sandbox: --init: "


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


class Conda:
    """A conda base with the environment `dev` built, `bare` a directory with nothing in it, and
    a conda that notes what it is asked and makes the prefix."""

    def __init__(self, hs):
        self.hs, self.base, self.log = hs, hs.h / "conda", hs.h / "conda.log"
        (self.base / "envs/dev/conda-meta").mkdir(parents=True)
        stub = hs.bin / "conda-stub"
        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >>"$CONDA_LOG"\n'
                        'while [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
        stub.chmod(0o755)
        self.vars = {"MAMBA_ROOT_PREFIX": str(self.base), "CONDA_EXE": str(stub), "CONDA_LOG": str(self.log)}

    def prefix(self, name="dev"):
        return "%s/envs/%s" % (self.base, name)

    def clone(self, rel, name="dev"):
        """What conda is asked for a clone of NAME at the project's REL."""
        return "create -q -y --clone %s -p %s/%s" % (name, self.hs.proj, rel)

    def asked(self):
        """What conda was asked since the last time, sorted."""
        got = sorted(self.log.read_text().splitlines()) if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return got


@pytest.fixture
def conda(hs):
    return Conda(hs)


@pytest.fixture
def pr(hs):
    """The project, read as model_texts does."""
    return Project(hs)


def ok(hs, words, conda=None):
    """`--init WORDS`, exit 0: what it said."""
    st, out = hs.init(words, conda.vars if conda else None)
    assert st == 0, out
    return out


def tree_of(path):
    """Everything under PATH but .git/: a link's target, a file's bytes, a directory."""
    out = {}
    for d, dirs, files in os.walk(path):
        dirs[:] = [x for x in dirs if os.path.join(d, x) != os.path.join(path, ".git")]
        for x in dirs + files:
            p = os.path.join(d, x)
            if os.path.islink(p):
                out[p] = os.readlink(p)
            elif os.path.isdir(p):
                out[p] = None
            else:
                with open(p, "rb") as fh:
                    out[p] = fh.read()
    return out


def refused(hs, words, *said, conda=None, status=2):
    """`--init WORDS` is refused, saying SAID, with nothing in the project changed."""
    before = tree_of(hs.proj)
    st, out = hs.init(words, conda.vars if conda else None)
    assert st == status, out
    says(out, *said)
    assert tree_of(hs.proj) == before


def tracks(hs, *names):
    """The project's files NAMES, committed."""
    for x in names:
        hs.p(x).parent.mkdir(exist_ok=True)
        if not hs.p(x).is_symlink():
            hs.p(x).write_text("SECRET=1\n")
    for args in (["add", *names], ["commit", "-q", "-m", "env"]):
        subprocess.run(["git", "-C", str(hs.proj), *args], check=True, env=hs.environ)


def fresh(hs):
    """The project as before its first --init."""
    hs.p(".agent-sandbox").unlink()
    shutil.rmtree(hs.p(".asb"))


def contents(pr):
    """.agent-sandbox, its order aside: each section's items, and every line, comments and
    headers too."""
    text = pr.p(".agent-sandbox").read_text()
    return collections.Counter((s.name, x.norm) for s, x in Document.parse(text).items()), collections.Counter(pr.dot.lines)


def implementers(pr):
    """The numbers of the Implementers the file has a section of, commented-out headers and all."""
    return sorted({int(m[1]) for m in re.finditer(r"implementer-([0-9]*)\]", pr.dot.text)})


def added(conda, words="--env dev"):
    return MSG + "added to .agent-sandbox, for %s (%s), the environment's line" % (words, conda.prefix(words.split()[1]))


# ---- --env, on a first run and on a file written without one -------------------------------------

def test_env_writes_the_conda_sections_and_clones_it_for_each_implementer(hs, conda, pr):
    ok(hs, "roles planner=1 implementer=2 reviewer=1 --env dev", conda)
    assert has_section(pr.dot, "conda:implementer-2")
    assert pr.section("conda:planner-*").matching("^prefix = %s " % re.escape(conda.prefix()))
    assert conda.asked() == [conda.clone(".asb/impl/1/.env"), conda.clone(".asb/impl/2/.env")]


@pytest.mark.parametrize("count", ["", "implementer=2 "])
def test_env_on_a_file_without_one_gives_what_a_first_env_gives(hs, conda, pr, count):
    """The setup role asks for that run; it makes every Implementer the file has its
    environment, a count given or not, and the file has a first --env's items and comments,
    the new sections at its end."""
    ok(hs, "roles implementer=2 --no-env", conda)
    says(pr.role("setup"), "run on the host `asb --init roles --env NAME` (NAME a", "asb --role setup --shutdown")
    both = [conda.clone(".asb/impl/1/.env"), conda.clone(".asb/impl/2/.env")]
    says(ok(hs, "roles %s--env dev" % count, conda), added(conda))
    assert conda.asked() == both
    has_lines(pr.section("conda:implementer-2"), "prefix = .asb/impl/2/.env")
    later = contents(pr)
    fresh(hs)
    ok(hs, "roles implementer=2 --env dev", conda)
    assert conda.asked() == both and contents(pr) == later


def test_env_makes_no_instance_the_file_lacks_and_a_count_does(hs, conda, pr):
    """An Implementer removed by hand and one a comment names are not made, nor cloned for; a
    count sets the role to 1..N, the gap filled and its old clone out of the way; 0 removes
    every one."""
    ok(hs, "roles implementer=3 --no-env", conda)
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    a, b = text.index("[connect:implementer-2]"), text.index("[connect:implementer-3]")
    df.write_text(text[:a] + text[b:] + "# [connect:implementer-7]   # a note of mine\n")
    assert implementers(pr) == [1, 3, 7]
    ok(hs, "roles --env dev", conda)
    assert implementers(pr) == [1, 3, 7] and not hs.p(".asb/impl/7").exists()
    assert has_section(pr.dot, "conda:implementer-3") and len(pr.dot.matching(r"^\[connect:implementer-[0-9]")) == 2
    assert conda.asked() == [conda.clone(".asb/impl/1/.env"), conda.clone(".asb/impl/3/.env")]
    says(ok(hs, "roles implementer=4 --env dev", conda),
         MSG + "implementer-2 is added again: the clone it had before it was removed is moved to .asb/backup/implementer-2-20260101T000000Z/ -- ")
    assert has_section(pr.dot, "connect:implementer-2") and has_section(pr.dot, "connect:implementer-4")
    ok(hs, "roles implementer=0 --env dev", conda)
    assert pr.dot.matching(r"implementer-[0-9]*\]") == ["# [connect:implementer-7]   # a note of mine"]


def test_another_models_environment_says_nothing_of_the_roles_models(hs, conda, pr):
    ok(hs, "roles --no-env", conda)
    lacks(ok(hs, "github --env dev", conda), "stale", "[conda:planner-*]")
    lacks(pr.dot, "conda:planner")


def test_env_is_written_into_the_file_that_is_there(hs, conda, pr):
    """Its mode kept; through no link a role left beside it; a final newline where it had none."""
    ok(hs, "github --no-env")
    df, target = hs.p(".agent-sandbox"), hs.h / "target"
    df.write_text(df.read_text().removesuffix("\n"))
    df.chmod(0o600)
    target.write_text("elsewhere\n")
    hs.p(".agent-sandbox.init-new").symlink_to(target)
    says(ok(hs, "github --env dev", conda), added(conda))
    assert target.read_text() == "elsewhere\n" and df.stat().st_mode & 0o7777 == 0o600
    assert df.read_bytes().endswith(b"\n")
    assert pr.section("conda:gh-*").matching("^prefix = %s " % re.escape(conda.prefix()))


def test_env_on_a_file_with_no_record_adds_its_lines(hs, conda):
    """With .asb/init.models gone the sections are the model's by their names; no mark says so."""
    ok(hs, "github --no-env")
    lacks(hs.p(".agent-sandbox").read_text(), "# ---- written by asb --init")
    hs.p(".asb/init.models").unlink()
    says(ok(hs, "github --env dev", conda), added(conda))


def test_env_other_than_the_files_is_refused(hs, conda):
    ok(hs, "github --env dev", conda)
    refused(hs, "github --env other",
            MSG + ".agent-sandbox's [conda:gh-*] has 'prefix = %s', another environment than --env other (%s): --init never rewrites an environment's prefix"
            % (conda.prefix(), conda.prefix("other")), conda=conda, status=1)
    assert not os.path.exists(conda.prefix("other"))


# ---- the environment's directory in each clone (#389) --------------------------------------------

def built_at(rel, inst, dirname):
    return (MSG + "--env-dir %s: %s's environment is built at %s, a name .agent-sandbox has for it, and --init never moves an environment"
            " -- run it without --env-dir (each clone keeps its name), or move that environment and its lines yourself first" % (dirname, inst, rel))


def test_a_name_the_project_tracks_is_refused_and_a_free_one_named(hs, conda):
    said = ("the project tracks %s, where --init makes implementer-1's environment (.asb/impl/1/%s): run --init again with --env-dir OTHER, "
            "a name the project does not track (e.g. --env-dir %s); nothing was written")
    tracks(hs, ".env")
    refused(hs, "roles --env dev", MSG + said % (".env", ".env", "_env"), conda=conda)
    tracks(hs, "_env/file")
    refused(hs, "roles --env dev", MSG + said % (".env", ".env", ".env-asb"), conda=conda)
    refused(hs, "roles --env dev --env-dir _env", MSG + said % ("_env", "_env", ".env-asb"), conda=conda)
    assert conda.asked() == []


def test_env_dir_renames_the_clones_environment_where_none_is_built(hs, conda, pr):
    """The project tracks .env and its file has no environment: --env-dir renames the comment
    that names it, and is the name in the lines added, in every text and at the next run.
    The project's own .env stays in the clone. Once one is built there, no other name."""
    tracks(hs, ".env")
    ok(hs, "roles --no-env")
    lacks(pr.dot, "prefix = .asb")
    refused(hs, "roles --env dev", MSG + "the project tracks .env, where --init makes implementer-1's environment", conda=conda)
    says(ok(hs, "roles --env dev --env-dir _env", conda), added(conda),
         MSG + "renamed in .agent-sandbox the environment's directory of implementer-1 to _env (--env-dir; none was built at the old name)\n")
    has_lines(pr.section("conda:implementer-1"), "prefix = .asb/impl/1/_env")
    assert pr.dot.matching(r"^\.asb/impl/1/ = read-write .*# its clone's tree, with its _env$")
    lacks(pr.dot, "impl/1/.env", "with its .env")
    assert hs.p(".asb/impl/1/_env/conda-meta").is_dir() and hs.p(".asb/impl/1/.env").read_text() == "SECRET=1\n"
    says(pr.role("implementer-1"), "conda env update -p .asb/impl/1/_env -f environment.yml --prune")
    says(pr.role("reviewer-1"), ".asb/impl/N/_env/bin/...")
    ok(hs, "roles implementer=2 --env dev", conda)
    has_lines(pr.section("conda:implementer-2"), "prefix = .asb/impl/2/_env")
    assert hs.p(".asb/impl/2/_env/conda-meta").is_dir()
    shutil.rmtree(hs.p(".asb/impl/1/_env"))
    refused(hs, "roles --env dev --env-dir other", built_at(".asb/impl/2/_env", "implementer-2", "other"), conda=conda)


@pytest.mark.parametrize("words", ["", " --env dev"])
def test_each_clone_keeps_the_environment_directory_its_line_names(hs, conda, pr, words):
    """Implementer-2's moved to venv with its line: it is made there again, --env given or not
    (then from the prefix the file has, #427).
    Each Implementer's text has its own name; a Reviewer's, of every clone, the one they
    share, and ENVDIR when they differ."""
    ok(hs, "roles implementer=2 reviewer=2 --env dev", conda)
    for n in (1, 2):
        says(pr.role("reviewer-%d" % n), ".asb/impl/N/.env/bin/...")
    pr.edit(".agent-sandbox", lambda t: t.replace("prefix = .asb/impl/2/.env", "prefix = .asb/impl/2/venv"))
    shutil.rmtree(hs.p(".asb/impl/2/.env"))
    conda.asked()
    ok(hs, "roles implementer=2 reviewer=2" + words, conda)
    assert conda.asked() == [conda.clone(".asb/impl/2/venv", "dev" if words else conda.prefix())]
    has_lines(pr.section("conda:implementer-1"), "prefix = .asb/impl/1/.env")
    has_lines(pr.section("conda:implementer-2"), "prefix = .asb/impl/2/venv")
    says(pr.role("implementer-1"), "conda env update -p .asb/impl/1/.env -f")
    says(pr.role("implementer-2"), "conda env update -p .asb/impl/2/venv -f")
    for n in (1, 2):
        says(pr.role("reviewer-%d" % n), ".asb/impl/N/ENVDIR/bin/...")
        lacks(pr.role("reviewer-%d" % n), "venv")
    refused(hs, "roles --env dev --env-dir _env", built_at(".asb/impl/1/.env", "implementer-1", "_env"), conda=conda)


def test_of_an_old_line_commented_out_and_a_new_one_the_new_is_the_name(hs, conda, pr):
    """Nothing is made at the old name, and no line is written. --env-dir is refused while an
    environment is at either."""
    ok(hs, "roles --env dev", conda)
    pr.edit(".agent-sandbox", lambda t: re.sub(r"(?m)^\s*prefix = \.asb/impl/1/\.env(.*)$",
                                               r"# prefix = .asb/impl/1/.env\1\nprefix = .asb/impl/1/venv", t))
    old, new = hs.p(".asb/impl/1/.env"), hs.p(".asb/impl/1/venv")
    old.rename(new)
    conda.asked()
    ok(hs, "roles --env dev", conda)
    sec = pr.section("conda:implementer-1")
    assert sec.matching(r"^# prefix = \.asb/impl/1/\.env") and pr.dot.matching(r"^prefix = \.asb/impl/1/") == ["prefix = .asb/impl/1/venv"]
    assert not old.exists() and conda.asked() == []
    says(pr.role("implementer-1"), "conda env update -p .asb/impl/1/venv -f")
    refused(hs, "roles --env-dir _env", built_at(".asb/impl/1/venv", "implementer-1", "_env"), conda=conda)
    new.rename(old)
    refused(hs, "roles --env-dir _env", built_at(".asb/impl/1/.env", "implementer-1", "_env"), conda=conda)


NOT_A_NAME = MSG + "--env-dir '%s': a directory name -- letters, digits, '.', '_' and '-', not '.', '..' or '.git'\n"


@pytest.mark.parametrize("name", ["a/b", "/abs", ".", "..", ".git", "", "a b", "x#y"])
def test_env_dir_takes_one_directory_name(hs, name):
    refused(hs, "roles --env-dir %s" % shlex.quote(name), NOT_A_NAME % name)


@pytest.mark.parametrize("name", ["", "a/b c#d"])
def test_the_engine_hands_over_the_name_env_dir_was_given(hs, name):
    """Whole, and an empty one as a name, not as none given."""
    before = tree_of(hs.proj)
    st, out = asb(hs, "--init", "roles", "--env-dir", name)
    assert st == 2 and out.endswith("\n" + NOT_A_NAME % name), out
    assert tree_of(hs.proj) == before


def test_env_dir_where_no_environment_is_cloned_is_refused(hs, conda):
    refused(hs, "github --env-dir foo", MSG + "--env-dir: model 'github' has no clone environments to name\n")
    refused(hs, "roles --shared-env dev --env-dir _env",
            MSG + "--env-dir with --shared-env: a shared environment is not cloned, so the clones have no environment directory to name\n", conda=conda)


@pytest.mark.parametrize("words, said", [
    ("--env-dir", "--env-dir needs a directory name, e.g. --env-dir _env"),
    ("--env dev --conda-base", "--conda-base needs a base: host or sandbox"),
    *(("--no-env " + x, "--no-env asks for no environment, and --env, --shared-env or --conda-base gives one: one or the other")
      for x in ("--env dev", "--shared-env dev", "--conda-base sandbox"))])
def test_the_engine_refuses_what_its_flags_cannot_mean(hs, words, said):
    before = tree_of(hs.proj)
    assert asb(hs, "--init", "roles", *words.split()) == (2, MSG + said + "\n")
    assert tree_of(hs.proj) == before


# ---- paths and links of the user's (#389) ----------------------------------------------------------

def test_env_through_a_link_of_the_users_in_the_project(hs, conda):
    """Outside .asb/ a link is the user's, the environment's or a directory's above it: no
    refusal, and the file has the path as given."""
    (hs.h / "disk/envs/dev/conda-meta").mkdir(parents=True)
    hs.p("venv").symlink_to(hs.h / "disk/envs/dev")
    hs.p("envs").symlink_to(hs.h / "disk/envs")
    for words, path in (("roles", "venv"), ("github", "envs/dev")):
        ok(hs, "%s --env ./%s" % (words, path), conda)
        says(hs.p(".agent-sandbox").read_text(), "prefix = %s/%s " % (hs.proj, path))
        fresh(hs)


@pytest.mark.parametrize("link", [False, True])
def test_a_tracked_env_is_nothing_to_a_run_with_no_environment(hs, pr, link):
    """A file, or a symbolic link: each clone has it as the project does, everything else is
    written, and a run again is no refusal."""
    if link:
        hs.p(".env").symlink_to(".env.dev")
        tracks(hs, ".env.dev", ".env")
    else:
        tracks(hs, ".env")
    ok(hs, "roles implementer=2 --no-env")
    lacks(pr.dot, "prefix = .asb")
    for n in (1, 2):
        env = hs.p(".asb/impl/%d/.env" % n)
        assert env.is_symlink() == link and env.read_text() == "SECRET=1\n"
    for x in (".gitignore", "coord/COORDINATION.md", "coord/to/implementer-2.md"):
        assert hs.p(".asb/" + x).is_file(), x
    assert os.access(hs.p(".asb/bin/inbox-wait"), os.X_OK) and hs.p(".asb/handoff/implementer-2").is_dir()
    ok(hs, "roles implementer=2")


def test_a_link_of_the_users_in_a_clone_is_nothing_to_a_run_with_no_environment(hs):
    ok(hs, "roles --no-env")
    hs.p(".asb/impl/1/.env").symlink_to(".env.example")
    ok(hs, "roles implementer=2")
    assert os.readlink(hs.p(".asb/impl/1/.env")) == ".env.example" and hs.p(".asb/impl/2").is_dir()


# ---- an environment not built yet, or none ----------------------------------------------------------

def test_the_roles_environment_not_built_yet(hs, conda):
    """Its prefix made, empty; the setup role builds it; the project is cloned, and the
    environment once it is built."""
    said, p = ok(hs, "roles --env new", conda), conda.prefix("new")
    assert os.listdir(p) == []
    says(said, MSG + "environment new is not built yet (created empty at %s): agent-sandbox --role setup claude builds it\n" % p,
         MSG + "no environment for implementer-1 yet: new is not built, so there is nothing to clone into .asb/impl/1/.env; "
         "once agent-sandbox --role setup claude has built it, run --init again and it clones it\n")
    assert conda.asked() == [] and not hs.p(".asb/impl/1/.env").exists() and hs.p(".asb/impl/1/.git").is_file()
    os.mkdir(p + "/conda-meta")
    ok(hs, "roles --env new", conda)
    assert conda.asked() == [conda.clone(".asb/impl/1/.env", "new")]


def test_the_github_environment_not_built_yet(hs, conda, pr):
    """gh-setup builds it: by --check it has the project and the prefix read-write, fetches
    only and pushes nothing. Run again, the empty prefix is accepted still."""
    said, p = ok(hs, "github --env new", conda), conda.prefix("new")
    assert os.listdir(p) == []
    not_built = MSG + "environment new is not built yet (%s at %s): agent-sandbox --role gh-setup claude builds it\n"
    says(said, not_built % ("created empty", p))
    mine = pr.section("connect:gh-setup")
    assert mine.matching("^project = read-write") and mine.matching("^%s/ = read-write" % re.escape(p))
    assert pr.section("net:gh-setup").matching("^retrieve-only = on")
    lacks(pr.dot, "#@")
    says(ok(hs, "github --env new", conda), not_built % ("empty", p))
    assert pr.review
    has = pr.check("gh-setup")
    for path, mode, source, sec in (("project", "read-write", "the working tree", "connect"), (p + "/", "read-write", "the same path", "connect"),
                                    ("gh", "own", "native", "connect")):
        assert re.search(r"^  %s +%s +%s +\.agent-sandbox \[%s:gh-setup\]" % (re.escape(path), mode, source, sec), has, re.M), has
    says(has, "network: retrieve-only", "git transport: refused", "briefed from: .asb/roles/gh-setup.md")


ALL, READERS = ("gh-setup", "gh-review", "gh-triage", "gh-fix"), ("gh-review", "gh-triage", "gh-fix")
GITHUB_SAYS = [
    # the environment, who builds it and what each role reads of the build
    (("gh-setup",), "The environment's prefix, `{p}`, read-write"),
    (("gh-setup",), "What you cannot retrieve"),
    (("gh-setup",), "`~/git/<org>/<repo>/ = copy-on-write` under `[connect:gh-*]`"),
    (("gh-setup",), "build_env.sh"),
    (("gh-setup",), "**Last, readiness.**"),
    (("gh-setup",), "under `## Readiness`"),
    (("gh-review",), ".asb/build_env.sh rebuild"),
    (("gh-review",), "is never restated"),
    (READERS, "1. Check the build: `{p}` has `conda-meta/`"),
    (READERS, "`## Readiness` section names a host-side"),
    # main moved under the layer: each re-syncs at its start, the fixer rebases its branch,
    # the reviewer applies the diff again, the triager resets
    (READERS, "the ones you touched keep your versions. Re-sync before anything"),
    (("gh-fix",), "`git reset --hard fix-N`"),
    (("gh-fix", "gh-review"), "`git rebase --fork-point main` (`--fork-point`: when the host rewrote"),
    (("gh-review",), "`git reset --hard main`; apply the"),
    (("gh-triage",), "`git reset --hard main`; then rebuild."),
    # a finding beyond N is a new issue on the user's word, and nothing else
    (("gh-review", "gh-triage"), "**A finding beyond N.**"),
    (("gh-review", "gh-triage"), "gh issue list --search '<terms>' --state all"),
    (("gh-review", "gh-triage"), "`gh issue create --title '<title>' --body-file .asb/scratch/issue-<slug>.md` only"),
    (("gh-review", "gh-triage"), "anywhere but N and the issues the user told you to file"),
    (ALL, "(the default branch;"),
    (ALL, "`master` where that is"),
    # the fixer pushes over HTTPS with the gh login; SSH is ghstack's
    (("gh-fix",), "git -c credential.helper='!gh auth git-credential' push https://github.com/<owner>/<repo>.git <branch>"),
    (("gh-fix",), "ghstack pushes through `origin` as it is"),
]


def test_the_github_roles_texts_of_the_build_and_of_main(hs, conda, pr):
    ok(hs, "github --env new", conda)
    for roles, words in GITHUB_SAYS:
        for r in roles:
            says(pr.role(r), words.replace("{p}", conda.prefix("new")))
    lacks(pr.role("gh-setup"), "{")


def test_a_model_without_a_setup_role_takes_no_environment_that_is_not_built(hs, conda):
    refused(hs, "market --env new", MSG + "--env new: no conda environment at %s\n" % conda.prefix("new"), conda=conda, status=1)
    assert not os.path.exists(conda.prefix("new"))


def test_no_env_writes_none_of_the_environments_lines(hs, conda, pr):
    """But a purpose file's prose, which says ENVPATH; --env then makes one that is not there."""
    ok(hs, "github --no-env")
    lacks(pr.dot, "ENVPATH", "conda:gh-")
    assert pr.role("gh-review").matching(r"^1\. Check the build: `ENVPATH`")
    ok(hs, "github --env new", conda)
    assert os.path.isdir(conda.prefix("new"))
