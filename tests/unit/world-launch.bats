#!/usr/bin/env bats
# What a launch gives its sandbox beside what a line declares, by whole launches with a stub bwrap: the system, the
# places to write in, the variables, what a profile's script says, and the directory that it begins in.
# shellcheck disable=SC2016 # the stand-ins' own "$@"

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
}

@test "the system is there read-only, each directory of it that the host has, and where resolv.conf leads" {
  local d r
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  for d in /usr /etc /opt /lib /lib64 /bin /sbin; do
    [[ ! -e "$d" ]] || [ "$(mount_at "$d")" = "--ro-bind $(readlink -f "$d")" ]
  done
  [ "$(mount_at /proc)" = --proc ]
  [ "$(mount_at /dev)" = --dev ]
  r="$(readlink -f /etc/resolv.conf || true)"
  if [[ -L /etc/resolv.conf && -e "$r" && "$r" != /etc/* ]]; then [ "$(mount_at "$r")" = "--ro-bind $r" ]; fi
}

@test "the places to write in are blank; under native they are the host's own, and of /run the user's directory alone" {
  local d own
  own="/run/user/$(id -u)"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  for d in /tmp /var/tmp /run "$H/home" "$H/home/.cache"; do [ "$(mount_at "$d")" = --tmpfs ]; done
  argv_has --remount-ro "$H/home"
  TEST_PRESET="" run_engine -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  for d in /tmp /var/tmp "$H/home"; do [ "$(mount_at "$d")" = "--bind $d" ]; done
  [ "$(mount_at /run)" = --tmpfs ]
  if [[ -d "$own" ]]; then [ "$(mount_at "$own")" = "--bind $own" ]; else run ! mount_at "$own"; fi
  run ! argv_has --remount-ro "$H/home"
}

@test "from the home a launch starts with it not bound, and says so; from above it none starts" {
  RUN_CWD="$H/home" run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(mount_at "$H/home")" = --tmpfs ]
  [[ "$output" == *"agent-sandbox: CWD is \$HOME, which is not bound: of the home the sandbox has the agent's own state, what [connect] declares and the active conda environment"* ]]
  # nor under native, where the home is there whole, is it said that it is not
  RUN_CWD="$H/home" TEST_PRESET="" run_engine -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"CWD is"* && "$output" != *"no repo-local git identity"* ]]
  RUN_CWD="$H" run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"refusing to bind '$(cd "$H" && pwd -P)' as CWD (it contains \$HOME). Run from a project directory."* ]]
  [ ! -s "$H/argv" ]
}

@test "with no terminal named the role has TERM=dumb" {
  printf '#!/bin/sh\nunset TERM\nexec "%s/bin/asb" "$@"\n' "$H" >"$H/bin/no-term"
  chmod +x "$H/bin/no-term"
  run_engine -- no-term claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_last TERM)" = dumb ]
}

@test "the caller's own proxy variables go in where no proxy of asb's is; and under native what asb says of the home, the user and the PATH is said once" {
  run_engine AGENT_SANDBOX_NET=open HTTPS_PROXY=http://mine.example:1 no_proxy=mine.example -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_last HTTPS_PROXY)" = http://mine.example:1 ]
  [ "$(setenv_last no_proxy)" = mine.example ]
  TEST_PRESET="" run_engine EDITOR=vi -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_last EDITOR)" = vi ]
  for v in HOME USER PATH TERM AGENT_SANDBOX; do [ "$(setenv_count "$v")" = 1 ]; done
}

@test "a profile: each channel's variable names that channel's path; its file sets a variable, and its script no more" {
  mkdir -p "$H/profiles/own" "$H/home/.one" "$H/home/.two"
  printf '#!/bin/sh\n' >"$H/bin/own"
  chmod +x "$H/bin/own"
  printf '[channel:one]\nenv = ONE_DIR\n~/.one/\n[channel:two]\nenv = TWO_DIR\n~/.two/\n[env]\nA = b=c\n' >"$H/profiles/own/agent-sandbox"
  : >"$H/profiles/own/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own
  [ "$status" -eq 0 ]
  [ "$(setenv_last ONE_DIR)" = "$H/home/.one" ]
  [ "$(setenv_last TWO_DIR)" = "$H/home/.two" ]
  [ "$(setenv_last A)" = b=c ]
  printf 'profile_env_set+=(A=1)\nprofile_ro_binds=(/x)\nprofile_prepare() { :; }\n' >"$H/profiles/own/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own
  [ "$status" -eq 1 ]
  [[ "$output" == *"profile 'own': $H/profiles/own/profile.sh has profile_ro_binds, profile_env_set, profile_prepare(), which asb asks no script for: a variable goes in [env] of $H/profiles/own/agent-sandbox, the agent's state directory in [agent] base, and what a launch makes or shows in $H/profiles/own/profile.py, launch() and other_account() (docs/profiles.md)"* ]]
  [ ! -s "$H/argv" ]
}

@test "a launch goes by the directory that it began in: another one at that place since, by a link, refuses, and is not bound" {
  local py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  mkdir "$H/other"
  # the line is answered, and then a role that writes above the project puts a link in its place
  printf '#!/bin/bash\n%q -I -S "$@"\nrc=$?\n[[ "$2" != line ]] || { mv %q %q && ln -s %q %q; }\nexit $rc\n' "$py" "$PROJ" "$H/kept" "$H/other" "$PROJ" >"$H/turns"
  chmod +x "$H/turns"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash), in the place of coverage's
  AGENT_SANDBOX_TEST_PYTHON="$H/turns"
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"the directory in which this launch began was moved or replaced while it started: what is at '$H/other' is not it. Refusing to launch"* ]]
  [ ! -s "$H/argv" ]
}
