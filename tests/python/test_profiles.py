"""The installed profiles (agent_sandbox/core/profiles.py, T105): their names, which one a word names, what one's
files say. The engine has the names too, until Stage 5a, and is held to these."""

import os
import re

import pytest


from agent_sandbox.core import profiles
from agent_sandbox.core.contract import Contract

GOOD = ["ab", "a-b", "a_c", "claude", "x9", "agents"]
BAD = ["agent", "Foo", "aB", "9x", "_a", "-a", "a.b", "a b", "\u00e9", "a\u00e9", "*", ".hidden"]


@pytest.fixture
def d(tmp_path):
    for n in GOOD + BAD:
        (tmp_path / n).mkdir()
        (tmp_path / n / "profile.sh").write_text("")
    (tmp_path / "empty").mkdir()
    (tmp_path / "file").write_text("")
    return tmp_path


def test_the_names_are_those_of_a_shape_with_a_script_by_code_point(d):
    assert profiles.names(str(d)) == sorted(GOOD)
    assert profiles.names(str(d / "nowhere")) == []


WORDS = [*GOOD, *BAD, "empty", "file", "nosuch", "/x/y/claude", "./claude", "x/claude/", "/", ".", "..", "claude/profile.sh"]


def test_a_word_names_a_profile_by_its_last_part(d):
    assert {w: profiles.named(str(d), w) for w in WORDS} == {
        **dict.fromkeys(WORDS), **{w: w for w in GOOD}, "/x/y/claude": "claude", "./claude": "claude", "x/claude/": "claude"}
    assert profiles.named(str(d), "claude\n") is None and profiles.named(str(d), "") is None


def test_a_script_that_cannot_be_read_is_no_profile(d):
    if os.geteuid() == 0:
        pytest.skip("root reads every file")
    (d / "x9/profile.sh").chmod(0)
    assert "x9" not in profiles.names(str(d)) and profiles.named(str(d), "x9") is None


def test_a_profiles_files_say_nothing_where_there_are_none(d):
    c = profiles.contract_of(str(d), "ab", {"HOME": "/h"})
    assert c == Contract("ab", str(d / "ab"), "ab")
    (d / "ab/agent-sandbox").write_text("[agent]\nbase = ~/.x\n")
    (d / "ab/versions").write_text("1.0 pinned\n")
    c = profiles.contract_of(str(d), "ab", {"HOME": "/h"})
    assert (c.base.path, c.versions.pin) == ("/h/.x", "1.0")


# ---- the base ----

@pytest.fixture
def home(tmp_path):
    """A home with a store, a conda environment of a project's, and links: to the store, into it, to the home, to a directory of no one's, and out of the store. `.gnupg` is a link itself, to keys/gpg."""
    h = tmp_path / "top/home"
    for d in (".ssh/in", "plain", "keys/gpg", ".local/share/agent-sandbox/conda/envs/p/x"):
        (h / d).mkdir(parents=True)
    for name, to in {"to-store": ".ssh", "to-in": ".ssh/in", "to-home": ".", "to-plain": "plain", ".gnupg": "keys/gpg", ".ssh/out": "plain"}.items():
        (h / name).symlink_to(h / to)
    (tmp_path / "p/ab").mkdir(parents=True)
    return h


def based(home, base, more="", **environ):
    """The contract of a profile whose file names BASE, which has `T` for the directory of the home; with MORE lines."""
    own = home.parent.parent / "p/ab"
    (own / "agent-sandbox").write_text("[agent]\nbase = %s\nbase-env = AB_HOME\n%s" % (base.replace("T", str(home.parent)), more))
    return profiles.contract_of(str(own.parent), "ab", {"HOME": str(home), **environ})


WHY = "profile 'ab': %s/agent-sandbox: refusing [agent] base '%s'%s"
STORE, PLANE = ("('%%s' %%s %s '%%s')." % x for x in ("the secret store", "the sandbox's own control plane"))


def whole(path):
    return "(it would show all of '%s': / , $HOME or a parent of it)." % path


@pytest.mark.parametrize("base, why", [
    ("/", whole("/")), ("~", whole("~")), ("T", whole("T")), ("T/", whole("T")), ("~/plain/..", whole("~")),  # the root, the home, what is above it
    ("~/.ssh", STORE % ("~/.ssh", "is", "~/.ssh")), ("~/.ssh/in", STORE % ("~/.ssh/in", "is inside", "~/.ssh")), ("~/.config", STORE % ("~/.config", "contains", "~/.config/gcloud")),  # a protected place, in one, around one
    ("~/.local/bin", PLANE % ("~/.local/bin", "is", "~/.local/bin")), ("~/.local/state/agent-sandbox/ab", PLANE % ("~/.local/state/agent-sandbox/ab", "is inside", "~/.local/state/agent-sandbox")),  # asb's own
    ("~/.local/share/agent-sandbox/conda/envs/p/x", PLANE % ("~/.local/share/agent-sandbox/conda/envs/p/x", "is inside", "~/.local/share/agent-sandbox")),  # which a line of [connect] may name
    ("~/to-store", STORE % ("~/.ssh", "is", "~/.ssh")), ("~/to-in", STORE % ("~/.ssh/in", "is inside", "~/.ssh")), ("~/to-home", whole("~")),  # by where it leads, which is said
    ("~/to-plain/../.ssh", STORE % ("~/.ssh", "is", "~/.ssh")), ("~/to-home/.ssh", STORE % ("~/.ssh", "is", "~/.ssh")),
    ("~/.ssh/out", STORE % ("~/.ssh/out", "is inside", "~/.ssh")),  # by its name, though it leads out of there
    ("~/keys/gpg", STORE % ("~/keys/gpg", "is", "~/.gnupg")), ("~/keys", STORE % ("~/keys", "contains", "~/.gnupg")),  # where a protected place leads, and around that
])
def test_a_base_that_no_sandbox_is_given_refuses_the_file_and_the_place_is_named(home, base, why):
    c = based(home, base)
    at = os.path.normpath(base.replace("T", str(home.parent)).replace("~", str(home)))
    why = re.sub("'(T|~)", lambda m: "'" + str(home.parent if m[1] == "T" else home), why)
    assert c.refused == WHY % (c.directory, at, " " + why) and c.base.path == at
    moved = based(home, "~/plain", AB_HOME=base.replace("T", str(home.parent)))  # the variable's wins
    assert moved.refused == WHY % (c.directory, at, " (from AB_HOME) " + why)


@pytest.mark.parametrize("base", ["~/.ab", "~/plain", "~/to-plain", "~/.sshx", "~/.config/ab", "~/.local/share/ab", "/none/of/it", "T/x", "T/homex"])
def test_any_other_base_is_as_the_file_has_it(home, base):
    c = based(home, base)
    assert not c.refused and c.base.path == base.replace("T", str(home.parent)).replace("~", str(home))


def test_asbs_state_and_sessions_are_where_the_environment_puts_them(home):
    for name, value, base in ("XDG_STATE_HOME", home / "s", "~/s/agent-sandbox"), ("AGENT_SANDBOX_SESSION_BASE", home / "r", "~/r"):
        assert not based(home, base).refused and "refusing [agent] base" in based(home, base, **{name: str(value)}).refused


def test_a_file_that_is_refused_for_another_line_says_that_one_and_every_other_line_stands(home):
    c = based(home, "~/.ssh", "self-contained = no\ndaemon = d\n[channel:one]\n{base}/a\n")
    assert c.refused.endswith("[agent] self-contained = 'no' is not yes")
    c = based(home, "~/.ssh", "daemon = d\n[channel:one]\n{base}/a\n")
    assert c.refused == WHY % (c.directory, home / ".ssh", " " + STORE % (home / ".ssh", "is", home / ".ssh")) and c.daemon == ("d",) and [p.path for p in c.channels[0].paths] == [str(home / ".ssh/a")] and not c.said
    assert not based(home, "").refused
