#!/usr/bin/env bats
# scripts/func-coverage.py (#504), the program's coverage gate, on a toy engine and canned
# kcov reports: each function's lines, the lines kcov counts and those run; the gate
# failing on every way a line can lose its coverage, and only then; and
# scripts/coverage.sh's kcov parser: its basic one by default, COVERAGE_KCOV_PARSER=kcov
# for kcov's own.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  F="$REPO_ROOT/scripts/func-coverage.py"
  T="$BATS_TEST_TMPDIR"
  cat >"$T/engine" <<'EOF'
#!/usr/bin/env bash
# a's header
a() {
  echo one
  echo two
  echo three
}
blind() {
  echo never counted
}
glue=1
EOF
  printf '(header)\tcli\na\tcore\nblind\tkeeper\n(after blind)\tcli\n' >"$T/map.tsv"
  # kcov counts 4, 5, 6 and 11; the tests ran 4, 5 and 11
  report "$T/before.xml" 4:1 5:2 6:0 11:1
}

# report FILE LINE:HITS... -- a kcov cobertura report of the toy engine
report() {
  local f="$1" lh
  shift
  {
    printf '<?xml version="1.0" ?>\n<coverage><packages><package name=""><classes>\n'
    printf '<class name="engine" filename="%s"><lines>\n' "$T/engine"
    for lh in "$@"; do printf '<line number="%s" hits="%s"/>\n' "${lh%:*}" "${lh#*:}"; done
    printf '</lines></class></classes></package></packages></coverage>\n'
  } >"$f"
}

cov() {
  run python3 "$F" --engine "$T/engine" --map "$T/map.tsv" "$@"
}

@test "func-coverage: each function's lines, its code, the lines kcov counts and those run" {
  cov "$T/before.xml" a
  [ "$status" -eq 0 ]
  [ "${lines[1]}" = "     6      5      3      2    67  a" ]
}

@test "func-coverage: a function kcov counts no line of is marked blind" {
  cov "$T/before.xml" blind
  [ "${lines[1]}" = "     3      3      0      0     -  blind  (blind: kcov counts none of its code)" ]
}

@test "func-coverage: every top-level function with no item, and --tsv for a file" {
  cov --tsv "$T/before.xml"
  [ "${lines[0]}" = $'item\tlines\tcode\tkcov\trun' ]
  [ "${lines[1]}" = $'a\t6\t5\t3\t2' ]
  [ "${lines[2]}" = $'blind\t3\t3\t0\t0' ]
}

@test "func-coverage: a module's lines, from the map" {
  cov --tsv "$T/before.xml" module:core module:cli
  [ "${lines[1]}" = $'module:core\t6\t5\t3\t2' ]
  [ "${lines[2]}" = $'module:cli\t2\t1\t1\t1' ]
}

@test "func-coverage: a coverage.sh output directory, and a kcov output directory, are read for their merge" {
  mkdir -p "$T/out/engine/kcov-merged" "$T/kcov/r.1/engine.123"
  cp "$T/before.xml" "$T/out/engine/kcov-merged/cobertura.xml"
  cp "$T/before.xml" "$T/kcov/r.1/engine.123/cobertura.xml"
  cov --tsv "$T/out" a
  [ "${lines[1]}" = $'a\t6\t5\t3\t2' ]
  cov --tsv "$T/kcov" a
  [ "${lines[1]}" = $'a\t6\t5\t3\t2' ]
}

@test "func-coverage: --compare passes the same coverage, and more, with nothing said" {
  cp "$T/before.xml" "$T/same.xml"
  cov --compare "$T/before.xml" "$T/same.xml" a
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  report "$T/more.xml" 4:1 5:1 6:3 11:1
  cov --compare "$T/before.xml" "$T/more.xml" a module:cli
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "func-coverage: --compare fails a line run before and not after, naming it in its function" {
  report "$T/after.xml" 4:1 5:0 6:0 11:1
  cov --compare "$T/before.xml" "$T/after.xml" a
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "a: line 3 (engine line 5) was run before, not after: echo two" ]
  [ "${lines[1]}" = "func-coverage: 1 line(s) run before are not run after" ]
}

@test "func-coverage: --compare fails a line run before that kcov no longer counts" {
  report "$T/after.xml" 4:1 6:0 11:1
  cov --compare "$T/before.xml" "$T/after.xml" a
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "a: line 3 (engine line 5) was run before, not after: echo two" ]
}

@test "func-coverage: --compare gates a range of a function from its first line, counted from the function's definition" {
  report "$T/after.xml" 4:0 5:2 6:0 11:1
  cov --compare "$T/before.xml" "$T/after.xml" a@2-3
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "a@2-3: line 2 (engine line 4) was run before, not after: echo one" ]
}

@test "func-coverage: --compare gates only the items named: a line lost elsewhere passes" {
  report "$T/after.xml" 4:1 5:2 6:0 11:0
  cov --compare "$T/before.xml" "$T/after.xml" a
  [ "$status" -eq 0 ]
  cov --compare "$T/before.xml" "$T/after.xml" module:cli
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "module:cli: line 11 (engine line 11) was run before, not after: glue=1" ]
}

@test "func-coverage: --compare across two engines matches a function's lines by text" {
  sed 's/^  echo one$/  echo zero\n  echo one/' "$T/engine" >"$T/engine2"
  report "$T/after.xml" 5:1 6:1 7:0 12:1
  cov --compare --engine-after "$T/engine2" "$T/before.xml" "$T/after.xml" a
  [ "$status" -eq 0 ]
  report "$T/after.xml" 5:1 6:0 7:0 12:1
  cov --compare --engine-after "$T/engine2" "$T/before.xml" "$T/after.xml" a
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "a: line 3 (engine line 5, after 6) was run before, not after: echo two" ]
}

@test "func-coverage: --compare across two engines fails a run line whose text is gone" {
  sed 's/^  echo two$/  echo 2/' "$T/engine" >"$T/engine2"
  report "$T/after.xml" 4:1 5:1 6:1 11:1
  cov --compare --engine-after "$T/engine2" "$T/before.xml" "$T/after.xml" a
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "a: line 3 (engine line 5) was run before; its text is not in it after: echo two" ]
}

@test "func-coverage: --compare needs the items it gates; an item naming nothing is refused" {
  cov --compare "$T/before.xml" "$T/before.xml"
  [ "$status" -ne 0 ]
  [ "$output" = "func-coverage: --compare needs the items it gates" ]
  cov "$T/before.xml" nosuch
  [ "$status" -ne 0 ]
  [ "$output" = "func-coverage: nosuch names no function, nested function or range of one in $T/engine" ]
}

# stage PARSER -- coverage.sh's run_engine_suite on a directory whose one test runs
# "$AGENT_SANDBOX_KCOV" --probe, with a kcov on PATH that records its words in $T/kcov.words
stage() {
  mkdir -p "$T/bin" "$T/suite" "$T/out"
  # shellcheck disable=SC2016 # the stub's own words
  printf '#!/usr/bin/env bash\nprintf "%%s\\n" "$@" >"%s"\n' "$T/kcov.words" >"$T/bin/kcov"
  chmod +x "$T/bin/kcov"
  # shellcheck disable=SC2016 # the test's own words
  printf '@test "probe" {\n  "$AGENT_SANDBOX_KCOV" --probe\n}\n' >"$T/suite/p.bats"
  # shellcheck disable=SC2016 # the script's own $1 and $2
  run env -u COVERAGE_SHARD PATH="$T/bin:$PATH" COVERAGE_OUT="$T/out" COVERAGE_JOBS=1 COVERAGE_KCOV_PARSER="$1" \
    bash -c 'source "$1/scripts/coverage.sh" && run_engine_suite st "$2"' _ "$REPO_ROOT" "$T/suite"
}

@test "coverage.sh: kcov runs with its basic bash parser, by default and with COVERAGE_KCOV_PARSER=basic" {
  stage ""
  [ "$status" -eq 0 ]
  [ "$(sed -n 1p "$T/kcov.words")" = "--configure=bash-use-basic-parser=1" ]
  [ "$(sed -n 2p "$T/kcov.words")" = "--probe" ]
  rm -f "$T/kcov.words"
  stage basic
  [ "$(sed -n 1p "$T/kcov.words")" = "--configure=bash-use-basic-parser=1" ]
}

@test "coverage.sh: COVERAGE_KCOV_PARSER=kcov runs kcov with its own parser; another value is refused" {
  stage kcov
  [ "$status" -eq 0 ]
  [ "$(cat "$T/kcov.words")" = "--probe" ]
  rm -f "$T/kcov.words"
  stage fancy
  [ "$status" -eq 2 ]
  [ "$output" = "COVERAGE_KCOV_PARSER=fancy: basic (the default) or kcov (kcov's own parser)" ]
  [ ! -e "$T/kcov.words" ]
}

@test "func-coverage: --compare fails an item kcov counted none of before: a blind run gates nothing" {
  cov --compare "$T/before.xml" "$T/before.xml" blind
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "blind: blind before: kcov counts none of its code" ]
  [ "${lines[1]}" = "func-coverage: 1 item(s) kcov counted none of before" ]
}

# heredocs -- $T/hd: an engine with heredocs of each form, and a function that runs one
heredocs() {
  cat >"$T/hd" <<'EOF2'
#!/usr/bin/env bash
# cat <<USAGE in a comment opens nothing
u() {
  cat <<'USAGE'
usage: u
USAGE
  x=$(tr a b <<<Y)
  cat <<-X <<Y
	tabbed
	X
second
Y
  echo "<<NEVER closed is a word"
}
EOF2
}

@test "func-coverage: a heredoc's body is its lines up to its word alone: quoted, <<-, two on a line; not a comment's, a <<<, nor one never closed" {
  heredocs
  # shellcheck disable=SC2016 # the script's own words
  run python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from engine_parse import heredoc_lines, read_lines; print(sorted(heredoc_lines(read_lines(sys.argv[2]))))' \
    "$REPO_ROOT/scripts" "$T/hd"
  [ "$output" = "[5, 9, 11]" ]
}

@test "func-coverage: a heredoc's body is left out of the lines kcov counts, and of the gate" {
  heredocs
  report "$T/hd.xml" 4:1 5:0 7:1 9:0 11:0 13:1
  sed -i "s|filename=\"$T/engine\"|filename=\"$T/hd\"|" "$T/hd.xml"
  run python3 "$F" --engine "$T/hd" --tsv "$T/hd.xml" u
  [ "${lines[1]}" = $'u\t13\t12\t3\t3' ]
  # a heredoc line "run" before and not after is not gated
  report "$T/hd2.xml" 4:1 5:1 7:1 9:0 11:0 13:1
  sed -i "s|filename=\"$T/engine\"|filename=\"$T/hd\"|" "$T/hd2.xml"
  run python3 "$F" --engine "$T/hd" --compare "$T/hd2.xml" "$T/hd.xml" u
  [ "$status" -eq 0 ]
}

@test "cobertura-heredocs: the engine's heredoc bodies leave the report, its totals and rates recomputed" {
  heredocs
  report "$T/hd.xml" 4:1 5:0 7:1 9:0 11:0 13:0
  sed -i "s|filename=\"$T/engine\"|filename=\"$T/hd\"|; s|<coverage>|<coverage line-rate=\"0.333\" lines-covered=\"2\" lines-valid=\"6\">|" "$T/hd.xml"
  run python3 "$REPO_ROOT/scripts/cobertura-heredocs.py" "$T/hd" "$T/hd.xml" "$T/out.xml"
  [ "$status" -eq 0 ]
  [ "$output" = "hd: 66.67% (2/3 lines; 3 heredoc lines left out)" ]
  run grep -c '<line ' "$T/out.xml"
  [ "$output" = 3 ]
  run grep -o '<coverage [^>]*>' "$T/out.xml"
  [ "$output" = '<coverage line-rate="0.667" lines-covered="2" lines-valid="3">' ]
}

@test "cobertura-heredocs: a report with no class for the engine is refused" {
  heredocs
  run python3 "$REPO_ROOT/scripts/cobertura-heredocs.py" "$T/hd" "$T/before.xml"
  [ "$status" -eq 1 ]
  [ "$output" = "cobertura-heredocs: $T/before.xml has no report for hd" ]
}

@test "coverage.sh: the merge's report, engine-cobertura.xml, leaves the engine's heredoc bodies out" {
  # a kcov whose --merge writes a report of two engine lines: a heredoc body's and a code line's
  local hd
  # shellcheck disable=SC2016 # the script's own $1
  hd="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1] + "/scripts"); from engine_parse import heredoc_lines, read_lines; print(min(heredoc_lines(read_lines(sys.argv[1] + "/agent-sandbox"))))' "$REPO_ROOT")"
  mkdir -p "$T/bin" "$T/out/engine-runs/st/r.1"
  cat >"$T/bin/kcov" <<EOF2
#!/usr/bin/env bash
mkdir -p "\$2/kcov-merged"
printf '<coverage><packages><package name=""><classes><class name="e" filename="%s"><lines><line number="1" hits="1"/><line number="%s" hits="0"/></lines></class></classes></package></packages></coverage>\n' "$REPO_ROOT/agent-sandbox" "$hd" >"\$2/kcov-merged/cobertura.xml"
EOF2
  chmod +x "$T/bin/kcov"
  # shellcheck disable=SC2016 # the script's own $1
  run env PATH="$T/bin:$PATH" COVERAGE_OUT="$T/out" bash -c 'cd "$1" && source scripts/coverage.sh && run_engine_merge' _ "$REPO_ROOT"
  [[ "$output" == *"agent-sandbox: 100.00% (1/1 lines; 1 heredoc lines left out)"* ]]
  run grep -c '<line ' "$T/out/engine-cobertura.xml"
  [ "$output" = 1 ]
}
