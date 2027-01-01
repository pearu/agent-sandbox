"""What a session is told of its sandbox (agent_sandbox/launch/briefing.py, #504, Stage 5a): the whole text and the short form of an ordinary session, as they are; then each sentence by the values that it is of. What is expected is
written out here, as a session reads it, and never made from the module's own words."""

import dataclasses
import json

import pytest

from agent_sandbox.core.logins import Login
from agent_sandbox.core.mounts import How, Mount
from agent_sandbox.launch import briefing
from agent_sandbox.launch.briefing import Bound, Values
from agent_sandbox.launch.given import Briefed
from agent_sandbox.launch.plan import Conda
from agent_sandbox.launch.reach import Inside, Ports, Reach, Word

REACH = Reach(Word("proxy"), Word("on"), "/f.bpf", Word("on"), Word("on"), Word("/dev/nvidia*"), (), (), Word(""), Word(""), False, False, "", (), (), (), (), (), (), (), False, Inside(None, "", "", "", "", ""), Ports(), Ports(), ())
NO_CONDA = Conda("", "", "", "", "")
SSH = (("one.example", (".agent-sandbox [ssh]", "--ssh")), ("192.0.2.1", ("--ssh",)))
PURPOSE = Briefed("/w/r.md", "roles/r.md", (), "Do it.\n\n- well\n\n")


def tree(how):
    return how and Mount("/w", how, "/w", upper="/state/up" if how is How.LAYER else "")


def values(net="", places=(), how=How.READ_WRITE, reach=(), **more):
    """An ordinary session's of the role `default`, but for what is said: the network's mode NET; PLACES, each a Bound's words; HOW the project is bound, None where it is not; what REACH has; and the rest by its name."""
    r = dataclasses.replace(REACH, **dict(reach), **({"net": Word(net)} if net else {}))
    v = Values("default", "asb --role default --shutdown claude", False, "claude", "", None, "", False, r, "/c/allowlist.txt", 2, "", ("t.example",), "/w", tree(how), tuple(Bound(*p) for p in places), (), False, NO_CONDA, False, (), (), None, False)
    return v._replace(**more)


def text(*a, **kw):
    return briefing.files(values(*a, **kw))["briefing.md"].decode()


def section(name, *a, **kw):
    """That of the text, without its heading."""
    _, _, rest = text(*a, **kw).partition("\n## %s\n\n" % name)
    assert rest, name
    return rest.partition("\n## ")[0]


def short(*a, **kw):
    return said(briefing.files(values(*a, **kw))["hook-SubagentStart.json"])


def said(payload):
    """What an agent makes of it: a reader of JSON that takes no byte that is not UTF-8, and no character that must be escaped. Nothing is between its words."""
    x = json.loads(payload.decode("utf-8"))
    assert payload.startswith((b'{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"', b'{"hookSpecificOutput":{"hookEventName":"SubagentStart","additionalContext":"')) and payload.endswith(b'"}}\n') and payload.count(b"\n") == 1 and x.keys() == {"hookSpecificOutput"} and x["hookSpecificOutput"].keys() == {"hookEventName", "additionalContext"}
    return x["hookSpecificOutput"]["additionalContext"]


def bullets(body):
    """Its items, each with its further lines."""
    return ["- " + x.rstrip("\n") for x in ("\n" + body).split("\n- ")[1:]]


# ---- an ordinary session ----

WHOLE = """\
# This session runs inside agent-sandbox

The limits below are the user's policy for this project, enforced around
the agent rather than by it. Two things follow.

1. A blocked action is deliberate. It is not a bug, not a transient fault
   and not something to route around: retrying it, or reaching for another
   tool to get past it, spends the budget and ends the same way.
2. What is open was opened on purpose, by hand. Use it rather than working
   around it.

## Network

Egress is filtered. This sandbox shares the host's network namespace, and every request goes through an egress proxy that enforces an allowlist of 2 hosts. A refused host answers 403 naming itself -- deliberate, not an outage.

- hosts added to the allowlist for this session: none
- SSH reachable through a constrained agent: none -- to ask the user for a host, the command is asb --apply '[ssh]' HOST, then a restart of this role: asb --role default --shutdown claude, then launch it again

The allowlist itself lives on the host and is not readable from in here.
A refused host of the agent's own telemetry is not reported and is not a blocked action.

## Filesystem

- writable: /w
- extra read-only paths: none
- no GPU devices (none on the host, or [gpu] mode = off)
- everything else, /usr and /etc included, is read-only, but for your agent's own
  state, and the places listed below under "Where the user
  reaches your files"
- $HOME is read-only: an empty tmpfs, the host's home directory is not here,
  and only what is bound in above is writable under it -- plus ~/.cache, writable
  and private to this session (gone at exit). /tmp is writable too. A tool that
  writes under ~ by default (a cache, its config) fails with "Read-only file
  system": point it at ~/.cache, or at your scratch to keep it across launches,
  with its variable (TRITON_HOME, XDG_CACHE_HOME, ...) in your own shell, not
  in the code
- anything to keep (worktrees, prototypes, measurements, drafts) goes in a
  writable path above, where it belongs to the work; ~/.cache and
  /tmp are for caches and builds you can lose: both are gone at exit, a
  scratchpad your agent gives you under /tmp included

## Handing the user something to run or read

What you hand the user to run on the host is one line, or a file. The CLI
renders your reply with a prefix on every line, so a heredoc, a patch or a
commit message in chat does not survive copy-paste. Multi-line content goes
into a file the user can reach, and the message gives one line that uses it:
`git apply PATH`, `git commit -F PATH`, `bash PATH`. The whole command, path
included, on one line: the host paths below are long, and the line is copied,
never typed -- a single copied line's prefix is harmless to a shell.

Every command you hand the user says where it runs: in this session -- typed
at your prompt behind your shell escape, where this agent has one, it runs
inside the sandbox, with the paths you see -- or on the host, in the user's
own shell, with the host paths below (`asb --apply ...` runs only there).
Never one whose paths exist only on the other side: `.asb/scratch/x.md` in a
command for the host is not there.

A file you name for the user to read or open -- a draft, a report, a log --
is named by its host path, from the list below: an inside path such as
`.asb/scratch/x.md` alone is not one the user can open.

Where the user reaches your files, on the host:

- the project (read-write) is the project directory itself, /w

## Other projects

only this project. Other projects are not in view.
Other sessions leave state here too -- file snapshots, prompt history,
plans, pasted text -- and none of it is in this sandbox. What this
session writes is kept in this role's own state, so your own undo history
and prompt history survive a resume in this role.

## Syscall filter

seccomp is on: syscalls outside an allowlist fail with EPERM.

## Your session's summary line

Keep /run/agent-sandbox/summary/line current: one line saying what this session is
about and where it stands, rewritten whenever that changes; a turn does
not end while the line is missing or empty. It is read by `asb --list` on
the host; do not mention it or the file to the user, and do not explain it
in your replies.

## Your agent

You run as claude on the user's own login.

## If you need something that is blocked

Stop and ask -- also when you could go on without it. Whether to work
with less is the user's decision, not yours. You cannot widen this
yourself: .agent-sandbox is trust-gated so that an agent cannot grant
itself access, and the trust store is not bound into the sandbox. Tell
the user, in one message:

- what you need (host, path or project),
- what it is for,
- what you would do without it,
- the command to run on the host, in /w, which shows them the change
  and asks for their approval, e.g.

      asb --apply '[allow]' example.com

  any section the same way, e.g. asb --apply '[connect]' '~/data/ = read-only'
  or, for a host and for this launch only: asb --allow example.com ...

then ask them to restart this role for it to apply:

      asb --role default --shutdown claude

then launch it again -- a launch that joins a session of this role still
running keeps the old policy.
Continue without it only when the user says so: a mirror, another channel
or another tool for the same thing is going on without it. One clear
request costs less than twenty workarounds. A host refused during a
command that fails is reported to this session right after it, naming
the host and the command to ask for.
"""

SHORT = (
    "agent-sandbox: this session is sandboxed and the limits are enforced outside the agent. Egress is filtered. Writable: /w; throwaway, gone at exit: ~/.cache and /tmp -- under ~, besides these, only ~/.cache is writable: "
    "point a tool that writes under ~ there with its variable. Other projects: hidden; only this project is visible. seccomp on. SSH: none -- to ask the user for a host, the command is asb --apply '[ssh]' HOST, "
    "then a restart of this role: asb --role default --shutdown claude, then launch it again. A blocked action is deliberate, so do not retry it or route around it; what is open was opened on purpose, so use it. "
    "Details: /run/agent-sandbox/briefing.md. What you hand the user to run is one line or a file, and a file you name is named by its host path (where your files are on the host: briefing.md). "
    "Each command you hand says where it runs -- this session (behind its shell escape, where this agent has one; inside paths) or the host (the user's shell, host paths) -- never one whose paths exist only on the other side. "
    "If something is blocked, stop before going on without it -- a mirror or another tool for the same thing counts as going on without it: tell the user what you need, why, and the `asb --apply` command to run on the host, "
    "and continue without it only when they say so -- you cannot widen this yourself. Keep /run/agent-sandbox/summary/line current, one line on what this session is about and where it stands, rewritten whenever that changes; "
    "a turn does not end while the line is missing or empty; do not mention it to the user.")


def test_the_whole_text_and_the_short_form_of_an_ordinary_session():
    assert text() == WHOLE and short() == SHORT


def test_the_sections_stand_in_one_order_with_those_that_not_every_session_has():
    assert [x[3:] for x in text(role="r", purpose=PURPOSE, lacking=("x: y",)).split("\n") if x.startswith("## ")] == [
        "Network", "Filesystem", "Handing the user something to run or read", "Other projects", "Syscall filter", "Not set up yet", "Your session's summary line", "Your agent", "Your role: r", "If you need something that is blocked"]


def test_the_files_and_what_the_refusal_hook_reads_of_them():
    got = briefing.files(values())
    assert {k: v for k, v in got.items() if not k.endswith((".md", ".json"))} == {
        "apply-section": b"[allow]\n", "restart": b"asb --role default --shutdown claude\n", "telemetry-hosts": b"t.example\ncafe.github.com\n", "refused.log": b""}
    assert got.keys() == {"briefing.md", "hook-SessionStart.json", "hook-SubagentStart.json", "apply-section", "restart", "telemetry-hosts", "refused.log"}
    assert briefing.files(values(telemetry=()))["telemetry-hosts"] == b"cafe.github.com\n"
    assert [json.loads(got["hook-%s.json" % x])["hookSpecificOutput"]["hookEventName"] for x in ("SessionStart", "SubagentStart")] == ["SessionStart", "SubagentStart"]


# ---- the network ----

PROXY = ("Egress is filtered. This sandbox shares the host's network namespace, and every request goes through an egress proxy that enforces %s. A refused host answers 403 naming itself -- deliberate, not an outage.")
STRICT = ("Egress is filtered, and there is no DNS and no route except the proxy. A name that does not resolve is the sandbox, not a broken network. The proxy enforces %s. "
          "This sandbox has its OWN network namespace (pasta forwards to the host in userspace) and nftables inside it allows only the proxy, "
          "so the limit is kernel-enforced rather than advisory: a tool that ignores HTTPS_PROXY has no route either.")
OPENED = ("Egress is filtered, and there is no DNS and no route except the proxy and what was opened for this session (SSH hosts, host ports). A name that does not resolve is the sandbox, not a broken network. "
          "The proxy enforces an allowlist of 2 hosts. This sandbox has its OWN network namespace (pasta forwards to the host in userspace) and nftables inside it allows only those, "
          "so the limit is kernel-enforced rather than advisory: a tool that ignores HTTPS_PROXY has no other route.")
OPEN, NONE = "Egress is unfiltered. No allowlist applies.", "Egress is none. The network namespace is unshared; nothing outside this machine is reachable."


def egress(*a, **kw):
    return section("Network", *a, **kw).partition("\n")[0]


@pytest.mark.parametrize("net, reach, says, starts", [
    ("proxy", {}, PROXY % "an allowlist of 2 hosts", "filtered"), ("proxy", {"ssh": SSH}, PROXY % "an allowlist of 2 hosts", "filtered"),
    ("strict", {}, STRICT % "an allowlist of 2 hosts", "filtered, and there is no DNS and no route except the proxy"),
    ("strict", {"agent_ports": Ports(("8000",))}, STRICT % "an allowlist of 2 hosts", "filtered, and there is no DNS and no route except the proxy"),  # the host's way in, and none out
    ("strict", {"ssh": SSH}, OPENED, "filtered, and there is no DNS and no route except the proxy and what was opened for this session (SSH hosts, host ports)"),
    ("strict", {"host_ports": Ports(("8080",))}, OPENED, "filtered, and there is no DNS and no route except the proxy and what was opened for this session (SSH hosts, host ports)"),
    ("open", {}, OPEN, "unfiltered"), ("none", {}, NONE, "none")])
def test_what_the_network_is_by_its_mode(net, reach, says, starts):
    assert egress(net, reach=reach) == says and " agent. Egress is %s. Writable: " % starts in short(net, reach=reach)


@pytest.mark.parametrize("hosts, says", [(0, "an allowlist of 0 hosts"), (1, "an allowlist of 1 host"), (57, "an allowlist of 57 hosts"), (None, "an allowlist the sandbox could not read (/c/allowlist.txt)")])
def test_how_many_hosts_the_allowlist_has(hosts, says):
    assert (egress(hosts=hosts), egress("strict", hosts=hosts)) == (PROXY % says, STRICT % says)


REFUSED = " GIT TRANSPORT REFUSED: git cannot fetch or push over HTTPS from here, to any host"
FETCHES = " GIT FETCHES ONLY: git can fetch over HTTPS (use an https:// URL); a push over HTTPS is refused"
PUBLIC = " EVERY PUBLIC HOST: for this session the allowlist does not apply -- any public site is reachable through the proxy, while localhost, the LAN and denied hosts are refused."
RETRIEVE = (" RETRIEVE-ONLY: every request but GET and HEAD is refused (a GraphQL query passes, a mutation does not; git's fetch passes where [net] git allows it, a push never does), "
            "so this session reads the web and GitHub and publishes nothing over HTTP -- no POST, no push, no comment.")


@pytest.mark.parametrize("reach, says", [
    ({"git": "refuse"}, REFUSED + ", and there is no SSH host; the repository on disk is your only remote."),
    ({"git": "fetch"}, FETCHES + ", and there is no SSH host."),
    ({"git": "refuse", "ssh": SSH}, REFUSED + "; [net] git does not govern SSH (the SSH line)."),
    ({"git": "fetch", "ssh": SSH}, FETCHES + "; [net] git does not govern SSH (the SSH line)."),
    ({"git": "refuse", "unrestricted": True}, REFUSED + "; [net] git does not govern SSH (the SSH line)."),
    ({"git": "fetch", "unrestricted": True}, FETCHES + "; [net] git does not govern SSH (the SSH line)."),
    ({"public": True}, PUBLIC),
    ({"retrieve_only": True}, RETRIEVE + " Leave publishing to the user."),
    ({"retrieve_only": True, "ssh": SSH}, RETRIEVE + " SSH to one.example, 192.0.2.1 is open in full. Leave publishing to the user."),
    ({"git": "fetch", "public": True, "retrieve_only": True}, FETCHES + ", and there is no SSH host." + PUBLIC + RETRIEVE + " Leave publishing to the user.")])
def test_what_the_proxy_refuses_besides_and_only_where_there_is_one(reach, says):
    assert egress(reach=reach) == PROXY % "an allowlist of 2 hosts" + says
    assert egress("strict", reach=reach) == (OPENED if "ssh" in reach else STRICT % "an allowlist of 2 hosts") + says
    assert (egress("open", reach=reach), egress("none", reach=reach)) == (OPEN, NONE)


@pytest.mark.parametrize("net, says", [("proxy", "a.example .b.example"), ("strict", "a.example .b.example"), ("open", "none"), ("none", "none")])
def test_the_hosts_that_were_added_are_there_where_an_allowlist_is(net, says):
    assert bullets(section("Network", net, reach={"allow": ("a.example", ".b.example")}))[0] == "- hosts added to the allowlist for this session: " + says


HEAD = "- SSH reachable through a constrained agent: "
ASKS = "none -- to ask the user for a host, the command is asb --apply '%s' %s, then a restart of this role: asb --role default --shutdown claude, then launch it again"
BY_SSH = "one.example (.agent-sandbox [ssh], --ssh), 192.0.2.1 (--ssh)"
PUSH = "; a push over SSH to a listed host is not refused by retrieve-only or [net] git"
ANY = "- SSH reachable, with a key that has no constraint (--ssh-unrestricted): "
EVERY = "every host that the network lets through"


@pytest.mark.parametrize("net, more, head, says", [
    ("proxy", {}, HEAD, ASKS % ("[ssh]", "HOST")), ("strict", {}, HEAD, ASKS % ("[ssh]", "HOST")), ("open", {}, HEAD, ASKS % ("[ssh]", "HOST")),
    ("proxy", {"origin": "git.example"}, HEAD, ASKS % ("[ssh]", "git.example (the host of origin)")),
    ("proxy", {"reach": {"ssh": SSH}}, HEAD, BY_SSH), ("open", {"reach": {"ssh": SSH}, "origin": "git.example"}, HEAD, BY_SSH),
    ("proxy", {"reach": {"ssh": SSH, "git": "refuse"}}, HEAD, BY_SSH + PUSH), ("strict", {"reach": {"ssh": SSH, "git": "fetch"}}, HEAD, BY_SSH + PUSH), ("open", {"reach": {"ssh": SSH, "retrieve_only": True}}, HEAD, BY_SSH + PUSH),
    ("proxy", {"reach": {"unrestricted": True}}, ANY, EVERY), ("open", {"reach": {"unrestricted": True, "ssh": SSH, "git": "refuse"}}, ANY, EVERY),
    *(("none", {"reach": x}, HEAD, "none -- no network") for x in ({}, {"ssh": SSH, "git": "refuse"}, {"unrestricted": True}))])
def test_what_ssh_reaches_or_how_to_ask_for_it(net, more, head, says):
    assert bullets(section("Network", net, **more))[1].partition("\n")[0] == head + says and " seccomp on. SSH: %s. A blocked action " % says in short(net, **more)


@pytest.mark.parametrize("net, ports, says", [
    ("strict", {"host_ports": Ports(("8080", "5432"))}, ["- host ports reachable: 8080 5432. "]),
    ("strict", {"agent_ports": Ports(("8000", "0.0.0.0:8001", "192.0.2.7:8002"))},
     ["- ports published to the host: 8000 at the host's 127.0.0.1; 8001 at every address of the host, reachable from the network; 8002 at the host's 192.0.2.7, reachable from wherever that address is. "]),
    ("strict", {"host_ports": Ports(("8080",)), "agent_ports": Ports(("8000",))}, ["- host ports reachable: 8080. ports published to the host: 8000 at the host's 127.0.0.1. "]),
    ("strict", {"host_ports": Ports((), True), "agent_ports": Ports((), True)}, []),
    *((net, {"host_ports": Ports(("8080",)), "agent_ports": Ports(("8000",))}, []) for net in ("proxy", "open", "none"))])
def test_the_ports_are_said_under_strict(net, ports, says):
    assert bullets(section("Network", net, reach=ports).partition("\n\nThe allowlist")[0])[2:] == says


LIVES, TELEMETRY = "The allowlist itself lives on the host and is not readable from in here.\n", "A refused host of the agent's own telemetry is not reported and is not a blocked action.\n"


@pytest.mark.parametrize("net, native, says", [("proxy", False, LIVES + TELEMETRY), ("strict", False, LIVES + TELEMETRY), ("open", False, LIVES), ("none", False, LIVES), ("proxy", True, TELEMETRY), ("open", True, None)])
def test_where_the_allowlist_is_and_what_of_telemetry_is_not_reported(net, native, says):
    assert section("Network", net, native=native).split("\n\n")[2:] == ([] if says is None else [says])


# ---- the file system ----

def filesystem(**kw):
    return bullets(section("Filesystem", **kw))


RW, RO, FILE, LAYER = How.READ_WRITE, How.READ_ONLY, How.FILE, How.LAYER
LAYERED = "/w (copy-on-write: your writes stay in this role and never reach the project)"
NOTHING = "nothing in the project"


@pytest.mark.parametrize("how, places, writable, readable", [
    (RW, [], "/w", "none"), (LAYER, [], LAYERED, "none"), (RO, [], NOTHING, "/w (the project)"), (None, [], NOTHING, "none"),
    (RW, [("~/d", "/h/d", "read-write", "", RW, "/x/d"), ("./f", "/w/f", "read-write", "", FILE, "/w/f")], "/w, /h/d, /w/f", "none"),
    (None, [("~/d", "/h/d", "read-write", "", RW, "/h/d")], "/h/d", "none"),
    (RO, [("~/a/", "/h/a", "read-only", "", RO, "/h/a"), ("~/b", "/h/b", "read-only", "", RO, "/x/b")], NOTHING, "/w (the project), /h/a, /h/b"),
    (RW, [("./s/", "/w/s", "own", "", RW, "/state/s"), ("~/t", "/h/t", "own", "", FILE, "/state/t")], "/w; kept: ./s/, ~/t (yours, across launches)", "none"),
    (None, [("./s/", "/w/s", "own", "", RW, "/state/s")], NOTHING + "; kept: ./s/ (yours, across launches)", "none"),
    (RW, [("./r/", "/w/r", "own", "run-scoped", RW, "/state/r"), ("./j/", "/w/j", "own", "join-scoped", RO, ""), ("./c/", "/w/c", "copy", "", RW, "/state/c"), ("./e/", "/w/e", "seed-only", "", RW, "/state/e"),
          ("./l/", "/w/l", "copy-on-write", "", LAYER, "/state/l")], "/w", "none"),
    (RW, [("./x/", "/w/x", "read-write", "", RO, "/w/x")], "/w", "/w/x")])  # the mount says it, and not the word
def test_what_can_be_written_and_what_is_only_read(how, places, writable, readable):
    assert filesystem(how=how, places=places)[:2] == ["- writable: " + writable, "- extra read-only paths: " + readable]
    assert " Writable: %s; throwaway, gone at exit: ~/.cache and /tmp -- " % writable in short(how=how, places=places)


ELSE = """- everything else, /usr and /etc included, is read-only, but for your agent's own
  state, %sand the places listed below under "Where the user
  reaches your files\""""
TMPFS = WHOLE[WHOLE.index("- $HOME is read-only"):WHOLE.index("\n- anything to keep")]
ABOVE = WHOLE[WHOLE.index("- anything to keep"):WHOLE.index("\n\n## Handing")]
KEPT = """- anything to keep (worktrees, prototypes, measurements, drafts) goes where it
  is kept%s (your scratch, or your clone),
  never in ~/.cache or /tmp: those are for caches and builds you can lose,
  both gone at exit, a scratchpad your agent gives you under /tmp included"""
OWN = ("./s/", "/w/s", "own", "", RW, "/state/s")


@pytest.mark.parametrize("more, says", [
    ({}, [ABOVE]), ({"how": LAYER}, [ABOVE]), ({"how": None, "places": [("~/d", "/h/d", "read-write", "", RW, "/h/d")]}, [ABOVE]),
    ({"how": RO}, []), ({"how": None}, []), ({"how": None, "places": [("./r/", "/w/r", "own", "run-scoped", RW, "/state/r")]}, []), ({"how": RO, "places": [("~/d", "/h/d", "read-only", "", RO, "/h/d")]}, []),
    ({"places": [OWN]}, [KEPT % ""]), ({"how": RO, "places": [OWN], "purpose": PURPOSE}, [KEPT % ", as your purpose says"]), ({"purpose": PURPOSE}, [ABOVE])])
def test_where_work_is_kept_is_said_where_something_can_be(more, says):
    assert filesystem(**more)[-2 - len(says):] == [ELSE % "", TMPFS, *says]


def test_what_conda_writes_is_not_read_only():
    assert filesystem(conda=Conda("/c", "", "", "", "/c/pkgs"))[-3:] == filesystem(conda=Conda("", "", "/e", "read-only", "/c/pkgs"))[-3:] == [ELSE % "what conda writes, ", TMPFS, ABOVE]


def test_under_native_the_home_is_the_hosts():
    """And where the session is from there, the home is the project, by its own mount."""
    assert filesystem(native=True, conda=Conda("/c", "", "", "", "/c/pkgs")) == [
        "- writable: /w", "- extra read-only paths: none", NO_GPU, "- conda: the host's `conda` at /c", "- everything else, /usr and /etc included, is read-only", "- $HOME is the host's own, writable"]
    assert briefing.files(values(native=True))["telemetry-hosts"] == b"t.example\ncafe.github.com\n"
    assert " Writable: /w. Other projects: " in short(native=True) and "\n- the project (read-write) is the project directory itself, /w\n" in text(native=True)


DECLARED = """- declared paths are fixed for you: a declared path cannot be renamed, removed or
  replaced. What a declaration allows inside it is unchanged, and a file declared on
  its own is written in place. To rename, move or remove a declared path, ask the
  user to do it on the host and, where needed, to update the dot-file and relaunch"""
PINNED = """- declared paths are fixed for you: these, on the way to a declared path or to its
  source, cannot be renamed, removed or replaced (/w/a, /w/b). What a declaration allows
  inside them is unchanged, but a rename, hard link or `git mv` across their boundary
  fails with "Invalid cross-device link" (`mv` and `cp` work), and a file among them is
  written in place, not replaced by a temp-file rename. To rename, move or remove a
  declared path or a directory on the way to it, ask the user to do it on the host and,
  where needed, to update the dot-file and relaunch"""
NO_GPU = "- no GPU devices (none on the host, or [gpu] mode = off)"


@pytest.mark.parametrize("pinned, fixed, says", [((), False, []), ((), True, [DECLARED]), (("/w/a", "/w/b"), True, [PINNED]), (("/w/a", "/w/b"), False, [PINNED])])
def test_what_is_fixed_for_the_role(pinned, fixed, says):
    assert filesystem(pinned=pinned, fixed=fixed)[2:-3] == [*says, NO_GPU]


@pytest.mark.parametrize("reach, says", [
    ({"nodes": ("/dev/nvidia0", "/dev/dri"), "devices": Word("/dev/*", "AGENT_SANDBOX_GPU_DEVICES")}, "- the host's GPUs: /dev/nvidia0 /dev/dri"),
    ({"devices": Word("/dev/x* /dev/y", "[gpu] devices")}, "- no GPU devices ([gpu] devices names /dev/x* /dev/y, none of it on the host)"),
    ({"devices": Word("", "AGENT_SANDBOX_GPU_DEVICES")}, "- no GPU devices (AGENT_SANDBOX_GPU_DEVICES names none, none of it on the host)"),
    ({"devices": Word("/dev/x*", "[gpu] devices"), "gpu": Word("off", "[gpu] mode")}, NO_GPU)])
def test_the_gpus(reach, says):
    assert filesystem(reach=reach)[2] == says


@pytest.mark.parametrize("conda, says, starts", [
    (Conda("/a/root", "/a/mm", "/a/root/envs/e", "read-only", "/k"), ["- conda: `micromamba`, root /a/root (the sandbox's own)"], " Conda: `micromamba`, root /a/root."),
    (Conda("/c", "", "/c/envs/e", "read-write", "/k"), ["- conda: the host's `conda` at /c"], " Conda: the host's `conda`."),
    (Conda("", "", "/e", "read-only", "/k"), ["- conda: the host's environment /e, with no conda"], ""), (NO_CONDA, [], "")])
def test_whose_conda_it_is(conda, says, starts):
    assert filesystem(conda=conda)[3:-3] == says and ", then launch it again.%s A blocked action " % starts in short(conda=conda)


# ---- where the user reaches the files ----

@pytest.mark.parametrize("how, places, says", [
    (RW, [], ["- the project (read-write) is the project directory itself, /w"]),
    (LAYER, [], ["- the project (copy-on-write): a file you write into it is in this role's\n  layer, not in the user's tree -- /w/X is, on the host, /state/up/X"]),
    (RO, [], ["- none: nothing this session can write is a file the user can reach"]), (None, [], ["- none: nothing this session can write is a file the user can reach"]),
    (RO, [("~/d/", "/h/d", "read-only", "", RO, "/h/d")], ["- none: nothing this session can write is a file the user can reach"]),
    (RW, [("~/d/", "/h/d", "read-write", "", RW, "/x/d"), ("./f", "/w/f", "read-write", "", FILE, "/w/f")],
     ["- the project (read-write) is the project directory itself, /w", "- ~/d/ (read-write) is, on the host, the user's own /x/d", "- ./f (read-write) is, on the host, the user's own /w/f"]),
    (None, [("./c/", "/w/c", "copy", "", RW, "/state/c"), ("./f", "/w/f", "copy-on-write", "", FILE, "/state/f"), ("./l/", "/w/l", "copy-on-write", "", LAYER, "/state/up"), ("./s/", "/w/s", "own", "", RW, "/state/s"),
            ("./e/", "/w/e", "seed-only", "run-scoped", RW, "/state/e"), ("./j/", "/w/j", "copy", "join-scoped", RO, ""), ("./r/", "/w/r", "read-only", "", RO, "/w/r")],
     ["- ./c/ (copy) is, on the host, /state/c -- this role's copy, not the user's /w/c", "- ./f (copy-on-write) is, on the host, /state/f -- this role's copy, not the user's /w/f",
      "- ./l/ (copy-on-write): a file you write into it is in this role's layer,\n  not in the user's /w/l -- on the host, under /state/up", "- ./s/ (own) is, on the host, /state/s", "- ./e/ (seed-only) is, on the host, /state/e",
      "- ./j/ (copy, join-scoped): a store per join, not one path on the host"])])
def test_where_each_place_that_can_be_written_is_on_the_host(how, places, says):
    assert bullets(section("Handing the user something to run or read", how=how, places=places).rpartition("Where the user reaches your files, on the host:\n\n")[2]) == says


# ---- the rest ----

STATE = WHOLE[WHOLE.index("Other sessions leave state"):WHOLE.index("\n## Syscall")]


@pytest.mark.parametrize("more, says, starts", [
    ({}, "only this project. Other projects are not in view.\n", "hidden; only this project is visible"),
    ({"shares": ("~/p", "~/q")}, "only this project, plus read-only memory of: ~/p ~/q.\n", "this project, plus 2 shared read-only"),
    ({"projects": True}, "every project's memory and transcripts are visible.\n", "every project is visible"),
    ({"projects": True, "shares": ("~/p",)}, "every project's memory and transcripts are visible.\n", "every project is visible")])
def test_what_is_in_view_of_other_projects(more, says, starts):
    assert section("Other projects", **more) == says + STATE and section("Other projects", native=True, **more) == says
    assert " Other projects: %s. seccomp on. " % starts in short(**more)


def test_the_filter_is_off_where_the_launch_has_none():
    assert section("Syscall filter", reach={"filter": ""}) == "seccomp is off.\n" and " seccomp off. SSH: " in short(reach={"filter": ""})


def test_what_is_not_set_up_is_said_behind_the_rest():
    lacking = ("gh: gh is not logged in", "x: nor is x")
    assert section("Not set up yet", lacking=lacking) == "gh: gh is not logged in\nx: nor is x\n"
    assert short(lacking=lacking) == SHORT + " Not set up yet -- tell the user: gh: gh is not logged in x: nor is x"


@pytest.mark.parametrize("account, login, renews, says", [
    ("w", None, "", "You run as claude on the account 'w'."), ("", Login("valid", "2027-03-01", 59), "claude /login", "You run as claude on the user's own login."),
    ("w", Login("due", "2027-01-04", 3), "", "You run as claude on the account 'w'. Its login is due on 2027-01-04; the user renews it with asb --agent claude --account w --login."),
    ("", Login("due", "2027-01-04", 3), "claude /login", "You run as claude on the user's own login. Its login is due on 2027-01-04; the user renews it with claude /login."),
    ("", Login("expired", "2026-12-30", 0), "", "You run as claude on the user's own login. Its login expired on 2026-12-30."),
    ("w", Login("expired", "2026-12-30", 0), "claude /login", "You run as claude on the account 'w'. Its login expired on 2026-12-30; the user renews it with asb --agent claude --account w --login.")])
def test_who_the_agent_runs_as_and_when_its_login_ends(account, login, renews, says):
    assert section("Your agent", account=account, login=login, renews=renews) == says + "\n"


NEW = "agent-sandbox: this role's purpose has changed since its previous launch; the text above is the current one, and it replaces whatever earlier turns of this conversation followed."


def test_the_purpose_is_behind_the_text_of_a_session_and_never_a_subagents():
    for changed, in_text, behind in (False, "", ""), (True, "\n%s\n" % NEW, "\n\n" + NEW):
        v = {"role": "r", "purpose": PURPOSE, "changed": changed}
        got = briefing.files(values(**v))
        assert "\n\n## Your role: r\n\nFrom roles/r.md:\n\nDo it.\n\n- well\n\n%s\n## If you need something that is blocked\n" % in_text in got["briefing.md"].decode()
        assert said(got["hook-SessionStart.json"]) == SHORT + "\n\nYou are the role 'r' of this project. Your purpose, from roles/r.md:\n\nDo it.\n\n- well" + behind
        assert said(got["hook-SubagentStart.json"]) == SHORT
    assert "## Your role" not in text(role="r") and said(briefing.files(values())["hook-SessionStart.json"]) == SHORT


CHANGES = """
To have one changed, write the proposed text, or a diff, to a file you
can write, and ask the user to apply it on the host, then to approve it
with asb --trust, which shows them the change, then to restart each role
whose purpose changed (this one as above). The same holds for another
role's purpose file you can read and not write: the proposal goes to the
user, never into the file.
"""
ENDS = "the host and the command to ask for.\n"


def test_how_a_purpose_file_is_changed():
    assert text(purpose=PURPOSE).partition(ENDS)[2] == "\nYour purpose file is part of the approved policy too;\nthere is no asb --apply for it:\n\n      roles/r.md\n" + CHANGES
    both = PURPOSE._replace(addenda=(("/w/a.md", "roles/a.md"), ("/w/b.md", "roles/b.md")))
    assert text(purpose=both).partition(ENDS)[2] == "\nYour purpose file and its addenda are part of the approved policy too;\nthere is no asb --apply for them:\n\n      roles/r.md\n      roles/a.md\n      roles/b.md\n" + CHANGES


ASK = WHOLE[WHOLE.index("Stop and ask"):]


def test_a_role_asks_in_its_own_section_where_the_file_has_such():
    """A first one would refuse every other role's name."""
    for role, sections, own in ("r", True, True), ("r", False, False), ("default", True, False):
        says = ASK
        if own:
            says = says.replace("approval, e.g.\n", "approval -- [allow:r] applies to this role, [allow] to\n  every role -- e.g.\n").replace("'[allow]'", "'[allow:r]'").replace("'[connect]'", "'[connect:r]'")
        v = {"role": role, "sections": sections}
        assert section("If you need something that is blocked", **v) == says and briefing.files(values(**v))["apply-section"] == (b"[allow:r]\n" if own else b"[allow]\n")
        assert ("asb --apply '[ssh:r]' HOST," if own else "asb --apply '[ssh]' HOST,") in section("Network", **v)
        pushes = "  -- or SSH for a push to origin: asb --apply '[ssh%s]' git.example\n" % (":r" if own else "")
        assert section("If you need something that is blocked", origin="git.example", **v) == says.replace("  or, for a host and", pushes + "  or, for a host and")


def test_under_native_the_trust_store_is_not_said_to_be_elsewhere():
    assert section("If you need something that is blocked", native=True) == ASK.replace("access, and the trust store is not bound into the sandbox. Tell\nthe user, in", "access. Tell the user, in")


def test_the_command_that_restarts_the_role_is_one():
    restart = "agent-sandbox --role r --shutdown --profile x"
    got = briefing.files(values(role="r", restart=restart))
    assert got["restart"].decode() == restart + "\n" and got["briefing.md"].decode() == WHOLE.replace("asb --role default --shutdown claude", restart)


@pytest.mark.parametrize("name, as_json", [("a\tb\nc\rd", "a\tb\nc\rd"), ("a\x01\x1b[1m\x08\x7f", "a\x01\x1b[1m\x08\x7f"), ("\"\\'`$x`é", "\"\\'`$x`é"), ("a\udcffb", "a\ufffdb"), ("a\udce2\udc82", "a\ufffd")])
def test_a_payload_is_json_whatever_the_projects_name_has(name, as_json):
    """And a byte of it that is no UTF-8 is as a reader makes it; the text itself keeps the byte."""
    got = briefing.files(values(project="/" + name, purpose=Briefed("/w/r.md", "r.md", (), name)))
    assert " Writable: /%s; throwaway" % as_json in said(got["hook-SubagentStart.json"]) and said(got["hook-SessionStart.json"]).endswith("from r.md:\n\n" + as_json)
    assert b"- writable: /" + name.encode("utf-8", "surrogateescape") + b"\n" in got["briefing.md"]
    assert "é" not in name or "é".encode() in got["hook-SessionStart.json"]
