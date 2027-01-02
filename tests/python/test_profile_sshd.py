"""What the sshd profile says as code (profiles/sshd/profile.py): of a line, and of a project's [sshd] section."""

import pytest

from conftest import ROOT

from agent_sandbox.core import Refused, module
from agent_sandbox.core.questions import Asked, Line, Linked

SSHD = module._loaded("sshd", ROOT + "/profiles/sshd")


def test_it_runs_its_server_alone_or_a_command_of_the_callers():
    for line in Line(), Line(True), Line(True, "", ("a",)):
        assert SSHD.runs(line) is None
    for line in Line(False, "sshd"), Line(False, "", ("-x",)):
        with pytest.raises(Refused) as e:
            SSHD.runs(line)
        assert (e.value.status, e.value.messages) == (1, ("profile sshd runs sshd itself, with no command and no arguments: asb --profile sshd --role NAME, in the project whose .agent-sandbox is its policy",))


def test_no_second_server_joins_a_role_that_runs():
    """However it was started: an --exec starts a role with no server in it."""
    with pytest.raises(Refused) as e:
        SSHD.runs(Line(joins="r"))
    assert (e.value.status, e.value.messages) == (1, ("role 'r' is running already, and profile sshd starts sshd only when it starts the role. End it first: asb --profile sshd --role r --shutdown",))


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


# ---- what a launch has for its server ----

ME = ("me", "x", "1000", "1000", "Me,,,", "/home/me", "/bin/bash")
HOST = {"/keys": b"ssh-ed25519 AAAA someone\n", "/h/k": b"of the home\n", "/etc/group": b"root:x:0:\ntty:x:5:\nttys:x:6:\n tty:\nlast:x:7:", "/etc/passwd": b"root:x:0:0:root:/root:/bin/bash\nme:x:1000:1000:Me,,,:/home/me:/bin/bash\nmee:x:1:1::/m:/s\n"}
PROGRAMS = {"sshd": "/usr/sbin/sshd", "ssh-keygen": "/usr/bin/ssh-keygen", "sftp-server": "/usr/lib/openssh/sftp-server"}


def launch(section=(("authorized-keys", "/keys"),), host=HOST, programs=PROGRAMS, asked_for=None, **more):
    def content(path):
        has = host.get(path, FileNotFoundError(2, "No such file"))
        if isinstance(has, Exception):
            raise has
        return has

    def program(*words):
        if asked_for is not None:
            asked_for.append(words)
        return programs.get(words[0], "")
    return SSHD.launch(Asked(**{"role": "r", "project": "/p", "home": "/h", "directory": "/s", "network": "strict", "ports": ("40123",), "section": tuple(section), "account": ME, "program": program, "content": content, **more}))


def refused(*args, **more):
    with pytest.raises(Refused) as e:
        launch(*args, **more)
    (text,) = e.value.messages
    assert e.value.status == 1 and text.startswith("profile sshd") and text.endswith(". Refusing to launch")
    return text.removeprefix("profile sshd").removesuffix(". Refusing to launch")


CONFIG = """# The sshd profile's configuration for role r, written at every launch (#335).
# Inside the sandbox its agent (sshd-agent.sh) puts the SetEnv line before it.
Port 40123
ListenAddress 0.0.0.0
HostKey "/s/sshd/ssh_host_ed25519_key"
AuthorizedKeysFile "/s/sshd/authorized_keys"
PidFile none
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitUserEnvironment no
PermitUserRC no
DisableForwarding yes
PermitTunnel no
StrictModes no
Subsystem sftp /usr/lib/openssh/sftp-server
LogLevel VERBOSE
"""


def test_its_files_what_runs_what_is_shown_and_its_variables():
    asked_for = []
    x = launch(asked_for=asked_for)
    assert x.files == {"/s/sshd/authorized_keys": HOST["/keys"], "/s/sshd/group": b"root:x:0:\nttys:x:6:\n tty:\nlast:x:7:", "/s/sshd/sshd_config": CONFIG.encode()}
    assert x.shown == {"/s/sshd": "/s/sshd", "/s/sshd/group": "/etc/group"} and x.variables == {"AGENT_SANDBOX_SSHD": "/usr/sbin/sshd", "AGENT_SANDBOX_SSHD_CONFIG": "/s/sshd/sshd_config"} and x.said == ()
    assert [(r.argv, r.makes, r.refuses("WHY")) for r in x.runs] == [
        (("/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "agent-sandbox sshd, role r", "-f", "/s/sshd/ssh_host_ed25519_key"), "/s/sshd/ssh_host_ed25519_key", "profile sshd: ssh-keygen could not make the host key in /s/sshd: WHY. Refusing to launch"),
        (("/usr/sbin/sshd", "-t", "-f", "/s/sshd/sshd_config"), "", "profile sshd: sshd refuses its configuration /s/sshd/sshd_config: WHY. Refusing to launch")]
    assert asked_for == [("sshd", ("/usr/sbin", "/sbin", "/usr/local/sbin"), True), ("ssh-keygen", ("/usr/bin", "/bin", "/usr/local/bin"), True),
                         ("sftp-server", ("/usr/lib/openssh", "/usr/libexec/openssh", "/usr/lib/ssh", "/usr/libexec/ssh", "/usr/libexec", "/usr/lib"), False)]


@pytest.mark.parametrize("token, port", [("40124", "40124"), ("0.0.0.0:40124", "40124"), ("192.0.2.7:40125", "40125"), ("[::1]:22", "22")])
def test_it_listens_on_the_ports_number_at_every_address_of_its_namespace(token, port):
    lines = launch(ports=(token,)).files["/s/sshd/sshd_config"].decode().split("\n")
    assert "Port " + port in lines and "ListenAddress 0.0.0.0" in lines and sum(x.startswith(("Port", "ListenAddress")) for x in lines) == 2


def test_a_path_is_one_argument_of_the_configuration():
    config = launch(directory='/a "b" \\ # $c').files['/a "b" \\ # $c/sshd/sshd_config'].decode()
    assert 'HostKey "/a \\"b\\" \\\\ # $c/sshd/ssh_host_ed25519_key"\n' in config


def test_with_no_sftp_server_it_is_sshds_own_and_said():
    x = launch(programs={**PROGRAMS, "sftp-server": ""})
    assert b"\nSubsystem sftp internal-sftp\n" in x.files["/s/sshd/sshd_config"] and x.said == ("profile sshd: no sftp-server on this host; sftp is sshd's own (internal-sftp)",) and set(x.shown) == {"/s/sshd", "/s/sshd/group"}


def test_a_program_that_no_sandbox_has_is_shown():
    x = launch(programs={**PROGRAMS, "sshd": "/nix/sshd", "sftp-server": "/libx/sftp-server"})
    assert x.shown == {"/s/sshd": "/s/sshd", "/s/sshd/group": "/etc/group", "/nix/sshd": "/nix/sshd", "/libx/sftp-server": "/libx/sftp-server"}
    for system in "/usr", "/bin", "/sbin", "/lib", "/lib64", "/opt":
        assert len(launch(programs={**PROGRAMS, "sshd": system + "/sshd"}).shown) == 2


def test_the_keys_are_those_of_the_last_line_and_a_tilde_is_the_home():
    keys = "/s/sshd/authorized_keys"
    assert launch([("authorized-keys", "/none"), ("authorized-keys", "~/k")]).files[keys] == b"of the home\n" and launch([("authorized-keys", "~")], host={**HOST, "/h": b"x"}).files[keys] == b"x"


NEEDS = " needs [sshd] authorized-keys = PATH in this project's .agent-sandbox: the file of public keys that may log in"


def test_what_it_refuses_the_first_first():
    none = {"network": "proxy", "ports": (), "programs": {}, "section": [("home", "x")]}
    assert refused(**none) == " needs the strict network mode ([net] mode = strict, or AGENT_SANDBOX_NET=strict): its sessions reach nothing but the proxy only there"
    ports = " needs exactly one agent port, the one sshd listens on (--agent-port [ADDR:]PORT, AGENT_SANDBOX_AGENT_PORTS or [net] agent-port); this launch has "
    assert refused(**{**none, "network": "strict"}) == ports + "0" and refused(ports=("1", "a:2")) == ports + "2: 1 a:2"
    assert refused(section=[("home", "x")], programs={}) == NEEDS == refused([("authorized-keys", "/keys"), ("authorized-keys", "")])
    for path in "keys", "./k", "~me/k":
        assert refused([("authorized-keys", path)]) == ": [sshd] authorized-keys = %s is a relative path; it is an absolute path (or under ~), outside the project" % path
    assert refused([("authorized-keys", "~/none"), ("home", "x")], programs={}) == ": [sshd] authorized-keys = /h/none is not a readable file"
    assert refused([("authorized-keys", "/keys"), ("home", "~/x")], programs={}) == ": [sshd] home = ~/x is not a value it takes (project: the sessions' HOME is the project directory)"
    assert refused(programs={}) == ": no sshd on PATH or in /usr/sbin, /sbin (Debian/Ubuntu: sudo apt install openssh-server)"
    assert refused(programs={"sshd": "/x"}) == ": no ssh-keygen on PATH or in /usr/bin (Debian/Ubuntu: sudo apt install openssh-client)"


def test_a_file_of_keys_through_a_link_that_is_not_the_users_is_refused_by_the_link():
    assert refused(host={"/keys": Linked("/w/l", "../other")}) == (": [sshd] authorized-keys = /keys is reached through a symbolic link (/w/l -> ../other) that stands where a sandbox can be given to write, or in the sandbox's own control plane, "
                                                                   "so asb does not take it for yours. Remove the link, or name where it leads")


PROJECT = [("authorized-keys", "/keys"), ("home", "project")]


def test_home_is_the_project_by_the_accounts_own_entry():
    x = launch(PROJECT)
    assert x.files["/s/sshd/passwd"] == HOST["/etc/passwd"].replace(b"/home/me", b"/p") and x.shown["/s/sshd/passwd"] == "/etc/passwd"
    for section in PROJECT[:1], [*PROJECT, ("home", "")]:  # the last line decides
        x = launch(section)
        assert "/s/sshd/passwd" not in x.files and "/s/sshd/passwd" not in x.shown
    there = b"root:x:0:0:root:/root:/bin/bash"
    for text in there, there + b"\n":  # a directory service's is put last
        assert launch(PROJECT, host={**HOST, "/etc/passwd": text}).files["/s/sshd/passwd"] == there + b"\nme:x:1000:1000:Me,,,:/p:/bin/bash\n"


def test_home_is_the_project_or_it_is_refused():
    assert refused(PROJECT, account=()) == ": [sshd] home = project, and there is no passwd entry for this account"
    for path in "/a:b", "/a\nb":
        assert refused(PROJECT, project=path) == ": [sshd] home = project, and the project directory %s has a ':' or a line break, which a passwd entry cannot hold" % path
        assert launch(project=path)
    assert refused(PROJECT, host={k: v for k, v in HOST.items() if k != "/etc/passwd"}) == ": [sshd] home = project, and /etc/passwd cannot be read: [Errno 2] No such file"


def test_with_no_groups_of_the_systems_it_has_none():
    assert launch(host={"/keys": b"k"}).files["/s/sshd/group"] == b""
