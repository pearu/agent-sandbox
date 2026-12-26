"""Generated profiles' files, and cases of a role's agent, for test_contract.py and
test_agent.py (#504, Stage 4b): lines drawn from every construct a contract reads, with a wrong
form of each, and the line's forms with the globs, names and paths they take or refuse. A fixed
seed: a failure is found again by its name.

What bash and Python read otherwise (named in those tests) is kept out, so that every other
difference is a failure."""

import random

AGENT = """command = foo|command =|command = /x/y z|verbs = a b|verbs = c|verbs-observe = a|daemon = d run|status = s|serve-new = -p {id}
serve-resume = -r {id} x|clear = /clear|clear =|resume = --continue|resume = x|login = auth login|login =|login = x|account-paths = a b|account-paths = c
account-expiry = f a.b|account-expiry = f|account-expiry = f a b|login-renew = /login now|login-renew = a\tb|login-renew =|install = file|install = tar a/b
install = tar /a|install = tar a/../b|install = tar a//b|install = tar .a|install = zip x|install =|install = file x|hide = a b|hide = c|visible = v|frob = 1
  verbs   =  q   r  |notakey|= x|ver bs = z""".replace("\n", "|").split("|")
BASES = ["base = ~/.x"] * 12 + ["base = /srv//a/./b/../c/", "base = //srv/a", "base = ///srv", "base = ~", "base = /", "base = rel/x", "base = ~/.ssh", "base = ~x", "base = /home", "base =", ""]
BASE_ENVS = ["base-env = T103_BASE", "base-env = T103_BASE", "base-env = T103_NONE", "base-env = 1x", "base-env ="]
MOVED = [None, None, "/moved/x/../y", "~/z", "rel", "", "//two", "/home/u"]
ENV = ["A B  C", "FOO = bar", "FOO = ~/x", "FOO = ~", "FOO = ~x", "FOO = {base}/x", "FOO = {profile}/y", "FOO = {slug}", "FOO = a{base}b{slug}c", "-NO", "FOO =", "FOO = {slug:/a/b}",
       "FOO = {slug:~/q}{slug}", "FOO = {Nope}", "FOO = a=b"]
BAD_ENV = ["FOO = {nope}", "FOO = {slug:rel}", "FOO = {slug:}", "FOO = {base}{slug:rel}{nope}", "1x = 2", "-1x"]
PATHS = ["{base}/a", "{base}/a/", "{base}/b/../c/", "~/x/", "~/.config/gh/", "/abs//p", "/abs/p//", "{base}/p/{slug}/", "{base}/p/{slug}/m/", "{profile}/t", "{base}/{slug:/w/x/..}/../q/", "{base}/s p ace"]
BAD_PATHS = ["rel/x", "~x/y", "{nope}/x", "{base}x{", "", "/", "{base}/{slug:rel}/x", "~"]
WORDS = ["outside:~/.o", "outside:/o/{slug}", "outside:~", "outside:{base}/o", "filter:_f", "filter:a:b", "start:{profile}/s.json", "start:{slug}", "start:~/x", "vendor:synced/", "vendor:v2/", "links:yes"]
BAD_WORDS = ["links:no", "links:", "outside:", "frob", "frob:x", "start:{nope}", "outside:{slug:x}", "filter:"]
CHANNEL = ["reach = context", "reach=searched -- a note, long", "reach = never  --", "reach = pointed--x", "create = yes", "create=yes", "env = GH_X", "login = hosts.yml -- not logged in: run `x`",
           "login = a  --  b -- c", "login = a --"]
BAD_CHANNEL = ["reach = often", "reach = context x", "create = no", "env = 1x", "env = A B", "login = x", "reach = Never"]
NAMES = ["one", "two", "gh-x"]
MODES = ["own", "seed-only", "copy", "copy-on-write", "read-only", "read-write"]
BAD_PRESETS = ["one", "one = rw", "one =", "nope = own", "o ne = own"]
HOSTS = ["a.example", ".b.example", "bad_host", "x..y", "A-1.example  # c", "-x.example", "x-", "a", "."]
REST = ["[net]\nmode = none", "[net]\nmode =", "[net]\ngit = fetch", "[connect]\none = own", "[connect:x]\none = own", "[share-memory]", "[share-memory]\n~/p", "[seccomp]\nmode = off",
        "[seccomp]\nmode =", "[sandbox]\nrole = r", "[sandbox]\npreset = shared", "[conda]\nname = e", "[conda]\nname = e\nprefix = /p", "[conda]\nprefix = /p", "[allow:x]\nno.example",
        "[env:x]\nZED = 1", "[env:x]\n1", "[allow:*]\nstar.example", "[agent:x]\nverbs = no", "[channel:Bad]\n/x", "[channel]\n/x", "[preset:none]\none = own", "[frob]\nx", "stray", "[briefing]\nmode = off",
        "[briefing:x]", "[overlay]\nmode = x", "[net:x]\nmode = none", "[gpu]\nmode = off", "[agent]\nresume = y", "[remote:h]\nhost = h"]
TABLE = ["1.2.3", "1.2.3 pinned", "2.0", "2.0 pinned", "1.x", "3.0-rc.1+b", "3.0-rc_1", "4 pinned # c", "# c", "", "5 old", "6 pinned x", "7+a pinned", "  8.1  ", "v9"]


def _some(rng, xs, k):
    return [rng.choice(xs) for _ in range(rng.randint(0, k))]


def _own(rng):
    bad = rng.random() < .4  # a refusal ends the file: in most there is none

    def or_bad(xs, ys, p=.3):
        return ys if bad and rng.random() < p else xs
    s = ["[agent]"] + _some(rng, AGENT, 7) + [rng.choice(BASES if bad else BASES[:15])] + _some(rng, BASE_ENVS if bad else BASE_ENVS[:3], 1)
    if rng.random() < .6:
        s += ["[env]"] + [rng.choice(or_bad(ENV, BAD_ENV)) for _ in range(rng.randint(0, 4))]
    for _ in range(rng.randint(0, 4)):
        s.append("[channel:%s]" % rng.choice(NAMES))
        for _ in range(rng.randint(0, 3)):
            if rng.random() < .3:
                s.append(rng.choice(or_bad(CHANNEL, BAD_CHANNEL)))
            else:
                words = [rng.choice(or_bad(WORDS, BAD_WORDS, .2)) for _ in range(rng.randint(0, 3))]
                s.append(rng.choice(or_bad(PATHS, BAD_PATHS, .2)) + (" = " + "  ".join(words) if words else rng.choice(["", " ="])))
    for _ in range(rng.randint(0, 2)):
        s.append("[preset:%s]" % rng.choice(["shared", "inherit", "isolated"]))
        s += [rng.choice(BAD_PRESETS) if bad and rng.random() < .2 else "%s = %s" % (rng.choice(NAMES), rng.choice(MODES)) for _ in range(rng.randint(0, 2))]
    if rng.random() < .5:
        s += ["[allow]"] + _some(rng, HOSTS, 4)
    if rng.random() < .4:
        s.append(rng.choice(REST))
    if rng.random() < .15:  # the sections in another order
        cut = rng.randrange(len(s))
        s = [x for x in s[cut:] if s[cut][:1] == "["] + (s[:cut] if s[cut][:1] == "[" else s)
    return "\n".join(s) + rng.choice(["\n", "", "\n\n"])


def profiles(n, seed=103):
    """N profiles, by name: (its file's text, its table's, what T103_BASE holds; None for none)."""
    rng = random.Random(seed)
    return {"p%d-%05d" % (seed, i): (_own(rng), "\n".join(_some(rng, TABLE, 6)) + rng.choice(["\n", ""]) if rng.random() < .7 else None, rng.choice(MOVED)) for i in range(n)}


ROLES = ["r", "s", "impl-1", "impl-2", "default", "x.y"]
GLOBS = ["r", "impl-*", "impl-1", "*", "[rs]", "x?y", "zz", "s", "*-1"]
LINES = ["command = claude", "command = /p/claude --x  y", "command = codex -m a", "command =", "account = work", "account = -", "account = spare", "account = a b", "accounts = work -", "accounts = a",
         "effort = high", "effort = -", "effort = huge", "effort = low medium", "auto-compact = on", "auto-compact = -", "auto-compact = idle-off", "context-plan = 50%", "context-plan = -",
         "context-rescue = 9", "context-rescue = -", "frob = 1"]
AGENTS = ["claude", "codex", "r=claude", "r=codex", "impl-*=claude", "impl-*=x", "*-1=x", "[rs]=claude", "[rs]=codex", "zz=claude", "/a=b/claude", "r=/p/claude", "impl-1=c", "=x", "r=", "a b", "", "x?y=q", "r=a=b", "r=a\tb"]
ACCOUNTS = ["work", "-", "spare", "r=work", "r=-", "r=spare", "impl-*=work", "impl-*=spare", "*-1=spare", "[rs]=work", "[rs]=-", "zz=work", "r=a b", "a/b=work", "", "-x", "=work", "x" * 201, "r=" + "x" * 200, "s=.a", "r=", "r=a=b"]


def cases(n, seed=103):
    """N project files, by name, and for each three cases: (file, role, one of several, forms)."""
    rng = random.Random(seed)
    files, out = {}, []
    for i in range(n):
        s = []
        for _ in range(rng.randint(0, 4)):
            s += [rng.choice(["[agent]", "[agent:%s]" % rng.choice(GLOBS)])] + _some(rng, LINES, 4)
        files["f%05d" % i] = "\n".join(s) + "\n"
        for _ in range(3):
            forms = ["--agent=" + x for x in _some(rng, AGENTS, 2)] + ["--account=" + x for x in _some(rng, ACCOUNTS, 2)]
            out.append(("f%05d" % i, rng.choice(ROLES), rng.random() < .3, forms))
    return files, out
