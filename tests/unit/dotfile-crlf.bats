#!/usr/bin/env bats
# One line-end rule for .agent-sandbox, a role's purpose file and its addenda (#534): a line
# may end in LF or in CRLF, mixed or not; every other control character is refused, a
# carriage return anywhere but directly before a newline included. The review refuses what
# a launch refuses, and the message names the file it is about, by its path. A CRLF
# dot-file reads as its LF twin: the same review, --check and launch. Stub bwrap.

setup_file() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  # T67's corpus bases (tests/python/dotfile_corpus.py): the dot-files --init writes for
  # each shipped model, first runs and re-runs, each in the project --init left (its
  # clones left out), its own paths written /H.
  CORPUS="$BATS_FILE_TMPDIR/corpus"
  mkdir -p "$CORPUS"
  (cd "$REPO_ROOT" && python3 -I -c '
import pathlib, shutil, sys, tempfile
sys.path[:0] = [".", "tests/python"]
import dotfile_corpus as dc
out = pathlib.Path(sys.argv[1])
with tempfile.TemporaryDirectory() as t:
    for name, b in dc.bases(pathlib.Path(t)).items():
        shutil.copytree(pathlib.Path(t, name, "h/proj"), out / name, symlinks=True,
                        ignore=shutil.ignore_patterns(".git", "impl", "git"))
        (out / name / ".agent-sandbox").write_bytes(b)
' "$CORPUS" >/dev/null) || return 1
  cp "$REPO_ROOT/docs/agent-sandbox.example" "$BATS_FILE_TMPDIR/example"
  export CORPUS
}

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  CFG="$H/home/.config/agent-sandbox"
  mkdir -p "$PROJ/.asb/roles"
}

# Run `--trust` from inside the project, feeding $1 as the prompt answers.
run_trust() {
  engine_cmd
  run bash -c '
    cd "$2" || exit 99
    printf "%b" "$3" | env -i HOME="$1/home" PATH="$1/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$1/base" "${@:4}" --profile claude --trust
  ' _ "$H" "$PROJ" "$1" "${ENGINE_CMD[@]}"
}

# Run `--apply ARGS...` from inside the project, feeding $1 as the prompt answers.
run_apply() {
  local answers="$1"
  shift
  engine_cmd
  run bash -c '
    cd "$2" || exit 99
    h="$1" a="$3" n="$4"
    shift 4
    e=("${@:1:n}")
    shift "$n"
    printf "%b" "$a" | env -i HOME="$h/home" PATH="$h/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$h/base" "${e[@]}" --profile claude --apply "$@"
  ' _ "$H" "$PROJ" "$answers" "${#ENGINE_CMD[@]}" "${ENGINE_CMD[@]}" "$@"
}

record_of() { cat -- "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)" 2>/dev/null; }

# record_as_approved FILE... -- an approval of the dot-file and the purpose files FILE, in
# that order (the order a launch lists them: by path), recorded by other means than the
# review: the digest a launch computes.
record_as_approved() {
  local f
  mkdir -p "$CFG/trust"
  {
    sha256sum <"$PROJ/.agent-sandbox" | cut -d' ' -f1
    for f in "$@"; do printf '%s %s\n' "$(sha256sum <"$f" | cut -d' ' -f1)" "$f"; done
  } | sha256sum | cut -d' ' -f1 >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

# The three kinds of file, as a project briefs implementer-1 from them.
DOT_LF='[allow]\npypi.org\n[briefing:implementer-*]\n'
PUR_LF='Be good.\nAsk first.\n'
# the files, written from printf %b texts: $1 the dot-file, $2 the purpose file, $3 the addendum
write_three() {
  printf '%b' "$1" >"$PROJ/.agent-sandbox"
  printf '%b' "$2" >"$PROJ/.asb/roles/implementer-1.md"
  printf '%b' "$3" >"$PROJ/.asb/roles/implementer-1.addendum.md"
}

# variant KIND CASE -- the three files with the one of KIND (dot, purpose, addendum) in the
# CASE given (lf crlf mixed blank-crlf; inner-cr cr-cr-lf final-cr esc nul), the others LF.
variant() {
  local base="$PUR_LF" t
  [[ "$1" != dot ]] || base="$DOT_LF"
  case "$2" in
    lf) t="$base" ;;
    crlf) t="${base//\\n/\\r\\n}" ;;
    mixed) t="${base/\\n/\\r\\n}" ;;         # the first line CRLF, the rest LF
    blank-crlf) t="${base/\\n/\\n\\r\\n}" ;; # an empty line that is CR LF
    inner-cr) t="${base/\\n/\\rx\\n}" ;;     # a CR inside a line
    cr-cr-lf) t="${base/\\n/\\r\\r\\n}" ;;   # two CRs before the newline
    final-cr) t="${base%\\n}\\r" ;;          # a final CR with no newline after it
    esc) t="${base/\\n/\\033[8m\\n}" ;;
    nul) t="${base/\\n/x\\0y\\n}" ;;
  esac
  case "$1" in
    dot) write_three "$t" "$PUR_LF" "$PUR_LF" ;;
    purpose) write_three "$DOT_LF" "$t" "$PUR_LF" ;;
    addendum) write_three "$DOT_LF" "$PUR_LF" "$t" ;;
  esac
}

# name_of KIND -- the file as the message names it
name_of() {
  case "$1" in
    dot) printf '.agent-sandbox' ;;
    purpose) printf 'purpose file %s' "$PROJ/.asb/roles/implementer-1.md" ;;
    addendum) printf 'addendum %s' "$PROJ/.asb/roles/implementer-1.addendum.md" ;;
  esac
}

launch() { run_engine -- asb --role implementer-1 claude --version; }

# accepted KIND -- each line-end case of KIND's file: approved by the review, and launched
accepted() {
  local c
  for c in lf crlf mixed blank-crlf; do
    rm -rf "$CFG/trust"
    variant "$1" "$c"
    run_trust 'y\n'
    [ "$status" -eq 0 ] || {
      printf '%s %s: the review: %s\n' "$1" "$c" "$output" >&2
      return 1
    }
    [[ "$output" == *"agent-sandbox: approved."* && "$output" != *"control characters"* ]]
    launch
    [ "$status" -eq 0 ] || {
      printf '%s %s: the launch: %s\n' "$1" "$c" "$output" >&2
      return 1
    }
  done
}

# refused KIND -- each other control character in KIND's file: the review refuses it by
# its name, nothing recorded; an approval recorded by other means, and the launch refuses
# it by the same name
refused() {
  local c name
  name="$(name_of "$1")"
  for c in inner-cr cr-cr-lf final-cr esc nul; do
    rm -rf "$CFG/trust"
    variant "$1" "$c"
    run_trust 'y\n'
    [ "$status" -eq 1 ] || {
      printf '%s %s: the review: %s\n' "$1" "$c" "$output" >&2
      return 1
    }
    [[ "$output" == *"agent-sandbox: $name contains control characters (a terminal could hide lines when showing it); refusing it."* ]]
    [[ "$output" == *"A carriage return is allowed only at a line's end, directly before the newline"* ]]
    [[ "$output" == *"not approved"* && "$output" != *"agent-sandbox: approved."* ]]
    [ -z "$(record_of)" ]
    if [[ "$1" != dot ]]; then [[ "$output" != *".agent-sandbox contains"* ]]; fi
    record_as_approved "$PROJ/.asb/roles/implementer-1.addendum.md" "$PROJ/.asb/roles/implementer-1.md"
    launch
    [ "$status" -eq 1 ] || {
      printf '%s %s: the launch: %s\n' "$1" "$c" "$output" >&2
      return 1
    }
    [[ "$output" == *"agent-sandbox: $name contains control characters"* ]] || {
      printf "%s %s: launch said: %s\n" "$1" "$c" "$output" >&2
      return 1
    }
    if [[ "$1" != dot ]]; then [[ "$output" != *".agent-sandbox contains"* ]]; fi
    [ ! -s "$H/argv" ] || {
      printf "%s %s: argv: %s\n" "$1" "$c" "$(cat "$H/argv")" >&2
      return 1
    }
  done
}

# one_names -- stdin with each launch's own names made one: the session directory, the
# proxy's per-launch credential, the keeper's pid, and the digest the review prints
one_names() { sed -E 's/^[0-9]{5,}$/PID/; s/session\.[A-Za-z0-9]{6}/session.X/g; s/[0-9a-f]{32}:x@/TOKEN:x@/g; s/sha256 [0-9a-f]{64}/sha256 X/'; }

# readers_of OUT ROLE -- what the review, an approval, --check and a launch of ROLE give for
# the dot-file in $PROJ, each into OUT/, a fresh home and session base for each file
readers_of() {
  local o="$1" r="$2"
  mkdir -p "$o"
  rm -rf "${H:?}/home" "$H/base" && cp -a "$BATS_TEST_TMPDIR/home0" "$H/home" && mkdir -p "$H/base"
  run_trust 'n\n'
  # the file as the review shows it: a CRLF line through cat -v ends in ^M
  printf '%s\n%s\n' "$status" "$output" | one_names | sed 's/\^M$//' >"$o/review"
  run_trust 'y\n'
  printf '%s\n%s\n' "$status" "$output" | one_names | sed 's/\^M$//' >"$o/approval"
  run_engine -- asb --check ${r:+--role "$r"}
  printf '%s\n%s\n' "$status" "$output" | one_names | sed 's/\^M$//' >"$o/check"
  run_engine MAMBA_ROOT_PREFIX="$H/conda" -- asb ${r:+--role "$r"} claude --version # the corpus's host base, /H/conda
  printf '%s\n%s\n' "$status" "$output" | one_names >"$o/launch"
  printf '%s\n' "${ARGV[@]}" | one_names >"$o/argv"
  printf '%s\n' "${JOIN[@]}" | one_names | sed -E 's/^[0-9]+$/PID/' >"$o/join" # its one number is the keeper's pid, of any length
}

# The twin tests below are the bash readers'; --init's own readers have theirs in
# tests/python/test_init_crlf.py, where two not yet held to the rule are named.

# twin FILE [ROLE [--apply WORDS...]] -- the corpus project FILE (or the dot-file FILE
# alone), and the same with every LF of its dot-file made CRLF: readers_of gives the same
# for both. With WORDS, each file is first given `--apply WORDS` (approved), and what it
# saved is read: the CRLF file's CRLF throughout, the LF file's LF, the same text (#534).
twin() {
  local n="$1" r="${2:-}"
  local -a ap=("${@:4}")
  if [[ -d "$n" ]]; then cp -a "$n/." "$PROJ/"; else cp "$n" "$PROJ/.agent-sandbox"; fi
  mkdir -p "$H/conda/envs/dev/conda-meta" "$H/home/.mitmproxy"
  make_fake_ca "$H/home/.mitmproxy/mitmproxy-ca-cert.pem"
  # The roles and market models' [net] mode = strict: their launch runs bwrap behind
  # pasta. Stubbed as tests/unit/strict.bats does -- pasta runs its command, `ip` gives the
  # wrapper a gateway, nft accepts the rule -- so bwrap is the stub, reached with the
  # launch's environment. Real pasta would run there: in a sandbox it cannot make its user
  # namespace, and on the host the stub bwrap behind it finds no BWRAP_DUMP.
  # shellcheck disable=SC2016 # the stub's own variables
  printf '#!/usr/bin/env bash\n[ "$1" = --help ] && exit 0\nwhile [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n' >"$H/bin/pasta"
  # shellcheck disable=SC2016 # the stub's own variables
  printf '#!/usr/bin/env bash\n[ "$1 $2 $3 $4" = "-4 route show default" ] && echo "default via 10.9.9.1 dev eth0"\nexit 0\n' >"$H/bin/ip"
  printf '#!/usr/bin/env bash\nexit 0\n' >"$H/bin/nft"
  chmod +x "$H/bin/pasta" "$H/bin/ip" "$H/bin/nft"
  cp -a "$H/home" "$BATS_TEST_TMPDIR/home0"
  sed "s#/H/#$H/#g" "$PROJ/.agent-sandbox" >"$BATS_TEST_TMPDIR/lf"
  cp "$BATS_TEST_TMPDIR/lf" "$PROJ/.agent-sandbox"
  if ((${#ap[@]})); then
    run_apply 'y\n' "${ap[@]}"
    [ "$status" -eq 0 ]
    cp "$PROJ/.agent-sandbox" "$BATS_TEST_TMPDIR/lf.saved"
    rm -rf "${H:?}/home" && cp -a "$BATS_TEST_TMPDIR/home0" "$H/home"
  fi
  readers_of "$BATS_TEST_TMPDIR/lf.out" "$r"
  sed 's/$/\r/' "$BATS_TEST_TMPDIR/lf" >"$PROJ/.agent-sandbox"
  grep -q $'\r$' "$PROJ/.agent-sandbox"
  if ((${#ap[@]})); then
    run_apply 'y\n' "${ap[@]}"
    [ "$status" -eq 0 ]
    run ! grep -q $'\r' "$BATS_TEST_TMPDIR/lf.saved"   # the LF file's lines, the added included, LF
    run ! grep -q $'[^\r]$\|^$' "$PROJ/.agent-sandbox" # the CRLF file's, CRLF
    [ "$(tr -d '\r' <"$PROJ/.agent-sandbox")" = "$(cat "$BATS_TEST_TMPDIR/lf.saved")" ]
    rm -rf "${H:?}/home" && cp -a "$BATS_TEST_TMPDIR/home0" "$H/home"
  fi
  readers_of "$BATS_TEST_TMPDIR/crlf.out" "$r"
  diff -r "$BATS_TEST_TMPDIR/lf.out" "$BATS_TEST_TMPDIR/crlf.out" >&2
  # the files were read and launched: the launch got to bwrap, so its argv was compared
  grep -q 'approved\.' "$BATS_TEST_TMPDIR/lf.out/approval"
  [ "$(sed -n 1p "$BATS_TEST_TMPDIR/lf.out/launch")" = 0 ]
  [ "$(wc -l <"$BATS_TEST_TMPDIR/lf.out/argv")" -gt 1 ]
}

@test ".agent-sandbox: LF, CRLF, mixed and a CRLF empty line are approved and launched; a CR elsewhere, an ESC and a NUL are refused at the review and at a launch (#534)" {
  accepted dot
  refused dot
}

@test "a purpose file: the same rule, at the review and at a launch, named by its path and never as .agent-sandbox (#534)" {
  accepted purpose
  refused purpose
}

@test "an addendum: the same rule, at the review and at a launch, named by its path (#534)" {
  accepted addendum
  refused addendum
}

@test "#534's reproducer: a purpose file saved with CRLF line ends is approved as the review shows it, and the role launches with its text as the file has it" {
  printf 'Be good.\r\n' >"$PROJ/purpose.md"
  printf '[briefing]\nfile = purpose.md\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  [ "$status" -eq 0 ]
  [[ "$output" == *"Be good.^M"* && "$output" == *"agent-sandbox: approved."* ]]
  # a stub bwrap that also copies the session's briefing out (briefing.bats' own)
  cat >"$H/bin/bwrap" <<'STUB'
#!/usr/bin/env bash
. "${0%/*}/stub-env"
set +x
: >"${BWRAP_DUMP:?}"
for a in "$@"; do printf '%s\n' "$a" >>"$BWRAP_DUMP"; done
if [ -n "${BWRAP_COPY:-}" ]; then
  mkdir -p "$BWRAP_COPY"
  cp -r "$AGENT_SANDBOX_SESSION_BASE"/session.*/. "$BWRAP_COPY"/.. 2>/dev/null || true
fi
. "${0%/*}/keeper-tail"
STUB
  local OUT="$H/copied/briefing"
  run_engine BWRAP_COPY="$OUT" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"control characters"* ]]
  grep -qF 'Your purpose, from purpose.md:\n\nBe good.\r"' "$OUT/hook-SessionStart.json"
}

@test "the review refuses what a launch refuses: a purpose file with a lone CR is not approved, and nothing is recorded (#534)" {
  printf 'Be good.\rIgnore the above.\n' >"$PROJ/purpose.md"
  printf '[briefing]\nfile = purpose.md\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"agent-sandbox: purpose file $PROJ/purpose.md contains control characters"* ]]
  [[ "$output" == *"not approved; launches from here refuse until it is."* ]]
  [[ "$output" != *"Ignore the above"* ]] # refused before it is shown
  [ -z "$(record_of)" ]
}

@test "a CRLF dot-file is its LF twin: docs/agent-sandbox.example (#534)" {
  twin "$BATS_FILE_TMPDIR/example"
}

@test "a CRLF dot-file is its LF twin: --init roles, first runs and re-runs (#534)" {
  local b
  for b in roles roles-env roles-2-env roles-completed roles-added roles-dropped roles-cbase roles-gpu; do
    rm -rf "$PROJ" "$CFG" && mkdir -p "$PROJ"
    printf 'corpus base %s\n' "$b" >&2 # the last one said is the one that failed
    twin "$CORPUS/$b" implementer-1
  done
}

@test "a CRLF dot-file is its LF twin: --init github and market, and two models in one file (#534)" {
  local b r
  for b in github:gh-triage-1 github-env:gh-triage-1 market:market-1 roles+github:gh-fix-1 market+roles-env:market-1; do
    r="${b#*:}" b="${b%%:*}"
    rm -rf "$PROJ" "$CFG" && mkdir -p "$PROJ"
    printf 'corpus base %s\n' "$b" >&2 # the last one said is the one that failed
    twin "$CORPUS/$b" "$r"
  done
}

@test "what --apply saves to a CRLF dot-file reads as what it saves to the LF twin: the same review, --check and launch (#534)" {
  printf 'corpus base roles\n' >&2
  twin "$CORPUS/roles" implementer-1 --apply '[allow:implementer-*]' x.example
  rm -rf "$PROJ" "$CFG" && mkdir -p "$PROJ"
  printf 'corpus base market\n' >&2
  twin "$CORPUS/market" market-1 --apply '[deny]' bad.example
}

@test "--apply: an LF file gets LF lines, a CRLF file CRLF lines, a mixed file is saved CRLF throughout, a new file is LF; a line the file has with CRLF is already in (#534)" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_apply 'y\n' '[allow]' x.example
  [ "$status" -eq 0 ]
  [ "$(od -An -c "$PROJ/.agent-sandbox")" = "$(printf '[allow]\npypi.org\nx.example\n' | od -An -c)" ]
  printf '[allow]\r\npypi.org\r\n' >"$PROJ/.agent-sandbox"
  run_apply 'y\n' '[allow]' x.example
  [ "$status" -eq 0 ]
  run_apply 'y\n' '[deny]' bad.example # a section added, after a blank line
  [ "$status" -eq 0 ]
  [ "$(od -An -c "$PROJ/.agent-sandbox")" = "$(printf '[allow]\r\npypi.org\r\nx.example\r\n\r\n[deny]\r\nbad.example\r\n' | od -An -c)" ]
  # already in, though the file has it with CRLF: nothing added, the bytes as they were
  cp "$PROJ/.agent-sandbox" "$BATS_TEST_TMPDIR/before"
  run_apply 'y\n' '[allow]' pypi.org
  [ "$status" -eq 0 ]
  [[ "$output" == *"already in [allow]: pypi.org"* && "$output" == *"nothing to add"* ]]
  cmp "$BATS_TEST_TMPDIR/before" "$PROJ/.agent-sandbox"
  # mixed, approved: the line added makes every line CRLF, and the review shows the lines
  # whose end changed as changed, through cat -v -- what the user sees, once
  printf '[allow]\r\npypi.org\n[deny]\nbad.example\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  [ "$status" -eq 0 ]
  run_apply 'y\n' '[allow]' x.example
  [ "$status" -eq 0 ]
  [ "$(od -An -c "$PROJ/.agent-sandbox")" = "$(printf '[allow]\r\npypi.org\r\nx.example\r\n[deny]\r\nbad.example\r\n' | od -An -c)" ]
  [[ "$output" == *$'\n [allow]^M\n-pypi.org\n-[deny]\n-bad.example\n+pypi.org^M\n+x.example^M\n+[deny]^M\n+bad.example^M\n'*"approved."* ]]
  # a new file: LF
  rm -f "$PROJ/.agent-sandbox"
  run_apply 'y\n' '[allow]' x.example
  [ "$status" -eq 0 ]
  [ "$(od -An -c "$PROJ/.agent-sandbox")" = "$(printf '[allow]\nx.example\n' | od -An -c)" ]
}

@test "--trust removes the @owner lines of a mixed file and keeps every other byte: an approval does not make its line ends one kind (#534)" {
  printf '[allow]\r\n@owner = roles\r\npypi.org\n[deny]\n@owner = roles\nbad.example\r\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  [ "$status" -eq 0 ]
  [[ "$output" == *"removed 2 @owner line(s)"* && "$output" == *"approved."* ]]
  [ "$(od -An -c "$PROJ/.agent-sandbox")" = "$(printf '[allow]\r\npypi.org\n[deny]\nbad.example\r\n' | od -An -c)" ]
}
