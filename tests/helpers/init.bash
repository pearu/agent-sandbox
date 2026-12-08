# shellcheck shell=bash
# The helpers several of tests/unit/init-*.bats use (asb --init; they were one file,
# init.bats). Each file loads this at its top level; its setup makes the harness ($H,
# $PROJ) these use.
# shellcheck disable=SC2034 # what sandbox_base sets (ROOT, PDIR) is read by the suites

# has_section HEADER FILE -- FILE has a line that starts with HEADER (a comment may follow).
has_section() { grep -F -- "$1" "$2" | grep -q "^$(printf '%s' "$1" | sed 's/[][*.]/\\&/g')"; }

# T83: --init writes .agent-sandbox in its own layout (core/document.py's writer: a
# section's lines indented by a tab, an @owner line after each header it adds, a blank line
# between sections), so a test asks for an item, or compares two files by what they say,
# not by where a line stands.
# dot_view FILE -- FILE's lines as the parser reads them: no blank line, no @owner line, the
# blanks at each line's edges and a CR at its end gone; the comments kept.
dot_view() {
  awk '{ sub(/\r$/, ""); gsub(/^[ \t\v\f]+|[ \t\v\f]+$/, "") }
    $0 == "" || $0 ~ /^@[ \t]*owner([ \t]*=.*)?$/ { next } { print }' "$1"
}
# dot_items FILE -- each item of FILE as the parser reads it, `[SECTION] ITEM`, sorted: two
# files with the same sections and items in other places compare equal (T83(b))
dot_items() {
  dot_view "$1" | awk '/^#/ { next } /^\[.*\]/ { s = $0; sub(/[ \t]*#.*/, "", s); next } { x = $0; sub(/[ \t]*#.*/, "", x); print s " " x }' | LC_ALL=C sort
}
# dot_equal A B -- do the files A and B say the same, whatever their layout? (the diff shown)
dot_equal() { diff <(dot_view "$1") <(dot_view "$2"); }
# has_item SECTION ITEM FILE -- has FILE's section [SECTION] (its name, its blanks gone) the
# item ITEM, as the parser reads it (no comment, no blanks around)?
has_item() {
  awk -v ws="$1" -v wi="$2" '
    function norm(x) { sub(/#.*/, "", x); gsub(/^[ \t\r\v\f]+|[ \t\r\v\f]+$/, "", x); return x }
    BEGIN { wi = norm(wi) }
    { x = norm($0) }
    x ~ /^\[.*\]$/ { s = substr(x, 2, length(x) - 2); gsub(/[ \t\r\v\f]/, "", s); next }
    x != "" && s == ws && x == wi { found = 1 }
    END { exit !found }' "$3"
}

# init [VAR=value ...] -- ARGS: `asb --init ARGS` from the project, in a clean environment.
init() {
  local -a envs=()
  while [[ $# -gt 0 && "$1" != -- ]]; do
    envs+=("$1")
    shift
  done
  shift
  engine_cmd
  run bash -c 'proj="$1" home="$2" path="$3" n="$4"; shift 4; eng=("${@:1:n}"); shift "$n"; n="$1"; shift; envs=("${@:1:n}"); shift "$n"
    cd "$proj" && env -i HOME="$home" PATH="$path" "${envs[@]}" "${eng[@]}" --init "$@" 2>&1 </dev/null' \
    _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${#ENGINE_CMD[@]}" "${ENGINE_CMD[@]}" "${#envs[@]}" ${envs[@]+"${envs[@]}"} "$@"
}

# The sandbox base (`[conda] base = sandbox`): no conda on the host, a stub micromamba
# that clones as conda-stub does. ROOT is the conda root, PDIR this project's directory
# name there (the state directory's slug).
sandbox_base() {
  ROOT="$H/home/.local/share/agent-sandbox/conda" PDIR="$(project_env_dir "$PROJ")"
  local mm="$H/home/.local/share/agent-sandbox/micromamba/bin"
  printf '#!/bin/sh\nexit 1\n' >"$H/bin/conda" && printf '#!/bin/sh\nexit 1\n' >"$H/bin/mamba"
  chmod +x "$H/bin/conda" "$H/bin/mamba"
  mkdir -p "$mm" "$ROOT"
  cp "$H/bin/conda-stub" "$mm/micromamba"
}

# no_record FILE -- FILE without --no-env's record (T77: the empty line, the comment,
# `[conda]` and `prefix = -` --init wrote), as a later --env leaves it: a file to compare
# the environment's own lines with.
no_record() {
  sed -z 's/\n\n# the project.s environment: none ([^\n]*\n\[conda\]\n\t\?prefix = -\n/\n/' "$1" # T83: the item indented
}

# tree_of DIR -- every path under DIR but .git/, with a link's target and a file's hash: two
# runs compare equal when nothing under DIR was written.
tree_of() {
  (cd "$1" && find . -path ./.git -prune -o -print | LC_ALL=C sort | while IFS= read -r f; do
    if [[ -L "$f" ]]; then
      printf '%s -> %s\n' "$f" "$(readlink "$f")"
    elif [[ -f "$f" ]]; then
      printf '%s %s\n' "$f" "$(sha256sum <"$f" | cut -c1-16)"
    else
      printf '%s/\n' "$f"
    fi
  done)
}

# section HEADER FILE -- the lines of every section FILE has under HEADER.
# (T83: read through dot_view, --init's layout aside)
section() { dot_view "$2" | awk -v h="$1" '$1 == h { on = 1; next } /^(# )?\[/ { on = 0 } on'; }
# check ROLE -- `asb --check --role ROLE` from the project.
check() {
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" MAMBA_ROOT_PREFIX="$4" "${@:5}" --profile claude --check --role "$0" 2>&1 </dev/null' \
    "$1" "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$H/conda" "${ENGINE_CMD[@]}"
}
approve() {
  engine_cmd
  run bash -c 'cd "$1" && printf "y\nn\n" | env -i HOME="$2" PATH="$3" "${@:4}" --trust 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
}

# shared_env NAME -- a built env under $H/conda/envs/NAME whose editable installs import from
# $H/src/torch (direct_url.json, pip install -e) and $H/src/vision (an .egg-link, setup.py
# develop); a .pth line inside the env itself is not a source.
shared_env() {
  local ep="$H/conda/envs/$1" sp
  sp="$ep/lib/python3.12/site-packages"
  mkdir -p "$ep/conda-meta" "$sp/torch-2.15.dist-info" "$sp/extra" "$H/src/torch" "$H/src/vision"
  printf '{"url": "file://%s/src/torch", "dir_info": {"editable": true}}\n' "$H" >"$sp/torch-2.15.dist-info/direct_url.json"
  printf '%s/src/vision\n.\n' "$H" >"$sp/torchvision.egg-link"
  printf '%s\n' "$sp/extra" >"$sp/extra.pth"
}

# snap NAME -- every file of .agent-sandbox and .asb/ but the clones, with its hash, and
# the dot-file's inode: what a refused --init leaves as it was
snap() {
  (cd "$PROJ" && find .agent-sandbox .asb -path .asb/impl -prune -o -path .asb/git -prune -o -type f -print0 \
    | sort -z | xargs -0 sha256sum && stat -c %i .agent-sandbox) >"$H/snap.$1"
}
