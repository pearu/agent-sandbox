"""The project as one pathlib.Path (T65's commit 14, the user's ruling on C6): the
deliberate differences from the engine's bash, each pinned here.

- At a cwd of `/`, a path in the project is `/x`, not the bash's `//x`: a running
  sandbox's bind under `/` is the project's (checks.running), where the bash's
  `startswith("//")` never matched one.
- A path with a trailing `/` loses it: os.path.lexists and isfile answer for the path
  without it (a file there exists; with the `/` it did not).
- checks._static checks the project itself, never through a link (the port's lstat of
  `PROJ/` followed one).

And what is not a difference: a path a model or the file gives as absolute stays in the
project (writer.in_project), as the bash's "$proj/$rel" kept it, PROJ//ABS -- `proj / ABS`
would be ABS itself (R1's F9 on commit 14); a message then shows PROJ/ABS."""

import os
import pathlib
import shutil
import types

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.init import checks, writes
from agent_sandbox.init.writer import Writer, in_project
from conftest import ROOT
from init_harness import Harness


def test_at_the_root_a_running_sandboxs_bind_under_it_is_the_projects(tmp_path, monkeypatch):
    state = tmp_path / "state"
    sb = state / "agent-sandbox/claude/-slug/dev"
    (sb / "keeper").mkdir(parents=True)
    bound = tmp_path / "f"
    bound.write_text("x\n")
    (sb / "keeper/binds").write_bytes(("rw\0rw\0n\0%s\0" % bound).encode())
    asked = []
    monkeypatch.setattr(checks, "_change", lambda run, rel: asked.append(rel) or "")
    run = types.SimpleNamespace(
        proj=pathlib.Path("/"), environ={"XDG_STATE_HOME": str(state)}, invoked="asb",
        engine=types.SimpleNamespace(ask=lambda name, *a, **kw: (0, list(a))),
        plan=types.SimpleNamespace(clones=[]), existing=types.SimpleNamespace(readd=set()))
    checks.running(run)
    assert asked == [str(bound)[1:]]


def test_a_left_path_with_a_trailing_slash_is_said_when_a_file_is_there(tmp_path, capfd):
    (tmp_path / ".asb").mkdir()
    (tmp_path / ".asb/foo").write_text("")
    (tmp_path / ".agent-sandbox").write_text("")
    run = types.SimpleNamespace(
        writer=Writer(tmp_path, {}), proj=tmp_path, df=tmp_path / ".agent-sandbox",
        plan=types.SimpleNamespace(rminsts=[("x-2", "X2", "x", "2")], rmleft=[".asb/foo/"]))
    writes._removed(run)
    assert "theirs and never removed by --init: .asb/foo/" in capfd.readouterr().err


def test_static_checks_the_project_itself_never_through_a_link(tmp_path):
    (tmp_path / "real").mkdir()
    os.symlink("real", tmp_path / "link")
    checks._static(tmp_path / "real", "d", "/")
    with pytest.raises(Refused) as e:
        checks._static(tmp_path / "link", "d", "/")
    assert e.value.status == 2


def test_in_project_keeps_an_absolute_path_in_the_project():
    proj = pathlib.Path("/p")
    assert in_project(proj, ".asb/x") == pathlib.Path("/p/.asb/x")
    assert in_project(proj, "/abs/x") == pathlib.Path("/p/abs/x")
    assert in_project(proj, "//abs/x") == pathlib.Path("/p/abs/x")  # lstrip: `//` too
    assert in_project(proj, "") == in_project(proj, "/") == proj


# R1's probe (.asb/review/reviewer-1/t65/abs_paths_probe.py): one line of the roles model
# made absolute, ABS a directory beside the project; what --init makes is in the project
@pytest.mark.parametrize("old, new, counts, made", [
    ("#@ inbox = .asb/coord/to/{role}.md", "#@ inbox = ABS/inbox-{role}.md", "", "inbox-planner-1.md"),
    ("#@ clone = .asb/impl/{n}/ ", "#@ clone = ABS/impl/{n}/ ", "implementer=1", "impl"),
    ("start = .asb/start/implementer.md", "start = ABS/start.md", "implementer=1", "start.md"),
])
def test_a_models_absolute_path_is_made_in_the_project(tmp_path, capfd, old, new, counts, made):
    hs = Harness(tmp_path, capfd)
    out = hs.h / "outside"
    out.mkdir()
    m = hs.h / "model"
    shutil.copytree(os.path.join(ROOT, "models/roles"), m)
    t = (m / "agent-sandbox").read_text()
    assert old in t
    (m / "agent-sandbox").write_text(t.replace(old, new.replace("ABS", str(out)), 1))
    st, _ = hs.init(("%s %s" % (m, counts)).strip())
    assert st == 0
    assert os.listdir(out) == []
    assert made in os.listdir(str(hs.proj) + "/" + str(out))
