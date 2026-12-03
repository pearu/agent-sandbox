#!/usr/bin/env bats
# scripts/engine-size.py (#504): the engine's lines, by function and by module, on a toy
# engine whose every count is known: the kinds of function it parses, the map's rows and
# which one wins, what --check-map finds, the transitional mark, and the Python package.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  S="$REPO_ROOT/scripts/engine-size.py"
  T="$BATS_TEST_TMPDIR"
  # 26 lines: 19 code, 5 comment, 2 blank; one() has a two-line header comment
  cat >"$T/engine" <<'EOF'
#!/usr/bin/env bash
# the toy engine's header

# one's header, two lines
# of it
one() {
  echo one
}
short() { echo short; }
opener() { # ARG -> a comment on the opening line
  local a=$1

  echo "$a"
}
sub() (
  cd / || exit
)
big() {
  inner() {
    echo in
  }
  # ---- a phase ----
  echo phase
  echo big
}
glue=1
EOF
  cat >"$T/map.tsv" <<'EOF'
# item	module	lines	note
(header)	cli	3	the file's header
one	core	5
short	core	1
opener	core	5
sub	keeper	3
big	launch	1	what its phases and inner leave
big/inner	launch	3
big:# ---- a phase	roles	2	to the next phase
big:echo big	launch	2
(after big)	cli	1	the glue
EOF
}

# size [ARGS...] -- the tool on the toy engine and map, no package
size() {
  run python3 "$S" --engine "$T/engine" --map "$T/map.tsv" --package "$T/no-package" "$@"
}

# record KIND NAME -- the --tsv record of that kind and name, in $output
record() {
  printf '%s\n' "$output" | awk -F'\t' -v k="$1" -v n="$2" '$1 == k && $2 == n'
}

@test "engine-size: the whole file, its lines by kind and its functions, top-level and nested" {
  size --tsv
  [ "$status" -eq 0 ]
  [ "$(record total 26)" = $'total\t26\t19\t5\t2\t5\t1\t0' ]
}

@test "engine-size: a function with its header comment, a one-line one, one opened with a comment, a subshell one, a nested one" {
  size --tsv
  [ "$(record function one)" = $'function\tone\tcore\t6\t8\t5\t2' ]
  [ "$(record function short)" = $'function\tshort\tcore\t9\t9\t1\t0' ]
  [ "$(record function opener)" = $'function\topener\tcore\t10\t14\t5\t0' ]
  [ "$(record function sub)" = $'function\tsub\tkeeper\t15\t17\t3\t0' ]
  [ "$(record function big/inner)" = $'function\tbig/inner\tlaunch\t19\t21\t3\t0' ]
}

@test "engine-size: by module, the most specific row winning: a nested function and a phase leave their parent's module" {
  size --tsv
  [ "$(record module core)" = $'module\tcore\t11\t8\t2\t1\t3\t0' ]
  # big: its own line, inner's 3 and its second phase's 2; its first phase is roles'
  [ "$(record module launch)" = $'module\tlaunch\t6\t6\t0\t0\t1\t0' ]
  [ "$(record module roles)" = $'module\troles\t2\t1\t1\t0\t0\t0' ]
  # the header, and the glue after big
  [ "$(record module cli)" = $'module\tcli\t4\t1\t2\t1\t0\t0' ]
}

@test "engine-size: lines no row covers count as (unmapped), with the functions there" {
  sed -i '/^sub/d' "$T/map.tsv"
  size --tsv
  [ "$(record module '(unmapped)')" = $'module\t(unmapped)\t3\t3\t0\t0\t1\t0' ]
  [ "$(record function sub)" = $'function\tsub\t(unmapped)\t15\t17\t3\t0' ]
}

@test "engine-size: --check-map passes a map that is right, and exits 0" {
  size --check-map --counts
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "engine-size: --check-map names a function the map lacks, rows naming nothing, and lines no row covers" {
  sed -i '/^sub/d' "$T/map.tsv"
  printf 'gone\tcore\t1\nbig@7-99\tcore\t1\nbig:no such text\tcore\t1\n(after gone)\tcli\t1\n' >>"$T/map.tsv"
  size --check-map
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "map line 11: gone names no function of the engine" ]
  [ "${lines[1]}" = "map line 12: big@7-99 is not inside a function" ]
  [ "${lines[2]}" = "map line 13: big:no such text: no line(s) of big hold that text" ]
  [ "${lines[3]}" = "map line 14: (after gone): no function gone" ]
  [ "${lines[4]}" = "function sub (line 15) is not in the map" ]
  [ "${lines[5]}" = "lines no row covers: 15-17" ]
}

@test "engine-size: --check-map names rows of one level that overlap, a row listed twice, and a phase whose text is on two lines" {
  printf 'big@5-6\tcore\t2\none\tcore\t5\nbig:echo\tcore\t1\n' >>"$T/map.tsv"
  size --check-map
  [ "$status" -eq 1 ]
  [ "${lines[0]}" = "map line 13: one is listed twice (map line 3)" ]
  [ "${lines[1]}" = "map line 14: big:echo: 3 line(s) of big hold that text" ]
  [ "${lines[2]}" = "map line 9: big:# ---- a phase overlaps big@5-6 at engine line 22" ]
}

@test "engine-size: --check-map --counts names a row whose lines column differs from its count" {
  sed -i 's/^opener\tcore\t5/opener\tcore\t4/' "$T/map.tsv"
  size --check-map
  [ "$status" -eq 0 ]
  size --check-map --counts
  [ "$status" -eq 1 ]
  [ "$output" = "map line 5: opener has 5 lines, the map says 4" ]
}

@test "engine-size: a range of a function's lines, counted from its definition line, is a row too" {
  sed -i '/^big:/d' "$T/map.tsv"
  printf 'big@5-6\troles\t2\n' >>"$T/map.tsv"
  size --tsv
  [ "$(record module roles)" = $'module\troles\t2\t1\t1\t0\t0\t0' ]
}

@test "engine-size: the map's rows are anchored to names and text: a line added above a phase moves no row" {
  sed -i 's/^  echo one$/  echo one\n  echo another/' "$T/engine"
  size --check-map --counts
  [ "$status" -eq 1 ]
  [ "$output" = "map line 3: one has 6 lines, the map says 5" ]
  size --tsv
  [ "$(record module roles)" = $'module\troles\t2\t1\t1\t0\t0\t0' ]
}

@test "engine-size: a transitional mark in a function's header comment counts the whole function" {
  sed -i 's/^# of it$/# transitional: Stage 7/' "$T/engine"
  size --tsv
  [ "$(record total 26 | cut -f8)" = 5 ]
  [ "$(record module core | cut -f8)" = 5 ]
}

@test "engine-size: a transitional block counts from its mark to its end mark, both included" {
  sed -i 's/^  echo phase$/  # transitional: Stage 5\n  echo phase\n  # end transitional/' "$T/engine"
  size --tsv
  [ "$(record total 28 | cut -f8)" = 3 ]
  # the phase runs to the next one, the block with it
  [ "$(record module roles | cut -f8)" = 3 ]
}

@test "engine-size: a transitional mark with no end mark is an error, naming its line" {
  sed -i 's/^glue=1$/# transitional: Stage 2\nglue=1/' "$T/engine"
  size
  [ "$status" -eq 2 ]
  [ "$output" = "engine-size: line 26: \`# transitional:\` with no \`# end transitional\`" ]
}

@test "engine-size: a function with no closing line is an error, naming it" {
  sed -i -e '$d' -e 's/^}$/  :/' "$T/engine"
  size
  [ "$status" -eq 2 ]
  [ "$output" = "engine-size: $T/engine: one (line 6) has no closing } at column 0" ]
}

@test "engine-size: the Python package by module, a subpackage as one, a docstring and a transitional def counted apart" {
  mkdir -p "$T/pkg/connect"
  printf '"""dotfile."""\n\n# a comment\nX = 1\n' >"$T/pkg/dotfile.py"
  printf 'A = 1\n' >"$T/pkg/connect/__init__.py"
  printf '# transitional: Stage 7\ndef bridge():\n    return 1\n\n\ndef kept():\n    return 2\n' >"$T/pkg/connect/binds.py"
  run python3 "$S" --engine "$T/engine" --map "$T/map.tsv" --package "$T/pkg" --tsv
  # its docstring, not code: 1 code line, 1 docstring line
  [ "$(record python dotfile)" = $'python\tdotfile\t4\t1\t1\t1\t0\t1' ]
  # the mark, the def and its body: 3 of connect's 8 lines
  [ "$(record python connect)" = $'python\tconnect\t8\t5\t1\t2\t3\t0' ]
}

@test "engine-size: the table for a person names the totals, the modules and the largest functions" {
  size
  [ "$status" -eq 0 ]
  [[ "${lines[0]}" == *"engine: 26 lines: 19 code, 5 comment, 2 blank" ]]
  [ "${lines[1]}" = "  5 top-level functions, 1 defined inside them; 0 transitional lines" ]
  [ "${lines[3]}" = "  core               11      8       2     1     3     0" ]
  [ "${lines[8]}" = "  the largest functions:" ]
  [ "${lines[10]}" = "       8      0     18  launch     big" ]
}

@test "engine-size: the repository's engine parses, with every function in the map and every line in a module" {
  run python3 "$S" --check-map
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "engine-size: --state counts agent_sandbox()'s locals declared in its blocks, which a callee writes by dynamic scope" {
  # the engine's own function name, written apart: a definition of it in this file would
  # read to scripts/pins-used.py as a test replacing it
  # shellcheck disable=SC2016 # the toy engine's own words
  {
    printf '#!/usr/bin/env bash\nsetter() {\n  _vs_line="set by the callee"\n}\n'
    printf '%s() (\n' agent_sandbox
    printf '  local top=1\n  if true; then\n    local _vs_line=""\n    setter\n'
    printf '    echo "$_vs_line $top"\n  fi\n)\n'
  } >"$T/engine"
  printf '(header)\tcli\nsetter\tprofile\nagent_sandbox\tlaunch\n' >"$T/map.tsv"
  size --state --tsv
  [ "$status" -eq 0 ]
  [ "$(record state profile)" = $'state\tprofile\tagent_sandbox\t1\t0\t_vs_line\t' ]
}
