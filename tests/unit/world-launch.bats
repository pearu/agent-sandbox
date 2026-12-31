#!/usr/bin/env bats
# What a launch gives its sandbox beside what a line declares, by whole launches with a stub bwrap: the system, the
# places to write in, the variables, conda's, and what is said of the working directory and of its repository.
# shellcheck disable=SC2016 # a command to type has its `$( )` as it is

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
}

policy() { # LINES -- the project's file, approved
  printf '%b' "$1" >"$PROJ/.agent-sandbox"
  mkdir -p "$H/home/.config/agent-sandbox/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 >"$H/home/.config/agent-sandbox/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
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

@test "a repository that names no author, or a part of one, is said with how to name one; one that does is not" {
  local said="agent-sandbox: no repo-local git identity; commits inside the sandbox will fail"
  run_engine -- asb claude --version
  [[ "$output" != *"$said"* ]]
  git -C "$PROJ" init -q
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"$said"*"(~/.gitconfig is not bound in). Set it once, from a HOST shell:"*"$PROJ"*' config user.name  "$(git config --global user.name)"'*"$PROJ"*' config user.email "$(git config --global user.email)"'* ]]
  git -C "$PROJ" config user.name n
  run_engine -- asb claude --version
  [[ "$output" == *"$said"* ]]
  git -C "$PROJ" config user.email e
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"$said"* ]]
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

@test "conda: the caller's CONDA_PYTHON_EXE goes in; a relative package cache is the project's; asb's own root is made where it is missing" {
  local top="$H/home/.local/share/agent-sandbox"
  mkdir -p "$H/cb/envs/e" "$top/micromamba/bin"
  run_engine CONDA_PREFIX="$H/cb/envs/e" MAMBA_ROOT_PREFIX="$H/cb" CONDA_PYTHON_EXE=/py AGENT_SANDBOX_CONDA_PKGS=c/./pkgs -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_last CONDA_PYTHON_EXE)" = /py ]
  [ "$(setenv_last CONDA_PKGS_DIRS)" = "$PROJ/c/pkgs" ]
  [ "$(mount_at "$PROJ/c/pkgs")" = "--bind $PROJ/c/pkgs" ]
  printf '#!/bin/sh\n' >"$top/micromamba/bin/micromamba"
  chmod +x "$top/micromamba/bin/micromamba"
  policy '[conda]\nbase = sandbox\nname = e\n'
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ -d "$top/conda" ]
  [ "$(mount_at "$top/conda")" = "--ro-bind $top/conda" ]
}

@test "an agent named by its path has its file alone, read-only; under native one in the home is there already" {
  mkdir -p "$H/home/own"
  printf '#!/bin/sh\n' >"$H/home/own/claude"
  chmod +x "$H/home/own/claude"
  run_engine -- asb --profile claude "$H/home/own/claude" --version
  [ "$status" -eq 0 ]
  [ "$(mount_at "$H/home/own/claude")" = "--ro-bind $H/home/own/claude" ]
  TEST_PRESET="" run_engine -- asb --preset native --profile claude "$H/home/own/claude" --version
  [ "$status" -eq 0 ]
  run ! mount_at "$H/home/own/claude"
}

@test "a profile: each channel's variable names that channel's path; what its script sets has to be NAME=VALUE" {
  mkdir -p "$H/profiles/own" "$H/home/.one" "$H/home/.two"
  printf '#!/bin/sh\n' >"$H/bin/own"
  chmod +x "$H/bin/own"
  printf '[channel:one]\nenv = ONE_DIR\n~/.one/\n[channel:two]\nenv = TWO_DIR\n~/.two/\n' >"$H/profiles/own/agent-sandbox"
  printf 'profile_command=own\nprofile_env_set+=("A=b=c")\n' >"$H/profiles/own/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own
  [ "$status" -eq 0 ]
  [ "$(setenv_last ONE_DIR)" = "$H/home/.one" ]
  [ "$(setenv_last TWO_DIR)" = "$H/home/.two" ]
  [ "$(setenv_last A)" = b=c ]
  printf 'profile_command=own\nprofile_env_set+=(NOT_ONE)\n' >"$H/profiles/own/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own
  [ "$status" -eq 1 ]
  [[ "$output" == *"profile 'own': profile_env_set entry 'NOT_ONE' is not NAME=VALUE"* ]]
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
