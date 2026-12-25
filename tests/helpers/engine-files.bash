# shellcheck shell=bash
# The files the engine is with: a copy of them for a test that edits the engine, and the
# grammar a .agent-sandbox is read by. Sourced by common.bash, which sets ENGINE.

# engine_copy DIR -- a copy of the engine at DIR/agent-sandbox, for a test that edits it,
# beside copies of what it reads next to itself.
engine_copy() {
  local d f
  d="$(dirname "$ENGINE")"
  mkdir -p "$1"
  cp -rL "$d/profiles" "$d/components" "$d/models" "$d/agent_sandbox" "$1/"
  for f in VERSION agent-sandbox; do [ ! -f "$d/$f" ] || cp "$d/$f" "$1/"; done
  cp "$ENGINE" "$1/agent-sandbox"
}

# dotfile_grammar -- the sections a .agent-sandbox takes and the keys of those that are
# `key = value` lines, SECTION<TAB>KEY each (KEY empty: a section of plain lines), from the
# table the file is read by (agent_sandbox/core/policy.py).
dotfile_grammar() {
  python3 -I -c 'if 1:
    import sys
    sys.path.insert(0, sys.argv[1])
    from agent_sandbox.core import policy
    for name, g in policy.SECTIONS.items():
        for key in g.keys if g.split is policy._pair else [""]:
            print(name, key, sep="\t")' "$(dirname "$ENGINE")"
}
