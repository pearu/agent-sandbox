"""--init and an unsuffixed section of the user's own that has a line a model's common
section has too (T98; rerun.old_blocks): it is the user's where the record names the model,
whose sections were then per role from the start; without a record --init cannot tell it
from what an old --init wrote, refuses, and says what to do in both cases."""

import os
import shutil

import pytest

from init_harness import ROOT, Harness
from test_init_noenv import _conda


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path / "h", capfd)
    yield h
    h.stop()


STRICT = "[net]\nmode = strict\n"
TWO = "[net]\nhost-port = 5432\nmode = strict\n"
OLD = STRICT + "[connect:supervisor]\nproject = read-only\n"  # an old --init roles left it: no marks, no record


@pytest.mark.parametrize("own", [STRICT, TWO, "[net]\nmode = open\n", "[net]\ngit = fetch\n"])
@pytest.mark.parametrize("again", ["roles", "github", "market"])
def test_the_users_section_stays_theirs_at_every_init_after_the_first(hs, own, again):
    df = hs.p(".agent-sandbox")
    df.write_text(own)
    st, out = hs.init("roles")
    assert st == 0, out
    assert df.read_text().replace("\n\t", "\n").startswith(own)  # --init indents a section's items
    first = df.read_bytes()
    st, out = hs.init(again)
    assert st == 0, out
    if again == "roles":
        assert df.read_bytes() == first
    else:
        assert df.read_bytes().startswith(first) and df.read_bytes() != first
        assert hs.init("roles")[0] == 0


def test_a_section_the_user_adds_after_an_init_is_theirs_too(hs):
    assert hs.init("roles")[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text() + "\n" + STRICT)
    before = df.read_bytes()
    st, out = hs.init("roles")
    assert st == 0, out
    assert df.read_bytes() == before


@pytest.mark.parametrize("model", ["roles", "github"])
def test_without_a_record_it_is_refused_and_both_ways_on_are_said(hs, model):
    df = hs.p(".agent-sandbox")
    df.write_text(OLD)
    st, out = hs.init(model)
    assert st == 1
    assert ("--init: this .agent-sandbox has unsuffixed what looks like model 'roles''s common sections, as an old --init "
            "wrote them: [net] block at line 1. It reaches every role of every model. If an --init wrote it, remove it (or "
            "start from a fresh file) and run --init again, which writes it per role pattern of the model. If it is yours, "
            "move its lines under the roles they are for, such as [net:ROLE], and run --init again") in out
    assert df.read_text() == OLD
    assert not hs.p(".asb").exists()


@pytest.mark.parametrize("text", [OLD.replace(STRICT, ""), OLD.replace("[net]", "[net:supervisor]")], ids=["removed", "moved"])
def test_each_way_on_is_one(hs, text):
    hs.p(".agent-sandbox").write_text(text)
    st, out = hs.init("roles")
    assert st == 0, out


def test_a_record_of_another_model_does_not_vouch_for_this_one(hs):
    # github ran here; the roles block is still one that --init cannot tell
    assert hs.init("github")[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(OLD + df.read_text())
    before = df.read_bytes()
    st, out = hs.init("github")
    assert st == 1 and "looks like model 'roles''s common sections" in out
    assert df.read_bytes() == before


def test_a_copy_of_the_model_elsewhere_is_known_by_its_name(hs, tmp_path):
    shutil.copytree(os.path.join(ROOT, "models/roles"), tmp_path / "mine/roles")
    hs.p(".agent-sandbox").write_text(STRICT)
    assert hs.init(str(tmp_path / "mine/roles"))[0] == 0
    before = hs.p(".agent-sandbox").read_bytes()
    st, out = hs.init(str(tmp_path / "mine/roles"))
    assert st == 0, out
    assert hs.p(".agent-sandbox").read_bytes() == before


def test_an_old_files_block_is_refused_before_the_environment_is_read(hs, tmp_path):
    # P1's ruling 486, point 4: no new legacy reading, --no-env's removal included
    env = _conda(hs, tmp_path / "conda")
    df = hs.p(".agent-sandbox")
    df.write_text("[conda]\nprefix = %s\n\n[connect:supervisor]\nproject = read-only\n" % (tmp_path / "conda/envs/dev"))
    before = df.read_bytes()
    st, out = hs.init("roles --no-env", env)
    assert st == 1
    assert "[conda] block at line 1. It reaches every role" in out
    assert "names an environment" not in out
    assert df.read_bytes() == before


def test_no_env_leaves_the_users_own_conda_section_to_the_user(hs, tmp_path):
    env = _conda(hs, tmp_path / "conda")
    assert hs.init("roles --env dev", env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text("[conda]\nprefix = %s\n\n" % (tmp_path / "conda/envs/dev") + df.read_text())
    before = df.read_bytes()
    st, out = hs.init("roles --no-env", env)
    assert st == 1
    assert "common sections" not in out
    assert "--no-env, and .agent-sandbox names an environment" in out and "remove them yourself" in out and "line 2" in out
    assert df.read_bytes() == before
