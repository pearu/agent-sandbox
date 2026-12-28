"""What a .agent-sandbox says, line by line (core/policy.py), and what the review says of it: a section's directives (T69),
CRLF line ends (#534), what is refused in a file, and [agent] by its glob. In the bats suites until T95, by whole launches
compared; a launch and a review go by the policy alone."""

import os
import re

import pytest

from agent_sandbox.core import ENC, ERRS, policy
from agent_sandbox.core.policy import LIST, SECTIONS, Entry, Header, Suffix
from conftest import ROOT

PROFILES = ["claude", "sshd"]


def said_by(text):
    """TEXT's, line by line: an entry's section, glob, key and value; a header's name and glob, where the header alone says something; and each notice of the line, `!`, behind it."""
    out = []
    for x in policy.read(text, PROFILES).lines:
        if isinstance(x, Entry):
            out.append((x.section, x.glob, x.key, x.value))
        elif isinstance(x, Header) and (x.says or x.names_roles):
            out.append((x.name, x.glob))
        out += [("!", ".agent-sandbox: " + why) for why in x.said]
    return out


# ---- a directive is no entry of its section (T69) ----------------------------------------

# a line that each section takes, a profile's among them; and the forms its header has
LINES = {n: "%s = 1\n" % next(iter(g.keys)) if g.split is policy._pair else {"env": "MY_TOOL\nA = 1\n-B\n", "connect": "/ro = read-only\n", "permissions": "Read\n"}.get(n, "x.example\n")
         for n, g in SECTIONS.items()} | {"claude": "model = x\n", "net": "mode = none\n", "overlay": "mode = off\n", "briefing": "file = x\n"}
HEADERS = [h for n in LINES for h in (
    ["[%s:isolated]" % n] if n in SECTIONS and SECTIONS[n].suffix is Suffix.NAME
    else ["[%s]" % n] if n not in SECTIONS or SECTIONS[n].suffix is Suffix.NONE else ["[%s]" % n, "[%s:*]" % n, "[%s:default]" % n])]


@pytest.mark.parametrize("header", HEADERS)
def test_an_owner_line_changes_nothing_of_what_a_section_says(header):
    name = re.split("[:\\]]", header[1:])[0]
    body = LINES[name]
    plain = said_by(header + "\n" + body)
    assert any(len(x) == 4 and x[0] == name for x in plain)  # the section is taken
    for d in ("@owner = some-model", "@owner", "  @ own er=m  # c"):
        assert said_by("%s\n%s\n%s%s\n" % (header, d, body, d)) == plain
    # and the section with nothing else in it
    assert said_by(header + "\n@owner = some-model\n") == said_by(header + "\n")


def test_a_share_memory_with_an_owner_line_alone_still_shares_nothing():
    assert said_by("[share-memory]\n@owner = some-model\n") == [("share-memory", "*")]


def test_a_line_whose_name_is_no_directives_is_an_entry_a_key_or_a_variable():
    assert said_by("[share-memory]\n@bogus\n@disabled\nok.example\n@ownerx\n[net]\n@owners = x\n[env]\n@owner_ = 1\n[connect]\n@data/ = read-only\n") == [
        ("share-memory", "*"), *(("share-memory", "*", LIST, v) for v in ("@bogus", "@disabled", "ok.example", "@ownerx")),
        ("!", ".agent-sandbox: ignoring unknown [net] key '@owners'"),
        ("!", ".agent-sandbox: [env] '@owner_' is not a variable name; ignoring: @owner_ = 1"),
        ("connect", "*", LIST, "@data/ = read-only")]


def test_an_owner_line_above_the_first_header_is_said_and_in_a_section_skipped_nothing_is():
    assert said_by("@owner = x\n[allow]\nok.example\n[seccomp:default]\n@owner = y\nmode = off\n") == [
        ("!", ".agent-sandbox: ignoring '@owner = x' before any [section]"),
        ("allow", "*", LIST, "ok.example"),
        ("!", ".agent-sandbox: [seccomp:default] -- [seccomp] does not take a role suffix (sandbox, connect, allow, deny, env, conda, net, gpu, "
              "ssh, permissions, briefing, serve and agent do); ignoring the section")]


# ---- a CRLF file is its LF twin (#534) ---------------------------------------------------


def test_a_crlf_file_says_what_its_lf_twin_does(corpus):
    # the shipped example and what --init writes for every model, as they are and mutated
    with open(os.path.join(ROOT, "docs", "agent-sandbox.example"), encoding=ENC, errors=ERRS, newline="") as fh:
        files = {"example": fh.read(), **{n: b.decode(ENC, ERRS) for n, b in corpus.items() if b"\r" not in b}}
    assert len(files) > 300 and "roles.as-written" in files and "market+roles-env.as-written" in files
    for name, text in files.items():
        lf = said_by(text)
        assert said_by(text.replace("\n", "\r\n")) == lf, name
        assert said_by(text.replace("\n", "\r\n", 3)) == lf, name  # its first lines alone
        assert not any("\r" in v for x in lf for v in x), name


# ---- what a file does not take, and [agent] by its glob ----------------------------------


def test_a_knob_of_the_command_line_is_refused_in_a_file():
    assert said_by("[proxy-ca]\n/tmp/x.pem\n[profile-dir]\n/tmp\n[session-base]\n/tmp\n") == [
        ("!", ".agent-sandbox: [%s] is not allowed here; it is a command-line/environment knob only" % n) for n in ("proxy-ca", "profile-dir", "session-base")]


def test_an_agents_command_is_kept_with_its_glob_in_file_order_an_empty_one_said_and_each_suffix_a_role():
    assert said_by("[agent]\ncommand = claude\n[agent:r]\ncommand = claude --model x\n[agent:q*]\ncommand =\n") == [
        ("agent", "*", "command", "claude"),
        ("agent", "r"), ("agent", "r", "command", "claude --model x"),
        ("agent", "q*"), ("!", ".agent-sandbox: [agent] command names no agent (command = AGENT [ARGS]); ignoring")]
