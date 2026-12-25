#!/usr/bin/env bats
# A section's directives (T69): a line `@owner [= MODEL]` speaks about its section and is
# never one of its entries; any other `@` line is read as on main. `@owner` is --init's
# mark of the model that wrote the section, for the review only: a launch reads nothing
# from it, in every section kind, --apply counts it as none of the section's lines, and an
# approval removes it from the file. Stub bwrap: a launch is compared with the line and
# without it -- what bwrap got, what was joined into the keeper, what the launch said, and
# what the review says.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  CFG="$H/home/.config/agent-sandbox"
  mkdir -p "$H/shared-proj" "$H/ro"
}

# Record approval of $PROJ/.agent-sandbox the way the engine's --trust would.
trust() {
  local t="$CFG/trust"
  mkdir -p "$t"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 \
    >"$t/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

# approved -- is $PROJ/.agent-sandbox, as it is, the approved one (no purpose file named)?
approved() {
  [ "$(cat -- "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)")" = "$(sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1)" ]
}

# one_names -- stdin with each launch's own names made one: the session directory, the
# proxy's per-launch credential, and the keeper's pid the join names.
one_names() { sed -E 's/^[0-9]{5,}$/PID/; s/session\.[A-Za-z0-9]{6}/session.X/g; s/[0-9a-f]{32}:x@/TOKEN:x@/g'; }

# launch_of TEXT -- launch under TEXT (printf %b) as the approved dot-file, then review
# it; sets L_ARGV, L_JOIN, L_OUT and L_REV to what bwrap got, what was joined, what the
# launch said and what the review said, each launch's own names made one, and the
# review's line on the approval's removal left out (the --trust cases check it).
launch_of() {
  printf '%b' "$1" >"$PROJ/.agent-sandbox"
  trust
  run_engine MY_TOOL=on -- asb claude --version
  [ "$status" -eq 0 ] || {
    printf 'launch failed (%s):\n%s\n' "$status" "$output" >&2
    return 1
  }
  L_ARGV="$(printf '%s\n' "${ARGV[@]}" | one_names)"
  L_JOIN="$(printf '%s\n' "${JOIN[@]}" | one_names | sed -E 's/^[0-9]+$/PID/')" # its one number is the keeper's pid, of any length
  L_OUT="$(printf '%s\n' "$output" | one_names)"
  run_review
  L_REV="$(printf '%s\n' "$output" | grep -v 'approving removes its @owner lines')"
}

# same_text WHAT A B -- A and B are the same text; otherwise their diff, said as WHAT's.
same_text() {
  [ "$2" = "$3" ] && return 0
  printf '%s differs, without the line (<) and with it (>):\n' "$1" >&2
  diff <(printf '%s\n' "$2") <(printf '%s\n' "$3") >&2
  return 1
}

# same_launch HEADER BODY -- the section HEADER with BODY (printf %b), then with an
# `@owner = some-model` line at its top and another at its end: the launches and the
# reviews are the same.
same_launch() {
  local head="$1" body="$2" a j o r
  launch_of "$head\n$body"
  a="$L_ARGV" j="$L_JOIN" o="$L_OUT" r="$L_REV"
  launch_of "$head\n@owner = some-model\n$body@owner = some-model\n"
  same_text bwrap "$a" "$L_ARGV"
  same_text join "$j" "$L_JOIN"
  same_text "the launch's output" "$o" "$L_OUT"
  same_text "the review" "$r" "$L_REV"
}

@test "[env] with @owner: no variable is set or forwarded, and the review says nothing of it (T69)" {
  same_launch '[env]' 'MY_TOOL\n'
  [ "$(setenv_value MY_TOOL)" = on ]
  run ! argv_has --setenv owner some-model
}

@test "[allow] with @owner: it is no host (T69)" {
  same_launch '[allow]' 'ok.example\n'
}

@test "[deny] with @owner: it is no host (T69)" {
  same_launch '[deny]' 'bad.example\n'
}

@test "[ssh] with @owner: it is no host or alias (T69)" {
  make_ssh_stubs
  same_launch '[ssh]' 'git.example\n'
}

@test "[permissions] with @owner: it is no rule (T69)" {
  same_launch '[permissions]' 'Read\n'
}

@test "[share-memory] with @owner: it is no project, and a section of it alone is still this project alone (T69)" {
  same_launch '[share-memory]' "$H/shared-proj\n"
  same_launch '[share-memory]' ''
}

@test "[connect] with @owner: it is no channel (T69)" {
  same_launch '[connect]' "$H/ro = read-only\n"
}

@test "[remote:ALIAS] with @owner: it is none of the remote's lines (T69)" {
  same_launch '[remote:box]' 'allow = pypi.org\n'
}

@test "the key sections with @owner: it is no key (T69)" {
  same_launch '[net]' 'git = fetch\n'
  same_launch '[conda]' 'base = host\n'
  same_launch '[gpu]' 'mode = off\n'
  same_launch '[seccomp]' 'mode = off\n'
  same_launch '[sandbox]' 'role = default\n'
  same_launch '[briefing]' 'mode = on\n'
  same_launch '[agent]' 'effort = high\n'
}

@test "a profile's section with @owner: the profile is handed no key of it (T69)" {
  same_launch '[claude]' 'model = x\n'
}

@test "role sections with @owner: it is kept aside with none of the role's lines (T69)" {
  # [X:*] is read at once, as [X]; a glob of its own (the launch's role, default) is kept
  # aside and applied after the file (_df_role_lines)
  same_launch '[env:*]' 'MY_TOOL\n'
  same_launch '[allow:*]' 'ok.example\n'
  same_launch '[net:*]' 'git = fetch\n'
  same_launch '[env:default]' 'MY_TOOL\n'
  same_launch '[allow:default]' 'ok.example\n'
  same_launch '[net:default]' 'git = fetch\n'
}

@test "[connect] '@data/ = read-only': a line starting with @ whose name is no directive's is read as on main, a path relative to the project (T69)" {
  mkdir -p "$PROJ/@data"
  printf '[connect]\n@data/ = read-only\n' >"$PROJ/.agent-sandbox"
  trust
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$PROJ/@data" "$PROJ/@data"
  run_review
  [[ "$output" != *directive* ]]
  run_apply 'n\n' '[connect]' '@cache/ = own'
  [ "$status" -eq 0 ]
  [[ "$output" == *"added to [connect]: @cache/ = own"* ]]
}

@test "a line starting with @ whose name is no directive's is an entry, a key or a variable, as on main; so is one whose name only starts like one (T69)" {
  printf '[allow]\n@bogus\n@disabled\nok.example\n[net]\n@owners = x\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"bad host '@bogus'"* ]]
  [[ "$output" == *"bad host '@disabled'"* ]] # not a directive until T69's part 2
  [[ "$output" == *"ignoring unknown [net] key '@owners'"* ]]
  [[ "$output" != *directive* ]]
}

@test "@owner above the first header is said, as any line there is, and in a section skipped nothing is (T69)" {
  printf '@owner = x\n[allow]\nok.example\n[seccomp:default]\n@owner = y\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"warning — .agent-sandbox: ignoring '@owner = x' before any [section]"* ]]
  [[ "$output" == *"[seccomp] does not take a role suffix"* ]] # the section is said, and skipped
  [ "$(grep -c 'warning — .*@owner' <<<"$output")" -eq 1 ]     # the one above the header
}

@test "--apply: a section of @owner alone takes the line after it; @owner is no line for 'already in'; a directive is not added (T69)" {
  printf '[allow]\n@owner = m\n[net]\n@owner = m\ngit = fetch\n' >"$PROJ/.agent-sandbox"
  run_apply 'n\n' '[allow]' a.example
  [ "$status" -eq 0 ]
  [[ "$output" == *"added to [allow]: a.example"* ]]
  [ "$(cat "$PROJ/.agent-sandbox")" = "$(printf '[allow]\n@owner = m\na.example\n[net]\n@owner = m\ngit = fetch')" ]
  run_apply 'n\n' '[net]' 'git = fetch'
  [[ "$output" == *"already in [net]: git = fetch"* ]]
  run_apply 'n\n' '[net]' '@owner = m'
  [ "$status" -eq 2 ]
  [[ "$output" == *"'@owner = m' is a directive"*"--apply adds lines only"* ]]
  [ "$(grep -c '^@owner = m$' "$PROJ/.agent-sandbox")" -eq 2 ] # nothing added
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
    env -i HOME="$h/home" PATH="$h/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$h/base" "${e[@]}" --profile claude --apply "$@" < <(printf "%b" "$a")
  ' _ "$H" "$PROJ" "$answers" "${#ENGINE_CMD[@]}" "${ENGINE_CMD[@]}" "$@"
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

# The file of the --trust cases: an @owner in two sections, one with a comment and odd
# blanks, a line in a comment that only looks like one, a line whose name only starts like
# it (kept), and no newline at the end.
OWNED='# policy\n[allow]\n@owner = planner\n@owners = x\nok.example\n[net:*]\n  @ owner=reviewer  # by --init\n# @owner = kept, a comment\ngit = fetch'
UNOWNED='# policy\n[allow]\n@owners = x\nok.example\n[net:*]\n# @owner = kept, a comment\ngit = fetch'

# text_of FILE -- FILE's text and an x, so that a newline at its end counts
text_of() { cat -- "$1" && printf x; }

# edited -- the file edited by someone else: a host appended
edited() { printf '\n[allow]\nevil.example\n' >>"$PROJ/.agent-sandbox"; }

@test "--trust: the review says approval removes the @owner lines; a yes removes them, every other byte kept, and approves the file as it then is (T69)" {
  printf '%b' "$OWNED" >"$PROJ/.agent-sandbox"
  run_trust 'y\nn\n'
  [ "$status" -eq 0 ]
  [[ "$output" == *"@owner = planner"* ]] # the review shows the file, the lines in it
  [[ "$output" == *"approving removes its @owner lines (2): --init's marks"*"approve this .agent-sandbox"* ]]
  [[ "$output" == *"removed 2 @owner line(s) from $PROJ/.agent-sandbox."*"approved."* ]]
  [ "$(text_of "$PROJ/.agent-sandbox")" = "$(printf '%bx' "$UNOWNED")" ]
  approved
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
}

@test "--trust: a no leaves the file as it is, @owner and all, and approves nothing (T69)" {
  printf '%b' "$OWNED" >"$PROJ/.agent-sandbox"
  cp -- "$PROJ/.agent-sandbox" "$H/before"
  run_trust 'n\n'
  [ "$status" -eq 0 ]
  [[ "$output" == *"not approved"* ]]
  cmp -- "$H/before" "$PROJ/.agent-sandbox"
  run ! approved
}

@test "--trust: a file with no @owner is approved as before, written by nobody (T69)" {
  printf '%b' "$UNOWNED" >"$PROJ/.agent-sandbox"
  local ino
  ino="$(stat -c '%i %Y' -- "$PROJ/.agent-sandbox")"
  run_trust 'y\nn\n'
  [ "$status" -eq 0 ]
  [[ "$output" != *"@owner lines"* && "$output" != *removed* ]]
  [ "$(stat -c '%i %Y' -- "$PROJ/.agent-sandbox")" = "$ino" ]
  approved
}

@test "--trust: the file edited between the review and the yes is not approved, and the edit stands (T69)" {
  printf '%b' "$OWNED" >"$PROJ/.agent-sandbox"
  trust_racing edited
  [ "$status" -eq 1 ]
  [[ "$output" == *"changed after its review began"*"this yes is not recorded"*"--trust"* ]]
  [[ "$output" == *"not approved; launches from here refuse until it is."* ]]
  [ "$(text_of "$PROJ/.agent-sandbox")" = "$(printf '%b\n[allow]\nevil.example\nx' "$OWNED")" ]
  run ! approved
}

@test "--trust: the file edited as its @owner lines are removed is not approved (T69)" {
  printf '%b' "$OWNED" >"$PROJ/.agent-sandbox"
  # the write's last step, truncate, is followed by another's edit
  cat >"$H/bin/truncate" <<EOF
#!/bin/bash
PATH="\${PATH#*:}" truncate "\$@" || exit
printf '\n[allow]\nevil.example\n' >>"$PROJ/.agent-sandbox"
EOF
  chmod +x "$H/bin/truncate"
  run_trust 'y\nn\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"changed while its @owner lines were removed, so this yes is not recorded"* ]]
  [[ "$output" != *"approved."* ]]
  run ! approved
}

@test "--trust: the file edited once the removal is checked: the approval records the text checked, and so not the file (T69)" {
  printf '%b' "$OWNED" >"$PROJ/.agent-sandbox"
  # the record's first copy (cp -T, into the trust store) is preceded by another's edit
  cat >"$H/bin/cp" <<EOF
#!/bin/bash
if [[ "\$1" == -T && ! -e "$H/edited" ]]; then
  : >"$H/edited"
  printf '\n[allow]\nevil.example\n' >>"$PROJ/.agent-sandbox"
fi
PATH="\${PATH#*:}" exec cp "\$@"
EOF
  chmod +x "$H/bin/cp"
  run_trust 'y\nn\n'
  [ -e "$H/edited" ]
  [[ "$output" == *"approved."* ]] # the text checked is approved
  [[ "$(cat "$PROJ/.agent-sandbox")" == *evil.example ]]
  run ! approved # the file now is not that text
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has changed since you approved it"* ]]
}

@test "--trust: the @owner lines that cannot be removed (a file not writable) leave the file as it is, unapproved (T69)" {
  printf '%b' "$OWNED" >"$PROJ/.agent-sandbox"
  chmod a-w "$PROJ/.agent-sandbox"
  run_trust 'y\nn\n'
  chmod u+w "$PROJ/.agent-sandbox"
  [ "$status" -eq 1 ]
  [[ "$output" == *"it is not writable"*"its @owner lines could not be removed, so this yes is not recorded"* ]]
  [ "$(text_of "$PROJ/.agent-sandbox")" = "$(printf '%bx' "$OWNED")" ]
  run ! approved
}

# removal_of ENGINE SMALL BIG -- in a bash of its own, where bats' trace of each command does
# not run (it took minutes for these files' lines, and no time of the engine's): for each
# file, the least of three runs of _as_trust_owner_text, in microseconds (one run can be
# slowed by a load the test does not control), the lines it took out, and the bytes left
removal_of() {
  # shellcheck disable=SC2016 # the inner bash's
  bash -c '
    source "$1"
    for f in "$2" "$3"; do
      best=""
      for _ in 1 2 3; do
        t0="${EPOCHREALTIME//[!0-9]/}"
        _as_trust_owner_text "$f"
        t=$((${EPOCHREALTIME//[!0-9]/} - t0))
        [[ -n "$best" ]] && ((best <= t)) || best="$t"
      done
      echo "$best $_to_n ${#_to_text}"
    done
  ' _ "$@"
}

@test "the @owner removal is linear in the file's size (T69)" {
  local small="$BATS_TEST_TMPDIR/small" big="$BATS_TEST_TMPDIR/big" i ts tb n len
  for ((i = 0; i < 2000; i++)); do printf '[allow]\n@owner = m\nhost%d.example\n' "$i"; done >"$small"
  for ((i = 0; i < 8; i++)); do cat -- "$small"; done >"$big"
  run removal_of "$ENGINE" "$small" "$big"
  [ "$status" -eq 0 ]
  [ "${#lines[@]}" -eq 2 ]
  read -r ts n _ <<<"${lines[0]}"
  [ "$n" -eq 2000 ]
  read -r tb n len <<<"${lines[1]}"
  [ "$n" -eq 16000 ]
  [ "$len" -eq $(($(wc -c <"$big") - 16000 * 11)) ]
  # eight times the text, about eight times the time; a cut of the text at each line, as
  # the first version had, takes about 64 times
  echo "small $ts us, big $tb us (each the best of three)" >&2
  ((tb < 24 * ts))
}
