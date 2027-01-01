"""Conda's environment and its package cache as places of a launch (agent_sandbox/launch/plan.py's conda, #504, Stage 5a): judged, opened and bound as a declared path is, by the launch's whole question.

By clause, by hand: what no sandbox is given; which links are asked about, by where they stand; a cache that is missing; their place in the order; `native`. With a path turned while the launch runs. And over hosts and lines drawn at random."""

import os
import pathlib
import random
import shutil

import pytest

from agent_sandbox import trust
from agent_sandbox.core import Refused, policy
from agent_sandbox.core.mounts import Shown
from agent_sandbox.core.protected import Guard
from agent_sandbox.launch import made, reach
from mounts_harness import mounting
from plan_harness import World
from reach_harness import Place

DRAWS = 200
CACHE = "~/.cache/agent-sandbox/conda-pkgs"


@pytest.fixture
def w(tmp_path):
    w = World(tmp_path)
    for d in ("./e", "~/envs/e", "~/o/e", "../ext/e"):
        os.makedirs(at(w, d))
    w.on_disk()
    return w


def at(w, text):
    """../ is beside the home, and the rest as the harness has it."""
    return str(w.top / text[3:]) if text.startswith("../") else w.path(text)


def bound(w, args, place):
    """Each mount at a PLACE, in their order, by bwrap's words: the option and the source."""
    return [(args[n - 2].removeprefix("--"), w.said(args[n - 1])) for n in range(2, len(args)) if args[n] == w.path(place) and mounting(args[n - 2])]


def on_record(w, place):
    """Has the view that a launch left a place at PLACE, about which a review asks?"""
    return place in [p.at for p in Shown.read(w.view, str(w.state)).places]


def said(capfd):
    return [x.removeprefix("agent-sandbox: ") for x in capfd.readouterr().err.splitlines()]


# ---- what is given ----

@pytest.mark.parametrize("mode, option", [("read-only", "ro-bind-judged"), ("read-write", "bind-judged")])
def test_both_are_bound_as_they_were_judged_and_a_missing_cache_is_made(w, mode, option):
    status, got, args = w.ask(conda=("./e", mode, CACHE))
    assert status == 0 and os.path.isdir(w.path(CACHE))
    assert (bound(w, args, "./e"), bound(w, args, CACHE)) == ([(option, "./e")], [("bind-judged", CACHE)])
    assert got["hosts"] == [] and not on_record(w, w.path("./e")) and not on_record(w, w.path(CACHE))  # no line's: nothing for the briefing, nor for a review


@pytest.mark.parametrize("path", ["~/f", "~/none"])
def test_an_environment_that_is_no_directory_is_no_place(w, path):
    status, _, args = w.ask(conda=(path, "read-only", ""))
    assert status == 0 and w.path(path) not in args


# ---- the links on the way, by where they stand ----

LINKS = {  # each link, the place through it, where it leads; is it asked about?
    "in the home": ("~/envs2", "~/o", "~/envs2/e", "~/o/e", False),
    "the home's own .cache": ("~/.cache", "~/o", CACHE, "~/o/agent-sandbox/conda-pkgs", False),
    "above the home": ("../data", "~/o", "../data/e", "~/o/e", False),
    "below a directory of the home": ("~/.cache/agent-sandbox", "~/o", CACHE, "~/o/conda-pkgs", True),
    "at the place itself": (CACHE, "~/o", CACHE, "~/o", True),
    "in the project": ("./l", "~/o", "./l/e", "~/o/e", True),
    "at the place, in the project": ("./l", "~/o/e", "./l", "~/o/e", True),
    "elsewhere": ("../ext/l", "~/o", "../ext/l/e", "~/o/e", True),
    "in a directory that holds a protected place": ("~/.local/share/l", "~/o", "~/.local/share/l/e", "~/o/e", False),
    "in the agent's own directory": ("~/.pr/l", "~/o", "~/.pr/l/e", "~/o/e", True),
    "in a role's store": ("~/.local/state/agent-sandbox/pr/x/l", "~/o", "~/.local/state/agent-sandbox/pr/x/l/e", "~/o/e", True),
    "in asb's state": ("~/.local/state/agent-sandbox/l", "~/o", "~/.local/state/agent-sandbox/l/e", "~/o/e", True),
}


@pytest.mark.parametrize("what", ["environment", "cache", "base"])
@pytest.mark.parametrize("where", LINKS)
def test_a_link_is_the_users_own_where_no_role_is_given_the_directory_and_any_other_is_asked_about(w, where, what, capfd):
    link, to, place, leads, asks = LINKS[where]
    link, place, leads = at(w, link), at(w, place), at(w, leads)
    os.makedirs(leads, exist_ok=True)
    os.makedirs(os.path.dirname(link), exist_ok=True)
    os.symlink(w.path(to), link)
    conda, base = (place, "read-only", "") if what == "environment" else ("", "read-only", place if what == "cache" else ""), place if what == "base" else ""
    was = w.tree_modes()
    status, _, args = w.ask(conda=conda, base=base)
    if asks:
        text = said(capfd)
        assert status == 1 and text[0].startswith("connect: %s is reached through a symbolic link (%s -> " % (place.replace(str(w.home), "~"), link)) and "Refusing to launch until it is reviewed" in text[-1]
        assert w.tree_modes() == was and on_record(w, place)
        w.approve(place, "read-write" if what == "cache" else "read-only")
        status, _, args = w.ask(conda=conda, base=base)
    assert status == 0
    bind = "bind-judged" if what == "cache" else "ro-bind-judged"
    n = next(n for n, x in enumerate(args) if x == "--" + bind and args[n + 1] == leads)
    assert args[n + 2] == (leads if place.startswith((str(w.project), w.path("~/.pr"))) else place)  # where the role is shown the link, the mount is where it leads
    if not asks:
        assert not on_record(w, place) and not trust.judge(str(w.project), str(w.top / "profiles"), "asb", "pr", {"HOME": str(w.home)})[1].links.waiting().links


@pytest.mark.parametrize("what", ["environment", "cache"])
def test_a_link_in_a_directory_that_holds_a_protected_place_by_where_it_leads_is_asked_about(w, what, capfd):
    for d in "~/o/e", "~/keys/g":
        os.makedirs(w.path(d), exist_ok=True)
    w.link("~/.gnupg", "~/keys/g")
    w.link("~/keys/l", "~/o")
    conda = (w.path("~/keys/l/e"), "read-only", "") if what == "environment" else ("", "read-only", w.path("~/keys/l/e"))
    status, _, _ = w.ask(conda=conda)
    assert status == 1 and said(capfd)[0].startswith("connect: ~/keys/l/e is reached through a symbolic link (%s -> " % w.path("~/keys/l")) and on_record(w, w.path("~/keys/l/e"))
    w.approve("~/keys/l/e", "read-write" if what == "cache" else "read-only")
    assert w.ask(conda=conda)[0] == 0


SPELLED = ("{0}/{1}/", "{0}//{1}", "{0}/./{1}", "{0}/{1}/.", "/{0}/{1}", "{0}/../{2}/{1}")  # by the shell's variables: of a path, the directory, what is in it, and the directory's name


@pytest.mark.parametrize("spelled", SPELLED)
def test_an_environment_is_judged_however_the_shell_spells_it_and_has_that_name_inside(w, spelled, capfd):
    top, name = os.path.split(w.path("~/envs/e"))
    path = spelled.format(top, name, os.path.basename(top))
    for mode, bind in ("read-only", "--ro-bind-judged"), ("read-write", "--bind-judged"):
        status, _, args = w.ask(conda=(path, mode, ""))
        assert status == 0 and args[args.index(path) - 2:][:3] == [bind, w.path("~/envs/e"), path]
    os.rename(w.path("~/envs/e"), w.path("~/envs/was"))
    w.link("~/envs/e", "~/o/e")
    capfd.readouterr()
    assert w.ask(conda=(path, "read-write", ""))[0] == 1
    assert "~/envs/e is reached through a symbolic link (%s -> %s)" % (w.path("~/envs/e"), w.path("~/o/e")) in said(capfd)[0] and on_record(w, w.path("~/envs/e"))
    w.approve("~/envs/e", "read-write")
    args = w.ask(conda=(path, "read-write", ""))[2]
    assert args[args.index(path) - 2:][:3] == ["--bind-judged", w.path("~/o/e"), path]


def test_what_is_above_a_link_is_what_the_kernel_finds_there(w):
    """~/l/../e by a link of the user's: what is beside where it leads, and not beside the link."""
    w.link("~/l", "~/o/in")
    path = w.path("~/l/../e")
    args = w.ask(conda=(path, "read-only", ""))[2]
    assert args[args.index(path) - 2:][:3] == ["--ro-bind-judged", w.path("~/o/e"), path]


def test_of_two_links_on_one_way_one_that_is_asked_about_is_enough(w, capfd):
    w.link("~/.cache", "~/o")
    w.link("~/o/agent-sandbox", "~/d")
    os.mkdir(w.path("~/d/conda-pkgs"))
    assert w.ask(conda=("", "read-only", CACHE))[0] == 1
    assert "(%s -> %s, %s -> %s)" % tuple(w.path(x) for x in ("~/.cache", "~/o", "~/o/agent-sandbox", "~/d")) in said(capfd)[0]


def test_nobody_is_asked_where_the_role_has_what_the_link_leads_to(w):
    w.link("./l", "~/o")
    assert w.ask("~/o/ = read-only", conda=("./l/e", "read-only", ""))[0] == 0
    assert w.ask("~/o/ = read-only", conda=("./l/e", "read-write", ""))[0] == 1  # not in that mode


def test_the_home_is_the_users_by_the_link_that_it_is_too(tmp_path):
    """A home that lies elsewhere: a link in it is met by its real path."""
    w = World(tmp_path)
    w.on_disk()
    os.rename(w.home, w.top / "real")
    os.symlink(w.top / "real", w.home)
    w.link("~/.cache", "~/o")
    status, _, args = w.ask(conda=("", "read-only", CACHE))
    assert status == 0 and os.path.isdir(w.path("~/o/agent-sandbox/conda-pkgs"))
    n = args.index("--bind-judged", args.index("--tmpfs"))
    assert (str(w.top / "real/o/agent-sandbox/conda-pkgs"), w.path(CACHE)) in list(zip(args[n:], args[n + 1:], strict=False))


def test_no_review_asks_about_the_links_in_an_environment(w):
    w.link("./e/lib", "~/o")
    assert w.ask("./e/ = own", conda=("./e", "read-only", ""))[0] == 0 and w.ask(conda=("~/envs/e", "read-only", ""))[0] == 0
    w.link("~/envs/e/lib", "~/o")
    assert w.ask(conda=("~/envs/e", "read-only", ""))[0] == 0
    assert w.path("~/envs/e/lib") not in [x.path for x in trust.judge(str(w.project), str(w.top / "profiles"), "asb", "pr", {"HOME": str(w.home)})[1].links.waiting().links]


# ---- the base, asb's micromamba, conda's own files ----

@pytest.mark.parametrize("spelled", ["{0}/{1}", *SPELLED])
def test_the_base_is_bound_read_only_before_the_environment_in_it_however_the_shell_spells_it(w, spelled, capfd):
    os.makedirs(w.path("~/mm/envs/k"))
    base = spelled.format(w.path("~"), "mm", os.path.basename(w.home))
    args = w.ask(base=base, conda=(base + "/envs/k", "read-write", ""))[2]
    mounts = list(zip(args, args[1:], args[2:], strict=False))
    assert mounts.index(("--ro-bind-judged", w.path("~/mm"), base)) < mounts.index(("--bind-judged", w.path("~/mm/envs/k"), base + "/envs/k"))
    w.link("~/dev/mm", "~/mm")
    base = spelled.format(w.path("~/dev"), "mm", "dev")
    capfd.readouterr()
    assert w.ask(base=base)[0] == 1 and "~/dev/mm is reached through a symbolic link (%s -> %s)" % (w.path("~/dev/mm"), w.path("~/mm")) in said(capfd)[0]


@pytest.mark.parametrize("env", ["~/mm", "~/mm/", "~//mm"])
def test_a_base_that_is_the_environment_is_bound_once_as_that(w, env):
    os.makedirs(w.path("~/mm"))
    args = w.ask(base="~/mm", conda=(env, "read-write", ""))[2]
    assert [args[n - 1] for n, x in enumerate(args) if x == w.path("~/mm") and mounting(args[n - 1])] == ["--bind-judged"]


def test_asbs_own_root_and_its_micromamba_are_asbs_wherever_the_home_has_them(w):
    """Both are in its own directory, which no line may name; and a link that the user has at ~/.local/share is not asked about."""
    share = "~/.local/share/agent-sandbox"
    os.makedirs(w.path("~/disk/agent-sandbox/conda/envs/P/e"))
    os.makedirs(w.path("~/disk/agent-sandbox/micromamba/bin"))
    pathlib.Path(w.path("~/disk/agent-sandbox/micromamba/bin/micromamba")).touch(0o755)
    w.link("~/.local/share", "~/disk")
    w.root = share + "/conda"
    status, _, args = w.ask(base=share + "/conda", tool=share + "/micromamba/bin", conda=(share + "/conda/envs/P/e", "read-only", ""))
    assert status == 0
    for x in "conda", "micromamba/bin", "conda/envs/P/e":
        assert bound(w, args, share + "/" + x) == [("ro-bind-judged", "~/disk/agent-sandbox/" + x)]
    assert w.ask(base=share + "/conda/envs/P")[0] == 1  # no more than the root itself
    assert w.ask(base=share + "/other")[0] == 0 and w.ask(base="~/disk/agent-sandbox")[0] == 1  # what is not there is no base; and what is beside the root is asb's control plane


def test_condas_own_files_are_read_only_and_one_by_a_link_of_the_home_is_followed(w):
    pathlib.Path(w.path("~/dotfiles")).mkdir()
    pathlib.Path(w.path("~/dotfiles/rc")).write_text("channels: []")
    w.link("~/.condarc", "~/dotfiles/rc")
    pathlib.Path(w.path("~/.mambarc")).write_text("")
    args = w.ask(base="~/envs")[2]
    assert (bound(w, args, "~/.condarc"), bound(w, args, "~/.mambarc")) == ([("ro-bind-judged", "~/dotfiles/rc")], [("ro-bind-judged", "~/.mambarc")])
    os.unlink(w.path("~/.mambarc"))
    os.mkdir(w.path("~/.mambarc"))
    assert not bound(w, w.ask(base="~/envs")[2], "~/.mambarc")  # no file


@pytest.mark.parametrize("what", ["base", "configuration"])
def test_neither_the_base_nor_a_file_of_condas_may_be_a_protected_place(w, what, capfd):
    os.mkdir(w.path("~/.gnupg"))
    pathlib.Path(w.path("~/.netrc")).write_text("")
    w.link("~/kept", "~/.gnupg")
    w.link("~/.condarc", "~/.netrc") if what == "configuration" else None
    assert w.ask(base="~/kept" if what == "base" else "~/envs")[0] == 1
    assert said(capfd)[0].startswith("conda's %s: refusing '%s' ('" % (what, "~/kept" if what == "base" else "~/.condarc"))


# ---- a cache that is missing ----

def test_a_missing_cache_is_made_through_the_users_own_link_and_through_no_other(w, capfd):
    w.link("~/.cache", "~/o")
    assert w.ask(conda=("", "read-only", CACHE))[0] == 0 and os.path.isdir(w.path("~/o/agent-sandbox/conda-pkgs"))
    w.link("./l", "~/d")
    was = w.tree_modes()
    capfd.readouterr()
    assert w.ask(conda=("", "read-only", "./l/new"))[0] == 1 and w.tree_modes() == was
    assert said(capfd) == ["connect: %s: its source %s is missing, and its way goes through a symbolic link (%s -> %s); nothing is made through a link. Make the source on the host, or remove the link. Refusing to launch"
                           % (w.path("./l/new"), w.path("./l/new"), w.path("./l"), w.path("~/d"))]


@pytest.mark.parametrize("cache", ["~/f", "~/f/pkgs"])
def test_a_cache_that_cannot_be_made_refuses_and_says_so(w, cache, capfd):
    assert w.ask(conda=("", "read-only", cache))[0] == 1
    assert said(capfd) == ["cannot create the sandbox conda package cache '%s' (set AGENT_SANDBOX_CONDA_PKGS): something other than a directory is there, or on its way" % w.path(cache)]


def test_a_refused_launch_leaves_no_cache(w):
    w.link("./l", "~/o")
    was = w.tree_modes()
    assert w.ask("./l/in/ = read-only", conda=("", "read-only", CACHE))[0] == 1 and w.tree_modes() == was


# ---- what no sandbox is given ----

GIVEN_TO_NONE = ("~/.ssh", "~/.ssh/pkgs", "~/.config/agent-sandbox", "~/.local/bin/x", "~/.local/state/agent-sandbox/pr", "~", "/")


@pytest.mark.parametrize("path", GIVEN_TO_NONE)
@pytest.mark.parametrize("by", ["its name", "a link of the user's own", "a link in the project"])
def test_a_protected_place_is_refused_by_its_name_and_by_where_a_link_leads(w, path, by, capfd):
    os.makedirs(w.path(path), exist_ok=True)
    cache = {"its name": path, "a link of the user's own": "~/l", "a link in the project": "./l"}[by]
    if cache != path:
        w.link(cache, path)
    was = w.tree_modes()
    assert w.ask(conda=("", "read-only", cache))[0] == 1 and w.tree_modes() == was
    assert said(capfd)[0].startswith("conda's package cache: refusing '%s' (" % w.path(cache).replace(str(w.home), "~"))


def test_the_written_and_the_unwritten_are_judged_at_the_lines_answer(tmp_path):
    """What is written, in play or not, and under `native` too; the environment that is active and the default cache where conda is in play, and not under `native`, which has the home whole."""
    p = Place(tmp_path)
    home = str(p.home)
    guard = Guard(home, home + "/.local/state/agent-sandbox", home + "/.local/share/agent-sandbox/conda")
    old = guard.root + "/envs/old"

    def why(file, native=False, environ=None, words=(), **asb):
        r, view = p.reach(file, *words, environ=environ, **asb), policy.read(file).for_role("a")
        try:
            reach.judged(r, view, guard, str(p.project), native)
        except Refused as e:
            assert e.status == 1
            return e.messages[0].replace(home, "~")
        return ""
    for native in False, True:
        assert why("[conda]\npkgs = ~/.ssh\n", native) == "[conda] pkgs = ~/.ssh: refusing '~/.ssh' ('~/.ssh' is the secret store '~/.ssh')."
        assert why("[conda:a]\nprefix = ~/.aws/e\n", native) == "[conda:a] prefix = ~/.aws/e: refusing '~/.aws/e' ('~/.aws/e' is inside the secret store '~/.aws')."
        assert why("[conda]\npkgs = ok\n", native, CONDA_PKGS="~/.gnupg".replace("~", home)) == "AGENT_SANDBOX_CONDA_PKGS = ~/.gnupg: refusing '~/.gnupg' ('~/.gnupg' is the secret store '~/.gnupg')."
        assert why("[conda]\npkgs = c/pkgs\nprefix = e\nwrite = 1\n", native) == ""
        assert why("[conda]\nprefix = ~\n", native) == ""  # passed over, which is said
        assert why("[conda]\npkgs = ~\n", native).startswith("[conda] pkgs = ~: refusing '~' (it would show all of")
    text = why("[conda]\nprefix = %s\n" % old)
    assert text.startswith("[conda] prefix = %s: refusing '%s' (" % ((old.replace(home, "~"),) * 2)) and text.endswith("/old") and " A project's environments are now in a directory of its own: ~/.local/share/agent-sandbox/conda/envs/" in text
    assert why("[conda]\nprefix = ~/.local/bin/e\n") == "" and "~/.local/bin" in why("[conda]\nprefix = ~/.local/bin/e\nwrite = 1\n")  # which may be read
    os.makedirs(home + "/.ssh/envs/k/conda-meta")
    os.symlink(home + "/.ssh", home + "/kept")
    assert why("[conda:a]\nname = k\n", environ={**p.environ("none"), "MAMBA_ROOT_PREFIX": home + "/kept"}).startswith("[conda:a] name = k: refusing '~/kept/envs/k' ('~/.ssh/envs/k' is inside the secret store")
    os.symlink(home + "/.ssh", home + "/.cache")
    playing = {**p.environ("none"), "CONDA_PREFIX": home + "/cb/envs/w"}
    assert why("", environ=playing).startswith("conda's package cache: refusing '~/.cache/agent-sandbox/conda-pkgs' ('~/.ssh/") and why("", True, environ=playing) == "" and why("") == ""
    os.unlink(home + "/.cache")
    os.makedirs(home + "/.aws/mm")
    by = {**p.environ("none"), "MAMBA_ROOT_PREFIX": home + "/kept"}  # a link into the secret store
    for file in "[conda]\nname = gone\n", "[conda]\nprefix = gone\n":
        assert why(file, environ=by).startswith("conda's base: refusing '~/kept' ('~/.ssh' is the secret store") and why(file, True, environ=by) == ""
    assert why("", environ=by) == "" and why("", words=("--check",), environ=by) == ""  # not in play: no launch has it, and --check says no other
    assert why("[conda]\nname = gone\n", environ={**by, "MAMBA_ROOT_PREFIX": guard.root}) == ""  # asb's own, by its place
    os.symlink(home + "/.netrc", home + "/.condarc")
    pathlib.Path(home, ".netrc").write_text("")
    assert why("[conda]\nname = x\n", environ={**by, "MAMBA_ROOT_PREFIX": home + "/cb"}).startswith("conda's configuration: refusing '~/.condarc' (")
    os.rename(home + "/.condarc", home + "/.mambarc")
    assert why("[conda]\nname = x\n", environ={**by, "MAMBA_ROOT_PREFIX": home + "/cb"}).startswith("conda's configuration: refusing '~/.mambarc' (")
    os.unlink(home + "/.mambarc")
    os.symlink(home + "/.ssh", home + "/.cache")
    assert why("", words=("--check",), environ={**p.environ("none"), "MAMBA_ROOT_PREFIX": home + "/cb"}) == ""  # nor is the default cache judged, where --check alone looks for a base
    os.unlink(home + "/.cache")
    shell = {**p.environ("none"), "CONDA_PREFIX": old}
    assert why("", environ=shell).startswith("conda's environment ~/.local/share") and why("", True, environ=shell) == ""
    for name in "gone", "old":  # the shell's stays, where there is none of the name, whatever it is called itself
        assert why("[conda]\nname = %s\n" % name, environ={**shell, "CONDA_DEFAULT_ENV": "old", "MAMBA_ROOT_PREFIX": home + "/cb"}).startswith("conda's environment ~/.local/share")


# ---- their place in the order ----

@pytest.mark.parametrize("line, shows", [("./e/ = read-write", "bind-judged"), ("./e/ = read-only", "ro-bind-judged")])
def test_a_line_at_the_place_governs(w, line, shows):
    args = w.ask(line, conda=("./e", "read-write" if "only" in line else "read-only", ""))[2]
    assert bound(w, args, "./e")[-1] == (shows, "./e")


@pytest.mark.parametrize("mode, option", [("read-write", "bind-judged"), ("read-only", "ro-bind-judged"), ("own", "bind-own")])
def test_a_line_above_the_place_governs_and_one_below_it_shows_over_it(w, mode, option):
    os.makedirs(w.path("./sub/e/in"))
    args = w.ask("./sub/ = " + mode, "./sub/e/in/ = read-only", conda=("./sub/e", "read-only" if mode == "read-write" else "read-write", ""))[2]
    order = [args[n + 2] for n, x in enumerate(args) if mounting(x) and args[n + 2].startswith(w.path("./sub"))]
    assert order.index(w.path("./sub/e")) < order.index(w.path("./sub")) < order.index(w.path("./sub/e/in")) and bound(w, args, "./sub")[-1][0] == option


def test_a_hidden_place_above_it_governs(w):
    os.makedirs(w.path("~/.pr/scratch/e"))
    args = w.ask(conda=("~/.pr/scratch/e", "read-only", ""))[2]
    assert args.index(w.path("~/.pr/scratch/e")) < next(n for n, x in enumerate(args) if x == "--tmpfs" and args[n + 1] == w.path("~/.pr/scratch"))


# ---- native ----

def test_native_has_the_homes_own_already_and_what_lies_elsewhere_where_it_leads(w):
    w.link("~/moved", str(w.top / "ext"))
    args = w.ask(preset="native", conda=("~/o/e", "read-write", CACHE))[2]
    assert not bound(w, args, "~/o/e") and not bound(w, args, CACHE) and os.path.isdir(w.path(CACHE))
    pathlib.Path(w.path("~/.condarc")).touch()
    args = w.ask(preset="native", conda=("~/moved/e", "read-write", ""))[2]
    assert ("bind", str(w.top / "ext/e")) in bound(w, args, str(w.top / "ext/e")) and not bound(w, args, "~/.condarc")


def test_native_judges_neither_and_makes_the_cache_through_any_link(w):
    os.mkdir(w.path("~/.ssh"))
    w.link("~/l", "~/.ssh")
    assert w.ask(preset="native", conda=("", "read-only", "~/l"))[0] == 0
    w.link("./l", "~/o")
    assert w.ask(preset="native", conda=("", "read-only", "./l/new"))[0] == 0 and os.path.isdir(w.path("~/o/new"))


# ---- turned while the launch runs ----

def test_a_cache_whose_way_is_turned_before_it_is_made_is_made_nowhere(w, monkeypatch, capfd):
    os.mkdir(w.path("./c"))

    def turned(self, m, mode=0o777, real=made.Maker.make):
        if m.path == w.path("./c/pkgs"):
            os.rmdir(w.path("./c"))
            w.link("./c", "~/d")
        return real(self, m, mode)
    monkeypatch.setattr(made.Maker, "make", turned)
    assert w.ask(conda=("", "read-only", "./c/pkgs"))[0] == 1 and not os.path.exists(w.path("~/d/pkgs"))
    assert "became a symbolic link while this launch looked at it" in said(capfd)[-1]


# ---- at random ----

def test_at_random_no_protected_place_is_bound_and_a_refusal_has_made_nothing(tmp_path):
    """Whatever the two are, and whatever links are on their way: with none that is asked about and nothing protected the launch starts, each at its place."""
    rng, starts = random.Random(120), 0
    for n in range(DRAWS):
        top = tmp_path / "w"
        shutil.rmtree(top, ignore_errors=True)
        w = World(top)
        os.makedirs(w.path("~/.ssh/e"))
        w.on_disk()
        for link in rng.sample(["~/l", "~/d/l", "./l", "./sub/l"], rng.randrange(4)):
            w.link(link, rng.choice(["~", "~/.ssh", "~/o", "~/d", "./sub", "~/.config"]))
        places = ["~/l", "~/d/l", "./l", "./sub/l", "~/o", "./sub", "~/.ssh", "~/new", "./new"]
        env, cache = (rng.choice(places) + rng.choice(["", "/e", "/in"]) for _ in range(2))
        env = env if os.path.isdir(w.path(env)) else ""
        mode, was = rng.choice(["read-only", "read-write"]), w.tree_modes()
        status, _, args = w.ask(conda=(env, mode, cache))
        what = (n, env, mode, cache)
        if status:
            assert w.tree_modes() == was, what
            continue
        starts += 1
        guard = w.of.guard
        for at_ in filter(None, (env, cache)):
            real = os.path.realpath(w.path(at_))
            assert not guard.source(real, "read-write"), what
            assert any(real == args[i + 1] for i, x in enumerate(args) if x.endswith("bind-judged")), what
    assert starts > DRAWS // 5, starts
