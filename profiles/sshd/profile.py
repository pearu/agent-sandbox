"""What the sshd profile says as code (#335): of a line, of a project's [sshd] section, and what a launch has for its server. The functions are docs/profiles.md's.

NOTHING NAMES AN ACCOUNT, A HOME OR A PORT: the account is whoever launches, the role is --role, the port is the launch's one agent port, and the file of keys is the policy's."""

from __future__ import annotations

import os
from collections.abc import Iterator

from agent_sandbox.core.questions import INFO, REFUSED, WARNING, Asked, Launch, Line, Linked, Refused, Runs


def runs(line: Line) -> None:
    """The profile runs sshd itself. --exec runs a command in the role's sandbox, as under any profile. A launch of a role that runs joins it, and a second sshd could not listen on its port."""
    if line.joins:
        raise Refused(1, "role '%s' is running already, and profile sshd starts sshd only when it starts the role. End it first: asb --profile sshd --role %s --shutdown" % (line.joins, line.joins))
    if not line.exec and (line.command or line.arguments):
        raise Refused(1, "profile sshd runs sshd itself, with no command and no arguments: asb --profile sshd --role NAME, in the project whose .agent-sandbox is its policy")


def reviewed(project: str, home: str, pairs: tuple[tuple[str, str], ...]) -> Iterator[tuple[str, str]]:
    """Who may log in, a file of keys that the sessions could write, and the sessions' home (#344)."""
    for key, value in pairs:
        if key == "home" and value == "project":
            yield INFO, "[sshd] home = project: the sessions' HOME is the project directory %s, and every session starts there; dot-files a session's tools write go into the project" % project
        elif key == "home":
            yield REFUSED, "[sshd] home = %s: not a value it takes (project); a launch refuses it" % value
        elif key == "authorized-keys":
            path = home + value[1:] if value == "~" or value.startswith("~/") else value
            if not path.startswith("/"):
                yield REFUSED, "[sshd] authorized-keys = %s: a relative path; a launch refuses it (an absolute path, or under ~)" % value
                continue
            yield INFO, "[sshd] authorized-keys = %s: whoever holds a key listed there logs in to this project's sshd roles, in their sandbox; the file is copied at each launch" % value
            if (os.path.realpath(path) + "/").startswith(project + "/"):
                yield WARNING, ("[sshd] authorized-keys = %s is inside the project directory, which every session can write: a session could add a key that the next launch lets in. "
                                "Keep it outside the project" % value)


SYSTEM = ("/usr/", "/bin/", "/sbin/", "/lib/", "/lib64/", "/opt/")  # which every sandbox has read-only
SFTP = ("/usr/lib/openssh", "/usr/libexec/openssh", "/usr/lib/ssh", "/usr/libexec/ssh", "/usr/libexec", "/usr/lib")  # Debian and Ubuntu, Fedora and RHEL, Arch, SUSE


def launch(asked: Asked) -> Launch:
    """The role's own directory for its server, shown to it read-only: the host key, made once, the keys as they are now, and sshd's configuration. And over the system's, its groups with no `tty`, and, for `home = project`, its accounts with the project
    for the home of the one that launches."""
    section, at = dict(asked.section), asked.directory + "/sshd"
    if asked.network != "strict":
        raise _no(" needs the strict network mode ([net] mode = strict, or AGENT_SANDBOX_NET=strict): its sessions reach nothing but the proxy only there")
    if len(asked.ports) != 1:
        raise _no(" needs exactly one agent port, the one sshd listens on (--agent-port [ADDR:]PORT, AGENT_SANDBOX_AGENT_PORTS or [net] agent-port); this launch has %d%s" % (len(asked.ports), ": " + " ".join(asked.ports) if asked.ports else ""))
    keys = _keys(section.get("authorized-keys", ""), asked)
    home = section.get("home", "")
    if home not in ("", "project"):
        raise _no(": [sshd] home = %s is not a value it takes (project: the sessions' HOME is the project directory)" % home)
    sshd = asked.program("sshd", ("/usr/sbin", "/sbin", "/usr/local/sbin"), True)
    if not sshd:
        raise _no(": no sshd on PATH or in /usr/sbin, /sbin (Debian/Ubuntu: sudo apt install openssh-server)")
    keygen = asked.program("ssh-keygen", ("/usr/bin", "/bin", "/usr/local/bin"), True)
    if not keygen:
        raise _no(": no ssh-keygen on PATH or in /usr/bin (Debian/Ubuntu: sudo apt install openssh-client)")
    sftp = asked.program("sftp-server", SFTP, False)
    key, config = at + "/ssh_host_ed25519_key", at + "/sshd_config"
    files = {at + "/authorized_keys": keys, at + "/group": _groups(asked), config: _config(asked.role, asked.ports[0].rpartition(":")[2], key, at + "/authorized_keys", sftp or "internal-sftp").encode("utf-8", "surrogateescape")}
    shown = {at: at, at + "/group": "/etc/group"}
    if home:
        files[at + "/passwd"], shown[at + "/passwd"] = _accounts(asked), "/etc/passwd"
    return Launch(files, (Runs((keygen, "-q", "-t", "ed25519", "-N", "", "-C", "agent-sandbox sshd, role " + asked.role, "-f", key), lambda said: _no(": ssh-keygen could not make the host key in %s: %s" % (at, said)).messages[0], key),
                          Runs((sshd, "-t", "-f", config), lambda said: _no(": sshd refuses its configuration %s: %s" % (config, said)).messages[0])),
                  {**shown, **{x: x for x in (sshd, sftp) if x and not x.startswith(SYSTEM)}}, {"AGENT_SANDBOX_SSHD": sshd, "AGENT_SANDBOX_SSHD_CONFIG": config},
                  () if sftp else ("profile sshd: no sftp-server on this host; sftp is sshd's own (internal-sftp)",))


def _no(why: str) -> Refused:
    return Refused(1, "profile sshd%s. Refusing to launch" % why)


def _keys(value: str, asked: Asked) -> bytes:
    """Who may log in: what is in the file that the section's VALUE names. Refused: none is named, or it is not one to go by."""
    if not value:
        raise _no(" needs [sshd] authorized-keys = PATH in this project's .agent-sandbox: the file of public keys that may log in")
    path = asked.home + value[1:] if value == "~" or value.startswith("~/") else value
    says = ": [sshd] authorized-keys = %s is " % path
    if not path.startswith("/"):
        raise _no(says + "a relative path; it is an absolute path (or under ~), outside the project")
    try:
        return asked.content(path)
    except Linked as e:
        raise _no(says + "reached through a symbolic link (%s -> %s) that stands where a sandbox can be given to write, or in the sandbox's own control plane, so asb does not take it for yours. Remove the link, or name where it leads" % (e.link, e.to)) from None
    except OSError:
        raise _no(says + "not a readable file") from None


def _groups(asked: Asked) -> bytes:
    """The system's, but `tty`: a session with a terminal gives it to that group, gid 5, which the sandbox has not (EINVAL); with no such group sshd takes the user's own (measured)."""
    try:
        return b"".join(x for x in asked.content("/etc/group").splitlines(True) if not x.startswith(b"tty:"))
    except (Linked, OSError):
        return b""


def _accounts(asked: Asked) -> bytes:
    """The system's, with the PROJECT for the home of the one that launches (#344): sshd takes a session's HOME from there, and goes there before it runs anything. One that the system's file lacks, as a directory service has it, is its last."""
    if not asked.account:
        raise _no(": [sshd] home = project, and there is no passwd entry for this account")
    if ":" in asked.project or "\n" in asked.project:
        raise _no(": [sshd] home = project, and the project directory %s has a ':' or a line break, which a passwd entry cannot hold" % asked.project)
    name, project = (x.encode("utf-8", "surrogateescape") for x in (asked.account[0], asked.project))
    own = ":".join((*asked.account[:5], asked.project, *asked.account[6:])).encode("utf-8", "surrogateescape")
    try:
        lines = asked.content("/etc/passwd").removesuffix(b"\n").split(b"\n")
    except (Linked, OSError) as e:
        raise _no(": [sshd] home = project, and /etc/passwd cannot be read: %s" % e) from None
    its = [x.split(b":") for x in lines]
    return b"".join(b":".join([*x[:5], project, *x[6:]] if x[0] == name else x) + b"\n" for x in its) + (b"" if any(x[0] == name for x in its) else own + b"\n")


def _config(role: str, port: str, key: str, keys: str, sftp: str) -> str:
    """sshd's configuration. EVERY ADDRESS OF THE NAMESPACE, whatever the port's was: a passt of 2026 (20260120, Ubuntu 26.04) delivers a connection from the host's loopback to the namespace's own address, where one of 2024 (24.04) delivered it to its
    127.0.0.1 (measured on both). The namespace is private: only the published port is reachable from outside."""
    return """# The sshd profile's configuration for role %s, written at every launch (#335).
# Inside the sandbox its agent (sshd-agent.sh) puts the SetEnv line before it.
Port %s
ListenAddress 0.0.0.0
HostKey %s
AuthorizedKeysFile %s
PidFile none
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitUserEnvironment no
PermitUserRC no
DisableForwarding yes
PermitTunnel no
StrictModes no
Subsystem sftp %s
LogLevel VERBOSE
""" % (role, port, _quoted(key), _quoted(keys), sftp)


def _quoted(x: str) -> str:
    """X as one argument of sshd_config's: a backslash and a double quote are escaped, and all else comes through as it is (measured with `sshd -T`, OpenSSH 9.6)."""
    return '"%s"' % x.replace("\\", "\\\\").replace('"', '\\"')
