#!/usr/bin/env bats
# tests/pins.tsv (#504) is whole: every engine function a test uses by name has its row,
# and every row still names a use. scripts/pins-used.py finds the uses; its own rules are
# tested here on a toy engine and toy test files: what is a use (a call after sourcing the
# engine, a replacement, a read of its text or of its source, an xtrace read) and what is
# not (a comment, a test's title, a word in a file that never sources the engine).

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  U="$REPO_ROOT/scripts/pins-used.py"
  T="$BATS_TEST_TMPDIR"
}

# toy -- a toy engine and a tests/ tree under $T, with no test files yet
toy() {
  printf '#!/usr/bin/env bash\n_toy_one() { :; }\n_toy_two() { :; }\n_toy_three() { :; }\n' >"$T/engine"
  mkdir -p "$T/tests/unit"
}

# fixture FILE -- a test file under $T/tests/unit from stdin, AT_TEST written as @test (a
# literal @test line here would be read by bats as one of this file's own tests)
fixture() {
  sed 's/^AT_TEST /@test /' >"$T/tests/unit/$1"
}

used() {
  run python3 "$U" --engine "$T/engine" --tests "$T/tests"
}

@test "pins-table: every use a test makes of an engine function by name has its row in tests/pins.tsv" {
  python3 "$U" | cut -f1,2 | LC_ALL=C sort -u >"$T/used"
  grep -v '^#' "$REPO_ROOT/tests/pins.tsv" | cut -f1,2 | LC_ALL=C sort -u >"$T/rows"
  run env LC_ALL=C comm -23 "$T/used" "$T/rows"
  [ "$status" -eq 0 ]
  [ -z "$output" ] # the uses with no row, if any: add them to tests/pins.tsv
}

@test "pins-table: every row of tests/pins.tsv names a use that is still there" {
  python3 "$U" | cut -f1,2 | LC_ALL=C sort -u >"$T/used"
  grep -v '^#' "$REPO_ROOT/tests/pins.tsv" | cut -f1,2 | LC_ALL=C sort -u >"$T/rows"
  run env LC_ALL=C comm -13 "$T/used" "$T/rows"
  [ -z "$output" ] # the rows no test uses any more: remove them from tests/pins.tsv
}

@test "pins-table: every row has its nine columns, and a kind, a stage and a route of the table's" {
  run awk -F'\t' '!/^#/ && (NF != 9 ||
    $5 !~ /^(pure logic|binds and pins|process machinery|leaf|entry)$/ ||
    $7 !~ /^(1|3a|3b|3c|3d|4|5a|5b|6|last)$/ ||
    $8 !~ /^(stays|Python at once|drive asb|leaf, until the last stage)$/)' "$REPO_ROOT/tests/pins.tsv"
  [ -z "$output" ]
}

@test "pins-used: a call after source_engine, counted by the tests that reach it through a helper" {
  toy
  fixture a.bats <<'EOF'
setup() {
  source_engine
}
helper() {
  _toy_one x
}
AT_TEST "first" {
  helper
}
AT_TEST "second" {
  :
}
EOF
  used
  [ "$output" = $'_toy_one\ttests/unit/a.bats\t1\tcall' ]
}

@test "pins-used: a name in setup counts for every test; bash -c sourcing the engine as \$1 counts as sourcing" {
  toy
  fixture b.bats <<'EOF'
setup() {
  X="$(bash -c 'source "$1"; _toy_two' _ "$ENGINE")"
}
AT_TEST "first" {
  :
}
AT_TEST "second" {
  :
}
EOF
  used
  [ "$output" = $'_toy_two\ttests/unit/b.bats\t2\tcall' ]
}

@test "pins-used: a replacement, a declare -f, a grep of the engine and an xtrace read are each a use, by kind" {
  toy
  fixture c.bats <<'EOF'
AT_TEST "kinds" {
  cd "$1" && source "$2" && _toy_one() { return 0; } && true
  eval "_x() $(declare -f _toy_two | tail -n +2)"
  grep -c '_toy_three' "$ENGINE"
}
AT_TEST "trace" {
  grep -c '^+* _toy_three$' "$H/xtrace"
}
EOF
  used
  [ "${lines[0]}" = $'_toy_one\ttests/unit/c.bats\t1\tdefine' ]
  [ "${lines[1]}" = $'_toy_three\ttests/unit/c.bats\t2\tsource,trace' ]
  [ "${lines[2]}" = $'_toy_two\ttests/unit/c.bats\t1\ttext' ]
}

@test "pins-used: a comment, a test's title and a word in a file that never sources the engine are no use" {
  toy
  fixture d.bats <<'EOF'
# _toy_one is mentioned here
AT_TEST "_toy_two: the title names it" {
  run asb x # as _toy_three does
  [[ "$output" == *"_toy_one"* ]]
}
EOF
  used
  [ -z "$output" ]
}

@test "pins-used: a test registered with bats_test_function is counted as a test" {
  toy
  fixture e.bats <<'EOF'
source_engine
body() {
  _toy_one
}
bats_test_function --description "registered" -- body
EOF
  used
  [ "$output" = $'_toy_one\ttests/unit/e.bats\t1\tcall' ]
}

@test "pins-table: every row of tests/mechanism-pins.tsv names a test of its file, by its title as written" {
  cd "$REPO_ROOT"
  # shellcheck disable=SC2016 # the script's own $1
  run python3 -c '
import sys
for line in open(sys.argv[1]):
    if line.startswith("#") or not line.strip():
        continue
    f, t = line.split("\t")[:2]
    src = open(f).read()
    if t != "(every test)" and not any(s in src for s in (f"@test \"{t}\"", f"@test '"'"'{t}'"'"'", f"--description \"{t}\"", f"def {t}(")):
        print(f"{f}: no test {t!r}")
' "$REPO_ROOT/tests/mechanism-pins.tsv"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "pins-used: the engine sourced single-quoted inside bash -c, or as a copy, counts as sourcing" {
  toy
  fixture f.bats <<'EOF2'
AT_TEST "quoted" {
  run bash -c "source '$ENGINE'; _toy_one"
}
AT_TEST "copy" {
  cp "$ENGINE" engine-copy
  run bash -c 'source ./engine-copy; _toy_two'
}
EOF2
  used
  [ "${lines[0]}" = $'_toy_one\ttests/unit/f.bats\t1\tcall' ]
  [ "${lines[1]}" = $'_toy_two\ttests/unit/f.bats\t1\tcall' ]
}
