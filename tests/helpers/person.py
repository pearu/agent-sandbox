#!/usr/bin/env python3
"""person.py ANSWERS CMD... -- CMD with a terminal on its stdin, stdout and stderr, at which somebody types ANSWERS, `\\n` for each line's end, and then nothing but
end-of-file. What it says goes to stdout, as it said it; its status is this one's. For a question that asb puts to a person alone, and to no pipe."""

import os
import pty
import sys
import termios


def main(answers, *cmd):
    typed = os.fsencode(answers.replace("\\n", "\n")) + b"\x04" * 40
    pid, fd = pty.fork()
    if not pid:
        os.execvp(cmd[0], cmd)
    a = termios.tcgetattr(fd)
    a[1] &= ~termios.OPOST
    a[3] &= ~(termios.ECHO | termios.ECHOCTL)
    termios.tcsetattr(fd, termios.TCSANOW, a)
    os.write(fd, typed)
    while True:
        try:
            b = os.read(fd, 1 << 16)
        except OSError:  # the other end is closed
            break
        if not b:
            break
        sys.stdout.buffer.write(b)
        sys.stdout.flush()
    status = os.waitpid(pid, 0)[1]
    return os.waitstatus_to_exitcode(status) if os.WIFEXITED(status) else 128 + os.WTERMSIG(status)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
