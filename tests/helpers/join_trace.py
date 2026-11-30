"""Run components/join.py as if its interpreter's directory vanished at the first setns.

    PYTHON -I join_trace.py LOG MODE JOIN [JOIN ARGS...]

asb's Python environment is never inside a sandbox (#504; in any preset but native, which
binds the host's $HOME whole), so after join.py's first
setns -- the moment a real join enters the sandbox's namespaces -- nothing more can be
imported from it: only what is already loaded, and the frozen and built-in modules (they
are in the interpreter's binary). tests/unit/join-imports.bats runs every ending of a join
through this, with no namespaces needed: the namespace calls are faked, and everything
else is real (the fork, the exec of the command, the signals).

At the first (fake) setns this runner takes the interpreter's directory away: sys.path is
emptied, so an import of a module not yet loaded fails as it would after a real setns.
From then on LOG gets a line for every import attempted, loaded or not:
`PID import NAME (hit|MISS)`, written with os.write so that the child's lines survive its
exec. The test then checks each name against join.py's own imports.

MODE: sim, or setns-fail-N (the Nth setns fails with EPERM, as join.py meets a refused
setns).

The runner imports nothing join.py does not import itself (os, sys, ctypes, fcntl), so
what is loaded at the setns is what a real join would have loaded.
"""

import builtins
import os
import sys

log_path, mode, join = sys.argv[1], sys.argv[2], sys.argv[3]
LOG = os.open(log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
armed = [False]


def note(line):
    os.write(LOG, f"{os.getpid()} {line}\n".encode())


def arm():
    if not armed[0]:
        armed[0] = True
        note("setns")
        sys.path[:] = []
        sys.path_importer_cache.clear()


real_import = builtins.__import__


def traced_import(name, globals=None, locals=None, fromlist=(), level=0):
    if armed[0]:
        full = name
        if level and globals and globals.get("__package__"):
            full = globals["__package__"] + "." + name
        note(f"import {full} ({'hit' if full in sys.modules else 'MISS'})")
    return real_import(name, globals, locals, fromlist, level)


builtins.__import__ = traced_import


def audit(event, args):
    # imports that do not go through builtins.__import__ (from C)
    if armed[0] and event == "import":
        note(f"import {args[0]} (MISS)")


sys.addaudithook(audit)

import ctypes  # noqa: E402 -- join.py imports both itself
import fcntl  # noqa: E402

real_cdll = ctypes.CDLL
fail_at = int(mode.rsplit("-", 1)[1]) if mode.startswith("setns-fail-") else 0
calls = [0]


class FakeLibc:
    """setns, unshare and mount succeed and do nothing; the Nth setns can fail."""

    def __init__(self, real):
        self._real = real

    def setns(self, fd, nstype):
        calls[0] += 1
        arm()
        if calls[0] == fail_at:
            ctypes.set_errno(1)  # EPERM
            return -1
        return 0

    def unshare(self, flags):
        return 0

    def mount(self, *a):
        return 0

    def prctl(self, option, *a):
        if option == 22:  # PR_SET_SECCOMP: the filter file is a dummy
            return 0
        return self._real.prctl(option, *a)

    def __getattr__(self, name):
        return getattr(self._real, name)


def fake_cdll(name, *a, **kw):
    lib = real_cdll(name, *a, **kw)
    return FakeLibc(lib) if name is None else lib


ctypes.CDLL = fake_cdll

# Where the test runs may itself be a sandbox, whose own user namespace join.py would
# take for the host's: the runner's own user namespace gets another identity, so the
# target counts as "inside".
real_open, real_readlink = os.open, os.readlink
self_user = []


def fake_open(path, *a, **kw):
    fd = real_open(path, *a, **kw)
    if path == "/proc/self/ns/user":
        self_user.append(f"/proc/self/fd/{fd}")
    return fd


def fake_readlink(path, *a, **kw):
    if path in self_user:
        return "user:[the runner's own]"
    return real_readlink(path, *a, **kw)


os.open, os.readlink = fake_open, fake_readlink

# The namespaces' owners may not be asked for here (EPERM): every namespace counts as
# owned by the target's own user namespace, and the chain ends there.
real_ioctl = fcntl.ioctl
target = [a for a in sys.argv[4:] if a.isdigit()][0]


def fake_ioctl(fd, req, *a):
    if req == 0xB701:  # NS_GET_USERNS
        return real_open(f"/proc/{target}/ns/user", os.O_RDONLY)
    if req == 0xB702:  # NS_GET_PARENT
        raise OSError(1, "Operation not permitted")
    return real_ioctl(fd, req, *a)


fcntl.ioctl = fake_ioctl

sys.argv = [join] + sys.argv[4:]
with open(join) as fh:
    code = compile(fh.read(), join, "exec")
exec(code, {"__name__": "__main__", "__file__": join, "__builtins__": builtins})
