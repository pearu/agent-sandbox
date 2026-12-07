#!/usr/bin/env bash
# scripts/oracle/oracle.sh OLD NEW VERB OUT [BATS-FILE...] -- the oracle of a verb's move
# (#504, docs/engine-refactor.md): every invocation of VERB (an engine flag: --init) that
# the bats files run, run twice on the same state -- first with the engine of the tree OLD,
# then, the test's harness restored, with NEW's, whose result the test gets -- and the two
# compared whole: the status, stdout and stderr byte for byte, and the harness's tree after
# each (every path's kind, mode, content and link target, and whether a file there before
# was written in place or replaced). The bats files are NEW's (default: its
# tests/unit/init-*.bats). OUT, a new directory, gets the engine the tests use (bin/), the
# runs (log/), the TAP (tap) and the verdict (verdict). Exit 1 on a difference. With
# ORACLE_MEANING=1, .agent-sandbox is compared by its meaning, not its layout (compare.py).
#
# Run by hand at a verb's move (NEW the branch, OLD its base), and at any later change to
# the moved code (OLD the code before it). The tests that source the engine get NEW's; the
# ones that read the engine's own text (`$(dirname "$ENGINE")/agent-sandbox`) cannot pass
# under it, and run no VERB. The exceptions it applies are compare.py's.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
[[ $# -ge 4 ]] || {
  echo "usage: $0 OLD NEW VERB OUT [BATS-FILE...]" >&2
  exit 2
}
old="$(cd -- "$1" && pwd -P)" new="$(cd -- "$2" && pwd -P)" verb="$3" out="$4"
shift 4
[[ -x "$old/agent-sandbox" && -x "$new/agent-sandbox" ]] || {
  echo "oracle: OLD and NEW are trees with an engine (agent-sandbox) each" >&2
  exit 2
}
[[ ! -e "$out" ]] || {
  echo "oracle: $out exists: give a new directory" >&2
  exit 2
}
mkdir -p "$out/bin" "$out/log"
out="$(cd -- "$out" && pwd -P)"
py="$(command -v python3)"
q() { printf '%q' "$1"; }
sed -e "s|@OLD@|$(q "$old/agent-sandbox")|" -e "s|@NEW@|$(q "$new/agent-sandbox")|" -e "s|@VERB@|$(q "$verb")|" \
  -e "s|@LOG@|$(q "$out/log")|" -e "s|@PY@|$(q "$py")|" -e "s|@TOOLS@|$(q "$here")|" \
  "$here/wrapper.sh.in" >"$out/bin/agent-sandbox"
chmod +x "$out/bin/agent-sandbox"
# the tests read beside $ENGINE (models/, docs/, ...): NEW's tree, by links
for f in "$new"/* "$new"/.[!.]*; do
  [[ -e "$f" && "${f##*/}" != agent-sandbox && "${f##*/}" != .git ]] || continue
  ln -s "$f" "$out/bin/${f##*/}"
done
(($#)) || set -- "$new"/tests/unit/init-*.bats
rc=0
(cd "$new" && AGENT_SANDBOX_TEST_ENGINE="$out/bin/agent-sandbox" bats --tap --jobs "${ORACLE_JOBS:-8}" "$@" >"$out/tap" 2>&1) || :
"$py" -I "$here/compare.py" ${ORACLE_MEANING:+--dotfile-meaning} "$out/log" "$old/agent-sandbox" "$new/agent-sandbox" "$out/tap" >"$out/verdict" || rc=$?
tail -n 1 "$out/verdict"
grep '^not ok' "$out/tap" || :
exit "$rc"
