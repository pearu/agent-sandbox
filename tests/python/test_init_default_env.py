"""A project's first --init without --env takes a default environment (T77; the user's
rulings 433, 435, 445): --env <project>-dev --conda-base sandbox, for a model that names
{envpath} and has a setup role to build it, when nothing names an environment or a conda
base; --no-env takes none. In-process (init_harness), the engine answering its queries."""

import shutil
import subprocess

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.init import envs
from agent_sandbox.core.document import Document
from dotfile_view import dot_equal, has_item
from init_harness import Harness


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _conda(hs):
    """The harness's conda: a built `dev`, a conda that makes what `create -p P` names, and
    agent-sandbox's own micromamba the same (the sandbox base clones with it)."""
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True, exist_ok=True)
    stub = '#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n'
    for b in (hs.bin / "conda", hs.home / ".local/share/agent-sandbox/micromamba/bin/micromamba"):
        b.parent.mkdir(parents=True, exist_ok=True)
        b.write_text(stub)
        b.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(hs.bin / "conda")}


def _prefix(hs):
    """The default's prefix: this project's own under agent-sandbox's conda root."""
    root = hs.home / ".local/share/agent-sandbox/conda/envs"
    ds = list(root.iterdir()) if root.is_dir() else []
    assert len(ds) <= 1, ds
    return ds[0] / "proj-dev" if ds else None


def _fresh(hs):
    """The project as before its first --init: no .agent-sandbox, no .asb/."""
    hs.p(".agent-sandbox").unlink()
    shutil.rmtree(hs.p(".asb"))


@pytest.mark.parametrize("model", ["roles", "github"])
def test_a_first_run_without_env_is_the_run_with_the_default_given(hs, model):
    env = _conda(hs)
    st, said = hs.init(model, env)
    assert st == 0, said
    default = hs.p(".agent-sandbox").read_bytes()
    assert ("agent-sandbox: --init: no environment given, and nothing names a conda base: the default, --env proj-dev "
            "--conda-base sandbox (this project's own; --env NAME for another, --no-env for none)\n") in said
    assert "  - the environment is the default, proj-dev (--conda-base sandbox: this project's own), as no\n" in said
    assert "recorded beside its prefix as 'base = sandbox'" in said and "(from the default, --env proj-dev --conda-base sandbox)" in said
    assert _prefix(hs).is_dir()
    _fresh(hs)
    st, said = hs.init("%s --env proj-dev --conda-base sandbox" % model, env)
    assert st == 0, said
    assert hs.p(".agent-sandbox").read_bytes() == default


def test_a_model_no_role_of_which_builds_an_environment_takes_no_default(hs):
    # market names {envpath} and has no setup role: --env with an environment not built is
    # refused there, so its first run is as --no-env's (T77's Q-1)
    env = _conda(hs)
    st, said = hs.init("market", env)
    assert st == 0, said
    plain = hs.p(".agent-sandbox").read_bytes()
    assert "the default" not in said and _prefix(hs) is None
    _fresh(hs)
    st, said = hs.init("market --no-env", env)  # the same, and --no-env's record after it
    # T83: the record written in --init's layout -- the file compared by what it says
    assert st == 0 and dot_equal(hs.p(".agent-sandbox").read_text(), plain.decode() + "\n" + envs.NO_ENV_RECORD)


def test_no_env_is_todays_first_run(hs):
    st, said = hs.init("roles --no-env", _conda(hs))
    assert st == 0, said
    text = hs.p(".agent-sandbox").read_text()
    assert "the default" not in said and _prefix(hs) is None
    # T83(b): none of the environment's lines (no longer written commented out)
    assert "[conda:" not in text and "ENVPATH" not in text
    assert "  - no --env: the file has none of the environment's lines (the [conda] sections, the lines\n" in said


# --no-env with --env, --shared-env or --conda-base: the engine's refusal (cli), tests/unit/init-env.bats


def test_a_re_run_keeps_the_default_the_file_has_and_takes_none_after_no_env(hs):
    env = _conda(hs)
    st, _ = hs.init("roles", env)
    assert st == 0
    before = hs.p(".agent-sandbox").read_bytes()
    st, said = hs.init("roles", env)
    assert st == 0, said
    assert "the environment from .agent-sandbox's model 'roles' lines: --env proj-dev" in said and "the default," not in said
    assert hs.p(".agent-sandbox").read_bytes() == before
    # (its step "--no-env on a file with the environment: refused" (351) went with the
    # refusal, T78: --no-env removes the environment now, test_init_noenv.py)
    _fresh(hs)
    shutil.rmtree(_prefix(hs).parent)
    st, _ = hs.init("roles --no-env", env)
    before = hs.p(".agent-sandbox").read_bytes()
    st, said = hs.init("roles", env)
    assert st == 0 and "the default" not in said and _prefix(hs) is None
    assert hs.p(".agent-sandbox").read_bytes() == before


@pytest.mark.parametrize("basename, name", [
    ("agent-sandbox", "agent-sandbox-dev"), ("my project", "my-project-dev"), ("proj.v2", "proj.v2-dev"),
    ("a#b", "a-b-dev"), ("a:b", "a-b-dev"), ("a  b", "a-b-dev"), ("a\tb", "a-b-dev"), ("café", "café-dev"),
    ("日本語", "日本語-dev"), ("-x", "x-dev"), (".hidden", "hidden-dev"), ("Repo (copy)", "Repo-copy-dev"),
    ("base", "base-dev"), ("_tmp", "_tmp-dev"), ("x.", "x.-dev"),
])
def test_the_default_name_keeps_what_an_environment_name_and_the_file_can_carry(basename, name):
    assert envs.default_name(basename) == name


@pytest.mark.parametrize("basename", ["...", "---", " # "])
def test_a_project_name_with_nothing_left_is_refused_saying_to_give_env(basename):
    with pytest.raises(Refused) as e:
        envs.default_name(basename)
    assert e.value.status == 2
    assert "give one with --env NAME, or --no-env" in e.value.messages[0]


@pytest.mark.parametrize("kind, refused", [
    ("file", "a file"), ("link", "a symbolic link"), ("other-dir", "a directory that is no conda environment"),
    ("empty-dir", ""), ("built", ""),
])
def test_the_defaults_prefix_is_refused_where_init_cannot_make_an_environment(hs, kind, refused):
    # T77's Q-2: this project's own <name>-dev there already, from an earlier --init of this
    # project or by hand
    env = _conda(hs)
    st, _ = hs.init("roles --no-env", env)
    _fresh(hs)
    st, _ = hs.init("roles", env)  # once, to learn the prefix
    p = _prefix(hs)
    _fresh(hs)
    shutil.rmtree(p)
    if kind == "file":
        p.write_text("x\n")
    elif kind == "link":
        (hs.h / "elsewhere").mkdir()
        p.symlink_to(hs.h / "elsewhere")
    elif kind == "other-dir":
        p.mkdir()
        (p / "stray").write_text("x\n")
    elif kind == "empty-dir":
        p.mkdir()
    else:
        (p / "conda-meta").mkdir(parents=True)
    st, said = hs.init("roles", env)
    if refused:
        assert st == 2
        assert ("--init: the default environment proj-dev's prefix, %s, is %s, where --init cannot make one; nothing was written "
                "-- give one with --env NAME, or --no-env\n") % (p, refused) in said
        assert not hs.p(".agent-sandbox").exists() and not hs.p(".asb").exists()
    else:
        assert st == 0, said
        assert has_item(hs.p(".agent-sandbox").read_text(), "conda:planner-*", "prefix = %s" % p)  # T83: the layout


@pytest.mark.parametrize("sign", ["shared-env", "env-var", "conda-section"])
def test_any_sign_of_a_configured_environment_or_base_stops_the_default(hs, sign):
    # P-a, the user's 435 and 351: what this project's user specified -- the command line,
    # the variable, the dot-file; --env and --conda-base are their own tests (the file's
    # environment, and --conda-base with none refused, as before)
    env = _conda(hs)
    words = "roles"
    if sign == "shared-env":
        words = "roles --shared-env %s" % (hs.h / "conda/envs/dev")
    elif sign == "env-var":
        env["AGENT_SANDBOX_CONDA_BASE"] = "sandbox"
    else:
        hs.p(".agent-sandbox").write_text("[conda]\nbase = host\n")
    st, said = hs.init(words, env)
    assert st == 0, said
    assert "the default" not in said and _prefix(hs) is None


def test_a_model_already_in_the_file_takes_no_default(hs):
    # a first run is this model's: its sections, or its mark, in the file (T68's rule)
    env = _conda(hs)
    st, _ = hs.init("roles --no-env", env)
    text = hs.p(".agent-sandbox").read_text()
    hs.p(".agent-sandbox").write_text(text.replace("# ---- written by asb --init roles ----\n", ""))
    st, said = hs.init("roles", env)
    assert st == 0 and "the default" not in said and _prefix(hs) is None


def test_a_template_with_no_environment_lines_takes_no_default(hs):
    m = hs.h / "model"
    (m / "roles").mkdir(parents=True)
    (m / "agent-sandbox").write_text("#@ setup = solo\n[connect:solo]\nproject = read-only\n")
    (m / "roles/solo.md").write_text("the solo role\n")
    st, said = hs.init(str(m), _conda(hs))
    assert st == 0, said
    assert "the default" not in said and _prefix(hs) is None


@pytest.mark.parametrize("answer", ["host\n", "Sandbox\n", ""])
def test_the_installs_answer_is_the_machines_and_no_sign(hs, answer):
    # ~/.config/agent-sandbox/conda is install.sh's, for every project (the user, 351): the
    # default is taken whatever it says, and runs under --conda-base sandbox
    (hs.home / ".config/agent-sandbox").mkdir(parents=True)
    (hs.home / ".config/agent-sandbox/conda").write_text(answer)
    st, said = hs.init("roles", _conda(hs))
    assert st == 0, said
    assert "the default, --env proj-dev --conda-base sandbox" in said and _prefix(hs).is_dir()


def test_a_value_of_the_variable_the_engine_ignores_is_a_sign_still(hs):
    # the engine's `conda` query ignores a word that is neither host nor sandbox, and says
    # so; a user who set the variable has configured something: no default
    env = dict(_conda(hs), AGENT_SANDBOX_CONDA_BASE="Sandbox")
    st, said = hs.init("roles", env)
    assert st == 0, said
    assert "the default" not in said and _prefix(hs) is None


def test_the_models_mark_alone_makes_a_re_run(hs):
    # until A.4 a model is in the file by its mark too (T68's rule): its sections removed
    # by hand, its mark left, a run is no first run
    hs.p(".agent-sandbox").write_text("# ---- written by asb --init roles ----\n# the user's note\n")
    st, said = hs.init("roles", _conda(hs))
    assert st == 0, said
    assert "the default" not in said and _prefix(hs) is None


# ---- --no-env's record, `[conda] prefix = -` (the user's word of 351) --------------------------

RECORD = envs.NO_ENV_RECORD.encode()


def test_no_env_records_the_choice_at_the_files_end_once(hs):
    env = _conda(hs)
    st, said = hs.init("roles --no-env", env)
    assert st == 0, said
    text = hs.p(".agent-sandbox").read_bytes()
    # T83: the record in --init's layout, at the file's end
    assert text.endswith(b"\n" + Document.parse(envs.NO_ENV_RECORD).text().encode()) and text.count(b"prefix = -") == 1
    assert "--init: recorded in .agent-sandbox that this project has no environment ([conda] prefix = -, --no-env)" in said
    st, said = hs.init("roles --no-env", env)  # again: nothing new
    assert st == 0 and hs.p(".agent-sandbox").read_bytes() == text


def test_no_env_sticks_for_a_re_run_and_for_another_models_first_run(hs):
    # R1's case of 261: github after roles --no-env takes no default
    env = _conda(hs)
    st, _ = hs.init("roles --no-env", env)
    before = hs.p(".agent-sandbox").read_bytes()
    st, said = hs.init("roles", env)
    assert st == 0, said
    assert "the default" not in said and hs.p(".agent-sandbox").read_bytes() == before
    st, said = hs.init("github", env)
    assert st == 0, said
    text = hs.p(".agent-sandbox").read_bytes()
    assert "the default" not in said and _prefix(hs) is None
    assert text.startswith(before) and text.count(b"prefix = -") == 1 and b"\n[conda:gh-*]" not in text


@pytest.mark.parametrize("model", ["github", "roles"])
def test_an_environment_given_after_no_env_removes_the_record_and_writes_as_a_first_env_does(hs, model):
    env = _conda(hs)
    st, _ = hs.init("%s --no-env" % model, env)
    st, said = hs.init("%s --env dev" % model, env)
    assert st == 0, said
    completed = hs.p(".agent-sandbox").read_bytes()
    assert b"prefix = -" not in completed
    assert "--init: removed from .agent-sandbox the record that this project has no environment" in said
    _fresh(hs)
    st, _ = hs.init("%s --env dev" % model, env)
    # T83(b): the same sections and items as a first --env writes (the [conda] sections the
    # file lacked added at its end, the lines a section lacked at its end; before, the
    # commented-out ones completed in place made the same file)
    assert st == 0 and _by_section(hs.p(".agent-sandbox").read_text()) == _by_section(completed.decode())


def _by_section(text):
    from agent_sandbox.core.document import Document as D
    return {s.name: sorted(x.norm for x in s.items()) for s in D.parse(text).sections}


def test_another_models_environment_after_no_env_removes_the_record_too(hs):
    env = _conda(hs)
    st, _ = hs.init("roles --no-env", env)
    st, said = hs.init("github --shared-env %s" % (hs.h / "conda/envs/dev"), env)
    assert st == 0, said
    assert b"prefix = -" not in hs.p(".agent-sandbox").read_bytes()


def test_a_record_changed_by_hand_is_left_and_said(hs):
    env = _conda(hs)
    st, _ = hs.init("github --no-env", env)
    df = hs.p(".agent-sandbox")
    df.write_bytes(df.read_bytes().replace(b"\n\tprefix = -\n", b"\n\tprefix = -   # mine\n"))  # T83: the layout
    st, said = hs.init("github --env dev", env)
    assert st == 0, said
    assert "--no-env's record, [conda] prefix = -, changed by hand: left as it is" in said
    assert b"prefix = -   # mine" in df.read_bytes()


def test_no_env_on_a_file_whose_file_wide_conda_names_an_environment_is_refused(hs):
    # T78 renamed this test (the user's rule, 478), and kept its one case that still holds
    # (P1's ruling 486, F-c): a file-wide [conda] naming an environment refuses --no-env,
    # as the record after it would cancel it for every role. Its other cases went with the
    # refusal they pinned: `--env dev` (the model's own sections: --no-env removes the
    # environment now, test_init_noenv.py's round trip) and `[conda:x-*] prefix = /opt/env`
    # (a section of the user's own: left and named, Q4, test_init_noenv.py)
    env = _conda(hs)
    df = hs.p(".agent-sandbox")
    df.write_text("[conda]\nname = mine\n")
    before = df.read_bytes()
    st, said = hs.init("roles --no-env", env)
    assert st == 1
    assert "--init: --no-env, and .agent-sandbox names an environment: --init never rewrites an environment's lines" in said
    assert df.read_bytes() == before


def test_a_launch_reads_prefix_dash_as_no_environment():
    import os
    from conftest import ROOT
    script = r'''source "$1"
_df_conda_name="" _df_conda_prefix="before"
_as_msg_warning() { printf 'warning: %s\n' "$*"; }
_as_dotfile_line conda "*" "prefix = -"; printf '[%s][%s]\n' "$_df_conda_prefix" "$_df_conda_name"
_as_dotfile_line conda "*" "prefix = /e"; printf '[%s]\n' "$_df_conda_prefix"'''
    p = subprocess.run(["bash", "-c", script, "bash", os.path.join(ROOT, "agent-sandbox")], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
    assert p.stdout == "[][]\n[/e]\n", p.stdout + p.stderr


def test_no_env_on_a_file_without_the_record_adds_it_and_says_so_not_that_nothing_was_added(hs):
    # a project that took no environment before T77 has no record: --no-env writes it alone
    env = _conda(hs)
    st, said = hs.init("roles --no-env", env)
    assert st == 0, said
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    df.write_text(text[:text.index("\n# the project's environment: none")])  # as before T77
    st, said = hs.init("roles --no-env", env)
    assert st == 0, said
    assert "nothing added to it" not in said
    assert "recorded in .agent-sandbox that this project has no environment" in said
    assert df.read_text() == text
