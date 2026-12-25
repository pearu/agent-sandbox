"""Generated .agent-sandbox files for test_policy.py (#504, Stage 4a): lines drawn from the
grammar's sections and keys, from values each of its checks takes or refuses, and from
lines that are no section's. A fixed seed: a failure is found again by its file's name.

The named differences between bash's reader and Python's (test_policy.py) are kept out, so
that every other difference is a failure: no wide blank, no letter that is not ASCII in a
name, no extended role glob."""

import random

ROLE_SECTIONS = "sandbox connect allow deny env conda net gpu ssh permissions briefing serve agent".split()
SECTIONS = ROLE_SECTIONS + "share-memory seccomp overlay remote channel preset claude sshd proxy-ca profile-dir session-base foo -skip-".split() + [""]
SUFFIXES = [":p", ":*", ":impl-*", ":", ":[a-i]*", ":*-1", ":isolated", ":shared", ":a:b", ":x y", ":Q", ":host.1", ":ch", ":a/b"]
GLOBS = ["", "", "", ":p", ":impl-*", ":*-1", ":[a-i]*", ":*"]
KEYS = {
    "sandbox": "preset role", "conda": "name prefix write pkgs base",
    "net": "mode retrieve-only hosts git host-port agent-port", "gpu": "mode devices",
    "briefing": "mode file start context asking", "serve": "watch prompt",
    "agent": "command account accounts effort auto-compact context-plan context-rescue",
    "seccomp": "mode", "overlay": "mode", "env": "FOO _B 1A -X", "claude": "a b",
}
OTHER_KEYS = ["host", "zz", "FOO", "_B", "1A", "", "a b", "mo de", "@owner", "@data/"] + sorted({k for v in KEYS.values() for k in v.split()})
VALUES = ["", "-", "x", "on", "off", "public", "~", "~/x", "~x", "a b", "a  b\tc", "a\vb", "- x", "bad! ok", "a=b", "high", "50%",
          "/dev/nvidia0 /dev/../x /etc /dev/", "/dev/a/..", "/dev/a  /dev/b", "\u20ac", "n" * 200, "n" * 201, "x.y", "{role}.md", "\\",
          "*", "'q'", "a\rb", "x -  y"]
LINES = ["example.com", ".x.org", "-FOO", "- F OO", "-1x", "-", "A B", "A=1", "~/p", "~", "all", "Bash(git push:*)", "Bash(a = b)",
         "@owner = roles", "@ owner", "@owner", "@data/ = read-only", "@ownerx", "[x", "[x] y", "x]", "=", "= v", "k =", "\u00e9",
         "a\0b", "\u00a0x", "x\u202f", "\x85", "\x1cx", "x\x1f", "%s {value}"]
EDGES = ["", "", "", " ", "\t", "  ", "\v", "\f", "\r", "\x1f"]
NOT_UTF8 = [b"\xff", b"\x9b", b"\xc3x", b"\xc3", b"\xe6\xbc", b"\xf0\x9f\x98"]  # at a line's end, the last three cut short
COMMENTS = ["", "", "", "", "#", " # c", "#[allow]", "# \r"]


def _header(rng: random.Random) -> tuple[str, str]:
    if rng.random() < .7:
        name = rng.choice(ROLE_SECTIONS)
        return name, "[%s%s]" % (name, rng.choice(GLOBS))
    name = rng.choice(SECTIONS)
    named = name in ("remote", "channel", "preset")
    suffix = rng.choice(SUFFIXES) if rng.random() < (.8 if named else .3) else ""
    return name, "[%s%s%s%s]" % (rng.choice(EDGES[:6]), name, rng.choice(EDGES[:6]), suffix)


def one(rng: random.Random) -> bytes:
    out, name = [], ""
    for _ in range(rng.randrange(2, 30)):
        k = rng.random()
        if k < .2:
            name, x = _header(rng)
        elif k < .75 and name in KEYS:
            x = rng.choice(KEYS[name].split()) + rng.choice(EDGES[:6]) + "=" + rng.choice(EDGES[:6]) + rng.choice(VALUES)
        elif k < .82:
            x = rng.choice(OTHER_KEYS) + rng.choice(EDGES) + "=" + rng.choice(EDGES) + rng.choice(VALUES)
        elif k < .97:
            x = rng.choice(LINES)
        else:
            x = ""
        b = (rng.choice(EDGES) + x + rng.choice(EDGES) + rng.choice(COMMENTS)).encode()
        out.append(b + (rng.choice(NOT_UTF8) if rng.random() < .05 else b""))
    return rng.choice([b"\n", b"\n", b"\n", b"\r\n"]).join(out) + rng.choice([b"", b"\n", b"\n"])


def generated(n: int, seed: int = 95) -> dict[str, bytes]:
    """N files, by name."""
    rng = random.Random(seed)
    return {"generated-%d-%05d" % (seed, i): one(rng) for i in range(n)}
