#!/usr/bin/env bats
# A line that ends in a character cut short -- the first byte of an é, say, as an editor in
# another encoding or a cut at a length leaves it -- ends there, like any other line: what
# the file says below it holds. bash's `read` before 5.3 takes the newline into such a
# character, in a UTF-8 locale, so these run the engine under a bash 5.2 (with_bash52).

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  D="$PROJ/.agent-sandbox"
  mkdir -p "$PROJ/roles"
}

# with_bash52 -- the engine's bash, `env bash`, is a 5.2 from here on; a skip where there is none
with_bash52() {
  bash52
  ln -s "$BASH52" "$H/bin/bash"
}

# answer_yes -- `asb --trust` in the project, in a UTF-8 locale, answered yes; trust: and approved
answer_yes() {
  engine_cmd
  run bash -c '
    cd "$2" || exit 99
    printf "y\ny\n" | env -i LC_ALL=C.UTF-8 HOME="$1/home" PATH="$1/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$1/base" "${@:3}" --profile claude --trust 2>&1
  ' _ "$H" "$PROJ" "${ENGINE_CMD[@]}"
}
trust() {
  answer_yes
  [ "$status" -eq 0 ]
  [[ "$output" == *"approved."* ]]
}
launch() { run_engine LC_ALL=C.UTF-8 -- asb "$@" claude --version; }

@test "a [deny] below a line that ends in a cut character is read, by the review and by a launch" {
  with_bash52
  local cut
  for cut in $'\xc3' $'\xe2\x82' $'\xf0\x9f\x98'; do # 1 byte of 2, 2 of 3, 3 of 4
    rm -rf "$H/home/.config/agent-sandbox/trust"     # each a first review, which says it all
    printf '[allow]\na.example # caf%s\n[deny]\nb.example\n' "$cut" >"$D"
    trust
    [[ "$output" == *"[deny] b.example: refused for every role"* ]]
    launch
    [ "$status" -eq 0 ]
    [[ "$output" == *"session allowlist: a.example"* ]]
    [[ "$output" == *"denied this session: b.example"* ]]
  done
}

@test "the review's yes removes the @owner lines alone, beside a line that ends in a cut character" {
  with_bash52
  printf '[deny]\n@owner = m # caf\xc3\nb.example\nc.example\n' >"$D" # the @owner line itself
  trust
  cmp "$D" <(printf '[deny]\nb.example\nc.example\n')
  printf '[deny] # caf\xc3\n@owner = m\nb.example\n[allow]\na.example\xc3' >"$D" # the line above it; no final newline
  trust
  [[ "$output" == *"removed 1 @owner line(s)"* ]]
  cmp "$D" <(printf '[deny] # caf\xc3\nb.example\n[allow]\na.example\xc3')
}

@test "two purpose files, the first's path ending in a cut character: both shown and approved, and a change of either refuses" {
  with_bash52
  local a="$PROJ/roles/a"$'\xc3' b="$PROJ/roles/b.md"
  printf 'the text of A\n' >"$a"
  printf 'the text of B\n' >"$b"
  printf '[briefing:one]\nfile = roles/a\xc3\n[briefing:two]\nfile = roles/b.md\n' >"$D"
  printf 'hidden\e[2K\n' >>"$b" # the second is checked for control characters too
  answer_yes
  [[ "$output" == *"purpose file "*"/roles/b.md contains control characters"* && "$output" != *"approved."* ]]
  printf 'the text of B\n' >"$b"
  trust
  [[ "$output" == *$'\nthe text of A\n'* ]]
  [[ "$output" == *$'\nthe text of B\n'* ]]
  launch --role two
  [ "$status" -eq 0 ]
  printf 'another B\n' >"$b"
  launch --role two
  [ "$status" -eq 1 ]
  [[ "$output" == *"has changed since you approved it"* ]]
  trust # what changed is shown, against the approved copy
  [[ "$output" == *$'\n-the text of B\n+another B\n'* ]]
  printf 'another A\n' >"$a"
  launch --role one
  [ "$status" -eq 1 ]
  [[ "$output" == *"has changed since you approved it"* ]]
}

@test "--setup-remote's state script gives each line of the remote's policy and keys file by itself, a NUL dropped" {
  with_bash52
  source_engine
  local home="$H/remote"
  mkdir -p "$home/bench" "$home/.config/agent-sandbox"
  printf '[env]\nX = caf\xc3\nY = a\0b\n[allow]\nc.example\xc3' >"$home/bench/.agent-sandbox"
  printf 'key one\xc3\nkey two\0x\n' >"$home/.config/agent-sandbox/asb-r1-keys"
  # shellcheck disable=SC2088 # the account's side reads the tilde
  _as_remote_state_script r1 '~/bench' >"$H/state.sh"
  env -i LC_ALL=C.UTF-8 HOME="$home" PATH=/usr/bin:/bin "$BASH52" -s <"$H/state.sh" >"$H/state.out"
  grep -aE '^(policy|keys|X|Y|key|\[|c\.)' "$H/state.out" | cmp - \
    <(printf 'policy_file\tyes\npolicy\t[env]\npolicy\tX = caf\xc3\npolicy\tY = ab\npolicy\t[allow]\npolicy\tc.example\xc3\nkeys\tkey one\xc3\nkeys\tkey twox\n')
}

# allowed_and_denied BASH FILE -- the parse of FILE under BASH: its [allow] and [deny] items
allowed_and_denied() {
  # shellcheck disable=SC2016 # the other bash's
  LC_ALL=C.UTF-8 AGENT_SANDBOX_TEST_PYTHON="python3 -I" "$1" -c 'source "$1"; _as_dotfile_parse "$2"; echo "allow: ${_df_allow[*]-} deny: ${_df_deny[*]-}"' _ "$ENGINE" "$2"
}

@test "a NUL in a line is dropped, and the rest of the line is read" {
  printf '[allow]\na.ex\0ample\n\0[deny]\nb.example\0' >"$D"
  run allowed_and_denied bash "$D"
  [ "$output" = "allow: a.example deny: b.example" ]
}

@test "a large file is read whole where there is no room for a temporary file" {
  # over 64 KiB, what a here-string puts in a pipe; the limit stands in for a full disk
  { printf '[allow]\na.example\n' && printf '# %0100d\n' {1..2000} && printf '[deny]\nb.example\n'; } >"$D"
  # shellcheck disable=SC2016 # the inner bash's
  AGENT_SANDBOX_TEST_PYTHON="python3 -I" run bash -c 'trap "" XFSZ; ulimit -f 1; source "$1"; _as_dotfile_parse "$2"; echo "allow: ${_df_allow[*]-} deny: ${_df_deny[*]-}"' _ "$ENGINE" "$D"
  [ "$output" = "allow: a.example deny: b.example" ]
}

@test "a line that is a glob is read as it is written, whatever files the project has" {
  # `[deny]` is itself a glob: it matches a file named d, e, n or y
  touch "$PROJ/d" "$PROJ/a.example"
  printf '[allow]\n*.example\n[deny]\nb.example\n' >"$D"
  cd "$PROJ"
  run allowed_and_denied bash "$D"
  [ "$output" = "allow: *.example deny: b.example" ]
}
