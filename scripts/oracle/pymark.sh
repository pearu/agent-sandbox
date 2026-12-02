#!/bin/sh
# AGENT_SANDBOX_TEST_PYTHON for the oracle: run the engine's Python as _as_python does
# (isolated), and note each run and its status.
mark="$1" py="$2"
shift 2
"$py" -I "$@"
rc=$?
printf '%s\t%s\n' "$rc" "$*" >>"$mark"
exit "$rc"
