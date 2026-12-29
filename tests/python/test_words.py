"""bwrap's words, read into rows and said again (agent_sandbox/launch/words.py, #504, Stage 5a); and the engine's own table of them, until the engine reads them no more."""

import pathlib
import random
import re

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.mounts import How, Mount
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import words
from agent_sandbox.launch.words import OPTIONS, Row, rows, said
from conftest import ROOT
from mounts_harness import Case


@pytest.fixture
def case(tmp_path):
    return Case(tmp_path)


def test_every_option_that_the_engine_knows_is_read_with_as_many_arguments():
    text = pathlib.Path(ROOT, "agent-sandbox").read_text(encoding="utf-8")
    table = re.search(r"(?m)^_as_bwrap_table='([^']*)'", text)[1].splitlines()
    engine = {o: (int(n), kind) for o, n, kind in (x.split() for x in table)}
    assert {o: x.args for o, x in OPTIONS.items()} == {o: n for o, (n, _) in engine.items()}
    assert {o for o, x in OPTIONS.items() if x.qualifies} == {o for o, (_, kind) in engine.items() if kind == "qualify"}
    mounts = {o for o, x in OPTIONS.items() if rows([*(["--overlay-src", "/usr"] if o == "--overlay" else []), o, *["/usr"] * x.args, "--unshare-all"], Ways())[0].mount}
    assert mounts == {o for o, (_, kind) in engine.items() if kind in ("bind", "mount")}


def test_what_is_read_is_said_again_as_it_was(case):
    w = ["--perms", "755", "--size", "9", "--tmpfs", "/t//x/", "--overlay-src", "/usr", "--overlay", "/u", "/w", "/o", "--setenv", "HOME", "--bind", "--symlink", "../a\tb", "/l\n", "--unshare-all", "--chmod", "700", "/usr/"]
    rs = rows(w, Ways())
    assert said(rs) == w and [r.at for r in rs] == ["/t/x", "/o", "", "/l\n", "", "/usr"]
    draw = random.Random(1)
    for _ in range(300):
        w = [x for o in draw.choices([o for o in OPTIONS if not OPTIONS[o].qualifies], k=6) for x in (o, *draw.choices(["/usr", "/a//b", "--bind", "", "x\ty"], k=OPTIONS[o].args))]
        assert said(rows(w, Ways())) == w


@pytest.mark.parametrize("bad, at", [(["--unshare-all", "--such", "x"], 1), (["/usr"], 0), (["--bind", "/a"], 0), (["--setenv", "A"], 0), (["--unshare-all", "--"], 1)])
def test_what_is_no_option_of_bwraps_is_refused(bad, at):
    with pytest.raises(Refused) as e:
        rows(bad, Ways())
    assert e.value.status == 1 and e.value.messages == ("the pins cannot read the bwrap option '%s' (at %d): this is a bug in agent-sandbox, and the launch is refused rather than run without them" % (bad[at], at),)


def one(*w):
    return rows([*w, "--unshare-all"], Ways())[0].mount


def test_the_mount_of_each_option(case):
    d, f, no = str(case.ext / "d"), str(case.ext / "f"), str(case.ext / "no")
    for o in "--bind", "--bind-try", "--dev-bind", "--dev-bind-try":
        assert one(o, d, "/p") == Mount("/p", How.READ_WRITE, d) and one(o, f, "/p") == Mount("/p", How.FILE, f, directory=False)
    for o in "--ro-bind", "--ro-bind-try":
        assert one(o, d, "/p") == Mount("/p", How.READ_ONLY, d) and one(o, f, "/p") == Mount("/p", How.READ_ONLY, f, directory=False)
    assert one("--bind-try", no, "/p") is None and one("--ro-bind-try", no, "/p") is None and one("--dir", "/p") is None and one("--symlink", "x", "/p") is None and one("--file", "9", "/p") is None
    for o in "--tmpfs", "--dev", "--proc", "--mqueue", "--tmp-overlay", "--ro-overlay":
        assert one(o, "/p") == Mount("/p", How.NOTHING, "")
    for o in "--bind-fd", "--ro-bind-fd", "--bind-data", "--ro-bind-data":
        assert one(o, "9", "/p") == Mount("/p", How.NOTHING, "", directory=False)
    assert one("--overlay-src", d, "--overlay", "/u/", "/w", "/p") == Mount("/p", How.LAYER, d, upper="/u")


def test_a_source_is_known_by_where_it_leads(case):
    case.link("%X/l", "d")
    assert one("--bind", str(case.ext / "l/in"), "/p").source == str(case.ext / "d/in")


def test_what_is_made_read_only_later_is_read_only_and_what_comes_after_that_is_not(case):
    d = str(case.ext / "d")
    ms = [r.mount for r in rows(["--bind", d, "/p", "--remount-ro", "/p/", "--bind", d, "/p", "--bind", d, "/q"], Ways())]
    assert [m and m.how for m in ms] == [How.READ_ONLY, None, How.READ_WRITE, How.READ_WRITE]


def test_a_rows_values_are_the_arguments_of_its_options():
    r, s = rows(["--perms", "700", "--tmpfs", "/p", "--setenv", "--bind", "--tmpfs"], Ways())
    assert list(r.values) == ["700", "/p"] and list(s.values) == ["--bind", "--tmpfs"]


def test_a_row_is_put_elsewhere_with_what_qualifies_it():
    rs = rows(["--perms", "700", "--tmpfs", "/p", "--overlay-src", "/usr", "--overlay", "/u", "/w", "/o", "--ro-bind", "/usr", "/b"], Ways())
    assert rs[0].put(at="/z").words == ("--perms", "700", "--tmpfs", "/z") and rs[1].put(at="/z", source="/s").words == ("--overlay-src", "/s", "--overlay", "/u", "/w", "/z")
    new = rs[2].put(at="/z", source="/s")
    assert new == Row(("--ro-bind", "/s", "/z"), "/z", rs[2].mount._replace(at="/z", source="/s"), "/b") and rs[2].line == new.line == new.put(at="/y").line == "/b" and rs[0].source == "" and rs[1].source == "/usr"
    assert words.bound(Mount("/a", How.FILE, "/b", directory=False)).words == ("--bind", "/b", "/a") and words.linked("t", "/l") == Row(("--symlink", "t", "/l"), "/l")
