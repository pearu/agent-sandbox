"""No commented-out environment sections (T83(b), T68's Q3, Q-b, Q-e): an --init without an
environment writes none of the environment's lines; a later --init --env adds them -- the
[conda...] sections the file lacks as new sections, the environment's lines an existing
section lacks to it (rerun.EnvLines) -- an old file's commented-out copies holding none back
and named, stale; the --env-dir rename an edit of the instances' items. This replaces the
completion of the commented-out lines (rerun.Completion) and --init's reading of a
commented-out header as a section, whose tests went with them (the user's rule on
replacing a feature, 365). In-process (init_harness)."""

import collections
import os
import re
import shutil

import pytest

from agent_sandbox.core import policy
from agent_sandbox.core.connect import Of, declared
from agent_sandbox.core.contract import Contract
from agent_sandbox.core.document import Document
from agent_sandbox.core.protected import Guard
from agent_sandbox.init.render import EnvDirs
from dotfile_view import has_item, items
from init_harness import Harness
from odd_names import NAMES, prints


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


def _conda(hs):
    (hs.h / "conda/envs/dev/conda-meta").mkdir(parents=True, exist_ok=True)
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    return {"MAMBA_ROOT_PREFIX": str(hs.h / "conda"), "CONDA_EXE": str(stub)}


def _names(text):
    return [s.name for s in Document.parse(text).sections]


@pytest.mark.parametrize("model", ["roles", "github"])
def test_no_environment_no_environments_line(hs, model):
    st, out = hs.init("%s --no-env" % model)
    assert st == 0, out
    text = hs.p(".agent-sandbox").read_text()
    assert not [x for x in text.split("\n") if "ENVPATH" in x or x.lstrip(" \t#").startswith("[conda:")]
    assert "--init --env NAME" in out


@pytest.mark.parametrize("model, sec, line", [
    ("github", "connect:gh-*", "{p}/ = copy-on-write"),
    ("roles", "connect:setup", "{p}/ = read-write"),
])
def test_env_adds_the_conda_sections_and_the_lines_a_section_lacks(hs, model, sec, line):
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("%s --no-env" % model, env)[0] == 0
    df = hs.p(".agent-sandbox")
    before = _names(df.read_text())
    old = {(sc.name, x.norm) for sc in Document.parse(df.read_text()).sections for x in sc.items()} - {("conda", "prefix = -")}
    st, out = hs.init("%s --env %s" % (model, p), env)
    assert st == 0, out
    text = df.read_text()
    # nothing else changed: every item the file had is there still (--no-env's record aside)
    assert old <= {(sc.name, x.norm) for sc in Document.parse(text).sections for x in sc.items()}
    assert has_item(text, sec, line.format(p=p))  # an existing section's line, added to it
    new = [n for n in _names(text) if n not in before]
    assert new and all(n.startswith("conda:") for n in new)  # the [conda...] sections, new
    assert all(has_item(text, n, "prefix = %s" % p) or n.startswith("conda:implementer-") for n in new)
    assert "--init: added to .agent-sandbox, for --env %s (%s), the environment's line" % (p, p) in out
    assert "    [%s] %s\n" % (sec, line.format(p=p)) in out
    # run again: nothing to add, nothing written
    raw = df.read_bytes()
    st, out = hs.init("%s --env %s" % (model, p), env)
    assert st == 0 and df.read_bytes() == raw and "the environment's line" not in out


def test_an_old_files_commented_out_copies_hold_none_back_and_are_named_stale(hs):
    # Q-e's test: an old file written without an environment, then --env: every
    # environment line is added, none held back by its commented-out copy (Q-b names them)
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("github --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    # as an --init before T83(b) left it: the copies commented out in their places
    text = text.replace("[connect:gh-*]\n", "[connect:gh-*]\n\t# ENVPATH/ = copy-on-write\n", 1)
    text = text.replace("[net:gh-*]", "# [conda:gh-*]\n# prefix = ENVPATH\n\n[net:gh-*]", 1)
    df.write_text(text)
    lines = df.read_text().split("\n")
    stale = [i + 1 for i, x in enumerate(lines) if "ENVPATH" in x or x.startswith("# [conda:")]
    st, out = hs.init("github --env %s" % p, env)
    assert st == 0, out
    got = df.read_text()
    assert has_item(got, "connect:gh-*", "%s/ = copy-on-write" % p) and has_item(got, "conda:gh-*", "prefix = %s" % p)
    assert "the environment's lines an older --init wrote commented out without an environment: stale" in out
    for n in stale:
        assert "    line %d: " % n in out
    assert "# ENVPATH/ = copy-on-write" in got  # named, and left: nothing written on their account


def test_a_section_naming_another_environment_refuses_the_run(hs):
    env = _conda(hs)
    (hs.h / "other/conda-meta").mkdir(parents=True)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("github --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text() + "\n[conda:gh-*]\n\tprefix = %s\n" % (hs.h / "other"))
    before = df.read_bytes()
    st, out = hs.init("github --env %s" % p, env)
    assert st == 1
    assert "--init: .agent-sandbox's [conda:gh-*] has 'prefix = %s', another environment than --env %s" % (hs.h / "other", p) in out
    assert df.read_bytes() == before


def test_a_key_the_user_gave_another_value_is_kept(hs):
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("roles --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text() + "\n[conda:supervisor]\n\twrite = 0\n")
    st, out = hs.init("roles --env %s" % p, env)
    assert st == 0, out
    got = items(df.read_text(), "conda:supervisor")
    assert "write = 0" in got and "write = 1" not in got and ("prefix = %s" % p) in got


@pytest.mark.parametrize("crlf", [False, True])
def test_the_env_dir_rename_is_an_edit_of_the_items(hs, crlf):
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("roles implementer=2 --env %s" % p, env)[0] == 0
    import shutil
    for n in (1, 2):
        shutil.rmtree(hs.p(".asb/impl/%d/.env" % n), ignore_errors=True)
    df = hs.p(".agent-sandbox")
    text = df.read_text() + "\n# prefix = .asb/impl/1/.env  # a note of mine\n"
    df.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode())
    st, out = hs.init("roles implementer=2 --env %s --env-dir _env" % p, env)
    assert st == 0, out
    got = df.read_bytes().decode()
    assert ("\r\n" in got) == crlf
    for n in (1, 2):
        assert has_item(got, "conda:implementer-%d" % n, "prefix = .asb/impl/%d/_env" % n)
        # its comment too: `.asb/impl/N/ = read-write  # its clone's tree, with its _env`
        assert any(x.strip().startswith(".asb/impl/%d/ = read-write" % n) and x.rstrip("\r").endswith("with its _env") for x in got.split("\n"))
    assert "# prefix = .asb/impl/1/.env  # a note of mine" in got  # a comment line: left
    assert "--init: renamed in .agent-sandbox the environment's directory of implementer-1 implementer-2 to _env" in out


def test_rename_line_with_nothing_renamed_is_the_line_itself():
    assert EnvDirs().rename_line("prefix = .asb/impl/1/.env") == "prefix = .asb/impl/1/.env"


def test_conda_base_on_a_no_env_file_writes_the_base_with_each_prefix_added(hs):
    # T57 with T83(b): the [conda...] sections an --env adds carry the base beside the prefix
    env = _conda(hs)
    assert hs.init("github --no-env", env)[0] == 0
    st, out = hs.init("github --env dev --conda-base host", env)
    assert st == 0, out
    got = items(hs.p(".agent-sandbox").read_text(), "conda:gh-*")
    assert got[0].startswith("prefix = ") and got[1] == "base = host"


@pytest.mark.parametrize("words", ["github", "github --env {p}"])
def test_a_line_the_user_removed_from_a_file_with_the_environment_is_named_not_written_back(hs, words):
    # R1's F1 on T83(b) (its probe E1), the user's ruling: the file holds the environment,
    # so the line a section lacks is an --apply line, as before, and nothing is written --
    # a plain re-run (the environment from the file, #427) or --env alike
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("github --env %s" % p, env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(re.sub(r"(?m)^\t%s/ = copy-on-write.*\n" % re.escape(p), "", df.read_text(), count=1))
    before = items(df.read_text(), "connect:gh-*")
    st, out = hs.init(words.format(p=p), env)
    assert st == 0, out
    assert items(df.read_text(), "connect:gh-*") == before
    assert "--apply '[connect:gh-*]' '%s/ = copy-on-write'" % p in out
    assert "the environment's line" not in out


def test_a_section_the_user_wrote_in_a_file_with_the_environment_is_left_and_its_lines_named(hs):
    # R1's F1: a section of the model's the user wrote, holding none of the environment's
    # lines, where the model's other sections hold the environment: nothing added to it,
    # its lines named with an --apply line
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("roles --env %s" % p, env)[0] == 0
    df = hs.p(".agent-sandbox")
    # the user's own [conda:supervisor] for --init's, renamed out of the way
    text = re.sub(r"(?m)^\[conda:supervisor\]", "[conda:supervisor-old]", df.read_text())  # (the template writes it twice)
    df.write_text(text + "\n[conda:supervisor]\n\tbase = host\n")
    st, out = hs.init("roles --env %s" % p, env)
    assert st == 0, out
    assert items(df.read_text(), "conda:supervisor") == ["base = host"]
    assert "--apply '[conda:supervisor]' 'prefix = %s'" % p in out


def test_the_boundary_a_file_with_no_environment_gets_it_one_with_it_names_what_it_lacks(hs):
    # the boundary of R1's F1: the same section lacking the same line is written where no
    # section of the model's holds the environment (a --no-env file), and named where one
    # does
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("github --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    st, out = hs.init("github --env %s" % p, env)
    assert st == 0, out
    assert has_item(df.read_text(), "connect:gh-*", "%s/ = copy-on-write" % p)
    assert "    [connect:gh-*] %s/ = copy-on-write\n" % p in out and "--apply" not in out
    df.write_text(re.sub(r"(?m)^\t%s/ = copy-on-write.*\n" % re.escape(p), "", df.read_text(), count=1))
    st, out = hs.init("github --env %s" % p, env)
    assert st == 0, out
    assert not has_item(df.read_text(), "connect:gh-*", "%s/ = copy-on-write" % p)
    assert "--apply '[connect:gh-*]' '%s/ = copy-on-write'" % p in out


def test_a_section_the_user_wrote_in_a_file_with_no_environment_gets_the_prefix(hs):
    # the boundary of R1's F1, the oracle's [11]'s case: the user's [conda...] section holds
    # a line of the environment's that names no prefix; the model's sections hold no
    # environment, so its lines are added to it
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("roles --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text() + "\n[conda:supervisor]\n\twrite = 1\n")
    st, out = hs.init("roles --env %s" % p, env)
    assert st == 0, out
    assert items(df.read_text(), "conda:supervisor") == ["write = 1", "prefix = %s" % p]
    assert "--apply" not in out


def test_a_commented_out_line_naming_the_prefix_is_no_environment_held(hs):
    # Q-e on R1's F1's boundary: a commented-out copy of a line naming the prefix holds no
    # environment, so the lines are added (the line itself among them)
    env = _conda(hs)
    p = str(hs.h / "conda/envs/dev")
    assert hs.init("github --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text(df.read_text().replace("[connect:gh-*]\n", "[connect:gh-*]\n\t# %s/ = copy-on-write\n" % p, 1))
    st, out = hs.init("github --env %s" % p, env)
    assert st == 0, out
    assert has_item(df.read_text(), "connect:gh-*", "%s/ = copy-on-write" % p)
    assert "--apply" not in out


# T84: --shared-env on a file holding no environment writes the {editable} lines, one per
# editable source, as a first --shared-env does; until T84 it named each with --apply


def _shared(hs, sources=("torch",)):
    """A conda base with two environments, dev and other, whose editable installs import
    from SOURCES (each a tree under $H/src, outside the project and the environment)."""
    root = hs.h / "conda"
    for n in ("dev", "other"):
        sp = root / "envs" / n / "lib/python3.12/site-packages"
        sp.mkdir(parents=True, exist_ok=True)
        (root / "envs" / n / "conda-meta").mkdir(exist_ok=True)
        for s in sources:
            (hs.h / "src" / s).mkdir(parents=True, exist_ok=True)
        (sp / "x.pth").write_text("".join("%s\n" % (hs.h / "src" / s) for s in sources))
    env = _conda(hs)
    return env, str(root / "envs/other")


def _by_name(text, but=()):
    """Each section name's items, a multiset, the names BUT matches left out."""
    out: dict = {}
    for s in Document.parse(text).sections:
        if not any(re.fullmatch(b, s.name) for b in but):
            out.setdefault(s.name, collections.Counter()).update(x.norm for x in s.items())
    return out


def _sources(text, path):
    return [(s.name, x.norm) for s in Document.parse(text).sections for x in s.items() if x.key == path + "/"]


MODELS = {"roles": "roles planner=1 implementer=1 reviewer=1", "github": "github"}
# what the first --no-env wrote and --shared-env leaves, main's behaviour (I1's T78
# checkpoint, §1.3 points 2 and 3): the setup role's sections, said as left over; and
# roles' two [permissions:supervisor] lines for updating an own environment, T78's
SETUP = {"roles": (r".*:setup",), "github": (r".*:gh-setup",)}
LEFT = {"roles": {"permissions:supervisor": ["Bash(conda env update:*)", "Bash(micromamba env update:*)"]}, "github": {}}


@pytest.mark.parametrize("model", ["roles", "github"])
def test_shared_env_on_a_no_env_file_equals_a_first_shared_env(hs, model):
    env, p = _shared(hs)
    df = hs.p(".agent-sandbox")
    st, out = hs.init("%s --shared-env other" % MODELS[model], env)
    assert st == 0, out
    first = df.read_text()
    assert _sources(first, str(hs.h / "src/torch"))  # what the two paths must agree on
    df.unlink()
    assert hs.init("%s --no-env" % MODELS[model], env)[0] == 0
    st, out = hs.init("%s --shared-env other" % MODELS[model], env)
    assert st == 0, out
    got, want = _by_name(df.read_text(), SETUP[model]), _by_name(first, SETUP[model])
    assert {n: sorted((got[n] - want.get(n, collections.Counter())).elements()) for n in got
            if got[n] != want.get(n)} == LEFT[model]
    assert set(want) <= set(got) and all(not (want[n] - got[n]) for n in want)
    assert "read-only'" not in out  # no --apply line for a source
    # run again: nothing to add, nothing written
    raw = df.read_bytes()
    st, out = hs.init("%s --shared-env other" % MODELS[model], env)
    assert st == 0 and df.read_bytes() == raw and "the environment's line" not in out, out


def test_shared_env_says_its_flag_and_each_source_line_it_added(hs):
    env, p = _shared(hs)
    assert hs.init("github --no-env", env)[0] == 0
    st, out = hs.init("github --shared-env other", env)
    assert st == 0, out
    assert "--init: added to .agent-sandbox, for --shared-env other (%s), the environment's lines its sections lacked:" % p in out
    assert "for --env" not in out
    assert "    [connect:gh-*] %s/ = read-only\n" % (hs.h / "src/torch") in out


def test_two_editable_sources_give_two_lines(hs):
    env, p = _shared(hs, ("torch", "vision"))
    assert hs.init("github --no-env", env)[0] == 0
    st, out = hs.init("github --shared-env other", env)
    assert st == 0, out
    got = hs.p(".agent-sandbox").read_text()
    for s in ("torch", "vision"):
        assert _sources(got, str(hs.h / "src" / s)) == [("connect:gh-*", "%s/ = read-only" % (hs.h / "src" / s))]


def test_no_editable_source_gives_no_line(hs):
    env, p = _shared(hs, ())
    assert hs.init("github --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    before = items(df.read_text(), "connect:gh-*")
    st, out = hs.init("github --shared-env other", env)
    assert st == 0, out
    got = items(df.read_text(), "connect:gh-*")
    assert [x for x in got if x not in before] == ["%s/ = copy-on-write" % p]  # the prefix's line alone
    assert "read-only" not in "".join(x for x in out.split("\n") if x.startswith("    ["))


def test_a_source_line_the_section_has_is_not_added_again(hs):
    env, p = _shared(hs, ("torch", "vision"))
    assert hs.init("github --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    torch = str(hs.h / "src/torch")
    df.write_text(df.read_text().replace("[connect:gh-*]\n", "[connect:gh-*]\n\t%s/ = read-only  # mine\n" % torch, 1))
    st, out = hs.init("github --shared-env other", env)
    assert st == 0, out
    got = df.read_text()
    assert _sources(got, torch) == [("connect:gh-*", "%s/ = read-only" % torch)]  # one: the user's
    assert "%s/ = read-only  # mine" % torch in got
    assert _sources(got, str(hs.h / "src/vision"))  # the other source, added
    assert "    [connect:gh-*] %s/" % torch not in out


def test_a_source_line_the_user_removed_from_a_file_with_the_environment_is_named_not_written_back(hs):
    # the boundary (_holds, the user's ruling of 476) for a source line: the file holds the
    # environment, so the line its section lacks is an --apply line, as before
    env, p = _shared(hs)
    assert hs.init("github --shared-env other", env)[0] == 0
    df = hs.p(".agent-sandbox")
    torch = str(hs.h / "src/torch")
    df.write_text(re.sub(r"(?m)^\t%s/ = read-only.*\n" % re.escape(torch), "", df.read_text(), count=1))
    before = df.read_bytes()
    st, out = hs.init("github --shared-env other", env)
    assert st == 0, out
    assert df.read_bytes() == before
    assert "--apply '[connect:gh-*]' '%s/ = read-only'" % torch in out
    assert "the environment's line" not in out


@pytest.mark.parametrize("form", ["absolute under $HOME", "no trailing slash", "relative to the project"])
def test_a_source_line_the_section_has_in_another_form_is_not_added_again(hs, form):
    # the launch keys a [connect] path by what it resolves to, and the same path again is
    # an override: a second line for the source, after the user's, would replace its mode
    under = hs.home if form == "absolute under $HOME" else hs.h
    env, p = _shared(hs)
    (hs.h / "conda/envs/other/lib/python3.12/site-packages/x.pth").write_text("%s\n" % (under / "src/torch"))
    (under / "src/torch").mkdir(parents=True, exist_ok=True)
    assert hs.init("github --no-env", env)[0] == 0
    df = hs.p(".agent-sandbox")
    mine = {"absolute under $HOME": "%s/ = read-write" % (under / "src/torch"),
            "no trailing slash": "%s = read-write" % (under / "src/torch"),
            # beside the project, as a source tree often is: the launch joins it to the project
            "relative to the project": "../src/torch/ = read-write"}[form]
    df.write_text(df.read_text().replace("[connect:gh-*]\n", "[connect:gh-*]\n\t%s  # mine\n" % mine, 1))
    st, out = hs.init("github --shared-env other", env)
    assert st == 0, out
    got = items(df.read_text(), "connect:gh-*")
    assert [x for x in got if "src/torch" in x] == [mine]
    assert "src/torch" not in "".join(x for x in out.split("\n") if x.startswith("    ["))


# ---- a source whose name is odd: declared where the line for it reads back as that source ----

def _odd(hs, names, name="other"):
    """The environment NAME imports from $H/src/N/NAME too, for each of NAMES, as pip records it."""
    env, p = _shared(hs)
    paths = []
    for i, x in enumerate(names):
        paths.append("%s/src/%d/%s" % (hs.h, i, x.replace("%T", str(hs.h))))
        os.makedirs(paths[-1])
        d = hs.h / "conda/envs" / name / ("lib/python3.12/site-packages/d%d-1.dist-info" % i)
        d.mkdir()
        (d / "direct_url.json").write_text('{"url": "file://%s", "dir_info": {"editable": true}}' % "".join("%%%02x" % b for b in os.fsencode(paths[-1])))
    return env, paths


def _declared(hs, text):
    """What each role's lines of [connect] in the file TEXT declare: (key, mode, source, scope), by asb's own readers."""
    of = Of(Contract("", ""), Guard(str(hs.home), "/state", "/root"), str(hs.proj), "x", lambda _: "")
    return {(d.key, d.mode, d.source, d.scope) for e in policy.read(text).everyone().many("connect") if "/" in e.value.partition("=")[0] for d in [declared(e.value, of)]}


@pytest.mark.parametrize("model", ["roles", "github"])
@pytest.mark.parametrize("again", [False, True], ids=["first", "again"])
def test_every_line_for_a_source_reads_back_as_that_source_and_no_name_is_said_as_it_is(hs, monkeypatch, model, again):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    df = hs.p(".agent-sandbox")
    env, _ = _shared(hs)
    if again:
        assert hs.init("%s --no-env" % MODELS[model], env)[0] == 0
    else:  # beside a file with no odd source
        assert hs.init("%s --shared-env other" % MODELS[model], env)[0] == 0
        plain = _declared(hs, df.read_text())
        shutil.rmtree(hs.p(".asb"))
        df.unlink()
    env, paths = _odd(hs, NAMES)
    st, out = hs.init("%s --shared-env other" % MODELS[model], env)
    assert st == 0, out[-2000:]
    got = _declared(hs, df.read_bytes().decode("utf-8", "surrogateescape"))
    ours = {x for x in got if "/src/" in x[0]}
    wrote = {x[0] for x in ours} - {str(hs.h / "src/torch")}
    assert ours == {(k, "read-only", None, "") for k in (*wrote, str(hs.h / "src/torch"))} and wrote <= set(paths) and 40 < len(wrote) < len(paths) - 40
    assert again or got - ours == {x for x in plain if "/src/" not in x[0]}
    said = [x for x in out.split("\n") if "/src/" in x]
    assert all(prints(x) for x in said) and any("it imports from" in x and "%s/src/torch" % hs.h in x for x in said)
    assert len([x for x in said if "cannot be written as a line of [connect]: not declared" in x]) == len(paths) - len(wrote)


def test_a_source_that_is_not_declared_is_said_and_the_others_are_as_before(hs):
    env, paths = _odd(hs, ["a = read-write outside:/x #y"])
    st, out = hs.init("github --shared-env other", env)
    assert st == 0, out
    assert "agent-sandbox: --init: it imports from %s/src/torch (editable installs), declared read-only where the model asks for {editable}\n" % hs.h in out
    assert "agent-sandbox: --init: it imports from %s too (an editable install), whose path cannot be written as a line of [connect]: not declared, and its imports of it fail inside\n" % paths[0] in out
    text = hs.p(".agent-sandbox").read_text()
    assert _sources(text, str(hs.h / "src/torch")) and "/src/0" not in text


def test_a_line_that_the_file_lacks_is_said_with_what_prints(hs, monkeypatch):
    """In the command that adds it, where the environment is in the file already."""
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    env, paths = _odd(hs, ["a\u202eb"])
    assert hs.init("github --shared-env other", env)[0] == 0
    df = hs.p(".agent-sandbox")
    df.write_text("".join(x for x in df.read_text().splitlines(True) if "/src/0" not in x))
    st, out = hs.init("github --shared-env other", env)
    assert st == 0 and "--apply '[connect:gh-*]' '%s/ = read-only'" % paths[0].replace("\u202e", "M-bM-^@M-.") in out and "\u202e" not in out
