"""The files that a launch takes ssh's word from (agent_sandbox/launch/ssh_files.py, #504, Stage 5a): which are read for the configuration, beside the real ssh; where each may lie, and each link on its way; the key that is named.

Homes and links are made on the disk. Nothing is run but `ssh -G`, on configurations of the test's own, to hold the reader of Include to what ssh reads."""

import os
import shutil
import subprocess
import types

import pytest

from agent_sandbox.core import Refused, protected
from agent_sandbox.core.protected import Guard
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import ssh_files
from agent_sandbox.launch.ssh_files import Asked, Judge, included, judged

HOST = Asked(("one.example",), False, "", "", "proxy")


class World:
    """A HOME with a ~/.ssh, a PROJECT and a directory of dotfiles, ~/dot, which a line may give a role."""

    def __init__(self, tmp):
        self.top = tmp.resolve()
        self.home, self.project = str(self.top / "home"), str(self.top / "home/proj")
        for d in (".ssh", "dot", "proj", ".aws/etc"):
            os.makedirs(self.home + "/" + d)
        self.put("~/.ssh/known_hosts")

    def path(self, text):
        return self.home + text[1:] if text[:1] == "~" else self.project + text[1:] if text[:2] == "./" else text

    def put(self, path, text="", mode=0o600):
        os.makedirs(os.path.dirname(self.path(path)), exist_ok=True)
        with open(os.open(self.path(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w", encoding="utf-8") as fh:
            fh.write(text)

    def link(self, at, to):
        os.makedirs(os.path.dirname(self.path(at)), exist_ok=True)
        os.symlink(self.path(to), self.path(at))

    def guard(self, home=None):
        home = home or self.home
        return Guard(home, home + "/.local/state/agent-sandbox", home + "/conda")

    def judged(self, asked=HOST, account=None, home=None):
        return judged(asked, Judge(self.guard(home), self.project, Ways(), account or self.home))

    def refused(self, *args, **kw):
        with pytest.raises(Refused) as e:
            self.judged(*args, **kw)
        (text,) = e.value.messages
        return text.replace(self.home, "~")


@pytest.fixture
def w(tmp_path, monkeypatch):
    monkeypatch.setattr(ssh_files, "SYSTEMS", str(tmp_path.resolve() / "home/.aws/etc"))  # the system's own, for a test: a place that no line gives
    return World(tmp_path)


# ---- which files an Include names, beside the real ssh ----

READS = {  # what the user's config says; the files of ~/.ssh that are then read
    "a path under ~": ("Include ~/.ssh/a", ["a"]),
    "no directory: ~/.ssh": ("Include a", ["a"]),
    "a directory below it": ("Include d/x.conf", ["d/x.conf"]),
    "an absolute path": ("Include {ssh}/a", ["a"]),
    "a pattern, which takes no dot-file": ("Include d/*.conf", ["d/x.conf", "d/y.conf"]),
    "a pattern of a dot-file": ("Include d/.*.conf", ["d/.h.conf"]),
    "a pattern in a directory's name": ("Include */x.conf", ["d/x.conf"]),
    "a pattern that takes the directory above": ("Include d/.*/b", ["b"]),
    "the same, the dot behind a backslash": ("Include d/\\.*/b", ["b"]),
    "a question mark": ("Include d/?.conf", ["d/x.conf", "d/y.conf"]),
    "quotes": ('Include "with blank"', ["with blank"]),
    "single quotes": ("Include 'with blank'", ["with blank"]),
    "a blank behind a backslash": ("Include with\\ blank", ["with blank"]),
    "an equals sign": ("Include=a", ["a"]),
    "an equals sign between blanks": ("Include = a", ["a"]),
    "an equals sign at the name": ("Include =a", ["a"]),
    "an equals sign first": ("=Include a", ["a"]),
    "the word in capitals": ("INCLUDE a", ["a"]),
    "the word quoted": ('"Include" a', ["a"]),
    "a quote in the word": ('Incl"ude" a', ["a"]),
    "the word quoted, and nothing behind it": ('"Include"{ssh}/a', ["a"]),
    "a quote that ends the word": ('Incl"ude"a', ["a"]),
    "a quote that the name closes": ('Include"a"', []),
    "tabs": ("\tInclude\ta", ["a"]),
    "two names": ("Include a b", ["a", "b"]),
    "a comment behind it": ("Include a # b", ["a"]),
    "a mark in a name": ("Include a#b", ["a#b"]),
    "a line's end of two characters": ("Include a\r", ["a"]),
    "in a block that does not apply": ("Host other\nInclude a", ["a"]),
    "in a block of a Match": ("Match user nobody-here\nInclude a", ["a"]),
    "a comment": ("# Include a", []),
    "another word": ("IncludeX a\nHost Include", []),
    "a file that is not there": ("Include nowhere", []),
    "one that includes another, three deep": ("Include one", ["one", "two", "three"]),
    "one that includes itself": ("Include itself", ["itself"]),
}
FILES = {"a": "", "b": "", "a#b": "", "with blank": "", "d/x.conf": "", "d/y.conf": "", "d/.h.conf": "", "one": "Include two\n", "two": "Include ~/.ssh/three\n", "three": "", "itself": "Include itself\n"}


def filled(w):
    for n, (name, text) in enumerate(FILES.items()):
        w.put("~/.ssh/" + name, "%sHost *\nSendEnv FILE_%d\n" % (text, n))


def read(w):
    """The files of ~/.ssh that are read beside its config."""
    j = Judge(w.guard(), w.project, Ways(), w.home)
    j.configuration()
    return sorted(os.path.relpath(x, w.home + "/.ssh") for x, _ in j._heard if not x.endswith("/config"))


@pytest.mark.parametrize("says, names", READS.values(), ids=READS)
def test_what_an_include_names(w, says, names):
    filled(w)
    w.put("~/.ssh/config", says.replace("{ssh}", w.home + "/.ssh") + "\n")
    assert read(w) == sorted(names)


@pytest.mark.skipif(not shutil.which("ssh"), reason="no ssh on this host")
@pytest.mark.parametrize("says, names", READS.values(), ids=READS)
def test_ssh_reads_none_that_is_not_read_here(w, says, names):
    filled(w)
    w.put("~/.ssh/config", says.replace("{ssh}", w.home + "/.ssh") + "\n")
    p = subprocess.run(["ssh", "-F", w.home + "/.ssh/config", "-G", "one.example"], env={"HOME": w.home, "PATH": os.environ["PATH"]}, capture_output=True, text=True, check=False)
    took = [name for n, name in enumerate(FILES) if "sendenv FILE_%d" % n in p.stdout.splitlines()]
    assert set(took) <= set(read(w))
    if "that includes itself" in p.stderr or "IncludeX" in says:
        assert p.returncode  # which ssh takes for an error
    elif not says.startswith(("Host other", "Match")) and names != ["itself"]:
        assert sorted(took) == sorted(names)


@pytest.mark.parametrize("word", ["%h.conf", "${HOME}/a", "~other/a", '"open'])
def test_a_name_that_only_ssh_could_tell_refuses_and_names_the_line(w, word):
    w.put("~/.ssh/config", "Host x\n  Include %s\n" % word)
    assert w.refused() == "ssh: ~/.ssh/config, line 2: asb cannot tell which file this Include names (Include %s). Name the file by its path, or under ~/. Refusing to launch" % word


@pytest.mark.parametrize("part", ["[xy].conf", "[^z].conf", "[[:alpha:]].conf", "\\x.conf", "x[.]conf"])
def test_a_pattern_with_a_bracket_or_a_backslash_is_taken_for_no_less_than_ssh_takes_it_for(w, part):
    filled(w)
    w.put("~/.ssh/config", "Include d/%s\n" % part)
    assert "d/x.conf" in read(w)


def test_a_line_that_is_no_include_has_no_words():
    assert [included(x) for x in ("", "Include", "Host include a", "Port 22", "Inc lude a", "\0Include a", "Include a\0b")] == [[], [], [], [], [], [], ["a"]]


def test_the_systems_own_file_takes_a_bare_name_from_its_own_directory(w):
    w.put("~/.aws/etc/ssh_config", "Include more\n")
    w.put("~/.aws/etc/more", "Include %h\n")
    w.put("~/.ssh/more", "")
    assert "~/.aws/etc/more, line 1" in w.refused()


COMMANDS = {  # a line, and is it a Match with an exec?
    'Match exec "test -e x"': True, "match host a exec x": True, "Match !exec x": True, "MATCH user a EXEC x": True, "Match final exec x": True, "Match=exec x": True, 'Match exec="a b"': True, "Match all": False, "Match host exec": False,
    "Match user=a exec x": True, "Match canonical host exec": False, "Host exec": False, "ProxyCommand exec x": False, "# Match exec x": False, "Match": False, "Match host a # exec x": False,
}


def test_which_lines_name_a_command_that_decides():
    assert {x: ssh_files.has_command(x) for x in COMMANDS} == COMMANDS


def test_each_command_of_the_configuration_is_named_once_by_its_file_and_line(w):
    w.put("~/.ssh/config", "Host a\nMatch exec x\nInclude more more\nMatch !exec y\n")
    w.put("~/.ssh/more", "Match host b exec z\n")
    got = w.judged()
    assert got.commands == ("~/.ssh/config, line 2", "~/.ssh/more, line 1", "~/.ssh/config, line 4")
    assert ssh_files.not_run(got) == "ssh: a Match exec (~/.ssh/config, line 2; ~/.ssh/more, line 1; ~/.ssh/config, line 4): asb does not run its command on this host, and takes each host as if it had failed"
    os.unlink(w.path("~/.ssh/config"))
    assert ssh_files.not_run(w.judged()) == ""


# ---- where a file may lie ----

INSTEAD = ", which a sandbox can be given to write, and a launch with an ssh host goes by no such file. Keep it in ~/.ssh. Refusing to launch"
WRONG = {  # what is made, a file with a text or a link; what is said
    "the config, by a link": ({"~/dot/c": ""}, {"~/.ssh/config": "~/dot/c"}, "ssh: ~/.ssh/config is read from ~/dot/c"),
    "known_hosts, by a link": ({"~/dot/k": ""}, {"~/.ssh/known_hosts": "~/dot/k"}, "ssh: ~/.ssh/known_hosts is read from ~/dot/k"),
    "a link in a directory of a role's, back into ~/.ssh": ({"~/.ssh/real": ""}, {"~/.ssh/config": "~/dot/l", "~/dot/l": "~/.ssh/real"}, "ssh: ~/.ssh/config is read through ~/dot/l"),
    "a directory of a role's that is left again": ({"~/.ssh/real": "", "~/dot/d/x": ""}, {"~/.ssh/config": "~/dot/d/../../.ssh/real"}, "ssh: ~/.ssh/config is read through ~/dot/d"),
    "the whole of ~/.ssh, by a link": ({"~/dot/ssh/config": "", "~/dot/ssh/known_hosts": ""}, {"~/.ssh": "~/dot/ssh"}, "ssh: ~/.ssh/config is read from ~/dot/ssh/config"),
    "one that is included": ({"~/.ssh/config": "Include ~/dot/c\n", "~/dot/c": ""}, {}, "ssh: ~/dot/c (included by ~/.ssh/config, line 1) is read from ~/dot/c"),
    "one that an included one includes": ({"~/.ssh/config": "Include a\n", "~/.ssh/a": "\nInclude ~/dot/c\n", "~/dot/c": ""}, {}, "ssh: ~/dot/c (included by ~/.ssh/a, line 2) is read from ~/dot/c"),
    "one that is not there yet": ({"~/.ssh/config": "Include ~/dot/none\n"}, {}, "ssh: ~/dot/none (included by ~/.ssh/config, line 1) is read from ~/dot"),
    "a pattern that nothing matches yet": ({"~/.ssh/config": "Include ~/dot/*.conf\n"}, {}, "ssh: ~/dot/*.conf (included by ~/.ssh/config, line 1) is read from ~/dot"),
    "a pattern whose match is a link": ({"~/.ssh/config": "Include d/*\n", "~/dot/c": ""}, {"~/.ssh/d/c": "~/dot/c"}, "ssh: ~/.ssh/d/c (included by ~/.ssh/config, line 1) is read from ~/dot/c"),
    "a file of the home, which a line can name": ({"~/.ssh/config": "Include ~/c\n", "~/c": ""}, {}, "ssh: ~/c (included by ~/.ssh/config, line 1) is read from ~/c"),
    "a directory that its owner took his own right from": ({"~/.ssh/config": "Include ~/dot/c\n", "~/dot/c": ""}, {}, "ssh: ~/dot/c (included by ~/.ssh/config, line 1) is read from ~/dot/c"),
}


@pytest.mark.parametrize("files, links, says", WRONG.values(), ids=WRONG)
def test_a_file_that_a_sandbox_can_be_given_to_write_refuses(w, files, links, says, request):
    if "~/.ssh" in links:
        shutil.rmtree(w.path("~/.ssh"))
    for at in links:
        if os.path.lexists(w.path(at)):
            os.unlink(w.path(at))
    for path, text in files.items():
        w.put(path, text)
    for at, to in links.items():
        w.link(at, to)
    if "his own right" in request.node.name:
        os.chmod(w.path("~/dot/c"), 0o400)
        os.chmod(w.path("~/dot"), 0o500)
    try:
        assert w.refused() == says + (INSTEAD if "~/.ssh" not in links else INSTEAD.replace("Keep it in ~/.ssh", "~/.ssh has to be a directory of its own, and not a link"))
    finally:
        os.chmod(w.path("~/dot"), 0o700)


RIGHT = {
    "a config of its own, with includes in ~/.ssh": ({"~/.ssh/config": "Include d/*\nMatch exec true\n", "~/.ssh/d/c": ""}, {}),
    "a link to another file of ~/.ssh": ({"~/.ssh/real": "", "~/.ssh/kh": ""}, {"~/.ssh/config": "~/.ssh/real", "~/.ssh/known_hosts": "~/.ssh/kh"}),
    "by a link in the home": ({"~/.ssh/real": "", "~/.ssh/config": "Include ~/l\n"}, {"~/l": "~/.ssh/real"}),
    "another secret store": ({"~/.ssh/config": "Include ~/.aws/c\n", "~/.aws/c": ""}, {}),
    "a file of the home that is not there": ({"~/.ssh/config": "Include ~/c ~/none/c\n"}, {}),
    "the system's": ({"~/.ssh/config": "Include /etc/passwd /usr/lib/no-such-file\n"}, {}),
}


@pytest.mark.parametrize("files, links", RIGHT.values(), ids=RIGHT)
def test_what_a_launch_goes_by(w, files, links):
    for path, text in files.items():
        w.put(path, text)
    for at, to in links.items():
        if os.path.lexists(w.path(at)):
            os.unlink(w.path(at))
        w.link(at, to)
    got = w.judged()
    assert (got.hosts, got.config) == (os.path.realpath(w.path("~/.ssh/known_hosts")), os.path.realpath(w.path("~/.ssh/config"))) and got.key is None


def test_one_that_is_not_there_is_none_and_refuses_nothing(w):
    assert w.judged() == ssh_files.Files(w.path("~/.ssh/known_hosts"), "", None)
    os.unlink(w.path("~/.ssh/known_hosts"))
    assert w.judged() == ssh_files.Files("", "", None)


def test_one_that_the_user_cannot_read_is_none(w):
    for path in ("~/.ssh/config", "./k", "./k.pub"):
        w.put(path, "", 0)
    got = w.judged(keyed("k"))
    assert (got.config, got.key.public) == ("", "")


HOSTS = {  # who owns each directory above /s/d/f, and that; may the user write it by its mode; is it mounted read-only?
    "the system's": ({}, True),
    "the user's file in the system's directory": ({"/s/d/f": (1, 0, 0)}, False),
    "the user's, with no right to write": ({"/s/d": (1, 0, 0)}, False),
    "the system's file below a directory of the user's": ({"/s": (1, 0, 0)}, False),
    "one that a group of the user's writes in": ({"/s/d": (0, 1, 0)}, False),
    "the user's, on a mount that is read-only": ({"/s/d/f": (1, 0, 1)}, True),
}


@pytest.mark.parametrize("host, systems", HOSTS.values(), ids=HOSTS)
def test_the_systems_place_is_one_whose_modes_the_user_cannot_change(host, systems, monkeypatch):
    def of(path):
        return host.get(path, (0, 0, 0))
    host_os = types.SimpleNamespace(path=os.path, getuid=os.getuid, W_OK=os.W_OK, ST_RDONLY=os.ST_RDONLY, access=lambda p, how: bool(of(p)[1]), stat=lambda p: types.SimpleNamespace(st_uid=os.getuid() + (not of(p)[0])),
                                    statvfs=lambda p: types.SimpleNamespace(f_flag=os.ST_RDONLY if of(p)[2] else 0))
    monkeypatch.setattr(protected, "os", host_os)  # the module's own alone
    assert Guard("/home/u", "/home/u/s", "/home/u/c").stays("/s/d/f") is systems


def test_where_the_accounts_home_is_another_the_files_of_both_count(w, tmp_path):
    other = str(tmp_path.resolve() / "other")
    w.put(other + "/.ssh/config", "")
    assert w.judged(account=other).config == ""
    w.put(other + "/.ssh/config", "Include ~/dot/c\n")
    assert "included by %s/.ssh/config, line 1" % other in w.refused(account=other)


SPELLED = ["~//dot/c", "~/./dot/c", "~/dot/../dot/c", "~/dot//c", "~/proj/../dot/c"]


@pytest.mark.parametrize("name", SPELLED)
def test_a_place_is_judged_however_it_is_spelled(w, name):
    w.put("~/dot/c", "")
    w.put("~/.ssh/config", "Include %s\n" % name)
    assert w.refused().endswith(INSTEAD)
    assert w.refused(home=w.home + "/.").endswith(INSTEAD) and w.refused(home=w.home + "//").endswith(INSTEAD)


# ---- the key ----

def keyed(key):
    return HOST._replace(key=key)


def test_a_key_may_lie_in_the_project_and_is_loaded_by_its_path_only_where_no_sandbox_writes(w):
    for k in ("./k", "./k.pub", "~/.ssh/id"):
        w.put(k)
    key = w.judged(keyed("k")).key
    assert key == ssh_files.Key("k", w.path("./k"), False, w.path("./k.pub"), w.path("./k.pub"))
    key = w.judged(keyed(w.path("~/.ssh/id"))).key
    assert (key.path, key.alone, key.at, key.public) == (w.path("~/.ssh/id"), True, w.path("~/.ssh/id.pub"), "")


@pytest.mark.parametrize("name", ["{home}//proj/./k", "../proj/k", "./k", "{home}/dot/../proj/k", "{home}/dot/d/../../proj/k"])
def test_the_public_halfs_place_is_plain_however_the_key_is_spelled(w, name):
    w.put("./k")
    w.put("./k.pub")
    os.mkdir(w.path("~/dot/d"))
    if "/dot/d/.." in name:  # a directory that a role can turn, left again
        assert "is read through ~/dot/d," in w.refused(keyed(name.format(home=w.home)))
        return
    key = w.judged(keyed(name.format(home=w.home))).key
    assert (key.path, key.at, key.public) == (w.path("./k"), w.path("./k.pub"), w.path("./k.pub"))


@pytest.mark.parametrize("link, to, what", [("~/dot/id", "~/.ssh/id", "~/dot/id"), ("~/dot/id.pub", "~/.ssh/id", "~/dot/id.pub"), ("~/dot", "~/.ssh", "")])
def test_a_link_on_the_way_of_a_key_stands_where_no_sandbox_writes(w, link, to, what):
    os.rmdir(w.path("~/dot"))
    w.put("~/.ssh/id")
    w.put("~/.ssh/id.pub")
    if what:
        w.put("~/dot/" + ("id" if link.endswith(".pub") else "id.pub"))
    w.link(link, to)
    if what:
        assert w.refused(keyed(w.path("~/dot/id"))) == "ssh: the key %s is read through %s, which a sandbox can be given to write, and a launch with an ssh host goes by no such file. Name the key by the place where it really is. Refusing to launch" % (what, what)
    else:
        assert w.judged(keyed(w.path("~/dot/id"))).key == ssh_files.Key(w.path("~/dot/id"), w.path("~/.ssh/id"), True, w.path("~/dot/id.pub"), w.path("~/.ssh/id.pub"))


# ---- what the line says ----

def test_strict_takes_no_unrestricted_key(w):
    with pytest.raises(Refused) as e:
        w.judged(Asked((), True, "", "", "strict"))
    assert (e.value.status, e.value.messages) == (2, ("--ssh-unrestricted is not supported in strict mode (the egress firewall pins named hosts); use --ssh HOST.",))
    assert w.judged(Asked((), True, "", "", "proxy"))
