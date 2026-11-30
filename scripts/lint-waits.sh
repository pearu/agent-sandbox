#!/usr/bin/env bash
# scripts/lint-waits.sh [FILE...] -- the fixed waits in the tests (#502): print each as
# FILE:LINE: TEXT, and exit 1 if there is one. Default FILEs: the shell, bats and Python
# files under tests/. scripts/check.sh runs it.
#
# A test waits for the event, never for a time (CONTRIBUTING.md). Refused:
# - a `sleep` with a number, `sleep 0.2` (Python's time.sleep(0.2) too);
# - a count-poll, `for ((...))` whose body sleeps: a deadline that is a count of sleeps,
#   which a loaded host stretches and an idle one cuts short.
# A line that says why it may wait is passed: `# wait-ok: REASON` on the line itself (on
# a loop, on its `for` line or on its sleep's). The helpers in tests/helpers/common.bash
# (wait_until, quiet_for, within, scaled) are the way to wait.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
if (($# == 0)); then
  mapfile -t files < <(find tests -type f \( -name '*.bats' -o -name '*.bash' -o -name '*.sh' -o -name '*.py' \) | sort)
  set -- "${files[@]}"
fi
awk '
  function report(n, text) { printf "%s:%d: %s\n", FILENAME, n, text; bad = 1 }
  FNR == 1 { loop = 0 }
  {
    ok = ($0 ~ /# wait-ok: [^ ]/)
    # a sleep with a number (shell or Python), not in a comment
    code = $0
    sub(/(^|[ \t])#.*/, "", code)
    if (!ok && code ~ /(^|[^[:alnum:]_-])sleep[ \t(]+(--[ \t]+)?["\047]?[.0-9]/) report(FNR, $0)
    # a count-poll: for ((...)) whose body sleeps, up to its done
    if (code ~ /for \(\(/) { loop = FNR; looptext = $0; loopok = ok; sleeps = 0 }
    if (loop && code ~ /(^|[^[:alnum:]_-])sleep[ \t(]/) { sleeps = 1; if (ok) loopok = 1 }
    if (loop && code ~ /(^|[;[:space:]])done([;[:space:]]|$)/) {
      if (sleeps && !loopok) report(loop, looptext)
      loop = 0
    }
  }
  END { exit bad }
' "$@" || {
  echo "lint-waits: a fixed wait in the tests, above: wait for the event with the helpers in tests/helpers/common.bash, or say why on the line (# wait-ok: REASON) -- CONTRIBUTING.md" >&2
  exit 1
}
