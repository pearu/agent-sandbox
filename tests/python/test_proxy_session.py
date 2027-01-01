"""A launch's session at the proxy (agent_sandbox/launch/session.py, core/proxy.py; #504, Stage 5a): its lists, its port, the bundle and the names that lead to it, what is said where no proxy filters, a proxy of a profile's own.
By clause, by hand; the whole question of a launch once, for the files and the mounts. Whole launches: tests/unit/proxy-launch.bats."""

import hashlib
import os
import socket

import pytest

from agent_sandbox.core import Refused, line, policy, proxy
from agent_sandbox.core.contract import Contract
from agent_sandbox.core.ways import Ways
from agent_sandbox.launch import reach, session, strict
from agent_sandbox.launch.session import Asked, Session
from plan_harness import World

PEM = "-----BEGIN CERTIFICATE-----\n%s\n-----END CERTIFICATE-----\n"
KEY = "-----BEGIN PRIVATE KEY-----\nthe CA's own\n-----END PRIVATE KEY-----\n"
SYSTEM = PEM % "the system's"


@pytest.fixture
def host(tmp_path, monkeypatch):
    """A home with the proxy's CA, and a bundle of the system's."""
    (tmp_path / "home/.mitmproxy").mkdir(parents=True)
    (tmp_path / "home/.mitmproxy/mitmproxy-ca-cert.pem").write_text(PEM % "proxy")
    (tmp_path / "s").mkdir()
    (tmp_path / "system.crt").write_text(SYSTEM)
    monkeypatch.setattr(session, "BUNDLES", (str(tmp_path / "none"), str(tmp_path / "system.crt")))
    return tmp_path


def of(host, said=None, mode="proxy", port="8888", allow=(), deny=(), retrieve_only=False, public=False, git="", own=("own.example",), more=None, **contract):
    say = (lambda always, text: said.append((always, text))) if said is not None else (lambda always, text: None)
    return Session(Asked(mode, port, allow, deny, retrieve_only, public, git), Contract("pr", "/p", allow=own, **contract), str(host / "s"), {"HOME": str(host / "home"), **(more or {})}, say, Ways())


# ---- the lists ----

def test_the_lists_and_what_is_said_of_them(host):
    said = []
    s = of(host, said, allow=("a.example",), deny=("b.example", "OWN.example", ".example", "c.example"), retrieve_only=True, public=True, git="refuse", port="8890")
    text = {name: x.decode() for name, x in s.files.items()}
    assert text["allow.txt"].splitlines()[3:] == ["a.example", "own.example"] and text["allow.txt"].startswith("# agent-sandbox --allow for s. ")
    assert (text["deny.txt"], text["retrieve-only.txt"], text["hosts-public.txt"], text["git-refuse.txt"]) == ("b.example\nc.example\n", "own.example\n", "", "")
    assert [t for always, t in said if always] == ["[deny] %s would take the profile's own host own.example; not denied" % x for x in ("OWN.example", ".example")]
    assert [t.partition(":")[0] for always, t in said if not always] == ["denied this session", "retrieve-only", "hosts", "git transport", "session allowlist", "profile 'pr' allows", "proxy"]


def test_a_session_that_asks_for_nothing_has_the_profiles_hosts_alone(host):
    said = []
    s = of(host, said)
    assert sorted(s.files) == ["allow.txt", "ca-bundle.crt", "deny.txt"] and s.files["deny.txt"] == b"" and len(said) == 1
    assert "git-push-refuse.txt" in of(host, git="fetch").files and "git-refuse.txt" not in of(host, git="fetch").files


def test_each_thing_that_the_line_and_the_file_ask_of_the_proxy_is_asked_of_it(tmp_path):
    w = World(tmp_path)
    for n, field in enumerate(("retrieve_only", "public", "git", "git")):
        flags = ["1" if n == m else "0" for m in range(4)]
        asked = Asked.of(w.reach(proxy=("proxy", "", *flags), allow=("a.example",), deny=("b.example",)), "8890")
        assert asked == Asked("proxy", "8890", ("a.example",), ("b.example",), False, False, "")._replace(**{field: {2: "refuse", 3: "fetch"}.get(n, True)}), flags


def test_the_files_are_the_users_alone_and_the_token_is_new_each_time(host):
    s, other = of(host), of(host)
    s.makes()
    assert {f: os.stat(host / "s" / f).st_mode & 0o777 for f in os.listdir(host / "s")} == dict.fromkeys(("allow.txt", "ca-bundle.crt", "deny.txt", "proxy.token"), 0o600)
    assert (host / "s/proxy.token").read_text() == s.token + "\n" and len(s.token) == 32 and int(s.token, 16) and s.token != other.token


def test_the_head_of_the_allowed_hosts_and_each_sentence(host):
    said = []
    s = of(host, said, allow=("a.example",), deny=("b.example", "own.example"), retrieve_only=True, public=True, git="refuse", port="8890")
    assert s.files["allow.txt"].decode() == """\
# agent-sandbox --allow for s. Honoured by the proxy addon only while
# the process recorded in owner.id is alive. One host per line; a leading
# dot matches the domain and its subdomains.
a.example
own.example
"""
    assert said == [
        (True, "[deny] own.example would take the profile's own host own.example; not denied"), (False, "denied this session: b.example"),
        (False, "retrieve-only: GET and HEAD only, a GraphQL query, and git's fetch where [net] git allows it, but to the profile's own hosts"),
        (False, "hosts: every public host (the allowlist does not apply to this session)"), (False, "git transport: refused"),
        (False, "session allowlist: a.example (this session only, on top of the global allowlist)"), (False, "profile 'pr' allows: own.example (its dot-file's [allow], every launch)"),
        (False, "proxy: port 8890 (install.sh's choice in ~/.config/agent-sandbox/proxy-port, or AGENT_SANDBOX_PROXY_PORT)")]
    of(host, said := [], git="fetch", own=())
    assert said == [(False, "git transport: fetch only")]


def test_what_no_proxy_filters_is_said_by_who_asked_for_it():
    def said(words, file="", **environ):
        x = line.read([*words.split(), "pr"], line.Host("asb", {}, lambda w: True, lambda f: True, list))
        view = policy.read(file, ("pr",)).for_role("a") if file else None
        return session.unheard(x, reach.reach(x, view, {"HOME": "/h", **environ}, "/p"))
    file, end = "[allow]\nfile.example\n[deny]\none.example\n[net]\nretrieve-only = on\nhosts = public\ngit = fetch\n", " (no egress proxy in that mode)"
    assert said("--allow line.example", file, AGENT_SANDBOX_NET="none") == [
        x + " is ignored with AGENT_SANDBOX_NET=none" + end for x in ("--allow", "[allow]", "[deny]", "[net] retrieve-only", "[net] hosts = public", "[net] git = fetch")]
    allows = "[allow]\nfile.example\n[net]\nmode = open\n"
    assert said("", allows) == ["[allow] is ignored with [net] mode = open" + end] and said("--allow file.example", allows) == ["--allow is ignored with [net] mode = open" + end]  # the file's too, and so the line's
    assert said("--allow line.example", file) == said("--allow line.example", file, AGENT_SANDBOX_NET="strict") == said("", AGENT_SANDBOX_NET="open") == []


def test_each_tools_own_name_for_a_bundle(host):
    assert set(of(host).variables()) == {"HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "NO_PROXY", "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "CONDA_SSL_VERIFY", "MAMBA_SSL_VERIFY",
                                         "PIP_CERT", "GIT_SSL_CAINFO", "NODE_EXTRA_CA_CERTS", "NPM_CONFIG_CAFILE", "CARGO_HTTP_CAINFO"}


# ---- the port ----

@pytest.mark.parametrize("given, recorded, number", [("", None, "8888"), ("", "8890\n", "8890"), ("9123", "8890", "9123"), ("1024", None, "1024"), ("65535", None, "65535")])
def test_the_port(host, given, recorded, number):
    if recorded:
        (host / "home/.config/agent-sandbox").mkdir(parents=True)
        (host / "home/.config/agent-sandbox/proxy-port").write_text(recorded)
    assert proxy.port({"HOME": str(host / "home"), "AGENT_SANDBOX_PROXY_PORT": given}) == proxy.Port(number)


@pytest.mark.parametrize("bad", ["80", "1023", "65536", "08888", "8888x", "a", " 8888"])
def test_a_port_that_is_none(host, bad):
    env = {"HOME": str(host / "home")}
    with pytest.raises(Refused) as e:
        proxy.port({**env, "AGENT_SANDBOX_PROXY_PORT": bad})
    assert (e.value.status, e.value.messages) == (2, ("AGENT_SANDBOX_PROXY_PORT=%s: expected a port, 1024-65535" % bad,))
    path = host / "home/.config/agent-sandbox/proxy-port"
    path.parent.mkdir(parents=True)
    path.write_text(bad.strip() + ".")
    assert proxy.port(env) == proxy.Port("8888", "%s: '%s.' is not a port (1024-65535); using 8888 (re-run install.sh to record one)" % (path, bad.strip()))


# ---- the CA ----

def test_the_bundle_is_the_systems_and_the_cas_certificates_alone(host):
    (host / "home/.mitmproxy/mitmproxy-ca-cert.pem").write_text(KEY + PEM % "proxy" + "words\n" + PEM % "second")
    s = of(host)
    assert s.files["ca-bundle.crt"].decode() == SYSTEM + PEM % "proxy" + PEM % "second"
    assert s.record == "%s\t%s" % (host / "system.crt", hashlib.sha256(SYSTEM.encode()).hexdigest())
    assert [(m.at, m.source) for m in s.mounts()] == [(str(host / "system.crt"), str(host / "s/ca-bundle.crt"))]


def test_no_certificate_that_is_cut_brings_what_follows_it(host):
    """A key behind one, say; and the first of the CA's begins a line of its own, though the system's bundle ends in none."""
    (host / "home/.mitmproxy/mitmproxy-ca-cert.pem").write_text("-----BEGIN CERTIFICATE-----\ncut\n" + KEY + PEM % "proxy")
    (host / "system.crt").write_text(SYSTEM.rstrip())
    assert of(host).files["ca-bundle.crt"].decode() == SYSTEM + PEM % "proxy"


def test_a_bundle_of_the_systems_that_is_a_link_is_covered_where_it_leads(host, monkeypatch):
    os.symlink("system.crt", host / "link.crt")
    monkeypatch.setattr(session, "BUNDLES", (str(host / "link.crt"),))
    s = of(host)
    assert [m.at for m in s.mounts()] == [s.record.partition("\t")[0]] == [str(host / "system.crt")] and s.variables()["PIP_CERT"] == str(host / "link.crt")


def broken(path, how):
    path.unlink()
    if how == "a directory":
        path.mkdir()
    elif how == "none of it":
        path.write_text(KEY)
    elif how == "not to be read":
        path.touch(0)


@pytest.mark.parametrize("how, why", [("gone", "not found"), ("a directory", "is a directory"), ("not to be read", "cannot be read (Permission denied)"), ("none of it", "has no certificate in it")])
def test_a_ca_that_cannot_be_taken_is_said_and_no_bundle_is_bound(host, how, why):
    ca, said = host / "home/.mitmproxy/mitmproxy-ca-cert.pem", []
    broken(ca, how)
    s = of(host, said, own=())
    assert said == [(True, "warning: proxy CA '%s' %s: HTTPS through the proxy will fail (run install.sh, or set AGENT_SANDBOX_PROXY_CA)" % (ca, why))]
    assert said[0][1].isascii()  # and so it is whole in every locale
    assert "ca-bundle.crt" not in s.files and s.mounts() == [] and s.record == ""


def test_with_no_bundle_of_the_systems_one_sentence_and_no_names(host, monkeypatch):
    monkeypatch.setattr(session, "BUNDLES", (str(host / "none"),))
    said = []
    s = of(host, said, own=())
    assert said == [(True, "warning: no system CA bundle found; nothing inside the sandbox will trust the proxy's CA")] and s.mounts() == [] and not set(s.variables()) & {*session.OF_A_BUNDLE, "SSL_CERT_DIR"}


def test_the_variables(host):
    s = of(host, port="8890")
    got = s.variables()
    assert {got[x] for x in strict.ADDRESS} == {"http://%s:x@127.0.0.1:8890" % s.token} and got["NO_PROXY"] == got["no_proxy"] == "127.0.0.1,localhost"
    assert {got[x] for x in session.OF_A_BUNDLE} == {str(host / "system.crt")} and got["SSL_CERT_DIR"] == str(host)
    s = of(host, more={"HTTPS_PROXY": "http://mine:1", "no_proxy": "*"})
    assert s.variables()["HTTPS_PROXY"] == "http://%s:x@127.0.0.1:8888" % s.token and s.variables()["no_proxy"] == "127.0.0.1,localhost"  # the caller's own is none
    got = of(host, mode="strict", more={"SSL_CERT_FILE": "/mine.pem", "PIP_CERT": ""}).variables()
    assert not set(got) & {*strict.ADDRESS, "SSL_CERT_FILE", "PIP_CERT"} and got["CURL_CA_BUNDLE"] == str(host / "system.crt") and got["SSL_CERT_DIR"] == str(host)


def test_the_launch_binds_what_it_made_and_tells_the_keeper(tmp_path, monkeypatch):
    w = World(tmp_path)
    (tmp_path / "ca.pem").write_text(PEM % "proxy")
    (tmp_path / "system.crt").write_text(SYSTEM)
    monkeypatch.setattr(session, "BUNDLES", (str(tmp_path / "system.crt"),))
    status, got, args = w.ask(proxy=("proxy", "8890", "0", "0", "0", "1"), allow=["a.example"], ca=str(tmp_path / "ca.pem"))
    assert status == 0 and got["proxy"] == ["", "8890"] and got["ca"][0].startswith(str(tmp_path / "system.crt") + "\t")
    n = args.index(str(tmp_path / "session/ca-bundle.crt"))
    assert (args[n - 1], args[n + 1]) == ("--ro-bind-own", str(tmp_path / "system.crt")) and w.variables["HTTPS_PROXY"] == "http://%s:x@127.0.0.1:8890" % (tmp_path / "session/proxy.token").read_text().strip()
    assert (tmp_path / "session/git-push-refuse.txt").exists() and w.ask()[1]["proxy"] == []


# ---- a proxy of a profile's own ----

@pytest.fixture
def own(host):
    conf = host / "home/.config/agent-sandbox"
    (conf / "mitmproxy").mkdir(parents=True)
    (conf / "allowlist_addon.py").touch()
    (conf / "mitmproxy/mitmproxy-ca.pem").touch()
    (host / "mitmdump").touch(0o755)
    return lambda said=None, port="8888", **env: of(host, said, port=port, more={"AGENT_SANDBOX_MITMDUMP": str(host / "mitmdump"), **env}, self_contained=True)


def test_a_proxy_of_its_own_takes_the_accounts_port_or_the_next_that_is_free(host, own, monkeypatch):
    with socket.socket() as a:
        a.bind(("127.0.0.1", 0))
        a.listen()
        assert a.getsockname()[1] in session.listening()
    monkeypatch.setattr(session, "listening", lambda: {8888, 8889})
    said = []
    s = own(said)
    assert (s.program, s.port) == (str(host / "mitmdump"), "8890") and said[0] == (True, "pr: proxy of its own at 127.0.0.1:8890 (the account's port, 8888, is in use)")
    said = []
    assert own(said, port="9000").port == "9000" and said[0] == (True, "pr: proxy of its own at 127.0.0.1:9000")
    monkeypatch.setattr(session, "listening", lambda: {65535})
    with pytest.raises(Refused) as e:
        own(port="65535")
    assert e.value.messages == ("profile 'pr' runs a proxy of its own, and no port above 65535 is free for it",)


@pytest.mark.parametrize("lacks, says", [("mitmproxy/mitmproxy-ca.pem", "%s/mitmproxy/mitmproxy-ca.pem, the link to the proxy's CA, is missing or leads nowhere: run install.sh"), ("allowlist_addon.py", "its addon %s/allowlist_addon.py is missing: run install.sh")])
def test_a_proxy_of_its_own_lacks_what_it_needs(host, own, lacks, says):
    conf = host / "home/.config/agent-sandbox"
    (conf / lacks).unlink()
    with pytest.raises(Refused) as e:
        own()
    assert e.value.messages == ("profile 'pr' runs a proxy of its own, and " + says % conf,)


def test_a_proxy_of_its_own_has_no_program(host, own):
    for more, says in (({"AGENT_SANDBOX_MITMDUMP": "/none"}, "AGENT_SANDBOX_MITMDUMP=/none is not an executable file"), ({"AGENT_SANDBOX_MITMDUMP": "", "AGENT_SANDBOX_HOME": str(host)}, "there is no mitmdump in %s/proxy-env: run install.sh, which builds it, or set AGENT_SANDBOX_MITMDUMP" % host)):
        with pytest.raises(Refused) as e:
            own(**more)
        assert e.value.messages == ("profile 'pr' runs a proxy of its own, and " + says,)
    (host / "proxy-env/bin").mkdir(parents=True)
    (host / "proxy-env/bin/mitmdump").touch(0o755)
    assert own(AGENT_SANDBOX_MITMDUMP="", AGENT_SANDBOX_HOME=str(host)).program == str(host / "proxy-env/bin/mitmdump")
