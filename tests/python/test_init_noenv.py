"""--no-env on a file whose model's sections hold an environment (T78, the user's answers of
485 and 486): the environment's lines go, the file is what a first --no-env writes, and a
later --env OTHER (or --shared-env OTHER) gives what a first --env OTHER gives -- a
project's environment renamed in two runs. Each Implementer's environment directory moves
to a backup (own kind); nothing outside the project is touched (shared kind). This
replaces --no-env's refusal on such a file (envs._no_env_refused), whose tests went with
it or were kept for the file-wide [conda] (test_init_default_env.py; the user's rule on
replacing a feature, 365, 467, 469, 478). In-process (init_harness)."""

import collections
import hashlib
import os
import re

import pytest

from agent_sandbox.core.document import Document
from agent_sandbox.init import noenv
from agent_sandbox.init.writer import Writer
from dotfile_view import has_item, items, meaning
from init_harness import Harness

MODELS = {"roles": "roles implementer=2", "github": "github", "market": "market"}
# what the shared kind's --no-env names with --apply and does not add (Q2, the user's word
# of 486): the own kind's lines a first --no-env writes into a section the file has
NAMED = {"roles": {"permissions:supervisor": ["Bash(conda env update:*)", "Bash(micromamba env update:*)"]}}
# what a later --shared-env leaves of the setup role --no-env added (main's behaviour, said)
SETUP = {"roles": "setup", "github": "gh-setup"}


@pytest.fixture
def hs(tmp_path, capfd):
    made = []

    def new(tag="a"):
        d = tmp_path / tag
        d.mkdir()
        h = Harness(d, capfd)
        made.append(h)
        return h

    yield new
    for h in made:
        h.stop()


def _conda(hs, root, sources=("src-dev",)):
    """Environments dev and other under ROOT, built, dev's editable installs importing from
    SOURCES (trees under ROOT), other's from src-other; conda a stub that makes a clone."""
    for n, srcs in (("dev", sources), ("other", ("src-other",))):
        sp = root / "envs" / n / "lib/python3.12/site-packages"
        sp.mkdir(parents=True, exist_ok=True)
        (root / "envs" / n / "conda-meta").mkdir(exist_ok=True)
        for s in srcs:
            (root / s).mkdir(exist_ok=True)
        (sp / "x.pth").write_text("".join("%s\n" % (root / s) for s in srcs))
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(root), "CONDA_EXE": str(stub)}


def _by_name(text):
    out = collections.defaultdict(collections.Counter)
    for s in Document.parse(text).sections:
        for x in s.items():
            out[s.name][x.norm] += 1
    return out


def _diff(a, b):
    """Per section name: (items A has B lacks, items B has A lacks), the differing ones."""
    out = {}
    for n in sorted(set(a) | set(b)):
        x, y = a.get(n, collections.Counter()), b.get(n, collections.Counter())
        if x != y:
            out[n] = (sorted((x - y).elements()), sorted((y - x).elements()))
    return out


def _tree(path):
    """PATH's tree, each entry's relative path, kind, mode and content digest."""
    out = []
    for d, dirs, files in os.walk(path):
        dirs.sort()
        for f in sorted(dirs + files):
            p = os.path.join(d, f)
            st = os.lstat(p)
            data = b""
            if os.path.isfile(p) and not os.path.islink(p):
                with open(p, "rb") as fh:
                    data = fh.read()
            out.append((os.path.relpath(p, path), st.st_mode, hashlib.sha256(data).hexdigest()))
    return out


def _first(hs, root, words, env):
    """The file a first --init WORDS writes, in a project of its own."""
    h = hs("first-" + re.sub(r"[^a-z]+", "-", words))
    _conda(h, root)
    st, out = h.init(words, env)
    assert st == 0, out
    return h.p(".agent-sandbox").read_text()


@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize("kind", ["--env", "--shared-env"])
def test_the_round_trip_renames_the_environment(hs, tmp_path, model, kind):
    root = tmp_path / "conda"
    a = hs()
    env = _conda(a, root)
    words = MODELS[model]
    assert a.init("%s %s dev" % (words, kind), env)[0] == 0
    df = a.p(".agent-sandbox")
    st, out = a.init("%s --no-env" % words, env)
    assert st == 0, out
    # what a first --no-env writes, but for what the shared kind names with --apply
    first = _first(hs, root, "%s --no-env" % words, env)
    got = _diff(_by_name(df.read_text()), _by_name(first))
    named = NAMED.get(model, {}) if kind == "--shared-env" else {}
    assert got == {n: ([], ls) for n, ls in named.items()}
    for n, ls in named.items():
        assert "--apply '[%s]' %s" % (n, " ".join("'%s'" % x for x in ls)) in out
    # every line it removed is one --init writes for dev: none said as yours, or changed
    assert "did not write there, yours" not in out and "changed by hand" not in out
    if kind == "--env":  # and line for line, the comments too, as a first --no-env
        assert collections.Counter(meaning(df.read_text())) == collections.Counter(meaning(first))
    # the kind as the file tells it (market's kinds write the same lines: read as own)
    assert re.search(r"removed from \.agent-sandbox the environment --(shared-)?env dev \(%s\)" % re.escape(str(root / "envs/dev")), out)
    # run again: nothing written
    raw = df.read_bytes()
    st, out = a.init("%s --no-env" % words, env)
    assert st == 0 and df.read_bytes() == raw and "removed from .agent-sandbox the environment" not in out, out
    # then OTHER: what a first --init with OTHER writes, but for the setup role a shared
    # environment leaves over (said)
    st, out = a.init("%s %s other" % (words, kind), env)
    assert st == 0, out
    got = _diff(_by_name(df.read_text()), _by_name(_first(hs, root, "%s %s other" % (words, kind), env)))
    left = SETUP.get(model) if kind == "--shared-env" else None
    assert all(n.endswith(":" + left) and not mine for n, (_, mine) in got.items()) if left else got == {}, got
    raw = df.read_bytes()
    st, out = a.init("%s %s other" % (words, kind), env)
    assert st == 0 and df.read_bytes() == raw, out


def test_each_implementers_environment_moves_to_a_backup_and_a_later_env_clones_afresh(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    for n in (1, 2):
        (a.p(".asb/impl/%d/.env/mine" % n)).write_text("dev's\n")
    st, out = a.init("roles implementer=2 --no-env", env)
    assert st == 0, out
    backups = sorted(os.listdir(a.p(".asb/backup")))
    assert backups == ["implementer-1-20260101T000000Z", "implementer-2-20260101T000000Z"]
    for n, b in zip((1, 2), backups):
        assert not os.path.lexists(a.p(".asb/impl/%d/.env" % n))
        assert a.p(".asb/backup/%s/env/mine" % b).read_text() == "dev's\n"
        assert "    .asb/impl/%d/.env -> .asb/backup/%s/env\n" % (n, b) in out
    assert (tmp_path / "conda/envs/dev/conda-meta").is_dir()  # NAME itself: left
    assert "dev is left at %s, untouched: --init never removes an environment" % (tmp_path / "conda/envs/dev") in out
    st, out = a.init("roles implementer=2 --env other", env)
    assert st == 0, out
    for n in (1, 2):
        assert a.p(".asb/impl/%d/.env/conda-meta" % n).is_dir() and not a.p(".asb/impl/%d/.env/mine" % n).exists()
    assert "cloning conda env 'other' into .asb/impl/1/.env" in out


def test_the_shared_kind_touches_nothing_outside_the_project(hs, tmp_path):
    # Q2, the user's word: --shared-env NAME is another project's; --no-env changes this
    # project's lines only, never NAME's directory nor an editable source
    root = tmp_path / "conda"
    a = hs()
    env = _conda(a, root)
    assert a.init("roles implementer=2 --shared-env dev", env)[0] == 0
    before = (_tree(root / "envs/dev"), _tree(root / "src-dev"))
    st, out = a.init("roles implementer=2 --no-env", env)
    assert st == 0, out
    assert (_tree(root / "envs/dev"), _tree(root / "src-dev")) == before
    assert not a.p(".asb/backup").exists()
    assert "dev is another project's environment (%s): untouched" % (root / "envs/dev") in out
    text = a.p(".agent-sandbox").read_text()
    assert str(root / "envs/dev") not in text and str(root / "src-dev") not in text


def test_a_hand_changed_line_goes_and_is_named(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    p = str(tmp_path / "conda/envs/dev")
    assert a.init("github --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    df.write_text(df.read_text().replace("%s/ = copy-on-write" % p, "%s = read-only" % p, 1))
    st, out = a.init("github --no-env", env)
    assert st == 0, out
    assert p not in df.read_text()
    assert "these differed from what --init writes for dev (changed by hand), and went too:\n    [connect:gh-*] %s = read-only\n" % p in out


def test_the_users_line_in_a_removed_conda_section_is_named(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("github --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    df.write_text(df.read_text().replace("[conda:gh-*]\n", "[conda:gh-*]\n\twrite = 1  # mine\n", 1))
    st, out = a.init("github --no-env", env)
    assert st == 0, out
    assert "conda:gh-*" not in df.read_text()
    assert "--init: with [conda:gh-*] went the line --init did not write there, yours: write = 1  # mine" in out


def test_the_users_own_sections_are_left_and_named_with_the_record_written(hs, tmp_path):
    # Q4: a section no model owns is the user's: left, named; a launch of its role still
    # takes it (its own section over the record)
    a = hs()
    env = _conda(a, tmp_path / "conda")
    p = str(tmp_path / "conda/envs/dev")
    assert a.init("github --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    df.write_text(df.read_text() + "\n[conda:x-*]\nprefix = /opt/env\n\n[connect:x-*]\n%s/ = read-only\n" % p)
    st, out = a.init("github --no-env", env)
    assert st == 0, out
    text = df.read_text()
    assert items(text, "conda:x-*") == ["prefix = /opt/env"] and items(text, "connect:x-*") == ["%s/ = read-only" % p]
    assert has_item(text, "conda", "prefix = -")
    assert ("left as they are, in your own sections, which no model owns: a launch of their roles still takes what they name; yours to remove\n"
            "    [conda:x-*] prefix = /opt/env\n    [connect:x-*] %s/ = read-only\n" % p) in out


def test_two_environments_in_the_file_are_refused_as_a_re_run_refuses_them(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("github --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    df.write_text(df.read_text() + "\n[conda:gh-x]\nprefix = /opt/env\n")
    before = df.read_bytes()
    st, out = a.init("github --no-env", env)
    assert st == 2
    assert "--init: .agent-sandbox's model 'github' lines name 2 environments" in out
    assert df.read_bytes() == before


def test_a_move_that_fails_puts_back_those_made_and_writes_nothing(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    before = df.read_bytes()
    os.chmod(a.p(".asb/impl/2"), 0o555)  # its .env cannot be renamed out of it
    try:
        st, out = a.init("roles implementer=2 --no-env", env)
    finally:
        os.chmod(a.p(".asb/impl/2"), 0o755)
    assert st == 1
    # T85: the error's text in the refusal, in place of mv's own line (changed in place)
    assert "--init: moving implementer-2's environment .asb/impl/2/.env to .asb/backup/implementer-2-20260101T000000Z/env failed (Permission denied); nothing was written" in out
    assert df.read_bytes() == before
    assert a.p(".asb/impl/1/.env/conda-meta").is_dir()  # put back
    assert os.listdir(a.p(".asb/backup")) == []


def test_a_backup_directory_that_cannot_be_made_puts_back_those_made_and_writes_nothing(hs, tmp_path):
    # B1 (T87): implementer-1's environment is moved, then implementer-2's backup directory
    # cannot be made (its 99 names taken): the first move is put back, so the refusal's
    # "nothing was written" is true, and its words name an environment, not an old clone
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    before = df.read_bytes()
    b = a.p(".asb/backup")
    b.mkdir(exist_ok=True)
    taken = ["implementer-2-20260101T000000Z"] + ["implementer-2-20260101T000000Z-%d" % s for s in range(2, 100)]
    for n in taken:
        (b / n).mkdir()
    st, out = a.init("roles implementer=2 --no-env", env)
    assert st == 1
    # T85: "or it is not writable" gone: only names taken refuse so (changed in place)
    assert "--init: no backup directory could be made for implementer-2's environment under .asb/backup/ (.asb/backup/implementer-2-20260101T000000Z-99 and 98 more names taken); nothing was written" in out
    assert "old clone" not in out
    assert df.read_bytes() == before
    assert a.p(".asb/impl/1/.env/conda-meta").is_dir()  # put back
    assert a.p(".asb/impl/2/.env/conda-meta").is_dir()  # never moved
    assert sorted(os.listdir(b)) == sorted(taken)  # no environment there, no backup of implementer-1's left


def test_an_interrupt_while_a_backup_directory_is_made_puts_back_those_made_and_propagates(tmp_path):
    # "any exception out of backup()" (T87): Ctrl-C reaches --init as KeyboardInterrupt
    # (__main__), no Exception: implementer-1's environment, moved, is put back, and the
    # interrupt goes on, never swallowed
    for n in (1, 2):
        (tmp_path / (".asb/impl/%d/.env/conda-meta" % n)).mkdir(parents=True)
    (tmp_path / ".asb/backup").mkdir()
    made = []

    def backup(inst):
        if made:
            raise KeyboardInterrupt
        made.append(".asb/backup/%s-T" % inst)
        (tmp_path / made[0]).mkdir()
        return made[0]

    moves = [noenv.Move("implementer-%d" % n, ".asb/impl/%d/.env" % n) for n in (1, 2)]
    with pytest.raises(KeyboardInterrupt):
        noenv.move(Writer(tmp_path, {}), tmp_path, moves, backup)
    assert made == [".asb/backup/implementer-1-T"]  # the first was moved
    assert (tmp_path / ".asb/impl/1/.env/conda-meta").is_dir()  # put back
    assert (tmp_path / ".asb/impl/2/.env/conda-meta").is_dir()  # never moved
    assert os.listdir(tmp_path / ".asb/backup") == []  # its emptied backup directory gone


@pytest.mark.skipif(os.getuid() == 0, reason="root ignores the permissions this takes away")
def test_a_backup_directory_not_writable_is_the_handlers_the_environments_where_they_were(hs, tmp_path):
    # T85: .asb/backup/ not writable is the OSError, said by the one handler, nothing moved
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    before = a.p(".agent-sandbox").read_bytes()
    a.p(".asb/backup").mkdir()
    a.p(".asb/backup").chmod(0o555)
    try:
        st, out = a.init("roles implementer=2 --no-env", env)
    finally:
        a.p(".asb/backup").chmod(0o755)
    assert st == 1
    assert out.endswith("agent-sandbox: --init: %s/.asb/backup/implementer-1-20260101T000000Z: Permission denied; "
                        "nothing was written -- put that right and run --init again\n" % a.proj)
    assert a.p(".agent-sandbox").read_bytes() == before
    for n in (1, 2):
        assert a.p(".asb/impl/%d/.env/conda-meta" % n).is_dir()


def test_an_environment_that_cannot_be_put_back_is_said_where_it_is(hs, tmp_path, monkeypatch):
    # implementer-1's environment moves, implementer-2's move fails, and the move back of
    # implementer-1's fails too: said, with the error and where it is (T85: no mv: line)
    from agent_sandbox.init import noenv
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    real, n = os.rename, []

    def rename(src, dst):
        n.append(1)
        if len(n) > 1:
            raise PermissionError(13, "Permission denied")
        return real(src, dst)
    monkeypatch.setattr(noenv.os, "rename", rename)
    st, out = a.init("roles implementer=2 --no-env", env)
    assert st == 1
    b = ".asb/backup/implementer-1-20260101T000000Z/env"
    assert "--init: .asb/impl/1/.env could not be put back (Permission denied): it is in %s\n" % b in out
    assert "moving implementer-2's environment .asb/impl/2/.env to .asb/backup/implementer-2-20260101T000000Z/env failed (Permission denied)" in out
    assert a.p(b + "/conda-meta").is_dir()


def test_a_link_at_the_prefix_is_left_never_followed_or_moved_and_named(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    target = tmp_path / "elsewhere"
    os.rename(a.p(".asb/impl/1/.env"), target)
    os.symlink(target, a.p(".asb/impl/1/.env"))
    st, out = a.init("roles --no-env", env)
    assert st == 0, out
    assert (target / "conda-meta").is_dir() and os.path.islink(a.p(".asb/impl/1/.env"))
    assert "implementer-1's environment directory .asb/impl/1/.env is a symbolic link: left as it is, never followed or moved" in out
    assert not a.p(".asb/backup").exists() or not os.listdir(a.p(".asb/backup"))


def test_a_link_on_the_prefixs_path_refuses_the_run_as_any_init(hs, tmp_path):
    # a link at a clone's tree is refused by every --init before anything is written
    # (checks.paths): nothing moved, nothing followed
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    before = df.read_bytes()
    target = tmp_path / "elsewhere"
    os.rename(a.p(".asb/impl/1"), target)
    os.symlink(target, a.p(".asb/impl/1"))
    st, out = a.init("roles --no-env", env)
    assert st == 2
    assert ".asb/impl/1 is a symbolic link, where --init makes a directory" in out
    assert df.read_bytes() == before and (target / ".env/conda-meta").is_dir()
    assert not a.p(".asb/backup").exists()


def test_a_prefix_outside_its_clone_tree_is_not_moved_and_is_named(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    df.write_text(df.read_text().replace("prefix = .asb/impl/1/.env", "prefix = .asb/elsewhere-env", 1))
    os.makedirs(a.p(".asb/elsewhere-env/conda-meta"))
    st, out = a.init("roles --no-env", env)
    assert st == 0, out
    assert a.p(".asb/elsewhere-env/conda-meta").is_dir() and a.p(".asb/impl/1/.env/conda-meta").is_dir()
    assert not a.p(".asb/backup").exists()
    assert "not moved, as each names no environment directory --init made inside its Implementer's clone tree: what is there is left as it is\n    [conda:implementer-1] prefix = .asb/elsewhere-env\n" in out


def test_a_models_prefix_outside_the_clone_tree_is_not_moved(hs, tmp_path):
    # the user's word (485, point 2): only a prefix inside the instance's clone tree moves;
    # a model whose template puts the environment elsewhere has it left, and said
    a = hs()
    env = _conda(a, tmp_path / "conda")
    import shutil
    from conftest import ROOT
    m = tmp_path / "models/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    assert t.count("#@own prefix = .asb/impl/{n}/{envdir}") == 1
    (m / "agent-sandbox").write_text(t.replace("#@own prefix = .asb/impl/{n}/{envdir}", "#@own prefix = .asb/envs/{n}/{envdir}"))
    assert a.init("%s --env dev" % m, env)[0] == 0
    assert a.p(".asb/envs/1/.env/conda-meta").is_dir()
    st, out = a.init("%s --no-env" % m, env)
    assert st == 0, out
    assert a.p(".asb/envs/1/.env/conda-meta").is_dir() and not a.p(".asb/backup").exists()
    assert "    [conda:implementer-1] prefix = .asb/envs/1/.env\n" in out


def test_an_implementer_with_no_environment_built_has_nothing_moved(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    import shutil
    shutil.rmtree(a.p(".asb/impl/1/.env"))
    st, out = a.init("roles --no-env", env)
    assert st == 0, out
    assert not a.p(".asb/backup").exists() and "moved each Implementer's environment" not in out


def test_a_running_implementer_refuses_the_move(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    before = df.read_bytes()
    a.running("implementer-1", policy="connect:%s\tread-write\t.agent-sandbox [connect:implementer-1]\n" % a.p(".asb/impl/1"))
    st, out = a.init("roles --no-env", env)
    assert st == 2
    assert ".asb/impl/1/.env would be moved from under it (--no-env: its environment goes to .asb/backup/)" in out
    assert df.read_bytes() == before and a.p(".asb/impl/1/.env/conda-meta").is_dir()


def test_an_instance_added_again_in_the_same_run_moves_once_with_its_tree(hs, tmp_path):
    # implementer-2 was removed earlier, its clone (its environment inside) left: added
    # again by this --no-env, its old clone goes whole to a backup (_stale_clone), its
    # environment not moved apart; implementer-1's environment moves on its own
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    assert a.init("roles implementer=1", env)[0] == 0
    assert a.p(".asb/impl/2/.env/conda-meta").is_dir()
    st, out = a.init("roles implementer=2 --no-env", env)
    assert st == 0, out
    backups = sorted(os.listdir(a.p(".asb/backup")))
    assert len(backups) == 2
    b1, b2 = (next(b for b in backups if b.startswith("implementer-%d-" % n)) for n in (1, 2))
    assert sorted(os.listdir(a.p(".asb/backup/" + b1))) == ["env"]
    assert a.p(".asb/backup/%s/tree/.env/conda-meta" % b2).is_dir()
    assert "    .asb/impl/1/.env -> .asb/backup/%s/env\n" % b1 in out and ".asb/impl/2/.env ->" not in out


def test_the_editable_sources_that_cannot_be_told_are_left_and_said(hs, tmp_path):
    # P1's ruling 486, point 8: no environment at NAME's prefix, so its sources are not
    # known: nothing guessed, a source line left, said
    root = tmp_path / "conda"
    a = hs()
    env = _conda(a, root)
    assert a.init("github --shared-env dev", env)[0] == 0
    os.rename(root / "envs/dev", root / "envs/dev-gone")
    st, out = a.init("github --no-env", env)
    assert st == 0, out
    assert has_item(a.p(".agent-sandbox").read_text(), "connect:gh-*", "%s/ = read-only" % (root / "src-dev"))
    assert "no environment at %s, so --init cannot tell dev's editable sources: a `SRC/ = read-only` line of the model's [connect:...] sections for one is left, yours to remove" % (root / "envs/dev") in out


def test_a_source_line_in_another_form_goes_too(hs, tmp_path):
    # by key as the launch reads it (rerun.path_key): a ~ path or one with no trailing slash
    a = hs()
    env = _conda(a, a.home / "conda")
    src = str(a.home / "conda/src-dev")
    assert a.init("github --shared-env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    text = re.sub(r"(?m)^(\s*)%s/ = read-only.*$" % re.escape(src), r"\1~/conda/src-dev = read-only", df.read_text(), count=1)
    df.write_text(text)
    st, out = a.init("github --no-env", env)
    assert st == 0, out
    assert "src-dev" not in df.read_text()


def test_an_old_unsuffixed_block_meets_what_main_does_before_the_removal(hs, tmp_path):
    # P1's ruling 486, point 4: no new legacy reading -- an older asb's unsuffixed common
    # block is refused before the environment is read, as by any --init
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    df.write_text("[conda]\nprefix = %s\n\n" % (tmp_path / "conda/envs/dev") + df.read_text())
    before = df.read_bytes()
    st, out = a.init("roles --no-env", env)
    assert st == 1
    assert "common sections unsuffixed, written by an earlier --init" in out
    assert df.read_bytes() == before


def test_env_other_on_a_file_holding_name_says_the_way_through_no_env(hs, tmp_path):
    # design point 7: --env OTHER on a file holding NAME stays refused; its message names
    # the two runs
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("github --env dev", env)[0] == 0
    st, out = a.init("github --env other", env)
    assert st == 1
    assert "or move the project to this one in two runs: agent-sandbox --init github --no-env, then agent-sandbox --init github --env other" in out


def test_the_next_steps_say_the_way_on(hs, tmp_path):
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    st, out = a.init("roles --no-env", env)
    assert st == 0, out
    assert ("  - to move the project to another environment, OTHER, after agent-sandbox --trust approves this file\n"
            "    without dev: agent-sandbox --init roles --env OTHER (or --shared-env OTHER) adds OTHER's lines; "
            "agent-sandbox --role setup claude builds an own one; agent-sandbox --init roles again clones it for each Implementer; "
            "then agent-sandbox --trust\n") in out
    a2 = hs("m")
    env2 = _conda(a2, tmp_path / "conda2")
    assert a2.init("market --env dev", env2)[0] == 0
    st, out = a2.init("market --no-env", env2)
    assert st == 0, out
    assert "    without dev: agent-sandbox --init market --env OTHER (or --shared-env OTHER) adds OTHER's lines; then agent-sandbox --trust\n" in out


def test_a_stale_clones_failed_move_puts_the_environments_back(hs, tmp_path):
    # the environments move first (writes.write); a re-added instance's old clone that
    # cannot be moved after them refuses the run, and they are put back: nothing changes
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    assert a.init("roles implementer=1", env)[0] == 0
    df = a.p(".agent-sandbox")
    before = df.read_bytes()
    os.chmod(a.p(".asb/impl"), 0o555)  # implementer-2's old tree cannot be moved out of it
    try:
        st, out = a.init("roles implementer=2 --no-env", env)
    finally:
        os.chmod(a.p(".asb/impl"), 0o755)
    assert st == 1, out
    assert "moving implementer-2's old clone .asb/impl/2 to" in out
    assert df.read_bytes() == before
    assert a.p(".asb/impl/1/.env/conda-meta").is_dir() and a.p(".asb/impl/2/.env/conda-meta").is_dir()
    assert all(not os.listdir(a.p(".asb/backup/" + b)) for b in os.listdir(a.p(".asb/backup")))


def test_the_own_kinds_source_line_is_the_users_and_stays(hs, tmp_path):
    # R1's F2: the own kind's template writes no line for an editable source (`#@shared`),
    # so a source's line in a model's section is the user's: neither removed nor said
    a = hs()
    root = tmp_path / "conda"
    env = _conda(a, root)
    assert a.init("roles --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    mine = "%s/ = read-only" % (root / "src-dev")
    df.write_text(df.read_text().replace("[connect:implementer-1]\n", "[connect:implementer-1]\n\t%s  # mine\n" % mine, 1))
    st, out = a.init("roles --no-env", env)
    assert st == 0, out
    assert mine in items(df.read_text(), "connect:implementer-1")
    assert "src-dev" not in out


@pytest.mark.parametrize("model", ["roles", "github"])
def test_the_users_own_section_is_named_where_the_model_holds_no_environment(hs, tmp_path, model):
    # R1's F3: Q4 where there is nothing to remove -- the file's only environment is in a
    # section of the user's own: left, named, the record written (main refused the run)
    a = hs()
    env = _conda(a, tmp_path / "conda")
    df = a.p(".agent-sandbox")
    df.write_text("[conda:x-*]\nprefix = /opt/env\n")
    st, out = a.init("%s --no-env" % model, env)
    assert st == 0, out
    text = df.read_text()
    assert items(text, "conda:x-*") == ["prefix = /opt/env"] and has_item(text, "conda", "prefix = -")
    assert ("left as they are, in your own sections, which no model owns: a launch of their roles still takes what they name; yours to remove\n"
            "    [conda:x-*] prefix = /opt/env\n") in out


def test_a_running_supervisor_whose_sandbox_binds_the_clones_parent_refuses_the_move(hs, tmp_path):
    # R1's F1, the user's word (reading (a)): a sandbox binding a directory above the
    # environment -- the roles model's Supervisor, `.asb/impl/ = read-only` -- refuses too
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    before = df.read_bytes()
    a.running("supervisor", policy="connect:%s\tread-only\t.agent-sandbox [connect:supervisor]\n" % a.p(".asb/impl"))
    st, out = a.init("roles --no-env", env)
    assert st == 2
    assert ("role 'supervisor': .asb/impl/1/.env would be moved from under it (--no-env: its environment goes to .asb/backup/)"
            " -- first: agent-sandbox --role supervisor --shutdown claude") in out
    assert df.read_bytes() == before and a.p(".asb/impl/1/.env/conda-meta").is_dir()


def test_a_model_sections_line_naming_another_built_environment_is_left_and_named(hs, tmp_path):
    # ruling 7 by R1's F4 rule, the user's word: a key that resolves to a built conda
    # environment (conda-meta in it) other than NAME is named; any other path line is the
    # user's, left unnamed; one not there cannot be told, left unnamed
    root = tmp_path / "conda"
    a = hs()
    env = _conda(a, root)
    assert a.init("roles --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    other, data, gone = ("%s/ = read-only" % (root / "envs/other"), "%s/ = read-write" % (tmp_path / "data"),
                         "%s/ = read-only" % (root / "envs/gone"))
    (tmp_path / "data").mkdir()
    df.write_text(df.read_text().replace("[connect:setup]\n", "[connect:setup]\n\t%s\n\t%s\n\t%s\n" % (other, data, gone), 1))
    st, out = a.init("roles --no-env", env)
    assert st == 0, out
    after = items(df.read_text(), "connect:setup")
    assert other in after and data in after and gone in after
    assert "--init: left in the model's sections, as each names another conda environment than dev: yours to keep or remove\n    [connect:setup] %s\n" % other in out
    assert str(tmp_path / "data") not in out and str(root / "envs/gone") not in out


def test_a_failed_write_after_the_moves_puts_them_back(hs, tmp_path, monkeypatch):
    # P1's ruling on R1's N1 (R1's P4): the one write fails after the moves -- they are put
    # back, so the file, which still names the environment, finds it where it was
    from agent_sandbox.core import files
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    df = a.p(".agent-sandbox")
    before = df.read_bytes()

    def boom(f, text, environ):  # the real Writer.dotfile; its helper fails
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(files, "deprecated_write_checked", boom)
    # T85: the OSError reaches the one handler (this asserted it propagated, pytest.raises:
    # the missing handler, pinned): status 1 and its line. THE LINE IS FALSE here: it says
    # "stopped partway, and what it wrote is kept" while the file is unchanged and the
    # moves are put back -- Writer.dotfile counts a change before its helper begins, since
    # an in-place write that fails may have written part. T86 (the checked write, which
    # can say whether it began) must make it exact; this pins what the run says until then
    # (the user's rule: a false message is a real bug; P1's ruling on R1's F2)
    st, out = a.init("roles implementer=2 --no-env", env)
    assert st == 1
    assert out.endswith("agent-sandbox: --init: No space left on device; --init stopped partway, and what it wrote is kept "
                        "-- put that right and run --init again, which finishes the job\n")
    assert "--init: .agent-sandbox could not be written: the environments moved for it are put back" in out
    assert df.read_bytes() == before
    for n in (1, 2):
        assert a.p(".asb/impl/%d/.env/conda-meta" % n).is_dir()
    assert not any(os.listdir(a.p(".asb/backup/" + b)) for b in os.listdir(a.p(".asb/backup")))


def test_a_failed_write_whose_moves_cannot_all_be_put_back_says_stopped_partway(hs, tmp_path, monkeypatch):
    # T85: a move that cannot be put back stays (Writer.changed): the handler's "stopped
    # partway", the environment where it went
    from agent_sandbox.init import noenv, writer
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    monkeypatch.setattr(writer.Writer, "dotfile", lambda self, text: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    real, n = os.rename, []

    def rename(src, dst):  # the two moves; then each move back fails
        n.append(1)
        if len(n) > 2:
            raise PermissionError(13, "Permission denied")
        return real(src, dst)
    monkeypatch.setattr(noenv.os, "rename", rename)
    st, out = a.init("roles implementer=2 --no-env", env)
    assert st == 1
    assert ".asb/impl/2/.env could not be put back" in out
    assert out.endswith("agent-sandbox: --init: No space left on device; --init stopped partway, and what it wrote is kept "
                        "-- put that right and run --init again, which finishes the job\n")


def test_the_shared_kind_moves_nothing_even_where_a_model_names_a_clones_prefix(hs, tmp_path):
    # P1's ruling on R1's N3, the user's word of 485 in code (noenv.edit's shared guard): a
    # user's model whose [conda:R-{n}] `.asb/impl/{n}/{envdir}` prefix is no `#@own`
    # line, given --shared-env, then --no-env: nothing moved
    import shutil
    from conftest import ROOT
    a = hs()
    env = _conda(a, tmp_path / "conda")
    m = tmp_path / "models/roles"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    for x in ("#@own [conda:implementer-{n}]", "#@own prefix = .asb/impl/{n}/{envdir}"):
        assert t.count(x) == 1
        t = t.replace(x, x.removeprefix("#@own "))
    (m / "agent-sandbox").write_text(t)
    assert a.init("%s --shared-env dev" % m, env)[0] == 0
    assert has_item(a.p(".agent-sandbox").read_text(), "conda:implementer-1", "prefix = .asb/impl/1/.env")
    os.makedirs(a.p(".asb/impl/1/.env/conda-meta"), exist_ok=True)
    st, out = a.init("%s --no-env" % m, env)
    assert st == 0, out
    assert a.p(".asb/impl/1/.env/conda-meta").is_dir() and not a.p(".asb/backup").exists()
    assert "moved each Implementer's environment" not in out


def test_a_users_own_section_naming_no_environment_is_not_named(hs, tmp_path):
    # `prefix = -` names none (a launch reads it so): nothing to say of it
    a = hs()
    env = _conda(a, tmp_path / "conda")
    df = a.p(".agent-sandbox")
    df.write_text("[conda:x-*]\nprefix = -\n")
    st, out = a.init("github --no-env", env)
    assert st == 0, out
    assert items(df.read_text(), "conda:x-*") == ["prefix = -"] and "your own sections" not in out


def test_a_readded_instances_backup_directory_that_cannot_be_made_puts_back_the_moves(hs, tmp_path, monkeypatch):
    # T85: _backup_dir raises its OSError for a directory it cannot make (not a name
    # taken); a re-added instance's old clone asks for one after --no-env's moves, which
    # are put back, so the handler's "nothing was written" is true (R1, as T87's B1)
    import errno
    a = hs()
    env = _conda(a, tmp_path / "conda")
    assert a.init("roles implementer=2 --env dev", env)[0] == 0
    assert a.init("roles implementer=1", env)[0] == 0  # implementer-2's old clone left
    df = a.p(".agent-sandbox")
    before = df.read_bytes()
    real = os.mkdir

    def mkdir(p, *args, **kw):
        if "implementer-2-" in os.fspath(p):
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), os.fspath(p))
        return real(p, *args, **kw)
    monkeypatch.setattr(os, "mkdir", mkdir)
    st, out = a.init("roles implementer=2 --no-env", env)
    monkeypatch.setattr(os, "mkdir", real)
    assert st == 1
    assert out.endswith(": Permission denied; nothing was written -- put that right and run --init again\n")
    assert df.read_bytes() == before
    assert a.p(".asb/impl/1/.env/conda-meta").is_dir()  # put back
    assert not any(os.listdir(a.p(".asb/backup/" + b)) for b in os.listdir(a.p(".asb/backup")))
