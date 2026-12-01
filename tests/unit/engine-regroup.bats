#!/usr/bin/env bats
# The regroup of the engine by module (#504, Stage 2), and what keeps it: the proof that
# only the order changed (scripts/engine-regroup-check.py), on a toy engine regrouped
# right and on three wrong regroups (a line dropped, a line edited inside a function, two
# dependent glue blocks reordered); the module sections (engine-size.py --check-sections);
# and the engine's shellcheck ceiling (scripts/shellcheck-ceiling.py).

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  P="$REPO_ROOT/scripts/engine-regroup-check.py"
  T="$BATS_TEST_TMPDIR"
  # the toy engine as written: alpha's and beta's items interleaved; y reads x when sourced
  cat >"$T/old" <<'EOF'
#!/usr/bin/env bash
# the toy engine's header

# a1's header
a1() {
  echo a1
}

x=1

b1() {
  echo b1
}

y="$x"

b2() {
  echo b2
}

a2() {
  echo a2
  echo again
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  a1 "$@"
fi
EOF
  # regrouped: a section per module, alpha before beta, the dispatch last
  cat >"$T/new" <<'EOF'
#!/usr/bin/env bash
# the toy engine's header

# ===== MODULE cli =====
# The header and the dispatch.

# ===== MODULE alpha =====
# The a's.

# a1's header
a1() {
  echo a1
}

x=1

a2() {
  echo a2
  echo again
}

# ===== MODULE beta =====
# The b's.

b1() {
  echo b1
}

y="$x"

b2() {
  echo b2
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  a1 "$@"
fi
EOF
  cat >"$T/map.tsv" <<'EOF'
# item	module	lines	note
(header)	cli	9
a1	alpha	5
(after a1)	alpha	2
a2	alpha	5
(after a2)	beta	3
b1	beta	4
(after b1)	beta	2
b2	beta	4
(after b2)	cli	3
EOF
}

# edit FILE PYTHON -- FILE's lines as L, changed by PYTHON, written back
edit() {
  python3 -c 'import sys; f = sys.argv[1]; L = open(f).read().split("\n"); exec(sys.argv[2]); open(f, "w").write("\n".join(L))' "$1" "$2"
}

@test "engine-regroup-check: a regroup that only moves whole items and adds banners passes all four checks" {
  run python3 "$P" "$T/old" "$T/new"
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "functions: ok, 4 identical by declare -f; 4 top-level, each with its header comment, identical by text" ]
  [[ "${lines[1]}" == "state: ok, "*" variables (declare -p), set +o and shopt -p identical" ]]
  [ "${lines[2]}" = "lines: ok, 28 lines and 4 glue blocks the same multiset; NEW adds 9 lines, 3 banners" ]
  [ "${lines[3]}" = "  banner: NEW lines 4-6, module cli" ]
  [ "${lines[4]}" = "  banner: NEW lines 7-9, module alpha" ]
  [ "${lines[5]}" = "  banner: NEW lines 22-24, module beta" ]
  [ "${lines[6]}" = "dispatch: ok, 3 lines after the last function, byte-identical" ]
}

@test "engine-regroup-check: a line dropped from a function fails, naming the function and the line" {
  edit "$T/new" 'L.remove("  echo again")'
  run python3 "$P" "$T/old" "$T/new"
  [ "$status" -eq 1 ]
  [[ "$output" == *"functions: FAILED, 2 difference(s)"* ]]
  [[ "$output" == *"  declare -f a2: differs"* ]]
  [[ "$output" == *"  the text of a2: differs"* ]]
  [[ "$output" == *"lines: FAILED, 1 difference(s)"* ]]
  [[ "$output" == *"not in NEW: '  echo again'"* ]]
}

@test "engine-regroup-check: a line edited inside a function fails, a comment too, which declare -f cannot see" {
  edit "$T/new" 'L[L.index("  echo b1")] = "  echo B1"'
  run python3 "$P" "$T/old" "$T/new"
  [ "$status" -eq 1 ]
  [[ "$output" == *"  declare -f b1: differs"* ]]
  [[ "$output" == *"not in OLD: '  echo B1'"* ]]
  cp "$T/old" "$T/new2"
  edit "$T/new2" 'L[L.index("# a1'"'"'s header")] = "# a1'"'"'s header, edited"'
  run python3 "$P" "$T/old" "$T/new2"
  [ "$status" -eq 1 ]
  [[ "$output" == *"functions: FAILED, 1 difference(s)"* ]]
  [[ "$output" == *"  the text of a1: differs"* ]]
  [[ "$output" != *"declare -f a1"* ]]
}

@test "engine-regroup-check: two dependent glue blocks reordered (y reads x when sourced) fail the state check" {
  # beta's section before alpha's: y="$x" now runs before x=1
  # shellcheck disable=SC2016 # Python's text, with the engine's $ in it
  edit "$T/new" 'a = L.index("# ===== MODULE alpha ====="); b = L.index("# ===== MODULE beta ====="); d = L.index("if [[ \"${BASH_SOURCE[0]}\" == \"${0}\" ]]; then"); L[a:d] = L[b:d] + L[a:b]'
  run python3 "$P" "$T/old" "$T/new"
  [ "$status" -eq 1 ]
  [[ "$output" == *"functions: ok"* ]]
  [[ "$output" == *"state: FAILED"* ]]
  [[ "$output" == *'OLD only: declare -- y="1"'* ]]
  [[ "$output" == *'NEW only: declare -- y=""'* ]]
  [[ "$output" == *"lines: ok"* ]]
}

@test "engine-regroup-check: the dispatch moved, or changed, fails" {
  edit "$T/new" 'L[L.index("  a1 \"$@\"")] = "  a2 \"$@\""'
  run python3 "$P" "$T/old" "$T/new"
  [ "$status" -eq 1 ]
  [[ "$output" == *"dispatch: FAILED, 1 difference(s)"* ]]
}

@test "engine-size --check-sections: every item in its module's section passes" {
  run python3 "$REPO_ROOT/scripts/engine-size.py" --engine "$T/new" --map "$T/map.tsv" --check-map --check-sections
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "engine-size --check-sections: a function added in another module's section fails, naming it and where it sits" {
  edit "$T/new" 'i = L.index("b2() {"); L[i:i] = ["a3() {", "  echo a3", "}", ""]'
  printf 'a3\talpha\t4\n' >>"$T/map.tsv"
  run python3 "$REPO_ROOT/scripts/engine-size.py" --engine "$T/new" --map "$T/map.tsv" --check-map --check-sections
  [ "$status" -eq 1 ]
  [ "$output" = "engine line 31: a3 (alpha) sits in the beta section" ]
}

@test "engine-size --check-sections: a glue block in another section, a module with no banner, a banner after the dispatch" {
  # alpha's z=1, added after beta's banner, its row naming alpha
  edit "$T/new" 'L[L.index("b1() {"):L.index("b1() {")] = ["z=1", ""]'
  sed -i 's/^(after a2)\tbeta/(after a2)\talpha/' "$T/map.tsv"
  run python3 "$REPO_ROOT/scripts/engine-size.py" --engine "$T/new" --map "$T/map.tsv" --check-sections
  [ "$status" -eq 1 ]
  [ "$output" = "engine line 25: (after a2) (alpha) sits in the beta section" ]
  sed -i 's/^(after a2)\talpha/(after a2)\tbeta/' "$T/map.tsv"
  edit "$T/new" 'L.remove("# ===== MODULE beta =====")'
  run python3 "$REPO_ROOT/scripts/engine-size.py" --engine "$T/new" --map "$T/map.tsv" --check-sections
  [ "$status" -eq 1 ]
  [[ "$output" == *"module beta has no section banner"* ]]
  printf '\n# ===== MODULE gamma =====\n' >>"$T/new"
  run python3 "$REPO_ROOT/scripts/engine-size.py" --engine "$T/new" --map "$T/map.tsv" --check-sections
  [[ "$output" == *"a banner of gamma, a module no row names"* ]]
  [[ "$output" == *"a banner after the last function: the dispatch must end the file"* ]]
}

@test "engine-size --check-sections: the engine as written (before the regroup) fails; the repository's passes" {
  run python3 "$REPO_ROOT/scripts/engine-size.py" --engine "$T/old" --map "$T/map.tsv" --check-sections
  [ "$status" -eq 1 ]
  [[ "$output" == *"module alpha has no section banner"* ]]
  run python3 "$REPO_ROOT/scripts/engine-size.py" --check-map --check-sections
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# toy_ceiling -- a toy engine in $T/sc/engine with one recorded finding of a capped code
# (one()'s bare "$arr": SC2128), recorded in $T/sc/rec.tsv. The real engine's shellcheck
# takes about 9.5 GB and 24 s; scripts/check.sh runs it once, so these run on the toy.
toy_ceiling() {
  mkdir -p "$T/sc"
  cat >"$T/sc/engine" <<'EOF'
#!/usr/bin/env bash
one() {
  local -a arr=(a b)
  echo "$arr"
}
two() {
  echo two
}
EOF
  "$REPO_ROOT/scripts/shellcheck-ceiling.py" --engine "$T/sc/engine" --table "$T/sc/rec.tsv" --record >/dev/null
}

@test "shellcheck-ceiling: an engine at its record passes, and --record writes each finding by code, function, line and message" {
  command -v shellcheck >/dev/null || skip "no shellcheck"
  toy_ceiling
  # shellcheck disable=SC2016 # the record's text, $arr unexpanded
  [ "$(grep -v '^#' "$T/sc/rec.tsv")" = 'SC2128	one	echo "$arr"	Expanding an array without an index only gives the first element.' ]
  run "$REPO_ROOT/scripts/shellcheck-ceiling.py" --engine "$T/sc/engine" --table "$T/sc/rec.tsv"
  [ "$status" -eq 0 ]
  [[ "$output" == *"SC2128: 1 findings, ceiling 1"* ]]
  [[ "$output" != *"not in the record"* ]]
  run "$REPO_ROOT/scripts/shellcheck-ceiling.py" --codes
  [ "$output" = "SC2030,SC2031,SC2128,SC2178,SC2179" ]
}

@test "shellcheck-ceiling: a bare \$arr of an array added to a function goes over the ceiling, naming it" {
  command -v shellcheck >/dev/null || skip "no shellcheck"
  toy_ceiling
  # shellcheck disable=SC2016 # Python's text, with the mutant's $w
  edit "$T/sc/engine" 'i = L.index("  echo two"); L[i:i] = ["  local -a w=(x y)", "  echo \"$w\""]'
  run "$REPO_ROOT/scripts/shellcheck-ceiling.py" --engine "$T/sc/engine" --table "$T/sc/rec.tsv"
  [ "$status" -eq 1 ]
  [[ "$output" == *"SC2128: 2 findings, ceiling 1, 1 not in the record:"* ]]
  # shellcheck disable=SC2016 # the finding's text, $w unexpanded
  [[ "$output" == *'  two: echo "$w"'* ]]
}

@test "shellcheck-ceiling: a new finding fails even where a recorded one of its code has gone, the count unchanged" {
  command -v shellcheck >/dev/null || skip "no shellcheck"
  toy_ceiling
  # one's recorded finding made clean, and a new one in two: the count the same
  # shellcheck disable=SC2016 # Python's text, with the toy's $arr and $w
  edit "$T/sc/engine" 'L[L.index("  echo \"$arr\"")] = "  echo \"${arr[0]}\""; i = L.index("  echo two"); L[i:i] = ["  local -a w=(x y)", "  echo \"$w\""]'
  run "$REPO_ROOT/scripts/shellcheck-ceiling.py" --engine "$T/sc/engine" --table "$T/sc/rec.tsv"
  [ "$status" -eq 1 ]
  [[ "$output" == *"SC2128: 1 findings, ceiling 1, 1 not in the record:"* ]]
  # shellcheck disable=SC2016 # the finding's text, $w unexpanded
  [[ "$output" == *'  two: echo "$w"'* ]]
}

@test "shellcheck-ceiling: every row of the engine's record names a function of the engine and a line of it, with a capped code" {
  # no shellcheck here: scripts/check.sh runs the ceiling on the engine itself
  run python3 - "$REPO_ROOT" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1] + "/scripts")
from engine_parse import parse, read_lines
lines = read_lines(sys.argv[1] + "/agent-sandbox")
funcs = {f.name: [x.strip() for x in lines[f.head - 1:f.end]] for f in parse(lines)}
codes = {"SC2030", "SC2031", "SC2128", "SC2178", "SC2179"}
bad = []
for row in open(sys.argv[1] + "/scripts/shellcheck-ceiling.tsv"):
    if row.startswith("#"):
        continue
    code, func, text, msg = row.rstrip("\n").split("\t")
    if code not in codes or text not in funcs.get(func, []) or not msg:
        bad.append(row.strip())
print("\n".join(bad))
EOF
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}
