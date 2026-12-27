"""The one question that the engine asks of every line (agent_sandbox/entry.py, #504, Stage 5a): which lines are done where they are read, and with what words; what the answer
has for the others, and of which role it is; and what the engine takes for no answer. What a line says: test_line.py, whose lines are used here. The engine's side of it, by the real asb:
tests/unit/line.bats."""

import os
import re
import signal
import subprocess
import sys
import time

import pytest
from test_line import LINES, READS, SPELT, VALUES, VERBS_OF_A_ROLE

from agent_sandbox import cli, entry
from agent_sandbox.core import line
from conftest import ROOT

OURS = 3417  # a status that is a verb's


@pytest.fixture
def asb(tmp_path, monkeypatch):
    """asb in a project, with the shipped profiles: a call with a line's words gives (status, the answer's fields, the words that a verb was run with)."""
    project, home = tmp_path / "proj", tmp_path / "home"
    project.mkdir()
    home.mkdir()
    monkeypatch.chdir(project)
    (tmp_path / "models/roles").mkdir(parents=True)
    (tmp_path / "models/roles/agent-sandbox").touch()

    class Run:
        dotfile = project / ".agent-sandbox"

        def __call__(self, words, marked="", **environ):
            ran = []
            with open(tmp_path / "answer", "wb") as fh:
                monkeypatch.setattr(entry, "ANSWER", os.dup(fh.fileno()))
            facts = entry.Asb("/app/agent-sandbox", "/bin/asb", "asb", os.path.join(ROOT, "profiles"), "/tools", "-proj", "/scratch", "-scratch", "C.UTF-8", str(tmp_path / "models"), marked)
            status = entry.main([*facts, "--", *(words.split() if isinstance(words, str) else words)], {"HOME": str(home), "PATH": "/usr/bin:/bin", **environ}, lambda argv: ran.append(argv) or OURS)
            fields = [re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], f[1:]) for f in (tmp_path / "answer").read_text(encoding="utf-8", errors="surrogateescape").split("\n")[:-1]]
            return status, fields, ran[0] if ran else None
    return Run()


def told(fields):
    """What the engine is told of the line and of the project's file: name -> value, or values."""
    triples = list(zip(fields[::3], fields[1::3], fields[2::3], strict=True))
    out = {}
    for how, name, value in triples[triples.index(("line", "", "")) + 1:]:
        if how == "add":
            out.setdefault(name, []).append(value)
        elif how in ("set", "file"):
            out[name if how == "set" else "file " + name] = value
    return out


# ---- done where it is read ----

HERE = {
    "--install claude@2.1.3": ["install", "PROFILES", "asb", "/tools", "claude@2.1.3"],
    "--install claude --from f": ["install", "PROFILES", "asb", "/tools", "claude", "f"],
    "--install claude --from f --sha256 0a": ["install", "PROFILES", "asb", "/tools", "claude", "f", "0a"],
    "--set-default-agent": ["set-default-agent", "PROFILES", "asb", "/app/agent-sandbox"],
    "--set-default-agent claude": ["set-default-agent", "PROFILES", "asb", "/app/agent-sandbox", "claude"],
    "--list": ["list", "PROFILES", "asb", "-scratch", "-proj", ""],
    "--list word": ["list", "PROFILES", "asb", "-scratch", "-proj", "word"],
    "--list-all word": ["list", "PROFILES", "asb", "-scratch", "", "word"],
    "--account=x --agent claude --login": ["login", "/app/agent-sandbox", "asb", "PROFILES", "/tools", "/bin/asb", "/scratch", "-scratch", "C.UTF-8", "--agent=claude", "--account=x"],
    "--apply [allow] a.example -x": ["apply", "/app/agent-sandbox", "asb", "", "", "PROFILES", "-proj", "PROJECT", "[allow]", "a.example", "-x"],
    "--all --profile claude --apply [allow] a": ["apply", "/app/agent-sandbox", "asb", "claude", "all", "PROFILES", "-proj", "PROJECT", "[allow]", "a"],
}


@pytest.mark.parametrize("words", HERE)
def test_a_verb_that_needs_nothing_of_the_engines_is_done_with_its_words_and_its_status_after_the_answer_says_so(asb, words):
    assert asb(words) == (OURS, ["ended"], [w.replace("PROFILES", os.path.join(ROOT, "profiles")).replace("PROJECT", os.getcwd()) for w in HERE[words]])


@pytest.mark.parametrize("words, said, counts", [
    ("--init roles", {}, []), ("--init roles a=2 b=0", {}, ["a=2", "b=0"]), ("--init roles --env e", {"env": "e"}, []), ("--init roles --shared-env=/p/q=r a=1", {"env": "/p/q=r", "shared": "1"}, ["a=1"]),
    ("--init roles --env-dir d --env-dir e", {"env-dir": "e", "env-dir-set": "1"}, []), ("--init roles --conda-base host", {"conda-base": "host", "conda-base-set": "1"}, []), ("--init roles --no-env", {"no-env": "1"}, []),
    ("--init roles --enable-gpu", {"gpu": "enable"}, []), ("--init roles --enable-gpu --disable-gpu", {"gpu": "disable"}, []),
])
def test_the_words_of_init(asb, tmp_path, words, said, counts):
    want = {"engine": "/app/agent-sandbox", "invoked": "asb", "slug": "-proj", "models-dir": str(tmp_path / "models"), "model": "roles", "env": "", "shared": "0", "gpu": "", "env-dir": "", "env-dir-set": "0", "conda-base": "", "conda-base-set": "0", "no-env": "0", **said}
    status, fields, ran = asb(words)
    cut = ran.index("--")
    assert (status, fields, ran[0], ran[cut + 1:]) == (OURS, ["ended"], "init", counts) and dict(zip(ran[1:cut:2], ran[2:cut:2], strict=True)) == {"--" + k: v for k, v in want.items()}


def test_a_refusal_is_said_after_the_answer_says_that_the_line_ended_and_nothing_is_done(asb, capfd):
    asb.dotfile.write_text("[allow:+(a)]\nx\n")  # which gives no policy, and is not read for a line that is refused
    for words in ("--nosuch", "--delete --status", "--trust x", "--init"):
        assert asb(words) == (2, ["ended"], None)
        out, err = capfd.readouterr()
        assert not out and err.startswith("agent-sandbox: ") and err.count("\n") == 1 and "allow" not in err
    asb("--init")
    assert "(shipped: roles)" in capfd.readouterr().err


def test_the_usage_and_the_version(asb, capfd):
    with open(os.path.join(ROOT, "agent_sandbox/cli/usage.txt"), encoding="utf-8") as fh:
        text = fh.read()
    for words in ("--help", "-h", "--engine-help claude", "--delete --help", "--role a --delete -h --role=c"):
        assert asb(words) == (0, ["ended"], None) and capfd.readouterr() == (text, "")
    assert asb("--version") == (0, ["ended"], None) and capfd.readouterr() == ("agent-sandbox unknown\n", "")


def test_the_usage_has_each_flag_and_each_verb_and_no_other():
    words = set(re.findall(r"(?m)^  (?:\[--agent AGENT\] --account NAME )?(--?[a-z-]+)", cli.usage()))
    assert words == ({*line.FLAGS, *line.VERBS, *line.HELP} - {"", "--help"}) and "-h, --help" in cli.usage()


def test_the_version_of_an_install_and_of_a_checkout(tmp_path):
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    assert cli.version(str(tmp_path), env) == "agent-sandbox unknown"
    (tmp_path / "VERSION").write_text("1.2\n")
    assert cli.version(str(tmp_path), env) == "agent-sandbox 1.2"
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.org"]
    (tmp_path / ".gitattributes").write_text("VERSION filter=f\n")
    for words in (["init", "-q"], ["add", "VERSION", ".gitattributes"], ["commit", "-qm", "x"], ["tag", "v9"]):
        subprocess.run([*git, *words], env=env, check=True)
    program = tmp_path / "program"
    program.write_text('#!/bin/sh\ntouch "%s/ran"\ncat 2>/dev/null\n' % tmp_path)
    program.chmod(0o755)
    for key in ("core.fsmonitor", "filter.f.clean", "filter.f.process", "core.pager", "alias.describe", "core.sshCommand"):
        subprocess.run([*git, "config", key, str(program)], env=env, check=True)
    (tmp_path / "VERSION").write_text("1.3\n")  # a change in the tree
    assert cli.version(str(tmp_path), env) == "agent-sandbox 1.3 (v9)"
    assert not (tmp_path / "ran").exists()  # the commit alone was asked for
    subprocess.run([*git, "tag", "-a", "-m", "m", "v10"], env=env, check=True)
    tag = subprocess.run([*git, "rev-parse", "v10"], env=env, check=True, capture_output=True, text=True).stdout.strip()
    (tmp_path / ".git/objects" / tag[:2] / tag[2:]).unlink()  # a tag whose object is gone
    for key, value in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "o"), ("remote.o.promisor", "true"), ("remote.o.url", "ssh://h.example/x"), ("protocol.ext.allow", "always")):
        subprocess.run([*git, "config", key, value], env=env, check=True)
    program.write_text('#!/bin/sh\ntouch "%s/ran"\nexit 1\n' % tmp_path)
    for url in ("ssh://h.example/x", "ext::" + str(program)):
        subprocess.run([*git, "config", "remote.o.url", url], env=env, check=True)
        assert cli.version(str(tmp_path), env) == "agent-sandbox 1.3 (v9)"
        assert not (tmp_path / "ran").exists(), url
    (tmp_path / ".build").write_text("v9-4-gabc\n")
    assert cli.version(str(tmp_path), env) == "agent-sandbox 1.3 (v9-4-gabc)"


def test_what_runs_on_the_host_only_is_refused_where_one_sign_says_that_this_is_a_sandbox(asb, capfd):
    for words in ("--login", "--install claude", "--set-default-agent"):
        assert asb(words, marked="1") == (2, ["ended"], None)
        assert words.split()[0] + " runs on the host: " in capfd.readouterr().err


# ---- the project's file ----

def test_a_file_that_gives_no_policy_stops_every_line_that_reads_it_but_one_that_stops_or_looks_at_what_runs(asb, capfd):
    asb.dotfile.write_text("[allow:+(a)]\nx\n")
    for words in ("claude", "--profile claude --exec true", "--trust", "--check", "--delete", "--reset skills", "--roles a", "--summarize", "--role a --serve", "--apply [allow] y", "--setup-remote hosta"):
        assert asb(words) == (1, ["ended"], None)
        assert "extended pattern" in capfd.readouterr().err
    for words in ("--status", "--shutdown"):
        status, fields, _ = asb(words)
        assert status == 0 and fields[-3:] == ["closed", "", ""] and "extended pattern" in capfd.readouterr().err
    for words in ("--list", "--install claude", "--init roles", "--login"):
        assert asb(words)[0] == OURS and not capfd.readouterr().err


# ---- the answer ----

def test_what_the_engine_is_told_of_a_line(asb):
    x = told(asb("--profile claude --role a --ssh hosta --ssh=hostb --allow a.example --host-port 5432 --agent-port 8000 --connect skills=own --overlay off --preset isolated --ssh-timeout 30m --resume --verbose --profile sshd claude -p")[1])
    assert {k: v for k, v in x.items() if not k.startswith("file")} == {
        "profile": "sshd", "_profile_given": "1", "_role_flag_set": "1", "_ssh_hosts": ["hosta", "hostb"], "_ssh_want": "1", "_allow_hosts": ["a.example"], "_host_ports": ["5432"], "_agent_ports": ["8000"], "_connect_flag": ["skills=own"],
        "_overlay_flag": "off", "_preset_flag": "isolated", "_ssh_timeout": "30m", "_do_resume": "1", "_do_verbose": "1", "_as_quiet": "0", "_line_own": "25"}
    assert told(asb("claude --role b")[1])["_line_own"] == "0" and all(told(asb("claude", AGENT_SANDBOX_VERBOSE=v)[1])["_as_quiet"] == "0" for v in ("on", "1"))
    assert "_as_quiet" not in told(asb("claude", AGENT_SANDBOX_VERBOSE="off")[1])
    verbs = {v: "_do_" + v[2:] for v in ("--exec", "--trust", "--check", "--status", "--shutdown", "--delete", "--serve", "--summarize")} | {"--reset": "_reset_connection", "--roles": "_roles_set", "--setup-remote": "_setup_remote"}
    for verb, name in verbs.items():
        x = told(asb(READS[verb][0])[1])
        assert name in x and not (set(verbs.values()) - {name}) & x.keys(), verb


@pytest.mark.parametrize("verb", ["", "--exec", "--serve", "--status", "--shutdown", "--delete", "--reset", "--summarize", "--check", "--trust", "--roles", "--setup-remote"])
def test_every_flag_of_a_line_is_in_what_the_engine_is_told(asb, verb):
    """None is lost between the line and the engine: with it the answer is another than without. A flag added later is under this from its first day."""
    n = 0
    bare = {"": "", "--exec": "--exec true", "--serve": "--role a --serve", "--reset": "--reset skills", "--roles": "--roles a", "--setup-remote": "--setup-remote hosta"}.get(verb, verb)
    without = asb(bare)[1]
    for flag in line.FLAGS:
        words = [flag, *([VALUES.get(flag, "x")] if line.FLAGS[flag].value else [])]
        status, fields, _ = asb([*words, *bare.split()])
        if fields == ["ended"]:
            continue  # it does not go with the verb
        a, b = ({k: v for k, v in told(f).items() if k != "_line_own"} for f in (fields, without))
        assert a != b, flag
        n += 1
    assert n >= (3 if verb in ("--setup-remote", "--roles") else 12)


def test_the_words_that_asb_starts_itself_with(asb):
    x = told(asb("--role a --agent claude --account=w --ssh hosta --summarize")[1])
    assert x["_summ_flags"] == ["--role", "a", "--account=w", "--ssh", "hosta"]
    x = told(asb("--role=--serve --serve --agent=claude --allow a.example")[1])  # a value is no flag
    assert x["_serve_given"] == ["--role=--serve", "--agent=claude", "--allow", "a.example"] and x["_serve_flags"] == ["--role=--serve", "--allow", "a.example"]
    x = told(asb("--verbose --roles a b --agent claude --serve --account w --preset isolated")[1])
    assert (x["_roles"], x["_roles_flags"], x["_do_serve"]) == (["a", "b"], ["--verbose", "--serve", "--preset", "isolated"], "1")
    for words, want in (("hosta", {}), ("hosta --port 0.0.0.0:22", {"_setup_remote_port": "0.0.0.0:22"}), ("hosta --status", {"_setup_remote_verb": "status"})):
        x = told(asb("--setup-remote " + words)[1])
        assert {k: v for k, v in x.items() if k.startswith("_setup")} == {"_setup_remote": "hosta", **want}


def test_every_name_of_an_answer_is_in_the_engines_table_and_each_of_the_table_is_said(asb):
    with open(os.path.join(ROOT, "agent-sandbox"), encoding="utf-8") as fh:
        text = fh.read()
    table = set(re.search(r'(?s)\n_as_line_names="(.*?)"', text)[1].split())
    lines = ["--profile claude --role a --agent claude --account - --ssh h --ssh-key /dev/null --ssh-timeout 1 --allow a --host-port none --agent-port none --preset none --overlay off --connect a=own --resume --verbose", "--ssh-unrestricted claude",
             "--trust --all --yes", "--verbose --roles a", "--setup-remote h --port 1", "--setup-remote h --status", "--role a --serve", "--role a --summarize", *(READS[v][0] for v in ("--exec", "--check", "--status", "--shutdown", "--delete", "--reset"))]
    said = set().union(*({k for k in told(asb(w)[1]) if not k.startswith("file")} for w in lines))
    assert said == table
    for name in table:  # and none without a reader
        assert len(re.findall(r"[^\w-]%s\b" % name, re.sub(r'(?s)\n_as_line_names=".*?"', "", text))) > 1, name


def test_the_steps_of_each_file_are_found_by_its_text_and_the_projects_are_the_last(asb):
    asb.dotfile.write_text("[deny]\nx.example\n")
    fields = asb("--check claude")[1]
    ends = [fields[i + 2] for i in range(0, fields.index("line"), 3) if fields[i + 1] == "end"]
    assert [e.partition(":")[0] for e in ends] == [os.path.join(ROOT, "profiles", n) for n in ("claude", "sshd")] + ["", ""]
    assert ends[2:] == [":", ":[deny]\nx.example\n"]


def test_the_login_is_brought_for_a_line_that_starts_the_agent_alone(asb, monkeypatch):
    monkeypatch.setattr(entry.login, "of_launch", lambda state, named, agent, contracts: ("p", named, "date"))
    for verb, starts in {"": True, "--exec": True, "--serve": True, "--summarize": True, "--status": False, "--shutdown": False, "--delete": False, "--reset": False, "--check": False, "--trust": False, "--roles": False}.items():
        fields = asb(READS[verb][0] if verb else "claude")[1]
        assert ("login" in fields[::3]) == starts, verb


# ---- the role of the answer, for every line (the user, 658) ----

def check_role(asb, words, want, **environ):
    """The answer for WORDS is of the role WANT, and so said, or the line ended with nothing done; True: it is an answer."""
    status, fields, ran = asb(words, **environ)
    if fields == ["ended"]:
        return False
    x = told(fields)
    assert status == 0 and ran is None
    if "_roles_set" in x:
        return False
    assert (x["file role"], x["file from"]) == want, words
    return True


def test_no_answer_is_of_another_role_than_the_one_the_line_names(asb, monkeypatch):
    monkeypatch.setattr(entry, "_steps", lambda *a: iter(()))  # the files' part
    n = 0
    for words in LINES:
        if any(w.startswith("--role") for w in words):
            continue
        for role in (["--role", "R"], ["--role=R"]):
            for environ in ({}, {"AGENT_SANDBOX_ROLE": "other"}):
                n += check_role(asb, role + words, ("R", "--role"), **environ)
        n += check_role(asb, words, ("R", "AGENT_SANDBOX_ROLE"), AGENT_SANDBOX_ROLE="R") + check_role(asb, words, ("default", "default"))
    assert n > 1500


def test_the_role_of_the_answer_by_its_spelling_and_its_place(asb, monkeypatch):
    monkeypatch.setattr(entry, "_steps", lambda *a: iter(()))
    n = 0
    for role, environment, want in SPELT.values():
        for verb in VERBS_OF_A_ROLE:
            for words in (role + verb, verb + role):
                if want is None or role and "--exec" in verb and words[-len(role):] == role:
                    continue
                n += check_role(asb, words, (want, "--role" if role else "AGENT_SANDBOX_ROLE") if want else ("default", "default"), AGENT_SANDBOX_ROLE=environment)
    assert n > 100


# ---- the form of an answer ----

def test_every_byte_of_a_field_arrives_by_bash_and_so_does_an_empty_one(tmp_path):
    fields = [bytes(b for b in range(1, 256)).decode("utf-8", "surrogateescape"), "", "ends\n\n", "a\\nb \\c \\0101 %s *", "", "\u00e9\u4e2d"]
    (tmp_path / "a").write_text(cli.encoded(fields), encoding="utf-8", errors="surrogateescape")
    script = 'ans="$(cat "$1")"; how=again; got=(); i=0 at=0 start=0 base=0; source "$2"; _as_line_play; printf "%s\\0" "${got[@]}"'
    for lc in ("C", "C.UTF-8"):
        out = subprocess.run(["bash", "-c", script, "_", str(tmp_path / "a"), os.path.join(ROOT, "agent-sandbox")], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={"PATH": os.environ["PATH"], "HOME": "/", "LC_ALL": lc}).stdout
        assert out.decode("utf-8", "surrogateescape").split("\0")[:-1] == fields


def test_the_question_itself_by_the_real_program(tmp_path):
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    run = [sys.executable, "-I", "-S", os.path.join(ROOT, "agent_sandbox/__main__.py"), "line", os.path.join(ROOT, "agent-sandbox"), "/bin/asb", "asb", os.path.join(ROOT, "profiles"), "", "-p", "/s", "-s", "", "/nowhere", "", "--"]
    r = subprocess.run(["bash", "-c", '"$@" 3>&1 1>&2', "_", *run, "--version"], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert (r.returncode, r.stdout) == (0, ".ended\n") and r.stderr.startswith("agent-sandbox ")
    r = subprocess.run(["bash", "-c", '"$@" 3>&1 1>&2', "_", *run, "--role", "a", "claude"], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert (r.returncode, r.stderr) == (0, "") and r.stdout.endswith(".closed\n.\n.\n")


def test_a_ctrl_c_while_the_question_is_asked_ends_it_and_nothing_is_said(tmp_path):
    (tmp_path / "profiles/p").mkdir(parents=True)
    held = tmp_path / "profiles/p/agent-sandbox"
    os.mkfifo(held)  # the question waits here
    (tmp_path / "profiles/p/profile.sh").touch()
    p = subprocess.Popen(["bash", "-c", 'exec "$@" 3>/dev/null', "_", sys.executable, "-I", "-S", os.path.join(ROOT, "agent_sandbox/__main__.py"), "line", "/app/agent-sandbox", "/bin/asb", "asb", str(tmp_path / "profiles"), "",
                          "-p", "/s", "-s", "", "/nowhere", "", "--", "claude"], env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # not ignored, as it is under a shell's `&`
    end = None
    while end is None and p.poll() is None:
        try:
            end = os.open(held, os.O_WRONLY | os.O_NONBLOCK)  # there once it is being read
        except OSError:
            time.sleep(0.01)  # wait-ok: between two looks
    p.send_signal(signal.SIGINT)
    assert p.communicate(timeout=60) == (b"", b"") and p.returncode == -signal.SIGINT
    assert end is not None
    os.close(end)
