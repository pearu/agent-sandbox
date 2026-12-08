"""A lowered count's removal of an instance's sections (rerun.Drop.remove, T83; the user's
rule of 468 on replacing a feature): by name, wherever a section stands -- the new feature,
which replaces main's "a section named as a removed instance's outside the model's marked
region is the user's, and stays" (its tests removed with it) -- and the protections that
still hold, each tested on its own:
  - a section goes with its lead when the lead is the template's; a lead of the user's
    stays, above the next section;
  - the comment lines that end a removed section which the template does not render (the
    user's) stay, above the next section (main's Drop told them from its own; restored);
  - a kept instance's sections, the user's lines in them, stay whole; a section of
    another name, and an unsuffixed one, stay;
  - the removed paths are recorded (rmleft); a commented-out section is none (T83(b)),
    its lines left;
  - the run names, per removed section, the lines the model did not render there (the
    user's), which went with it.
In-process (init_harness) and on Drop itself."""

import pytest

from agent_sandbox.core.document import Document
from agent_sandbox.init import rerun
from dotfile_view import dot_equal, has_item, items
from init_harness import Harness


class _R:
    model = "roles"

    def __init__(self):
        self.plan = type("P", (), {"rmleft": []})()


def _drop(rendered, lead=""):
    r = _R()
    d = rerun.Drop(r)
    d.add(rendered, lead)
    return d, r


@pytest.fixture
def hs(tmp_path, capfd):
    h = Harness(tmp_path, capfd)
    yield h
    h.stop()


# ---- on Drop itself ----------------------------------------------------------------------

def test_a_section_goes_with_its_lead_when_the_lead_is_the_templates_and_its_paths_are_recorded():
    d, r = _drop("# lead\n[connect:x-2]\n.asb/x/2/ = read-write", "# lead\n")
    head = "[connect:x-1]\na = 1\n"
    doc, gone, yours = d.remove(Document.parse(head + "\n# lead\n[connect:x-2]\n.asb/x/2/ = read-write\n"))
    assert doc.text() == Document.parse(head).text() and gone == ["[connect:x-2]"] and yours == []
    assert r.plan.rmleft == [".asb/x/2/"]


def test_a_lead_of_the_users_stays_above_the_next_section():
    d, _ = _drop("# lead\n[connect:x-2]\n.asb/x/2/ = read-write", "# lead\n")
    doc, _, _ = d.remove(Document.parse("[connect:x-1]\na = 1\n\n# mine\n[connect:x-2]\n.asb/x/2/ = read-write\n[y]\nc = 1\n"))
    assert doc.text() == Document.parse("[connect:x-1]\na = 1\n\n# mine\n[y]\nc = 1\n").text()


@pytest.mark.parametrize("end", ["\n", "\r\n"])
def test_the_users_comments_that_end_a_removed_section_stay_above_the_next_section(end):
    # restored (main's Drop kept them; T83(a) revision 0 took them): the template renders
    # `# its own` at the section's end, the user's `# mine` follows it with no blank line
    d, _ = _drop("[connect:x-2]\n.asb/x/2/ = read-write\n# its own")
    text = "[connect:x-1]\na = 1\n[connect:x-2]\n.asb/x/2/ = read-write\n# its own\n# mine\n# and mine\n[y]\nc = 1\n"
    doc, gone, yours = d.remove(Document.parse(text.replace("\n", end)))
    assert doc.crlf == (end == "\r\n") and gone == ["[connect:x-2]"] and yours == []
    assert doc.text() == Document.parse("[connect:x-1]\na = 1\n\n# mine\n# and mine\n[y]\nc = 1\n".replace("\n", end)).text()
    # with no section after it, at the end, after the section before
    doc, _, _ = d.remove(Document.parse("[connect:x-1]\na = 1\n[connect:x-2]\n.asb/x/2/ = read-write\n# mine\n".replace("\n", end)))
    assert doc.text() == Document.parse("[connect:x-1]\na = 1\n\n# mine\n".replace("\n", end)).text()


def test_a_section_named_as_a_removed_instances_goes_wherever_it_stands_its_users_lines_named():
    # the new feature (T83; the user's decision on attribution by name, 381/383, applied to
    # the removal): no marks' region; the user's lines go with it, and are named
    d, _ = _drop("[connect:x-2]\n.asb/x/2/ = read-write")
    doc, gone, yours = d.remove(Document.parse("[connect:x-2]\n.asb/mine/ = read-only  # mine\n.asb/x/2/ = read-write\n[y]\nc = 1\n"))
    assert [s.name for s in doc.sections] == ["", "y"] and gone == ["[connect:x-2]"]
    assert yours == [("[connect:x-2]", [".asb/mine/ = read-only  # mine"])]


def test_a_commented_out_section_is_none_and_its_lines_stay():
    # T83(b) (Q3): no section; a lowered count leaves an older --init's commented-out copy
    # as the comments it is (it went with its own lines while --init read it as a section)
    d, _ = _drop("[conda:x-2]\nprefix = /env", "")
    text = "[connect:x-1]\na = 1\n\t# [conda:x-2]\n\t# prefix = ENVPATH\n"
    doc, gone, yours = d.remove(Document.parse(text))
    assert doc.text() == Document.parse(text).text() and gone == [] and yours == []


# ---- a run -------------------------------------------------------------------------------

def test_a_kept_instances_sections_and_another_names_and_an_unsuffixed_one_stay_whole(hs):
    st, out = hs.init("roles implementer=2 --no-env")
    assert st == 0, out
    df = hs.p(".agent-sandbox")
    text = df.read_text().replace("[connect:implementer-1]\n", "[connect:implementer-1]\n\t.asb/mine/1/ = read-only\n", 1)
    df.write_text(text + "\n[connect:mine]\n\t.asb/mine/ = read-only\n\n[allow]\n\texample.org\n")
    st, out = hs.init("roles implementer=1 --no-env")
    assert st == 0, out
    text = df.read_text()
    assert has_item(text, "connect:implementer-1", ".asb/mine/1/ = read-only")
    assert ".asb/impl/1/ = read-write" in " ".join(items(text, "connect:implementer-1"))
    assert items(text, "connect:mine") == [".asb/mine/ = read-only"] and items(text, "allow") == ["example.org"]
    assert not [x for x in text.split("\n") if "implementer-2]" in x], [x for x in text.split("\n") if "implementer-2]" in x]
    assert "went the line" not in out
    # the removed instance's files go with its sections, together (T81's interim test's
    # protection, which holds)
    assert not hs.p(".asb/roles/implementer-2.md").exists() and "removed implementer-2" in out


@pytest.mark.parametrize("crlf", [False, True])
def test_a_run_keeps_the_users_comment_after_a_removed_section_and_names_the_users_lines_in_it(hs, crlf):
    st, out = hs.init("roles implementer=2 --no-env")
    assert st == 0, out
    df = hs.p(".agent-sandbox")
    text = df.read_text()
    # the user's item in [connect:implementer-2], and a comment of theirs ending it
    head = "[connect:implementer-2]\n"
    at = text.index(head)
    end = text.index("\n\n", at) + 1
    text = text[:at] + head + "\t.asb/mine/ = read-only\n" + text[at + len(head):end] + "\t# my note on implementer-3\n" + text[end:]
    df.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode())
    before = df.read_text()
    st, out = hs.init("roles implementer=1 --no-env")
    assert st == 0, out
    assert "removed from .agent-sandbox: [connect:implementer-2]" in out
    assert "--init: with [connect:implementer-2] went the line --init did not write there, yours: .asb/mine/ = read-only\n" in out
    after = df.read_bytes()
    assert (b"\r\n" in after) == crlf
    assert "# my note on implementer-3" in after.decode() and ".asb/mine/" not in after.decode()
    assert not dot_equal(before, after.decode())


def test_a_base_line_init_recorded_is_not_named_as_the_users(hs):
    # T57: --init writes `base = X` beside the environment's prefix, where the template
    # renders none; a role set to 0 takes its [conda:ROLE-*] section with it, and that line
    # is --init's, not the user's
    stub = hs.bin / "conda"
    stub.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -p ] && mkdir -p "$2/conda-meta"; shift; done\n')
    stub.chmod(0o755)
    mm = hs.home / ".local/share/agent-sandbox/micromamba/bin/micromamba"
    mm.parent.mkdir(parents=True, exist_ok=True)
    mm.write_text(stub.read_text())
    mm.chmod(0o755)
    env = {"CONDA_EXE": str(stub)}
    st, out = hs.init("roles implementer=2", env)  # the default environment: base = sandbox recorded
    assert st == 0, out
    st, out = hs.init("roles implementer=0", env)
    assert st == 0, out
    assert "removed from .agent-sandbox:" in out and "[conda:implementer-*]" in out
    assert "went the line" not in out


def test_a_base_line_in_a_section_of_the_users_without_the_prefix_is_named():
    # the base --init records stands beside the environment's prefix in the same section; a
    # section of the user's with the name and a base line but no prefix holds the user's line
    d, r = _drop("[conda:x-*]\nprefix = /env")
    r.env = type("E", (), {"prefix": "/env"})()
    doc, gone, yours = d.remove(Document.parse("[conda:x-*]\nprefix = /env\nbase = sandbox\n[conda:x-*]\nbase = host\n"))
    assert gone == ["[conda:x-*]", "[conda:x-*]"]
    assert yours == [("[conda:x-*]", ["base = host"])]
