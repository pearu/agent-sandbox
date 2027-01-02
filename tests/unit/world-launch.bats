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
  printf 'profile_env_set+=(A=1)\nprofile_ro_binds=(/x)\nprofile_prepare() { :; }\nprofile_start_args() { :; }\n' >"$H/profiles/own/profile.sh"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own
  [ "$status" -eq 1 ]
  [[ "$output" == *"profile 'own': $H/profiles/own/profile.sh has profile_ro_binds, profile_env_set, profile_prepare(), profile_start_args(), which asb asks no script for: a variable goes in [env] of $H/profiles/own/agent-sandbox, the agent's state directory in [agent] base, what a launch makes or shows in $H/profiles/own/profile.py, launch() and other_account(), and what a session is started with in its session() (docs/profiles.md)"* ]]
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

# of_its_own -- a profile whose agent is `own`, with the module on stdin
of_its_own() {
  mkdir -p "$H/profiles/own"
  printf '#!/bin/sh\n' >"$H/bin/own"
  chmod +x "$H/bin/own"
  : >"$H/profiles/own/profile.sh"
  printf '[agent]\ncommand = own\n' >"$H/profiles/own/agent-sandbox"
  cat >"$H/profiles/own/profile.py"
}

@test "what a profile's module prints is printed, and is no part of an answer: a launch, and a join, whose status is the one that the module refuses it with" {
  of_its_own <<<'def session(asked): print("printed")'
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own x
  [ "$status" -eq 0 ]
  [[ "$output" == *printed* ]]
  [ "${JOINV[*]}" = "$H/bin/own x" ]
  engine_bg AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --profile own --exec true
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own x
  [ "$status" -eq 0 ]
  [[ "$output" == *printed* ]]
  [ "${JOINV[*]}" = "$H/bin/own x" ]
  printf 'from agent_sandbox.core.questions import Refused\ndef session(asked): raise Refused(5, "not this one")\n' >"$H/profiles/own/profile.py"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb own x
  [ "$status" -eq 5 ]
  [[ "$output" == *"agent-sandbox: not this one"* ]]
  [ ! -s "$H/join" ]
  release_bg
}

@test "a Ctrl-C while a join asks the profile's module ends that too, and the role takes the next line" {
  of_its_own <<<'x = 1'
  engine_bg AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --profile own --exec true
  printf 'import time\ndef session(asked):\n    open(%s, "w").close()\n    time.sleep(20)\n    open(%s, "w").close()\n' "'$H/asked'" "'$H/outlived'" >"$H/profiles/own/profile.py" # wait-ok: what the Ctrl-C has to end
  # SIGINT at its default, as at a terminal, and a group of its own, which it goes to
  printf '#!/bin/sh\nexec /usr/bin/env --default-signal=INT setsid -w %q "$@"\n' "$H/bin/asb" >"$H/bin/asb-own-group"
  chmod +x "$H/bin/asb-own-group"
  printf '#!/bin/bash\nwhile [[ ! -e %q ]]; do sleep 0.05; done\npkill -INT -g "$(pgrep -o -f %q)"\n' "$H/asked" "^bash $H/bin/asb own x" >"$H/ctrl-c" # wait-ok: a loop on a file that the module makes
  bash "$H/ctrl-c" 3>&- &
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb-own-group own x
  [ "$status" -eq 130 ]
  [ ! -e "$H/outlived" ] # bats waits for all that has the line's output open
  printf 'x = 1\n' >"$H/profiles/own/profile.py"
  printf '#!/bin/sh\nexec timeout 10 %q "$@"\n' "$H/bin/asb" >"$H/bin/asb-soon" && chmod +x "$H/bin/asb-soon"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb-soon own x
  [ "$status" -eq 0 ]
  release_bg
}
