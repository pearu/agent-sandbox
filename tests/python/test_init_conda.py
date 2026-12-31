"""Which environment --init takes, and which conda's (T94, group 4): a run again with no
--env takes the one the file declares (#427); --env NAME is resolved under the conda base the
model's roles launch with (#432), which --init records beside the prefix (T57); an
environment another project owns (#268); agent-sandbox's own conda root. Each was a bats test
of tests/unit/init-conda.bats that started the whole engine for every run. The host here
has a conda of its own and agent-sandbox's micromamba, unless a test says it has none."""

import contextlib
import copy
import hashlib
import os
import re
import shutil

import pytest

from agent_sandbox.core import read_text
from agent_sandbox.core.document import Document
from init_harness import ROOT, Harness
from model_texts import Project, asb, has_section, lacks, says
from test_init_env import MSG, fresh, ok, tree_of

CROOT = ".local/share/agent-sandbox/conda"  # in the home
ONE = "planner=1 implementer=1 reviewer=1 "  # the counts, given: a run's words are not the same with them
SIX = ["conda:" + x for x in ("gate", "implementer-*", "planner-*", "reviewer-*", "setup", "supervisor")]


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


@pytest.fixture
def pr(hs):
    return Project(hs)


class Bases:
    """The two conda bases: the host's, $H/base, with nothing in it, and agent-sandbox's root,
    with this project's `dev` built. Each conda notes what it is asked and makes the prefix.
    With no HOST, the host's conda is not there."""

    def __init__(self, hs, host=True):
        self.hs, self.base, self.croot, self.log = hs, hs.h / "base", hs.home / CROOT, hs.h / "conda.log"
        stub = ('#!/bin/sh\nprintf "%s\\n" "$*" >>"$CONDA_LOG"\n'
                'while [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
        self.micromamba = hs.home / ".local/share/agent-sandbox/micromamba/bin/micromamba"
        self.vars = {"CONDA_LOG": str(self.log)}
        for f, text in ((self.micromamba, stub), *([(hs.bin / "conda-stub", stub)] if host else [(hs.bin / x, "#!/bin/sh\nexit 1\n") for x in ("conda", "mamba")])):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
            f.chmod(0o755)
        if host:
            (self.base / "envs").mkdir(parents=True)
            self.vars.update(MAMBA_ROOT_PREFIX=str(self.base), CONDA_EXE=str(hs.bin / "conda-stub"))
        self.build(self.root())

    def under(self, base):
        """The same, with AGENT_SANDBOX_CONDA_BASE=BASE."""
        new = copy.copy(self)
        new.vars = dict(self.vars, AGENT_SANDBOX_CONDA_BASE=base)
        return new

    def answer(self, word):
        """install.sh's answer."""
        f = self.hs.home / ".config/agent-sandbox/conda"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(word + "\n")

    def host(self, name="dev"):
        return "%s/envs/%s" % (self.base, name)

    def dir(self, proj=None):
        """The project's directory under the root: its name made safe, 32 characters of it, and
        12 hex digits of its path's hash."""
        p = str(proj or self.hs.proj)
        return "%s-%s" % (re.sub(r"[^A-Za-z0-9._-]", "-", os.path.basename(p))[:32], hashlib.sha256(p.encode()).hexdigest()[:12])

    def root(self, name="dev", proj=None):
        return "%s/envs/%s/%s" % (self.croot, self.dir(proj), name)

    @staticmethod
    def build(prefix):
        os.makedirs(prefix + "/conda-meta", exist_ok=True)
        return prefix

    def cloned(self, rel=".asb/impl/1/.env", src=None):
        """What micromamba is asked for a clone of SRC, the root's dev, at the project's REL."""
        return "create -q -y -r %s --clone %s -p %s/%s" % (self.croot, src or self.root(), self.hs.proj, rel)

    def asked(self):
        """What was asked of either conda since the last time."""
        got = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return got


@pytest.fixture
def two(hs):
    return Bases(hs)


@pytest.fixture
def alone(hs):
    return Bases(hs, host=False)


def refusal(hs, words, conda, status=2):
    """`--init WORDS` is refused, with nothing in the project changed: what it said."""
    df = hs.p(".agent-sandbox")
    before, node = tree_of(hs.proj), df.exists() and df.stat().st_ino
    st, out = hs.init(words, conda.vars)
    assert st == status, out
    assert tree_of(hs.proj) == before and (df.exists() and df.stat().st_ino) == node
    return out


def again(hs, words, conda):
    """`--init WORDS`, exit 0, leaves the file and every purpose file as they are, byte for
    byte: what it said."""
    before = hs.snap()
    out = ok(hs, words, conda)
    lacks(out, "updated .asb/roles/")
    assert hs.snap() == before
    return out


def write(hs, text):
    hs.p(".agent-sandbox").write_text(text)


def add(hs, text):
    with hs.p(".agent-sandbox").open("a") as fh:
        fh.write(text)


def number(hs, item, sec=None):
    """The numbers of the file's lines whose item is ITEM, in the section SEC or in any."""
    doc = Document.parse(hs.p(".agent-sandbox").read_text())
    return [x.number for s, x in doc.items() if x.norm == item and sec in (None, s.name)]


def with_prefix(hs, prefix):
    """The sections of the file that have the prefix PREFIX, sorted."""
    return sorted(s.name for s, x in Document.parse(hs.p(".agent-sandbox").read_text()).items() if x.norm == "prefix = " + prefix)


def recorded(hs, prefix, base, mine=()):
    """The sections with the prefix PREFIX, sorted: each has `base = BASE` right after it, and
    no other section, but MINE, has a base line."""
    out = []
    for s in Document.parse(hs.p(".agent-sandbox").read_text()).sections:
        xs = [x.norm for x in s.items()]
        at = [i for i, x in enumerate(xs) if x.partition("=")[0].strip() == "base"]
        if "prefix = " + prefix in xs:
            assert at == [xs.index("prefix = " + prefix) + 1] and xs[at[0]] == "base = " + base, (s.name, xs)
            out.append(s.name)
        else:
            assert not at or s.name in mine, (s.name, xs)
    return sorted(out)


def took(model, flag, name, prefix=""):
    return MSG + "the environment from .agent-sandbox's model '%s' lines: %s %s%s\n" % (model, flag, name, " (%s)" % prefix if prefix else "")


def based(base, source):
    return MSG + "the environment's conda base is %s (from %s), recorded beside its prefix as 'base = %s': every launch takes it\n" % (base, source, base)


@contextlib.contextmanager
def answers(text):
    """TEXT on the standard input, for the review an --init runs."""
    kept, (r, w) = os.dup(0), os.pipe()
    os.write(w, text.encode())
    os.close(w)
    os.dup2(r, 0)
    os.close(r)
    try:
        yield
    finally:
        os.dup2(kept, 0)
        os.close(kept)


# ---- a run again with no --env takes the file's environment (#427) --------------------------------

@pytest.mark.parametrize("model, by", [("roles", "name"), ("roles", "path"), ("github", "path")])
def test_a_run_again_keeps_the_environment_the_file_declares(hs, two, pr, model, by):
    """By the name or the path the first run was given, in the purpose files too: each byte for
    byte, ENVPATH only where the model's own prose has the word."""
    p = two.build(two.host() if model == "roles" else str(hs.h / "elsewhere/envs/gh-dev"))
    name = "dev" if by == "name" else p
    ok(hs, "%s --env %s" % (model, name), two)
    says(again(hs, model, two), took(model, "--env", name, p if by == "name" else ""))
    for r in ("supervisor", "setup") if model == "roles" else ("gh-setup",):
        says(pr.role(r), p)
        assert pr.role(r).text.count("ENVPATH") == read_text("%s/models/%s/roles/%s.md" % (ROOT, model, r)).count("ENVPATH")
    if model == "roles":
        says(pr.role("supervisor"), "The development environment `%s`, at `%s`" % (name, p))


def test_a_comment_changed_by_hand_names_no_environment(hs, two, pr):
    """A name in a comment that is no environment --env would take: the prefix's is, as before."""
    p = two.build(two.host())
    ok(hs, "roles --env dev", two)
    pr.edit(".agent-sandbox", lambda t: t.replace("environment, dev:", "environment, mine:").replace("lands in dev,", "lands in mine,"))
    says(pr.dot, "environment, mine:", "lands in mine,")
    says(again(hs, "roles", two), took("roles", "--env", "dev", p))


def test_two_models_in_one_file_each_take_their_own_environment(hs, two, alone, pr):
    """The roles model's under agent-sandbox's root, github's elsewhere, and sections of both
    written by later runs. A base named for the run that is not the file's is refused; with none
    named, and the host's conda found, the name is still the root's, and a clone of it."""
    rp, gp = alone.root(), alone.build(str(hs.h / "miniforge3/envs/asb-gh"))
    ok(hs, "roles --env dev", alone)
    ok(hs, "github --env " + gp, alone)
    pr.edit(".agent-sandbox", lambda t: re.sub(r"(?ms)^\[conda:gh-\*\].*?(\n\n|\Z)", "", t))
    assert with_prefix(hs, gp) == []
    ok(hs, "github --env " + gp, alone)
    assert with_prefix(hs, gp) == ["conda:gh-*"]
    assert pr.dot.where(r"^prefix = %s " % re.escape(gp)) > pr.dot.where(r"^\[connect:gh-setup\]")  # after what was there
    ok(hs, "roles implementer=2 --env dev", alone)
    add(hs, "\n# ---- added by asb --init github ----\n[conda]\nbase = sandbox\n")
    assert [x.split(" ")[0] for x in pr.text(".asb/init.models").lines[1:]] == ["roles", "github"]
    says(again(hs, "roles", alone), took("roles", "--env", "dev", rp))
    says(again(hs, "github", alone), took("github", "--env", gp))
    says(pr.role("setup"), rp)
    lacks(pr.role("setup"), gp)
    says(pr.role("gh-setup"), gp)
    lacks(pr.role("gh-setup"), rp)
    two.build(two.host())
    env = hs.p(".asb/impl/1/.env")
    (env / "conda-meta").rmdir()
    env.rmdir()
    two.asked()
    out = refusal(hs, "roles", two.under("host"))
    says(out, MSG + "AGENT_SANDBOX_CONDA_BASE=host: .agent-sandbox has a base line that gives roles of model 'roles' the other conda base")
    assert out.endswith("in [conda]: base = sandbox\n") and two.asked() == []
    says(again(hs, "roles", two), took("roles", "--env", "dev", rp))
    assert two.asked() == [two.cloned()] and (env / "conda-meta").is_dir()


@pytest.mark.parametrize("model", ["roles", "github"])
def test_a_run_again_keeps_the_shared_environment(hs, two, pr, model):
    """Its texts and its path; no setup role comes back."""
    p = two.build(two.host("torch-dev"))
    ok(hs, model + " --shared-env torch-dev", two)
    says(again(hs, model, two), took(model, "--shared-env", "torch-dev", p), MSG + "torch-dev is another project's environment (%s)" % p)
    assert not hs.p(".asb/roles/setup.md").exists() and not hs.p(".asb/roles/gh-setup.md").exists()
    if model == "roles":
        says(pr.role("supervisor"), "The environment `torch-dev` is another project")
        says(pr.role("implementer-1"), "Your environment: `torch-dev`, another project")


def test_a_run_again_of_a_file_without_an_environment_says_none(hs, two, pr):
    ok(hs, "roles --no-env", two)
    lacks(again(hs, "roles", two), "the environment from .agent-sandbox")
    says(pr.role("setup"), "ENVPATH")


FLAGS = "nothing was written -- run it with the one you mean, --env NAME (the project's own) or --shared-env NAME (another project's)"


def test_an_environment_that_cannot_be_told_is_refused(hs, two, pr):
    """Two prefixes; the lines of both kinds; or no line of either. The lines are named, and the
    flags that settle it."""
    p, other = two.build(two.host()), two.build(two.host("other"))
    ok(hs, "roles --env dev --conda-base host", two)
    text = hs.p(".agent-sandbox").read_text()
    write(hs, text.replace("prefix = " + p, "prefix = " + other, 1))
    out = refusal(hs, "roles", two)
    says(out, MSG + ".agent-sandbox's model 'roles' lines name 2 environments, and --init cannot tell which is this project's; %s:\n" % FLAGS)
    assert sorted(number(hs, "prefix = " + p) + number(hs, "prefix = " + other)) == [int(x) for x in re.findall(r"^    line (\d+): prefix = ", out, re.M)]
    says(out, "    line %d: prefix = %s\n" % (number(hs, "prefix = " + other)[0], other), "    line %d: prefix = %s\n" % (number(hs, "prefix = " + p)[0], p))
    write(hs, re.sub(r"(?m)^(\[connect:implementer-1\].*\n)", r"\1%s/ = copy-on-write\n" % p, text))
    says(refusal(hs, "roles", two),
         MSG + ".agent-sandbox's model 'roles' lines have both an environment of the project's own and one another project owns, at %s, and --init cannot tell which this is; %s."
         % (p, FLAGS), "    line %d: %s/ = copy-on-write\n" % (number(hs, p + "/ = copy-on-write")[0], p), "    line %d: %s/ = read-write\n" % (number(hs, p + "/ = read-write")[0], p))
    fresh(hs)
    ok(hs, "roles implementer=0 setup=0 --env dev", two)  # neither kind's own lines
    says(refusal(hs, "roles", two), MSG + ".agent-sandbox's model 'roles' lines name the environment %s, and nothing in them tells whether it is the project's own "
         "or another project's; %s\n" % (p, FLAGS))
    ok(hs, "roles implementer=0 setup=0 --env dev", two)


@pytest.mark.parametrize("model", ["github", "roles"])
def test_a_prefix_spelled_with_a_tilde_is_refused(hs, two, pr, model):
    ok(hs, "%s --env %s" % (model, two.build(str(hs.home / "envs/dev"))), two)
    pr.edit(".agent-sandbox", lambda t: t.replace("%s/" % hs.home, "~/"))
    out = refusal(hs, model, two)
    says(out, MSG + ".agent-sandbox's model '%s' lines spell the environment's prefix with '~', and --init writes and compares a prefix as the absolute path; "
         "nothing was written -- spell it as the absolute path, then run --init again:\n    line %d: prefix = ~/envs/dev\n" % (model, number(hs, "prefix = ~/envs/dev")[0]))
    lacks(out, "the environment from .agent-sandbox")


# ---- --env NAME under the base the model's roles launch with (#432) --------------------------------

@pytest.mark.parametrize("model", ["github", "roles " + ONE])
def test_env_is_the_roots_where_the_file_says_sandbox(hs, two, pr, model):
    """Though the host has conda: nothing of the host's base is named or made, and the
    Implementer's environment is cloned by agent-sandbox's micromamba."""
    write(hs, "[conda]\nbase = sandbox\n")
    lacks(ok(hs, model + " --env dev", two), "not built yet")
    assert with_prefix(hs, two.root())
    lacks(pr.dot, two.host())
    assert not os.path.exists(two.host())
    if model != "github":
        assert two.asked() == [two.cloned()] and hs.p(".asb/impl/1/.env/conda-meta").is_dir()
        says(pr.role("setup"), two.root())


def other_base(given, model, *lines):
    """The refusal of the base GIVEN where the lines LINES name the other one."""
    return (MSG + "%s: .agent-sandbox has a base line that gives roles of model '%s' the other conda base, and --init never changes a base line; nothing was written"
            " -- edit it or remove it, then agent-sandbox --trust, or run --init with that base. The line%s:\n%s"
            % (given, model, "s" if len(lines) > 1 else "", "".join("    line %d, in [%s]: %s\n" % x for x in lines)))


def test_which_base_wins(hs, two, pr):
    """The variable against the file's line is refused; the file's line is over install.sh's
    answer, and that over the default."""
    two.build(two.host())
    write(hs, "[conda]\nbase = sandbox\n")
    assert refusal(hs, "github --env dev", two.under("host")) == other_base("AGENT_SANDBOX_CONDA_BASE=host", "github", (2, "conda", "base = sandbox"))
    two.answer("sandbox")
    write(hs, "[conda]\nbase = host\n")
    ok(hs, "github --env dev", two)
    assert with_prefix(hs, two.host()) == ["conda:gh-*"]
    lacks(pr.dot, two.root())
    fresh(hs)
    ok(hs, "github --env dev", two)
    assert with_prefix(hs, two.root()) == ["conda:gh-*"]


def test_the_files_base_in_another_models_part_of_it(hs, two):
    """It is the file's all the same: the environment is no other one, and nothing changes."""
    ok(hs, "roles --env dev", two.under("sandbox"))
    ok(hs, "github --env dev", two.under("sandbox"))
    add(hs, "\n# ---- added by asb --init github ----\n[conda]\nbase = sandbox\n")
    assert with_prefix(hs, two.root()) == sorted(SIX + ["conda:gh-*"])
    for model in ("roles", "github"):
        lacks(again(hs, model + " --env dev", two), "another environment")
    assert not os.path.exists(two.host())


def two_bases(flag, model, sandbox, host, lines):
    return (MSG + "%s dev: .agent-sandbox gives the roles of model '%s' two conda bases -- sandbox for %s, host for %s -- and one name cannot name one environment under both; "
            "nothing was written -- give the environment by its path, %s PATH, or make the base lines agree. The [conda] base lines:\n%s"
            % (flag, model, sandbox, host, flag, "".join("    line %d, in [%s]: %s\n" % x for x in lines)))


def test_a_name_under_two_bases_is_refused(hs, two):
    """The reviewers on the host, by a line of the user's: every line that has a say is named,
    another model's not; with CR LF lines, the same words (#534). The file's own prefix is no
    name, so a run with no --env goes on."""
    ok(hs, "roles --env dev", two.under("sandbox"))
    add(hs, "[conda]\nbase = sandbox\n[conda:reviewer-*]   # the reviewers on the host\nbase = host\n[conda:gh-*]\nbase = host\n")
    two.asked()
    doc = Document.parse(hs.p(".agent-sandbox").read_text())
    lines = [(x.number, s.name, x.norm) for s, x in doc.items() if x.key == "base" and s.name != "conda:gh-*"]
    assert len(lines) == 8
    said = two_bases("--env", "roles", "planner-1 implementer-1 supervisor gate setup", "reviewer-1", lines)
    assert refusal(hs, "roles --env dev", two) == said
    lf = hs.p(".agent-sandbox").read_bytes()
    hs.p(".agent-sandbox").write_bytes(lf.replace(b"\n", b"\r\n"))
    assert refusal(hs, "roles --env dev", two) == said
    hs.p(".agent-sandbox").write_bytes(lf)
    assert refusal(hs, "roles --shared-env dev", two) == two_bases(  # no setup role under one, so its line has no say
        "--shared-env", "roles", "planner-1 implementer-1 supervisor gate", "reviewer-1", [x for x in lines if x[1] != "conda:setup"])
    assert two.asked() == [] and not os.path.exists(two.host())
    lacks(again(hs, "roles", two), "two conda bases")


def test_a_base_for_the_models_roles_alone(hs, two, pr):
    """For all of github's, it is theirs over the file's; for some, a name is refused, the
    variable is no way out (T57: it would be recorded for all), and the path is."""
    write(hs, "[conda]\nbase = sandbox\n[conda:gh-*]\nbase = host\n")
    says(ok(hs, "github --env dev", two), "created empty at %s)" % two.host(), "    [conda:gh-*] prefix = %s\n" % two.host())
    fresh(hs)
    ok(hs, "github --env dev", two.under("sandbox"))
    add(hs, "[conda]\nbase = sandbox\n[conda:gh-fix-*]\nbase = host\n")
    n = len(pr.text(".agent-sandbox").lines)
    lines = [(number(hs, "base = sandbox", "conda:gh-*")[0], "conda:gh-*", "base = sandbox"), (n - 2, "conda", "base = sandbox"), (n, "conda:gh-fix-*", "base = host")]
    assert refusal(hs, "github --env dev", two) == two_bases("--env", "github", "gh-1 gh-review-1 gh-triage-1 gh-setup", "gh-fix-1", lines)
    assert refusal(hs, "github --env dev", two.under("sandbox")) == other_base("AGENT_SANDBOX_CONDA_BASE=sandbox", "github", lines[2])
    again(hs, "github --env " + two.root(), two)


def test_a_role_scoped_base_that_is_no_disagreement(hs, two, pr):
    """One that agrees with the rest; and that of a role the run writes nothing for."""
    two.build(two.host())
    ok(hs, "roles --env dev", two)
    add(hs, "[conda:reviewer-*]\nbase = host\n")
    lacks(again(hs, "roles --env dev", two), "two conda bases")
    assert with_prefix(hs, two.host()) == SIX
    lacks(pr.dot, two.root())
    fresh(hs)
    ok(hs, "roles reviewer=0 --env dev", two.under("sandbox"))
    add(hs, "[conda]\nbase = sandbox\n[conda:reviewer-*]\nbase = host\n")
    out = ok(hs, "roles reviewer=0 --env dev", two)
    says(out, "agent-sandbox: removed from .agent-sandbox: [conda:reviewer-*]\n")
    lacks(out, "two conda bases")
    assert with_prefix(hs, two.root())
    lacks(pr.dot, two.host())


def test_a_path_is_under_no_base_and_no_base_is_the_hosts(hs, two):
    two.build(two.host())
    for text, env in (("[conda]\nbase = sandbox\n", two.host()), ("[net]\nmode = open\n", "dev")):
        write(hs, text)
        ok(hs, "github --env " + env, two)
        assert with_prefix(hs, two.host()) == ["conda:gh-*"]
        fresh(hs)


@pytest.mark.parametrize("count", ["", ONE])
def test_a_shared_name_under_the_root_cannot_say_whose(hs, two, pr, count):
    """By the variable and by the file's base alike, though the host has one of that name. The
    other project's is given by its path, and is not this project's of the same name."""
    two.build(two.host())
    root = "~/%s/envs" % CROOT
    said = (MSG + "--shared-env dev: under agent-sandbox's conda root each project's environments are its own, %s/<project>-<hash>/<name> (%s/%s/dev is this project's dev), "
            "so a name cannot say whose: give the other project's environment by its path, --shared-env %s/<project>-<hash>/dev\n" % (root, root, two.dir(), root))
    assert refusal(hs, "roles %s--shared-env dev" % count, two.under("sandbox"), status=1) == said
    write(hs, "[conda]\nbase = sandbox\n")
    assert refusal(hs, "roles %s--shared-env dev" % count, two, status=1) == said
    hs.p(".agent-sandbox").unlink()
    other = two.build("%s/envs/-elsewhere-torch/dev" % two.croot)
    ok(hs, "roles %s--shared-env %s" % (count, other), two.under("sandbox"))
    assert pr.section("connect:implementer-1").matching("^%s/ = copy-on-write " % re.escape(other))


@pytest.mark.parametrize("words, status, said", [
    (["--env", "a/b c#d"], 1, "--env a/b c#d: no conda environment at {proj}/a/b c#d\n"),
    (["--shared-env", "a/b c#d"], 1, "--shared-env a/b c#d: no conda environment at {proj}/a/b c#d -- "),
    (["--conda-base", "a/b c#d", "--env", "dev"], 2, "--conda-base 'a/b c#d': the base is host or sandbox\n"),
    (["--conda-base", "", "--env", "dev"], 2, "--conda-base needs a base: host or sandbox\n"),
    (["--env", ""], 2, "--env needs a conda environment's name\n"), (["--shared-env="], 2, "--shared-env needs a conda environment's name or path\n")])
def test_the_engine_hands_over_each_value_whole(hs, two, words, status, said):
    """By asb itself, for a model that takes no default environment; an empty value is refused."""
    before = tree_of(hs.proj)
    st, out = asb(hs, "--init", "market", *words, env=two.vars)
    assert st == status, out
    assert out.startswith(MSG + said.format(proj=hs.proj)) and tree_of(hs.proj) == before


# ---- the base recorded beside the prefix (T57) -------------------------------------------------------

@pytest.mark.parametrize("model", ["roles", "github"])
@pytest.mark.parametrize("base", ["host", "sandbox"])
def test_conda_base_on_a_first_run(hs, two, base, model):
    """The environment is that base's, over install.sh's answer; the base is beside each
    prefix and nowhere else; no review is asked for, --trust is the next step."""
    two.build(two.host())
    two.answer("sandbox" if base == "host" else "host")
    out = ok(hs, "%s --conda-base %s --env dev" % (model, base), two)
    says(out, based(base, "--conda-base"), "  - agent-sandbox --trust            the review, then the approval\n")
    lacks(out, "approve this")
    p = two.host() if base == "host" else two.root()
    assert recorded(hs, p, base) == (SIX if model == "roles" else ["conda:gh-*"])
    if model == "roles":
        assert two.asked() == ["create -q -y --clone dev -p %s/.asb/impl/1/.env" % hs.proj if base == "host" else two.cloned()]


@pytest.mark.parametrize("by, base, source", [
    ("variable", "sandbox", "AGENT_SANDBOX_CONDA_BASE"), ("file", "sandbox", ".agent-sandbox's [conda] base"),
    ("answer", "sandbox", "~/.config/agent-sandbox/conda, install.sh's answer"), ("default", "host", "the default, this host has conda")])
def test_the_base_a_name_was_resolved_under_is_recorded_and_its_source_said(hs, two, pr, by, base, source):
    two.build(two.host())
    if by == "file":
        write(hs, "[conda]\nbase = sandbox\n")
    if by == "answer":
        two.answer("sandbox")
    says(ok(hs, "github --env dev", two.under("sandbox") if by == "variable" else two), based(base, source))
    assert recorded(hs, two.host() if base == "host" else two.root(), base, mine=["conda"] if by == "file" else []) == ["conda:gh-*"]
    if by == "file":
        assert pr.dot.lines[:2] == ["[conda]", "base = sandbox"]


def test_a_path_and_the_files_own_environment_record_no_base(hs, two):
    p = two.build(two.host())
    lacks(ok(hs, "github --env " + p, two), "conda base is")
    assert with_prefix(hs, p) == ["conda:gh-*"] and number(hs, "base = host") == []
    lacks(again(hs, "github", two), "conda base is", "base = ")


def test_conda_base_on_a_file_that_has_the_environment(hs, two, pr):
    """The base is added beside each prefix, nothing else, and the review is run: a no leaves
    the lines there, unapproved, and --trust the next step; a yes, given to asb itself, approves;
    run again, each is there already and nothing is asked."""
    ok(hs, "roles --env dev", two.under("sandbox"))
    pr.edit(".agent-sandbox", lambda t: re.sub(r"(?m)^\s*base = sandbox\n", "", t))  # as before T57
    df = hs.p(".agent-sandbox")
    assert "approved." in asb(hs, "--trust", stdin="y\nn\n")[1]
    old = df.read_text()
    step = "--trust            the review"
    with answers("n\n"):
        out = ok(hs, "roles --conda-base sandbox", two)
    for s in SIX:
        says(out, "agent-sandbox: added to [%s]: base = sandbox\n" % s)
    at = [out.index(x) for x in ("added to [conda:setup]", "approve this .agent-sandbox", "not approved",
                                 "the change stays in .agent-sandbox, unapproved, for you to look at: agent-sandbox --trust reviews it again.\n", "Next, yours:", step + ", then the approval\n")]
    assert at == sorted(at)
    assert recorded(hs, two.root(), "sandbox") == SIX
    assert [x for x in df.read_text().splitlines() if x.strip() != "base = sandbox"] == old.splitlines()
    write(hs, old)
    st, out = asb(hs, "--init", "roles", "--conda-base", "sandbox", stdin="y\nn\n", env=two.vars)
    assert st == 0 and out.index("approve this .agent-sandbox") < out.index("approved.")
    lacks(out, "unapproved", step)
    assert recorded(hs, two.root(), "sandbox") == SIX
    says(asb(hs, "--trust", stdin="y\nn\n")[1], "this exact content is already approved.")
    out = again(hs, "roles --conda-base sandbox", two)
    for s in SIX:
        says(out, "agent-sandbox: already in [%s]: base = sandbox\n" % s)
    lacks(out, "added to [conda", "approve this", step)


def test_two_words_for_the_base_a_wrong_one_and_one_with_no_environment(hs, two):
    """The flag's rules, each before anything is written; the bats test that stays gives them through asb itself."""
    both = MSG + "--conda-base %s and AGENT_SANDBOX_CONDA_BASE=%s name two conda bases for one environment; nothing was written -- unset the variable, or give both the same base\n"
    assert refusal(hs, "github --conda-base sandbox --env dev", two.under("host")) == both % ("sandbox", "host")
    assert refusal(hs, "github --conda-base host --env dev", two.under("sandbox")) == both % ("host", "sandbox")
    assert refusal(hs, "github --conda-base Sandbox --env dev", two) == MSG + "--conda-base 'Sandbox': the base is host or sandbox\n"
    none = MSG + "--conda-base %s: no environment for it to apply to -- give one with --env NAME or --shared-env NAME; nothing was written\n"
    assert refusal(hs, "roles --conda-base sandbox", two) == none % "sandbox"
    ok(hs, "roles --no-env", two)
    assert refusal(hs, "roles --conda-base host", two) == none % "host"  # a file written without one: still none
    says(ok(hs, "github --conda-base sandbox --env dev", two.under("sandbox")), based("sandbox", "--conda-base"))  # the same twice is one


def test_a_base_against_the_environments_place(hs, two):
    place = (MSG + "%s: the environment's prefix, %s, is under %s -- not an environment of the %s base, which every role would launch under; "
             "nothing was written -- run --init with --conda-base %s, or give an environment of the %s base\n")
    hosts = two.build(two.host())
    assert refusal(hs, "github --conda-base sandbox --env " + hosts, two) == place % (
        "--conda-base sandbox", hosts, "the host's conda base, %s/envs/" % two.base, "sandbox", "host", "sandbox")
    ok(hs, "github --env " + two.root(), two)  # by its path: no base is recorded
    why = two.root().replace(str(hs.home), "~", 1), "agent-sandbox's conda root, %s/envs/, where the sandbox base keeps its environments" % str(two.croot).replace(str(hs.home), "~", 1), "host", "sandbox", "host"
    assert refusal(hs, "github --conda-base host", two).endswith(place % ("--conda-base host", *why))
    assert refusal(hs, "github", two.under("host")).endswith(place % ("AGENT_SANDBOX_CONDA_BASE=host", *why))


def test_a_base_for_an_environment_under_neither(hs, two):
    """It is the user's word there: recorded; and each line of it named against the other base."""
    own = two.build(str(hs.p("envs/x")))
    says(ok(hs, "roles --conda-base sandbox --env " + own, two), based("sandbox", "--conda-base"))
    assert recorded(hs, own, "sandbox") == SIX
    lines = [(x.number, s.name, x.norm) for s, x in Document.parse(hs.p(".agent-sandbox").read_text()).items() if x.norm == "base = sandbox"]
    assert len(lines) == 6 and refusal(hs, "roles --conda-base host", two).endswith(other_base("--conda-base host", "roles", *lines))


@pytest.fixture
def later(hs, two, pr):
    """Two Implementers, the environment given by its path, and a base of the user's, host, in
    the second one's own section."""
    ok(hs, "roles implementer=2 --env " + two.root(), two)
    pr.edit(".agent-sandbox", lambda t: re.sub(r"(?m)^(\[conda:implementer-2\].*)$", r"\1\nbase = host", t))
    return two


@pytest.mark.parametrize("count", ["", "implementer=2"])
def test_a_later_instances_own_base_has_its_say(hs, later, count):
    """Against a base given; and for a bare name, as one of two bases."""
    own = (number(hs, "base = host")[0], "conda:implementer-2", "base = host")
    assert refusal(hs, "roles %s --conda-base sandbox" % count, later).endswith(other_base("--conda-base sandbox", "roles", own))
    add(hs, "[conda]\nbase = sandbox\n")
    out = refusal(hs, "roles %s --env dev" % count, later)
    assert out == two_bases("--env", "roles", "planner-1 implementer-1 reviewer-1 supervisor gate setup", "implementer-2",
                            [own, (number(hs, "base = sandbox")[0], "conda", "base = sandbox")])


@pytest.mark.parametrize("words", ["--env dev", "--conda-base sandbox"])
def test_the_base_of_an_instance_the_count_removes_has_none(hs, later, pr, words):
    add(hs, "[conda]\nbase = sandbox\n")
    says(ok(hs, "roles implementer=1 " + words, later), "agent-sandbox: removed from .agent-sandbox: [connect:implementer-2] [conda:implementer-2]")
    assert not has_section(pr.dot, "conda:implementer-2")


def test_conda_base_host_where_the_host_has_no_conda(hs, alone):
    """agent-sandbox's micromamba is used, so sandbox is recorded, and said; a line of the
    user's that agrees, with a comment after it, is no disagreement."""
    says(ok(hs, "github --conda-base host --env dev", alone), based("sandbox", "--conda-base, but no conda on this host"))
    assert recorded(hs, alone.root(), "sandbox") == ["conda:gh-*"]
    add(hs, "[conda]\nbase = sandbox   # mine\n")
    says(again(hs, "github --conda-base sandbox", alone), "agent-sandbox: already in [conda:gh-*]: base = sandbox\n")


def test_a_run_again_leaves_the_base_lines_and_a_name_is_under_the_files(hs, two, pr):
    """The host has conda, so host is the default; the file records sandbox."""
    two.build(two.host())
    ok(hs, "roles --conda-base sandbox --env dev", two)
    asb(hs, "--trust", stdin="y\nn\n")
    lacks(again(hs, "roles", two), "conda base is", "base = ")
    out = again(hs, "roles", two.under("sandbox"))
    says(out, "agent-sandbox: already in [conda:planner-*]: base = sandbox\n")
    lacks(out, "added to [conda")
    out = again(hs, "roles --env dev", two)
    says(out, based("sandbox", ".agent-sandbox's [conda] base"))
    lacks(out, "another environment", "added to [conda")
    lacks(pr.dot, two.host())


# ---- an environment not built yet: who has none, and the run that clones it (T57) ---------------------

def test_the_next_step_names_the_implementers_without_an_environment(hs, two, pr):
    """After --trust: the setup role builds it, then --init with no flags clones it. The setup
    role's report ends with that step."""
    step = ("  - the environment dev is not built yet, so %s none: agent-sandbox --role setup claude builds it,\n"
            "    then agent-sandbox --init roles again (no flags needed: the file has them) clones it for %s\n")
    out = ok(hs, "roles implementer=2 --conda-base host --env dev", two)
    says(out[out.index("Next, yours:"):], "--trust            the review, then the approval\n" + step % ("implementer-1, implementer-2 have", "each"))
    says(pr.role("setup"), "ask the user\nto run `asb --init roles` again on the host, with no flags")
    two.build(two.host())
    out = ok(hs, "roles", two)
    says(out, "agent-sandbox: cloning conda env 'dev' into .asb/impl/2/.env (for implementer-2)\n")
    lacks(out, "is not built yet")
    fresh(hs)
    os.rename(two.host(), two.host("gone"))
    says(ok(hs, "roles --conda-base host --env dev", two), step % ("implementer-1 has", "it"))


def test_the_clone_is_by_the_conda_of_the_base_the_file_records(hs, two):
    """Not by the one install.sh's answer names."""
    os.rename(two.root(), two.root("gone"))
    two.answer("host")
    says(ok(hs, "roles --conda-base sandbox --env dev", two), "no flags needed: the file has them")
    two.build(two.root())
    two.asked()
    says(ok(hs, "roles", two), "agent-sandbox: cloning conda env 'dev' into .asb/impl/1/.env (for implementer-1)\n")
    assert two.asked() == [two.cloned()]


# ---- --shared-env: an environment another project owns (#268) --------------------------------------------

@pytest.fixture
def torch(hs, two):
    """The host's `torch-dev`, whose editable installs import from $H/src/torch and $H/src/vision; a
    .pth line inside the environment is no source."""
    p = two.build(two.host("torch-dev"))
    sp = "%s/lib/python3.12/site-packages" % p
    for d in (sp + "/torch-2.15.dist-info", sp + "/extra", str(hs.h / "src/torch"), str(hs.h / "src/vision")):
        os.makedirs(d)
    for f, text in (("torch-2.15.dist-info/direct_url.json", '{"url": "file://%s/src/torch", "dir_info": {"editable": true}}\n' % hs.h),
                    ("torchvision.egg-link", "%s/src/vision\n.\n" % hs.h), ("extra.pth", sp + "/extra\n")):
        with open("%s/%s" % (sp, f), "w") as fh:
            fh.write(text)
    return p


SHARED = [x for x in SIX if x != "conda:setup"]


def test_no_line_is_written_for_a_source_tree_that_holds_the_sessions(hs, two, torch, pr):
    st, out = hs.init("roles %s--shared-env torch-dev" % ONE, {**two.vars, "AGENT_SANDBOX_SESSION_BASE": "%s/src/torch/s" % hs.h})
    text = hs.p(".agent-sandbox").read_text()
    assert st == 0 and "{editable}" not in text and "%s/src/vision" % hs.h in text and "%s/src/torch" % hs.h not in text, out + text


def test_a_shared_environment_is_read_never_cloned_or_built(hs, two, torch, pr):
    """Every role activates it and reads its sources; those that install have a layer over it;
    there is no setup role, no clone's environment, and no line that writes into it."""
    out = ok(hs, "roles %s--shared-env torch-dev" % ONE, two)
    srcs = ["%s/src/%s" % (hs.h, x) for x in ("torch", "vision")]
    says(out, "(P1 I1 R1 S G)", MSG + "torch-dev is another project's environment (%s): activated read-only, never cloned or built here" % torch,
         MSG + "it imports from %s, %s (editable installs)" % tuple(srcs))
    assert two.asked() == [] and not hs.p(".asb/impl/1/.env").exists() and not hs.p(".asb/roles/setup.md").exists()
    assert not pr.dot.matching(r"^\[(connect|net|briefing):setup\]") and not pr.dot.matching("^write = 1")
    lacks(pr.dot, "prefix = .asb/impl/", torch + "/lib")
    assert with_prefix(hs, torch) == SHARED
    for x in srcs:
        assert len(pr.dot.matching("^%s/ = read-only" % re.escape(x))) == 5, x
    for r in ("implementer-1", "supervisor"):
        assert pr.section("connect:" + r).matching("^%s/ = copy-on-write" % re.escape(torch)), r
    says(pr.role("implementer-1"), "`torch-dev`, another project's, read-only to")
    lacks(pr.role("implementer-1"), "conda env update -p")
    says(pr.role("supervisor"), "`torch-dev` is another project's: you do not")
    lacks(pr.role("supervisor"), "#@")


def test_a_shared_environment_of_the_github_model(hs, two, torch, pr):
    out = ok(hs, "github --shared-env torch-dev", two)
    lacks(out, "left over", "left-over")
    lacks(pr.dot, "gh-setup")
    assert not hs.p(".asb/roles/gh-setup.md").exists()
    assert pr.section("connect:gh-*").matching("^%s/src/torch/ = read-only" % re.escape(str(hs.h)))


def test_shared_env_takes_a_built_environment_once(hs, two, torch):
    assert refusal(hs, "roles planner=1 --shared-env new", two, status=1) == (
        MSG + "--shared-env new: no conda environment at %s -- an environment another project owns is built there, by that project, not here\n" % two.host("new"))
    before = tree_of(hs.proj)
    for name in ("dev", "torch-dev"):  # two names; one name for both
        assert asb(hs, "--init", "roles", "planner=1", "--env", name, "--shared-env", "torch-dev", env=two.vars) == (
            2, MSG + "one environment: --env NAME (this project's own) or --shared-env NAME (another project's), once\n")
    assert tree_of(hs.proj) == before


def left_over(role, sections):
    return (MSG + ".agent-sandbox has the setup role %s: a shared environment, built by the project that owns it, needs no setup role here. --init leaves it; to remove it, "
            "delete its sections from .agent-sandbox (%s) and its purpose file .asb/roles/%s.md, then agent-sandbox --trust; agent-sandbox --role %s --delete claude "
            "removes its stores, if it was ever launched\n" % (role, sections, role, role))


@pytest.mark.parametrize("count", ["", ONE])
def test_shared_env_on_a_file_written_without_an_environment(hs, two, torch, pr, count):
    """The shared lines are added, none of the project's own; the setup role that is there is
    said, and left, and its text says what it sees then."""
    ok(hs, "roles %s--no-env" % count, two)
    out = ok(hs, "roles %s--shared-env torch-dev" % count, two)
    assert with_prefix(hs, torch) == SHARED and two.asked() == []
    lacks(pr.dot, "conda:implementer-1")
    assert "write = 1" not in pr.dot.lines and pr.section("connect:implementer-1").matching("^%s/ = copy-on-write" % re.escape(torch))
    mine = " ".join("[%s]" % s.name for s in Document.parse(hs.p(".agent-sandbox").read_text()).sections if s.name.endswith(":setup"))
    assert mine.startswith("[sandbox:setup] [connect:setup] ") and mine.endswith("[briefing:setup] [agent:setup]") and "[net:setup]" in mine
    says(out, left_over("setup", mine), "  - the left-over setup role setup above: yours to remove\n")
    says(pr.role("setup"), "The other roles' `[conda:...]` sections (`[conda:planner-*]`, `[conda:supervisor]`,",
         "the project uses a shared environment, another project's, built there, and there is",
         "earlier `asb --init roles` without an environment and can be removed", "asb --role setup --delete claude")
    lacks(pr.role("setup"), "{")


def test_shared_env_on_a_file_moved_to_it_by_hand(hs, two, torch, pr):
    """The file had an environment of its own: the setup role is said the same way (#389)."""
    ok(hs, "roles %s--env own" % ONE, two)
    pr.edit(".agent-sandbox", lambda t: t.replace(two.host("own"), torch))
    out = ok(hs, "roles %s--shared-env torch-dev" % ONE, two)
    says(out, MSG + ".agent-sandbox has the setup role setup: a shared environment, built by the project that owns it, needs no setup role here. --init leaves it")
    assert has_section(pr.dot, "connect:setup")


def test_shared_env_after_the_github_model_without_one(hs, two, torch, pr):
    ok(hs, "github --no-env")
    says(ok(hs, "github --shared-env torch-dev", two), left_over("gh-setup", "[connect:gh-setup] [net:gh-setup] [briefing:gh-setup] [agent:gh-setup]"))
    assert has_section(pr.dot, "connect:gh-setup") and with_prefix(hs, torch) == ["conda:gh-*"]
    says(pr.role("gh-setup"), "- Its `[conda:gh-*]` section active, with a `prefix = PATH` line naming another path",
         "`.asb/roles/gh-setup.md`, then `asb --trust`; `asb --role gh-setup --delete claude`",
         "than the prefix above (which reads `ENVPATH`): the project uses a shared environment,",
         "- Its `prefix = PATH` the same path as the prefix above, and that directory not there:",
         "- Otherwise the project declares no environment. Stop at once and ask the user,")


# ---- agent-sandbox's conda root: a directory a project -----------------------------------------------------

def made(name, prefix):
    return MSG + "environment %s is not built yet (created empty at %s, under agent-sandbox's conda root): agent-sandbox --role gh-setup claude builds it\n" % (name, prefix)


def test_the_root_is_the_default_where_the_host_has_no_conda(hs, alone, pr):
    p = alone.root("new")
    says(ok(hs, "github --env new", alone), made("new", p))
    assert os.listdir(p) == [] and pr.section("connect:gh-setup").matching("^%s/ = read-write" % re.escape(p))


def test_the_root_by_the_answer_and_the_host_by_the_variable(hs, two):
    """An Implementer's clone too is micromamba's, by the answer alone."""
    two.answer("sandbox")
    ok(hs, "github --env new", two)
    assert os.path.isdir(two.root("new")) and not os.path.exists(two.host("new"))
    fresh(hs)
    ok(hs, "github --env new3", two.under("host"))
    assert os.path.isdir(two.host("new3")) and not os.path.exists(two.root("new3")) and not (two.croot / "envs/new3").exists()
    fresh(hs)
    ok(hs, "roles %s--env dev" % ONE, two)
    assert two.asked() == [two.cloned()]


def test_one_name_in_two_projects_is_two_environments(hs, two):
    """Each made empty in its project's own directory, though their paths differ in
    punctuation alone."""
    seen = set()
    for name in ("my_proj", "my-proj", "my.proj"):
        d = hs.h / name
        d.mkdir()
        st, out = hs.init("github --env dev", two.under("sandbox").vars, cwd=d)
        p = two.root(proj=d)
        assert st == 0, out
        says(out, made("dev", p))
        assert os.listdir(p) == [] and re.fullmatch(re.escape(name) + "-[0-9a-f]{12}", two.dir(d))
        says((d / ".agent-sandbox").read_text(), "prefix = %s " % p)
        seen.add(p)
    assert len(seen) == 3 and not (two.croot / "envs/dev").exists()


def too_long(what, prefix):
    return (MSG + "%s: the conda prefix %s is %d bytes, longer than 255: conda packages' binaries are relocated through a 255-byte placeholder, so binaries installed there "
            "would break -- use a shorter path, or ask for the feature at https://github.com/pearu/agent-sandbox/issues\n" % (what, prefix, len(prefix)))


def test_a_prefix_is_at_most_255_bytes(hs, two):
    """A project's long path gives a short one all the same; a long name does not, nor a long
    path given: refused, and nothing made."""
    long = hs.h.joinpath(*("a-rather-long-directory-name-number-%d-of-several" % i for i in range(1, 7)), "and-a-project-directory-whose-own-name-is-long-too")
    long.mkdir(parents=True)
    assert len(str(long)) > 255 and len(two.dir(long)) == 45
    st, out = hs.init("github --env dev", two.under("sandbox").vars, cwd=long)
    assert st == 0 and os.path.isdir(two.root(proj=long)), out
    name = "n" * (256 - len(two.root("")))
    assert refusal(hs, "github --env " + name, two.under("sandbox"), status=1) == too_long("--env " + name, two.root(name))
    assert not os.path.exists(two.root(name))
    p = two.build(str(long / "env"))
    assert refusal(hs, "market --env " + p, two.under("host"), status=1) == too_long("--env " + p, p)


def test_a_clones_environment_is_at_most_255_bytes_too(hs, two):
    """The environment's prefix is short, the clone's in the project's long path is not."""
    d = hs.h / ("p" + "x" * (244 - len(str(hs.h))))
    d.mkdir()
    env = hs.environ
    for args in (["init", "-q"], ["config", "user.name", "tester"], ["config", "user.email", "tester@example.org"], ["commit", "-q", "--allow-empty", "-m", "init"]):
        assert os.spawnvpe(os.P_WAIT, "git", ["git", "-C", str(d), *args], env) == 0
    two.build(two.root("E", d))
    st, out = hs.init("roles %s--env E" % ONE, two.under("sandbox").vars, cwd=d)
    assert st == 1 and out.endswith(too_long("implementer-1's environment", "%s/.asb/impl/1/.env" % d)), out
    assert not (d / ".asb/impl/1/.env").exists()


def test_a_model_whose_file_names_no_prefix_clones_the_projects_by_its_path(hs, two):
    m = hs.h / "no-prefix"
    shutil.copytree(ROOT + "/models/roles", m)
    text = read_text(ROOT + "/models/roles/agent-sandbox")
    (m / "agent-sandbox").write_text("".join(x for x in text.splitlines(True) if "{envpath}" not in x))
    ok(hs, "%s %s--env dev" % (m, ONE), two.under("sandbox"))
    assert two.asked() == [two.cloned()]


def test_a_clone_that_fails_says_what_was_run(hs, two):
    two.micromamba.write_text("#!/bin/sh\nexit 1\n")
    st, out = hs.init("roles %s--env dev" % ONE, two.under("sandbox").vars)
    assert st == 1 and out.endswith(MSG + "'micromamba create --clone %s -p .asb/impl/1/.env' failed (conda base = sandbox, AGENT_SANDBOX_CONDA_BASE)\n" % two.root()), out
