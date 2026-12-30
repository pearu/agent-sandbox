"""The agent's state directory as a launch gives it, or an account's in its place (agent_sandbox/launch/base.py, #504, Stage 5a): what is bound, what is to be made, and each sentence that refuses."""

import os
import pathlib
import shutil

import pytest

from agent_sandbox.core import Refused, contract
from agent_sandbox.core.links import DIR, FILE
from agent_sandbox.core.mounts import How
from agent_sandbox.launch.base import Account, Again
from agent_sandbox.launch.plan import Make
from conftest import ROOT
from plan_harness import PROFILE, World


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def moved(w, to):
    """The base is at another place, as the agent's variable has it."""
    return w.profile(PR_HOME=w.path(to))


def refused(w, *lines, **more):
    before = w.tree()
    with pytest.raises(Refused) as e:
        w.based(*lines, **more)
    assert e.value.status == 1 and len(e.value.messages) == 1 and w.tree() == before
    return w.said(e.value.messages[0])


def mounts(w, p):
    return [(w.said(m.at), w.said(m.source), m.how) for m in p.mounts]


# ---- with no account ----

def test_the_base_is_bound_and_made_where_it_is_missing(w):
    """And nothing in it is bound by itself, a directory, a file or a link that no channel has."""
    os.mkdir(w.path("~/.pr/ent"))
    pathlib.Path(w.path("~/.pr/hook")).write_text("x")
    w.link("~/.pr/l", "~/o")
    p, again = w.based()
    assert mounts(w, p) == [("~/.pr", "~/.pr", How.READ_WRITE)] and p.makes == [] and again == Again()
    shutil.rmtree(w.path("~/.pr"))
    p, _ = w.based()
    assert mounts(w, p) == [("~/.pr", "~/.pr", How.READ_WRITE)] and p.makes == [Make(w.path("~/.pr"), DIR)] and p.ways(w.path("~/.pr")).kind == DIR and not os.path.exists(w.path("~/.pr"))


def test_a_profile_with_no_base_has_none(w):
    w.contract = contract.read("pr", "/profile", "[agent]\ncommand = x\n", "", str(w.home), {})
    p, again = w.based()
    assert p.mounts == [] and again == Again()


def test_a_base_through_a_link_is_refused_with_what_to_do_but_under_native(w):
    w.link("~/else", "~/.pr")
    w.link("~/two", "else")
    moved(w, "~/two")
    assert refused(w) == ("profile 'pr': its base ~/two is reached through a symbolic link (~/two -> else ; ~/else -> ~/.pr), and a linked base is not supported. For a base that lives elsewhere, set PR_HOME to it in the shell you launch "
                          "from: PR_HOME=~/.pr. Or ask for the feature at https://github.com/pearu/agent-sandbox/issues. Refusing to launch")
    assert mounts(w, w.based(preset="native")[0]) == [("~/two", "~/.pr", How.READ_WRITE)]


def test_a_home_that_is_a_link_is_no_link_of_the_bases(tmp_path):
    World(tmp_path / "real")
    os.symlink("real/home", tmp_path / "home")
    w = World.__new__(World)
    w.top, w.home, w.project = tmp_path, tmp_path / "home", tmp_path / "real/proj"
    w.contract = contract.read("pr", "/profile", PROFILE, "", str(w.home), {})
    w.state = w.home / "state"
    w.store = w.other = type("S", (), {"path": "/none"})
    p, _ = w.based()
    assert [(m.at, m.source) for m in p.mounts] == [(str(tmp_path / "home/.pr"), str(tmp_path / "real/home/.pr"))]


# where the base may not be, by its name and by where what is protected leads
@pytest.mark.parametrize("base", ["~", "~/.ssh", "~/.ssh/in", "~/dot", "~/dot/in", "~/over", "~/.config/agent-sandbox", "~/.local/state/agent-sandbox/pr", ".."])
def test_a_base_that_is_protected_is_refused_by_where_that_leads_too(w, base):
    """`~/.ssh` is a link to ~/dot, and `~/.gnupg` to a directory below ~/over."""
    for d in ("~/dot/in", "~/over/keys"):
        os.makedirs(w.path(d))
    if base.startswith("~/.ssh"):
        os.makedirs(w.path("~/.ssh/in"))
    else:
        w.link("~/.ssh", "~/dot")
    w.link("~/.gnupg", "~/over/keys")
    moved(w, str(w.top) if base == ".." else base)
    at = w.said(str(w.top) if base == ".." else w.path(base))
    for account in False, True:
        assert refused(w, account=account) == "profile 'pr': refusing to bind its base '%s': it resolves to a protected path ('%s')" % (at, at)


@pytest.mark.parametrize("at", ["~/f", "~/f/pr"])
def test_a_base_that_is_a_file_or_below_one_cannot_be_made(w, at):
    assert refused(moved(w, at)) == "profile 'pr': cannot create its base '%s'" % at


# ---- under an account ----

def test_the_accounts_directory_is_at_the_bases_place_and_the_bases_own_entries_in_it(w):
    """But the channels', the hidden ones, and what holds a file that is an account's."""
    for d in "cache", "ide", ".dot", "scratch", "tmp/deep", "far":
        os.makedirs(w.path("~/.pr/" + d))
    for f in "settings", ".login", "conf.json":
        pathlib.Path(w.path("~/.pr/" + f)).write_text("x")
    p, again = w.based("docs = own", "inner = own", "hist = own", account=True)
    assert mounts(w, p) == [("~/.pr", "~/.local/state/agent-sandbox/pr/accounts/w", How.READ_WRITE)] + [("~/.pr/" + n, "~/.pr/" + n, how) for n, how in (
        ("cache", How.READ_WRITE), ("ide", How.READ_WRITE), ("settings", How.FILE), ("tmp", How.READ_WRITE), (".dot", How.READ_WRITE))]
    assert again == Again() and p.makes == []


def test_what_a_channel_has_read_write_in_the_base_is_made_there_before_the_entries_are_looked_at(w):
    """So the directory that it is in is one of them, at the first launch too. `{}` where the file is of JSON."""
    shutil.rmtree(w.path("~/.pr"))
    w.profile("[channel:more]\n{base}/a.json\n{base}/b\n{base}/sub/d/\n")
    p, _ = w.based("docs = read-only", account=True)
    assert p.makes == [Make(w.path("~/.pr"), DIR), Make(w.path("~/.pr/a.json"), FILE, "{}\n"), Make(w.path("~/.pr/b"), FILE), Make(w.path("~/.pr/docs/in"), DIR), Make(w.path("~/.pr/cache/hist.md"), FILE), Make(w.path("~/.pr/sub/d"), DIR)]
    assert [w.said(m.at) for m in p.mounts[1:]] == ["~/.pr/cache", "~/.pr/sub"] and not os.path.exists(w.path("~/.pr"))


def test_of_the_shipped_claude_profile_the_policys_signatures_are_made_and_not_its_bodies(w):
    """Those begin as the profile's template, and the agent makes them, in the account's directory."""
    d = ROOT + "/profiles/claude"
    w.contract = contract.read("claude", d, pathlib.Path(d, "agent-sandbox").read_text(encoding="utf-8"), "", str(w.home), {})
    made = {os.path.basename(m.path): m.text for m in w.based(account=True)[0].makes}
    assert [made.get(x) for x in ("CLAUDE.md", "policy-limits.json.signature.json", "remote-settings.json.synced-at", "policy-limits.json", "remote-settings.json")] == ["", "{}\n", "", None, None]


def test_nothing_is_made_in_the_base_for_another_mode_a_source_elsewhere_a_template_or_through_a_link(w):
    shutil.rmtree(w.path("~/.pr"))
    os.makedirs(w.path("~/.pr"))
    w.link("~/.pr/cache", "/none")
    w.profile("[channel:more]\n{base}/t.json = start:{profile}/t.json\n")
    p, _ = w.based("docs = copy", "inner = read-write outside:~/o", account=True)  # far is elsewhere too, and hist through the link
    assert p.makes == []


def test_an_entry_that_is_a_link_is_made_again_by_its_text_and_followed_nowhere(w):
    acct = pathlib.Path(w.account.directory)
    acct.mkdir(parents=True)
    for name, text in (("new", "/none"), ("same", "~/o"), ("other", "../x"), ("covered", "~/d"), ("stale", None)):
        if text:
            w.link("~/.pr/" + name, text)
    (acct / "same").symlink_to(w.path("~/o"))
    (acct / "other").symlink_to("was")
    (acct / "covered").mkdir()
    os.mkdir(w.path("~/.pr/stale"))
    (acct / "stale").symlink_to("/none")
    p, again = w.based(account=True)
    at = {n: str(acct / n) for n in ("new", "same", "other", "covered", "stale")}
    assert set(again.stale) == {at["other"], at["covered"], at["stale"]} and again.links == {at["new"]: "/none", at["other"]: "../x", at["covered"]: w.path("~/d")} and again.names == ("covered", "new", "other", "same")
    assert [w.said(m.at) for m in p.mounts] == ["~/.pr", "~/.pr/cache", "~/.pr/stale"]
    assert p.ways(at["covered"]).target == w.path("~/d") and p.ways(at["stale"]).target == at["stale"] and p.ways(at["stale"]).kind == DIR  # as they will be


@pytest.mark.parametrize("mine, its", [("file", "directory"), ("directory", "file"), ("file", "symlink"), ("directory", "symlink")])
def test_an_entry_of_another_kind_than_the_accounts_is_refused_by_both_names(w, mine, its):
    acct = pathlib.Path(w.account.directory)
    (acct / "x").mkdir(parents=True) if mine == "directory" else (acct.mkdir(parents=True), (acct / "x").write_text(""))
    if mine == "directory":
        (acct / "x/of").write_text("the agent's")
    at = w.path("~/.pr/x")
    {"directory": lambda: os.mkdir(at), "file": lambda: pathlib.Path(at).write_text(""), "symlink": lambda: os.symlink("/none", at)}[its]()
    a = w.said(acct / "x")
    more = " If an earlier launch made it (a cover for the base's link, before #409's fix), what is in it is the agent's writes through that link, which a launch now never puts there." if (mine, its) == ("directory", "symlink") else ""
    assert refused(w, account=True) == ("the account 'w': '%s' is a %s where the base's '~/.pr/x' is a %s, so the base's cannot be put over it; remove '%s' (the account's) to see the base's there, or '~/.pr/x' (the base's) to keep the "
                                        "account's.%s Nothing was started" % (a, mine, its, a, more))


def test_an_entry_of_the_accounts_of_the_same_kind_is_mounted_over_and_stays(w):
    acct = pathlib.Path(w.account.directory)
    (acct / "ide").mkdir(parents=True)
    (acct / "hook").write_text("mine")
    os.mkdir(w.path("~/.pr/ide"))
    pathlib.Path(w.path("~/.pr/hook")).write_text("the base's")
    p, again = w.based(account=True)
    assert again == Again() and [m for m in mounts(w, p) if m[0] in ("~/.pr/ide", "~/.pr/hook")] == [("~/.pr/hook", "~/.pr/hook", How.FILE), ("~/.pr/ide", "~/.pr/ide", How.READ_WRITE)]


def test_an_account_with_no_directory_never_falls_back_to_the_base(w):
    w.account = Account("w", "")
    assert refused(w, account=True) == "the account 'w': its directory was not resolved; refusing to run the role on the base in its place"
