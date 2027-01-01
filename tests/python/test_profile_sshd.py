"""What the sshd profile says as code (profiles/sshd/profile.py): of a line, and of a project's [sshd] section."""

import pytest

from conftest import ROOT

from agent_sandbox.core import Refused, module
from agent_sandbox.core.questions import Line

SSHD = module._loaded("sshd", ROOT + "/profiles/sshd")


def test_it_runs_its_server_alone_or_a_command_of_the_callers():
    for line in Line(), Line(True), Line(True, "", ("a",)):
        assert SSHD.runs(line) is None
    for line in Line(False, "sshd"), Line(False, "", ("-x",)):
        with pytest.raises(Refused) as e:
            SSHD.runs(line)
        assert (e.value.status, e.value.messages) == (1, ("profile sshd runs sshd itself, with no command and no arguments: asb --profile sshd --role NAME, in the project whose .agent-sandbox is its policy",))


HOME = ("info", "[sshd] home = project: the sessions' HOME is the project directory %s, and every session starts there; dot-files a session's tools write go into the project")
KEYS = "[sshd] authorized-keys = %s: whoever holds a key listed there logs in to this project's sshd roles, in their sandbox; the file is copied at each launch"
INSIDE = "[sshd] authorized-keys = %s is inside the project directory, which every session can write: a session could add a key that the next launch lets in. Keep it outside the project"


@pytest.fixture
def said(tmp_path):
    home, project = tmp_path / "home", tmp_path / "home/p"
    project.mkdir(parents=True)
    (home / "in").symlink_to(project)
    (project / "out").symlink_to(home)

    def one(*pairs):
        pairs = tuple((k, v.replace("%P", str(project)).replace("%H", str(home))) for k, v in pairs)
        return [(kind, text.replace(str(project), "%P").replace(str(home), "%H")) for kind, text in SSHD.reviewed(str(project), str(home), pairs)]
    return one


def test_each_line_of_the_section_has_its_note_in_their_order(said):
    assert said(("home", "project"), ("zz", "1"), ("home", "x"), ("authorized-keys", "/k")) == [(HOME[0], HOME[1] % "%P"), ("refused", "[sshd] home = x: not a value it takes (project); a launch refuses it"), ("info", KEYS % "/k")]
    assert said() == [] and said(("home", "")) == [("refused", "[sshd] home = : not a value it takes (project); a launch refuses it")]


@pytest.mark.parametrize("path, inside", [("/k", False), ("~/k", False), ("~", False), ("~/p/k", True), ("%P", True), ("%P/k", True), ("%P/../k", False), ("%P-2/k", False), ("~/in/k", True), ("%P/out/k", False), ("%P/no/k", True)])
def test_a_file_of_keys_that_a_session_can_write_has_a_warning_by_where_it_leads(said, path, inside):
    assert said(("authorized-keys", path)) == [("info", KEYS % path.replace("%H", "%H")), *([("warning", INSIDE % path)] if inside else [])]


@pytest.mark.parametrize("path", ["k", "", "project", "./k", "~x/k", "../k"])
def test_a_relative_file_of_keys_is_refused(said, path):
    assert said(("authorized-keys", path)) == [("refused", "[sshd] authorized-keys = %s: a relative path; a launch refuses it (an absolute path, or under ~)" % path)]
