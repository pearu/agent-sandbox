"""What becomes bwrap (#504, Stage 5a): it opens what the launch judged, and hands bwrap the openings.

    start.py BWRAP WORDS HOME -- COMMAND...

A path that was judged is followed again by whoever is handed it, and may lead elsewhere by then. So the package says in bwrap's words, in the file WORDS, which sources it judged, by options of its own; each is opened part
by part through no link (core/opened.py), and bwrap binds the opening. An option of these that nobody turned stops bwrap, which does not know it. WORDS is taken away, and bwrap, which is pid 1 in the sandbox, has its words by a
descriptor, of a file beside it that has no name.

It is started by its path, in the place of bwrap, and has nothing of the package's but that one file. Under `strict` the program in the namespace becomes it (strict.py)."""

from __future__ import annotations

import os
import sys

WAIT = "--block-pipe"  # its argument is made a named pipe, and bwrap starts the command once something is written there (layers.py)
FILTER = "--seccomp-file"  # its argument is read by bwrap as the filter of system calls
JUDGED, OWN = "judged", "own"  # a source of the user's; and a store or a directory of asb's, or what is below a store (core/opened.py's asbs)


def ours() -> set[str]:
    """Every word that this program takes for its own; a path from the root follows it."""
    return {WAIT, FILTER, *options()}


def options() -> dict[str, tuple[str, str]]:
    """Each option that stands for one of bwrap's by a descriptor."""
    return {"--%sbind-%s" % (ro, what): ("--%sbind-fd" % ro, what) for ro in ("", "ro-") for what in (JUDGED, OWN)}


def main(argv: list[str], more: tuple[str, ...] = ()) -> None:
    """MORE: words of bwrap's that come behind those of the file."""
    bwrap, file, home, dashes, *command = argv
    sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core")]
    from opened import IsLink, asbs, opened  # type: ignore[import-not-found]  # core/opened.py, alone

    with open(file, "rb") as fh:
        words = [*(os.fsdecode(w) for w in fh.read().split(b"\0")[:-1]), *more]
    os.unlink(file)
    judged, own, out = options(), ours(), []
    for n, w in enumerate(words):
        if w in own and not "".join(words[n + 1:n + 2]).startswith("/"):  # what the package writes is a path from the root
            sys.exit("agent-sandbox: bwrap is to have the value %s, a word that asb keeps for itself there. Give it another value. Refusing to launch" % w)
        if w == WAIT:
            os.mkfifo(words[n + 1], 0o600)  # open for both below, so that it never ends: bwrap waits for a word
            pipe = os.open(words[n + 1], os.O_RDWR)
            os.set_inheritable(pipe, True)
            words[n + 1] = str(pipe)
            out.append("--block-fd")
            continue
        if w not in own:
            out.append(w)
            continue
        path = words[n + 1]
        try:
            fd = os.open(path, os.O_RDONLY) if w == FILTER else opened(path, (home, *([asbs(path)] if judged[w][1] == OWN else [])))
        except IsLink as e:
            sys.exit("agent-sandbox: connect: %s became a symbolic link while this launch looked at it%s. Refusing to launch" % (_shown(e.at), "" if e.at == path else ", on the way of " + _shown(path)))
        except OSError as e:
            sys.exit("agent-sandbox: connect: %s could not be opened: %s. Refusing to launch" % (_shown(path), e.strerror))
        if fd is None:
            sys.exit("agent-sandbox: connect: %s is gone since this launch looked at it. Refusing to launch" % _shown(path))
        os.set_inheritable(fd, True)
        words[n + 1] = str(fd)
        out.append("--seccomp" if w == FILTER else judged[w][0])
    try:
        said = os.open(os.path.dirname(file), os.O_TMPFILE | os.O_RDWR, 0o600)
        with open(said, "wb", closefd=False) as fh:
            fh.write(b"".join(os.fsencode(w) + b"\0" for w in out))
    except OSError as e:
        sys.exit("agent-sandbox: what bwrap is told could not be written to a file with no name in %s: %s. Refusing to launch" % (_shown(os.path.dirname(file)), e.strerror))
    os.lseek(said, 0, os.SEEK_SET)
    os.set_inheritable(said, True)
    os.execve(bwrap, [bwrap, "--args", str(said), dashes, *command], {})


def _shown(path: str) -> str:
    """PATH with nothing that acts on a terminal."""
    return "".join(c if c.isprintable() else "?" for c in path)


if __name__ == "__main__":
    main(sys.argv[1:])
