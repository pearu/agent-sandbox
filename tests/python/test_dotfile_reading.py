"""What the engine gets of a .agent-sandbox, line by line (dotfile/bridge.py's answer over
core/policy.py): a section's directives (T69), CRLF line ends (#534), what is refused in a
file, and [agent] by its glob. In the bats suites until T95, by whole launches compared; the
answer is all the engine has of a file, so one answer is one launch and one review."""

import os
import re

import pytest

from agent_sandbox.core import ENC, ERRS, policy
from agent_sandbox.core.policy import SECTIONS, Suffix
from agent_sandbox.dotfile import bridge
from agent_sandbox.dotfile.asked import Asked
from conftest import ROOT

PROFILES = ["claude", "sshd"]


def steps(text):
    """TEXT's answer, as (WHEN, WHAT, VALUE) steps, asked as the engine asks."""
    asked = ("\0%s\0" % (text.replace("\0", ""),)).encode(ENC, ERRS)
    f = list(bridge.fields(bridge.ask(asked, PROFILES, "/home/u", {}), "/home/u", Asked()))
    out = list(zip(f[::3], f[1::3], f[2::3], strict=True))
    assert out.pop() == ("-", "end", "")
    return [x for x in out if x[0][:1] != "%"]  # what a role's agent is comes after: test_agent.py


# ---- a directive is no entry of its section (T69) ----------------------------------------

# a line that each section takes, a profile's among them; and the forms its header has
LINES = {n: "%s = 1\n" % next(iter(g.keys)) if g.split is policy._pair else {"env": "MY_TOOL\nA = 1\n-B\n", "connect": "/ro = read-only\n"}.get(n, "x.example\n")
         for n, g in SECTIONS.items()} | {"claude": "model = x\n"}
HEADERS = [h for n in LINES for h in (
    ["[%s:isolated]" % n] if n in SECTIONS and SECTIONS[n].suffix is Suffix.NAME
    else ["[%s]" % n] if n not in SECTIONS or SECTIONS[n].suffix is Suffix.NONE else ["[%s]" % n, "[%s:*]" % n, "[%s:default]" % n])]


@pytest.mark.parametrize("header", HEADERS)
def test_an_owner_line_changes_nothing_of_what_the_engine_gets(header):
    name = re.split("[:\\]]", header[1:])[0]
    body = LINES[name]
    plain = steps(header + "\n" + body)
    assert any(what != "!" for _, what, _ in plain) == (name not in ("channel", "preset"))  # the section is taken; of two, no bash reads it
    for d in ("@owner = some-model", "@owner", "  @ own er=m  # c"):
        assert steps("%s\n%s\n%s%s\n" % (header, d, body, d)) == plain
    # and the section with nothing else in it
    assert steps(header + "\n@owner = some-model\n") == steps(header + "\n")


def test_a_share_memory_with_an_owner_line_alone_still_shares_nothing():
    assert steps("[share-memory]\n@owner = some-model\n") == [("-", "=_df_share_set", "1")]


def test_a_line_whose_name_is_no_directives_is_an_entry_a_key_or_a_variable():
    assert steps("[allow]\n@bogus\n@disabled\nok.example\n@ownerx\n[net]\n@owners = x\n[env]\n@owner_ = 1\n[connect]\n@data/ = read-only\n") == [
        ("-", "+_df_allow", "@bogus"), ("-", "+_df_allow", "@disabled"), ("-", "+_df_allow", "ok.example"), ("-", "+_df_allow", "@ownerx"),
        ("-", "!", ".agent-sandbox: ignoring unknown [net] key '@owners'"),
        ("-", "!", ".agent-sandbox: [env] '@owner_' is not a variable name; ignoring: @owner_ = 1"),
        ("-", "+_df_connect", "*\t@data/ = read-only")]


def test_an_owner_line_above_the_first_header_is_said_and_in_a_section_skipped_nothing_is():
    assert steps("@owner = x\n[allow]\nok.example\n[seccomp:default]\n@owner = y\nmode = off\n") == [
        ("-", "!", ".agent-sandbox: ignoring '@owner = x' before any [section]"),
        ("-", "+_df_allow", "ok.example"),
        ("-", "!", ".agent-sandbox: [seccomp:default] -- [seccomp] does not take a role suffix (sandbox, connect, allow, deny, env, conda, net, gpu, "
                   "ssh, permissions, briefing, serve and agent do); ignoring the section")]


# ---- a CRLF file is its LF twin (#534) ---------------------------------------------------


def test_a_crlf_file_gives_the_engine_what_its_lf_twin_does(corpus):
    # the shipped example and what --init writes for every model, as they are and mutated
    with open(os.path.join(ROOT, "docs", "agent-sandbox.example"), encoding=ENC, errors=ERRS, newline="") as fh:
        files = {"example": fh.read(), **{n: b.decode(ENC, ERRS) for n, b in corpus.items() if b"\r" not in b}}
    assert len(files) > 300 and "roles.as-written" in files and "market+roles-env.as-written" in files
    for name, text in files.items():
        lf = steps(text)
        assert steps(text.replace("\n", "\r\n")) == lf, name
        assert steps(text.replace("\n", "\r\n", 3)) == lf, name  # its first lines alone
        assert not any("\r" in v for _, _, v in lf), name


# ---- what a file does not take, and [agent] by its glob ----------------------------------


def test_a_knob_of_the_command_line_is_refused_in_a_file():
    assert steps("[proxy-ca]\n/tmp/x.pem\n[profile-dir]\n/tmp\n[session-base]\n/tmp\n") == [
        ("-", "!", ".agent-sandbox: [%s] is not allowed here; it is a command-line/environment knob only" % n) for n in ("proxy-ca", "profile-dir", "session-base")]


def test_an_agents_command_is_kept_with_its_glob_in_file_order_an_empty_one_said_and_each_suffix_a_role():
    assert steps("[agent]\ncommand = claude\n[agent:r]\ncommand = claude --model x\n[agent:q*]\ncommand =\n") == [
        ("-", "+_df_agent", "*\tcommand\tclaude"),
        ("-", "+_df_role_globs", "r"), ("-", "+_df_agent", "r\tcommand\tclaude --model x"),
        ("-", "+_df_role_globs", "q*"), ("-", "!", ".agent-sandbox: [agent] command names no agent (command = AGENT [ARGS]); ignoring")]
