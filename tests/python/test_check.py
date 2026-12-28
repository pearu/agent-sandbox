"""The sections of --check that the package makes (agent_sandbox/launch/check.py, #504, Stage 5a). E: the source trees of the active conda environment that a role cannot read; U: what is in the agent's
state directory and the profile has no word for; N: a name that was read on the host is shown, and never sent, over every odd name there is a table of."""

import os
import re
import shlex

import pytest

from agent_sandbox.core import contract, policy
from agent_sandbox.core.connect import Of, declared
from agent_sandbox.core.protected import Guard
from agent_sandbox.launch import check
from agent_sandbox.launch.given import Given, Outside
from odd_names import NAMES, prints

PROFILE = """[agent]
base = ~/.agent
account-paths = login.json
hide = junk deep/er
visible = cache
[channel:one]
{base}/one/
{base}/p/{slug}/mem/
[channel:two]
{base}/two.json
"""


class Host:
    def __init__(self, top):
        self.top, self.home, self.project, self.env = top, top / "home", top / "proj", top / "env"
        self.site = self.env / "lib/python3.12/site-packages"
        for d in (self.home / ".agent", self.project, self.site, self.env / "conda-meta"):
            d.mkdir(parents=True)
        self.contract = contract.read("prof", "/prof", PROFILE, "", str(self.home), {})

    def of(self, role="a"):
        c = self.contract
        return Of(c, Guard(str(self.home), str(self.home / ".local/state/agent-sandbox"), str(self.home / ".local/share/agent-sandbox/conda"), c.base.path, c.accounts.files), str(self.project), role, lambda path: "slug")

    def imports(self, *paths):
        """The environment imports from each of PATHS under the top, which is there."""
        for i, p in enumerate(paths):
            os.makedirs(os.path.join(self.top, p), exist_ok=True)
            url = "".join("%%%02x" % b for b in os.fsencode(os.path.join(self.top, p)))
            (self.site / ("d%d-1.dist-info" % i)).mkdir()
            (self.site / ("d%d-1.dist-info" % i) / "direct_url.json").write_text('{"url": "file://%s", "dir_info": {"editable": true}}' % url)
        return self

    def unread(self, file=None, role="a", prefix=None, **each):
        """The rows for ROLE under FILE, by what EACH place, a name under the top, is given."""
        p = None if file is None else policy.read(file, ("prof",))
        text = check.unread(str(self.env) if prefix is None else prefix, p, self.of(role), {str(self.top / k): g for k, g in each.items()}, "asb")
        return self.rows(text, "The conda env %s imports from source trees this role cannot read (editable installs):" % self.env)

    def unclassified(self, file=None, role="a"):
        text = check.unclassified(None if file is None else policy.read(file, ("prof",)), self.of(role))
        return self.rows(text, "Unclassified in ~/.agent  (no channel, hide or visible line: the native path, read-write, and every project's)")

    def rows(self, text, head):
        if not text:
            return []
        first, second, *rows, last = text.split("\n")
        assert (first, second, last) == ("", head, "") and all(r.startswith("  ") for r in rows) and rows
        return [r[2:].replace(str(self.top), "%T") for r in rows]


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    return Host(tmp_path)


# ---- E, the environment's source trees ----

def row(path, section="[connect]"):
    return "%s -- its imports fail inside; to declare it: asb --apply '%s' '%s/ = read-only'" % (path, section, path)


def test_e1_each_source_with_the_line_that_declares_it(host):
    host.imports("s/a", "home/b c")
    assert host.unread() == [row("~/b c"), row("%T/s/a")]


def test_e2_the_line_is_for_the_role_where_the_file_has_sections_for_roles(host):
    host.imports("s/a")
    for file, role, section in (("[connect:b]\n~/d = own\n", "a", "[connect:a]"), ("[connect:*]\n", "a", "[connect:a]"), ("[connect:b]\n", "default", "[connect]"), ("[connect]\n~/d = own\n", "a", "[connect]"), ("[remote:x]\nhost = h\n", "a", "[connect]")):
        assert host.unread(file, role) == [row("%T/s/a", section)], file


def test_e3_a_source_that_the_role_reads_is_none(host):
    host.imports("proj", "proj/in", "projects", "s/a/deep", "t")
    g = Given
    assert host.unread() == [row("%T/projects"), row("%T/s/a/deep"), row("%T/t")]
    assert host.unread(s=g("read-only"), t=g("copy-on-write")) == [row("%T/projects")]
    assert host.unread(s=g("own"), t=g("copy", Outside("/other"))) == [row("%T/projects"), row("%T/s/a/deep"), row("%T/t")]  # empty there, and another's files


def test_e4_with_no_environment_there_is_nothing_to_say(host):
    host.imports("s/a")
    assert host.unread(prefix="") == host.unread(prefix=str(host.top / "gone")) == []
    (host.env / "conda-meta").rmdir()
    assert host.unread() == []


def test_e5_a_path_that_no_line_can_say_is_said_without_one(host):
    host.imports("s/a = read-write #x", "s/b\nc", "home/.ssh/x", "s/\u202e")
    no = " -- its imports fail inside; its path cannot be written as a line of [connect]"
    assert host.unread() == ["~/.ssh/x" + no, "%T/s/a = read-write #x" + no, "%T/s/b^Jc" + no, "%T/s/M-bM-^@M-. -- its imports fail inside; its name does not print here, and so no line to declare it is shown"]


# ---- U, the agent's state directory ----

def put(host, *names):
    for n in names:
        p = host.home / ".agent" / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.mkdir() if n.endswith("/") else p.write_text("")


def test_u1_what_a_line_of_the_profiles_names_is_not_listed_and_all_else_is(host):
    put(host, "one/x", "two.json", "junk/", "cache/x", "login.json", "new.json", "dir/", ".dot", "Upper")
    (host.home / ".agent/link").symlink_to("dir")
    assert host.unclassified() == ["Upper", "dir/", "link", "new.json", ".dot"]


def test_u2_of_an_entry_that_is_named_in_part_what_is_named(host):
    put(host, "p/slug/mem/x", "p/other", "deep/x")
    assert host.unclassified() == ["deep/ -- only er is classified", "p/ -- only slug/mem is classified"]


def test_u3_the_projects_file_may_name_more(host):
    put(host, "x", "y/", "z/in/a")
    assert host.unclassified("[prof]\nhide = x y/\n[prof]\nhide = z/in\n") == ["z/ -- only in is classified"]
    assert host.unclassified("[prof]\nother = x\n") == ["x", "y/", "z/"]


def test_u4_with_no_such_directory_or_nothing_in_it_there_is_nothing_to_say(host):
    assert host.unclassified() == []
    (host.home / ".agent").rmdir()
    assert host.unclassified() == []


# ---- N, a name is shown ----

FILES = [n.replace("%T", "") for n in NAMES]


@pytest.mark.parametrize("locale", ["C.UTF-8", "C"])
def test_n_no_name_reaches_the_terminal_as_it_is(host, monkeypatch, locale):
    """Each entry has one line, and no line has a character that does not print."""
    monkeypatch.setenv("LC_ALL", locale)
    host.imports(*("s%d/%s" % (i, n) for i, n in enumerate(FILES)))
    for i, n in enumerate(FILES):
        (host.home / ".agent" / ("%d%s" % (i, n))).write_text("")
    for rows in host.unread(), host.unclassified():
        assert len(rows) == len(FILES) and all(prints(r) and (r.isascii() or locale != "C") for r in rows)


def test_n_the_head_of_a_section_shows_its_name_too(host):
    """The environment's own path, and the state directory's."""
    env = host.top / "e\x1b[2K\nz"
    host.imports("s/a").env.rename(env)
    (host.home / ".agent/x").write_text("")
    host.contract = contract.read("prof", "/prof", PROFILE.replace("~/.agent", "~/a\u202e"), "", str(host.home), {})
    (host.home / ".agent").rename(host.home / "a\u202e")
    heads = [text.split("\n")[1] for text in (check.unread(str(env), None, host.of(), {}, "asb"), check.unclassified(None, host.of()))]
    assert heads[0].startswith("The conda env %s/e^[[2K^Jz imports from " % host.top) and heads[1].startswith("Unclassified in ~/aM-bM-^@M-.  (")


def test_n_a_line_to_type_gives_the_source_and_nothing_else(host):
    """As a shell takes the words, and asb's reader the line. An ordinary name is shown as it is."""
    host.imports(*("s%d/%s" % (i, n) for i, n in enumerate(FILES)))
    paths = {"s%d/%s" % (i, n) for i, n in enumerate(FILES)}
    typed = 0
    for r in host.unread():
        name, said = re.fullmatch(r"(.*?) -- its imports fail inside; (.*)", r.replace("%T", str(host.top))).groups()
        if not said.startswith("to declare it: "):
            continue
        typed += 1
        verb, section, line = shlex.split(said.removeprefix("to declare it: asb "))
        d = declared(line, host.of())
        assert (verb, section, d.mode, d.source, d.scope) == ("--apply", "[connect]", "read-only", None, "") and d.key == name and os.path.relpath(d.key, host.top) in paths
    assert 40 < typed < len(FILES) - 40
