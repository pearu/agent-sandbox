"""What no sandbox is given (agent_sandbox/core/protected.py, #504, Stage 5a). By hand; and over every place that is listed."""

import os
import re

import pytest

from agent_sandbox.core.contract import MODES
from agent_sandbox.core.protected import CONTROL, SECRET, Guard, agents_own

LOGIN = ".credentials.json"
STORES = ["~/.ssh", "~/.gnupg", "~/.aws", "~/.azure", "~/.kube", "~/.docker", "~/.password-store", "~/.config/gcloud", "~/.config/sops", "~/.config/gh", "~/.local/share/keyrings", "~/.netrc", "~/.git-credentials", "~/.npmrc", "~/.pypirc"]
PLANE = ["~/.config/agent-sandbox", "~/.mitmproxy", "~/.local/share/agent-sandbox", "~/.local/bin", "~/.config/systemd", "%S"]
LISTED = STORES + PLANE
CONDA = "~/.local/share/agent-sandbox/conda"
PATHS = [*LISTED, *(x + "/in/it" for x in LISTED), *(x + "x" for x in LISTED), *sorted({os.path.dirname(x) for x in LISTED[:-1]}), "%T", "%Tx", "/usr", "/etc/ssl", "~x", "~/d", "~/.config/x", "~/.local/x", "%S/../y",
         CONDA, CONDA + "/envs", CONDA + "/envs/p", CONDA + "/envs/p/x", CONDA + "/envs/p/x/bin", CONDA + "/pkgs/p/x", CONDA + "x/envs/p/x", "~/.local/share/agent-sandbox/micromamba",
         "~/.claude", "~/.claude/x", "~/.claudex", "~/.claude/" + LOGIN, "~/.claude/" + LOGIN + "/x", "~/.claude/" + LOGIN + "x", "~/.claude/skills",
         "~/link", "~/link/" + LOGIN, "~/link/x", "~/to-store", "~/to-store/id", "~/to-home", "~/to-env", "~/to-d"]


@pytest.fixture(scope="module")
def guard(tmp_path_factory):
    """That of a home with a store, an agent's directory, an environment under asb's root, and links to each."""
    home = tmp_path_factory.mktemp("top") / "home"
    for d in (".ssh", ".claude/skills", "d", CONDA[2:] + "/envs/p/x/bin"):
        (home / d).mkdir(parents=True)
    for name, to in {"link": ".claude", "to-store": ".ssh", "to-home": ".", "to-env": CONDA[2:] + "/envs/p/x", "to-d": "d"}.items():
        (home / name).symlink_to(home / to)
    return Guard(str(home), str(home / ".local/state/agent-sandbox"), str(home / CONDA[2:]), str(home / ".claude"), (LOGIN,))


def at(p, g):
    """The place P, by its name: `~` the home, %T what holds it, %S asb's state directory."""
    return os.path.normpath(p.replace("%S", g.state).replace("%T", os.path.dirname(g.home)).replace("~", g.home, 1))


def test_the_agents_own_paths_are_its_directory_what_holds_it_and_its_login(guard):
    """By a path's name and by where it leads; and no other of PATHS."""
    own = {p for p in PATHS if agents_own(at(p, guard), guard.base, guard.logins)}
    assert own == {"~", "%T", "~/to-home", "~/.claude", "~/link", *(x + "/" + LOGIN for x in ("~/.claude", "~/link")), "~/.claude/" + LOGIN + "/x"}


def test_the_root(guard):
    """It holds every place."""
    place = guard.protected("/", "read-only")
    assert place is not None and place.how == "contains" and "contains the agent's state directory" in agents_own("/", guard.base, ())


def test_of_several_places_the_first_in_their_order_is_named(guard):
    assert str(guard.protected(at("~/.config", guard))) == "contains the secret store '%s/.config/gcloud'" % guard.home


def test_the_places_are_these():
    assert ["~/" + x for x in (*SECRET, *CONTROL)] == LISTED[:-1]  # the last is asb's state, which is a guard's to say


@pytest.mark.parametrize("place", LISTED)
def test_a_place_what_is_in_it_and_what_holds_it(guard, place):
    """In every mode, whoever asks; but for the user's commands, which are there to be run."""
    p = at(place, guard)
    for mode in ("", *MODES):
        for declared in (False, True):
            readable = place == "~/.local/bin" and mode == "read-only"
            for path, how in (p, "is"), (p + "/x", "is inside"):
                got = guard.protected(path, mode, declared)
                assert got is None if readable else got is not None and (got.how, got.path) == (how, p)
            above = guard.protected(os.path.dirname(p), mode, declared)
            assert above is not None and above.how == "contains" or os.path.dirname(p) == guard.home
            assert guard.protected(p + "x", mode, declared) is None


@pytest.fixture
def elsewhere(tmp_path):
    """A home by a link to it, with a store, asb's own configuration, its state, its conda root and the user's commands each a link."""
    home, real = tmp_path / "home", tmp_path / "real"
    for name, to in {".ssh": "ssh", ".config/agent-sandbox": "conf", ".local/bin": "bin", "state": "st", "conda": "cr"}.items():
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (real / to / "envs/p/x").mkdir(parents=True)
        (home / name).symlink_to(real / to)
    (tmp_path / "hl").symlink_to(home)
    return Guard(str(tmp_path / "hl"), str(home / "state"), str(home / "conda")), home, real


def test_a_place_is_protected_where_it_leads_too(elsewhere):
    """The store itself by any of its names, what is in it, and what holds it; and it is said by the name that it is listed by."""
    g, home, real = elsewhere
    top = g.home
    for path in top + "/.ssh", str(real / "ssh"):
        for mode in ("", *MODES):
            assert str(g.protected(path, mode, True)) == "is the secret store '%s/.ssh'" % top, path
    assert "is the secret store" in g.source(str(home / ".ssh"), "read-only")  # a third name of it, which is judged by where it leads
    assert str(g.protected(str(real / "ssh/id"), "read-only", True)) == "is inside the secret store '%s/.ssh'" % top and str(g.protected(str(real), "read-only", True)) == "contains the secret store '%s/.ssh'" % top
    assert str(g.protected(str(real / "conf"), "read-only", True)) == "is the sandbox's own control plane '%s/.config/agent-sandbox'" % top and str(g.protected(str(real / "st"), "own", True)) == "is the sandbox's own control plane '%s'" % (home / "state")
    assert g.protected(str(real / "sshx"), "own", True) is None and g.whole(str(home)) and g.whole(top) and not g.whole(str(real))


def test_what_holds_a_place_by_its_own_name_is_the_users_alone(elsewhere):
    """The home by its name and by where it is, and what is above either; asb's state, wherever it is put. Not a directory that is a place, or in one, and not one that holds a place by where that leads."""
    g, home, real = elsewhere
    for directory in g.home, str(home), str(home.parent), "/", str(home / ".config"), g.home + "/.config", str(home / ".local"):
        assert g.users_alone(directory) and g.users_own(directory + "/l"), directory
    for directory in str(home / ".ssh"), str(home / ".config/agent-sandbox"), str(home / ".local/bin/x"), str(home / "d"), str(real), str(real / "ssh"), str(real / "conf/x"):
        assert not g.users_alone(directory), directory
    assert not g.users_own(str(real / "l")) and g.protected(str(real), "read-write").how == "contains"
    assert not g.users_alone(str(real / "x")) and g._replace(state=str(real / "x/state")).users_alone(str(real / "x"))
    assert not g._replace(state=str(home / ".config/agent-sandbox/a/state")).users_alone(str(home / ".config/agent-sandbox/a"))
    moved = g._replace(state=g.home + "/.state/in/it")  # under the home, by the home's other name too
    assert moved.users_alone(str(home / ".state")) and moved.users_alone(g.home + "/.state/in") and not moved.users_alone(str(home / ".state/in/it"))


def test_the_two_exceptions_by_where_they_lead(elsewhere):
    g, _, real = elsewhere
    assert g.protected(str(real / "bin"), "read-only", True) is None and g.protected(str(real / "bin/x"), "read-only", True) is None and g.protected(str(real / "bin"), "copy", True) is not None
    under = g._replace(root=g.home + "/.config/agent-sandbox/conda")
    (real / "conf/conda/envs/p/x").mkdir(parents=True)
    for root in g.home + "/.config/agent-sandbox", str(real / "conf"):
        assert under.protected(root + "/conda/envs/p/x/bin", "read-write", True) is None and under.protected(root + "/conda/envs/p", "read-only", True) is not None


@pytest.mark.parametrize("home", ["%H/", "%H//", "/%H", "%H/."])
def test_a_home_that_is_written_otherwise(guard, home):
    g = guard._replace(home=home.replace("%H", guard.home))
    assert str(g.protected(guard.home + "/.ssh", "read-only", True)).startswith("is the secret store") and g.whole(guard.home) and g.whole(os.path.dirname(guard.home)) and not g.whole(guard.home + "/d")


def test_a_source_is_judged_by_its_name_too(guard):
    """What a store's own name leads out of it shows is the store's."""
    os.symlink(guard.home + "/d", guard.home + "/.ssh/out")
    assert guard.source(guard.home + "/.ssh/out", "read-only") == " ('%s/.ssh/out' is inside the secret store '%s/.ssh')." % (guard.home, guard.home) and guard.source(guard.home + "/d", "read-only") == ""


def test_a_place_that_an_environment_is_or_holds_is_protected_in_it_too(guard):
    """asb's state directory may be put anywhere."""
    env = guard.root + "/envs/p/x"
    for state, how in (env, "is"), (env + "/state", "contains"):
        assert str(guard._replace(state=state).protected(env, "read-only", True)) == "%s the sandbox's own control plane '%s'" % (how, state)


def test_a_projects_environment_is_none_for_a_declaration_alone(guard):
    env = guard.root + "/envs/p/x"
    assert guard.protected(env, "read-write", declared=True) is guard.protected(env + "/bin", "own", declared=True) is None
    assert guard.protected(env, "read-only") is not None and guard.protected(env) is not None
    for shallower in ("", "/envs", "/envs/p", "/pkgs/p/x"):
        assert guard.protected(guard.root + shallower, "read-only", declared=True) is not None


def test_the_home_and_what_holds_it(guard):
    up = os.path.dirname(guard.home)
    assert [guard.whole(p) for p in ("/", guard.home, up, guard.home + "/d", guard.home + "x", up + "/x")] == [True] * 3 + [False] * 3


def test_a_source_is_judged_by_where_it_leads_too(guard):
    h = guard.home
    assert guard.source(h + "/to-d", "read-write") == guard.source(h + "/to-env", "read-write") == guard.source(h + "/d", "copy") == ""
    assert guard.source(h + "/to-store/id", "read-only") == " ('%s/.ssh/id' is inside the secret store '%s/.ssh')." % (h, h)
    assert guard.source(h + "/to-home", "read-only") == " (it would show all of '%s': / , $HOME or a parent of it)." % h
    assert re.match(": '%s/.claude' is the agent's state directory" % re.escape(h), guard.source(h + "/link", "read-only"))


def test_the_login_in_a_directory_of_the_agents():
    for p, login in ("/b/d", "d"), ("/b/d/x", "d"), ("/b/dx", ""), ("/b", ""):
        assert ("is the agent's login ('d' in" in agents_own(p, "/b", ("d/",))) == bool(login)
    assert agents_own("/", "", ("d",)) == ""  # the profile has no such directory


def test_an_agents_directory_that_is_a_link(guard):
    """It is that directory by either name."""
    h = guard.home
    for path, how in (h + "/link", "is"), (h + "/.claude", "is"), (h, "contains"):
        assert agents_own(path, h + "/link", (LOGIN,)).startswith("'%s' %s the agent's state directory" % (path, how))
    assert "is the agent's login" in agents_own(h + "/.claude/" + LOGIN, h + "/link", (LOGIN,))
