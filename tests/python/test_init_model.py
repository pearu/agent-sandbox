"""Which model --init takes and where it runs, the clone's own identity, and --enable-gpu and --disable-gpu (T94, group 5):
what of these only the bats tests held that run the whole asb, which stay for its hand-over."""

import subprocess

import pytest

from init_harness import ROOT, Harness
from model_texts import Project
from test_init_env import MSG, tree_of


@pytest.fixture
def hs(tmp_path, capfd):
    return Harness(tmp_path, capfd)


def refused(hs, words, why, cwd=None):
    before = tree_of(hs.proj)
    assert hs.init(words, cwd=cwd) == (1, MSG + why + "\n")
    assert tree_of(hs.proj) == before


def test_a_model_that_is_not_there(hs):
    refused(hs, "nosuch", "no model 'nosuch' (%s/models/nosuch/agent-sandbox not found). Shipped: github market roles" % ROOT)


def test_a_model_whose_roles_share_an_initial(hs):
    pairs = hs.h / "m/pairs"
    pairs.mkdir(parents=True)
    (pairs / "agent-sandbox").write_text("[connect:planner-{n}]\n.asb/a/ = read-write\n[connect:prober-{n}]\n.asb/b/ = read-write\n")
    refused(hs, str(pairs), "roles 'planner' and 'prober' of model '%s' share the initial P, so their handles would collide; give the roles distinct initials" % pairs)


def test_a_model_that_clones_runs_at_the_top_of_a_repository(hs):
    sub, bare = hs.p("sub"), hs.h / "bare"
    sub.mkdir()
    bare.mkdir()
    why = "model 'roles' clones the project, so it runs at the top of a git repository; %s is "
    refused(hs, "roles --no-env", why % sub + "inside the one at %s -- run it there." % hs.proj, cwd=sub)
    refused(hs, "roles --no-env", why % bare + "not in one.", cwd=bare)
    st, out = hs.init("github --no-env", cwd=sub)  # one that clones nothing runs anywhere
    assert st == 0, out
    assert (sub / ".agent-sandbox").is_file() and not hs.p(".agent-sandbox").exists() and list(bare.iterdir()) == []


def test_a_clone_has_your_identity_in_its_own_config(hs):
    st, out = hs.init("roles --no-env")
    assert st == 0, out
    got = subprocess.run(["git", "config", "-f", str(hs.p(".asb/git/1/config")), "--get-regexp", "^user[.]"], stdout=subprocess.PIPE, check=True)
    assert got.stdout.decode() == "user.name tester\nuser.email tester@example.org\n"


CARDS = "#devices = /dev/nvidiactl /dev/nvidia-uvm /dev/nvidia-uvm-tools /dev/nvidia0"


@pytest.mark.parametrize("words, mode, roles", [
    ("github --disable-gpu --no-env", "off", ["gh-*"]),  # which covers gh-fix-* and the others
    ("roles --disable-gpu --no-env", "off", ["planner-*", "implementer-*", "reviewer-*", "supervisor", "gate", "setup"]),
    ("roles --enable-gpu --no-env", "on", ["planner-*", "implementer-*", "reviewer-*", "supervisor", "gate", "setup"])])
def test_a_gpu_line_for_the_models_roles_the_broadest_patterns_only(hs, words, mode, roles):
    st, out = hs.init(words)
    assert st == 0, out
    text = Project(hs).dot.text
    got = {}
    for block in text.split("\n[")[1:]:
        head, _, body = block.partition("\n")
        if head.startswith("gpu:"):
            got[head.split("]")[0][4:]] = [x for x in map(str.strip, body.split("\n")) if x.startswith(("mode", "#devices"))]
    # on, commented out, how to give a role one card and not every one (#335)
    assert got == {r: ["mode = " + mode] + ([CARDS] if mode == "on" else []) for r in roles}
